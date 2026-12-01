//! `spark-dialog lock`: the session's lock, on the compositor's own session
//! lock (ext-session-lock-v1). The compositor hides every screen before it
//! says the session is locked, and keeps it hidden until this program says
//! unlock after PAM let the person through: a lock that crashes leaves the
//! session locked, never open. Once the compositor says locked, the program
//! forks: the caller's process ends with 0, which is the proof that the
//! session is locked, and the lock goes on in the child.
//!
//! Every screen gets a surface with its wallpaper and the strip
//! (lock/ui.rs); the keys, a pointer's clicks and a finger's taps on any of
//! them type into the one password field.

use crate::auth::Turn;
use crate::draw::{Pic, Rgb, Step};
use crate::input;
use crate::lock::ui::{self, Hit, Layout};
use crate::lock::{Action, Lock};
use crate::login::key_of;
use crate::paint::{self, Font, Lib, Pixels};
use crate::palette::Palette;
use crate::secret::Secret;
use crate::sixel::{decode, Image};
use crate::xkb::{Composed, Keyboard};
use calloop::channel::{channel, Event as Msg, Sender};
use calloop::timer::{TimeoutAction, Timer};
use calloop::EventLoop;
use ratatui::crossterm::event::KeyEventKind;
use smithay_client_toolkit::compositor::{CompositorHandler, CompositorState};
use smithay_client_toolkit::dispatch2::Dispatch2;
use smithay_client_toolkit::output::{OutputHandler, OutputState};
use smithay_client_toolkit::reexports::calloop_wayland_source::WaylandSource;
use smithay_client_toolkit::registry::{ProvidesRegistryState, RegistryState};
use smithay_client_toolkit::seat::pointer::{PointerEvent, PointerEventKind, PointerHandler};
use smithay_client_toolkit::seat::touch::TouchHandler;
use smithay_client_toolkit::seat::{Capability, SeatHandler, SeatState};
use smithay_client_toolkit::session_lock::{SessionLock, SessionLockHandler, SessionLockState, SessionLockSurface, SessionLockSurfaceConfigure};
use smithay_client_toolkit::shm::slot::SlotPool;
use smithay_client_toolkit::shm::{Shm, ShmHandler};
use smithay_client_toolkit::{delegate_dispatch2, delegate_registry, registry_handlers};
use std::sync::{mpsc, Arc};
use std::time::Duration;
use wayland_client::globals::registry_queue_init;
use wayland_client::protocol::wl_keyboard::{self, KeyState, WlKeyboard};
use wayland_client::protocol::wl_output::{Transform, WlOutput};
use wayland_client::protocol::wl_pointer::WlPointer;
use wayland_client::protocol::wl_seat::WlSeat;
use wayland_client::protocol::wl_shm;
use wayland_client::protocol::wl_surface::WlSurface;
use wayland_client::protocol::wl_touch::WlTouch;
use wayland_client::{Connection, QueueHandle, WEnum};

const USAGE: &str = "spark-dialog lock -- the session's lock, on the compositor's session lock

  spark-dialog lock [--font FONT] [--picture FILE] [--picture SCREEN=FILE]
                    [--ground RRGGBB] [--service NAME] [--stay]

Exits 0 once the session is locked (the lock goes on in its own process),
1 when the compositor refused (another lock holds the session), 2 on a
bad option, 3 when there is no compositor with a session lock. --stay
keeps the lock in this process: it exits 0 when the person unlocked.
--picture is a PNG, the screens' ground; SCREEN=FILE one screen's own.
The palette is the environment's HEX_* and PANEL_* colors.
";

const BTN_LEFT: u32 = 0x110;
/// The PAM service spark-shell writes for the lock.
pub const SERVICE: &str = "spark-shell-lock";

#[derive(Debug, PartialEq)]
pub struct Args {
    pub font: String,
    /// The pictures: (None, file) every screen's, (Some(screen), file) one screen's.
    pub pictures: Vec<(Option<String>, String)>,
    pub ground: Option<Rgb>,
    pub service: String,
    pub stay: bool,
}

pub fn args(v: &[String]) -> Result<Args, String> {
    let mut a = Args {
        font: "monospace 12".into(),
        pictures: vec![],
        ground: None,
        service: SERVICE.into(),
        stay: false,
    };
    let mut it = v.iter();
    while let Some(o) = it.next() {
        let mut val = || it.next().cloned().ok_or(format!("{o} needs a value"));
        match o.as_str() {
            "--font" => a.font = val()?,
            "--picture" => {
                let p = val()?;
                match p.split_once('=') {
                    Some((screen, file)) if !screen.is_empty() && !screen.contains('/') => a.pictures.push((Some(screen.into()), file.into())),
                    _ => a.pictures.push((None, p)),
                }
            }
            "--ground" => {
                let g = val()?;
                a.ground = Some(
                    crate::palette::hex(&g)
                        .map(|c| match c {
                            crate::grid::Color::Rgb(r, gg, b) => [r, gg, b],
                            _ => [0, 0, 0],
                        })
                        .ok_or(format!("{g}: a ground is RRGGBB"))?,
                );
            }
            "--service" => {
                let s = val()?;
                if s.is_empty() || !s.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') {
                    return Err(format!("{s}: a service is a PAM file's name"));
                }
                a.service = s;
            }
            "--stay" => a.stay = true,
            "-h" | "--help" => return Err(String::new()),
            other => return Err(format!("{other}: not an option here")),
        }
    }
    Ok(a)
}

/// What the other threads hand the lock's loop.
enum Ev {
    /// PAM's next turn, with what it said on the way.
    Turn(Turn, Vec<String>),
    /// A picture read: its screen's name (None: every screen's), or nothing when the file is no PNG this can read.
    Picture(Option<String>, Option<Arc<Image>>),
}

/// One screen's surface.
struct Screen {
    output: WlOutput,
    name: Option<String>,
    surface: SessionLockSurface,
    size: (u32, u32),
    scale: i32,
    layout: Layout,
    /// The picture fitted to this screen, and the size it was fitted to.
    fitted: Option<((u32, u32), Arc<Pic>)>,
}

struct State {
    registry: RegistryState,
    outputs: OutputState,
    seats: SeatState,
    compositor: CompositorState,
    shm: Shm,
    pool: Option<SlotPool>,
    lock_state: SessionLockState,
    lock: Option<SessionLock>,
    /// Exit with this once the loop turns: Some(0) unlocked, Some(1) refused.
    done: Option<i32>,
    screens: Vec<Screen>,
    lib: Option<Lib>,
    font: Option<Font>,
    a: Args,
    pal: Palette,
    ground: Rgb,
    kb: Keyboard,
    keyboard: Option<WlKeyboard>,
    pointer: Option<WlPointer>,
    touch: Option<WlTouch>,
    /// Where the pointer is: its surface and pixel.
    at: Option<(WlSurface, f64, f64)>,
    /// A finger down: its id, surface and pixel. It acts when it lifts.
    finger: Option<(i32, WlSurface, f64, f64)>,
    model: Lock,
    clock: String,
    /// Every screen's picture, and the screens' own.
    picture: Option<Arc<Image>>,
    own: Vec<(String, Arc<Image>)>,
    tx: Sender<Ev>,
    /// Where the person's answers to PAM's questions go (None: they stepped back).
    reply: Option<mpsc::Sender<Option<Secret>>>,
    conn: Connection,
    qh: QueueHandle<State>,
    forked: bool,
}

fn rgb(c: crate::grid::Color, or: Rgb) -> Rgb {
    match c {
        crate::grid::Color::Rgb(r, g, b) => [r, g, b],
        _ => or,
    }
}

/// A picture over a box of w by h pixels, its middle kept: cut to the box's shape, then sized to it.
fn cover(img: &Image, w: u32, h: u32) -> Image {
    let (iw, ih) = (img.w as f64, img.h as f64);
    let k = (w as f64 / iw).max(h as f64 / ih);
    let (cw, ch) = ((w as f64 / k).round().max(1.0) as u32, (h as f64 / k).round().max(1.0) as u32);
    let (x0, y0) = ((img.w.saturating_sub(cw)) / 2, (img.h.saturating_sub(ch)) / 2);
    let mut rgba = Vec::with_capacity((cw * ch * 4) as usize);
    for y in 0..ch.min(img.h) {
        for x in 0..cw.min(img.w) {
            rgba.extend_from_slice(&img.pixel(x0 + x, y0 + y));
        }
    }
    let cut = Image::from_rgba(cw.min(img.w), ch.min(img.h), &rgba).unwrap_or_else(|| img.clone());
    cut.resized(w, h)
}

impl State {
    /// The user this process runs as.
    fn user() -> String {
        unsafe {
            let pw = libc::getpwuid(libc::getuid());
            if pw.is_null() || (*pw).pw_name.is_null() {
                return String::new();
            }
            std::ffi::CStr::from_ptr((*pw).pw_name).to_string_lossy().into_owned()
        }
    }

    fn screen_of(&self, s: &WlSurface) -> Option<usize> {
        self.screens.iter().position(|x| x.surface.wl_surface() == s)
    }

    /// The surface for a screen, once the session is locked.
    fn add_screen(&mut self, output: WlOutput) {
        let Some(lock) = &self.lock else { return };
        if self.screens.iter().any(|s| s.output == output) {
            return;
        }
        let name = self.outputs.info(&output).and_then(|i| i.name);
        let scale = self.outputs.info(&output).map(|i| i.scale_factor.max(1)).unwrap_or(1);
        let surface = lock.create_lock_surface(self.compositor.create_surface(&self.qh), &output, &self.qh);
        self.screens.push(Screen {
            output,
            name,
            surface,
            size: (0, 0),
            scale,
            layout: Layout::default(),
            fitted: None,
        });
    }

    fn draw_all(&mut self) {
        for i in 0..self.screens.len() {
            self.draw(i);
        }
    }

    fn draw(&mut self, i: usize) {
        let (Some(lib), Some(font)) = (&self.lib, &self.font) else { return };
        let s = &mut self.screens[i];
        let (w, h) = s.size;
        if w == 0 || h == 0 {
            return;
        }
        let scale = s.scale.max(1);
        let (bw, bh) = (w as i32 * scale, h as i32 * scale);
        let own = s.name.as_ref().and_then(|n| self.own.iter().find(|(m, _)| m == n)).map(|(_, p)| p.clone());
        let picture = own.or_else(|| self.picture.clone());
        if let Some(img) = &picture {
            if s.fitted.as_ref().is_none_or(|(sz, _)| *sz != (bw as u32, bh as u32)) {
                s.fitted = Some(((bw as u32, bh as u32), Arc::new(Pic::of(&cover(img, bw as u32, bh as u32)))));
            }
        }
        let mut steps = vec![Step::Fill {
            x: 0.0,
            y: 0.0,
            w: w as f64,
            h: h as f64,
            color: self.ground,
        }];
        if let (Some(_), Some((_, pic))) = (&picture, &s.fitted) {
            steps.push(Step::Picture {
                x: 0.0,
                y: 0.0,
                scale: scale as f64,
                pic: pic.clone(),
            });
        }
        let (strip, layout) = ui::main(&self.model, &self.pal, font.cell, h as f64, &self.clock);
        steps.extend(strip);
        s.layout = layout;
        let pool = match &mut self.pool {
            Some(p) => p,
            None => {
                let Ok(p) = SlotPool::new((bw * bh * 4) as usize, &self.shm) else { return };
                self.pool.insert(p)
            }
        };
        let Ok((buffer, data)) = pool.create_buffer(bw, bh, bw * 4, wl_shm::Format::Argb8888) else {
            return;
        };
        let px = Pixels {
            data,
            w: bw,
            h: bh,
            stride: bw * 4,
            scale: scale as f64,
        };
        if !paint::paint(lib, font, px, &steps) {
            return;
        }
        let surface = s.surface.wl_surface();
        surface.set_buffer_scale(scale);
        if buffer.attach_to(surface).is_ok() {
            surface.damage_buffer(0, 0, bw, bh);
            surface.commit();
        }
    }

    /// What the model asks for, run.
    fn act(&mut self, a: Option<Action>) {
        match a {
            None => {}
            Some(Action::Unlock) => {
                let pass = self.model.take_password();
                let (reply, replies) = mpsc::channel::<Option<Secret>>();
                self.reply = Some(reply);
                let tx = self.tx.clone();
                let (service, user) = (self.a.service.clone(), self.model.user.clone());
                let spawned = std::thread::Builder::new().name("pam".into()).spawn(move || {
                    let mut ask = |t: Turn, said: Vec<String>| -> Option<Secret> {
                        tx.send(Ev::Turn(t, said)).ok()?;
                        replies.recv().ok().flatten()
                    };
                    let (t, said) = crate::pam::authenticate(&service, &user, pass, None, &mut ask);
                    let _ = tx.send(Ev::Turn(t, said));
                });
                if spawned.is_err() {
                    self.model.turn(Turn::Failed("no thread for the check".into()), &[]);
                }
            }
            Some(Action::Answer) => {
                let a = self.model.take_answer();
                if let Some(r) = &self.reply {
                    let _ = r.send(Some(a));
                }
            }
            Some(Action::Cancel) => {
                if let Some(r) = &self.reply {
                    let _ = r.send(None);
                }
            }
        }
        self.draw_all();
    }

    /// A click or a tap at (x, y) of a screen's surface.
    fn tap(&mut self, s: &WlSurface, x: f64, y: f64) {
        let Some(i) = self.screen_of(s) else { return };
        let hit = ui::hit(&self.model, &self.screens[i].layout, x, y);
        let a = match hit {
            Some(Hit::Pad(p)) => self.model.press(p),
            Some(Hit::Key(k)) => self.model.key(k),
            // a click or a tap on the field brings the keypad
            Some(Hit::Field) => {
                self.model.touched();
                None
            }
            None => None,
        };
        self.act(a);
    }

    fn key_down(&mut self, evdev: u32) {
        let Some(sym) = self.kb.sym(evdev) else { return };
        let mut acts = vec![];
        match self.kb.compose(sym) {
            Composed::Held => return,
            Composed::Text(text) => {
                for c in text.chars().filter(|c| !c.is_control()) {
                    acts.push(self.model.key(crate::login::Key::Char(c)));
                }
            }
            Composed::Key => {
                if let Some(k) = input::key(sym, self.kb.text(sym), self.kb.mods(), KeyEventKind::Press).and_then(|k| key_of(k.code, k.modifiers)) {
                    acts.push(self.model.key(k));
                }
            }
        }
        for a in acts {
            self.act(a);
        }
    }

    /// The session is locked: in the child, from here on. The screens get their surfaces, the pictures are read
    /// aside, the face is opened.
    fn begin(&mut self) {
        if !self.a.stay && !self.forked {
            self.forked = true;
            // the compositor has hidden every screen: the caller hears 0, and the lock goes on in the child
            let _ = self.conn.flush();
            match unsafe { libc::fork() } {
                0 => unsafe {
                    libc::setsid();
                },
                -1 => {}
                _ => unsafe { libc::_exit(0) },
            }
        }
        self.lib = Lib::open().ok();
        self.font = self
            .lib
            .as_ref()
            .and_then(|l| Font::new(l, &self.a.font, 1.0).or_else(|| Font::new(l, "monospace 12", 1.0)));
        let tx = self.tx.clone();
        let pictures = self.a.pictures.clone();
        let _ = std::thread::Builder::new().name("pictures".into()).spawn(move || {
            for (screen, file) in pictures {
                // a stranger's picture is read here, apart: the screens are hidden already, and a bad file leaves the ground
                let img = std::fs::read(&file).ok().and_then(|b| decode(&b)).map(Arc::new);
                if tx.send(Ev::Picture(screen, img)).is_err() {
                    return;
                }
            }
        });
        let outs: Vec<WlOutput> = self.outputs.outputs().collect();
        for o in outs {
            self.add_screen(o);
        }
    }
}

pub fn main() -> ! {
    let v: Vec<String> = std::env::args().skip(2).collect();
    let a = match args(&v) {
        Ok(a) => a,
        Err(e) if e.is_empty() => {
            print!("{USAGE}");
            std::process::exit(0);
        }
        Err(e) => {
            eprintln!("spark-dialog lock -- {e}");
            std::process::exit(2);
        }
    };
    let fail = |why: &str| -> ! {
        eprintln!("spark-dialog lock -- {why}");
        std::process::exit(3)
    };
    if !wayland_sys::client::is_lib_available() {
        fail("libwayland-client.so.0 is missing");
    }
    let Ok(conn) = Connection::connect_to_env() else {
        fail("no Wayland compositor here (WAYLAND_DISPLAY)")
    };
    let Ok((globals, queue)) = registry_queue_init::<State>(&conn) else {
        fail("the compositor's globals could not be read")
    };
    let qh = queue.handle();
    let Ok(mut event_loop) = EventLoop::<State>::try_new() else {
        fail("no event loop")
    };
    let handle = event_loop.handle();
    let Ok(compositor) = CompositorState::bind(&globals, &qh) else {
        fail("the compositor has no wl_compositor")
    };
    let Ok(shm) = Shm::bind(&globals, &qh) else {
        fail("the compositor has no wl_shm")
    };
    let lock_state = SessionLockState::new(&globals, &qh);
    let Ok(kb) = Keyboard::new() else {
        fail("libxkbcommon is missing (the keyboard's layouts)")
    };
    let (tx, rx) = channel::<Ev>();
    let pal = Palette::from_env();
    let ground = a.ground.unwrap_or_else(|| rgb(pal.surface, [0x1f; 3]));
    let user = State::user();
    let mut state = State {
        registry: RegistryState::new(&globals),
        outputs: OutputState::new(&globals, &qh),
        seats: SeatState::new(&globals, &qh),
        compositor,
        shm,
        pool: None,
        lock_state,
        lock: None,
        done: None,
        screens: vec![],
        lib: None,
        font: None,
        a,
        pal,
        ground,
        kb,
        keyboard: None,
        pointer: None,
        touch: None,
        at: None,
        finger: None,
        model: Lock::new(&user, &crate::machine::host(), &crate::machine::distro()),
        clock: crate::machine::clock(),
        picture: None,
        own: vec![],
        tx,
        reply: None,
        conn: conn.clone(),
        qh: qh.clone(),
        forked: false,
    };
    match state.lock_state.lock(&qh) {
        Ok(l) => state.lock = Some(l),
        Err(_) => fail("the compositor has no session lock (ext-session-lock-v1)"),
    }
    let ok = handle
        .insert_source(rx, |m, _, s: &mut State| {
            let Msg::Msg(e) = m else { return };
            match e {
                Ev::Turn(t, said) => {
                    let ends = !matches!(t, Turn::Ask { .. });
                    if ends {
                        s.reply = None;
                    }
                    if s.model.turn(t, &said) {
                        if let Some(l) = &s.lock {
                            l.unlock();
                        }
                        let _ = s.conn.roundtrip();
                        s.done = Some(0);
                        return;
                    }
                    s.draw_all();
                }
                Ev::Picture(screen, img) => {
                    let Some(img) = img else { return };
                    match screen {
                        Some(n) => s.own.push((n, img)),
                        None => s.picture = Some(img),
                    }
                    for sc in &mut s.screens {
                        sc.fitted = None;
                    }
                    s.draw_all();
                }
            }
        })
        .is_ok()
        && handle
            .insert_source(Timer::from_duration(Duration::from_secs(1)), |_, _, s: &mut State| {
                let now = crate::machine::clock();
                if now != s.clock {
                    s.clock = now;
                    s.draw_all();
                }
                TimeoutAction::ToDuration(Duration::from_secs(5))
            })
            .is_ok()
        && WaylandSource::new(conn, queue).insert(handle.clone()).is_ok();
    if !ok {
        fail("the event loop");
    }
    loop {
        if event_loop.dispatch(None, &mut state).is_err() {
            // the compositor is gone: a session it ended is no session to keep locked
            std::process::exit(if state.forked { 0 } else { 1 });
        }
        if let Some(code) = state.done {
            std::process::exit(code);
        }
    }
}

impl SessionLockHandler for State {
    fn locked(&mut self, _: &Connection, _: &QueueHandle<Self>, _: SessionLock) {
        self.begin();
    }

    fn finished(&mut self, _: &Connection, _: &QueueHandle<Self>, _: SessionLock) {
        // refused (another lock holds the session), or ended by the compositor
        self.done = Some(if self.forked { 0 } else { 1 });
    }

    fn configure(&mut self, _: &Connection, _: &QueueHandle<Self>, surface: SessionLockSurface, c: SessionLockSurfaceConfigure, _: u32) {
        let Some(i) = self.screen_of(surface.wl_surface()) else { return };
        self.screens[i].size = c.new_size;
        self.draw(i);
    }
}

impl CompositorHandler for State {
    fn scale_factor_changed(&mut self, _: &Connection, _: &QueueHandle<Self>, s: &WlSurface, factor: i32) {
        if let Some(i) = self.screen_of(s) {
            self.screens[i].scale = factor.max(1);
            self.draw(i);
        }
    }
    fn transform_changed(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlSurface, _: Transform) {}
    fn frame(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlSurface, _: u32) {}
    fn surface_enter(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlSurface, _: &WlOutput) {}
    fn surface_leave(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlSurface, _: &WlOutput) {}
}

impl OutputHandler for State {
    fn output_state(&mut self) -> &mut OutputState {
        &mut self.outputs
    }
    /// A screen plugged in while locked gets its own surface: the compositor hides it until then.
    fn new_output(&mut self, _: &Connection, _: &QueueHandle<Self>, o: WlOutput) {
        self.add_screen(o);
    }
    fn update_output(&mut self, _: &Connection, _: &QueueHandle<Self>, o: WlOutput) {
        if let Some(i) = self.screens.iter().position(|s| s.output == o) {
            self.screens[i].name = self.outputs.info(&o).and_then(|n| n.name);
        }
    }
    fn output_destroyed(&mut self, _: &Connection, _: &QueueHandle<Self>, o: WlOutput) {
        self.screens.retain(|s| s.output != o);
    }
}

impl SeatHandler for State {
    fn seat_state(&mut self) -> &mut SeatState {
        &mut self.seats
    }
    fn new_seat(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlSeat) {}
    fn new_capability(&mut self, _: &Connection, qh: &QueueHandle<Self>, seat: WlSeat, cap: Capability) {
        if cap == Capability::Keyboard && self.keyboard.is_none() {
            self.keyboard = Some(seat.get_keyboard(qh, KeyData));
        }
        if cap == Capability::Pointer && self.pointer.is_none() {
            self.pointer = self.seats.get_pointer(qh, &seat).ok();
        }
        if cap == Capability::Touch && self.touch.is_none() {
            self.touch = self.seats.get_touch(qh, &seat).ok();
        }
    }
    fn remove_capability(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlSeat, cap: Capability) {
        match cap {
            Capability::Keyboard => {
                if let Some(k) = self.keyboard.take() {
                    k.release();
                }
            }
            Capability::Pointer => self.pointer = None,
            Capability::Touch => self.touch = None,
            _ => {}
        }
    }
    fn remove_seat(&mut self, _: &Connection, _: &QueueHandle<Self>, _: WlSeat) {}
}

impl PointerHandler for State {
    fn pointer_frame(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlPointer, events: &[PointerEvent]) {
        for e in events {
            let (x, y) = e.position;
            match e.kind {
                PointerEventKind::Enter { .. } | PointerEventKind::Motion { .. } => self.at = Some((e.surface.clone(), x, y)),
                PointerEventKind::Leave { .. } => self.at = None,
                PointerEventKind::Press { button: BTN_LEFT, .. } => self.tap(&e.surface.clone(), x, y),
                _ => {}
            }
        }
    }
}

impl TouchHandler for State {
    fn down(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, _: u32, surface: WlSurface, id: i32, p: (f64, f64)) {
        if !self.model.keypad.shown {
            // a finger asks for the keypad: it comes up, and this touch types nothing
            self.model.touched();
            self.finger = None;
            self.draw_all();
            return;
        }
        self.finger = Some((id, surface, p.0, p.1));
    }
    fn up(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, _: u32, id: i32) {
        if let Some((fid, surface, x, y)) = self.finger.take() {
            if fid == id {
                self.tap(&surface, x, y);
            }
        }
    }
    fn motion(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, id: i32, p: (f64, f64)) {
        // a finger that slides off its key presses nothing
        if let Some((fid, _, x, y)) = &self.finger {
            if *fid == id && ((p.0 - x).abs() > 12.0 || (p.1 - y).abs() > 12.0) {
                self.finger = None;
            }
        }
    }
    fn shape(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: i32, _: f64, _: f64) {}
    fn orientation(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: i32, _: f64) {}
    fn cancel(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch) {
        self.finger = None;
    }
}

impl ShmHandler for State {
    fn shm_state(&mut self) -> &mut Shm {
        &mut self.shm
    }
}

/// The keyboard's events: evdev codes, read through the layout the compositor hands over.
struct KeyData;

impl Dispatch2<WlKeyboard, State> for KeyData {
    fn event(&self, s: &mut State, _: &WlKeyboard, event: wl_keyboard::Event, _: &Connection, _: &QueueHandle<State>) {
        match event {
            wl_keyboard::Event::Keymap { fd, size, .. } => s.kb.keymap(fd, size),
            wl_keyboard::Event::Leave { .. } => s.kb.compose_reset(),
            wl_keyboard::Event::Modifiers {
                mods_depressed,
                mods_latched,
                mods_locked,
                group,
                ..
            } => s.kb.modifiers(mods_depressed, mods_latched, mods_locked, group),
            wl_keyboard::Event::Key {
                key,
                state: WEnum::Value(KeyState::Pressed),
                ..
            } => s.key_down(key),
            _ => {}
        }
    }
}

impl ProvidesRegistryState for State {
    fn registry(&mut self) -> &mut RegistryState {
        &mut self.registry
    }
    registry_handlers![OutputState, SeatState];
}

delegate_registry!(State);
delegate_dispatch2!(State);

#[cfg(test)]
mod tests {
    use super::*;

    fn v(a: &[&str]) -> Vec<String> {
        a.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn the_options_name_the_pictures_the_ground_and_the_service() {
        let a = args(&v(&[
            "--font",
            "Monaspace Krypton 12",
            "--picture",
            "/w.png",
            "--picture",
            "DP-1=/p.png",
            "--ground",
            "0c1814",
            "--stay",
        ]))
        .unwrap();
        assert_eq!(a.font, "Monaspace Krypton 12");
        assert_eq!(a.pictures, vec![(None, "/w.png".into()), (Some("DP-1".into()), "/p.png".into())]);
        assert_eq!(a.ground, Some([0x0c, 0x18, 0x14]));
        assert_eq!(a.service, SERVICE);
        assert!(a.stay);
        assert!(args(&v(&["--service", "../etc/passwd"])).is_err());
        assert!(args(&v(&["--ground", "nope"])).is_err());
        assert!(args(&v(&["--what"])).is_err());
        assert_eq!(args(&v(&["-h"])).unwrap_err(), "");
    }

    #[test]
    fn a_picture_covers_its_box_with_its_middle() {
        // 4 by 2: two red columns, two blue; over a 2 by 2 box the middle two columns stay, one red, one blue
        let mut rgba = vec![];
        for _ in 0..2 {
            rgba.extend_from_slice(&[255, 0, 0, 255, 255, 0, 0, 255, 0, 0, 255, 255, 0, 0, 255, 255]);
        }
        let img = Image::from_rgba(4, 2, &rgba).unwrap();
        let c = cover(&img, 2, 2);
        assert_eq!((c.w, c.h), (2, 2));
        assert_eq!(c.pixel(0, 0), [255, 0, 0, 255]);
        assert_eq!(c.pixel(1, 0), [0, 0, 255, 255]);
    }
}
