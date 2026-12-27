//! Notes are files (#a5-notes-on-files): the notes page is files' own view of the notes folder, with a floor. The same
//! rows, key row and F9 lists as files at that folder, but `..` at the floor and the rows that leave it; F7 makes a
//! note in the folder on screen; Left, the location line, the second pane and a pick stop at the floor.
mod common;
use common::{app_with, chips_without_words, frame, ordinary, pump, result, strip_has_shortcut, stub, words, Script};
use serde_json::{json, Value};
use spark_dialog::app::{App, HintKey, Item, View, DESTS};
use spark_dialog::files::Page;
use spark_dialog::mcp::Incoming;
use spark_dialog::model;
use std::sync::{Arc, Mutex};

const HOME: &str = "/data/me";
const FLOOR: &str = "/data/me/notes";
const WORK: &str = "/data/me/notes/work";

fn uri(path: &str) -> String {
    format!("spark-shell://files/rows/{}", spark_dialog::search::b64(path))
}

fn tools() -> Value {
    let path = json!({"type": "string", "minLength": 2, "maxLength": 4096, "format": "path"});
    let name = json!({"type": "string", "minLength": 1, "maxLength": 255});
    let one = |n: &str, props: Value| json!({"name": n, "title": n.replace('_', " "), "inputSchema": {"type": "object", "properties": props, "additionalProperties": false}, "annotations": {"destructiveHint": false}});
    json!([
        one("files_open", json!({"path": path})),
        one("files_browse", json!({"path": path})),
        one("files_reveal", json!({"path": path})),
        one("files_app", json!({"path": path})),
        one("files_preview", json!({"path": path})),
        one("files_rename", json!({"path": path, "name": name})),
        one("files_move", json!({"path": path, "to": path})),
        one("files_copy", json!({"path": path, "to": path})),
        one("files_trash", json!({"path": path})),
        one("files_new_folder", json!({"path": path, "name": name})),
        one("files_new_text", json!({"path": path, "name": name})),
        one("notes_new", json!({"folder": path}))
    ])
}

/// The kinds as the provider writes them where a system file manager is configured: reveal and browse among them.
fn kinds() -> Value {
    let steps = json!([
        {"name": "files_reveal", "said": "reveal in the system file manager"},
        {"name": "files_rename", "ask": ["name"], "said": "rename"},
        {"name": "files_move", "pick": "to", "said": "move to a folder"},
        {"name": "files_copy", "pick": "to", "said": "copy to a folder"},
        {"name": "files_trash", "said": "trash"}
    ]);
    let mut file = vec![
        json!({"name": "files_app", "said": "open in app"}),
        json!({"name": "files_preview", "said": "view"}),
    ];
    file.extend(steps.as_array().unwrap().iter().cloned());
    let mut dir = vec![json!({"name": "files_app", "said": "open in app"})];
    dir.extend(steps.as_array().unwrap().iter().cloned());
    json!({"file": {"tool": {"name": "files_open", "said": "open"}, "more": file},
           "dir": {"tool": {"name": "files_browse", "said": "open in the system file manager"}, "more": dir}})
}

/// A folder's rows as files writes them: `..` but at your home, its folders and files, its own row.
fn folder(here: &str, up: Option<&str>, dirs: &[&str], files: &[&str]) -> Value {
    let mut rows = vec![];
    if let Some(u) = up {
        rows.push(json!({"id": "files:up", "sign": "opens", "text": "..", "columns": [], "children": uri(u)}));
    }
    for d in dirs {
        let p = format!("{here}/{d}");
        rows.push(
            json!({"id": format!("files:dir:{d}"), "object": true, "sign": "opens", "text": d, "columns": ["1 item"], "children": uri(&p), "kind": "dir", "args": {"path": p}}),
        );
    }
    for f in files {
        let p = format!("{here}/{f}");
        rows.push(json!({"id": format!("files:file:{f}"), "object": true, "sign": "blank", "text": f, "columns": ["12 B", "today"], "kind": "file", "args": {"path": p}}));
    }
    rows.push(json!({"id": "files:here", "sign": "opens", "text": "this folder", "columns": [], "more": [
        {"name": "files_new_folder", "arguments": {"path": here}, "ask": ["name"], "said": "new folder"},
        {"name": "files_new_text", "arguments": {"path": here}, "ask": ["name"], "said": "new file"},
        {"name": "files_browse", "arguments": {"path": here}, "said": "open in the system file manager"}]}));
    let title = here.replacen(HOME, "~", 1);
    json!({"title": title, "here": here, "kinds": kinds(), "rows": rows, "short": []})
}

fn rows_of(u: &str) -> Option<Value> {
    if u == uri(FLOOR) {
        Some(folder(FLOOR, Some(HOME), &["work"], &["2026-12-15 0912.md", "shop.md"]))
    } else if u == uri(WORK) {
        Some(folder(WORK, Some(FLOOR), &[], &["plan.md"]))
    } else if u == uri(HOME) {
        Some(folder(HOME, None, &["notes"], &["todo.txt"]))
    } else {
        None
    }
}

type Calls = Arc<Mutex<Vec<Value>>>;

fn answer(v: &Value, uri: &str, rows: &Value) -> Value {
    result(
        &v["id"],
        json!({"contents": [{"uri": uri, "mimeType": "application/json", "text": rows.to_string()}]}),
    )
}

fn files_stub() -> Script {
    let root = json!({"title": "files", "rows": [{"id": "files:root:a", "sign": "opens", "text": "~", "columns": [], "children": uri(HOME)}], "short": []});
    Box::new(move |v, send| {
        let u = v.pointer("/params/uri").and_then(Value::as_str).unwrap_or("").to_string();
        if v.get("method").and_then(Value::as_str) == Some("resources/read") {
            if let Some(rows) = rows_of(&u) {
                return send(answer(v, &u, &rows));
            }
        }
        if let Some(r) = ordinary("files", v, &tools(), &root) {
            send(r)
        }
    })
}

fn notes_stub(calls: Calls) -> Script {
    let short = json!({"title": "notes", "rows": [
        {"id": "notes:new", "sign": "opens", "text": "new note", "tool": {"name": "notes_new", "arguments": {}}, "columns": []},
        {"id": "notes:open shop.md", "sign": "blank", "text": "shop.md", "tool": {"name": "notes_open", "arguments": {"name": "shop.md"}}, "columns": ["today"]}
    ], "short": []});
    Box::new(move |v, send| {
        let u = v.pointer("/params/uri").and_then(Value::as_str).unwrap_or("").to_string();
        if v.get("method").and_then(Value::as_str) == Some("resources/read") && u == spark_dialog::notes::FOLDER {
            calls.lock().unwrap().push(json!({"read": u}));
            return send(answer(v, &u, &json!({"title": "notes", "here": FLOOR, "rows": [], "short": []})));
        }
        if let Some(r) = ordinary("notes", v, &tools(), &short) {
            return send(r);
        }
        if v.get("method").and_then(Value::as_str) == Some("tools/call") {
            calls.lock().unwrap().push(v["params"].clone());
            send(result(
                &v["id"],
                json!({"content": [{"type": "text", "text": "done"}], "structuredContent": {"receipt": "opened 2026-12-15 0913.md"}, "isError": false}),
            ));
        }
    })
}

/// Home with files (0) and notes (1) running.
fn starting() -> (App, std::sync::mpsc::Receiver<Incoming>, Calls) {
    let (mut app, rx, tx) = app_with(&["files", "notes"]);
    let calls: Calls = Arc::new(Mutex::new(vec![]));
    app.servers.push(stub(0, "files", files_stub(), tx.clone()));
    app.servers.push(stub(1, "notes", notes_stub(calls.clone()), tx));
    app.start();
    (app, rx, calls)
}

#[test]
fn home_opens_notes_before_the_first_provider_response() {
    let (mut app, rx, _) = starting();
    notes_page(&mut app, &rx);
    assert!(app.reply.is_none(), "no provider request before initialize");
}

fn started() -> (App, std::sync::mpsc::Receiver<Incoming>, Calls) {
    let (mut app, rx, calls) = starting();
    assert!(
        pump(&mut app, &rx, |a| a.providers.iter().all(|p| p.ready && !p.rows.rows.is_empty())),
        "the stubs never got ready"
    );
    (app, rx, calls)
}

fn landed(app: &App, path: &str) -> bool {
    app.folder
        .as_ref()
        .is_some_and(|(p, u, r)| *p == 0 && *u == uri(path) && r.here.as_deref() == Some(path))
}

/// The notes page opened from home, as its row opens it: files' view of the notes folder, its rows come.
fn notes_page(app: &mut App, rx: &std::sync::mpsc::Receiver<Incoming>) {
    let at = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Dest(d) if DESTS[*d].name == "notes"))
        .expect("home has notes");
    app.light(at);
    app.enter();
    assert!(pump(app, rx, |a| landed(a, FLOOR)), "the notes page is files' view of the notes folder");
}

/// The same folder in files' own view, its rows as they come from the provider.
fn files_view(app: &mut App, path: &str) {
    app.notes_floor = None;
    app.view = View::Folder(0, uri(path));
    app.folder = Some((0, uri(path), model::rows(&rows_of(&uri(path)).unwrap().to_string()).unwrap()));
}

fn texts(app: &App) -> Vec<String> {
    let rows = &app.folder.as_ref().unwrap().2;
    app.picks()
        .iter()
        .filter_map(|it| match it {
            Item::Folder(i) => Some(rows.rows[*i].text.clone()),
            _ => None,
        })
        .collect()
}

fn hint(app: &App) -> String {
    app.hint().iter().map(|(t, _)| t.as_str()).collect()
}

fn light(app: &mut App, text: &str) {
    let rows = app.folder.as_ref().unwrap().2.clone();
    let at = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Folder(i) if rows.rows[*i].text == text))
        .unwrap_or_else(|| panic!("no row {text}"));
    app.light(at);
}

/// F9's list on the lit row, as its labels.
fn actions(app: &mut App) -> Vec<String> {
    app.hint_key(HintKey::Actions);
    assert!(matches!(app.files.page, Page::Actions(_)), "F9 opened the actions");
    let l = app
        .items()
        .iter()
        .filter_map(|it| match it {
            Item::Files(l) if l.action.is_some() => Some(l.label.clone()),
            _ => None,
        })
        .collect();
    app.escape();
    l
}

const LEAVE: [&str; 3] = ["open in the system file manager", "reveal in the system file manager", "open in app"];

#[test]
fn the_notes_page_is_files_view_of_the_notes_folder_but_what_leaves_its_floor() {
    let (mut app, rx, calls) = started();
    notes_page(&mut app, &rx);
    assert!(
        calls.lock().unwrap().iter().any(|c| c["read"] == spark_dialog::notes::FOLDER),
        "notes named the folder"
    );
    assert_eq!(app.title(), "notes");
    let notes_rows = texts(&app);
    let notes_bar = hint(&app);
    let mut on = vec![];
    for row in ["work", "shop.md", "this folder"] {
        light(&mut app, row);
        on.push(actions(&mut app));
    }
    files_view(&mut app, FLOOR);
    assert_eq!(app.title(), "files");
    let files_rows = texts(&app);
    assert_eq!(files_rows[0], "..", "files has the folder above");
    assert_eq!(notes_rows, files_rows[1..], "the same rows but `..` at the floor");
    assert_eq!(notes_bar, hint(&app), "the same key row: F7 is a new note on it");
    for (k, row) in ["work", "shop.md", "this folder"].iter().enumerate() {
        light(&mut app, row);
        let files = actions(&mut app);
        let want: Vec<String> = files
            .iter()
            .filter(|l| !(LEAVE.contains(&l.as_str()) && (*row != "shop.md" || l.as_str() != "open in app")))
            .cloned()
            .collect();
        assert!(on[k].contains(&"new note".into()));
        assert_eq!(
            on[k].iter().filter(|s| *s != "new note").cloned().collect::<Vec<_>>(),
            want,
            "{row}: files' F9 list without the rows that leave the floor"
        );
        assert!(files.len() >= on[k].len() || *row == "shop.md", "{row}: files offers them");
    }
}

#[test]
fn new_note_is_visible_and_immediate_from_the_prompt_list_and_actions() {
    for focus in 0..3 {
        let (mut app, rx, calls) = started();
        notes_page(&mut app, &rx);
        app.in_list = false;
        if focus != 0 {
            light(&mut app, "shop.md");
        }
        let places = app.key_places(1).unwrap();
        assert!(places.more.iter().flatten().any(|(label, _, keys)| label == "F7" && keys == &[HintKey::New]));
        if focus == 2 {
            app.hint_key(HintKey::Actions);
        }
        app.hint_key(HintKey::New);
        assert!(pump(&mut app, &rx, |_| calls.lock().unwrap().iter().any(|c| c["name"] == "notes_new")));
        assert_eq!(app.files.page, Page::List);
        assert_eq!(
            calls
                .lock()
                .unwrap()
                .iter()
                .filter(|c| c["name"] == "notes_new" && c["arguments"]["folder"] == FLOOR)
                .count(),
            1
        );
    }
}

#[test]
fn f7_makes_a_note_in_the_folder_on_screen_with_no_question() {
    let (mut app, rx, calls) = started();
    notes_page(&mut app, &rx);
    light(&mut app, "work");
    app.enter();
    assert!(pump(&mut app, &rx, |a| landed(a, WORK)), "work opened");
    app.hint_key(HintKey::New);
    assert!(
        pump(&mut app, &rx, |_| calls.lock().unwrap().iter().any(|c| c["name"] == "notes_new")),
        "F7 ran notes_new"
    );
    let c = calls.lock().unwrap().clone();
    let call = c.iter().find(|c| c["name"] == "notes_new").unwrap();
    assert_eq!(call["arguments"]["folder"], WORK, "in the folder on screen: {call}");
    assert!(app.files.page == Page::List, "no question, no form");
}

#[test]
fn a_pick_of_a_folder_stops_at_the_floor() {
    let (mut app, rx, _calls) = started();
    notes_page(&mut app, &rx);
    light(&mut app, "shop.md");
    app.hint_key(HintKey::Move);
    assert!(app.picking.is_some(), "F6 in one pane picks the folder to move it to");
    assert!(!texts(&app).iter().any(|t| t == ".."), "the pick lists no folder above the notes folder");
    app.left();
    assert!(!landed(&app, HOME), "Left never takes the pick above the floor");
}

#[test]
fn left_the_location_line_and_the_second_pane_stop_at_the_floor() {
    let (mut app, rx, _calls) = started();
    notes_page(&mut app, &rx);
    // the second pane opens on the notes folder: no `..` in it either
    app.size = (120, 40);
    app.hint_key(HintKey::Pane);
    let other = app.files.other.as_ref().and_then(|o| o.rows.as_ref()).expect("a second pane");
    assert!(!other.rows.iter().any(|r| r.text == ".."), "the second pane stops at the floor");
    app.hint_key(HintKey::Pane);
    app.size = (60, 40);
    light(&mut app, "work");
    app.enter();
    assert!(pump(&mut app, &rx, |a| landed(a, WORK)), "work opened");
    assert!(
        texts(&app).first().is_some_and(|t| t == ".."),
        "under the floor `..` stays: it goes to the notes folder"
    );
    // the location line names the folders from the notes folder down
    let s = frame(&mut app, 900.0, 700.0);
    let said: Vec<String> = words(&s).into_iter().map(|w| w.0).collect();
    assert!(said.iter().any(|w| w == "work"), "work on the location line: {said:?}");
    assert!(!said.iter().any(|w| w == "me" || w == "data"), "nothing above the notes folder: {said:?}");
    // Left goes back to the notes folder, then out of the page, never to your home's folder
    app.left();
    assert!(pump(&mut app, &rx, |a| landed(a, FLOOR)), "Left: the notes folder");
    app.left();
    assert!(!landed(&app, HOME), "Left never opens the folder above the floor");
    assert!(app.notes_floor.is_none(), "out of the page: the floor goes with it");
}

#[test]
fn files_view_of_the_notes_folder_keeps_its_folder_above() {
    let (mut app, rx, _calls) = started();
    notes_page(&mut app, &rx);
    app.back_key();
    assert!(app.notes_floor.is_none(), "home: the floor is gone");
    let f = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Dest(d) if DESTS[*d].name == "files"))
        .unwrap();
    app.light(f);
    app.enter();
    assert!(pump(&mut app, &rx, |a| landed(a, HOME)), "files opened at your home");
    light(&mut app, "notes");
    app.enter();
    assert!(pump(&mut app, &rx, |a| landed(a, FLOOR)), "the notes folder in files");
    assert_eq!(texts(&app).first().map(String::as_str), Some(".."), "files keeps the folder above");
    assert_eq!(app.title(), "files");
}

#[test]
fn opened_on_notes_the_page_is_files_view_of_the_notes_folder() {
    // spark-shell desktop home notes starts the dialog on the notes section (--home notes)
    let (mut app, rx, tx) = app_with(&["files", "notes"]);
    let calls: Calls = Arc::new(Mutex::new(vec![]));
    app.servers.push(stub(0, "files", files_stub(), tx.clone()));
    app.servers.push(stub(1, "notes", notes_stub(calls), tx));
    app.view = View::Section(1);
    app.start();
    assert!(pump(&mut app, &rx, |a| landed(a, FLOOR)), "the notes page, not the notes section's rows");
    assert_eq!(app.notes_floor.as_deref(), Some(FLOOR));
    assert!(!texts(&app).iter().any(|t| t == ".."), "with its floor");
}

#[test]
fn select_in_the_actions_and_the_preview_checks_the_same_note() {
    for key in [HintKey::Actions, HintKey::View] {
        let (mut app, rx, _) = started();
        notes_page(&mut app, &rx);
        let id = "files:file:shop.md";
        let row = app.folder.as_mut().unwrap().2.rows.iter_mut().find(|r| r.id == id).unwrap();
        row.page = Some("spark-shell://files/preview/shop".into());
        app.pixels = true;
        light(&mut app, "shop.md");
        for (w, h) in [(540., 720.), (1366., 900.)] {
            let scene = frame(&mut app, w, h);
            // a shortcut is on the strip with its word or not at all: at 540 pixels new note and preview stay in F9's list
            assert_eq!(chips_without_words(&app, &scene), Vec::<String>::new(), "{w}x{h}");
            let chip = |k| {
                scene
                    .hits
                    .iter()
                    .find(|hit| hit.target == spark_dialog::scene::Target::Key(k) && hit.y >= h - 48.)
                    .unwrap_or_else(|| panic!("{k:?} missing at {w}x{h}"))
            };
            let esc = chip(HintKey::Escape);
            let shortcuts: &[HintKey] = if w < 1000. {
                &[HintKey::Select]
            } else {
                &[HintKey::Select, HintKey::New, HintKey::View]
            };
            for &key in shortcuts {
                let hit = chip(key);
                assert_eq!((hit.y, hit.h), (esc.y, esc.h));
                assert_eq!(scene.hit(hit.x + 1., hit.y + 1.), Some(&hit.target));
            }
        }
        app.hint_key(key);
        if key == HintKey::View {
            assert_eq!(app.view, View::Preview);
        } else {
            assert!(matches!(app.files.page, Page::Actions(_)));
        }
        app.hint_key(HintKey::Select);
        assert!(pump(&mut app, &rx, |a| landed(a, FLOOR)));
        assert!(app.files.checked(id), "{key:?}");
    }
}

#[test]
fn every_chip_on_the_notes_strip_says_its_word_at_every_width() {
    // the owner's photo of v0.235.1, a window 60 columns wide: "back [Esc] open [Enter] [Space] [F7] ... actions [F9]"
    let (mut app, rx, _) = started();
    notes_page(&mut app, &rx);
    app.pixels = true;
    light(&mut app, "shop.md");
    for w in (400..=1400).step_by(20) {
        let scene = frame(&mut app, w as f64, 720.);
        assert_eq!(chips_without_words(&app, &scene), Vec::<String>::new(), "at {w}px");
        // a shortcut joins only in the room left once Enter and F9 have their words
        if strip_has_shortcut(&app, &scene) {
            let said: Vec<String> = words(&scene).into_iter().filter(|t| t.2 > 680.).map(|t| t.0).collect();
            assert!(
                said.windows(2).any(|p| p == ["open", "Enter"]) && said.windows(2).any(|p| p == ["actions", "F9"]),
                "at {w}px: {said:?}"
            );
        }
    }
    let scene = frame(&mut app, 720., 720.);
    let said: Vec<String> = words(&scene).into_iter().filter(|t| t.2 > 680.).map(|t| t.0).collect();
    assert!(
        said.windows(2).any(|p| p == ["select", "Space"]) && said.windows(2).any(|p| p == ["new note", "F7"]),
        "{said:?}"
    );
}

#[test]
fn the_notes_strip_in_the_terminal_drops_a_shortcut_before_its_word() {
    let (mut app, rx, _) = started();
    notes_page(&mut app, &rx);
    light(&mut app, "shop.md");
    let p = common::palette("tokyonight-night");
    for w in 40..=120u16 {
        app.size = (w, 30);
        let mut b = spark_dialog::grid::Buffer::empty(spark_dialog::grid::Rect::new(0, 0, w, 30));
        let drawn = spark_dialog::ui::draw(&app, &p, "12:00", &mut b);
        let y = spark_dialog::ui::keys_y(30);
        let cell = |x: u16| b[(x, y)].symbol().to_string();
        let mut shortcuts = 0;
        for (from, to, _, key) in drawn
            .keys
            .iter()
            .filter(|k| k.2 == y && matches!(k.3, HintKey::Select | HintKey::New | HintKey::View))
        {
            let place: String = (*from..*to).map(cell).collect();
            assert!(place.split_whitespace().count() >= 2, "{w} columns: {key:?} without its word: {place:?}");
            shortcuts += 1;
        }
        assert!(w < 72 || shortcuts == 2, "{w} columns: select and new note fit");
        let line: String = (0..w).map(cell).collect();
        assert!(
            shortcuts == 0 || (line.contains("actions") && line.contains("open")),
            "{w} columns: a shortcut before F9's and Enter's words: {line:?}"
        );
    }
}

#[test]
fn an_empty_notes_folder_keeps_back_new_note_and_actions_at_every_width() {
    let (mut app, rx, _) = started();
    notes_page(&mut app, &rx);
    app.folder.as_mut().unwrap().2.rows.retain(spark_dialog::files::is_summary);
    let expected = ["back", "Esc", "new note", "F7", "actions", "F9"];
    let p = common::palette("tokyonight-night");
    for w in spark_dialog::app::MIN_WIDTH..=120u16 {
        app.size = (w, 30);
        let mut b = spark_dialog::grid::Buffer::empty(spark_dialog::grid::Rect::new(0, 0, w, 30));
        let drawn = spark_dialog::ui::draw(&app, &p, "12:00", &mut b);
        let y = spark_dialog::ui::keys_y(30);
        let keys: String = (0..w).map(|x| b[(x, y)].symbol()).collect();
        assert_eq!(
            keys.split_whitespace().collect::<Vec<_>>(),
            expected.join(" ").split_whitespace().collect::<Vec<_>>(),
            "{w}"
        );
        assert_eq!(
            drawn.keys.iter().filter(|k| k.2 == y).map(|k| k.3).collect::<Vec<_>>(),
            [HintKey::Escape, HintKey::New, HintKey::Actions]
        );
    }
    app.pixels = true;
    let m = spark_dialog::scene::Metrics { sw: 8., ..common::M };
    for w in (360..=1400).step_by(20) {
        app.size = spark_dialog::scene::size(&app, &m, w as f64, 720.);
        let scene = spark_dialog::scene::build(&app, &p, &m, w as f64, 720., &[]);
        let said: Vec<_> = words(&scene).into_iter().filter(|t| t.2 > 680.).map(|t| t.0).collect();
        assert_eq!(said, expected, "{w}");
    }
}

#[test]
fn renaming_a_note_keeps_its_markdown_extension_only_in_notes() {
    for (notes, old, typed, expected) in [
        (true, "shop.md", "ideas", "ideas.md"),
        (true, "shop.md", "ideas.md", "ideas.md"),
        (true, "work", "plans", "plans"),
        (false, "shop.md", "ideas", "ideas"),
    ] {
        let (mut app, rx, _) = started();
        notes_page(&mut app, &rx);
        if !notes {
            files_view(&mut app, FLOOR);
        }
        light(&mut app, old);
        app.hint_key(HintKey::Rename);
        assert!(app.files.form());
        app.set_draft(typed);
        app.enter();
        let step = &app.running.as_ref().unwrap().2;
        assert_eq!(step.call.name, "files_rename");
        assert_eq!(step.call.arguments["name"], expected);
    }
}

#[test]
fn unmatched_words_keep_enter_in_an_empty_notes_folder() {
    for pixels in [false, true] {
        let (mut app, rx, _) = started();
        notes_page(&mut app, &rx);
        app.pixels = pixels;
        app.folder.as_mut().unwrap().2.rows.retain(spark_dialog::files::is_summary);
        app.focus_prompt();
        app.paste("unmatched words");
        assert!(!app.in_list && app.picks().is_empty());
        let keys = app.key_places(1).unwrap();
        assert_eq!(keys.enter.key, "Enter");
        assert!(keys.enter.live);
        assert!(keys.third.key.is_empty());
        assert_eq!(keys.enter.actions, [HintKey::Enter]);
        app.hint_key(HintKey::Enter);
        assert_eq!(app.input, "unmatched words");
        assert!(
            app.reply.as_ref().is_some_and(|r| r.text.starts_with("no row by these words")),
            "{:?}",
            app.reply.as_ref().map(|r| &r.text)
        );
    }
}
