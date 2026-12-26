//! printing's add a device in the dialog: the page opens on the row its provider names (opens_on), and an add that
//! ends with a scanner alone opens printing with that scanner lit (the design's "how adding ends").
mod common;
use common::*;
use serde_json::{json, Value};
use spark_dialog::app::{App, HintKey, Item, Mode, View};

const ADD: &str = "spark-shell://printers/rows/add";

fn row(id: &str, text: &str, extra: Value) -> Value {
    let mut r = json!({"id": id, "sign": "blank", "text": text, "tool": null, "more": [], "columns": [], "children": null, "group": null});
    r.as_object_mut().unwrap().extend(extra.as_object().unwrap().clone());
    r
}

fn lit_id(a: &App) -> Option<String> {
    match a.picks().get(a.sel)? {
        Item::Row(p, r) => Some(a.providers[*p].rows.rows[*r].id.clone()),
        Item::Folder(i) => Some(a.folder.as_ref()?.2.rows[*i].id.clone()),
        _ => None,
    }
}

#[test]
fn the_add_page_opens_on_its_named_row_and_a_scanner_alone_lights_it_on_printing() {
    let (mut app, rx, tx) = app_with(&["printers", "scanners"]);
    let printing = json!({"title": "printers", "rows": [row("printers:none", "no printers added yet", json!({"muted": true}))]});
    let add = json!({"title": "add a device", "state": "", "opens_on": "printers:found:p1", "rows": [
        row("printers:found:p0", "Old printer", json!({"columns": ["added as Old"], "muted": true})),
        row("printers:found:p1", "Office printer", json!({"tool": {"name": "printers_add", "arguments": {"address": "ipp://192.0.2.20/ipp/print"}}})),
        row("printers:discovery", "network discovery", json!({"group": "", "row_kind": "switch",
            "switch": {"on": true, "turn_on": {"name": "printers_discovery_on", "arguments": {}}, "turn_off": {"name": "printers_discovery_off", "arguments": {}}}})),
        row("printers:address", "add by address", json!({"group": "", "tool": {"name": "printers_add", "arguments": {}, "ask": ["address"]}})),
    ]});
    let tools = json!([{"name": "printers_add", "title": "printers add ADDRESS", "inputSchema": {"type": "object", "properties": {"address": {"type": "string"}}},
        "annotations": {"readOnlyHint": false, "destructiveHint": false}}]);
    let script: Script = Box::new(move |v, send| {
        if v.get("method").and_then(Value::as_str) == Some("resources/read") && v["params"]["uri"] == json!(ADD) {
            return send(result(
                &v["id"],
                json!({"contents": [{"uri": ADD, "mimeType": "application/json", "text": add.to_string()}]}),
            ));
        }
        if let Some(r) = ordinary("printers", v, &tools, &printing) {
            return send(r);
        }
        if v.get("method").and_then(Value::as_str) == Some("tools/call") {
            let sc = json!({"status": "succeeded", "receipt": "added 192.0.2.20", "open": "spark-shell://printers/rows",
                "lit": "scanners:row:scanner-QQ"});
            send(result(
                &v["id"],
                json!({"content": [{"type": "text", "text": "added 192.0.2.20"}], "structuredContent": sc, "isError": false}),
            ));
        }
    });
    app.servers.push(stub(0, "printers", script, tx.clone()));
    let scanners = json!({"title": "scanners", "rows": [
        row("scanners:row:scanner-QQ", "Office scanner", json!({"sign": "opens", "children": "spark-shell://scanners/rows/scanner/QQ"})),
        row("scanners:row:add", "add a device", json!({"sign": "opens", "group": "", "children": ADD}))]});
    let none = json!([]);
    app.servers.push(stub(
        1,
        "scanners",
        Box::new(move |v, send| {
            if let Some(r) = ordinary("scanners", v, &none, &scanners) {
                send(r);
            }
        }),
        tx,
    ));
    app.start();
    assert!(pump(&mut app, &rx, |a| a.providers.iter().all(|p| p.ready && !p.rows.rows.is_empty())));
    app.view = View::Section(0);
    app.came_from.push(View::Home);
    let link = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(1, 1)))
        .expect("add a device on printing");
    (app.in_list, app.sel, app.list_keys) = (true, link, true);
    app.hint_key(HintKey::Enter);
    assert!(matches!(&app.view, View::Folder(0, u) if u == ADD), "{:?}", app.view);
    assert!(pump(&mut app, &rx, |a| a.folder.is_some()));
    assert_eq!(lit_id(&app).as_deref(), Some("printers:found:p1"), "the row the provider names, not the first");
    // Enter on it asks, the answer adds, and the step lands on printing with its scanner lit
    app.in_list = true;
    app.hint_key(HintKey::Enter);
    if matches!(app.mode, Mode::Confirm(_)) {
        // a question where the tool asks one: its verb
        let yes = app.picks().iter().position(|it| matches!(it, Item::Question(true))).expect("the verb's row");
        app.sel = yes;
        app.hint_key(HintKey::Enter);
    }
    assert!(pump(&mut app, &rx, |a| a.view == View::Section(0)), "{:?} {:?}", app.view, app.reply);
    assert!(
        pump(&mut app, &rx, |a| lit_id(a).as_deref() == Some("scanners:row:scanner-QQ")),
        "lit: {:?}",
        lit_id(&app)
    );
}
