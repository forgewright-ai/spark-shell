// Words typed over a page while its section is read again stay as typed (#450): the timer proof's "start eggs" step
// typed over a ready Calendar on a loaded runner as the clock section was re-read, and no timer started. This holds
// the page's side: the answer of a re-read replaces the rows, never the words.
mod common;
use common::{app_with, ordinary, pump, stub};
use serde_json::json;
use spark_dialog::app::{Helper, Item, Job, Staged, Step, View, Who, CALENDAR_DEST};
use spark_dialog::model;
use spark_dialog::reply::Mark;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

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

/// A clock stub: a switch whose tools ask for a yes, and a tool that needs a value; a step sent and not yet answered.
fn alarm_with_a_step_running() -> spark_dialog::app::App {
    let (mut app, rx, tx) = app_with(&["clock"]);
    let tool = |name: &str, risky: bool, required: &[&str]| {
        json!({"name": name, "title": name.replace('_', " "), "description": "d",
        "inputSchema": {"type": "object", "properties": {"at": {"type": "string"}}, "required": required}, "annotations": {"destructiveHint": risky}})
    };
    let tools = json!([tool("alarm_on", true, &[]), tool("alarm_off", true, &[]), tool("alarm_new", false, &["at"])]);
    let rows = json!({"title": "clock", "rows": [
        {"id": "clock:alarm", "text": "alarm", "switch": {"on": true, "turn_on": {"name": "alarm_on", "arguments": {}}, "turn_off": {"name": "alarm_off", "arguments": {}}}}]});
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
        call: model::call(&json!({"name": "alarm_new", "arguments": {"at": "7:00"}})).unwrap(),
        who: Who::Person,
        line: "alarm 7:00".into(),
        typed: false,
    };
    app.running = Some((0, 9999, last));
    app
}

// A switch whose tool asks for a yes goes the way of a step (flip_or_keep), so it is refused while the last one runs.
#[test]
fn words_that_found_a_risky_switch_stay_on_the_line_while_a_step_runs() {
    let mut app = alarm_with_a_step_running();
    app.view = View::Section(0);
    for c in "alar".chars() {
        app.typed(c);
    }
    assert!(app.in_list, "the words lit no row: {:?} sel {}", app.picks(), app.sel);
    app.enter();
    assert_eq!(app.reply.as_ref().map(|r| r.text.as_str()), Some("wait for the current action's result"));
    assert_eq!(app.input, "alar", "the words that found the switch were lost while the last step ran");
    assert!(app.providers[0].rows.rows[0].switch.as_ref().is_some_and(|s| s.on), "the switch moved");
    assert!(
        matches!(&app.running, Some((0, 9999, s)) if s.call.name == "alarm_new"),
        "the step running was replaced"
    );
}

// A step found by what the words mean, with no model to read its values: fill() asks for them, as a step, and is
// refused while the last one runs.
#[test]
fn words_that_found_a_step_by_meaning_stay_on_the_line_while_a_step_runs() {
    let mut app = alarm_with_a_step_running();
    let words = "wake me early";
    app.cfg.semantic = Some("/run/test/semantic.sock".into());
    app.model_name = None; // no model reads the values: the step asks for its time
    app.view = View::Home;
    app.in_list = false;
    for c in words.chars() {
        app.typed(c);
    }
    app.tick(Instant::now() + Duration::from_millis(300));
    let serial = app
        .jobs
        .iter()
        .rev()
        .find_map(|j| match j {
            Job::Rank(Helper::Rank(s), _, w, _) if *s != 0 && w == words => Some(*s),
            _ => None,
        })
        .expect("a semantic search for the words");
    let (_, _, items) = app.rank_sent.clone().expect("the rows sent to be ranked");
    let scores: Vec<f32> = items
        .iter()
        .map(|it| if matches!(it, Item::Step(_, n) if n == "alarm_new") { 0.9 } else { 0.1 })
        .collect();
    app.helper(Helper::Rank(serial), Ok(json!(scores).to_string()));
    let n = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Step(_, n) if n == "alarm_new"))
        .expect("the step found by meaning");
    (app.in_list, app.sel) = (true, n);
    app.enter();
    assert_eq!(app.reply.as_ref().map(|r| r.text.as_str()), Some("wait for the current action's result"));
    assert_eq!(app.input, words, "the words that found the step were lost while the last step ran");
    assert_eq!(app.view, View::Home, "the refusal moved the view");
    assert!(
        matches!(&app.running, Some((0, 9999, s)) if s.call.arguments.get("at").is_some()),
        "the step running was replaced"
    );
}

// A refused pick leaves the line as it was before Enter, and what the line was made of with it: lines changed in the
// box and then given back still know which of them were left as they stood.
#[test]
fn a_refused_pick_keeps_what_the_line_was_made_of() {
    let mut app = clock_with_a_step_running();
    app.view = View::Section(0);
    let planned = Step {
        contract: None,
        prov: 0,
        call: model::call(&json!({"name": "stopwatch_run", "arguments": {}})).unwrap(),
        who: Who::Model,
        line: "stopwatch".into(),
        typed: false,
    };
    app.staged = Some(Staged {
        text: "stopwatch\nstopwatch".into(),
        steps: vec![planned.clone(), planned],
        draft: String::new(),
        changes: None,
    });
    app.set_draft("stopwatch\nstopwatch");
    assert!(app.staged_now());
    // one line deleted in the box: the words are the person's now, and they find the row
    app.set_draft("stopwatch");
    assert!(app.staged.is_some() && !app.staged_now());
    let n = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(0, r) if app.providers[0].rows.rows[*r].id == "clock:stopwatch"))
        .expect("the words found the row");
    (app.in_list, app.sel) = (true, n);
    app.enter();
    assert_eq!(app.reply.as_ref().map(|r| r.text.as_str()), Some("wait for the current action's result"));
    assert_eq!(app.input, "stopwatch", "the words were lost");
    // the answer in, no row lit: Enter runs the line, the one left as it stood as it would have run before the pick
    app.running = None;
    app.in_list = false;
    app.enter();
    let ran = app.running.as_ref().map(|(_, _, s)| s.clone()).or_else(|| app.queue.front().cloned());
    let ran = ran.unwrap_or_else(|| panic!("the line did not run: {:?} {:?}", app.reply, app.mode));
    assert_eq!(
        (ran.call.name.as_str(), ran.who),
        ("stopwatch_run", Who::Model),
        "the line left as it stood changed hands"
    );
}
