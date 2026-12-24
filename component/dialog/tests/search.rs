// The search from Home and the keys every row shares (#169): what is found, in which group, the rest
// of a kind, what the providers find for the words, Space on any row with a page, Enter on a row that
// is only its steps.
mod common;
use common::*;
use serde_json::{json, Value};
use spark_dialog::app::{search_uri, App, Found, Item, View};
use spark_dialog::mcp::Incoming;
use std::sync::mpsc::Receiver;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

fn tool(name: &str, title: &str) -> Value {
    json!({"name": name, "title": title, "inputSchema": {"type": "object", "properties": {"name": {"type": "string", "minLength": 1}}, "required": ["name"], "additionalProperties": false}})
}

fn row(id: &str, text: &str, tool: &str, more: Value, page: Option<&str>) -> Value {
    let name = id.split_once(' ').map(|(_, n)| n).unwrap_or(text);
    let mut r = json!({"id": id, "sign": "blank", "text": text, "tool": {"name": tool, "arguments": {"name": name}}, "more": more, "columns": [], "children": null, "group": null});
    if let Some(p) = page {
        r["page"] = json!(p);
    }
    r
}

fn apps() -> (Value, Value) {
    let tools = json!([tool("apps_open", "apps open NAME")]);
    let rows = json!({"title": "apps", "rows": [
        row("apps:open firefox", "firefox", "apps_open", json!([]), Some("spark-shell://apps/page/ZmlyZWZveA")),
        row("apps:open mousepad", "mousepad", "apps_open", json!([]), Some("spark-shell://apps/page/bW91c2VwYWQ")),
        row("apps:open mpv", "mpv", "apps_open", json!([]), Some("spark-shell://apps/page/bXB2"))
    ], "short": []});
    (tools, rows)
}

fn notes() -> (Value, Value) {
    let tools = json!([tool("notes_open", "notes open NAME"), tool("notes_trash", "notes trash NAME")]);
    let trash = |n: &str| json!([{"name": "notes_trash", "arguments": {"name": n}, "said": "trash"}]);
    let rows = json!({"title": "notes", "rows": [
        row("notes:open fish.md", "fish recipes", "notes_open", trash("fish.md"), None),
        row("notes:open trip.md", "field trip", "notes_open", trash("trip.md"), None),
        row("notes:open money.md", "finance", "notes_open", trash("money.md"), None),
        row("notes:open books.md", "fiction to read", "notes_open", trash("books.md"), None),
        row("notes:open veg.md", "vegetables", "notes_open", trash("veg.md"), None)
    ], "short": []});
    (tools, rows)
}

fn wifi() -> (Value, Value) {
    let tools = json!([tool("wifi_connect", "wifi connect NAME"), tool("wifi_forget", "wifi forget NAME")]);
    let rows = json!({"title": "wifi", "rows": [
        row("wifi:connect FiberNet", "FiberNet", "wifi_connect", json!([{"name": "wifi_forget", "arguments": {"name": "FiberNet"}, "said": "forget"}]), None),
        {"id": "wifi:saved Cafe", "sign": "blank", "text": "Cafe", "tool": null, "more": [{"name": "wifi_forget", "arguments": {"name": "Cafe"}, "said": "forget"}], "columns": ["saved, not around"], "children": null, "group": null}
    ], "short": []});
    (tools, rows)
}

fn files() -> (Value, Value) {
    let tools = json!([{"name": "files_open", "title": "files open PATH", "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}]);
    let rows = json!({"title": "files", "rows": [{"id": "files:root:x", "sign": "opens", "text": "~", "tool": null, "more": [], "columns": [], "children": "spark-shell://files/rows/eA", "group": null}], "short": []});
    (tools, rows)
}

/// A stub that answers the ordinary requests, a page for any page uri, and `extra` for the uris it names; it keeps
/// every uri it is asked to read.
fn stub_of(label: &'static str, tr: (Value, Value), extra: Vec<(String, Value)>, asked: Arc<Mutex<Vec<String>>>) -> Script {
    let (tools, rows) = tr;
    Box::new(move |v, send| {
        let uri = v.pointer("/params/uri").and_then(Value::as_str).unwrap_or("").to_string();
        if v.get("method").and_then(Value::as_str) == Some("resources/read") {
            asked.lock().unwrap().push(uri.clone());
            if uri.contains("/page/") {
                let page = json!({"title": "Firefox", "lines": ["Firefox", "Web Browser", "", "group      internet"], "bold": [0]});
                return send(result(
                    &v["id"],
                    json!({"contents": [{"uri": uri, "mimeType": "application/json", "text": page.to_string()}]}),
                ));
            }
            if let Some((_, r)) = extra.iter().find(|(u, _)| *u == uri) {
                return send(result(
                    &v["id"],
                    json!({"contents": [{"uri": uri, "mimeType": "application/json", "text": r.to_string()}]}),
                ));
            }
        }
        if let Some(r) = ordinary(label, v, &tools, &rows) {
            send(r);
        }
    })
}

fn file_hits() -> Value {
    let f = |id: &str, text: &str| json!({"id": id, "sign": "blank", "text": text, "tool": {"name": "files_open", "arguments": {"path": format!("/data/ada/{}", text)}}, "more": [], "columns": ["~"], "children": null, "group": null, "page": format!("spark-shell://files/preview/{}", id)});
    json!({"title": "match rep", "rows": [f("files:file:a", "report.pdf"), f("files:file:b", "old-report.txt")], "short": []})
}

struct Run {
    app: App,
    rx: Receiver<Incoming>,
    asked: Arc<Mutex<Vec<String>>>,
}

fn started() -> Run {
    let (mut app, rx, tx) = app_with(&["apps", "notes", "wifi", "files"]);
    let asked = Arc::new(Mutex::new(vec![]));
    let hits = vec![(search_uri("files", "match", "rep"), file_hits())];
    app.servers.push(stub(0, "apps", stub_of("apps", apps(), vec![], asked.clone()), tx.clone()));
    app.servers.push(stub(1, "notes", stub_of("notes", notes(), vec![], asked.clone()), tx.clone()));
    app.servers.push(stub(2, "wifi", stub_of("wifi", wifi(), vec![], asked.clone()), tx.clone()));
    app.servers.push(stub(3, "files", stub_of("files", files(), hits, asked.clone()), tx));
    app.start();
    assert!(
        pump(&mut app, &rx, |a| a.providers.iter().all(|p| p.ready && !p.tools.is_empty())),
        "the stubs never got ready"
    );
    app.apps.pending = Some((1, "catalog".into()));
    app.apps
        .receive(
            1,
            json!({"apps":[
                {"id":"firefox.desktop", "name":"Firefox", "description":"Web Browser"},
                {"id":"org.xfce.mousepad.desktop", "name":"Mousepad", "description":"Text editor"}
            ]}),
        )
        .unwrap();
    Run { app, rx, asked }
}

fn typed(app: &mut App, words: &str) {
    for c in words.chars() {
        app.typed(c);
    }
}

/// The list as words: a heading as `# name`, a row by its text, the rest of a kind as `N more`.
fn list(app: &App) -> Vec<String> {
    app.items()
        .iter()
        .filter_map(|it| match it {
            Item::Heading(h) => Some(format!("# {}", h)),
            Item::Apps(line) => Some(line.label.clone()),
            Item::Row(p, r) => Some(app.providers[*p].rows.rows[*r].text.clone()),
            Item::Hit(i) => Some(app.hits[*i].1.text.clone()),
            Item::Dest(d) => Some(spark_dialog::app::DESTS[*d].name.to_string()),
            Item::More(_, n) => Some(format!("{} more", n)),
            _ => None,
        })
        .collect()
}

#[test]
fn a_search_from_home_groups_what_it_finds_by_kind_the_best_three_each() {
    let mut r = started();
    typed(&mut r.app, "fi");
    let l = list(&r.app);
    let at = |s: &str| l.iter().position(|x| x == s).unwrap_or_else(|| panic!("{} not in {:?}", s, l));
    // line first (#a6-home-redesign, line 115): the settings, then the pages, then today's kinds, then what to do
    assert!(at("# settings") < at("FiberNet") && at("FiberNet") < at("# pages"), "{:?}", l);
    assert!(at("# pages") < at("files") && at("files") < at("# apps"), "{:?}", l);
    assert!(at("# apps") < at("Firefox") && at("Firefox") < at("# notes"), "{:?}", l);
    assert!(at("# notes") < at("# do"), "{:?}", l);
    // four notes say fi: the best three, then the rest as one row; a name's start before a word's start
    let notes: Vec<&String> = l[at("# notes") + 1..at("# do")].iter().collect();
    assert_eq!(
        notes,
        ["finance", "field trip", "fish recipes", "1 more"],
        "a tie goes to the shorter name: {:?}",
        l
    );
    assert!(!l.contains(&"vegetables".to_string()) && !l.contains(&"mousepad".to_string()));
    assert!(
        !l.contains(&"Cafe".to_string()) && !l.contains(&"~".to_string()),
        "two letters of a section's name hold none of its rows: {:?}",
        l
    );
    r.app.set_draft("");
    typed(&mut r.app, "wifi");
    assert!(
        list(&r.app).contains(&"Cafe".to_string()),
        "a section's name holds its rows: {:?}",
        list(&r.app)
    );
    assert!(
        r.app
            .items()
            .iter()
            .any(|it| matches!(it, Item::Setting(i) if spark_dialog::app::SETTINGS[*i].0 == "wifi")),
        "wifi finds the Wi-Fi setting, by its section's name"
    );
}

#[test]
fn the_rest_of_a_kind_opens_as_a_list_of_its_own_and_esc_brings_the_search_back() {
    let mut r = started();
    typed(&mut r.app, "fi");
    let picks = r.app.picks();
    let more = picks.iter().position(|it| matches!(it, Item::More(Found::Notes, 1))).expect("the notes' rest");
    r.app.in_list = true;
    r.app.sel = more;
    r.app.enter();
    assert_eq!(r.app.view, View::Found(Found::Notes, "fi".into()));
    assert_eq!(r.app.title(), "notes");
    assert_eq!(r.app.subtitle(), "fi");
    assert_eq!(list(&r.app), ["finance", "field trip", "fish recipes", "fiction to read"]);
    r.app.escape();
    assert_eq!(r.app.view, View::Home);
    assert_eq!(r.app.input, "fi", "back on the home, the words and the search as they were");
    assert!(list(&r.app).contains(&"1 more".to_string()));
}

#[test]
fn a_letter_off_still_finds_and_never_lights_the_row() {
    let mut r = started();
    typed(&mut r.app, "firfox");
    let l = list(&r.app);
    assert!(l.contains(&"Firefox".to_string()), "{:?}", l);
    assert!(!r.app.in_list, "a typo never lights a row Enter would run");
    r.app.typed('\u{8}');
}

#[test]
fn the_files_are_asked_once_typing_rests_and_an_answer_for_older_words_lands_nowhere() {
    let mut r = started();
    typed(&mut r.app, "rep");
    let uri = search_uri("files", "match", "rep");
    assert!(!r.asked.lock().unwrap().contains(&uri), "nothing is asked while the words are typed");
    r.app.tick(Instant::now() + Duration::from_millis(300));
    let app = &mut r.app;
    assert!(pump(app, &r.rx, |a| a.hits.len() == 2), "the files' names never came");
    assert!(r.asked.lock().unwrap().contains(&uri));
    // the notes are asked on the same rest; their request may still be on its way when the files' answer is in
    let notes = search_uri("notes", "find", "rep");
    let asked = r.asked.clone();
    assert!(
        pump(&mut r.app, &r.rx, |_| asked.lock().unwrap().contains(&notes)),
        "the notes are asked what they say"
    );
    let l = list(&r.app);
    let f = l.iter().position(|x| x == "# files").expect("a files group");
    assert_eq!(&l[f + 1..f + 3], ["report.pdf", "old-report.txt"], "{:?}", l);
    // a space after the words: the same words, the same names
    r.app.typed(' ');
    assert!(
        list(&r.app).contains(&"report.pdf".to_string()),
        "a space typed after the words keeps what was found"
    );
    // a word more: the names found for the older words are not shown for these
    r.app.typed('x');
    assert!(!list(&r.app).contains(&"report.pdf".to_string()));
}

#[test]
fn f3_shows_any_row_that_has_a_page_and_space_does_not() {
    let mut r = started();
    r.app.view = View::Section(0);
    r.app.came_from.push(View::Home);
    r.app.in_list = true;
    r.app.sel = 0;
    let keys = |a: &App| a.hint().into_iter().map(|(t, _)| t).collect::<String>();
    assert!(keys(&r.app).contains("View F3"), "{}", keys(&r.app));
    r.app.typed(' ');
    assert_eq!(r.app.view, View::Section(0), "Space shows no preview");
    assert_eq!(r.app.input, "", "and types nothing on a lit row");
    r.app.hint_key(spark_dialog::app::HintKey::View);
    assert_eq!(r.app.view, View::Preview, "F3 shows it");
    let app = &mut r.app;
    assert!(
        pump(app, &r.rx, |a| a.preview.as_ref().is_some_and(|p| p.shown.is_some())),
        "the app's page never came"
    );
    assert!(r.asked.lock().unwrap().iter().any(|u| u == "spark-shell://apps/page/ZmlyZWZveA"));
    let k = keys(&r.app);
    assert!(
        k.contains("Back Esc") && k.contains("App \u{2191} \u{2193}") && k.contains("Open Enter"),
        "{}",
        k
    );
    r.app.down();
    assert_eq!(
        r.app.preview.as_ref().map(|p| p.row().text.clone()),
        Some("mousepad".into()),
        "down: the next app"
    );
}

#[test]
fn a_row_that_is_only_its_steps_opens_them_on_enter() {
    let mut r = started();
    r.app.view = View::Section(2);
    r.app.came_from.push(View::Home);
    r.app.in_list = true;
    let at = r
        .app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(2, 1)))
        .expect("the saved network is a pick");
    r.app.sel = at;
    r.app.enter();
    assert_eq!(r.app.view, View::Steps(2));
    assert_eq!(r.app.step_call_words(0).as_deref(), Some("forget"));
    // Esc comes back with the row lit, so Space and the right arrow go on from it
    r.app.escape();
    assert_eq!(r.app.view, View::Section(2));
    assert!(
        r.app.in_list && r.app.picks().get(r.app.sel) == Some(&Item::Row(2, 1)),
        "the row it came from is lit again"
    );
}

#[test]
fn the_same_words_typed_again_are_asked_again() {
    // the review's N: words cleared, then typed again, ask the providers again: a file made meanwhile is found
    let mut r = started();
    typed(&mut r.app, "rep");
    r.app.tick(Instant::now() + Duration::from_millis(300));
    let uri = search_uri("files", "match", "rep");
    let asked = r.asked.clone();
    assert!(pump(&mut r.app, &r.rx, |_| asked.lock().unwrap().contains(&uri)));
    for _ in 0..3 {
        r.app.backspace();
    }
    r.app.tick(Instant::now() + Duration::from_millis(300));
    let before = r.asked.lock().unwrap().iter().filter(|u| **u == uri).count();
    typed(&mut r.app, "rep");
    r.app.tick(Instant::now() + Duration::from_millis(600));
    let asked = r.asked.clone();
    assert!(
        pump(&mut r.app, &r.rx, |_| asked.lock().unwrap().iter().filter(|u| **u == uri).count() > before),
        "asked again"
    );
}

#[test]
fn f9_opens_a_found_rows_steps_with_the_words_typed_and_esc_brings_them_back() {
    let mut r = started();
    let app = &mut r.app;
    app.set_draft("cafe");
    assert!(!app.items().is_empty());
    let n = app.picks().iter().position(|it| matches!(it, Item::Row(..))).expect("the network's row");
    app.light(n);
    app.right();
    assert_eq!(app.view, View::Home, "Right opens nothing outside files");
    app.hint_key(spark_dialog::app::HintKey::Actions);
    assert!(matches!(app.view, View::Steps(_)), "{:?}", app.view);
    assert!(app.input.is_empty(), "the steps have their own prompt");
    app.escape();
    assert_eq!((app.view.clone(), app.input.as_str()), (View::Home, "cafe"), "back to the words");
}

/// The system section as its provider says it (src/system.sh provide_system_rows), a kept check with problems first.
fn system() -> (Value, Value) {
    let r = |name: &str, state: &str| {
        json!({"id": format!("system:{name}"), "sign": "blank", "text": name, "tool": null, "more": [], "columns": [state],
            "children": format!("spark-shell://system/rows/{name}"), "group": null, "line": format!("{name} \u{b7} {name}"),
            "page": format!("spark-shell://system/page/{name}")})
    };
    let rows = json!({"title": "system", "state": "", "rows": [
        r("check", "2 problems"), r("updates", "v0.231"), r("space", "120 GB free"),
        r("running", "3.1 of 15 GB in use"), r("software", "812 packages"), r("about", "Void Linux")
    ], "short": []});
    (json!([tool("system_check", "system check")]), rows)
}

#[test]
fn a_page_typed_by_its_whole_name_is_lit_and_enter_opens_it() {
    // #339: "system" typed at Home, a kept check with problems among the system's rows; Enter opens the system page
    let (mut app, rx, tx) = app_with(&["system"]);
    let asked = Arc::new(Mutex::new(vec![]));
    app.servers.push(stub(0, "system", stub_of("system", system(), vec![], asked), tx));
    app.start();
    assert!(
        pump(&mut app, &rx, |a| a.providers.iter().all(|p| p.ready && !p.rows.rows.is_empty())),
        "the stub never got ready"
    );
    typed(&mut app, "system");
    let lit = app.picks().get(app.sel).cloned();
    let system = spark_dialog::app::DESTS.iter().position(|d| d.name == "system").unwrap();
    assert!(
        app.in_list && lit == Some(Item::Dest(system)),
        "the system page is lit, not {:?}: {:?}",
        lit,
        list(&app)
    );
    // typing rests and the provider is asked what it finds: the lit row stays the page
    pump_for(&mut app, &rx, Duration::from_millis(400), |_| false);
    let lit = app.picks().get(app.sel).cloned();
    assert!(
        lit == Some(Item::Dest(system)),
        "still the system page once typing rests, not {:?}: {:?}",
        lit,
        list(&app)
    );
    app.enter();
    assert_eq!(app.view, View::Section(0), "Enter opens the system page");
}

#[test]
fn a_page_typed_before_the_rows_land_stays_lit_when_they_do() {
    // #339: the home draws its places before a provider's rows come; "system" typed then lights the page, and the
    // system's rows landing above it (settings come first) must not move the light onto check
    let (mut app, rx, tx) = app_with(&["system"]);
    let asked = Arc::new(Mutex::new(vec![]));
    app.servers.push(stub(0, "system", stub_of("system", system(), vec![], asked), tx));
    app.start();
    typed(&mut app, "system");
    let system = spark_dialog::app::DESTS.iter().position(|d| d.name == "system").unwrap();
    assert!(app.providers[0].rows.rows.is_empty(), "the rows came before the words: the race is not met");
    assert_eq!(app.picks().get(app.sel), Some(&Item::Dest(system)), "{:?}", list(&app));
    assert!(
        pump(&mut app, &rx, |a| a.providers.iter().all(|p| p.ready && !p.rows.rows.is_empty())),
        "the stub never got ready"
    );
    let lit = app.picks().get(app.sel).cloned();
    assert!(
        lit == Some(Item::Dest(system)),
        "the system page stays lit once its rows land, not {:?}: {:?}",
        lit,
        list(&app)
    );
    app.enter();
    assert_eq!(app.view, View::Section(0), "Enter opens the system page");
}
