// Every page of system in home's rows (v0.182): drawn in a window, full screen and on a turned screen, none may fall
// back to the old table, set its list in a fixed column, drop a value or light less than the whole row. The pages are
// as `spark-shell provide system` writes them.
mod common;
use common::{fills, frame, words, ACCENT, LIT, M};
use serde_json::{json, Value};
use spark_dialog::app::{App, Config, Provider, View};
use spark_dialog::draw::Size;
use spark_dialog::model;
use spark_dialog::scene::{self, Scene};

const SEP: &str = "\u{b7}";
const LONG: &str = "gnome-keyring-daemon-for-the-whole-session-and-more";

/// A window, a landscape screen full screen, a turned screen full screen.
const SIZES: [(&str, f64, f64); 3] = [("window", 600.0, 834.0), ("landscape", 1920.0, 1080.0), ("portrait", 1200.0, 1920.0)];

fn row(id: &str, text: &str) -> Value {
    json!({"id": id, "sign": "blank", "text": text, "tool": null, "more": [], "columns": [], "children": null, "group": null})
}

fn gap(n: &str) -> Value {
    let mut g = row(&format!("system:gap:{n}"), "");
    g["muted"] = json!(true);
    g
}

fn fact(group: Option<&str>, label: &str, value: &str) -> Value {
    let mut r = row(&format!("system:fact:{label}"), label);
    r["columns"] = json!([value]);
    r["group"] = json!(group);
    r
}

fn act(id: &str, text: &str, tool: &str, said: &str) -> Value {
    let mut r = row(id, text);
    r["tool"] = json!({"name": tool, "arguments": {}});
    r["line"] = json!(format!("{text} {SEP} {said}"));
    r
}

fn sized(group: &str, id: &str, text: &str, size: &str) -> Value {
    let mut r = row(id, text);
    r["group"] = json!(group);
    r["columns"] = json!([size]);
    r["page"] = json!(format!("spark-shell://system/page/{text}"));
    r
}

fn program(name: &str, cpu: &str, mem: &str, n: u32) -> Value {
    let procs = if n == 1 { "1 process".to_string() } else { format!("{n} processes") };
    json!({"id": format!("system:program:{name}"), "object": true, "sign": "blank", "text": name, "more": [], "children": null, "group": null,
        "columns": [cpu, mem], "wide": [format!("{cpu} cpu"), mem, procs], "tool": null,
        "line": format!("{name} {SEP} {cpu} cpu {SEP} {mem} {SEP} {procs}"), "page": format!("spark-shell://system/page/{name}")})
}

/// Each page: its name, its rows, and the words it must show whole.
fn pages() -> Vec<(&'static str, Value, Vec<&'static str>)> {
    let mut fix = act("system:fix", "fix", "system_fix", "in a terminal: spark-shell on");
    fix["columns"] = json!(["spark-shell on"]);
    let mut again = act("system:check-again", "check again", "system_check", "runs every test again");
    again["columns"] = json!(["checked at 09:12"]);
    let mut na = row("system:na", "7 not applicable");
    na["muted"] = json!(true);
    let check = vec![
        fact(Some("problems"), "programs", "missing: fzf zoxide"),
        fact(Some("problems"), "desktop", "seatd does not start at boot (Void has no logind)"),
        fact(Some("problems"), "power", "no restart or shut down: no logind or sudo rule"),
        gap("1"),
        fix,
        gap("2"),
        row("system:passed", "17 passed"),
        na,
        gap("3"),
        again,
    ];
    let mut measure = act("system:measure", "measure again", "system_measure", "what uses the disk now");
    measure["columns"] = json!(["measured at 09:12"]);
    let space = vec![
        fact(None, "system disk", "476.9 GB, 120.3 GB free"),
        sized("cleanup", "system:trash", "trash", "2.1 GB"),
        sized("cleanup", "system:clean-packages", "package cache", "3.2 GB"),
        sized("home", "system:folder:downloads", "downloads", "18.2 GB"),
        sized("home", "system:folder:.local", ".local", "4.2 GB"),
        sized("home", "system:space:more", "9 more folders", "0.4 GB"),
        gap("1"),
        measure,
    ];
    let running = vec![
        program("firefox", "9%", "1.6 GB", 14),
        program("llama-server", "4%", "934.5 MB", 1),
        program(LONG, "0%", "1.1 MB", 1),
        program("udevd", "0%", "4.0 MB", 2),
    ];
    let updates = vec![
        fact(None, "spark-shell", "v0.182, released 5 Dec 2026"),
        fact(None, "spark-dialog", "v0.182.0"),
        fact(None, "system", "Void Linux, xbps"),
        gap("1"),
        act("system:update", "update spark-shell", "system_update", "in a terminal: spark-shell update"),
        act(
            "system:update-system",
            "update system",
            "system_update_system",
            "in a terminal: sudo xbps-install -Su",
        ),
    ];
    let details = vec![
        fact(Some("hardware"), "model", "ThinkPad T14 Gen 3"),
        fact(Some("hardware"), "memory", "16 GB, 5.2 GB used"),
        fact(Some("operating system"), "kernel", "6.12.8_1"),
        fact(Some("desktop"), "screens", "eDP-1 1920x1200, HDMI-A-1 2560x1440, DP-2 3840x2160"),
        gap("1"),
        act(
            "system:copy-details",
            "copy details",
            "system_copy_details",
            "to the clipboard, for bug reports",
        ),
    ];
    vec![
        (
            "check",
            json!(check),
            vec![
                "problems",
                "missing: fzf zoxide",
                "seatd does not start at boot (Void has no logind)",
                "no restart or shut down: no logind or sudo rule",
                "fix",
                "spark-shell on",
                "17 passed",
                "check again",
                "checked at 09:12",
            ],
        ),
        (
            "space",
            json!(space),
            vec![
                "system disk",
                "476.9 GB, 120.3 GB free",
                "cleanup",
                "2.1 GB",
                "3.2 GB",
                "18.2 GB",
                "4.2 GB",
                "0.4 GB",
                "measured at 09:12",
            ],
        ),
        (
            "running",
            json!(running),
            vec!["1.6 GB", "14 processes", "934.5 MB", "1 process", "1.1 MB", "4.0 MB", "2 processes"],
        ),
        (
            "updates",
            json!(updates),
            vec![
                "v0.182, released 5 Dec 2026",
                "v0.182.0",
                "Void Linux, xbps",
                "update spark-shell",
                "update system",
            ],
        ),
        (
            "details",
            json!(details),
            vec![
                "hardware",
                "ThinkPad T14 Gen 3",
                "16 GB, 5.2 GB used",
                "6.12.8_1",
                "eDP-1 1920x1200, HDMI-A-1 2560x1440, DP-2 3840x2160",
            ],
        ),
    ]
}

fn app_at(name: &str, rows: &Value) -> App {
    let cfg = Config {
        model: true,
        talk: true,
        close: true,
        ..Config::default()
    };
    let mut app = App::new(cfg, &[]);
    let mut p = Provider::new("system");
    p.rows = model::rows(&json!({"title": "system", "state": "", "rows": [], "short": []}).to_string()).unwrap();
    p.ready = true;
    app.providers = vec![p];
    let uri = format!("spark-shell://system/rows/{name}");
    let page = json!({"title": name, "state": "", "rows": rows, "short": []});
    app.came_from = vec![View::Home, View::Section(0)];
    app.view = View::Folder(0, uri.clone());
    app.folder = Some((0, uri, model::rows(&page.to_string()).unwrap()));
    app.in_list = true;
    app.sel = 0;
    app
}

/// The words drawn inside the list's box, in drawing order, as one line: a wrapped value reads whole again.
fn list_text(s: &Scene) -> String {
    let b = &s.lists[0];
    let inside: Vec<String> = words(s)
        .into_iter()
        .filter(|w| w.1 >= b.x && w.1 < b.x + b.w && w.2 >= b.y - 1.0 && w.2 < b.y + b.h)
        .map(|w| w.0)
        .collect();
    inside.join(" ").split_whitespace().collect::<Vec<_>>().join(" ")
}

/// The path's left edge: its first name, the leftmost word on the path line.
fn path_x(s: &Scene) -> f64 {
    words(s)
        .into_iter()
        .filter(|w| w.2 > 60.0 && w.2 < 96.0)
        .map(|w| w.1)
        .reduce(f64::min)
        .expect("a path line")
}

#[test]
fn every_system_page_is_homes_rows_in_every_size() {
    for (name, rows, shown) in pages() {
        for (size, w, h) in SIZES {
            let mut app = app_at(name, &rows);
            let s = frame(&mut app, w, h);
            let at = format!("{name} in a {size} of {w}x{h}");
            assert!(s.grid.is_none(), "{at}: drawn as the old table");
            assert!(!s.lists.is_empty(), "{at}: no list drawn");
            let b = &s.lists[0];
            // no fixed column: the list starts where the path starts, or full screen's column does, its words a row's
            // pad in from it
            let px = path_x(&s).max(b.x + M.px(24.0));
            assert!(b.x <= px, "{at}: the list starts at {}, right of the path at {px}", b.x);
            let first = words(&s)
                .into_iter()
                .filter(|w| w.2 >= b.y - 1.0 && w.1 >= b.x && w.1 < b.x + b.w)
                .map(|w| w.1)
                .fold(f64::MAX, f64::min);
            // three columns are files' full screen (rule B 10): the page's names under its large name, 96 in from its pane
            let framed = scene::columns(&M, w) == 3 && first == b.x + M.px(96.0);
            assert!(
                framed || first - px <= M.px(32.0),
                "{at}: the list's words stand {} right of the path",
                first - px
            );
            // the list is the window's width, or the page's column full screen (line 126)
            if scene::columns(&M, w) > 1 {
                assert!(b.w >= w * 0.25 && b.w <= w * 0.55, "{at}: the list pane is {} wide", b.w);
            } else {
                assert!(b.w >= w * 0.9, "{at}: the list is {} wide of {w}", b.w);
            }
            // nothing dropped: every value whole, inside the list
            let text = list_text(&s);
            for want in &shown {
                assert!(text.contains(want), "{at}: {want:?} is not drawn whole in the list: {text:?}");
            }
            // a long name ends in an ellipsis, never a hard cut
            if name == "running" {
                let cut = words(&s)
                    .into_iter()
                    .find(|w| w.0 == LONG || (w.0.ends_with('\u{2026}') && LONG.starts_with(w.0.trim_end_matches('\u{2026}'))));
                assert!(cut.is_some(), "{at}: the long name is cut with no ellipsis: {text:?}");
            }
            // the lit row's bar spans the list from edge to edge
            let bar = fills(&s, LIT)
                .into_iter()
                .filter(|f| f.3 >= M.px(24.0))
                .max_by(|a, b| a.2.total_cmp(&b.2))
                .unwrap_or_else(|| panic!("{at}: no row lit"));
            assert!(
                bar.0 <= b.x + 1.0 && bar.0 + bar.2 >= b.x + b.w - 1.0,
                "{at}: the lit bar {bar:?} is short of the list {}..{}",
                b.x,
                b.x + b.w
            );
            // a heading in the accent, small; a fact's name and value both main size, the value muted (one look for a
            // fact, the UI/UX manager, 2026-12-25)
            for heading in ["problems", "cleanup", "hardware"] {
                if let Some(hd) = words(&s).into_iter().find(|w| w.0 == heading && w.1 < b.x + b.w) {
                    assert_eq!((hd.3, hd.4), (Size::Small, ACCENT), "{at}: the heading {heading:?}");
                }
            }
            if name == "updates" {
                let label = words(&s).into_iter().find(|w| w.0 == "spark-dialog").unwrap();
                let value = words(&s).into_iter().find(|w| w.0 == "v0.182.0").unwrap();
                assert_eq!((label.3, value.3), (Size::Main, Size::Main), "{at}: a fact's label and value");
                assert!((label.2 - value.2).abs() < M.px(8.0), "{at}: a fact's label and value share a line");
            }
        }
    }
}

/// Every section the shell provides, as src/rows.sh's PROVIDE_SECTIONS names them, files apart: files' folders are
/// the files view, and its finds home's.
const SECTIONS: &str = "wired wifi vpn firewall bluetooth printers scanners out mic media bat clock theme window display keyboard mouse touchpad \
    notifications storage power passwords accounts notes reminders bar layout apps system about undo";

#[test]
fn a_folder_of_every_section_is_drawn_in_rows_never_the_old_table() {
    let rows = json!([
        fact(None, "state", "on, 2 devices"),
        fact(None, "address", "192.0.2.20"),
        gap("1"),
        act("x:first", "first step", "x_first", "does the first thing"),
        act("x:second", "second step", "x_second", "does the second thing"),
    ]);
    for label in SECTIONS.split_whitespace() {
        for (size, w, h) in SIZES {
            let mut app = app_at("sub", &rows);
            app.providers[0].label = label.into();
            let uri = format!("spark-shell://{label}/rows/sub");
            app.view = View::Folder(0, uri.clone());
            app.folder.as_mut().unwrap().1 = uri;
            let at = format!("{label}'s folder in a {size} of {w}x{h}");
            assert_ne!(scene::kind(&app), scene::Kind::Grid, "{at}: the old table");
            let s = frame(&mut app, w, h);
            assert!(s.grid.is_none() && !s.lists.is_empty(), "{at}: drawn as the old table");
            let b = &s.lists[0];
            let px = path_x(&s).max(b.x + M.px(24.0));
            let first = words(&s)
                .into_iter()
                .filter(|w| w.2 >= b.y - 1.0 && w.1 >= b.x && w.1 < b.x + b.w)
                .map(|w| w.1)
                .fold(f64::MAX, f64::min);
            let framed = scene::columns(&M, w) == 3 && first == b.x + M.px(96.0);
            assert!(
                b.x <= px && (framed || first - px <= M.px(32.0)),
                "{at}: the list's words stand {} right of the path",
                first - px
            );
            let text = list_text(&s);
            for want in ["on, 2 devices", "192.0.2.20", "first step", "second step"] {
                assert!(text.contains(want), "{at}: {want:?} is not drawn whole: {text:?}");
            }
        }
    }
}

/// #177: at the largest text sizes no window held the dialog; the size steps down to the largest one that does.
#[test]
fn a_text_size_too_large_for_the_window_steps_down_to_one_that_holds_it() {
    use spark_dialog::app::{face_at, face_size, fit_size, MIN_HEIGHT, MIN_WIDTH};
    assert_eq!(face_size("Monaspace Neon 32"), Some(("Monaspace Neon", 32.0, "")));
    assert_eq!(face_size("Monaspace Neon 14px"), Some(("Monaspace Neon", 14.0, "px")));
    assert_eq!(face_size("DejaVu Sans Mono"), None);
    assert_eq!(face_at("Monaspace Neon", 27.0, ""), "Monaspace Neon 27");
    assert_eq!(face_at("Monaspace Neon", 13.0, "px"), "Monaspace Neon 13px");
    // a 1920 by 1080 window, a cell of 0.8 by 1.75 the size in pixels
    let holds = |s: f64| (1920.0 / (s * 0.8)) as u16 >= MIN_WIDTH && (1080.0 / (s * 1.75)) as u16 >= MIN_HEIGHT;
    let at40 = fit_size(40.0, 0.0, holds);
    assert!(holds(at40) && !holds(at40 + 1.0), "40 steps down to the largest size that holds: {at40}");
    assert_eq!(fit_size(32.0, 0.0, holds), at40, "32 too");
    assert_eq!(fit_size(12.0, 0.0, holds), 12.0, "a size that holds stays");
    assert_eq!(fit_size(40.0, 0.0, |_| false), 6.0, "never under 6");
    // from the size in use: a window that grows goes back up toward the chosen size, one that shrinks steps down, and a
    // size in use that still holds is kept when the next one up does not
    assert_eq!(fit_size(40.0, 12.0, holds), at40, "up from a small size in use to the largest that holds");
    assert_eq!(fit_size(40.0, 39.0, holds), at40, "down from a size in use that holds no more");
    assert_eq!(fit_size(40.0, at40, holds), at40, "kept");
    assert_eq!(fit_size(12.0, 9.0, holds), 12.0, "back to the chosen size, never past it");
    let tried = std::cell::Cell::new(0);
    fit_size(40.0, at40, |s| {
        tried.set(tried.get() + 1);
        holds(s)
    });
    assert!(tried.get() <= 2, "a window as it was measures a size or two: {}", tried.get());
}

/// The owner's report of v0.235.1: about opened lit on copy details, the list scrolled to it, its facts hidden above.
/// A page whose first row that can be lit does not show with the page at its top opens at its top, no row lit: Down
/// lights that row and brings it into view. A page whose first action shows (updates) keeps its row lit at rest.
#[test]
fn a_page_of_facts_longer_than_the_window_opens_at_its_top() {
    let mut rows = vec![];
    for (group, facts) in [
        ("hardware", &["model", "processor", "memory", "disk", "graphics", "battery"][..]),
        ("operating system", &["system", "kernel", "init", "packages", "uptime"][..]),
        ("desktop", &["sway", "screens", "spark-shell", "spark-dialog", "spark"][..]),
    ] {
        for f in facts {
            rows.push(fact(Some(group), f, "a value"));
        }
    }
    rows.push(gap("1"));
    rows.push(act(
        "system:copy-details",
        "copy details",
        "system_copy_details",
        "to the clipboard, for bug reports",
    ));
    let mut license = row("system:license", "license and credits");
    license["children"] = json!("spark-shell://about/rows");
    rows.push(license);
    let (w, h) = (600.0, 834.0);
    let mut app = app_at("details", &json!(rows));
    app.in_list = false;
    app.pixels = true;
    app.size = scene::size(&app, &M, w, h);
    app.rest_light();
    assert!(!app.in_list, "about opens with no row lit while copy details is below the window");
    let s = frame(&mut app, w, h);
    let b = &s.lists[0];
    assert_eq!(b.at.off, 0.0, "about opens at its top");
    let text = list_text(&s);
    assert!(text.starts_with("hardware model"), "the first group shows: {text:?}");
    assert!(!text.contains("copy details"), "the window is too short for copy details: {text:?}");
    app.down();
    assert_eq!(app.selected_line().as_deref(), Some("copy details \u{b7} to the clipboard, for bug reports"));
    let s = frame(&mut app, w, h);
    assert!(list_text(&s).contains("copy details"), "Down lights copy details and brings it into view");
    // a short page of facts keeps its first action lit at rest, so Enter acts the moment it opens (v0.190)
    let (_, updates, _) = pages().into_iter().find(|p| p.0 == "updates").unwrap();
    let mut app = app_at("updates", &updates);
    app.in_list = false;
    app.pixels = true;
    app.size = scene::size(&app, &M, w, h);
    app.rest_light();
    assert!(app.in_list, "updates keeps update spark-shell lit at rest");
    assert_eq!(
        app.selected_line().as_deref(),
        Some("update spark-shell \u{b7} in a terminal: spark-shell update")
    );
}
