//! The clock page's two doors (the owner, 2026-12-23): the time row first under the Calendar's months, and "time &
//! language" among the settings, both opening the one page of the clock's settings.
use spark_dialog::app::{App, Config, Item, Provider, View, CALENDAR_DEST, SETTINGS, SETTINGS_DEST};

const SETTINGS_URI: &str = "spark-shell://clock/rows/settings";

fn provider(label: &str, rows: &str) -> Provider {
    let mut p = Provider::new(label);
    p.ready = true;
    p.rows = spark_dialog::model::rows(rows).unwrap();
    p
}

fn app() -> App {
    let mut a = App::new(Config::default(), &[]);
    a.providers = vec![
        provider(
            "reminders",
            r#"{"rows":[{"id":"reminders:add","text":"new reminder","tool":{"name":"reminders_add","arguments":{}}},
                        {"id":"reminders:none","text":"no reminders ahead"}]}"#,
        ),
        provider(
            "clock",
            &format!(
                r#"{{"rows":[{{"id":"clock:row:timer-new","text":"new timer","tool":{{"name":"timer_start","arguments":{{}}}}}},
                            {{"id":"clock:row:timer-stopwatch","text":"stopwatch","tool":{{"name":"stopwatch_run","arguments":{{}}}}}},
                            {{"id":"clock:settings","sign":"opens","text":"time","columns":["US/Central, synced"],"children":"{SETTINGS_URI}"}}]}}"#
            ),
        ),
    ];
    a
}

fn ids(app: &App) -> Vec<String> {
    app.items()
        .iter()
        .filter_map(|it| match it {
            Item::Row(p, r) => Some(app.providers[*p].rows.rows[*r].id.clone()),
            _ => None,
        })
        .collect()
}

#[test]
fn the_time_is_the_calendars_first_row_and_the_rest_keep_their_order() {
    let mut app = app();
    app.view = View::Dest(CALENDAR_DEST);
    assert_eq!(
        ids(&app),
        [
            "clock:settings",
            "reminders:add",
            "reminders:none",
            "clock:row:timer-new",
            "clock:row:timer-stopwatch"
        ],
        "the time above the reminders, once"
    );
    // typed words still narrow it: the time stays only where they name it
    app.set_draft("stopwatch");
    assert_eq!(ids(&app), ["clock:row:timer-stopwatch"]);
}

#[test]
fn time_and_language_stands_among_the_settings_and_opens_the_clock_page() {
    let app = app();
    let i = SETTINGS.iter().position(|(l, ..)| *l == "clock").expect("a time & language page");
    assert_eq!(SETTINGS[i].1, "time & language");
    assert!(
        !SETTINGS.iter().any(|(l, ..)| *l == "language"),
        "language & region is gone: its pick is a row here"
    );
    assert!(app.settings().contains(&i), "on the list where the clock runs");
    assert_eq!(
        app.setting_view(i),
        Some(View::Folder(1, SETTINGS_URI.into())),
        "the calendar's own page, not a copy"
    );
    let mut app = app;
    app.view = View::Dest(SETTINGS_DEST);
    assert!(app.items().contains(&Item::Setting(i)));
}
