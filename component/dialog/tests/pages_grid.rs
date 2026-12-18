//! The grid test (#a6-home-redesign, line 021): every page at three sizes, in English; Spanish and Brazilian
//! Portuguese walk the same pages in spanish.rs and portuguese.rs. A new page needs no new test.
mod common;
mod grid;

#[test]
fn every_page_holds_the_grid() {
    let found = grid::every_page(&common::PAGE_SIZES);
    assert!(found.is_empty(), "{} problems: {found:#?}", found.len());
}
