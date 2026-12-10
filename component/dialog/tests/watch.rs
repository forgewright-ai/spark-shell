// A row's watch (#a4-archive-jobs): work that goes on apart from the page, an archive job, is asked how it stands
// about once a second while its row shows, and the page is read again when it answers. A provider never pushes.
mod common;
use common::*;
use serde_json::{json, Value};
use spark_dialog::app::{App, View};
use spark_dialog::reply::Mark;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

fn job_tools() -> Value {
    json!([{"name": "files_job", "title": "files job ID", "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"], "additionalProperties": false}, "annotations": {"readOnlyHint": true}}])
}

fn job_rows(done: bool) -> Value {
    let row = if done {
        json!({"id": "files:job:0123456789abcdef", "sign": "blank", "text": "disk.img.gz", "columns": ["done, disk.img"], "group": "jobs",
               "tool": {"name": "files_job_forget", "arguments": {"id": "0123456789abcdef"}}})
    } else {
        json!({"id": "files:job:0123456789abcdef", "sign": "blank", "text": "disk.img.gz", "columns": ["1.0 MB of 4.0 MB"], "group": "jobs",
               "tool": {"name": "files_job_stop", "arguments": {"id": "0123456789abcdef"}},
               "watch": {"name": "files_job", "arguments": {"id": "0123456789abcdef"}}})
    };
    json!({"title": "files", "rows": [row]})
}

#[test]
fn a_row_s_watch_is_asked_about_once_a_second_and_the_page_read_again_until_its_work_ends() {
    let (mut app, rx, tx) = app_with(&["files"]);
    let asked: Arc<Mutex<Vec<(Instant, Value)>>> = Arc::new(Mutex::new(vec![]));
    let log = asked.clone();
    app.servers.push(stub(
        0,
        "files",
        Box::new(move |v, send| {
            let calls = log.lock().unwrap().len();
            if let Some(r) = ordinary("files", v, &job_tools(), &job_rows(calls >= 2)) {
                return send(r);
            }
            if v.get("method").and_then(Value::as_str) == Some("tools/call") {
                log.lock().unwrap().push((Instant::now(), v["params"].clone()));
                send(result(
                    &v["id"],
                    json!({"content": [{"type": "text", "text": ""}], "structuredContent": {"receipt": ""}, "isError": false}),
                ));
            }
        }),
        tx,
    ));
    app.start();
    assert!(pump(&mut app, &rx, |a| a.providers[0].ready && !a.providers[0].tools.is_empty()));
    app.view = View::Section(0);
    let words = |a: &spark_dialog::app::App| a.providers[0].rows.rows.first().map(|r| r.columns.clone()).unwrap_or_default();
    assert!(
        pump_for(&mut app, &rx, Duration::from_secs(8), |a| words(a) == ["done, disk.img"]),
        "the row follows the job to its end: {:?}",
        words(&app)
    );
    let calls = asked.lock().unwrap().clone();
    assert_eq!(calls.len(), 2, "one look a second while it runs, and none once it ended");
    assert!(calls
        .iter()
        .all(|(_, p)| p == &json!({"name": "files_job", "arguments": {"id": "0123456789abcdef"}})));
    let gap = calls[1].0.duration_since(calls[0].0);
    assert!(gap >= Duration::from_millis(900), "about a second apart: {gap:?}");
    assert!(
        !pump_for(&mut app, &rx, Duration::from_millis(1500), |_| asked.lock().unwrap().len() > 2),
        "a row with no watch is asked nothing"
    );
    assert!(app.reply.is_none(), "a look says nothing on the screen");
}

/// A files page with one job row while its job runs; the stub answers the watch with `ended` once it is asked twice.
fn job_app(ended: Value) -> (App, std::sync::mpsc::Receiver<spark_dialog::mcp::Incoming>, Arc<Mutex<usize>>) {
    let (mut app, rx, tx) = app_with(&["files"]);
    let asked = Arc::new(Mutex::new(0usize));
    let log = asked.clone();
    app.servers.push(stub(
        0,
        "files",
        Box::new(move |v, send| {
            let n = *log.lock().unwrap();
            if let Some(r) = ordinary("files", v, &job_tools(), &job_rows(n >= 2)) {
                return send(r);
            }
            if v.get("method").and_then(Value::as_str) == Some("tools/call") {
                *log.lock().unwrap() += 1;
                let sc = if n >= 1 { ended.clone() } else { json!({"receipt": ""}) };
                send(result(
                    &v["id"],
                    json!({"content": [{"type": "text", "text": ""}], "structuredContent": sc, "isError": false}),
                ));
            }
        }),
        tx,
    ));
    app.start();
    assert!(pump(&mut app, &rx, |a| a.providers[0].ready && !a.providers[0].tools.is_empty()));
    app.view = View::Section(0);
    (app, rx, asked)
}

/// Correction 8: the watch's answer that says the job ended carries its receipt once, as copy and move say theirs, with
/// its undo at hand; a failure says so, and has none.
#[test]
fn a_job_that_ended_says_so_on_the_status_line_with_its_undo() {
    let done = json!({"receipt": "disk.img.gz extracted to disk.img",
                      "undo": {"name": "files_trash", "arguments": {"path": "/h/disk.img", "expected": "1 2 3"}}});
    let (mut app, rx, _) = job_app(done);
    assert!(pump_for(&mut app, &rx, Duration::from_secs(8), |a| a.reply.is_some()), "the receipt came");
    let reply = app.reply.clone().unwrap();
    assert_eq!(
        (reply.mark, reply.text.as_str(), reply.undo),
        (Mark::Done, "disk.img.gz extracted to disk.img", true)
    );
    let undo = app.undo.clone().expect("its undo at hand, for the word undo");
    assert_eq!(undo.call.name, "files_trash");
    assert_eq!(undo.call.arguments["path"], json!("/h/disk.img"));

    let failed = json!({"receipt": "disk.img.gz cannot be extracted: it is damaged", "failed": true});
    let (mut app, rx, _) = job_app(failed);
    assert!(pump_for(&mut app, &rx, Duration::from_secs(8), |a| a.reply.is_some()));
    let reply = app.reply.clone().unwrap();
    assert_ne!(reply.mark, Mark::Done, "a failure is said as one");
    assert_eq!(reply.text, "disk.img.gz cannot be extracted: it is damaged");
    assert!(app.undo.is_none(), "and has no undo");
}

/// Correction 8: a folder's read that carries a receipt (a job ended while no page asked) says it once.
#[test]
fn a_folders_read_that_carries_a_receipt_says_it() {
    let rows = spark_dialog::model::rows(
        &json!({"title": "downloads", "rows": [], "told": {"receipt": "trip.zip extracted to trip",
               "undo": {"name": "files_trash", "arguments": {"path": "/h/trip"}}}})
        .to_string(),
    )
    .unwrap();
    assert_eq!(rows.told.as_ref().and_then(|t| t["receipt"].as_str()), Some("trip.zip extracted to trip"));
    let none = spark_dialog::model::rows(&json!({"title": "downloads", "rows": []}).to_string()).unwrap();
    assert!(none.told.is_none());
}

/// Correction 8: a job's row is no file. It reads its kind, "job", and the files page leaves it out of every file's
/// action; its row's Enter stops it.
#[test]
fn a_jobs_row_is_of_kind_job_and_no_file() {
    let rows = spark_dialog::model::rows(
        &json!({"title": "downloads", "rows": [{"id": "files:job:0123456789abcdef", "text": "disk.img.gz", "kind": "job",
               "columns": ["1.0 MB of 4.0 MB"], "tool": {"name": "files_job_stop", "arguments": {"id": "0123456789abcdef"}},
               "watch": {"name": "files_job", "arguments": {"id": "0123456789abcdef"}}}]})
        .to_string(),
    )
    .unwrap();
    let row = &rows.rows[0];
    assert!(row.job && row.page.is_none());
    assert!(!spark_dialog::files::checkable(row), "no check takes it");
    assert_eq!(row.tool.as_ref().map(|t| t.name.as_str()), Some("files_job_stop"), "Enter stops it");
}
