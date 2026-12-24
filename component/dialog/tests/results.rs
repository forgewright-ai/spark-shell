// Line first (#a6-home-redesign, lines 115 to 118): what a search from Home finds comes as settings, each its own
// live row, then pages, then today's kinds, then the things to do with their keys, and "ask spark" last.
mod common;
use common::*;
use serde_json::{json, Value};
use spark_dialog::app::{App, HintKey, Item, View};
use spark_dialog::mcp::Incoming;
use spark_dialog::scene;
use std::sync::mpsc::Receiver;
use std::sync::{Arc, Mutex};

const W: f64 = 600.0;
const H: f64 = 834.0;

type Calls = Arc<Mutex<Vec<Value>>>;

/// Home with the bar's page from a stub provider: a switch, "windows on the pad", that logs each call.
fn home() -> (App, Receiver<Incoming>, Calls) {
    let (mut app, rx, tx) = app_with(&["bar"]);
    app.model_name = Some("test-model".into());
    (app.cfg.model, app.model_on, app.pixels) = (true, true, true);
    let calls: Calls = Arc::new(Mutex::new(vec![]));
    let log = calls.clone();
    let tools = json!([{"name": "pad_header", "title": "pad header STATE", "description": "The header of minimized windows.",
        "inputSchema": {"type": "object", "properties": {"state": {"type": "string", "enum": ["on", "off"]}}, "required": ["state"]}, "annotations": {"destructiveHint": false}}]);
    let call = |s: &str| json!({"name": "pad_header", "arguments": {"state": s}});
    let rows = json!({"title": "bar", "rows": [{"id": "bar:row:pad-band", "sign": "blank", "text": "windows on the pad", "columns": [],
        "switch": {"on": false, "turn_on": call("on"), "turn_off": call("off")}, "row_kind": "switch"}]});
    let script: common::Script = Box::new(move |v, send| {
        if let Some(r) = ordinary("bar", v, &tools, &rows) {
            return send(r);
        }
        if v["method"] == "tools/call" {
            log.lock().unwrap().push(v["params"].clone());
            send(result(
                &v["id"],
                json!({"isError": false, "content": [{"type": "text", "text": "pad header on"}]}),
            ));
        }
    });
    app.servers.push(stub(0, "bar", script, tx));
    app.start();
    assert!(pump(&mut app, &rx, |a| a.providers[0].ready && !a.providers[0].tools.is_empty()));
    app.view = View::Home;
    app.jobs.clear();
    (app, rx, calls)
}

fn typed(app: &mut App, words: &str) {
    for c in words.chars() {
        app.typed(c);
    }
}

fn headings(app: &App) -> Vec<String> {
    app.list_items()
        .into_iter()
        .filter_map(|it| match it {
            Item::Heading(h) => Some(h),
            _ => None,
        })
        .collect()
}

#[test]
fn a_search_finds_settings_first_then_pages_then_things_to_do_and_the_ask_last() {
    let (mut a, _rx, _calls) = home();
    typed(&mut a, "window");
    let got = headings(&a);
    assert_eq!(got.first().map(String::as_str), Some("settings"), "{got:?}");
    assert_eq!(got.last().map(String::as_str), Some("do"), "{got:?}");
    let picks = a.picks();
    assert!(
        picks.iter().any(|it| matches!(it, Item::HelpGo(_, w, _) if w == "switch between windows")),
        "help's tasks: {picks:?}"
    );
    assert_eq!(picks.last(), Some(&Item::Ask), "ask spark is last");
    picture(&a, W, H, "115-results");
}

#[test]
fn left_and_right_flip_a_setting_found_in_the_results() {
    let (mut a, rx, calls) = home();
    typed(&mut a, "pad");
    assert!(matches!(a.picks().get(a.sel), Some(Item::Row(0, 0))), "the setting is lit: {:?}", a.picks());
    // the page it lives on is the small word at its end
    let page = a.row_end_word(&Item::Row(0, 0)).expect("its page's word");
    let s = frame(&mut a, W, H);
    let (x, _, size, _) = word(&s, &page);
    assert!(x > W / 2.0 && size == spark_dialog::draw::Size::Small, "{page} at {x}");
    picture(&a, W, H, "116-results-lit");
    // Right turns it on, as its cells stand, off then on (line 046)
    a.hint_key(HintKey::Right);
    assert!(pump(&mut a, &rx, |_| !calls.lock().unwrap().is_empty()), "an arrow turns it on");
    assert_eq!(calls.lock().unwrap()[0]["arguments"]["state"], "on");
    assert_eq!(a.input, "pad", "the words stay");
}

#[test]
fn words_no_row_answers_give_one_note_then_the_ask_lit_and_spark_off_says_so() {
    let (mut a, _rx, _calls) = home();
    typed(&mut a, "quiet for a meeting");
    let items = a.list_items();
    assert!(
        matches!(items.first(), Some(Item::Note(n)) if n == "no setting, page, file or note is named that"),
        "one note: {items:?}"
    );
    assert_eq!(a.picks().get(a.sel), Some(&Item::Ask), "then the ask, lit (line 118)");
    picture(&a, W, H, "118-nothing-found");
    a.model_on = false;
    let s = scene::build(&a, &nord(), &M, W, H, &[]);
    word(&s, "spark is off");
    assert_eq!(a.picks().last(), Some(&Item::Ask), "the ask row stays with spark off (line 124)");
    picture(&a, W, H, "124-spark-off");
}

/// A setting found under a heading ends with its heading, not its page, so the bar's two "place" rows read apart: the
/// bar's own (named by its group, so under none) ends with the page, the minimized windows' with their heading.
#[test]
fn a_found_setting_ends_with_its_heading() {
    let mut a = App::new(spark_dialog::app::Config::default(), &[]);
    let mut p = spark_dialog::app::Provider::new("bar");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &json!({"title": "bar", "rows": [
            {"id": "bar:row:place", "sign": "blank", "text": "place", "group": "place"},
            {"id": "bar:row:pad-place", "sign": "blank", "text": "place", "group": "minimized windows"}
        ]})
        .to_string(),
    )
    .unwrap();
    a.providers = vec![p];
    a.view = View::Home;
    a.input = "place".into();
    assert_eq!(a.row_end_word(&Item::Row(0, 0)).as_deref(), Some("bar"));
    assert_eq!(a.row_end_word(&Item::Row(0, 1)).as_deref(), Some("minimized windows"));
}
