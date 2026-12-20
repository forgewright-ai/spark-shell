//! The bar on the screens: a surface on the wlr layer shell's bottom layer on each output, where swaybar
//! docks, drawn with cairo and pango. It draws the frame the pure half says and hands the pointer and
//! the keys back to it: no value, no place and no tone is decided here. One thing moves by itself: a
//! level's number flows to its new digits. While one does, the bar draws on the surface's frame
//! callbacks; at rest it asks for none and does not wake. While a bar has the keys, a transparent surface
//! over the rest of each output takes the pointer there: what it does off the bar gives the keys back.
//! While a bar is dragged, a copy of it follows the pointer and a line at the screen's other edge shows where it
//! would land.

use crate::arrange::{self, Move};
use crate::bar::{self, Act, Astray, Draw, Edge, KeyAct, Layout, Levels, Metrics, Module, Off, Prefs, Press, Scene, Shown, Status, Tone, View, Workspace};
use crate::keys::Keyboard;
use crate::paint::{Canvas, Font, Lib, Rgb, Ruler};
use crate::status::{Feed, Said};
use crate::sway::Ipc;
use calloop::channel::Sender;
use calloop::timer::{TimeoutAction, Timer};
use calloop::LoopHandle;
use smithay_client_toolkit::compositor::{CompositorHandler, CompositorState, FrameCallbackData, Region};
use smithay_client_toolkit::dispatch2::Dispatch2;
use smithay_client_toolkit::output::{OutputHandler, OutputState};
use smithay_client_toolkit::reexports::protocols::wp::cursor_shape::v1::client::wp_cursor_shape_device_v1::{Shape as Cursor, WpCursorShapeDeviceV1};
use smithay_client_toolkit::reexports::protocols::wp::viewporter::client::wp_viewport::{self, WpViewport};
use smithay_client_toolkit::reexports::protocols::wp::viewporter::client::wp_viewporter::{self, WpViewporter};
use smithay_client_toolkit::registry::{ProvidesRegistryState, RegistryState};
use smithay_client_toolkit::seat::pointer::cursor_shape::CursorShapeManager;
use smithay_client_toolkit::seat::pointer::{PointerEvent, PointerEventKind, PointerHandler};
use smithay_client_toolkit::seat::touch::TouchHandler;
use smithay_client_toolkit::seat::{Capability, SeatHandler, SeatState};
use smithay_client_toolkit::shell::wlr_layer::{Anchor, KeyboardInteractivity, Layer, LayerShell, LayerShellHandler, LayerSurface, LayerSurfaceConfigure};
use smithay_client_toolkit::shell::WaylandSurface;
use smithay_client_toolkit::shm::slot::{Buffer, SlotPool};
use smithay_client_toolkit::shm::{Shm, ShmHandler};
use smithay_client_toolkit::{delegate_dispatch2, delegate_registry, registry_handlers};
use std::path::PathBuf;
use std::time::{Duration, Instant};
use wayland_client::globals::GlobalList;
use wayland_client::protocol::wl_keyboard::{self, KeyState, WlKeyboard};
use wayland_client::protocol::wl_output::{Transform, WlOutput};
use wayland_client::protocol::wl_pointer::WlPointer;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::protocol::wl_shm;
use wayland_client::protocol::wl_surface::WlSurface;
use wayland_client::{Connection, QueueHandle, WEnum};

/// The questions in a row sway may leave without an answer before the program ends and its keeper starts it again.
const MISSES: u32 = 10;

/// The layer shell namespace: what sway's rules and tools call the surface.
const NAMESPACE: &str = "spark-bar";
/// The namespace of the line that shows where a dragged bar would land.
const GUIDE_NAMESPACE: &str = "spark-bar-guide";
/// The namespace of the copy of a dragged bar that follows the pointer.
const FOLLOW_NAMESPACE: &str = "spark-bar-drag";
const BTN_LEFT: u32 = 0x110;
const BTN_RIGHT: u32 = 0x111;
const BTN_MIDDLE: u32 = 0x112;
/// The pixels of scroll that make one wheel step: a notch of a wheel.
const WHEEL_STEP: f64 = 15.0;

/// The look, as spark-shell hands it over: in the environment at the start, then in each status line.
/// The palette's slots, the ground's alpha, the glyph family's gauge pair and whether the digits flow.
#[derive(Clone, PartialEq)]
pub struct Look {
    pub fg: Rgb,
    pub accent: Rgb,
    /// The dim tone.
    pub muted: Rgb,
    pub ground: Rgb,
    pub lit: Rgb,
    pub attention: Rgb,
    /// Red.
    pub alert: Rgb,
    /// What is written on the accent; none, and it is written in the ground's color.
    pub ink: Option<Rgb>,
    pub alpha: f64,
    pub full: String,
    pub light: String,
    pub motion: bool,
}

impl Look {
    /// This look with the slots a status line says over it: what the line leaves out or gets wrong stays.
    fn with(&self, said: &bar::Look) -> Look {
        let color = |said: Option<bar::Color>, own: Rgb| said.map_or(own, Rgb::of);
        Look {
            fg: color(said.fg, self.fg),
            accent: color(said.accent, self.accent),
            muted: color(said.muted, self.muted),
            ground: color(said.ground, self.ground),
            lit: color(said.lit, self.lit),
            attention: color(said.attention, self.attention),
            alert: color(said.alert, self.alert),
            ink: said.ink.map(Rgb::of).or(self.ink),
            alpha: said.alpha.unwrap_or(self.alpha),
            full: said.full.clone().unwrap_or_else(|| self.full.clone()),
            light: said.light.clone().unwrap_or_else(|| self.light.clone()),
            motion: said.motion.unwrap_or(self.motion),
        }
    }

    /// The color a tone is drawn in.
    fn color(&self, tone: Tone) -> Rgb {
        match tone {
            Tone::Text => self.fg,
            Tone::Dim => self.muted,
            Tone::Alert => self.alert,
            Tone::Attention => self.attention,
            Tone::Accent => self.accent,
            Tone::Ground => self.ground,
            Tone::Ink => self.ink.unwrap_or(self.ground),
            Tone::Lit => self.lit,
            Tone::Raised => self.muted.toward(self.fg, bar::RAISE),
        }
    }
}

/// What spark-shell says, read once at the start. Its look is the environment's: the bar's until a
/// status line says its own, and after it for every slot a line does not say.
pub struct Config {
    pub look: Look,
    /// BAR_FONT: a pango font.
    pub font: String,
    pub edge: Edge,
    pub prefs: Prefs,
    /// BAR_REST: the rest name; empty for none.
    pub rest: String,
    pub spark_shell: String,
    pub state_file: PathBuf,
}

/// The surface over an output, all but its bar, while a bar has the keys: transparent, on the top layer,
/// with no keyboard. One pixel, stretched over the output by its viewport.
struct Catcher {
    layer: LayerSurface,
    viewport: WpViewport,
    /// It was handed its size and is on the screen.
    usable: Option<(i32, i32)>,
}

impl Drop for Catcher {
    fn drop(&mut self) {
        self.viewport.destroy();
    }
}

/// An output and its bar.
struct Out {
    menu: Option<more::Menu>,
    output: WlOutput,
    name: String,
    scale: i32,
    /// It shows a rest workspace, as sway's list last said: it has no bar.
    rests: bool,
    layer: Option<LayerSurface>,
    /// The surface that holds the keyboard while this bar has the keys.
    keyer: Option<LayerSurface>,
    /// The surface that takes the pointer off the bar while a bar has the keys.
    catcher: Option<Catcher>,
    /// The bar's width as the compositor last told it; 0 before.
    width: i32,
    /// What the screen shows, for the pointer and the keys.
    layout: Layout,
    /// The target the keys are on, by its id: it stays through a new line.
    focus: Option<String>,
    hover: Option<usize>,
    /// A frame callback was asked of the bar's surface and has not come: the next frame of a number's flow.
    waiting: bool,
    /// A timer is set for the next step of a text that rolls on this bar.
    rolling: bool,
}

struct Ptr {
    /// The seat's pointer, kept while bound; none for a finger's own state (#a4-touch).
    _wl: Option<WlPointer>,
    device: Option<WpCursorShapeDeviceV1>,
    /// The serial of the pointer's last entry: a shape is set by it.
    serial: u32,
    /// The shape last asked for; none after an entry, before the first.
    cursor: Option<Cursor>,
    out: Option<usize>,
    pos: (f64, f64),
    /// The scroll not yet a whole wheel step.
    wheel: f64,
    /// The left button held on a bar's own ground, where no target is: the press that may become a drag.
    held: Option<Held>,
    /// The left button held on a module's part: a click when it is let go, a drag of the module once it moved.
    part: Option<Pressed>,
}

/// A press on a module's sign, number or text, or on a group's grip. Let go where it went down it is a click on that
/// part, by its id; on a grip it is nothing. Once the pointer has gone far enough it is a drag of the module, where a
/// person can move it, or of the grip's whole group.
struct Pressed {
    out: usize,
    at: (f64, f64),
    /// The part's id, and where in it the press fell.
    id: String,
    inside: (i32, i32),
    /// The module, when it is one a person can move: the time's group is the bar's own. On a grip, the group's first.
    module: Option<String>,
    /// The press is on the group's grip: it drags the whole group.
    group: bool,
    borrowed_keys: bool,
    drag: bool,
    /// What a drop now would move; none while everything would stand as it does.
    to: Option<Move>,
    /// What is drawn of the drag.
    drawn: bar::Dragged,
}

/// The order a bar drew at a drop, held until a line says it or `until`, in the bar's own milliseconds.
struct Hold {
    order: Vec<String>,
    until: u64,
}

/// A press on the bar's own ground: the bar it is on, where, and whether the pointer has gone far enough since
/// for it to be a drag of the bar.
struct Held {
    out: usize,
    at: (f64, f64),
    drag: bool,
    /// The line at the screen's other edge, while a drop now would stand the bar there. It is the press's own, so
    /// it goes with it however the press ends.
    guide: Option<LayerSurface>,
    guide_edge: Option<Edge>,
    /// The copy of the bar that follows the pointer while it is dragged, and the row its top stands at. The press's
    /// own too.
    copy: Option<(LayerSurface, i32)>,
    /// The compositor has answered the copy's first commit: a frame handed to it before that is a protocol
    /// error, and the compositor ends the bar for it.
    copy_ready: bool,
}

/// The layer shell's anchor for an edge of the screen.
fn anchor(edge: Edge) -> Anchor {
    match edge {
        Edge::Top => Anchor::TOP,
        Edge::Bottom => Anchor::BOTTOM,
        Edge::Left => Anchor::LEFT,
        Edge::Right => Anchor::RIGHT,
    }
}

fn landing(edge: Edge, pos: (f64, f64), screen: (i32, i32), m: &Metrics) -> Edge {
    let (w, h) = screen;
    let x = pos.0 as i32 + if edge == Edge::Right { w - m.thickness(edge) } else { 0 };
    let y = pos.1 as i32 + if edge == Edge::Bottom { h - m.height } else { 0 };
    if x.min(w - x) < y.min(h - y).min(w / 5) {
        if x < w / 2 {
            Edge::Left
        } else {
            Edge::Right
        }
    } else if y < h / 2 {
        Edge::Top
    } else {
        Edge::Bottom
    }
}
fn size_bar(layer: &LayerSurface, edge: Edge, m: &Metrics) {
    let thick = m.thickness(edge);
    let sides = if edge.side() {
        Anchor::TOP | Anchor::BOTTOM
    } else {
        Anchor::LEFT | Anchor::RIGHT
    };
    layer.set_anchor(anchor(edge) | sides);
    if edge.side() {
        layer.set_size(thick as u32, 0)
    } else {
        layer.set_size(0, thick as u32)
    }
    layer.set_exclusive_zone(thick);
}
mod more;
mod notifier;
pub use notifier::available as tray_available;
mod tray;
pub struct App {
    tray: tray::Tray,
    registry: RegistryState,
    outputs: OutputState,
    compositor: CompositorState,
    layer_shell: LayerShell,
    seats: SeatState,
    shm: Shm,
    pool: SlotPool,
    cursors: Option<CursorShapeManager>,
    /// The compositor's viewporter; without one there is no catcher, and Escape alone gives the keys back.
    viewporter: Option<WpViewporter>,
    qh: QueueHandle<App>,
    handle: LoopHandle<'static, App>,
    lib: Lib,
    font: Font,
    /// The font's name as pango takes it: BAR_FONT's, then a status line's.
    font_name: String,
    ruler: Ruler,
    m: Metrics,
    cfg: Config,
    /// The look in use: the environment's with the last line's over it.
    look: Look,
    ipc: Ipc,
    outs: Vec<Out>,
    /// The status as spark-shell last said it, and every output's workspaces as sway last listed them.
    status: Status,
    modules: Vec<Module>,
    /// The levels as they are drawn: the line's, or the hand's since.
    levels: Levels,
    /// The order drawn at a drop while no line has said it, and the last line that said another in that time.
    hold: Option<Hold>,
    late: Option<Vec<Module>>,
    /// Since when each module's text stands: a roll counts from there.
    rolls: crate::roll::Rolls,
    /// When the bar started: the time the numbers flow by is counted from it.
    started: Instant,
    workspaces: Vec<Workspace>,
    /// sway's binding mode; none in the default one.
    mode: Option<String>,
    /// The key that leaves that mode, from sway's config; none where the config names none.
    mode_exit: Option<String>,
    /// The status child, the count of children started, and how many ended in a row.
    feed: Option<Feed>,
    tx: Sender<Said>,
    gen: u64,
    failures: u32,
    /// The output whose bar has the keyboard.
    keys: Option<String>,
    /// The pointer off the bar since then.
    astray: Astray,
    pointer: Option<Ptr>,
    /// The seat's touch, bound by the bar itself (#a4-touch); the one finger it follows, the surface it went down on,
    /// and its own pointer state, kept apart from the mouse's so one press is never two.
    touch: Option<wayland_client::protocol::wl_touch::WlTouch>,
    finger: crate::touch::Finger,
    finger_on: Option<WlSurface>,
    finger_ptr: Option<Ptr>,
    keyboard: Option<WlKeyboard>,
    /// The keymap the compositor sent, read with libxkbcommon.
    kb: Keyboard,
    /// Whether home is minimized, as sway's tree last said: it waits on the menu with the pad's count.
    home_minimized: bool,
    /// The state file as last written.
    written: String,
    /// The keyboard as the bar has it (#a4-touch): whether the seat's is held, whether it is on a bar surface, and
    /// how many keymaps and pressed keys came; the state file's keyboard line, so a key that went unseen can be told
    /// from one that came and did not map.
    kb_trace: crate::touch::KeyboardTrace,
    /// The keys asked for and waiting for sway's keyboard on the keyer (bar::KeysEntry).
    keys_entry: bar::KeysEntry,
    /// When the keys were last asked for: their wait, to the keyer's enter, goes in the keyboard line.
    keys_asked_at: Option<Instant>,
    pub dirty: bool,
    pub stop: bool,
    /// The questions in a row sway did not answer.
    misses: u32,
    /// Why the bar ends when sway is gone: it ends with an error, and its keeper starts it again.
    pub failed: Option<String>,
}

impl App {
    #[allow(clippy::too_many_arguments)]
    pub fn new(
        globals: &GlobalList,
        qh: &QueueHandle<App>,
        handle: LoopHandle<'static, App>,
        lib: Lib,
        cfg: Config,
        ipc: Ipc,
        tx: Sender<Said>,
    ) -> Result<App, String> {
        let compositor = CompositorState::bind(globals, qh).map_err(|e| format!("the compositor has no wl_compositor: {e}"))?;
        let layer_shell = LayerShell::bind(globals, qh).map_err(|_| "the compositor has no layer shell (zwlr_layer_shell_v1)".to_string())?;
        let shm = Shm::bind(globals, qh).map_err(|e| format!("the compositor has no wl_shm: {e}"))?;
        let pool = SlotPool::new(1 << 20, &shm).map_err(|e| format!("shared memory: {e}"))?;
        let font = Font::new(&lib, &cfg.font);
        let ruler = Ruler::new(&lib);
        // one cell: the width of "0" in the bar's font
        let m = Metrics::for_text(font.px, ruler.width(&lib, &font, "0"));
        Ok(App {
            tray: tray::Tray::default(),
            registry: RegistryState::new(globals),
            outputs: OutputState::new(globals, qh),
            seats: SeatState::new(globals, qh),
            cursors: CursorShapeManager::bind(globals, qh).ok(),
            viewporter: globals.bind(qh, 1..=1, Viewed).ok(),
            compositor,
            layer_shell,
            shm,
            pool,
            qh: qh.clone(),
            handle,
            lib,
            font,
            font_name: cfg.font.clone(),
            ruler,
            m,
            look: cfg.look.clone(),
            cfg,
            ipc,
            outs: vec![],
            status: Status::Loading,
            modules: vec![],
            levels: Levels::default(),
            hold: None,
            late: None,
            rolls: crate::roll::Rolls::new(),
            started: Instant::now(),
            workspaces: vec![],
            mode: None,
            mode_exit: None,
            feed: None,
            tx,
            gen: 0,
            failures: 0,
            keys: None,
            astray: Astray::default(),
            pointer: None,
            touch: None,
            finger: crate::touch::Finger::default(),
            finger_on: None,
            finger_ptr: None,
            keyboard: None,
            kb: Keyboard::new(),
            home_minimized: false,
            written: String::new(),
            kb_trace: crate::touch::KeyboardTrace::default(),
            keys_entry: bar::KeysEntry::default(),
            keys_asked_at: None,
            dirty: true,
            stop: false,
            misses: 0,
            failed: None,
        })
    }

    /// `spark-shell bar status` started; when it cannot be, the status is broken and it is tried again later.
    pub fn start_status(&mut self) {
        self.gen += 1;
        match Feed::start(&self.cfg.spark_shell, self.gen, self.tx.clone()) {
            Ok(feed) => self.feed = Some(feed),
            Err(e) => {
                eprintln!("spark-bar: {}: {e}", self.cfg.spark_shell);
                self.status_broke();
            }
        }
    }

    /// The time, in milliseconds since the bar started.
    fn now(&self) -> u64 {
        self.started.elapsed().as_millis() as u64
    }

    /// What the status child said: a line replaces the last one; its end breaks the status. Only the
    /// running child is heard: one that ended may say its end twice (its exit and its stream's), and a
    /// line of its may still come after. A line's levels are the truth: one the hand set since is drawn
    /// as the line says, though the line itself is the same as the last.
    pub fn said(&mut self, said: Said) {
        let Some(lived) = self.feed.as_ref().map(Feed::lived) else { return };
        match said {
            Said::Line(gen, line) if gen == self.gen => {
                let Some((modules, look)) = bar::parse_refresh(&line) else { return };
                if bar::steady(lived.as_secs()) {
                    self.failures = 0;
                }
                self.set_look(self.cfg.look.with(&look));
                if let Some(font) = look.font.as_deref() {
                    self.set_font(font);
                }
                let moved = self.levels.said(&modules, self.now());
                // an order drawn at a drop stands until a line says it: a line made before the config was written
                // says the old one, and is kept aside, not drawn
                if let Some(hold) = self.hold.as_ref() {
                    if self.now() < hold.until && !arrange::agrees(&hold.order, &arrange::names(&modules)) {
                        self.late = Some(modules);
                        return;
                    }
                    (self.hold, self.late) = (None, None);
                }
                self.rolls.said(&modules, self.now());
                if self.status != Status::Ok || modules != self.modules || moved {
                    self.status = Status::Ok;
                    self.modules = modules;
                    self.relayout();
                }
            }
            Said::End(gen) if gen == self.gen => self.status_broke(),
            _ => {}
        }
    }

    /// A new look: every bar is drawn again in it.
    fn set_look(&mut self, look: Look) {
        if look == self.look {
            return;
        }
        self.look = look;
        self.dirty = true;
    }

    /// A new font from a status line: a theme's typeface or a text size worn at once, where the bar was started again
    /// for it and blinked out. A new height moves each bar's edge and the room it keeps the windows.
    fn set_font(&mut self, name: &str) {
        if name == self.font_name {
            return;
        }
        let font = Font::new(&self.lib, name);
        let m = Metrics::for_text(font.px, self.ruler.width(&self.lib, &font, "0"));
        std::mem::replace(&mut self.font, font).free(&self.lib);
        self.font_name = name.to_string();
        let taller = m.thickness(self.cfg.edge) != self.m.thickness(self.cfg.edge);
        self.m = m;
        if taller {
            for layer in self.outs.iter().filter_map(|o| o.layer.as_ref()) {
                size_bar(layer, self.cfg.edge, &self.m);
                layer.commit();
            }
        }
        self.relayout();
    }

    /// Whether home is minimized read again from sway's tree: at the start and after each event of home's window.
    pub fn read_home(&mut self) {
        let Ok(tree) = self.ipc.tree() else {
            self.missed(Some(App::read_home));
            return;
        };
        let minimized = bar::home_minimized(&tree);
        if minimized != self.home_minimized {
            self.home_minimized = minimized;
            self.relayout();
        }
    }

    /// The status child ended or never started: its group is told to end, the frame stays, a warning
    /// stands for the status, and the child is started again after 1 s, then 2, 4, up to 30.
    fn status_broke(&mut self) {
        if let Some(feed) = self.feed.take() {
            feed.end();
        }
        self.status = Status::Error;
        self.failures += 1;
        self.relayout();
        let wait = Duration::from_secs(bar::backoff(self.failures));
        let _ = self.handle.insert_source(Timer::from_duration(wait), |_, _, app: &mut App| {
            if app.feed.is_none() && !app.stop {
                app.start_status();
            }
            TimeoutAction::Drop
        });
    }

    /// A question sway did not answer: the bar stays as it stands, and what it asked is asked again in half a second.
    /// Too many in a row end it, and its keeper starts it again.
    fn missed(&mut self, again: Option<fn(&mut App)>) {
        self.misses += 1;
        if self.misses >= MISSES {
            self.failed = Some("sway does not answer".into());
            self.stop = true;
            return;
        }
        let Some(again) = again else { return };
        let _ = self
            .handle
            .insert_source(Timer::from_duration(Duration::from_millis(500)), move |_, _, app: &mut App| {
                if !app.stop {
                    again(app);
                }
                TimeoutAction::Drop
            });
    }

    /// sway's workspaces read again: at the start and after each workspace or output event.
    pub fn read_workspaces(&mut self) {
        let Ok(v) = self.ipc.workspaces() else {
            self.missed(Some(App::read_workspaces));
            return;
        };
        self.misses = 0;
        let workspaces = bar::workspaces(&v);
        if workspaces != self.workspaces {
            self.workspaces = workspaces;
            self.rest();
            self.relayout();
        }
    }

    /// The rest rule: an output that shows a rest workspace has nothing of the bar, no surface, no room
    /// kept, no pointer and no keys, and one that shows another workspace has its bar again. It is told
    /// from sway's list each time, so no bar is left hidden. The keys go back first when their bar rests.
    fn rest(&mut self) {
        let rests: Vec<bool> = self.outs.iter().map(|o| bar::resting(&self.cfg.rest, &self.workspaces, &o.name)).collect();
        let keyed = self.keys.as_deref().and_then(|k| self.outs.iter().position(|o| o.name == k));
        if keyed.is_some_and(|oi| rests[oi]) {
            self.keys_off();
        }
        for (oi, rests) in rests.into_iter().enumerate() {
            if rests == self.outs[oi].rests {
                continue;
            }
            self.outs[oi].rests = rests;
            if !rests {
                self.add_bar(oi);
                continue;
            }
            let o = &mut self.outs[oi];
            o.layer = None;
            o.width = 0;
            o.hover = None;
            o.waiting = false;
            if let Some(p) = self.pointer.as_mut().filter(|p| p.out == Some(oi)) {
                p.out = None;
                // a press held on this bar's ground, or on a part of it, is over with the bar: no guide stays on a
                // screen at rest
                (p.held, p.part) = (None, None);
            }
        }
        self.apply_catchers();
        // the keys wait for every catcher to show: one that rest took away may have been the last
        self.apply_keyers();
    }

    /// sway's binding mode read again: at the start and after each mode event.
    pub fn read_mode(&mut self) {
        let Ok(v) = self.ipc.binding_state() else {
            self.missed(Some(App::read_mode));
            return;
        };
        self.misses = 0;
        let mode = bar::mode(&v);
        if mode != self.mode {
            self.mode_exit = mode.as_deref().and_then(|name| bar::mode_exit(&self.ipc.config().ok()?, name));
            self.mode = mode;
            self.relayout();
        }
    }

    /// Every bar laid out again by the pure half, and the state file with them.
    fn relayout(&mut self) {
        let mode = self.mode.as_deref().map(|name| bar::mode_words(name, self.mode_exit.as_deref()));
        let primary = self
            .outs
            .iter()
            .position(|o| o.name == self.cfg.prefs.tray_output && o.width > 0)
            .or_else(|| self.outs.iter().position(|o| o.width > 0));
        for (oi, o) in self.outs.iter_mut().enumerate() {
            if o.width <= 0 {
                continue;
            }
            let scene = Scene {
                output: &o.name,
                width: o.width,
                edge: self.cfg.edge,
                status: self.status,
                modules: &self.modules,
                levels: &self.levels,
                workspaces: &self.workspaces,
                mode: mode.as_deref(),
                rest: &self.cfg.rest,
                home_minimized: self.home_minimized,
            };
            o.layout = self.tray.arrange(&scene, &self.cfg.prefs, &self.m, primary == Some(oi));
            // the pointer stays where it is: what is under it now
            o.hover = pressing(&self.pointer, &self.finger_ptr)
                .filter(|p| p.out == Some(oi))
                .and_then(|p| o.layout.hit(p.pos.0, p.pos.1));
            // the keys stay on their target; once the keyboard has come, on the first when it is gone: while
            // sway's keyboard is still waited for no target is picked, and a new layout in that wait (the mode's
            // line, a tick of the status) marked the first one here, so the bar said the keys were on with no
            // keyboard, a millisecond most times and now and then far longer, and a key typed then went elsewhere
            // (#203)
            if self.keys.as_deref() == Some(o.name.as_str()) && self.keys_entry.given() && o.focus.as_deref().and_then(|id| o.layout.find(id)).is_none() {
                o.focus = o.layout.targets.first().map(|t| t.id.clone());
            }
        }
        self.dirty = true;
        self.write_state();
    }

    /// The target the keys are on, on an output's bar.
    fn focus_on(&self, oi: usize) -> Option<usize> {
        let o = &self.outs[oi];
        if self.keys.as_deref() != Some(o.name.as_str()) {
            return None;
        }
        o.focus.as_deref().and_then(|id| o.layout.find(id))
    }

    /// The state file, written whole beside itself and moved into place; once a change.
    fn write_state(&mut self) {
        let resting: Vec<&str> = self.outs.iter().filter(|o| o.rests).map(|o| o.name.as_str()).collect();
        let bars: Vec<Shown> = (0..self.outs.len())
            .filter(|&oi| self.outs[oi].width > 0)
            .map(|oi| Shown {
                output: &self.outs[oi].name,
                scale: self.outs[oi].scale,
                layout: &self.outs[oi].layout,
                focus: self.focus_on(oi),
                hover: self.outs[oi].hover,
            })
            .collect();
        let mut text = bar::state_text(self.status, self.mode.as_deref(), &self.levels, &resting, &bars);
        text += &self.kb_trace.line(self.keyboard.is_some());
        if text == self.written {
            return;
        }
        let tmp = self.cfg.state_file.with_extension("new");
        if std::fs::write(&tmp, &text).is_ok() && std::fs::rename(&tmp, &self.cfg.state_file).is_ok() {
            self.written = text;
        }
    }

    /// An output's bar: on the bottom layer as swaybar's, along the edge from side to side, the windows
    /// kept off its height.
    fn add_bar(&mut self, oi: usize) {
        let surface = self.compositor.create_surface(&self.qh);
        let layer = self
            .layer_shell
            .create_layer_surface(&self.qh, surface, Layer::Bottom, Some(NAMESPACE), Some(&self.outs[oi].output));

        size_bar(&layer, self.cfg.edge, &self.m);
        layer.set_keyboard_interactivity(KeyboardInteractivity::None);
        layer.commit();
        self.outs[oi].layer = Some(layer);
    }

    /// While a bar has the keys, its output holds a surface of one transparent pixel on the top layer
    /// that takes the keyboard: sway gives the keyboard only to the top layers, and the bar stays on the
    /// bottom one. It takes no pointer and shows nothing. It comes once every catcher is on the screen:
    /// sway hands the pointer to a surface that just came only when the pointer next moves, or when
    /// another layer comes after it, and so a button with no move before it reaches the catcher too.
    fn apply_keyers(&mut self) {
        if self.keys.is_some() && self.outs.iter().any(|o| o.catcher.as_ref().is_some_and(|c| c.usable.is_none())) {
            return;
        }
        for oi in 0..self.outs.len() {
            let want = self.keys.as_deref() == Some(self.outs[oi].name.as_str());
            if !want {
                self.outs[oi].keyer = None;
                continue;
            }
            if self.outs[oi].keyer.is_some() {
                continue;
            }
            let surface = self.compositor.create_surface(&self.qh);
            let layer = self
                .layer_shell
                .create_layer_surface(&self.qh, surface, Layer::Top, Some(NAMESPACE), Some(&self.outs[oi].output));
            layer.set_anchor(Anchor::TOP | Anchor::LEFT);
            layer.set_size(1, 1);
            layer.set_exclusive_zone(0);
            layer.set_keyboard_interactivity(KeyboardInteractivity::Exclusive);
            if let Ok(region) = Region::new(&self.compositor) {
                layer.wl_surface().set_input_region(Some(region.wl_region()));
            }
            layer.commit();
            self.outs[oi].keyer = Some(layer);
        }
    }

    fn draw_keyer(&mut self, oi: usize) {
        let Some(l) = self.outs[oi].keyer.as_ref() else { return };
        let Ok((buffer, data)) = self.pool.create_buffer(1, 1, 4, wl_shm::Format::Argb8888) else {
            return;
        };
        data[..4].fill(0);
        let surface = l.wl_surface().clone();
        surface.set_buffer_scale(1);
        l.set_layer(Layer::Top);
        l.set_size(1, 1);
        if let Ok(region) = Region::new(&self.compositor) {
            surface.set_input_region(Some(region.wl_region()));
        }
        if buffer.attach_to(&surface).is_ok() {
            surface.damage_buffer(0, 0, 1, 1);
            l.commit();
        }
    }

    /// While a bar has the keys, every output that has a bar holds a catcher: a button on it, or the
    /// pointer's travel over it, gives the keys back as Escape does. It takes no pointer until its size is
    /// known. An output at rest holds none.
    fn apply_catchers(&mut self) {
        let Some(viewporter) = self.viewporter.clone() else { return };
        for oi in 0..self.outs.len() {
            if self.keys.is_none() || self.outs[oi].rests {
                self.outs[oi].catcher = None;
                continue;
            }
            if self.outs[oi].catcher.is_some() {
                continue;
            }
            let surface = self.compositor.create_surface(&self.qh);
            let viewport = viewporter.get_viewport(&surface, &self.qh, Viewed);
            let layer = self
                .layer_shell
                .create_layer_surface(&self.qh, surface, Layer::Top, Some(NAMESPACE), Some(&self.outs[oi].output));
            layer.set_anchor(Anchor::TOP | Anchor::BOTTOM | Anchor::LEFT | Anchor::RIGHT);
            layer.set_size(0, 0);
            // Follow the compositor's usable rectangle, excluding both bar and docked keyboard.
            layer.set_exclusive_zone(0);
            layer.set_keyboard_interactivity(KeyboardInteractivity::None);
            if let Ok(region) = Region::new(&self.compositor) {
                layer.wl_surface().set_input_region(Some(region.wl_region()));
            }
            layer.commit();
            self.outs[oi].catcher = Some(Catcher { layer, viewport, usable: None });
        }
    }

    /// A catcher handed its usable size: shown, and the keyboard taken once every one is. One that
    /// cannot be shown is none, and the keys do not wait for it.
    fn draw_catcher(&mut self, oi: usize, (w, h): (u32, u32)) {
        if !self.show_catcher(oi, w as i32, h as i32) {
            self.outs[oi].catcher = None;
        }
        self.apply_keyers();
        if self.outs[oi].menu.is_some() {
            self.dirty = true;
        }
    }

    /// A catcher on the screen at a size: it takes the pointer everywhere but on the bar, so a click on the
    /// bar still reaches the bar. False when it could not be shown.
    fn show_catcher(&mut self, oi: usize, w: i32, h: i32) -> bool {
        let Some(c) = self.outs[oi].catcher.as_mut() else { return true };
        if w <= 0 || h <= 0 {
            return false;
        }
        let Ok((buffer, data)) = self.pool.create_buffer(1, 1, 4, wl_shm::Format::Argb8888) else {
            return false;
        };
        data[..4].fill(0);
        let surface = c.layer.wl_surface();
        c.viewport.set_destination(w, h);
        surface.set_input_region(None);
        if buffer.attach_to(surface).is_err() {
            return false;
        }
        surface.damage_buffer(0, 0, 1, 1);
        c.layer.commit();
        c.usable = Some((w, h));
        true
    }

    /// The pointer on a catcher: off the bar while a bar has the keys.
    fn off_bar(&mut self, ev: &PointerEvent) {
        let (x, y) = ev.position;
        let what = match ev.kind {
            PointerEventKind::Enter { serial } => {
                if let Some(d) = self.pointer.as_ref().and_then(|p| p.device.as_ref()) {
                    d.set_shape(serial, Cursor::Default);
                }
                Off::Came(x, y)
            }
            PointerEventKind::Motion { .. } => Off::Moved(x, y),
            // the wheel too: a scroll this surface spent would look like a frozen window
            PointerEventKind::Press { .. } | PointerEventKind::Axis { .. } => Off::Pressed,
            PointerEventKind::Leave { .. } => Off::Left,
            _ => return,
        };
        if self.astray.back(what, self.m.cell) {
            self.keys_off();
        }
    }

    /// SIGUSR1: the keyboard on the bar of the output sway has the focus on, the first target picked. An
    /// output at rest has no bar to take it, and one under a full-screen window none to be seen.
    pub fn keys_on(&mut self) {
        let Some(name) = self
            .ipc
            .focused_output()
            .filter(|n| self.outs.iter().any(|o| o.name == *n))
            .or_else(|| self.outs.first().map(|o| o.name.clone()))
        else {
            return;
        };
        if self.outs.iter().any(|o| o.name == name && o.rests) || self.ipc.tree().is_ok_and(|t| bar::covered(&t, &name)) {
            return;
        }
        // the target is picked once sway's keyboard enters the keyer (keys_entered), not before: until then the bar
        // says no keys, as it has none
        let first = self
            .outs
            .iter()
            .find(|o| o.name == name)
            .and_then(|o| o.layout.targets.first().map(|t| t.id.clone()));
        self.take_keys(name, first);
    }
    fn take_keys(&mut self, name: String, first: Option<String>) {
        for o in &mut self.outs {
            o.focus = None;
            o.menu = None;
        }
        let (asked, now) = self.keys_entry.ask(first);
        self.keys_asked_at = Some(Instant::now());
        self.keys = Some(name.clone());
        if let Some(first) = now {
            self.keys_pick(&name, first);
        }
        let _ = self
            .handle
            .insert_source(Timer::from_duration(Duration::from_millis(bar::KEYS_WAIT_MS)), move |_, _, app: &mut App| {
                if app.keys_entry.expired(asked) {
                    eprintln!("spark-bar: the keyboard did not come to the bar; the keys go back");
                    app.keys_off();
                }
                TimeoutAction::Drop
            });
        self.astray = Astray::default();
        self.apply_catchers();
        self.apply_keyers();
        self.dirty = true;
        self.write_state();
    }

    /// Sway's keyboard left the bar while it had the keys: gone for good when it has not come back to the keyer
    /// after KEYS_LEFT_MS, and then the keys go back as on Escape, nothing acted on.
    fn keys_left(&mut self) {
        let Some(left) = self.keys_entry.leave() else { return };
        let _ = self
            .handle
            .insert_source(Timer::from_duration(Duration::from_millis(bar::KEYS_LEFT_MS)), move |_, _, app: &mut App| {
                if app.keys_entry.gone(left) {
                    eprintln!("spark-bar: the keyboard left the bar and did not come back; the keys go back");
                    app.keys_off();
                }
                TimeoutAction::Drop
            });
    }

    /// The keys' first target picked on an output, drawn and written at once.
    fn keys_pick(&mut self, name: &str, first: Option<String>) {
        if let Some(at) = self.keys_asked_at.take() {
            self.kb_trace.keys_wait_ms = at.elapsed().as_millis() as u64;
        }
        for o in &mut self.outs {
            o.focus = if o.name == name { first.clone() } else { None };
        }
        self.dirty = true;
        self.write_state();
    }

    /// Sway's keyboard entered one of the bar's surfaces: on the keyer of the output the keys are asked for, the
    /// keys come on (KeysEntry), the first target picked.
    fn keys_entered(&mut self, surface: &WlSurface) {
        let Some(name) = self.keys.clone() else { return };
        let on_keyer = self
            .outs
            .iter()
            .any(|o| o.name == name && o.keyer.as_ref().is_some_and(|k| k.wl_surface() == surface));
        if let Some(first) = self.keys_entry.enter(on_keyer) {
            self.keys_pick(&name, first);
        }
    }

    /// Escape, a button or the pointer's travel off the bar, or the keyboard taken away: the keys go back
    /// and no target is picked.
    fn keys_off(&mut self) {
        self.keys_entry.off();
        if self.keys.take().is_none() {
            return;
        }
        for o in &mut self.outs {
            o.focus = None;
            o.menu = None;
        }
        self.apply_keyers();
        self.apply_catchers();
        self.dirty = true;
        self.write_state();
    }

    /// What a click or a key asked for: a click for spark-shell, or a command for sway; and the level it
    /// changes, drawn at once.
    fn act(&mut self, press: Press) {
        match press.act {
            Act::Send(click) if click.name.starts_with("tray") => self.tray_click(click),
            Act::Send(click) if click.name == bar::MORE => {
                if let Some(oi) = self.outs.iter().position(|o| o.name == click.output && click.button == 1) {
                    self.open_more(oi);
                }
            }
            Act::Send(click) => {
                if let Some(feed) = self.feed.as_mut() {
                    feed.click(&click);
                }
            }
            Act::Sway(command) => {
                if self.ipc.run(&command).is_err() {
                    self.missed(None);
                }
            }
            Act::Nothing => {}
        }
        if let Some((module, level)) = press.set {
            if self.levels.set(&module, level, self.now()) {
                self.relayout();
            }
        }
    }

    fn key(&mut self, code: u32) {
        if !self.keys_entry.given() {
            return;
        }
        let Some(oi) = self.keys.as_ref().and_then(|k| self.outs.iter().position(|o| o.name == *k)) else {
            return;
        };
        let Some(k) = self.kb.key(code) else { return };
        if self.pointer.as_ref().and_then(|p| p.part.as_ref()).is_some_and(|h| h.drag) {
            if k == bar::Key::Escape {
                if self.pointer.as_mut().and_then(|p| p.part.take()).is_some_and(|h| h.borrowed_keys) {
                    self.keys_off();
                }
                self.dirty = true;
            }
            return;
        }
        if self.outs[oi].menu.is_some() {
            self.menu_input(oi, k, None);
            return;
        }
        match self.outs[oi].layout.key(self.focus_on(oi).unwrap_or(0), k, &self.levels) {
            KeyAct::Focus(i) => {
                let o = &mut self.outs[oi];
                o.focus = o.layout.targets.get(i).map(|t| t.id.clone());
                self.dirty = true;
                self.write_state();
            }
            KeyAct::Do { press, leave } => {
                self.act(press);
                if leave {
                    self.keys_off();
                }
            }
            KeyAct::Leave => self.keys_off(),
            KeyAct::Step { module, left } => {
                let spans = arrange::spans(&self.outs[oi].layout, &self.modules);
                if let Some(mv) = arrange::step(&spans, &module, left) {
                    self.moved(&mv);
                }
            }
            KeyAct::Nothing => {}
        }
    }

    /// A module or its group moved, by a drop or a key: spark-shell is asked for the move and keeps it, and the
    /// bar draws the new order at once. It holds it until a line says it; when none does in time, the last line's
    /// order stands again, and spark-shell says why the move was not made.
    fn moved(&mut self, mv: &Move) {
        let Some(feed) = self.feed.as_mut() else { return };
        feed.click(&bar::move_click(mv));
        self.modules = arrange::moved(&self.modules, mv);
        self.hold = Some(Hold {
            order: arrange::names(&self.modules),
            until: self.now() + bar::HOLD_MS,
        });
        self.late = None;
        self.relayout();
        let wait = Duration::from_millis(bar::HOLD_MS);
        let _ = self.handle.insert_source(Timer::from_duration(wait), |_, _, app: &mut App| {
            app.hold_over();
            TimeoutAction::Drop
        });
    }

    /// A hold's time is up. A line said the held order: nothing to do. None did: the order of the last line that
    /// came stands again, and with no line at all the bar waits for the next.
    fn hold_over(&mut self) {
        let Some(hold) = self.hold.as_ref() else { return };
        if self.now() < hold.until {
            return; // a later move's hold: its own timer ends it
        }
        self.hold = None;
        if let Some(modules) = self.late.take() {
            self.rolls.said(&modules, self.now());
            self.modules = modules;
            self.relayout();
        }
    }

    /// The pointer at `x` with a module's part held and dragged: what a drop now would move, and what is drawn of
    /// it: the module or, past its group's reach, its whole group, as far from its place as the pointer has gone,
    /// and the line where it would land.
    fn drag_to(&mut self, x: f64) {
        let Some((oi, at, module)) = self
            .pointer
            .as_ref()
            .and_then(|p| p.part.as_ref())
            .and_then(|h| Some((h.out, if self.cfg.edge.side() { h.at.1 } else { h.at.0 }, h.module.clone()?)))
        else {
            return;
        };
        let cell = self.m.cell;
        let Some(out) = self.outs.get(oi) else { return };
        let by_grip = self.pointer.as_ref().and_then(|p| p.part.as_ref()).is_some_and(|h| h.group);
        let spans = arrange::spans(&out.layout, &self.modules);
        let group = spans.iter().find(|s| s.name == module).map(|s| s.group.clone()).unwrap_or_default();
        // a group's reach is half the room between two groups; the line stands in the middle of the room it lands in,
        // where a grip stands between two groups. A group held by its grip goes among the groups wherever it is let go
        let (between, inside) = if out.layout.edge.side() {
            (cell / 2, cell / 2)
        } else {
            (bar::GROUP_GAP * cell / 2, bar::MODULE_GAP * cell / 2)
        };
        let to = if by_grip {
            arrange::landing_group(&spans, &group, x.round() as i32)
        } else {
            arrange::landing(&spans, &module, x.round() as i32, between)
        };
        let line = to.as_ref().and_then(|mv| arrange::line(&spans, mv, if mv.group { between } else { inside }));
        let whole = by_grip || to.as_ref().is_some_and(|mv| mv.group);
        let names = spans
            .iter()
            .filter(|s| if whole { s.group == group } else { s.name == module })
            .map(|s| s.name.clone())
            .collect();
        let drawn = bar::Dragged {
            names,
            dx: (x - at).round() as i32,
            line,
        };
        if let Some(held) = self.pointer.as_mut().and_then(|p| p.part.as_mut()) {
            if held.drawn != drawn || held.to != to {
                (held.to, held.drawn) = (to, drawn);
                self.dirty = true;
            }
        }
    }

    /// The pointer's shape asked of the compositor, once a change.
    fn shape(&mut self, want: Cursor) {
        let Some(p) = self.pointer.as_mut() else { return };
        if p.cursor == Some(want) {
            return;
        }
        if let Some(d) = &p.device {
            d.set_shape(p.serial, want);
            p.cursor = Some(want);
        }
    }

    /// The pointer's shape at a point of a bar: a hand on what a click acts on, the open hand on a group's grip, as on
    /// the pad's, the arrow on the bar's own ground.
    fn point(&mut self, oi: usize, pos: (f64, f64)) {
        let Some(lay) = self.outs.get(oi).map(|o| &o.layout) else { return };
        let shape = if lay.grip_at(pos.0, pos.1).is_some() {
            Cursor::Grab
        } else if lay.hit(pos.0, pos.1).is_some() {
            Cursor::Pointer
        } else {
            Cursor::Default
        };
        self.shape(shape);
    }

    // A rejected side stays invalid, even in the lower half of the output.
    fn destination(&self, oi: usize, pos: (f64, f64)) -> Option<Edge> {
        let size = |o: &Out| self.outputs.info(&o.output)?.logical_size;
        let to = landing(self.cfg.edge, pos, size(self.outs.get(oi)?)?, &self.m);
        if to == self.cfg.edge || (to.side() && !self.outs.iter().all(|o| size(o).is_some_and(|r| bar::rail_fits(self.m.height, r)))) {
            return None;
        }
        Some(to)
    }

    fn drop_bar(&mut self, oi: usize, pos: (f64, f64)) {
        if let Some(to) = self.destination(oi, pos) {
            if let Some(feed) = self.feed.as_mut() {
                feed.click(&bar::stand_at(to));
            }
        }
    }

    /// While a bar is dragged, a line says where it would land: at the screen's other edge while a drop with the
    /// pointer at `y`, in the bar's own frame, would stand the bar there, and none while the bar would stay. The
    /// line is a surface of its own on the overlay layer, the screen's outermost rows from side to side: it is
    /// over whatever is docked at that edge, moves no window and takes no pointer.
    fn guide(&mut self, pos: (f64, f64)) {
        let Some(held) = self.pointer.as_ref().and_then(|p| p.held.as_ref()) else {
            return;
        };
        let (oi, shown) = (held.out, held.guide_edge);
        let to = self.destination(oi, pos);
        if to == shown {
            return;
        }
        let guide = to.map(|to| {
            let surface = self.compositor.create_surface(&self.qh);
            let layer = self
                .layer_shell
                .create_layer_surface(&self.qh, surface, Layer::Overlay, Some(GUIDE_NAMESPACE), Some(&self.outs[oi].output));
            if to.side() {
                layer.set_anchor(anchor(to) | Anchor::TOP | Anchor::BOTTOM);
                layer.set_size(bar::GUIDE as u32, 0);
            } else {
                layer.set_anchor(anchor(to) | Anchor::LEFT | Anchor::RIGHT);
                layer.set_size(0, bar::GUIDE as u32);
            }
            layer.set_exclusive_zone(-1);
            layer.set_keyboard_interactivity(KeyboardInteractivity::None);
            if let Ok(region) = Region::new(&self.compositor) {
                layer.wl_surface().set_input_region(Some(region.wl_region()));
            }
            layer.commit();
            layer
        });
        if let Some(held) = self.pointer.as_mut().and_then(|p| p.held.as_mut()) {
            held.guide = guide;
            held.guide_edge = to;
        }
    }

    /// While a bar is dragged, a copy of it follows the pointer, as a dragged pad does: the bar's own picture on a
    /// surface of its own on the overlay layer, as wide as the screen, its top under the pointer where the bar was
    /// pressed. The bar itself stays docked until it is let go, so no window moves; the copy moves no window and
    /// takes no pointer. `y` is the pointer in the bar's own frame.
    fn follow(&mut self, y: f64) {
        let Some(held) = self.pointer.as_ref().and_then(|p| p.held.as_ref()) else {
            return;
        };
        let (oi, grab) = (held.out, held.at.1);
        let Some(screen) = self.outs.get(oi).and_then(|o| self.outputs.info(&o.output)).and_then(|i| i.logical_size) else {
            return;
        };
        let top = bar::follow_top(self.cfg.edge, y, grab, self.m.height, screen.1);
        match held.copy.as_ref() {
            Some((_, at)) if *at == top => {}
            Some((layer, _)) => {
                layer.set_margin(top, 0, 0, 0);
                layer.commit();
                if let Some((_, at)) = self.pointer.as_mut().and_then(|p| p.held.as_mut()).and_then(|h| h.copy.as_mut()) {
                    *at = top;
                }
            }
            None => {
                let surface = self.compositor.create_surface(&self.qh);
                let layer = self
                    .layer_shell
                    .create_layer_surface(&self.qh, surface, Layer::Overlay, Some(FOLLOW_NAMESPACE), Some(&self.outs[oi].output));
                layer.set_anchor(Anchor::TOP | Anchor::LEFT | Anchor::RIGHT);
                layer.set_size(0, self.m.height as u32);
                layer.set_margin(top, 0, 0, 0);
                layer.set_exclusive_zone(-1);
                layer.set_keyboard_interactivity(KeyboardInteractivity::None);
                if let Ok(region) = Region::new(&self.compositor) {
                    layer.wl_surface().set_input_region(Some(region.wl_region()));
                }
                layer.commit();
                if let Some(held) = self.pointer.as_mut().and_then(|p| p.held.as_mut()) {
                    held.copy = Some((layer, top));
                }
            }
        }
    }

    /// The copy of a dragged bar drawn: the bar's own frame, as it is now.
    fn draw_copy(&mut self) {
        // not before its first configure: a line of the status, or the pointer's own move, can ask for a frame in
        // the moment between the copy's making and the compositor's answer
        let Some(oi) = pressing(&self.pointer, &self.finger_ptr)
            .and_then(|p| p.held.as_ref())
            .filter(|h| h.copy.is_some() && h.copy_ready)
            .map(|h| h.out)
        else {
            return;
        };
        let scale = self.outs.get(oi).map_or(1, |o| o.scale.max(1));
        let Some((buffer, bw, bh, ..)) = self.paint(oi, true) else { return };
        let Some((layer, _)) = pressing(&self.pointer, &self.finger_ptr)
            .and_then(|p| p.held.as_ref())
            .and_then(|h| h.copy.as_ref())
        else {
            return;
        };
        let surface = layer.wl_surface();
        surface.set_buffer_scale(scale);
        if buffer.attach_to(surface).is_ok() {
            surface.damage_buffer(0, 0, bw, bh);
            layer.commit();
        }
    }

    /// The guide handed its width, the screen's: the accent, whole, at its output's scale.
    fn draw_guide(&mut self, w: i32, h: i32) {
        let Some(held) = pressing(&self.pointer, &self.finger_ptr).and_then(|p| p.held.as_ref()) else {
            return;
        };
        let Some(layer) = held.guide.as_ref() else { return };
        if w <= 0 {
            return;
        }
        let scale = self.outs.get(held.out).map_or(1, |o| o.scale.max(1));
        let (bw, bh) = (w * scale, h * scale);
        let Ok((buffer, data)) = self.pool.create_buffer(bw, bh, bw * 4, wl_shm::Format::Argb8888) else {
            return;
        };
        {
            let Some(c) = Canvas::new(&self.lib, &self.font, data, bw, bh, bw * 4, scale as f64) else {
                return;
            };
            c.fill(0.0, 0.0, w as f64, h as f64, self.look.accent, 1.0);
        }
        let surface = layer.wl_surface();
        surface.set_buffer_scale(scale);
        if buffer.attach_to(surface).is_ok() {
            surface.damage_buffer(0, 0, bw, bh);
            layer.commit();
        }
    }

    /// The pointer at a point of an output's bar, or off every bar: the target under it is lit.
    fn hover(&mut self, at: Option<(usize, (f64, f64))>) {
        let mut changed = false;
        for (oi, o) in self.outs.iter_mut().enumerate() {
            let now = at.filter(|(on, _)| *on == oi).and_then(|(_, pos)| {
                o.layout.hit(pos.0, pos.1).or_else(|| {
                    let g = o.layout.grip_at(pos.0, pos.1)?;
                    (0..o.layout.targets.len()).find(|&i| o.layout.part(i).is_some_and(|(n, _)| g.modules.iter().any(|m| m == n)))
                })
            });
            changed |= now != o.hover;
            o.hover = now;
        }
        if changed {
            self.dirty = true;
            self.write_state();
        }
    }

    /// A button (1 left, 2 middle, 3 right, 4 wheel up, 5 wheel down) on an output's bar.
    fn press(&mut self, oi: usize, pos: (f64, f64), button: u32) {
        let press = self.outs[oi].layout.press(pos.0, pos.1, button, &self.levels);
        self.act(press);
    }

    /// Every configured bar drawn again.
    pub fn draw_all(&mut self) {
        self.dirty = false;
        for oi in 0..self.outs.len() {
            self.draw(oi);
            if self.outs[oi].menu.is_some() && self.keys_entry.given() {
                self.draw_more(oi);
            }
        }
        // a dragged bar's copy shows what the bar shows
        self.draw_copy();
    }

    /// One bar drawn: the frame the pure half says for now, each thing in its tone's color. While a number
    /// on this bar is on its way the next frame is asked of the surface, once; a bar at rest asks for none,
    /// and neither does one whose change shows no number. While a text rolls on it, a timer is set for its next
    /// step, once.
    fn draw(&mut self, oi: usize) {
        if self.outs[oi].layer.is_none() || self.outs[oi].width <= 0 {
            return;
        }
        let scale = self.outs[oi].scale.max(1);
        let Some((buffer, bw, bh, moving, roll)) = self.paint(oi, false) else {
            return;
        };
        if let Some(wait) = roll.filter(|_| !self.outs[oi].rolling) {
            self.outs[oi].rolling = true;
            let name = self.outs[oi].name.clone();
            let _ = self
                .handle
                .insert_source(Timer::from_duration(Duration::from_millis(wait.max(1))), move |_, _, app: &mut App| {
                    app.roll_due(&name);
                    TimeoutAction::Drop
                });
        }
        // the next frame, only while a number on this bar is on its way
        let o = &self.outs[oi];
        let ask = moving && !o.waiting;
        let Some(layer) = o.layer.as_ref() else { return };
        let surface = layer.wl_surface();
        surface.set_buffer_scale(scale);
        if buffer.attach_to(surface).is_ok() {
            surface.damage_buffer(0, 0, bw, bh);
            if ask {
                surface.frame(&self.qh, FrameCallbackData(surface.clone()));
            }
            layer.commit();
            self.outs[oi].waiting |= ask;
        }
    }

    /// A rolling text's next step is due on an output's bar. The step is drawn at the surface's next frame, not
    /// here: the compositor sends none to a bar that is out of sight (under a full-screen window, on a screen that
    /// is off), so such a bar draws nothing and sets no further timer until it is seen again.
    fn roll_due(&mut self, name: &str) {
        let Some(oi) = self.outs.iter().position(|o| o.name == name) else { return };
        self.outs[oi].rolling = false;
        let o = &self.outs[oi];
        let Some(layer) = o.layer.as_ref().filter(|_| o.width > 0 && !o.waiting) else {
            return;
        };
        let surface = layer.wl_surface();
        surface.frame(&self.qh, FrameCallbackData(surface.clone()));
        layer.commit();
        self.outs[oi].waiting = true;
    }

    /// An output's bar painted into a buffer of its own: the frame the pure half says for now, each thing in its
    /// tone's color. The buffer, its size in pixels, whether a number on it is on its way, and the milliseconds
    /// to the next step of a text that rolls on it. `copy` is the bar that follows the pointer in a drag: it wears
    /// the pad's 1 px edge.
    fn paint(&mut self, oi: usize, copy: bool) -> Option<(Buffer, i32, i32, bool, Option<u64>)> {
        if self.outs.get(oi).is_none_or(|o| o.width <= 0) {
            return None;
        }
        let scale = self.outs[oi].scale.max(1);
        let focus = self.focus_on(oi);
        let now = self.now();
        let o = &self.outs[oi];
        let (lay, look) = (&o.layout, &self.look);
        let (w, h) = (lay.width, lay.height);
        let (bw, bh) = (w * scale, h * scale);
        let Ok((buffer, data)) = self.pool.create_buffer(bw, bh, bw * 4, wl_shm::Format::Argb8888) else {
            eprintln!("spark-bar: no shared memory for a frame");
            return None;
        };
        let drag = pressing(&self.pointer, &self.finger_ptr)
            .and_then(|p| p.part.as_ref())
            .filter(|h| h.drag && h.out == oi)
            .map(|h| &h.drawn);
        let view = View {
            hover: if drag.is_some() { None } else { o.hover },
            focus,
            full: &look.full,
            light: &look.light,
            levels: &self.levels,
            motion: look.motion,
            ink: look.ink.is_some(),
            at: now,
            drag,
            rolls: &self.rolls,
        };
        {
            let c = Canvas::new(&self.lib, &self.font, data, bw, bh, bw * 4, scale as f64)?;
            c.fill(0.0, 0.0, w as f64, h as f64, look.ground, look.alpha);
            for draw in lay.frame(&view) {
                match draw {
                    Draw::Fill { rect: r, tone } => c.fill(r.x as f64, r.y as f64, r.w as f64, r.h as f64, look.color(tone), 1.0),
                    Draw::Badge { rect: r, chip } => c.badge(r.x as f64, r.y as f64, r.w as f64, if chip { look.lit } else { look.ground }, look.accent),
                    Draw::Glyph {
                        rect: r,
                        text,
                        tone,
                        bold,
                        fit,
                        shift,
                    } => c.glyph(r.x as f64, r.y as f64, r.w as f64, r.h as f64, &text, look.color(tone), bold, fit, shift),
                    Draw::Icon { rect: r, name, tone } => {
                        if name == "menu" {
                            // three straight bars: on whole pixels, where the set's scaled drawing would blur
                            c.menu(r.x as f64, r.y as f64, r.w as f64, look.color(tone));
                        } else if let Some(shapes) = crate::icons::shapes(&name) {
                            c.icon(shapes, r.x as f64, r.y as f64, r.w as f64, look.color(tone));
                        }
                    }
                }
            }
            if copy {
                // the copy that follows the pointer stands off the screen's edge as the pad does there: a 1 px edge
                // in the lit tone all round
                let (w, h) = (w as f64, h as f64);
                for (x, y, ew, eh) in [(0.0, 0.0, w, 1.0), (0.0, h - 1.0, w, 1.0), (0.0, 0.0, 1.0, h), (w - 1.0, 0.0, 1.0, h)] {
                    c.fill(x, y, ew, eh, look.lit, 1.0);
                }
            }
        }
        self.tray.paint(lay, data, bw, scale);
        Some((buffer, bw, bh, lay.moving(&view), lay.next_roll(&view)))
    }

    fn out_of(&self, surface: &WlSurface) -> Option<usize> {
        self.outs.iter().position(|o| o.layer.as_ref().is_some_and(|l| l.wl_surface() == surface))
    }

    /// Whether a surface is a catcher.
    fn catches(&self, surface: &WlSurface) -> bool {
        self.outs.iter().any(|o| o.catcher.as_ref().is_some_and(|c| c.layer.wl_surface() == surface))
    }

    fn scale_of(&self, output: &WlOutput) -> i32 {
        self.outputs.info(output).map_or(1, |i| i.scale_factor.max(1))
    }

    /// The bar ends: the status child's group told to, the surfaces, the state file and what cairo and pango hold
    /// given back.
    pub fn free(&mut self) {
        let _ = std::fs::remove_file(&self.cfg.state_file);
        if let Some(feed) = self.feed.take() {
            feed.end();
        }
        for o in &mut self.outs {
            o.layer = None;
            o.keyer = None;
            o.catcher = None;
        }
        if let Some(p) = self.pointer.as_mut() {
            (p.held, p.part) = (None, None);
        }
        self.ruler.free(&self.lib);
        self.font.free(&self.lib);
    }
}

impl LayerShellHandler for App {
    fn closed(&mut self, _: &Connection, _: &QueueHandle<Self>, layer: &LayerSurface) {
        // the bar closed under a press on its ground, or the press's guide: the press is over, and no guide stays
        if let Some(p) = self.pointer.as_mut() {
            let bar = |h: &Held| self.outs.get(h.out).is_some_and(|o| o.layer.as_ref() == Some(layer));
            let copy = |h: &Held| h.copy.as_ref().is_some_and(|(l, _)| l == layer);
            if p.held.as_ref().is_some_and(|h| h.guide.as_ref() == Some(layer) || copy(h) || bar(h)) {
                p.held = None;
            }
            // and a press on a part of the bar that closed
            if p.part
                .as_ref()
                .is_some_and(|h| self.outs.get(h.out).is_some_and(|o| o.layer.as_ref() == Some(layer)))
            {
                p.part = None;
            }
        }
        for o in &mut self.outs {
            if o.layer.as_ref() == Some(layer) {
                o.layer = None;
                o.width = 0;
                o.waiting = false;
            }
            if o.keyer.as_ref() == Some(layer) {
                o.keyer = None;
            }
            if o.catcher.as_ref().is_some_and(|c| c.layer == *layer) {
                o.catcher = None;
            }
        }
        self.apply_keyers();
    }

    fn configure(&mut self, _: &Connection, _: &QueueHandle<Self>, layer: &LayerSurface, configure: LayerSurfaceConfigure, _: u32) {
        // a finger's drag is in its own state, off the pointer's once its events are run: both are looked at
        if held(&self.pointer, &self.finger_ptr).and_then(|h| h.guide.as_ref()) == Some(layer) {
            self.draw_guide(configure.new_size.0 as i32, configure.new_size.1 as i32);
            return;
        }
        if held(&self.pointer, &self.finger_ptr)
            .and_then(|h| h.copy.as_ref())
            .is_some_and(|(l, _)| l == layer)
        {
            let ptr = if has_press(&self.finger_ptr) {
                &mut self.finger_ptr
            } else {
                &mut self.pointer
            };
            if let Some(held) = ptr.as_mut().and_then(|p| p.held.as_mut()) {
                held.copy_ready = true;
            }
            self.draw_copy();
            return;
        }
        if let Some(oi) = self.outs.iter().position(|o| o.keyer.as_ref() == Some(layer)) {
            if self.outs[oi].menu.is_some() {
                self.draw_more(oi);
            } else {
                self.draw_keyer(oi);
            }
            return;
        }
        if let Some(oi) = self.outs.iter().position(|o| o.catcher.as_ref().is_some_and(|c| c.layer == *layer)) {
            self.draw_catcher(oi, configure.new_size);
            return;
        }
        let Some(o) = self.outs.iter_mut().find(|o| o.layer.as_ref() == Some(layer)) else {
            return;
        };
        o.width = if self.cfg.edge.side() { configure.new_size.1 } else { configure.new_size.0 } as i32;
        self.relayout();
    }
}

impl CompositorHandler for App {
    fn scale_factor_changed(&mut self, _: &Connection, _: &QueueHandle<Self>, surface: &WlSurface, factor: i32) {
        if let Some(oi) = self.out_of(surface) {
            if self.outs[oi].scale != factor.max(1) {
                self.outs[oi].scale = factor.max(1);
                self.dirty = true;
                self.write_state();
            }
        }
    }

    fn transform_changed(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlSurface, _: Transform) {}

    /// The frame a draw asked for while a number was on its way: that bar drawn again, as far as the
    /// number is now; the draw asks for the next one until the number rests.
    fn frame(&mut self, _: &Connection, _: &QueueHandle<Self>, surface: &WlSurface, _: u32) {
        if let Some(oi) = self.out_of(surface) {
            self.outs[oi].waiting = false;
            self.draw(oi);
            if self.outs[oi].menu.is_some() && self.keys_entry.given() {
                self.draw_more(oi);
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

    fn new_output(&mut self, _: &Connection, _: &QueueHandle<Self>, output: WlOutput) {
        let name = self.outputs.info(&output).and_then(|i| i.name).unwrap_or_default();
        let scale = self.scale_of(&output);
        let rests = bar::resting(&self.cfg.rest, &self.workspaces, &name);
        self.outs.push(Out {
            output,
            name,
            scale,
            rests,
            layer: None,
            keyer: None,
            menu: None,
            catcher: None,
            width: 0,
            layout: Layout::default(),
            focus: None,
            hover: None,
            waiting: false,
            rolling: false,
        });
        if !rests {
            self.add_bar(self.outs.len() - 1);
        }
        self.apply_catchers();
        // an output at rest is handed no size, which is when the others are written
        self.write_state();
    }

    fn update_output(&mut self, _: &Connection, _: &QueueHandle<Self>, output: WlOutput) {
        let scale = self.scale_of(&output);
        let name = self.outputs.info(&output).and_then(|i| i.name).unwrap_or_default();
        if let Some(o) = self.outs.iter_mut().find(|o| o.output == output) {
            o.scale = scale;
            o.name = name;
        }
        self.rest();
        self.relayout();
    }

    fn output_destroyed(&mut self, _: &Connection, _: &QueueHandle<Self>, output: WlOutput) {
        self.outs.retain(|o| o.output != output);
        // the indexes moved: the pointer is on no bar until it moves again, and a press held on a bar's ground or on
        // a part is over, its guide with it: neither keeps the index of a bar that may be another's now
        if let Some(p) = self.pointer.as_mut() {
            (p.out, p.held, p.part) = (None, None, None);
        }
        if self.keys.as_ref().is_some_and(|k| !self.outs.iter().any(|o| o.name == *k)) {
            self.keys_off();
        }
        self.apply_keyers();
        self.relayout();
    }
}

impl SeatHandler for App {
    fn seat_state(&mut self) -> &mut SeatState {
        &mut self.seats
    }

    fn new_seat(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlSeat) {}

    fn new_capability(&mut self, _: &Connection, qh: &QueueHandle<Self>, seat: WlSeat, capability: Capability) {
        if capability == Capability::Pointer && self.pointer.is_none() {
            if let Ok(wl) = self.seats.get_pointer(qh, &seat) {
                let device = self.cursors.as_ref().map(|c| c.get_shape_device(&wl, qh));
                self.pointer = Some(Ptr {
                    _wl: Some(wl),
                    device,
                    serial: 0,
                    cursor: None,
                    out: None,
                    pos: (0.0, 0.0),
                    wheel: 0.0,
                    held: None,
                    part: None,
                });
            }
        }
        if capability == Capability::Touch && self.touch.is_none() {
            self.touch = self.seats.get_touch(qh, &seat).ok();
        }
        if capability == Capability::Keyboard && self.keyboard.is_none() {
            self.keyboard = Some(seat.get_keyboard(qh, KeyData));
        }
    }

    fn remove_capability(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlSeat, capability: Capability) {
        match capability {
            Capability::Pointer => {
                self.pointer = None;
                self.hover(None);
            }
            Capability::Touch => {
                self.touch = None;
                if self.finger.cancel().is_some() {
                    self.finger_cancel();
                }
            }
            Capability::Keyboard => {
                if let Some(k) = self.keyboard.take() {
                    k.release();
                }
                self.keys_off();
            }
            _ => {}
        }
    }

    fn remove_seat(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlSeat) {}
}

impl PointerHandler for App {
    fn pointer_frame(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlPointer, events: &[PointerEvent]) {
        // a finger holds the bar: the mouse's press, release and wheel wait until it lifts, so one press is never two;
        // its enter, leave and motion stay its own, so it leaves the bar unlit and comes back where it is (#186)
        if self.finger.held() {
            let travel: Vec<PointerEvent> = events
                .iter()
                .filter(|e| mouse_travel(&e.kind))
                .map(|e| PointerEvent {
                    surface: e.surface.clone(),
                    position: e.position,
                    kind: e.kind.clone(),
                })
                .collect();
            self.pointer_events(&travel);
            return;
        }
        self.pointer_events(events);
    }
}

/// A finger on the bar (#a4-touch): the left button's, through the pointer's own code, on a pointer state of its own.
impl TouchHandler for App {
    fn down(
        &mut self,
        _: &Connection,
        _: &QueueHandle<Self>,
        _: &wayland_client::protocol::wl_touch::WlTouch,
        serial: u32,
        time: u32,
        surface: WlSurface,
        id: i32,
        p: (f64, f64),
    ) {
        let mouse_held = self.pointer.as_ref().is_some_and(|m| m.held.is_some() || m.part.is_some());
        if self.finger.down(id, p, mouse_held).is_none() {
            return;
        }
        self.finger_on = Some(surface);
        self.finger_ptr = Some(Ptr {
            _wl: None,
            device: None,
            serial,
            cursor: None,
            out: None,
            pos: p,
            wheel: 0.0,
            held: None,
            part: None,
        });
        self.as_finger(
            &[
                PointerEventKind::Enter { serial },
                PointerEventKind::Press {
                    time,
                    button: BTN_LEFT,
                    serial,
                },
            ],
            p,
        );
    }
    fn up(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &wayland_client::protocol::wl_touch::WlTouch, serial: u32, time: u32, id: i32) {
        if let Some(crate::touch::Act::Release(p)) = self.finger.up(id) {
            self.as_finger(
                &[
                    PointerEventKind::Release {
                        time,
                        button: BTN_LEFT,
                        serial,
                    },
                    PointerEventKind::Leave { serial },
                ],
                p,
            );
            (self.finger_on, self.finger_ptr) = (None, None);
        }
    }
    fn motion(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &wayland_client::protocol::wl_touch::WlTouch, time: u32, id: i32, p: (f64, f64)) {
        if self.finger.motion(id, p).is_some() {
            self.as_finger(&[PointerEventKind::Motion { time }], p);
        }
    }
    fn shape(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &wayland_client::protocol::wl_touch::WlTouch, _: i32, _: f64, _: f64) {}
    fn orientation(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &wayland_client::protocol::wl_touch::WlTouch, _: i32, _: f64) {}
    fn cancel(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &wayland_client::protocol::wl_touch::WlTouch) {
        if self.finger.cancel().is_some() {
            self.finger_cancel();
        }
    }
}

impl App {
    /// A finger's events, run as the pointer's on the finger's own pointer state, the mouse's put aside meanwhile.
    fn as_finger(&mut self, kinds: &[PointerEventKind], at: (f64, f64)) {
        let Some(surface) = self.finger_on.clone() else { return };
        let events: Vec<PointerEvent> = kinds
            .iter()
            .map(|k| PointerEvent {
                surface: surface.clone(),
                position: at,
                kind: k.clone(),
            })
            .collect();
        std::mem::swap(&mut self.pointer, &mut self.finger_ptr);
        self.pointer_events(&events);
        std::mem::swap(&mut self.pointer, &mut self.finger_ptr);
    }

    /// The compositor took the finger: it leaves with no release, so what it held is let go and nothing acts.
    fn finger_cancel(&mut self) {
        let at = self.finger_ptr.as_ref().map_or((0.0, 0.0), |p| p.pos);
        self.as_finger(&[PointerEventKind::Leave { serial: 0 }], at);
        (self.finger_on, self.finger_ptr) = (None, None);
        self.dirty = true;
    }

    /// The pointer's events on the bar: the mouse's, and a finger's as the left button's (#a4-touch).
    fn pointer_events(&mut self, events: &[PointerEvent]) {
        for ev in events {
            if let Some(oi) = self
                .outs
                .iter()
                .position(|o| o.menu.is_some() && o.keyer.as_ref().is_some_and(|k| k.wl_surface() == &ev.surface))
            {
                match ev.kind {
                    PointerEventKind::Press { button: BTN_LEFT, .. } => self.outs[oi].menu.as_mut().unwrap().press = Some(ev.position),
                    PointerEventKind::Release { button: BTN_LEFT, .. } => self.menu_release(oi, ev.position),
                    PointerEventKind::Leave { .. } => self.outs[oi].menu.as_mut().unwrap().press = None,
                    PointerEventKind::Press {
                        button: btn @ (BTN_MIDDLE | BTN_RIGHT),
                        ..
                    } => {
                        if let Some(m) = self.outs[oi].menu.as_ref() {
                            let i = m.first + ev.position.1 as usize / self.m.height.max(44) as usize;
                            if let Some(row) = m.extra.get(i).filter(|row| row.id.starts_with("tray-") && i < m.first + m.visible) {
                                if btn == BTN_RIGHT && row.branch {
                                    self.menu_input(oi, bar::Key::Activate, Some((self.m.height.max(44) as f64, ev.position.1)));
                                    continue;
                                }
                                let action = notifier::Action::Click(
                                    row.id.clone(),
                                    if btn == BTN_MIDDLE { 2 } else { 3 },
                                    ev.position.0 as i32,
                                    ev.position.1 as i32,
                                );
                                self.keys_off();
                                self.send_tray(action);
                            }
                        }
                    }
                    PointerEventKind::Axis { vertical, .. } => {
                        if vertical.absolute == 0. {
                            continue;
                        }
                        let side = self.m.height.max(44) as f64;
                        let on_icon = ev.position.0 < side
                            && self.outs[oi].menu.as_ref().is_some_and(|m| {
                                let at = (ev.position.1 / side) as usize;
                                at < m.visible && m.extra.get(m.first + at).is_some_and(|r| r.id.starts_with("tray-"))
                            });
                        let down = vertical.absolute > 0.;
                        let key = match (on_icon, down) {
                            (true, true) => bar::Key::Left,
                            (true, false) => bar::Key::Right,
                            (false, true) => bar::Key::Down,
                            (false, false) => bar::Key::Up,
                        };
                        self.menu_input(oi, key, on_icon.then_some(ev.position));
                    }
                    _ => {}
                }
                continue;
            }
            if self.catches(&ev.surface) {
                if self.outs.iter().any(|o| o.menu.is_some()) && !matches!(ev.kind, PointerEventKind::Press { .. }) {
                    continue;
                }
                self.off_bar(ev);
                continue;
            }
            let Some(oi) = self.out_of(&ev.surface) else { continue };
            match ev.kind {
                PointerEventKind::Enter { serial } => {
                    if let Some(p) = self.pointer.as_mut() {
                        p.out = Some(oi);
                        p.pos = ev.position;
                        p.wheel = 0.0;
                        (p.serial, p.cursor, p.held, p.part) = (serial, None, None, None);
                    }
                    self.hover(Some((oi, ev.position)));
                    self.point(oi, ev.position);
                }
                PointerEventKind::Leave { .. } => {
                    if let Some(p) = self.pointer.as_mut() {
                        (p.out, p.held) = (None, None);
                        if let Some(h) = p.part.take().filter(|h| h.drag) {
                            self.dirty = true;
                            if h.borrowed_keys {
                                self.keys_off();
                            }
                        }
                    }
                    self.hover(None);
                }
                PointerEventKind::Motion { .. } => {
                    let Some(p) = self.pointer.as_mut() else { continue };
                    p.out = Some(oi);
                    p.pos = ev.position;
                    // a press on the bar's own ground is a drag of the bar once the pointer has gone far enough: the
                    // pointer is the holding hand, the one sway shows on a window that is dragged (its name there is
                    // grab) and the pad shows too, a line shows where the bar would land, and nothing is lit until it
                    // is let go
                    if let Some(held) = p.held.as_mut() {
                        let (dx, dy) = (ev.position.0 - held.at.0, ev.position.1 - held.at.1);
                        held.drag |= dx.hypot(dy) >= bar::DRAG_START;
                        if held.drag {
                            self.shape(Cursor::Grab);
                            if !self.cfg.edge.side() {
                                self.follow(ev.position.1);
                            }
                            self.guide(ev.position);
                            continue;
                        }
                    }
                    // a press on a module's part is a drag of the module once the pointer has gone as far: the
                    // holding hand, a copy of the module under it and a line where it would land. The time's two
                    // are the bar's own: a press on them stays a click however far the pointer goes
                    if let Some(held) = p.part.as_mut() {
                        let (dx, dy) = (ev.position.0 - held.at.0, ev.position.1 - held.at.1);
                        let begin = !held.drag && held.id.is_empty() && held.module.is_some() && dx.hypot(dy) >= bar::DRAG_START;
                        held.drag |= begin;
                        if held.drag {
                            if begin && self.keys.is_none() {
                                held.borrowed_keys = true;
                                self.take_keys(self.outs[oi].name.clone(), None);
                            }
                            self.shape(Cursor::Grab);
                            self.drag_to(if self.cfg.edge.side() { ev.position.1 } else { ev.position.0 });
                            continue;
                        }
                    }
                    self.hover(Some((oi, ev.position)));
                    self.point(oi, ev.position);
                }
                PointerEventKind::Press { button, .. } => {
                    let button = match button {
                        BTN_LEFT => 1,
                        BTN_MIDDLE => 2,
                        BTN_RIGHT => 3,
                        _ => continue,
                    };
                    // the bar or a module is being dragged: another button pressed acts on nothing
                    if self
                        .pointer
                        .as_ref()
                        .is_some_and(|p| p.held.as_ref().is_some_and(|h| h.drag) || p.part.as_ref().is_some_and(|h| h.drag))
                    {
                        continue;
                    }
                    // the left button on a group's grip waits too: moved, it drags the whole group; let go, it is nothing
                    let grip = (button == 1)
                        .then(|| self.outs[oi].layout.grip_at(ev.position.0, ev.position.1))
                        .flatten()
                        .and_then(|g| g.modules.first().cloned());
                    let group = grip.is_some();
                    let grip = grip.or_else(|| {
                        self.outs[oi]
                            .layout
                            .module_grips
                            .iter()
                            .find(|g| button == 1 && g.rect.contains(ev.position.0, ev.position.1))
                            .and_then(|g| g.modules.first().cloned())
                    });
                    if let Some(first) = grip {
                        let held = Pressed {
                            borrowed_keys: false,
                            out: oi,
                            at: ev.position,
                            id: String::new(),
                            inside: (0, 0),
                            module: Some(first),
                            group,
                            drag: false,
                            to: None,
                            drawn: bar::Dragged::default(),
                        };
                        if let Some(p) = self.pointer.as_mut() {
                            p.part = Some(held);
                        }
                        continue;
                    }
                    // the left button on a module's sign, number or text waits for its release: let go there it is
                    // the click, and moved first it drags the module
                    let hit = self.outs[oi].layout.hit(ev.position.0, ev.position.1);
                    if let Some(i) = hit.filter(|i| button == 1 && self.outs[oi].layout.waits(*i)) {
                        let lay = &self.outs[oi].layout;
                        let (t, name) = (&lay.targets[i], lay.part(i).map(|(m, _)| m.to_string()));
                        let movable = name.filter(|n| self.modules.iter().any(|m| m.name == *n && m.group != bar::TIME));
                        let held = Pressed {
                            borrowed_keys: false,
                            out: oi,
                            at: ev.position,
                            id: t.id.clone(),
                            inside: (ev.position.0.floor() as i32 - t.rect.x, ev.position.1.floor() as i32 - t.rect.y),
                            module: movable,
                            group: false,
                            drag: false,
                            to: None,
                            drawn: bar::Dragged::default(),
                        };
                        if let Some(p) = self.pointer.as_mut() {
                            p.part = Some(held);
                        }
                        continue;
                    }
                    if button == 1 && hit.is_none() {
                        if let Some(p) = self.pointer.as_mut() {
                            p.held = Some(Held {
                                out: oi,
                                at: ev.position,
                                drag: false,
                                guide: None,
                                guide_edge: None,
                                copy: None,
                                copy_ready: false,
                            });
                        }
                    }
                    self.press(oi, ev.position, button);
                }
                PointerEventKind::Axis { vertical, .. } => {
                    // a wheel step each 15 px of scroll: up is 4, down is 5
                    let Some(p) = self.pointer.as_mut() else { continue };
                    p.wheel += vertical.absolute;
                    let steps = (p.wheel / WHEEL_STEP).trunc();
                    p.wheel -= steps * WHEEL_STEP;
                    for _ in 0..(steps.abs() as u32).min(8) {
                        self.press(oi, ev.position, if steps < 0.0 { 4 } else { 5 });
                    }
                }
                // the left button let go ends its hold; another button's release, with the left still down, does not
                // drop the bar
                PointerEventKind::Release { button, .. } => {
                    if button != BTN_LEFT {
                        continue;
                    }
                    // a module's part let go: the click it waited with, or the drop of what was dragged, where a
                    // drop moves something
                    if let Some(held) = self.pointer.as_mut().and_then(|p| p.part.take()) {
                        if held.drag {
                            if held.borrowed_keys {
                                self.keys_off();
                            }
                            self.dirty = true;
                            if let Some(mv) = held.to.filter(|_| {
                                oi == held.out
                                    && ev.position.1 >= 0.
                                    && ev.position.1 < self.outs[oi].layout.height as f64
                                    && ev.position.0 >= 0.
                                    && ev.position.0 < self.outs[oi].layout.width as f64
                            }) {
                                self.moved(&mv);
                            }
                        } else if let Some(out) = self
                            .outs
                            .get(held.out)
                            .filter(|o| !held.id.is_empty() && o.layout.hit(ev.position.0, ev.position.1) == o.layout.find(&held.id))
                        {
                            let press = out.layout.click_on(&held.id, held.inside.0, held.inside.1, &self.levels);
                            self.act(press);
                        }
                        self.hover(Some((oi, ev.position)));
                        self.point(oi, ev.position);
                        continue;
                    }
                    let Some(held) = self.pointer.as_mut().and_then(|p| p.held.take()) else {
                        continue;
                    };
                    if held.drag {
                        self.drop_bar(held.out, ev.position);
                    }
                    self.hover(Some((oi, ev.position)));
                    self.point(oi, ev.position);
                }
            }
        }
    }
}

impl ShmHandler for App {
    fn shm_state(&mut self) -> &mut Shm {
        &mut self.shm
    }
}

/// The viewporter and a catcher's viewport: neither says anything.
struct Viewed;

impl Dispatch2<WpViewporter, App> for Viewed {
    fn event(&self, _: &mut App, _: &WpViewporter, _: wp_viewporter::Event, _: &Connection, _: &QueueHandle<App>) {}
}

impl Dispatch2<WpViewport, App> for Viewed {
    fn event(&self, _: &mut App, _: &WpViewport, _: wp_viewport::Event, _: &Connection, _: &QueueHandle<App>) {}
}

/// The keyboard's events while a bar has the keys: evdev codes, read as the layout names them.
struct KeyData;

impl Dispatch2<WlKeyboard, App> for KeyData {
    fn event(&self, app: &mut App, _: &WlKeyboard, event: wl_keyboard::Event, _: &Connection, _: &QueueHandle<App>) {
        match event {
            wl_keyboard::Event::Keymap { fd, size, .. } => {
                app.kb.keymap(fd, size);
                app.kb_trace.keymaps += 1;
                app.write_state();
            }
            wl_keyboard::Event::Enter { surface, .. } => {
                app.kb_trace.on = true;
                app.keys_entered(&surface);
                app.write_state();
            }
            wl_keyboard::Event::Leave { .. } => {
                app.kb_trace.on = false;
                app.keys_left();
                app.write_state();
            }
            wl_keyboard::Event::Modifiers {
                mods_depressed,
                mods_latched,
                mods_locked,
                group,
                ..
            } => app.kb.modifiers(mods_depressed, mods_latched, mods_locked, group),
            wl_keyboard::Event::Key {
                key,
                state: WEnum::Value(KeyState::Pressed),
                ..
            } => {
                app.kb_trace.keys += 1;
                app.kb_trace.last_sym = app.kb.sym(key).unwrap_or(0);
                app.kb_trace.last_keys = app.keys.is_some();
                app.key(key);
                app.write_state();
            }
            // a leave is not the end of the keys, as on the pad: sway leaves and enters the same surface again
            // when a keyboard is configured (one plugged in, a layout changed), and Escape gives them back
            _ => {}
        }
    }
}

impl ProvidesRegistryState for App {
    fn registry(&mut self) -> &mut RegistryState {
        &mut self.registry
    }
    registry_handlers![OutputState, SeatState];
}

delegate_registry!(App);
delegate_dispatch2!(App);

/// Whether a mouse event is travel, the pointer's enter, leave or motion, which stays the mouse's own while a finger
/// holds the bar; a button or the wheel waits for the finger to lift (#186).
fn mouse_travel(kind: &PointerEventKind) -> bool {
    matches!(
        kind,
        PointerEventKind::Enter { .. } | PointerEventKind::Leave { .. } | PointerEventKind::Motion { .. }
    )
}

/// A pointer state with a button, or a finger, down on the bar's ground or on a module's part.
fn has_press(p: &Option<Ptr>) -> bool {
    p.as_ref().is_some_and(|p| p.held.is_some() || p.part.is_some())
}

/// The state a frame is drawn from: the finger's while it holds a press, else the pointer's. A finger's state is
/// the pointer's only while its events are run, and a frame is drawn after them; a mouse's buttons wait while a
/// finger holds, so one of the two holds a press at most.
fn pressing<'a>(pointer: &'a Option<Ptr>, finger: &'a Option<Ptr>) -> Option<&'a Ptr> {
    if has_press(finger) {
        finger.as_ref()
    } else {
        pointer.as_ref()
    }
}

/// The press on the bar's ground a frame is drawn from, if one is held.
fn held<'a>(pointer: &'a Option<Ptr>, finger: &'a Option<Ptr>) -> Option<&'a Held> {
    pressing(pointer, finger).and_then(|p| p.held.as_ref())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_frame_is_drawn_from_the_finger_while_it_holds_a_press() {
        let ptr = |x: f64, held: bool| {
            Some(Ptr {
                _wl: None,
                device: None,
                serial: 0,
                cursor: None,
                out: Some(0),
                pos: (x, 0.0),
                wheel: 0.0,
                held: held.then(|| Held {
                    out: 0,
                    at: (x, 0.0),
                    drag: true,
                    guide: None,
                    guide_edge: None,
                    copy: None,
                    copy_ready: false,
                }),
                part: None,
            })
        };
        let at = |pointer: &Option<Ptr>, finger: &Option<Ptr>| pressing(pointer, finger).map(|p| (p.pos.0, p.held.is_some()));
        // a finger drags the bar, the mouse rests elsewhere or there is none: the drag is the finger's
        assert_eq!(at(&ptr(1.0, false), &ptr(2.0, true)), Some((2.0, true)));
        assert_eq!(at(&None, &ptr(2.0, true)), Some((2.0, true)));
        // while the finger's events run the two are swapped: the drag is still the finger's
        assert_eq!(at(&ptr(2.0, true), &ptr(1.0, false)), Some((2.0, true)));
        // a finger down with no press, or none: the mouse's, hover and all
        assert_eq!(at(&ptr(1.0, false), &ptr(2.0, false)), Some((1.0, false)));
        assert_eq!(at(&ptr(1.0, true), &None), Some((1.0, true)));
        assert_eq!(at(&None, &None), None);
    }

    #[test]
    fn the_mouse_travels_while_a_finger_holds_and_its_buttons_wait() {
        use PointerEventKind as K;
        assert!(mouse_travel(&K::Enter { serial: 1 }) && mouse_travel(&K::Leave { serial: 1 }) && mouse_travel(&K::Motion { time: 1 }));
        assert!(!mouse_travel(&K::Press {
            time: 1,
            button: 0x110,
            serial: 1
        }));
        assert!(!mouse_travel(&K::Release {
            time: 1,
            button: 0x110,
            serial: 1
        }));
    }
}
