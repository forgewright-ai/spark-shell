//! `spark-dialog lock`: the session's lock, on the compositor's own session
//! lock (ext-session-lock-v1). The compositor hides every screen before it
//! says the session is locked, and keeps it hidden until this program says
//! unlock after PAM let the person through: a lock that crashes leaves the
//! session locked, never open. Once the compositor says locked, the program
//! forks: the caller's process ends with 0, which is the proof that the
//! session is locked, and the lock goes on in the child.
//!
//! At rest every screen shows its wallpaper and the lock's sign. A key, a
//! click or a touch brings the session's card (component/session) on every
//! screen, and with it a talk with PAM, which leads: the card asks what PAM
//! asks and waits where it waits. PAM runs in a worker of its own
//! (`spark-dialog pam`), so a wait for a device ends when the person steps
//! back, and a module that crashes takes the worker, not the lock. A touch
//! brings the secure keyboard, in its own panel at the foot: the card never
//! moves for it.

use crate::draw::{Cell, Pic, Rgb, Step};
use crate::input;
use crate::keypad::{
    self,
    standard::{Act, Repeat},
};
use crate::login::{key_of, local_key, Key};
use crate::paint::{self, Font, Lib, Pixels};
use crate::palette::Palette;
use crate::secret::Secret;
use crate::session::{Layout, Target};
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
use spark_session::auth::Turn;
use spark_session::card::{self, Card, Hit, Sign};
use spark_session::greetd::Talk;
use spark_session::lock::{Action, Lock, Stage};
use std::io::{Read, Write};
use std::process::{Child, Command, Stdio};
use std::sync::{mpsc, Arc};
use std::time::{Duration, Instant};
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
                    [--ground RRGGBB] [--service NAME] [--vault FILE] [--stay]

Exits 0 once the session is locked (the lock goes on in its own process),
1 when the compositor refused (another lock holds the session), 2 on a
bad option, 3 when there is no compositor with a session lock. --stay
keeps the lock in this process: it exits 0 when the person unlocked.
--picture is a PNG, the screens' ground; SCREEN=FILE one screen's own.
--vault is spark-shell's vault.py: the vault closes once the session is
locked, and when PAM let the person through with no password (a finger, a
key), the card asks for the vault's. The palette is the environment's
HEX_* and PANEL_* colors.
";

const BTN_LEFT: u32 = 0x110;
/// The PAM service spark-shell writes for the lock.
pub const SERVICE: &str = "spark-shell-lock";
/// A card nobody uses goes back to rest after this, its talk and what was typed with it.
const CARD_IDLE: Duration = Duration::from_secs(60);
/// The most a picture file may be: a wallpaper is a few MB; a larger file is no picture the lock reads.
const PICTURE_MOST: u64 = 64 * 1024 * 1024;
/// The vault's helper gets this long to answer.
const VAULT_WAIT: Duration = Duration::from_secs(10);

#[derive(Debug, PartialEq)]
pub struct Args {
    pub font: String,
    /// The pictures: (None, file) every screen's, (Some(screen), file) one screen's.
    pub pictures: Vec<(Option<String>, String)>,
    pub ground: Option<Rgb>,
    pub service: String,
    pub vault: Option<String>,
    pub stay: bool,
}

pub fn args(v: &[String]) -> Result<Args, String> {
    let mut a = Args {
        font: "monospace 12".into(),
        pictures: vec![],
        ground: None,
        service: SERVICE.into(),
        vault: None,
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
                if !spark_session::pam::service_ok(&s) {
                    return Err(format!("{s}: a service is a PAM file's name"));
                }
                a.service = s;
            }
            "--vault" => {
                let f = val()?;
                if !f.starts_with('/') || f.chars().any(char::is_control) {
                    return Err(format!("{f}: the vault's helper is an absolute path"));
                }
                a.vault = Some(f);
            }
            "--stay" => a.stay = true,
            "-h" | "--help" => return Err(String::new()),
            other => return Err(format!("{other}: not an option here")),
        }
    }
    Ok(a)
}

/// `spark-dialog pam --service NAME`: the lock's PAM worker. One check of this process's own account, told in
/// greetd's messages on stdin and stdout (spark_session::pam::serve). The lock starts it; nothing else needs it.
pub fn worker() -> ! {
    let v: Vec<String> = std::env::args().skip(2).collect();
    let service = match v.as_slice() {
        [o, s] if o == "--service" && spark_session::pam::service_ok(s) => s.clone(),
        _ => {
            eprintln!("spark-dialog pam --service NAME -- the lock's PAM worker, which the lock starts");
            std::process::exit(2);
        }
    };
    // stdin and stdout as plain files, no buffer of the library's own: an answer lives in the frame read, which is
    // zeroed, and in no copy beside it
    use std::os::fd::FromRawFd;
    let (mut input, mut output) = unsafe { (std::fs::File::from_raw_fd(0), std::fs::File::from_raw_fd(1)) };
    let code = spark_session::pam::serve(&mut input, &mut output, &service, None);
    std::process::exit(code)
}

/// What the other threads hand the lock's loop.
enum Ev {
    /// PAM's next turn, from the talk of this number.
    Turn(u64, Turn),
    /// A picture read: its screen's name (None: every screen's), or nothing when the file is no PNG this can read.
    Picture(Option<String>, Option<Arc<Image>>),
    /// The vault's state after PAM let the person through: closed or not.
    Vault(bool),
    /// The vault's password tried: open or not.
    Opened(bool),
}

/// What the talk's thread is told: an answer, go on after a message, or end.
enum Reply {
    Answer(Secret),
    GoOn,
}

/// The worker's two pipes, as one stream for the talk.
struct Pipes {
    from: std::process::ChildStdout,
    to: std::process::ChildStdin,
}

impl Read for Pipes {
    fn read(&mut self, b: &mut [u8]) -> std::io::Result<usize> {
        self.from.read(b)
    }
}

impl Write for Pipes {
    fn write(&mut self, b: &[u8]) -> std::io::Result<usize> {
        self.to.write(b)
    }
    fn flush(&mut self) -> std::io::Result<()> {
        self.to.flush()
    }
}

/// The talk on now: its number, its worker, where the person's side of it goes.
struct Worker {
    child: Child,
    reply: mpsc::Sender<Reply>,
}

/// One screen's surface.
struct Screen {
    output: WlOutput,
    name: Option<String>,
    surface: SessionLockSurface,
    size: (u32, u32),
    scale: i32,
    layout: Option<(Layout, Card)>,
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
    key_pal: Palette,
    ground: Rgb,
    kb: Keyboard,
    keyboard: Option<WlKeyboard>,
    pointer: Option<WlPointer>,
    touch: Option<WlTouch>,
    /// A finger down: its id, surface and pixel. Only erase acts before lift.
    finger: Option<(i32, WlSurface, f64, f64)>,
    erase: Option<Repeat<()>>,
    model: Lock,
    clock: String,
    /// Every screen's picture, and the screens' own.
    picture: Option<Arc<Image>>,
    own: Vec<(String, Arc<Image>)>,
    tx: Sender<Ev>,
    /// The talk on now, and the number of the last one begun: a turn from an older talk is dropped.
    worker: Option<Worker>,
    talk: u64,
    /// When a key, a click or a touch last came: a card left alone goes back to rest.
    used: Instant,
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
    img.centered_resize(cw, ch, w, h)
}

/// The greeter and its inert preview paint the same ground with the first
/// card. Cache the fitted picture, including across password keystrokes.
#[derive(Default)]
pub struct Ground {
    fitted: Option<((u32, u32), Vec<Step>)>,
}

fn device_color(key: &str, fallback: Rgb) -> Rgb {
    std::env::var(key)
        .ok()
        .and_then(|s| crate::palette::hex(&s))
        .map_or(fallback, |c| rgb(c, fallback))
}

impl Ground {
    pub fn frame(&mut self, size: (u32, u32), art: bool, face: Vec<Step>) -> Vec<Step> {
        if self.fitted.as_ref().is_none_or(|(old, _)| *old != size) {
            let (w, h) = size;
            let mut steps = vec![Step::Fill {
                x: 0.,
                y: 0.,
                w: w as f64,
                h: h as f64,
                color: device_color("HEX_BG", [32, 36, 43]),
            }];
            if art && (1..=8192).contains(&w) && (1..=8192).contains(&h) && w * h <= 16_777_216 {
                if let Some(image) = std::env::var_os("DEVICE_ART")
                    .filter(|p| !p.is_empty())
                    .and_then(|p| std::fs::read(p).ok())
                    .and_then(|b| decode(&b))
                {
                    steps.push(Step::Picture {
                        x: 0.,
                        y: 0.,
                        scale: 1.,
                        pic: Arc::new(Pic::of(&cover(&image, w, h))),
                    });
                }
            }
            self.fitted = Some((size, steps));
        }
        let mut steps = self.fitted.as_ref().unwrap().1.clone();
        steps.extend(face);
        steps
    }
}

/// A still of the installed animation. The saver itself supplies text and
/// roles, as on the idle terminal. No user's program or file is opened here.
fn saver_face(font: &Font, size: (f64, f64), data: &str) -> Option<Vec<Step>> {
    let (lines, roles): (Vec<String>, Vec<String>) = serde_json::from_str(data).ok()?;
    let cell = font.cell;
    let mut steps = Vec::new();
    let y = (size.1 - lines.len() as f64 * cell.h) * 0.5;
    for (n, (line, style)) in lines.iter().zip(roles).enumerate() {
        for (i, (c, k)) in line.chars().zip(style.chars()).enumerate() {
            if c.is_whitespace() || c.is_control() {
                continue;
            }
            let key = match k {
                'a' => "HEX_ACCENT",
                'm' => "PANEL_MUTED",
                _ => "HEX_FG",
            };
            steps.push(Step::Text {
                x: i as f64 * cell.w,
                y: y + n as f64 * cell.h,
                text: c.to_string(),
                size: crate::draw::Size::Main,
                color: device_color(key, [230; 3]),
                bold: k == 'b',
            });
        }
    }
    Some(steps)
}

/// Idle's actual block clock and date arrive from clock_rows. Only Art has a
/// plate. This function has no access to the session, input or credentials.
/// `y` is the clock's first row: the text clock's row h-7, its date on h-1.
fn idle_face(cell: Cell, y: f64, clock: &str, date: &str, art: bool) -> Vec<Step> {
    let mut steps = Vec::new();
    for (n, line) in clock.lines().take(5).enumerate().chain(std::iter::once((6, date))) {
        let top = y + n as f64 * cell.h;
        if art {
            steps.push(Step::Fill {
                x: cell.w,
                y: top,
                w: (line.chars().count() + 2) as f64 * cell.w,
                h: cell.h,
                color: device_color("HEX_BG", [32, 36, 43]),
            });
        }
        steps.push(Step::Text {
            x: 2. * cell.w,
            y: top,
            text: line.into(),
            size: crate::draw::Size::Main,
            color: device_color(if n == 6 { "HEX_FG" } else { "HEX_ACCENT" }, [230; 3]),
            bold: false,
        });
    }
    steps
}

/// The idle terminal's cell in device pixels: its window over its columns and
/// rows. None where the text clock would not fit (38 columns, 9 rows).
fn term_cell(cols: u16, rows: u16, w: u16, h: u16) -> Option<Cell> {
    (cols >= 38 && rows >= 9).then(|| Cell {
        w: f64::from(w) / f64::from(cols),
        h: f64::from(h) / f64::from(rows),
    })
}

/// The face at the idle terminal's own size (twice the desktop font): the
/// scale whose cell is the terminal's, and the font measured for it.
fn idle_font(lib: &Lib, spec: &str, term: Cell) -> Option<(Font, f64)> {
    let base = Font::new(lib, spec, 1.0)?;
    let k = term.h / base.cell.h;
    base.free(lib);
    Some((Font::new(lib, spec, k)?, k))
}

/// Paint a single frame. The login and lock models never connect to greetd,
/// start a worker, open a window or take input.
pub fn device_frame(args: &[String]) -> Option<()> {
    let [surface, output, size, spec, digits, date, saver] = args else {
        return None;
    };
    let tty = output == "-" && surface == "idle";
    let mut term = None;
    let (w, h) = if tty {
        let size = ratatui::crossterm::terminal::window_size().ok()?;
        term = Some((term_cell(size.columns, size.rows, size.width, size.height)?, f64::from(size.rows)));
        (u32::from(size.width), u32::from(size.height).saturating_sub(6))
    } else {
        let (w, h) = size.split_once('x')?;
        (w.parse().ok()?, h.parse().ok()?)
    };
    if !(160..=8192).contains(&w) || !(160..=8192).contains(&h) || w * h > 10_000_000 {
        return None;
    }
    let lib = Lib::open().ok()?;
    // the terminal's frame draws in its cells at scale k; a picture, in its own
    let (font, k) = match term {
        Some((cell, _)) => idle_font(&lib, spec, cell)?,
        None => (Font::new(&lib, spec, if surface == "idle" && w >= 900 && h >= 500 { 2.0 } else { 1.0 })?, 1.),
    };
    let cell = font.cell;
    let pal = Palette::from_env();
    let keyboard = keypad::keyboard_palette(|k| std::env::var(k).ok());
    let clock = crate::machine::clock();
    let (width, height) = (w as f64, h as f64);
    let ask = Turn::Ask {
        prompt: "password".into(),
        shown: false,
    };
    let steps = match surface.as_str() {
        "sign-in" => {
            let mut login = spark_session::login::Login::new(&spark_theme::lang::tr("computer"), "Linux", Some(&spark_theme::lang::tr("example")));
            login.can_restart = true;
            login.can_shutdown = true;
            login.open();
            login.turn(ask);
            let c = card::login(&login, &clock, card::width(width / cell.w));
            Layout::new(width, height, cell, &c, login.keypad, &login.keys).draw(&c, &pal, &keyboard, font.small_cell)
        }
        "lock" => {
            let mut lock = Lock::new(&spark_theme::lang::tr("example"), &spark_theme::lang::tr("computer"), "Linux");
            lock.key(Key::Esc);
            lock.turn(ask);
            face(&lock, &pal, &keyboard, &clock, (width, height), cell, font.small_cell).0
        }
        "idle" if digits.starts_with('[') => saver_face(&font, (width, height), digits)?,
        "idle" => match term {
            Some((t, rows)) => {
                let c = Cell { w: t.w / k, h: t.h / k };
                idle_face(c, (rows - 8.) * c.h, digits, date, saver == "art")
            }
            None => idle_face(cell, height - 8. * cell.h, digits, date, saver == "art"),
        },
        _ => return None,
    };
    if !tty {
        let steps = Ground::default().frame((w, h), surface != "idle" || saver == "art", steps);
        return paint::png(&lib, &font, w as i32, h as i32, &steps, output).then_some(());
    }
    // the ground in device pixels, the clock over it in the terminal's cells
    let ground = Ground::default().frame((w, h), saver == "art", Vec::new());
    let mut data = vec![0; (w * h * 4) as usize];
    for (steps, scale) in [(&ground, 1.), (&steps, k)] {
        let px = Pixels {
            data: &mut data,
            w: w as i32,
            h: h as i32,
            stride: w as i32 * 4,
            scale,
        };
        if !paint::paint(&lib, &font, px, steps) {
            return None;
        }
    }
    for pixel in data.as_chunks_mut::<4>().0 {
        pixel.swap(0, 2);
    }
    let image = Image::from_rgba(w, h, &data)?;
    let (encoded, ..) = crate::sixel::show_with(&image, w, h, &crate::sixel::Viewport::FIT, 64)?;
    print!("\x1b[H{encoded}");
    Some(())
}

/// A helper run with what it reads on stdin, given `wait` to end: its stdout's first line and whether it ended with
/// 0, or None when it did not run or ran out of time (and was ended).
fn helper(argv: &[&str], input: Option<Secret>, wait: Duration) -> Option<(String, bool)> {
    let (cmd, rest) = argv.split_first()?;
    let mut child = Command::new(cmd)
        .args(rest)
        .stdin(if input.is_some() { Stdio::piped() } else { Stdio::null() })
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .ok()?;
    if let (Some(mut i), Some(s)) = (child.stdin.take(), input) {
        let _ = i.write_all(s.expose());
        // the pipe closes as `i` goes: the helper reads to its end
    }
    let start = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(status)) => {
                let mut out = String::new();
                if let Some(mut o) = child.stdout.take() {
                    let _ = o.by_ref().take(256).read_to_string(&mut out);
                }
                return Some((out.lines().next().unwrap_or("").trim().to_string(), status.success()));
            }
            Ok(None) if start.elapsed() < wait => std::thread::sleep(Duration::from_millis(20)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return None;
            }
        }
    }
}

/// What a screen `w` by `h` pixels shows over its picture now, and where its parts stand: at rest the lock's sign,
/// else the card, and the keyboard's panel while it shows.
fn face(
    model: &Lock,
    pal: &Palette,
    keyboard: &Palette,
    clock: &str,
    size: (f64, f64),
    cell: crate::draw::Cell,
    small: crate::draw::Cell,
) -> (Vec<Step>, Option<(Layout, Card)>) {
    let (w, h) = size;
    if model.stage == Stage::Rest {
        let (x, y, side) = card::rest_sign(w, h, cell.h);
        return (vec![crate::session::sign(Sign::Lock, x, y, side, rgb(pal.fg, [0xee; 3]))], None);
    }
    let c = card::lock(model, clock, card::width(w / cell.w));
    let layout = Layout::new(w, h, cell, &c, model.keypad, &model.keys);
    let out = layout.draw(&c, pal, keyboard, small);
    (out, Some((layout, c)))
}

/// The lock consumes its own key events. Only the existing PAM and vault
/// state machine can unlock the session.
fn activate(model: &mut Lock, target: Target, finger: bool) -> Option<Action> {
    match target {
        Target::Standard(Act::Hide) => model.typed(),
        Target::Standard(Act::Press(d)) if model.busy.is_none() => return local_key(&mut model.keys, d).and_then(|k| model.key(k)),
        Target::Pad(k) => return model.press(k),
        Target::Card(hit) => {
            model.keys = Default::default();
            match hit {
                Hit::Key(k) => return model.key(k),
                Hit::Field if finger => return model.touched(),
                _ => {}
            }
        }
        _ => {}
    }
    None
}

impl State {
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
            layout: None,
            fitted: None,
        });
    }

    fn draw_all(&mut self) {
        if self.done.is_some() {
            return;
        }
        for i in 0..self.screens.len() {
            self.draw(i);
        }
    }

    fn draw(&mut self, i: usize) {
        let (Some(lib), Some(font)) = (&self.lib, &self.font) else { return };
        let (w, h) = self.screens[i].size;
        if w == 0 || h == 0 {
            return;
        }
        let (face, layout) = face(
            &self.model,
            &self.pal,
            &self.key_pal,
            &self.clock,
            (w as f64, h as f64),
            font.cell,
            font.small_cell,
        );
        let s = &mut self.screens[i];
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
        steps.extend(face);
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
            s.layout = layout;
        }
    }

    /// A talk with PAM begun in a worker of its own; the one before it ends first.
    fn begin_talk(&mut self) {
        self.end_talk();
        self.talk += 1;
        let number = self.talk;
        // this program by its own path, so the worker shows as spark-dialog; a replaced file only by /proc/self/exe
        let exe = std::env::current_exe().ok().filter(|p| p.exists()).unwrap_or_else(|| "/proc/self/exe".into());
        let spawned = Command::new(exe)
            .args(["pam", "--service", &self.a.service])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn();
        let mut child = match spawned {
            Ok(c) => c,
            Err(e) => {
                let a = self.model.turn(Turn::Failed(format!("the check did not start: {e}")));
                self.act(a);
                return;
            }
        };
        let (Some(to), Some(from)) = (child.stdin.take(), child.stdout.take()) else {
            let _ = child.kill();
            let _ = child.wait();
            return;
        };
        let (reply, replies) = mpsc::channel::<Reply>();
        let tx = self.tx.clone();
        // the name, again if it could not be read when the lock began (a directory service down then)
        if self.model.user.is_empty() {
            self.model.user = spark_session::pam::own_user();
        }
        let user = self.model.user.clone();
        let spawned = std::thread::Builder::new().name("pam".into()).spawn(move || {
            let (mut talk, mut turn) = Talk::begin(Pipes { from, to }, "the check", &user);
            loop {
                let more = matches!(turn, Turn::Ask { .. } | Turn::Told(_));
                if tx.send(Ev::Turn(number, turn)).is_err() || !more {
                    return;
                }
                turn = match replies.recv() {
                    Ok(Reply::Answer(s)) => talk.answer(&s),
                    Ok(Reply::GoOn) => talk.go_on(),
                    // the lock ended the talk: the worker goes with it
                    Err(_) => return,
                };
            }
        });
        if spawned.is_err() {
            let _ = child.kill();
            let _ = child.wait();
            let a = self.model.turn(Turn::Failed("no thread for the check".into()));
            self.act(a);
            return;
        }
        self.worker = Some(Worker { child, reply });
    }

    /// The talk on now ended: its worker too, a wait for a device with it.
    fn end_talk(&mut self) {
        if let Some(mut w) = self.worker.take() {
            drop(w.reply);
            let _ = w.child.kill();
            let _ = w.child.wait();
        }
    }

    fn tell(&mut self, r: Reply) {
        if let Some(w) = &self.worker {
            let _ = w.reply.send(r);
        }
    }

    /// PAM let the person through: is the vault open? (none at all, or no answer in time: the lock lets go)
    fn ask_vault(&mut self) {
        let Some(v) = self.a.vault.clone() else {
            let a = self.model.vault(false);
            self.act(a);
            return;
        };
        let tx = self.tx.clone();
        std::thread::spawn(move || {
            let closed = helper(&["python3", "-I", &v, "state"], None, VAULT_WAIT).is_some_and(|(out, ok)| ok && out == "locked");
            let _ = tx.send(Ev::Vault(closed));
        });
    }

    fn open_vault(&mut self, s: Secret) {
        let Some(v) = self.a.vault.clone() else {
            let a = self.model.vault_opened(true);
            self.act(a);
            return;
        };
        let tx = self.tx.clone();
        std::thread::spawn(move || {
            let ok = helper(&["python3", "-I", &v, "unlock"], Some(s), VAULT_WAIT).is_some_and(|(_, ok)| ok);
            let _ = tx.send(Ev::Opened(ok));
        });
    }

    /// The caller draws once after all actions for this event, including nested replies.
    fn act(&mut self, a: Option<Action>) {
        match a {
            None => {}
            Some(Action::Begin) => self.begin_talk(),
            Some(Action::Answer) => {
                let s = self.model.take_answer();
                self.tell(Reply::Answer(s));
            }
            Some(Action::GoOn) => self.tell(Reply::GoOn),
            Some(Action::Rest) => self.end_talk(),
            Some(Action::Through) => {
                self.end_talk();
                self.ask_vault();
            }
            Some(Action::OpenVault) => {
                let s = self.model.take_answer();
                self.open_vault(s);
            }
            Some(Action::Unlock) => {
                self.end_talk();
                if let Some(l) = &self.lock {
                    l.unlock();
                }
                let _ = self.conn.roundtrip();
                self.done = Some(0);
            }
        }
    }

    fn target(&self, s: &WlSurface, x: f64, y: f64) -> Option<Target> {
        let (layout, card) = self.screens[self.screen_of(s)?].layout.as_ref()?;
        layout.hit(card, x, y)
    }

    fn cancel_press(&mut self) {
        self.finger = None;
        self.erase = None;
    }

    fn cancel_keys(&mut self) {
        self.cancel_press();
        if self.model.keys != Default::default() {
            self.model.keys = Default::default();
            self.draw_all();
        }
    }

    /// A click (`finger` false) or a tap at (x, y) of a screen's surface.
    fn tap(&mut self, s: &WlSurface, x: f64, y: f64, finger: bool) {
        self.used = Instant::now();
        if self.screen_of(s).is_none() {
            return;
        }
        if self.model.stage == Stage::Rest {
            // a click wakes the card and types nothing; a finger brings the keyboard too
            let a = if finger { self.model.touched() } else { self.model.key(Key::Esc) };
            self.act(a);
        } else {
            let Some(t) = self.target(s, x, y) else { return };
            if t.erases() && self.model.busy.is_none() {
                self.erase = Some(Repeat::new((), Instant::now()));
            }
            let a = activate(&mut self.model, t, finger);
            self.act(a);
        }
        self.draw_all();
    }

    fn key_down(&mut self, evdev: u32) {
        self.used = Instant::now();
        let Some(sym) = self.kb.sym(evdev) else { return };
        // a key of the keyboard: the panel of the on-screen one goes
        let had = self.model.keypad.shown;
        self.cancel_press();
        self.model.typed();
        let mut acts = vec![];
        match self.kb.compose(sym) {
            Composed::Held => {
                if had {
                    self.draw_all();
                }
                return;
            }
            Composed::Text(text) => {
                for c in text.chars().filter(|c| !c.is_control()) {
                    acts.push(self.model.key(Key::Char(c)));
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
        self.draw_all();
    }

    /// A second went by: the clock, and a card left alone goes back to rest.
    fn tick(&mut self) {
        let mut news = false;
        let now = crate::machine::clock();
        if now != self.clock {
            self.clock = now;
            news = self.model.stage != Stage::Rest;
        }
        // the card left alone, the vault's too, and a check that never answers: back to rest, never to the session
        if self.model.stage != Stage::Rest && self.used.elapsed() >= CARD_IDLE {
            self.cancel_press();
            let a = self.model.rest();
            news |= a.is_some();
            self.act(a);
        }
        if news {
            self.draw_all();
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
        // the vault closes with the desktop: its password opens it again, through the lock's PAM or the vault's step
        if let Some(v) = self.a.vault.clone() {
            let _ = std::thread::Builder::new().name("vault".into()).spawn(move || {
                let _ = helper(&["python3", "-I", &v, "lock"], None, VAULT_WAIT);
            });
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
                // a stranger's picture is read here, apart: the screens are hidden already, and a bad file (or one too
                // large to be a picture) leaves the ground
                let small = std::fs::metadata(&file).is_ok_and(|m| m.len() <= PICTURE_MOST);
                let img = small.then(|| std::fs::read(&file).ok()).flatten().and_then(|b| decode(&b)).map(Arc::new);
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
    let user = spark_session::pam::own_user();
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
        key_pal: keypad::keyboard_palette(|k| std::env::var(k).ok()),
        ground,
        kb,
        keyboard: None,
        pointer: None,
        touch: None,
        finger: None,
        erase: None,
        model: Lock::new(&user, &crate::machine::host(), &crate::machine::distro()),
        clock: crate::machine::clock(),
        picture: None,
        own: vec![],
        tx,
        worker: None,
        talk: 0,
        used: Instant::now(),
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
                Ev::Turn(n, t) => {
                    // a turn of a talk that was ended since: dropped
                    if n != s.talk || s.worker.is_none() {
                        return;
                    }
                    if !matches!(t, Turn::Ask { .. } | Turn::Told(_)) {
                        // the worker said its last: it ends
                        s.end_talk();
                    }
                    s.cancel_press();
                    let a = s.model.turn(t);
                    s.act(a);
                    s.draw_all();
                }
                Ev::Vault(closed) => {
                    s.cancel_press();
                    let a = s.model.vault(closed);
                    s.act(a);
                    s.draw_all();
                }
                Ev::Opened(ok) => {
                    s.cancel_press();
                    let a = s.model.vault_opened(ok);
                    s.act(a);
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
                s.tick();
                TimeoutAction::ToDuration(Duration::from_secs(1))
            })
            .is_ok()
        && WaylandSource::new(conn, queue).insert(handle.clone()).is_ok();
    if !ok {
        fail("the event loop");
    }
    loop {
        if event_loop.dispatch(state.erase.as_ref().map(Repeat::wait), &mut state).is_err() {
            state.end_talk();
            // the compositor is gone: a session it ended is no session to keep locked
            std::process::exit(if state.forked { 0 } else { 1 });
        }
        if let Some(code) = state.done {
            state.end_talk();
            std::process::exit(code);
        }
        if state.erase.as_mut().is_some_and(|r| r.due(Instant::now()).is_some()) {
            if state.model.answer.is_empty() || state.model.busy.is_some() {
                state.cancel_press();
            } else {
                let a = state.model.key(Key::Backspace);
                state.act(a);
                state.draw_all();
            }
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
        if self.screens[i].size != c.new_size {
            self.cancel_press();
            self.model.keys = Default::default();
        }
        self.screens[i].size = c.new_size;
        self.draw(i);
    }
}

impl CompositorHandler for State {
    fn scale_factor_changed(&mut self, _: &Connection, _: &QueueHandle<Self>, s: &WlSurface, factor: i32) {
        if let Some(i) = self.screen_of(s) {
            self.cancel_press();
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
        self.cancel_keys();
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
        self.cancel_keys();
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
                PointerEventKind::Press { button: BTN_LEFT, .. } => {
                    self.cancel_press();
                    self.tap(&e.surface, x, y, false);
                }
                PointerEventKind::Release { button: BTN_LEFT, .. } | PointerEventKind::Leave { .. } => self.erase = None,
                PointerEventKind::Motion { .. } if self.erase.is_some() && !self.target(&e.surface, x, y).is_some_and(|t| t.erases()) => self.erase = None,
                _ => {}
            }
        }
    }
}

impl TouchHandler for State {
    fn down(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, _: u32, surface: WlSurface, id: i32, p: (f64, f64)) {
        self.used = Instant::now();
        self.cancel_press();
        if self.model.stage == Stage::Rest || !self.model.keypad.shown {
            // a finger asks for the card and the keyboard: they come, and this touch types nothing
            let a = self.model.touched();
            self.act(a);
            self.draw_all();
            return;
        }
        // Only erase acts on contact. Letters and submit wait for lift.
        if self.target(&surface, p.0, p.1).is_some_and(|t| t.erases()) {
            self.tap(&surface, p.0, p.1, true);
        }
        self.finger = Some((id, surface, p.0, p.1));
    }
    fn up(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, _: u32, id: i32) {
        let erased = self.erase.take().is_some();
        if let Some((fid, surface, x, y)) = self.finger.take() {
            if fid == id && !erased {
                self.tap(&surface, x, y, true);
            }
        }
    }
    fn motion(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: u32, id: i32, p: (f64, f64)) {
        // a finger that slides off its key presses nothing
        if let Some((fid, _, x, y)) = &self.finger {
            if *fid == id && ((p.0 - x).abs() > 12.0 || (p.1 - y).abs() > 12.0) {
                self.cancel_press();
            }
        }
    }
    fn shape(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: i32, _: f64, _: f64) {}
    fn orientation(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch, _: i32, _: f64) {}
    fn cancel(&mut self, _: &Connection, _: &QueueHandle<Self>, _: &WlTouch) {
        self.cancel_keys();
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
            wl_keyboard::Event::Leave { .. } => {
                s.kb.compose_reset();
                s.cancel_keys();
            }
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
    fn the_options_name_the_pictures_the_ground_the_service_and_the_vault() {
        let a = args(&v(&[
            "--font",
            "Monaspace Krypton 12",
            "--picture",
            "/w.png",
            "--picture",
            "DP-1=/p.png",
            "--ground",
            "0c1814",
            "--vault",
            "/repo/lib/vault.py",
            "--stay",
        ]))
        .unwrap();
        assert_eq!(a.font, "Monaspace Krypton 12");
        assert_eq!(a.pictures, vec![(None, "/w.png".into()), (Some("DP-1".into()), "/p.png".into())]);
        assert_eq!(a.ground, Some([0x0c, 0x18, 0x14]));
        assert_eq!(a.service, SERVICE);
        assert_eq!(a.vault.as_deref(), Some("/repo/lib/vault.py"));
        assert!(a.stay);
        assert!(args(&v(&["--service", "../etc/passwd"])).is_err());
        assert!(args(&v(&["--vault", "vault.py"])).is_err(), "the helper is an absolute path");
        assert!(args(&v(&["--ground", "nope"])).is_err());
        assert!(args(&v(&["--what"])).is_err());
        assert_eq!(args(&v(&["-h"])).unwrap_err(), "");
    }

    #[test]
    fn unlock_uses_the_login_keys_without_sending_credentials_to_the_desktop() {
        use crate::draw::Cell;
        use spark_keyboard::standard::{Does, Named};
        let cell = Cell { w: 9.0, h: 18.0 };
        let pal = Palette::from(|_| None);
        let keyboard = keypad::keyboard_palette(|k| (k == "HEX_BG").then(|| "fdf6e3".into()));
        for (w, h) in [(1600.0, 1000.0), (1000.0, 1600.0)] {
            let mut l = Lock::new("test", "", "");
            assert_eq!(l.touched(), Some(Action::Begin));
            l.turn(Turn::Ask {
                prompt: "password".into(),
                shown: false,
            });
            let (steps, layout) = face(&l, &pal, &keyboard, "", (w, h), cell, cell);
            let (layout, card) = layout.unwrap();
            let panel = keypad::standard_panel(&l.keys, w, h);
            assert!(steps.ends_with(&keypad::standard_steps(&panel, &keyboard, cell, cell)));
            let hit = |act| {
                let cap = panel.caps.iter().find(|c| c.act == act).unwrap();
                layout.hit(&card, cap.x + cap.w / 2.0, panel.top + cap.y + cap.h / 2.0).unwrap()
            };
            let key = |d| hit(Act::Press(d));
            let letter = Does::Char { plain: 'a', shifted: 'A' };
            activate(&mut l, key(Does::Shift), true);
            activate(&mut l, key(letter), true);
            assert_eq!(l.answer.expose(), b"A");
            activate(&mut l, key(Does::Named(Named::BackSpace)), true);
            assert!(l.answer.is_empty());
            activate(&mut l, key(Does::Shift), true);
            activate(&mut l, hit(Act::Hide), true);
            assert!(!l.keypad.shown && !l.keys.shift);
            assert_eq!(l.touched(), None);
            activate(&mut l, key(letter), true);
            assert_eq!(activate(&mut l, key(Does::Named(Named::Return)), true), Some(Action::Answer));
            assert_eq!(l.take_answer().expose(), b"a");
            assert_eq!(activate(&mut l, key(letter), true), None);
            assert!(l.answer.is_empty());
        }
    }

    /// The managed idle clock is the text clock's size and place: in a 1920 by 1080 terminal of 120 by 40 cells,
    /// five rows from row 33 (h-7) at column 3, the date on row 39 (h-1), each glyph a terminal cell tall.
    #[test]
    fn the_idle_clock_keeps_the_terminals_cells() {
        let term = term_cell(120, 40, 1920, 1080).expect("a cell");
        assert_eq!((term.w, term.h), (16., 27.));
        assert!(term_cell(37, 40, 1920, 1080).is_none() && term_cell(120, 8, 1920, 1080).is_none());
        for k in [1., 1.5, 2.] {
            let c = Cell { w: term.w / k, h: term.h / k };
            let rows = |art| {
                idle_face(c, (40. - 8.) * c.h, "1\n2\n3\n4\n5", "monday", art)
                    .into_iter()
                    .map(|s| match s {
                        Step::Text { x, y, .. } => ('t', (x * k).round(), (y * k).round()),
                        Step::Fill { x, y, h, .. } => ('f', (x * k).round(), ((y + h) * k).round()),
                        _ => ('?', 0., 0.),
                    })
                    .collect::<Vec<_>>()
            };
            let text: Vec<_> = [32., 33., 34., 35., 36., 38.].iter().map(|r| ('t', 32., r * 27.)).collect();
            assert_eq!(rows(false), text, "scale {k}");
            let plated = rows(true);
            assert_eq!(plated.iter().filter(|s| s.0 == 't').cloned().collect::<Vec<_>>(), text);
            assert!(plated.iter().filter(|s| s.0 == 'f').all(|s| s.1 == 16.), "the plate from column 2");
        }
        // with the libraries here, the face drawn at that scale is a terminal cell tall
        let Ok(lib) = Lib::open() else { return };
        if let Some((font, k)) = idle_font(&lib, "monospace 12", term) {
            assert!((font.cell.h * k - term.h).abs() <= 1., "{} at {k}", font.cell.h);
            font.free(&lib);
        }
    }

    #[test]
    fn fitting_a_device_picture_samples_only_the_centered_area() {
        for (w, h) in [(8, 4), (4, 8)] {
            let rgba: Vec<u8> = (0..(w * h * 4)).map(|n| n as u8).collect();
            let img = Image::from_rgba(w, h, &rgba).unwrap();
            let mut crop = Vec::new();
            for y in 0..4 {
                for x in 0..4 {
                    crop.extend_from_slice(&img.pixel(x + (w - 4) / 2, y + (h - 4) / 2));
                }
            }
            let reference = Image::from_rgba(4, 4, &crop).unwrap();
            for side in [2, 4, 7] {
                assert_eq!(cover(&img, side, side), reference.resized(side, side));
            }
        }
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

    /// Pictures of the lock and the login screen as the painter draws them, over the login screen's wallpaper, at
    /// 1920 by 1080: for a person to look at. SESSION_PICTURES=DIR writes them; without it nothing runs.
    #[test]
    fn pictures_of_the_session() {
        use spark_session::auth::Turn;
        use spark_session::login::Login;
        let Ok(dir) = std::env::var("SESSION_PICTURES") else { return };
        let lib = Lib::open().expect("cairo and pango");
        let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
        let cell = font.cell;
        let t = [
            ("HEX_FG", "c4e4cb"),
            ("HEX_ACCENT", "7beba2"),
            ("PANEL_MUTED", "a3c0ab"),
            ("PANEL_BG", "1c2a24"),
            ("PANEL_HI", "2d3c34"),
            ("HEX_ANSI_1", "ef8b7c"),
            ("HEX_ANSI_2", "78c991"),
        ];
        let pal = Palette::from(|k| t.iter().find(|(a, _)| *a == k).map(|(_, v)| v.to_string()));
        let keyboard = keypad::keyboard_palette(|k| t.iter().find(|(a, _)| *a == k).map(|(_, v)| v.to_string()));
        let wall = decode(&std::fs::read("/etc/spark-shell/login/wallpaper").expect("the login wallpaper")).expect("a png");
        let pic = Arc::new(Pic::of(&cover(&wall, 1920, 1080)));
        let (w, h) = (1920.0, 1080.0);
        let clock = "Tuesday, December 1 \u{b7} 09:41";
        let shot = |name: &str, steps: Vec<Step>| {
            let mut all = vec![Step::Picture {
                x: 0.0,
                y: 0.0,
                scale: 1.0,
                pic: pic.clone(),
            }];
            all.extend(steps);
            assert!(paint::png(&lib, &font, 1920, 1080, &all, &format!("{dir}/{name}.png")));
        };
        let ask = |p: &str| Turn::Ask {
            prompt: p.into(),
            shown: false,
        };
        let new = || Lock::new("ada", "void", "Void Linux \u{b7} kernel 6.18.64");
        let face = |l: &Lock| face(l, &pal, &keyboard, clock, (w, h), cell, font.small_cell).0;
        let mut l = new();
        shot("lock-1-rest", face(&l));
        for c in "secret-pw".chars() {
            l.key(Key::Char(c));
        }
        l.turn(ask("password"));
        shot("lock-2-card", face(&l));
        l.touched();
        shot("lock-3-touch", face(&l));
        let mut p = new();
        p.touched();
        p.turn(ask("smart card PIN"));
        p.press(keypad::Press::Char('4'));
        shot("lock-4-pin", face(&p));
        let mut f = new();
        f.key(Key::Esc);
        f.turn(Turn::Told("Place your finger on the fingerprint reader".into()));
        shot("lock-5-finger", face(&f));
        f.turn(Turn::Through);
        f.vault(true);
        shot("lock-6-vault", face(&f));
        let mut wr = new();
        wr.key(Key::Char('x'));
        wr.turn(ask("password"));
        wr.key(Key::Enter);
        wr.turn(Turn::Wrong);
        wr.turn(ask("password"));
        shot("lock-7-wrong", face(&wr));
        let login = |l: &Login| {
            let c = card::login(l, clock, card::width(w / cell.w));
            Layout::new(w, h, cell, &c, l.keypad, &l.keys).draw(&c, &pal, &keyboard, font.small_cell)
        };
        let mut g = Login::new("void", "Void Linux \u{b7} kernel 6.18.64", Some("ada"));
        g.spark = Some(true);
        g.can_restart = true;
        g.can_shutdown = true;
        g.open();
        g.turn(ask("password"));
        for c in "secret".chars() {
            g.key(Key::Char(c));
        }
        shot("login-1-card", login(&g));
        g.touched();
        shot("login-2-touch", login(&g));
        g.typed();
        g.another();
        for c in "sam".chars() {
            g.key(Key::Char(c));
        }
        shot("login-3-another", login(&g));
        let mut k = Login::new("void", "Void Linux \u{b7} kernel 6.18.64", Some("ada"));
        k.spark = Some(false);
        k.can_shutdown = true;
        k.open();
        k.turn(Turn::Told("Please touch the device.".into()));
        shot("login-4-key", login(&k));
    }

    #[test]
    fn a_helper_gives_its_first_line_and_a_slow_one_is_ended() {
        assert_eq!(helper(&["sh", "-c", "echo locked; echo more"], None, VAULT_WAIT), Some(("locked".into(), true)));
        assert_eq!(helper(&["sh", "-c", "exit 1"], None, VAULT_WAIT), Some((String::new(), false)));
        let mut s = Secret::new();
        for c in "pw".chars() {
            s.push(c);
        }
        assert_eq!(
            helper(&["sh", "-c", "read x; [ \"$x\" = pw ]"], Some(s), VAULT_WAIT),
            Some((String::new(), true))
        );
        let t = Instant::now();
        assert_eq!(helper(&["sleep", "5"], None, Duration::from_millis(200)), None);
        assert!(t.elapsed() < Duration::from_secs(2));
        assert_eq!(helper(&["/no/such/helper"], None, VAULT_WAIT), None);
    }
}
