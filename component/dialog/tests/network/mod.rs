//! The network pages reached from settings as a person reaches them: wi-fi, ip address, network and bluetooth. Shared
//! by network_pages and the Spanish and Portuguese tests, each in its own process for its language.
#![allow(dead_code)]
use super::common::*;
use spark_dialog::app::{App, Config, HintKey, Item, Provider, View, SETTINGS, SETTINGS_DEST};
use spark_dialog::scene::{self, Scene};

pub const W: f64 = 600.0;
pub const H: f64 = 834.0;
pub const NAME: [u8; 3] = [0xd8, 0xde, 0xe9];
pub const VALUE: [u8; 3] = [0xae, 0xb5, 0xc2];

/// Settings, every recorded section at hand, `swap` putting other rows in a section's place.
pub fn settings(swap: &[(&str, serde_json::Value)]) -> App {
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
        let rows = swap.iter().find(|(l, _)| *l == label).map_or(rows, |(_, v)| v.to_string());
        p.rows = spark_dialog::model::rows(&rows).unwrap();
        a.key_rows(&mut p.rows.rows);
        a.providers.push(p);
    }
    a.view = View::Dest(SETTINGS_DEST);
    a.came_from = vec![View::Home];
    a.pixels = true;
    a.window_focused = true;
    a.rest_light();
    a.framed = true;
    a.pane_fits = scene::splits(&M, W);
    a.size = scene::size(&a, &M, W, H);
    a
}

/// The settings page named `name` opened with Enter, as the main loop then lights its row.
pub fn open(a: &mut App, name: &str) {
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Setting(i) if SETTINGS[*i].1 == name))
        .unwrap();
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    a.hint_key(HintKey::Enter);
    a.rest_light();
}

/// The row an item is, on a page or in an opened folder.
pub fn row_of<'a>(a: &'a App, it: &Item) -> Option<&'a spark_dialog::model::Row> {
    match it {
        Item::Row(p, r) => a.providers[*p].rows.rows.get(*r),
        Item::Folder(i) => a.folder.as_ref().and_then(|f| f.2.rows.get(*i)),
        _ => None,
    }
}

pub fn lit_id(a: &App) -> String {
    a.picks()
        .get(a.sel)
        .filter(|_| a.in_list)
        .and_then(|it| row_of(a, it))
        .map(|r| r.id.clone())
        .unwrap_or_default()
}

pub fn light(a: &mut App, id: &str) {
    let at = a
        .picks()
        .iter()
        .position(|it| row_of(a, it).is_some_and(|r| r.id == id))
        .unwrap_or_else(|| panic!("{id} is not among the rows"));
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
}

pub fn scene_of(a: &mut App) -> Scene {
    a.size = scene::size(a, &M, W, H);
    scene::build(a, &nord(), &M, W, H, &[])
}

/// The key row's words, left to right.
pub fn keys(s: &Scene) -> Vec<String> {
    words(s).into_iter().filter(|w| w.2 > 790.0).map(|w| w.0).collect()
}

/// The path line's words.
pub fn path(s: &Scene) -> Vec<String> {
    words(s)
        .into_iter()
        .filter(|w| (w.2 - 70.0).abs() < 2.0)
        .map(|w| w.0.trim().to_string())
        .collect()
}

/// The ip address page under network's wired row.
pub fn ip_address(a: &mut App) {
    open(a, "network");
    light(a, "wired:network-settings eth0");
    a.hint_key(HintKey::Enter);
    if let View::Folder(p, uri) = a.view.clone() {
        a.folder = Some((p, uri, spark_dialog::model::rows(&sub_fixture("wired-ip")).unwrap()));
    }
    a.rest_light();
}
