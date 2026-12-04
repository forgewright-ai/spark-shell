//! A provider's privileged change (the firewall, a VPN, an address) asks for the administrator password through
//! polkit's own terminal agent, pkttyagent, never through the dialog. The provider's process registers on a
//! private channel, its fd 8 (lib/native_agent.py's registration). The dialog takes a registration only from that
//! provider's own descendant, within a step the person approved; it stops reading keys, gives the terminal its
//! cooked mode back, and runs pkttyagent for that one process as the terminal's foreground. The password goes
//! from the keyboard to pkttyagent alone. The dialog takes the terminal back when the change is over.

use std::sync::mpsc::{Receiver, Sender};
use std::sync::{Condvar, Mutex, PoisonError};
use std::time::Duration;

/// The main loop's part of one prompt: it answers `ready` once no key is read and the terminal is cooked, and
/// takes the terminal back when `done` ends (its sender dropped).
pub struct Handover {
    pub label: String,
    pub ready: Sender<bool>,
    pub done: Receiver<()>,
}

/// The key reader's pause: the main loop asks, the reader parks between two reads and says so.
#[derive(Default)]
pub struct Hold {
    /// a pause wanted, and the reader parked
    state: Mutex<(bool, bool)>,
    cv: Condvar,
}

impl Hold {
    /// The reader calls this before each read: it parks while a pause is wanted.
    pub fn gate(&self) {
        let mut s = self.state.lock().unwrap_or_else(PoisonError::into_inner);
        if !s.0 {
            return;
        }
        s.1 = true;
        self.cv.notify_all();
        while s.0 {
            s = self.cv.wait(s).unwrap_or_else(PoisonError::into_inner);
        }
        s.1 = false;
    }

    /// True once the reader is parked: it reads no key until `resume`. False leaves a pause wanted: `resume` clears it.
    pub fn pause(&self, within: Duration) -> bool {
        let mut s = self.state.lock().unwrap_or_else(PoisonError::into_inner);
        s.0 = true;
        self.cv.notify_all();
        let (s, _) = self.cv.wait_timeout_while(s, within, |s| !s.1).unwrap_or_else(PoisonError::into_inner);
        s.1
    }

    pub fn resume(&self) {
        let mut s = self.state.lock().unwrap_or_else(PoisonError::into_inner);
        s.0 = false;
        self.cv.notify_all();
    }
}

#[cfg(target_os = "linux")]
pub use linux::*;

#[cfg(target_os = "linux")]
mod linux {
    use super::Handover;
    use serde_json::Value;
    use std::fs::{File, OpenOptions};
    use std::io::{self, Write};
    use std::mem::{size_of, zeroed};
    use std::os::fd::{AsRawFd, FromRawFd, OwnedFd, RawFd};
    use std::os::unix::fs::OpenOptionsExt;
    use std::os::unix::net::{UnixDatagram, UnixStream};
    use std::os::unix::process::CommandExt;
    use std::process::{Child, Command};
    use std::sync::mpsc::{self, Sender};
    use std::sync::{Arc, Mutex};
    use std::time::{Duration, Instant};

    /// How long after the person's grant its provider may ask: a step's ceiling.
    const AFTER_GRANT: Duration = crate::mcp::T_CALL;
    /// The registration waits 7 s for its answer (lib/native_agent.py): the main loop's handover and the agent's
    /// own registration with polkit each get 3 of them.
    const HANDOVER: Duration = Duration::from_secs(3);
    const REGISTER: Duration = Duration::from_secs(3);
    /// The prompt's longest, as lib/native_agent.py's Broker keeps it.
    const PROMPT: Duration = Duration::from_secs(55);

    fn tty() -> io::Result<File> {
        OpenOptions::new().read(true).write(true).custom_flags(libc::O_NOCTTY).open("/dev/tty")
    }

    /// The dialog runs in a terminal it may hand over: not as root, and its group in the terminal's foreground.
    pub fn offered() -> bool {
        if unsafe { libc::geteuid() } == 0 {
            return false;
        }
        tty().is_ok_and(|t| unsafe { libc::tcgetpgrp(t.as_raw_fd()) == libc::getpgrp() })
    }

    /// A provider's channel: the dialog keeps the first, the provider gets the second as its fd 8. The second sits
    /// at 10 or above, so placing it at 8 overwrites none of the others a provider is given (0 to 2, 9).
    pub fn channel() -> io::Result<(UnixDatagram, OwnedFd)> {
        let (local, remote) = UnixDatagram::pair()?;
        let high = unsafe { libc::fcntl(remote.as_raw_fd(), libc::F_DUPFD_CLOEXEC, 10) };
        if high < 0 {
            return Err(io::Error::last_os_error());
        }
        Ok((local, unsafe { OwnedFd::from_raw_fd(high) }))
    }

    /// A process's parent and start time, from /proc; None once it has ended.
    pub fn identity(pid: i32) -> Option<(i32, String)> {
        let stat = std::fs::read_to_string(format!("/proc/{}/stat", pid)).ok()?;
        let fields: Vec<&str> = stat.rsplit_once(") ")?.1.split_whitespace().collect();
        if matches!(fields.first(), None | Some(&"Z") | Some(&"X")) {
            return None;
        }
        Some((fields.get(1)?.parse().ok()?, fields.get(19)?.to_string()))
    }

    /// True when `pid`, started at `started`, descends from the provider `supervisor`, itself still the process
    /// started at `since` (lib/native_agent.py's Broker.current).
    pub fn current(pid: i32, started: &str, supervisor: i32, since: &str) -> bool {
        if pid <= 0 || started.is_empty() || !started.bytes().all(|b| b.is_ascii_digit()) {
            return false;
        }
        let Some((mut parent, actual)) = identity(pid) else {
            return false;
        };
        if actual != started || identity(supervisor).is_none_or(|(_, s)| s != since) {
            return false;
        }
        for _ in 0..64 {
            if parent == supervisor {
                return true;
            }
            if parent <= 1 {
                break;
            }
            parent = match identity(parent) {
                Some((p, _)) => p,
                None => return false,
            };
        }
        false
    }

    /// One provider's broker, a thread for its life: each registration on its channel is checked and answered.
    pub fn serve(local: UnixDatagram, supervisor: u32, label: String, granted: Arc<Mutex<Option<Instant>>>, hand: Sender<Handover>) {
        let supervisor = supervisor as i32;
        let Some((_, since)) = identity(supervisor) else {
            return;
        };
        std::thread::spawn(move || {
            // a quiet channel is read again each second, until its provider has ended
            let _ = local.set_read_timeout(Some(Duration::from_secs(1)));
            loop {
                match receive(&local) {
                    Ok(Some((pid, started, endpoint))) => {
                        let fresh = granted.lock().map(|g| g.is_some_and(|t| t.elapsed() < AFTER_GRANT)).unwrap_or(false);
                        // refused by dropping its endpoint: the registration reads no answer
                        if fresh && current(pid, &started, supervisor, &since) {
                            prompt(pid, &started, supervisor, &since, endpoint, &label, &hand);
                        }
                    }
                    Ok(None) => {}
                    Err(e) if matches!(e.kind(), io::ErrorKind::WouldBlock | io::ErrorKind::TimedOut | io::ErrorKind::Interrupted) => {
                        if identity(supervisor).is_none_or(|(_, s)| s != since) {
                            return;
                        }
                    }
                    Err(_) => return,
                }
            }
        });
    }

    fn sock_opt(fd: &OwnedFd, name: libc::c_int) -> Option<libc::c_int> {
        let mut value: libc::c_int = 0;
        let mut len = size_of::<libc::c_int>() as libc::socklen_t;
        let r = unsafe { libc::getsockopt(fd.as_raw_fd(), libc::SOL_SOCKET, name, (&mut value as *mut libc::c_int).cast(), &mut len) };
        (r == 0).then_some(value)
    }

    /// One registration as lib/native_agent.py sends it: `[pid, "start time"]` and one stream socket. None for
    /// any other message; every descriptor it carried is closed.
    pub fn receive(local: &UnixDatagram) -> io::Result<Option<(i32, String, UnixStream)>> {
        let mut data = [0u8; 512];
        let mut control = [0u64; 8];
        let mut iov = libc::iovec {
            iov_base: data.as_mut_ptr().cast(),
            iov_len: data.len(),
        };
        let mut msg: libc::msghdr = unsafe { zeroed() };
        msg.msg_iov = &mut iov;
        msg.msg_iovlen = 1;
        msg.msg_control = control.as_mut_ptr().cast();
        msg.msg_controllen = size_of::<[u64; 8]>() as _;
        let n = unsafe { libc::recvmsg(local.as_raw_fd(), &mut msg, libc::MSG_CMSG_CLOEXEC) };
        if n < 0 {
            return Err(io::Error::last_os_error());
        }
        // each descriptor received is owned at once, so it is closed whatever follows
        let mut fds: Vec<OwnedFd> = vec![];
        unsafe {
            let mut c = libc::CMSG_FIRSTHDR(&msg);
            while !c.is_null() {
                if (*c).cmsg_level == libc::SOL_SOCKET && (*c).cmsg_type == libc::SCM_RIGHTS {
                    let count = ((*c).cmsg_len as usize - libc::CMSG_LEN(0) as usize) / size_of::<RawFd>();
                    let at = libc::CMSG_DATA(c) as *const RawFd;
                    for i in 0..count {
                        fds.push(OwnedFd::from_raw_fd(std::ptr::read_unaligned(at.add(i))));
                    }
                }
                c = libc::CMSG_NXTHDR(&msg, c);
            }
        }
        if msg.msg_flags & (libc::MSG_TRUNC | libc::MSG_CTRUNC) != 0 || fds.len() != 1 {
            return Ok(None);
        }
        let Ok(Value::Array(v)) = serde_json::from_slice::<Value>(&data[..n as usize]) else {
            return Ok(None);
        };
        let (Some(pid), Some(started)) = (v.first().and_then(Value::as_i64), v.get(1).and_then(Value::as_str)) else {
            return Ok(None);
        };
        if v.len() != 2 || pid <= 0 || pid > i32::MAX as i64 {
            return Ok(None);
        }
        let fd = fds.remove(0);
        if sock_opt(&fd, libc::SO_DOMAIN) != Some(libc::AF_UNIX) || sock_opt(&fd, libc::SO_TYPE) != Some(libc::SOCK_STREAM) {
            return Ok(None);
        }
        let endpoint = UnixStream::from(fd);
        endpoint.set_nonblocking(true)?;
        Ok(Some((pid as i32, started.to_string(), endpoint)))
    }

    fn readable(fd: RawFd, within: Duration) -> bool {
        let mut p = libc::pollfd {
            fd,
            events: libc::POLLIN,
            revents: 0,
        };
        unsafe { libc::poll(&mut p, 1, within.as_millis() as libc::c_int) > 0 }
    }

    /// One prompt: the terminal handed over, pkttyagent for that one process as its foreground, the terminal taken back.
    fn prompt(pid: i32, started: &str, supervisor: i32, since: &str, endpoint: UnixStream, label: &str, hand: &Sender<Handover>) {
        let (ready, answer) = mpsc::channel();
        // dropped on every way out of here: the main loop takes the terminal back
        let (_done, done) = mpsc::channel::<()>();
        if hand
            .send(Handover {
                label: label.to_string(),
                ready,
                done,
            })
            .is_err()
            || answer.recv_timeout(HANDOVER) != Ok(true)
        {
            return;
        }
        let Ok(tty) = tty() else {
            return;
        };
        let agent = spawn_agent(&tty, pid, started);
        if let Ok((mut agent, notified)) = agent {
            // the agent closes its end once it is registered with polkit; one that fails leaves pkexec to refuse
            readable(notified.as_raw_fd(), REGISTER);
            if current(pid, started, supervisor, since) && (&endpoint).write(b"1").is_ok_and(|n| n == 1) {
                let deadline = Instant::now() + PROMPT;
                // the registration ends (its socket closes) once pkexec has its answer
                while Instant::now() < deadline && current(pid, started, supervisor, since) {
                    if readable(endpoint.as_raw_fd(), Duration::from_millis(200)) {
                        break;
                    }
                }
            }
            drop(endpoint);
            end(&mut agent);
        }
        foreground_back(&tty);
    }

    /// pkttyagent for one process, in a group of its own in the terminal's foreground: Ctrl-C is its alone, and
    /// nothing stops it for turning echo off from behind (SIGTTOU, review finding A1). Its notify pipe's read end
    /// comes back with it.
    fn spawn_agent(tty: &File, pid: i32, started: &str) -> io::Result<(Child, OwnedFd)> {
        let mut fds = [0; 2];
        if unsafe { libc::pipe2(fds.as_mut_ptr(), libc::O_CLOEXEC) } != 0 {
            return Err(io::Error::last_os_error());
        }
        let (notified, notify) = unsafe { (OwnedFd::from_raw_fd(fds[0]), OwnedFd::from_raw_fd(fds[1])) };
        let n = notify.as_raw_fd();
        let parent = std::process::id() as libc::pid_t;
        let mut cmd = Command::new("pkttyagent");
        cmd.args(["--process", &format!("{},{}", pid, started), "--notify-fd", &n.to_string()])
            .stdin(tty.try_clone()?)
            .stdout(tty.try_clone()?)
            .stderr(tty.try_clone()?);
        unsafe {
            cmd.pre_exec(move || {
                // killed with the thread that started it, and never started for a dialog already gone
                if libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGKILL) != 0 || libc::getppid() != parent {
                    return Err(io::Error::from_raw_os_error(libc::ESRCH));
                }
                if libc::setpgid(0, 0) != 0 {
                    return Err(io::Error::last_os_error());
                }
                // taking the foreground from behind it raises SIGTTOU: held off while it is taken
                let mut block: libc::sigset_t = zeroed();
                let mut old: libc::sigset_t = zeroed();
                libc::sigemptyset(&mut block);
                libc::sigaddset(&mut block, libc::SIGTTOU);
                libc::sigprocmask(libc::SIG_BLOCK, &block, &mut old);
                let taken = libc::tcsetpgrp(0, libc::getpid());
                libc::sigprocmask(libc::SIG_SETMASK, &old, std::ptr::null_mut());
                if taken != 0 {
                    return Err(io::Error::last_os_error());
                }
                for s in [libc::SIGINT, libc::SIGQUIT, libc::SIGTSTP, libc::SIGTTIN, libc::SIGTTOU] {
                    libc::signal(s, libc::SIG_DFL);
                }
                if libc::fcntl(n, libc::F_SETFD, 0) < 0 {
                    return Err(io::Error::last_os_error());
                }
                Ok(())
            });
        }
        let child = cmd.spawn()?;
        drop(notify);
        Ok((child, notified))
    }

    fn end(agent: &mut Child) {
        let gone = |a: &mut Child| a.try_wait().ok().flatten().is_some();
        if gone(agent) {
            return;
        }
        // CONT: one stopped by Ctrl-Z still ends
        unsafe {
            libc::kill(agent.id() as libc::pid_t, libc::SIGTERM);
            libc::kill(agent.id() as libc::pid_t, libc::SIGCONT);
        }
        let until = Instant::now() + Duration::from_secs(2);
        while !gone(agent) && Instant::now() < until {
            std::thread::sleep(Duration::from_millis(20));
        }
        if !gone(agent) {
            let _ = agent.kill();
            let _ = agent.wait();
        }
    }

    /// The terminal's foreground back to the dialog's group. Taken from behind it, so SIGTTOU is held off this thread.
    fn foreground_back(tty: &File) {
        unsafe {
            let mut block: libc::sigset_t = zeroed();
            let mut old: libc::sigset_t = zeroed();
            libc::sigemptyset(&mut block);
            libc::sigaddset(&mut block, libc::SIGTTOU);
            libc::pthread_sigmask(libc::SIG_BLOCK, &block, &mut old);
            libc::tcsetpgrp(tty.as_raw_fd(), libc::getpgrp());
            libc::pthread_sigmask(libc::SIG_SETMASK, &old, std::ptr::null_mut());
        }
    }

    /// The terminal's mode as it is now, to be put back after the agent: one killed mid-prompt leaves echo off.
    pub struct Mode(libc::termios);

    impl Mode {
        pub fn now() -> Option<Mode> {
            let t = tty().ok()?;
            let mut mode: libc::termios = unsafe { zeroed() };
            (unsafe { libc::tcgetattr(t.as_raw_fd(), &mut mode) } == 0).then_some(Mode(mode))
        }

        pub fn put_back(&self) {
            if let Ok(t) = tty() {
                unsafe { libc::tcsetattr(t.as_raw_fd(), libc::TCSANOW, &self.0) };
            }
        }
    }

    /// Keys typed and not yet read are dropped: none typed before the prompt answers it, none typed into it acts after.
    pub fn flush_input() {
        if let Ok(t) = tty() {
            unsafe { libc::tcflush(t.as_raw_fd(), libc::TCIFLUSH) };
        }
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        use std::os::unix::net::UnixDatagram;

        fn me() -> (i32, String) {
            let pid = std::process::id() as i32;
            (pid, identity(pid).unwrap().1)
        }

        #[test]
        fn only_a_providers_own_descendant_counts() {
            let (pid, since) = me();
            let mut child = Command::new("sleep").arg("5").spawn().unwrap();
            let kid = child.id() as i32;
            let started = identity(kid).unwrap().1;
            assert!(current(kid, &started, pid, &since));
            assert!(!current(kid, "1", pid, &since), "another start time is another process");
            assert!(!current(kid, &started, pid, "1"), "a supervisor whose pid was reused");
            assert!(!current(pid, &since, kid, &started), "a parent is no descendant");
            assert!(!current(kid, "12a", pid, &since));
            let _ = child.kill();
            let _ = child.wait();
            assert!(!current(kid, &started, pid, &since), "an ended process");
        }

        fn send(to: &UnixDatagram, data: &[u8], fds: &[RawFd]) {
            let mut iov = libc::iovec {
                iov_base: data.as_ptr() as *mut _,
                iov_len: data.len(),
            };
            let mut control = [0u64; 8];
            let mut msg: libc::msghdr = unsafe { zeroed() };
            msg.msg_iov = &mut iov;
            msg.msg_iovlen = 1;
            if !fds.is_empty() {
                msg.msg_control = control.as_mut_ptr().cast();
                msg.msg_controllen = unsafe { libc::CMSG_SPACE(std::mem::size_of_val(fds) as u32) } as _;
                unsafe {
                    let c = libc::CMSG_FIRSTHDR(&msg);
                    (*c).cmsg_level = libc::SOL_SOCKET;
                    (*c).cmsg_type = libc::SCM_RIGHTS;
                    (*c).cmsg_len = libc::CMSG_LEN(std::mem::size_of_val(fds) as u32) as _;
                    std::ptr::copy_nonoverlapping(fds.as_ptr(), libc::CMSG_DATA(c) as *mut RawFd, fds.len());
                }
            }
            assert!(unsafe { libc::sendmsg(to.as_raw_fd(), &msg, 0) } >= 0);
        }

        #[test]
        fn a_registration_is_a_pid_its_start_and_one_stream_socket() {
            let (local, remote) = UnixDatagram::pair().unwrap();
            let (a, _b) = UnixStream::pair().unwrap();
            send(&remote, br#"[42, "123"]"#, &[a.as_raw_fd()]);
            let (pid, started, _) = receive(&local).unwrap().unwrap();
            assert_eq!((pid, started.as_str()), (42, "123"));
            // no socket, two of them, a datagram socket, a float pid, more fields: each one dropped
            send(&remote, br#"[42, "123"]"#, &[]);
            assert!(receive(&local).unwrap().is_none());
            send(&remote, br#"[42, "123"]"#, &[a.as_raw_fd(), a.as_raw_fd()]);
            assert!(receive(&local).unwrap().is_none());
            let (d, _e) = UnixDatagram::pair().unwrap();
            send(&remote, br#"[42, "123"]"#, &[d.as_raw_fd()]);
            assert!(receive(&local).unwrap().is_none());
            send(&remote, br#"[42.0, "123"]"#, &[a.as_raw_fd()]);
            assert!(receive(&local).unwrap().is_none());
            send(&remote, br#"[42, "123", 1]"#, &[a.as_raw_fd()]);
            assert!(receive(&local).unwrap().is_none());
        }

        #[test]
        fn no_grant_no_prompt() {
            // a registration from the provider's own child, but no step of the person's sent: refused unseen
            let (local, remote) = UnixDatagram::pair().unwrap();
            let (pid, _) = me();
            let mut child = Command::new("sleep").arg("5").spawn().unwrap();
            let (hand, asked) = mpsc::channel();
            serve(local, pid as u32, "fixture".into(), Arc::new(Mutex::new(None)), hand);
            let (mine, theirs) = UnixStream::pair().unwrap();
            let kid = child.id() as i32;
            let msg = format!("[{}, \"{}\"]", kid, identity(kid).unwrap().1);
            send(&remote, msg.as_bytes(), &[theirs.as_raw_fd()]);
            drop(theirs);
            mine.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
            let mut answer = [0u8; 1];
            assert_eq!(
                std::io::Read::read(&mut &mine, &mut answer).unwrap(),
                0,
                "the registration's socket closes unanswered"
            );
            assert!(asked.try_recv().is_err(), "the terminal is never asked for");
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}
