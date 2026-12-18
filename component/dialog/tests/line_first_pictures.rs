// Pictures of the home redesign's arc 2 states, for people to read against the drawings (#a6-home-redesign, line
// 008): PICTURES=DIR writes them, in the desk look; nothing without it. Each state is reached by keys alone, so the
// same file draws a commit's before and its after.
mod common;
use common::*;
use spark_dialog::app::{App, HintKey};

const W: f64 = 600.0;
const H: f64 = 834.0;

fn page(label: &str) -> App {
    let rows = page_fixtures().into_iter().find(|(l, _)| l == label).unwrap().1;
    page_app(label, &rows, W, H)
}

/// Line 104: a row's actions, F9 on printers' first row.
#[test]
fn the_actions_of_a_row() {
    let mut a = page("printers");
    a.hint_key(HintKey::Actions);
    picture(&a, W, H, "104-actions");
    a.hint_key(HintKey::Down);
    picture(&a, W, H, "104-actions-down");
    a.hint_key(HintKey::Char(' '));
    picture(&a, W, H, "110-actions-space");
}
