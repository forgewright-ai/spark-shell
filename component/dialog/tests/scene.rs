// The layout in pixels (scene.rs): home, apps and an app's details beside its list, placed as the sheets of
// 2026-11-20 have them (R1, A1, N1, P1); files in one pane and in two and a file's details beside its list (L1,
// K1, D1); and the places a click acts. The steps are read as they are; where cairo and pango are, they are
// painted too (NATIVE_PNG=DIR keeps the pictures).
mod common;
use serde_json::json;
use spark_dialog::app::{App, Config, HintKey, Item, Provider, View};
use spark_dialog::apps::{preferences::Preferences, Page};
use spark_dialog::draw::{Size, Step};
use spark_dialog::files::{Pane, Peek, Side};
use spark_dialog::palette::Palette;
use spark_dialog::scene::{self, build, kind, size, Kind, Metrics, Scene, Target};

static NEXT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
const M: Metrics = Metrics::SHEET;
const LIT: [u8; 3] = [0x4c, 0x52, 0x5e];
const ACCENT: [u8; 3] = [0x88, 0xc0, 0xd0];

/// Nord as the dialog wears it: the sheets' colors.
fn nord() -> Palette {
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

fn home() -> App {
    // as a window of the dialog's own has it: the band is the window's
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    a.pixels = true;
    a.pane_fits = true;
    a.window_focused = true;
    a.rest_light();
    a
}

/// Apps with the ten of the sheet, under five categories.
fn apps() -> App {
    let mut a = home();
    a.view = View::Apps;
    a.came_from.push(View::Home);
    (a.in_list, a.sel) = (false, 0);
    a.apps.prefs = Preferences::default();
    // This sheet tests hit targets with the user's System group above Web.
    a.apps.prefs.place("System", "Web").unwrap();
    a.apps.prefs.place("Utilities", "Games").unwrap();
    a.apps.preference_error = None;
    a.apps.icons = true;
    a.apps.spacing = spark_dialog::preferences::Spacing::Rows;
    a.apps.path = std::env::temp_dir()
        .join(format!(
            "scene-test-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed)
        ))
        .join("apps.json");
    a.apps.pending = Some((1, "catalog".into()));
    let app = |id: &str, name: &str, what: &str, cat: &str| json!({"id": format!("{id}.desktop"), "name": name, "generic_name": what, "description": what, "categories": [cat]});
    a.apps
        .receive(
            1,
            json!({"apps": [
                app("stat", "bwatch", "System Monitor", "System"),
                app("foot", "Foot", "Terminal", "System"),
                app("cups", "Manage Printing", "CUPS Web Interface", "System"),
                app("more", "more", "A pager for reading text files and logs", "System"),
                app("chromium", "Chromium", "Web Browser", "Network"),
                app("pyradio", "PyRadio", "Terminal Radio Player", "Network"),
                app("steam", "Steam", "Application for managing and playing games on Steam", "Network"),
                app("aerc", "aerc", "Mail Client", "Office"),
                app("mpv", "mpv Media Player", "Multimedia player", "AudioVideo"),
                app("mousepad", "Mousepad", "Text Editor", "Utility"),
            ]}),
        )
        .unwrap();
    a
}

/// The folder the files of these tests are in, and a folder's uri as the files provider writes it.
const HERE: &str = "/data/me/documents/research";

fn folder_uri(path: &str) -> String {
    format!("spark-shell://files/rows/{}", spark_dialog::search::b64(path))
}

/// A folder's rows as the files provider writes them: the folder above, a folder, three files, its summary.
fn research() -> serde_json::Value {
    let steps = json!([
        {"name": "files_app", "said": "open in app"},
        {"name": "files_rename", "ask": ["name"], "said": "rename"},
        {"name": "files_move", "pick": "to", "said": "move to a folder"},
        {"name": "files_copy", "pick": "to", "said": "copy to a folder"},
        {"name": "files_trash", "said": "trash"}
    ]);
    let mut more = vec![
        json!({"name": "files_preview", "said": "view"}),
        json!({"name": "files_attach", "said": "attach"}),
    ];
    more.extend(steps.as_array().unwrap().iter().cloned());
    let kinds = json!({"file": {"tool": {"name": "files_open", "said": "open"}, "more": more}, "dir": {"more": steps}});
    let file = |name: &str, kind: &str, size: &str| json!({"id": format!("files:file:{name}"), "object": true, "sign": "blank", "text": name, "columns": [size, "today"], "wide": [kind, size, "today 20:44", ""], "kind": "file", "args": {"path": format!("{HERE}/{name}")}, "page": format!("spark-shell://files/preview/{name}")});
    json!({"title": "~/documents/research", "here": HERE, "kinds": kinds, "rows": [
        {"id": "files:up", "sign": "opens", "text": "..", "columns": [], "children": folder_uri("/data/me/documents")},
        {"id": "files:dir:figures", "object": true, "sign": "opens", "text": "figures", "columns": ["2 items"], "wide": ["folder", "2 items", "", ""], "children": folder_uri("/data/me/documents/research/figures"), "kind": "dir", "args": {"path": format!("{HERE}/figures")}},
        file("a-very-long-file-name-for-the-quarterly-research-summary-2026.txt", "text", "8 B"),
        file("diagram.png", "picture", "1 KB"),
        file("field-notes.pdf", "PDF", "11 KB"),
        {"id": "files:here", "sign": "opens", "text": "this folder \u{b7} 1 folder \u{b7} 3 files \u{b7} 12 KB", "columns": [], "more": [{"name": "files_new_folder", "arguments": {"path": HERE}, "ask": ["name"], "said": "new folder"}]}
    ], "short": []})
}

/// The folder above it, as the other pane shows it.
fn documents() -> serde_json::Value {
    json!({"title": "~/documents", "here": "/data/me/documents", "rows": [
        {"id": "files:up", "sign": "opens", "text": "..", "columns": [], "children": folder_uri("/data/me")},
        {"id": "files:dir:letters", "object": true, "sign": "opens", "text": "letters", "columns": ["0 items"], "children": folder_uri("/data/me/documents/letters")},
        {"id": "files:dir:research", "object": true, "sign": "opens", "text": "research", "columns": ["4 items"], "children": folder_uri(HERE)},
        {"id": "files:here", "sign": "opens", "text": "this folder \u{b7} 2 folders", "columns": [], "more": []}
    ], "short": []})
}

/// Files in a folder two under your home, come to from home, nothing lit yet.
fn files() -> App {
    let mut a = home();
    let mut p = Provider::new("files");
    p.title = "your home folder".into();
    p.ready = true;
    a.providers = vec![p];
    a.view = View::Folder(0, folder_uri(HERE));
    a.came_from = vec![View::Home];
    a.folder = Some((0, folder_uri(HERE), spark_dialog::model::rows(&research().to_string()).unwrap()));
    (a.in_list, a.sel) = (false, 0);
    a
}

/// The keys of the key bar, in their order.
fn keys(s: &Scene) -> Vec<HintKey> {
    s.hits
        .iter()
        .filter_map(|h| match &h.target {
            Target::Key(k) => Some(*k),
            _ => None,
        })
        .collect()
}

fn scene(a: &mut App, w: f64, h: f64) -> Scene {
    a.size = size(a, &M, w, h);
    build(a, &nord(), &M, w, h, &[])
}

/// The words drawn, each with its corner, its size and whether it is bold.
fn words(s: &Scene) -> Vec<(String, f64, f64, Size, bool)> {
    s.steps
        .iter()
        .filter_map(|st| match st {
            Step::Text { x, y, text, size, bold, .. } => Some((text.clone(), *x, *y, *size, *bold)),
            _ => None,
        })
        .collect()
}

fn word(s: &Scene, text: &str) -> (f64, f64, Size, bool) {
    words(s)
        .into_iter()
        .find(|(t, ..)| t == text)
        .map(|(_, x, y, size, bold)| (x, y, size, bold))
        .unwrap_or_else(|| panic!("no words {text:?} among {:?}", words(s).iter().map(|w| &w.0).collect::<Vec<_>>()))
}

/// A group's name, small and bold in the accent (v0.169: one size in every list): where it stands.
fn heading(s: &Scene, text: &str) -> (f64, f64) {
    words(s)
        .into_iter()
        .find(|w| w.0 == text && w.3 == Size::Small && w.4)
        .map(|w| (w.1, w.2))
        .unwrap_or_else(|| panic!("no heading {text:?}"))
}

/// Where one of the dialog's drawings stands, its side and its color, each time it is drawn.
fn drawn(s: &Scene, name: &str) -> Vec<(f64, f64, f64, [u8; 3])> {
    let want = spark_dialog::icons::shapes(name).unwrap_or_else(|| panic!("no drawing {name:?}"));
    s.steps
        .iter()
        .filter_map(|st| match st {
            Step::Sign { x, y, side, shapes, color } if *shapes == want => Some((*x, *y, *side, *color)),
            _ => None,
        })
        .collect()
}

fn fills(s: &Scene, color: [u8; 3]) -> Vec<(f64, f64, f64, f64)> {
    s.steps
        .iter()
        .filter_map(|st| match st {
            Step::Fill { x, y, w, h, color: c } if *c == color => Some((*x, *y, *w, *h)),
            _ => None,
        })
        .collect()
}

#[test]
fn home_is_nine_rows_of_44_pixels_with_the_first_lit_at_the_empty_line() {
    let mut a = home();
    assert_eq!(kind(&a), Kind::Home);
    let s = scene(&mut a, 600.0, 800.0);
    assert!(s.grid.is_none(), "home is drawn in pixels");
    // R1: a row is 44 pixels, the name at the text's edge with its baseline 28 under the row's top, the state
    // beside it in the smaller text on the same baseline
    assert_eq!(
        word(&s, "apps"),
        (48.0, 72.0 + 28.0 - M.up, Size::Main, true),
        "the lit row's name is bold, at 49 (line 064)"
    );
    assert_eq!(word(&s, "files"), (48.0, 116.0 + 28.0 - M.up, Size::Main, false));
    assert_eq!(
        word(&s, "browse your home"),
        (248.0, 116.0 + 28.0 - M.sup, Size::Small, false),
        "the value stop at the root too (line 067)"
    );
    // each place's drawing in the margin under the menu sign, 16 wide in the row's middle (line 063); the lit row's
    // in the accent, the rest muted
    assert_eq!(drawn(&s, "apps"), [(24.0, 86.0, 16.0, ACCENT)]);
    assert_eq!(drawn(&s, "folder"), [(24.0, 130.0, 16.0, [0xae, 0xb5, 0xc2])]);
    assert_eq!(drawn(&s, "power").len(), 1);
    // and the line's mark is home's menu, in the accent: spark's sign is gone from the screen
    assert_eq!(drawn(&s, "menu").len(), 1);
    assert_eq!((drawn(&s, "menu")[0].0, drawn(&s, "menu")[0].3), (24.0, ACCENT));
    assert!(!words(&s).iter().any(|w| w.0 == "\u{276f}"), "no spark sign");
    // the second group stands 16 pixels under the first, the third, help and power, 16 under the second
    assert_eq!(word(&s, "settings").1, 72.0 + 5.0 * 44.0 + 16.0 + 28.0 - M.up);
    assert_eq!(word(&s, "system").1, 72.0 + 6.0 * 44.0 + 16.0 + 28.0 - M.up);
    assert_eq!(word(&s, "help").1, 72.0 + 7.0 * 44.0 + 32.0 + 28.0 - M.up);
    assert_eq!(word(&s, "power").1, 72.0 + 8.0 * 44.0 + 32.0 + 28.0 - M.up);
    // the lit row's bar fills the line from the window's edge to its other edge; the line holds the keys, so its
    // rule is the accent's and no line stands under the row's name
    assert!(fills(&s, LIT).contains(&(0.0, 72.0, 600.0, 44.0)), "the bar: {:?}", fills(&s, LIT));
    assert!(fills(&s, ACCENT).contains(&(24.0, 55.0, 552.0, 2.0)), "the line's rule in the accent");
    // and the lit row's bar in the accent at the window's edge (line 068)
    assert!(fills(&s, ACCENT).contains(&(0.0, 72.0, 3.0, 44.0)), "{:?}", fills(&s, ACCENT));
    assert_eq!(fills(&s, ACCENT).len(), 2, "nothing else in the accent is a box: {:?}", fills(&s, ACCENT));
    // the keys: close, open, and the list's
    let keys: Vec<&HintKey> = s
        .hits
        .iter()
        .filter_map(|h| match &h.target {
            Target::Key(k) => Some(k),
            _ => None,
        })
        .collect();
    assert_eq!(keys, [&HintKey::Escape, &HintKey::Enter, &HintKey::Down, &HintKey::Right]);
    assert_eq!(word(&s, "close").2, Size::Small);
    assert!(fills(&s, LIT).contains(&(24.0, 752.0, 552.0, 1.0)), "the keys' rule");
    // a click: the line, a row by the pixel, a key
    assert_eq!(s.hit(100.0, 40.0), Some(&Target::Prompt));
    assert_eq!(s.hit(300.0, 72.0), Some(&Target::Pick(0)));
    assert_eq!(s.hit(300.0, 115.9), Some(&Target::Pick(0)), "the row's last pixel");
    assert_eq!(s.hit(300.0, 116.0), Some(&Target::Pick(1)), "the next row's first");
    assert_eq!(s.hit(300.0, 72.0 + 5.0 * 44.0 + 8.0), None, "the air between the groups takes no click");
    assert_eq!(s.hit(30.0, 781.0), Some(&Target::Key(HintKey::Escape)));
}

#[test]
fn down_hands_the_list_the_keys_and_up_at_the_empty_line_is_the_lines() {
    let mut a = home();
    assert!(a.in_list && !a.list_keys && a.sel == 0, "a row lit, the line holding the keys");
    a.down();
    assert!(a.in_list && a.list_keys && a.sel == 1, "Down: the list's keys, the next row");
    let s = scene(&mut a, 600.0, 800.0);
    // the lit row wears the accent's bar at the window's edge, never a line under its name (lines 061, 068)
    let (x, y, ..) = word(&s, "files");
    assert!(
        !fills(&s, ACCENT).contains(&(x, y + M.up + 5.0, 50.0, 2.0)),
        "no line under the name: {:?}",
        fills(&s, ACCENT)
    );
    assert!(fills(&s, ACCENT).iter().any(|f| f.0 == 0.0 && f.2 == 3.0), "the bar: {:?}", fills(&s, ACCENT));
    assert!(!fills(&s, ACCENT).contains(&(24.0, 55.0, 552.0, 2.0)));
    a.up();
    a.up();
    a.rest_light();
    assert!(
        a.in_list && !a.list_keys && a.sel == 0,
        "above the first row is the line, a row lit at rest again"
    );
    // a letter typed at rest is a letter, and the row follows the words
    a.text_key('z');
    assert_eq!(a.input, "z");
}

#[test]
fn space_at_the_empty_line_of_home_is_a_space() {
    let mut a = home();
    assert!(a.in_list && !a.list_keys, "a row lit, the line holding the keys");
    a.hint_key(HintKey::Select); // Space, the select key of a fresh config
    assert_eq!(a.input, " ", "{:?}", a.reply.as_ref().map(|r| r.text.clone()));
    // the list holding the keys has nothing to select, and says so
    let mut a = home();
    a.down();
    a.hint_key(HintKey::Select);
    assert_eq!(a.input, "");
    assert_eq!(a.reply.as_ref().map(|r| r.text.as_str()), Some("nothing to select here"));
}

/// A place of the grid's inside the frame is drawn in every window the frame is: it said to make the window larger in
/// one a little over the least size.
#[test]
fn a_place_of_the_grids_is_drawn_in_the_least_window() {
    // the view of a file with pages: its keys take two lines in a narrow window
    let preview = || {
        let mut view = files();
        let rows = view.folder.as_ref().unwrap().2.clone();
        view.preview = spark_dialog::preview::Preview::new(0, &rows.title, &rows.rows, "files:file:diagram.png");
        view.came_from.push(view.view.clone());
        (view.view, view.preview_pages) = (View::Preview, 5);
        view
    };
    let talk = || {
        let mut a = home();
        a.came_from.push(View::Home);
        a.view = View::Conversation;
        a.input = "what is on the screen".into();
        a
    };
    let at = |view: View| {
        move || {
            let mut a = home();
            a.came_from.push(View::Home);
            a.view = view.clone();
            a
        }
    };
    let found = || {
        let mut a = home();
        a.came_from.push(View::Home);
        a.view = View::Found(spark_dialog::app::Found::Pages, "display".into());
        a
    };
    let (help, about, models, voice, tools) = (at(View::Help), at(View::About), at(View::Models), at(View::Talk), at(View::Connections));
    let places: [(&str, &dyn Fn() -> App); 11] = [
        ("preview", &preview),
        ("found", &found),
        ("conversation", &talk),
        ("help", &help),
        ("about", &about),
        ("models", &models),
        ("talk", &voice),
        ("connections", &tools),
        ("files", &files),
        ("apps", &apps),
        ("home", &home),
    ];
    let change = json!({"trial": {"said": "1280x720", "seconds": 15,
        "keep": {"name": "display_keep", "arguments": {"screen": "DP-3"}},
        "back": {"name": "display_back", "arguments": {"screen": "DP-3"}}}});
    let mut least = (u16::MAX, u16::MAX);
    for (name, make) in places {
        for (cw, ch) in [(10.0, 20.0), (9.0, 18.0), (8.0, 20.0), (8.0, 16.0), (15.0, 30.0)] {
            let m = Metrics { cw, ch, sw: cw * 0.7, ..M };
            for (dw, dh, trial) in (0..6 * 12 * 2).map(|i| (i % 6, i / 6 % 12, i >= 72)) {
                let (w, h) = ((36 + dw) as f64 * cw, (20 + dh) as f64 * ch);
                assert!(spark_dialog::scene::fits(&m, w, h));
                let mut a = make();
                a.framed = true;
                if trial {
                    a.display.trial = spark_dialog::display::trial::Trial::read(&change, 0, std::time::Instant::now());
                    assert!(a.trial_card().is_some());
                }
                a.size = size(&a, &m, w, h);
                let mut b = spark_dialog::grid::Buffer::empty(spark_dialog::grid::Rect::new(0, 0, a.size.0, a.size.1));
                spark_dialog::ui::draw(&a, &nord(), "", &mut b);
                if kind(&a) == Kind::Grid {
                    least = (least.0.min(a.size.0), least.1.min(a.size.1));
                    let said: String = b.content.iter().map(|c| c.symbol()).collect();
                    assert!(
                        !said.contains("Make this window larger"),
                        "{name} {w}x{h} at {cw}x{ch}, a trial {trial}: {:?}",
                        a.size
                    );
                }
            }
        }
    }
    assert!(least.0 < 36 && least.1 < 20, "no place met fewer than the grid's own least: {least:?}");
}

#[test]
fn no_heading_and_no_stepper_takes_a_click_outside_its_list() {
    // the values the words find at home
    let mut levels = home();
    levels.providers = ["power", "theme", "output", "system"]
        .map(|label| {
            let values = json!([{"shown": "1", "sent": "1"}, {"shown": "2", "sent": "2"}, {"shown": "3", "sent": "3"}]);
            let row = |n: u8| {
                json!({"id": format!("{label}:level {n}"), "sign": "blank", "text": format!("level {n}"), "tool": null,
                    "step": {"values": values, "at": 0, "set": {"name": "level", "arguments": {}}, "key": "to", "words": ["less", "more"]}})
            };
            let mut p = Provider::new(label);
            p.ready = true;
            p.rows = spark_dialog::model::rows(&json!({"title": label, "rows": [row(1), row(2), row(3)]}).to_string()).unwrap();
            p
        })
        .into();
    levels.set_draft("level");
    for (mut a, h) in [(apps(), 800.0), (levels, 220.0)] {
        let l = scene(&mut a, 600.0, h).lists[0].clone();
        let (mut off, mut seen, mut arrows) = (0.0, 0, 0);
        while off <= l.most {
            let mut was = vec![l.at.clone()];
            was[0].off = off;
            let s = build(&a, &nord(), &M, 600.0, h, &was);
            for h in s
                .hits
                .iter()
                .filter(|h| matches!(h.target, Target::Head(_) | Target::Step(..) | Target::Option(..)))
            {
                seen += 1;
                arrows += usize::from(matches!(h.target, Target::Step(..)));
                assert!(
                    h.y >= l.y && h.y + h.h <= l.y + l.h,
                    "{:?} at {} to {} in a list from {} to {}, scrolled {off}",
                    h.target,
                    h.y,
                    h.y + h.h,
                    l.y,
                    l.y + l.h
                );
            }
            off += 7.0;
        }
        // a value found by the words has no arrows to click (line 029), only its options (line 116)
        assert!(
            seen > 0 && (arrows == 0 || a.view == View::Apps) && l.most > 0.0,
            "{:?}: {seen} seen, {} to scroll, {:?}",
            a.view,
            l.most,
            kind(&a)
        );
    }
}

#[test]
fn the_cursor_is_as_wide_as_the_character_it_stands_on() {
    let mut a = home();
    a.set_draft("a\u{56db}b");
    a.cursor = 1;
    let ink = [0xd8, 0xde, 0xe9];
    let block = |a: &mut App| fills(&scene(a, 600.0, 800.0), ink);
    assert_eq!(block(&mut a), [(58.0, 24.0, 20.0, 20.0)], "two cells under a wide one");
    let s = scene(&mut a, 600.0, 800.0);
    let on = s
        .steps
        .iter()
        .filter(|st| matches!(st, Step::Symbol { text, cells: 2, color: [0x3d, 0x43, 0x4f], .. } if text == "\u{56db}"));
    assert_eq!(on.count(), 1, "and the character on it, in the ground's color");
    a.cursor = 2;
    assert_eq!(block(&mut a), [(78.0, 24.0, 10.0, 20.0)], "one under a letter");
    a.cursor = 3;
    assert_eq!(block(&mut a), [(88.0, 24.0, 10.0, 20.0)], "and at the line's end");
    // a window without the focus draws it as an outline, as wide
    a.cursor = 1;
    a.window_focused = false;
    let sides = block(&mut a);
    assert!(
        sides.contains(&(58.0, 24.0, 20.0, 1.0)) && sides.contains(&(77.0, 24.0, 1.0, 20.0)),
        "{sides:?}"
    );
}

/// Full screen takes the frame (group six): home's list at the left with apps lit, the apps under their title and
/// count, one row an app, the lit app's actions in the pane under its name; nothing lit, the pane is empty.
#[test]
fn full_screen_apps_take_the_frame_the_lit_apps_actions_in_the_pane() {
    let mut a = apps();
    let s = scene(&mut a, 1920.0, 1080.0);
    assert!(
        words(&s).iter().any(|w| w.0 == "apps" && w.3 == Size::Title && w.1 > 696.0),
        "the page's title in the page"
    );
    assert_eq!(word(&s, "10 apps").2, Size::Lead, "its count under it, once: not on the path line");
    assert_eq!(words(&s).iter().filter(|w| w.0 == "10 apps").count(), 1);
    assert!(word(&s, "files").0 < 696.0, "home's list at the left");
    assert!(word(&s, "bwatch").0 > 696.0, "the apps in the page");
    a.down();
    a.down(); // the heading, then its first app
    let s = scene(&mut a, 1920.0, 1080.0);
    assert!(word(&s, "open").0 > 1480.0, "the lit app's actions in the pane");
    assert_eq!(words(&s).iter().filter(|w| w.0 == "bwatch").count(), 2, "its name over its actions too");
    // turned: the page in its column, then the lit app's actions beside it
    let s = scene(&mut a, 1200.0, 1920.0);
    assert!(word(&s, "open").0 > 640.0, "the actions beside the page");
    assert!(words(&s).iter().any(|w| w.0 == "bwatch" && w.1 < 640.0), "the page first");
    assert!(fills(&s, ACCENT).iter().any(|f| f.0 == 640.0 && f.2 == 1.0), "the pane's rule");
    let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
}

/// No app hidden: "hidden apps" is a fact, its value at the stop in the language (group six).
#[test]
fn hidden_apps_is_a_fact_with_none_hidden() {
    let mut a = apps();
    a.apps.spacing = spark_dialog::preferences::Spacing::None;
    for _ in 0..30 {
        a.down();
    }
    let s = scene(&mut a, 600.0, 800.0);
    let (nx, ny, size, _) = word(&s, "hidden apps");
    let (vx, vy, vsize, _) = word(&s, "none");
    assert_eq!((nx, size), (48.0, Size::Main), "the name at row size");
    assert_eq!((vx, vsize), (248.0, Size::Main), "the value at the stop, at row size");
    assert!((ny - vy).abs() < 1.0);
    let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
}

#[test]
fn what_home_finds_wears_homes_rows_an_app_with_its_picture() {
    let mut a = apps();
    a.view = View::Home;
    a.came_from.clear();
    a.set_draft("foot");
    assert_eq!(kind(&a), Kind::Home);
    let s = scene(&mut a, 600.0, 800.0);
    assert!(s.grid.is_none(), "the finds are drawn in pixels");
    // the kind's heading, then the app: a row of one line, its picture in the gutter, what it is beside it
    let (hx, hy, size, bold) = word(&s, "apps");
    assert_eq!((hx, hy, size, bold), (48.0, 72.0 + 24.0 - M.sup, Size::Small, true));
    let (x, y, size, _) = word(&s, "foot");
    assert_eq!(
        (x, y, size),
        (48.0, 72.0 + 36.0 + 28.0 - M.up, Size::Main),
        "its picture in the gutter, its name in the column every page has (group six)"
    );
    assert_eq!(word(&s, "terminal").1, 72.0 + 36.0 + 28.0 - M.sup, "on the name's baseline");
    assert_eq!(s.hit(300.0, 72.0 + 36.0 + 10.0), Some(&Target::Pick(0)));
    let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
}

#[test]
fn the_grid_keeps_its_rows_inside_the_frame_for_a_place_not_drawn_yet() {
    // (help was such a place until v0.162, how talk works until the one size; the readme is prose and stays)
    let mut a = home();
    a.view = View::Readme;
    a.came_from.push(View::Home);
    (a.in_list, a.sel) = (false, 0);
    assert_eq!(kind(&a), Kind::Grid);
    let s = scene(&mut a, 600.0, 800.0);
    let g = s.grid.expect("the readme keeps its grid rows");
    // the rows' first text column stands on the frame's edge; the rows are kept inside the body's height, and
    // their lit row's bar has the window's width
    assert_eq!(g.x + 2.0 * M.cw, 24.0);
    // at the window's start size the rows have the 60 columns the grid had there: two panes of files need them
    assert_eq!(g.cols, 60);
    assert!(a.col_w() >= spark_dialog::app::WIDTH, "two panes fit: {}", a.col_w());
    let narrow = scene(&mut a, 420.0, 800.0).grid.unwrap();
    assert_eq!(narrow.cols, 42, "every column that starts inside the window");
    let s = scene(&mut a, 600.0, 800.0);
    assert_eq!((g.clip.0, g.clip.2), (0.0, 600.0));
    assert_eq!(
        a.size,
        (g.cols, g.rows + 9),
        "the app counts the rows the body holds, under three of head and over six of foot"
    );
    assert_eq!(a.list_room(), g.rows);
    // where you are: home is a target, the place is where you are
    assert_eq!(word(&s, "home").2, Size::Small);
    // the back chevron in the margin (line 033), and the parent after it, each go up a level (line 034)
    assert_eq!(s.hit(30.0, 78.0), Some(&Target::Up));
    let home = word(&s, "home");
    assert_eq!(s.hit(home.0 + 4.0, 78.0), Some(&Target::Up));
    assert_eq!(
        words(&s).iter().filter(|w| w.0 == a.title()).map(|w| w.1).min_by(f64::total_cmp),
        Some(word(&s, "home").0 + 7.0 * M.sw),
        "after home and its bar, the way back before them (#a5-touch-home)"
    );
}

#[test]
fn apps_are_rows_of_one_line_under_their_categories_named_small() {
    let mut a = apps();
    assert_eq!(kind(&a), Kind::Apps);
    let s = scene(&mut a, 600.0, 800.0);
    // N1: where you are heads the list, the count at its end
    // the back chevron in the margin, the names where every row's name starts (line 033)
    assert_eq!(common::drawn(&s, "back").first().map(|d| d.0), Some(24.0));
    assert_eq!(word(&s, "home").0, 48.0);
    let (x, _, size, _) = word(&s, "10 apps");
    assert_eq!((x + 7.0 * M.sw, size), (576.0, Size::Small));
    assert!(fills(&s, LIT).contains(&(24.0, 96.0, 552.0, 1.0)), "the rule under it");
    // a category is 44 pixels, its name small and bold in the accent with air over it, and no count stands beside it;
    // an app is one row (group six): its tile in the gutter, its name in the one column, what it is at the stop in
    // the size of every value, the row as tall as the apps' spacing says (rows: 56)
    assert_eq!(word(&s, "system"), (48.0, 97.0 + 32.0 - M.sup, Size::Small, true));
    assert!(
        !s.steps.iter().any(|st| matches!(st, Step::Text { text, .. } if text == "4")),
        "no count per group"
    );
    assert_eq!(
        word(&s, "bwatch"),
        (48.0, 97.0 + 44.0 + 34.0 - M.up, Size::Main, false),
        "its name in the column"
    );
    assert_eq!(word(&s, "b").0, 21.0, "its tile in the gutter, left of the name");
    assert_eq!(
        word(&s, "system monitor"),
        (248.0, 97.0 + 44.0 + 34.0 - M.sup, Size::Small, false),
        "at the stop"
    );
    assert_eq!(word(&s, "foot").1, 97.0 + 44.0 + 56.0 + 34.0 - M.up);
    assert_eq!(
        word(&s, "web"),
        (48.0, 97.0 + 44.0 + 4.0 * 56.0 + 12.0 + 32.0 - M.sup, Size::Small, true),
        "air over a group's name"
    );
    // the list runs past its box, and no bar says so: nothing is drawn at its edge, and the fills reach it
    assert!(!fills(&s, LIT).iter().any(|f| f.2 == 3.0), "no scrollbar: {:?}", fills(&s, LIT));
    assert_eq!((s.lists.len(), s.lists[0].at.off), (1, 0.0));
    assert!(s.lists[0].most > 0.0, "it scrolls");
    // a click on a heading shows the category alone; on a row, the row
    assert_eq!(s.hit(60.0, 115.0), Some(&Target::Head("system".into())));
    assert_eq!(s.hit(300.0, 150.0), Some(&Target::Pick(1)));
    // the keys of a list with nothing lit: close and the move of a category, each chip its own key (v0.169); actions is
    // dimmed and takes no click until an app is lit
    let keys: Vec<&Target> = s.hits.iter().map(|h| &h.target).filter(|t| matches!(t, Target::Key(_))).collect();
    assert_eq!(
        keys,
        [
            &Target::Key(HintKey::Escape),
            &Target::Key(HintKey::Place(spark_dialog::display::screens::Side::Above)),
            &Target::Key(HintKey::Place(spark_dialog::display::screens::Side::Below))
        ]
    );
}

#[test]
fn a_list_keeps_its_place_a_drag_moves_it_and_the_lit_row_comes_into_view_when_it_changes() {
    let mut a = apps();
    let (w, h) = (600.0, 800.0);
    a.size = size(&a, &M, w, h);
    let first = build(&a, &nord(), &M, w, h, &[]);
    let (most, view) = (first.lists[0].most, first.lists[0].h);
    let was = |s: &Scene| vec![s.lists[0].at.clone()];
    // a drag: the list is where the drag left it, clamped by the caller to what it scrolls, and nothing lit
    // pulls it back
    let mut dragged = was(&first);
    dragged[0].off = 100.0;
    let s = build(&a, &nord(), &M, w, h, &dragged);
    assert_eq!(s.lists[0].at.off, 100.0);
    assert_eq!(word(&s, "chromium").1, word(&first, "chromium").1 - 100.0, "every row moved with it");
    // past what it scrolls it stops
    dragged[0].off = most + 500.0;
    assert_eq!(build(&a, &nord(), &M, w, h, &dragged).lists[0].at.off, most);
    // the lit row changes: it comes into view, a part of the next row under it, which says the list goes on; the box's
    // top on a row's top, so the row under it shows 24 pixels or more (v0.176.3)
    let mousepad = a.picks().iter().position(|it| matches!(it, Item::Apps(l) if l.label=="mousepad")).unwrap();
    for _ in 0..=mousepad {
        a.down();
    }
    let s = build(&a, &nord(), &M, w, h, &was(&first));
    let (_, y, ..) = word(&s, "mousepad");
    let bottom = y + M.up - 21.0 + 52.0;
    assert!(
        bottom + 24.0 <= 97.0 + view && bottom + 24.0 + 52.0 >= 97.0 + view,
        "the lit row's foot stands 24 pixels over the box's, and at most the row its top was brought to: {y}"
    );
    assert!(s.lists[0].at.off > 0.0);
    // the row lit moves up inside what is in view: the list stands still
    let kept = s.lists[0].at.off;
    a.up();
    let s2 = build(&a, &nord(), &M, w, h, &was(&s));
    assert_eq!(s2.lists[0].at.off, kept, "no jump while the lit row is in view");
    // the last row has nothing after it: it stands at the box's foot, the list at its end
    for _ in 0..12 {
        a.down();
    }
    let s3 = build(&a, &nord(), &M, w, h, &was(&s2));
    assert_eq!(s3.lists[0].at.off, most);
    // another list (words typed) starts from its top
    a.set_draft("mpv");
    let s4 = build(&a, &nord(), &M, w, h, &was(&s3));
    assert_eq!(s4.lists[0].at.off, 0.0);
    let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
}

#[test]
fn right_goes_in_a_level_and_left_goes_back_one() {
    // home's row lit at the empty line: Right opens the place, Left comes back
    let mut a = home();
    a.right();
    assert_eq!(a.view, View::Apps, "Right on a place opens it");
    a.left();
    assert_eq!(a.view, View::Home, "Left goes back a level");
    // an app lit in the list: Right shows its details, never opens the app; Left is the list again
    let mut a = apps();
    a.down();
    a.down();
    a.down();
    a.right();
    assert_eq!(a.apps.page, Page::Details("foot.desktop".into()), "the details are the level under an app");
    let (serial, op) = a.apps.pending.clone().expect("its facts are asked for");
    assert_eq!(op, "details", "the app is not opened");
    a.apps
        .receive(
            serial,
            json!({"id": "foot.desktop", "version": "1.28.0_1", "installed": "XBPS / System", "source": "XBPS", "fields": []}),
        )
        .unwrap();
    // on the details, open acts: Right leaves it alone; a row with an arrow opens its page
    a.right();
    assert_eq!(a.apps.page, Page::Details("foot.desktop".into()), "Right on a row that acts does nothing");
    // the panel's "details" row is the app's page, whose technical details row has an arrow: a level
    let lit = |a: &mut App, f: fn(&spark_dialog::apps::Action) -> bool| {
        a.sel = a
            .picks()
            .iter()
            .position(|it| matches!(it, Item::Apps(l) if l.action.as_ref().is_some_and(f)))
            .unwrap();
    };
    lit(&mut a, |x| matches!(x, spark_dialog::apps::Action::Page(_)));
    a.enter();
    lit(&mut a, |x| matches!(x, spark_dialog::apps::Action::Technical(_)));
    a.right();
    assert_eq!(a.apps.page, Page::Technical("foot.desktop".into()), "technical details has an arrow: a level");
    a.left();
    a.left();
    assert!(a.apps.page == Page::List && !a.apps.pane, "two levels back: the list");
    // words typed: the arrows are the line's
    a.set_draft("fo");
    a.right();
    assert!(a.apps.page == Page::List && a.view == View::Apps);
    let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
}

#[test]
fn the_app_spacing_setting_sets_an_apps_row() {
    use spark_dialog::preferences::Spacing;
    let mut a = apps();
    // group six: an app is a row as every page's; "groups" sets the groups apart, "rows" the rows too
    for (spacing, h) in [(Spacing::None, 44.0), (Spacing::Groups, 44.0), (Spacing::Rows, 56.0)] {
        a.apps.spacing = spacing;
        let s = scene(&mut a, 600.0, 800.0);
        assert_eq!(word(&s, "foot").1 - word(&s, "bwatch").1, h, "{spacing:?}");
    }
}

#[test]
fn theme_browsing_keeps_search_and_separates_inspection_from_apply() {
    let parse = |value: serde_json::Value| spark_dialog::model::rows(&value.to_string()).unwrap();
    let mut a = home();
    let mut theme = Provider::new("theme");
    theme.ready = true;
    let gallery = "spark-shell://theme/rows/gallery";
    let card = format!("{gallery}/nord");
    let tool = json!({"name":"theme_palette","arguments":{"name":"nord"}});
    theme.rows = parse(json!({"title":"theme","rows":[
        {"id":"theme:nord","text":"nord","tool":tool},
        {"id":"theme:gallery:open","text":"Browse themes","children":gallery},
        {"id":"theme:row:dialog-motion","text":"Dialog motion","children":"spark-shell://theme/rows/animations"}
    ]}));
    a.providers = vec![theme];
    a.view = View::Section(0);
    let overview = scene(&mut a, 600.0, 800.0);
    assert!(words(&overview).iter().any(|w| w.0 == "Browse themes"));
    assert!(!words(&overview).iter().any(|w| w.0 == "nord"));
    for c in "nord".chars() {
        a.typed(c);
    }
    assert!(a.items().contains(&spark_dialog::app::Item::Row(0, 0)));
    a.input.clear();
    a.view = View::Folder(0, gallery.into());
    a.folder = Some((
        0,
        gallery.into(),
        parse(json!({"title":"Theme gallery","state":"1 theme","rows":[
            {"id":"theme:entry:nord","text":"nord","children":card,"chip":["#2e3440","#d8dee9","#88c0d0"]}
        ]})),
    ));
    (a.in_list, a.sel) = (true, 0);
    assert_eq!(kind(&a), Kind::Page);
    assert!(words(&scene(&mut a, 600.0, 800.0)).iter().any(|w| w.0 == "1 theme"));
    a.enter();
    assert_eq!(a.view, View::Folder(0, card.clone()));
    assert!(!a.under_way());
    a.folder = Some((
        0,
        card,
        parse(json!({"title":"nord","rows":[
            {"id":"theme:apply:nord","text":"apply theme","tool":tool,"quiet":true,"chip":["#2e3440","#d8dee9","#88c0d0"]},
            {"id":"theme:detail:wall","text":"wallpaper","columns":["fjord"],"group":"wallpaper and motion"}
        ]})),
    ));
    for width in [480.0, 1100.0] {
        let detail = scene(&mut a, width, 800.0);
        for caption in ["apply theme", "wallpaper", "fjord"] {
            assert!(words(&detail).iter().any(|w| w.0 == caption), "{width}: {caption}");
        }
        let strip = fills(&detail, [0x2e, 0x34, 0x40]);
        assert!(!strip.is_empty());
        // the palette strip sits on the value column, the page's stop at 249 (lines 066, 144)
        assert_eq!(strip[0].0, 248.0, "{width}: the strip at the value column");
    }
}

/// A theme work's "includes" rows are fact rows like every other page's: the name in the text's size, the value at
/// the value stop, never at the row's end.
#[test]
fn a_works_includes_rows_put_values_at_the_value_stop() {
    let parse = |value: serde_json::Value| spark_dialog::model::rows(&value.to_string()).unwrap();
    let mut a = home();
    let mut theme = Provider::new("theme");
    theme.ready = true;
    a.providers = vec![theme];
    a.came_from = vec![View::Home];
    let card = "spark-shell://theme/rows/gallery/tide";
    a.view = View::Folder(0, card.into());
    a.folder = Some((
        0,
        card.into(),
        parse(json!({"title":"Tide","rows":[
            {"id":"theme:apply:tide","text":"apply theme","quiet":true,"chip":["#2e3440","#d8dee9","#88c0d0"],
             "tool":{"name":"theme_palette","arguments":{"name":"tide"}}},
            {"id":"theme:detail:type","group":"includes","text":"font","columns":["Krypton 12"]},
            {"id":"theme:detail:motion","group":"includes","text":"dialog motion","columns":["tide"]}
        ]})),
    ));
    (a.in_list, a.sel) = (true, 0);
    for width in [480.0, 600.0] {
        let s = scene(&mut a, width, 800.0);
        for (name, value) in [("font", "Krypton 12"), ("dialog motion", "tide")] {
            let n = words(&s).into_iter().find(|w| w.0 == name).unwrap_or_else(|| panic!("{width}: {name}"));
            let v = words(&s).into_iter().find(|w| w.0 == value).unwrap_or_else(|| panic!("{width}: {value}"));
            assert_eq!(n.3, Size::Main, "{width}: {name} in the text's size");
            assert_eq!(v.1, 248.0, "{width}: {value} at the value stop");
        }
    }
}

/// Every list of the theme's is a page in pixels (v0.165.1; v0.165's were drawn in the grid): Colors in the terminal
/// palette's two columns, and a pick list's names in one line, the one checked as the rest.
#[test]
fn every_theme_list_is_a_page() {
    let parse = |value: serde_json::Value| spark_dialog::model::rows(&value.to_string()).unwrap();
    let mut a = home();
    let mut theme = Provider::new("theme");
    theme.ready = true;
    a.providers = vec![theme];
    a.came_from = vec![View::Home];
    let open = |a: &mut App, uri: &str, rows: serde_json::Value| {
        a.view = View::Folder(0, uri.into());
        a.folder = Some((0, uri.into(), parse(rows)));
        (a.in_list, a.sel) = (true, 0);
    };
    for list in [
        "colors",
        "colors/from",
        "colors/pair",
        "settings/wallpaper",
        "yours",
        "wallpapers",
        "animations",
        "pointers",
    ] {
        open(
            &mut a,
            &format!("spark-shell://theme/rows/{list}"),
            json!({"title": list, "rows": [{"id": "x", "text": "x", "group": "g"}]}),
        );
        assert_eq!(kind(&a), Kind::Page, "{list}");
    }
    open(
        &mut a,
        "spark-shell://theme/rows/animations",
        json!({"title": "animation", "rows": [
            {"id": "a:moon", "text": "moon", "sign": "blank"},
            {"id": "a:none", "text": "none", "sign": "check", "columns": ["no motion"]}
        ]}),
    );
    let s = scene(&mut a, 600.0, 800.0);
    assert!(s.grid.is_none());
    assert_eq!(word(&s, "moon").0, word(&s, "none").0, "the names in one line");
    let color = |k: &str, hex: &str| {
        json!({"id": format!("theme:color:{k}"), "text": k, "swatch": hex, "columns": [hex],
               "tool": {"name": "theme_color", "arguments": {"word": k}, "ask": ["color"]}})
    };
    open(
        &mut a,
        "spark-shell://theme/rows/colors",
        json!({"title": "Colors", "rows": [
            {"id": "theme:colors:from", "text": "another theme's colors", "sign": "opens", "children": "spark-shell://theme/rows/colors/from"},
            {"id": "theme:colors:pair", "text": "other variant", "sign": "opens", "choice": true, "row_kind": "choice", "columns": ["Catppuccin Latte"], "children": "spark-shell://theme/rows/colors/pair"},
            color("BG", "#1c2526"), color("FG", "#e2d6c8"), color("ACCENT", "#d08a52"), color("MUTED", "#8197a0"),
            color("ANSI_0", "#2a3638"), color("ANSI_8", "#64777a")
        ]}),
    );
    let s = scene(&mut a, 600.0, 800.0);
    for w in [
        "another theme's colors",
        "other variant",
        "base colors",
        "accents",
        "ansi regular",
        "ansi bright",
    ] {
        word(&s, w);
    }
    assert!(word(&s, "ACCENT").0 > word(&s, "BG").0, "the accents in the second column");
    // palette and the other variant are picks one under the other, the page's width, each with its value (group five)
    let (from, pair) = (word(&s, "another theme's colors"), word(&s, "other variant"));
    assert_eq!(from.0, pair.0, "one under the other");
    assert!(pair.1 > from.1, "the variant under the palette: {from:?} {pair:?}");
    let value = word(&s, "Catppuccin Latte");
    assert!(
        value.0 > pair.0 + 100.0 && (value.1 - pair.1).abs() < 12.0,
        "the value on the variant's line: {value:?} {pair:?}"
    );
    assert!(word(&s, "BG").1 > pair.1, "the colors under both");
    // and each of the two takes its own click
    let picked = |x: f64, y: f64| match s.hit(x, y) {
        Some(spark_dialog::scene::Target::Pick(n)) => Some(*n),
        _ => None,
    };
    assert_ne!(picked(from.0 + 4.0, from.1 + 4.0), picked(pair.0 + 4.0, pair.1 + 4.0));
    assert!(picked(pair.0 + 4.0, pair.1 + 4.0).is_some());
}

/// Settings (v0.161): its groups named at 28 pixels, as apps' and files' are; a setting two lines, its name over
/// what it is set to now (one line since v0.169). Look is named appearance, and notifications is a group of its own. Appearance comes first
/// (v0.166).
#[test]
fn settings_are_rows_of_one_line_under_their_groups() {
    let mut a = home();
    a.providers = ["output", "wifi", "theme", "home", "notifications", "power"]
        .iter()
        .map(|l| {
            let mut p = Provider::new(l);
            p.ready = true;
            p
        })
        .collect();
    a.view = View::Dest(spark_dialog::app::SETTINGS_DEST);
    a.came_from = vec![View::Home];
    (a.in_list, a.sel) = (true, 0);
    assert_eq!(kind(&a), Kind::Settings);
    let s = scene(&mut a, 600.0, 800.0);
    assert!(s.grid.is_none(), "settings are drawn in pixels");
    let heads: Vec<_> = words(&s).into_iter().filter(|w| w.3 == Size::Small && w.4).map(|w| w.0).collect();
    assert_eq!(heads, ["appearance", "connect", "devices", "you"]);
    assert_eq!(heading(&s, "appearance"), (48.0, 97.0 + 24.0 - M.sup), "appearance first");
    assert_eq!(drawn(&s, "menu").len(), 2, "Home in Settings uses the same mark as the top menu");
    assert!(words(&s).iter().any(|w| w.0 == "home dialog"));
    // v0.169: the first setting under its group, one line as home's: its name, then what it is set to in a column
    let name = words(&s).into_iter().find(|w| w.0 == "theme" && w.3 == Size::Main).expect("the theme setting");
    assert_eq!(name.1, 48.0, "its drawing in the margin, its name at 49 (line 063)");
    assert_eq!(
        drawn(&s, "theme"),
        [(24.0, 97.0 + 36.0 + 14.0, 16.0, ACCENT)],
        "the lit setting's drawing in the accent, in the margin"
    );
    assert!(name.4, "the lit setting's name is bold");
    assert!(fills(&s, LIT).contains(&(0.0, 97.0 + 36.0, 600.0, 44.0)), "{:?}", fills(&s, LIT));
    assert!(
        words(&s)
            .iter()
            .any(|w| w.3 == Size::Small && w.1 > 48.0 + 5.0 * M.cw && (w.2 - name.2).abs() < 8.0),
        "its state beside it, on its line"
    );
    // a click on a setting is that setting
    assert_eq!(s.hit(300.0, 97.0 + 36.0 + 10.0), Some(&Target::Pick(0)));
}

/// C3 (v0.161) and B's rule (2026-12-23): a setting is one row on its page, its control at the stop. A group of check
/// rows is one pick named by its group, the one in use at the stop in the accent and the chevron of its list; a switch
/// is on and off; a size is auto and an A at each size; Enter opens a pick's list.
#[test]
fn a_setting_is_one_row_its_control_at_the_stop() {
    let mut a = home();
    let mut p = Provider::new("bar");
    p.ready = true;
    let sizes = bar_sizes();
    p.rows = spark_dialog::model::rows(
        &json!({"title": "bar", "rows": [
            {"id": "bar:row:place", "sign": "blank", "text": "place", "tool": null, "group": "place", "row_kind": "choice",
             "step": {"values": [{"shown": "top", "sent": "top", "tool": {"name": "bar_top", "arguments": {}}},
                                 {"shown": "bottom", "sent": "bottom", "tool": {"name": "bar_bottom", "arguments": {}}},
                                 {"shown": "hidden", "sent": "off", "tool": {"name": "bar_off", "arguments": {}}}], "at": 0, "kind": "pick"}},
            {"id": "bar:row:text-size", "sign": "blank", "text": "text size", "tool": null, "group": "appearance",
             "step": {"values": sizes, "at": 0, "set": {"name": "bar_text", "arguments": {}}, "key": "size", "words": ["smaller", "bigger"], "kind": "look", "look": "size"}},
            {"id": "bar:row:tray", "sign": "blank", "text": "app icons", "tool": null, "group": "appearance",
             "switch": {"on": false, "turn_on": {"name": "bar_tray", "arguments": {"state": "on"}}, "turn_off": {"name": "bar_tray", "arguments": {"state": "off"}}}}
        ]})
        .to_string(),
    )
    .unwrap();
    let tool = |n: &str| json!({"name": n, "title": n, "description": n, "inputSchema": {"type": "object", "properties": {}}, "annotations": {"destructiveHint": false}});
    p.tools = spark_dialog::model::tools(&json!({"tools": [tool("bar_top"), tool("bar_bottom"), tool("bar_off"), tool("bar_text"), tool("bar_tray")]}));
    a.providers = vec![p];
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    (a.in_list, a.sel) = (true, 0);
    assert_eq!(kind(&a), Kind::Page);
    let s = scene(&mut a, 600.0, 800.0);
    assert!(s.grid.is_none(), "a section's page is drawn in pixels");
    // the place: one row named by its group, no heading over it, the one in use at the stop and no other value
    assert!(!words(&s).iter().any(|w| w.0 == "place" && w.3 == Size::Head), "no heading over the one row");
    let place = word(&s, "place");
    assert_eq!((place.0, place.2), (48.0, Size::Main));
    let top = word(&s, "top");
    assert_eq!((top.0, top.1), (248.0, place.1), "the one in use at the stop on the name's line");
    assert!(!words(&s).iter().any(|w| w.0 == "bottom" || w.0 == "hidden"), "no words on the row");
    assert!(!s.hits.iter().any(|h| matches!(h.target, Target::Option(0, _))), "the row opens its list");
    // the size: auto, then an A at each size, larger and larger, and the size in use after them
    let aa: Vec<_> = words(&s).into_iter().filter(|w| w.0 == "A").map(|w| w.3).collect();
    assert_eq!(aa, [Size::Small, Size::Main, Size::Lead, Size::Head]);
    word(&s, "auto");
    word(&s, "11");
    // the switch, off: its first cell, the second empty, then its word (line 046)
    let off = word(&s, "off");
    assert!(
        words(&s).iter().any(|w| w.0 == "\u{25b1}" && w.2 == off.1 && w.1 < off.0),
        "two cells before the word"
    );
    // the place's list, Enter on the one beside the one in use: it is taken, and the light stays on the row
    common::choose_beside(&mut a, true);
    assert_eq!(a.keep_lit.as_deref(), Some("bar:row:place"));
    // its step goes to the provider (none runs here, so the dialog says the part that does it stopped)
    assert_eq!(a.mode, spark_dialog::app::Mode::Normal, "no question for a setting");
    assert!(a.reply.as_ref().is_some_and(|r| r.text.contains("stopped")), "{:?}", a.reply);
}

/// A pick moves with the key: bottom chosen in the place's list shows at the stop before the provider answers. Cyan's live run
/// saw the old pick for more than 1.5 seconds while the bar had already moved. A refusal says why, and the rows read
/// again put the pick in use back.
#[test]
fn a_pick_shows_at_once_and_a_refusal_puts_it_back() {
    refused_pick(true);
}

fn refused_pick(replace_id: bool) {
    let mut a = home();
    let mut p = Provider::new("bar");
    p.ready = true;
    p.title = "shown at the top of the screen".into();
    p.rows = spark_dialog::model::rows(
        &json!({"title": "bar", "state": "shown at the top of the screen", "rows": [
            {"id": "bar:row:place", "sign": "blank", "text": "place", "tool": null, "group": "place", "row_kind": "choice",
             "step": {"values": [{"shown": "top", "sent": "top", "tool": {"name": "bar_top", "arguments": {}}},
                                 {"shown": "bottom", "sent": "bottom", "tool": {"name": "bar_bottom", "arguments": {}}},
                                 {"shown": "hidden", "sent": "off", "tool": {"name": "bar_off", "arguments": {}}}], "at": 0, "kind": "pick"}},
            {"id": "bar:row:tray", "sign": "blank", "text": "system tray", "switch": {"on": false, "turn_on": {"name": "bar_tray", "arguments": {"state": "on"}}, "turn_off": {"name": "bar_tray", "arguments": {"state": "off"}}}}
        ]})
        .to_string(),
    )
    .unwrap();
    let tool = |n: &str| json!({"name": n, "title": n, "description": n, "inputSchema": {"type": "object", "properties": {}}, "annotations": {"destructiveHint": false}});
    p.tools = spark_dialog::model::tools(&json!({"tools": [tool("bar_top"), tool("bar_bottom"), tool("bar_off")]}));
    a.providers = vec![p];
    let (tx, rx) = std::sync::mpsc::sync_channel(256);
    a.servers.push(common::stub(
        0,
        "bar",
        Box::new(move |v, send| {
            if replace_id && v["method"] == "resources/read" {
                let page = json!({"title":"bar", "rows":[
                    {"id": "bar:row:place", "sign": "blank", "text": "place", "tool": null, "group": "place", "row_kind": "choice",
             "step": {"values": [{"shown": "top", "sent": "top", "tool": {"name": "bar_top", "arguments": {}}},
                                 {"shown": "bottom", "sent": "bottom", "tool": {"name": "bar_bottom", "arguments": {}}},
                                 {"shown": "hidden", "sent": "off", "tool": {"name": "bar_off", "arguments": {}}}], "at": 0, "kind": "pick"}},
                    {"id": "bar:row:tray", "sign": "blank", "text": "system tray", "switch": {"on": false, "turn_on": {"name": "bar_tray", "arguments": {"state": "on"}}, "turn_off": {"name": "bar_tray", "arguments": {"state": "off"}}}}
                ]});
                send(common::result(&v["id"], json!({"contents":[{"text":page.to_string()}]})));
            }
            if v.get("method").and_then(serde_json::Value::as_str) == Some("tools/call") {
                send(common::result(
                    &v["id"],
                    json!({"content": [{"type": "text", "text": "bar: sway did not take the move"}], "isError": true}),
                ));
            }
        }),
        tx,
    ));
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    (a.in_list, a.sel) = (true, 0);
    let at_stop = |s: &Scene| words(s).into_iter().find(|w| w.0 != "place" && w.1 == 248.0).map(|w| w.0);
    if replace_id {
        // A read already in flight lands after the optimistic choice, before the refusal.
        use spark_dialog::mcp::{Kind, T_READ};
        a.providers[0].read_id = a.servers[0].request("resources/read", json!({"uri":"spark-shell://bar/rows"}), Kind::Read, T_READ);
        a.providers[0].reading = true;
    }
    common::choose_beside(&mut a, true);
    // the next frame, before any answer: the new pick at the stop
    let s = scene(&mut a, 600.0, 800.0);
    assert_eq!(at_stop(&s).as_deref(), Some("bottom"), "bottom at the key");
    assert!(a.reply.is_none(), "nothing said yet: {:?}", a.reply);
    // the provider refuses: the page says why, and the rows read again have the pick in use, under its new id
    assert!(common::pump(&mut a, &rx, |a| a.reply.is_some()), "the refusal comes");
    let in_use = |a: &App| a.providers[0].rows.rows.iter().find_map(|r| r.step.as_ref().map(|st| st.value().to_string()));
    assert!(common::pump(&mut a, &rx, |a| in_use(a).as_deref() == Some("top")), "{:?}", in_use(&a));
    let pick = a.providers[0].rows.rows.iter().find(|r| r.step.is_some()).unwrap();
    assert_eq!(pick.step.as_ref().unwrap().values[pick.step.as_ref().unwrap().at].sent, "top");
    let s = scene(&mut a, 600.0, 800.0);
    assert_eq!(at_stop(&s).as_deref(), Some("top"), "top again");
    assert!(a.reply.as_ref().is_some_and(|r| r.text.contains("sway did not take the move")), "{:?}", a.reply);
}

/// A module of the bar's page (v0.176.1): one with a level (hidden, shown, pinned, gauge) draws as one without does
/// (hidden, shown), a pick: the value in use at the stop (B). Its provider said "pinned with gauge", over the twelve
/// letters a value may have, and the row drew none, the vitals' too.
#[test]
fn a_bar_module_with_a_level_draws_its_options() {
    let mut a = home();
    let mut p = Provider::new("bar");
    p.ready = true;
    let module = |name: &str, level: bool| {
        if !level && name == "bt" {
            // a module of two values is a switch, as rows.sh sends it
            let to = |t: &str| json!({"name": "bar_module", "arguments": {"name": name, "to": t}});
            return json!({"id": "bar:row:module-bt", "sign": "blank", "text": name, "tool": null, "group": "power and health",
                "switch": {"on": true, "turn_on": to("shown"), "turn_off": to("hidden")}});
        }
        let v: Vec<&str> = if level {
            vec!["hidden", "shown", "number", "gauge"]
        } else {
            vec!["hidden", "shown"]
        };
        let values: Vec<_> = v.iter().map(|s| json!({"shown": s, "sent": s})).collect();
        json!({"id": format!("bar:row:module-{name}"), "sign": "blank", "text": name, "tool": null, "group": "power and health",
            "row_kind": "choice", "step": {"values": values, "at": 1, "set": {"name": "bar_module", "arguments": {"name": name}}, "key": "to", "words": ["back", "next"], "kind": "pick"},
            "place": {"up": {"name": "bar_move", "arguments": {"name": name, "to": "left"}}, "down": {"name": "bar_move", "arguments": {"name": name, "to": "right"}}}})
    };
    p.rows = spark_dialog::model::rows(
        &json!({"title": "bar", "rows": [module("bat", false), module("cpu", true), module("bt",false),module("wifi",true)]}).to_string(),
    )
    .unwrap();
    let tool = |n: &str, props: serde_json::Value| json!({"name": n, "title": n, "description": n, "inputSchema": {"type": "object", "properties": props}, "annotations": {"destructiveHint": false}});
    p.tools = spark_dialog::model::tools(&json!({"tools": [
        tool("bar_module", json!({"name": {"type": "string", "enum": ["bat", "cpu","wifi","bt"]}, "to": {"type": "string", "enum": ["hidden", "shown", "number", "gauge"]}})),
        tool("bar_move", json!({"name": {"type": "string"}, "to": {"type": "string"}}))]}));
    a.providers = vec![p];
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    (a.in_list, a.sel) = (true, 0);
    let s = scene(&mut a, 600.0, 800.0);
    let opts = |row: usize| s.hits.iter().filter(|h| matches!(h.target, Target::Option(r, _) if r == row)).count();
    assert_eq!((opts(0), opts(1)), (0, 0), "a pick opens its list");
    let shown: Vec<_> = words(&s).into_iter().filter(|w| w.0 == "shown").map(|w| w.1).collect();
    assert_eq!(shown, [248.0, 248.0, 248.0], "the battery, the processor and wi-fi: the one in use at the stop");
    let bt = a.providers[0].rows.rows[2].switch.as_ref().unwrap();
    assert!(bt.on);
    assert_eq!(bt.turn_off.arguments["to"], "hidden");
    assert_eq!(bt.turn_on.arguments["to"], "shown");
    assert!(opts(3) <= 1);
}

/// The bar's sizes as its provider lists them (v0.166): auto first, with its own size, then every size from 6 to 40.
fn bar_sizes() -> Vec<serde_json::Value> {
    std::iter::once(json!({"shown": "auto 11", "sent": "auto"}))
        .chain((6..41).map(|n| json!({"shown": n.to_string(), "sent": n.to_string()})))
        .collect()
}

/// The bar's text size (the owner's report of 2026-11-23): the A's stand still at 10, 12, 14 and 16 whatever size is in
/// use, each over its number; a size in use that is none of these stands in for the nearest, in the accent as any
/// sample in use is (v0.167; B: five samples, the one in use always among them). Right and Left step one size, from auto the size beside auto's own, and Left from the smallest is
/// auto. A step held while it is set stays on the size it sent: the list keeps one shape.
#[test]
fn the_bars_text_size_stands_still_and_steps_one_size() {
    let page = |at: usize| {
        let mut a = home();
        let mut p = Provider::new("bar");
        p.ready = true;
        p.rows = spark_dialog::model::rows(
            &json!({"title": "bar", "rows": [
                {"id": "bar:row:text-size", "sign": "blank", "text": "text size", "tool": null, "group": "appearance",
                 "step": {"values": bar_sizes(), "at": at, "set": {"name": "bar_text", "arguments": {}}, "key": "size", "words": ["smaller", "bigger"], "kind": "look", "look": "size"}}
            ]})
            .to_string(),
        )
        .unwrap();
        let tool = json!({"name": "bar_text", "title": "bar text SIZE", "description": "d", "inputSchema": {"type": "object", "properties": {"size": {"type": "string"}}}, "annotations": {"destructiveHint": false}});
        p.tools = spark_dialog::model::tools(&json!({"tools": [tool]}));
        a.providers = vec![p];
        a.view = View::Section(0);
        a.came_from = vec![View::Home];
        (a.in_list, a.sel) = (true, 0);
        a
    };
    let index = |size: &str| bar_sizes().iter().position(|v| v["sent"] == size).unwrap();
    let a_s = |s: &Scene| words(s).into_iter().filter(|w| w.0 == "A").map(|w| (w.1, w.3)).collect::<Vec<_>>();
    let mut auto = page(0);
    let at_auto = scene(&mut auto, 600.0, 800.0);
    assert_eq!(
        a_s(&at_auto).iter().map(|a| a.1).collect::<Vec<_>>(),
        [Size::Small, Size::Main, Size::Lead, Size::Head]
    );
    // auto over the size it picks, each A over its own: a caption stands under its option, from the same edge
    for (option, caption) in [("auto", "11"), ("A", "10"), ("A", "16")] {
        let under = word(&at_auto, caption);
        assert_eq!(under.2, Size::Small);
        assert!(
            words(&at_auto).iter().any(|w| w.0 == option && w.1 == under.0 && w.2 < under.1),
            "{option} over {caption}"
        );
    }
    // the A's stand where they stood at any size in use: 12, one of them; 23 and 6, none of them, after them
    for size in ["12", "23", "6"] {
        let mut a = page(index(size));
        let s = scene(&mut a, 600.0, 800.0);
        let drawn = a_s(&s);
        assert_eq!(drawn[..4], a_s(&at_auto)[..], "at {size} the A's moved");
        assert_eq!(drawn.len(), 4, "auto and four A's, the one in use among them");
        let caption = word(&s, size);
        assert!(
            fills(&s, ACCENT).iter().any(|f| f.0 == caption.0 && f.3 == 2.0),
            "{size} is the one in use: its A wears the line"
        );
        assert_eq!(drawn.iter().filter(|a| a.0 == caption.0).count(), 1, "one option, its number under it");
    }
    // the option an A takes is its own size
    let hits: Vec<usize> = at_auto
        .hits
        .iter()
        .filter_map(|h| match h.target {
            Target::Option(0, k) => Some(k),
            _ => None,
        })
        .collect();
    assert_eq!(hits, [0, index("10"), index("12"), index("14"), index("16")]);
    // Right from auto: one size bigger than auto's own; Left: one smaller
    let st = auto.providers[0].rows.rows[0].step.clone().unwrap();
    assert_eq!((st.beside(true), st.beside(false)), (Some(index("12")), Some(index("10"))));
    auto.right();
    assert_eq!(auto.keep_lit.as_deref(), Some("bar:row:text-size"), "Right changes the row in place");
    // from a size, the size beside, and auto where that is auto's own size (11); Left from 6 and Right from 40 nothing
    let at = |size: &str| page(index(size)).providers[0].rows.rows[0].step.clone().unwrap();
    assert_eq!((at("13").beside(true), at("13").beside(false)), (Some(index("14")), Some(index("12"))));
    assert_eq!((at("12").beside(false), at("10").beside(true)), (Some(0), Some(0)));
    assert_eq!((at("6").beside(false), at("40").beside(true)), (None, None));
}

#[test]
fn theme_subpages_show_every_short_choice_as_a_touch_target() {
    let mut a = home();
    let mut p = Provider::new("theme");
    p.ready = true;
    a.providers = vec![p];
    let uri = "spark-shell://theme/rows/settings/type";
    let row = |name: &str, values: &[&str], words: [&str; 2]| {
        let values: Vec<_> = values.iter().map(|v| json!({"shown":v,"sent":v})).collect();
        let kind = if words == ["smaller", "bigger"] { "look" } else { "pick" };
        json!({"id":name, "text":name, "step":{"values":values, "at":0,
               "set":{"name":"theme_face","arguments":{}}, "key":"to", "words":words, "kind":kind, "look":"size"}})
    };
    let rows = json!({"title":"Type and glyphs", "rows":[
        row("Typeface", &["neon","argon","xenon","radon","krypton"], ["back","next"]),
        row("Text size", &["10","11","12","13"], ["smaller","bigger"]),
        row("Glyph family", &["stone","star","banner"], ["back","next"])
    ]});
    a.view = View::Folder(0, uri.into());
    a.folder = Some((0, uri.into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    for width in [360.0, 600.0, 1060.0] {
        let s = scene(&mut a, width, 860.0);
        let hits: Vec<_> = s.hits.iter().filter(|h| matches!(h.target, Target::Option(..))).collect();
        // a typeface and a family sent as words are picks, the one in use and its list (B): the sizes are the samples
        assert_eq!(hits.len(), 4, "{:?}", hits.iter().map(|h| &h.target).collect::<Vec<_>>());
        for h in hits {
            assert!(h.w >= 44.0 && h.h >= 44.0 && h.x >= 0.0 && h.x + h.w <= width);
            assert_eq!(s.hit(h.x + 1.0, h.y + 1.0), Some(&h.target));
            assert_eq!(s.hit(h.x + h.w - 1.0, h.y + h.h - 1.0), Some(&h.target));
        }
        assert!(!s.hits.iter().any(|h| matches!(h.target, Target::Step(..))));
        assert_eq!(words(&s).into_iter().filter(|w| w.0 == "A").count(), 4);
        for name in ["neon", "stone"] {
            word(&s, name);
        }
        assert!(!words(&s).iter().any(|w| w.0 == "star" || w.0 == "banner"), "no words on a row");
    }
}

/// Settings in full screen (#a6-home-redesign, lines 126 and 130; rule B 10): home's places, the settings' list under
/// its name in large type, then the lit setting's page as its rows, its options a click away and a click elsewhere on
/// it opening it; no setting in large type.
#[test]
fn settings_in_full_screen_are_home_the_list_and_the_lit_settings_page() {
    let mut a = home();
    let mut p = Provider::new("bar");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &json!({"title": "bar", "rows": [
            {"id": "bar:row:place", "sign": "blank", "text": "place", "tool": null, "group": "place", "row_kind": "choice",
             "step": {"values": [{"shown": "top", "sent": "top", "tool": {"name": "bar_top", "arguments": {}}},
                                 {"shown": "bottom", "sent": "bottom", "tool": {"name": "bar_bottom", "arguments": {}}},
                                 {"shown": "hidden", "sent": "off", "tool": {"name": "bar_off", "arguments": {}}}], "at": 0, "kind": "pick"}},
            {"id": "bar:row:tray", "sign": "blank", "text": "system tray", "switch": {"on": false, "turn_on": {"name": "bar_tray", "arguments": {"state": "on"}}, "turn_off": {"name": "bar_tray", "arguments": {"state": "off"}}}}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![p];
    a.view = View::Dest(spark_dialog::app::SETTINGS_DEST);
    a.came_from = vec![View::Home];
    (a.in_list, a.sel) = (true, 0);
    let s = scene(&mut a, 1920.0, 1080.0);
    let large: Vec<_> = words(&s).into_iter().filter(|w| w.3 == Size::Title).map(|w| w.0).collect();
    assert_eq!(large, ["settings"], "the page's name alone in large letters");
    assert!(word(&s, "calendar").1 < 696.0, "home's places in the first column");
    assert!(
        fills(&s, LIT).iter().any(|f| f.0 == 696.0 && f.2 == 784.0 && f.3 == 44.0),
        "the list in the middle, a setting one line: {:?}",
        fills(&s, LIT)
    );
    let place = words(&s)
        .into_iter()
        .find(|w| w.0 == "place" && w.1 > 1480.0)
        .expect("the place row in the third column");
    assert!(words(&s).iter().any(|w| w.0 == "top" && w.1 == place.1 + 200.0 && w.2 == place.2));
    assert!(
        s.hits.iter().any(|h| matches!(h.target, Target::Option(..))),
        "an option takes a click beside the list"
    );
    assert_eq!(s.hit(1600.0, 900.0), Some(&Target::Pick(0)), "a click on the page opens the setting");
}

/// v0.162: help in the new type: its groups named large, what you do, its key in a box at the row's end. Full screen
/// (line 126, rule B 10): home, then help's keys under its name in large type, then the lit key's group beside them.
#[test]
fn help_is_its_keys_by_group_and_its_group_beside_it_in_full_screen() {
    let mut a = home();
    a.view = View::HelpPart("keys".into());
    a.came_from = vec![View::Home, View::Help];
    // help / keys (group six): the first key's row lit
    let first_key = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Key(w, ..) if w == "open the selected row"))
        .unwrap();
    (a.in_list, a.sel) = (true, first_key);
    assert_eq!(kind(&a), Kind::Place);
    let s = scene(&mut a, 600.0, 800.0);
    let _ = heading(&s, "general"); // the lit key's subject stands in view
    let enter = words(&s).into_iter().find(|w| w.0 == "Enter").expect("the key of the first row");
    assert_eq!(enter.3, Size::Small);
    assert!(fills(&s, LIT).iter().any(|f| f.3 == 21.0 && f.1 < 700.0), "a box around a key in the list");
    let wide = scene(&mut a, 1920.0, 1080.0);
    let large: Vec<_> = words(&wide).into_iter().filter(|w| w.3 == Size::Title).map(|w| w.0).collect();
    assert_eq!(large, ["keys"], "the part's name alone in large type");
    assert!(
        words(&wide).iter().any(|w| w.0 == "Enter" && w.3 == Size::Small && w.1 < 1480.0),
        "the key in the list"
    );
    assert!(words(&wide).iter().any(|w| w.0 == "keys" && w.1 < 696.0), "keys lit among help's parts");
    // help itself: home's places at the left with help lit, its parts under its name, the lit part's rows beside
    a.view = View::Help;
    a.came_from = vec![View::Home];
    (a.in_list, a.sel) = (true, 0);
    let wide = scene(&mut a, 1920.0, 1080.0);
    let large: Vec<_> = words(&wide).into_iter().filter(|w| w.3 == Size::Title).map(|w| w.0).collect();
    assert_eq!(large, ["help"], "help's name alone in large type");
    assert!(words(&wide).iter().any(|w| w.0 == "help" && w.1 < 696.0), "help lit among home's places");
    assert!(
        words(&wide).iter().any(|w| w.0.starts_with("open an app") && w.1 > 1400.0),
        "the lit part's tasks in the pane"
    );
}

/// v0.169: the Calendar starts with today, its weekday small in the accent over its date in large type (the bar
/// says the time); the month named as a group is, today in the accent and underlined, as many months as the
/// window holds.
#[test]
fn the_calendar_is_today_large_and_the_months_side_by_side() {
    let mut a = home();
    a.view = View::Dest(spark_dialog::app::CALENDAR_DEST);
    a.came_from = vec![View::Home];
    a.today = Some((2026, 11, 21));
    a.clock = "Sat 21 Nov \u{b7} 19:21".into();
    assert_eq!(kind(&a), Kind::Calendar);
    let s = scene(&mut a, 600.0, 800.0);
    assert!(!words(&s).iter().any(|w| w.0 == "19:21"), "no clock: the bar has the time");
    assert_eq!(word(&s, "saturday").2, Size::Small);
    assert_eq!(word(&s, "21 november 2026").2, Size::Title3);
    assert!(
        !words(&s).iter().any(|w| w.0 == "november 2026"),
        "one month under the date, which says it (group six)"
    );
    let today = words(&s).into_iter().find(|w| w.0 == "21" && w.4).expect("today, bold");
    assert!(fills(&s, ACCENT).iter().any(|f| f.1 > today.2 && f.3 == 2.0), "today underlined");
    assert!(!words(&s).iter().any(|w| w.0 == "december 2026"), "one month at the start size");
    // full screen (v0.174): the frame, the month large in the page, a week a line, today underlined; beside it a new
    // reminder and the months before and after
    let wide = scene(&mut a, 1920.0, 1080.0);
    assert_eq!(word(&wide, "november 2026"), (792.0, 97.0 + 115.0 - M.big[2].1, Size::Title, false));
    assert_eq!(word(&wide, "today, saturday 21 november").2, Size::Lead);
    assert!(!words(&wide).iter().any(|w| w.0 == "december 2026"), "one month, large");
    let today = words(&wide).into_iter().find(|w| w.0 == "21" && w.4).expect("today, bold");
    assert!(today.1 > 792.0 && today.1 < 1432.0, "in the page: {today:?}");
    assert!(fills(&wide, ACCENT).iter().any(|f| f.1 > today.2 && f.3 == 2.0), "today underlined");
    for act in ["previous month", "next month"] {
        assert_eq!(word(&wide, act).0, 1528.0, "{act} in the actions' column");
    }
    assert!(
        !words(&wide).iter().any(|w| w.0 == "new reminder" && w.1 >= 1528.0),
        "new reminder is its row's, with F7 there"
    );
    // turned (group six): three months named side by side, and the actions beside the rows
    let turned = scene(&mut a, 1200.0, 1920.0);
    for month in ["november 2026", "december 2026", "january 2027"] {
        assert_eq!(word(&turned, month).2, Size::Small, "{month}");
    }
    assert!(word(&turned, "previous month").0 > 600.0, "the actions beside the rows");
}

/// v0.169: a place's row is one line, as home's: its name, and what it holds now in a column beside it; no arrow.
#[test]
fn a_places_row_is_one_line_its_words_in_a_column() {
    let mut a = home();
    let mut p = Provider::new("system");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &json!({"title": "system", "rows": [
            {"id": "system:check", "sign": "opens", "text": "check", "columns": ["not checked yet"], "children": "spark-shell://system/rows/check"},
            {"id": "system:space", "sign": "opens", "text": "space", "columns": ["140 GB free"], "children": "spark-shell://system/rows/space"}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![p];
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    (a.in_list, a.sel) = (true, 0);
    assert_eq!(kind(&a), Kind::Place);
    let s = scene(&mut a, 600.0, 800.0);
    let (nx, ny, ..) = word(&s, "check");
    let (wx, wy, ws, _) = word(&s, "not checked yet");
    // the value in the text's size, as a fact's and a setting's (the UI/UX manager, 2026-12-25)
    assert_eq!((nx, wx, ws), (48.0, 248.0, Size::Main), "its words at the value stop, 249 (line 066)");
    assert_eq!(drawn(&s, "check"), [(24.0, 97.0 + 14.0, 16.0, ACCENT)], "system's check, lit, in the margin");
    assert_eq!(drawn(&s, "space").len(), 1);
    assert!((wy - ny).abs() < 8.0, "on the name's line: {ny} {wy}");
    assert!(words(&s).iter().all(|w| w.0 != "\u{203a}"), "no arrow: every row of a place opens or acts");
    assert!(fills(&s, LIT).contains(&(0.0, 97.0, 600.0, 44.0)), "{:?}", fills(&s, LIT));
}

/// v0.162.1: a workspace's heading says its name in large type and what follows (its label, this one, its screen)
/// after it in the small type, muted; neither runs past the window, the small words cut where they would.
#[test]
fn a_workspaces_heading_is_its_name_and_the_rest_muted_inside_the_window() {
    let mut a = home();
    let mut p = Provider::new("window");
    p.ready = true;
    let group = "workspace 1 \u{27e8}1\u{27e9} \u{b7} photo editing \u{b7} this one \u{b7} U2723QE";
    p.rows = spark_dialog::model::rows(
        &json!({"title": "window", "state": "1 window", "rows": [
            {"id": "window:focus 11", "sign": "opens", "text": "firefox", "group": group, "columns": ["docs"], "children": null,
             "tool": {"name": "window_focus", "arguments": {"name": "11"}}, "more": []}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![p];
    assert!(a.go_to("window"));
    let rest = "photo editing \u{b7} this one \u{b7} U2723QE";
    for w in [480.0, 600.0, 1280.0] {
        let s = scene(&mut a, w, 800.0);
        let (x, y) = heading(&s, "workspace 1");
        let small = words(&s)
            .into_iter()
            .find(|t| t.3 == Size::Small && !t.4 && t.2 == y && t.1 > x)
            .expect("the rest on the heading's line");
        assert!(small.0 == rest || small.0.ends_with('\u{2026}'), "the rest, whole or cut: {:?}", small.0);
        let right = small.1 + small.0.chars().count() as f64 * M.sw;
        assert!(right <= w, "{} ends at {right}, past the window's {w}", small.0);
    }
    let s = scene(&mut a, 1280.0, 800.0);
    assert!(words(&s).iter().any(|t| t.0 == rest), "a wide window says it whole");
}

/// A2 (v0.160): a wide window shows the lit app beside the list at once. The list keeps a column 696 pixels wide,
/// the app's name stands at 72 pixels with what it is under it, its facts side by side, and no line or box
/// stands between the two. Esc goes back: the page is part of the list there.
#[test]
fn a_wide_window_shows_the_lit_app_in_large_type_beside_the_list() {
    let mut a = apps();
    (a.wide, a.pane_fits) = (true, true);
    a.apps_follow();
    assert!(a.apps.pane, "the details open by themselves");
    // nothing lit yet: the list already keeps its column, so nothing moves when an app is lit; the page shows the
    // first app, as a place shows its first row, never an empty middle (v0.176.3)
    let s = scene(&mut a, 1920.0, 1080.0);
    assert_eq!(word(&s, "system"), (48.0, 97.0 + 24.0 - M.sup, Size::Small, true));
    assert_eq!(
        words(&s).iter().filter(|w| w.0 == "bwatch").count(),
        2,
        "the first app in the list and on the page"
    );
    assert!(
        !words(&s).iter().any(|w| w.0 == "technical details" || w.0.starts_with("read the details")),
        "no actions for an app not lit: they act on the lit one"
    );
    a.down();
    a.down();
    a.down();
    a.apps_follow();
    let (serial, _) = a.apps.pending.clone().expect("the lit app's facts are asked for");
    a.apps
        .receive(
            serial,
            json!({"id": "foot.desktop", "version": "1.28.0_1", "installed": "XBPS / System", "source": "XBPS", "fields": []}),
        )
        .unwrap();
    let s = scene(&mut a, 1920.0, 1080.0);
    // the lit row's bar ends where the list's column does; no line stands between the list and the page
    assert!(fills(&s, LIT).contains(&(0.0, 97.0 + 36.0 + 56.0, 696.0, 56.0)), "{:?}", fills(&s, LIT));
    assert!(
        !fills(&s, LIT).iter().any(|f| f.2 == 1.0 && f.3 > 100.0),
        "no line between them: {:?}",
        fills(&s, LIT)
    );
    // the name at 72 pixels, what it is at 22 under it
    let big: Vec<_> = words(&s).into_iter().filter(|w| w.3 == Size::Title).collect();
    assert_eq!(big.len(), 1, "{big:?}");
    // (the fixture's apps have pictures: the app's own stands at the page's edge, 64 pixels, and the name after it)
    assert_eq!((big[0].0.as_str(), big[0].1, big[0].2), ("foot", 792.0 + 84.0, 97.0 + 115.0 - M.big[2].1));
    let lead: Vec<_> = words(&s).into_iter().filter(|w| w.3 == Size::Lead).collect();
    assert_eq!((lead.len(), lead[0].1, lead[0].2), (1, 792.0 + 84.0, 97.0 + 165.0 - M.big[1].1), "{lead:?}");
    // what you do with it, then its facts side by side: the word small, its value under it
    // what you do with it in the actions' column from its top (v0.174), its facts in the page under its name
    let open = words(&s).into_iter().find(|w| w.0 == "open" && w.1 == 1528.0).expect("open, the first action");
    assert_eq!(open.2, 97.0 + 4.0 + 28.0 - M.up, "in the middle of a row of the list's height");
    let (vx, vy, vs, _) = word(&s, "version");
    let (wx, wy, ws, _) = word(&s, "1.28.0_1");
    assert_eq!((vx, vs, wx, ws), (792.0, Size::Small, 792.0, Size::Main));
    assert_eq!(wy - vy, 54.0 - 28.0 - M.up + M.sup, "the value under its word");
    assert!(word(&s, "installed via").0 > 792.0 && word(&s, "installed via").1 == vy, "side by side");
    // a longer name steps down a size and stays whole
    assert_eq!(Size::Title.times(), 4.5);
    // the window made smaller: the details the width opened close with it
    a.wide = false;
    a.apps_follow();
    assert!(!a.apps.pane, "no longer wide, no details beside the list");
    (a.wide, a.pane_fits) = (true, true);
    a.apps_follow();
    // Esc goes back to home: the page is no thing to close in a wide window
    a.escape();
    assert_eq!(a.view, View::Home);
}

#[test]
fn an_apps_details_stand_beside_the_list_and_tab_goes_between_them() {
    let mut a = apps();
    (a.wide, a.pane_fits) = (true, true); // full screen: the details beside the list (line 089)
    a.down();
    a.down();
    a.down();
    assert!(a.in_list && a.sel == 2, "foot is lit");
    assert!(a.apps_details(), "the details key");
    let (serial, _) = a.apps.pending.clone().expect("its facts are asked for");
    a.apps
        .receive(
            serial,
            json!({"id": "foot.desktop", "version": "1.28.0_1", "installed": "XBPS / System", "source": "XBPS", "fields": []}),
        )
        .unwrap();
    assert!(a.apps.pane && a.apps.page == Page::Details("foot.desktop".into()));
    assert!(a.in_list && a.list_keys && a.sel == 0, "the keys on the details' first row");
    let s = scene(&mut a, 1920.0, 1080.0);
    // full screen: the list a column of names with foot lit, its bar from the window's edge to the column's; the
    // details at the right (a window opens the app as a page, line 089)
    assert!(
        fills(&s, LIT).iter().any(|f| f.0 == 0.0 && f.2 == 696.0),
        "foot lit in the list: {:?}",
        fills(&s, LIT)
    );
    // where you are is the list still, with its count
    assert_eq!(word(&s, "apps").2, Size::Small);
    word(&s, "10 apps");
    let foots: Vec<_> = words(&s).into_iter().filter(|w| w.0 == "foot").collect();
    assert!(
        foots.iter().any(|w| w.1 < 696.0) && foots.iter().any(|w| w.1 > 696.0 && w.3 == Size::Title),
        "its name in the list and, large, over its details: {foots:?}"
    );
    let (x, y, _, bold) = word(&s, "open");
    assert!(x > 696.0 && bold, "open is the lit row of the details");
    assert!(!fills(&s, ACCENT).contains(&(x, y + M.up + 5.0, 40.0, 2.0)), "and wears no line (line 061)");
    // a click on another app in the list shows that app's details; on a details row, the row
    assert_eq!(s.hit(100.0, 97.0 + 36.0 + 10.0), Some(&Target::ListApp("stat.desktop".into())));
    assert_eq!(s.hit(x + 4.0, y + 8.0), Some(&Target::Pick(0)));
    let keys: Vec<&Target> = s.hits.iter().map(|h| &h.target).filter(|t| matches!(t, Target::Key(_))).collect();
    assert_eq!(
        keys,
        [&Target::Key(HintKey::Escape), &Target::Key(HintKey::Enter), &Target::Key(HintKey::Tab)],
        "back, open, list"
    );
    // a list come back to with its row lit and no key lit it rests, as a place opens (v0.190): the line holds the
    // keys, so the row wears no line; Down hands them to the list, and then it does
    let mut back = apps();
    (back.in_list, back.sel, back.list_keys) = (true, 1, false);
    let s2 = scene(&mut back, 600.0, 800.0);
    let (fx, fy, ..) = word(&s2, "foot");
    assert!(
        !fills(&s2, ACCENT).contains(&(fx, fy + M.up + 4.0, 40.0, 2.0)),
        "under foot: {:?}",
        fills(&s2, ACCENT)
    );
    back.list_keys = true;
    let s3 = scene(&mut back, 600.0, 800.0);
    // the lit row's bar at the window's edge, never a line under its name (lines 061, 068)
    assert!(fills(&s3, ACCENT).iter().any(|f| f.0 == 0.0 && f.2 == 3.0), "the bar: {:?}", fills(&s3, ACCENT));
    assert!(fills(&s2, ACCENT).contains(&(24.0, 55.0, 552.0, 2.0)), "at rest the line's rule is lit");
    assert!(
        !fills(&s3, ACCENT).contains(&(24.0, 55.0, 552.0, 2.0)),
        "and quiet while the list holds the keys"
    );
    let _ = std::fs::remove_dir_all(back.apps.path.parent().unwrap());
    // Tab: the list holds the keys, the details stay and follow the lit app
    a.tab(false);
    assert!(a.apps.pane && a.apps.page == Page::List && a.in_list && a.sel == 2 && a.list_keys);
    let s = scene(&mut a, 1920.0, 1080.0);
    assert_eq!(s.hit(100.0, 97.0 + 36.0 + 10.0), Some(&Target::Pick(1)), "the list's rows are picks again");
    assert!(
        matches!(s.hit(x + 4.0, y + 8.0), Some(Target::PaneRow(0))),
        "a click on a details row takes the keys there"
    );
    a.up();
    a.apps_follow();
    assert_eq!(a.apps.asked.as_deref(), Some("stat.desktop"), "the lit app's details are asked for, once");
    a.apps.pending = None;
    // Tab again: the details, with the keys
    a.tab(false);
    assert_eq!(a.apps.page, Page::Details("stat.desktop".into()));
    a.apps.pending = None;
    // Esc: back to the list, the details closed
    a.escape();
    assert!(a.apps.page == Page::List && !a.apps.pane);
    // a window too narrow for both shows the details as a page
    a.down();
    a.pane_fits = false;
    assert!(a.apps_details() && !a.apps.pane);
    let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
}

#[test]
fn a_click_on_a_row_of_the_details_never_acts_on_the_list_or_on_another_row() {
    let now = std::time::Instant::now();
    let mut a = apps();
    (a.wide, a.pane_fits) = (true, true); // full screen: the details beside the list (line 089)
    a.down();
    a.down();
    a.down();
    a.apps.pane = true;
    // the apps at work: the details do not open, and the click is no row of the list's
    a.apps.pending = Some((9, "catalog".into()));
    a.apps_pane_row(0, now);
    assert_eq!((a.sel, &a.apps.page), (2, &Page::List), "foot is lit still");
    // the facts could not be read: read again is the first row, and gone once the read starts
    a.apps.pending = None;
    a.apps.asked = Some("foot.desktop".into());
    let s = scene(&mut a, 1920.0, 1080.0);
    let (x, y, ..) = word(&s, "read the details again");
    assert_eq!(s.hit(x + 4.0, y + 8.0), Some(&Target::PaneRow(0)));
    let (x, y, ..) = word(&s, "open");
    assert_eq!(s.hit(x + 4.0, y + 8.0), Some(&Target::PaneRow(1)));
    let asked = |a: &App| a.apps.pending.as_ref().map(|(_, op)| op.clone());
    a.apps_pane_row(0, now);
    assert_eq!(a.apps.page, Page::Details("foot.desktop".into()));
    assert_eq!(asked(&a).as_deref(), Some("details"), "they are read again, and nothing opens");
    // and a click on open is open's
    a.escape();
    a.apps.pending = None;
    a.apps.pane = true;
    // a press there keeps what its row does
    assert!(a.details_row_key(1).is_some_and(|k| k.contains("Launch")) && a.details_row_key(0) != a.details_row_key(1));
    a.apps_pane_row(1, now);
    assert_eq!(a.apps.page, Page::Details("foot.desktop".into()));
    assert_eq!((asked(&a).as_deref(), a.apps.pending_name.as_str()), (Some("launch"), "foot"));
    let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
}

/// An app's "hidden" is the one switch every setting is: drawn as a setting's, set by Left and Right and by Space as a
/// setting's is, the page staying where it is. Left went back a level, and Space did nothing.
#[test]
fn an_apps_hidden_is_set_as_every_switch_is() {
    let mut a = apps();
    a.down();
    a.down();
    a.down();
    assert!(a.in_list && a.sel == 2, "foot is lit");
    assert!(a.apps_details(), "the details key");
    let hide = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Apps(l) if matches!(l.action, Some(spark_dialog::apps::Action::Visibility(_)))))
        .expect("the switch");
    let hidden = |a: &App| a.apps.preference("foot.desktop").hidden;
    let m = common::at_points(12.0);
    let call = |name: &str| json!({"name": name, "arguments": {}});
    let row = |s: &Scene, name: &str| -> Vec<String> {
        let all = words(s);
        let (x, y) = all.iter().find(|w| w.0 == name).map(|w| (w.1, w.2)).unwrap_or_else(|| panic!("no {name}"));
        let mut row: Vec<_> = all.into_iter().filter(|w| w.2 == y && w.1 > x).collect();
        row.sort_by(|a, b| a.1.total_cmp(&b.1));
        row.into_iter().map(|w| w.0).collect()
    };
    let setting = |on: bool| {
        let a = section_of(
            "mouse",
            json!([{"id": "mouse:row:x", "sign": "blank", "text": "natural scroll", "switch": {"on": on, "turn_on": call("a"), "turn_off": call("b")}}]),
        );
        row(&build(&a, &nord(), &m, 600.0, 760.0, &[]), "natural scroll")
    };
    assert_eq!(row(&scene(&mut a, 600.0, 800.0), "hidden"), setting(false), "drawn as a setting's switch");
    // the sides as the cells read: 0 off at the left, 1 on at the right (#393)
    a.option_at(hide, 1);
    assert!(hidden(&a), "on");
    assert_eq!(row(&scene(&mut a, 600.0, 800.0), "hidden"), setting(true));
    a.option_at(hide, 1);
    assert!(hidden(&a), "on already: nothing to set");
    a.option_at(hide, 0);
    assert!(!hidden(&a), "off");
    (a.in_list, a.sel) = (true, hide);
    a.right();
    assert!(!hidden(&a), "Right does nothing on a switch");
    a.enter();
    assert!(hidden(&a), "Enter: on");
    a.typed(' ');
    assert!(!hidden(&a), "Space flips it");
    assert!(matches!(a.apps.page, Page::Details(_)) && a.sel == hide, "the page and the light stay");
    let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
}

#[test]
fn an_apps_details_open_while_details_are_read() {
    let reading = |a: &App| a.apps.pending.clone().filter(|(_, op)| op == "details").map(|(serial, _)| serial);
    let facts = |version: &str, id: &str| json!({"id": id, "version": version, "installed": "XBPS / System", "source": "XBPS", "fields": []});
    let mut a = apps();
    (a.wide, a.pane_fits) = (true, true); // full screen: the details beside the list (line 089)
    a.down();
    a.down();
    a.down();
    a.apps.pane = true;
    a.apps_follow();
    let first = reading(&a).expect("the lit app's facts are asked for as the list holds the keys");
    let jobs = a.jobs.len();
    // its details while they are read: the read under way is theirs
    a.hint_key(HintKey::Tab);
    assert_eq!(
        a.apps.page,
        Page::Details("foot.desktop".into()),
        "{:?}",
        a.reply.as_ref().map(|r| r.text.clone())
    );
    assert_eq!((reading(&a), a.jobs.len()), (Some(first), jobs), "none is asked for twice");
    // another app's while they are read: its own read, and the one under way says nothing
    a.hint_key(HintKey::Tab);
    a.down();
    assert!(a.apps_details());
    assert_eq!(a.apps.page, Page::Details("cups.desktop".into()));
    let second = reading(&a).expect("its own facts are asked for");
    assert!(second != first && a.jobs.len() == jobs + 1);
    a.apps.receive(first, facts("1.28.0_1", "foot.desktop")).unwrap();
    assert_eq!(reading(&a), Some(second), "an answer let go ends nothing");
    a.apps.receive(second, facts("2.4.12_1", "cups.desktop")).unwrap();
    word(&scene(&mut a, 1920.0, 1080.0), "2.4.12_1");
    // the catalog read, an app opening: the details wait for those still
    a.escape();
    a.apps.pending = Some((99, "catalog".into()));
    assert!(a.apps_details());
    assert_eq!(
        (&a.apps.page, a.reply.as_ref().map(|r| r.text.as_str())),
        (&Page::List, Some("the apps are busy: a moment"))
    );
    let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
}

/// Tab goes round an app's details, the list beside them and the line's controls: a control that holds the keys
/// holds them alone, and the details stay open beside the list.
#[test]
fn a_control_reached_from_the_list_of_apps_holds_the_keys_alone() {
    let mut a = apps();
    (a.wide, a.pane_fits) = (true, true); // full screen: the details beside the list (line 089)
    a.voice_on = true;
    a.down();
    a.down();
    a.down();
    assert!(a.apps_details());
    a.apps.pending = None;
    a.hint_key(HintKey::Tab); // the list, the details beside it
    assert!(a.apps.pane && a.in_list && a.sel == 2 && a.apps.page == Page::List);
    a.hint_key(HintKey::PreviousControl);
    assert!(a.chip_focus.is_some(), "talk, the line's last control");
    let s = scene(&mut a, 1920.0, 1080.0);
    let names: Vec<_> = words(&s).into_iter().filter(|w| w.0 == "foot").map(|w| w.1).collect();
    assert!(names.iter().any(|x| *x > 296.0), "foot's details stand beside the list still: {names:?}");
    for key in [HintKey::Down, HintKey::Up, HintKey::PageDown, HintKey::End, HintKey::Start] {
        a.hint_key(key);
        assert!(a.sel == 2 && a.chip_focus.is_some(), "{key:?} moves no list behind a control");
    }
    // a click on a row of the details takes the keys from the control
    let (x, y, ..) = word(&s, "open");
    assert!(matches!(s.hit(x + 4.0, y + 8.0), Some(Target::PaneRow(_))));
    let mut clicked = apps();
    clicked.voice_on = true;
    clicked.down();
    clicked.down();
    clicked.down();
    clicked.apps.pane = true;
    clicked.hint_key(HintKey::PreviousControl);
    clicked.apps_pane_row(0, std::time::Instant::now());
    assert!(clicked.chip_focus.is_none() && clicked.apps.page == Page::Details("foot.desktop".into()));
    // and so does a click on a row of the list: the arrows move it on
    let mut lit = apps();
    lit.voice_on = true;
    lit.down();
    lit.hint_key(HintKey::PreviousControl);
    assert!(lit.chip_focus.is_some());
    lit.clicked(1, std::time::Instant::now());
    lit.hint_key(HintKey::Down);
    assert!(lit.chip_focus.is_none() && lit.sel == 2);
    // a second click on another row that has come to the same place is the first on it
    lit.clicked(2, std::time::Instant::now());
    lit.last_click.as_mut().unwrap().row = lit.pick_key(0);
    lit.clicked(2, std::time::Instant::now());
    let opens = |a: &App| a.apps.pending.as_ref().is_some_and(|(_, op)| op == "launch");
    assert!(!opens(&lit), "it opens nothing");
    lit.clicked(2, std::time::Instant::now());
    assert!(opens(&lit), "a double click on one row opens it");
    // from the line no app is lit, and a control lights none: the page shows the first app (v0.176.3)
    let mut line = apps();
    line.voice_on = true;
    line.apps.pane = true;
    line.hint_key(HintKey::PreviousControl);
    assert!(line.chip_focus.is_some());
    let s = scene(&mut line, 1400.0, 800.0);
    assert_eq!(words(&s).iter().filter(|w| w.0 == "bwatch").count(), 2);
    // Tab past the last control: the list again, on its app
    a.hint_key(HintKey::Tab);
    assert!(a.chip_focus.is_none() && a.in_list && a.list_keys && a.sel == 2);
    for a in [a, clicked, lit, line] {
        let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
    }
}

#[test]
fn a_places_own_name_on_the_location_line_stays_in_the_place() {
    let place = |label: &str, title: &str| {
        let mut a = home();
        let mut p = Provider::new(label);
        p.ready = true;
        p.title = title.into();
        a.providers = vec![p];
        a.came_from = vec![View::Home];
        a
    };
    let on = |a: &mut App, name: &str| {
        let s = scene(a, 600.0, 800.0);
        let (x, ..) = word(&s, name);
        s.hit(x + 4.0, 78.0).cloned()
    };
    // the line is the parent, then the page (line 032); what a section holds now stands at its end, no level; the
    // whole line goes up a level (lines 034, 147)
    let mut notes = place("notes", "3 notes");
    notes.view = View::Section(0);
    let s = scene(&mut notes, 600.0, 800.0);
    assert!(word(&s, "home").0 < word(&s, "notes").0 && word(&s, "notes").0 < word(&s, "3 notes").0);
    assert_eq!(on(&mut notes, "home"), Some(Target::Up));
    assert_eq!(on(&mut notes, "notes"), Some(Target::Up));
    // a list under it: the section, then the list
    notes.came_from.push(View::Section(0));
    notes.view = View::Folder(0, "spark-shell://notes/rows/archive".into());
    let rows = spark_dialog::model::rows(&json!({"title": "archive", "rows": []}).to_string()).unwrap();
    notes.folder = Some((0, "spark-shell://notes/rows/archive".into(), rows));
    let s = scene(&mut notes, 600.0, 800.0);
    assert!(word(&s, "notes").0 < word(&s, "archive").0);
    assert!(!words(&s).iter().any(|w| w.0 == "home"), "two names, never three");
    // the same of workspaces, where a workspace shown alone is a level
    let mut windows = place("window", "2 windows");
    assert!(windows.go_to("window"));
    let s = scene(&mut windows, 600.0, 800.0);
    assert!(word(&s, "home").0 < word(&s, "workspaces").0);
    windows.ws_filter = Some("workspace 1".into());
    let s = scene(&mut windows, 600.0, 800.0);
    assert!(word(&s, "workspaces").0 < word(&s, "1").0, "the workspace's own words");
}

#[test]
fn a_larger_text_grows_every_length() {
    let mut a = home();
    let big = Metrics {
        cw: 15.0,
        ch: 30.0,
        up: 24.0,
        sw: 12.0,
        sh: 24.0,
        sup: 19.0,
        big: Metrics::big_of(15.0, 24.0),
    };
    a.size = size(&a, &big, 900.0, 1200.0);
    let s = build(&a, &nord(), &big, 900.0, 1200.0, &[]);
    assert_eq!(word(&s, "apps"), (72.0, 108.0 + 42.0 - 24.0, Size::Main, true));
    assert_eq!(
        drawn(&s, "apps"),
        [(36.0, 129.0, 24.0, ACCENT)],
        "the drawing grows with the text, in the margin"
    );
    assert!(fills(&s, LIT).contains(&(0.0, 108.0, 900.0, 66.0)));
}

/// The scenes painted, where cairo and pango are: nothing asserted of the pixels but that the painter takes the
/// steps; NATIVE_PNG=DIR keeps the pictures for a look.
#[cfg(target_os = "linux")]
#[test]
fn files_are_rows_of_one_line_their_size_in_a_column_their_day_at_the_end() {
    let mut a = files();
    assert_eq!(kind(&a), Kind::Files);
    let s = scene(&mut a, 600.0, 800.0);
    assert!(s.grid.is_none(), "files are drawn in pixels");
    // the folder above is a bare name: a row of 44 pixels, the name at the text's edge
    assert_eq!(word(&s, ".."), (76.0, 97.0 + 28.0 - M.up, Size::Main, false));
    assert_eq!(drawn(&s, "up").first().map(|d| (d.0, d.2)), Some((48.0, 16.0)), "the folder above's drawing");
    // v0.169: no heading names folders or files (a folder's slash says it); a row is 44 pixels, one line: the name,
    // its size or its count in the list's column, its day at the row's end
    assert!(
        !words(&s).iter().any(|w| (w.0 == "folders" || w.0 == "files") && w.4),
        "no heading over folders or files"
    );
    let (x, y, size, _) = word(&s, "figures");
    assert_eq!((x, y, size), (76.0, 141.0 + 28.0 - M.up, Size::Main));
    assert!(drawn(&s, "folder").iter().any(|d| d.0 == 48.0), "a folder's drawing");
    assert!(
        words(&s).iter().any(|w| w.0 == "/" && (w.1, w.2, w.3) == (76.0 + 7.0 * M.cw, y, Size::Main)),
        "the slash after the folder's name"
    );
    let count = word(&s, "2 items");
    assert_eq!((count.2, count.3), (Size::Small, false));
    assert!((count.1 - y).abs() < 8.0, "on the name's line");
    assert_eq!(word(&s, "1 KB").0, count.0, "a size and a count in one column");
    let days: Vec<_> = words(&s).into_iter().filter(|w| w.0 == "today").collect();
    assert!(
        days.len() >= 3 && days.iter().all(|d| (d.1 + 5.0 * M.sw - 564.0).abs() < 1.0),
        "each day ends at the row's end: {days:?}"
    );
    // a long name is cut in its middle, its type kept, short of the column
    let long = words(&s).into_iter().find(|w| w.0.starts_with("a-very-long")).expect("the long name");
    assert!(long.0.contains('\u{2026}') && long.0.ends_with("2026.txt"), "{}", long.0);
    assert!(
        long.1 + long.0.chars().count() as f64 * M.cw <= count.0 - 16.0,
        "the name stops short of the column"
    );
    // the folder's summary is no row: what it counts stands where you are, at the line's end
    assert!(!words(&s).iter().any(|w| w.0.starts_with("this folder")));
    assert_eq!(word(&s, "4 items \u{b7} 12 KB"), (576.0 - 15.0 * M.sw, 82.0 - M.sup, Size::Small, false));
    // where you are: the place, each folder from your home down, its whole path (line 041); all but the last go there,
    // and the line around them goes up a level (line 147)
    let place = word(&s, "files");
    let crumbs: Vec<(String, f64)> = words(&s)
        .into_iter()
        .filter(|w| w.3 == Size::Small && w.2 == place.1 && w.0 != " / " && !w.0.contains("items"))
        .map(|w| (w.0, w.1))
        .collect();
    let at = |k: usize| s.hit(crumbs[k].1 + 3.0, 78.0);
    assert_eq!(crumbs.len(), 3, "your home, documents, research: {crumbs:?}");
    assert_eq!(at(0), Some(&Target::Crumb(folder_uri("/data/me"))), "files: your home");
    assert_eq!(at(1), Some(&Target::Crumb(folder_uri("/data/me/documents"))));
    assert_eq!(at(2), Some(&Target::Up), "research is where you are: the line's own");
    // K1: the path line's way back (#a5-touch-home), then the key row's four places (line 103): back and actions,
    // open and select once a row is lit
    assert_eq!(keys(&s), [HintKey::Escape, HintKey::Actions]);
    assert_eq!(s.hit(300.0, 141.0 + 10.0), Some(&Target::Pick(1)));
    a.down();
    a.down();
    let s = scene(&mut a, 600.0, 800.0);
    assert_eq!(keys(&s), [HintKey::Escape, HintKey::Enter, HintKey::Select, HintKey::Actions]);
    // the lit row's bar from the window's edge to its other edge, the accent's at its edge, its name bold and no line
    // under it (lines 061, 068)
    assert!(fills(&s, LIT).contains(&(0.0, 141.0, 600.0, 44.0)), "{:?}", fills(&s, LIT));
    assert!(word(&s, "figures").3, "the lit name is bold");
    assert_eq!(fills(&s, ACCENT), [(0.0, 141.0, 3.0, 44.0)], "the lit bar alone");
    // the lit file's line is no message: its row says it
    assert!(!words(&s).iter().any(|w| w.0.starts_with("figures \u{b7}")));
    // the app counts the rows the body holds
    assert_eq!(a.list_room(), ((752.0 - 97.0) / 44.0) as u16);
}

#[test]
fn a_wide_window_keeps_a_files_words_beside_its_name() {
    let mut a = files();
    let s = scene(&mut a, 1920.0, 1080.0);
    // The longest name sets the column. The day stays beside it, even beyond the normal row width.
    let long = word(&s, "a-very-long-file-name-for-the-quarterly-research-summary-2026.txt");
    let count = word(&s, "2 items");
    assert_eq!(count.0, long.0 + 65.0 * M.cw + 16.0);
    assert_eq!(word(&s, "1 KB").0, count.0);
    let days: Vec<_> = words(&s).into_iter().filter(|w| w.0 == "today").collect();
    assert!(days.len() >= 3 && days.iter().all(|d| d.1 > count.0 && d.1 < count.0 + 160.0), "{days:?}");
    a.folder.as_mut().unwrap().2.rows[2].text = "short.txt".into();
    let short = scene(&mut a, 1920.0, 1080.0);
    assert!(word(&short, "2 items").0 < 24.0 + 640.0);
    assert!(word(&short, "today").0 + 5.0 * M.sw <= 24.0 + 640.0);
}

/// What a file shows only with "show previews" on (line 111), on the turned screen as on the wide one (cyan, v0.231):
/// the details beside the list drew its box there, empty or with the picture, whatever the setting.
#[test]
fn the_turned_screen_shows_a_files_picture_only_with_previews_on() {
    for (w, h) in [(1920.0, 1080.0), (1200.0, 1920.0)] {
        for previews in [false, true] {
            let mut a = files();
            a.cfg.previews = previews;
            (a.pane_fits, a.wide, a.wide3) = (scene::splits(&M, w), scene::wide(&M, w), scene::wide3(&M, w));
            (a.in_list, a.sel, a.list_keys) = (true, 3, true); // diagram.png
            a.files.pane = true;
            a.hint_key(HintKey::Actions);
            a.files.peek = Some(Peek {
                uri: "spark-shell://files/preview/diagram.png".into(),
                page: Some(spark_dialog::preview::Page {
                    picture: Some("/run/pages/diagram.png".into()),
                    facts: vec!["1 KB".into(), "today".into(), "640 \u{d7} 400".into()],
                    ..Default::default()
                }),
            });
            let s = scene(&mut a, w, h);
            assert_eq!(s.pictures.len(), usize::from(previews), "{w}x{h}, previews {previews}: {:?}", s.pictures);
        }
    }
}

/// A video's length is said once in its page (v0.174.1): its facts carry it, and the seconds its page counts gave it
/// again (video, 0:04, 1920 by 1080, 0:04).
#[test]
fn a_videos_length_is_said_once() {
    let mut a = files();
    (a.wide, a.pane_fits) = (true, true);
    (a.in_list, a.sel, a.list_keys) = (true, 3, true); // diagram.png, as a video's page here
    a.files_follow();
    a.files.peek = Some(Peek {
        uri: "spark-shell://files/preview/diagram.png".into(),
        page: Some(spark_dialog::preview::Page {
            picture: Some("/run/pages/diagram.png".into()),
            facts: vec!["0:04".into(), "1 KB".into(), "today".into(), "1920 \u{d7} 1080".into()],
            seconds: 4.0,
            ..Default::default()
        }),
    });
    let s = scene(&mut a, 1920.0, 1080.0);
    let lead = words(&s).into_iter().find(|w| w.3 == Size::Lead).expect("what it is");
    assert_eq!(lead.0.matches("0:04").count(), 1, "{}", lead.0);
}

/// A pick in a wide window keeps the frame (v0.174.1): the list at the left, the file about to be picked in large
/// type in the page, and at the right only what Enter does then, pick for a file and open for a folder; a click
/// on it picks. Before, the picker was a lone list with the rest of the screen empty.
#[test]
fn a_wide_window_picks_with_the_file_in_the_page_and_pick_beside_it() {
    let mut a = files();
    (a.wide, a.pane_fits) = (true, true);
    a.picking = Some(spark_dialog::app::Picking {
        back: View::Home,
        depth: 1,
        prov: 0,
        tool: "theme_wallpaper_picture".into(),
        types: vec!["png".into(), "mp4".into()],
        arguments: serde_json::Map::new(),
        step: None,
        field: String::new(),
        what: String::new(),
    });
    (a.in_list, a.sel, a.list_keys) = (true, 2, true); // diagram.png: the pick offers the folders and the kinds it takes
    a.files_follow();
    assert!(a.files.pane && a.files_details_beside(), "the page stands beside the list while picking");
    let s = scene(&mut a, 1920.0, 1080.0);
    let big: Vec<_> = words(&s).into_iter().filter(|w| w.3 == Size::Title).collect();
    assert_eq!(big.first().map(|w| w.0.as_str()), Some("diagram.png"), "the file in large type: {big:?}");
    let acts: Vec<String> = words(&s).into_iter().filter(|w| w.1 > 1500.0 && w.3 == Size::Main).map(|w| w.0).collect();
    assert_eq!(acts, vec!["pick".to_string()], "what Enter does, nothing else: {acts:?}");
    assert!(words(&s).iter().any(|w| w.0 == "Enter" && w.1 > 1700.0), "its key beside it");
    // a folder opens
    a.sel = 1; // figures
    let s = scene(&mut a, 1920.0, 1080.0);
    let acts: Vec<String> = words(&s).into_iter().filter(|w| w.1 > 1500.0 && w.3 == Size::Main).map(|w| w.0).collect();
    assert_eq!(acts, vec!["open".to_string()], "open goes into the folder");
    assert!(common::chevron_beside(&s, word(&s, "open").1), "the chevron stands at its end");
}

/// v0.160: a wide window shows the lit file beside the list at once, in large type: its name, one line of what it
/// is, its facts side by side, what it holds at the corner under them and what you do with it beside that, the
/// keys in small type with no box. Two panes keep the page as a third column where the window holds the three.
#[test]
fn a_wide_window_shows_the_lit_file_in_large_type_beside_the_list() {
    let mut a = files();
    (a.wide, a.pane_fits) = (true, true);
    (a.in_list, a.sel, a.list_keys) = (true, 3, true); // diagram.png
    a.files_follow();
    assert!(a.files.pane && a.files_pane_wide, "the details open by themselves");
    // what the file shows only with "show previews" on (#a6-home-redesign, line 111): off, nothing is asked for
    assert!(a.files.peek.is_none(), "previews off: no page asked for");
    a.cfg.previews = true;
    a.files_follow();
    assert!(a.files.peek.is_some(), "previews on: the page is asked for, as before");
    a.files.peek = Some(Peek {
        uri: "spark-shell://files/preview/diagram.png".into(),
        page: Some(spark_dialog::preview::Page {
            picture: Some("/run/pages/diagram.png".into()),
            facts: vec!["1 KB".into(), "today".into(), "640 \u{d7} 400".into()],
            ..Default::default()
        }),
    });
    let s = scene(&mut a, 1920.0, 1080.0);
    // the list keeps its column: the lit row's bar ends where it does, and no line stands between the two
    assert!(fills(&s, LIT).contains(&(0.0, 97.0 + 3.0 * 44.0, 696.0, 44.0)), "{:?}", fills(&s, LIT));
    assert!(!fills(&s, LIT).iter().any(|f| f.2 == 1.0 && f.3 > 100.0), "no line: {:?}", fills(&s, LIT));
    // the name at 72 pixels at the page's edge, what it is at 22 under it
    let big: Vec<_> = words(&s).into_iter().filter(|w| w.3 == Size::Title).collect();
    assert_eq!(big.len(), 1, "{big:?}");
    assert_eq!((big[0].0.as_str(), big[0].1, big[0].2), ("diagram.png", 792.0, 97.0 + 115.0 - M.big[2].1));
    let lead: Vec<_> = words(&s).into_iter().filter(|w| w.3 == Size::Lead).collect();
    assert_eq!((lead[0].0.as_str(), lead[0].1), ("picture \u{b7} 640 \u{d7} 400", 792.0), "{lead:?}");
    // its facts side by side, the word small over its value
    let size = words(&s).into_iter().find(|w| w.0 == "size").expect("the size's word");
    let value = words(&s).into_iter().find(|w| w.0 == "1 KB" && w.3 == Size::Main).expect("its value");
    assert_eq!((size.1, size.3, value.1), (792.0, Size::Small, 792.0));
    assert!(words(&s).iter().any(|w| w.0 == "modified" && w.2 == size.2 && w.1 > 792.0), "side by side");
    // the picture at the corner under them, never in the middle of a box, and no box behind it
    assert_eq!(s.pictures.len(), 1);
    let p = &s.pictures[0];
    assert!(p.corner && (p.x, p.y) == (792.0, 97.0 + 295.0), "{p:?}");
    assert!(!fills(&s, LIT).iter().any(|f| f.0 >= 780.0 && f.3 > 60.0), "no box: {:?}", fills(&s, LIT));
    // what you do with it stands beside that, in one place whatever the file; a key is small type in its box
    let open = words(&s).into_iter().find(|w| w.0 == "open" && w.3 == Size::Main).expect("open");
    assert_eq!(open.1, 780.0 + 736.0 + 12.0);
    assert!(fills(&s, LIT).iter().any(|f| f.3 == 21.0 && f.0 > 1500.0), "a box around a key");
    assert!(
        words(&s).iter().any(|w| w.0 == "F3" && w.3 == Size::Small && w.1 > 1700.0),
        "the key in small type"
    );
    // a name too long for 72 pixels steps down and has the page's whole width
    (a.in_list, a.sel) = (true, 2);
    a.files_follow();
    let s = scene(&mut a, 1920.0, 1080.0);
    let long: Vec<_> = words(&s).into_iter().filter(|w| w.3 == Size::Title3).map(|w| w.0).collect();
    assert!(long.len() > 1);
    assert_eq!(long.concat(), "a-very-long-file-name-for-the-quarterly-research-summary-2026.txt");
    // two panes: the page is a third column, 640 pixels, where the window holds the three
    a.files.other = Some(Pane {
        uri: folder_uri("/data/me/documents"),
        rows: spark_dialog::model::rows(&documents().to_string()),
        came_from: vec![View::Home],
        ..Pane::default()
    });
    a.files.other_side = Side::Right;
    a.files_follow();
    assert!(!a.files.pane, "two panes in a window that does not hold the three: no page");
    a.wide3 = true;
    a.files_follow();
    assert!(a.files.pane && a.files_details_beside());
    let s = scene(&mut a, 1920.0, 1080.0);
    assert!(
        fills(&s, LIT).iter().any(|f| f.0 == 0.0 && f.2 == 640.0 && f.3 == 44.0 + 24.0),
        "the long name takes two lines in a pane of 640: {:?}",
        fills(&s, LIT)
    );
    assert!(
        words(&s).iter().any(|w| w.3 == Size::Title3 && w.1 == 1280.0 + 24.0),
        "the page after the two panes"
    );
    assert!(
        words(&s).iter().any(|w| w.0 == "~/documents" && w.1 == 640.0 + 24.0),
        "the other pane in the middle"
    );
    // Esc goes back, never closes the page: it is part of the list in a wide window
    a.files.other = None;
    a.files_follow();
    a.escape();
    assert_eq!(a.view, View::Home);
}

#[test]
fn two_panes_of_files_stand_side_by_side_each_under_its_folder() {
    let mut a = files();
    a.files.other = Some(Pane {
        uri: folder_uri("/data/me/documents"),
        rows: spark_dialog::model::rows(&documents().to_string()),
        came_from: vec![View::Home],
        ..Pane::default()
    });
    a.files.other_side = Side::Right;
    (a.in_list, a.sel, a.list_keys) = (true, 1, true);
    let s = scene(&mut a, 600.0, 800.0);
    assert_eq!(kind(&a), Kind::Files);
    assert!(a.panes_drawn() && s.grid.is_none());
    // each pane under its folder: bright over the one that holds the keys, muted over the other
    assert_eq!(word(&s, "~/documents/research"), (48.0, 97.0 + 24.0 - M.sup, Size::Small, true));
    assert_eq!(word(&s, "~/documents"), (324.0, 97.0 + 24.0 - M.sup, Size::Small, false));
    // the rows 40 pixels under the frame's rule, in each pane the folder above, then its rows, no heading over them
    let dots: Vec<_> = words(&s).into_iter().filter(|w| w.0 == "..").collect();
    assert_eq!(dots.len(), 2);
    assert!(dots.iter().all(|w| w.2 == 137.0 + 28.0 - M.up) && dots[0].1 == 76.0 && dots[1].1 == 352.0);
    assert!(!words(&s).iter().any(|w| w.0 == "folders" && w.4), "no heading names the folders");
    // v0.169: what a row holds stands in its pane's column beside its name, one line
    let left = word(&s, "2 items");
    assert!(left.0 > 48.0 && left.0 < 300.0, "{left:?}");
    assert!(word(&s, "4 items").0 > 324.0, "the right pane's, in its own column");
    // the lit row's bar ends where its pane does; the other pane has none, and no line stands between the two
    assert!(fills(&s, LIT).contains(&(0.0, 137.0 + 44.0, 300.0, 44.0)), "{:?}", fills(&s, LIT));
    assert!(
        !fills(&s, LIT).iter().any(|f| f.2 == 1.0 && f.3 > 100.0),
        "no line between them: {:?}",
        fills(&s, LIT)
    );
    assert_eq!(fills(&s, LIT).iter().filter(|f| f.3 == 44.0).count(), 1);
    // a click: a row of this pane, a row of the other, the other pane off its rows
    assert_eq!(s.hit(150.0, 137.0 + 10.0), Some(&Target::Pick(0)));
    assert_eq!(s.hit(450.0, 137.0 + 44.0 + 10.0), Some(&Target::OtherRow(1)));
    assert_eq!(s.hit(450.0, 600.0), Some(&Target::OtherPane));
    // a press on it keeps it by its id: another row in its place when the button is let go is another
    let held = a.files_row_key(1, true);
    let mut moved = a.files.other.as_ref().unwrap().rows.clone().unwrap();
    moved.rows.remove(0);
    assert!(held.is_some() && a.files_row_key(0, true) != held);
    let kept = a.files.other.as_mut().unwrap().rows.replace(moved);
    assert!(a.files_row_key(1, true) != held && a.files_row_key(0, true) == held);
    a.files.other.as_mut().unwrap().rows = kept;
    // the place is counted among the rows drawn: with words typed in that pane, among the ones they match
    let ids = |a: &App| (0..9).map_while(|n| a.files_row_key(n, true)).collect::<Vec<_>>();
    let all = ids(&a);
    let View::Folder(p, _) = a.view.clone() else { panic!("files") };
    a.prompts.save(&View::Folder(p, folder_uri("/data/me/documents")), "letters");
    assert!(
        ids(&a).contains(&"files:dir:letters".to_string()) && !ids(&a).contains(&"files:dir:research".to_string()),
        "{:?} of {all:?}",
        ids(&a)
    );
    a.prompts.save(&View::Folder(p, folder_uri("/data/me/documents")), "");
    assert_eq!(s.hit(450.0, 110.0), Some(&Target::OtherPane), "its folder's name too");
    // the four places, select the third (line 103); Tab still goes to the other pane, unlisted
    assert_eq!(keys(&s), [HintKey::Escape, HintKey::Enter, HintKey::Select, HintKey::Actions]);
    a.tab(false);
    assert_eq!(a.files.other_side, Side::Left, "Tab: the right pane holds the keys");
    let s = scene(&mut a, 600.0, 800.0);
    assert!(word(&s, "~/documents").3 && !word(&s, "~/documents/research").3);
    assert_eq!(s.hit(150.0, 137.0 + 10.0), Some(&Target::OtherRow(0)), "the left pane is the other one now");
}

/// A file's actions open in the panel over the list (#a6-home-redesign, line 113): its name, one line of facts, what
/// you do with it, each with its key. Nothing is shown or asked for until Space, which shows what the file shows on
/// top of the panel; Space again hides it, and Esc leaves the list alone (line 110).
#[test]
fn a_files_actions_open_in_the_panel_and_what_it_shows_waits_for_view() {
    let mut a = files();
    (a.in_list, a.sel, a.list_keys) = (true, 3, true); // diagram.png
    common::picture(&a, 600.0, 834.0, "103-files-keys"); // the four places, select the third (lines 103 and 112)
    a.hint_key(HintKey::Actions);
    assert!(a.files_panel() && !a.files.pane, "F9: the panel, with the keys");
    common::picture(&a, 600.0, 834.0, "113-files-panel");
    assert!(a.in_list && a.sel == 0, "on its first action");
    a.files_follow();
    assert!(a.files.peek.is_none(), "nothing is asked for before F3");
    let s = scene(&mut a, 600.0, 800.0);
    assert!(s.pictures.is_empty());
    let names: Vec<_> = words(&s).into_iter().filter(|w| w.0 == "diagram.png").collect();
    assert!(names.iter().any(|w| w.1 >= 280.0 && w.4), "the name leads the panel, bold");
    assert!(names.iter().any(|w| w.1 < 280.0), "and stays whole in the list");
    // the header's key says the action's own word (W20): one key, one name
    assert!(words(&s).iter().filter(|w| w.0 == "view").count() >= 2, "the header and the action");
    assert!(!words(&s).iter().any(|w| w.0 == "preview"));
    word(&s, "rename");
    let (x, ..) = word(&s, "open");
    assert!(x >= 280.0, "open is in the panel");
    assert_eq!(s.hit(100.0, 141.0 + 10.0), Some(&Target::ListRow(1)), "a click on the list is the list's");
    // the path line keeps the folder and what it holds, as the list alone has them (line 114)
    word(&s, "research");
    word(&s, "4 items \u{b7} 12 KB");
    a.hint_key(HintKey::View);
    a.files_follow();
    assert_eq!(
        a.files.peek.as_ref().map(|p| p.uri.as_str()),
        Some("spark-shell://files/preview/diagram.png"),
        "F3 asks for what the file shows"
    );
    a.files.peek = Some(Peek {
        uri: "spark-shell://files/preview/diagram.png".into(),
        page: Some(spark_dialog::preview::Page {
            picture: Some("/run/pages/diagram.png".into()),
            ..Default::default()
        }),
    });
    let s = scene(&mut a, 600.0, 800.0);
    assert!(s.pictures.len() == 1 && s.pictures[0].x >= 280.0, "on top of the panel: {:?}", s.pictures);
    word(&s, "hide");
    a.hint_key(HintKey::View);
    assert!(scene(&mut a, 600.0, 800.0).pictures.is_empty(), "F3 again hides it");
    a.hint_key(HintKey::Escape);
    assert!(!a.files_panel() && !a.files.pane, "Esc: the list alone");
}

/// Line 134: in full screen a file's actions are a column of their own beside the list, with "show previews" off; with
/// it on, what the file shows is the middle column, the actions the third.
#[test]
fn in_full_screen_a_files_actions_are_a_column_and_a_preview_the_middle() {
    let mut a = files();
    (a.in_list, a.sel, a.list_keys) = (true, 3, true); // diagram.png
    let before = scene(&mut a, 1920.0, 1080.0);
    a.hint_key(HintKey::Actions);
    assert!(a.files_panel() && !a.files.pane, "previews off: F9 opens the panel");
    let s = scene(&mut a, 1920.0, 1080.0);
    let (x, ..) = word(&s, "open");
    assert!(x >= 640.0, "open is in the actions' column: {x}");
    assert!(
        fills(&s, ACCENT).iter().any(|f| f.0 == 640.0 && f.2 == 2.0),
        "the panel's edge is the list's right"
    );
    let list = |s: &Scene| -> Vec<(String, f64, f64)> {
        words(s)
            .into_iter()
            .filter(|w| w.1 < 640.0 && w.2 < 1000.0 && w.2 > 90.0)
            .map(|w| (w.0, w.1, w.2))
            .collect()
    };
    assert!(list(&s).iter().any(|w| w.0 == "diagram.png"), "the list stays whole beside it");
    // a long name is cut to the narrower column; none moves
    let names = |s: &Scene| list(s).into_iter().filter(|w| w.1 < 200.0).map(|w| (w.1, w.2)).collect::<Vec<_>>();
    assert_eq!(names(&before), names(&s), "no name of the list moves");
    // previews on: the list, what the lit file shows, then its actions
    a.hint_key(HintKey::Escape);
    a.files.pane = true;
    a.hint_key(HintKey::Actions);
    let s = scene(&mut a, 1920.0, 1080.0);
    let names: Vec<f64> = words(&s).into_iter().filter(|w| w.0 == "diagram.png").map(|w| w.1).collect();
    let (open, ..) = word(&s, "open");
    assert!(names.iter().any(|x| *x < 600.0), "the list first: {names:?}");
    assert!(names.iter().any(|x| *x > 600.0 && *x < open), "what it shows in the middle: {names:?} {open}");
}

/// Line 108: several files selected get the same panel, their count its title.
#[test]
fn several_files_selected_get_the_panel_with_their_count_as_its_title() {
    let mut a = files();
    (a.in_list, a.sel, a.list_keys) = (true, 2, true);
    for _ in 0..3 {
        a.hint_key(HintKey::Select);
    }
    a.hint_key(HintKey::Actions);
    assert!(a.files_panel(), "F9: the panel");
    let s = scene(&mut a, 600.0, 800.0);
    let title = words(&s).into_iter().find(|w| w.0.ends_with("selected")).expect("the count");
    assert!(title.0.starts_with('3') && title.1 >= 280.0 && title.4, "its count leads the panel: {title:?}");
    common::picture(&a, 600.0, 834.0, "108-files-selected");
}

#[test]
fn the_wheel_moves_the_lit_row_a_row_a_notch_and_the_list_follows() {
    // a list of files: a notch down lights the first row, the next ones move the bar, a notch up moves it back
    let mut a = files();
    a.wheel(1);
    assert!(a.in_list && a.sel == 0, "a notch down lights the first row");
    a.wheel(1);
    a.wheel(1);
    assert_eq!(a.sel, 2);
    a.wheel(-1);
    assert_eq!(a.sel, 1);
    let s = scene(&mut a, 600.0, 800.0);
    assert!(fills(&s, LIT).contains(&(0.0, 141.0, 600.0, 44.0)), "the bar is on the row the wheel chose");
    // a list longer than the window: the wheel walks to its last app, and the list has followed the bar there
    let mut long = apps();
    for _ in 0..40 {
        long.wheel(1);
    }
    let s = scene(&mut long, 600.0, 500.0);
    let list = &s.lists[0];
    assert!(list.at.off > 0.0, "the list scrolled with its lit row: {:?}", list.at);
    let lit: Vec<_> = fills(&s, LIT).into_iter().filter(|f| f.0 == 0.0 && f.2 == 600.0 && f.3 > 30.0).collect();
    assert_eq!(lit.len(), 1, "one lit row: {lit:?}");
    assert!(
        lit[0].1 >= list.y && lit[0].1 + lit[0].3 <= list.y + list.h,
        "and it is in view: {lit:?} in {list:?}"
    );
    let _ = std::fs::remove_dir_all(long.apps.path.parent().unwrap());
    // an app's details are rows in the layout in pixels: the wheel moves their lit row too, and keeps one lit
    let mut d = apps();
    d.down();
    d.down();
    assert!(d.apps_details());
    let (serial, _) = d.apps.pending.clone().expect("its facts are asked for");
    d.apps
        .receive(
            serial,
            json!({"id": "foot.desktop", "version": "1.28.0_1", "installed": "XBPS / System", "source": "XBPS", "fields": []}),
        )
        .unwrap();
    assert!(d.in_list && d.sel == 0);
    d.wheel(1);
    assert!(d.in_list && d.sel == 1, "the next row of the details: lit {} in_list {}", d.sel, d.in_list);
    d.wheel(-1);
    assert!(d.in_list && d.sel == 0);
    let _ = std::fs::remove_dir_all(d.apps.path.parent().unwrap());
}

#[test]
fn the_view_of_a_file_names_it_where_you_are() {
    let mut a = files();
    (a.in_list, a.sel, a.list_keys) = (true, 3, true); // diagram.png
    let rows = a.folder.as_ref().unwrap().2.clone();
    a.preview = spark_dialog::preview::Preview::new(0, &rows.title, &rows.rows, "files:file:diagram.png");
    assert!(a.preview.is_some());
    a.came_from.push(a.view.clone());
    a.view = View::Preview;
    assert_eq!(kind(&a), Kind::Grid, "the view keeps its grid rows");
    let s = scene(&mut a, 600.0, 800.0);
    // home, the view, the file's folder, then the file's own name: the last is where you are
    let (x, y, size, _) = word(&s, "diagram.png");
    assert_eq!((y, size), (82.0 - M.sup, Size::Small));
    let (fx, ..) = word(&s, "~/documents/research");
    assert!(fx < x, "the folder stands before its file");
    assert_eq!(s.hit(fx + 4.0, 78.0), Some(&Target::Up), "the folder goes up to its list");
    // while its page is on its way the progress indicator says so at the top right, the name before the moving bar
    a.preview.as_mut().unwrap().asked = std::time::Instant::now() - std::time::Duration::from_secs(2);
    assert_eq!(a.view_wait().as_deref(), Some("loading diagram.png"));
    let s = scene(&mut a, 600.0, 800.0);
    let (lx, ly, size, _) = word(&s, "loading diagram.png");
    assert_eq!((ly, size), (4.0, Size::Small), "on the top row, over the line");
    let bar = words(&s).into_iter().find(|w| w.2 == ly && w.1 > lx).expect("the bar after the name");
    assert!(
        bar.1 > lx + M.sw * spark_dialog::scrub::cells("loading diagram.png") as f64,
        "the bar after the words: {bar:?}"
    );
    assert!(
        !words(&s).iter().any(|w| w.0.contains("loading") && w.2 > 700.0),
        "the message's line says results alone"
    );
    // a name too long for the line is cut in its middle: its type stays
    a.preview = spark_dialog::preview::Preview::new(
        0,
        &rows.title,
        &rows.rows,
        "files:file:a-very-long-file-name-for-the-quarterly-research-summary-2026.txt",
    );
    let s = scene(&mut a, 600.0, 800.0);
    let long = words(&s).into_iter().find(|w| w.0.starts_with("a-very-long")).expect("the long name");
    assert!(long.0.contains('\u{2026}') && long.0.ends_with("2026.txt"), "{}", long.0);
    assert!(long.1 + long.0.chars().count() as f64 * M.sw <= 576.0, "inside the frame");
}

#[cfg(target_os = "linux")] // the painter is Linux's alone (src/lib.rs): elsewhere the dialog runs in a terminal
#[test]
fn the_scenes_are_painted_with_cairo_and_pango() {
    use spark_dialog::paint::{png, Font, Lib};
    let Ok(lib) = Lib::open() else {
        eprintln!("  NOTICE: cairo or pango is not here -- the painter is not exercised");
        return;
    };
    let face = std::env::var("DIALOG_FONT").unwrap_or_else(|_| "monospace 12".into());
    let Some(font) = Font::new(&lib, &face, 1.0) else {
        eprintln!("  NOTICE: no font {face:?} here -- the painter is not exercised");
        return;
    };
    let m = Metrics {
        cw: font.cell.w,
        ch: font.cell.h,
        up: font.ascent.0,
        sw: font.small_cell.w,
        sh: font.small_cell.h,
        sup: font.ascent.1,
        big: font.big_cells,
    };
    assert!(m.sw < m.cw && m.sup < m.up, "the smaller face is smaller: {m:?}");
    let dir = std::env::var("NATIVE_PNG").unwrap_or_else(|_| std::env::temp_dir().to_string_lossy().into_owned());
    let (w, h) = (60.0 * m.cw, 40.0 * m.ch);
    let mut shots: Vec<(&str, App)> = vec![("scene-home", home()), ("scene-apps", apps())];
    let mut lit = apps();
    lit.down();
    lit.down();
    lit.down();
    shots.push(("scene-apps-lit", lit));
    let mut split = apps();
    split.down();
    split.down();
    split.down();
    split.apps_details();
    let (serial, _) = split.apps.pending.clone().unwrap();
    split
        .apps
        .receive(
            serial,
            json!({"id": "foot.desktop", "version": "1.28.0_1", "installed": "XBPS / System", "source": "XBPS", "fields": []}),
        )
        .unwrap();
    shots.push(("scene-apps-details", split));
    let mut help = home();
    help.view = View::Help;
    help.came_from.push(View::Home);
    (help.in_list, help.sel) = (false, 0);
    shots.push(("scene-help", help));
    // files: the list with a row lit, a file's details beside it with its first lines, two panes
    let mut list = files();
    (list.in_list, list.sel, list.list_keys) = (true, 3, true);
    shots.push(("scene-files", list));
    let mut details = files();
    (details.in_list, details.sel, details.list_keys) = (true, 4, true);
    details.hint_key(HintKey::Actions);
    details.files.peek = Some(Peek {
        uri: "spark-shell://files/preview/field-notes.pdf".into(),
        page: Some(spark_dialog::preview::Page {
            lines: vec!["FIELD NOTES".into(), "research / 01".into()],
            ..Default::default()
        }),
    });
    shots.push(("scene-files-details", details));
    let mut panes = files();
    panes.files.other = Some(Pane {
        uri: folder_uri("/data/me/documents"),
        rows: spark_dialog::model::rows(&documents().to_string()),
        came_from: vec![View::Home],
        ..Pane::default()
    });
    (panes.in_list, panes.sel, panes.list_keys) = (true, 2, true);
    shots.push(("scene-files-panes", panes));
    // the keypad a finger's tap brings over the apps and their pictures
    let mut pad = apps();
    pad.finger = true;
    pad.focus_prompt();
    shots.push(("scene-apps-keypad", pad));
    // a file's page on its way: the progress indicator at the top right, the wait's name before the bar
    let mut wait = files();
    (wait.in_list, wait.sel, wait.list_keys) = (true, 3, true);
    let rows = wait.folder.as_ref().unwrap().2.clone();
    wait.preview = spark_dialog::preview::Preview::new(0, &rows.title, &rows.rows, "files:file:diagram.png");
    wait.came_from.push(wait.view.clone());
    wait.view = View::Preview;
    wait.preview.as_mut().unwrap().asked = std::time::Instant::now() - std::time::Duration::from_secs(2);
    wait.frame = 3;
    shots.push(("scene-progress", wait));
    for (name, mut a) in shots {
        a.size = size(&a, &m, w, h);
        let s = build(&a, &nord(), &m, w, h, &[]);
        let mut steps = vec![Step::Fill {
            x: 0.0,
            y: 0.0,
            w,
            h,
            color: [0x3d, 0x43, 0x4f],
        }];
        steps.extend(s.steps);
        steps.extend(s.over);
        let path = format!("{dir}/{name}.png");
        assert!(png(&lib, &font, w as i32, h as i32, &steps, &path), "{path} written");
        if std::env::var("NATIVE_PNG").is_err() {
            let _ = std::fs::remove_file(&path);
        }
        if a.view == View::Apps {
            let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
        }
    }
    font.free(&lib);
}

#[test]
fn theme_list_stays_still_and_the_viewer_never_applies() {
    use spark_dialog::app::HintKey;
    use spark_dialog::files::Peek;
    use spark_dialog::preview;
    let mut a = home();
    let mut theme = Provider::new("theme");
    theme.ready = true;
    a.providers = vec![theme];
    let gallery = "spark-shell://theme/rows/gallery";
    let uri = "spark-shell://theme/preview/nord";
    let poster = "/tmp/theme-wallpaper.png";
    let row = json!({"id":"theme:entry:nord","text":"nord","children":format!("{gallery}/nord"),"page":uri,"chip":["#282828","#eeeeee","#88c0d0"]});
    let rows = json!({"title":"Theme gallery","rows":[row,{"id":"theme:entry:harbor","text":"harbor","children":format!("{gallery}/harbor"),"page":"spark-shell://theme/preview/harbor"}]});
    a.view = View::Folder(0, gallery.into());
    a.folder = Some((0, gallery.into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    a.in_list = true;
    let pg = preview::page(uri, &json!({"title":"nord","picture":poster,"facts":["fjord"]}).to_string()).unwrap();
    a.files.peek = Some(Peek {
        uri: uri.into(),
        page: Some(pg),
    });
    for enabled in [false, true] {
        a.cfg.previews = enabled;
        a.list_keys = true;
        a.sel = 0;
        for width in [480., 1060., 1920.] {
            a.files_follow();
            let before = scene(&mut a, width, 800.);
            assert!(before.pictures.is_empty(), "{:?}", before.pictures);
            let list = before.lists.first().unwrap();
            let (y, scroll) = (list.y, list.at.off);
            a.down();
            let after = scene(&mut a, width, 800.);
            assert!(after.pictures.is_empty());
            assert_eq!((after.lists[0].y, after.lists[0].at.off), (y, scroll));
            assert_eq!(a.sel, 1);
            a.up();
        }
    }
    a.sel = 1;
    a.scroll = 1;
    a.hint_key(HintKey::View);
    assert_eq!(a.view, View::Preview);
    a.hint_key(HintKey::Escape);
    assert_eq!(a.view, View::Folder(0, gallery.into()));
    assert_eq!((a.sel, a.scroll, a.in_list, a.list_keys), (1, 1, true, true));
    // The work's own page still displays its centered poster.
    let work = format!("{gallery}/nord");
    let details = json!({"title":"nord","rows":[{"id":"theme:apply:nord","text":"apply","page":uri}]});
    a.view = View::Folder(0, work.clone());
    a.folder = Some((0, work, spark_dialog::model::rows(&details.to_string()).unwrap()));
    a.sel = 0;
    a.scroll = 0;
    a.files.peek = Some(Peek {
        uri: uri.into(),
        page: Some(preview::page(uri, &json!({"title":"nord","picture":poster,"facts":["fjord"]}).to_string()).unwrap()),
    });
    a.cfg.previews = true;
    for width in [480.0, 1060.0, 1920.0] {
        let s = scene(&mut a, width, 800.0);
        if width == 1920. {
            let p = &s.pictures[0];
            assert!(p.x >= width * 0.25 && p.x + p.w <= width * 0.80 && p.w > 600., "{p:?}");
        }
        let picture = s.pictures.first().unwrap();
        assert_eq!(picture.file, poster);
        assert!(picture.h > 60.0 && picture.w > 200.0);
        assert_eq!(s.hit(picture.x + 4.0, picture.y + 4.0), Some(&Target::Key(HintKey::View)));
        assert!(words(&s).iter().any(|w| w.0 == "fjord"));
    }
    a.view = View::Folder(0, gallery.into());
    a.folder = Some((0, gallery.into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    a.sel = 0;
    a.hint_key(HintKey::View);
    assert_eq!(a.view, View::Preview);
    a.enter();
    assert_eq!(a.view, View::Folder(0, gallery.into()));
    assert!(!a.under_way());
    a.folder = Some((0, gallery.into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    a.sel = 1;
    a.hint_key(HintKey::Open);
    // F4 opens no palette from the gallery: the terminal palette is a row of the work's page (group five)
    assert_eq!(a.view, View::Folder(0, gallery.into()));
    assert!(!a.under_way());
}

#[test]
fn a_works_compositions_are_looked_at_large_and_never_applied() {
    use spark_dialog::app::HintKey;
    use spark_dialog::files::Peek;
    use spark_dialog::preview;
    let mut a = home();
    let mut theme = Provider::new("theme");
    theme.ready = true;
    a.providers = vec![theme];
    let folder = "spark-shell://theme/rows/gallery/nord/art";
    let portrait = "spark-shell://theme/preview/nord/portrait";
    let chip = json!(["#2e3440", "#d8dee9", "#88c0d0"]);
    let rows = json!({"title":"Compositions","state":"nord","rows":[
        {"id":"theme:art:landscape","text":"one screen","columns":["landscape"],"page":"spark-shell://theme/preview/nord","chip":chip},
        {"id":"theme:art:portrait","text":"turned screen","columns":["the art fitted"],"page":portrait,"chip":chip}]});
    a.view = View::Folder(0, folder.into());
    a.folder = Some((0, folder.into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    a.in_list = true;
    a.sel = 1;
    let pg = preview::page(
        portrait,
        &json!({"title":"nord","picture":"/tmp/nord-portrait.png","facts":["the art fitted, never cropped"]}).to_string(),
    )
    .unwrap();
    a.files.peek = Some(Peek {
        uri: portrait.into(),
        page: Some(pg),
    });
    let s = scene(&mut a, 1060.0, 800.0);
    assert_eq!(
        s.pictures.first().map(|p| p.file.as_str()),
        Some("/tmp/nord-portrait.png"),
        "the lit composition is the poster"
    );
    assert!(
        words(&s).iter().any(|w| w.0.trim() == "view"),
        "Enter looks, it never applies: view, F3's word (group five, the words file)"
    );
    assert!(!words(&s).iter().any(|w| w.0.trim() == "apply"));
    a.hint_key(HintKey::Open);
    assert_eq!(
        a.view,
        View::Folder(0, folder.into()),
        "F4 opens nothing here: the palette is a row of the work's page (group five)"
    );
    a.view = View::Folder(0, folder.into());
    a.folder = Some((0, folder.into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    a.sel = 1;
    a.enter();
    assert_eq!(a.view, View::Preview);
    a.enter();
    assert_eq!(a.view, View::Folder(0, folder.into()));
    assert!(!a.under_way(), "looking at a composition calls no tool");
}

/// Home, apps, files and workspaces at every size the layout takes, with names a person's files and screens have: no
/// words and no click stand past the window's edges. (v0.162 shipped a heading that did.)
#[test]
fn no_words_and_no_hit_leave_the_window_at_any_size() {
    let long = "a-very-long-name-for-the-quarterly-research-summary-of-the-team-2026-final-final.txt";
    let workspaces = || {
        let mut a = home();
        let mut p = Provider::new("window");
        p.ready = true;
        p.rows = spark_dialog::model::rows(
            &json!({"title": "window", "state": "2 windows", "rows": [
                {"id": "window:focus 11", "sign": "opens", "text": long, "group": "workspace 1 \u{27e8}1\u{27e9} \u{b7} photo editing and the quarterly research \u{b7} this one \u{b7} DELL U2723QE of the long desk",
                 "columns": [long], "children": null, "tool": {"name": "window_focus", "arguments": {"name": "11"}}, "more": []},
                {"id": "window:focus 12", "sign": "opens", "text": "\u{56db}\u{534a}\u{671f}\u{7814}\u{7a76}\u{5831}\u{544a}\u{306e}\u{9577}\u{3044}\u{540d}\u{524d}\u{306e}\u{30d5}\u{30a1}\u{30a4}\u{30eb}", "group": "workspace 10 \u{27e8}10\u{27e9} \u{b7} ASUS PA278CGV turned", "columns": ["docs"], "children": null,
                 "tool": {"name": "window_focus", "arguments": {"name": "12"}}, "more": []}
            ]})
            .to_string(),
        )
        .unwrap();
        a.providers = vec![p];
        assert!(a.go_to("window"));
        a
    };
    let places: [(&str, &dyn Fn() -> App); 4] = [("home", &home), ("apps", &apps), ("files", &files), ("workspaces", &workspaces)];
    let adv = |size| match size {
        Size::Main => M.cw,
        Size::Small => M.sw,
        Size::Head => M.big[0].0,
        Size::Lead => M.big[1].0,
        Size::Title => M.big[2].0,
        Size::Title2 => M.big[3].0,
        Size::Title3 => M.big[4].0,
    };
    let mut left = Vec::new();
    for (name, make) in places {
        for w in [400.0, 480.0, 600.0, 720.0, 900.0, 1200.0, 1280.0, 1600.0, 1920.0, 2560.0] {
            for h in [480.0, 600.0, 800.0, 1080.0, 1440.0, 1920.0] {
                if !spark_dialog::scene::fits(&M, w, h) {
                    continue;
                }
                let mut a = make();
                let s = scene(&mut a, w, h);
                for (text, x, y, size, _) in words(&s) {
                    let right = x + spark_dialog::scrub::cells(&text) as f64 * adv(size);
                    let tall = if size == Size::Small { M.sh } else { M.ch };
                    if x < 0.0 || right > w + 1.0 || y < -1.0 || y + tall > h + 1.0 {
                        left.push(format!("{name} {w}x{h}: {text:?} from {x} to {right}, at {y}"));
                    }
                }
                for hit in &s.hits {
                    if hit.x < -1.0 || hit.x + hit.w > w + 1.0 || hit.y < -1.0 || hit.y + hit.h > h + 1.0 {
                        left.push(format!("{name} {w}x{h}: a hit for {:?} at {},{} {}x{}", hit.target, hit.x, hit.y, hit.w, hit.h));
                    }
                }
            }
        }
    }
    assert!(left.is_empty(), "{} outside the window:\n{}", left.len(), left[..left.len().min(12)].join("\n"));
}

/// v0.174: the ground of the list and of the actions in a wide window, half a step from the window's to the lit row's.
const PANEL: [u8; 3] = [0x45, 0x4b, 0x57];

/// Notes: a place's row and its own page.
fn notes() -> App {
    let mut a = home();
    let mut p = Provider::new("notes");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &json!({"title": "notes", "rows": [
            {"id": "notes:new", "sign": "blank", "text": "new note", "tool": {"name": "notes_new", "arguments": {}}},
            {"id": "notes:open trip.md", "sign": "blank", "text": "Trip to Lisbon", "columns": ["yesterday"], "end": true,
             "tool": {"name": "notes_open", "arguments": {"name": "trip.md"}, "said": "open"},
             "more": [{"name": "notes_rename", "arguments": {"name": "trip.md"}, "said": "rename"}, {"name": "notes_trash", "arguments": {"name": "trip.md"}, "said": "trash"}],
             "page": "spark-shell://notes/page/trip"}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![p];
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    a.wide = true;
    a.files.peek = Some(Peek {
        uri: "spark-shell://notes/page/trip".into(),
        page: Some(spark_dialog::preview::Page {
            title: "trip.md".into(),
            facts: vec!["97 B".into(), "yesterday".into()],
            lines: vec![
                "Trip to Lisbon".into(),
                "".into(),
                "Flights on 12 March.".into(),
                "To see".into(),
                "the tram 28".into(),
            ],
            bold: vec![0, 3],
            ..Default::default()
        }),
    });
    a
}

/// A place in full screen (#a6-home-redesign, lines 126 and 134): home's places on the panel's ground, the place's
/// list, then the lit row's page in the third column: its name small, its facts side by side, what it holds, then its
/// actions, each a click away. A place shows its first row's page before a row is lit, never an empty column.
#[test]
fn a_place_in_full_screen_is_home_its_list_and_the_lit_rows_page_and_actions() {
    let mut a = notes();
    (a.in_list, a.sel) = (false, 0);
    assert_eq!(kind(&a), Kind::Place);
    let s = scene(&mut a, 1920.0, 1080.0);
    let grounds = fills(&s, PANEL);
    assert!(grounds.iter().any(|f| f.0 == 0.0 && f.1 == 97.0 && f.2 == 696.0), "home's ground: {grounds:?}");
    // nothing lit: the page of the first row that has one
    assert!(!word(&s, "Trip to Lisbon").3, "nothing lit: the list row is not bold");
    let large: Vec<_> = words(&s).into_iter().filter(|w| w.3 == Size::Title).map(|w| w.0).collect();
    assert_eq!(large, ["notes"], "the place's name alone in large type (rule B 10)");
    let name = words(&s)
        .into_iter()
        .find(|w| w.0 == "Trip to Lisbon" && w.1 > 1480.0)
        .expect("its name in the third column");
    assert_eq!(name.3, Size::Small, "small, in the accent");
    let size = words(&s).into_iter().find(|w| w.0 == "size").expect("its size");
    assert!(words(&s).iter().any(|w| w.0 == "modified" && w.2 == size.2), "its facts side by side");
    let flights = words(&s).into_iter().find(|w| w.0 == "Flights on 12 March.").expect("the note's text");
    assert!(flights.1 > 1480.0 && flights.3 == Size::Main);
    assert!(heading(&s, "To see").0 > 1480.0);
    // its actions: its tool on Enter, its page on F3, its steps
    for (act, key) in [("open", "Enter"), ("view", "F3"), ("rename", "F2")] {
        let w = words(&s).into_iter().find(|w| w.0 == act && w.1 > 1480.0).unwrap_or_else(|| panic!("{act}"));
        assert!(
            words(&s)
                .iter()
                .any(|k| k.0 == key && k.3 == Size::Small && k.2 > w.2 - 4.0 && k.2 < w.2 + 8.0 && k.1 > w.1),
            "{key}"
        );
    }
    let trash = words(&s).into_iter().find(|w| w.0 == "trash" && w.1 > 1480.0).expect("trash");
    assert_eq!(s.hit(trash.1 + 4.0, trash.2 + 8.0), Some(&Target::Act(2)), "the step after the tool and rename");
    let view = words(&s).into_iter().find(|w| w.0 == "view" && w.1 > 1480.0).unwrap();
    assert_eq!(s.hit(view.1 + 4.0, view.2 + 8.0), Some(&Target::Key(HintKey::View)));
    // the window made narrow: the list alone, as it was
    let narrow = scene(&mut a, 600.0, 800.0);
    assert!(fills(&narrow, PANEL).is_empty() && !words(&narrow).iter().any(|w| w.3 == Size::Title));
}

/// v0.176.3: a note's page in a wide window is its facts and its own lines, never the model's description of the
/// tool that opens it; a line that shares words with that description stays. New note says what it makes.
#[test]
fn a_notes_page_is_its_own_lines_not_its_tools_description() {
    let mut a = notes();
    a.providers[0].tools = spark_dialog::model::tools(&json!({"tools": [
        {"name": "notes_open", "title": "notes open NAME", "description": "Only open a note in the editor; this does not append or save supplied text.",
         "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
        {"name": "notes_new", "title": "notes new", "description": "Open a blank note in the editor for the person to write. No supplied text is saved.",
         "inputSchema": {"type": "object", "properties": {}}}]}));
    if let Some(Peek { page: Some(pg), .. }) = a.files.peek.as_mut() {
        pg.lines.push("in the editor".into());
    }
    (a.in_list, a.sel) = (true, 1);
    let s = scene(&mut a, 1920.0, 1080.0);
    let said: Vec<String> = words(&s).into_iter().map(|t| t.0).collect();
    assert!(said.iter().any(|t| t == "in the editor"), "the note's own line stays: {said:?}");
    assert!(!said.iter().any(|t| t.contains("supplied text")), "no model text on a note's page: {said:?}");
    a.sel = 0;
    let s = scene(&mut a, 1920.0, 1080.0);
    let said: Vec<String> = words(&s).into_iter().map(|t| t.0).collect();
    assert!(said.iter().any(|t| t == "a blank note, in the editor"), "new note says what it makes: {said:?}");
    assert!(!said.iter().any(|t| t.contains("person to write")), "no model text for new note: {said:?}");
}

/// v0.174.2: what an asked value's empty line says stops before the controls at its end, cut where it is longer: a
/// note's "text to append; spaces and line breaks are preserved" ran under attach and talk.
#[test]
fn the_empty_lines_words_stop_before_its_controls() {
    let mut a = notes();
    a.cfg.talk = true;
    a.talk = spark_dialog::app::Talk::Click;
    a.providers[0].tools = spark_dialog::model::tools(&json!({"tools": [{"name": "notes_append", "title": "notes append NAME TEXT",
        "description": "Add text at the end of a note.", "inputSchema": {"type": "object", "properties": {
            "name": {"type": "string"}, "text": {"type": "string", "description": "Text to append; spaces and line breaks are preserved"}}, "required": ["name", "text"]}}]}));
    let call = spark_dialog::model::Call {
        name: "notes_append".into(),
        arguments: serde_json::Map::new(),
        ask: vec!["text".into()],
        said: None,
        pick: None,
        value: None,
        children: None,
        key: None,
    };
    a.mode = spark_dialog::app::Mode::Ask {
        step: spark_dialog::app::Step {
            contract: None,
            prov: 0,
            call,
            who: spark_dialog::app::Who::Person,
            line: String::new(),
            typed: false,
        },
        field: "text".into(),
        masked: false,
    };
    a.wide = false;
    let s = scene(&mut a, 600.0, 828.0);
    let talk = words(&s).into_iter().find(|w| w.0 == "talk").expect("talk at the line's end");
    // the line's words are drawn a symbol a cell
    let line: Vec<(f64, String)> = s
        .steps
        .iter()
        .filter_map(|st| match st {
            Step::Symbol { x, y, text, .. } if *y < 60.0 && *x > 40.0 => Some((*x, text.clone())),
            _ => None,
        })
        .collect();
    let end = line.iter().map(|(x, _)| x + M.cw).fold(0.0, f64::max);
    assert!(!line.is_empty() && end <= talk.1, "the words end at {end}, talk starts at {}", talk.1);
    assert!(line.iter().any(|(_, t)| t == "\u{2026}"), "cut, with an ellipsis");
}

/// v0.174: a step of the actions beside a page runs as the row's own steps do: the second is the row's first more.
#[test]
fn an_action_beside_the_page_runs_the_lit_rows_step() {
    let mut a = notes();
    a.down();
    a.down();
    assert!(a.in_list && a.sel == 1);
    a.act_step(1);
    assert_eq!(a.view, View::Section(0), "back at the list once the step is asked for");
    assert!(
        a.reply.is_some() || a.under_way() || !matches!(a.mode, spark_dialog::app::Mode::Normal),
        "the step is asked for: {:?} {:?}",
        a.mode,
        a.reply.as_ref().map(|r| &r.text)
    );
    assert!(a.in_list && a.sel == 1, "on the row it is for");
}

/// v0.174: power's page of a step names each window it closes; in full screen it is the third column, and its tool's
/// description is not said there (line 157).
#[test]
fn powers_page_names_the_windows_a_step_closes() {
    let mut a = home();
    let mut power = Provider::new("power");
    power.ready = true;
    power.title = "up 2 days".into();
    power.tools = spark_dialog::model::tools(&json!({"tools": [
        {"name": "power_lock", "description": "Lock the screen."},
        {"name": "power_shutdown", "description": "Shut down the computer. Everything open closes and it turns off."}
    ]}));
    power.rows = spark_dialog::model::rows(
        &json!({"title": "power", "rows": [
            {"id": "power:lock", "sign": "blank", "text": "lock", "group": "session", "key": "Super+Escape", "tool": {"name": "power_lock", "arguments": {}}},
            {"id": "power:shutdown", "sign": "blank", "text": "shut down", "group": "system", "columns": ["closes 2 windows: firefox, foot"], "key": "F12", "tool": {"name": "power_shutdown", "arguments": {}}}
        ]})
        .to_string(),
    )
    .unwrap();
    let mut window = Provider::new("window");
    window.ready = true;
    window.rows = spark_dialog::model::rows(
        &json!({"title": "window", "rows": [
            {"id": "window:focus 1", "sign": "opens", "text": "firefox", "group": "workspace 1 \u{b7} this one \u{b7} DP-1", "columns": ["the news"], "tool": {"name": "window_focus", "arguments": {"name": "1"}}},
            {"id": "window:focus 2", "sign": "opens", "text": "foot", "group": "workspace 2 \u{b7} DP-1", "columns": ["~/src"], "tool": {"name": "window_focus", "arguments": {"name": "2"}}}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![power, window];
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    (a.in_list, a.sel) = (true, 1);
    let s = scene(&mut a, 1920.0, 1080.0);
    // full screen's third column (line 126); the tool's description is the model's, never said there (lines 131, 157)
    assert!(
        !words(&s)
            .iter()
            .any(|w| w.0.contains("Everything open closes") || w.0.contains("Shut the machine down")),
        "{:?}",
        words(&s).iter().filter(|w| w.1 > 696.0).collect::<Vec<_>>()
    );
    let col = heading(&s, "closes").0;
    assert!(col > 1240.0, "{col}");
    for (name, title) in [("firefox", "the news"), ("foot", "~/src")] {
        assert!(words(&s).iter().any(|w| w.0 == name && w.1 == col && w.3 == Size::Main), "{name}");
        word(&s, title);
    }
    word(&s, "2 closed");
    word(&s, "up 2 days");
}

/// v0.182: power's groups are session and system, as KDE names them; F11 lights restart and F12 shut down, and each asks
/// first, as Enter on the row does.
#[test]
fn f11_and_f12_light_restart_and_shut_down_and_each_asks_first() {
    let mut a = home();
    let mut power = Provider::new("power");
    power.ready = true;
    power.tools = spark_dialog::model::tools(&json!({"tools": [
        {"name": "power_lock", "annotations": {"readOnlyHint": false, "destructiveHint": false}},
        {"name": "power_logout", "annotations": {"readOnlyHint": false, "destructiveHint": true}},
        {"name": "power_restart", "annotations": {"readOnlyHint": false, "destructiveHint": true}},
        {"name": "power_shutdown", "annotations": {"readOnlyHint": false, "destructiveHint": true}}
    ]}));
    power.rows = spark_dialog::model::rows(
        &json!({"title": "power", "rows": [
            {"id": "power:lock", "sign": "blank", "text": "lock", "group": "session", "key": "Super+Escape", "tool": {"name": "power_lock", "arguments": {}}},
            {"id": "power:logout", "sign": "blank", "text": "log out", "group": "session", "key": "Super+Shift+e", "tool": {"name": "power_logout", "arguments": {}}},
            {"id": "power:restart", "sign": "blank", "text": "restart", "group": "system", "key": "F11", "tool": {"name": "power_restart", "arguments": {}}},
            {"id": "power:shutdown", "sign": "blank", "text": "shut down", "group": "system", "key": "F12", "tool": {"name": "power_shutdown", "arguments": {}}}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![power];
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    for (key, verb) in [("F11", "restart"), ("F12", "shut down")] {
        (a.in_list, a.sel) = (false, 0);
        assert!(a.function_key(key), "{key} is a row's key here");
        assert!(matches!(a.mode, spark_dialog::app::Mode::Confirm(_)), "{key} asks first: {:?}", a.mode);
        assert_eq!(a.question_verb(), verb, "{key} asks of its row");
        a.escape();
        assert!(matches!(a.mode, spark_dialog::app::Mode::Normal), "Esc keeps working");
    }
    assert!(!a.function_key("F10"), "a key no row has does nothing");
    // the keys stand at the rows' ends, the groups named as KDE names them
    let s = scene(&mut a, 600.0, 834.0);
    for w in ["session", "system", "log out", "shut down", "F11", "F12", "Super+Shift+e"] {
        word(&s, w);
    }
}

/// v0.182: a window's actions say capture this window with the key the desktop binds to it.
#[test]
fn a_windows_capture_step_names_its_key() {
    let mut a = home();
    let mut window = Provider::new("window");
    window.ready = true;
    window.tools = spark_dialog::model::tools(&json!({"tools": [
        {"name": "window_focus", "annotations": {"readOnlyHint": false, "destructiveHint": false}},
        {"name": "window_capture", "annotations": {"readOnlyHint": false, "destructiveHint": false}},
        {"name": "window_close", "annotations": {"readOnlyHint": false, "destructiveHint": true}}
    ]}));
    window.rows = spark_dialog::model::rows(
        &json!({"title": "window", "rows": [
            {"id": "window:focus 1", "sign": "opens", "text": "firefox", "group": "workspace 1 \u{b7} this one", "columns": ["the news"],
             "tool": {"name": "window_focus", "arguments": {"name": "1"}},
             "more": [{"name": "window_capture", "arguments": {"what": "window", "name": "1"}, "said": "capture this window", "key": "Super+Print"},
                      {"name": "window_close", "arguments": {"name": "1"}, "said": "close"}]}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![window];
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    (a.in_list, a.sel) = (true, 0);
    let s = scene(&mut a, 1920.0, 1080.0);
    let (x, y, ..) = word(&s, "capture this window");
    let (kx, ky, ..) = word(&s, "Super+Print");
    assert!(kx > x && (ky - y).abs() < 8.0, "the key on its step's line: {x},{y} and {kx},{ky}");
}

/// v0.174: the workspaces place's page is a map of the screens with their windows, the lit one in the accent, the
/// workspace in use named so.
#[test]
fn the_workspaces_page_is_a_map_of_the_screens_and_their_windows() {
    let mut a = home();
    let mut window = Provider::new("window");
    window.ready = true;
    window.rows = spark_dialog::model::rows(
        &json!({"title": "window", "rows": [
            {"id": "window:focus 1", "sign": "opens", "text": "firefox", "group": "workspace 1 \u{b7} this one \u{b7} DP-1", "columns": ["the news"], "tool": {"name": "window_focus", "arguments": {"name": "1"}}, "page": "spark-shell://window/page/1"},
            {"id": "window:focus 2", "sign": "opens", "text": "foot", "group": "workspace 1 \u{b7} this one \u{b7} DP-1", "columns": ["~/src"], "tool": {"name": "window_focus", "arguments": {"name": "2"}}},
            {"id": "window:focus 3", "sign": "opens", "text": "mpv", "group": "workspace 4 \u{b7} HDMI-A-1", "columns": ["film"], "tool": {"name": "window_focus", "arguments": {"name": "3"}}}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![window];
    assert!(a.go_to("window"));
    a.wide = true;
    (a.in_list, a.sel) = (true, 1);
    let s = scene(&mut a, 1920.0, 1080.0);
    let col = heading(&s, "your screens").0;
    assert!(col > 1240.0, "the map in full screen's third column (line 126): {col}");
    for screen in ["DP-1", "HDMI-A-1"] {
        assert!(
            words(&s).iter().any(|w| w.0 == screen && w.1 == col && w.4),
            "{screen} named over its workspaces"
        );
    }
    word(&s, "workspace 1 \u{b7} this one");
    word(&s, "workspace 4");
    // the window lit, framed in the accent in the map
    let lit = words(&s)
        .into_iter()
        .find(|w| w.0 == "foot" && w.1 > col && w.3 == Size::Small)
        .expect("foot in the map");
    assert!(lit.4, "the lit window's name bold");
    assert!(
        fills(&s, ACCENT).iter().any(|f| f.0 < lit.1 && f.0 + f.2 > lit.1 && f.3 == 2.0),
        "framed in the accent"
    );
}

/// v0.174 (his note): a theme's picture on its way shows the dialog's own bar in its box, never words.
#[test]
fn a_picture_on_its_way_shows_the_bar_never_words() {
    let parse = |value: serde_json::Value| spark_dialog::model::rows(&value.to_string()).unwrap();
    let mut a = home();
    let mut theme = Provider::new("theme");
    theme.ready = true;
    theme.rows = parse(json!({"title":"theme","rows":[
        {"id":"theme:gallery:open","text":"The Gallery","children":"spark-shell://theme/rows/gallery","page":"spark-shell://theme/preview/nord","columns":["nord"],"chip":["#2e3440","#d8dee9","#88c0d0"]}
    ]}));
    a.providers = vec![theme];
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    a.files.peek = Some(Peek {
        uri: "spark-shell://theme/preview/nord".into(),
        page: None,
    });
    // A late thumbnail must not open the preview on the Theme list.
    let root = scene(&mut a, 600., 830.);
    let bar = spark_dialog::progress::bar(spark_dialog::progress::Work::Read, &a.glyphs, a.frame);
    assert!(!words(&root).iter().any(|t| t.0 == bar));
    let uri = "spark-shell://theme/rows/gallery/nord";
    a.view = View::Folder(0, uri.into());
    a.folder = Some((
        0,
        uri.into(),
        parse(json!({"title":"Nord","rows":[
            {"id":"theme:apply:nord","text":"apply","page":"spark-shell://theme/preview/nord"}
        ]})),
    ));
    for (w, h) in [(600.0, 830.0), (1920.0, 1080.0)] {
        let s = scene(&mut a, w, h);
        assert!(!words(&s).iter().any(|t| t.0.contains("Loading")), "{w}: no words while it comes");
        let bar = spark_dialog::progress::bar(spark_dialog::progress::Work::Read, &a.glyphs, a.frame);
        assert!(words(&s).iter().any(|t| t.0 == bar), "{w}: the bar in its box");
    }
    a.files.peek_asked = Some((0, 7, "spark-shell://theme/preview/nord".into()));
    assert!(a.page_coming(), "the frames go on while it comes");
}

/// Sheet 2: a drawn icon on the lit row stands at 3 to 1 on its bar. Rose Pine Dawn's accent alone stands at about
/// 2.7 on its lit row (PANEL_HI: its ground 18 % toward its text), so the icon takes the accent toward the text;
/// nord's accent stands as it is.
#[test]
fn a_drawn_icon_on_the_lit_row_stands_at_3_to_1_even_on_dawn() {
    use spark_dialog::picker::contrast;
    use spark_dialog::scene::lit_accent;
    let (accent, ink, lit) = ([0x90, 0x7a, 0xa9], [0x57, 0x52, 0x79], [0xdc, 0xd6, 0xd8]);
    assert!(contrast(accent, lit) < 300, "{}", contrast(accent, lit));
    let c = lit_accent(accent, ink, lit);
    assert!(contrast(c, lit) >= 300 && c != ink, "{c:?} at {}", contrast(c, lit));
    assert_eq!(lit_accent(ACCENT, [0xd8, 0xde, 0xe9], LIT), ACCENT);
}

/// The keypad's keys and its panel in a scene, by their targets.
fn pad_hits(s: &Scene) -> (Vec<spark_dialog::scene::Hit>, Vec<spark_dialog::scene::Hit>) {
    let keys = s.hits.iter().filter(|h| matches!(h.target, Target::Pad(_))).cloned().collect();
    let air = s.hits.iter().filter(|h| h.target == Target::PadAir).cloned().collect();
    (keys, air)
}

#[test]
fn a_finger_on_the_request_line_brings_the_keypad_and_a_click_does_not() {
    use spark_dialog::keypad::Press;
    let mut a = home();
    a.finger = false;
    a.focus_prompt();
    assert!(!a.keypad_up(), "a mouse comes with a keyboard: a click on the line brings no keypad");
    assert!(pad_hits(&scene(&mut a, 600.0, 800.0)).0.is_empty());
    a.finger = true;
    a.focus_prompt();
    assert!(a.keypad_up(), "a finger's tap on the line brings it");
    let s = scene(&mut a, 600.0, 800.0);
    let (keys, air) = pad_hits(&s);
    assert!(keys.len() > 20 && air.len() == 1, "the keys, and the panel under them");
    // painted last, over the pictures and a place's grid rows the window paints after the frame's steps
    let over_words: Vec<String> = s
        .over
        .iter()
        .filter_map(|st| if let Step::Text { text, .. } = st { Some(text.clone()) } else { None })
        .collect();
    assert!(
        over_words.iter().any(|t| t == "enter") && !words(&s).iter().any(|t| t.0 == "enter"),
        "the keypad's steps stand apart, to be painted last"
    );
    // a press between two keys is the keypad's, never the row hidden under it
    let (k1, k2) = (&keys[0], keys.iter().find(|k| k.y == keys[0].y && k.x > keys[0].x).unwrap());
    let gap = ((k1.x + k1.w + k2.x) / 2.0, k1.y + k1.h / 2.0);
    assert!(gap.0 >= k1.x + k1.w && gap.0 < k2.x, "the keys stand apart");
    assert_eq!(s.hit(gap.0, gap.1), Some(&Target::PadAir));
    for c in "wi".chars() {
        a.pad_press(Press::Char(c));
    }
    assert_eq!(a.input, "wi", "the keys type on the line");
    a.keypad_settle();
    assert!(a.keypad_up(), "typing keeps it: what the words find is on the same line ({:?})", a.view);
    a.pad_press(Press::Delete);
    assert_eq!(a.input, "w");
    a.keypad_away();
    assert!(!a.keypad_up(), "a press off the keypad and the line takes it away");
    a.focus_prompt();
    assert!(a.keypad_up(), "and a tap brings it back");
    for c in "zzqx".chars() {
        a.pad_press(Press::Char(c));
    }
    let view = a.view.clone();
    a.pad_press(Press::Enter);
    assert!(
        a.keypad_up() && a.view == view,
        "a request refused keeps the words, the page and the keypad: {:?}",
        a.reply
    );
    a.set_draft("apps");
    a.pad_press(Press::Enter);
    assert_ne!(a.view, view, "the row the words find opens its page");
    assert!(!a.keypad_up(), "a request taken takes it away, so the page it opens is read");
    a.view = view;
    // another page, opened by a key, the bar or a provider: away
    a.focus_prompt();
    a.view = View::Apps;
    a.keypad_settle();
    a.view = View::Home;
    assert!(!a.keypad_up(), "a page opened takes it away, and coming back does not bring it");
    // a question that came and went between two frames: the request line starts without it
    a.focus_prompt();
    a.mode = spark_dialog::app::Mode::Listening;
    a.keypad_settle();
    a.mode = spark_dialog::app::Mode::Normal;
    assert!(!a.keypad_up(), "the microphone came and went: no keypad back");
}

#[test]
fn in_the_narrowest_window_every_key_of_the_keypad_is_inside_it() {
    let mut a = home();
    a.finger = true;
    a.focus_prompt();
    let w = spark_dialog::app::MIN_WIDTH as f64 * M.cw;
    let s = scene(&mut a, w, 800.0);
    let (keys, _) = pad_hits(&s);
    assert!(!keys.is_empty());
    assert!(
        keys.iter().all(|k| k.x >= 0.0 && k.x + k.w <= w),
        "every key within {w} px: {:?}",
        keys.iter().map(|k| k.x + k.w).fold(0.0, f64::max)
    );
    // each label fits its key, smaller as it is
    let boxes: Vec<(f64, f64)> = s
        .over
        .iter()
        .filter_map(|st| if let Step::Fill { x, w, .. } = st { Some((*x, *w)) } else { None })
        .skip(1)
        .collect();
    let labels: Vec<(f64, String, Size)> = s
        .over
        .iter()
        .filter_map(|st| {
            if let Step::Text { x, text, size, .. } = st {
                Some((*x, text.clone(), *size))
            } else {
                None
            }
        })
        .collect();
    assert_eq!(boxes.len(), labels.len(), "a label on each key");
    for ((bx, bw), (tx, text, size)) in boxes.iter().zip(&labels) {
        let cw = if *size == Size::Small { M.sw } else { M.cw };
        assert!(
            *tx >= bx - 0.5 && tx + text.chars().count() as f64 * cw <= bx + bw + 0.5,
            "{text} inside its key"
        );
    }
}

#[test]
fn each_question_starts_without_the_keypad_a_secret_on_a_click_too() {
    use spark_dialog::app::{Mode, Step, Who};
    use spark_dialog::keypad::Layer;
    let pair = |kind: &str| Mode::Pair {
        prov: 0,
        id: json!(1),
        message: "pair the keyboard".into(),
        kind: kind.into(),
    };
    let mut a = home();
    a.mode = pair("passkey");
    a.finger = false;
    a.focus_prompt();
    assert!(
        a.keypad_up(),
        "a passkey is a secret: a click brings the keypad, as a keylogger never reads a click"
    );
    assert_eq!(a.keypad.layer, Layer::Numbers, "its digits first");
    a.mode = Mode::Normal;
    assert!(!a.keypad_up(), "the question ended: the request line starts without it");
    a.mode = pair("display");
    a.finger = true;
    a.focus_prompt();
    assert!(!a.keypad_up(), "a code shown to compare takes nothing typed");
    a.finger = false;
    a.mode = pair("confirm");
    a.focus_prompt();
    assert!(!a.keypad_up(), "a typed yes is no secret: a click brings nothing");
    a.finger = true;
    a.focus_prompt();
    assert!(a.keypad_up() && a.keypad.layer == Layer::Lower, "a finger's tap brings the letters");
    let step = Step {
        contract: None,
        prov: 0,
        call: spark_dialog::model::call(&json!({"name": "storage_connect", "arguments": {}})).unwrap(),
        who: Who::Person,
        line: "connect to server".into(),
        typed: false,
    };
    a.mode = Mode::Ask {
        step: step.clone(),
        field: "address".into(),
        masked: false,
    };
    assert!(!a.keypad_up(), "another question starts without it");
    a.focus_prompt();
    assert!(a.keypad_up(), "an address is typed with a finger alone");
    a.keypad_away();
    a.picker = Some(spark_dialog::picker::Picker::new([0x88, 0xc0, 0xd0], None, vec![]));
    a.focus_prompt();
    assert!(!a.keypad_up(), "a color is picked on its strips, which the keypad would cover");
    a.picker = None;
    a.mode = Mode::Ask {
        step,
        field: "user".into(),
        masked: false,
    };
    assert!(!a.keypad_up(), "the next field starts without it");
    a.mode = Mode::Elicit {
        prov: 0,
        id: json!(2),
        message: "a name".into(),
        fields: vec![("name".into(), "string".into())],
        answers: Default::default(),
        at: 0,
    };
    a.focus_prompt();
    assert!(a.keypad_up(), "a provider's question too");
    for mode in [Mode::Listening, Mode::Apply("gemma".into())] {
        a.mode = mode;
        a.focus_prompt();
        assert!(!a.keypad_up(), "the microphone and a model to apply take no typing: {:?}", a.mode);
    }
}

#[test]
fn over_the_key_bar_in_a_short_window_a_press_is_the_keypads() {
    let mut a = apps();
    a.finger = true;
    a.focus_prompt();
    let s = scene(&mut a, 600.0, 400.0);
    let panel = s.hits.iter().find(|h| h.target == Target::PadAir).expect("the keypad is up").clone();
    let under: Vec<_> = s
        .hits
        .iter()
        .filter(|h| !matches!(h.target, Target::Pad(_) | Target::PadAir))
        .filter(|h| h.x < panel.x + panel.w && h.x + h.w > panel.x && h.y < panel.y + panel.h && h.y + h.h > panel.y)
        .filter(|h| matches!(h.target, Target::Key(_)))
        .cloned()
        .collect();
    assert!(!under.is_empty(), "in 400 px the key bar stands under the keypad's panel");
    for h in under {
        let (x0, x1) = (h.x.max(panel.x), (h.x + h.w).min(panel.x + panel.w));
        let (y0, y1) = (h.y.max(panel.y), (h.y + h.h).min(panel.y + panel.h));
        let at = s.hit((x0 + x1) / 2.0, (y0 + y1) / 2.0);
        assert!(
            matches!(at, Some(Target::Pad(_) | Target::PadAir)),
            "{:?} under the keypad takes no press: {:?}",
            h.target,
            at
        );
    }
}

#[test]
fn homes_mark_is_a_target_of_a_fingertip_that_goes_home_and_on_home_clears_the_search() {
    // the owner, 2026-12-13: the three bars beside the search field go to home's first page from any page; there they
    // clear the search and put the list at its top. The mark keeps its drawing and its place; the target is at least
    // 36 px each way (the way back's), short of the text the line holds
    let mut a = home();
    let s = scene(&mut a, 600.0, 800.0);
    let marks = drawn(&s, "menu");
    assert_eq!(marks.len(), 1, "one mark: {marks:?}");
    let (x, y, side, _) = marks[0];
    let (cx, cy) = (x + side / 2.0, y + side / 2.0);
    assert_eq!(s.hit(cx, cy), Some(&Target::Mark), "the mark itself");
    let across = (0..120).filter(|i| s.hit(*i as f64, cy) == Some(&Target::Mark)).count();
    let down = (0..200).filter(|i| s.hit(cx, *i as f64) == Some(&Target::Mark)).count();
    assert!(across >= 36 && down >= 36, "36 px each way at least: {across} by {down}");
    assert_eq!(s.hit(48.0 + 2.0, cy), Some(&Target::Prompt), "the line's text is still the line's");
    // on home's first page: the search cleared, the list at its top
    a.input = "no".into();
    a.cursor = 2;
    a.in_list = true;
    a.sel = 2;
    a.mark_home();
    assert_eq!((a.input.as_str(), a.in_list, a.sel, a.view == View::Home), ("", false, 0, true));
    // from a page below home: home's first page, as the location line's home goes
    let mut b = apps();
    assert!(b.view != View::Home);
    b.mark_home();
    assert!(b.view == View::Home, "from Apps: home");
    let s = scene(&mut b, 600.0, 800.0);
    assert_eq!(
        drawn(&s, "menu").iter().map(|m| (m.0, m.1)).collect::<Vec<_>>(),
        vec![(x, y)],
        "the mark in its place, unchanged"
    );
}

/// One size (#a5-home-consistency): no row and no other target is under a finger's 44 pixels, at any text size, in a
/// narrow window, at the tablet's size and in a wide one. A row cut by the list's edge is the list's scroll, not a size.
#[test]
fn no_target_is_under_a_fingers_size() {
    type Make = fn() -> App;
    let pages: [(&str, Make); 11] = [
        ("home", home),
        ("apps", apps),
        ("app details", || {
            let mut a = apps();
            a.down();
            a.right();
            a
        }),
        ("files", files),
        ("a file's actions", || {
            let mut a = files();
            (a.in_list, a.sel) = (true, 3);
            a.hint_key(HintKey::Actions);
            assert!(matches!(a.files.page, spark_dialog::files::Page::Actions(_)), "its actions are open");
            a
        }),
        ("notes", notes),
        ("found", || {
            let mut a = files();
            a.view = View::Found(spark_dialog::app::Found::Files, "read".into());
            a
        }),
        ("models", || {
            let mut a = home();
            a.view = View::Models;
            a.models = vec![("small".into(), "serving".into()), ("large".into(), "-".into())];
            a
        }),
        ("talk", || {
            let mut a = home();
            a.view = View::Talk;
            a
        }),
        ("a question", || {
            let mut a = files();
            a.mode = spark_dialog::app::Mode::Confirm(spark_dialog::app::Step {
                contract: None,
                prov: 0,
                call: spark_dialog::model::Call {
                    name: "files_empty".into(),
                    arguments: serde_json::Map::new(),
                    ask: vec![],
                    said: None,
                    pick: None,
                    value: None,
                    children: None,
                    key: None,
                },
                who: spark_dialog::app::Who::Person,
                line: "empty the trash".into(),
                typed: false,
            });
            a
        }),
        ("connections", || {
            let mut a = files();
            a.view = View::Connections;
            a
        }),
    ];
    let mut small = std::collections::BTreeSet::new();
    for points in [10.0, 13.0, 18.0] {
        let m = common::at_points(points);
        for (w, h) in [(700.0, 900.0), (1280.0, 800.0), (1920.0, 1080.0)] {
            for (name, make) in &pages {
                let mut a = make();
                assert_ne!(kind(&a), Kind::Grid, "{name} is drawn as rows");
                // the window's own words on its width, as main.rs sets them before each frame
                (a.pane_fits, a.wide, a.wide3) = (scene::splits(&m, w), scene::wide(&m, w), scene::wide3(&m, w));
                a.size = size(&a, &m, w, h);
                let s = build(&a, &nord(), &m, w, h, &[]);
                small.extend(common::under_a_finger(&s).into_iter().map(|t| format!("{name} at {points}: {t}")));
            }
        }
    }
    assert!(small.is_empty(), "{small:#?}");
}

/// A click on the search line is never the menu's: the mark's target ends where the line's text starts, at every text
/// size (at 10 points 44 px from the window's edge would reach past it).
#[test]
fn the_menus_mark_ends_where_the_search_lines_text_starts() {
    for points in [8.0, 10.0, 12.0, 13.0, 18.0, 24.0] {
        let m = common::at_points(points);
        for (w, h) in [(700.0, 900.0), (1920.0, 1080.0)] {
            let mut a = home();
            a.size = size(&a, &m, w, h);
            let s = build(&a, &nord(), &m, w, h, &[]);
            // the cursor stands on the empty line's first cell
            let (x, y) = s
                .steps
                .iter()
                .find_map(|st| match st {
                    Step::Fill { x, y, w, h, .. } if *w == m.cw && *h == m.ch => Some((*x, *y)),
                    _ => None,
                })
                .expect("the cursor");
            assert_eq!(
                s.hit(x, y + m.ch / 2.0),
                Some(&Target::Prompt),
                "{points}: the text's first pixel is the line's"
            );
            assert_eq!(s.hit(x - 1.0, y + m.ch / 2.0), Some(&Target::Mark), "{points}: the one before it is the menu's");
        }
    }
}

/// A row's actions open in the panel over the list's values in a window (#a6-home-redesign, line 104), and as the
/// third column in full screen (line 134); each key in its box, the row still lit in the list, and a click on the list
/// going back to it.
#[test]
fn a_rows_actions_open_in_the_panel_or_beside_their_list_with_the_keys_in_boxes() {
    let m = common::at_points(12.0);
    let made = |w: f64, h: f64| {
        let mut a = home();
        let mut layout = Provider::new("layout");
        layout.ready = true;
        let one = |name: &str| {
            json!({"id": format!("layout:{name}"), "sign": "opens", "text": name, "columns": ["foot"], "tool": {"name": "layout_open", "arguments": {"name": name}, "said": "open"},
                "more": [{"name": "layout_rename", "arguments": {"name": name}, "said": "rename"}, {"name": "layout_delete", "arguments": {"name": name}, "said": "remove", "key": "F8"}]})
        };
        layout.rows = spark_dialog::model::rows(&json!({"title": "layout", "rows": [one("reading"), one("writing")]}).to_string()).unwrap();
        a.providers = vec![layout];
        a.pixels = true;
        a.view = View::Section(0);
        a.came_from = vec![View::Home];
        (a.pane_fits, a.wide, a.wide3) = (scene::splits(&m, w), scene::wide(&m, w), scene::wide3(&m, w));
        a.size = size(&a, &m, w, h);
        (a.in_list, a.sel) = (true, 1);
        a.hint_key(HintKey::Actions);
        a
    };
    for (w, h, panel) in [(480.0, 700.0, true), (1000.0, 700.0, true), (1920.0, 1080.0, true)] {
        let mut a = made(w, h);
        assert_eq!(a.panel().is_some(), panel, "{w}: the panel");
        assert_eq!(a.view == View::Steps(0), !panel, "{w}: no list of steps");
        let s = build(&a, &nord(), &m, w, h, &[]);
        let said = words(&s);
        assert!(said.iter().any(|t| t.0 == "reading"), "{w}: the other row of the list");
        // open, rename and remove: one under the other, each key on its line in a box
        for (step, key) in [("open", "Enter"), ("rename", "F2"), ("remove", "F8")] {
            let at = said.iter().find(|t| t.0 == step && t.3 == Size::Main).unwrap_or_else(|| panic!("{w}: {step}"));
            let k = said
                .iter()
                .find(|t| t.0 == key && (t.2 - at.2).abs() < 8.0)
                .unwrap_or_else(|| panic!("{w}: {key} on {step}'s line"));
            let boxed = |f: &(f64, f64, f64, f64)| f.3 == m.px(21.0) && f.0 < k.1 && f.0 + f.2 > k.1 && f.1 < k.2 && f.1 + f.3 > k.2;
            assert!(
                s.steps.iter().any(|st| matches!(st, Step::Fill { x, y, w, h, .. } if boxed(&(*x, *y, *w, *h)))),
                "{w}: {key} in a box"
            );
        }
        if panel {
            // the list keeps its row lit, and a click on another row lights it and the panel goes
            assert!(s.hits.iter().any(|t| t.target == Target::Pick(0)), "{w}: the list takes a click");
            a.clicked(0, std::time::Instant::now());
            assert!(a.panel().is_none(), "{w}: a click on the list goes back to it");
        } else {
            assert!(s.hits.iter().any(|t| t.target == Target::ListRow(0)), "{w}: the list takes a click");
            a.files_list_row(0, std::time::Instant::now());
            assert_eq!(a.view, View::Section(0), "{w}: a click on the list goes back to it");
        }
    }
}

/// In the wide settings list, an option on the lit setting's page is chosen by a click on it, and the list stays; a
/// click elsewhere on the page opens the setting, as it did.
#[test]
fn an_option_beside_the_settings_list_is_a_click_away() {
    let m = common::at_points(12.0);
    let (w, h) = (1920.0, 1080.0);
    let mut a = home();
    let mut pad = Provider::new("touchpad");
    pad.ready = true;
    let set = |to: &str| json!({"name": "touchpad_tap", "arguments": {"state": to}});
    pad.tools = spark_dialog::model::tools(
        &json!({"tools": [{"name": "touchpad_tap", "annotations": {"readOnlyHint": false, "destructiveHint": false},
        "inputSchema": {"type": "object", "properties": {"state": {"type": "string", "enum": ["on", "off"]}}, "required": ["state"]}}]}),
    );
    pad.rows = spark_dialog::model::rows(
        &json!({"title": "touchpad", "rows": [{"id": "touchpad:row:tap-to-click", "sign": "blank", "text": "tap to click",
        "switch": {"on": true, "turn_on": set("on"), "turn_off": set("off")}}]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![pad];
    a.pixels = true;
    a.view = View::Dest(spark_dialog::app::SETTINGS_DEST);
    a.came_from = vec![View::Home];
    (a.pane_fits, a.wide, a.wide3) = (true, true, true);
    a.size = size(&a, &m, w, h);
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Setting(i) if spark_dialog::app::SETTINGS[*i].0 == "keyboard"))
        .expect("the setting");
    (a.in_list, a.sel) = (true, at);
    let s = build(&a, &nord(), &m, w, h, &[]);
    // a click on an on switch is the side it turns to: 0, off (line 046: off then on)
    let off = s.hits.iter().find(|t| matches!(t.target, Target::Option(_, 0))).expect("off, beside the list");
    let Some(Target::Option(n, k)) = s.hit(off.x + off.w / 2.0, off.y + off.h / 2.0).cloned() else {
        panic!("a click on off is the option's")
    };
    a.option_at(n, k);
    assert!(!a.providers[0].rows.rows[0].switch.as_ref().unwrap().on, "the switch is off");
    assert_eq!(
        (a.view.clone(), a.sel),
        (View::Dest(spark_dialog::app::SETTINGS_DEST), at),
        "the list stays, its setting lit"
    );
    assert!(
        matches!(s.hit(1600.0, 900.0), Some(Target::Pick(i)) if *i == at),
        "elsewhere the page opens the setting"
    );
}

/// What the settings are set to stands in one column, whatever group a setting is in: a long name, as "notifications", moved its group's alone.
#[test]
fn the_settings_values_stand_in_one_column() {
    for (points, w, h) in [(12.0, 1000.0, 1400.0), (12.0, 1920.0, 1400.0), (18.0, 1000.0, 2000.0), (18.0, 1920.0, 2000.0)] {
        let m = common::at_points(points);
        let mut a = home();
        a.providers = ["output", "wifi", "keyboard", "notifications"]
            .iter()
            .map(|label| {
                let mut p = Provider::new(label);
                p.ready = true;
                p.title = format!("{label} state");
                p
            })
            .collect();
        a.pixels = true;
        a.view = View::Dest(spark_dialog::app::SETTINGS_DEST);
        a.came_from = vec![View::Home];
        (a.pane_fits, a.wide, a.wide3) = (w > 1500.0, w > 1500.0, w > 1500.0);
        a.size = size(&a, &m, w, h);
        let s = build(&a, &nord(), &m, w, h, &[]);
        let at: Vec<f64> = ["output state", "wifi state", "keyboard state", "notifications state"]
            .iter()
            .map(|said| words(&s).iter().find(|x| x.0 == *said).unwrap_or_else(|| panic!("{said} at {w}")).1)
            .collect();
        assert!(at.iter().all(|x| *x == at[0]), "one column at {points} points, {w} wide: {at:?}");
    }
}

/// On the sound page the mute switch starts its name where the outputs and the level's rows start theirs, past the room
/// the check keeps.
#[test]
fn a_switch_among_checked_rows_starts_with_them() {
    let m = common::at_points(12.0);
    let mut a = home();
    let mut p = Provider::new("output");
    p.ready = true;
    let call = |name: &str| json!({"name": name, "arguments": {}});
    p.rows = spark_dialog::model::rows(
        &json!({"title": "sound", "rows": [
        {"id": "output:use:1", "sign": "blank", "text": "speakers", "tool": call("output_use")},
        {"id": "output:show:2", "sign": "check", "text": "screen"},
        {"id": "output:switch:mute", "sign": "blank", "text": "mute", "switch": {"on": false, "turn_on": call("output_mute"), "turn_off": call("output_unmute")}},
        {"id": "output:louder", "sign": "blank", "text": "louder", "tool": call("output_adjust")}]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![p];
    a.pixels = true;
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    for (w, h) in [(700.0, 900.0), (1920.0, 1080.0)] {
        (a.pane_fits, a.wide, a.wide3) = (w > 1500.0, w > 1500.0, w > 1500.0);
        a.size = size(&a, &m, w, h);
        let s = build(&a, &nord(), &m, w, h, &[]);
        let x = |name: &str| words(&s).iter().find(|x| x.0 == name).unwrap_or_else(|| panic!("{name} at {w}")).1;
        assert_eq!([x("speakers"), x("mute"), x("louder")], [x("screen"); 3], "one edge at {w}");
    }
}

/// On home's search the key row says for Enter what the panel beside the list says: a switch's turn on and turn off, an
/// action's own word; a value row, which Enter does not change, has no Enter in either.
#[test]
fn the_key_row_says_what_enter_does_to_the_found_row() {
    let call = |name: &str, said: Option<&str>| json!({"name": name, "arguments": {}, "said": said});
    let switch = |on: bool| json!({"on": on, "turn_on": call("notifications_dnd", None), "turn_off": call("notifications_dnd", None)});
    for (row, word) in [
        (
            json!({"id": "n:a", "sign": "blank", "text": "quokka", "switch": switch(false)}),
            Some("turn on"),
        ),
        (
            json!({"id": "n:a", "sign": "blank", "text": "quokka", "switch": switch(true)}),
            Some("turn off"),
        ),
        (
            json!({"id": "n:a", "sign": "blank", "text": "quokka", "tool": call("notifications_restore", Some("show again"))}),
            Some("show again"),
        ),
        (
            json!({"id": "n:a", "sign": "blank", "text": "quokka", "step": {"values": [{"shown": "1", "sent": "1"}, {"shown": "2", "sent": "2"}], "at": 0,
            "set": call("notifications_keep", None), "key": "to", "words": ["less", "more"]}}),
            None,
        ),
    ] {
        let m = common::at_points(12.0);
        let mut a = home();
        let mut p = Provider::new("notifications");
        p.ready = true;
        p.rows = spark_dialog::model::rows(&json!({"title": "notifications", "rows": [row]}).to_string()).unwrap();
        a.providers = vec![p];
        a.pixels = true;
        (a.pane_fits, a.wide, a.wide3) = (true, true, true);
        a.size = size(&a, &m, 1920.0, 1080.0);
        for c in "quokka".chars() {
            a.typed(c);
        }
        a.in_list = true;
        assert_eq!(a.picks().get(a.sel), Some(&Item::Row(0, 0)), "the row is found and lit");
        let hint = a.hint();
        let said = hint.iter().position(|(t, key)| *key && t == "Enter").map(|i| hint[i - 1].0.trim().to_string());
        assert_eq!(said.as_deref(), word, "the key row");
        let s = build(&a, &nord(), &m, 1920.0, 1080.0, &[]);
        let twice = words(&s).iter().filter(|w| Some(w.0.trim()) == word).count();
        assert_eq!(twice, if word.is_some() { 2 } else { 0 }, "{word:?} in the panel and in the key row");
    }
}

/// A section opened alone, its rows given, in the window.
fn section_of(label: &str, rows: serde_json::Value) -> App {
    let m = common::at_points(12.0);
    let mut a = home();
    let mut p = Provider::new(label);
    p.ready = true;
    p.rows = spark_dialog::model::rows(&json!({"title": label, "rows": rows}).to_string()).unwrap();
    a.providers = vec![p];
    a.pixels = true;
    a.view = View::Section(0);
    a.size = size(&a, &m, 600.0, 760.0);
    a
}

/// The key row offers F9 where the lit row has actions, and nowhere else: on a row of none its chip keeps its place,
/// dimmed, and a click on it does nothing.
#[test]
fn the_actions_key_is_offered_only_where_the_lit_row_has_actions() {
    let m = common::at_points(12.0);
    let call = |name: &str| json!({"name": name, "arguments": {}});
    let mut a = section_of(
        "bar",
        json!([{"id": "bar:row:show", "sign": "blank", "text": "motion", "switch": {"on": true, "turn_on": call("bar_motion"), "turn_off": call("bar_motion")}},
            {"id": "bar:row:module", "sign": "blank", "text": "clock", "tool": call("bar_show"), "more": [call("bar_settings")]}]),
    );
    for (sel, offered) in [(0, false), (1, true)] {
        (a.in_list, a.sel) = (true, sel);
        let s = build(&a, &nord(), &m, 600.0, 760.0, &[]);
        assert!(words(&s).iter().any(|w| w.0 == "F9"), "the chip keeps its place");
        assert_eq!(s.hits.iter().any(|h| h.target == Target::Key(HintKey::Actions)), offered, "row {sel}");
        a.hint_key(HintKey::Actions);
        assert_eq!(a.panel().is_some(), offered, "F9 does what the key row says, row {sel}");
    }
}

/// Esc has two names: back where it comes to what was there before, close where it closes the dialog; an app's page and
/// a list by one category are back, and apps opened by name is close.
#[test]
fn esc_is_back_or_close_and_nothing_else() {
    let said = |a: &App| a.hint()[0].0.trim().to_string();
    let mut a = apps();
    a.came_from = vec![];
    assert_eq!(said(&a), "Close", "apps opened by name");
    a.came_from = vec![View::Home];
    assert_eq!(said(&a), "Back");
    a.came_from = vec![];
    let shown = a.apps.visible("");
    let category = a.apps.category_of(shown[0]).to_lowercase();
    a.apps_heading(&category);
    assert_eq!(said(&a), "Back", "one category, all of them behind it");
    a.escape();
    assert_eq!(said(&a), "Close", "Esc did what it said");
}

/// Where a value has its row to itself it is said whole, with its list's arrow after it.
#[test]
fn a_value_alone_on_its_row_is_whole() {
    let m = common::at_points(12.0);
    let a = section_of(
        "accounts",
        json!([{"id": "accounts:ai", "sign": "blank", "text": "AI access", "step": {"values": [{"shown": "off", "sent": "off"}, {"shown": "read only", "sent": "read"},
            {"shown": "acts with your approval", "sent": "act"}], "at": 2, "set": {"name": "accounts_ai", "arguments": {}}, "key": "level", "words": ["back", "next"], "kind": "pick"}}]),
    );
    let s = build(&a, &nord(), &m, 600.0, 760.0, &[]);
    let said: Vec<String> = words(&s).into_iter().map(|w| w.0).collect();
    assert!(
        said.iter().any(|w| w == "AI access") && said.iter().any(|w| w == "acts with your approval"),
        "{said:?}"
    );
}

/// An empty page says so one way: muted, in the rows' size, its first line where a row's name stands, whether the words
/// take one line or two.
#[test]
fn an_empty_page_is_said_one_way() {
    let m = common::at_points(12.0);
    let at = |text: &str| {
        let a = section_of("passwords", json!([{"id": "p:none", "sign": "blank", "text": text, "muted": true}]));
        let s = build(&a, &nord(), &m, 600.0, 760.0, &[]);
        let first: String = text.chars().take(10).collect();
        let w = words(&s).into_iter().find(|w| w.0.starts_with(&first)).unwrap_or_else(|| panic!("{text}"));
        (w.1, w.2, w.3)
    };
    let one = at("no battery");
    assert_eq!(at("a VPN needs NetworkManager, which does not run the network here"), one);
    assert_eq!(one.2, Size::Main);
}

/// Every on and off setting has one form: its name, then on and off side by side, each a click of its own. The dialog's
/// own two (a model answers, talk) are drawn as a provider's row is, and a click on a side sets that side.
#[test]
fn the_dialogs_own_switches_are_drawn_and_set_as_every_switch_is() {
    let m = common::at_points(12.0);
    let call = |name: &str| json!({"name": name, "arguments": {}});
    let sides = |s: &Scene, name: &str| -> Vec<(String, f64, Size)> {
        let all = words(s);
        let y = all.iter().find(|w| w.0 == name && w.1 == 48.0).unwrap_or_else(|| panic!("no {name}")).2;
        let mut row: Vec<_> = all.into_iter().filter(|w| w.2 == y && w.0 != name).map(|w| (w.0, w.1, w.3)).collect();
        row.sort_by(|a, b| a.1.total_cmp(&b.1));
        row
    };
    let a = section_of(
        "mouse",
        json!([{"id": "mouse:row:x", "sign": "blank", "text": "natural scroll", "switch": {"on": true, "turn_on": call("a"), "turn_off": call("b")}}]),
    );
    let usual = sides(&build(&a, &nord(), &m, 600.0, 760.0, &[]), "natural scroll");
    assert_eq!(
        usual.iter().map(|w| w.0.as_str()).collect::<Vec<_>>(),
        ["\u{25b0}\u{25b0}", "on"],
        "two cells and a word (line 046)"
    );
    for (view, name) in [(View::Connections, "answers"), (View::Connections, "talk")] {
        let mut a = home();
        a.pixels = true;
        a.view = view.clone();
        a.came_from = vec![View::Home];
        a.voice_on = true;
        a.size = size(&a, &m, 600.0, 760.0);
        let s = build(&a, &nord(), &m, 600.0, 760.0, &[]);
        assert_eq!(sides(&s, name), usual, "{name}");
        let state = |a: &App| {
            if name == "answers" {
                a.model_on
            } else {
                a.talk == spark_dialog::app::Talk::Click
            }
        };
        // the sides as the cells stand, off then on (line 046)
        // spark's page: the switch's place among its picks
        let k = a
            .picks()
            .iter()
            .position(|it| {
                matches!(it, spark_dialog::app::Item::ModelOpt if name == "answers") || matches!(it, spark_dialog::app::Item::TalkOpt if name == "talk")
            })
            .unwrap_or_else(|| panic!("{name} among {:?}", a.picks()));
        for (side, on) in [(0, false), (1, true), (1, true), (0, false)] {
            a.option_at(k, side);
            assert_eq!((state(&a), &a.view), (on, &view), "{name}: the side clicked, and the page stays");
        }
        a.light(k);
        a.enter();
        assert!(state(&a), "{name}: Enter turns it over");
    }
}

/// A switch has one key, Enter, that turns it on or off (the owner, 2026-12-24): Right does nothing on it, on or off.
#[test]
fn a_switchs_right_does_nothing_and_enter_turns_it() {
    let set = |to: &str| json!({"name": "battery_warning", "arguments": {"state": to}});
    let switch = |on: bool| {
        let mut a = section_of(
            "battery",
            json!([{"id": "bat:row:warn", "sign": "blank", "text": "warning", "switch": {"on": on, "turn_on": set("on"), "turn_off": set("off")}}]),
        );
        a.providers[0].tools = spark_dialog::model::tools(
            &json!({"tools": [{"name": "battery_warning", "annotations": {"readOnlyHint": false, "destructiveHint": false},
            "inputSchema": {"type": "object", "properties": {"state": {"type": "string", "enum": ["on", "off"]}}, "required": ["state"]}}]}),
        );
        a.light(0);
        a
    };
    let on = |a: &App| a.providers[0].rows.rows[0].switch.as_ref().unwrap().on;
    for was in [false, true] {
        let mut a = switch(was);
        a.right();
        assert_eq!(on(&a), was, "Right leaves a switch {was} as it is");
        a.enter();
        assert_eq!(on(&a), !was, "Enter turns it");
    }
}

/// Enter on a switch found by words turns it in place and keeps the words that found it (the owner, 2026-12-24).
#[test]
fn a_switch_found_by_words_turns_and_keeps_them() {
    let set = |to: &str| json!({"name": "battery_warning", "arguments": {"state": to}});
    let mut a = section_of(
        "battery",
        json!([{"id": "bat:row:warn", "sign": "blank", "text": "warning", "switch": {"on": false, "turn_on": set("on"), "turn_off": set("off")}}]),
    );
    a.providers[0].tools = spark_dialog::model::tools(
        &json!({"tools": [{"name": "battery_warning", "annotations": {"readOnlyHint": false, "destructiveHint": false},
        "inputSchema": {"type": "object", "properties": {"state": {"type": "string", "enum": ["on", "off"]}}, "required": ["state"]}}]}),
    );
    for c in "warn".chars() {
        a.typed(c);
    }
    a.light(0);
    a.enter();
    assert!(a.providers[0].rows.rows[0].switch.as_ref().unwrap().on, "Enter turns it");
    assert_eq!(a.input, "warn", "the words stay");
}

/// A switch whose step asks first (the firewall's) puts its question, by Enter and by a click on its other side; the side
/// in use asks nothing, and nothing is set before the answer.
#[test]
fn a_switch_that_asks_puts_its_question() {
    let call = |name: &str| json!({"name": name, "arguments": {"target": "t"}});
    let fresh = || {
        let mut a = section_of(
            "firewall",
            json!([{"id": "t", "sign": "blank", "text": "firewall", "switch": {"on": true, "turn_on": call("firewall_enable"), "turn_off": call("firewall_disable")}}]),
        );
        a.providers[0].tools = spark_dialog::model::tools(&json!({"tools": [{"name": "firewall_disable", "annotations": {"destructiveHint": true},
                "inputSchema": {"type": "object", "properties": {"target": {"type": "string"}}}}]}));
        a
    };
    let mut a = fresh();
    a.option_at(0, 1);
    assert!(matches!(a.mode, spark_dialog::app::Mode::Normal), "on already: nothing is asked");
    a.option_at(0, 0);
    assert!(matches!(&a.mode, spark_dialog::app::Mode::Confirm(s) if s.call.name == "firewall_disable"));
    let mut a = fresh();
    a.light(0);
    a.enter();
    assert!(matches!(&a.mode, spark_dialog::app::Mode::Confirm(s) if s.call.name == "firewall_disable"));
}

/// In a window F9 on an app opens its actions panel over the list (#a6-home-redesign, line 113): the list stays, the
/// panel holds every row of today's details that acts; its "details" row opens the app as a page of its own, "hidden"
/// its switch (line 089).
#[test]
fn in_a_window_an_apps_f9_is_the_panel_and_its_page_row_the_page() {
    let mut a = apps();
    a.down();
    a.down();
    a.down();
    assert!(a.apps_details());
    assert!(a.apps_panel() && !a.apps.pane && a.apps.page == Page::Details("foot.desktop".into()));
    let s = scene(&mut a, 600.0, 834.0);
    assert!(words(&s).iter().any(|w| w.0 == "bwatch"), "the list stays under the panel");
    for w in ["open", "hidden", "category", "launch", "details"] {
        assert!(words(&s).iter().any(|x| x.0 == w && x.1 >= 280.0 + 51.0), "{w} in the panel: {:?}", words(&s));
    }
    // one row named details in the panel: technical details stays on the app's page
    assert!(
        !words(&s).iter().any(|x| x.0 == "technical details"),
        "technical details is the page's: {:?}",
        words(&s)
    );
    common::picture(&a, 600.0, 834.0, "113-app-panel");
    // the panel's "details" row: the app's page whole, no list beside it
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Apps(l) if matches!(l.action, Some(spark_dialog::apps::Action::Page(_)))))
        .unwrap();
    a.sel = at;
    a.enter();
    assert!(!a.apps_panel() && a.apps.page == Page::Details("foot.desktop".into()));
    let s = scene(&mut a, 600.0, 834.0);
    assert!(!words(&s).iter().any(|w| w.0 == "bwatch"), "no list beside it");
    word(&s, "hidden");
    word(&s, "technical details");
    common::picture(&a, 600.0, 834.0, "089-app-page");
    let _ = std::fs::remove_dir_all(a.apps.path.parent().unwrap());
}

/// The four places keep the window's last line on every page (line 096): keys no place holds are in the actions
/// panel, not on a line of their own (line 113), and a tap at the bottom left is Esc's (the touch proof's back chip).
#[test]
fn the_four_places_keep_the_last_line_and_keys_no_place_holds_go_to_the_panel() {
    let mut a = apps();
    a.came_from.push(View::Help);
    let s = scene(&mut a, 600.0, 800.0);
    assert_eq!(s.hit(50.0, 800.0 - 21.0), Some(&Target::Key(HintKey::Escape)));
    let esc = word(&s, "Esc").1;
    let more = word(&s, "5 more").1;
    assert!(
        words(&s).iter().filter(|w| w.2 > more).all(|w| w.2 == esc),
        "one key line, no second line over the places: {:?}",
        words(&s)
    );
}

#[test]
fn device_appearance_stages_with_the_same_preview_and_never_runs_on_selection() {
    use spark_dialog::app::HintKey;
    let mut a = home();
    let mut theme = Provider::new("theme");
    theme.ready = true;
    a.providers = vec![theme];
    let uri = "spark-shell://theme/rows/device/colors";
    let rows = json!({"title":"colors","rows":(["solarized-light","nord"].map(|id| json!({
        "id":format!("theme:device:colors.{id}"),"text":id,"object":true,
        "page":format!("spark-shell://theme/device/colors.{id}"),
        "tool":{"name":"theme_device","arguments":{"name":format!("colors.{id}"),"expected":"example"}}
    })))});
    for (w, h) in [(540., 720.), (1366., 900.), (390., 844.)] {
        a.view = View::Folder(0, uri.into());
        a.folder = Some((0, uri.into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
        a.list_keys = true;
        a.in_list = true;
        a.sel = 0;
        let before = scene(&mut a, w, h);
        assert!(before.pictures.is_empty());
        a.down();
        let down = scene(&mut a, w, h);
        assert!(down.pictures.is_empty());
        assert_eq!(before.lists[0].y, down.lists[0].y);
        assert_eq!(a.sel, 1);
        a.clicked(1, std::time::Instant::now());
        assert!(!a.under_way());
        let keys = a.key_places(1).unwrap();
        assert_eq!(keys.third.actions, [HintKey::View]);
        assert_eq!(keys.enter.actions, [HintKey::Enter]);
        assert!(keys.actions.key.is_empty());
        a.hint_key(HintKey::View);
        assert_eq!(a.view, View::Preview);
        let pv = a.preview.as_ref().unwrap();
        assert_eq!(pv.files.len(), 1, "the sign-in alone: lock and idle are each person's own");
        let preview_keys = a.key_places(1).unwrap();
        assert!(preview_keys.actions.key.is_empty());
        assert!(preview_keys.enter.key.is_empty());
        assert_eq!(pv.uri(), "spark-shell://theme/device/sign-in/colors.nord");
        assert!(pv.files.iter().all(|r| r.tool.is_none()));
        a.hint_key(HintKey::Down);
        let sign_in = "spark-shell://theme/device/sign-in/colors.nord";
        assert_eq!(a.preview.as_ref().unwrap().uri(), sign_in, "no lock or idle page follows");
        let pv = a.preview.as_mut().unwrap();
        pv.shown = spark_dialog::preview::page(sign_in, r#"{"title":"login screen","facts":["portrait"]}"#);
        assert!(pv.shown.is_some());
        assert!(a.refresh_device_preview());
        let pv = a.preview.as_ref().unwrap();
        assert_eq!(pv.uri(), sign_in);
        assert!(pv.shown.is_none(), "a rotated screen needs its own picture");
        a.hint_key(HintKey::Escape);
        assert!(!a.refresh_device_preview());
        assert_eq!(a.view, View::Folder(0, uri.into()));
        assert_eq!(a.sel, 1);
        assert!(!a.under_way());
    }
}

#[test]
fn filtered_gallery_preview_returns_to_the_original_viewport() {
    use spark_dialog::app::HintKey;
    let mut a = home();
    let mut theme = Provider::new("theme");
    theme.ready = true;
    a.providers = vec![theme];
    let uri = "spark-shell://theme/rows/gallery";
    let rows = json!({"title":"the gallery","rows":(["nord","tokyo night","tokyo day"].map(|id| json!({
        "id":format!("theme:entry:{id}"),"text":id,"page":format!("spark-shell://theme/preview/{id}")
    })))});
    a.view = View::Folder(0, uri.into());
    a.folder = Some((0, uri.into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    a.set_draft("tokyo");
    a.in_list = true;
    a.list_keys = true;
    a.sel = 0;
    a.scroll = 1;
    a.hint_key(HintKey::View);
    assert_eq!(a.view, View::Preview);
    assert!(a.input.is_empty());
    a.hint_key(HintKey::Down);
    a.hint_key(HintKey::Escape);
    assert_eq!(a.view, View::Folder(0, uri.into()));
    assert_eq!(a.input, "tokyo");
    assert_eq!((a.sel, a.scroll), (0, 1));
}

#[test]
fn the_current_wallpaper_can_be_inspected_without_taking_focus_from_search() {
    use spark_dialog::app::HintKey;
    let mut a = home();
    let mut theme = Provider::new("theme");
    theme.ready = true;
    theme.rows = spark_dialog::model::rows(
        &json!({"title":"theme","rows":[
            {"id":"theme:gallery:open","text":"the gallery","children":"spark-shell://theme/rows/gallery",
             "page":"spark-shell://theme/current-wallpaper","columns":["nord"]}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![theme];
    a.view = View::Section(0);
    a.in_list = false;
    a.list_keys = false;
    a.sel = 0;
    a.hint_key(HintKey::View);
    assert_eq!(a.view, View::Preview);
    a.hint_key(HintKey::Escape);
    assert_eq!(a.view, View::Section(0));
    assert!(!a.in_list);
    assert_eq!(a.sel, 0);
}

/// Files at full screen (group six): the lit item, a folder or a file, stands under its name in the page and its
/// actions at the right without F9; turned, the list and then the item's sheet beside it at F9's own place.
#[test]
fn full_screen_and_turned_files_show_the_lit_item_and_its_actions_without_f9() {
    for (w, h, page_x, acts_x) in [(1920.0, 1080.0, 792.0, 1480.0), (1200.0, 1920.0, 640.0, 640.0)] {
        let mut a = files();
        a.pane_fits = spark_dialog::scene::splits(&M, w);
        a.wide = spark_dialog::scene::wide(&M, w);
        a.tall2 = spark_dialog::scene::two_columns(&M, w);
        for (sel, name) in [(1usize, "figures"), (3, "diagram.png")] {
            (a.in_list, a.sel, a.list_keys) = (true, sel, true);
            a.files_follow();
            assert!(
                a.files.pane && a.files.page == spark_dialog::files::Page::List,
                "{w}: by itself, the list holding the keys"
            );
            let s = scene(&mut a, w, h);
            assert!(
                words(&s).iter().any(|x| x.0 == name && x.1 >= page_x),
                "{w}: {name} under its name beside the list"
            );
            assert!(word(&s, "rename").0 >= acts_x, "{w}: its actions beside it");
            assert!(words(&s).iter().any(|x| x.0 == name && x.1 < page_x), "{w}: the list whole");
        }
    }
    // a window below two columns keeps the list alone until F9
    let mut a = files();
    (a.pane_fits, a.wide, a.tall2) = (true, false, false);
    (a.in_list, a.sel, a.list_keys) = (true, 3, true);
    a.files_follow();
    assert!(!a.files.pane);
}

/// Group six, built (points 13 to 17): F1 opens help / keys under help; at full screen a key has no pane, so each
/// task is said once; no foot line repeats the lit row; the more line counts a wrapped task once.
#[test]
fn help_keys_is_a_level_under_help_with_no_pane_and_no_foot_line() {
    let mut a = home();
    a.hint_key(HintKey::Help);
    assert!(matches!(&a.view, View::HelpPart(k) if k == "keys"), "{:?}", a.view);
    let path = a.path().expect("a path line");
    assert_eq!((path.parent.as_str(), path.here.as_str()), ("help", "keys"));
    (a.wide, a.wide3, a.pane_fits) = (true, true, true);
    // lit in the list, as a person's arrow leaves it: the pane once said "open the selected row . Enter" again
    a.in_list = true;
    a.rest_light();
    let s = scene(&mut a, 1920.0, 1080.0);
    let said: Vec<String> = words(&s).into_iter().map(|w| w.0).collect();
    let lit = said.iter().find(|w| w.as_str() == "open the selected row").cloned().expect("the lit task");
    assert_eq!(said.iter().filter(|w| **w == lit).count(), 1, "the lit task once, no pane repeats it: {said:?}");
    assert!(!said.iter().any(|w| w == "groups" || w.contains('\u{b7}')), "no pane, no foot line: {said:?}");
    assert!(!said.iter().any(|w| w.contains('\u{2026}')), "no task cut: {said:?}");
}

/// Group six, built (point 9): an app's icon stands in the gutter left of its name: the icons' clip takes the
/// window's width, so a picture there is whole.
#[test]
fn an_apps_icon_in_the_gutter_is_inside_the_icons_clip() {
    let mut a = apps();
    let s = scene(&mut a, 600.0, 800.0);
    assert_eq!((s.icon_clip.0, s.icon_clip.2), (0.0, 600.0));
}

/// Group six, built (point 3), in v0.239's one form of a fact: a name too long for its column stands whole, never cut,
/// and its value takes the line under it at the value column.
#[test]
fn a_facts_long_name_wraps_never_cut() {
    let mut a = home();
    a.view = View::Section(0);
    let mut p = Provider::new("home");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &json!({"title":"home dialog","rows":[
            {"id":"home:meaning","text":"search by what it means across every page","columns":["needs spark"],"kind":"fact","muted":true},
            {"id":"home:other","text":"attach","columns":["needs spark"],"kind":"fact","muted":true},
            {"id":"home:clip","text":"clipboard history","switch":{"on":true,"turn_on":{"name":"home_set","arguments":{}},"turn_off":{"name":"home_set","arguments":{}}}}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![p];
    a.rest_light();
    let s = scene(&mut a, 600.0, 800.0);
    let ws = words(&s);
    assert!(!ws.iter().any(|w| w.0.contains('\u{2026}')), "{ws:?}");
    let name = ws.iter().find(|w| w.0 == "search by what it means across every page").expect("the name whole");
    let value = ws.iter().find(|w| w.0 == "needs spark").expect("its value");
    assert!(value.2 > name.2, "the value under the name: {name:?} {value:?}");
}

/// Group six, built (point 1): a typed value stands at the stop as every value does, in the row's size, with no
/// chevron: Enter asks for it.
#[test]
fn a_typed_value_stands_at_the_stop() {
    let mut a = home();
    a.view = View::Section(0);
    let mut p = Provider::new("home");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &json!({"title":"home dialog","rows":[
            {"id":"home:row:attach","text":"attach","switch":{"on":true,"turn_on":{"name":"home_attach","arguments":{}},"turn_off":{"name":"home_attach","arguments":{}}}},
            {"id":"home:row:types","text":"file types","columns":["txt md"],"end":true,"row_kind":"text","tool":{"name":"home_types","arguments":{},"ask":["types"]}}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![p];
    a.rest_light();
    let s = scene(&mut a, 600.0, 800.0);
    let on = word(&s, "on");
    let types = word(&s, "txt md");
    assert_eq!(types.2, on.2, "the value in the row's size");
    assert!(types.0 < 400.0, "at the stop, not the row's end: {types:?} {on:?}");
}

/// Group six, built (the designer, landscape): the day lit under the month reads as the list beside it does, the
/// reminder's name in full ink and its time muted at the row's size, never the time first in full ink.
#[test]
fn the_days_line_reads_as_the_list_name_then_time() {
    let mut a = home();
    let r = |date: &str, sign: &str, text: &str, when: &str| json!({"id": format!("r:{}:{}", date, text.len()), "sign": sign, "text": text, "tool": {"name": "reminder_show", "arguments": {}}, "columns": [when], "group": "reminders", "date": date});
    let mut p = Provider::new("reminders");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &json!({"title": "reminders", "rows": [
            r("2026-10-18", "dot", "call the dentist", "17:00"),
            r("2026-10-19", "ring", "water the plants", "18:00")
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![p];
    a.view = View::Dest(spark_dialog::app::CALENDAR_DEST);
    a.came_from = vec![View::Home];
    a.today = Some((2026, 10, 18));
    (a.in_list, a.sel) = (true, 0);
    let s = scene(&mut a, 1920.0, 1080.0);
    let ws = words(&s);
    let in_page = |t: &str| ws.iter().find(|w| w.0 == t && w.1 > 700.0 && w.1 < 1480.0).cloned();
    let name = in_page("call the dentist").unwrap_or_else(|| panic!("the day's reminder: {ws:?}"));
    let time = in_page("17:00").expect("its time");
    let list_name = ws.iter().find(|w| w.0 == "water the plants" && w.1 < 700.0).expect("a name in the list");
    let list_time = ws.iter().find(|w| w.0 == "18:00" && w.1 < 700.0).expect("a time in the list");
    assert!(name.1 < time.1, "the name first: {name:?} {time:?}");
    assert_eq!((name.4, name.3), (list_name.4, list_name.3), "the name in the list's ink");
    assert_eq!((time.4, time.3), (list_time.4, list_time.3), "the time muted, as the list's");
}

#[test]
fn the_selected_filename_wraps_in_place_with_one_click_target() {
    for (w, h) in [(600., 800.), (1920., 1080.), (420., 780.), (1080., 1920.)] {
        let mut a = files();
        let first = format!("{}-S\u{e3}o-Paulo-{}.txt", "a".repeat(29), "b".repeat(28));
        let second = first.replace("S\u{e3}o-Paulo", "Santiago");
        let longest = format!("{}-{}.txt", "\u{e9}".repeat(30), "x".repeat(190));
        assert_eq!(longest.len(), 255);
        for (i, name) in [&first, &second, &longest].into_iter().enumerate() {
            a.folder.as_mut().unwrap().2.rows[i + 2].text = name.clone();
        }
        for (i, name) in [&first, &second, &longest].into_iter().enumerate() {
            a.light(i + 2);
            let s = scene(&mut a, w, h);
            let drawn = words(&s);
            let lines: Vec<_> = drawn.iter().filter(|t| t.4 && t.3 == Size::Main && t.1 == 76.).collect();
            assert_eq!(lines.iter().map(|t| t.0.as_str()).collect::<String>(), *name, "{w} x {h}");
            for line in &lines {
                assert_eq!(s.hit(line.1 + 4., line.2 + 5.), Some(&Target::Pick(i + 2)));
            }
            let size = word(&s, ["8 B", "1 KB", "11 KB"][i]);
            assert!((size.1 - lines[0].2).abs() < 8.);
            assert!(drawn.iter().any(|t| t.0 == "today" && (t.2 - size.1).abs() < 1.));
            if i == 0 && w == 600. {
                assert_eq!(lines.len(), 2);
                let next = drawn.iter().find(|t| !t.4 && t.0.ends_with(".txt")).unwrap();
                assert!(next.0.contains('\u{2026}'));
                assert_eq!(next.2 - lines[0].2, 44. + 24.);
            }
        }
    }
}

#[test]
fn file_names_use_the_room_before_the_size_and_day() {
    let mut a = files();
    let name = format!("{}.pdf", "w".repeat(84));
    a.folder.as_mut().unwrap().2.rows[2].text = name.clone();
    let s = scene(&mut a, 1920., 1080.);
    let (x, _, _, _) = word(&s, &name);
    assert!(x + name.len() as f64 * M.cw < word(&s, "8 B").0);
    assert!(word(&s, "8 B").0 < word(&s, "today").0);
}

#[test]
fn a_width_change_keeps_the_whole_selected_filename_in_view() {
    let mut a = files();
    let name = format!("{}.txt", "x".repeat(251));
    let rows = &mut a.folder.as_mut().unwrap().2.rows;
    let mut file = rows[2].clone();
    rows.truncate(2);
    for i in 2..26 {
        file.id = format!("files:file:{i}");
        file.text = if i == 16 { name.clone() } else { format!("{i}.txt") };
        rows.push(file.clone());
    }
    a.light(16);
    let mut frame = |width, was: &[scene::Scrolled]| {
        a.size = size(&a, &M, width, 600.);
        build(&a, &nord(), &M, width, 600., was)
    };
    let check = |s: &Scene| {
        let lines: Vec<_> = words(s).into_iter().filter(|t| t.4 && t.3 == Size::Main && t.1 == 76.).collect();
        assert_eq!(lines.iter().map(|t| t.0.as_str()).collect::<String>(), name, "{:?}", s.lists[0]);
        let last = lines.last().unwrap();
        assert_eq!(s.hit(last.1 + 4., last.2 + 5.), Some(&Target::Pick(16)));
        lines.len()
    };
    let wide = frame(1024., &[]);
    let before = check(&wide);
    assert!(wide.lists[0].at.off > 0.);
    let narrow = frame(420., std::slice::from_ref(&wide.lists[0].at));
    assert_eq!(wide.lists[0].h, narrow.lists[0].h);
    assert!(check(&narrow) > before);
    let again = frame(1024., std::slice::from_ref(&narrow.lists[0].at));
    assert_eq!(check(&again), before);
    let mut dragged = again.lists[0].at.clone();
    dragged.off = 20.;
    assert_eq!(frame(1024., &[dragged]).lists[0].at.off, 20.);
}

fn file_heading(w: f64, h: f64, page_x: f64, size: Size) {
    let mut a = common::files_sheet_app(w, h);
    let name = format!("{}-middle-{}.txt", "a".repeat(120), "b".repeat(123));
    assert_eq!(name.len(), 255);
    a.folder.as_mut().unwrap().2.rows[0].text = name.clone();
    let frame = scene(&mut a, w, h);
    let text = words(&frame);
    let lines: Vec<_> = text
        .iter()
        .filter(|t| {
            t.1 >= page_x
                && t.3 == size
                && (size != Size::Main || t.4)
                && (size == Size::Title3 || t.0.starts_with('a') || t.0.starts_with('b') || t.0.contains("middle") || t.0.ends_with(".txt"))
        })
        .collect();
    assert_eq!(lines.iter().map(|t| t.0.as_str()).collect::<String>(), name);
    assert!(lines
        .windows(2)
        .all(|pair| pair[1].2 >= pair[0].2 + if size == Size::Title3 { 32. } else { 20. }));
    assert!(lines.last().unwrap().2 < h - 44., "last baseline {}", lines.last().unwrap().2);
}

#[test]
fn the_large_file_heading_wraps_the_whole_name_at_32_pixels() {
    file_heading(1920., 1080., 792., Size::Title3);
}

#[test]
fn the_turned_file_heading_wraps_the_whole_name() {
    file_heading(1200., 1920., 640., Size::Main);
}

#[test]
fn a_long_file_heading_stays_above_the_keys_in_small_landscape() {
    file_heading(1280., 720., 480., Size::Title3);
}
