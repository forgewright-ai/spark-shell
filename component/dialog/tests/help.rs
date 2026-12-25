// Help as one page (#a4-help): this page first, the keys as bound, voice, the mouse and touch, the tasks and the
// checks that open a page, the README read by help itself; the return to the exact place; F1 shut inside a question.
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

fn in_help(app: &mut App, from: View) {
    app.view = from.clone();
    app.came_from = vec![View::Home];
    app.hint_key(HintKey::Help);
    assert_eq!(app.view, View::Help, "F1 from {from:?}");
}

fn headings(app: &App) -> Vec<String> {
    app.items()
        .iter()
        .filter_map(|it| if let Item::Heading(h) = it { Some(h.clone()) } else { None })
        .collect()
}

/// Lights the row of help that says `words` and opens it.
fn open(app: &mut App, words: &str) -> usize {
    let n = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::HelpGo(_, w, _) if w == words))
        .unwrap_or_else(|| panic!("no row {words}"));
    app.light(n);
    app.enter();
    n
}

#[test]
fn opened_from_a_page_with_keys_of_its_own_help_leads_with_that_page() {
    let mut app = help_app(None);
    // the notes page: files' view of the notes folder, with its floor (#a5-notes-on-files)
    app.notes_floor = Some("/data/me/notes".into());
    let files = idx(&app, "files");
    in_help(&mut app, View::Folder(files, "spark-shell://files/rows/notes".into()));
    let items = app.items();
    assert_eq!(items[1], Item::Note("the notes you keep".into()), "the notes page");
    assert!(matches!(&items[2], Item::Key(w, ..) if w == "new note"), "{:?}", items[2]);
    app.escape();
    app.notes_floor = None;
    let pages = [
        (
            View::Section(idx(&app, "display")),
            "your screens: their size, scale and place",
            "move the lit screen beside another",
        ),
        (
            View::Section(idx(&app, "bar")),
            "the bar's modules and their order",
            "move the lit module or its group",
        ),
        (View::Dest(CALENDAR_DEST), "the month and your reminders", "new reminder"),
        (View::Apps, "the apps on this computer, by category", "move the lit app's category up or down"),
        (View::Preview, "one file, as large as the window", "zoom in, zoom out, fit"),
    ];
    for (from, purpose, first_key) in pages {
        in_help(&mut app, from.clone());
        let items = app.items();
        assert_eq!(items[0], Item::Heading("this page".into()), "{from:?}");
        assert_eq!(items[1], Item::Note(purpose.into()), "{from:?}");
        assert!(matches!(&items[2], Item::Key(w, ..) if w == first_key), "{from:?}: {:?}", items[2]);
        app.escape();
    }
    // a page with no keys of its own: no such part, the tasks lead (#a4-help-rework); then the checks, voice, the
    // mouse and touch, every key by subject, and the README last
    let wifi = View::Section(idx(&app, "wifi"));
    in_help(&mut app, wifi);
    let hs = headings(&app);
    assert_eq!(
        hs[..8],
        [
            "apps and windows",
            "files",
            "connect",
            "look",
            "sound and screen",
            "time and notes",
            "words",
            "the machine"
        ]
    );
    assert_eq!(hs[8..11], ["when something is wrong", "voice", "mouse and touch"]);
    assert_eq!(hs[11], "general", "the keys after them");
    assert_eq!(hs.last().map(String::as_str), Some("documentation"));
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
        assert_eq!((app.view.clone(), app.input.as_str()), (View::Help, ""), "help's own filter, empty");
        if back_by_f1 {
            app.hint_key(HintKey::Help);
        } else {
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
    let display = View::Section(idx(&app, "display"));
    in_help(&mut app, display);
    for (words, part) in [
        ("screen", "this page"),
        ("terminal", "windows"),
        ("talk", "voice"),
        ("drag", "mouse and touch"),
        ("reminder", "time and notes"),
        ("connect", "connect"),
        ("microphone", "when something is wrong"),
        ("readme", "documentation"),
    ] {
        app.input = words.into();
        assert!(
            headings(&app).contains(&part.to_string()),
            "{words} finds a row in {part}: {:?}",
            headings(&app)
        );
    }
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
    in_help(&mut app, View::Home);
    let n = open(&mut app, "join a Wi-Fi network");
    assert_eq!(app.view, View::Section(idx(&app, "wifi")));
    app.escape();
    assert_eq!((app.view.clone(), app.sel), (View::Help, n), "back at that row");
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
    app.input.clear();
    open(&mut app, "set a reminder");
    assert_eq!(app.view, View::Dest(CALENDAR_DEST));
    app.escape();
    // a check opens a page and runs nothing
    open(&mut app, "the desktop is slow: see what runs and what it takes");
    assert!(
        matches!(&app.view, View::Folder(p, uri) if *p == idx(&app, "system") && uri.ends_with("/running")),
        "{:?}",
        app.view
    );
    assert!(app.running.is_none() && app.jobs.is_empty());
    app.escape();
    // a page this computer lacks says why, and help stays
    let clip = idx(&app, "clipboard");
    app.providers[clip].label = "gone".into();
    open(&mut app, "find something you copied");
    assert_eq!(app.view, View::Help);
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
    in_help(&mut app, View::Home);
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
    in_help(&mut app, View::Home);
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
    in_help(&mut app, View::Home);
    assert!(app.readme.is_empty(), "nothing read before Enter");
    open(&mut app, "read the README");
    assert_eq!(app.view, View::Readme);
    assert_eq!(app.readme, ["# spark-shell", "[2Jcleared?]0;x"], "an escape sequence is plain text");
    app.escape();
    assert_eq!(app.view, View::Help);
    // no README beside the spark-shell the dialog was started with: its row says so
    std::fs::remove_file(dir.join("README.md")).unwrap();
    assert!(app
        .picks()
        .iter()
        .any(|it| matches!(it, Item::HelpGo(_, w, _) if w == "the README is not here")));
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
fn voice_says_its_keys_where_it_is_set_up_and_one_line_where_not() {
    let part = |app: &App| -> Vec<Item> {
        let items = app.items();
        let at = items.iter().position(|it| *it == Item::Heading("voice".into())).unwrap();
        items[at + 1..]
            .iter()
            .take_while(|it| !matches!(it, Item::Blank | Item::Heading(_)))
            .cloned()
            .collect()
    };
    let mut app = help_app(Some("Super+Space"));
    in_help(&mut app, View::Home);
    let ready = part(&app);
    assert_eq!(ready.len(), 3);
    assert!(matches!(&ready[0], Item::Key(_, k, _) if k == "Super+Space"));
    let mut app = help_app(None);
    in_help(&mut app, View::Home);
    assert_eq!(
        part(&app),
        [Item::Note("voice is not set up here (spark-shell on desktop)".into())],
        "one line, no key"
    );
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
    assert_eq!(rows.len(), 36 + 6, "the founder's tasks and the six checks");
    for words in rows {
        calls.lock().unwrap().clear();
        in_help(&mut app, View::Home);
        let n = open(&mut app, &words);
        common::pump_for(&mut app, &rx, std::time::Duration::from_millis(150), |_| false);
        let acted: Vec<(String, String)> = calls.lock().unwrap().iter().filter(|(_, m)| m == "tools/call").cloned().collect();
        assert!(acted.is_empty(), "{words}: a page opened from help calls nothing: {acted:?}");
        if app.view == View::Help {
            // voice has no page of its own: help's own voice part comes into view
            assert_eq!(words, "type with your voice");
            assert!(app.sel != n, "{words}: lit further down, in the voice part");
        } else {
            app.escape();
            assert_eq!(app.view, View::Help, "{words}: Esc comes back to help");
            assert_eq!(app.sel, n, "{words}: at its row");
        }
        app.escape();
    }
}

#[test]
fn a_click_on_a_check_opens_its_page_and_the_pointer_says_what_one_click_does() {
    let mut app = help_app(None);
    in_help(&mut app, View::Home);
    let n = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::HelpGo(_, w, _) if w == "no sound: check the output and its level"))
        .unwrap();
    app.clicked(n, std::time::Instant::now());
    assert_eq!(app.view, View::Section(idx(&app, "output")), "one click opens a check");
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
    assert_eq!((app.view.clone(), app.sel), (View::Help, g), "Enter on a general key does nothing");
    app.light(n);
    assert!(bar(&app).contains("Open"), "a row that opens says so: {}", bar(&app));
}

#[test]
fn this_page_keeps_six_keys_and_a_row_to_all_of_them() {
    let mut app = help_app(None);
    let files = View::Section(idx(&app, "files"));
    in_help(&mut app, files);
    let items = app.items();
    let page_end = items
        .iter()
        .position(|it| matches!(it, Item::HelpAll(..)))
        .expect("the row to all of this page's keys");
    let page_keys = items[..page_end].iter().filter(|it| matches!(it, Item::Key(..))).count();
    assert_eq!(page_keys, spark_dialog::help::PAGE_KEYS, "at most six of its keys");
    // the tasks come right under it, above every other key
    let first_task = items.iter().position(|it| matches!(it, Item::HelpGo(..))).unwrap();
    let other_key = items
        .iter()
        .enumerate()
        .position(|(i, it)| i > page_end && matches!(it, Item::Key(..)))
        .unwrap();
    assert!(first_task < other_key, "the tasks above every key but the page's own");
    // the row lights the page's first key among all keys, further down
    let n = app.picks().iter().position(|it| matches!(it, Item::HelpAll(..))).unwrap();
    app.light(n);
    app.enter();
    assert_eq!(app.view, View::Help);
    assert!(app.sel > n, "lit further down");
    assert!(
        matches!(&app.picks()[app.sel], Item::Key(w, ..) if w == "select a file for copy, move or trash"),
        "{:?}",
        app.picks()[app.sel]
    );
}

#[test]
fn this_page_shrinks_before_the_tasks_are_pushed_down() {
    // a short window (a large text size): the page's keys give way, the first tasks stay in sight (#a4-help-rework)
    let mut app = help_app(None);
    let files = View::Section(idx(&app, "files"));
    in_help(&mut app, files);
    for rows in [18u16, 20, 22, 26, 40] {
        app.size = (60, rows);
        let room = app.list_room() as usize;
        assert!(room >= 7, "{rows} rows hold a heading, a line, a row to all, and two tasks under their group's");
        let items = app.items();
        let page_keys = items
            .iter()
            .take_while(|it| !matches!(it, Item::HelpAll(..)))
            .filter(|it| matches!(it, Item::Key(..)))
            .count();
        assert_eq!(page_keys, room.saturating_sub(7).min(spark_dialog::help::PAGE_KEYS), "{rows} rows");
        let second_task = items.iter().enumerate().filter(|(_, it)| matches!(it, Item::HelpGo(..))).nth(1).unwrap().0;
        assert!(second_task < room, "{rows} rows: two tasks within the first {room} rows, at {second_task}");
    }
}

/// A topic too long for its row beside its key is drawn whole on two lines, the key still at the row's end (line 164).
#[test]
fn a_long_topic_is_drawn_whole_on_two_lines_beside_its_key() {
    let mut app = help_app(None);
    app.pixels = true;
    in_help(&mut app, View::Home);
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
