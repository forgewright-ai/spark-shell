//! The on-screen keyboard on the screen: one layer surface docked at the foot of the screen with the focus, its
//! exclusive zone shrinking the windows above it, never taking the keyboard's focus from them. A press goes to
//! the compositor as a key of the virtual keyboard, whose keymap (`super::keymap`) is handed over before the
//! first key. Nothing typed is kept. It ends on hide, on TERM, or when the compositor goes; its pid file goes too.

use super::{focus_of, focused_in, hit, into_words, keymap, line_box, sizing_of, Board, Cap, Look, Out, Sizing, Sym, STRIP};
use crate::paint::{Canvas, Font, Lib, Rgb, LEGEND};
use crate::sway;
use smithay_client_toolkit::compositor::{CompositorHandler, CompositorState, FrameCallbackData};
use smithay_client_toolkit::dispatch2::Dispatch2;
use smithay_client_toolkit::output::{OutputHandler, OutputState};
use smithay_client_toolkit::registry::{ProvidesRegistryState, RegistryState};
use smithay_client_toolkit::seat::pointer::{PointerEvent, PointerEventKind, PointerHandler};
use smithay_client_toolkit::seat::touch::TouchHandler;
use smithay_client_toolkit::seat::{Capability, SeatHandler, SeatState};
use smithay_client_toolkit::shell::wlr_layer::{Anchor, KeyboardInteractivity, Layer, LayerShell, LayerShellHandler, LayerSurface, LayerSurfaceConfigure};
use smithay_client_toolkit::shell::WaylandSurface;
use smithay_client_toolkit::shm::slot::SlotPool;
use smithay_client_toolkit::shm::{Shm, ShmHandler};
use smithay_client_toolkit::{delegate_dispatch2, delegate_registry, registry_handlers};
use std::io::Write;
use std::os::fd::{AsFd, AsRawFd, FromRawFd};
use std::time::Instant;
use wayland_client::globals::GlobalList;
use wayland_client::protocol::wl_output::{Transform, WlOutput};
use wayland_client::protocol::wl_pointer::WlPointer;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::protocol::wl_shm;
use wayland_client::protocol::wl_surface::WlSurface;
use wayland_client::protocol::wl_touch::WlTouch;
use wayland_client::{Connection, QueueHandle};
use wayland_protocols_misc::zwp_virtual_keyboard_v1::client::zwp_virtual_keyboard_manager_v1::{self, ZwpVirtualKeyboardManagerV1};
use wayland_protocols_misc::zwp_virtual_keyboard_v1::client::zwp_virtual_keyboard_v1::{self, ZwpVirtualKeyboardV1};

const NAMESPACE: &str = "spark-keyboard";
const BTN_LEFT: u32 = 0x110;
/// The keymap's format: xkb's text, version 1.
const XKB_V1: u32 = 1;
const PRESSED: u32 = 1;
const RELEASED: u32 = 0;

/// The colors and the face, spark-shell's, as the bar is given them (BAR_FG and the rest).
struct Colors {
    fg: Rgb,
    accent: Rgb,
    muted: Rgb,
    ground: Rgb,
    lit: Rgb,
}

impl Colors {
    fn from_env() -> Colors {
        let color = |k: &str, own: &str| {
            std::env::var(k)
                .ok()
                .and_then(|s| Rgb::hex(&s))
                .or_else(|| Rgb::hex(own))
                .unwrap_or(Rgb(0.5, 0.5, 0.5))
        };
        Colors {
            fg: color("BAR_FG", "aaaaaa"),
            accent: color("BAR_ACCENT", "5555ff"),
            muted: color("BAR_MUTED", "7f7f7f"),
            ground: color("BAR_GROUND", "1f1f1f"),
            lit: color("BAR_LIT", "333333"),
        }
    }
}

fn face() -> String {
    std::env::var("BAR_FONT")
        .ok()
        .map(|s| s.chars().filter(|c| !c.is_control()).take(120).collect::<String>())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "Monaspace Neon 12".into())
}

pub struct App {
    registry: RegistryState,
    outputs: OutputState,
    compositor: CompositorState,
    layer_shell: LayerShell,
    seats: SeatState,
    shm: Shm,
    pool: SlotPool,
    qh: QueueHandle<App>,
    lib: Lib,
    font: Font,
    colors: Colors,
    board: Board,
    /// The keys as the last frame drew them: a press is read against what the person sees.
    caps: Vec<Cap>,
    layer: Option<LayerSurface>,
    size: Option<(i32, i32)>,
    scale: i32,
    waiting: bool,
    due: bool,
    manager: ZwpVirtualKeyboardManagerV1,
    keys: Option<ZwpVirtualKeyboardV1>,
    pointer: Option<WlPointer>,
    touch: Option<WlTouch>,
    /// The key under a finger or the button, lit while it is down.
    held: Option<usize>,
    started: Instant,
    dirty: bool,
    stop: bool,
}

impl App {
    fn new(globals: &GlobalList, qh: &QueueHandle<App>, lib: Lib) -> Result<App, String> {
        let compositor = CompositorState::bind(globals, qh).map_err(|e| format!("the compositor has no wl_compositor: {e}"))?;
        let layer_shell = LayerShell::bind(globals, qh).map_err(|_| "the compositor has no layer shell (zwlr_layer_shell_v1)".to_string())?;
        let manager = globals
            .bind::<ZwpVirtualKeyboardManagerV1, _, _>(qh, 1..=1, NoEvents)
            .map_err(|_| "the compositor has no virtual keyboard (zwp_virtual_keyboard_manager_v1)".to_string())?;
        let shm = Shm::bind(globals, qh).map_err(|e| format!("the compositor has no wl_shm: {e}"))?;
        let pool = SlotPool::new(1 << 22, &shm).map_err(|e| format!("shared memory: {e}"))?;
        let font = Font::new(&lib, &face());
        Ok(App {
            registry: RegistryState::new(globals),
            outputs: OutputState::new(globals, qh),
            seats: SeatState::new(globals, qh),
            compositor,
            layer_shell,
            shm,
            pool,
            qh: qh.clone(),
            lib,
            font,
            colors: Colors::from_env(),
            board: Board::default(),
            caps: vec![],
            layer: None,
            size: None,
            scale: 1,
            waiting: false,
            due: false,
            manager,
            keys: None,
            pointer: None,
            touch: None,
            held: None,
            started: Instant::now(),
            dirty: true,
            stop: false,
        })
    }

    fn now(&self) -> u32 {
        self.started.elapsed().as_millis() as u32
    }

    /// The virtual keyboard on a seat, its keymap handed over at once: a key before a keymap ends the client.
    fn keys_on(&mut self, seat: &WlSeat) {
        if self.keys.is_some() {
            return;
        }
        let keys = self.manager.create_virtual_keyboard(seat, &self.qh, NoEvents);
        match hand_keymap(&keys) {
            Ok(()) => self.keys = Some(keys),
            Err(e) => {
                eprintln!("spark-bar keyboard: {e}");
                keys.destroy();
                self.stop = true;
            }
        }
    }

    /// One key down and up, with the held modifiers around it.
    fn send(&self, sym: Sym, mods: u32) {
        let (Some(keys), Some(code)) = (self.keys.as_ref(), sym.code()) else { return };
        let t = self.now();
        if mods != 0 {
            keys.modifiers(mods, 0, 0, 0);
        }
        keys.key(t, code, PRESSED);
        keys.key(t, code, RELEASED);
        if mods != 0 {
            keys.modifiers(0, 0, 0, 0);
        }
    }

    /// A finger or the button down at (x, y): the key there pressed, and lit until it lifts.
    fn down(&mut self, x: f64, y: f64) {
        let Some(i) = hit(&self.caps, x, y) else { return };
        self.held = Some(i);
        match self.board.press(self.caps[i].act) {
            Some(Out::Send { sym, mods }) => self.send(sym, mods),
            Some(Out::Hide) => self.stop = true,
            None => {}
        }
        self.dirty = true;
    }

    fn up(&mut self) {
        if self.held.take().is_some() {
            self.dirty = true;
        }
    }

    fn drop_layer(&mut self) {
        (self.layer, self.size, self.waiting, self.due, self.held) = (None, None, false, false, None);
    }

    /// The surface, made once a screen is there: docked at the foot of the screen with the focus, as wide as it and
    /// laid out for it, the windows shrunk above it, the keyboard's focus left with them. A screen that goes takes
    /// the surface with it, and the next is laid out for the screen with the focus then.
    fn fit(&mut self) {
        if self.layer.is_some() || self.outputs.outputs().next().is_none() {
            return;
        }
        let (output, sizing) = self.screen();
        self.board.sizing = sizing;
        let height = sizing.height().round() as u32;
        let surface = self.compositor.create_surface(&self.qh);
        let layer = self
            .layer_shell
            .create_layer_surface(&self.qh, surface, Layer::Top, Some(NAMESPACE), output.as_ref());
        layer.set_anchor(Anchor::BOTTOM | Anchor::LEFT | Anchor::RIGHT);
        layer.set_size(0, height);
        layer.set_exclusive_zone(height as i32);
        layer.set_keyboard_interactivity(KeyboardInteractivity::None);
        layer.commit();
        self.layer = Some(layer);
    }

    /// The screen with the focus, as Wayland has it, and the keyboard's sizing there from sway's word on it and its
    /// EDID. No screen and the default sizing where sway does not answer.
    fn screen(&self) -> (Option<WlOutput>, Sizing) {
        let outputs = sway::Ipc::connect().ok().and_then(|mut i| i.request(sway::GET_OUTPUTS, "").ok());
        let focused = outputs
            .as_ref()
            .and_then(|o| o.as_array())
            .and_then(|all| all.iter().find(|o| o["focused"] == true));
        let Some(out) = focused else {
            return (None, Sizing::default());
        };
        let name = out["name"].as_str().unwrap_or_default();
        let output = self
            .outputs
            .outputs()
            .find(|o| self.outputs.info(o).and_then(|i| i.name).as_deref() == Some(name));
        (output, sizing_of(out, &edid(name)))
    }

    fn turn(&mut self) {
        if !self.dirty {
            return;
        }
        self.dirty = false;
        self.fit();
        self.draw();
    }

    fn draw(&mut self) {
        let (Some(layer), Some((w, h))) = (self.layer.as_ref(), self.size) else {
            return;
        };
        if w <= 0 || h <= 0 {
            return;
        }
        if self.waiting {
            self.due = true;
            return;
        }
        let scale = self.scale.max(1);
        let (bw, bh) = (w * scale, h * scale);
        let Ok((buffer, data)) = self.pool.create_buffer(bw, bh, bw * 4, wl_shm::Format::Argb8888) else {
            eprintln!("spark-bar keyboard: no shared memory for a frame");
            return;
        };
        self.caps = self.board.caps(w as f64);
        {
            let Some(c) = Canvas::new(&self.lib, &self.font, data, bw, bh, bw * 4, scale as f64) else {
                return;
            };
            let k = &self.colors;
            c.fill(0.0, 0.0, w as f64, h as f64, k.ground, 1.0);
            let (lx, lw) = line_box(&self.caps);
            c.text(lx, 0.0, lw, STRIP, &into_words(&self.board.target), k.muted, false, 1.0);
            for (i, cap) in self.caps.iter().enumerate() {
                let in_line = cap.y < STRIP;
                if !in_line {
                    c.fill(cap.x, cap.y, cap.w, cap.h, k.lit, 1.0);
                }
                if self.held == Some(i) {
                    c.fill(cap.x, cap.y, cap.w, cap.h, k.accent, 0.35);
                }
                let (ink, bold) = match cap.look {
                    Look::Char => (k.fg, false),
                    // a word on a key (esc, tab, space) in the text's own ink, as a letter: muted it could not be read
                    // on the key's fill under a dark theme (purple's line 93); the small second legends keep the muted
                    Look::Word => (k.fg, false),
                    Look::Action | Look::On => (k.accent, true),
                };
                c.glyph(cap.x, cap.y, cap.w, cap.h, cap.label, ink, bold, false, 0.0);
                if !in_line {
                    legends(&c, cap, (self.font.px * LEGEND).ceil() + 2.0, k);
                }
            }
        }
        let surface = layer.wl_surface();
        surface.set_buffer_scale(scale);
        if buffer.attach_to(surface).is_ok() {
            surface.damage_buffer(0, 0, bw, bh);
            surface.frame(&self.qh, FrameCallbackData(surface.clone()));
            layer.commit();
            self.waiting = true;
        }
    }

    fn free(&mut self) {
        if let Some(keys) = self.keys.take() {
            keys.destroy();
        }
        self.drop_layer();
        self.font.free(&self.lib);
    }
}

/// A key's small legends, `high` tall: its shifted symbol at its top left, muted, and its fn job at its bottom
/// right, in the accent.
fn legends(c: &Canvas, cap: &Cap, high: f64, k: &Colors) {
    const INSET: f64 = 6.0;
    let w = cap.w - 2.0 * INSET;
    if !cap.corner.is_empty() {
        c.legend(cap.x + INSET, cap.y + 3.0, w, high, cap.corner, k.muted, false);
    }
    if let Some(second) = cap.second {
        c.legend(cap.x + INSET, cap.y + cap.h - high - 3.0, w, high, second, k.accent, true);
    }
}

/// A screen's EDID, as the kernel has it for the connector sway names (card0-DP-3 for DP-3); none where it has none.
/// Of two cards with a connector of that name, the one with the screen connected: the other's EDID is empty.
fn edid(output: &str) -> Vec<u8> {
    let Ok(cards) = std::fs::read_dir("/sys/class/drm") else {
        return Vec::new();
    };
    let named = |n: &str| n.starts_with("card") && n.ends_with(&format!("-{output}"));
    let connected = |dir: &std::path::Path| std::fs::read_to_string(dir.join("status")).is_ok_and(|s| s.trim() == "connected");
    cards
        .flatten()
        .filter(|e| e.file_name().to_str().is_some_and(named) && connected(&e.path()))
        .find_map(|e| std::fs::read(e.path().join("edid")).ok().filter(|b| !b.is_empty()))
        .unwrap_or_default()
}

/// The keymap in a sealed memory file the compositor maps, with xkb's closing nul.
fn hand_keymap(keys: &ZwpVirtualKeyboardV1) -> Result<(), String> {
    let mut text = keymap().into_bytes();
    text.push(0);
    let fd = unsafe { libc::memfd_create(c"spark-keyboard-keymap".as_ptr(), libc::MFD_CLOEXEC | libc::MFD_ALLOW_SEALING) };
    if fd < 0 {
        return Err(format!("no memory file for the keymap: {}", std::io::Error::last_os_error()));
    }
    let mut file = unsafe { std::fs::File::from_raw_fd(fd) };
    file.write_all(&text).map_err(|e| format!("the keymap: {e}"))?;
    // sealed before it is handed over: no one, this process included, can change or resize it after
    let seals = libc::F_SEAL_SHRINK | libc::F_SEAL_GROW | libc::F_SEAL_WRITE | libc::F_SEAL_SEAL;
    if unsafe { libc::fcntl(file.as_raw_fd(), libc::F_ADD_SEALS, seals) } < 0 {
        return Err(format!("the keymap's seals: {}", std::io::Error::last_os_error()));
    }
    keys.keymap(XKB_V1, file.as_fd(), text.len() as u32);
    Ok(())
}

impl LayerShellHandler for App {
    fn closed(&mut self, _: &Connection, _: &QueueHandle<Self>, layer: &LayerSurface) {
        // its screen went: the next turn docks it on the screen with the focus now
        if self.layer.as_ref() == Some(layer) {
            self.drop_layer();
            self.dirty = true;
        }
    }

    fn configure(&mut self, _: &Connection, _: &QueueHandle<Self>, layer: &LayerSurface, configure: LayerSurfaceConfigure, _: u32) {
        if self.layer.as_ref() != Some(layer) {
            return;
        }
        let (w, h) = (configure.new_size.0 as i32, configure.new_size.1 as i32);
        self.size = Some((w, if h > 0 { h } else { self.board.sizing.height().round() as i32 }));
        self.dirty = true;
    }
}

impl CompositorHandler for App {
    fn scale_factor_changed(&mut self, _: &Connection, _: &QueueHandle<Self>, surface: &WlSurface, factor: i32) {
        if self.layer.as_ref().is_some_and(|l| l.wl_surface() == surface) && self.scale != factor.max(1) {
            self.scale = factor.max(1);
            self.dirty = true;
        }
    }

    fn transform_changed(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlSurface, _: Transform) {}

    fn frame(&mut self, _: &Connection, _: &QueueHandle<Self>, surface: &WlSurface, _: u32) {
        if self.layer.as_ref().is_some_and(|l| l.wl_surface() == surface) {
            self.waiting = false;
            if std::mem::take(&mut self.due) {
                self.dirty = true;
            }
        }
    }

    fn surface_enter(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlSurface, _: &WlOutput) {}

    fn surface_leave(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlSurface, _: &WlOutput) {}
}

impl OutputHandler for App {
    fn output_state(&mut self) -> &mut OutputState {
        &mut self.outputs
    }

    fn new_output(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlOutput) {
        self.dirty = true;
    }

    fn update_output(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlOutput) {}

    fn output_destroyed(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlOutput) {}
}

impl SeatHandler for App {
    fn seat_state(&mut self) -> &mut SeatState {
        &mut self.seats
    }

    fn new_seat(&mut self, _: &Connection, _: &QueueHandle<Self>, seat: WlSeat) {
        self.keys_on(&seat);
    }

    fn new_capability(&mut self, _: &Connection, qh: &QueueHandle<Self>, seat: WlSeat, capability: Capability) {
        self.keys_on(&seat);
        if capability == Capability::Pointer && self.pointer.is_none() {
            self.pointer = self.seats.get_pointer(qh, &seat).ok();
        }
        if capability == Capability::Touch && self.touch.is_none() {
            self.touch = self.seats.get_touch(qh, &seat).ok();
        }
    }

    fn remove_capability(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlSeat, capability: Capability) {
        match capability {
            Capability::Pointer => self.pointer = None,
            Capability::Touch => self.touch = None,
            _ => {}
        }
        self.up();
    }

    fn remove_seat(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlSeat) {}
}

impl PointerHandler for App {
    fn pointer_frame(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlPointer, events: &[PointerEvent]) {
        for ev in events {
            if !self.layer.as_ref().is_some_and(|l| *l.wl_surface() == ev.surface) {
                continue;
            }
            match ev.kind {
                PointerEventKind::Press { button: BTN_LEFT, .. } => self.down(ev.position.0, ev.position.1),
                PointerEventKind::Release { button: BTN_LEFT, .. } | PointerEventKind::Leave { .. } => self.up(),
                _ => {}
            }
        }
    }
}

impl TouchHandler for App {
    fn down(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, _: u32, surface: WlSurface, _: i32, position: (f64, f64)) {
        if self.layer.as_ref().is_some_and(|l| *l.wl_surface() == surface) {
            App::down(self, position.0, position.1);
        }
    }

    fn up(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, _: u32, _: i32) {
        App::up(self);
    }

    fn motion(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, _: i32, _: (f64, f64)) {}

    fn shape(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: i32, _: f64, _: f64) {}

    fn orientation(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: i32, _: f64) {}

    fn cancel(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch) {
        App::up(self);
    }
}

impl ShmHandler for App {
    fn shm_state(&mut self) -> &mut Shm {
        &mut self.shm
    }
}

/// The virtual keyboard and its manager send no events.
struct NoEvents;

impl Dispatch2<ZwpVirtualKeyboardManagerV1, App> for NoEvents {
    fn event(&self, _: &mut App, _: &ZwpVirtualKeyboardManagerV1, _: zwp_virtual_keyboard_manager_v1::Event, _: &Connection, _: &QueueHandle<App>) {}
}

impl Dispatch2<ZwpVirtualKeyboardV1, App> for NoEvents {
    fn event(&self, _: &mut App, _: &ZwpVirtualKeyboardV1, _: zwp_virtual_keyboard_v1::Event, _: &Connection, _: &QueueHandle<App>) {}
}

impl ProvidesRegistryState for App {
    fn registry(&mut self) -> &mut RegistryState {
        &mut self.registry
    }
    registry_handlers![OutputState, SeatState];
}

delegate_registry!(App);
delegate_dispatch2!(App);

/// The pid file: this process's while it runs, gone when it ends, unless another's is there by then.
struct PidFile(std::path::PathBuf);

impl PidFile {
    fn hold(path: &str) -> Result<PidFile, String> {
        std::fs::write(path, format!("{}\n", std::process::id())).map_err(|e| format!("{path}: {e}"))?;
        Ok(PidFile(path.into()))
    }
}

impl Drop for PidFile {
    fn drop(&mut self) {
        if std::fs::read_to_string(&self.0).is_ok_and(|s| s.trim() == std::process::id().to_string()) {
            let _ = std::fs::remove_file(&self.0);
        }
    }
}

/// How many times the focus is followed again after sway's events end: a sway that keeps ending them
/// is not asked forever.
const FOLLOW_AGAIN: u32 = 3;

/// Follows the focus: sway's window events first, then the window that has it now, so no move between
/// the two is missed. Where sway gives no events the focus is unseen, and Ctrl and Alt are not held.
fn follow(handle: &calloop::LoopHandle<'static, App>, board: &mut Board, again: u32) {
    if !follow_focus(handle, again) {
        board.focus_unseen = true;
        return;
    }
    board.focus_unseen = false;
    if let Some(tree) = sway::Ipc::connect().ok().and_then(|mut i| i.tree().ok()) {
        board.focus(focused_in(&tree).unwrap_or_default());
    }
}

/// Sway's window events move the target as the focus moves. When they end, Ctrl and Alt are let go
/// at once, and the focus is followed again, `again` more times at most. False where sway gives none.
fn follow_focus(handle: &calloop::LoopHandle<'static, App>, again: u32) -> bool {
    use calloop::generic::Generic;
    use calloop::{Interest, Mode, PostAction};
    use std::io::Read;
    let Ok(events) = sway::subscribe(&["window"]) else { return false };
    let mut buf: Vec<u8> = Vec::new();
    let next = handle.clone();
    handle
        .insert_source(Generic::new(events, Interest::READ, Mode::Level), move |_, s, app: &mut App| {
            let mut chunk = [0u8; 8192];
            let ended = loop {
                match unsafe { s.get_mut() }.read(&mut chunk) {
                    Ok(0) => break true,
                    Ok(n) => buf.extend_from_slice(&chunk[..n]),
                    Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => break false,
                    Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
                    Err(_) => break true,
                }
            };
            for (kind, body) in sway::split(&mut buf) {
                let said = (kind == sway::EVENT_WINDOW).then(|| serde_json::from_slice(&body).ok()).flatten();
                if let Some(target) = said.as_ref().and_then(focus_of) {
                    app.board.focus(target);
                    app.dirty = true;
                }
            }
            if !ended {
                return Ok(PostAction::Continue);
            }
            app.board.unfollowed();
            app.dirty = true;
            if again > 0 {
                follow(&next, &mut app.board, again - 1);
            } else {
                app.board.focus_unseen = true;
            }
            Ok(PostAction::Remove)
        })
        .is_ok()
}

/// The keyboard runs until hide, a signal, or the compositor's end. `pidfile` names it to spark-shell.
pub fn run(pidfile: &str) -> Result<(), String> {
    use calloop::signals::{Signal, Signals};
    use calloop::EventLoop;
    use smithay_client_toolkit::reexports::calloop_wayland_source::WaylandSource;
    use wayland_client::globals::registry_queue_init;
    use wayland_client::ConnectError;

    // its own name in the process list: a second spark-bar there reads as two bars
    unsafe { libc::prctl(libc::PR_SET_NAME, c"spark-keyboard".as_ptr()) };
    let signals = Signals::new(&[Signal::SIGTERM, Signal::SIGINT]).map_err(|e| format!("signals: {e}"))?;
    if !wayland_sys::client::is_lib_available() {
        return Err("libwayland-client.so.0 is missing (Wayland's client library)".into());
    }
    let lib = Lib::open()?;
    let conn = Connection::connect_to_env().map_err(|e| match e {
        ConnectError::NoWaylandLib => "libwayland-client.so.0 is missing (Wayland's client library)".to_string(),
        ConnectError::NoCompositor => "no Wayland compositor here (WAYLAND_DISPLAY)".to_string(),
        ConnectError::InvalidFd => "WAYLAND_SOCKET is not a socket".to_string(),
    })?;
    let (globals, mut queue) = registry_queue_init::<App>(&conn).map_err(|e| format!("the compositor's globals: {e}"))?;
    let mut event_loop: EventLoop<'static, App> = EventLoop::try_new().map_err(|e| format!("event loop: {e}"))?;
    let handle = event_loop.handle();
    let mut app = App::new(&globals, &queue.handle(), lib)?;
    queue.roundtrip(&mut app).map_err(|e| format!("the compositor: {e}"))?;
    // a seat there at the start is bound and never announced (sctk calls new_seat for later ones), and a seat that
    // says no capability gives no new_capability: sway 1.9 with a virtual keyboard alone, Ubuntu 24.04's (red on #236).
    // A virtual keyboard needs no capability: it goes on the first seat there is
    if app.keys.is_none() {
        if let Some(seat) = app.seats.seats().next() {
            app.keys_on(&seat);
        }
    }
    if app.keys.is_none() {
        app.free();
        return Err("the compositor has no seat to type on".into());
    }
    let _pid = PidFile::hold(pidfile)?;
    WaylandSource::new(conn.clone(), queue)
        .insert(handle.clone())
        .map_err(|e| format!("event loop: {}", e.error))?;
    let stop = event_loop.get_signal();
    handle
        .insert_source(signals, |_, &mut (), app: &mut App| app.stop = true)
        .map_err(|e| format!("event loop: {}", e.error))?;
    // the app it types into, as sway says the focus moves; none where no sway answers
    follow(&handle, &mut app.board, FOLLOW_AGAIN);
    // docked at once: the loop turns only after an event, and none may come until something moves (a Super+k that
    // showed nothing, #a5-touch-home)
    app.turn();
    let _ = conn.flush();
    let ran = event_loop.run(None, &mut app, |app| {
        app.turn();
        if app.stop {
            stop.stop();
        }
    });
    app.free();
    let _ = conn.flush();
    ran.map_err(|e| format!("the compositor is gone: {e}"))
}
