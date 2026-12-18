//! The wire contract of a row's kind (#a6-home-redesign, line 014): every recorded row that says its kind says the
//! one the dialog would have guessed, so reading the said kind changes no page.
mod common;
use common::*;
use spark_dialog::row_kind::{self, RowKind};

#[test]
fn every_said_kind_is_the_kind_guessed() {
    let mut differ = vec![];
    let mut said = 0;
    for (label, json) in page_fixtures() {
        let rows = spark_dialog::model::rows(&json).unwrap_or_else(|| panic!("{label}: its rows"));
        for r in rows.rows.iter().filter(|r| r.kind.is_some()) {
            said += 1;
            if r.kind != Some(row_kind::guess(r)) {
                differ.push(format!("{label} {}: said {:?}, guessed {:?}", r.id, r.kind, row_kind::guess(r)));
            }
        }
    }
    assert!(said > 0, "no recorded row says its kind");
    assert!(differ.is_empty(), "{differ:#?}");
}

#[test]
fn a_kind_is_one_of_nine_words() {
    let nine = ["goes", "does", "switch", "choice", "amount", "text", "fact", "head", "note"];
    assert!(nine.iter().all(|w| RowKind::of_word(w).is_some()));
    assert_eq!(RowKind::of_word("kind"), None);
    let r = spark_dialog::model::rows(r#"{"title":"t","rows":[{"id":"a","text":"a","row_kind":"wide"}]}"#).unwrap();
    assert_eq!(r.rows[0].kind, None, "an unknown word is no kind");
}
