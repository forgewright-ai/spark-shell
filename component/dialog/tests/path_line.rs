//! The path line's names and the way back (#a6-home-redesign, lines 036, 037).
mod common;
use serde_json::json;
use spark_dialog::app::{App, Config, Provider, View, VALUES};

fn bar(rows: serde_json::Value) -> App {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    a.pixels = true;
    let mut p = Provider::new("bar");
    p.ready = true;
    p.rows = spark_dialog::model::rows(&json!({"title": "bar", "rows": rows}).to_string()).unwrap();
    a.providers = vec![p];
    a
}

fn place(id: &str, group: &str) -> serde_json::Value {
    let values = json!([{"shown": "top", "sent": "top"}, {"shown": "bottom", "sent": "bottom"}, {"shown": "left", "sent": "left"},
        {"shown": "right", "sent": "right"}, {"shown": "on the bar", "sent": "bar"}]);
    json!({"id": id, "text": "place", "group": group,
        "step": {"values": values, "at": 0, "set": {"name": "x", "arguments": {}}, "key": "to", "words": ["back", "next"], "kind": "pick"}})
}

/// A list behind a value is named by its page and its row; two rows of one name on a page take their heading.
#[test]
fn a_list_behind_a_value_says_its_page_and_its_row() {
    let mut a = bar(json!([place("bar:place", "bar"), place("bar:pad-place", "pad")]));
    let row = a.providers[0].rows.rows[1].clone();
    a.values_row = Some((0, row));
    a.came_from = vec![View::Home, View::Section(0)];
    a.view = View::Folder(0, format!("{VALUES}bar:pad-place"));
    let path = a.path().expect("a path line");
    assert_eq!((path.parent.as_str(), path.here.as_str()), ("bar", "pad place"));
    // one row of that name: the row alone
    let mut one = bar(json!([place("bar:place", "bar")]));
    one.values_row = Some((0, one.providers[0].rows.rows[0].clone()));
    one.view = View::Folder(0, format!("{VALUES}bar:place"));
    assert_eq!(one.path().unwrap().here, "place");
}

/// A page reached by a row that left its section: Esc's key says the page it goes back to, not "back".
#[test]
fn a_jump_says_back_to_the_page_it_came_from() {
    let mut a = bar(json!([place("bar:place", "bar")]));
    a.came_from = vec![View::Home, View::Help];
    a.view = View::Section(0);
    assert_eq!(a.hint()[0].0.trim(), "back to help");
    // through settings, its parent: back
    a.came_from = vec![View::Home, View::Dest(spark_dialog::app::SETTINGS_DEST)];
    assert_eq!(a.hint()[0].0.trim(), "Back");
}
