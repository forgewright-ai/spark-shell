//! Touch in home (#a5-touch-home): a finger on a plain field brings the docked keyboard, home fitted above it by
//! spark-shell's dock-home, in place of the keypad; too little room, or no keyboard, brings the keypad as before; a
//! secret on the line hides the docked keyboard first, and no word typed reaches a command.
mod common;
use common::*;
use serde_json::json;
use spark_dialog::app::{dock_min, Dock, Helper, Job, Mode, Step, Who, DOCK_TITLE_PX, MIN_HEIGHT};
use spark_dialog::model;
use spark_dialog::scene::{Target, TAP};

fn home() -> spark_dialog::app::App {
    let (mut app, _rx, _tx) = app_with(&["wifi"]);
    app.cfg.spark_shell = "/nowhere/spark-shell".into();
    app.dock_able = true;
    app.line_px = 20.0;
    app
}

fn dock_args(app: &spark_dialog::app::App) -> Vec<Vec<String>> {
    app.jobs
        .iter()
        .filter_map(|j| match j {
            Job::Run(Helper::Dock | Helper::Undock, a) => Some(a.clone()),
            _ => None,
        })
        .collect()
}

#[test]
fn the_room_home_needs_above_the_keyboard_is_its_least_frame_and_sways_title() {
    // the guard (purple's line 86): the search field, one match and the keys are the frame at its least, MIN_HEIGHT
    // lines (scene::fits); at 12 points a line is 20 pixels, and sway's title 40 more
    assert_eq!((MIN_HEIGHT, DOCK_TITLE_PX), (20, 40));
    assert_eq!(dock_min(20.0), 440);
    assert_eq!(dock_min(24.0), 520);
}

#[test]
fn a_finger_on_a_plain_field_asks_for_the_docked_keyboard_and_no_keypad() {
    let mut app = home();
    app.finger = true;
    app.focus_prompt();
    assert_eq!(app.dock, Dock::Asked);
    assert!(!app.keypad_up(), "no keypad over the field while the docked keyboard comes");
    assert_eq!(
        dock_args(&app),
        vec![vec!["/nowhere/spark-shell", "desktop", "keyboard", "screen", "dock-home", "440"]
            .into_iter()
            .map(String::from)
            .collect::<Vec<_>>()]
    );
    // asked once: a second tap asks nothing more
    app.focus_prompt();
    assert_eq!(dock_args(&app).len(), 1);
    // a click is a mouse's, which comes with a keyboard: nothing
    let mut b = home();
    b.finger = false;
    b.focus_prompt();
    assert_eq!((b.dock, dock_args(&b).len(), b.keypad_up()), (Dock::Off, 0, false));
}

#[test]
fn too_little_room_brings_the_keypad_and_asks_no_more() {
    let mut app = home();
    app.finger = true;
    app.focus_prompt();
    app.helper(Helper::Dock, Err("too little room above the on-screen keyboard: 300 pixels".into()));
    assert_eq!(app.dock, Dock::Refused);
    assert!(app.keypad_up(), "the keypad, as before");
    app.jobs.clear();
    app.keypad_away();
    app.focus_prompt();
    assert!(
        app.keypad_up() && dock_args(&app).is_empty(),
        "refused this time: the keypad, no docked keyboard asked again"
    );
}

#[test]
fn a_secret_hides_the_docked_keyboard_first_and_no_word_typed_reaches_a_command() {
    // red's canary: a marker typed in a plain field, then a Wi-Fi join's password field opened from it
    let mut app = home();
    app.finger = true;
    app.focus_prompt();
    app.helper(Helper::Dock, Ok("home is above the on-screen keyboard".into()));
    assert_eq!(app.dock, Dock::Up);
    for c in "canary-7f3e".chars() {
        app.typed(c);
    }
    let step = Step {
        contract: None,
        prov: 0,
        call: model::call(&json!({"name": "wifi_join", "arguments": {"ssid": "home"}})).unwrap(),
        who: Who::Person,
        line: "join home".into(),
        typed: false,
    };
    app.mode = Mode::Ask {
        step,
        field: "password".into(),
        masked: true,
    };
    app.keypad_settle();
    assert_eq!(app.dock, Dock::Off, "the secret's line hides the docked keyboard first");
    let undock = dock_args(&app);
    assert_eq!(undock.last().map(|a| a[4].as_str()), Some("undock-home"));
    // a tap on the secret's line: the keypad, never the docked keyboard
    app.focus_prompt();
    assert!(app.keypad_up() && app.dock == Dock::Off);
    let said: Vec<String> = app.jobs.iter().map(|j| format!("{j:?}")).collect();
    assert!(said.iter().all(|j| !j.contains("canary-7f3e")), "no word typed in any job: {said:?}");
}

#[test]
fn without_sway_the_keypad_comes_as_before() {
    let mut app = home();
    app.dock_able = false;
    app.finger = true;
    app.focus_prompt();
    assert!(app.keypad_up() && app.dock == Dock::Off && dock_args(&app).is_empty());
}

#[test]
fn below_home_the_path_line_starts_with_a_way_back_and_every_tap_there_is_9_mm() {
    use spark_dialog::app::{HintKey, View};
    let mut app = home();
    let s = frame(&mut app, 600.0, 800.0);
    assert!(!words(&s).iter().any(|w| w.0 == "\u{2190}"), "home has no way back");
    app.came_from.push(View::Home);
    app.view = View::Section(0);
    let s = frame(&mut app, 600.0, 800.0);
    let arrow = word(&s, "\u{2190}");
    assert_eq!(
        s.hit(arrow.0 + 2.0, arrow.1 + 4.0),
        Some(&Target::Key(HintKey::Escape)),
        "a tap on the arrow is Esc"
    );
    let tall = |t: &Target| s.hits.iter().filter(|h| &h.target == t).all(|h| h.h >= TAP);
    // as wide as high, a thumb's (purple's line 93), and drawn at the text's own size
    let esc = s.hits.iter().find(|h| h.target == Target::Key(HintKey::Escape) && h.y < 120.0).unwrap();
    assert!(esc.w >= TAP, "the way back's box is {} wide", esc.w);
    assert_eq!(arrow.2, spark_dialog::draw::Size::Main);
    assert!(
        tall(&Target::Key(HintKey::Escape)) && tall(&Target::Home),
        "9 mm at least: {:?}",
        s.hits
            .iter()
            .filter(|h| matches!(h.target, Target::Home | Target::Key(HintKey::Escape)))
            .collect::<Vec<_>>()
    );
    let home_word = word(&s, "home");
    assert_eq!(
        s.hit(home_word.0 + 2.0, home_word.1 - 10.0),
        Some(&Target::Home),
        "the box reaches above the word"
    );
}

#[test]
fn a_start_that_did_not_answer_twice_stops_off_the_message_line_unless_its_page_is_shown() {
    // #a5-wifi-start: Wi-Fi's late start said "wifi stopped" on the apps page
    use spark_dialog::app::View;
    use std::time::{Duration, Instant};
    for own in [false, true] {
        let (mut app, _rx, tx) = app_with(&["wifi"]);
        app.servers.push(stub(0, "wifi", Box::new(|_, _| {}), tx)); // answers nothing
        app.start();
        if own {
            app.came_from.push(View::Home);
            app.view = View::Section(0);
        }
        for p in app.servers[0].pending.values_mut() {
            p.tries = 1; // its first deadline spent: the second ends it
            p.deadline = Instant::now() - Duration::from_millis(1);
        }
        app.tick(Instant::now());
        assert!(app.providers[0].dead.is_some(), "lost after the second wait");
        let said = app.reply.as_ref().map(|r| format!("{r:?}")).unwrap_or_default();
        assert_eq!(said.contains("wifi stopped"), own, "said on its own page alone: {said}");
    }
}

#[test]
fn the_docked_keyboard_goes_when_home_loses_the_focus() {
    // red on #236: docked on home's search, then a tap on another window, a browser's password field: it went on typing there
    let mut app = home();
    app.finger = true;
    app.focus_prompt();
    app.helper(Helper::Dock, Ok("home is above the on-screen keyboard".into()));
    assert_eq!(app.dock, Dock::Up);
    app.focus_lost();
    assert_eq!(app.dock, Dock::Off);
    assert_eq!(dock_args(&app).last().map(|a| a[4].as_str()), Some("undock-home"));
    // nothing docked: nothing asked
    let mut b = home();
    b.focus_lost();
    assert!(dock_args(&b).is_empty());
}
