//! `spark-dialog login`: the login screen greetd shows on tty1, in a
//! window of its own that fills the screen, or in the terminal it runs
//! in. The session's card (component/session) for the account that signed
//! in last, or a name typed; greetd's talk, which PAM leads; the secure
//! keyboard in its own panel at the foot, on a touch; the machine's facts
//! (its name, its distro, the clock, spark's port).

use ratatui::backend::CrosstermBackend;
use ratatui::crossterm::event::{self, DisableMouseCapture, EnableMouseCapture, Event, KeyCode, KeyEvent, KeyEventKind, MouseButton, MouseEventKind};
use ratatui::crossterm::execute;
use ratatui::crossterm::terminal::{self, EnterAlternateScreen, LeaveAlternateScreen};
use ratatui::Terminal;
use spark_dialog::auth::Turn;
use spark_dialog::card::{self, Card, Hit};
use spark_dialog::greetd::Talk;
use spark_dialog::login::{self, key_of, Action, Key, Login, Power, Session};
use spark_dialog::machine::{clock, distro, host};
use spark_dialog::palette::Palette;
use spark_dialog::secret::Secret;
use spark_keyboard::standard::Repeat;
use std::net::{Ipv4Addr, SocketAddr, TcpStream};
use std::sync::mpsc;
use std::time::{Duration, Instant};

pub const USAGE: &str = "spark-dialog login -- the login screen greetd shows on tty1 (set up by spark-shell on login)

  spark-dialog login [--window] [--font \"FACE SIZE\"] [--last FILE]
                     [--restart \"PATH WORDS\"] [--shutdown \"PATH WORDS\"]
                     [--spark-port N] [--desktop on|off] [--signed-in FILE]

--window draws it in a window of its own, else the terminal it runs in. --last
names the file that keeps the account that signed in last: the card is for it,
and Tab types another. It ends with 0 after a login, 3 when no window opens, 4
when the window went before one. --signed-in names a file written once greetd
has the session, before the program ends: whoever started it knows a login
happened even when the program dies on its way out.
";

/// What the program ends with when no window opens, and when the window went before a login: whoever started it
/// shows the login screen in a terminal then.
const NO_WINDOW: i32 = 3;
#[cfg(target_os = "linux")]
const WINDOW_GONE: i32 = 4;
/// The keyboard's action key.
#[cfg(target_os = "linux")]
const ENTER: &str = "enter";

struct Args {
    window: bool,
    font: String,
    last: Option<String>,
    /// Written once greetd has the session (--signed-in).
    signed_in: Option<String>,
    restart: Option<Vec<String>>,
    shutdown: Option<Vec<String>>,
    port: Option<u16>,
    desktop: bool,
}

fn args() -> Result<Args, String> {
    let mut a = Args {
        window: false,
        font: "monospace 12".into(),
        last: None,
        signed_in: None,
        restart: None,
        shutdown: None,
        port: None,
        desktop: true,
    };
    let mut it = std::env::args().skip(2);
    while let Some(w) = it.next() {
        let mut val = |name: &str| it.next().ok_or_else(|| format!("{} takes a value", name));
        match w.as_str() {
            "-h" | "--help" | "help" => return Err(String::new()),
            "--window" => a.window = true,
            "--font" => {
                a.font = val("--font")?;
                if a.font.trim().is_empty() || a.font.chars().any(char::is_control) {
                    return Err("the font is a face and a size, as \"Monaspace Neon 12\"".into());
                }
            }
            "--last" => {
                let f = val("--last")?;
                if !f.starts_with('/') || f.chars().any(char::is_control) {
                    return Err(format!("{}: the last account's file is an absolute path", f));
                }
                a.last = Some(f);
            }
            "--signed-in" => {
                let f = val("--signed-in")?;
                if !f.starts_with('/') || f.chars().any(char::is_control) {
                    return Err(format!("{}: the signed-in file is an absolute path", f));
                }
                a.signed_in = Some(f);
            }
            "--restart" => a.restart = Some(login::power_argv(&val("--restart")?)?),
            "--shutdown" => a.shutdown = Some(login::power_argv(&val("--shutdown")?)?),
            "--spark-port" => {
                let v = val("--spark-port")?;
                a.port = Some(v.parse::<u16>().ok().filter(|p| *p > 0).ok_or_else(|| format!("{}: a port is 1 to 65535", v))?);
            }
            "--desktop" => {
                a.desktop = match val("--desktop")?.as_str() {
                    "on" => true,
                    "off" => false,
                    v => return Err(format!("{} is on or off", v)),
                }
            }
            other => return Err(format!("no option {}", other)),
        }
    }
    Ok(a)
}

/// The account in the last account's file: its first line, when it is a user name.
fn last_of(file: &str) -> Option<String> {
    let mut b = vec![];
    std::io::Read::read_to_end(&mut std::io::Read::take(std::fs::File::open(file).ok()?, 256), &mut b).ok()?;
    let name = String::from_utf8(b).ok()?.lines().next()?.trim().to_string();
    login::user_ok(&name).then_some(name)
}

/// The account that signed in, kept for the next time: written beside the file and moved over it.
fn keep_last(file: &str, user: &str) {
    if !login::user_ok(user) {
        return;
    }
    let tmp = format!("{}.new", file);
    if std::fs::write(&tmp, format!("{}\n", user)).is_ok() && std::fs::rename(&tmp, file).is_err() {
        let _ = std::fs::remove_file(&tmp);
    }
}

enum Ev {
    Term(Event),
    /// The window's size in pixels.
    #[cfg(target_os = "linux")]
    Px(u32, u32),
    #[cfg(target_os = "linux")]
    Font(spark_dialog::draw::Cell, spark_dialog::draw::Cell),
    /// The window is gone: the compositor ended, or closed it.
    #[cfg(target_os = "linux")]
    Gone,
    /// A finger came down: the keyboard comes.
    #[cfg(target_os = "linux")]
    Touch,
    Tick,
    Spark(bool),
    /// The talk of this number turned.
    Turn(u64, Turn),
    /// Where the pointer or a finger is, in pixels, said before its click.
    #[cfg(target_os = "linux")]
    At(f64, f64),
    PowerFailed(Power, String),
}

/// What the talk's thread is told.
enum Reply {
    Answer(Secret),
    GoOn,
    /// The account is through: this session starts.
    Start(Vec<String>, Vec<String>),
}

/// The user's shell from the password database, else /bin/sh.
fn shell_of(user: &str) -> String {
    let Ok(name) = std::ffi::CString::new(user) else { return "/bin/sh".into() };
    unsafe {
        let pw = libc::getpwnam(name.as_ptr());
        if pw.is_null() || (*pw).pw_shell.is_null() {
            return "/bin/sh".into();
        }
        let s = std::ffi::CStr::from_ptr((*pw).pw_shell).to_string_lossy().into_owned();
        if s.starts_with('/') && !s.chars().any(|c| c.is_control()) {
            s
        } else {
            "/bin/sh".into()
        }
    }
}

/// This machine's IPv4 addresses, the loopback first.
fn addresses() -> Vec<Ipv4Addr> {
    let mut out = vec![Ipv4Addr::LOCALHOST];
    unsafe {
        let mut head: *mut libc::ifaddrs = std::ptr::null_mut();
        if libc::getifaddrs(&mut head) != 0 {
            return out;
        }
        let mut p = head;
        while let Some(node) = p.as_ref() {
            if let Some(address) = node.ifa_addr.as_ref().filter(|a| a.sa_family as i32 == libc::AF_INET) {
                let sin = (address as *const libc::sockaddr).cast::<libc::sockaddr_in>();
                if let Some(sin) = sin.as_ref() {
                    let ip = Ipv4Addr::from(u32::from_be(sin.sin_addr.s_addr));
                    if !out.contains(&ip) {
                        out.push(ip);
                    }
                }
            }
            p = node.ifa_next;
        }
        libc::freeifaddrs(head);
    }
    out
}

/// Is anything listening on spark's port on this machine?
fn spark_ready(port: u16) -> bool {
    addresses()
        .into_iter()
        .any(|ip| TcpStream::connect_timeout(&SocketAddr::from((ip, port)), Duration::from_millis(300)).is_ok())
}

/// A key that types or acts now: pressed, or held and counted again, but a held Enter acts once.
fn pressed(k: &KeyEvent) -> bool {
    match k.kind {
        KeyEventKind::Press => true,
        KeyEventKind::Repeat => k.code != KeyCode::Enter,
        KeyEventKind::Release => false,
    }
}

/// The card's corner on a terminal `cols` by `rows` cells.
fn corner(cols: f64, rows: f64, c: &Card) -> (f64, f64) {
    card::place(cols, rows, c.cols, c.rows, 0.0)
}

/// What the login screen is drawn on.
enum Face {
    /// A window of its own: clear but for the card (and the keyboard's panel), as large as its screen.
    #[cfg(target_os = "linux")]
    Own(own::Window),
    Term(Terminal<CrosstermBackend<std::io::Stdout>>),
}

impl Face {
    /// The face asked for; else the code to end with and why.
    fn open(a: &Args, tx: &mpsc::Sender<Ev>) -> Result<Face, (i32, String)> {
        #[cfg(target_os = "linux")]
        if a.window {
            return own::Window::open(&a.font, tx.clone()).map(Face::Own).map_err(|e| (NO_WINDOW, e));
        }
        #[cfg(not(target_os = "linux"))]
        if a.window {
            return Err((NO_WINDOW, "a window of its own opens only on Linux, under a Wayland compositor".into()));
        }
        let tx = tx.clone();
        std::thread::spawn(move || {
            while let Ok(e) = event::read() {
                if tx.send(Ev::Term(e)).is_err() {
                    return;
                }
            }
        });
        let _ = terminal::enable_raw_mode();
        let _ = execute!(std::io::stdout(), EnterAlternateScreen, EnableMouseCapture);
        let mut t = Terminal::new(CrosstermBackend::new(std::io::stdout())).map_err(|e| {
            let _ = terminal::disable_raw_mode();
            (1, e.to_string())
        })?;
        let _ = t.hide_cursor();
        Ok(Face::Term(t))
    }

    fn draw(&mut self, _l: &Login, pal: &Palette, c: &Card) {
        match self {
            #[cfg(target_os = "linux")]
            Face::Own(w) => w.draw(_l, pal, c),
            Face::Term(t) => {
                let _ = t.draw(|f| {
                    // the login screen draws the dialog's own grid; the terminal is handed its cells
                    let area = f.area();
                    let mut b = spark_dialog::grid::Buffer::empty(spark_dialog::grid::Rect::new(0, 0, area.width, area.height));
                    let (col, row) = corner(area.width as f64, area.height as f64, c);
                    spark_dialog::session::cells(c, pal, &mut b, col as u16, row as u16);
                    spark_dialog::terminal::blit(&b, f.buffer_mut());
                });
            }
        }
    }

    /// The window's size in pixels, as the compositor says it.
    #[cfg(target_os = "linux")]
    fn sized(&mut self, w: u32, h: u32) {
        match self {
            Face::Own(own) => own.sized(w, h),
            Face::Term(_) => {
                let _ = (w, h);
            }
        }
    }

    /// A terminal's cells changed: what it showed is wiped.
    fn resized(&mut self) {
        match self {
            Face::Term(t) => {
                let _ = t.clear();
            }
            #[cfg(target_os = "linux")]
            Face::Own(_) => {}
        }
    }

    /// A second went by: a window the compositor gave no other size is drawn at the one it has. True when that is news.
    fn settle(&mut self) -> bool {
        match self {
            #[cfg(target_os = "linux")]
            Face::Own(w) => w.settle(),
            Face::Term(_) => false,
        }
    }

    /// What a click at the cell (col, row), or the pixel `px` in a window, lands on: a key of the keyboard, else a
    /// place on the card.
    fn hit(&self, l: &Login, c: &Card, col: u16, row: u16, px: Option<(f64, f64)>) -> Option<Target> {
        match self {
            #[cfg(target_os = "linux")]
            Face::Own(w) => {
                let (x, y) = px?;
                if l.keypad.shown && !w.numbers(l) {
                    let p = w.standard(l);
                    if y >= p.top {
                        return spark_keyboard::standard::hit(&p.caps, x, y - p.top).map(|i| Target::Standard(p.caps[i].act));
                    }
                }
                if let Some(p) = w.panel(l, c) {
                    if let Some(k) = spark_dialog::keypad::hit_at(l.keypad.layer, ENTER, p.keys.0, p.keys.1, p.scale, x, y) {
                        return Some(Target::Pad(k));
                    }
                    if x >= p.x && x < p.x + p.w && y >= p.y {
                        return None;
                    }
                }
                let (cx, cy) = w.corner(c);
                let cell = w.handle.cell;
                c.hit((x - cx) / cell.w, (y - cy) / cell.h).map(Target::Card)
            }
            Face::Term(t) => {
                let _ = (l, px);
                let s = t.size().ok()?;
                let (cx, cy) = corner(s.width as f64, s.height as f64, c);
                // a cell is hit at its middle: a part of the card can stand half a row down
                c.hit(col as f64 - cx + 0.5, row as f64 - cy + 0.5).map(Target::Card)
            }
        }
    }

    /// The face's width in cells: the card is narrower on a narrow one.
    fn cols(&self) -> f64 {
        match self {
            #[cfg(target_os = "linux")]
            Face::Own(w) => w.px.0 as f64 / w.handle.cell.w,
            Face::Term(t) => t.size().map(|s| s.width as f64).unwrap_or(card::WIDTH),
        }
    }

    fn close(self) {
        match self {
            Face::Term(mut t) => {
                let _ = execute!(t.backend_mut(), DisableMouseCapture, LeaveAlternateScreen);
                let _ = terminal::disable_raw_mode();
                let _ = t.show_cursor();
            }
            #[cfg(target_os = "linux")]
            Face::Own(w) => w.handle.close(),
        }
    }
}

/// A click's place: a key of the keyboard, or the card's.
enum Target {
    #[cfg(target_os = "linux")]
    Pad(spark_dialog::keypad::Press),
    #[cfg(target_os = "linux")]
    Standard(spark_keyboard::standard::Act),
    Card(Hit),
}

#[cfg(target_os = "linux")]
mod own {
    use super::{Ev, Login, Palette, ENTER};
    use spark_dialog::card::{self, Card};
    use spark_dialog::keypad::{self, Panel};
    use spark_dialog::window::{self, Handle, Out, Setup};
    use std::sync::mpsc;

    /// The login screen's own window. It maps clear, at the size it asked for, and the compositor then gives it its
    /// screen's: the card is drawn for that size alone, so nothing of it ever moves.
    pub struct Window {
        pub(super) handle: Handle,
        pub(super) px: (u32, u32),
        keyboard: Palette,
        settled: bool,
    }

    impl Window {
        pub fn open(font: &str, tx: mpsc::Sender<Ev>) -> Result<Window, String> {
            let setup = Setup {
                font: font.to_string(),
                app_id: "spark-login".into(),
                title: "login".into(),
                cols: card::WIDTH as u16,
                rows: card::LOGIN_ROWS as u16,
            };
            let handle = window::open(setup, move |o| {
                let _ = tx.send(match o {
                    Out::Event(e) => Ev::Term(e),
                    Out::Pixels(w, h) => Ev::Px(w, h),
                    Out::Font(cell, small, ..) => Ev::Font(cell, small),
                    Out::Gone => Ev::Gone,
                    Out::At(x, y) => Ev::At(x, y),
                    Out::Touch => Ev::Touch,
                    Out::Cancel => Ev::Term(ratatui::crossterm::event::Event::FocusLost),
                    Out::Drawn => return,
                });
            })?;
            handle.frame_clear(vec![], handle.px);
            let px = handle.px;
            let keyboard = keypad::keyboard_palette(|k| std::env::var(k).ok());
            Ok(Window {
                handle,
                px,
                keyboard,
                settled: false,
            })
        }

        pub fn sized(&mut self, w: u32, h: u32) {
            self.settled |= (w, h) != self.handle.px;
            self.px = (w, h);
        }

        pub fn settle(&mut self) -> bool {
            !std::mem::replace(&mut self.settled, true)
        }

        /// The card's corner in pixels: where it stands with the keyboard's room kept under it.
        pub fn corner(&self, c: &Card) -> (f64, f64) {
            let cell = self.handle.cell;
            let (w, h) = self.px;
            let (x, y) = card::place(w as f64 / cell.w, h as f64 / cell.h, c.cols, c.rows, (h as f64 * 0.33).floor() / cell.h);
            ((x * cell.w).round(), (y * cell.h).round())
        }

        pub fn numbers(&self, l: &Login) -> bool {
            l.keypad.layer == keypad::Layer::Numbers
        }

        pub fn standard(&self, l: &Login) -> keypad::StandardPanel {
            keypad::standard_panel(&l.keys, self.px.0 as f64, self.px.1 as f64)
        }

        /// The keyboard's panel, while it shows.
        pub fn panel(&self, l: &Login, c: &Card) -> Option<Panel> {
            if !l.keypad.shown || !self.numbers(l) {
                return None;
            }
            let (w, h) = (self.px.0 as f64, self.px.1 as f64);
            let mut p = spark_dialog::session::panel(w, h, self.handle.cell, self.corner(c).0, c.cols);
            let max = (h * 0.33).floor();
            if p.h > max {
                p.scale *= max / p.h;
                p.h = max;
                p.y = h - max;
                let (kw, kh) = keypad::size();
                p.keys = ((w - kw * p.scale) / 2.0, p.y + (max - kh * p.scale) / 2.0);
            }
            Some(p)
        }

        pub fn draw(&self, l: &Login, pal: &Palette, c: &Card) {
            if !self.settled {
                return;
            }
            let (x, y) = self.corner(c);
            let mut steps = spark_dialog::session::steps(c, pal, self.handle.cell, x, y);
            if let Some(p) = self.panel(l, c) {
                steps.extend(keypad::panel_steps(l.keypad, ENTER, &self.keyboard, self.handle.cell, &p));
            } else if l.keypad.shown {
                steps.extend(keypad::standard_steps(&self.standard(l), &self.keyboard, self.handle.cell, self.handle.small));
            }
            self.handle.frame_clear(steps, self.px);
        }
    }
}

/// A talk with greetd on now: where the person's side of it goes, the connection (to end a talk greetd keeps
/// waiting on, a wait for a finger), and the word that its thread ended.
struct Live {
    reply: mpsc::Sender<Reply>,
    /// The connection the talk is on now: a retry puts its own here.
    stream: std::sync::Arc<std::sync::Mutex<Option<std::os::unix::net::UnixStream>>>,
    done: mpsc::Receiver<()>,
}

/// The thread's end, said as it goes, however it goes.
struct Done(mpsc::Sender<()>);

impl Drop for Done {
    fn drop(&mut self) {
        let _ = self.0.send(());
    }
}

/// greetd says this while the talk before is still being cancelled: the next is tried again a moment later.
const BUSY: &str = "already being configured";

/// A talk with greetd begun on its own thread, on a connection of its own: each turn is sent to the screen with the
/// talk's number, and a question, a message or the account through waits for the screen's word (none: the talk
/// ends, and greetd cancels it).
fn begin(sock: Option<String>, number: u64, user: String, tx: mpsc::Sender<Ev>) -> Result<Live, String> {
    let path = sock.ok_or("greetd is not running")?;
    let connect = move || std::os::unix::net::UnixStream::connect(&path).map_err(|e| format!("greetd: {}", e));
    let first = connect()?;
    let stream = std::sync::Arc::new(std::sync::Mutex::new(first.try_clone().ok()));
    let now = stream.clone();
    let (reply, replies) = mpsc::channel::<Reply>();
    let (done_tx, done) = mpsc::channel::<()>();
    std::thread::spawn(move || {
        let _done = Done(done_tx);
        let (mut talk, mut turn) = Talk::begin(first, "greetd", &user);
        // the talk before this one is still being cancelled: a moment, and again
        for _ in 0..10 {
            if !matches!(&turn, Turn::Failed(w) if w.contains(BUSY)) {
                break;
            }
            std::thread::sleep(Duration::from_millis(200));
            let Ok(s) = connect() else { break };
            if let Ok(mut slot) = now.lock() {
                *slot = s.try_clone().ok();
            }
            (talk, turn) = Talk::begin(s, "greetd", &user);
        }
        loop {
            let waits = matches!(turn, Turn::Ask { .. } | Turn::Told(_) | Turn::Through);
            if tx.send(Ev::Turn(number, turn)).is_err() || !waits {
                return;
            }
            turn = match replies.recv() {
                Ok(Reply::Answer(a)) => talk.answer(&a),
                Ok(Reply::GoOn) => talk.go_on(),
                Ok(Reply::Start(cmd, env)) => talk.start(&cmd, &env),
                Err(_) => {
                    talk.cancel();
                    return;
                }
            };
        }
    });
    Ok(Live { reply, stream, done })
}

/// The talk ended: told to cancel, and if it waits on greetd (a finger, a key), its connection closed, which
/// greetd takes as the cancel.
fn end(live: Live) {
    drop(live.reply);
    if live.done.recv_timeout(Duration::from_millis(500)).is_err() {
        if let Some(s) = live.stream.lock().ok().as_ref().and_then(|g| g.as_ref().and_then(|s| s.try_clone().ok())) {
            let _ = s.shutdown(std::net::Shutdown::Both);
        }
        let _ = live.done.recv_timeout(Duration::from_secs(2));
    }
}

pub fn main() {
    let a = match args() {
        Ok(a) => a,
        Err(e) => {
            if e.is_empty() {
                print!("{}", USAGE);
                std::process::exit(0);
            }
            println!("spark-dialog login -- {}; spark-dialog login -h lists the options", e);
            std::process::exit(2);
        }
    };
    let pal = Palette::from_env();
    let last = a.last.as_deref().and_then(last_of);
    let mut l = Login::new(&host(), &distro(), last.as_deref());
    l.desktop = a.desktop;
    l.can_restart = a.restart.is_some();
    l.can_shutdown = a.shutdown.is_some();
    let sock = std::env::var("GREETD_SOCK").ok().filter(|s| !s.is_empty());
    if sock.is_none() {
        l.note = Some(login::Note::Wrong("greetd is not running".into()));
    }
    let (tx, rx) = mpsc::channel::<Ev>();
    if let Some(port) = a.port {
        l.spark = Some(false);
        let tx = tx.clone();
        std::thread::spawn(move || loop {
            if tx.send(Ev::Spark(spark_ready(port))).is_err() {
                return;
            }
            std::thread::sleep(Duration::from_secs(5));
        });
    }
    {
        let tx = tx.clone();
        std::thread::spawn(move || loop {
            std::thread::sleep(Duration::from_secs(1));
            if tx.send(Ev::Tick).is_err() {
                return;
            }
        });
    }
    let mut face = match Face::open(&a, &tx) {
        Ok(f) => f,
        Err((code, why)) => {
            eprintln!("spark-dialog login -- {}", why);
            std::process::exit(code);
        }
    };
    let mut code = None;
    let mut dirty = true;
    // the talk on now and its number: a turn of an older one is dropped
    let mut number = 0u64;
    let mut live: Option<Live> = None;
    let tell = |live: &Option<Live>, r: Reply| {
        if let Some(l) = live {
            let _ = l.reply.send(r);
        }
    };
    // where the pointer or a finger last was, in the window's pixels: a key of the keyboard is found by it
    #[allow(unused_mut)]
    let mut at_px: Option<(f64, f64)> = None;
    let mut last_clock = String::new();
    // a finger that brought the keyboard: the click it makes is that touch, and types nothing
    #[allow(unused_mut)]
    let mut swallow = false;
    // Only deletion repeats in a credential field. Never retain any of the answer for a timer.
    let mut erase: Option<Repeat<()>> = None;
    let mut pending = l.open();
    while code.is_none() {
        // what the card asked for, run
        while let Some(act) = pending.take() {
            match act {
                Action::Begin => {
                    if let Some(old) = live.take() {
                        end(old);
                    }
                    number += 1;
                    match begin(sock.clone(), number, l.user.clone(), tx.clone()) {
                        Ok(t) => live = Some(t),
                        Err(why) => pending = l.turn(Turn::Failed(why)),
                    }
                }
                Action::Answer => {
                    let s = l.take_answer();
                    tell(&live, Reply::Answer(s));
                }
                Action::GoOn => tell(&live, Reply::GoOn),
                Action::Start => {
                    let cmd = vec![shell_of(&l.user), "-l".to_string()];
                    let env: Vec<String> = match l.session() {
                        Session::Desktop => vec![],
                        Session::Shell => vec!["SPARK_SHELL_SESSION=shell".into()],
                    };
                    tell(&live, Reply::Start(cmd, env));
                }
                Action::Cancel => {
                    if let Some(old) = live.take() {
                        end(old);
                    }
                }
                Action::Power(p) => {
                    let argv = match p {
                        Power::Restart => a.restart.clone(),
                        Power::Shutdown => a.shutdown.clone(),
                    };
                    let tx = tx.clone();
                    std::thread::spawn(move || {
                        let Some((cmd, rest)) = argv.as_ref().and_then(|v| v.split_first()) else {
                            return;
                        };
                        let r = std::process::Command::new(cmd)
                            .args(rest)
                            .stdin(std::process::Stdio::null())
                            .stdout(std::process::Stdio::null())
                            .stderr(std::process::Stdio::null())
                            .status();
                        let why = match r {
                            Ok(s) if s.success() => return,
                            Ok(s) => match s.code() {
                                Some(c) => format!("exit {}", c),
                                None => "stopped by a signal".into(),
                            },
                            Err(e) => e.to_string(),
                        };
                        let _ = tx.send(Ev::PowerFailed(p, why));
                    });
                }
            }
            dirty = true;
        }
        if l.done {
            if let Some(f) = &a.signed_in {
                let _ = std::fs::write(f, "");
            }
            if let Some(f) = &a.last {
                keep_last(f, &l.user);
            }
            code = Some(0);
            break;
        }
        let now = clock();
        if now != last_clock {
            last_clock = now;
            dirty = true;
        }
        let c = card::login(&l, &last_clock, card::width(face.cols()));
        if dirty {
            face.draw(&l, &pal, &c);
            dirty = false;
        }
        let ev = if let Some(timer) = &mut erase {
            match rx.recv_timeout(timer.wait()) {
                Ok(ev) => ev,
                Err(mpsc::RecvTimeoutError::Disconnected) => break,
                Err(mpsc::RecvTimeoutError::Timeout) => {
                    if timer.due(Instant::now()).is_some() {
                        pending = l.key(Key::Backspace);
                        dirty = true;
                    }
                    continue;
                }
            }
        } else {
            let Ok(ev) = rx.recv() else { break };
            ev
        };
        #[allow(unused_mut)]
        let mut reset = matches!(
            ev,
            Ev::Term(Event::FocusLost | Event::Resize(..) | Event::Key(_) | Event::Paste(_)) | Ev::Turn(..)
        );
        #[cfg(target_os = "linux")]
        {
            reset |= matches!(ev, Ev::Px(..) | Ev::Font(..) | Ev::Gone);
        }
        if let Ev::Term(Event::Mouse(m)) = &ev {
            if matches!(m.kind, MouseEventKind::Up(_) | MouseEventKind::Down(_)) {
                erase = None;
            }
            #[cfg(target_os = "linux")]
            {
                reset |= matches!(m.kind, MouseEventKind::Drag(_))
                    && erase.is_some()
                    && !matches!(
                        face.hit(&l, &c, m.column, m.row, at_px),
                        Some(Target::Standard(spark_keyboard::standard::Act::Press(spark_keyboard::standard::Does::Named(
                            spark_keyboard::standard::Named::BackSpace
                        )))) | Some(Target::Pad(spark_keyboard::Press::Delete))
                    );
            }
        }
        if reset {
            erase = None;
            l.keys = Default::default();
            dirty = true;
        }
        match ev {
            Ev::Tick => dirty |= face.settle(),
            #[cfg(target_os = "linux")]
            Ev::Px(w, h) => {
                face.sized(w, h);
                dirty = true;
            }
            #[cfg(target_os = "linux")]
            Ev::Font(cell, small) => {
                if let Face::Own(w) = &mut face {
                    w.handle.cell = cell;
                    w.handle.small = small;
                }
            }
            #[cfg(target_os = "linux")]
            Ev::Gone => code = Some(WINDOW_GONE),
            #[cfg(target_os = "linux")]
            Ev::At(x, y) => at_px = Some((x, y)),
            #[cfg(target_os = "linux")]
            Ev::Touch => {
                if !l.keypad.shown {
                    l.touched();
                    swallow = true;
                    dirty = true;
                }
            }
            Ev::Spark(r) => {
                dirty |= l.spark != Some(r);
                l.spark = Some(r);
            }
            Ev::Turn(n, t) => {
                // a turn of a talk that was ended since: dropped
                if n != number || live.is_none() {
                    continue;
                }
                if !matches!(t, Turn::Ask { .. } | Turn::Told(_) | Turn::Through) {
                    // its last word: the thread has ended
                    live = None;
                }
                pending = l.turn(t);
                dirty = true;
            }
            Ev::PowerFailed(p, why) => {
                l.power_failed(p, &why);
                dirty = true;
            }
            Ev::Term(Event::Resize(_, _)) => {
                face.resized();
                dirty = true;
            }
            Ev::Term(Event::Key(k)) if pressed(&k) => {
                let Some(key) = key_of(k.code, k.modifiers) else { continue };
                // a key of the keyboard: the on-screen one's panel goes
                l.typed();
                pending = l.key(key);
                dirty = true;
            }
            Ev::Term(Event::Mouse(m)) if m.kind == MouseEventKind::Down(MouseButton::Left) => {
                if std::mem::take(&mut swallow) {
                    continue;
                }
                let target = face.hit(&l, &c, m.column, m.row, at_px);
                if matches!(target, Some(Target::Card(_))) {
                    l.keys = Default::default();
                }
                pending = match target {
                    #[cfg(target_os = "linux")]
                    Some(Target::Pad(p)) => {
                        if p == spark_keyboard::Press::Delete && l.busy.is_none() {
                            erase = Some(Repeat::new((), Instant::now()));
                        }
                        l.press(p)
                    }
                    #[cfg(target_os = "linux")]
                    Some(Target::Standard(spark_keyboard::standard::Act::Hide)) => {
                        l.typed();
                        None
                    }
                    #[cfg(target_os = "linux")]
                    Some(Target::Standard(spark_keyboard::standard::Act::Press(d))) if l.busy.is_none() => login::local_key(&mut l.keys, d).and_then(|key| {
                        if key == Key::Backspace {
                            erase = Some(Repeat::new((), Instant::now()));
                        }
                        l.key(key)
                    }),
                    Some(Target::Card(Hit::Key(k))) => l.key(k),
                    Some(Target::Card(Hit::Name)) if l.view == login::View::Talk => l.another(),
                    Some(Target::Card(Hit::Session(s))) => {
                        if l.desktop && l.busy.is_none() {
                            l.session = s;
                        }
                        None
                    }
                    _ => None,
                };
                dirty = true;
            }
            // a paste never lands in a password or a hidden answer: what is typed there is typed by hand
            Ev::Term(Event::Paste(t)) if l.takes_paste() => {
                for c in t.chars().filter(|c| !c.is_control()) {
                    l.key(Key::Char(c));
                }
                dirty = true;
            }
            _ => {}
        }
    }
    if let Some(old) = live.take() {
        if code != Some(0) {
            end(old);
        }
    }
    face.close();
    std::process::exit(code.unwrap_or(0));
}
