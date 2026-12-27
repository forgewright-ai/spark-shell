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

/// The palettes the records name: tokyonight-night as kept here, anything else the gallery's solarized-light as the
/// dialog wears it (a copy by hand kept the tones the gallery lifted, #395).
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
        _ => return theme_palette(&gallery_theme("solarized-light")),
    };
    Palette::from(|k| t.iter().find(|(a, _)| *a == k).map(|(_, v)| v.to_string()))
}

pub type Rgb = [u8; 3];

pub fn hex(s: &str) -> Rgb {
    let v = u32::from_str_radix(s.trim().trim_start_matches('#'), 16).unwrap();
    [(v >> 16) as u8, (v >> 8) as u8, v as u8]
}

fn put(c: Rgb) -> String {
    format!("{:02x}{:02x}{:02x}", c[0], c[1], c[2])
}

/// look.sh's hex_mix: `a` moved `p` percent toward `b`, each channel cut to a whole number.
pub fn mix(a: Rgb, b: Rgb, p: i32) -> Rgb {
    std::array::from_fn(|i| (i32::from(a[i]) + (i32::from(b[i]) - i32::from(a[i])) * p / 100) as u8)
}

/// A theme file's names and values.
pub fn theme_file(path: &std::path::Path) -> std::collections::HashMap<String, String> {
    std::fs::read_to_string(path)
        .unwrap()
        .lines()
        .filter_map(|l| l.split_once('='))
        .map(|(k, v)| (k.to_string(), v.trim().to_string()))
        .collect()
}

/// A theme of the gallery by its name.
pub fn gallery_theme(name: &str) -> std::collections::HashMap<String, String> {
    theme_file(std::path::Path::new(&format!("{}/../../gallery/theme/{name}.env", env!("CARGO_MANIFEST_DIR"))))
}

/// The dialog's palette as look.sh's panel_load gives it from a theme's file.
pub fn theme_palette(kv: &std::collections::HashMap<String, String>) -> Palette {
    use spark_dialog::picker::contrast;
    let k = |n: &str| hex(&kv[n]);
    let (bg, fg, muted) = (k("THEME_BG"), k("THEME_FG"), k("THEME_MUTED"));
    let panel = mix(bg, fg, 9);
    let mut m = mix(muted, fg, 35);
    let mut p = 40;
    while p <= 100 && contrast(m, panel) < 450 {
        m = mix(muted, fg, p);
        p += 5;
    }
    let keys: std::collections::HashMap<&str, String> = std::collections::HashMap::from([
        ("HEX_FG", put(fg)),
        ("HEX_ACCENT", put(k("THEME_ACCENT"))),
        ("PANEL_MUTED", put(m)),
        ("PANEL_BG", put(panel)),
        ("PANEL_HI", put(mix(bg, fg, 18))),
        ("HEX_ANSI_1", put(k("THEME_ANSI_1"))),
        ("HEX_ANSI_2", put(k("THEME_ANSI_2"))),
    ]);
    Palette::from(|n| keys.get(n).cloned())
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

/// Whether the key strip carries a shortcut beside its four places: a key of the row's other groups drawn on the line
/// Esc is on.
pub fn strip_has_shortcut(app: &App, s: &Scene) -> bool {
    let Some(places) = app.key_places(app.preview_pages.max(1)) else {
        return false;
    };
    let all = words(s);
    let line = all.iter().filter(|w| w.0 == "Esc").map(|w| w.2).fold(f64::MIN, f64::max);
    let four: Vec<String> = places.four().iter().map(|(_, p)| p.key.clone()).collect();
    let more: Vec<String> = places
        .more
        .iter()
        .map(|g| g.iter().filter(|(_, k, _)| *k).map(|(t, ..)| t.as_str()).collect::<Vec<_>>().join(" "))
        .filter(|k| !k.is_empty() && !four.contains(k))
        .collect();
    all.iter().any(|w| w.2 == line && more.contains(&w.0))
}

/// The key strip's chips drawn with no word before them (the owner's photo of v0.235.1: "[Space] [F7]"): each chip
/// on the strip has its word, or it is not on the strip. Empty when every chip that has a word says it.
pub fn chips_without_words(app: &App, s: &Scene) -> Vec<String> {
    let Some(places) = app.key_places(app.preview_pages.max(1)) else {
        return vec![];
    };
    let all = words(s);
    let line = all.iter().filter(|w| w.0 == "Esc").map(|w| w.2).fold(f64::MIN, f64::max);
    let mut strip: Vec<_> = all.into_iter().filter(|w| w.2 == line).collect();
    strip.sort_by(|a, b| a.1.total_cmp(&b.1));
    let four = places.four().map(|(_, p)| p.clone());
    let keyed: Vec<(String, bool)> = four
        .iter()
        .map(|p| (p.key.clone(), !p.word.is_empty()))
        .chain(places.more.iter().map(|g| {
            let key = g.iter().filter(|(_, k, _)| *k).map(|(t, ..)| t.as_str()).collect::<Vec<_>>().join(" ");
            (key, g.iter().any(|(t, k, _)| !k && !t.trim().is_empty()))
        }))
        .collect();
    let is_key = |t: &str| keyed.iter().any(|(k, _)| k == t);
    let mut bare = vec![];
    for (i, w) in strip.iter().enumerate() {
        let has_word = keyed.iter().any(|(k, has)| *k == w.0 && *has);
        if has_word && (i == 0 || is_key(&strip[i - 1].0)) {
            bare.push(w.0.clone());
        }
    }
    bare
}

/// The drawn icons named `name` (icons.rs): each one's left edge, its box's top and its color.
pub fn drawn(s: &Scene, name: &str) -> Vec<(f64, f64, [u8; 3])> {
    let shapes = spark_dialog::icons::shapes(name).unwrap_or_else(|| panic!("no icon {name}"));
    s.steps
        .iter()
        .filter_map(|st| match st {
            Step::Sign { x, y, shapes: sh, color, .. } if std::ptr::eq(*sh, shapes) => Some((*x, *y, *color)),
            _ => None,
        })
        .collect()
}

/// Whether the "opens" chevron stands on the line of words whose top is `top`.
pub fn chevron_beside(s: &Scene, top: f64) -> bool {
    drawn(s, "opens").iter().any(|(_, y, _)| (y - top).abs() < 12.0)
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

/// A letter's width as Monaspace draws it at `points` (96 dots an inch): 0.6 of its size, the small face 0.75 of
/// that size, on a whole pixel as hinting puts it. 16 points draws a small letter 10 wide, not 12's 7 scaled to 9.
pub fn face_adv(points: f64, size: spark_dialog::draw::Size) -> f64 {
    let px = points * 96.0 / 72.0;
    let times = if size == Size::Small { 0.75 } else { 1.0 };
    (0.6 * px * times).round()
}

/// The text's size in the measures a face of `points` has: its letters as wide as the face draws them (12's scaled
/// down to 9 a small letter at 16 points, where the face draws 10, and a key's chip lost its right air), its lines
/// as tall as 12's scaled.
pub fn at_points(points: f64) -> Metrics {
    let k = points / 12.0;
    let r = |v: f64| (v * k).round();
    let cw = face_adv(points, Size::Main);
    Metrics {
        cw,
        ch: r(M.ch),
        up: r(M.up),
        sw: face_adv(points, Size::Small),
        sh: r(M.sh),
        sup: r(M.sup),
        big: Metrics::big_of(cw, r(M.up)),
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

/// Prep B's pages (#a6-home-redesign): each section's rows as its provider gave them under the suite's stand-ins
/// (SPARK_SHELL_PAGES, test/shell_test.sh), and each page's words and fills beside them. Scaffolding for the refactor:
/// arc 1's first half leaves every baseline as it is; they go after arc 3.
pub const PAGES: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/pages");

/// The window, the wide screen and the tall one.
pub const PAGE_SIZES: [(f64, f64); 3] = [(600.0, 834.0), (1920.0, 1080.0), (1200.0, 1920.0)];

/// Each fixture's section and its rows' JSON, by name.
pub fn page_fixtures() -> Vec<(String, String)> {
    let mut all: Vec<(String, String)> = std::fs::read_dir(PAGES)
        .expect("the pages' fixtures")
        .filter_map(|e| e.ok()?.path().to_str().map(String::from))
        .filter_map(|p| Some((p.strip_suffix(".json")?.rsplit('/').next()?.to_string(), std::fs::read_to_string(&p).ok()?)))
        .collect();
    all.sort();
    all
}

/// A page under a section, recorded in tests/pages/sub as SECTION-PAGE.json (clock-settings, bar-pad).
pub fn sub_fixture(name: &str) -> String {
    std::fs::read_to_string(format!("{PAGES}/sub/{name}.json")).unwrap_or_else(|_| panic!("no page {name} in {PAGES}/sub"))
}

/// A section's page as main.rs frames it in a window of `w` by `h` pixels.
pub fn page_scene(label: &str, rows: &str, w: f64, h: f64) -> Scene {
    let a = page_app(label, rows, w, h);
    scene::build(&a, &nord(), &M, w, h, &[])
}

/// The app showing a section's page as main.rs has it in a window of `w` by `h` pixels.
pub fn page_app(label: &str, rows: &str, w: f64, h: f64) -> App {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = spark_dialog::app::Provider::new(label);
    p.ready = true;
    p.rows = spark_dialog::model::rows(rows).unwrap_or_else(|| panic!("{label}: its rows"));
    a.providers = vec![p];
    a.view = spark_dialog::app::View::Section(0);
    a.came_from = vec![spark_dialog::app::View::Home];
    a.pixels = true;
    a.window_focused = true;
    a.rest_light();
    a.framed = true;
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    a.size = scene::size(&a, &M, w, h);
    a
}

/// A section's page among every recorded section as a running provider, as the dialog runs them all: the settings
/// list, a parent's page and its title are at hand, as the box draws them (cyan, 2026-12-24: one provider alone left
/// two entries on the settings list).
pub fn tree_page(label: &str, w: f64, h: f64) -> App {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    for (l, rows) in page_fixtures() {
        let mut p = spark_dialog::app::Provider::new(&l);
        p.ready = true;
        p.rows = spark_dialog::model::rows(&rows).unwrap_or_else(|| panic!("{l}: its rows"));
        a.providers.push(p);
    }
    let at = a
        .providers
        .iter()
        .position(|p| p.label == label)
        .unwrap_or_else(|| panic!("{label}: no record"));
    a.view = spark_dialog::app::View::Section(at);
    a.came_from = vec![spark_dialog::app::View::Home];
    a.pixels = true;
    a.window_focused = true;
    a.rest_light();
    a.framed = true;
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    a.size = scene::size(&a, &M, w, h);
    a
}

/// A section's page at the text size `m` (line 072).
pub fn page_scene_at(label: &str, rows: &str, w: f64, h: f64, m: &Metrics) -> Scene {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = spark_dialog::app::Provider::new(label);
    p.ready = true;
    p.rows = spark_dialog::model::rows(rows).unwrap_or_else(|| panic!("{label}: its rows"));
    a.providers = vec![p];
    a.view = spark_dialog::app::View::Section(0);
    a.came_from = vec![spark_dialog::app::View::Home];
    a.pixels = true;
    a.window_focused = true;
    a.rest_light();
    a.framed = true;
    a.pane_fits = scene::splits(m, w);
    a.size = scene::size(&a, m, w, h);
    scene::build(&a, &nord(), m, w, h, &[])
}

/// The same page with its row `n` lit by a key (the component sheet, line 022).
pub fn page_scene_lit(label: &str, rows: &str, w: f64, h: f64, n: usize) -> Scene {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = spark_dialog::app::Provider::new(label);
    p.ready = true;
    p.rows = spark_dialog::model::rows(rows).unwrap_or_else(|| panic!("{label}: its rows"));
    a.providers = vec![p];
    a.view = spark_dialog::app::View::Section(0);
    a.came_from = vec![spark_dialog::app::View::Home];
    a.pixels = true;
    a.window_focused = true;
    (a.in_list, a.sel, a.list_keys) = (true, n, true);
    a.framed = true;
    a.pane_fits = scene::splits(&M, w);
    a.size = scene::size(&a, &M, w, h);
    scene::build(&a, &nord(), &M, w, h, &[])
}

/// A scene's words and fills, a line each, in the order drawn.
pub fn scene_text(s: &Scene) -> String {
    let hex = |c: &[u8; 3]| format!("{:02x}{:02x}{:02x}", c[0], c[1], c[2]);
    let mut out = String::new();
    for st in &s.steps {
        let line = match st {
            Step::Fill { x, y, w, h, color } => format!("fill {x} {y} {w} {h} {}", hex(color)),
            Step::Under { x, y, w, color } => format!("under {x} {y} {w} {}", hex(color)),
            Step::Text { x, y, text, size, color, bold } => format!("text {x} {y} {size:?} {} {bold} {text:?}", hex(color)),
            Step::Symbol { x, y, text, color, bold, .. } => format!("symbol {x} {y} {} {bold} {text:?}", hex(color)),
            Step::Specimen {
                x,
                base,
                text,
                face,
                size,
                color,
            } => format!("specimen {x} {base} {size:?} {} {face:?} {text:?}", hex(color)),
            // a drawn icon by its name (arc 1: the chevrons are drawn, no letters)
            Step::Sign { x, y, side, shapes, color } => {
                let name = spark_dialog::icons::NAMES
                    .iter()
                    .find(|n| spark_dialog::icons::shapes(n).is_some_and(|s| std::ptr::eq(s, *shapes)))
                    .unwrap_or(&"?");
                format!("sign {x} {y} {side} {} {name}", hex(color))
            }
            _ => continue,
        };
        out.push_str(&line);
        out.push('\n');
    }
    out
}

/// The founder's desk look, Phosphor Trace, as the dialog wears it: the drawings of the home redesign are in it.
pub fn desk() -> Palette {
    let t = [
        ("HEX_FG", "c4e4cb"),
        ("HEX_ACCENT", "7beba2"),
        ("PANEL_MUTED", "a3c0ab"),
        ("PANEL_BG", "1c2a24"),
        ("PANEL_HI", "2d3c34"),
        ("PANEL_BAND", "335a43"),
        ("HEX_ANSI_1", "ef8b7c"),
        ("HEX_ANSI_2", "78c991"),
    ];
    Palette::from(|k| t.iter().find(|(a, _)| *a == k).map(|(_, v)| v.to_string()))
}

/// The app's frame as a picture in the desk look, in PICTURES=DIR, named `name`, for people to read against a
/// drawing; nothing without it. cairo and pango, so Linux.
#[cfg(not(target_os = "linux"))]
pub fn picture(_: &App, _: f64, _: f64, _: &str) {}

/// The same picture with the text at `points`, its measures `m` (at_points).
#[cfg(not(target_os = "linux"))]
pub fn picture_at(_: &App, _: &Metrics, _: f64, _: f64, _: f64, _: &str) {}

/// The app's frame as a picture in the desk look, in PICTURES=DIR, named `name`, for people to read against a
/// drawing; nothing without it.
#[cfg(target_os = "linux")]
pub fn picture(a: &App, w: f64, h: f64, name: &str) {
    use spark_dialog::draw::Step;
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(dir) = std::env::var("PICTURES") else { return };
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
    let mut steps = vec![Step::Fill {
        x: 0.0,
        y: 0.0,
        w,
        h,
        color: [0x1c, 0x2a, 0x24],
    }];
    steps.extend(scene::build(a, &desk(), &M, w, h, &[]).steps);
    std::fs::create_dir_all(&dir).unwrap();
    assert!(paint::png(&lib, &font, w as i32, h as i32, &steps, &format!("{dir}/{name}.png")));
}

/// Names from the machine are never translated, our own words are (the designer's read: under pt_BR the networks
/// home and open read "in\u{ed}cio" and "abrir"). Networks, bluetooth devices, a player's title and the sound devices
/// of a pick keep their names; a pick's off and a module's hidden still say the catalog's words, given as `off` and `hidden`.
pub fn names_stay_and_our_words_are_said(off: &str, hidden: &str) {
    let net = |id: &str, text: &str| json!({"id": id, "sign": "blank", "text": text, "tool": null, "columns": []});
    let device = |name: &str, sent: &str| json!({"shown": name, "sent": sent, "tool": {"name": "output_use", "arguments": {"name": sent}}});
    let page = json!({"title": "wifi", "rows": [
        net("wifi:row:saved-b2b35068120a", "home"),
        net("wifi:row:near-dc71b9439001", "open"),
        net("wifi:connect wifi:1", "home"),
        net("wifi:disconnect wifi:2", "open"),
        net("wifi:saved home", "home"),
        net("bluetooth:pair bt:09", "open"),
        net("bluetooth:connect bt:8d", "home"),
        net("bluetooth:disconnect bt:7a", "open"),
        json!({"id": "media:row:mpv", "sign": "blank", "text": "home", "columns": [], "row_kind": "does",
               "tool": {"name": "media_player", "arguments": {"player": "mpv", "to": "play"}}}),
        {"id": "output:row:device", "sign": "blank", "text": "output", "tool": null, "row_kind": "choice",
         "step": {"values": [device("home", "0"), device("open", "1")], "at": 0, "kind": "pick"}},
        {"id": "microphone:row:device", "sign": "blank", "text": "input", "tool": null, "row_kind": "choice",
         "step": {"values": [device("open", "0"), device("home", "1")], "at": 0, "kind": "pick"}},
        {"id": "keyboard:row:repeat-rate", "sign": "blank", "text": "repeat rate", "tool": null, "row_kind": "amount",
         "step": {"values": [{"shown": "off", "sent": "0"}, {"shown": "15/s", "sent": "15"}], "at": 0,
                  "set": {"name": "keyboard_repeat_rate", "arguments": {}}, "key": "value", "words": ["slower", "faster"], "number": true, "kind": "amount"}},
        {"id": "bar:row:module-cpu", "sign": "blank", "text": "cpu", "tool": null, "row_kind": "choice",
         "step": {"values": [{"shown": "hidden", "sent": "hidden"}, {"shown": "shown", "sent": "shown"}], "at": 0,
                  "set": {"name": "bar_module", "arguments": {"name": "cpu"}}, "key": "to", "words": ["back", "next"], "kind": "pick"}}
    ]});
    let rows = spark_dialog::model::rows(&page.to_string()).unwrap().rows;
    let texts: Vec<&str> = rows[..9].iter().map(|r| r.text.as_str()).collect();
    assert_eq!(
        texts,
        ["home", "open", "home", "open", "home", "open", "home", "open", "home"],
        "networks, devices and a title keep their names"
    );
    let values = |k: usize| {
        rows[k]
            .step
            .as_ref()
            .expect("the step stays")
            .values
            .iter()
            .map(|v| v.shown.clone())
            .collect::<Vec<_>>()
    };
    assert_eq!(
        (values(9), values(10)),
        (vec!["home".to_string(), "open".into()], vec!["open".to_string(), "home".into()]),
        "a pick of sound devices keeps their names"
    );
    assert_ne!(rows[9].text, "output", "the pick's own name is ours, and said");
    assert_eq!(values(11)[0], off, "an amount's off is ours");
    assert_eq!(values(12)[0], hidden, "a module's hidden is ours");
}

/// A lit pick's value beside the one in use, chosen as a person chooses it: Enter opens its list, the one in use lit,
/// Down or Up goes to the next or the one before, and Enter chooses it. A pick has one key, Enter (the arrows change
/// nothing on it).
pub fn choose_beside(a: &mut App, next: bool) {
    use spark_dialog::app::HintKey;
    a.hint_key(HintKey::Enter);
    a.hint_key(if next { HintKey::Down } else { HintKey::Up });
    a.hint_key(HintKey::Enter);
}

/// The bar's page as its provider sends it (tests/pages/bar.json), its words as the catalog says them: the place's
/// hidden, a module's hidden and number, the minimized windows' header (on their own page, sub/bar-pad.json), the
/// minimized count's row name and the row that opens the minimized windows' page. One English word, hidden, is two in
/// Spanish and Portuguese: the place agrees with the bar, a module with itself.
pub fn bar_page_words() -> [String; 6] {
    let page = include_str!("pages/bar.json");
    let mut rows = spark_dialog::model::rows(page).expect("the bar's page").rows;
    rows.extend(
        spark_dialog::model::rows(include_str!("pages/sub/bar-pad.json"))
            .expect("the minimized windows' page")
            .rows,
    );
    let row = |id: &str| rows.iter().find(|r| r.id == id).unwrap_or_else(|| panic!("{id} on the bar's page"));
    let shown = |id: &str, sent: &str| {
        let st = row(id).step.as_ref().unwrap_or_else(|| panic!("{id} keeps its step"));
        st.values
            .iter()
            .find(|v| v.sent == sent)
            .unwrap_or_else(|| panic!("{sent} on {id}"))
            .shown
            .clone()
    };
    [
        shown("bar:row:place", "off"),
        shown("bar:row:module-cpu", "hidden"),
        shown("bar:row:module-cpu", "number"),
        row("bar:row:pad-band").text.clone(),
        row("bar:row:module-pad").text.clone(),
        row("bar:row:pad").text.clone(),
    ]
}

/// Every page draws the control its provider sent on every row, in the language in use (the owner, 2026-12-24: an
/// amount is always a gauge, in every language): a step of the same kind, a switch as a switch. The keyboard's page
/// comes also as a provider in another language says it, its repeat rate in long words ("25 por segundo"), where an
/// amount past 12 letters once lost its gauge.
pub fn every_row_keeps_its_control() {
    let mut pages = page_fixtures();
    let keyboard = pages.iter().find(|(l, _)| l == "keyboard").expect("the keyboard's page").1.clone();
    pages.push(("keyboard".into(), keyboard.replace("/s\"", " por segundo\"")));
    let mut amounts = 0;
    for (label, text) in pages {
        let sent: Value = serde_json::from_str(&text).unwrap_or_else(|e| panic!("{label}: {e}"));
        let rows = spark_dialog::model::rows(&text).unwrap_or_else(|| panic!("{label}: its rows")).rows;
        for r in sent["rows"].as_array().into_iter().flatten() {
            let id = r["id"].as_str().unwrap_or("");
            let Some(got) = rows.iter().find(|x| x.id == id) else { continue };
            if let Some(kind) = r["step"]["kind"].as_str() {
                let st = got.step.as_ref().unwrap_or_else(|| panic!("{label} {id}: its {kind} dropped"));
                assert_eq!(st.amount(), kind == "amount", "{label} {id}: a {kind}");
                amounts += usize::from(kind == "amount");
            }
            assert_eq!(got.switch.is_some(), r.get("switch").is_some_and(|v| !v.is_null()), "{label} {id}: its switch");
        }
    }
    assert!(amounts >= 10, "the pages' amounts: {amounts}");
}

/// A network's security "open" and the verb "open" as the page says them: the wi-fi row's column, then another row's.
pub fn open_said() -> (String, String) {
    let page = json!({"rows": [
        {"id": "wifi:connect cafe", "sign": "ring", "text": "Cafe", "columns": ["open"]},
        {"id": "files:row:a", "sign": "blank", "text": "a", "columns": ["open"]}
    ]});
    let rows = spark_dialog::model::rows(&page.to_string()).expect("the rows").rows;
    (rows[0].columns[0].clone(), rows[1].columns[0].clone())
}

/// The sound page's player rows in the window (600 px) at `points`, each lit in turn, one with a title too long for
/// the row: what is wrong with them, none where a title takes the width up to its player's name (past the value
/// column when it needs the room), the name ends at the row's end, and the two never touch.
pub fn player_rows_hold(points: f64) -> Vec<String> {
    use spark_dialog::app::Item;
    let m = at_points(points);
    let (w, h) = (600.0, 834.0);
    let mut found = vec![];
    for (id, long) in [
        ("media:row:mpv", false),
        ("media:row:firefox.instance_1_42", false),
        ("media:row:firefox.instance_1_42", true),
    ] {
        let mut a = tree_page("output", w, h);
        a.pane_fits = scene::splits(&m, w);
        a.wide = scene::wide(&m, w);
        a.wide3 = scene::wide3(&m, w);
        a.size = scene::size(&a, &m, w, h);
        let media = a.providers.iter().position(|p| p.label == "media").expect("media");
        let r = a.providers[media].rows.rows.iter().position(|r| r.id == id).unwrap_or_else(|| panic!("{id}"));
        if long {
            a.providers[media].rows.rows[r].text = "A lecture on maps and the people who drew them, recorded live in Lisbon".into();
        }
        let row = a.providers[media].rows.rows[r].clone();
        let at = a
            .picks()
            .iter()
            .position(|it| matches!(it, Item::Row(p, q) if *p == media && *q == r))
            .expect("the player");
        (a.in_list, a.sel, a.list_keys) = (true, at, true);
        let s = scene::build(&a, &nord(), &m, w, h, &[]);
        let texts: Vec<(f64, f64, f64, String)> = s
            .steps
            .iter()
            .filter_map(|st| match st {
                Step::Text { x, y, text, size, .. } => {
                    let adv = face_adv(points, *size);
                    let lead = (text.len() - text.trim_start().len()) as f64 * adv;
                    Some((x + lead, x + lead + text.trim().chars().count() as f64 * adv, *y, text.trim().to_string()))
                }
                _ => None,
            })
            .collect();
        let Some(column) = texts.iter().find(|t| t.3 == "Jabra").map(|t| t.0) else {
            found.push(format!("{points} pt: no device value drawn"));
            continue;
        };
        let player = row.columns[0].clone();
        let head: String = row.text.chars().take(8).collect();
        // the name, then the title on its line
        let pair = texts.iter().filter(|n| n.3 == player).find_map(|n| {
            texts
                .iter()
                .find(|t| (t.2 - n.2).abs() < m.row() / 2.0 && t.3.starts_with(&head))
                .map(|t| (t, n))
        });
        let Some((title, name)) = pair else {
            found.push(format!("{points} pt: {player}: its title and name are not drawn on one line"));
            continue;
        };
        let adv = face_adv(points, Size::Main);
        let needs = title.0 + row.text.chars().count() as f64 * adv > column;
        if !long && title.3 != row.text {
            found.push(format!("{points} pt: {player}: {:?} cut though it fits", title.3));
        }
        if long && !title.3.ends_with('\u{2026}') {
            found.push(format!("{points} pt: {player}: a title too long is not cut: {:?}", title.3));
        }
        if needs && title.1 <= column {
            found.push(format!(
                "{points} pt: {player}: the title ends at {:.0}, at or before the value column {column:.0}",
                title.1
            ));
        }
        if title.1 + face_adv(points, Size::Small) > name.0 {
            found.push(format!(
                "{points} pt: {player}: the title ends at {:.0}, touching the name at {:.0}",
                title.1, name.0
            ));
        }
        if name.1 < w - 4.0 * m.cw {
            found.push(format!("{points} pt: {player}: the name ends at {:.0}, short of the row's end", name.1));
        }
    }
    found
}

/// The same picture with the text at `points`, its measures `m` (at_points).
#[cfg(target_os = "linux")]
pub fn picture_at(a: &App, m: &Metrics, points: f64, w: f64, h: f64, name: &str) {
    use spark_dialog::draw::Step;
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(dir) = std::env::var("PICTURES") else { return };
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, &format!("Monaspace Krypton {points}"), 1.0).expect("the font");
    let mut steps = vec![Step::Fill {
        x: 0.0,
        y: 0.0,
        w,
        h,
        color: [0x1c, 0x2a, 0x24],
    }];
    steps.extend(scene::build(a, &desk(), m, w, h, &[]).steps);
    std::fs::create_dir_all(&dir).unwrap();
    assert!(paint::png(&lib, &font, w as i32, h as i32, &steps, &format!("{dir}/{name}.png")));
}

/// Every place of home, its name then at least a space before its words, in the language set: in the window and full
/// screen, and in the terminal (a pt_BR install drew "espacos de trabalho" into its words, 2026-12-25).
pub fn home_names_keep_a_space() {
    use spark_dialog::app::{Item, DESTS};
    let mut app = App::new(Config::default(), &[]);
    app.view = spark_dialog::app::View::Home;
    let dests: Vec<usize> = app
        .items()
        .iter()
        .filter_map(|it| if let Item::Dest(d) = it { Some(*d) } else { None })
        .collect();
    assert!(!dests.is_empty());
    app.pixels = true;
    for (w, h) in [(420.0, 834.0), (600.0, 834.0), (1080.0, 1920.0), (1920.0, 1080.0)] {
        let s = frame(&mut app, w, h);
        let all = words(&s);
        for d in &dests {
            let name = spark_theme::lang::tr(DESTS[*d].name);
            let at = all.iter().find(|x| x.0 == name).unwrap_or_else(|| panic!("{w}: no {name}: {all:?}"));
            let end = at.1 + spark_dialog::scrub::cells(&name) as f64 * M.cw;
            let next = all.iter().filter(|x| x.2 == at.2 && x.1 > at.1).map(|x| x.1).fold(f64::MAX, f64::min);
            assert!(next >= end + M.cw, "{w}: {name} ends at {end}, its words start at {next}");
        }
    }
    app.pixels = false;
    app.size = (60, 40);
    let mut b = spark_dialog::grid::Buffer::empty(spark_dialog::grid::Rect::new(0, 0, 60, 40));
    spark_dialog::ui::draw(&app, &palette("tokyonight-night"), "", &mut b);
    let rows: Vec<String> = (0..40).map(|y| (0..60).map(|x| b[(x, y)].symbol().to_string()).collect()).collect();
    for d in &dests {
        let name = spark_theme::lang::tr(DESTS[*d].name);
        let row = rows
            .iter()
            .find(|r| r.contains(&format!("    {name}")))
            .unwrap_or_else(|| panic!("no {name}: {rows:#?}"));
        let after = &row[row.find(&name).unwrap() + name.len()..];
        assert!(after.starts_with(' '), "terminal: {name} runs into {after:?}");
    }
}

/// Type in Home as a person does. An exact name across accents still beats a literal prefix.
pub fn home_app_accent(typed: &str, name: &str) {
    use spark_dialog::app::{Item, View};
    use spark_dialog::apps::Action;
    let mut a = App::new(Config::default(), &[]);
    a.view = View::Home;
    a.apps.pending = Some((1, "catalog".into()));
    a.apps
        .receive(
            1,
            json!({"apps": [
                {"id":"prefix.desktop","name":format!("{typed} pro")},
                {"id":"word.desktop","name":format!("my {typed}")},
                {"id":"exact.desktop","name":name}
            ]}),
        )
        .unwrap();
    for c in typed.chars() {
        a.typed(c);
    }
    assert_eq!(a.input, typed);
    let picks = a.picks();
    let apps: Vec<_> = picks
        .iter()
        .filter_map(|it| match it {
            Item::Apps(l) => Some(l.label.as_str()),
            _ => None,
        })
        .collect();
    assert_eq!(apps.first(), Some(&name), "{typed:?} found {apps:?}");
    assert!(
        a.in_list && matches!(picks.get(a.sel), Some(Item::Apps(l)) if l.action == Some(Action::Launch("exact.desktop".into()))),
        "{typed:?} should light {name:?}"
    );
    // If both spellings exist, Enter still chooses the one actually typed, even when listed last.
    a.apps.entries[0].name = typed.to_owned();
    a.apps.entries.swap(0, 2);
    let picks = a.picks();
    assert!(
        matches!(&picks[a.best().unwrap()], Item::Apps(l) if l.label == typed),
        "{typed:?} should win the tie"
    );
}

/// A page named by the catalog keeps its accents on screen.
pub fn home_settings_accent(typed: &str) {
    use spark_dialog::app::{Item, View, SETTINGS_DEST};
    let mut a = App::new(Config::default(), &[]);
    a.view = View::Home;
    a.pixels = true;
    for c in typed.chars() {
        a.typed(c);
    }
    assert!(a.in_list && a.picks().get(a.sel) == Some(&Item::Dest(SETTINGS_DEST)));
    let shown = spark_theme::lang::tr("settings");
    assert!(words(&frame(&mut a, 600., 834.)).iter().any(|w| w.0 == shown), "{shown}");
}

/// Home's search in the language set: a found setting's page word and a kind's "N more" row are the catalog's, in
/// the window and in the terminal (a pt_BR install drew "power" and "2 more" in English, 2026-12-25).
pub fn home_search_speaks_the_language() {
    let mut a = tree_page("power", 600.0, 834.0);
    a.view = spark_dialog::app::View::Home;
    a.came_from = vec![];
    for c in "power".chars() {
        a.typed(c);
    }
    let s = frame(&mut a, 600.0, 834.0);
    let all = words(&s);
    let page = spark_theme::lang::tr("power");
    assert_ne!(page, "power", "the catalog is read");
    assert!(all.iter().any(|w| w.0 == page), "the page's word {page}: {all:?}");
    assert!(!all.iter().any(|w| w.0 == "power"), "no English page word: {all:?}");
    // a kind with more than it shows ends with its count, said in the language
    a.input.clear();
    a.cursor = 0;
    for c in "on".chars() {
        a.typed(c);
    }
    let n = a
        .items()
        .iter()
        .find_map(|it| if let spark_dialog::app::Item::More(_, n) = it { Some(*n) } else { None });
    let n = n.unwrap_or_else(|| panic!("a kind cut: {:?}", a.items()));
    let said = spark_theme::lang::trf("%s more", &n.to_string());
    assert_ne!(said, format!("{n} more"));
    let s = frame(&mut a, 600.0, 834.0);
    assert!(words(&s).iter().any(|w| w.0 == said), "{said}: {:?}", words(&s));
    a.pixels = false;
    a.size = (60, 40);
    let mut b = spark_dialog::grid::Buffer::empty(spark_dialog::grid::Rect::new(0, 0, 60, 40));
    spark_dialog::ui::draw(&a, &palette("tokyonight-night"), "", &mut b);
    let rows: Vec<String> = (0..40).map(|y| (0..60).map(|x| b[(x, y)].symbol().to_string()).collect()).collect();
    assert!(rows.iter().any(|r| r.contains(&said)), "terminal: {said}: {rows:#?}");
    assert!(!rows.iter().any(|r| r.contains(&format!("{n} more"))), "{rows:#?}");
}

/// The facts said beside a picture, a page or a sound, and a color's contrast: each through the catalog, none built in
/// English in the source (contrast, pages, palette, page of, turned, the time of a sound)
pub fn preview_facts_are_said_in_the_language(want: &[(&str, String)]) {
    use spark_theme::lang::{fill, tr, trf};
    let src = |f: &str| std::fs::read_to_string(format!("{}/src/{}", env!("CARGO_MANIFEST_DIR"), f)).unwrap();
    let (scene, ui) = (src("scene.rs"), src("ui.rs"));
    for built in [
        "format!(\"contrast ",
        "format!(\"{} pages\"",
        "format!(\"Palette ",
        "format!(\"page {} of {}\"",
        "format!(\"turned ",
        "format!(\"{} of {}\"",
    ] {
        assert!(!scene.contains(built) && !ui.contains(built), "built in English: {built}");
    }
    let said = [
        ("contrast", trf("contrast %s", "4.5:1")),
        ("hard", trf("contrast %s, hard to read", "2.1:1")),
        ("pages", trf("%s pages", "14")),
        ("palette", trf("palette  %s", "Nord")),
        ("page of", fill(&tr("page %s of %s"), &["3", "14"])),
        ("turned", trf("turned %s", "90\u{b0}")),
        ("of", fill(&tr("%s of %s"), &["0:10", "3:00"])),
    ];
    for (k, v) in want {
        assert_eq!(&said.iter().find(|s| s.0 == *k).unwrap().1, v, "{k}");
    }
}

/// A folder with a picture lit, its sheet's actions as the files provider sends them (their words English, as every
/// provider says them; the dialog says them in the language).
pub fn files_sheet_app(w: f64, h: f64) -> App {
    let here = "/data/me/research";
    let uri = format!("spark-shell://files/rows/{}", spark_dialog::search::b64(here));
    let steps = serde_json::json!([
        {"name": "files_app", "said": "open in app"},
        {"name": "files_attach", "said": "attach"},
        {"name": "files_reveal", "said": "reveal in the system file manager"},
        {"name": "files_rename", "ask": ["name"], "said": "rename"},
        {"name": "files_move", "pick": "to", "said": "move to a folder"},
        {"name": "files_copy", "pick": "to", "said": "copy to a folder"},
        {"name": "files_trash", "said": "trash"}
    ]);
    let rows = serde_json::json!({"title": "~/research", "here": here, "kinds": {"file": {"tool": {"name": "files_open", "said": "open"}, "more": steps}}, "rows": [
        {"id": "files:file:diagram.png", "object": true, "sign": "blank", "text": "diagram.png", "columns": ["1 KB", "today"], "wide": ["picture", "1 KB", "today 20:44", ""], "kind": "file", "args": {"path": format!("{here}/diagram.png")}, "page": "spark-shell://files/preview/diagram.png"},
        {"id": "files:here", "sign": "opens", "text": "this folder", "columns": [], "more": [{"name": "files_new_folder", "arguments": {"path": here}, "ask": ["name"], "said": "new folder"}]}
    ], "short": []});
    let mut a = App::new(spark_dialog::app::Config::default(), &[]);
    a.pixels = true;
    let mut p = spark_dialog::app::Provider::new("files");
    p.ready = true;
    a.providers = vec![p];
    a.view = spark_dialog::app::View::Folder(0, uri.clone());
    a.came_from = vec![spark_dialog::app::View::Home];
    a.folder = Some((0, uri, spark_dialog::model::rows(&rows.to_string()).unwrap()));
    (a.in_list, a.sel, a.list_keys) = (true, 0, true);
    a.pane_fits = spark_dialog::scene::splits(&M, w);
    a.wide = spark_dialog::scene::wide(&M, w);
    a.wide3 = spark_dialog::scene::wide3(&M, w);
    a.tall2 = spark_dialog::scene::two_columns(&M, w);
    a.files_follow();
    a.size = spark_dialog::scene::size(&a, &M, w, h);
    a
}

/// Files' sheet in the language (group six, L9): its actions, the file's kind and day said there, none cut; in the
/// window F9 shows it, full screen and the turned screen show it beside the list by themselves.
pub fn files_sheet_is_said_in_the_language(want: &[&str]) {
    for (w, h) in PAGE_SIZES {
        let mut a = files_sheet_app(w, h);
        if w < 1200.0 {
            a.hint_key(spark_dialog::app::HintKey::Actions);
        }
        a.size = spark_dialog::scene::size(&a, &M, w, h);
        let s = spark_dialog::scene::build(&a, &nord(), &M, w, h, &[]);
        let said: Vec<String> = words(&s).into_iter().map(|w| w.0).collect();
        let joined = said.join(" ");
        // the window's panel scrolls: its first rows are on screen, the rest past "more"
        for word in want.iter().take(if w < 1200.0 { 2 } else { want.len() }) {
            assert!(joined.contains(word), "{w}x{h}: {word:?} not said in {said:?}");
        }
        assert!(!said.iter().any(|w| w.contains('\u{2026}')), "{w}x{h}: a word is cut: {said:?}");
    }
}

/// The apps page over a catalog of eight, the first app lit, as a person opens it from home.
pub fn apps_page_app(w: f64, h: f64) -> App {
    let mut a = App::new(spark_dialog::app::Config::default(), &[]);
    a.pixels = true;
    a.view = spark_dialog::app::View::Apps;
    a.came_from = vec![spark_dialog::app::View::Home];
    a.apps.prefs = spark_dialog::apps::preferences::Preferences::default();
    a.apps.preference_error = None;
    a.apps.spacing = spark_dialog::preferences::Spacing::Groups;
    a.apps.path = std::env::temp_dir().join(format!("apps-words-{}-{w}", std::process::id())).join("apps.json");
    a.apps.pending = Some((1, "catalog".into()));
    let app = |id: &str, name: &str, what: &str, cat: &[&str]| serde_json::json!({"id": format!("{id}.desktop"), "name": name, "generic_name": what, "description": what, "categories": cat});
    a.apps
        .receive(
            1,
            serde_json::json!({"apps": [
                app("firefox", "Firefox", "Web Browser", &["Network", "WebBrowser"]),
                app("foot", "foot", "Terminal", &["Utility", "System", "TerminalEmulator"]),
                app("mpv", "mpv", "Media Player", &["Utility", "AudioVideo"]),
                app("htop", "htop", "Process Viewer", &["System", "Monitor"]),
                app("gimp", "GIMP", "Image Editor", &["Graphics"]),
            ]}),
        )
        .unwrap();
    let first = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Apps(l) if matches!(l.action, Some(spark_dialog::apps::Action::Launch(_)))))
        .expect("an app's row");
    a.in_list = true;
    a.light(first);
    a.pane_fits = spark_dialog::scene::splits(&M, w);
    a.wide = spark_dialog::scene::wide(&M, w);
    a.tall2 = spark_dialog::scene::two_columns(&M, w);
    a.size = spark_dialog::scene::size(&a, &M, w, h);
    a
}

/// F2 offers the translated built-in or the saved custom name. Accepting it keeps the saved identity.
pub fn rename_app_category(label: &str) {
    use spark_dialog::app::HintKey;
    use spark_dialog::apps::{preferences::Preferences, Action, Page};
    let mut a = apps_page_app(700., 840.);
    let path = a.apps.path.clone();
    let key = "Utilities";
    let id = "foot.desktop";
    a.apps.prefs.apps.entry(id.into()).or_default().category = Some(key.into());
    a.apps.prefs.save(&path).unwrap();
    // Keep noncanonical whitespace so even a rewrite with identical values is visible.
    let saved = format!(" {}", std::fs::read_to_string(&path).unwrap());
    std::fs::write(&path, &saved).unwrap();
    a.apps.prefs = Preferences::load(&path).unwrap();
    a.apps_activate(Action::Categories);
    a.apps_activate(Action::Category(key.into()));
    for cancel in [true, false] {
        a.hint_key(HintKey::Rename);
        assert!(a.name_is_lit());
        assert_eq!(a.input, label);
        assert!(a.apps.lines(60, "", None).iter().any(|row| row.value == label));
        if cancel {
            a.typed('X');
            a.escape();
        } else {
            a.enter();
        }
        assert_eq!(a.apps.page, Page::Category(key.into()));
        assert_eq!(a.apps.prefs.mappings["Utility"], key);
        assert_eq!(a.apps.prefs.apps[id].category.as_deref(), Some(key));
        assert!(a.apps.undo.is_none());
        assert_eq!(std::fs::read_to_string(&path).unwrap(), saved);
    }
    a.hint_key(HintKey::Rename);
    a.set_draft("web");
    a.enter();
    assert!(a.apps.form(), "a duplicate keeps the form open");
    assert_eq!(std::fs::read_to_string(&path).unwrap(), saved);
    a.set_draft("My Tools");
    a.enter();
    let prefs = Preferences::load(&path).unwrap();
    assert_eq!(prefs.mappings["Utility"], "My Tools");
    assert_eq!(prefs.apps[id].category.as_deref(), Some("My Tools"));
    assert_eq!(a.subtitle(), "my tools");
    let rows = |page| a.apps.lines_of(&page, 80, "", 0);
    assert!(rows(Page::List).iter().any(|r| r.group.as_deref() == Some("My Tools") && r.label == "my tools"));
    assert!(rows(Page::Details(id.into())).iter().any(|r| r.value == "my tools"));
    for (page, action) in [
        (Page::Categories, Action::Category("My Tools".into())),
        (Page::CategoryPicker(id.into()), Action::SetCategory(id.into(), Some("My Tools".into()))),
        (Page::Mapping("Utility".into()), Action::Map("Utility".into(), Some("My Tools".into()))),
    ] {
        assert!(rows(page).iter().any(|r| r.action.as_ref() == Some(&action) && r.label == "my tools"));
    }
    let saved = format!(" {}", std::fs::read_to_string(&path).unwrap());
    std::fs::write(&path, &saved).unwrap();
    for cancel in [true, false] {
        a.hint_key(HintKey::Rename);
        assert_eq!(a.input, "My Tools");
        assert!(a.apps.lines(60, "", None).iter().any(|r| r.value == "my tools"));
        if cancel {
            a.typed('X');
            a.escape();
        } else {
            a.enter();
        }
        assert_eq!(a.apps.page, Page::Category("My Tools".into()));
        assert_eq!(std::fs::read_to_string(&path).unwrap(), saved);
    }
    // Deliberately typing the lowercase label is still a real edit.
    a.hint_key(HintKey::Rename);
    a.set_draft("my tools");
    a.enter();
    let prefs = Preferences::load(&path).unwrap();
    assert_eq!(prefs.mappings["Utility"], "my tools");
    assert_eq!(prefs.apps[id].category.as_deref(), Some("my tools"));
    let _ = std::fs::remove_dir_all(path.parent().unwrap());
}

/// A saved menu uses desktop category ids, even when its labels are translated.
pub fn saved_app_categories(names: [&str; 10]) {
    use spark_dialog::app::Item;
    use spark_dialog::apps::{preferences::Preferences, Action, Page};
    let mut a = apps_page_app(640., 840.);
    let path = a.apps.path.clone();
    a.apps.prefs.save(&path).unwrap();
    let saved = std::fs::read(&path).unwrap();
    a.apps.prefs = Preferences::load(&path).unwrap();
    let id = "foot.desktop".to_string();
    let rows = |page| a.apps.lines_of(&page, 80, "", 0);
    let list = rows(Page::List);
    assert_eq!(
        list.iter().filter(|l| l.heading).map(|l| l.label.as_str()).collect::<Vec<_>>(),
        [names[0], names[1], names[3], names[5]]
    );
    let details = rows(Page::Details(id.clone()));
    assert!(details
        .iter()
        .any(|l| l.action == Some(Action::ChooseCategory(id.clone())) && l.value == names[1]));
    for page in [Page::CategoryPicker(id.clone()), Page::Categories, Page::Mapping("Utility".into())] {
        let choices = rows(page);
        let labels: Vec<_> = choices
            .iter()
            .filter(|l| matches!(l.action, Some(Action::Category(_) | Action::SetCategory(_, Some(_)) | Action::Map(_, Some(_)))))
            .map(|l| l.label.as_str())
            .collect();
        assert_eq!(labels, names);
    }
    for word in ["Utilities", names[1]] {
        assert!(a.apps.visible(word).iter().any(|app| app.id == id));
        a.view = spark_dialog::app::View::Home;
        a.set_draft(word);
        assert!(a
            .items()
            .iter()
            .any(|it| matches!(it, Item::Apps(l) if l.action == Some(Action::Launch(id.clone())))));
        a.view = spark_dialog::app::View::Apps;
        a.set_draft("");
    }
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Apps(l) if l.heading && l.label == names[1]))
        .unwrap();
    a.in_list = true;
    a.light(at);
    a.enter();
    assert_eq!(a.apps.filter.as_deref(), Some("Utilities"));
    assert_eq!(a.subtitle(), names[1]);
    assert_eq!(std::fs::read(&path).unwrap(), saved);
    a.escape();
    a.in_list = true;
    a.light(at);
    a.hint_key(spark_dialog::app::HintKey::Place(spark_dialog::display::screens::Side::Above));
    assert_eq!(Preferences::load(&path).unwrap().categories[0], "Utilities");
    let _ = std::fs::remove_dir_all(path.parent().unwrap());
}

/// The apps page in the language (group six): its headings, its count, the lit app's actions; no word cut.
pub fn apps_page_is_said_in_the_language(want: &[&str]) {
    for (w, h) in PAGE_SIZES {
        let mut a = apps_page_app(w, h);
        a.size = spark_dialog::scene::size(&a, &M, w, h);
        let s = spark_dialog::scene::build(&a, &nord(), &M, w, h, &[]);
        let said: Vec<String> = words(&s).into_iter().map(|w| w.0).collect();
        let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
        for word in want.iter().filter(|_| w >= 1200.0) {
            assert!(said.iter().any(|s| s == word), "{w}x{h}: {word:?} not said in {said:?}");
        }
        assert!(!said.iter().any(|w| w.contains('\u{2026}')), "{w}x{h}: a word is cut: {said:?}");
    }
}

/// Help, as Enter on home's help opens it (group six): its parts whole, a long one wrapped under itself; at full screen
/// the count once, under the title, and the lit part's tasks in the pane whole, never cut for a key.
pub fn help_is_whole_in_the_language(want: &[&str]) {
    for (w, h) in PAGE_SIZES {
        let mut a = App::new(spark_dialog::app::Config::default(), &[]);
        a.view = spark_dialog::app::View::Help;
        a.came_from = vec![spark_dialog::app::View::Home];
        a.pixels = true;
        a.pane_fits = spark_dialog::scene::splits(&M, w);
        a.wide = spark_dialog::scene::wide(&M, w);
        a.tall2 = spark_dialog::scene::two_columns(&M, w);
        a.rest_light();
        a.size = spark_dialog::scene::size(&a, &M, w, h);
        let s = spark_dialog::scene::build(&a, &nord(), &M, w, h, &[]);
        let said: Vec<String> = words(&s).into_iter().map(|w| w.0).collect();
        assert!(!said.iter().any(|w| w.contains('\u{2026}')), "{w}x{h}: a word is cut: {said:?}");
        for word in want {
            assert!(said.iter().any(|s| s == word), "{w}x{h}: {word:?} not said in {said:?}");
        }
        if w == 1920.0 {
            // the path line holds no count: the title's line says it
            let tail = spark_theme::lang::trf("%s shortcuts", "0")[2..].to_string();
            let on_path: Vec<_> = words(&s).into_iter().filter(|w| w.0.ends_with(&tail) && w.2 < 100.0).collect();
            assert!(on_path.is_empty(), "the count is said under the title, not on the path line: {on_path:?}");
        }
    }
}

/// An empty folder reached from Home, at the least width both renderers accept.
pub fn empty_notes_keys(back: &str, new: &str, actions: &str) {
    use spark_dialog::app::{View, MIN_WIDTH};
    let (mut a, _, _) = app_with(&["files", "notes"]);
    let here = "/h/notes";
    let uri = "spark-shell://files/rows/L2gvbm90ZXM";
    let rows = json!({"title":"notes", "here":here, "rows":[{"id":"files:here", "text":"this folder", "sign":"opens", "columns":[],
        "more":[{"name":"files_new_folder","arguments":{"path":here},"ask":["name"]}]}]});
    a.providers[0].ready = true;
    a.providers[1].ready = true;
    a.view = View::Folder(0, uri.into());
    a.came_from = vec![View::Home];
    a.folder = Some((0, uri.into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    a.notes_floor = Some(here.into());
    a.size = (MIN_WIDTH, 30);
    let mut b = Buffer::empty(spark_dialog::grid::Rect::new(0, 0, MIN_WIDTH, 30));
    spark_dialog::ui::draw(&a, &nord(), "12:00", &mut b);
    let line: String = (0..MIN_WIDTH).map(|x| b[(x, spark_dialog::ui::keys_y(30))].symbol()).collect();
    let expected = [back, "Esc", new, "F7", actions, "F9"];
    a.pixels = true;
    let s = frame(&mut a, f64::from(MIN_WIDTH) * M.cw, 720.);
    let labels: Vec<_> = words(&s).into_iter().filter(|t| t.2 > 680.).map(|t| t.0).collect();
    assert_eq!(
        (line.split_whitespace().collect::<Vec<_>>().join(" "), labels),
        (expected.join(" "), expected.map(str::to_owned).to_vec())
    );
}
