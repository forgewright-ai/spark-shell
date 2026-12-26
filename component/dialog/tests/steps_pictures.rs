//! The wi-fi and printing settings where a step stands (first-hour steps): the settings list with the row lit where the
//! page would hold one row, else the page, at the window's width. PICTURES=DIR writes them; SPARK_LANG and SPARK_LANG_DIR set their language; PICTURE_ROWS=DIR
//! reads the providers' rows from DIR (wifi.json, printers.json) in place of the recorded pages. Cairo and pango, so
//! Linux. Nothing is checked here.
#![cfg(target_os = "linux")]
mod common;
use common::*;
use spark_dialog::app::{App, Config, HintKey, Item, Provider, View, SETTINGS, SETTINGS_DEST};
use spark_dialog::scene;

/// A recorded page, or the provider's own from PICTURE_ROWS.
fn rows_of(name: &str) -> String {
    let own = std::env::var("PICTURE_ROWS")
        .ok()
        .and_then(|d| std::fs::read_to_string(format!("{d}/{name}.json")).ok());
    own.unwrap_or_else(|| std::fs::read_to_string(format!("{PAGES}/{name}.json")).unwrap())
}

/// Settings, every section's rows at hand, in a window of `w` by `h`.
fn settings(w: f64, h: f64) -> App {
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
    a.view = View::Dest(SETTINGS_DEST);
    a.came_from = vec![View::Home];
    a.pixels = true;
    a.window_focused = true;
    a.rest_light();
    a.framed = true;
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    a.size = scene::size(&a, &M, w, h);
    a
}

fn at_setting(name: &str) -> usize {
    SETTINGS.iter().position(|s| s.1 == name).unwrap()
}

#[test]
fn pictures() {
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(dir) = std::env::var("PICTURES") else { return };
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
    let lang = std::env::var("SPARK_LANG").unwrap_or_default();
    let (w, h) = (600.0, 834.0);
    std::fs::create_dir_all(&dir).unwrap();
    for (setting, name) in [("wi-fi", "wifi"), ("printing", "printing")] {
        let mut a = settings(w, h);
        let at = a
            .picks()
            .iter()
            .position(|it| matches!(it, Item::Setting(i) if SETTINGS[*i].1 == setting))
            .unwrap_or_else(|| panic!("no {setting} among {:?}", a.picks()));
        (a.in_list, a.sel, a.list_keys) = (true, at, true);
        // a page of one row stays on the list, its row lit (no page of one row); any other opens
        if a.opens_page(&Item::Setting(at_setting(setting))) {
            a.hint_key(HintKey::Enter);
        }
        a.size = scene::size(&a, &M, w, h);
        let mut steps = vec![spark_dialog::draw::Step::Fill {
            x: 0.0,
            y: 0.0,
            w,
            h,
            color: [0x3d, 0x43, 0x4f],
        }];
        steps.extend(scene::build(&a, &nord(), &M, w, h, &[]).steps);
        let file = format!("{dir}/{name}-{w}x{h}.{lang}.png");
        assert!(paint::png(&lib, &font, w as i32, h as i32, &steps, &file), "{file}");
    }
}
