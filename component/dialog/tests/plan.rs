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
    assert!(a.reply.as_ref().is_some_and(|r| r.text == "3 changes · nothing done yet"));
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
    assert!(a.reply.as_ref().is_some_and(|r| r.text == "from what spark says"));
    picture(&a, W, H, "122-answer");
}
