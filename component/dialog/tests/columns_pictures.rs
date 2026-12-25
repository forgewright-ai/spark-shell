// Pictures of the home redesign's arc 3 states, for people to read against the drawings (#a6-home-redesign, line
// 008): PICTURES=DIR writes them in the desk look, named for the language SPARK_LANG sets; nothing without it. Each
// state is reached by views and keys alone, so the same file draws a commit's before and its after. The gallery's
// pages are the provider's own rows, read from PICTURE_ROWS=DIR (gallery.json and work.json) when it is set.
mod common;
use common::*;
use serde_json::json;
use spark_dialog::app::{App, Config, HintKey, Provider, View, SETTINGS_DEST};
use spark_dialog::scene;

const WINDOW: (f64, f64) = (600.0, 834.0);
const FULL: [(f64, f64); 2] = [(1920.0, 1080.0), (1200.0, 1920.0)];

/// Every recorded section as a running provider.
fn tree() -> App {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    for (label, rows) in page_fixtures() {
        let mut p = Provider::new(&label);
        p.ready = true;
        p.rows = spark_dialog::model::rows(&rows).unwrap();
        a.providers.push(p);
    }
    a.pixels = true;
    a.window_focused = true;
    a.rest_light();
    a.framed = true;
    a
}

fn at(a: &App, label: &str) -> usize {
    a.providers.iter().position(|p| p.label == label).unwrap()
}

/// The app sized for `w` by `h`, as main.rs has it.
fn sized(a: &mut App, w: f64, h: f64) {
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    a.size = scene::size(a, &M, w, h);
}

/// `name`, its size and its language in the file's name.
fn shot(a: &mut App, w: f64, h: f64, name: &str) {
    sized(a, w, h);
    let lang = std::env::var("SPARK_LANG").unwrap_or_default();
    let tail = if lang.is_empty() || lang == "en" { String::new() } else { format!(".{lang}") };
    picture(a, w, h, &format!("{name}-{w}x{h}{tail}"));
}

fn every_size() -> Vec<(f64, f64)> {
    std::iter::once(WINDOW).chain(FULL).collect()
}

/// Line 136: settings, its pages in groups and the foot that names the rest.
#[test]
fn settings() {
    let mut a = tree();
    for (w, h) in every_size() {
        a.view = View::Dest(SETTINGS_DEST);
        a.came_from = vec![View::Home];
        (a.in_list, a.sel) = (true, 2);
        shot(&mut a, w, h, "136-settings");
    }
}

/// Line 142: spark's page, then its model page.
#[test]
fn spark_and_its_model() {
    let mut a = tree();
    for (w, h) in every_size() {
        a.view = View::Connections;
        a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
        (a.in_list, a.sel) = (true, 0);
        shot(&mut a, w, h, "142-spark");
        a.view = View::Models;
        a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST), View::Connections];
        (a.in_list, a.sel) = (true, 0);
        shot(&mut a, w, h, "142-model");
    }
}

/// Line 144: the gallery, then a work, from the theme provider's own rows.
#[test]
fn the_gallery_and_a_work() {
    let Ok(dir) = std::env::var("PICTURE_ROWS") else { return };
    let read = |f: &str| spark_dialog::model::rows(&std::fs::read_to_string(format!("{dir}/{f}")).unwrap()).unwrap();
    let mut a = tree();
    let theme = at(&a, "theme");
    let gallery = "spark-shell://theme/rows/gallery".to_string();
    let work = format!("{gallery}/nord");
    for (w, h) in every_size() {
        a.view = View::Folder(theme, gallery.clone());
        a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST), View::Section(theme)];
        a.folder = Some((theme, gallery.clone(), read("gallery.json")));
        (a.in_list, a.sel) = (true, 1);
        shot(&mut a, w, h, "144-gallery");
        a.view = View::Folder(theme, work.clone());
        a.came_from.push(View::Folder(theme, gallery.clone()));
        a.folder = Some((theme, work.clone(), read("work.json")));
        (a.in_list, a.sel) = (true, 0);
        shot(&mut a, w, h, "144-work");
    }
}

/// Line 134: F9 in full screen, on printers' first row and on a file with "show previews" off and on.
#[test]
fn a_rows_actions_in_full_screen() {
    for (w, h) in FULL {
        let mut a = tree();
        let printers = at(&a, "printers");
        a.view = View::Section(printers);
        a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
        (a.in_list, a.sel, a.list_keys) = (true, 0, true);
        sized(&mut a, w, h);
        a.hint_key(HintKey::Actions);
        shot(&mut a, w, h, "134-printers");
        let mut a = files();
        (a.in_list, a.sel, a.list_keys) = (true, 3, true); // diagram.png
        sized(&mut a, w, h);
        a.hint_key(HintKey::Actions);
        shot(&mut a, w, h, "134-files");
        a.hint_key(HintKey::Escape);
        // "show previews" on: the setting itself, which files.pane is not (cyan's question, v0.231)
        (a.files.pane, a.cfg.previews) = (true, true);
        a.hint_key(HintKey::Actions);
        shot(&mut a, w, h, "134-files-previews");
    }
}

const HERE: &str = "/data/me/documents/research";

fn folder_uri(path: &str) -> String {
    format!("spark-shell://files/rows/{}", spark_dialog::search::b64(path))
}

/// Files in a folder two under your home, as scene.rs has them: the folder above, a folder, three files, its summary.
fn files() -> App {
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
    let rows = json!({"title": "~/documents/research", "here": HERE, "kinds": kinds, "rows": [
        {"id": "files:up", "sign": "opens", "text": "..", "columns": [], "children": folder_uri("/data/me/documents")},
        {"id": "files:dir:figures", "object": true, "sign": "opens", "text": "figures", "columns": ["2 items"], "wide": ["folder", "2 items", "", ""], "children": folder_uri("/data/me/documents/research/figures"), "kind": "dir", "args": {"path": format!("{HERE}/figures")}},
        file("quarterly-research-summary-2026.txt", "text", "8 B"),
        file("diagram.png", "picture", "1 KB"),
        file("field-notes.pdf", "PDF", "11 KB"),
        {"id": "files:here", "sign": "opens", "text": "this folder \u{b7} 1 folder \u{b7} 3 files \u{b7} 12 KB", "columns": [], "more": [{"name": "files_new_folder", "arguments": {"path": HERE}, "ask": ["name"], "said": "new folder"}]}
    ], "short": []});
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("files");
    p.title = "your home folder".into();
    p.ready = true;
    a.providers = vec![p];
    a.view = View::Folder(0, folder_uri(HERE));
    a.came_from = vec![View::Home];
    a.folder = Some((0, folder_uri(HERE), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    a.pixels = true;
    a.window_focused = true;
    a.framed = true;
    a
}

/// The owner's photo of v0.236.1: home at full screen, settings lit, its page in the middle pane, at 1920 by 1200
/// scaled 1.25 (where the icons stood on the names) and scaled 1.75 (where they did not).
#[test]
fn home_with_settings_lit() {
    use spark_dialog::app::Item;
    let mut a = tree();
    a.view = View::Home;
    a.in_list = true;
    a.sel = a.picks().iter().position(|it| matches!(it, Item::Dest(d) if *d == SETTINGS_DEST)).unwrap();
    for (w, h) in [(1536.0, 960.0), (1097.0, 686.0)] {
        shot(&mut a, w, h, "icons-home-settings");
    }
}

/// Home at 40 points, the largest text, 960 wide as 1920 by 1080 scaled 2 is, tall enough to show its rows: a place's
/// words that have no room before the chevron are left out, never an ellipsis on it.
#[test]
fn home_at_40_points() {
    let mut a = tree();
    let m = at_points(40.0);
    let (w, h) = (960.0, 900.0);
    a.view = View::Home;
    (a.in_list, a.sel) = (true, 0);
    (a.pane_fits, a.wide, a.wide3) = (scene::splits(&m, w), scene::wide(&m, w), scene::wide3(&m, w));
    a.size = scene::size(&a, &m, w, h);
    picture_at(&a, &m, 40.0, w, h, "icons-home-40pt-960x900");
}
