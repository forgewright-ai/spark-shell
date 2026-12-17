// The clipboard's history page (A4): its rows as lib/clipboard.py writes them. Enter copies, Delete removes the lit
// entry, the prompt keeps Delete for a letter at its cursor, and the entries never leave the page: not in Home's
// search, not in what a model is handed.
mod common;
use serde_json::{json, Value};
use spark_dialog::app::{App, Config, HintKey, Item, Provider, View};
use spark_dialog::model;

fn entry(id: &str, text: &str) -> Value {
    let remove = json!({"name": "clipboard_remove", "arguments": {"id": id}});
    json!({"id": format!("clipboard:entry:{id}"), "sign": "blank", "text": text, "columns": [],
        "tool": {"name": "clipboard_copy", "arguments": {"id": id}},
        "more": [{"name": "clipboard_remove", "arguments": {"id": id}, "said": "remove"}], "delete": remove, "object": true})
}

fn page() -> App {
    let mut app = App::new(
        Config {
            model: true,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("clipboard");
    p.rows = model::rows(
        &json!({"title": "clipboard", "state": "on", "private": true, "short": [], "rows": [
            entry("a1", "git status"),
            entry("b2", "ssh box.local"),
            {"id": "clipboard:clear", "sign": "blank", "text": "clear history", "columns": [], "more": [],
             "tool": {"name": "clipboard_clear", "arguments": {}}}
        ]})
        .to_string(),
    )
    .unwrap();
    let person = json!({"spark-shell/person": true});
    let undoable = json!({"destructiveHint": false});
    p.tools = model::tools(&json!({"tools": [
        {"name": "clipboard_copy", "_meta": person, "annotations": undoable}, {"name": "clipboard_remove", "_meta": person, "annotations": undoable},
        {"name": "clipboard_clear", "_meta": person, "annotations": undoable}, {"name": "clipboard_restore", "_meta": person, "annotations": undoable}
    ]}));
    p.ready = true;
    app.providers.push(p);
    // a provider that takes the call and says nothing: the step stands as running, as it does until its answer
    let (tx, _rx) = std::sync::mpsc::sync_channel(16);
    app.servers.push(common::stub(0, "clipboard", Box::new(|_, _| {}), tx));
    app
}

fn on_page(app: &mut App) {
    app.view = View::Section(0);
    app.came_from.push(View::Home);
    app.in_list = true;
    app.sel = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(0, 1)))
        .expect("ssh box.local is a pick");
}

#[test]
fn with_nothing_to_copy_the_key_bar_offers_no_copy_and_no_remove() {
    let mut app = page();
    on_page(&mut app);
    let bar = |app: &App| -> Vec<String> { app.hint().into_iter().map(|h| h.0.trim().to_string()).collect() };
    assert!(
        bar(&app).iter().any(|w| w == "Copy") && bar(&app).iter().any(|w| w == "Remove"),
        "{:?}",
        bar(&app)
    );
    let note = json!({"title": "clipboard", "state": "off", "private": true, "short": [], "rows": [
        {"id": "clipboard:off", "sign": "blank", "text": "clipboard history is off", "columns": [], "more": [], "muted": true}]});
    app.providers[0].rows = model::rows(&note.to_string()).unwrap();
    assert!(!bar(&app).iter().any(|w| w == "Copy" || w == "Remove"), "{:?}", bar(&app));
}

fn ran(app: &App) -> Option<(String, Value)> {
    app.running
        .as_ref()
        .map(|(_, _, step)| (step.call.name.clone(), step.call.arguments.clone().into()))
}

#[test]
fn delete_removes_the_lit_entry() {
    let mut app = page();
    on_page(&mut app);
    app.hint_key(HintKey::Delete);
    assert_eq!(ran(&app), Some(("clipboard_remove".into(), json!({"id": "b2"}))));
}

#[test]
fn delete_after_a_filter_removes_the_lit_entry_and_a_letter_at_the_cursor_stays_the_prompts() {
    let mut app = page();
    on_page(&mut app);
    app.set_draft("ssh");
    app.in_list = true;
    app.sel = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(0, 1)))
        .expect("the filter keeps ssh box.local");
    app.cursor = 1; // a row lit, and a letter at the cursor: Delete takes the letter
    app.hint_key(HintKey::Delete);
    assert_eq!(app.input, "sh");
    assert!(app.running.is_none());
    app.cursor = app.input.chars().count(); // nothing at the cursor: Down lights the entry, Delete removes it
    app.in_list = true;
    app.sel = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(0, 1)))
        .expect("the filter keeps ssh box.local");
    app.hint_key(HintKey::Delete);
    assert!(app.running.is_none(), "the words still have the keys: nothing is removed");
    app.list_keys = true; // Down hands the list the keys
    app.hint_key(HintKey::Delete);
    assert_eq!(ran(&app).map(|(n, _)| n), Some("clipboard_remove".into()));
}

#[test]
fn a_row_without_a_delete_of_its_own_leaves_delete_to_the_prompt() {
    let mut app = page();
    on_page(&mut app);
    app.sel = app.picks().iter().position(|it| matches!(it, Item::Row(0, 2))).unwrap(); // clear history
    app.hint_key(HintKey::Delete);
    assert!(app.running.is_none());
}

#[test]
fn the_key_bar_says_copy_and_remove() {
    let mut app = page();
    on_page(&mut app);
    let hint = app.hint();
    assert!(hint.contains(&("Delete".into(), true)), "{hint:?}");
    assert!(hint.contains(&("Enter".into(), true)), "{hint:?}");
}

#[test]
fn entries_are_never_found_at_home_nor_handed_to_a_model() {
    let mut app = page();
    app.view = View::Home;
    app.set_draft("git status");
    assert!(!app.picks().iter().any(|it| matches!(it, Item::Row(0, _))), "{:?}", app.picks());
    assert!(!app
        .candidates()
        .iter()
        .any(|(_, said)| said.contains("git status") || said.contains("ssh box.local")));
}

#[test]
fn an_entry_keeps_its_own_words() {
    // a copy is the person's text: the catalog never turns it into another language's words
    let rows = model::rows(&json!({"title": "clipboard", "rows": [entry("c3", "settings")], "short": []}).to_string()).unwrap();
    assert_eq!(rows.rows[0].text, "settings");
}

#[test]
fn a_click_lights_an_entry_a_second_copies_it_and_remove_in_the_key_bar_takes_the_lit_one() {
    // the mouse and a finger: an entry is an object, as a file is; clear history is a menu's row and acts on one click
    let t0 = std::time::Instant::now();
    let mut app = page();
    on_page(&mut app);
    let ssh = app.sel;
    app.clicked(ssh, t0);
    assert!(app.running.is_none(), "one click lights the entry: {:?}", ran(&app));
    app.hint_key(HintKey::Delete); // Remove, clicked or touched in the key bar
    assert_eq!(ran(&app), Some(("clipboard_remove".into(), json!({"id": "b2"}))));

    let mut app = page();
    on_page(&mut app);
    app.clicked(ssh, t0);
    app.clicked(ssh, t0 + std::time::Duration::from_millis(200));
    assert_eq!(ran(&app), Some(("clipboard_copy".into(), json!({"id": "b2"}))));

    let mut app = page();
    on_page(&mut app);
    let clear = app.picks().iter().position(|it| matches!(it, Item::Row(0, 2))).unwrap();
    app.clicked(clear, t0);
    assert_eq!(ran(&app).map(|(n, _)| n), Some("clipboard_clear".into()));
}
