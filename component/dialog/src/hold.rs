//! `spark-dialog hold`: the screen held, for as long as this program's
//! input stays open. It takes the compositor's own idle inhibitor
//! (idle-inhibit-unstable-v1), the request a video player makes, so the
//! session's idle timers and the lock's do not fire while it runs, and start
//! again from zero when it ends. The inhibitor needs a surface the compositor
//! counts: one transparent pixel on the background layer, which draws nothing
//! a person sees and takes no input. The session's screen saver service
//! (lib/screen_hold.py) starts it at the first hold and closes its input at
//! the last; if that service ends, the input closes with it. A hold never
//! outlives what keeps it.

use smithay_client_toolkit::reexports::protocols::wp::idle_inhibit::zv1::client::zwp_idle_inhibit_manager_v1::ZwpIdleInhibitManagerV1;
use smithay_client_toolkit::reexports::protocols::wp::idle_inhibit::zv1::client::zwp_idle_inhibitor_v1::ZwpIdleInhibitorV1;
use smithay_client_toolkit::reexports::protocols_wlr::layer_shell::v1::client::zwlr_layer_shell_v1::{Layer, ZwlrLayerShellV1};
use smithay_client_toolkit::reexports::protocols_wlr::layer_shell::v1::client::zwlr_layer_surface_v1::{self, ZwlrLayerSurfaceV1};
use std::io::Read;
use std::os::fd::{AsFd, FromRawFd, OwnedFd};
use wayland_client::globals::{registry_queue_init, GlobalListContents};
use wayland_client::protocol::wl_buffer::WlBuffer;
use wayland_client::protocol::wl_compositor::WlCompositor;
use wayland_client::protocol::wl_region::WlRegion;
use wayland_client::protocol::wl_registry::WlRegistry;
use wayland_client::protocol::wl_shm::{self, WlShm};
use wayland_client::protocol::wl_shm_pool::WlShmPool;
use wayland_client::protocol::wl_surface::WlSurface;
use wayland_client::{delegate_noop, Connection, Dispatch, QueueHandle};

const USAGE: &str = "spark-dialog hold -- the screen held while this program's input stays open

  spark-dialog hold < INPUT

Takes the compositor's idle inhibitor on a surface nobody sees, so the idle
screen and the lock do not come up; ends when its input closes or the
compositor does. Exit 3: the compositor lacks the layer shell or the idle
inhibitor.
";

/// The one pixel's bytes: ARGB, all zero, so nothing is drawn.
const PIXEL: i32 = 4;

struct Hold {
    surface: WlSurface,
    shm: WlShm,
    manager: ZwpIdleInhibitManagerV1,
    /// The pixel, once the compositor has said the surface's size.
    buffer: Option<WlBuffer>,
    /// What holds the screen: kept for as long as this program runs.
    inhibitor: Option<ZwpIdleInhibitorV1>,
}

impl Dispatch<WlRegistry, GlobalListContents> for Hold {
    fn event(_: &mut Self, _: &WlRegistry, _: wayland_client::protocol::wl_registry::Event, _: &GlobalListContents, _: &Connection, _: &QueueHandle<Self>) {}
}

delegate_noop!(Hold: WlCompositor);
delegate_noop!(Hold: WlRegion);
delegate_noop!(Hold: ignore WlSurface);
delegate_noop!(Hold: ignore WlShm);
delegate_noop!(Hold: WlShmPool);
delegate_noop!(Hold: ignore WlBuffer);
delegate_noop!(Hold: ZwlrLayerShellV1);
delegate_noop!(Hold: ZwpIdleInhibitManagerV1);
delegate_noop!(Hold: ZwpIdleInhibitorV1);

impl Dispatch<ZwlrLayerSurfaceV1, ()> for Hold {
    fn event(s: &mut Self, layer: &ZwlrLayerSurfaceV1, e: zwlr_layer_surface_v1::Event, _: &(), _: &Connection, qh: &QueueHandle<Self>) {
        match e {
            zwlr_layer_surface_v1::Event::Configure { serial, .. } => {
                layer.ack_configure(serial);
                if s.buffer.is_none() {
                    let Some(fd) = pixel() else {
                        eprintln!("spark-dialog hold -- no memory for one pixel");
                        std::process::exit(1);
                    };
                    let pool = s.shm.create_pool(fd.as_fd(), PIXEL, qh, ());
                    let buffer = pool.create_buffer(0, 1, 1, PIXEL, wl_shm::Format::Argb8888, qh, ());
                    pool.destroy();
                    s.surface.attach(Some(&buffer), 0, 0);
                    s.buffer = Some(buffer);
                }
                s.surface.commit();
                if s.inhibitor.is_none() {
                    s.inhibitor = Some(s.manager.create_inhibitor(&s.surface, qh, ()));
                }
            }
            zwlr_layer_surface_v1::Event::Closed => std::process::exit(0),
            _ => {}
        }
    }
}

/// A file of one transparent pixel, in memory alone.
fn pixel() -> Option<OwnedFd> {
    // SAFETY: memfd_create returns a new descriptor or -1; a valid one is owned here and by nothing else.
    let fd = unsafe { libc::memfd_create(c"spark-shell-hold".as_ptr(), libc::MFD_CLOEXEC) };
    if fd < 0 {
        return None;
    }
    // SAFETY: fd is the descriptor just made.
    let fd = unsafe { OwnedFd::from_raw_fd(fd) };
    // SAFETY: ftruncate on a descriptor this function owns.
    if unsafe { libc::ftruncate(std::os::fd::AsRawFd::as_raw_fd(&fd), PIXEL as libc::off_t) } != 0 {
        return None;
    }
    Some(fd)
}

pub fn main() -> ! {
    if std::env::args().nth(2).is_some() {
        print!("{USAGE}");
        std::process::exit(if matches!(std::env::args().nth(2).as_deref(), Some("-h" | "--help")) {
            0
        } else {
            2
        });
    }
    if !wayland_sys::client::is_lib_available() {
        eprintln!("spark-dialog hold -- libwayland-client.so.0 is missing");
        std::process::exit(3);
    }
    let conn = match Connection::connect_to_env() {
        Ok(c) => c,
        Err(e) => {
            eprintln!("spark-dialog hold -- no Wayland display: {e}");
            std::process::exit(3);
        }
    };
    let Ok((globals, mut queue)) = registry_queue_init::<Hold>(&conn) else {
        eprintln!("spark-dialog hold -- the compositor's globals could not be read");
        std::process::exit(3);
    };
    let qh = queue.handle();
    let (Ok(compositor), Ok(shm), Ok(shell), Ok(manager)) = (
        globals.bind::<WlCompositor, _, _>(&qh, 1..=4, ()),
        globals.bind::<WlShm, _, _>(&qh, 1..=1, ()),
        globals.bind::<ZwlrLayerShellV1, _, _>(&qh, 1..=1, ()),
        globals.bind::<ZwpIdleInhibitManagerV1, _, _>(&qh, 1..=1, ()),
    ) else {
        eprintln!("spark-dialog hold -- the compositor lacks the layer shell (zwlr_layer_shell_v1) or the idle inhibitor (idle-inhibit-unstable-v1)");
        std::process::exit(3);
    };
    let surface = compositor.create_surface(&qh, ());
    let layer = shell.get_layer_surface(&surface, None, Layer::Background, "spark-shell-hold".to_string(), &qh, ());
    layer.set_size(1, 1);
    // no input: an empty region, so a click or a touch on that pixel goes to what is under it
    let nothing = compositor.create_region(&qh, ());
    surface.set_input_region(Some(&nothing));
    nothing.destroy();
    surface.commit();
    let mut state = Hold {
        surface,
        shm,
        manager,
        buffer: None,
        inhibitor: None,
    };
    // the input closing is the end of the hold: whoever keeps it open has let go, or is gone
    std::thread::spawn(|| {
        let mut sink = [0u8; 256];
        let mut input = std::io::stdin();
        while matches!(input.read(&mut sink), Ok(n) if n > 0) {}
        std::process::exit(0);
    });
    loop {
        if let Err(e) = queue.blocking_dispatch(&mut state) {
            eprintln!("spark-dialog hold -- the compositor is gone: {e}");
            std::process::exit(0);
        }
    }
}
