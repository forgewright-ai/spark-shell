// The actions panel (#a6-home-redesign, lines 104 to 109): F9 opens the lit row's actions on the right of the
// window, over the list's values; the list keeps its words, Esc closes it, and a row of one action has none.
mod common;
use common::*;
use spark_dialog::app::{App, HintKey};
use spark_dialog::scene::{self, Scene};

const W: f64 = 600.0;
const H: f64 = 834.0;

fn printers() -> App {
    let rows = page_fixtures().into_iter().find(|(l, _)| l == "printers").unwrap().1;
    page_app("printers", &rows, W, H)
}

fn drawn(a: &App) -> Scene {
    scene::build(a, &nord(), &M, W, H, &[])
}

/// The words left of the panel's edge: what the list shows where the panel does not cover it.
/// The list's words left of the panel's edge, the key row under them left out: it names the panel's keys.
fn left_words(s: &Scene, edge: f64) -> Vec<(String, f64, f64)> {
    words(s).into_iter().filter(|w| w.1 < edge && w.2 < 740.0).map(|w| (w.0, w.1, w.2)).collect()
}

/// The force quit proof reads the panel where it read the steps' page: the test state says panel, the row's actions
/// and the lit one, and the page again once Esc closes it.
#[test]
fn the_test_state_says_the_panel_its_rows_and_its_lit_action() {
    let mut a = printers();
    let page = a.test_state();
    a.hint_key(HintKey::Actions);
    let n = a.panel().expect("F9 opens the panel").actions().len();
    let s = a.test_state();
    assert_eq!((s.view.as_str(), s.rows, s.lit), ("panel", n, Some(0)));
    a.hint_key(HintKey::Down);
    assert_eq!(a.test_state().lit, Some(1), "Down lights the next action");
    a.hint_key(HintKey::Escape);
    assert_eq!(a.test_state(), page, "Esc: the page as it was");
}

#[test]
fn f9_opens_the_rows_actions_on_the_right_and_the_list_keeps_its_words() {
    let mut a = printers();
    let before = drawn(&a);
    picture(&a, W, H, "panel-before");
    a.hint_key(HintKey::Actions);
    assert!(a.panel().is_some(), "F9 opens the panel");
    let after = drawn(&a);
    picture(&a, W, H, "panel-open");
    let edge = W - 320.0;
    // the panel's name and its actions stand inside it
    let (x, ..) = word(&after, "Office laser");
    assert!(
        words(&after).iter().filter(|w| w.0 == "Office laser").any(|w| w.1 >= edge),
        "the name leads the panel"
    );
    assert!(x < edge, "the row stays in the list");
    for act in ["print a test page", "pause", "remove"] {
        assert!(word(&after, act).0 >= edge, "{act} is in the panel");
    }
    // no row moves, and every word left of the panel is the list's own (line 104)
    assert_eq!(left_words(&before, edge), left_words(&after, edge));
    // the key row (line 106): Esc closes the panel, Enter does the lit action; no change by the arrows, which no
    // action takes (the UI/UX manager, 2026-12-25)
    let keys: Vec<String> = words(&after).into_iter().filter(|w| w.2 > 740.0).map(|w| w.0).collect();
    assert_eq!(keys, ["close", "Esc", "print", "Enter", "actions", "F9"]);
}

/// Line 134: in full screen F9's panel is the third column: the page beside it keeps every word where it stood.
#[test]
fn in_full_screen_f9s_panel_is_the_third_column() {
    let (w, h) = (1920.0, 1080.0);
    let rows = page_fixtures().into_iter().find(|(l, _)| l == "printers").unwrap().1;
    let mut a = page_app("printers", &rows, w, h);
    let before = scene::build(&a, &nord(), &M, w, h, &[]);
    a.hint_key(HintKey::Actions);
    assert!(a.panel().is_some());
    let s = scene::build(&a, &nord(), &M, w, h, &[]);
    let edge = fills(&s, ACCENT).into_iter().find(|f| f.2 == 2.0 && f.3 > 500.0).expect("the panel's edge").0;
    assert!(edge >= 1200.0, "after the parent's list and the page: {edge}");
    let page = |s: &Scene| -> Vec<(String, f64, f64)> { words(s).into_iter().filter(|x| x.1 < edge && x.2 < 1000.0).map(|x| (x.0, x.1, x.2)).collect() };
    assert_eq!(page(&before), page(&s), "the parent's list and the page keep their words");
    for act in ["print a test page", "pause", "remove"] {
        assert!(word(&s, act).0 >= edge, "{act} is in the third column");
    }
}

#[test]
fn esc_and_f9_close_the_panel_and_the_keys_move_its_light() {
    let mut a = printers();
    a.hint_key(HintKey::Actions);
    a.hint_key(HintKey::Down);
    assert_eq!(a.panel().map(|p| p.lit), Some(1), "Down lights the next action");
    a.hint_key(HintKey::Down);
    a.hint_key(HintKey::Down);
    a.hint_key(HintKey::Down);
    assert_eq!(a.panel().map(|p| p.lit), Some(3), "the last, the page's view, stays lit");
    a.hint_key(HintKey::Escape);
    assert!(a.panel().is_none(), "Esc closes it");
    a.hint_key(HintKey::Actions);
    a.hint_key(HintKey::Actions);
    assert!(a.panel().is_none(), "F9 again closes it");
}

/// Line 103: the key row holds its four places and no fifth key; a page's other key is a chip beside its words in the
/// panel, after the row's actions, and Enter there does what the key does.
#[test]
fn a_pages_other_key_is_a_chip_in_the_panel_and_never_a_fifth_key() {
    let mut a = printers();
    let before = drawn(&a);
    assert!(!words(&before).iter().any(|w| w.0 == "F3"), "no fifth key on the key row");
    a.hint_key(HintKey::Actions);
    let s = drawn(&a);
    let edge = W - 320.0;
    let (vx, vy, ..) = word(&s, "view");
    let (fx, fy, ..) = word(&s, "F3");
    assert!(
        vx >= edge && fx > vx && (fy - vy).abs() < 8.0,
        "view and its chip in the panel: {vx} {vy} {fx} {fy}"
    );
    assert_eq!(s.hit(fx + 2.0, fy + 4.0), Some(&spark_dialog::scene::Target::Key(HintKey::View)));
    for _ in 0..3 {
        a.hint_key(HintKey::Down);
    }
    a.hint_key(HintKey::Enter);
    assert!(a.panel().is_none(), "the panel goes, and F3 does what it does on the page");
}

#[test]
fn a_right_click_on_a_row_lights_it_and_opens_its_actions() {
    let mut a = printers();
    a.hint_key(HintKey::Down);
    a.right_clicked(0);
    assert!(a.panel().is_some_and(|p| p.row.text == "Office laser"));
}

#[test]
fn enter_does_the_lit_action_and_the_panel_goes() {
    let mut a = printers();
    a.hint_key(HintKey::Actions);
    a.hint_key(HintKey::Down);
    a.hint_key(HintKey::Enter);
    assert!(a.panel().is_none(), "the panel goes with the action");
    assert!(a.panel.is_none());
}

#[test]
fn a_row_of_one_action_has_no_panel() {
    let mut a = printers();
    a.hint_key(HintKey::Down); // "add a printer": it opens, and nothing else
    a.hint_key(HintKey::Actions);
    assert!(a.panel().is_none(), "Enter does its one action (line 109)");
}

/// Cyan, v0.231: F9 where "actions" is dim drew "no actions here" at the foot and the page moved up. A dim key does
/// nothing, and nothing moves.
#[test]
fn a_dim_f9_does_nothing_and_nothing_moves() {
    let mut a = printers();
    a.hint_key(HintKey::Down); // "add a printer": no actions
    let before = words(&drawn(&a));
    a.hint_key(HintKey::Actions);
    assert!(a.panel().is_none());
    assert_eq!(words(&drawn(&a)), before, "no word moves and none is added");
}

/// cyan, v0.231: a printer's page is facts the panel already says, nothing to show: no "preview Space" and no empty
/// box.
#[test]
fn a_row_with_nothing_to_show_offers_no_preview() {
    let mut a = printers();
    a.hint_key(HintKey::Actions);
    assert!(a.panel().is_some());
    assert!(!words(&drawn(&a)).iter().any(|w| w.0 == "preview" || w.0 == "Space"), "no preview offered");
    a.hint_key(HintKey::Char(' '));
    assert_eq!(a.panel_page(), None, "Space asks for nothing");
}

#[test]
fn view_shows_what_the_row_shows_and_hides_it_again() {
    let mut a = printers();
    // a row whose page is a preview, as a file's and a theme's are
    let shows = "spark-shell://printers/preview/cHJpbnRlcnM6cHJpbnRlcjpPZmZpY2U".to_string();
    a.providers[0].rows.rows[0].page = Some(shows.clone());
    a.hint_key(HintKey::Actions);
    assert_eq!(a.panel_page(), None, "nothing is shown or asked for before F3 (line 110)");
    assert!(words(&drawn(&a)).iter().any(|w| w.0 == "view"), "the panel offers it, as the action says it");
    a.hint_key(HintKey::View);
    assert_eq!(a.panel_page().map(|(uri, _)| uri), Some(shows));
    assert!(words(&drawn(&a)).iter().any(|w| w.0 == "hide"));
    a.hint_key(HintKey::View);
    assert_eq!(a.panel_page(), None, "F3 again hides it");
    a.hint_key(HintKey::View);
    a.hint_key(HintKey::Escape);
    a.hint_key(HintKey::Actions);
    assert_eq!(a.panel_page(), None, "a panel opens with nothing shown");
}

#[test]
fn a_step_that_is_the_rows_own_action_is_listed_once() {
    let done = serde_json::json!({"name": "reminders_done", "arguments": {"name": "r1"}, "said": "done"});
    let rows = serde_json::json!({"title": "reminders", "rows": [{"id": "reminders:r1", "sign": "blank", "text": "call the bank",
        "columns": [], "tool": done, "more": [done, {"name": "reminders_delete", "arguments": {"name": "r1"}, "said": "remove"}]}]});
    let mut a = page_app("reminders", &rows.to_string(), W, H);
    a.hint_key(HintKey::Actions);
    let steps: Vec<usize> = a.panel().map(|p| p.actions().iter().map(|(k, _)| *k).collect()).unwrap_or_default();
    assert_eq!(steps, [0, 2], "done once, then remove (line 114)");
    let s = drawn(&a);
    assert_eq!(words(&s).iter().filter(|w| w.0 == "done" && w.2 < 780.0).count(), 1);
    assert!(s.hits.iter().any(|h| h.target == spark_dialog::scene::Target::Act(2)), "remove is its own step");
    // the path line stays the page's: the lit row is the panel's name, never the path line's (line 114)
    let path = a.path().expect("a path line");
    assert!(path.here != "call the bank" && path.parent != "call the bank", "{:?}", (path.parent, path.here));
}

/// Line 105: the panel leads with the name, then one line of facts, then each action with its key as a chip; the lit
/// action has the bar and no underline.
#[test]
fn the_panel_leads_with_the_name_and_its_facts_then_each_action_with_its_chip() {
    let mut a = printers();
    a.hint_key(HintKey::Actions);
    let s = drawn(&a);
    let edge = W - 320.0;
    let inside: Vec<_> = words(&s).into_iter().filter(|w| w.1 >= edge && w.2 < 740.0).collect();
    let name = inside.iter().find(|w| w.0 == "Office laser").expect("the name");
    let facts = inside
        .iter()
        .find(|w| w.2 > name.2 && w.3 == spark_dialog::draw::Size::Small)
        .expect("a line of facts");
    let (_, ay, ..) = word(&s, "print a test page");
    assert!(name.2 < facts.2 && facts.2 < ay, "name, facts, then the actions: {inside:?}");
    // an action with a key wears it as a chip on its line, at the panel's end
    let (_, vy, ..) = word(&s, "view");
    let chip = inside.iter().find(|w| w.0 == "F3").unwrap_or_else(|| panic!("view's chip: {inside:?}"));
    assert!((chip.2 - vy).abs() < 8.0 && chip.1 > W - 100.0, "on its action's line: {chip:?}");
    assert!(
        fills(&s, LIT).iter().any(|f| f.0 >= edge - 2.0 && f.1 <= ay && f.1 + f.3 >= ay),
        "the lit action's bar"
    );
    assert!(
        !fills(&s, ACCENT).iter().any(|f| f.0 >= edge && f.3 == 2.0 && (f.1 - ay).abs() < 12.0),
        "and no underline"
    );
}

/// Line 107: a finger's long press on a row lights it and opens its actions, as F9 and a right click do; a tap on
/// "actions" in the key row is F9.
#[test]
fn a_long_press_and_a_tap_on_actions_open_the_panel() {
    let mut a = printers();
    a.long_press = true;
    a.clicked(0, std::time::Instant::now());
    a.long_press = false;
    assert!(a.panel().is_some_and(|p| p.row.text == "Office laser"), "a long press opens it");
    a.hint_key(HintKey::Escape);
    let s = drawn(&a);
    let (x, y, ..) = word(&s, "F9");
    assert_eq!(s.hit(x + 2.0, y + 4.0), Some(&spark_dialog::scene::Target::Key(HintKey::Actions)));
    a.hint_key(HintKey::Actions);
    assert!(a.panel().is_some(), "the tap is F9");
}

/// The bar's page as v0.231 has it: its place as one row of choices lit, then a module that moves; `more` adds rows.
fn bar(more: serde_json::Value) -> App {
    let fixture = page_fixtures().into_iter().find(|(l, _)| l == "bar").unwrap().1;
    let mut page: serde_json::Value = serde_json::from_str(&fixture).unwrap();
    let values: Vec<serde_json::Value> = ["hidden", "shown"].iter().map(|s| serde_json::json!({"shown": s, "sent": s})).collect();
    let module = serde_json::json!({"id": "bar:row:module-wifi", "sign": "blank", "text": "wi-fi", "tool": null, "group": "network",
        "step": {"values": values, "at": 1, "set": {"name": "bar_module", "arguments": {"name": "wifi"}}, "key": "to"},
        "place": {"up": {"name": "bar_move", "arguments": {"to": "left"}}, "down": {"name": "bar_move", "arguments": {"to": "right"}}}});
    let rows = page["rows"].as_array_mut().unwrap();
    rows.push(module);
    rows.extend(more.as_array().cloned().unwrap_or_default());
    let mut a = page_app("bar", &page.to_string(), W, H);
    a.sel = row_pick(&a, "place");
    a
}

fn row_pick(a: &App, text: &str) -> usize {
    a.picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(p, r) if a.providers[*p].rows.rows[*r].text == text))
        .unwrap_or_else(|| panic!("no row {text}"))
}

/// Cyan, v0.231: F9 on the bar's place opened a panel of one key, move, that moves nothing there. Move is offered
/// only on a row that moves.
#[test]
fn move_is_offered_only_on_a_row_that_moves() {
    let mut a = bar(serde_json::json!([]));
    a.hint_key(HintKey::Actions);
    assert!(a.panel().is_none(), "no panel of move on the place row");
    a.sel = row_pick(&a, "wi-fi");
    a.hint_key(HintKey::Actions);
    assert!(a.panel().is_some(), "the module's row moves: its panel offers move");
    assert!(words(&drawn(&a)).iter().any(|w| w.0 == "move" && w.1 >= W - 320.0));
}

/// Cyan, v0.231: the panel of a row of choices was titled by the choice in use ("top"); it is the row's name.
#[test]
fn the_panel_of_a_row_of_choices_is_titled_by_the_rows_name() {
    let f7 = serde_json::json!([{"id": "bar:new", "sign": "blank", "text": "new module", "key": "F7",
        "tool": {"name": "bar_new", "arguments": {}}}]);
    let mut a = bar(f7);
    a.hint_key(HintKey::Actions);
    assert!(a.panel().is_some(), "new is the page's key: the panel holds it");
    let s = drawn(&a);
    let edge = W - 320.0;
    assert!(words(&s).iter().any(|w| w.0 == "place" && w.1 >= edge), "the panel's name is the row's");
    assert!(!words(&s).iter().any(|w| w.0 == "top" && w.1 >= edge), "not the choice in use");
}
