//! A non-interactive keyboard layer on the focused output. In the default bottom dock, its
//! exclusive zone shrinking the windows above it, never taking the keyboard's focus from them. A press goes to
//! the compositor as a key of the virtual keyboard, whose keymap (`super::keymap`) is handed over before the
//! first key. Nothing typed is kept. It ends on hide, on TERM, or when the compositor goes; its pid file goes too.

use super::move_panel::{Controls, Drag, Screen};
use super::{focus_of, focused_in, hit, into_words, keymap, sizing_of, Board, Cap, Look, Out, Sym, STRIP};
use crate::paint::{Canvas, Font, Lib, Rgb, LEGEND};
use crate::sway;
use smithay_client_toolkit::compositor::{CompositorHandler, CompositorState, FrameCallbackData, Region};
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
use spark_keyboard::standard::{Control, GAP};
use spark_theme::lang::tr;
use spark_theme::placement::{Place, Rect};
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
    band: Rgb,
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
            band: color("BAR_KEYBOARD_BAND", "333333"),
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

#[derive(Clone, Copy, PartialEq)]
enum Contact {
    Mouse,
    Touch(i32),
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
    band: bool,
    board: Board,
    output: Option<WlOutput>,
    screen: Screen,
    place: Place,
    path: String,
    contact: Option<Contact>,
    drag: Option<Drag>,
    preview: Option<(LayerSurface, bool)>,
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
            band: std::env::var("KEYBOARD_BAND").as_deref() != Ok("off"),
            board: Board::default(),
            output: None,
            screen: Screen::default(),
            place: Place::default(),
            path: String::new(),
            contact: None,
            drag: None,
            preview: None,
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

    fn down(&mut self, contact: Contact, at: (f64, f64)) {
        if self.stop || self.contact.is_some() || self.caps.is_empty() {
            return;
        }
        let controls = Controls::new(&self.caps);
        let handle = controls.handle(self.place, self.band);
        if let Some(drag) = Drag::start(self.screen, self.place, handle, at) {
            self.cancel();
            self.contact = Some(contact);
            self.drag = Some(drag);
            return;
        }
        if controls.toggle.has(at.0, at.1) {
            self.move_to(self.screen.toggle(self.place));
            return;
        }
        let Some(i) = hit(&self.caps, at.0, at.1) else { return };
        if self.board.keys != Default::default() && !self.same_target() {
            self.cancel();
            return;
        }
        self.contact = Some(contact);
        self.held = Some(i);
        match self.board.press(self.caps[i].act) {
            Some(Out::Send { sym, mods }) => self.send(sym, mods),
            Some(Out::Hide) => {
                self.cancel();
                self.stop = true;
            }
            None => {}
        }
        self.dirty = true;
    }

    fn motion(&mut self, contact: Contact, at: (f64, f64)) {
        if self.contact != Some(contact) {
            return;
        }
        if let Some(drag) = &mut self.drag {
            drag.motion(self.screen, at);
            if drag.preview.is_some() {
                self.show_preview();
            }
        } else if hit(&self.caps, at.0, at.1) != self.held {
            self.cancel();
        }
    }

    fn up(&mut self, contact: Contact) {
        if self.contact != Some(contact) {
            return;
        }
        self.contact = None;
        self.held = None;
        self.board.release();
        self.preview = None;
        if let Some(place) = self.drag.take().and_then(|d| d.preview) {
            self.move_to(place);
        }
        self.dirty = true;
    }

    fn cancel(&mut self) {
        self.board.cancel();
        self.contact = None;
        self.held = None;
        self.drag = None;
        self.preview = None;
        self.dirty = true;
    }

    // The focus stream and Wayland have separate queues. Check before reusing any held input.
    fn same_target(&self) -> bool {
        !self.board.focus_unseen
            && sway::Ipc::connect()
                .ok()
                .and_then(|mut i| i.tree().ok())
                .and_then(|tree| focused_in(&tree))
                .is_some_and(|t| t.id == self.board.target.id)
    }

    fn pulse(&mut self) {
        if let Some(sym) = self.board.repeat.as_mut().and_then(|r| r.due(Instant::now())) {
            if self.same_target() {
                self.send(sym, 0);
            } else {
                self.cancel();
            }
        }
    }

    fn drop_layer(&mut self) {
        self.cancel();
        self.caps.clear();
        (self.layer, self.size, self.waiting, self.due) = (None, None, false, false);
    }

    fn move_to(&mut self, place: Place) {
        self.drop_layer();
        self.place = self.screen.restore(place);
        let _ = store(&format!("{}.moved", self.path), "1");
        self.remember();
    }

    fn remember(&self) {
        let _ = store(&format!("{}.place", self.path), &self.place.words());
    }

    fn reflow(&mut self) {
        self.drop_layer();
        self.output = None;
        self.screen = Screen::default();
    }

    fn fit(&mut self) {
        if self.layer.is_some() || self.outputs.outputs().next().is_none() {
            return;
        }
        if self.screen.area.w == 0 {
            let Some((output, screen)) = self.screen() else { return };
            self.output = output;
            self.screen = screen;
            let valid = screen.restore(self.place);
            if self.place != valid {
                self.place = valid;
                self.remember();
            }
        }
        let (r, sizing) = self.screen.layout(self.place);
        self.board.sizing = sizing;
        let surface = self.compositor.create_surface(&self.qh);
        let layer = self
            .layer_shell
            .create_layer_surface(&self.qh, surface, Layer::Top, Some(NAMESPACE), self.output.as_ref());
        if self.place == Place::default() {
            layer.set_anchor(Anchor::BOTTOM | Anchor::LEFT | Anchor::RIGHT);
            layer.set_size(0, r.h as u32);
            layer.set_exclusive_zone(r.h);
        } else {
            place_layer(&layer, r);
        }
        layer.set_keyboard_interactivity(KeyboardInteractivity::None);
        layer.commit();
        self.layer = Some(layer);
    }

    /// Sway's rect is logical, after scale and transform. Account for the bar before snapping.
    fn screen(&self) -> Option<(Option<WlOutput>, Screen)> {
        let mut ipc = sway::Ipc::connect().ok()?;
        let outputs = ipc.request(sway::GET_OUTPUTS, "").ok()?;
        let out = outputs.as_array()?.iter().find(|o| o["focused"] == true)?;
        let name = out["name"].as_str()?;
        let output = self
            .outputs
            .outputs()
            .find(|o| self.outputs.info(o).and_then(|i| i.name).as_deref() == Some(name));
        let rect = &out["rect"];
        let w = rect["width"].as_i64()? as i32;
        let h = rect["height"].as_i64()? as i32;
        // Sway has already applied all exclusive zones to this output's workspace.
        // Use its logical rectangle for both the preview and the committed surface.
        let area = ipc
            .workspaces()
            .ok()
            .and_then(|all| {
                let ws = &all.as_array()?.iter().find(|ws| ws["output"] == name && ws["visible"] == true)?["rect"];
                let x = (ws["x"].as_i64()? - rect["x"].as_i64()?) as i32;
                let y = (ws["y"].as_i64()? - rect["y"].as_i64()?) as i32;
                let width = ws["width"].as_i64()? as i32;
                let height = ws["height"].as_i64()? as i32;
                (x >= 0 && y >= 0 && width > 0 && height > 0 && width <= w - x && height <= h - y).then_some(Rect::new(x, y, width, height))
            })
            .unwrap_or(Rect::new(0, 0, w, h));
        Some((
            output,
            Screen {
                area,
                sizing: sizing_of(out, &edid(name)),
            },
        ))
    }

    /// A separate, input-transparent outline. The real surface keeps the implicit grab until release.
    fn show_preview(&mut self) {
        let Some(place) = self.drag.as_ref().and_then(|d| d.preview) else { return };
        let (r, _) = self.screen.layout(place);
        if self.preview.is_none() {
            let Ok(region) = Region::new(&self.compositor) else { return };
            let surface = self.compositor.create_surface(&self.qh);
            surface.set_input_region(Some(region.wl_region()));
            let layer = self
                .layer_shell
                .create_layer_surface(&self.qh, surface, Layer::Overlay, Some("spark-keyboard-preview"), self.output.as_ref());
            layer.set_keyboard_interactivity(KeyboardInteractivity::None);
            self.preview = Some((layer, false));
        }
        let Some((layer, ready)) = &self.preview else { return };
        place_layer(layer, r);
        if *ready {
            let (w, h) = (r.w, r.h);
            let Ok((buf, data)) = self.pool.create_buffer(w, h, w * 4, wl_shm::Format::Argb8888) else {
                return;
            };
            data.fill(0);
            {
                let Some(c) = Canvas::new(&self.lib, &self.font, data, w, h, w * 4, 1.0) else {
                    return;
                };
                let ink = if place.edge().is_some() { self.colors.accent } else { self.colors.muted };
                let (w, h) = (w as f64, h as f64);
                c.fill(0.0, 0.0, w, h, ink, 0.18);
                for (x, y, a, b) in [(0.0, 0.0, w, 4.0), (0.0, h - 4.0, w, 4.0), (0.0, 0.0, 4.0, h), (w - 4.0, 0.0, 4.0, h)] {
                    c.fill(x, y, a, b, ink, 1.0);
                }
            }
            if buf.attach_to(layer.wl_surface()).is_ok() {
                layer.wl_surface().damage_buffer(0, 0, w, h);
            }
        }
        layer.commit();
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
            let controls = Controls::new(&self.caps);
            let title = controls.title;
            let band = self.band && self.place != Place::default();
            if band {
                let r = controls.handle(self.place, true);
                c.fill(r.x as f64, GAP, r.w as f64, STRIP - 2.0 * GAP, k.band, 1.0);
            }
            let ink = if band { k.fg } else { k.muted };
            c.text(title.x as f64, 0.0, title.w as f64, STRIP, &into_words(&self.board.target), ink, false, 1.0);
            let grip = controls.grip;
            for y in [STRIP / 2.0 - 5.0, STRIP / 2.0 + 2.0] {
                c.fill((grip.x + grip.w / 5) as f64, y, (grip.w * 3 / 5) as f64, 3.0, ink, 1.0);
            }
            let control = |x: f64, w: f64, icon: Control, name: &str| {
                c.fill(x, GAP, w, STRIP - 2.0 * GAP, k.lit, 1.0);
                let caption = (name.chars().count() as f64 * self.font.px * 0.64).ceil();
                let left = icon.icon(w, caption, |dx, dy, width, height| c.fill(x + dx, dy, width, height, k.accent, 1.0));
                if let Some(dx) = left {
                    c.glyph(x + dx, 0.0, caption, STRIP, name, k.fg, true, false, 0.0);
                }
            };
            let t = controls.toggle;
            let (icon, action) = if self.place == Place::default() {
                (Control::Float, tr("float"))
            } else {
                (Control::Redock, tr("redock"))
            };
            control(t.x as f64, t.w as f64, icon, &action);
            for (i, cap) in self.caps.iter().enumerate() {
                if cap.y < STRIP {
                    control(cap.x, cap.w, Control::Hide, &tr("hide"));
                    continue;
                }
                c.fill(cap.x, cap.y, cap.w, cap.h, k.lit, 1.0);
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
                legends(&c, cap, (self.font.px * LEGEND).ceil() + 2.0, k);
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
    for (text, right) in cap.legends(high) {
        let y = if right { cap.y + cap.h - high } else { cap.y };
        c.legend(cap.x + 4.0, y, cap.w - 8.0, high, text, if right { k.accent } else { k.muted }, right);
    }
}

fn place_layer(layer: &LayerSurface, r: Rect) {
    layer.set_anchor(Anchor::TOP | Anchor::LEFT);
    layer.set_size(r.w as u32, r.h as u32);
    layer.set_margin(r.y, 0, 0, r.x);
    layer.set_exclusive_zone(-1);
}

fn store(path: &str, value: &str) -> std::io::Result<()> {
    use std::os::unix::fs::OpenOptionsExt;
    let temp = format!("{path}.{}", std::process::id());
    let mut file = std::fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(&temp)?;
    let result = writeln!(file, "{value}").and_then(|_| std::fs::rename(&temp, path));
    if result.is_err() {
        let _ = std::fs::remove_file(temp);
    }
    result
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
            self.reflow();
        }
    }

    fn configure(&mut self, _: &Connection, _: &QueueHandle<Self>, layer: &LayerSurface, configure: LayerSurfaceConfigure, _: u32) {
        if let Some((ghost, ready)) = &mut self.preview {
            if ghost == layer {
                *ready = true;
                self.show_preview();
                return;
            }
        }
        if self.layer.as_ref() != Some(layer) {
            return;
        }
        let (w, h) = (configure.new_size.0 as i32, configure.new_size.1 as i32);
        let (r, _) = self.screen.layout(self.place);
        self.size = Some((if w > 0 { w } else { r.w }, if h > 0 { h.min(r.h) } else { r.h }));
        let bounds = if self.place == Place::default() {
            (0, 0)
        } else {
            (r.y - self.screen.area.y, r.h)
        };
        let _ = store(&format!("{}.bounds", self.path), &format!("{} {} {}", std::process::id(), bounds.0, bounds.1));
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

    fn update_output(&mut self, _: &Connection, _: &QueueHandle<Self>, output: WlOutput) {
        if self.output.as_ref().is_none_or(|o| o == &output) {
            self.reflow();
        }
    }

    fn output_destroyed(&mut self, _: &Connection, _: &QueueHandle<Self>, output: WlOutput) {
        if self.output.as_ref().is_none_or(|o| o == &output) {
            self.reflow();
        }
    }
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
        self.cancel();
    }

    fn remove_seat(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlSeat) {
        self.cancel();
    }
}

impl PointerHandler for App {
    fn pointer_frame(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlPointer, events: &[PointerEvent]) {
        for ev in events {
            if !self.layer.as_ref().is_some_and(|l| *l.wl_surface() == ev.surface) {
                continue;
            }
            match ev.kind {
                PointerEventKind::Press { button: BTN_LEFT, .. } => self.down(Contact::Mouse, ev.position),
                PointerEventKind::Release { button: BTN_LEFT, .. } => self.up(Contact::Mouse),
                PointerEventKind::Motion { .. } => self.motion(Contact::Mouse, ev.position),
                PointerEventKind::Leave { .. } if self.contact == Some(Contact::Mouse) => self.cancel(),
                _ => {}
            }
        }
    }
}

impl TouchHandler for App {
    fn down(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, _: u32, surface: WlSurface, id: i32, position: (f64, f64)) {
        if self.layer.as_ref().is_some_and(|l| *l.wl_surface() == surface) {
            App::down(self, Contact::Touch(id), position);
        }
    }

    fn up(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, _: u32, id: i32) {
        App::up(self, Contact::Touch(id));
    }

    fn motion(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, id: i32, at: (f64, f64)) {
        App::motion(self, Contact::Touch(id), at);
    }

    fn shape(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: i32, _: f64, _: f64) {}

    fn orientation(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: i32, _: f64) {}

    fn cancel(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch) {
        App::cancel(self);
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
    let Ok(events) = sway::subscribe(&["window", "workspace"]) else {
        return false;
    };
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
                let Ok(said) = serde_json::from_slice::<serde_json::Value>(&body) else {
                    continue;
                };
                if (kind == sway::EVENT_WORKSPACE && said["change"] == "focus")
                    || (kind == sway::EVENT_WINDOW && said["change"] == "close" && said["container"]["id"] == app.board.target.id)
                {
                    app.cancel();
                    app.board.unfollowed();
                    if let Some(tree) = sway::Ipc::connect().ok().and_then(|mut i| i.tree().ok()) {
                        app.board.focus(focused_in(&tree).unwrap_or_default());
                    }
                } else if let Some(target) = focus_of(&said) {
                    if target.id != app.board.target.id {
                        app.cancel();
                    }
                    app.board.focus(target);
                    app.dirty = true;
                }
            }
            if !ended {
                return Ok(PostAction::Continue);
            }
            app.cancel();
            app.board.unfollowed();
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
    let signals = Signals::new(&[Signal::SIGTERM, Signal::SIGINT, Signal::SIGUSR1, Signal::SIGUSR2]).map_err(|e| format!("signals: {e}"))?;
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
    app.path = pidfile.to_owned();
    app.place = std::fs::read_to_string(format!("{pidfile}.place"))
        .ok()
        .and_then(|s| Place::parse(&s))
        .unwrap_or_default();
    let _pid = PidFile::hold(pidfile)?;
    WaylandSource::new(conn.clone(), queue)
        .insert(handle.clone())
        .map_err(|e| format!("event loop: {}", e.error))?;
    handle
        .insert_source(signals, |ev, &mut (), app: &mut App| match ev.signal() {
            Signal::SIGUSR1 | Signal::SIGUSR2 => {
                // Repaint in place. Replacing the layer would resize the focused window twice.
                app.band = ev.signal() == Signal::SIGUSR1;
                if app.place != Place::default() {
                    app.draw();
                }
            }
            _ => app.stop = true,
        })
        .map_err(|e| format!("event loop: {}", e.error))?;
    // the app it types into, as sway says the focus moves; none where no sway answers
    follow(&handle, &mut app.board, FOLLOW_AGAIN);
    // docked at once: the loop turns only after an event, and none may come until something moves (a Super+k that
    // showed nothing, #a5-touch-home)
    app.turn();
    let _ = conn.flush();
    let ran = loop {
        let wait = app.board.repeat.as_ref().map(|timer| timer.wait());
        if let Err(err) = event_loop.dispatch(wait, &mut app) {
            break Err(err);
        }
        if app.stop {
            break Ok(());
        }
        app.pulse();
        app.turn();
        let _ = conn.flush();
    };
    app.free();
    let _ = conn.flush();
    ran.map_err(|e| format!("the compositor is gone: {e}"))
}
