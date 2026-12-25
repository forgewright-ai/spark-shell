//! Group one's pictures for the owner to set beside the approved drawings (2026-12-24): input, its layout list, time &
//! language, the bar and its minimized windows, at the window and both full screens. PICTURES=DIR writes them;
//! SPARK_LANG and SPARK_LANG_DIR set their language; PICTURE_ROWS=DIR reads the providers' rows from DIR (keyboard.json,
//! clock-settings.json, ...) in place of the recorded pages. Cairo and pango, so Linux. Nothing is checked here.
#![cfg(target_os = "linux")]
mod common;
use common::*;
use spark_dialog::app::{App, Config, Item, Provider, View, SETTINGS_DEST};
use spark_dialog::scene;

const SETTINGS_URI: &str = "spark-shell://clock/rows/settings";
const PAD_URI: &str = "spark-shell://bar/rows/pad";

/// A recorded page, or the provider's own from PICTURE_ROWS.
fn rows_of(name: &str) -> String {
    let own = std::env::var("PICTURE_ROWS")
        .ok()
        .and_then(|d| std::fs::read_to_string(format!("{d}/{name}.json")).ok());
    own.unwrap_or_else(|| {
        let file = if name.contains('-') {
            format!("tests/pages/sub/{name}.json")
        } else {
            format!("tests/pages/{name}.json")
        };
        std::fs::read_to_string(file).unwrap_or_else(|_| panic!("no rows for {name}"))
    })
}

fn tree() -> App {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    for (label, _) in page_fixtures() {
        let mut p = Provider::new(&label);
        p.ready = true;
        p.rows = spark_dialog::model::rows(&rows_of(&label)).unwrap();
        a.providers.push(p);
    }
    a.pixels = true;
    a.window_focused = true;
    a.rest_light();
    a.framed = true;
    a
}

/// The pick that shows the row of this id, on what the app shows now.
fn lit(a: &App, id: &str) -> usize {
    a.picks()
        .iter()
        .position(|it| match it {
            Item::Row(p, r) => a.providers[*p].rows.rows[*r].id == id,
            Item::Folder(i) => a.folder.as_ref().is_some_and(|f| f.2.rows.get(*i).is_some_and(|r| r.id == id)),
            _ => false,
        })
        .unwrap_or(0)
}

#[test]
fn pictures() {
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(dir) = std::env::var("PICTURES") else { return };
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
    // (name, section, the folder it opens with its rows, the row lit, Enter on it)
    let pages: [(&str, &str, Option<(&str, &str)>, &str, bool); 6] = [
        ("input", "keyboard", None, "keyboard:row:layout", false),
        ("input-list", "keyboard", None, "keyboard:row:layout", true),
        ("time-language", "clock", Some((SETTINGS_URI, "clock-settings")), "clock:row:zone", false),
        ("time-language-list", "clock", Some((SETTINGS_URI, "clock-settings")), "clock:row:zone", true),
        ("bar", "bar", None, "bar:row:pad", false),
        ("minimized-windows", "bar", Some((PAD_URI, "bar-pad")), "bar:row:pad-place", false),
    ];
    for (name, section, folder, row, enter) in pages {
        for &(w, h) in &PAGE_SIZES {
            let mut a = tree();
            let p = a.providers.iter().position(|x| x.label == section).unwrap();
            a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
            match folder {
                Some((uri, rows)) => {
                    if uri == PAD_URI {
                        a.came_from.push(View::Section(p));
                    }
                    a.view = View::Folder(p, uri.into());
                    a.folder = Some((p, uri.into(), spark_dialog::model::rows(&rows_of(rows)).unwrap()));
                }
                None => a.view = View::Section(p),
            }
            a.pane_fits = scene::splits(&M, w);
            a.wide = scene::wide(&M, w);
            a.wide3 = scene::wide3(&M, w);
            (a.in_list, a.sel) = (true, lit(&a, row));
            if enter && w < 1000.0 {
                a.enter(); // the window: Enter opens the list as its own page; full screen shows it in the lit row's pane
            }
            let s = frame(&mut a, w, h);
            let file = format!("{dir}/{name}-{w}x{h}.png");
            assert!(paint::png(&lib, &font, w as i32, h as i32, &s.steps, &file), "{file}");
        }
    }
}
