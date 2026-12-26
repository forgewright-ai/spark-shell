// Help (group six): a short page of its parts, each a list Enter opens; F1 opens help / keys with the page's own keys
// first; the keys as bound, voice, the tasks and the problems that open a page, the README read by help itself; the
// return to the exact place; F1 shut inside a question.
mod common;
use serde_json::json;
use spark_dialog::app::{App, Config, HintKey, Item, Mode, Provider, Step, View, Who, CALENDAR_DEST};
use spark_dialog::model;

fn provider(label: &str, rows: serde_json::Value) -> Provider {
    let mut p = Provider::new(label);
    p.rows = model::rows(&rows.to_string()).unwrap();
    p.ready = true;
    p
}

fn row(id: &str, text: &str) -> serde_json::Value {
    json!({"id": id, "sign": "blank", "text": text, "tool": null, "more": [], "columns": [], "children": null, "group": null})
}

/// A help with the pages its rows open, and the about provider's keys; voice set up where `voice` names its key.
fn help_app(voice: Option<&str>) -> App {
    let mut app = App::new(Config::default(), &[]);
    let mut about: serde_json::Value = serde_json::from_str(include_str!("golden/about-rows.json")).unwrap();
    let mut v = row("about:voice", "voice");
    v["key"] = json!(voice.unwrap_or(""));
    about["rows"].as_array_mut().unwrap().push(v);
    let sections = [
        "files",
        "notes",
        "display",
        "bar",
        "wifi",
        "theme",
        "clipboard",
        "output",
        "wired",
        "microphone",
        "window",
        "system",
    ];
    app.providers = sections
        .iter()
        .map(|l| {
            provider(
                l,
                json!({"title": l, "rows": [row(&format!("{l}:one"), "one"), row(&format!("{l}:two"), "two")]}),
            )
        })
        .collect();
    app.providers.push(provider("about", about));
    app.about_idx = Some(app.providers.len() - 1);
    app
}

fn idx(app: &App, label: &str) -> usize {
    app.providers.iter().position(|p| p.label == label).unwrap()
}

/// F1 from `from`: help / keys.
fn in_help(app: &mut App, from: View) {
    app.view = from.clone();
    app.came_from = vec![View::Home];
    app.hint_key(HintKey::Help);
    assert_eq!(app.view, View::HelpPart("keys".into()), "F1 from {from:?}");
}

/// Help's own page, opened from home.
fn help(app: &mut App) {
    app.view = View::Help;
    app.came_from = vec![View::Home];
    app.input.clear();
    app.light(0);
}

fn headings(app: &App) -> Vec<String> {
    app.items()
        .iter()
        .filter_map(|it| if let Item::Heading(h) = it { Some(h.clone()) } else { None })
        .collect()
}

/// The part of help that holds a task or a problem, by its words.
fn part_of(words: &str) -> String {
    use spark_dialog::help::Part;
    let o = spark_dialog::help::opens()
        .into_iter()
        .find(|o| o.words == words)
        .unwrap_or_else(|| panic!("no task {words}"));
    match o.part {
        Part::Tasks => o.group.to_string(),
        Part::Trouble => "problems".into(),
        Part::Docs => String::new(),
    }
}

/// Opens a part of help from help's page.
fn enter_part(app: &mut App, k: &str) {
    let n = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::HelpPart(x) if x == k))
        .unwrap_or_else(|| panic!("no part {k}"));
    app.light(n);
    app.enter();
    assert_eq!(app.view, View::HelpPart(k.into()));
}

/// Lights the row of help that says `words` and opens it: on help's page its part first, where the row is in one.
fn open(app: &mut App, words: &str) -> usize {
    let here = |app: &App| app.picks().iter().position(|it| matches!(it, Item::HelpGo(_, w, _) if w == words));
    if here(app).is_none() && app.view == View::Help {
        enter_part(app, &part_of(words));
    }
    let n = here(app).unwrap_or_else(|| panic!("no row {words}"));
    app.light(n);
    app.enter();
    n
}

#[test]
fn help_is_a_short_page_of_its_parts_each_with_its_count() {
    let mut app = help_app(Some("Super+Space"));
    help(&mut app);
    let items = app.items();
    assert_eq!(items[0], Item::Heading("common tasks".into()));
    let parts: Vec<String> = items
        .iter()
        .filter_map(|it| if let Item::HelpPart(k) = it { Some(k.clone()) } else { None })
        .collect();
    assert_eq!(
        parts,
        [
            "apps and windows",
            "files",
            "connect",
            "appearance",
            "sound and display",
            "calendar and notes",
            "typing",
            "system",
            "problems",
            "keys",
            "mouse and touch",
            "voice"
        ]
    );
    let counts: Vec<Option<usize>> = parts.iter().map(|k| app.help_part_count(k)).collect();
    assert_eq!(
        counts,
        [5, 5, 6, 4, 5, 3, 3, 5, 6, app.shortcuts(), 6, 3].map(Some),
        "each part's count, as drawn"
    );
    // with no README a fact, last: "readme | not available", no chevron, not picked (group six, built)
    assert!(
        matches!(items.last(), Some(Item::Fact(n, v)) if n == "readme" && v == "not available"),
        "the readme last"
    );
    assert!(!app.picks().iter().any(|it| matches!(it, Item::Fact(..))), "a fact is not picked");
    assert_eq!(app.picks().len(), 12, "none cut: the page fits the window");
    // help opens on its first part
    assert_eq!(app.sel, 0);
    // the paragraph on changing keys and the notes of what is not set up are gone from the page
    assert!(!items.iter().any(|it| matches!(it, Item::Text(..) | Item::Note(_))), "{items:?}");
    // voice not set up: a fact, the part's count none
    let mut app = help_app(None);
    help(&mut app);
    assert_eq!(app.help_part_count("voice"), None);
    // full screen: the lit part's rows in the pane, under its name
    let pane = app.next_level(&Item::HelpPart("apps and windows".into())).unwrap();
    assert_eq!(pane[0], Item::Heading("apps and windows".into()));
    assert_eq!(pane.iter().filter(|it| matches!(it, Item::HelpGo(..))).count(), 5);
}

#[test]
fn opened_from_a_page_with_keys_of_its_own_help_leads_with_that_page() {
    let mut app = help_app(None);
    // the notes page: files' view of the notes folder, with its floor (#a5-notes-on-files)
    app.notes_floor = Some("/data/me/notes".into());
    let files = idx(&app, "files");
    in_help(&mut app, View::Folder(files, "spark-shell://files/rows/notes".into()));
    let items = app.items();
    assert_eq!(items[0], Item::Heading("notes".into()), "the notes page");
    assert!(matches!(&items[1], Item::Key(w, ..) if w == "new note"), "{:?}", items[1]);
    assert_eq!(app.came_from.last(), Some(&View::Help), "help / keys: the crumb names help");
    app.hint_key(HintKey::Help);
    app.notes_floor = None;
    let pages = [
        (View::Section(idx(&app, "display")), "display", "move the lit screen beside another"),
        (View::Section(idx(&app, "bar")), "bar", "move the lit module or its group"),
        (View::Dest(CALENDAR_DEST), "calendar", "new reminder"),
        (View::Apps, "apps", "move the lit app's category up or down"),
        (View::Preview, "view", "zoom in, zoom out, fit"),
    ];
    for (from, group, first_key) in pages {
        in_help(&mut app, from.clone());
        let items = app.items();
        assert_eq!(items[0], Item::Heading(group.into()), "{from:?}");
        assert!(matches!(&items[1], Item::Key(w, ..) if w == first_key), "{from:?}: {:?}", items[1]);
        app.hint_key(HintKey::Help);
        assert_eq!(app.view, from, "F1 again goes back to the page");
    }
    // a page with no keys of its own: the general keys lead, and the desktop's not set up is a fact
    let wifi = View::Section(idx(&app, "wifi"));
    in_help(&mut app, wifi);
    let hs = headings(&app);
    assert_eq!(hs[0], "general");
    assert!(!hs.iter().any(|h| h == "this page"));
}

#[test]
fn esc_and_f1_go_back_to_the_same_words_row_and_scroll() {
    let mut app = help_app(None);
    let wifi = View::Section(idx(&app, "wifi"));
    for back_by_f1 in [false, true] {
        app.view = wifi.clone();
        app.came_from = vec![View::Home];
        app.input = "on".into();
        app.cursor = 2;
        app.light(1);
        app.scroll = 1;
        app.hint_key(HintKey::Help);
        assert_eq!(
            (app.view.clone(), app.input.as_str()),
            (View::HelpPart("keys".into()), ""),
            "help's own filter, empty"
        );
        if back_by_f1 {
            app.hint_key(HintKey::Help);
        } else {
            // help / keys, then help, then the page
            app.escape();
            assert_eq!(app.view, View::Help);
            app.escape();
        }
        assert_eq!(
            (app.view.clone(), app.input.as_str(), app.sel, app.scroll),
            (wifi.clone(), "on", 1, 1),
            "back by F1: {back_by_f1}"
        );
    }
}

#[test]
fn every_key_is_the_binding_in_use_and_an_unbound_one_says_so() {
    let mut app = help_app(None);
    let ask = |a: &App| a.help_rows().into_iter().find(|(_, w, _)| w == "ask spark").unwrap().2;
    let was = ask(&app);
    app.cfg.keys = spark_dialog::keys::Bindings::from_json(r#"{"ask": "F12"}"#).unwrap();
    assert_ne!(was, "F12");
    assert_eq!(ask(&app), "F12", "a dialog key rebound in a scratch config");
    // the desktop's key, as the about provider sends it bound now, and one with no key
    let about = app.about_idx.unwrap();
    let rows = &mut app.providers[about].rows.rows;
    let k = rows.iter().position(|r| r.id.starts_with("about:key:")).unwrap();
    let what = rows[k].text.clone();
    rows[k].key = Some("Super+F9".into());
    let k2 = rows.iter().rposition(|r| r.id.starts_with("about:key:")).unwrap();
    let unbound = rows[k2].text.clone();
    rows[k2].key = Some(String::new());
    let all = app.help_rows();
    assert!(all.iter().any(|(_, w, key)| *w == what && key == "Super+F9"), "a desktop key rebound");
    assert!(
        all.iter().any(|(_, w, key)| *w == unbound && key == "not bound"),
        "a desktop action with no key"
    );
}

#[test]
fn a_filter_finds_in_every_part_and_says_so_when_nothing_is_found() {
    let mut app = help_app(Some("Super+Space"));
    help(&mut app);
    for (words, part) in [
        ("screen", "display"),
        ("terminal", "windows"),
        ("talk", "voice"),
        ("drag", "mouse and touch"),
        ("reminder", "calendar and notes"),
        ("connect", "connect"),
        ("microphone", "problems"),
    ] {
        app.input = words.into();
        assert!(
            headings(&app).contains(&part.to_string()),
            "{words} finds a row in {part}: {:?}",
            headings(&app)
        );
    }
    app.input = "readme".into();
    // found as a row to open, or with no README as its fact
    assert!(app.items().iter().any(|it| matches!(it, Item::HelpGo(..) | Item::Fact(..))), "the readme found");
    app.input = "zebra quartz".into();
    let items = app.items();
    assert!(
        items
            .iter()
            .any(|it| matches!(it, Item::Note(n) if n.starts_with("help says nothing of that:") && n.ends_with("asks spark"))),
        "{items:?}"
    );
    // typing and Enter on the no-topic row queue nothing: no job, no step, no model
    app.enter();
    assert!(app.jobs.is_empty() && app.running.is_none() && app.view == View::Help);
}

#[test]
fn a_task_opens_its_page_and_esc_comes_back_to_its_row() {
    let mut app = help_app(None);
    help(&mut app);
    let n = open(&mut app, "join a wi-fi network");
    assert_eq!(app.view, View::Section(idx(&app, "wifi")));
    app.escape();
    assert_eq!((app.view.clone(), app.sel), (View::HelpPart("connect".into()), n), "back at that row");
    app.escape();
    assert_eq!((app.view.clone(), app.sel), (View::Help, 2), "and help at the part");
    // found by words: Esc brings help back with them, at the same row
    app.input = "theme".into();
    let n = open(&mut app, "change the theme");
    assert_eq!(app.view, View::Section(idx(&app, "theme")));
    app.escape();
    assert_eq!(
        (app.view.clone(), app.input.as_str(), app.sel),
        (View::Help, "theme", n),
        "the words and the row as they were"
    );
    assert!(matches!(&app.picks()[app.sel], Item::HelpGo(_, w, _) if w == "change the theme"));
    help(&mut app);
    open(&mut app, "set a reminder");
    assert_eq!(app.view, View::Dest(CALENDAR_DEST));
    // a problem opens a page and runs nothing
    help(&mut app);
    open(&mut app, "the desktop is slow: see what runs and what it takes");
    assert!(
        matches!(&app.view, View::Folder(p, uri) if *p == idx(&app, "system") && uri.ends_with("/running")),
        "{:?}",
        app.view
    );
    assert!(app.running.is_none() && app.jobs.is_empty());
    // a page this computer lacks says why, and help stays
    let clip = idx(&app, "clipboard");
    app.providers[clip].label = "gone".into();
    help(&mut app);
    open(&mut app, "find something you copied");
    assert_eq!(app.view, View::HelpPart("typing".into()));
    assert_eq!(
        app.reply.as_ref().map(|r| r.text.clone()).as_deref(),
        Some("this computer has no clipboard page")
    );
}

/// A click and a tap open a task at once, as a menu's row does: the window turns a touch into the click's own down
/// and up (window.rs, TouchHandler), so both reach App::clicked.
#[test]
fn a_click_or_a_tap_on_a_task_opens_it() {
    let mut app = help_app(None);
    help(&mut app);
    enter_part(&mut app, "appearance");
    let n = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::HelpGo(_, w, _) if w == "change the theme"))
        .unwrap();
    app.clicked(n, std::time::Instant::now());
    assert_eq!(app.view, View::Section(idx(&app, "theme")), "one click or one tap opens it");
}

/// In the pixel window a task's row is a pick: a click on its words hits it.
#[test]
fn a_tasks_row_is_a_pick_in_the_window() {
    let mut app = help_app(None);
    help(&mut app);
    app.input = "theme".into();
    let s = common::frame(&mut app, 542.0, 652.0);
    let (x, y, ..) = common::word(&s, "change the theme");
    assert_eq!(
        s.hit(x + 4.0, y + 4.0),
        Some(&spark_dialog::scene::Target::Pick(0)),
        "the task's row is a click away"
    );
}

#[test]
fn the_readme_is_read_by_help_only_on_enter_and_shown_as_text() {
    let dir = std::env::temp_dir().join(format!("help-readme-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::write(dir.join("README.md"), b"# spark-shell\n\x1b[2Jcleared?\x1b]0;x\x07\n").unwrap();
    let mut app = help_app(None);
    app.cfg.spark_shell = dir.join("spark-shell").to_string_lossy().into();
    help(&mut app);
    assert!(app.readme.is_empty(), "nothing read before Enter");
    open(&mut app, "readme");
    assert_eq!(app.view, View::Readme);
    assert_eq!(app.readme, ["# spark-shell", "[2Jcleared?]0;x"], "an escape sequence is plain text");
    app.escape();
    assert_eq!(app.view, View::Help);
    // no README beside the spark-shell the dialog was started with: its row says so
    std::fs::remove_file(dir.join("README.md")).unwrap();
    app.rest_light();
    assert!(app
        .items()
        .iter()
        .any(|it| matches!(it, Item::Fact(n, v) if n == "readme" && v == "not available")));
    assert!(
        !app.picks().iter().any(|it| matches!(it, Item::HelpGo(_, w, _) if w == "readme")),
        "nothing to open"
    );
    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn f1_inside_a_question_or_a_password_field_opens_nothing() {
    let mut app = help_app(None);
    let step = Step {
        contract: None,
        prov: 0,
        call: model::call(&json!({"name": "wifi_join", "arguments": {"ssid": "home"}})).unwrap(),
        who: Who::Person,
        line: "join home".into(),
        typed: false,
    };
    app.view = View::Section(idx(&app, "wifi"));
    app.mode = Mode::Ask {
        step,
        field: "password".into(),
        masked: true,
    };
    app.input = "hunter2".into();
    app.hint_key(HintKey::Help);
    assert_eq!(
        (app.view.clone(), app.input.as_str()),
        (View::Section(idx(&app, "wifi")), "hunter2"),
        "the field as it was"
    );
    assert!(matches!(app.mode, Mode::Ask { masked: true, .. }));
}

#[test]
fn voice_says_its_keys_where_it_is_set_up_and_a_fact_where_not() {
    let mut app = help_app(Some("Super+Space"));
    help(&mut app);
    enter_part(&mut app, "voice");
    let ready = app.items();
    assert_eq!(ready.len(), 3);
    assert!(matches!(&ready[0], Item::Key(_, k, _) if k == "Super+Space"));
    let mut app = help_app(None);
    help(&mut app);
    enter_part(&mut app, "voice");
    assert_eq!(app.items(), [Item::Fact("voice".into(), "not set up".into())], "a fact, no key");
}

// ---- #a4-help-rework: tasks first, every row leads somewhere or is plainly reference

#[test]
fn every_task_and_check_opens_its_page_by_reads_alone_and_esc_comes_back_to_its_row() {
    use std::sync::{Arc, Mutex};
    let labels = [
        "files",
        "notes",
        "display",
        "bar",
        "wifi",
        "bluetooth",
        "vpn",
        "storage",
        "printers",
        "scanners",
        "theme",
        "clipboard",
        "output",
        "microphone",
        "wired",
        "window",
        "system",
        "power",
        "accounts",
        "passwords",
        "keyboard",
        "reminders",
        "clock",
    ];
    let (mut app, rx, tx) = common::app_with(&labels);
    let calls: Arc<Mutex<Vec<(String, String)>>> = Arc::new(Mutex::new(vec![]));
    for (i, l) in labels.iter().enumerate() {
        let (log, label) = (calls.clone(), l.to_string());
        app.servers.push(common::stub(
            i,
            l,
            Box::new(move |v, send| {
                if let Some(m) = v.get("method").and_then(serde_json::Value::as_str) {
                    log.lock().unwrap().push((label.clone(), m.to_string()));
                }
                if let Some(r) = common::ordinary(&label, v, &json!([]), &json!({"title": label, "rows": [row(&format!("{label}:one"), "one")]})) {
                    send(r);
                }
            }),
            tx.clone(),
        ));
    }
    app.start();
    assert!(common::pump(&mut app, &rx, |a| a.providers.iter().all(|p| p.ready)));
    let rows: Vec<String> = spark_dialog::help::opens()
        .into_iter()
        .filter(|o| o.part != spark_dialog::help::Part::Docs)
        .map(|o| o.words.to_string())
        .collect();
    assert_eq!(rows.len(), 36 + 6, "the founder's tasks and the six problems");
    for words in rows {
        calls.lock().unwrap().clear();
        help(&mut app);
        let n = open(&mut app, &words);
        common::pump_for(&mut app, &rx, std::time::Duration::from_millis(150), |_| false);
        let acted: Vec<(String, String)> = calls.lock().unwrap().iter().filter(|(_, m)| m == "tools/call").cloned().collect();
        assert!(acted.is_empty(), "{words}: a page opened from help calls nothing: {acted:?}");
        if words == "type with your voice" {
            // voice has no page of its own: help's own voice part opens
            assert_eq!(app.view, View::HelpPart("voice".into()), "{words}");
        }
        app.escape();
        assert_eq!(app.view, View::HelpPart(part_of(&words)), "{words}: Esc comes back to its part");
        assert_eq!(app.sel, n, "{words}: at its row");
    }
}

#[test]
fn a_click_on_a_check_opens_its_page_and_the_pointer_says_what_one_click_does() {
    let mut app = help_app(None);
    help(&mut app);
    enter_part(&mut app, "problems");
    let n = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::HelpGo(_, w, _) if w == "no sound: check the output and its level"))
        .unwrap();
    app.clicked(n, std::time::Instant::now());
    assert_eq!(app.view, View::Section(idx(&app, "output")), "one click opens a problem's page");
    let click = spark_dialog::help::pointer().into_iter().find(|(g, _)| *g == "click").unwrap().1;
    assert!(click.starts_with("open the row under it"), "{click}");
}

#[test]
fn a_key_row_opens_its_subjects_page_and_a_general_one_is_reference() {
    let mut app = help_app(None);
    in_help(&mut app, View::Home);
    let key = |app: &App, words: &str| {
        app.picks()
            .iter()
            .position(|it| matches!(it, Item::Key(w, ..) if w == words))
            .unwrap_or_else(|| panic!("no key row {words}"))
    };
    // a notes key opens notes
    let n = key(&app, "new note");
    assert!(matches!(&app.picks()[n], Item::Key(_, _, Some(_))));
    app.light(n);
    app.enter();
    assert_eq!(
        app.view,
        View::Folder(idx(&app, "notes"), spark_dialog::notes::FOLDER.into()),
        "a key row opens its subject's page"
    );
    app.escape();
    // a general key is reference: no page, and Enter does nothing
    let g = key(&app, "go back or close");
    assert!(matches!(&app.picks()[g], Item::Key(_, _, None)), "drawn as reference");
    app.light(g);
    let bar = |a: &App| a.hint().into_iter().map(|(t, _)| t).collect::<String>();
    assert!(!bar(&app).contains("Open"), "no hint to open on a reference row: {}", bar(&app));
    app.enter();
    assert_eq!(
        (app.view.clone(), app.sel),
        (View::HelpPart("keys".into()), g),
        "Enter on a general key does nothing"
    );
    app.light(n);
    assert!(bar(&app).contains("Open"), "a row that opens says so: {}", bar(&app));
}

#[test]
fn the_desktop_keys_not_set_up_are_a_fact() {
    let mut app = help_app(None);
    let about = app.about_idx.unwrap();
    app.providers[about].rows.rows.retain(|r| !r.id.starts_with("about:key:"));
    in_help(&mut app, View::Home);
    assert!(
        app.items().contains(&Item::Fact("desktop keys".into(), "not set up".into())),
        "{:?}",
        app.items()
    );
}

/// A topic too long for its row beside its key is drawn whole on two lines, the key still at the row's end (line 164).
#[test]
fn a_long_topic_is_drawn_whole_on_two_lines_beside_its_key() {
    let mut app = help_app(Some("Super+Space"));
    app.pixels = true;
    help(&mut app);
    enter_part(&mut app, "voice");
    let s = spark_dialog::scene::build(&app, &common::nord(), &common::M, 600.0, 6000.0, &[]);
    let words: Vec<String> = common::words(&s).into_iter().map(|w| w.0).collect();
    let joined = words.join(" ");
    // the topics past a row's room and within two rows' that stand on screen
    let long: Vec<String> = app
        .picks()
        .iter()
        .filter_map(|it| match it {
            Item::Key(w, k, _) if (45..=80).contains(&spark_dialog::scrub::cells(w)) && !k.is_empty() => Some(w.clone()),
            _ => None,
        })
        .filter(|w| words.iter().any(|d| w.starts_with(d.as_str()) && d.len() > 8))
        .collect();
    assert!(!long.is_empty(), "a long topic on screen: {words:?}");
    for w in long {
        assert!(joined.contains(&w), "{w:?} whole, on its two lines: {words:?}");
    }
}
