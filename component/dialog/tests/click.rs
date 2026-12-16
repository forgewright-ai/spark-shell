//! The click rule (#a5-home-consistency): a click in an object lights it, a click in a menu acts. A row says which it
//! is (its provider's `object`), and one guard keeps a double click or a double tap to one act.
use serde_json::{json, Value};
use spark_dialog::app::{App, Config, Item, Mode, Provider, View};
use spark_dialog::model;
use std::time::{Duration, Instant};

fn provider(label: &str, rows: Value) -> Provider {
    let mut p = Provider::new(label);
    p.ready = true;
    p.rows = model::rows(&json!({"title": label, "rows": rows}).to_string()).unwrap();
    p
}

fn at(label: &str, rows: Value) -> App {
    let mut a = App::new(Config::default(), &[]);
    a.providers = vec![provider(label, rows)];
    a.came_from = vec![View::Home];
    a.view = View::Section(0);
    a
}

fn pick(a: &App, text: &str) -> usize {
    a.picks()
        .iter()
        .position(|it| matches!(it, Item::Row(p, r) if a.providers[*p].rows.rows[*r].text == text))
        .unwrap_or_else(|| panic!("{text} is no pick"))
}

fn ran(a: &App) -> bool {
    a.running.is_some() || a.reply.is_some() || a.mode != Mode::Normal
}

#[test]
fn a_reminder_lights_on_the_first_click_and_is_done_on_the_second() {
    let a = || {
        at(
            "reminders",
            json!([{"id": "reminders:done spark-shell-1", "sign": "dot", "text": "call the dentist", "date": "2026-12-16", "end": true, "object": true,
                "tool": {"name": "reminders_done", "arguments": {"name": "spark-shell-1"}},
                "more": [{"name": "reminders_snooze", "arguments": {"name": "spark-shell-1"}, "said": "again in 10 minutes"}]}]),
        )
    };
    let mut app = a();
    let n = pick(&app, "call the dentist");
    let t0 = Instant::now();
    app.clicked(n, t0);
    assert!(!ran(&app) && app.sel == n && app.in_list, "lit, not done: {:?}", app.reply);
    app.clicked(n, t0 + Duration::from_millis(200));
    assert!(ran(&app), "the second click marks it done");
    // Enter on a lit one marks it done too
    let mut app = a();
    app.light(n);
    app.enter();
    assert!(ran(&app), "Enter marks it done");
}

#[test]
fn a_double_click_and_a_double_tap_on_a_place_act_once() {
    let updates = "spark-shell://system/rows/updates";
    for finger in [false, true] {
        let mut app = at(
            "system",
            json!([{"id": "system:updates", "sign": "opens", "text": "updates", "children": updates}]),
        );
        app.finger = finger;
        let t0 = Instant::now();
        app.clicked(pick(&app, "updates"), t0);
        assert_eq!(app.view, View::Folder(0, updates.into()), "one click opens the place");
        // the page it opened: its first row a menu's, under the pointer the second lands on
        let page = json!({"title": "updates", "rows": [{"id": "system:update", "sign": "blank", "text": "update", "tool": {"name": "system_update", "arguments": {}}}]});
        app.folder = Some((0, updates.into(), model::rows(&page.to_string()).unwrap()));
        app.clicked(0, t0 + Duration::from_millis(150));
        assert!(
            !ran(&app) && app.sel == 0,
            "finger {finger}: the second lights the row it fell on: {:?}",
            app.reply
        );
        app.clicked(0, t0 + Duration::from_millis(300));
        assert!(!ran(&app), "finger {finger}: nor does a third in the same burst act");
        app.clicked(0, t0 + Duration::from_secs(2));
        assert!(ran(&app), "finger {finger}: a later click is a person's");
    }
}

#[test]
fn whether_a_row_is_an_object_is_never_told_to_the_model() {
    let rows = |object: bool| json!([{"id": "window:focus 7", "sign": "blank", "text": "firefox", "object": object, "tool": {"name": "window_focus", "arguments": {"name": "7"}}}]);
    let tools = json!({"tools": [{"name": "window_focus", "title": "window focus NAME", "description": "Put one open window in front.",
        "inputSchema": {"type": "object", "properties": {"name": {"type": "string", "description": "the window"}}, "required": ["name"]}}]});
    let about = |object: bool| {
        let mut app = at("window", rows(object));
        app.providers[0].tools = model::tools(&tools);
        let tool = app.providers[0].tools[0].clone();
        app.fill_about(0, &tool, "firefox")
    };
    assert_eq!(about(true), about(false), "the model reads the same either way");
    assert!(about(true).contains("firefox"), "and does read the rows' names: {}", about(true));
}
