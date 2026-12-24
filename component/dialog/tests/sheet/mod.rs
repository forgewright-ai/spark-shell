//! The component sheet (#a6-home-redesign, line 022): each form of row the code draws today, plain and lit, drawn in
//! the window as a page draws it. Four fixtures, each a page of rows copied from tests/pages: picks, amounts,
//! switches, and the other rows. Their words and fills are kept as text a language; a change to how a form is drawn
//! shows here once, whichever page has it, and a form a recorded page has that the sheet has not fails.
#![allow(dead_code)]

use super::common::{page_scene, page_scene_lit, scene_text};
use serde_json::Value;

/// The sheet's pages, by name: the label each is drawn under and its rows.
pub const PAGES: [(&str, &str); 4] = [
    ("pick", include_str!("pick.json")),
    ("amount", include_str!("amount.json")),
    ("switch", include_str!("switch.json")),
    ("rows", include_str!("rows.json")),
];

/// The window the sheet is drawn in.
pub const SIZE: (f64, f64) = (600.0, 834.0);

const SHEET: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/sheet");

/// One page of the sheet in the window: the page as it rests, then with each row that can be lit lit in turn.
pub fn page_text(label: &str, rows: &str) -> String {
    let (w, h) = SIZE;
    let rest = page_scene(label, rows, w, h);
    let mut out = format!("# {label} at rest\n{}", scene_text(&rest));
    for n in 0.. {
        let s = page_scene_lit(label, rows, w, h, n);
        if !s.hits.iter().any(|h| h.target == spark_dialog::scene::Target::Pick(n)) {
            break;
        }
        out.push_str(&format!("# {label} row {n} lit\n{}", scene_text(&s)));
    }
    out
}

/// The whole sheet: its four pages one after another.
pub fn text() -> String {
    PAGES.iter().map(|(label, rows)| page_text(label, rows)).collect()
}

/// The sheet against its golden for `lang` ("en", "es", "pt_BR"); UPDATE_GOLDEN=1 writes it after a look.
pub fn as_kept(lang: &str) {
    let path = format!("{SHEET}/{lang}.txt");
    let now = text();
    if std::env::var("UPDATE_GOLDEN").is_ok() {
        std::fs::write(&path, &now).unwrap();
    } else {
        assert!(
            std::fs::read_to_string(&path).ok().as_deref() == Some(now.as_str()),
            "{path} differs from the sheet as drawn -- look at it, then UPDATE_GOLDEN=1"
        );
    }
}

/// What makes a row's form, as its provider sends it: its kind, its step's kind, number and values, a check in a
/// group, a choice and children. Two rows of one signature should draw alike.
pub fn signature(r: &Value) -> String {
    let s = |k: &str| r.get(k).and_then(Value::as_str).unwrap_or("-").to_string();
    let has = |k: &str, word: &'static str| {
        if r.get(k).is_some_and(|v| !v.is_null() && *v != Value::Bool(false)) {
            word
        } else {
            "-"
        }
    };
    let step = r.get("step").filter(|v| !v.is_null()).map_or("-".to_string(), |st| {
        let shown: Vec<&str> = st["values"].as_array().into_iter().flatten().filter_map(|v| v["shown"].as_str()).collect();
        let digit: Vec<bool> = shown.iter().map(|v| v.starts_with(|c: char| c.is_ascii_digit())).collect();
        let class = if digit.iter().all(|d| *d) {
            "numbers".to_string()
        } else if !digit.iter().any(|d| *d) {
            let n = if shown.len() <= 4 { "2-4" } else { "5+" };
            let long = if shown.iter().any(|v| v.chars().count() > 14) { " long" } else { "" };
            format!("words {n}{long}")
        } else if !digit[0] && digit[1..].iter().all(|d| *d) {
            "word first".to_string()
        } else {
            "word among numbers".to_string()
        };
        let kind = st.get("kind").and_then(Value::as_str).unwrap_or("-");
        let number = st.get("number").and_then(Value::as_bool).unwrap_or(false);
        format!("step {kind} number {number} {class}")
    });
    let check = if s("sign") == "check" { "check" } else { "-" };
    format!(
        "{} | {step} | {check} {} | {} {}",
        s("row_kind"),
        has("group", "group"),
        has("choice", "choice"),
        has("children", "children")
    )
}

/// Each row's signature in a page's JSON, with the row's id.
pub fn signatures(json: &str) -> Vec<(String, String)> {
    let v: Value = serde_json::from_str(json).expect("a page's JSON");
    v["rows"]
        .as_array()
        .into_iter()
        .flatten()
        .map(|r| (signature(r), r["id"].as_str().unwrap_or("").to_string()))
        .collect()
}
