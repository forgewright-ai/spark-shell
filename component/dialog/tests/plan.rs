// spark's plan and answer drawn with the set's rows (#a6-home-redesign, lines 119 to 123): each step as the row it
// changes, with what it was; Space skips one, Enter applies all, undo sets what was; an answer's sentence, then what
// you can do.
mod common;
use common::*;
use serde_json::json;
use spark_dialog::app::{App, HintKey, Item, View};
use spark_dialog::plan::Said;

const W: f64 = 600.0;
const H: f64 = 834.0;

/// The bar's page with its tools, on spark's page, the words asked waiting for the plan.
fn asked(words: &str) -> App {
    let rows = page_fixtures().into_iter().find(|(l, _)| l == "bar").unwrap().1;
    let mut a = page_app("bar", &rows, W, H);
    a.providers[0].tools = spark_dialog::model::tools(&json!({"tools": [
        {"name": "bar_tray", "title": "bar tray", "inputSchema": {"type": "object",
            "properties": {"state": {"type": "string", "enum": ["on", "off"]}}, "required": ["state"]},
            "annotations": {"destructiveHint": false}},
        {"name": "bar_view", "title": "bar view", "inputSchema": {"type": "object",
            "properties": {"state": {"type": "string", "enum": ["icons", "names", "theme"]}}, "required": ["state"]},
            "annotations": {"destructiveHint": false}},
        {"name": "bar_restart", "title": "bar restart", "inputSchema": {"type": "object", "properties": {}},
            "annotations": {"destructiveHint": false}}
    ]}));
    a.view = View::Conversation;
    a.pending = Some((words.into(), None));
    a
}

fn plan(a: &mut App) {
    a.plan(
        &json!({"answer": "", "steps": [
            {"name": "bar_tray", "arguments": {"state": "on"}, "line": "bar tray on"},
            {"name": "bar_view", "arguments": {"state": "names"}, "line": "bar view names"},
            {"name": "bar_restart", "arguments": {}, "line": "restart the bar"}
        ]})
        .to_string(),
    );
}

fn said(a: &mut App) -> String {
    scene_text(&frame(a, W, H))
}

#[test]
fn a_plan_is_the_rows_it_changes_as_they_will_be() {
    let mut a = asked("tray and names");
    plan(&mut a);
    assert_eq!(a.input, "tray and names", "the words stay in the box");
    let items = a.items();
    assert_eq!(items[1..4], [Item::Planned(0), Item::Planned(1), Item::Planned(2)]);
    let s = said(&mut a);
    for w in [
        "spark would change",
        "system tray",
        "was off",
        "was the theme's",
        "restart the bar",
        "no way back",
        "nothing changes until you press Enter",
    ] {
        assert!(s.contains(w), "{w}: {s}");
    }
    // the status is the path line's; the key row's third place holds the one key of the moment (lines 100 and 119)
    let places = a.key_places(1).expect("the four places");
    assert_eq!(places.status.as_deref(), Some("3 changes \u{b7} nothing done yet"));
    let four: Vec<(String, String)> = places.four().iter().map(|(_, p)| (p.word.clone(), p.key.clone())).collect();
    assert_eq!(
        four[..3],
        [
            ("cancel".into(), "Esc".into()),
            ("apply".into(), "Enter".into()),
            ("skip one".into(), "Space".into())
        ]
    );
    assert!(a.reply.is_none(), "and no reply row says it again");
    let s = frame(&mut a, W, H);
    assert!(word(&s, "3 changes \u{b7} nothing done yet").1 < 100.0, "on the path line");
    picture(&a, W, H, "119-plan");
    // Space skips the lit step; nothing ran
    a.hint_key(HintKey::Char(' '));
    assert_eq!(a.staged.as_ref().unwrap().steps.len(), 2);
    assert!(!said(&mut a).contains("was off"));
    assert!(a.queue.is_empty() && a.running.is_none());
}

#[test]
fn esc_cancels_a_plan_and_changes_nothing() {
    let mut a = asked("tray");
    plan(&mut a);
    a.hint_key(HintKey::Escape);
    assert!(a.staged.is_none() && a.queue.is_empty() && a.running.is_none());
}

#[test]
fn after_a_plan_its_rows_stay_live_with_their_page_and_one_undo() {
    let mut a = asked("tray and names");
    plan(&mut a);
    a.hint_key(HintKey::Enter);
    assert!(a.staged.is_none());
    let Some(Said::Done(cs, actions)) = a.spark_said.clone() else {
        panic!("done")
    };
    assert_eq!((cs.len(), actions), (2, 1));
    // the undo sets what was: the tray off, the view the theme's
    let back: Vec<_> = cs.iter().map(|c| (c.back.name.clone(), c.back.arguments.clone())).collect();
    assert_eq!(back[0], ("bar_tray".into(), json!({"state": "off"}).as_object().unwrap().clone()));
    assert_eq!(back[1], ("bar_view".into(), json!({"state": "theme"}).as_object().unwrap().clone()));
    a.running = None;
    a.queue.clear();
    let items = a.items();
    assert!(matches!(items[1], Item::Row(0, _)), "{items:?}");
    assert_eq!(items.last(), Some(&Item::PlanUndo));
    let s = said(&mut a);
    for w in ["changed", "system tray", "bar", "undo", "puts all 2 back"] {
        assert!(s.contains(w), "{w}: {s}");
    }
    picture(&a, W, H, "120-done");
}

#[test]
fn an_answer_is_its_sentence_then_what_you_can_do() {
    let mut a = asked("tray");
    a.plan(&json!({"answer": "The tray shows the icons of running programs.", "steps": []}).to_string());
    let s = said(&mut a);
    assert!(s.contains("The tray shows the icons of running programs."), "{s}");
    assert_eq!(
        a.key_places(1).and_then(|p| p.status).as_deref(),
        Some("from what spark says"),
        "the path line's status"
    );
    picture(&a, W, H, "122-answer");
}

/// The bar's page with its tray switch made risky, or person-only: the gate is the tool's, never the plan page's.
fn gated(annotations: serde_json::Value, extra: serde_json::Value) -> App {
    let mut a = asked("tray");
    let mut tool = json!({"name": "bar_tray", "title": "bar tray", "inputSchema": {"type": "object",
        "properties": {"state": {"type": "string", "enum": ["on", "off"]}}, "required": ["state"]},
        "annotations": annotations});
    tool.as_object_mut().unwrap().extend(extra.as_object().unwrap().clone());
    a.providers[0].tools = spark_dialog::model::tools(&json!({ "tools": [tool] }));
    a
}

#[test]
fn a_person_only_step_in_a_plan_is_refused_and_nothing_waits() {
    let mut a = gated(json!({"destructiveHint": false}), json!({"_meta": {"spark-shell/person": true}}));
    assert!(a.providers[0].tools[0].person, "the stand-in tool is person-only");
    a.plan(&json!({"answer": "", "steps": [{"name": "bar_tray", "arguments": {"state": "on"}, "line": "bar tray on"}]}).to_string());
    assert!(a.staged.is_none() && a.queue.is_empty() && a.running.is_none());
    assert!(a.reply.as_ref().is_some_and(|r| r.text.contains("runs from its row, never from a plan")));
}

#[test]
fn applying_a_plan_and_its_undo_still_ask_where_the_tool_asks() {
    let mut a = gated(json!({"destructiveHint": true}), json!({}));
    a.plan(&json!({"answer": "", "steps": [{"name": "bar_tray", "arguments": {"state": "on"}, "line": "bar tray on"}]}).to_string());
    a.hint_key(HintKey::Enter);
    assert!(
        matches!(a.mode, spark_dialog::app::Mode::Confirm(_)),
        "Enter on the plan runs App::run, which asks: {:?}",
        a.mode
    );
    // the undo goes the same way: each step back through App::run and its question
    a.mode = spark_dialog::app::Mode::Normal;
    a.running = None;
    a.queue.clear();
    a.plan_undo();
    assert!(matches!(a.mode, spark_dialog::app::Mode::Confirm(_)), "the undo asks too: {:?}", a.mode);
}

/// A provider whose one row holds words its tool sets, `value` its raw value where the provider gives it; and a step
/// that sets the port to 9090.
fn port_row(value: Option<&str>) -> (Vec<spark_dialog::app::Provider>, spark_dialog::app::Step) {
    let mut row = json!({"id": "net:port", "row_kind": "text", "text": "port", "columns": ["port 8080"],
        "tool": {"name": "net_port", "arguments": {}}});
    if let Some(v) = value {
        row["value"] = json!(v);
    }
    let mut p = spark_dialog::app::Provider::new("net");
    p.rows = spark_dialog::model::rows(&json!({"title": "net", "rows": [row]}).to_string()).unwrap();
    let mut call = p.rows.rows[0].tool.clone().unwrap();
    call.arguments.insert("port".into(), json!("9090"));
    let step = spark_dialog::app::Step {
        contract: None,
        prov: 0,
        call,
        who: spark_dialog::app::Who::Model,
        line: "port 9090".into(),
        typed: true,
    };
    (vec![p], step)
}

/// Red's read of #369: a text row's undo sends back the raw value its provider gave, never its column, which is words
/// for a person; a text row without one has no way back.
#[test]
fn a_text_change_undoes_to_the_raw_value_and_without_one_has_no_way_back() {
    let (providers, step) = port_row(Some("8080"));
    let c = spark_dialog::plan::change(&providers, &step).expect("a change with a way back");
    assert_eq!(c.back.arguments["port"], json!("8080"), "the raw value, not \"port 8080\"");
    assert_eq!(c.was, "port 8080", "what it was, as the row says it");
    let (providers, step) = port_row(None);
    assert!(spark_dialog::plan::change(&providers, &step).is_none(), "no raw value: no way back");
}
