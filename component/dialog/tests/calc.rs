//! A calculator on Home's line (#a5-calculator): a sum typed on Home shows its answer as the first row, before Enter;
//! Enter on it copies the answer through the plain copy; a sum written wrong says why and offers nothing; words that
//! are not a sum show no such row.

use spark_dialog::app::{App, Config, Item, View};
use spark_dialog::calc::Calc;

fn home() -> App {
    App::new(Config::default(), &[])
}

fn typed(app: &mut App, words: &str) {
    for c in words.chars() {
        app.typed(c);
    }
}

fn first_row(words: &str) -> Option<Item> {
    let mut a = home();
    typed(&mut a, words);
    assert_eq!(a.view, View::Home);
    a.items().into_iter().find(|it| !matches!(it, Item::Blank | Item::Heading(_)))
}

#[test]
fn each_example_is_homes_first_row() {
    for (sum, answer) in [
        ("12*7", "84"),
        ("1200 / 12", "100"),
        ("(3 + 4) * 2", "14"),
        ("15% of 80", "12"),
        ("2^10", "1024"),
        ("0.1 + 0.2", "0.3"),
        ("1/3", "0.333333333333"),
    ] {
        assert_eq!(first_row(sum), Some(Item::Calc(Calc::Answer(answer.into()))), "{sum}");
    }
}

#[test]
fn a_wrong_sum_says_why_and_no_answer_row_shows() {
    for sum in ["5 / 0", "9^9^9", "(3 + 4", "1,000"] {
        match first_row(sum) {
            Some(Item::Calc(Calc::Reason(_))) => {}
            other => panic!("{sum}: {other:?}"),
        }
        let mut a = home();
        typed(&mut a, sum);
        assert!(
            !a.picks().iter().any(|it| matches!(it, Item::Calc(_))),
            "{sum}: the reason is no pick, Enter does nothing on it"
        );
    }
}

#[test]
fn plain_words_show_no_answer_row() {
    for words in ["firefox", "2024", "notes for tuesday", "what is 2+2", "2024-12-11", "555-1234", "12/11/2026"] {
        let mut a = home();
        typed(&mut a, words);
        assert!(!a.items().iter().any(|it| matches!(it, Item::Calc(_))), "{words}");
    }
}

#[test]
fn enter_on_the_answer_copies_it_through_the_plain_copy() {
    let mut a = home();
    typed(&mut a, "12*7");
    let at = a.picks().iter().position(|it| matches!(it, Item::Calc(_))).expect("the answer is a pick");
    a.in_list = true;
    a.sel = at;
    a.enter();
    assert_eq!(
        a.apps.pending.as_ref().map(|(_, op)| op.as_str()),
        Some("copy"),
        "the apps adapter's copy, not the vault's"
    );
    assert_eq!(a.apps.copy_said.as_deref(), Some("copied 84"));
}

#[test]
fn typed_and_enter_copies_the_answer_with_no_arrow_key() {
    let mut a = home();
    typed(&mut a, "15% of 80");
    assert!(a.in_list, "the answer is lit as the words come");
    assert_eq!(a.picks().get(a.sel), Some(&Item::Calc(Calc::Answer("12".into()))));
    a.enter();
    assert_eq!(a.apps.copy_said.as_deref(), Some("copied 12"));
}

/// One key, one word on one screen (red on #198): with the answer lit, the key row says Copy for Enter, not Open.
#[test]
fn the_key_row_says_copy_for_enter_on_the_answer() {
    let mut a = home();
    a.pixels = true;
    typed(&mut a, "12*7");
    let words: Vec<String> = a.hint().into_iter().map(|(w, _)| w.trim().to_string()).collect();
    assert!(words.iter().any(|w| w == "Copy"), "{words:?}");
    assert!(!words.iter().any(|w| w == "Open"), "{words:?}");
    let mut b = home();
    b.pixels = true;
    typed(&mut b, "calendar");
    let words: Vec<String> = b.hint().into_iter().map(|(w, _)| w.trim().to_string()).collect();
    assert!(words.iter().any(|w| w == "Open"), "plain words still open: {words:?}");
}
