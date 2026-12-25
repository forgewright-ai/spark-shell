//! What each page of the look group opens on (page-changes, group five): the gallery on the theme in use, your themes
//! on the first theme of yours, a theme's page on apply theme, the theme in use on terminal palette, publish on its one
//! step. The rows are the provider's (tests/look_opens_on, read from a scratch home with nord in use and a theme of
//! yours, evening).
mod common;
use common::*;
use spark_dialog::app::{App, Config, Item, Provider, View};
use spark_dialog::scene;

const OWN: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/look_opens_on");

/// The page at `uri` as it lands: the theme section's folder, its rows the provider's.
fn landed(name: &str, uri: &str) -> App {
    let (w, h) = (600.0, 834.0);
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("theme");
    p.ready = true;
    a.providers.push(p);
    let rows = spark_dialog::model::rows(&std::fs::read_to_string(format!("{OWN}/{name}.json")).unwrap()).unwrap();
    a.view = View::Folder(0, uri.into());
    a.came_from = vec![View::Home];
    a.folder = Some((0, uri.into(), rows));
    a.pixels = true;
    a.window_focused = true;
    a.framed = true;
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    a.size = scene::size(&a, &M, w, h);
    a.folder_opens_on();
    a.rest_light();
    a
}

/// The row lit, or on a poster page at rest the row it shows (the first row that can be lit).
fn lit(a: &App) -> String {
    let at = if a.in_list { a.sel } else { a.shown_pick().expect("a row shown") };
    match a.picks().get(at) {
        Some(Item::Folder(i)) => a.folder.as_ref().unwrap().2.rows[*i].id.clone(),
        other => panic!("not a row: {other:?}"),
    }
}

#[test]
fn each_page_of_the_look_group_opens_on_its_row() {
    let a = landed("gallery", "spark-shell://theme/rows/gallery");
    assert_eq!(lit(&a), "theme:entry:nord", "the gallery opens on the theme in use, the dot on it");
    let a = landed("your-themes", "spark-shell://theme/rows/yours");
    assert_eq!(lit(&a), "theme:entry:evening", "your themes opens on the first theme of yours");
    let a = landed("a-theme", "spark-shell://theme/rows/gallery/rose-pine");
    assert_eq!(lit(&a), "theme:apply:rose-pine", "a theme's page opens on apply theme");
    let a = landed("a-theme-in-use", "spark-shell://theme/rows/gallery/nord");
    assert_eq!(
        lit(&a),
        "theme:terminal-palette",
        "the theme in use has no apply: its page opens on terminal palette"
    );
    let a = landed("publish", "spark-shell://theme/rows/publish/evening");
    assert_eq!(lit(&a), "theme:publish:go", "publish opens on its one step");
}

#[test]
fn display_opens_on_its_main_screen_pick() {
    let (w, h) = (600.0, 834.0);
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("display");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &serde_json::json!({"title": "display", "rows": [
            {"id": "display:map", "text": "screens", "group": "screens", "object": true, "move": {"name": "display_position", "arguments": {}},
             "screens": [{"name": "eDP-1", "text": "built-in screen", "x": 0, "y": 0, "w": 1920, "h": 1080, "on": true, "main": true, "children": "spark-shell://display/rows/screen/eDP-1"},
                         {"name": "HDMI-A-1", "text": "Lenovo T24i-30", "x": 1920, "y": 0, "w": 1920, "h": 1080, "on": true, "main": false, "children": "spark-shell://display/rows/screen/HDMI-A-1"}]},
            {"id": "display:main", "text": "main screen", "group": "screens", "row_kind": "choice",
             "step": {"values": [{"shown": "built-in screen", "sent": "eDP-1"}, {"shown": "Lenovo T24i-30", "sent": "HDMI-A-1"}], "at": 0,
                      "set": {"name": "display_main", "arguments": {}}, "key": "screen", "words": ["back", "next"], "kind": "pick"}},
            {"id": "display:screen:eDP-1", "text": "built-in screen", "group": "screens", "sign": "opens", "columns": ["1920x1080"], "children": "spark-shell://display/rows/screen/eDP-1"},
            {"id": "display:screen:HDMI-A-1", "text": "Lenovo T24i-30", "group": "screens", "sign": "opens", "columns": ["1920x1080"], "children": "spark-shell://display/rows/screen/HDMI-A-1"}]})
        .to_string(),
    )
    .unwrap();
    a.providers.push(p);
    a.view = View::Home;
    a.pixels = true;
    a.window_focused = true;
    a.framed = true;
    a.size = scene::size(&a, &M, w, h);
    a.go(View::Section(0));
    let Some(Item::Row(_, r)) = a.picks().get(a.sel).cloned() else {
        panic!("a row")
    };
    assert_eq!(
        a.providers[0].rows.rows[r].id, "display:main",
        "display opens on the main screen, not the picture"
    );
}
