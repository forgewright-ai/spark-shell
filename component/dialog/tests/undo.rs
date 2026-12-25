// The undo at hand (#a4-trash-undo): right after the receipt's words, where the eye is, in both renderers; Ctrl+Z runs
// it anywhere in Home, and the key bar shows it while one is held, and nothing when none is.
mod common;
use common::*;
use spark_dialog::app::{App, Config, HintKey, Mode, Provider, Step, View, Who};
use spark_dialog::grid::{Buffer, Rect};
use spark_dialog::model::Call;
use spark_dialog::reply::{Mark, Reply};
use spark_dialog::scene::Target;
use spark_dialog::ui;

fn held(text: &str) -> App {
    let mut app = App::new(Config::default(), &[]);
    let mut p = Provider::new("files");
    p.ready = true;
    app.providers = vec![p];
    app.view = View::Section(0);
    app.reply = Some(Reply {
        mark: Mark::Done,
        text: text.into(),
        undo: true,
    });
    app.undo = Some(Step {
        contract: None,
        prov: 0,
        call: Call {
            name: "files_restore".into(),
            arguments: serde_json::Map::new(),
            ask: vec![],
            said: None,
            pick: None,
            value: None,
            children: None,
            key: None,
        },
        who: Who::Undo,
        line: "undo trash".into(),
        typed: false,
    });
    app
}

fn status_row(app: &mut App) -> (String, Option<(u16, u16, u16)>) {
    app.size = (60, 30);
    let mut buf = Buffer::empty(Rect::new(0, 0, 60, 30));
    let drawn = ui::draw(app, &common::palette("tokyonight-night"), "Sun 18 Oct \u{b7} 12:04", &mut buf);
    let (_, _, y) = drawn.reply_undo.unwrap_or((0, 0, 0));
    let row: String = (0..60).map(|x| buf[(x, y)].symbol().to_string()).collect();
    (row, drawn.reply_undo)
}

#[test]
fn undo_stands_right_after_the_receipt_and_a_long_one_is_cut_to_keep_it() {
    let mut app = held("notes.md is in the trash");
    let (row, undo) = status_row(&mut app);
    let (a, _, _) = undo.expect("undo drawn");
    let end = row.find("trash").unwrap() + "trash".len();
    assert!((a as usize) >= end && (a as usize) <= end + 3, "right after the words: {row:?}");
    let mut app = held(&"a long receipt of many words ".repeat(6));
    let (row, undo) = status_row(&mut app);
    let (a, e, _) = undo.expect("still drawn");
    assert!(e <= 60 && row.contains("undo"), "a long receipt is cut, undo stays in sight: {row:?} {a} {e}");
    assert!(
        row.split_whitespace().collect::<Vec<_>>().join(" ").ends_with("undo Ctrl+Z"),
        "the key rides with undo on the receipt's line, at 60 cells too: {row:?}"
    );
}

#[test]
fn in_pixels_undo_stands_right_after_the_receipt_and_takes_a_click() {
    let mut app = held("notes.md is in the trash");
    app.pixels = true;
    let s = frame(&mut app, 900.0, 700.0);
    let (wx, _, _, _, _) = words(&s)
        .into_iter()
        .find(|w| w.0.ends_with("trash"))
        .map(|w| (w.1, w.2, w.3, w.0, w.4))
        .unwrap();
    let (ux, _, _, _) = word(&s, "undo");
    assert!(ux > wx && ux < wx + 320.0, "after the words, not at the far right: {wx} {ux}");
    assert!(s.hits.iter().any(|h| h.target == Target::Undo), "it takes a click");
    let (kx, _, _, _) = word(&s, "Ctrl+Z");
    assert!(kx > ux, "the key after undo on the receipt's line: {ux} {kx}");
}

#[test]
fn ctrl_z_runs_the_undo_at_hand_and_the_key_bar_shows_it_only_while_one_is_held() {
    use serde_json::{json, Value};
    use std::sync::{Arc, Mutex};
    let (mut app, rx, tx) = app_with(&["files"]);
    let calls: Arc<Mutex<Vec<Value>>> = Arc::new(Mutex::new(vec![]));
    let log = calls.clone();
    let tools = json!([{"name": "files_restore", "title": "files restore PATH", "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": false, "destructiveHint": false, "idempotentHint": false}}]);
    app.servers.push(stub(
        0,
        "files",
        Box::new(move |v, send| {
            if let Some(r) = ordinary("files", v, &tools, &json!({"title": "files", "rows": []})) {
                return send(r);
            }
            if v.get("method").and_then(Value::as_str) == Some("tools/call") {
                log.lock().unwrap().push(v["params"].clone());
                send(result(
                    &v["id"],
                    json!({"content": [{"type": "text", "text": "notes.md is back"}], "structuredContent": {"receipt": "notes.md is back"}, "isError": false}),
                ));
            }
        }),
        tx,
    ));
    app.start();
    assert!(pump(&mut app, &rx, |a| a.providers[0].ready && !a.providers[0].tools.is_empty()));
    app.view = View::Section(0);
    let receipt = held("notes.md is in the trash");
    app.reply = receipt.reply.clone();
    app.undo = receipt.undo.clone();
    let bar = |a: &App| a.hint_with(1).iter().map(|p| p.said().0).collect::<String>();
    assert!(bar(&app).contains("Undo"), "held: the key bar shows it");
    assert_eq!(app.cfg.keys.label(HintKey::Undo), "Ctrl+Z");
    // a confirm open holds the key: nothing runs under the card, and the chip is not offered
    app.mode = Mode::Confirm(receipt.undo.clone().unwrap());
    assert!(!bar(&app).contains("Undo"), "a confirm open: no chip");
    app.hint_key(HintKey::Undo);
    assert!(
        !pump_for(&mut app, &rx, std::time::Duration::from_millis(500), |_| !calls.lock().unwrap().is_empty()),
        "Ctrl+Z ran under a confirm"
    );
    assert!(app.undo.is_some() && matches!(app.mode, Mode::Confirm(_)), "the undo and the card both stay");
    app.mode = Mode::Normal;
    app.hint_key(HintKey::Undo);
    assert!(
        pump(&mut app, &rx, |_| !calls.lock().unwrap().is_empty()),
        "Ctrl+Z ran the undo at hand: {:?}",
        app.reply
    );
    assert_eq!(calls.lock().unwrap()[0]["name"], json!("files_restore"));
    assert!(pump(&mut app, &rx, |a| a.undo.is_none()));
    assert!(!bar(&app).contains("Undo"), "none held: no chip");
    let before = calls.lock().unwrap().len();
    app.hint_key(HintKey::Undo);
    assert!(
        !pump_for(&mut app, &rx, std::time::Duration::from_millis(500), |_| calls.lock().unwrap().len() > before),
        "with none, Ctrl+Z does nothing"
    );
}

/// A page with a pick of two values, each with a tool that answers with its undo, and a trashed file's restore at hand.
fn picks_page() -> (App, std::sync::mpsc::Receiver<spark_dialog::mcp::Incoming>) {
    use serde_json::json;
    // each value with a tool of its own, whose set is taken back as a move is
    let value = |shown: &str, sent: &str| json!({"shown": shown, "sent": sent, "tool": {"name": "clock_format", "arguments": {"value": sent}}});
    let pick = json!({"id": "clock:row:format", "sign": "blank", "text": "format", "tool": null, "row_kind": "choice",
        "step": {"values": [value("12 hour", "12"), value("24 hour", "24")], "at": 0, "kind": "pick"}});
    let week = json!({"id": "clock:week", "sign": "blank", "text": "week starts on", "columns": ["Sunday"]});
    let rows = json!({"title": "clock", "rows": [pick, week], "short": []});
    let tools = json!([{"name": "clock_format", "title": "clock format", "inputSchema": {"type": "object", "properties": {"value": {"type": "string"}}},
        "annotations": {"destructiveHint": false}}]);
    let (mut app, rx, tx) = app_with(&["clock"]);
    let script: Script = Box::new(move |v, send| {
        if let Some(r) = ordinary("clock", v, &tools, &rows) {
            return send(r);
        }
        if v.get("method").and_then(serde_json::Value::as_str) == Some("tools/call") {
            let sc = json!({"receipt": "24 hour", "undo": {"name": "clock_format", "arguments": {"value": "12"}}});
            send(result(
                &v["id"],
                json!({"content": [{"type": "text", "text": "24 hour"}], "structuredContent": sc, "isError": false}),
            ));
        }
    });
    app.servers.push(stub(0, "clock", script, tx));
    app.start();
    assert!(pump(&mut app, &rx, |a| a.providers[0].ready
        && !a.providers[0].tools.is_empty()
        && a.providers[0].rows.rows.len() == 2));
    assert!(app.providers[0].rows.rows[0].step.is_some(), "one pick");
    app.view = View::Section(0);
    app.pixels = true;
    app.undo = held("notes.md is in the trash").undo;
    app.reply = None;
    let at = app
        .picks()
        .iter()
        .position(|i| matches!(i, spark_dialog::app::Item::Row(0, _)))
        .expect("the picks' row");
    (app.in_list, app.sel, app.list_keys) = (true, at, true);
    (app, rx)
}

#[test]
fn a_pick_set_in_place_puts_a_removals_undo_by_and_never_writes_over_it() {
    let (mut app, rx) = picks_page();
    choose_beside(&mut app, true);
    assert!(
        pump(&mut app, &rx, |a| a.undo.as_ref().is_some_and(|u| u.call.name == "clock_format")),
        "the pick's undo is at hand"
    );
    assert_eq!(app.older.len(), 1, "the file's restore is put by, not lost");
    // a batch's other restores go with their head, so the pick's undo never runs as their batch
    let (mut app, rx) = picks_page();
    app.files.undo_more = app.undo.clone().into_iter().collect();
    choose_beside(&mut app, true);
    assert!(pump(&mut app, &rx, |a| a.undo.as_ref().is_some_and(|u| u.call.name == "clock_format")));
    assert!(app.files.undo_more.is_empty() && app.older.len() == 1, "the batch's restores are put by whole");
}
