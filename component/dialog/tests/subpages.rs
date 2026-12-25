// The pages no row of home leads to are found by the line (#a6-home-redesign, line 125): a search for each lists
// it under pages, and Enter opens it where it lives.
mod common;
use common::*;
use spark_dialog::app::{Found, Item};
use spark_dialog::subpages::Sub;

#[test]
fn a_search_finds_each_page_no_row_leads_to() {
    let rows = page_fixtures().into_iter().find(|(l, _)| l == "clock").unwrap().1;
    let a = page_app("clock", &rows, 600.0, 834.0);
    for (words, sub) in [
        ("category mappings", Sub::Mappings),
        ("export palette", Sub::Export),
        ("theme parts", Sub::Parts),
        ("clipboard", Sub::Clipboard),
    ] {
        assert!(
            a.found(words).contains(&(Found::Pages, Item::Sub(sub.clone()))),
            "{words}: {:?}",
            a.found(words)
        );
    }
}
