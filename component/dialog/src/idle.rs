//! `spark-dialog idle`: the session's idle timers, on the compositor's own
//! idle notifications (ext-idle-notify-v1), in place of swayidle. Each
//! timeout runs its command once the seat has been idle that long, and its
//! resume command when the person is back. An idle inhibitor (a video that
//! plays) holds the timers, as the protocol has it. Commands run in sh,
//! detached; this program never waits for one.

use smithay_client_toolkit::reexports::protocols::ext::idle_notify::v1::client::ext_idle_notification_v1::{self, ExtIdleNotificationV1};
use smithay_client_toolkit::reexports::protocols::ext::idle_notify::v1::client::ext_idle_notifier_v1::ExtIdleNotifierV1;
use std::time::Duration;
use wayland_client::globals::{registry_queue_init, GlobalListContents};
use wayland_client::protocol::wl_registry::WlRegistry;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::{Connection, Dispatch, Proxy, QueueHandle};

const USAGE: &str = "spark-dialog idle -- the session's idle timers, on the compositor's idle notifications

  spark-dialog idle --timeout SECONDS COMMAND [--resume COMMAND] ...

Each --timeout runs COMMAND in sh after SECONDS with no input on the seat;
the --resume after it runs when input comes back. Exits when the compositor
does. Exit 3: the compositor has no idle notifications (ext-idle-notify-v1).
";

/// The longest timeout: a week.
const MOST: u64 = 7 * 24 * 3600;

/// One timer: after `after` idle, `idle` runs; on input again, `back`.
#[derive(Debug, PartialEq)]
pub struct Timer {
    pub after: Duration,
    pub idle: String,
    pub back: Option<String>,
}

/// The timers the arguments name, or why they name none.
pub fn timers(args: &[String]) -> Result<Vec<Timer>, String> {
    let mut out: Vec<Timer> = vec![];
    let mut it = args.iter();
    while let Some(a) = it.next() {
        match a.as_str() {
            "--timeout" => {
                let secs = it.next().ok_or("--timeout needs SECONDS and a COMMAND")?;
                let n: u64 = secs.parse().map_err(|_| format!("{secs}: a timeout is a number of seconds"))?;
                if n == 0 || n > MOST {
                    return Err(format!("{n}: a timeout is 1 to {MOST} seconds"));
                }
                let cmd = it
                    .next()
                    .filter(|c| !c.trim().is_empty())
                    .ok_or("--timeout needs a COMMAND after its seconds")?;
                out.push(Timer {
                    after: Duration::from_secs(n),
                    idle: cmd.clone(),
                    back: None,
                });
            }
            "--resume" => {
                let cmd = it.next().filter(|c| !c.trim().is_empty()).ok_or("--resume needs a COMMAND")?;
                let t = out.last_mut().ok_or("--resume follows the --timeout it belongs to")?;
                if t.back.is_some() {
                    return Err("one --resume for each --timeout".into());
                }
                t.back = Some(cmd.clone());
            }
            "-h" | "--help" => return Err(String::new()),
            other => return Err(format!("{other}: not an option here")),
        }
    }
    if out.is_empty() {
        return Err("no --timeout: nothing to wait for".into());
    }
    Ok(out)
}

/// A command run in sh, apart from this program: its own session, nothing read from here, never waited for.
fn run(cmd: &str) {
    use std::os::unix::process::CommandExt;
    let mut c = std::process::Command::new("/bin/sh");
    c.arg("-c").arg(cmd).stdin(std::process::Stdio::null());
    unsafe {
        c.pre_exec(|| {
            libc::setsid();
            Ok(())
        });
    }
    if let Err(e) = c.spawn() {
        eprintln!("spark-dialog idle -- {cmd}: {e}");
    }
}

struct Idle {
    timers: Vec<Timer>,
    /// Which timers are idle now: a resume runs only after its timer ran.
    idle: Vec<bool>,
}

impl Dispatch<WlRegistry, GlobalListContents> for Idle {
    fn event(_: &mut Self, _: &WlRegistry, _: wayland_client::protocol::wl_registry::Event, _: &GlobalListContents, _: &Connection, _: &QueueHandle<Self>) {}
}

impl Dispatch<WlSeat, ()> for Idle {
    fn event(_: &mut Self, _: &WlSeat, _: wayland_client::protocol::wl_seat::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {}
}

impl Dispatch<ExtIdleNotifierV1, ()> for Idle {
    fn event(_: &mut Self, _: &ExtIdleNotifierV1, _: <ExtIdleNotifierV1 as Proxy>::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {}
}

impl Dispatch<ExtIdleNotificationV1, usize> for Idle {
    fn event(s: &mut Self, _: &ExtIdleNotificationV1, e: ext_idle_notification_v1::Event, i: &usize, _: &Connection, _: &QueueHandle<Self>) {
        let Some(t) = s.timers.get(*i) else { return };
        match e {
            ext_idle_notification_v1::Event::Idled => {
                s.idle[*i] = true;
                run(&t.idle);
            }
            ext_idle_notification_v1::Event::Resumed if std::mem::take(&mut s.idle[*i]) => {
                if let Some(b) = &t.back {
                    run(b);
                }
            }
            _ => {}
        }
    }
}

pub fn main() -> ! {
    let args: Vec<String> = std::env::args().skip(2).collect();
    let timers = match timers(&args) {
        Ok(t) => t,
        Err(e) if e.is_empty() => {
            print!("{USAGE}");
            std::process::exit(0);
        }
        Err(e) => {
            eprintln!("spark-dialog idle -- {e}");
            std::process::exit(2);
        }
    };
    // a command's exit is never waited for: the kernel reaps them
    unsafe { libc::signal(libc::SIGCHLD, libc::SIG_IGN) };
    if !wayland_sys::client::is_lib_available() {
        eprintln!("spark-dialog idle -- libwayland-client.so.0 is missing");
        std::process::exit(3);
    }
    let conn = match Connection::connect_to_env() {
        Ok(c) => c,
        Err(e) => {
            eprintln!("spark-dialog idle -- no Wayland display: {e}");
            std::process::exit(3);
        }
    };
    let Ok((globals, mut queue)) = registry_queue_init::<Idle>(&conn) else {
        eprintln!("spark-dialog idle -- the compositor's globals could not be read");
        std::process::exit(3);
    };
    let qh = queue.handle();
    let (Ok(notifier), Ok(seat)) = (
        globals.bind::<ExtIdleNotifierV1, _, _>(&qh, 1..=1, ()),
        globals.bind::<WlSeat, _, _>(&qh, 1..=1, ()),
    ) else {
        eprintln!("spark-dialog idle -- the compositor has no idle notifications (ext-idle-notify-v1) or no seat");
        std::process::exit(3);
    };
    let mut state = Idle {
        idle: vec![false; timers.len()],
        timers,
    };
    let _notes: Vec<ExtIdleNotificationV1> = state
        .timers
        .iter()
        .enumerate()
        .map(|(i, t)| notifier.get_idle_notification(t.after.as_millis().min(u32::MAX as u128) as u32, &seat, &qh, i))
        .collect();
    loop {
        if let Err(e) = queue.blocking_dispatch(&mut state) {
            eprintln!("spark-dialog idle -- the compositor is gone: {e}");
            std::process::exit(0);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn a(v: &[&str]) -> Vec<String> {
        v.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn each_timeout_takes_its_command_and_one_resume() {
        let t = timers(&a(&[
            "--timeout",
            "600",
            "spark-shell desktop idle",
            "--resume",
            "spark-shell desktop idle off",
            "--timeout",
            "900",
            "lock",
        ]))
        .unwrap();
        assert_eq!(t.len(), 2);
        assert_eq!(t[0].after, Duration::from_secs(600));
        assert_eq!(t[0].back.as_deref(), Some("spark-shell desktop idle off"));
        assert_eq!((t[1].idle.as_str(), t[1].back.as_deref()), ("lock", None));
    }

    #[test]
    fn a_bad_line_is_refused_with_its_reason() {
        assert!(timers(&a(&[])).is_err());
        assert!(timers(&a(&["--resume", "x"])).unwrap_err().contains("follows"));
        assert!(timers(&a(&["--timeout", "0", "x"])).is_err());
        assert!(timers(&a(&["--timeout", "ten", "x"])).is_err());
        assert!(timers(&a(&["--timeout", "10"])).is_err());
        assert!(timers(&a(&["--timeout", "10", " "])).is_err());
        assert!(timers(&a(&["--timeout", "10", "x", "--resume", "y", "--resume", "z"])).is_err());
        assert!(timers(&a(&["--timeout", "10", "x", "--what"])).is_err());
        assert_eq!(timers(&a(&["-h"])).unwrap_err(), "");
    }
}
