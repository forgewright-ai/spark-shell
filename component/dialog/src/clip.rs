//! `spark-dialog clip`: a secret on the clipboard for a while, then gone.
//! The vault's copy reads the password from stdin, offers it through the
//! compositor's data control (ext-data-control-v1, or wlr's where a
//! compositor has only that: sway before 1.11), which needs no window and no
//! focus, marks it as a password manager's so a clipboard history keeps no
//! copy (x-kde-passwordManagerHint: secret), and clears the clipboard after
//! the seconds asked for. Another copy in between takes the clipboard and
//! ends this program: nothing of the person's is cleared. Once the clipboard
//! holds it, it says `held` on stdout and lets stdout go, so the vault's
//! step says copied only when it is; else one `no: WHY` line.

use smithay_client_toolkit::reexports::protocols::ext::data_control::v1::client::ext_data_control_device_v1::{self, ExtDataControlDeviceV1};
use smithay_client_toolkit::reexports::protocols::ext::data_control::v1::client::ext_data_control_manager_v1::ExtDataControlManagerV1;
use smithay_client_toolkit::reexports::protocols::ext::data_control::v1::client::ext_data_control_offer_v1::ExtDataControlOfferV1;
use smithay_client_toolkit::reexports::protocols::ext::data_control::v1::client::ext_data_control_source_v1::{self, ExtDataControlSourceV1};
use smithay_client_toolkit::reexports::protocols_wlr::data_control::v1::client::zwlr_data_control_device_v1::{self, ZwlrDataControlDeviceV1};
use smithay_client_toolkit::reexports::protocols_wlr::data_control::v1::client::zwlr_data_control_manager_v1::ZwlrDataControlManagerV1;
use smithay_client_toolkit::reexports::protocols_wlr::data_control::v1::client::zwlr_data_control_offer_v1::ZwlrDataControlOfferV1;
use smithay_client_toolkit::reexports::protocols_wlr::data_control::v1::client::zwlr_data_control_source_v1::{self, ZwlrDataControlSourceV1};
use std::io::{Read, Write};
use std::os::fd::{AsFd, AsRawFd, OwnedFd};
use std::time::{Duration, Instant};
use wayland_client::globals::{registry_queue_init, GlobalListContents};
use wayland_client::protocol::wl_registry::WlRegistry;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::{event_created_child, Connection, Dispatch, Proxy, QueueHandle};

const USAGE: &str = "spark-dialog clip -- a secret on the clipboard for a while

  spark-dialog clip [--for SECONDS] < SECRET

Reads one line from stdin and offers it as text on the clipboard, marked as a
password manager's, until SECONDS pass (30, at most 300) or another copy
takes the clipboard; then the clipboard is cleared. It says held on stdout
once the clipboard holds it, else no: and why. Exit 3: the compositor has no
data control.
";

/// The kinds of text it is offered as, and the mark clipboard histories read.
pub const KINDS: [&str; 4] = ["text/plain;charset=utf-8", "text/plain", "UTF8_STRING", "TEXT"];
pub const HINT: &str = "x-kde-passwordManagerHint";
/// The most a copied password may be, in bytes: the vault's own most (lib/vault.py SECRET_MOST).
pub const MOST: usize = 1024;

/// The seconds asked for, or why not.
pub fn seconds(args: &[String]) -> Result<u64, String> {
    match args {
        [] => Ok(30),
        [f, n] if f == "--for" => match n.parse::<u64>() {
            Ok(s) if (1..=300).contains(&s) => Ok(s),
            _ => Err(format!("{n}: --for takes 1 to 300 seconds")),
        },
        [h] if h == "-h" || h == "--help" => Err(String::new()),
        _ => Err("clip takes --for SECONDS, or nothing".into()),
    }
}

/// The copied bytes, zeroed when they go.
struct Held(Vec<u8>);

impl Drop for Held {
    fn drop(&mut self) {
        crate::secret::wipe(&mut self.0);
    }
}

/// One line of stdin, its newline off: the secret, or why not (empty, or longer than MOST, which is refused rather
/// than cut short).
fn read_line(r: &mut impl Read) -> Result<Held, String> {
    let mut held = Held(Vec::with_capacity(MOST + 1));
    let mut b = [0u8; 1];
    while r.read(&mut b).unwrap_or(0) == 1 && b[0] != b'\n' {
        if held.0.len() == MOST {
            return Err(spark_theme::lang::tr("a password longer than 1024 bytes is not copied"));
        }
        held.0.push(b[0]);
    }
    crate::secret::wipe(&mut b);
    if held.0.is_empty() {
        return Err(spark_theme::lang::tr("nothing to copy"));
    }
    Ok(held)
}

/// What a requester asked for, written to its fd at once or not at all: a requester that does not read never holds
/// the clipboard past its time.
fn serve(held: &Held, mime: &str, fd: OwnedFd, end: Instant) {
    if Instant::now() >= end {
        return;
    }
    let bytes: &[u8] = if mime == HINT {
        b"secret"
    } else if KINDS.contains(&mime) {
        &held.0
    } else {
        return;
    };
    unsafe {
        let raw = fd.as_raw_fd();
        let fl = libc::fcntl(raw, libc::F_GETFL);
        if fl >= 0 {
            libc::fcntl(raw, libc::F_SETFL, fl | libc::O_NONBLOCK);
        }
    }
    let mut f = std::fs::File::from(fd);
    let _ = f.write(bytes);
}

struct Clip {
    held: Held,
    /// Another copy took the clipboard: nothing of ours to clear.
    taken: bool,
    end: Instant,
}

impl Dispatch<WlRegistry, GlobalListContents> for Clip {
    fn event(_: &mut Self, _: &WlRegistry, _: wayland_client::protocol::wl_registry::Event, _: &GlobalListContents, _: &Connection, _: &QueueHandle<Self>) {}
}
impl Dispatch<WlSeat, ()> for Clip {
    fn event(_: &mut Self, _: &WlSeat, _: wayland_client::protocol::wl_seat::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {}
}
impl Dispatch<ExtDataControlManagerV1, ()> for Clip {
    fn event(_: &mut Self, _: &ExtDataControlManagerV1, _: <ExtDataControlManagerV1 as Proxy>::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {}
}
impl Dispatch<ExtDataControlDeviceV1, ()> for Clip {
    fn event(_: &mut Self, _: &ExtDataControlDeviceV1, _: ext_data_control_device_v1::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {}
    event_created_child!(Clip, ExtDataControlDeviceV1, [
        ext_data_control_device_v1::EVT_DATA_OFFER_OPCODE => (ExtDataControlOfferV1, ()),
    ]);
}
impl Dispatch<ExtDataControlOfferV1, ()> for Clip {
    fn event(_: &mut Self, o: &ExtDataControlOfferV1, _: <ExtDataControlOfferV1 as Proxy>::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {
        // what others copy is never read here
        o.destroy();
    }
}
impl Dispatch<ExtDataControlSourceV1, ()> for Clip {
    fn event(s: &mut Self, _: &ExtDataControlSourceV1, e: ext_data_control_source_v1::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {
        match e {
            ext_data_control_source_v1::Event::Send { mime_type, fd } => serve(&s.held, &mime_type, fd, s.end),
            ext_data_control_source_v1::Event::Cancelled => s.taken = true,
            _ => {}
        }
    }
}
impl Dispatch<ZwlrDataControlManagerV1, ()> for Clip {
    fn event(_: &mut Self, _: &ZwlrDataControlManagerV1, _: <ZwlrDataControlManagerV1 as Proxy>::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {}
}
impl Dispatch<ZwlrDataControlDeviceV1, ()> for Clip {
    fn event(_: &mut Self, _: &ZwlrDataControlDeviceV1, _: zwlr_data_control_device_v1::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {}
    event_created_child!(Clip, ZwlrDataControlDeviceV1, [
        zwlr_data_control_device_v1::EVT_DATA_OFFER_OPCODE => (ZwlrDataControlOfferV1, ()),
    ]);
}
impl Dispatch<ZwlrDataControlOfferV1, ()> for Clip {
    fn event(_: &mut Self, o: &ZwlrDataControlOfferV1, _: <ZwlrDataControlOfferV1 as Proxy>::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {
        o.destroy();
    }
}
impl Dispatch<ZwlrDataControlSourceV1, ()> for Clip {
    fn event(s: &mut Self, _: &ZwlrDataControlSourceV1, e: zwlr_data_control_source_v1::Event, _: &(), _: &Connection, _: &QueueHandle<Self>) {
        match e {
            zwlr_data_control_source_v1::Event::Send { mime_type, fd } => serve(&s.held, &mime_type, fd, s.end),
            zwlr_data_control_source_v1::Event::Cancelled => s.taken = true,
            _ => {}
        }
    }
}

/// The clipboard through whichever data control the compositor has.
enum Control {
    Ext(ExtDataControlDeviceV1, ExtDataControlSourceV1),
    Wlr(ZwlrDataControlDeviceV1, ZwlrDataControlSourceV1),
}

impl Control {
    fn clear(&self) {
        match self {
            Control::Ext(d, _) => d.set_selection(None),
            Control::Wlr(d, _) => d.set_selection(None),
        }
    }
    fn destroy(&self) {
        match self {
            Control::Ext(_, s) => s.destroy(),
            Control::Wlr(_, s) => s.destroy(),
        }
    }
}

/// The word the vault's step reads, on stdout, then stdout let go (so the step does not wait for this program).
fn say(word: &str) {
    let mut o = std::io::stdout().lock();
    let _ = writeln!(o, "{word}");
    let _ = o.flush();
    drop(o);
    unsafe {
        let null = libc::open(c"/dev/null".as_ptr(), libc::O_WRONLY);
        if null >= 0 {
            libc::dup2(null, 1);
            libc::close(null);
        }
    }
}

pub fn main() -> ! {
    let args: Vec<String> = std::env::args().skip(2).collect();
    let secs = match seconds(&args) {
        Ok(s) => s,
        Err(e) if e.is_empty() => {
            print!("{USAGE}");
            std::process::exit(0);
        }
        Err(e) => {
            eprintln!("spark-dialog clip -- {e}");
            std::process::exit(2);
        }
    };
    let fail = |why: &str, code: i32| -> ! {
        say(&format!("no: {why}"));
        eprintln!("spark-dialog clip -- {why}");
        std::process::exit(code)
    };
    // the secret first, from stdin: one line, its newline off, read a byte at a time so no buffer keeps a copy
    use std::os::fd::FromRawFd;
    let mut stdin = std::mem::ManuallyDrop::new(unsafe { std::fs::File::from_raw_fd(0) });
    let held = match read_line(&mut *stdin) {
        Ok(h) => h,
        Err(why) => fail(&why, 1),
    };
    if !wayland_sys::client::is_lib_available() {
        fail("libwayland-client.so.0 is missing", 3);
    }
    let Ok(conn) = Connection::connect_to_env() else {
        fail("no Wayland compositor here", 3)
    };
    let Ok((globals, mut queue)) = registry_queue_init::<Clip>(&conn) else {
        fail("the compositor's globals could not be read", 3)
    };
    let qh = queue.handle();
    let Ok(seat) = globals.bind::<WlSeat, _, _>(&qh, 1..=1, ()) else {
        fail("the compositor has no seat", 3)
    };
    let end = Instant::now() + Duration::from_secs(secs);
    let mut state = Clip { held, taken: false, end };
    let control = if let Ok(m) = globals.bind::<ExtDataControlManagerV1, _, _>(&qh, 1..=1, ()) {
        let (d, s) = (m.get_data_device(&seat, &qh, ()), m.create_data_source(&qh, ()));
        for k in KINDS.iter().chain(std::iter::once(&HINT)) {
            s.offer(k.to_string());
        }
        d.set_selection(Some(&s));
        Control::Ext(d, s)
    } else if let Ok(m) = globals.bind::<ZwlrDataControlManagerV1, _, _>(&qh, 1..=2, ()) {
        let (d, s) = (m.get_data_device(&seat, &qh, ()), m.create_data_source(&qh, ()));
        for k in KINDS.iter().chain(std::iter::once(&HINT)) {
            s.offer(k.to_string());
        }
        d.set_selection(Some(&s));
        Control::Wlr(d, s)
    } else {
        fail("the compositor has no data control for a clipboard", 3)
    };
    // the compositor took the selection: said, and stdout let go
    if queue.roundtrip(&mut state).is_err() || state.taken {
        fail("the compositor did not take the copy", 3);
    }
    say("held");
    let fd = conn.as_fd().try_clone_to_owned().ok();
    while !state.taken {
        let _ = conn.flush();
        let left = end.saturating_duration_since(Instant::now());
        if left.is_zero() {
            break;
        }
        // wait for the compositor, or for the time to run out
        if let Some(g) = queue.prepare_read() {
            let ready = fd.as_ref().is_some_and(|f| {
                let mut p = libc::pollfd {
                    fd: f.as_raw_fd(),
                    events: libc::POLLIN,
                    revents: 0,
                };
                unsafe { libc::poll(&mut p, 1, left.as_millis().min(i32::MAX as u128) as i32) > 0 }
            });
            if ready && g.read().is_err() {
                break;
            }
        }
        if queue.dispatch_pending(&mut state).is_err() {
            break;
        }
    }
    if !state.taken {
        // still ours: the clipboard is cleared, as said
        control.clear();
        let _ = queue.roundtrip(&mut state);
    }
    control.destroy();
    drop(state);
    std::process::exit(0);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_seconds_are_thirty_or_asked_within_five_minutes() {
        let a = |v: &[&str]| v.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        assert_eq!(seconds(&a(&[])), Ok(30));
        assert_eq!(seconds(&a(&["--for", "45"])), Ok(45));
        assert!(seconds(&a(&["--for", "0"])).is_err());
        assert!(seconds(&a(&["--for", "301"])).is_err());
        assert!(seconds(&a(&["--what"])).is_err());
    }

    #[test]
    fn a_line_is_read_whole_or_refused_never_cut_short() {
        assert_eq!(read_line(&mut &b"pw\nmore"[..]).unwrap().0, b"pw");
        assert_eq!(read_line(&mut &b"pw"[..]).unwrap().0, b"pw");
        assert_eq!(read_line(&mut &b"\n"[..]).err(), Some("nothing to copy".to_string()));
        let long = vec![b'x'; MOST];
        assert_eq!(read_line(&mut &long[..]).unwrap().0.len(), MOST);
        let longer = vec![b'x'; MOST + 1];
        assert!(read_line(&mut &longer[..]).is_err(), "a password the vault holds and this would cut is refused");
    }
}
