//! Group one's pictures for the owner to set beside the approved drawings (2026-12-24): input, its layout list, time &
//! language, its time zone list, the bar and its minimized windows, at the window and both full screens, each reached
//! from settings as a person reaches it. PICTURES=DIR writes them; SPARK_LANG and SPARK_LANG_DIR set their language;
//! PICTURE_ROWS=DIR reads the providers' rows from DIR (keyboard.json, clock-settings.json, ...) in place of the
//! recorded pages. Cairo and pango, so Linux. Nothing is checked here.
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
    own.unwrap_or_else(|| {
        if name.contains('-') {
            sub_fixture(name)
        } else {
            std::fs::read_to_string(format!("{PAGES}/{name}.json")).unwrap()
        }
    })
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
    // the bar's row says the place its page has: the recorded bar page beside the provider's own minimized windows
    let pad = spark_dialog::model::rows(&rows_of("bar-pad")).unwrap();
    let place = pad
        .rows
        .iter()
        .find(|r| r.id == "bar:row:pad-place")
        .and_then(|r| r.step.as_ref().map(|st| st.values[st.at].shown.clone()));
    if let (Some(bar), Some(place)) = (a.providers.iter_mut().find(|p| p.label == "bar"), place) {
        for r in bar.rows.rows.iter_mut().filter(|r| r.id == "bar:row:pad") {
            r.columns = vec![place.clone()];
        }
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

/// Light the item `is` names, in the list.
fn light(a: &mut App, is: impl Fn(&App, &Item) -> bool) {
    let at = a.picks().iter().position(|it| is(a, it)).unwrap_or_else(|| panic!("not among {:?}", a.picks()));
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
}

fn light_row(a: &mut App, id: &str) {
    light(a, |a, it| match it {
        Item::Row(p, r) => a.providers[*p].rows.rows[*r].id == id,
        Item::Folder(i) => a.folder.as_ref().is_some_and(|f| f.2.rows.get(*i).is_some_and(|r| r.id == id)),
        _ => false,
    });
}

/// Enter on the lit row; a page it opens gets the provider's rows, as their read brings them.
fn enter(a: &mut App, sub: Option<&str>) {
    a.hint_key(HintKey::Enter);
    if let (Some(name), View::Folder(p, uri)) = (sub, a.view.clone()) {
        a.folder = Some((p, uri, spark_dialog::model::rows(&rows_of(name)).unwrap()));
    }
}

#[test]
fn pictures() {
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(dir) = std::env::var("PICTURES") else { return };
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
    let setting = |name: &'static str| move |_: &App, it: &Item| matches!(it, Item::Setting(i) if SETTINGS[*i].1 == name);
    let shoot = |name: &str, a: &mut App, w: f64, h: f64| {
        a.size = scene::size(a, &M, w, h);
        let s = scene::build(a, &nord(), &M, w, h, &[]);
        let mut steps = vec![spark_dialog::draw::Step::Fill {
            x: 0.0,
            y: 0.0,
            w,
            h,
            color: [0x3d, 0x43, 0x4f],
        }];
        steps.extend(s.steps);
        let file = format!("{dir}/{name}-{w}x{h}.png");
        assert!(paint::png(&lib, &font, w as i32, h as i32, &steps, &file), "{file}");
    };
    for &(w, h) in &PAGE_SIZES {
        // input, the layout row lit; then its list
        let mut a = settings(w, h);
        light(&mut a, setting("input"));
        enter(&mut a, None);
        light_row(&mut a, "keyboard:row:layout");
        shoot("input", &mut a, w, h);
        enter(&mut a, None);
        shoot("input-list", &mut a, w, h);
        // time & language, the time zone lit; then its list
        let mut a = settings(w, h);
        light(&mut a, setting("time & language"));
        enter(&mut a, Some("clock-settings"));
        light_row(&mut a, "clock:row:zone");
        shoot("time-language", &mut a, w, h);
        enter(&mut a, None);
        shoot("time-language-list", &mut a, w, h);
        // the bar, its minimized windows lit; then their page, the place lit
        let mut a = settings(w, h);
        light(&mut a, setting("bar"));
        enter(&mut a, None);
        light_row(&mut a, "bar:row:pad");
        shoot("bar", &mut a, w, h);
        enter(&mut a, Some("bar-pad"));
        light_row(&mut a, "bar:row:pad-place");
        shoot("minimized-windows", &mut a, w, h);
    }
}
