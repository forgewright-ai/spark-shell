//! Arc 3's pictures for people to look at (#a6-home-redesign, line 008): settings and the merged pages drawn from every
//! recorded section at once, at the window and both full screens. PICTURES=DIR writes them; SPARK_LANG and
//! SPARK_LANG_DIR set their language. Cairo and pango, so Linux. Nothing is checked: the tests beside these are.
#![cfg(target_os = "linux")]
mod common;
use common::*;
use spark_dialog::app::{App, Config, Provider, View, SETTINGS_DEST};
use spark_dialog::scene;

/// Every recorded section as a running provider.
fn tree() -> App {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    for (label, rows) in page_fixtures() {
        let mut p = Provider::new(&label);
        p.ready = true;
        p.rows = spark_dialog::model::rows(&rows).unwrap();
        a.providers.push(p);
    }
    a.pixels = true;
    a.window_focused = true;
    a.rest_light();
    a.framed = true;
    a
}

#[test]
fn pictures() {
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(dir) = std::env::var("PICTURES") else { return };
    let sizes: Vec<(f64, f64)> = match std::env::var("PICTURE_SIZES").as_deref() {
        Ok("window") => vec![(600.0, 834.0)],
        _ => PAGE_SIZES.to_vec(),
    };
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
    let mut a = tree();
    let at = |a: &App, l: &str| a.providers.iter().position(|p| p.label == l).unwrap();
    // the bar's place row says its sentence, as the provider gives it
    let bar = at(&a, "bar");
    if let Some(r) = a.providers[bar].rows.rows.iter_mut().find(|r| r.text == "place") {
        r.line = Some("where the bar sits on the screen.".into());
    }
    let pages: Vec<(&str, View, usize)> = vec![
        ("settings", View::Dest(SETTINGS_DEST), 2),
        ("bar", View::Section(bar), 0),
        ("sound", View::Section(at(&a, "output")), 0),
        ("network", View::Section(at(&a, "wired")), 0),
        ("input", View::Section(at(&a, "keyboard")), 1),
        ("printing", View::Section(at(&a, "printers")), 0),
        ("accounts", View::Section(at(&a, "passwords")), 0),
        ("spark", View::Connections, 0),
        ("system", View::Section(at(&a, "system")), 0),
    ];
    for (name, view, sel) in pages {
        for &(w, h) in &sizes {
            a.view = view.clone();
            a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
            (a.in_list, a.sel) = (true, sel);
            a.pane_fits = scene::splits(&M, w);
            a.wide = scene::wide(&M, w);
            a.wide3 = scene::wide3(&M, w);
            let s = frame(&mut a, w, h);
            let file = format!("{dir}/{name}-{w}x{h}.png");
            assert!(paint::png(&lib, &font, w as i32, h as i32, &s.steps, &file), "{file}");
        }
    }
}
