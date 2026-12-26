//! A tool's description is written for the model and is never drawn for a person (a6-home-redesign; the designer,
//! 2026-12-25). Beside a lit row a full screen page shows its name, its value, its own line where it has one, and its
//! options or actions; the two paths that drew the description are held here: a row found by search on a wide home,
//! and a row's steps beside it.
mod common;
use common::*;
use spark_dialog::app::{App, Config, HintKey, Item, Provider, View};
use spark_dialog::scene;

const SAID: &str = "Set the scale of one screen, by its output name. Use display_mode for its resolution.";

fn app(w: f64, h: f64) -> App {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("display");
    p.ready = true;
    p.tools = spark_dialog::model::tools(&serde_json::json!({"tools": [
        {"name": "display_scale", "title": "Scale", "description": SAID, "inputSchema": {"type": "object"}},
        {"name": "display_keep", "title": "Keep", "description": SAID, "inputSchema": {"type": "object"}}]}));
    p.rows = spark_dialog::model::rows(
        &serde_json::json!({"rows": [{"id": "display:HDMI-A-1:scale", "text": "scale", "tool": {"name": "display_scale", "arguments": {"screen": "HDMI-A-1"}},
            "more": [{"name": "display_keep", "arguments": {}, "said": "keep"}], "columns": ["100%"], "row_kind": "does"}]})
        .to_string(),
    )
    .unwrap();
    a.providers.push(p);
    a.pixels = true;
    a.window_focused = true;
    a.framed = true;
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    a.size = scene::size(&a, &M, w, h);
    a
}

fn drawn(a: &mut App, w: f64, h: f64) -> String {
    words(&frame(a, w, h)).into_iter().map(|(t, ..)| t).collect::<Vec<_>>().join(" ")
}

#[test]
fn a_row_found_by_search_on_a_wide_home_shows_no_words_for_the_model() {
    let (w, h) = (1920.0, 1080.0);
    let mut a = app(w, h);
    a.view = View::Home;
    for c in "scale".chars() {
        a.typed(c);
    }
    let n = a.picks().iter().position(|it| matches!(it, Item::Row(0, 0))).expect("the row found");
    (a.in_list, a.sel) = (true, n);
    let said = drawn(&mut a, w, h);
    assert!(said.contains("scale"), "{said}");
    assert!(!said.contains("output name") && !said.contains("display_mode"), "{said}");
}

#[test]
fn a_rows_steps_beside_it_show_no_words_for_the_model() {
    let (w, h) = (1920.0, 1080.0);
    let mut a = app(w, h);
    a.view = View::Dest(spark_dialog::app::SETTINGS_DEST);
    a.came_from = vec![View::Home];
    a.view = View::Section(0);
    a.rest_light();
    let n = a.picks().iter().position(|it| matches!(it, Item::Row(0, 0))).expect("the row");
    (a.in_list, a.sel) = (true, n);
    a.pixels = false; // F9 lists a row's steps as a page of their own here; the window and full screen draw it beside the row
    a.hint_key(HintKey::Actions);
    a.pixels = true;
    assert!(matches!(a.view, View::Steps(0)), "{:?}", a.view);
    let said = drawn(&mut a, w, h);
    assert!(said.contains("keep"), "{said}");
    assert!(!said.contains("output name") && !said.contains("display_mode"), "{said}");
}
