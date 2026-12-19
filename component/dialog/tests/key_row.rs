//! The key row's four places (#a6-home-redesign, lines 096 to 099, 101 and 149): Esc, Enter, the arrows, actions, each
//! at its own quarter of the row on every page, a key the lit row does not take dimmed in its place.
mod common;
use common::*;
use spark_dialog::app::HintKey;
use spark_dialog::key_row::{Places, Slot};
use spark_dialog::scene::Target;

/// The words the key row draws on its first line: the line of Esc's chip, the lowest one.
fn key_words(s: &spark_dialog::scene::Scene) -> Vec<(String, f64, f64, [u8; 3])> {
    let all = words(s);
    let line = all.iter().filter(|w| w.0 == "Esc").map(|w| w.2).fold(f64::MIN, f64::max);
    all.into_iter().filter(|w| w.2 == line).map(|w| (w.0, w.1, w.2, w.4)).collect()
}

#[test]
fn the_four_places_stand_at_their_quarters_on_every_page() {
    for (label, rows) in page_fixtures() {
        for (w, h) in PAGE_SIZES {
            let s = page_scene(&label, &rows, w, h);
            let keys = key_words(&s);
            let esc = keys
                .iter()
                .find(|k| k.0 == "Esc")
                .unwrap_or_else(|| panic!("{label} {w}x{h}: no Esc in {keys:?}"));
            let f9 = keys
                .iter()
                .find(|k| k.0 == "F9")
                .unwrap_or_else(|| panic!("{label} {w}x{h}: no F9 in {keys:?}"));
            let inset = keys.iter().map(|k| k.1).fold(f64::MAX, f64::min);
            let room = w - 2.0 * inset;
            // each place starts at its quarter: the first word at or after a quarter's start is there
            for q in 0..4 {
                let start = inset + room * q as f64 / 4.0;
                assert!(
                    keys.iter().any(|k| (k.1 - start).abs() < 1.0 || (k.1 - start - 8.0).abs() < 1.0),
                    "{label} {w}x{h}: nothing at quarter {q} ({start}): {keys:?}"
                );
            }
            assert!(esc.1 < inset + room / 4.0 && f9.1 > inset + room * 3.0 / 4.0, "{label} {w}x{h}: {keys:?}");
        }
    }
}

#[test]
fn each_place_is_a_target_the_bands_height() {
    let (label, rows) = page_fixtures().into_iter().find(|(l, _)| l == "bar").expect("the bar's page");
    let s = page_scene(&label, &rows, 600.0, 834.0);
    let keys = key_words(&s);
    let esc = keys.iter().find(|k| k.0 == "Esc").expect("Esc");
    let hit = s.hit(esc.1 + 2.0, esc.2 - 12.0).cloned();
    assert_eq!(hit, Some(Target::Key(HintKey::Escape)), "a tap above the chip, in the band, is Esc");
    let hit = s.hit(esc.1 + 2.0, esc.2 + 26.0).cloned();
    assert_eq!(hit, Some(Target::Key(HintKey::Escape)), "and under it");
}

#[test]
fn a_key_the_row_does_not_take_keeps_its_place_dimmed() {
    let group = |w: &str, k: HintKey| vec![(format!("{w} "), false, vec![]), (w.to_string(), true, vec![k])];
    let label = |k: HintKey| format!("{k:?}");
    let p = Places::of(
        vec![group("back", HintKey::Escape), group("change", HintKey::Left)],
        label,
        |s| s != Slot::Third,
        None,
    );
    assert!(p.esc.live && !p.third.live, "{p:?}");
    assert!(
        !p.enter.live && p.enter.word.is_empty(),
        "Enter with nothing to do: its chip alone, dimmed: {p:?}"
    );
    assert!(!p.actions.live && p.actions.word == "actions", "{p:?}");
}

/// A page's fixture with the row `text` lit, as a key lights it.
fn lit(label: &str, text: &str) -> spark_dialog::app::App {
    let (_, rows) = page_fixtures().into_iter().find(|(l, _)| l == label).expect("the page");
    let mut a = page_app(label, &rows, 600.0, 834.0);
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(0, r) if a.providers[0].rows.rows[*r].text == text))
        .unwrap_or_else(|| panic!("{label}: {text} among {:?}", a.picks()));
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    a
}

/// "change" is live on every row the arrows change (line 097): a value, a switch and a group of picks, on a page with
/// a value row or none (battery's and the firewall's switches, the bar's place).
#[test]
fn change_is_live_on_every_row_the_arrows_change() {
    for (label, text) in [
        ("bar", "size"),
        ("bar", "top"),
        ("bar", "system tray"),
        ("bat", "warning"),
        ("bat", "shut down"),
        ("firewall", "firewall"),
        ("mouse", "natural scroll"),
        ("mouse", "acceleration"),
    ] {
        let a = lit(label, text);
        let p = a.key_places(1).expect("the four places");
        assert!(p.third.live, "{label} {text}: {:?}", p.third);
        assert_eq!(p.third.actions, [HintKey::Left, HintKey::Right], "{label} {text}");
    }
    let a = lit("firewall", "add a rule");
    assert!(!a.key_places(1).unwrap().third.live, "a row that asks for words takes no arrow");
}

/// Enter is named on a switch, which it turns over (line 099).
#[test]
fn enter_is_named_on_a_switch() {
    for (label, text) in [("bat", "warning"), ("firewall", "firewall"), ("bar", "motion")] {
        let a = lit(label, text);
        let on = a.providers[0].rows.rows.iter().find(|r| r.text == text).unwrap().switch.as_ref().unwrap().on;
        let want = if on { "turn off" } else { "turn on" };
        let p = a.key_places(1).expect("the four places");
        assert!(p.enter.live && p.enter.word == want, "{label} {text}: {:?}", p.enter);
    }
}

#[test]
fn enter_says_open_where_a_row_opens_and_a_sentence_goes_to_the_path_line() {
    let group = |w: &str, k: HintKey| vec![(format!("{w} "), false, vec![]), ("k".to_string(), true, vec![k])];
    let label = |k: HintKey| format!("{k:?}");
    let p = Places::of(
        vec![
            vec![("Pick a file (.png)".to_string(), false, vec![])],
            group("Explore", HintKey::Enter),
            group("New", HintKey::New),
        ],
        label,
        |_| true,
        None,
    );
    assert_eq!(p.enter.word, "open", "explore, details, view and use go (line 099)");
    assert_eq!(p.status.as_deref(), Some("Pick a file (.png)"), "the key row holds keys only (line 101)");
    assert_eq!(p.more.len(), 1, "a key no place holds waits beside them: {p:?}");
}

/// After a jump to settings, Esc's word that does not fit its quarter is "back": never a cut word, never a bare Esc
/// (#393, a 600 px window at 16 points).
#[test]
fn esc_says_back_where_back_to_a_page_does_not_fit() {
    use spark_dialog::app::{View, SETTINGS_DEST};
    use spark_dialog::scene;
    let m = at_points(16.0);
    let (w, h) = (600.0, 834.0);
    let rows = std::fs::read_to_string(format!("{PAGES}/system.json")).unwrap();
    let mut a = page_app("system", &rows, w, h);
    a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
    a.pane_fits = scene::splits(&m, w);
    a.wide = scene::wide(&m, w);
    a.wide3 = scene::wide3(&m, w);
    a.size = scene::size(&a, &m, w, h);
    assert_eq!(a.hint()[0].0.trim(), "back to settings", "a jump");
    let keys = key_words(&scene::build(&a, &nord(), &m, w, h, &[]));
    let esc = keys.iter().find(|k| k.0 == "Esc").expect("Esc's chip").1;
    let word: Vec<_> = keys.iter().filter(|k| k.1 < esc).map(|k| k.0.as_str()).collect();
    assert_eq!(word, ["back"], "Esc's word: {keys:?}");
}
