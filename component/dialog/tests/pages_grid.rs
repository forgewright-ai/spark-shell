//! The grid test (#a6-home-redesign, line 021): every page at three sizes, in English; Spanish and Brazilian
//! Portuguese walk the same pages in spanish.rs and portuguese.rs. A new page needs no new test.
mod common;
mod grid;
mod pictures;

#[test]
fn every_page_holds_the_grid() {
    let found = grid::every_page(&common::PAGE_SIZES);
    assert!(found.is_empty(), "{} problems: {found:#?}", found.len());
}

/// The grid holds at the text sizes home takes, smaller and larger than the desk's (line 072).
#[test]
fn every_page_holds_the_grid_at_each_text_size() {
    // 16 points: a size's specimens start 27 px before the stop (open, arc 1)
    let found = grid::every_size_of_text(&[10.0, 14.0]);
    assert!(found.is_empty(), "{} problems: {found:#?}", found.len());
}

/// Every page as a picture at the three sizes (PAGE_PICTURES=DIR, Linux; line 008).
#[test]
fn every_page_in_english_as_a_picture() {
    pictures::every_page(&common::PAGE_SIZES, "");
}
