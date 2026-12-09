// A row's watch (#a4-archive-jobs): work that goes on apart from the page, an archive job, is asked how it stands
// about once a second while its row shows, and the page is read again when it answers. A provider never pushes.
mod common;
use common::*;
use serde_json::{json, Value};
use spark_dialog::app::View;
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
