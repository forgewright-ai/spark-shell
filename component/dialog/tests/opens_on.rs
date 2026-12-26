//! What each page of the system group opens on (page-changes, storage 4 and printing 3a; the coordinator,
//! 2026-12-25): storage on its first plugged-in drive, else on the system disk; printing on the default printer pick;
//! accounts, power, notifications, system on their first row that can be lit, about on project, its first that acts. The rows are the provider's
//! (tests/opens_on, read from a scratch home's fake world).
mod common;
use common::*;
use spark_dialog::app::{App, Config, HintKey, Item, Provider, View, SETTINGS, SETTINGS_DEST};
use spark_dialog::scene;

const OWN: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/opens_on");

fn rows(name: &str) -> spark_dialog::model::Rows {
    spark_dialog::model::rows(&std::fs::read_to_string(format!("{OWN}/{name}.json")).unwrap()).unwrap()
}

/// Settings with every section at hand: the recorded ones, the system group's from the provider; `swap` puts other
/// rows of a section in place.
fn settings(swap: &[(&str, &str)]) -> App {
    let (w, h) = (600.0, 834.0);
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    for (label, recorded) in page_fixtures() {
        let mut p = Provider::new(&label);
        p.ready = true;
        let own = swap.iter().find(|(l, _)| *l == label).map(|(_, n)| n.to_string()).unwrap_or(label.clone());
        p.rows = if std::path::Path::new(&format!("{OWN}/{own}.json")).is_file() {
            rows(&own)
        } else {
            spark_dialog::model::rows(&recorded).unwrap()
        };
        a.providers.push(p);
    }
    a.view = View::Dest(SETTINGS_DEST);
    a.came_from = vec![View::Home];
    a.pixels = true;
    a.window_focused = true;
    a.framed = true;
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    a.size = scene::size(&a, &M, w, h);
    a.rest_light();
    a
}

/// The id of the row lit once the page stands, as main.rs lights it before a frame.
fn lit(a: &mut App) -> String {
    a.rest_light();
    assert!(
        a.in_list,
        "a row is lit: {:?} sel {} mode {:?} picks {}",
        a.view,
        a.sel,
        a.mode,
        a.picks().len()
    );
    match a.picks().get(a.sel) {
        Some(Item::Row(p, r)) => a.providers[*p].rows.rows[*r].id.clone(),
        Some(Item::Folder(i)) => a.folder.as_ref().unwrap().2.rows[*i].id.clone(),
        other => panic!("not a row: {other:?}"),
    }
}

/// A settings page opened from the settings list with Enter, as a person opens it.
fn open(setting: &str, swap: &[(&str, &str)]) -> App {
    let mut a = settings(swap);
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Setting(i) if SETTINGS[*i].1 == setting))
        .unwrap();
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    a.hint_key(HintKey::Enter);
    a
}

#[test]
fn each_page_of_the_system_group_opens_on_its_row() {
    // storage: the first plugged-in drive (SAFE, the first that ejects), not the system disk above it
    let mut a = open("storage", &[]);
    let id = lit(&mut a);
    let row = a
        .providers
        .iter()
        .find(|p| p.label == "storage")
        .unwrap()
        .rows
        .rows
        .iter()
        .find(|r| r.id == id)
        .unwrap()
        .clone();
    assert_eq!(row.text, "SAFE", "storage opens on its first plugged-in drive");
    // with no drive plugged in, on the system disk
    let mut none = settings(&[]);
    let q = none.providers.iter().position(|p| p.label == "storage").unwrap();
    none.providers[q].rows.rows.retain(|r| !r.more.iter().any(|m| m.name == "storage_eject"));
    let at = none
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Setting(i) if SETTINGS[*i].1 == "storage"))
        .unwrap();
    (none.in_list, none.sel, none.list_keys) = (true, at, true);
    none.hint_key(HintKey::Enter);
    assert_eq!(lit(&mut none), "storage:row:system-disk", "no drive: the system disk");
    // printing: the default printer pick, and its path is the page's name
    let mut a = open("printing", &[]);
    assert_eq!(lit(&mut a), "printers:default");
    assert_eq!(a.title(), "printing");
    // the others on their first row
    for (setting, first) in [
        ("accounts", "accounts:grace"),
        ("power", "power:lock"),
        ("notifications", "notifications:switch:do_not_disturb"),
    ] {
        let mut a = open(setting, &[]);
        assert_eq!(lit(&mut a), first, "{setting} opens on its first row");
    }
    // system as home opens it, on check; about from its row, on version
    let mut a = settings(&[]);
    assert!(a.go_to("system"));
    assert_eq!(lit(&mut a), "system:check");
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(p, r) if a.providers[*p].rows.rows[*r].id == "system:about"))
        .unwrap();
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    a.hint_key(HintKey::Enter);
    if let View::Folder(p, uri) = a.view.clone() {
        a.folder = Some((p, uri, rows("system-details")));
    }
    a.in_list = false;
    assert_eq!(
        lit(&mut a),
        "system:project",
        "about opens on project, its first row that acts (page-changes, about)"
    );
}

/// Printing opens on add a device while nothing is added: the row the provider names (opens_on), not its first.
#[test]
fn printing_with_nothing_added_opens_on_add_a_device() {
    let mut a = open("printing", &[("printers", "printers-none")]);
    assert_eq!(lit(&mut a), "printers:add");
    // a name no row holds is no light: the page's first row, as before
    let mut b = settings(&[("printers", "printers-none")]);
    let q = b.providers.iter().position(|p| p.label == "printers").unwrap();
    b.providers[q].rows.opens_on = Some("printers:gone".into());
    let at = b
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Setting(i) if SETTINGS[*i].1 == "printing"))
        .unwrap();
    (b.in_list, b.sel, b.list_keys) = (true, at, true);
    b.hint_key(HintKey::Enter);
    assert_eq!(lit(&mut b), "printers:job:Office-42", "a job left from before stands first");
}

/// A printer's page and add printer say the page they are under: "printing / Front desk", not the heading printers.
#[test]
fn a_printer_s_page_is_named_under_printing() {
    let mut a = open("printing", &[]);
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(p, r) if a.providers[*p].rows.rows[*r].id == "printers:add"))
        .unwrap();
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    a.hint_key(HintKey::Enter);
    assert!(matches!(a.view, View::Folder(..)), "{:?}", a.view);
    assert_eq!(a.title(), "printing");
}
