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
            // a row whose list is a page of its own is a pick only by its provider's word: no guess reads it so
            let said_pick = r.kind == Some(RowKind::Choice) && r.step.is_none() && r.children.is_some();
            if !said_pick && r.kind != Some(row_kind::guess(r)) {
                differ.push(format!("{label} {}: said {:?}, guessed {:?}", r.id, r.kind, row_kind::guess(r)));
            }
        }
    }
    assert!(said > 0, "no recorded row says its kind");
    assert!(differ.is_empty(), "{differ:#?}");
}

/// Every provider says each row's kind (rows.sh's ROW_KINDS): the guess reads only rows the dialog makes itself.
#[test]
fn every_recorded_row_says_its_kind() {
    let mut unsaid = vec![];
    for (label, json) in page_fixtures() {
        let rows = spark_dialog::model::rows(&json).unwrap_or_else(|| panic!("{label}: its rows"));
        unsaid.extend(rows.rows.iter().filter(|r| r.kind.is_none()).map(|r| format!("{label} {}", r.id)));
    }
    assert!(unsaid.is_empty(), "rows that reach the guess: {unsaid:#?}");
}

#[test]
fn a_kind_is_one_of_nine_words() {
    let nine = ["goes", "does", "switch", "choice", "amount", "text", "fact", "head", "note"];
    assert!(nine.iter().all(|w| RowKind::of_word(w).is_some()));
    assert_eq!(RowKind::of_word("kind"), None);
    let r = spark_dialog::model::rows(r#"{"title":"t","rows":[{"id":"a","text":"a","row_kind":"wide"}]}"#).unwrap();
    assert_eq!(r.rows[0].kind, None, "an unknown word is no kind");
}
