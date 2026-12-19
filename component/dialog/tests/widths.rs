//! Each name and key word in Spanish and Brazilian Portuguese against its room (#a6-home-redesign, line 024), read
//! from lang/*.po: a key place's word and its chip within a quarter of the window's row; a row's name within the cap
//! of the value stop, about 26 letters, or named here as one that takes two lines.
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

/// About 26 letters: past it a name takes two lines (line 066).
const CAP: usize = 26;

/// The names longer than the cap in a language, each taking two lines by the layout's own rule (line 055).
const TWO_LINES: [&str; 1] = ["installed at ~/.spark-shell"];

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

#[test]
fn every_rows_name_is_within_the_cap_or_takes_two_lines() {
    let mut long = vec![];
    for lang in ["es", "pt_BR"] {
        let cat = catalog(lang);
        for (label, rows) in page_fixtures() {
            let page: serde_json::Value = serde_json::from_str(&rows).unwrap();
            for row in page["rows"].as_array().into_iter().flatten() {
                let kind = row["row_kind"].as_str().unwrap_or("");
                // a sentence wraps; a heading is its own line; a topic beside its key takes two lines (line 164)
                if matches!(kind, "note" | "head") || row["muted"].as_bool() == Some(true) || row["key"].is_string() {
                    continue;
                }
                let name = said(&cat, "row", row["text"].as_str().unwrap_or(""));
                if cells(name) > CAP && !TWO_LINES.contains(&name) {
                    long.push(format!("{lang} {label}: {name} ({})", cells(name)));
                }
            }
        }
    }
    long.sort();
    long.dedup();
    assert!(long.is_empty(), "{long:#?}");
}
