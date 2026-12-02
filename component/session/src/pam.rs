//! PAM, for the lock: the person's own account checked by the machine's own
//! stack (the service file spark-shell writes, which includes the system's),
//! never by this program. PAM leads: whatever the stack asks first (a
//! password, a finger, a key, a card) is put to the person as it comes.
//!
//! It runs in a worker of its own (`spark-dialog pam`), which the lock talks
//! to over two pipes in greetd's own messages (greetd.rs): the lock can end
//! a wait PAM cannot (a reader that holds on until it times out) by ending
//! the worker, and a module that crashes takes the worker, not the lock.
//!
//! libpam is opened at run time, as cairo and pango are: a build carries no
//! link to it. Every answer is copied once into the buffer PAM takes and
//! frees; this program's copy is a Secret.

use crate::greetd::{self, Heard};
use crate::secret::Secret;
use libloading::Library;
use serde_json::json;
use std::ffi::{c_char, c_int, c_void, CStr, CString};
use std::io::{Read, Write};

const PAM_SUCCESS: c_int = 0;
const PAM_PROMPT_ECHO_OFF: c_int = 1;
const PAM_PROMPT_ECHO_ON: c_int = 2;
const PAM_ERROR_MSG: c_int = 3;
const PAM_TEXT_INFO: c_int = 4;
const PAM_BUF_ERR: c_int = 5;
const PAM_AUTH_ERR: c_int = 7;
const PAM_CRED_INSUFFICIENT: c_int = 8;
const PAM_USER_UNKNOWN: c_int = 10;
const PAM_MAXTRIES: c_int = 11;
const PAM_CONV_ERR: c_int = 19;

#[repr(C)]
struct Message {
    style: c_int,
    msg: *const c_char,
}

#[repr(C)]
struct Response {
    resp: *mut c_char,
    retcode: c_int,
}

type ConvFn = unsafe extern "C" fn(c_int, *mut *const Message, *mut *mut Response, *mut c_void) -> c_int;

#[repr(C)]
struct Conv {
    conv: ConvFn,
    appdata: *mut c_void,
}

type StartConfdir = unsafe extern "C" fn(*const c_char, *const c_char, *const Conv, *const c_char, *mut *mut c_void) -> c_int;
type Start = unsafe extern "C" fn(*const c_char, *const c_char, *const Conv, *mut *mut c_void) -> c_int;
type Authenticate = unsafe extern "C" fn(*mut c_void, c_int) -> c_int;
type End = unsafe extern "C" fn(*mut c_void, c_int) -> c_int;
type StrError = unsafe extern "C" fn(*mut c_void, c_int) -> *const c_char;

/// What PAM puts to the person, in its own words.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Asked<'a> {
    /// A question answered unseen: a password, a PIN.
    Secret(&'a str),
    /// A question answered in sight: a code, a name.
    Visible(&'a str),
    /// A message on the way: a wait for a device, a warning.
    Info(&'a str),
    Error(&'a str),
}

/// The person's side of a step.
pub enum Reply {
    Answer(Secret),
    /// After a message: nothing to answer.
    GoOn,
    /// The person stepped back: PAM ends.
    Stop,
}

/// How a check ends.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Outcome {
    Through,
    Wrong,
    /// The person stepped back.
    Stopped,
    Failed(String),
}

struct Talk<'a> {
    talk: &'a mut (dyn FnMut(Asked) -> Reply + 'a),
    stopped: bool,
}

/// An answer copied into a buffer of the C library's own, which PAM frees.
fn c_copy(s: &Secret) -> *mut c_char {
    let b = s.expose();
    unsafe {
        let p = libc::calloc(b.len() + 1, 1) as *mut u8;
        if !p.is_null() {
            std::ptr::copy_nonoverlapping(b.as_ptr(), p, b.len());
        }
        p as *mut c_char
    }
}

unsafe extern "C" fn conv(n: c_int, msgs: *mut *const Message, out: *mut *mut Response, data: *mut c_void) -> c_int {
    if n <= 0 || msgs.is_null() || out.is_null() || data.is_null() {
        return PAM_CONV_ERR;
    }
    let talk = &mut *(data as *mut Talk);
    let replies = libc::calloc(n as usize, std::mem::size_of::<Response>()) as *mut Response;
    if replies.is_null() {
        return PAM_BUF_ERR;
    }
    let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        for i in 0..n as usize {
            // Linux-PAM hands an array of pointers, one a message
            let m = &**msgs.add(i);
            let text = if m.msg.is_null() {
                String::new()
            } else {
                CStr::from_ptr(m.msg).to_string_lossy().into_owned()
            };
            let reply = &mut *replies.add(i);
            let asked = match m.style {
                PAM_PROMPT_ECHO_OFF => Asked::Secret(&text),
                PAM_PROMPT_ECHO_ON => Asked::Visible(&text),
                PAM_TEXT_INFO => Asked::Info(&text),
                PAM_ERROR_MSG => Asked::Error(&text),
                _ => return false,
            };
            let question = matches!(asked, Asked::Secret(_) | Asked::Visible(_));
            match ((talk.talk)(asked), question) {
                (Reply::Answer(a), true) => reply.resp = c_copy(&a),
                // a message takes no answer, and a question no "go on"
                (Reply::GoOn, false) => {}
                _ => {
                    talk.stopped = true;
                    return false;
                }
            }
        }
        true
    }));
    if matches!(r, Ok(true)) {
        *out = replies;
        return PAM_SUCCESS;
    }
    for i in 0..n as usize {
        let reply = &mut *replies.add(i);
        if !reply.resp.is_null() {
            let len = libc::strlen(reply.resp);
            std::ptr::write_bytes(reply.resp, 0, len);
            libc::free(reply.resp as *mut c_void);
        }
    }
    libc::free(replies as *mut c_void);
    PAM_CONV_ERR
}

/// `user` checked by the PAM service `service`, every step PAM takes put to the person through `talk`. `confdir`
/// reads the service from another folder (Linux-PAM 1.4 and later): the tests' alone.
pub fn authenticate(service: &str, user: &str, confdir: Option<&str>, talk: &mut dyn FnMut(Asked) -> Reply) -> Outcome {
    let lib = match unsafe { Library::new("libpam.so.0") } {
        Ok(l) => l,
        Err(_) => return Outcome::Failed("PAM is not on this machine (libpam.so.0)".into()),
    };
    let (Ok(svc), Ok(who)) = (CString::new(service), CString::new(user)) else {
        return Outcome::Failed("a service or user name with a NUL in it".into());
    };
    let mut t = Talk { talk, stopped: false };
    let c = Conv {
        conv,
        appdata: &mut t as *mut Talk as *mut c_void,
    };
    let mut h: *mut c_void = std::ptr::null_mut();
    unsafe {
        let (Ok(auth), Ok(end), Ok(strerror)) = (
            lib.get::<Authenticate>(b"pam_authenticate\0"),
            lib.get::<End>(b"pam_end\0"),
            lib.get::<StrError>(b"pam_strerror\0"),
        ) else {
            return Outcome::Failed("this libpam lacks pam_authenticate".into());
        };
        let started = match confdir {
            Some(dir) => {
                let Ok(start) = lib.get::<StartConfdir>(b"pam_start_confdir\0") else {
                    return Outcome::Failed("this libpam reads no other folder".into());
                };
                let Ok(d) = CString::new(dir) else {
                    return Outcome::Failed("a folder name with a NUL in it".into());
                };
                start(svc.as_ptr(), who.as_ptr(), &c, d.as_ptr(), &mut h)
            }
            None => {
                let Ok(start) = lib.get::<Start>(b"pam_start\0") else {
                    return Outcome::Failed("this libpam lacks pam_start".into());
                };
                start(svc.as_ptr(), who.as_ptr(), &c, &mut h)
            }
        };
        if started != PAM_SUCCESS || h.is_null() {
            return Outcome::Failed(format!("PAM did not start ({})", started));
        }
        let r = auth(h, 0);
        let why = if r == PAM_SUCCESS {
            String::new()
        } else {
            let p = strerror(h, r);
            if p.is_null() {
                format!("PAM error {}", r)
            } else {
                CStr::from_ptr(p).to_string_lossy().into_owned()
            }
        };
        end(h, r);
        match r {
            PAM_SUCCESS => Outcome::Through,
            _ if t.stopped => Outcome::Stopped,
            PAM_AUTH_ERR | PAM_CRED_INSUFFICIENT | PAM_USER_UNKNOWN | PAM_MAXTRIES => Outcome::Wrong,
            _ => Outcome::Failed(crate::auth::one_line(&why)),
        }
    }
}

/// The user this process runs as.
pub fn own_user() -> String {
    unsafe {
        let pw = libc::getpwuid(libc::getuid());
        if pw.is_null() || (*pw).pw_name.is_null() {
            return String::new();
        }
        CStr::from_ptr((*pw).pw_name).to_string_lossy().into_owned()
    }
}

/// A PAM service's name: a file's name in /etc/pam.d, nothing that walks out of it.
pub fn service_ok(s: &str) -> bool {
    !s.is_empty() && s.len() <= 64 && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
}

/// The worker: one check, for this process's own account alone, told in greetd's messages on `input` and `output`
/// (the lock's pipes). It reads create_session, puts every step PAM takes to the lock and reads each answer, and ends
/// with success or an error, as greetd does. 0 when it ran to its end, 2 when what it was sent was not a check.
pub fn serve(input: &mut impl Read, output: &mut impl Write, service: &str, confdir: Option<&str>) -> i32 {
    let refuse = |output: &mut dyn Write, why: &str| {
        let mut o = output;
        let _ = greetd::send_json(&mut o, json!({"type": "error", "error_type": "error", "description": why}));
        2
    };
    let first = match greetd::recv(input) {
        Ok(v) => v,
        Err(_) => return 2,
    };
    if first.get("type").and_then(|t| t.as_str()) != Some("create_session") {
        return refuse(output, "the check begins with create_session");
    }
    let user = first.get("username").and_then(|u| u.as_str()).unwrap_or("").to_string();
    // the worker checks its own account and no other: it is no way to try another person's password
    let own = own_user();
    if user.is_empty() || user != own {
        return refuse(output, "the check is for this account alone");
    }
    if !service_ok(service) {
        return refuse(output, "no such service");
    }
    let mut talk = |a: Asked| -> Reply {
        let (kind, text) = match a {
            Asked::Secret(t) => ("secret", t),
            Asked::Visible(t) => ("visible", t),
            Asked::Info(t) => ("info", t),
            Asked::Error(t) => ("error", t),
        };
        if greetd::send_json(output, json!({"type": "auth_message", "auth_message_type": kind, "auth_message": text})).is_err() {
            return Reply::Stop;
        }
        let question = matches!(a, Asked::Secret(_) | Asked::Visible(_));
        match (greetd::recv_heard(input), question) {
            (Ok(Heard::Answer(Some(s))), true) => Reply::Answer(s),
            (Ok(Heard::Answer(None)), true) => Reply::Answer(Secret::new()),
            (Ok(Heard::Answer(_)), false) => Reply::GoOn,
            _ => Reply::Stop,
        }
    };
    let out = authenticate(service, &user, confdir, &mut talk);
    let msg = match out {
        Outcome::Through => json!({"type": "success"}),
        // the person stepped back: never a success, whatever reads it
        Outcome::Stopped => json!({"type": "error", "error_type": "error", "description": "stopped"}),
        Outcome::Wrong => json!({"type": "error", "error_type": "auth_error", "description": "authentication failed"}),
        Outcome::Failed(why) => json!({"type": "error", "error_type": "error", "description": why}),
    };
    let _ = greetd::send_json(output, msg);
    0
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::auth::Turn;
    use crate::greetd::Talk as Speak;

    fn secret(s: &str) -> Secret {
        let mut p = Secret::new();
        for c in s.chars() {
            p.push(c);
        }
        p
    }

    /// A service in a folder of the test's own: Linux-PAM reads it there, no root and no /etc/pam.d.
    fn service(name: &str, body: &str) -> Option<String> {
        let dir = std::env::temp_dir().join(format!("spark-pam-{}-{}", std::process::id(), name));
        std::fs::create_dir_all(&dir).ok()?;
        std::fs::write(dir.join(name), body).ok()?;
        Some(dir.to_string_lossy().into_owned())
    }

    fn here() -> bool {
        let ok = unsafe { Library::new("libpam.so.0") }.is_ok_and(|l| unsafe { l.get::<StartConfdir>(b"pam_start_confdir\0") }.is_ok());
        if !ok {
            eprintln!("  NOTICE: no Linux-PAM 1.4 or later here -- PAM is not exercised");
        }
        ok
    }

    /// One call of the conversation with these messages: the answers PAM would read, or None for a refusal.
    fn call(talk: &mut Talk, msgs: &[(c_int, &str)]) -> Option<Vec<Option<String>>> {
        let texts: Vec<CString> = msgs.iter().map(|(_, t)| CString::new(*t).unwrap()).collect();
        let ms: Vec<Message> = msgs
            .iter()
            .zip(&texts)
            .map(|((style, _), t)| Message {
                style: *style,
                msg: t.as_ptr(),
            })
            .collect();
        let mut ptrs: Vec<*const Message> = ms.iter().map(|m| m as *const Message).collect();
        let mut out: *mut Response = std::ptr::null_mut();
        let r = unsafe { conv(ptrs.len() as c_int, ptrs.as_mut_ptr(), &mut out, talk as *mut Talk as *mut c_void) };
        if r != PAM_SUCCESS {
            return None;
        }
        let mut got = vec![];
        for i in 0..ptrs.len() {
            let reply = unsafe { &*out.add(i) };
            got.push((!reply.resp.is_null()).then(|| unsafe { CStr::from_ptr(reply.resp) }.to_string_lossy().into_owned()));
            unsafe { libc::free(reply.resp as *mut c_void) };
        }
        unsafe { libc::free(out as *mut c_void) };
        Some(got)
    }

    #[test]
    fn every_step_is_put_to_the_person_as_pam_takes_it() {
        let mut asked = vec![];
        let mut answer = |a: Asked| -> Reply {
            asked.push(format!("{:?}", a));
            match a {
                Asked::Secret("Password: ") => Reply::Answer(secret("pw")),
                Asked::Secret("Verification code: ") => Reply::Answer(secret("424242")),
                Asked::Info(_) => Reply::GoOn,
                _ => Reply::Stop,
            }
        };
        let mut talk = Talk {
            talk: &mut answer,
            stopped: false,
        };
        assert_eq!(call(&mut talk, &[(PAM_PROMPT_ECHO_OFF, "Password: ")]), Some(vec![Some("pw".into())]));
        assert_eq!(
            call(&mut talk, &[(PAM_TEXT_INFO, "Your token is due"), (PAM_PROMPT_ECHO_OFF, "Verification code: ")]),
            Some(vec![None, Some("424242".into())])
        );
        assert_eq!(
            call(&mut talk, &[(PAM_PROMPT_ECHO_ON, "Serial: ")]),
            None,
            "a question the person steps back from ends the talk"
        );
        assert!(talk.stopped);
        assert_eq!(
            asked,
            vec![
                "Secret(\"Password: \")",
                "Info(\"Your token is due\")",
                "Secret(\"Verification code: \")",
                "Visible(\"Serial: \")"
            ]
        );
    }

    #[test]
    fn a_message_answered_as_a_question_ends_the_talk() {
        let mut wrong = |_: Asked| -> Reply { Reply::Answer(secret("x")) };
        let mut talk = Talk {
            talk: &mut wrong,
            stopped: false,
        };
        assert_eq!(call(&mut talk, &[(PAM_TEXT_INFO, "Touch the device")]), None);
        assert!(talk.stopped);
    }

    #[test]
    fn a_service_that_lets_in_is_through_and_one_that_refuses_is_wrong() {
        if !here() {
            return;
        }
        let user = own_user();
        let mut never = |_: Asked| -> Reply { panic!("no step was expected") };
        let dir = service("spark-permit", "auth required pam_permit.so\n").unwrap();
        assert_eq!(authenticate("spark-permit", &user, Some(&dir), &mut never), Outcome::Through);
        let dir = service("spark-deny", "auth required pam_deny.so\n").unwrap();
        assert_eq!(authenticate("spark-deny", &user, Some(&dir), &mut never), Outcome::Wrong);
    }

    /// The worker on a pair of sockets, as the lock runs it: the lock's side is the session's Talk.
    fn worker(svc: &'static str, body: &'static str) -> Option<(std::os::unix::net::UnixStream, std::thread::JoinHandle<i32>)> {
        let dir = service(svc, body)?;
        let (ours, theirs) = std::os::unix::net::UnixStream::pair().ok()?;
        let h = std::thread::spawn(move || {
            let mut r = theirs.try_clone().unwrap();
            let mut w = theirs;
            serve(&mut r, &mut w, svc, Some(&dir))
        });
        Some((ours, h))
    }

    #[test]
    fn the_worker_speaks_greetds_messages_and_lets_a_right_account_through() {
        if !here() {
            return;
        }
        let (s, h) = worker("spark-w-permit", "auth required pam_permit.so\n").unwrap();
        let (_t, turn) = Speak::begin(s, "the check", &own_user());
        assert_eq!(turn, Turn::Through);
        assert_eq!(h.join().unwrap(), 0);
        let (s, h) = worker("spark-w-deny", "auth required pam_deny.so\n").unwrap();
        let (_t, turn) = Speak::begin(s, "the check", &own_user());
        assert_eq!(turn, Turn::Wrong);
        assert_eq!(h.join().unwrap(), 0);
    }

    #[test]
    fn a_check_ended_by_a_cancel_or_a_closed_pipe_is_never_a_success() {
        if !here() {
            return;
        }
        use std::net::Shutdown;
        // a stack that asks, then refuses: the talk is cut while it asks
        for cut in ["cancel", "eof"] {
            let svc: &'static str = if cut == "cancel" { "spark-w-cut1" } else { "spark-w-cut2" };
            let (mut s, h) = worker(svc, "auth required pam_exec.so expose_authtok /bin/false\n").unwrap();
            greetd::send_json(&mut s, json!({"type": "create_session", "username": own_user()})).unwrap();
            let asked = greetd::recv(&mut s).unwrap();
            assert_eq!(asked["type"], "auth_message", "{cut}: {asked}");
            if cut == "cancel" {
                greetd::send_json(&mut s, json!({"type": "cancel_session"})).unwrap();
            } else {
                s.shutdown(Shutdown::Write).unwrap();
            }
            let last = greetd::recv(&mut s).unwrap();
            assert_eq!(last["type"], "error", "{cut}: a stopped check said {last}");
            assert_eq!(h.join().unwrap(), 0);
        }
    }

    #[test]
    fn the_worker_checks_its_own_account_and_no_other() {
        if !here() {
            return;
        }
        let (s, h) = worker("spark-w-other", "auth required pam_permit.so\n").unwrap();
        let (_t, turn) = Speak::begin(s, "the check", "root-or-anyone-else");
        assert!(matches!(turn, Turn::Failed(w) if w.contains("this account alone")));
        assert_eq!(h.join().unwrap(), 2);
    }
}
