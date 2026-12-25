//! Each key word in Spanish and Brazilian Portuguese against its room (#a6-home-redesign, line 024), read from
//! lang/*.po: a key place's word and its chip within a quarter of the window's row. A row's name has no cap: past
//! its line it wraps and the control stays put (rule B 2, the owner's word of 2026-12-23).
mod common;
use common::*;
use spark_dialog::scrub::cells;
use spark_theme::lang::Catalog;

/// The key places' words (lines 096 and 098), each with the chip that follows it.
const PLACES: [(&str, &str); 8] = [
    ("back", "Esc"),
    ("close", "Esc"),
    ("cancel", "Esc"),
    ("open", "Enter"),
    ("choose", "Enter"),
    ("change", "\u{2190} \u{2192}"),
    ("month", "\u{2190} \u{2192}"),
    ("actions", "F9"),
];

fn catalog(lang: &str) -> Catalog {
    let path = format!("{}/../../lang/{lang}.po", env!("CARGO_MANIFEST_DIR"));
    Catalog::parse(&std::fs::read_to_string(path).unwrap())
}

fn said<'a>(cat: &'a Catalog, ctx: &str, word: &'a str) -> &'a str {
    cat.get(&format!("{ctx}|{word}")).or_else(|| cat.get(word)).unwrap_or(word)
}

#[test]
fn every_key_word_and_its_chip_fit_a_quarter_of_the_row() {
    // the window at its start size: the row from the inset to the inset, four places
    let quarter = (602.0 - 2.0 * 24.0) / 4.0;
    let small = M.sw;
    for lang in ["es", "pt_BR"] {
        let cat = catalog(lang);
        for (word, chip) in PLACES {
            let w = said(&cat, "hint", word);
            let room = cells(w) as f64 * small + M.px(8.0) + cells(chip) as f64 * small + M.px(16.0);
            assert!(room <= quarter, "{lang}: \"{w}\" and {chip} take {room} of {quarter}");
        }
    }
}
