//! greetd's IPC, as the session speaks it: each message is a u32 length in
//! the machine's byte order, then that many bytes of JSON. The login screen
//! speaks it to greetd on the socket greetd names in GREETD_SOCK, and the
//! lock to its PAM worker on two pipes (pam.rs): one talk for both. Every
//! answer only ever lives in a Secret, and each message that carries one
//! is zeroed after it is written or read.

use crate::auth::{prompt_words, said_words, Turn};
use crate::secret::{wipe, Secret};
use serde_json::{json, Value};
use std::io::{Read, Write};

/// The most a message may be: an answer is a few hundred bytes.
const MOST: u32 = 64 * 1024;

/// One message on the stream: its length, then its bytes.
pub fn send(s: &mut impl Write, msg: &[u8]) -> std::io::Result<()> {
    let n = u32::try_from(msg.len()).map_err(|_| std::io::Error::other("a message too long"))?;
    s.write_all(&n.to_ne_bytes())?;
    s.write_all(msg)?;
    s.flush()
}

/// One message's bytes off the stream.
fn recv_bytes(s: &mut impl Read) -> std::io::Result<Vec<u8>> {
    let mut n = [0u8; 4];
    s.read_exact(&mut n)?;
    let n = u32::from_ne_bytes(n);
    if n > MOST {
        return Err(std::io::Error::other("a message too long"));
    }
    let mut b = vec![0u8; n as usize];
    s.read_exact(&mut b)?;
    Ok(b)
}

/// One message off the stream, as JSON.
pub fn recv(s: &mut impl Read) -> std::io::Result<Value> {
    let b = recv_bytes(s)?;
    serde_json::from_slice(&b).map_err(|_| std::io::Error::other("a message that is not JSON"))
}

pub fn send_json(s: &mut impl Write, v: Value) -> std::io::Result<()> {
    send(s, v.to_string().as_bytes())
}

/// How an answer that carries a secret begins: send_secret writes it so, and the worker reads it so.
const ANSWER: &[u8] = b"{\"type\":\"post_auth_message_response\",\"response\":\"";

/// The answer to a question, the secret written into the JSON by hand so no copy of it is left behind: the buffer
/// is zeroed after it is sent, sent or not.
pub fn send_secret(s: &mut impl Write, pass: &Secret) -> std::io::Result<()> {
    let mut b: Vec<u8> = Vec::with_capacity(64 + pass.expose().len() * 6);
    b.extend_from_slice(ANSWER);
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

/// What the PAM worker reads from the lock between PAM's questions.
pub enum Heard {
    /// An answer, or none (to a message, which takes none).
    Answer(Option<Secret>),
    Cancel,
}

/// The next message to the worker: an answer is read straight from the bytes send_secret wrote into a Secret,
/// never through a JSON string, and the bytes are zeroed; anything else is JSON with no secret in it.
pub fn recv_heard(s: &mut impl Read) -> std::io::Result<Heard> {
    let mut b = recv_bytes(s)?;
    let heard = heard_of(&b);
    wipe(&mut b);
    heard
}

fn heard_of(b: &[u8]) -> std::io::Result<Heard> {
    if let Some(rest) = b.strip_prefix(ANSWER) {
        let body = rest.strip_suffix(b"\"}").ok_or_else(|| std::io::Error::other("an answer cut short"))?;
        let text = std::str::from_utf8(body).map_err(|_| std::io::Error::other("an answer that is not UTF-8"))?;
        let mut out = Secret::new();
        let mut it = text.chars();
        while let Some(c) = it.next() {
            let c = if c != '\\' {
                c
            } else {
                match it.next() {
                    Some('"') => '"',
                    Some('\\') => '\\',
                    Some('u') => {
                        let h: String = it.by_ref().take(4).collect();
                        u32::from_str_radix(&h, 16)
                            .ok()
                            .and_then(char::from_u32)
                            .ok_or_else(|| std::io::Error::other("a bad escape"))?
                    }
                    _ => return Err(std::io::Error::other("a bad escape")),
                }
            };
            if !out.push(c) {
                return Err(std::io::Error::other("an answer too long"));
            }
        }
        return Ok(Heard::Answer(Some(out)));
    }
    let v: Value = serde_json::from_slice(b).map_err(|_| std::io::Error::other("a message that is not JSON"))?;
    match kind(&v) {
        "post_auth_message_response" if v.get("response").is_none_or(Value::is_null) => Ok(Heard::Answer(None)),
        "cancel_session" => Ok(Heard::Cancel),
        _ => Err(std::io::Error::other("a message the worker does not know")),
    }
}

fn kind(v: &Value) -> &str {
    v.get("type").and_then(Value::as_str).unwrap_or("")
}

fn words(v: &Value, key: &str, who: &str) -> String {
    let t = v.get(key).and_then(Value::as_str).unwrap_or("").trim();
    if t.is_empty() {
        format!("{who} gave no reason")
    } else {
        crate::auth::one_line(t)
    }
}

/// A sign-in on one stream, kept open across every step PAM takes: each question is the person's, each message is
/// shown, and nothing starts or unlocks until the account is through.
pub struct Talk<S: Read + Write> {
    s: S,
    /// Who answers, for a failure's words: greetd, or the check.
    who: &'static str,
}

impl<S: Read + Write> Talk<S> {
    /// A sign-in begun for `user`: its first turn.
    pub fn begin(s: S, who: &'static str, user: &str) -> (Talk<S>, Turn) {
        let mut t = Talk { s, who };
        if let Err(e) = send_json(&mut t.s, json!({"type": "create_session", "username": user})) {
            let turn = t.io(e);
            return (t, turn);
        }
        let turn = t.run();
        (t, turn)
    }

    /// The person's answer to the last question: the next turn.
    pub fn answer(&mut self, a: &Secret) -> Turn {
        if let Err(e) = send_secret(&mut self.s, a) {
            return self.io(e);
        }
        self.run()
    }

    /// After a message: nothing to answer, the next turn.
    pub fn go_on(&mut self) -> Turn {
        if let Err(e) = send_json(&mut self.s, json!({"type": "post_auth_message_response", "response": null})) {
            return self.io(e);
        }
        self.run()
    }

    /// Through: the session started with this command and environment (greetd's alone).
    pub fn start(&mut self, cmd: &[String], env: &[String]) -> Turn {
        if let Err(e) = send_json(&mut self.s, json!({"type": "start_session", "cmd": cmd, "env": env})) {
            return self.io(e);
        }
        match recv(&mut self.s) {
            Ok(v) if kind(&v) == "success" => Turn::Accepted,
            Ok(v) => {
                self.end();
                Turn::Failed(words(&v, "description", self.who))
            }
            Err(e) => self.io(e),
        }
    }

    /// The person stepped back: the sign-in is cancelled, nothing starts.
    pub fn cancel(&mut self) -> Turn {
        self.end();
        Turn::Cancelled
    }

    /// The session cancelled after any refusal, its answer read and dropped.
    fn end(&mut self) {
        if send_json(&mut self.s, json!({"type": "cancel_session"})).is_ok() {
            let _ = recv(&mut self.s);
        }
    }

    fn run(&mut self) -> Turn {
        loop {
            let v = match recv(&mut self.s) {
                Ok(v) => v,
                Err(e) => return self.io(e),
            };
            match kind(&v) {
                "success" => return Turn::Through,
                "auth_message" => {
                    let text = v.get("auth_message").and_then(Value::as_str).unwrap_or("");
                    match v.get("auth_message_type").and_then(Value::as_str).unwrap_or("") {
                        "secret" => {
                            return Turn::Ask {
                                prompt: prompt_words(text),
                                shown: false,
                            }
                        }
                        "visible" => {
                            return Turn::Ask {
                                prompt: prompt_words(text),
                                shown: true,
                            }
                        }
                        "info" | "error" => match said_words(text) {
                            Some(w) => return Turn::Told(w),
                            // an empty message: nothing to show, the talk goes on by itself
                            None => {
                                if let Err(e) = send_json(&mut self.s, json!({"type": "post_auth_message_response", "response": null})) {
                                    return self.io(e);
                                }
                            }
                        },
                        _ => {
                            self.end();
                            return Turn::Failed(format!("{} asked something this sign-in does not know", self.who));
                        }
                    }
                }
                "error" => {
                    self.end();
                    if v.get("error_type").and_then(Value::as_str) == Some("auth_error") {
                        return Turn::Wrong;
                    }
                    return Turn::Failed(words(&v, "description", self.who));
                }
                _ => {
                    self.end();
                    return Turn::Failed(format!("{} sent an answer this sign-in does not know", self.who));
                }
            }
        }
    }

    fn io(&self, e: std::io::Error) -> Turn {
        Turn::Failed(format!("{}: {}", self.who, e))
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
        let p = secret("a\"b\\c\u{1}\u{e4}");
        let mut b = vec![];
        send_secret(&mut b, &p).unwrap();
        let v = recv(&mut &b[..]).unwrap();
        assert_eq!(v["type"], "post_auth_message_response");
        assert_eq!(v["response"], "a\"b\\c\u{1}\u{e4}");
    }

    #[test]
    fn the_worker_reads_an_answer_back_into_a_secret() {
        let p = secret("a\"b\\c\u{1}\u{e4}");
        let mut b = vec![];
        send_secret(&mut b, &p).unwrap();
        assert!(matches!(recv_heard(&mut &b[..]).unwrap(), Heard::Answer(Some(a)) if a.expose() == p.expose()));
        let mut b = vec![];
        send_json(&mut b, json!({"type": "post_auth_message_response", "response": null})).unwrap();
        assert!(matches!(recv_heard(&mut &b[..]).unwrap(), Heard::Answer(None)));
        let mut b = vec![];
        send_json(&mut b, json!({"type": "cancel_session"})).unwrap();
        assert!(matches!(recv_heard(&mut &b[..]).unwrap(), Heard::Cancel));
        let mut b = vec![];
        send(&mut b, b"{\"type\":\"post_auth_message_response\",\"response\":\"open").unwrap();
        assert!(recv_heard(&mut &b[..]).is_err(), "an answer with no end");
        let mut b = vec![];
        send(&mut b, b"{\"type\":\"post_auth_message_response\",\"response\":\"\\x\"}").unwrap();
        assert!(recv_heard(&mut &b[..]).is_err(), "an escape send_secret never writes");
        let mut b = vec![];
        send_json(&mut b, json!({"type": "start_session", "cmd": ["sh"]})).unwrap();
        assert!(recv_heard(&mut &b[..]).is_err(), "the worker starts nothing");
    }
}
