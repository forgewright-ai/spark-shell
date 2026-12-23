// Words typed over a page while its section is read again stay as typed (#450): the timer proof's "start eggs" step
// typed over a ready Calendar on a loaded runner as the clock section was re-read, and no timer started. This holds
// the page's side: the answer of a re-read replaces the rows, never the words.
mod common;
use common::{app_with, ordinary, pump, stub};
use serde_json::json;
use spark_dialog::app::{Staged, Step, View, Who, CALENDAR_DEST};
use spark_dialog::model;
use spark_dialog::reply::Mark;
use std::sync::{Arc, Mutex};

// #450's cause, found from the proof's picture: Enter on "timer 5m eggs" over the Calendar while the tea timer's own
// step had not yet answered. calendar_timer() clears the line before it hands the step on, and run() refuses with "wait
// for the current action's result" without giving the words back, where request() keeps them. A person on a slow
// machine who types the next thing before the last one answers loses what they typed.
#[test]
fn words_typed_for_a_timer_while_a_step_runs_stay_on_the_line() {
    let (mut app, rx, tx) = app_with(&["clock"]);
    let tools = json!([{"name": "timer_start", "title": "timer start LENGTH", "inputSchema": {"type": "object", "properties": {"length": {"type": "string"}}, "required": ["length"]}, "annotations": {"destructiveHint": false}}]);
    let rows = json!({"title": "clock", "rows": [
        {"id": "clock:new", "sign": "opens", "text": "new timer", "tool": {"name": "timer_start", "arguments": {}, "ask": ["length"]}, "more": [], "columns": [], "children": null, "group": "timers"}]});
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
    // the tea timer's step, sent and not yet answered
    let tea = Step {
        contract: None,
        prov: 0,
        call: model::call(&json!({"name": "timer_start", "arguments": {"length": "10m tea"}})).unwrap(),
        who: Who::Person,
        line: "timer 10m tea".into(),
        typed: true,
    };
    app.running = Some((0, 9999, tea));
    app.view = View::Dest(CALENDAR_DEST);
    app.in_list = false;
    for c in "timer 5m eggs".chars() {
        app.typed(c);
    }
    app.enter();
    assert_eq!(
        app.input, "timer 5m eggs",
        "the words typed for the next timer were lost while the last step ran"
    );
}

#[test]
fn words_typed_over_the_calendar_outlive_a_reread_of_its_section() {
    let (mut app, rx, tx) = app_with(&["clock"]);
    let reads = Arc::new(Mutex::new(0usize));
    let seen = reads.clone();
    let rows = json!({"rows": [{"id": "clock:time", "text": "time", "line": "12:00"}]});
    app.servers.push(stub(
        0,
        "clock",
        Box::new(move |v, send| {
            if v.get("method").and_then(|m| m.as_str()) == Some("resources/read") {
                *seen.lock().unwrap() += 1;
            }
            if let Some(r) = ordinary("clock", v, &json!([]), &rows) {
                send(r);
            }
        }),
        tx,
    ));
    app.start();
    assert!(pump(&mut app, &rx, |a| a.providers[0].ready), "the clock section never answered its first read");
    app.view = View::Dest(CALENDAR_DEST);
    for c in "timer 5m eggs".chars() {
        app.typed(c);
    }
    assert_eq!(app.input, "timer 5m eggs");
    let before = *reads.lock().unwrap();
    app.providers[0].dirty = true; // the section said its rows changed: the next tick reads it again
    let landed = {
        let reads = reads.clone();
        pump(&mut app, &rx, move |a| *reads.lock().unwrap() > before && !a.providers[0].reading)
    };
    assert!(landed, "the re-read never went out and came back");
    assert_eq!(
        app.input, "timer 5m eggs",
        "the words typed over the Calendar were lost when the re-read landed"
    );
    assert!(matches!(app.view, View::Dest(d) if d == CALENDAR_DEST), "the re-read moved the view");
}

/// A clock stub with a row that runs a step with nothing to ask, ready, and a step sent and not yet answered.
fn clock_with_a_step_running() -> spark_dialog::app::App {
    let (mut app, rx, tx) = app_with(&["clock"]);
    let tools = json!([{"name": "stopwatch_run", "title": "stopwatch", "inputSchema": {"type": "object", "properties": {}}, "annotations": {"destructiveHint": false}}]);
    let rows = json!({"title": "clock", "rows": [
        {"id": "clock:time", "text": "time", "line": "12:00"},
        {"id": "clock:stopwatch", "sign": "runs", "text": "stopwatch", "tool": {"name": "stopwatch_run", "arguments": {}}, "more": [], "columns": [], "children": null}]});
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
        call: model::call(&json!({"name": "stopwatch_run", "arguments": {}})).unwrap(),
        who: Who::Person,
        line: "stopwatch".into(),
        typed: false,
    };
    app.running = Some((0, 9999, last));
    app
}

// The same loss on a row found by the words: Enter takes the words with the pick before the row's step is handed on,
// and the step is refused while the last one runs.
#[test]
fn words_that_found_a_row_stay_on_the_line_while_a_step_runs() {
    let mut app = clock_with_a_step_running();
    app.view = View::Section(0);
    for c in "stopw".chars() {
        app.typed(c);
    }
    assert!(app.in_list, "the words lit no row");
    app.enter();
    assert_eq!(app.reply.as_ref().map(|r| r.text.as_str()), Some("wait for the current action's result"));
    assert_eq!(app.input, "stopw", "the words that found the row were lost while the last step ran");
    assert!(matches!(app.view, View::Section(0)), "the refusal moved the view");
}

// Only the refusal gives the words back: with no step running the pick takes them, as it always did.
#[test]
fn words_that_found_a_row_go_with_the_pick_when_no_step_runs() {
    let mut app = clock_with_a_step_running();
    app.running = None;
    app.view = View::Section(0);
    for c in "stopw".chars() {
        app.typed(c);
    }
    app.enter();
    assert!(app.running.is_some(), "the row's step did not run: {:?}", app.reply);
    assert_eq!(app.input, "", "the words stayed after the pick ran");
}

// Only an Enter that was itself refused gives words back. The wait note may still show from an earlier key: Enter on
// the steps spark planned queues them and says nothing, and their text must not come back as words a person typed.
#[test]
fn planned_steps_queued_under_an_old_wait_note_leave_the_line_empty() {
    let mut app = clock_with_a_step_running();
    app.view = View::Section(0);
    app.reply(Mark::Note, "wait for the current action's result");
    let planned = Step {
        contract: None,
        prov: 0,
        call: model::call(&json!({"name": "stopwatch_run", "arguments": {}})).unwrap(),
        who: Who::Model,
        line: "stopwatch".into(),
        typed: false,
    };
    app.staged = Some(Staged {
        text: "stopwatch".into(),
        steps: vec![planned],
        draft: String::new(),
        changes: None,
    });
    app.set_draft("stopwatch");
    app.in_list = false;
    assert!(app.staged_now());
    app.enter();
    assert_eq!(app.input, "", "the plan's text came back as typed words");
    assert_eq!(app.queue.len(), 1, "the planned step is queued once");
    app.enter();
    assert_eq!(app.input, "");
    assert!(
        app.queue.len() == 1 && app.queue.iter().all(|s| s.who == Who::Model),
        "a second Enter queued or ran the step again: {:?}",
        app.queue
    );
    assert!(matches!(&app.running, Some((0, 9999, _))), "the step running was replaced");
}
