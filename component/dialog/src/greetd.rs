//! greetd's IPC, as the login screen speaks it: each message is a u32
//! length in the machine's byte order, then that many bytes of JSON, on
//! the socket greetd names in GREETD_SOCK. The password and every answer
//! only ever live in a Secret, and each message that carries one is
//! zeroed after it is written.

use crate::auth::{prompt_words, said_words, Turn};
use crate::secret::{wipe, Secret};
use serde_json::{json, Value};
use std::io::{Read, Write};

/// The most a message from greetd may be: an answer is a few hundred bytes.
const MOST: u32 = 64 * 1024;
/// One message on the stream: its length, then its bytes.
pub fn send(s: &mut impl Write, msg: &[u8]) -> std::io::Result<()> {
    let n = u32::try_from(msg.len()).map_err(|_| std::io::Error::other("a message too long"))?;
    s.write_all(&n.to_ne_bytes())?;
    s.write_all(msg)?;
    s.flush()
}

/// One message off the stream, as JSON.
pub fn recv(s: &mut impl Read) -> std::io::Result<Value> {
    let mut n = [0u8; 4];
    s.read_exact(&mut n)?;
    let n = u32::from_ne_bytes(n);
    if n > MOST {
        return Err(std::io::Error::other("greetd sent a message too long"));
    }
    let mut b = vec![0u8; n as usize];
    s.read_exact(&mut b)?;
    serde_json::from_slice(&b).map_err(|_| std::io::Error::other("greetd sent something that is not JSON"))
}

fn send_json(s: &mut impl Write, v: Value) -> std::io::Result<()> {
    send(s, v.to_string().as_bytes())
}

/// The answer to a secret prompt, the password written into the JSON by
/// hand so no copy of it is left behind: the buffer is zeroed after it
/// is sent, sent or not.
fn send_secret(s: &mut impl Write, pass: &Secret) -> std::io::Result<()> {
    let mut b: Vec<u8> = Vec::with_capacity(64 + pass.expose().len() * 6);
    b.extend_from_slice(b"{\"type\":\"post_auth_message_response\",\"response\":\"");
    for &x in pass.expose() {
        match x {
            b'"' => b.extend_from_slice(b"\\\""),
            b'\\' => b.extend_from_slice(b"\\\\"),
            0..=0x1f => {
                let hexd = b"0123456789abcdef";
                b.extend_from_slice(b"\\u00");
                b.push(hexd[(x >> 4) as usize]);
                b.push(hexd[(x & 15) as usize]);
            }
            _ => b.push(x),
        }
    }
    b.extend_from_slice(b"\"}");
    let r = send(s, &b);
    wipe(&mut b);
    r
}

fn kind(v: &Value) -> &str {
    v.get("type").and_then(Value::as_str).unwrap_or("")
}

fn words(v: &Value, key: &str) -> String {
    let t = v.get(key).and_then(Value::as_str).unwrap_or("").trim();
    if t.is_empty() {
        "greetd gave no reason".into()
    } else {
        crate::scrub::scrub(t)
    }
}

/// The session is cancelled after any refusal, its answer read and dropped.
fn cancel(s: &mut (impl Read + Write)) {
    if send_json(s, json!({"type": "cancel_session"})).is_ok() {
        let _ = recv(s);
    }
}

/// A login on one connection to greetd, kept open across every question the account asks: the password typed on
/// the form answers PAM's first secret prompt, and any other question is the person's (a code, a second factor).
/// Nothing starts until greetd says the account is through.
pub struct Talk<S: Read + Write> {
    s: S,
    cmd: Vec<String>,
    env: Vec<String>,
    /// The form's password, until PAM's first secret prompt takes it.
    password: Option<Secret>,
    /// What PAM said on the way (an expiry warning, a lockout), one line each, for the screen.
    pub said: Vec<String>,
}

impl<S: Read + Write> Talk<S> {
    /// The login begun for `user`: its first turn, a question or the end.
    pub fn start(s: S, user: &str, password: Secret, cmd: &[String], env: &[String]) -> (Talk<S>, Turn) {
        let mut t = Talk {
            s,
            cmd: cmd.to_vec(),
            env: env.to_vec(),
            password: Some(password),
            said: vec![],
        };
        if let Err(e) = send_json(&mut t.s, json!({"type": "create_session", "username": user})) {
            return (t, io(e));
        }
        let turn = t.run();
        (t, turn)
    }

    /// The person's answer to the last question: the next turn.
    pub fn answer(&mut self, a: &Secret) -> Turn {
        if let Err(e) = send_secret(&mut self.s, a) {
            return io(e);
        }
        self.run()
    }

    /// The person stepped back: the session is cancelled, nothing starts.
    pub fn cancel(&mut self) -> Turn {
        cancel(&mut self.s);
        Turn::Cancelled
    }

    fn run(&mut self) -> Turn {
        loop {
            let v = match recv(&mut self.s) {
                Ok(v) => v,
                Err(e) => return io(e),
            };
            match kind(&v) {
                "success" => return self.begin(),
                "auth_message" => {
                    let text = v.get("auth_message").and_then(Value::as_str).unwrap_or("");
                    match v.get("auth_message_type").and_then(Value::as_str).unwrap_or("") {
                        "secret" => match self.password.take() {
                            Some(p) => {
                                if let Err(e) = send_secret(&mut self.s, &p) {
                                    return io(e);
                                }
                            }
                            None => {
                                return Turn::Ask {
                                    prompt: prompt_words(text),
                                    shown: false,
                                }
                            }
                        },
                        "visible" => {
                            return Turn::Ask {
                                prompt: prompt_words(text),
                                shown: true,
                            }
                        }
                        "info" | "error" => {
                            self.said.extend(said_words(text));
                            if let Err(e) = send_json(&mut self.s, json!({"type": "post_auth_message_response", "response": null})) {
                                return io(e);
                            }
                        }
                        _ => {
                            cancel(&mut self.s);
                            return Turn::Failed("greetd asked something this login does not know".into());
                        }
                    }
                }
                "error" => {
                    cancel(&mut self.s);
                    if v.get("error_type").and_then(Value::as_str) == Some("auth_error") {
                        return Turn::Wrong;
                    }
                    return Turn::Failed(words(&v, "description"));
                }
                _ => {
                    cancel(&mut self.s);
                    return Turn::Failed("greetd sent an answer this login does not know".into());
                }
            }
        }
    }

    /// Through: the session started with the form's command and environment.
    fn begin(&mut self) -> Turn {
        if let Err(e) = send_json(&mut self.s, json!({"type": "start_session", "cmd": self.cmd, "env": self.env})) {
            return io(e);
        }
        match recv(&mut self.s) {
            Ok(v) if kind(&v) == "success" => Turn::Accepted,
            Ok(v) => {
                cancel(&mut self.s);
                Turn::Failed(words(&v, "description"))
            }
            Err(e) => io(e),
        }
    }
}

fn io(e: std::io::Error) -> Turn {
    Turn::Failed(format!("greetd: {}", e))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_message_goes_and_comes_back_whole() {
        let mut b = vec![];
        send(&mut b, br#"{"type":"success"}"#).unwrap();
        assert_eq!(&b[..4], &18u32.to_ne_bytes());
        let v = recv(&mut &b[..]).unwrap();
        assert_eq!(v["type"], "success");
    }

    #[test]
    fn a_message_too_long_is_refused() {
        let mut b = (MOST + 1).to_ne_bytes().to_vec();
        b.extend_from_slice(b"{}");
        assert!(recv(&mut &b[..]).is_err());
    }

    #[test]
    fn the_answer_is_json_with_the_password_escaped() {
        let mut p = Secret::new();
        for c in "a\"b\\c\u{1}".chars() {
            p.push(c);
        }
        let mut b = vec![];
        send_secret(&mut b, &p).unwrap();
        let v = recv(&mut &b[..]).unwrap();
        assert_eq!(v["type"], "post_auth_message_response");
        assert_eq!(v["response"], "a\"b\\c\u{1}");
    }
}
