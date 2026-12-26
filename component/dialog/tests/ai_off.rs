//! The reviewer's ask on group six: with the AI off on this account, spark's page offers nothing that cannot answer.
//! Answers is then a fact that says so, as talk is without spark's voice. The account's setting is read from the
//! config the process is given, so this test stands alone in its process.
mod common;
use spark_dialog::app::{App, Config, Item, View};

#[test]
fn with_the_ai_off_answers_is_a_fact_that_says_so() {
    let dir = std::env::temp_dir().join(format!("ai-off-{}", std::process::id()));
    std::fs::create_dir_all(dir.join("spark-shell")).unwrap();
    std::fs::write(dir.join("spark-shell/config"), "AI_ACCESS=off\n").unwrap();
    std::env::set_var("XDG_CONFIG_HOME", &dir);
    let mut a = App::new(Config::default(), &[]);
    a.pixels = true;
    a.view = View::Connections;
    assert!(a.items().contains(&Item::ModelOpt), "answers stays on the page");
    assert!(!a.picks().contains(&Item::ModelOpt), "nothing to set");
    let s = common::frame(&mut a, 600.0, 800.0);
    let said: Vec<String> = common::words(&s).into_iter().map(|w| w.0).collect();
    let at = said.iter().position(|w| w == "answers").unwrap_or_else(|| panic!("{said:?}"));
    assert_eq!(said.get(at + 1).map(String::as_str), Some("no AI on this account"), "{said:?}");
    let _ = std::fs::remove_dir_all(&dir);
}
