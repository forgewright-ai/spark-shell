// A pick that leaves its list before its step runs, made while the last step has not answered, was dropped: the list
// closed, run() refused with the wait note, and nothing ran. The pick is refused where it stands instead: the list,
// the light and the words stay, and Enter picks it again once the answer is in. Nothing is held to run later.
mod common;
use common::{app_with, ordinary, pump, stub};
use serde_json::{json, Value};
use spark_dialog::app::{App, Item, Picking, Step, View, Who, VALUES};
use spark_dialog::mcp::Incoming;
use spark_dialog::model;
use std::sync::mpsc::Receiver;

const WAIT: &str = "wait for the current action's result";
const MODES: &str = "spark-shell://clock/rows/modes";

fn tools() -> Value {
    let text = json!({"type": "string"});
    let schema = json!({"type": "object", "properties": {"mode": text, "path": text, "to": text}});
    let tool = |name: &str, approval: bool| json!({"name": name, "title": name.replace('_', " "), "inputSchema": schema, "annotations": {"destructiveHint": false}, "_meta": {"spark-shell/approval": approval}});
    json!([
        tool("clock_mode", false),
        tool("clock_sound", false),
        tool("clock_lap", false),
        tool("clock_face", true)
    ])
}

fn section() -> Value {
    json!({"title": "clock", "rows": [
        {"id": "clock:time", "text": "time", "line": "12:00"},
        {"id": "clock:stopwatch", "sign": "runs", "text": "stopwatch", "tool": {"name": "clock_mode", "arguments": {"mode": "run"}},
         "more": [{"name": "clock_lap", "arguments": {}}], "columns": [], "children": null},
        {"id": "clock:face", "text": "face", "step": {"values": [{"shown": "round", "sent": "round"}, {"shown": "square", "sent": "square"}],
         "at": 0, "set": {"name": "clock_face", "arguments": {}}, "key": "mode", "words": ["back", "next"], "kind": "pick"}}]})
}

/// A clock with its tools and rows read, and a step sent and not yet answered.
fn clock_with_a_step_running() -> (App, Receiver<Incoming>) {
    let (mut app, rx, tx) = app_with(&["clock"]);
    let (tools, rows) = (tools(), section());
    app.servers.push(stub(
        0,
        "clock",
        Box::new(move |v, send| {
            if let Some(r) = ordinary("clock", v, &tools, &rows) {
                send(r);
            }
        }),
        tx,
    ));
    app.start();
    assert!(pump(&mut app, &rx, |a| a.providers[0].ready && !a.providers[0].tools.is_empty()));
    let last = Step {
        contract: None,
        prov: 0,
        call: model::call(&json!({"name": "clock_lap", "arguments": {}})).unwrap(),
        who: Who::Person,
        line: "lap".into(),
        typed: false,
    };
    app.running = Some((0, 9999, last));
    app.view = View::Section(0);
    (app, rx)
}

fn note(app: &App) -> Option<&str> {
    app.reply.as_ref().map(|r| r.text.as_str())
}

fn running(app: &App) -> Option<&str> {
    app.running.as_ref().map(|(_, _, s)| s.call.name.as_str())
}

/// The folder's row `id` lit.
fn light(app: &mut App, id: &str) {
    let n = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Folder(i) if app.folder.as_ref().unwrap().2.rows[*i].id == id))
        .unwrap_or_else(|| panic!("no row {id} in {:?}", app.picks()));
    (app.in_list, app.sel) = (true, n);
}

/// A list of choices open over the section, each a row that goes back with its pick.
fn choices_open(app: &mut App) {
    let rows = json!({"title": "mode", "rows": [
        {"id": "m:1", "sign": "check", "text": "clock", "tool": null, "back": true},
        {"id": "m:2", "sign": "blank", "text": "stopwatch", "tool": {"name": "clock_mode", "arguments": {"mode": "stopwatch"}}, "back": true}]});
    app.view = View::Folder(0, MODES.into());
    app.came_from = vec![View::Section(0)];
    app.folder = Some((0, MODES.into(), model::rows(&rows.to_string()).unwrap()));
}

#[test]
fn a_choice_picked_while_a_step_runs_stays_in_its_list_and_enter_picks_it_again() {
    let (mut app, _rx) = clock_with_a_step_running();
    choices_open(&mut app);
    light(&mut app, "m:2");
    app.enter();
    assert_eq!(note(&app), Some(WAIT));
    assert_eq!(app.view, View::Folder(0, MODES.into()), "the list closed and the pick was dropped");
    assert!(
        app.in_list && matches!(app.picks().get(app.sel), Some(Item::Folder(1))),
        "the light left the choice"
    );
    assert_eq!(running(&app), Some("clock_lap"), "the step running was replaced");
    assert!(app.queue.is_empty(), "the pick was held to run later");
    // the answer in: the same Enter picks it
    app.running = None;
    app.enter();
    assert_eq!(app.view, View::Section(0), "the pick did not go back to its row's page");
    assert_eq!(running(&app), Some("clock_mode"), "the pick did not run: {:?}", app.reply);
}

#[test]
fn words_that_found_a_choice_come_back_when_the_pick_waits() {
    let (mut app, _rx) = clock_with_a_step_running();
    choices_open(&mut app);
    app.in_list = false;
    for c in "stopw".chars() {
        app.typed(c);
    }
    assert!(app.in_list, "the words lit no row");
    app.enter();
    assert_eq!(note(&app), Some(WAIT));
    assert_eq!(app.view, View::Folder(0, MODES.into()), "the list closed and the pick was dropped");
    assert_eq!(app.input, "stopw", "the words that found the choice were lost");
}

#[test]
fn a_file_picked_while_a_step_runs_keeps_the_pick_open() {
    let (mut app, _rx) = clock_with_a_step_running();
    let uri = "spark-shell://clock/rows/sounds";
    let rows = json!({"title": "sounds", "rows": [
        {"id": "f:bell", "text": "bell.ogg", "tool": {"name": "clock_open", "arguments": {"path": "/srv/sounds/bell.ogg"}}}]});
    app.picking = Some(Picking {
        back: View::Section(0),
        depth: 0,
        prov: 0,
        tool: "clock_sound".into(),
        types: vec!["ogg".into()],
        arguments: serde_json::Map::new(),
        step: None,
        field: String::new(),
        what: String::new(),
    });
    app.view = View::Folder(0, uri.into());
    app.came_from = vec![View::Section(0)];
    app.folder = Some((0, uri.into(), model::rows(&rows.to_string()).unwrap()));
    light(&mut app, "f:bell");
    app.enter();
    assert_eq!(note(&app), Some(WAIT));
    assert!(app.picking.is_some(), "the pick closed and the file was dropped");
    assert_eq!(app.view, View::Folder(0, uri.into()), "the files closed");
    assert!(
        app.in_list && matches!(app.picks().get(app.sel), Some(Item::Folder(0))),
        "the light left the file"
    );
    app.running = None;
    app.enter();
    assert!(app.picking.is_none() && app.view == View::Section(0), "the pick did not come back to its page");
    let sent = app
        .running
        .as_ref()
        .map(|(_, _, s)| (s.call.name.as_str(), s.call.arguments.get("path").and_then(Value::as_str)));
    assert_eq!(sent, Some(("clock_sound", Some("/srv/sounds/bell.ogg"))), "{:?}", app.reply);
}

#[test]
fn a_folder_picked_here_while_a_step_runs_keeps_the_pick_open() {
    let (mut app, _rx) = clock_with_a_step_running();
    let uri = "spark-shell://clock/rows/folders";
    let rows = json!({"title": "sounds", "here": "/srv/sounds", "rows": [
        {"id": "f:bell", "text": "bell.ogg", "tool": {"name": "clock_open", "arguments": {"path": "/srv/sounds/bell.ogg"}}}]});
    let step = Step {
        contract: None,
        prov: 0,
        call: model::call(&json!({"name": "clock_sound", "arguments": {"path": "/srv/a.ogg"}})).unwrap(),
        who: Who::Person,
        line: "sound".into(),
        typed: false,
    };
    app.picking = Some(Picking {
        back: View::Section(0),
        depth: 0,
        prov: 0,
        tool: String::new(),
        types: vec![],
        arguments: serde_json::Map::new(),
        step: Some(step),
        field: "to".into(),
        what: "copy here".into(),
    });
    app.view = View::Folder(0, uri.into());
    app.came_from = vec![View::Section(0)];
    app.folder = Some((0, uri.into(), model::rows(&rows.to_string()).unwrap()));
    (app.in_list, app.sel) = (true, 0);
    assert_eq!(app.picks()[0], Item::Here);
    app.enter();
    assert_eq!(note(&app), Some(WAIT));
    assert!(
        app.picking.as_ref().is_some_and(|pk| pk.step.is_some()),
        "the pick closed and the folder was dropped"
    );
    assert_eq!(app.came_from, vec![View::Section(0)], "the way back was cut");
    app.running = None;
    app.enter();
    assert!(app.picking.is_none());
    let sent = app
        .running
        .as_ref()
        .map(|(_, _, s)| (s.call.name.as_str(), s.call.arguments.get("to").and_then(Value::as_str)));
    assert_eq!(sent, Some(("clock_sound", Some("/srv/sounds"))), "{:?}", app.reply);
}

#[test]
fn a_step_picked_from_a_rows_steps_while_a_step_runs_keeps_the_steps_open() {
    let (mut app, _rx) = clock_with_a_step_running();
    let row = app.providers[0].rows.rows.iter().find(|r| r.id == "clock:stopwatch").cloned().unwrap();
    app.steps_row = Some(row);
    app.came_from = vec![View::Section(0)];
    app.view = View::Steps(0);
    let n = app.picks().iter().position(|it| matches!(it, Item::StepOf(1))).expect("the row's second step");
    (app.in_list, app.sel) = (true, n);
    app.running.as_mut().unwrap().2.call.name = "clock_mode".into();
    app.enter();
    assert_eq!(note(&app), Some(WAIT));
    assert_eq!(app.view, View::Steps(0), "the steps closed and the pick was dropped");
    assert!(
        app.steps_row.is_some() && matches!(app.picks().get(app.sel), Some(Item::StepOf(1))),
        "the light left the step"
    );
    app.running = None;
    app.enter();
    assert_eq!(app.view, View::Section(0));
    assert_eq!(running(&app), Some("clock_lap"), "the step did not run: {:?}", app.reply);
}

// A setting's name picked from its list goes back to the row and is set in place; a tool that needs the person's
// grant goes the way of a step, and was refused after the list had closed.
#[test]
fn a_name_whose_tool_needs_a_grant_stays_in_its_list_with_the_words_that_found_it() {
    let (mut app, _rx) = clock_with_a_step_running();
    assert!(app.providers[0].tools.iter().any(|t| t.name == "clock_face" && t.approval));
    let n = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(0, r) if app.providers[0].rows.rows[*r].id == "clock:face"))
        .unwrap();
    (app.in_list, app.sel) = (true, n);
    app.enter();
    let names = format!("{VALUES}clock:face");
    assert_eq!(app.view, View::Folder(0, names.clone()), "the names did not open: {:?}", app.reply);
    app.in_list = false;
    for c in "squ".chars() {
        app.typed(c);
    }
    assert!(app.in_list, "the words lit no name");
    app.enter();
    assert_eq!(note(&app), Some(WAIT));
    assert_eq!(app.view, View::Folder(0, names), "the names closed and the pick was dropped");
    assert_eq!(app.input, "squ", "the words that found the name were lost");
    assert_eq!(running(&app), Some("clock_lap"));
}
