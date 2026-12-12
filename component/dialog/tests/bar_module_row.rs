//! A module's own settings from its row on the bar's page (#a5-bar-module-row): the open key and the row's actions
//! open the page of its own settings, and Esc comes back to that row; a module with none has no such action.

use serde_json::{json, Value};
use spark_dialog::app::{App, Config, HintKey, Item, View};
use spark_dialog::model;

/// A module's row as the shell's rows give it: its values, its moves, and its settings step where it has a page.
fn module(name: &str, text: &str, page: Option<&str>) -> Value {
    let values: Vec<Value> = ["hidden", "shown"].iter().map(|s| json!({"shown": s, "sent": s})).collect();
    let more: Vec<Value> = page
        .map(|p| json!({"name": "bar_settings", "arguments": {"name": name, "page": p}, "said": "its settings"}))
        .into_iter()
        .collect();
    json!({"id": format!("bar:row:module-{name}"), "sign": "blank", "text": text, "tool": null, "group": "network", "more": more,
        "step": {"values": values, "at": 1, "set": {"name": "bar_module", "arguments": {"name": name}}, "key": "to", "words": ["less", "more"]},
        "place": {"up": {"name": "bar_move", "arguments": {"name": name, "to": "left"}}, "down": {"name": "bar_move", "arguments": {"name": name, "to": "right"}}}})
}

fn provider(label: &str, rows: Value) -> spark_dialog::app::Provider {
    let mut p = spark_dialog::app::Provider::new(label);
    p.ready = true;
    p.rows = model::rows(&json!({"title": label, "rows": rows}).to_string()).unwrap();
    p
}

/// The bar's page with wi-fi, the volume, bluetooth, the time and the processor on it; this machine has the wi-fi
/// and the sound pages, and no bluetooth page.
fn bar_page(lit: &str) -> App {
    let mut a = App::new(Config::default(), &[]);
    let bar = provider(
        "bar",
        json!([
            module("wifi", "wi-fi", Some("wifi")),
            module("out", "volume", Some("sound")),
            module("bt", "bluetooth", Some("bt")),
            module("clock", "time", Some("clock")),
            module("cpu", "cpu", None)
        ]),
    );
    let wifi = provider("wifi", json!([{"id": "wifi:row:on", "sign": "blank", "text": "wi-fi on", "tool": null}]));
    let sound = provider("sound", json!([{"id": "sound:row:out", "sign": "blank", "text": "output", "tool": null}]));
    a.providers = vec![bar, wifi, sound];
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    a.in_list = true;
    a.sel = pick_of(&a, lit);
    a
}

fn pick_of(app: &App, text: &str) -> usize {
    app.picks()
        .iter()
        .position(|it| matches!(it, Item::Row(p, r) if app.providers[*p].rows.rows[*r].text == text))
        .unwrap_or_else(|| panic!("no row {text}"))
}

fn lit_text(app: &App) -> String {
    match app.picks().get(app.sel) {
        Some(Item::Row(p, r)) => app.providers[*p].rows.rows[*r].text.clone(),
        other => panic!("no row lit: {other:?}"),
    }
}

/// Opened by the open key, then Esc: the module's page, and back on its row of the bar's page.
fn opens_by_key(lit: &str, page: View) {
    let mut a = bar_page(lit);
    a.hint_key(HintKey::Open);
    assert_eq!(a.view, page, "{lit}: the open key opens its settings");
    a.escape();
    assert_eq!(
        (a.view.clone(), lit_text(&a), a.in_list),
        (View::Section(0), lit.to_string(), true),
        "{lit}: Esc comes back to its row"
    );
}

#[test]
fn the_open_key_on_a_module_opens_its_own_settings_and_esc_comes_back_to_its_row() {
    opens_by_key("wi-fi", View::Section(1));
    opens_by_key("volume", View::Section(2));
    opens_by_key("time", View::Dest(spark_dialog::app::CALENDAR_DEST));
}

#[test]
fn the_actions_of_a_module_hold_its_settings_and_running_it_comes_back_to_its_row() {
    let mut a = bar_page("wi-fi");
    a.hint_key(HintKey::Actions); // a right click shows the same actions
    assert!(matches!(a.view, View::Steps(0)), "{:?}", a.view);
    let words: Vec<String> = a
        .steps_row
        .as_ref()
        .map(|r| r.tool.iter().chain(r.more.iter()).map(|c| a.step_words(c)).collect())
        .unwrap_or_default();
    assert_eq!(words, ["its settings"]);
    a.sel = 0;
    a.enter();
    assert_eq!(a.view, View::Section(1), "the step opens the page of wi-fi");
    a.escape();
    assert_eq!(
        (a.view.clone(), lit_text(&a)),
        (View::Section(0), "wi-fi".to_string()),
        "and Esc comes back to its row"
    );
}

#[test]
fn a_module_with_no_settings_of_its_own_has_no_such_action() {
    let mut a = bar_page("cpu");
    a.hint_key(HintKey::Open);
    assert_eq!(
        (a.view.clone(), lit_text(&a)),
        (View::Section(0), "cpu".to_string()),
        "the open key opens nothing here"
    );
    a.hint_key(HintKey::Actions);
    assert_eq!(a.view, View::Section(0), "and the row has no actions: no settings step");
}

#[test]
fn a_page_this_machine_lacks_is_said_and_the_row_stays_lit() {
    let mut a = bar_page("bluetooth");
    a.hint_key(HintKey::Open);
    assert_eq!((a.view.clone(), lit_text(&a)), (View::Section(0), "bluetooth".to_string()));
    assert_eq!(a.reply.as_ref().map(|r| r.text.as_str()), Some("this computer has no bluetooth page"));
}

#[test]
fn help_lists_the_key_that_opens_a_modules_settings() {
    let keys = spark_dialog::help::keys();
    assert!(
        keys.iter()
            .any(|k| k.group == "bar" && k.words == "open the lit module's own settings" && k.actions == [HintKey::Open]),
        "Help's bar keys"
    );
}
