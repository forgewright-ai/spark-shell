//! PAM, for the lock: the person's own password checked by the machine's own
//! stack (the service file spark-shell writes, which includes the system's),
//! never by this program. libpam is opened at run time, as cairo and pango
//! are: a build carries no link to it. Every answer is copied once into the
//! buffer PAM takes and frees; this program's copy is a Secret.

use crate::auth::{prompt_words, said_words, Turn};
use crate::secret::Secret;
use libloading::Library;
use std::ffi::{c_char, c_int, c_void, CStr, CString};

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

/// Who answers PAM's questions: the password the person typed answers the first hidden one, and every other
/// question is put to `ask` with what PAM said before it (None: they stepped back).
struct Talk<'a> {
    first: Option<Secret>,
    ask: &'a mut (dyn FnMut(Turn, Vec<String>) -> Option<Secret> + 'a),
    said: Vec<String>,
    cancelled: bool,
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
            match m.style {
                PAM_PROMPT_ECHO_OFF | PAM_PROMPT_ECHO_ON => {
                    let shown = m.style == PAM_PROMPT_ECHO_ON;
                    let answer = match (shown, talk.first.take()) {
                        (false, Some(p)) => Some(p),
                        (_, first) => {
                            talk.first = first;
                            let said = std::mem::take(&mut talk.said);
                            (talk.ask)(
                                Turn::Ask {
                                    prompt: prompt_words(&text),
                                    shown,
                                },
                                said,
                            )
                        }
                    };
                    match answer {
                        Some(a) => reply.resp = c_copy(&a),
                        None => {
                            talk.cancelled = true;
                            return false;
                        }
                    }
                }
                PAM_ERROR_MSG | PAM_TEXT_INFO => talk.said.extend(said_words(&text)),
                _ => return false,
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

/// The person's password checked for `user` by the PAM service `service`, and every further question PAM asks put
/// to them through `ask`. `confdir` reads the service from another folder (Linux-PAM 1.4 and later): the tests'.
/// The turn it ends on, with what PAM said on the way.
pub fn authenticate(
    service: &str,
    user: &str,
    password: Secret,
    confdir: Option<&str>,
    ask: &mut dyn FnMut(Turn, Vec<String>) -> Option<Secret>,
) -> (Turn, Vec<String>) {
    let lib = match unsafe { Library::new("libpam.so.0") } {
        Ok(l) => l,
        Err(_) => return (Turn::Failed("PAM is not on this machine (libpam.so.0)".into()), vec![]),
    };
    let (Ok(svc), Ok(who)) = (CString::new(service), CString::new(user)) else {
        return (Turn::Failed("a service or user name with a NUL in it".into()), vec![]);
    };
    let mut talk = Talk {
        first: Some(password),
        ask,
        said: vec![],
        cancelled: false,
    };
    let c = Conv {
        conv,
        appdata: &mut talk as *mut Talk as *mut c_void,
    };
    let mut h: *mut c_void = std::ptr::null_mut();
    unsafe {
        let (Ok(auth), Ok(end), Ok(strerror)) = (
            lib.get::<Authenticate>(b"pam_authenticate\0"),
            lib.get::<End>(b"pam_end\0"),
            lib.get::<StrError>(b"pam_strerror\0"),
        ) else {
            return (Turn::Failed("this libpam lacks pam_authenticate".into()), vec![]);
        };
        let started = match confdir {
            Some(dir) => {
                let Ok(start) = lib.get::<StartConfdir>(b"pam_start_confdir\0") else {
                    return (Turn::Failed("this libpam reads no other folder".into()), vec![]);
                };
                let Ok(d) = CString::new(dir) else {
                    return (Turn::Failed("a folder name with a NUL in it".into()), vec![]);
                };
                start(svc.as_ptr(), who.as_ptr(), &c, d.as_ptr(), &mut h)
            }
            None => {
                let Ok(start) = lib.get::<Start>(b"pam_start\0") else {
                    return (Turn::Failed("this libpam lacks pam_start".into()), vec![]);
                };
                start(svc.as_ptr(), who.as_ptr(), &c, &mut h)
            }
        };
        if started != PAM_SUCCESS || h.is_null() {
            return (Turn::Failed(format!("PAM did not start ({})", started)), vec![]);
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
        let turn = match r {
            PAM_SUCCESS => Turn::Accepted,
            _ if talk.cancelled => Turn::Cancelled,
            PAM_AUTH_ERR | PAM_CRED_INSUFFICIENT | PAM_USER_UNKNOWN | PAM_MAXTRIES => Turn::Wrong,
            _ => Turn::Failed(crate::scrub::scrub(&why)),
        };
        // the first answer, if no question took it, is wiped as the talk ends
        (turn, std::mem::take(&mut talk.said))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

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
    fn the_password_answers_the_first_question_and_the_person_every_other() {
        let mut asked = vec![];
        let mut ask = |t: Turn, said: Vec<String>| -> Option<Secret> {
            asked.push((t.clone(), said));
            match t {
                Turn::Ask { prompt, .. } if prompt == "Verification code" => Some(secret("424242")),
                _ => None,
            }
        };
        let mut talk = Talk {
            first: Some(secret("pw")),
            ask: &mut ask,
            said: vec![],
            cancelled: false,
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
        assert!(talk.cancelled);
        drop(talk);
        assert_eq!(
            asked[0],
            (
                Turn::Ask {
                    prompt: "Verification code".into(),
                    shown: false
                },
                vec!["Your token is due".into()]
            )
        );
        assert_eq!(
            asked[1].0,
            Turn::Ask {
                prompt: "Serial".into(),
                shown: true
            }
        );
    }

    #[test]
    fn a_service_that_lets_in_is_accepted_and_one_that_refuses_is_wrong() {
        if !here() {
            return;
        }
        let user = std::env::var("USER").unwrap_or_else(|_| "root".into());
        let mut never = |_: Turn, _: Vec<String>| -> Option<Secret> { panic!("no question was expected") };
        let dir = service("spark-permit", "auth required pam_permit.so\n").unwrap();
        let (t, _) = authenticate("spark-permit", &user, secret("pw"), Some(&dir), &mut never);
        assert_eq!(t, Turn::Accepted);
        let dir = service("spark-deny", "auth required pam_deny.so\n").unwrap();
        let (t, _) = authenticate("spark-deny", &user, secret("pw"), Some(&dir), &mut never);
        assert_eq!(t, Turn::Wrong);
    }
}
