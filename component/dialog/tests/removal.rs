// One removal everywhere (#a5-home-consistency, PR 4): F8 and Delete run the lit object's own removal; one with an undo
// asks nothing and Ctrl+Z walks back every one; one with none asks first. Red's conditions: Delete edits the words while
// the prompt has the keys, a held key counts once, and no question is the person's own key alone.
mod common;
use common::*;
use ratatui::crossterm::event::{KeyCode, KeyEvent, KeyEventKind, KeyModifiers};
use serde_json::{json, Value};
use spark_dialog::app::{App, HintKey, Item, Mode, View, Who, OWN_REMOVAL, REMOVALS};
use spark_dialog::mcp::Incoming;
use std::sync::mpsc::Receiver;
use std::sync::{Arc, Mutex};

type Calls = Arc<Mutex<Vec<(String, Value)>>>;

fn tool(name: &str, destructive: bool) -> Value {
    json!({"name": name, "title": name.replace('_', " "), "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}, "address": {"type": "string"}, "record": {"type": "string"}}},
        "annotations": {"readOnlyHint": false, "destructiveHint": destructive, "idempotentHint": false}})
}

/// A row with two steps of its own, the removal the last of them, as a provider writes it.
fn row(remove: &str, key: &str, name: &str) -> Value {
    json!({"id": format!("row:{name}"), "sign": "blank", "text": name, "columns": [], "tool": {"name": "open", "arguments": {key: name}},
        "more": [{"name": "rename", "arguments": {key: name}, "said": "rename"}, {"name": remove, "arguments": {key: name}, "said": "remove"}]})
}

/// A section of three objects whose removal is REMOVE, undone by BACK (none: no undo); what it was asked, in order.
fn section(label: &str, remove: &'static str, destructive: bool, back: Option<&'static str>) -> (App, Receiver<Incoming>, Calls) {
    let (mut app, rx, tx) = app_with(&[label]);
    let calls: Calls = Arc::default();
    let log = calls.clone();
    let key = if remove.starts_with("storage") { "address" } else { "name" };
    let rows = json!({"title": label, "state": "", "short": [], "rows": [row(remove, key, "one"), row(remove, key, "two"), row(remove, key, "three")]});
    let mut tools = vec![tool("open", false), tool("rename", false), tool("set", false), tool(remove, destructive)];
    tools.extend(back.map(|b| tool(b, false)));
    if back == Some("storage_restore") {
        tools.last_mut().unwrap()["_meta"] = json!({"spark-shell/approval": true});
    }
    let tools = json!(tools);
    let label = label.to_string();
    let ours = label.clone();
    app.servers.push(stub(
        0,
        &label,
        Box::new(move |v, send| {
            if let Some(r) = ordinary(&ours, v, &tools, &rows) {
                return send(r);
            }
            if v.get("method").and_then(Value::as_str) == Some("tools/call") {
                let (name, args) = (v["params"]["name"].as_str().unwrap().to_string(), v["params"]["arguments"].clone());
                log.lock().unwrap().push((name.clone(), args.clone()));
                let mut said = json!({"receipt": format!("{name} {}", args[key].as_str().unwrap_or(""))});
                if let Some(b) = back.filter(|_| name == remove) {
                    let mut undo = args.clone();
                    if b == "storage_restore" {
                        undo["record"] = json!("forget");
                    }
                    said["undo"] = json!({"name": b, "arguments": undo});
                }
                if name == "set" {
                    said["undo"] = json!({"name": "set", "arguments": {key: "before"}});
                }
                send(result(
                    &v["id"],
                    json!({"content": [{"type": "text", "text": said["receipt"]}], "structuredContent": said, "isError": false}),
                ));
            }
        }),
        tx,
    ));
    app.start();
    app.view = View::Section(0);
    app.came_from.push(View::Home);
    let there = pump(&mut app, &rx, |a| a.providers[0].tools.len() > 3 && a.providers[0].rows.rows.len() == 3);
    assert!(there, "{} tools, {} rows", app.providers[0].tools.len(), app.providers[0].rows.rows.len());
    (app, rx, calls)
}

fn light(app: &mut App, n: usize) {
    app.in_list = true;
    app.list_keys = true;
    app.sel = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(0, r) if *r == n))
        .expect("the row is a pick");
}

fn press(app: &mut App, rx: &Receiver<Incoming>, key: HintKey, calls: &Calls) {
    let before = calls.lock().unwrap().len();
    app.hint_key(key);
    assert!(
        pump(app, rx, |a| calls.lock().unwrap().len() > before && a.running.is_none()),
        "{key:?}: {:?} {:?}",
        app.mode,
        app.reply
    );
}

fn names(calls: &Calls) -> Vec<String> {
    calls
        .lock()
        .unwrap()
        .iter()
        .map(|(n, a)| format!("{n} {}", a["name"].as_str().or(a["address"].as_str()).unwrap_or("")))
        .collect()
}

#[test]
fn f8_and_delete_remove_the_lit_object_and_ctrl_z_walks_back_every_one() {
    let (mut app, rx, calls) = section("layout", "layout_delete", false, Some("layout_restore"));
    light(&mut app, 0);
    press(&mut app, &rx, HintKey::Trash, &calls);
    assert!(
        app.reply.as_ref().is_some_and(|r| r.undo && r.text == "layout_delete one"),
        "its receipt, with undo: {:?}",
        app.reply
    );
    light(&mut app, 1);
    press(&mut app, &rx, HintKey::Delete, &calls);
    // a setting changed in between, then another removal: the setting's undo goes with it, no removal's does
    app.run(step(&app, "set", json!({"name": "new"}), Who::Person, false));
    assert!(pump(&mut app, &rx, |a| a.running.is_none() && calls.lock().unwrap().len() == 3));
    light(&mut app, 2);
    press(&mut app, &rx, HintKey::Trash, &calls);
    for _ in 0..3 {
        assert!(app.undo_held());
        press(&mut app, &rx, HintKey::Undo, &calls);
    }
    assert!(!app.undo_held() && app.older.is_empty(), "every one is back, none is left");
    assert_eq!(
        names(&calls),
        [
            "layout_delete one",
            "layout_delete two",
            "set new",
            "layout_delete three",
            "layout_restore three",
            "layout_restore two",
            "layout_restore one"
        ]
    );
}

#[test]
fn a_settings_undo_goes_with_the_next_step_and_a_removals_stays() {
    let (mut app, rx, calls) = section("layout", "layout_delete", false, Some("layout_restore"));
    light(&mut app, 0);
    press(&mut app, &rx, HintKey::Trash, &calls);
    app.run(step(&app, "set", json!({"name": "new"}), Who::Person, false));
    assert!(pump(&mut app, &rx, |a| a.running.is_none() && calls.lock().unwrap().len() == 2));
    app.run(step(&app, "open", json!({"name": "two"}), Who::Person, false)); // it has no undo
    assert!(pump(&mut app, &rx, |a| a.running.is_none() && calls.lock().unwrap().len() == 3));
    press(&mut app, &rx, HintKey::Undo, &calls);
    assert_eq!(
        names(&calls).last().unwrap(),
        "layout_restore one",
        "the setting's undo went as it always did; the layout's did not"
    );
}

#[test]
fn delete_edits_the_words_while_the_prompt_has_the_keys() {
    let (mut app, _rx, calls) = section("layout", "layout_delete", false, Some("layout_restore"));
    app.set_draft("two");
    app.in_list = true; // the filter lit a row, and the words were never left
    app.sel = 0;
    app.list_keys = false;
    for at in [3, 1] {
        app.cursor = at;
        app.hint_key(HintKey::Delete);
    }
    assert_eq!((app.input.as_str(), calls.lock().unwrap().len()), ("to", 0), "a letter went, no layout did");
    assert!(app.running.is_none() && app.mode == Mode::Normal);
}

#[test]
fn delete_on_a_page_just_opened_removes_the_row_it_lit() {
    let (mut app, rx, calls) = section("clipboard", "clipboard_remove", false, Some("clipboard_restore"));
    app.pixels = true;
    app.in_list = true; // the first row lit, the keys not handed over yet, no word typed
    app.list_keys = false;
    app.sel = app.picks().iter().position(|it| matches!(it, Item::Row(0, 0))).unwrap();
    press(&mut app, &rx, HintKey::Delete, &calls);
    assert_eq!(names(&calls), ["clipboard_remove one"]);
}

#[test]
fn a_held_key_removes_once_and_still_repeats_in_the_words() {
    let (mut app, _rx, _calls) = section("layout", "layout_delete", false, Some("layout_restore"));
    let held = |code| KeyEvent::new_with_kind(code, KeyModifiers::NONE, KeyEventKind::Repeat);
    light(&mut app, 0);
    assert!(!app.takes(&held(KeyCode::Delete)) && !app.takes(&held(KeyCode::F(8))));
    assert!(app.takes(&held(KeyCode::Down)), "the other keys repeat");
    app.set_draft("words");
    app.list_keys = false;
    assert!(app.takes(&held(KeyCode::Delete)), "in the words it deletes letter after letter");
}

#[test]
fn a_removal_with_no_undo_asks_by_key_and_leaves_none() {
    let (mut app, rx, calls) = section("printers", "printers_remove", true, None);
    light(&mut app, 0);
    app.hint_key(HintKey::Delete);
    assert!(matches!(app.mode, Mode::Confirm(_)) && calls.lock().unwrap().is_empty(), "it asks first");
    app.hint_key(HintKey::Escape);
    assert!(app.mode == Mode::Normal && calls.lock().unwrap().is_empty(), "kept");
    light(&mut app, 0);
    app.hint_key(HintKey::Trash);
    app.hint_key(HintKey::Up);
    app.enter();
    assert!(pump(&mut app, &rx, |a| a.running.is_none() && calls.lock().unwrap().len() == 1));
    assert!(!app.undo_held(), "nothing to undo");
}

/// A step as its maker says who wants it: TYPED is true for words typed or said.
fn step(app: &App, name: &str, args: Value, who: Who, typed: bool) -> spark_dialog::app::Step {
    let call = spark_dialog::model::call(&json!({"name": name, "arguments": args})).unwrap();
    assert!(app.providers[0].tools.iter().any(|t| t.name == name));
    spark_dialog::app::Step {
        contract: None,
        prov: 0,
        call,
        who,
        line: name.into(),
        typed,
    }
}

#[test]
fn no_question_is_the_persons_own_key_alone() {
    for name in OWN_REMOVAL {
        let (app, _rx, _calls) = section("theme", name, true, None);
        let tool = app.providers[0].tools.iter().find(|t| t.name == name).unwrap().clone();
        assert!(tool.destructive, "the provider's hint stays: {name}");
        let asks = |who, typed| app.asks(&tool, &step(&app, name, json!({}), who, typed));
        assert!(!asks(Who::Person, false), "the key: {name}");
        assert!(asks(Who::Person, true), "typed or said: {name}");
        assert!(asks(Who::Model, false) && asks(Who::Undo, false), "a model's, and a planned undo: {name}");
    }
    for name in REMOVALS
        .iter()
        .filter(|n| !OWN_REMOVAL.contains(n) && !["layout_delete", "reminders_delete", "clipboard_remove"].contains(n))
    {
        let (app, _rx, _calls) = section("other", name, true, None);
        let tool = app.providers[0].tools.iter().find(|t| t.name == *name).unwrap();
        assert!(app.asks(tool, &step(&app, name, json!({}), Who::Person, false)), "nothing can undo it: {name}");
    }
}

#[test]
fn a_forgotten_drive_comes_back_on_ctrl_z_without_a_question_and_asks_anyone_else() {
    let (mut app, rx, calls) = section("storage", "storage_forget", true, Some("storage_restore"));
    light(&mut app, 0);
    press(&mut app, &rx, HintKey::Trash, &calls);
    let restore = app.providers[0].tools.iter().find(|t| t.name == "storage_restore").unwrap().clone();
    assert!(restore.approval, "the tool itself needs a yes");
    let planned = app.undo.clone().unwrap(); // what spark's undo is given: the same step
    app.run(planned);
    assert!(matches!(app.mode, Mode::Confirm(_)), "planned, it asks");
    app.hint_key(HintKey::Escape);
    assert!(app.undo_held(), "an undo let go is still at hand");
    press(&mut app, &rx, HintKey::Undo, &calls);
    assert_eq!(names(&calls), ["storage_forget one", "storage_restore one"]);
    // the undo of a connection let go is no forget's: it asks as before
    let other = step(&app, "storage_restore", json!({"address": "one"}), Who::Undo, false);
    app.undo = Some(other);
    app.hint_key(HintKey::Undo);
    assert!(matches!(app.mode, Mode::Confirm(_)), "{:?}", app.mode);
}

#[test]
fn a_category_of_apps_goes_by_f8_and_every_one_comes_back_in_turn() {
    use spark_dialog::apps::{Action, Page};
    let mut app = App::new(spark_dialog::app::Config::default(), &[]);
    let scratch = std::env::temp_dir().join(format!("removal-apps-{}", std::process::id()));
    app.apps.path = scratch.join("apps.json"); // never the apps.json of whoever runs it
    app.apps.prefs.categories = vec!["Work".into(), "Play".into(), "Other".into()];
    app.view = View::Apps;
    app.came_from.push(View::Home);
    app.apps.page = Page::Categories;
    let light = |app: &mut App, name: &str| {
        app.in_list = true;
        app.list_keys = true;
        let at = |it: &Item| matches!(it, Item::Apps(l) if matches!(&l.action, Some(Action::Category(c)) if c == name));
        app.sel = app.picks().iter().position(at).expect("the category is a pick");
    };
    light(&mut app, "Other");
    app.hint_key(HintKey::Trash);
    assert_eq!(app.apps.prefs.categories.len(), 3, "Other is where the rest go: it stays");
    for (name, key) in [("Work", HintKey::Trash), ("Play", HintKey::Delete)] {
        light(&mut app, name);
        app.hint_key(key);
        assert!(app.reply.as_ref().is_some_and(|r| r.undo), "{name}: {:?}", app.reply);
    }
    assert_eq!(app.apps.prefs.categories, ["Other"]);
    app.hint_key(HintKey::Undo);
    assert_eq!(app.apps.prefs.categories, ["Play", "Other"]);
    app.hint_key(HintKey::Undo);
    assert_eq!(app.apps.prefs.categories, ["Work", "Play", "Other"]);
    assert!(!app.undo_held());
    let _ = std::fs::remove_dir_all(&scratch);
}

/// An account's remove asks what becomes of its home folder (page-changes, accounts 5): a list of its three answers,
/// keep working first and lit, so Enter alone removes nothing; then the verb that keeps the home folder and the one
/// that deletes it. No note: the answers say it.
#[test]
fn an_account_s_remove_asks_keep_or_delete_the_home_folder_and_enter_alone_removes_nothing() {
    let (mut app, rx, calls) = section("accounts", "accounts_remove", true, None);
    let ask = |app: &mut App| {
        light(app, 0);
        app.hint_key(HintKey::Trash);
        assert!(matches!(app.mode, Mode::Confirm(_)), "{:?}", app.mode);
        let picks: Vec<Item> = app.picks();
        assert!(
            matches!(&picks[..], [Item::Question(false), Item::Question(true), Item::QuestionOther]),
            "{picks:?}"
        );
        assert!(matches!(picks.get(app.sel), Some(Item::Question(false))), "keep working is lit first");
        assert_eq!(
            (app.question_verb(), app.question_other()),
            ("remove, keep the home folder".into(), "remove and delete the home folder".into())
        );
        // its path is the action, remove, never the answer's words (the coordinator, 2026-12-25: grace / remove)
        assert_eq!(app.path().map(|p| p.here), Some("remove".to_string()));
    };
    ask(&mut app);
    app.enter();
    assert!(
        matches!(app.mode, Mode::Normal) && calls.lock().unwrap().is_empty(),
        "Enter alone removes nothing"
    );
    for (pick, home) in [(2, Some("delete")), (1, None)] {
        ask(&mut app);
        app.sel = pick;
        let before = calls.lock().unwrap().len();
        app.enter();
        assert!(pump(&mut app, &rx, |a| calls.lock().unwrap().len() > before && a.running.is_none()));
        let (name, args) = calls.lock().unwrap().last().cloned().unwrap();
        assert_eq!(
            (name.as_str(), args["name"].as_str(), args["home"].as_str()),
            ("accounts_remove", Some("one"), home)
        );
    }
}
