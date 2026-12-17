// The tests' own pieces: the two palettes the records name, a stub MCP
// server on in-process pipes, and a pump that feeds its messages to the app.
#![allow(dead_code)]

use serde_json::{json, Value};
use spark_dialog::app::{App, Config};
use spark_dialog::draw::{Size, Step};
use spark_dialog::grid::{Buffer, CellDiffOption};
use spark_dialog::grid::{Color, Modifier};
use spark_dialog::mcp::{Incoming, Server};
use spark_dialog::palette::Palette;
use spark_dialog::scene::{self, Metrics, Scene};
use spark_dialog::scrub::cells;
use std::io::{BufRead, BufReader, Write};
use std::sync::mpsc::{sync_channel, Receiver};
use std::time::{Duration, Instant};

pub fn palette(name: &str) -> Palette {
    let t: &[(&str, &str)] = match name {
        "tokyonight-night" => &[
            ("HEX_FG", "c0caf5"),
            ("HEX_ACCENT", "7aa2f7"),
            ("PANEL_MUTED", "7b84ae"),
            ("PANEL_BG", "282a38"),
            ("PANEL_HI", "373a4b"),
            ("HEX_ANSI_1", "f7768e"),
            ("HEX_ANSI_2", "9ece6a"),
        ],
        _ => &[
            ("HEX_FG", "657b83"),
            ("HEX_ACCENT", "268bd2"),
            ("PANEL_MUTED", "839497"),
            ("PANEL_BG", "f0ebdb"),
            ("PANEL_HI", "e2e0d2"),
            ("HEX_ANSI_1", "dc322f"),
            ("HEX_ANSI_2", "859900"),
        ],
    };
    Palette::from(|k| t.iter().find(|(a, _)| *a == k).map(|(_, v)| v.to_string()))
}

pub type Script = Box<dyn FnMut(&Value, &mut dyn FnMut(Value)) + Send>;

/// A stub provider: `script` answers each request it is sent (it may send
/// requests and notifications of its own through the writer it is handed).
pub fn stub(idx: usize, label: &str, mut script: Script, tx: std::sync::mpsc::SyncSender<Incoming>) -> Server {
    let (from_host, to_stub) = std::io::pipe().unwrap();
    let (from_stub, to_host) = std::io::pipe().unwrap();
    std::thread::spawn(move || {
        let mut out = to_host;
        let r = BufReader::new(from_host);
        for line in r.lines() {
            let Ok(line) = line else { return };
            let Ok(v) = serde_json::from_str::<Value>(&line) else { continue };
            let mut send = |m: Value| {
                let _ = writeln!(out, "{}", m);
                let _ = out.flush();
            };
            script(&v, &mut send);
        }
    });
    Server::on_pipes(idx, label, from_stub, to_stub, tx)
}

pub fn result(id: &Value, r: Value) -> Value {
    json!({"jsonrpc": "2.0", "id": id, "result": r})
}

/// The ordinary answers: initialize, tools, rows; None for anything else.
pub fn ordinary(label: &str, v: &Value, tools: &Value, rows: &Value) -> Option<Value> {
    let id = v.get("id")?;
    match v.get("method")?.as_str()? {
        "initialize" => Some(result(
            id,
            json!({"protocolVersion": "2025-06-18", "capabilities": {"tools": {}, "resources": {"subscribe": true}}, "serverInfo": {"name": label, "title": format!("{} now", label), "version": "1"}}),
        )),
        "tools/list" => Some(result(id, json!({"tools": tools}))),
        "resources/read" => Some(result(
            id,
            json!({"contents": [{"uri": format!("spark-shell://{}/rows", label), "mimeType": "application/json", "text": rows.to_string()}]}),
        )),
        "resources/subscribe" | "resources/unsubscribe" => Some(result(id, json!({}))),
        _ => None,
    }
}

pub fn app_with(labels: &[&str]) -> (App, Receiver<Incoming>, std::sync::mpsc::SyncSender<Incoming>) {
    let (tx, rx) = sync_channel(256);
    let cfg = Config {
        model: false,
        talk: false,
        ..Config::default()
    };
    let app = App::new(cfg, &labels.iter().map(|s| s.to_string()).collect::<Vec<_>>());
    (app, rx, tx)
}

/// Nord as the dialog wears it, and the measures of its sheets: a page in pixels is read at them.
pub fn nord() -> Palette {
    let t = [
        ("HEX_FG", "d8dee9"),
        ("HEX_ACCENT", "88c0d0"),
        ("PANEL_MUTED", "aeb5c2"),
        ("PANEL_BG", "3d434f"),
        ("PANEL_HI", "4c525e"),
        ("HEX_ANSI_1", "bf616a"),
        ("HEX_ANSI_2", "a3be8c"),
    ];
    Palette::from(|k| t.iter().find(|(a, _)| *a == k).map(|(_, v)| v.to_string()))
}

pub const M: Metrics = Metrics::SHEET;
pub const ACCENT: [u8; 3] = [0x88, 0xc0, 0xd0];
pub const MUTED: [u8; 3] = [0xae, 0xb5, 0xc2];
pub const LIT: [u8; 3] = [0x4c, 0x52, 0x5e];

/// The app's frame in a window of its own, `w` by `h` pixels.
pub fn frame(a: &mut App, w: f64, h: f64) -> Scene {
    a.size = scene::size(a, &M, w, h);
    scene::build(a, &nord(), &M, w, h, &[])
}

/// The words drawn: each with its left edge, its line's top, its size, its color.
pub fn words(s: &Scene) -> Vec<(String, f64, f64, Size, [u8; 3])> {
    s.steps
        .iter()
        .filter_map(|st| match st {
            Step::Text { x, y, text, size, color, .. } => Some((text.clone(), *x, *y, *size, *color)),
            _ => None,
        })
        .collect()
}

pub fn word(s: &Scene, text: &str) -> (f64, f64, Size, [u8; 3]) {
    words(s)
        .into_iter()
        .find(|w| w.0 == text)
        .map(|w| (w.1, w.2, w.3, w.4))
        .unwrap_or_else(|| panic!("no words {text:?} among {:?}", words(s).iter().map(|w| &w.0).collect::<Vec<_>>()))
}

pub fn fills(s: &Scene, color: [u8; 3]) -> Vec<(f64, f64, f64, f64)> {
    s.steps
        .iter()
        .filter_map(|st| match st {
            Step::Fill { x, y, w, h, color: c } if *c == color => Some((*x, *y, *w, *h)),
            _ => None,
        })
        .collect()
}

/// How long a wait for a state may last: a guard so a test that hangs ends, never a guess at how long
/// an answer takes (#189). A starved test thread (a slow runner, a gate run beside a build) waits
/// seconds for an answer that took milliseconds.
pub const WAIT: Duration = Duration::from_secs(10);

/// How long a test that something does not happen watches for it. A slow machine can only make such
/// a test pass, never fail.
pub const QUIET: Duration = Duration::from_secs(2);

/// Feed the app what the stubs say until `done` holds; false only when it never does.
pub fn pump(app: &mut App, rx: &Receiver<Incoming>, done: impl Fn(&App) -> bool) -> bool {
    pump_for(app, rx, WAIT, done)
}

/// Feed the app what the stubs say until `done` holds, `wait` at most: a message, then a tick. When
/// the time is up, what is already in the queue is still fed, so a thread that waited for its turn
/// takes the answers that came meanwhile (#189).
pub fn pump_for(app: &mut App, rx: &Receiver<Incoming>, wait: Duration, done: impl Fn(&App) -> bool) -> bool {
    let end = Instant::now() + wait;
    let mut late = 0;
    loop {
        if done(app) {
            return true;
        }
        let left = end.saturating_duration_since(Instant::now());
        match rx.recv_timeout(left.min(Duration::from_millis(20))) {
            Ok(m) => {
                app.incoming(m);
            }
            Err(_) if left.is_zero() => return done(app),
            Err(_) => {}
        }
        app.tick(Instant::now());
        if left.is_zero() {
            late += 1;
            if late > 256 {
                return done(app);
            }
        }
    }
}

/// A rendered buffer as HTML in its real colors, for a person to look at
/// before a golden is kept and for the design system's preview: one span
/// per run of one style, a glyph outside ASCII held to one cell, a
/// picture's cells one image (`picture`, its URL).
pub fn html_runs(buf: &Buffer, pal: &Palette, caption: &str, picture: &str) -> String {
    // no air around the frame (v0.124.5): the window has none of its own, so the render shows its edges as they are
    let hex = |c: Color, d: Color| match if c == Color::Reset { d } else { c } {
        Color::Rgb(r, g, b) => format!("#{:02x}{:02x}{:02x}", r, g, b),
        _ => "inherit".into(),
    };
    let esc = |s: &str| s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;");
    let mut out = format!(
        "<div><p style=\"color:{};font-size:13px;margin:0 0 8px\">{}</p><div style=\"background:{};padding:0;white-space:pre;width:{}ch;line-height:19px\">",
        hex(pal.muted, pal.muted),
        esc(caption),
        hex(pal.surface, pal.surface),
        buf.area.width
    );
    let (w, h) = (buf.area.width, buf.area.height);
    for y in 0..h {
        let mut run = String::new();
        let mut style = String::new();
        let mut skip = 0;
        let mut x = 0;
        while x < w {
            let c = &buf[(x, y)];
            if c.diff_option == CellDiffOption::Skip {
                let mut n = 0;
                while x < w && buf[(x, y)].diff_option == CellDiffOption::Skip {
                    n += 1;
                    x += 1;
                }
                if !run.is_empty() {
                    out.push_str(&format!("<span style=\"{}\">{}</span>", style, run));
                    run.clear();
                }
                out.push_str(&format!("<img src=\"{}\" alt=\"\" style=\"display:inline-block;width:{}ch;height:19px;vertical-align:bottom;object-fit:contain;object-position:left\">", esc(picture), n));
                continue;
            }
            if skip > 0 {
                skip -= 1;
                x += 1;
                continue;
            }
            let sym = c.symbol();
            let sym = if sym.is_empty() { " " } else { sym };
            skip = cells(sym).saturating_sub(1);
            let bold = if c.modifier.contains(Modifier::BOLD) { "font-weight:700;" } else { "" };
            let st = format!("color:{};background:{};{}", hex(c.fg, pal.fg), hex(c.bg, pal.surface), bold);
            if st != style && !run.is_empty() {
                out.push_str(&format!("<span style=\"{}\">{}</span>", style, run));
                run.clear();
            }
            style = st;
            if sym.is_ascii() {
                run.push_str(&esc(sym));
            } else {
                run.push_str(&format!(
                    "<span style=\"display:inline-block;width:{}ch;text-align:center\">{}</span>",
                    cells(sym).max(1),
                    esc(sym)
                ));
            }
            x += 1;
        }
        if !run.is_empty() {
            out.push_str(&format!("<span style=\"{}\">{}</span>", style, run));
        }
        out.push('\n');
    }
    out.push_str("</div></div>");
    out
}

/// The text's size in the measures a face of `points` has, as Monaspace's at 12 does.
pub fn at_points(points: f64) -> Metrics {
    let k = points / 12.0;
    let r = |v: f64| (v * k).round();
    Metrics {
        cw: r(M.cw),
        ch: r(M.ch),
        up: r(M.up),
        sw: r(M.sw),
        sh: r(M.sh),
        sup: r(M.sup),
        big: Metrics::big_of(r(M.cw), r(M.up)),
    }
}

/// The targets smaller than a finger's 44 pixels, each way (#a5-home-consistency). A row its list's edge cuts is the
/// list's scroll, not a size.
pub fn under_a_finger(s: &Scene) -> Vec<String> {
    s.hits
        .iter()
        .filter(|t| {
            let cut = s.lists.iter().any(|l| (t.y - l.y).abs() < 0.5 || (t.y + t.h - l.y - l.h).abs() < 0.5);
            // the menu's mark has all there is between the window's edge and the search line's text
            let edge = t.target == scene::Target::Mark && t.x == 0.0;
            (t.w < 44.0 && !edge) || (t.h < 44.0 && !cut)
        })
        .map(|t| format!("{:?} {}x{}", t.target, t.w, t.h))
        .collect()
}
