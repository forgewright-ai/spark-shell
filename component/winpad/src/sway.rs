//! sway's IPC: the tree, a command, the outputs, and the window events, over SWAYSOCK.

use serde_json::Value;
use std::ffi::OsStr;
use std::io::{self, Read, Write};
use std::os::unix::fs::{FileTypeExt, MetadataExt};
use std::os::unix::net::UnixStream;
use std::path::{Path, PathBuf};
use std::time::Duration;

const MAGIC: &[u8; 6] = b"i3-ipc";
pub const RUN_COMMAND: u32 = 0;
pub const SUBSCRIBE: u32 = 2;
pub const GET_OUTPUTS: u32 = 3;
pub const GET_TREE: u32 = 4;
pub const GET_VERSION: u32 = 7;
/// An event's type: the high bit and the event's number.
pub const EVENT_WORKSPACE: u32 = 0x8000_0000;
pub const EVENT_OUTPUT: u32 = 0x8000_0001;
pub const EVENT_WINDOW: u32 = 0x8000_0003;
pub const EVENT_TICK: u32 = 0x8000_0007;
/// The tick spark-shell sends for Super+Tab (desktop window back).
pub const BACK: &str = "spark-winpad.back";
/// The tick spark-shell sends after a window command: the tree read now.
pub const LOOK: &str = "spark-winpad.look";

/// The socket in place of a SWAYSOCK whose sway is gone, as a terminal older than the login hands it on: the one in the
/// runtime folder that is this user's, named as sway names its own, and answers. None where several do.
pub fn found(handed: Option<&OsStr>, run: &Path, uid: u32) -> Option<PathBuf> {
    let answers = |p: &Path| UnixStream::connect(p).is_ok();
    if answers(Path::new(handed?)) {
        return None;
    }
    let sways = |p: &Path| {
        let name = p.file_name()?.to_str()?.strip_prefix(&format!("sway-ipc.{uid}."))?;
        let pid = name.strip_suffix(".sock")?;
        let m = std::fs::symlink_metadata(p).ok()?;
        (pid.parse::<u32>().is_ok() && m.file_type().is_socket() && m.uid() == uid && answers(p)).then_some(())
    };
    let mut live = std::fs::read_dir(run).ok()?.flatten().map(|e| e.path()).filter(|p| sways(p).is_some());
    let one = live.next()?;
    live.next().is_none().then_some(one)
}

fn socket() -> io::Result<UnixStream> {
    let path = std::env::var_os("SWAYSOCK").ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "no sway here (SWAYSOCK)"))?;
    let s = UnixStream::connect(path)?;
    s.set_read_timeout(Some(Duration::from_secs(3)))?;
    s.set_write_timeout(Some(Duration::from_secs(3)))?;
    Ok(s)
}

/// A message on the wire: the magic, the payload's length and its type, then the payload.
pub fn frame(kind: u32, payload: &[u8]) -> Vec<u8> {
    let mut m = Vec::with_capacity(14 + payload.len());
    m.extend_from_slice(MAGIC);
    m.extend_from_slice(&(payload.len() as u32).to_ne_bytes());
    m.extend_from_slice(&kind.to_ne_bytes());
    m.extend_from_slice(payload);
    m
}

/// The whole messages at the front of `buf`, taken out of it; a partial one stays for the next read.
pub fn split(buf: &mut Vec<u8>) -> Vec<(u32, Vec<u8>)> {
    let mut out = vec![];
    loop {
        if buf.len() < 14 {
            break;
        }
        if &buf[..6] != MAGIC {
            buf.clear();
            break;
        }
        let len = u32::from_ne_bytes(buf[6..10].try_into().unwrap()) as usize;
        let kind = u32::from_ne_bytes(buf[10..14].try_into().unwrap());
        if buf.len() < 14 + len {
            break;
        }
        out.push((kind, buf[14..14 + len].to_vec()));
        buf.drain(..14 + len);
    }
    out
}

/// Whether a full-screen window hides an output's pad, by sway's tree: one on the workspace the output shows, or one
/// over every output. A workspace's own mode is no window's: sway says 1 of each.
pub fn covered(tree: &Value, output: &str) -> bool {
    fn kids<'a>(n: &'a Value, k: &str) -> impl Iterator<Item = &'a Value> {
        n[k].as_array().into_iter().flatten()
    }
    fn full(n: &Value, least: i64) -> bool {
        let own = n["type"] != "workspace" && n["fullscreen_mode"].as_i64() >= Some(least);
        own || kids(n, "nodes").chain(kids(n, "floating_nodes")).any(|k| full(k, least))
    }
    let shown = kids(tree, "nodes").filter(|o| o["name"] == output);
    full(tree, 2)
        || shown
            .flat_map(|o| kids(o, "nodes").filter(|w| w["name"] == o["current_workspace"]))
            .any(|w| full(w, 1))
}

/// Whether any window is in sight on a screen, by sway's tree: Esc on the pad gives the keyboard to the last of them,
/// and with none the pad keeps it.
pub fn any_visible(tree: &Value) -> bool {
    fn kids<'a>(n: &'a Value, k: &str) -> impl Iterator<Item = &'a Value> {
        n[k].as_array().into_iter().flatten()
    }
    fn seen(n: &Value) -> bool {
        let view = !n["pid"].is_null() && (n["type"] == "con" || n["type"] == "floating_con");
        (view && n["visible"] == true) || kids(n, "nodes").chain(kids(n, "floating_nodes")).any(seen)
    }
    seen(tree)
}

/// The way a window key goes.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Way {
    Left,
    Right,
    Up,
    Down,
}

/// An order spark-shell sends with the window keys, as a tick: spark-winpad.VERB[.WORD].TOKEN. The pad carries it out,
/// then writes `done TOKEN` in its state file, so the next key acts on what it left.
#[derive(Debug, PartialEq, Eq)]
pub enum Order {
    /// The keyboard on the pad, the entry of this window picked: it was minimized by a key just now.
    Keys(i64),
    /// A Super arrow along the pad's edge: the next entry that way picked.
    Step(Way),
    /// The keyboard back to the desktop.
    Release,
}

/// The order a tick's payload carries, and its token; None for any other tick.
pub fn order(payload: &str) -> Option<(Order, String)> {
    let rest = payload.strip_prefix("spark-winpad.")?;
    let words: Vec<&str> = rest.split('.').collect();
    let token = *words.last()?;
    if token.is_empty() || token.len() > 40 || !token.bytes().all(|b| b.is_ascii_digit() || b == b'x') {
        return None;
    }
    let o = match words.as_slice() {
        ["keys", id, _] => Order::Keys(id.parse().ok().filter(|i: &i64| *i > 0)?),
        ["step", way, _] => Order::Step(match *way {
            "left" => Way::Left,
            "right" => Way::Right,
            "up" => Way::Up,
            "down" => Way::Down,
            _ => return None,
        }),
        ["release", _] => Order::Release,
        _ => return None,
    };
    Some((o, token.to_string()))
}

/// A connection for requests: one answer to each.
pub struct Ipc {
    s: UnixStream,
}

impl Ipc {
    pub fn connect() -> io::Result<Ipc> {
        Ok(Ipc { s: socket()? })
    }

    pub fn request(&mut self, kind: u32, payload: &str) -> io::Result<Value> {
        let answer = exchange(&mut self.s, kind, payload);
        if answer.is_err() {
            // a request that failed (sway slow past the wait) may still be answered: left on this connection, that
            // answer would be read as the next request's, and every one after it would be one behind. What comes
            // after asks on a connection of its own
            if let Ok(s) = socket() {
                self.s = s;
            }
        }
        answer
    }

    pub fn tree(&mut self) -> io::Result<Value> {
        self.request(GET_TREE, "")
    }

    pub fn run(&mut self, command: &str) -> io::Result<Value> {
        self.request(RUN_COMMAND, command)
    }

    /// The output sway has the focus on, by name.
    pub fn focused_output(&mut self) -> Option<String> {
        let outs = self.request(GET_OUTPUTS, "").ok()?;
        outs.as_array()?.iter().find(|o| o["focused"] == true)?["name"].as_str().map(String::from)
    }
}

/// One request and its answer on a connection. sway answers with the request's own type: an answer of another
/// type is not this request's.
fn exchange(s: &mut (impl Read + Write), kind: u32, payload: &str) -> io::Result<Value> {
    s.write_all(&frame(kind, payload.as_bytes()))?;
    let mut head = [0u8; 14];
    s.read_exact(&mut head)?;
    if &head[..6] != MAGIC {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "sway answered something else"));
    }
    let len = u32::from_ne_bytes(head[6..10].try_into().unwrap()) as usize;
    let got = u32::from_ne_bytes(head[10..14].try_into().unwrap());
    let mut body = vec![0u8; len];
    s.read_exact(&mut body)?;
    if got != kind {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "sway answered another request"));
    }
    json(&body)
}

/// An answer's JSON. A window names its own app id, and sway hands on whatever bytes it chose: bytes that are no text
/// are read as the replacement sign, so one window's name never costs the rest of the answer.
fn json(body: &[u8]) -> io::Result<Value> {
    serde_json::from_str(&String::from_utf8_lossy(body)).map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))
}

/// A connection that hears sway's events of those kinds: non-blocking, for the event loop.
pub fn subscribe(kinds: &[&str]) -> io::Result<UnixStream> {
    let mut s = socket()?;
    s.write_all(&frame(SUBSCRIBE, serde_json::to_string(kinds).unwrap_or_default().as_bytes()))?;
    let mut head = [0u8; 14];
    s.read_exact(&mut head)?;
    let len = u32::from_ne_bytes(head[6..10].try_into().unwrap()) as usize;
    let mut body = vec![0u8; len];
    s.read_exact(&mut body)?;
    let ok: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
    if ok["success"] != true {
        return Err(io::Error::other("sway refused the events"));
    }
    s.set_nonblocking(true)?;
    Ok(s)
}

/// Whether this sway draws a title's characters at whole pixels, `version` its get_version answer: sway before 1.10
/// rounds each one, 1.10 and later place them in parts of a pixel. An answer it cannot read is a sway of today.
pub fn rounds_glyphs(version: &Value) -> bool {
    let n = |k: &str| version.get(k).and_then(Value::as_u64);
    matches!((n("major"), n("minor")), (Some(0), _) | (Some(1), Some(0..=9)))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::net::UnixListener;

    #[test]
    fn sway_before_1_10_draws_a_title_at_whole_pixels() {
        let v = |major: u64, minor: u64| serde_json::json!({"major": major, "minor": minor, "patch": 0});
        assert!(rounds_glyphs(&v(1, 7)) && rounds_glyphs(&v(1, 9)));
        assert!(!rounds_glyphs(&v(1, 10)) && !rounds_glyphs(&v(1, 12)) && !rounds_glyphs(&v(2, 0)));
        assert!(!rounds_glyphs(&serde_json::json!({})));
    }

    #[test]
    fn the_window_keys_orders_read_whole_or_not_at_all() {
        let o = |p: &str| order(p);
        assert_eq!(o("spark-winpad.keys.42.123x456"), Some((Order::Keys(42), "123x456".into())));
        assert_eq!(o("spark-winpad.step.left.9"), Some((Order::Step(Way::Left), "9".into())));
        assert_eq!(o("spark-winpad.step.down.9"), Some((Order::Step(Way::Down), "9".into())));
        assert_eq!(o("spark-winpad.release.77x1"), Some((Order::Release, "77x1".into())));
        // the ticks before them, and anything a shape off, are no order
        for p in [
            "spark-winpad.look",
            "spark-winpad.back",
            "spark-winpad.keys.42",
            "spark-winpad.keys.x.1",
            "spark-winpad.keys.0.1",
            "spark-winpad.keys.-3.1",
            "spark-winpad.step.sideways.1",
            "spark-winpad.release.1;rm",
            "spark-winpad.release.",
            "other.keys.1.2",
            "spark-winpad.keys.1.2.3",
        ] {
            assert_eq!(o(p), None, "{p}");
        }
    }

    #[test]
    fn a_window_in_sight_is_one_sway_shows() {
        let view = |vis: bool| serde_json::json!({"type": "con", "pid": 7, "visible": vis, "nodes": [], "floating_nodes": []});
        let tree = |tiled: Value, floating: Value| serde_json::json!({"type": "root", "nodes": [{"type": "output", "nodes": [{"type": "workspace", "nodes": [tiled], "floating_nodes": [floating]}]}]});
        let split = serde_json::json!({"type": "con", "nodes": [], "floating_nodes": []});
        assert!(any_visible(&tree(view(true), split.clone())));
        assert!(any_visible(&tree(
            split.clone(),
            serde_json::json!({"type": "floating_con", "pid": 8, "visible": true})
        )));
        // a hidden tab and the pad's own windows are not in sight; a split with no window is none
        assert!(!any_visible(&tree(view(false), split.clone())));
        assert!(!any_visible(&tree(split.clone(), split)));
    }

    #[test]
    fn a_full_screen_window_hides_its_screens_pad() {
        let win = |full: i32| serde_json::json!({"type": "con", "fullscreen_mode": full, "nodes": [], "floating_nodes": []});
        let ws = |name: &str, w: Value| serde_json::json!({"type": "workspace", "name": name, "fullscreen_mode": 1, "nodes": [w], "floating_nodes": []});
        let tree = |shown: i32, behind: i32| {
            serde_json::json!({"type": "root", "nodes": [
                {"type": "output", "name": "A", "current_workspace": "1", "nodes": [ws("1", win(shown)), ws("2", win(behind))]},
                {"type": "output", "name": "B", "current_workspace": "3", "nodes": [ws("3", win(0))]}
            ]})
        };
        let hides = |t: Value| (covered(&t, "A"), covered(&t, "B"));
        assert_eq!((hides(tree(0, 0)), hides(tree(0, 1))), ((false, false), (false, false)));
        assert_eq!((hides(tree(1, 0)), hides(tree(2, 0))), ((true, false), (true, true)));
    }

    #[test]
    fn a_socket_whose_sway_is_gone_gives_way_to_the_one_that_answers() {
        let run = std::env::temp_dir().join(format!("spark-winpad-sway.{}", std::process::id()));
        std::fs::create_dir_all(&run).unwrap();
        let uid = std::fs::metadata(&run).unwrap().uid();
        let named = |uid: u32, pid: &str| run.join(format!("sway-ipc.{uid}.{pid}.sock"));
        let find = |sock: &Path| found(Some(sock.as_os_str()), &run, uid);
        let dead = named(uid, "7");
        // a file, a socket nobody answers on, another user's and another program's are none of them it
        std::fs::write(named(uid, "8"), "").unwrap();
        drop(UnixListener::bind(named(uid, "9")).unwrap());
        let others = [named(uid + 1, "10"), named(uid, "x"), run.join("wayland-1")].map(|p| UnixListener::bind(p).unwrap());
        assert_eq!((find(&dead), find(&named(uid, "9"))), (None, None));
        let one = named(uid, "30");
        let sway = UnixListener::bind(&one).unwrap();
        assert_eq!((find(&dead), find(&named(uid, "9"))), (Some(one.clone()), Some(one.clone())));
        // the one that answers is left as it is, and with none named there is no sway here, as before
        assert_eq!((find(&one), found(None, &run, uid)), (None, None));
        // two that answer: which is the session's is not to be told
        let two = UnixListener::bind(named(uid, "31")).unwrap();
        assert_eq!((find(&dead), find(&one)), (None, None));
        drop((others, sway, two));
        std::fs::remove_dir_all(&run).unwrap();
    }

    #[test]
    fn an_answer_with_bytes_that_are_no_text_is_read() {
        let v = json(b"{\"app_id\":\"caf\xe9\",\"id\":7}").unwrap();
        assert_eq!(v["id"], 7);
        assert_eq!(v["app_id"], "caf\u{fffd}");
        assert!(json(b"{\"id\":").is_err());
    }

    #[test]
    fn an_answer_to_another_request_is_no_answer() {
        // sway answered the request before this one late: its answer waits on the connection, and is not taken for
        // this request's
        let (mut ours, mut sways) = UnixStream::pair().unwrap();
        sways.write_all(&frame(RUN_COMMAND, br#"[{"success":true}]"#)).unwrap();
        let e = exchange(&mut ours, GET_TREE, "").unwrap_err();
        assert_eq!(e.kind(), io::ErrorKind::InvalidData);
        // its own answer is read whole
        let (mut ours, mut sways) = UnixStream::pair().unwrap();
        sways.write_all(&frame(GET_TREE, br#"{"nodes":[]}"#)).unwrap();
        assert_eq!(exchange(&mut ours, GET_TREE, "").unwrap(), serde_json::json!({"nodes": []}));
    }

    #[test]
    fn frames_split_whole_and_keep_a_partial_one() {
        let mut buf = frame(EVENT_WINDOW, br#"{"change":"move"}"#);
        buf.extend(frame(EVENT_WINDOW, b"{}"));
        let tail = frame(EVENT_WINDOW, br#"{"change":"close"}"#);
        buf.extend(&tail[..10]);
        let got = split(&mut buf);
        assert_eq!(got.len(), 2);
        assert_eq!(got[0], (EVENT_WINDOW, br#"{"change":"move"}"#.to_vec()));
        assert_eq!(buf.len(), 10);
        buf.extend(&tail[10..]);
        assert_eq!(split(&mut buf), vec![(EVENT_WINDOW, br#"{"change":"close"}"#.to_vec())]);
        assert!(buf.is_empty());
    }
}
