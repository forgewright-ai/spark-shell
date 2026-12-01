//! `spark-dialog clip`: a secret on the clipboard for a while, then gone.
//! The vault's copy reads the password from stdin into a Secret, offers it
//! through the compositor's data control (ext-data-control-v1, which needs
//! no window and no focus), marks it as a password manager's so a clipboard
//! history keeps no copy (x-kde-passwordManagerHint: secret), and clears the
//! clipboard after the seconds asked for. Another copy in between takes the
//! clipboard and ends this program: nothing of the person's is cleared.

use crate::secret::Secret;
use smithay_client_toolkit::reexports::protocols::ext::data_control::v1::client::ext_data_control_device_v1::{self, ExtDataControlDeviceV1};
use smithay_client_toolkit::reexports::protocols::ext::data_control::v1::client::ext_data_control_manager_v1::ExtDataControlManagerV1;
use smithay_client_toolkit::reexports::protocols::ext::data_control::v1::client::ext_data_control_offer_v1::ExtDataControlOfferV1;
use smithay_client_toolkit::reexports::protocols::ext::data_control::v1::client::ext_data_control_source_v1::{self, ExtDataControlSourceV1};
use std::io::{Read, Write};
use std::os::fd::AsFd;
use std::time::{Duration, Instant};
use wayland_client::globals::{registry_queue_init, GlobalListContents};
use wayland_client::protocol::wl_registry::WlRegistry;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::{event_created_child, Connection, Dispatch, Proxy, QueueHandle};

const USAGE: &str = "spark-dialog clip -- a secret on the clipboard for a while

  spark-dialog clip [--for SECONDS] < SECRET

Reads one line from stdin and offers it as text on the clipboard, marked as a
password manager's, until SECONDS pass (30, at most 300) or another copy
takes the clipboard; then the clipboard is cleared. Exit 3: the compositor
has no data control (ext-data-control-v1).
";

/// The kinds of text it is offered as, and the mark clipboard histories read.
pub const KINDS: [&str; 4] = ["text/plain;charset=utf-8", "text/plain", "UTF8_STRING", "TEXT"];
pub const HINT: &str = "x-kde-passwordManagerHint";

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

struct Clip {
    secret: Secret,
    /// Another copy took the clipboard: nothing of ours to clear.
    taken: bool,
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
            ext_data_control_source_v1::Event::Send { mime_type, fd } => {
                let mut f = std::fs::File::from(fd);
                if mime_type == HINT {
                    let _ = f.write_all(b"secret");
                } else if KINDS.contains(&mime_type.as_str()) {
                    let _ = f.write_all(s.secret.expose());
                }
            }
            ext_data_control_source_v1::Event::Cancelled => s.taken = true,
            _ => {}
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
    // the secret first, from stdin: one line, its newline off, never more than a Secret holds
    let mut secret = Secret::new();
    let mut b = [0u8; 1];
    let mut raw: Vec<u8> = Vec::with_capacity(crate::secret::SECRET_MOST + 4);
    let mut stdin = std::io::stdin().lock();
    while raw.len() <= crate::secret::SECRET_MOST && stdin.read(&mut b).unwrap_or(0) == 1 && b[0] != b'\n' {
        raw.push(b[0]);
    }
    let text = String::from_utf8_lossy(&raw).into_owned();
    crate::secret::wipe(&mut raw);
    for c in text.chars() {
        secret.push(c);
    }
    drop(text);
    if secret.is_empty() {
        eprintln!("spark-dialog clip -- nothing to copy");
        std::process::exit(1);
    }
    let fail = |why: &str| -> ! {
        eprintln!("spark-dialog clip -- {why}");
        std::process::exit(3)
    };
    if !wayland_sys::client::is_lib_available() {
        fail("libwayland-client.so.0 is missing");
    }
    let Ok(conn) = Connection::connect_to_env() else {
        fail("no Wayland compositor here")
    };
    let Ok((globals, mut queue)) = registry_queue_init::<Clip>(&conn) else {
        fail("the compositor's globals could not be read")
    };
    let qh = queue.handle();
    let (Ok(manager), Ok(seat)) = (
        globals.bind::<ExtDataControlManagerV1, _, _>(&qh, 1..=1, ()),
        globals.bind::<WlSeat, _, _>(&qh, 1..=1, ()),
    ) else {
        fail("the compositor has no data control (ext-data-control-v1)")
    };
    let mut state = Clip { secret, taken: false };
    let device = manager.get_data_device(&seat, &qh, ());
    let source = manager.create_data_source(&qh, ());
    for k in KINDS.iter().chain(std::iter::once(&HINT)) {
        source.offer(k.to_string());
    }
    device.set_selection(Some(&source));
    let end = Instant::now() + Duration::from_secs(secs);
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
                    fd: std::os::fd::AsRawFd::as_raw_fd(f),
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
        device.set_selection(None);
        let _ = queue.roundtrip(&mut state);
    }
    source.destroy();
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
}
