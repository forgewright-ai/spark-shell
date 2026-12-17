//! The bar's click on a block while home is open: home goes to that block's section (lib/home.py writes
//! the request; the dialog takes it on its tick). A stale or unknown request moves nothing.
use spark_dialog::app::{App, Config, View, CALENDAR_DEST};
use spark_dialog::goto;
use std::time::{Duration, SystemTime};

fn app() -> App {
    App::new(Config::default(), &["notifications".into(), "bt".into(), "clock".into()])
}

#[test]
fn a_request_names_one_section_in_plain_lowercase() {
    assert_eq!(goto::parse("notifications\n").as_deref(), Some("notifications"));
    assert_eq!(goto::parse("  bt ").as_deref(), Some("bt"));
    for bad in ["", "\n", "Notifications", "../x", "bt wifi", "a;b", &"x".repeat(33)] {
        assert_eq!(goto::parse(bad), None, "{:?}", bad);
    }
}

#[test]
fn a_request_is_taken_once_and_a_stale_one_is_dropped() {
    let dir = std::env::temp_dir().join(format!("goto-test-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let file = dir.join("spark-home.goto");
    std::fs::write(&file, "notifications\n").unwrap();
    let now = SystemTime::now();
    assert_eq!(goto::take_at(&file, now).as_deref(), Some("notifications"));
    assert!(!file.exists(), "taken: the file is gone");
    assert_eq!(goto::take_at(&file, now), None, "nothing waits: nothing is taken");
    std::fs::write(&file, "bt\n").unwrap();
    assert_eq!(
        goto::take_at(&file, now + Duration::from_secs(30)),
        None,
        "a request older than ten seconds is stale"
    );
    assert!(!file.exists(), "a stale request is removed too");
    std::fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn home_goes_to_the_section_and_esc_comes_back() {
    let mut app = app();
    assert_eq!(app.view, View::Home);
    assert!(app.go_to("notifications"));
    assert_eq!(app.view, View::Section(0));
    assert!(!app.go_to("notifications"), "there already: nothing moves");
    app.escape();
    assert_eq!(app.view, View::Home, "Esc gives back where home was");
}

#[test]
fn the_clock_goes_to_the_calendar_and_an_unknown_name_moves_nothing() {
    let mut app = app();
    assert!(app.go_to("clock"));
    assert_eq!(app.view, View::Dest(CALENDAR_DEST));
    assert!(app.go_to("bt"));
    assert_eq!(app.view, View::Section(1));
    assert!(app.go_to("wifi"), "no wifi provider here: home is drawn again, to say so");
    assert_eq!(app.view, View::Section(1), "and it stays where it was");
    assert!(app.reply.is_some());
}

#[test]
fn a_draft_waits_while_home_goes_to_the_section() {
    let mut app = app();
    app.input = "half a thought".into();
    app.cursor = app.input.len();
    assert!(app.go_to("notifications"));
    app.escape();
    assert_eq!(app.view, View::Home);
    assert_eq!(app.input, "half a thought", "the words typed at home are kept");
}

#[test]
fn a_request_names_a_file_by_its_whole_path() {
    assert_eq!(goto::parse("/srv/pictures/a b.png\n").as_deref(), Some("/srv/pictures/a b.png"));
    assert!(goto::is_file("/srv/a.png") && !goto::is_file("bt"));
    let long = format!("/{}", "x".repeat(goto::PATH_MAX));
    for bad in ["/a\tb.png", "/a\nb.png\n", "/a\u{1b}[2J.png", long.as_str(), "srv/a.png"] {
        assert_eq!(goto::parse(bad), None, "{:?}", bad);
    }
}

fn files_app() -> App {
    App::new(Config::default(), &["notifications".into(), "files".into()])
}

#[test]
fn a_file_waits_for_the_files_roots_then_shows_in_the_view() {
    let mut app = files_app();
    app.input = "half a thought".into();
    app.cursor = app.input.len();
    assert!(!app.view_file("/srv/pictures/a.png"), "the files are not ready: it waits");
    assert_eq!(app.view, View::Home);
    app.providers[1].ready = true;
    assert!(!app.view_waiting(), "ready without its roots: a read would find no home");
    app.providers[1].rooted = true;
    assert!(app.view_waiting());
    assert_eq!(app.view, View::Preview);
    let pv = app.preview.as_ref().unwrap();
    assert_eq!(pv.prov, 1);
    assert_eq!(pv.place, "/srv/pictures");
    assert_eq!(pv.row().text, "a.png");
    let page = format!("spark-shell://files/preview/{}", spark_dialog::search::b64("/srv/pictures/a.png"));
    assert_eq!(pv.row().page.as_deref(), Some(page.as_str()));
    assert_eq!(pv.row().tool.as_ref().map(|c| c.name.as_str()), Some("files_open"));
    assert!(!app.view_waiting(), "taken once");
    app.escape();
    assert_eq!(app.view, View::Home, "Esc gives back where home was");
    assert_eq!(app.input, "half a thought", "the words typed at home are kept");
}

#[test]
fn a_second_file_takes_the_first_ones_place() {
    let mut app = files_app();
    app.providers[1].ready = true;
    app.providers[1].rooted = true;
    assert!(app.go_to("notifications"));
    assert!(app.view_file("/srv/a.png"));
    assert!(app.view_file("/srv/b.png"));
    assert_eq!(app.preview.as_ref().unwrap().row().text, "b.png");
    app.escape();
    assert_eq!(app.view, View::Section(0), "one Esc: back where home was before the first");
}
