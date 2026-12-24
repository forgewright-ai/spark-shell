//! The component sheet (#a6-home-redesign, line 022) in English; Spanish and Brazilian Portuguese keep theirs in
//! spanish.rs and portuguese.rs.
mod common;
mod sheet;

#[test]
fn the_sheet_draws_each_kind_as_kept() {
    sheet::as_kept("en");
}

/// Each pick on the sheet draws one control at the stop, kept in controls.txt, which Spanish and Portuguese match
/// (rule B 2).
#[test]
fn each_pick_draws_its_control_at_the_stop() {
    sheet::controls_kept("en");
}

/// Every setting's name fits one line (rule B 2).
#[test]
fn every_name_fits_a_line() {
    let past = sheet::names_past_a_line();
    assert!(past.is_empty(), "past {} letters:\n{}", sheet::NAME_MOST, past.join("\n"));
}

/// Every form a recorded page sends is on the sheet: a row of a new form fails here until the sheet shows it.
#[test]
fn every_form_on_a_recorded_page_is_on_the_sheet() {
    let on_sheet: std::collections::BTreeSet<String> = sheet::PAGES.iter().flat_map(|(_, rows)| sheet::signatures(rows)).map(|(s, _)| s).collect();
    let missing: Vec<String> = common::page_fixtures()
        .into_iter()
        .flat_map(|(label, json)| sheet::signatures(&json).into_iter().map(move |(s, id)| (s, format!("{label}: {id}"))))
        .filter(|(s, _)| !on_sheet.contains(s))
        .map(|(s, at)| format!("{s} ({at})"))
        .collect();
    assert!(
        missing.is_empty(),
        "a recorded row's form is not on the sheet -- copy the row into tests/sheet:\n{}",
        missing.join("\n")
    );
}

/// The sheet's pages as pictures for people to look at (SHEET_PICTURES=DIR, one PNG a page, named for the language
/// SPARK_LANG sets; cairo and pango, so Linux). The window's width, and tall enough that a page shows every row in
/// one look; the goldens keep the window's own height.
#[cfg(target_os = "linux")]
#[test]
fn the_sheet_as_pictures() {
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(dir) = std::env::var("SHEET_PICTURES") else { return };
    let lang = std::env::var("SPARK_LANG").ok().filter(|l| !l.is_empty()).unwrap_or("en".into());
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
    std::fs::create_dir_all(&dir).unwrap();
    for (label, rows) in sheet::PAGES {
        let (w, h) = (sheet::SIZE.0, sheet::SIZE.1.max(200.0 + 64.0 * sheet::signatures(rows).len() as f64));
        let s = common::page_scene(label, rows, w, h);
        assert!(paint::png(&lib, &font, w as i32, h as i32, &s.steps, &format!("{dir}/{label}-{lang}.png")));
    }
}
