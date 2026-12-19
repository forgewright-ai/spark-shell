//! The chevron says what Enter does (purple on #283, the owner's "Yes, add the chevron" of 2026-12-14). Each kind of row
//! is lit and Enter is pressed: the row goes to a page exactly when App::opens_page said so, which is all the window and
//! the grid ask before they draw one. An object has none, whatever Enter opens: it is selected first.
mod common;
use common::{frame, nord};
use serde_json::{json, Value};
use spark_dialog::app::{App, Config, HintKey, Item, Provider, View};
use spark_dialog::grid::{Buffer, Rect};
use spark_dialog::{model, ui};

fn provider(label: &str, rows: Value) -> Provider {
    let mut p = Provider::new(label);
    p.ready = true;
    p.rows = model::rows(&json!({"title": label, "rows": rows}).to_string()).unwrap();
    p
}

fn row(text: &str, with: Value) -> Value {
    let mut r = json!({"id": format!("system:{}", text.replace(' ', "-")), "sign": "blank", "text": text, "tool": null, "more": [], "columns": ["a state"]});
    for (k, v) in with.as_object().unwrap() {
        r[k] = v.clone();
    }
    r
}

fn call(name: &str) -> Value {
    json!({"name": name, "arguments": {}})
}

fn step(values: usize) -> Value {
    let values: Vec<Value> = (0..values).map(|i| json!({"shown": format!("name {i}"), "sent": format!("n{i}")})).collect();
    json!({"values": values, "at": 0, "set": {"name": "t_set", "arguments": {}}, "key": "to", "words": ["back", "next"], "kind": "names"})
}

/// Each kind of row a section's list can hold, and whether its chevron stands.
fn kinds() -> Vec<(&'static str, Value, bool)> {
    let page = "spark-shell://system/page/x";
    vec![
        ("a list", json!({"children": "spark-shell://system/rows/updates"}), true),
        ("a page alone", json!({"page": page}), true),
        ("its steps alone", json!({"more": [call("t_one")]}), true),
        (
            "a file to pick",
            json!({"children": "spark-shell://files/rows", "pick": {"tool": "t_pick", "types": ["png"]}}),
            true,
        ),
        ("the about", json!({"tool": call("about_open")}), true),
        ("names to choose", json!({"step": step(9)}), true),
        ("a step in place", json!({"tool": call("t_run")}), false),
        ("a step with a page", json!({"tool": call("t_run"), "page": page}), false),
        (
            "a switch",
            json!({"switch": {"on": true, "turn_on": call("t_on"), "turn_off": call("t_off")}}),
            false,
        ),
        ("kept in place", json!({"tool": call("t_keep"), "quiet": true}), false),
    ]
}

fn at(rows: Vec<Value>) -> App {
    let mut a = App::new(Config::default(), &[]);
    let files = provider(
        "files",
        json!([{"id": "files:root", "sign": "opens", "text": "home", "tool": null, "children": "spark-shell://files/rows/L2hvbWU"}]),
    );
    a.providers = vec![provider("system", json!(rows)), files, provider("about", json!([row("version", json!({}))]))];
    a.about_idx = Some(2);
    a.came_from = vec![View::Home];
    a.view = View::Section(0);
    a.pixels = true;
    a
}

fn light(a: &mut App, text: &str) -> Item {
    let n = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Row(_, r) if a.providers[0].rows.rows[*r].text == text));
    let n = n.unwrap_or_else(|| panic!("{text} is no pick"));
    (a.in_list, a.list_keys, a.sel) = (true, true, n);
    a.picks()[n].clone()
}

#[test]
fn every_kind_of_row_opens_a_page_on_enter_exactly_when_its_chevron_says_so() {
    for (text, with, opens) in kinds() {
        let mut a = at(vec![row(text, with)]);
        let it = light(&mut a, text);
        assert_eq!(a.opens_page(&it), opens, "{text}: the chevron");
        a.enter();
        assert_eq!(a.view != View::Section(0), opens, "{text}: Enter went to {:?}, {:?}", a.view, a.reply);
    }
}

#[test]
fn an_object_has_no_chevron_though_it_holds_a_list() {
    // a folder of System's disk use is an object: lit first, then opened
    let folder = json!({"id": "system:folder:/var", "children": "spark-shell://system/rows/space", "object": true});
    let mut a = at(vec![
        row("var", folder),
        row("updates", json!({"children": "spark-shell://system/rows/updates"})),
    ]);
    let var = light(&mut a, "var");
    assert!(a.object_pick(a.sel) && !a.opens_page(&var));
    let updates = light(&mut a, "updates");
    assert!(!a.object_pick(a.sel) && a.opens_page(&updates));
}

#[test]
fn the_window_and_the_grid_draw_the_themes_sign_on_the_same_rows() {
    let rows: Vec<Value> = kinds()
        .into_iter()
        .filter(|(t, ..)| !matches!(*t, "names to choose" | "a switch"))
        .map(|(t, w, _)| row(t, w))
        .collect();
    let mut a = at(rows);
    let opens = a.glyphs.opens;
    let says: Vec<(String, bool)> = kinds().into_iter().map(|(t, _, o)| (t.to_string(), o)).collect();
    let s = frame(&mut a, 900.0, 900.0);
    let drawn = common::words(&s);
    let mut grid = at(vec![]);
    grid.providers = std::mem::take(&mut a.providers);
    grid.pixels = false;
    grid.size = (76, 40);
    let area = Rect::new(0, 0, 76, 40);
    let mut buf = Buffer::empty(area);
    ui::draw(&grid, &nord(), "", &mut buf);
    let lines: Vec<String> = (0..40).map(|y| (0..76).map(|x| buf[(x, y)].symbol().to_string()).collect()).collect();
    for (text, open) in says.iter().filter(|(t, _)| t != "names to choose" && t != "a switch") {
        let y = drawn.iter().find(|w| w.0 == *text).unwrap_or_else(|| panic!("{text} is not drawn")).2;
        let sign = common::chevron_beside(&s, y);
        assert_eq!(sign, *open, "window: {text}");
        let line = lines
            .iter()
            .find(|l| l.contains(text.as_str()))
            .unwrap_or_else(|| panic!("{text} not in the grid"));
        assert_eq!(line.trim_end().ends_with(opens), *open, "grid: {line:?}");
        assert!(!line.contains('\u{203a}'), "no second arrow: {line:?}");
    }
}

#[test]
fn a_row_of_steps_marks_the_list_it_opens_and_the_view_not_the_acts() {
    let more = json!([
        {"name": "t_preview", "arguments": {}},
        {"name": "t_list", "arguments": {}, "children": "spark-shell://system/rows/updates", "said": "choose one"},
        {"name": "t_run", "arguments": {}, "said": "run it"}
    ]);
    let mut a = at(vec![row("steps", json!({"more": more, "page": "spark-shell://system/page/x"}))]);
    a.pixels = false; // the terminal lists a row's steps as a list of their own; a window and full screen the panel
    light(&mut a, "steps");
    a.hint_key(HintKey::Actions);
    assert_eq!(a.view, View::Steps(0));
    let got: Vec<bool> = a.picks().iter().map(|it| a.opens_page(it)).collect();
    assert_eq!(got, [true, true, false], "view, a list, an act");
}

/// The actions beside a page (the wide window) say it as the list does: in files and in every other place alike, and
/// their keys stand in one line with or without the chevron.
#[test]
fn the_actions_beside_a_page_wear_the_chevron_and_keep_their_keys_in_line() {
    let more = json!([
        {"name": "t_run", "arguments": {}, "said": "run it", "key": "F8"},
        {"name": "t_list", "arguments": {}, "said": "choose one", "key": "F6", "children": "spark-shell://system/rows/updates"}
    ]);
    let with = json!({"children": "spark-shell://system/rows/space", "page": "spark-shell://system/page/x", "more": more});
    let mut a = at(vec![row("updates", with)]);
    light(&mut a, "updates");
    let s = frame(&mut a, 1920.0, 1080.0);
    let right: Vec<_> = common::words(&s).into_iter().filter(|w| w.1 > 1240.0).collect(); // full screen's third column (line 134)
    let line = |text: &str| right.iter().find(|w| w.0 == text).unwrap_or_else(|| panic!("no {text} in {right:?}")).2;
    // in the third column alone: the first column's places wear theirs on the same lines (line 028)
    let sign = |text: &str| common::drawn(&s, "opens").iter().any(|(x, y, _)| *x > 1240.0 && (y - line(text)).abs() < 12.0);
    assert_eq!(["open", "view", "run it", "choose one"].map(sign), [true, true, false, true]);
    // one width of letter for the two-letter keys: their left edges are one column
    let keys: Vec<f64> = ["F3", "F8", "F6"].iter().map(|k| right.iter().find(|w| w.0 == *k).unwrap().1).collect();
    assert!(keys.iter().all(|x| *x == keys[0]), "the keys stand in one line: {keys:?}");
}

/// A file found by a search has a page and a step that views it: the actions beside it name the view once.
#[test]
fn the_actions_beside_a_page_name_the_view_once() {
    let with = json!({"tool": call("files_open"), "page": "spark-shell://files/page/x", "more": [call("files_preview"), call("files_trash")]});
    let mut a = at(vec![row("report", with)]);
    light(&mut a, "report");
    let s = frame(&mut a, 1920.0, 1080.0);
    let views = common::words(&s)
        .into_iter()
        .filter(|w| w.1 > 1240.0 && w.0.to_lowercase().contains("view"))
        .count();
    assert_eq!(views, 1, "{:?}", common::words(&s));
}
