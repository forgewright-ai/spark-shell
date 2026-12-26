//! No page of one row (cyan's ruling for the first-hour steps, 2026-12-25): where a setting's page would hold one step
//! or one fact and nothing else, the settings list's row carries it and the page does not open. The step: its word in
//! the line's place, no chevron, Enter's word the hint, Enter runs it. The fact: the row dimmed, no chevron, Enter has
//! no word. Every way to the page (Enter, search, the bar, a link) lands on the list with the row lit.
mod common;
use serde_json::{json, Value};
use spark_dialog::app::{App, Config, HintKey, Item, Provider, View, SETTINGS, SETTINGS_DEST};
use spark_dialog::model;

fn wifi(rows: Value) -> App {
    let mut app = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("wifi");
    p.rows = model::rows(&json!({"title": "wifi", "rows": rows}).to_string()).unwrap();
    let opens = json!({"spark-shell/opens": true, "spark-shell/person": true});
    p.tools = model::tools(&json!({"tools": [{"name": "wifi_setup", "title": "wifi setup", "_meta": opens,
        "annotations": {"destructiveHint": false}}]}));
    p.ready = true;
    app.providers.push(p);
    let (tx, _rx) = std::sync::mpsc::sync_channel(16);
    app.servers.push(common::stub(0, "wifi", Box::new(|_, _| {}), tx));
    app.view = View::Dest(SETTINGS_DEST);
    app.came_from = vec![View::Home];
    light(&mut app);
    app
}

fn step() -> Value {
    json!([{"id": "wifi:row:setup", "sign": "blank", "text": "set up wi-fi", "columns": [], "more": [],
        "tool": {"name": "wifi_setup", "arguments": {}, "said": "set up"}, "row_kind": "does"}])
}

fn fact(value: &str) -> Value {
    json!([{"id": "wifi:row:service", "sign": "blank", "text": "wi-fi", "columns": [value], "more": [], "tool": null,
        "muted": true, "row_kind": "fact"}])
}

fn setting() -> usize {
    SETTINGS.iter().position(|s| s.0 == "wifi").unwrap()
}

fn light(app: &mut App) {
    let at = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Setting(i) if *i == setting()))
        .expect("wi-fi on the list");
    (app.in_list, app.sel, app.list_keys) = (true, at, true);
}

fn lit_setting(app: &App) -> bool {
    app.view == View::Dest(SETTINGS_DEST) && app.in_list && matches!(app.picks().get(app.sel), Some(Item::Setting(i)) if *i == setting())
}

fn enter_word(app: &App) -> Option<String> {
    app.key_places(0).map(|p| p.enter.word.trim().to_string()).filter(|w| !w.is_empty())
}

#[test]
fn the_step_is_the_list_rows_word_and_enter_runs_it() {
    let mut app = wifi(step());
    let it = Item::Setting(setting());
    assert_eq!(spark_dialog::ui::setting_words_of(&app, "wifi"), "set up");
    assert!(!app.opens_page(&it), "no chevron");
    assert_eq!(enter_word(&app).as_deref(), Some("set up"));
    app.hint_key(HintKey::Enter);
    let ran = app.running.as_ref().map(|(_, _, s)| s.call.name.clone());
    assert_eq!(ran.as_deref(), Some("wifi_setup"), "one Enter starts the step: its window opens");
    assert_eq!(app.view, View::Dest(SETTINGS_DEST), "no page opened");
}

#[test]
fn each_fact_is_the_list_rows_value_and_enter_does_nothing() {
    for value in [
        "no wi-fi service is running",
        "managed by networkd",
        "excluded by a setting",
        "needs an administrator",
    ] {
        let mut app = wifi(fact(value));
        assert_eq!(spark_dialog::ui::setting_words_of(&app, "wifi"), value);
        assert!(!app.opens_page(&Item::Setting(setting())), "no chevron");
        assert_eq!(enter_word(&app), None, "Enter has no word");
        app.hint_key(HintKey::Enter);
        assert!(app.running.is_none() && lit_setting(&app), "{value}: nothing runs and no page opens");
    }
}

#[test]
fn working_wifi_opens_its_page() {
    let mut app = wifi(json!([
        {"id": "wifi:row:power", "sign": "blank", "text": "wi-fi", "columns": ["on"], "more": [], "tool": null},
        {"id": "wifi:row:net", "sign": "blank", "text": "home", "columns": [], "more": [], "tool": null}]));
    assert!(app.opens_page(&Item::Setting(setting())));
    app.hint_key(HintKey::Enter);
    assert_eq!(app.view, View::Section(0));
}

#[test]
fn every_way_to_the_page_lands_on_the_list_with_the_row_lit() {
    for rows in [step(), fact("no wi-fi service is running")] {
        // the bar's wi-fi cell and a link: the section's page asked for
        let mut app = wifi(rows.clone());
        app.view = View::Home;
        app.in_list = false;
        app.go_to("wifi");
        assert!(lit_setting(&app), "the section asked for: {:?}", app.view);
        assert!(app.running.is_none(), "landing runs nothing");
        // search: the setting found by its name, then Enter
        let mut app = wifi(rows);
        app.view = View::Home;
        app.set_draft("wi-fi");
        let at = app.picks().iter().position(|it| matches!(it, Item::Setting(i) if *i == setting()));
        if let Some(at) = at {
            (app.in_list, app.sel, app.list_keys) = (true, at, true);
            app.hint_key(HintKey::Enter);
            assert_ne!(app.view, View::Section(0), "search never opens the page of one row");
        }
    }
}

/// The rule is for opening a page, never for closing one under a person's hands: an open page whose rows shrink to
/// one fact (the radio just turned on, NetworkManager restarting) stays open (the security reviewer, 2026-12-25).
#[test]
fn an_open_page_whose_rows_become_one_fact_stays_open() {
    let mut app = wifi(json!([
        {"id": "wifi:row:power", "sign": "blank", "text": "wi-fi", "columns": ["on"], "more": [], "tool": null},
        {"id": "wifi:row:net", "sign": "blank", "text": "home", "columns": [], "more": [], "tool": null}]));
    app.hint_key(HintKey::Enter);
    assert_eq!(app.view, View::Section(0));
    app.providers[0].rows = model::rows(&json!({"title": "wifi", "rows": fact("not available")}).to_string()).unwrap();
    app.hint_key(HintKey::Down);
    app.hint_key(HintKey::Up);
    assert_eq!(app.view, View::Section(0), "the page stays open");
}
