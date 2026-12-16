//! Notes keys (#a5-notes): every action on a note has a key on the key bar. F8 trashes the lit note with its undo,
//! F6 opens the list of categories to move it to, F2 renames, Enter says edit; Enter on a category's own row steps
//! its color, and the key bar says so.
mod common;
use common::*;
use serde_json::{json, Value};
use spark_dialog::app::{App, HintKey, Item, View};
use spark_dialog::mcp::Incoming;
use std::sync::{Arc, Mutex};

fn tool(name: &str, args: &[&str]) -> Value {
    let props: serde_json::Map<String, Value> = args.iter().map(|a| (a.to_string(), json!({"type": "string"}))).collect();
    json!({"name": name, "title": name.replace('_', " "), "inputSchema": {"type": "object", "properties": props, "required": [args[0]], "additionalProperties": false},
        "annotations": {"readOnlyHint": false, "destructiveHint": false, "idempotentHint": false}})
}

fn tools() -> Value {
    json!([
        tool("notes_open", &["name"]),
        tool("notes_trash", &["name"]),
        tool("notes_move", &["name", "to"]),
        tool("notes_rename", &["name", "to"]),
        tool("notes_category_color", &["name"]),
        tool("notes_category_rename", &["name", "to"])
    ])
}

fn note(id: &str, text: &str, group: Option<&str>) -> Value {
    json!({"id": format!("notes:open {id}"), "sign": "blank", "text": text, "tool": {"name": "notes_open", "arguments": {"name": id}},
        "group": group, "columns": [], "children": null,
        "more": [{"name": "notes_rename", "arguments": {"name": id}, "ask": ["to"], "said": "rename"},
                 {"name": "notes_trash", "arguments": {"name": id}, "said": "trash"},
                 {"name": "notes_move", "arguments": {"name": id}, "said": "move", "children": format!("spark-shell://notes/rows/move/{}", id.replace('/', "_"))}]})
}

fn category(name: &str) -> Value {
    json!({"id": format!("notes:category-color {name}"), "sign": "heading", "text": name, "group": name, "columns": [], "children": null,
        "tool": {"name": "notes_category_color", "arguments": {"name": name}},
        "more": [{"name": "notes_category_rename", "arguments": {"name": name}, "ask": ["to"], "said": "rename"}]})
}

fn rows() -> Value {
    json!({"title": "notes", "rows": [
        note("loose.md", "Loose", None),
        category("art"), note("art/ink.md", "Ink", Some("art")),
        category("zoo"), note("zoo/feed.md", "Feed", Some("zoo"))
    ], "short": []})
}

fn notes_stub(calls: Arc<Mutex<Vec<Value>>>) -> Script {
    Box::new(move |v, send| {
        if v.get("method").and_then(Value::as_str) == Some("resources/read") {
            let uri = v.pointer("/params/uri").and_then(Value::as_str).unwrap_or("").to_string();
            if uri.starts_with("spark-shell://notes/rows/move/") {
                calls.lock().unwrap().push(json!({"read": uri}));
                let list = json!({"title": "move Ink to", "rows": [
                    {"id": "notes:move:zoo", "sign": "blank", "text": "zoo", "tool": {"name": "notes_move", "arguments": {"name": "art/ink.md", "to": "zoo"}}, "back": true, "more": [], "columns": [], "children": null}
                ], "short": []});
                return send(result(
                    &v["id"],
                    json!({"contents": [{"uri": uri, "mimeType": "application/json", "text": list.to_string()}]}),
                ));
            }
        }
        if let Some(r) = ordinary("notes", v, &tools(), &rows()) {
            return send(r);
        }
        if v.get("method").and_then(Value::as_str) != Some("tools/call") {
            return;
        }
        calls.lock().unwrap().push(v["params"].clone());
        let name = v.pointer("/params/name").and_then(Value::as_str).unwrap_or("");
        let sc = if name == "notes_trash" {
            json!({"receipt": "Ink is in the trash", "undo": {"name": "notes_restore", "arguments": {"name": "art/ink.md"}}})
        } else {
            json!({"receipt": format!("{name} done")})
        };
        send(result(
            &v["id"],
            json!({"content": [{"type": "text", "text": "done"}], "structuredContent": sc, "isError": false}),
        ));
    })
}

fn started() -> (App, std::sync::mpsc::Receiver<Incoming>, Arc<Mutex<Vec<Value>>>) {
    let (mut app, rx, tx) = app_with(&["notes"]);
    let calls = Arc::new(Mutex::new(vec![]));
    app.servers.push(stub(0, "notes", notes_stub(calls.clone()), tx));
    app.start();
    assert!(
        pump(&mut app, &rx, |a| a.providers[0].ready
            && !a.providers[0].tools.is_empty()
            && !a.providers[0].rows.rows.is_empty()),
        "the stub never got ready"
    );
    app.came_from.push(app.view.clone());
    app.view = View::Section(0);
    app.in_list = true;
    (app, rx, calls)
}

fn lit_on(app: &mut App, text: &str) {
    app.sel = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(p, r) if app.providers[*p].rows.rows[*r].text == text))
        .unwrap_or_else(|| panic!("no row {text}"));
}

fn hint_words(app: &App) -> String {
    app.hint()
        .iter()
        .map(|(w, _)| w.clone())
        .collect::<Vec<_>>()
        .join(" ")
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
}

#[test]
fn f8_trashes_the_lit_note_and_leaves_its_undo() {
    let (mut app, rx, calls) = started();
    lit_on(&mut app, "Ink");
    // the bar holds the page's keys, as files' does; a note's own steps keep their keys and show under F9 (the owner, v0.221)
    let bar = hint_words(&app);
    for word in ["Esc", "Edit Enter", "Actions F9"] {
        assert!(bar.contains(word), "the key bar names {word}: {bar}");
    }
    for word in ["Rename", "Move", "Trash"] {
        assert!(!bar.contains(word), "a note's step stays off the key bar: {bar}");
    }
    app.hint_key(HintKey::Trash);
    assert!(pump(&mut app, &rx, |a| a.undo.is_some()), "F8's step came back with its undo");
    let c = calls.lock().unwrap().clone();
    assert!(
        c.iter().any(|v| v["name"] == "notes_trash" && v["arguments"]["name"] == "art/ink.md"),
        "F8 trashed the lit note: {c:?}"
    );
}

#[test]
fn f6_opens_the_categories_to_move_the_lit_note_to() {
    let (mut app, rx, calls) = started();
    lit_on(&mut app, "Ink");
    app.hint_key(HintKey::Move);
    assert!(
        pump(&mut app, &rx, |_| calls
            .lock()
            .unwrap()
            .iter()
            .any(|v| v["read"].as_str().is_some_and(|u| u.starts_with("spark-shell://notes/rows/move/")))),
        "F6 opened the note's list of categories"
    );
    assert!(
        calls.lock().unwrap().iter().all(|v| v["name"] != "notes_move"),
        "nothing moved before a category is picked"
    );
}

#[test]
fn enter_on_a_category_steps_its_color_and_the_key_bar_says_so() {
    let (mut app, rx, calls) = started();
    lit_on(&mut app, "zoo");
    assert!(hint_words(&app).contains("Color Enter"), "the key bar names the color: {}", hint_words(&app));
    assert!(!hint_words(&app).contains("View F3"), "a category has nothing for F3: {}", hint_words(&app));
    app.enter();
    assert!(
        pump(&mut app, &rx, |_| calls.lock().unwrap().iter().any(|v| v["name"] == "notes_category_color")),
        "Enter ran the category's color"
    );
    let c = calls.lock().unwrap().clone();
    assert!(
        c.iter().any(|v| v["name"] == "notes_category_color" && v["arguments"]["name"] == "zoo"),
        "the lit category, zoo: {c:?}"
    );
}

#[test]
fn a_category_leads_its_group_with_a_gap_and_no_heading_words() {
    let (app, _rx, _calls) = started();
    let items = app.items();
    assert!(
        !items.iter().any(|it| matches!(it, Item::Heading(_))),
        "no heading words over a category: {items:?}"
    );
    let at = |text: &str| {
        items
            .iter()
            .position(|it| matches!(it, Item::Row(p, r) if app.providers[*p].rows.rows[*r].text == text))
            .unwrap()
    };
    for name in ["art", "zoo"] {
        let k = at(name);
        assert!(k > 0 && matches!(items[k - 1], Item::Blank), "a gap above {name}: {items:?}");
    }
}
