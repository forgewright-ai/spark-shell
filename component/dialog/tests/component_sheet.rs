//! The component sheet (#a6-home-redesign, line 022) in English; Spanish and Brazilian Portuguese keep theirs in
//! spanish.rs and portuguese.rs.
mod common;
mod sheet;

#[test]
fn the_sheet_draws_each_kind_as_kept() {
    sheet::as_kept("en");
}

/// One picture of the sheet for people to look at (SHEET_PICTURE=FILE; cairo and pango, so Linux).
#[cfg(target_os = "linux")]
#[test]
fn the_sheet_as_a_picture() {
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(file) = std::env::var("SHEET_PICTURE") else { return };
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
    let rows = include_str!("sheet/rows.json");
    let s = common::page_scene_lit("sheet", rows, 600.0, 834.0, 0);
    assert!(paint::png(&lib, &font, 600, 834, &s.steps, &file));
}
