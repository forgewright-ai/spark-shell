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

/// A page as its provider sends it in the person's language: a window: row's name is the provider's own words, said
/// in the language before the dialog sees it (the dialog leaves such a row's words as they come), so the sheet says it
/// through the catalog first, as the provider would. English is as kept.
pub fn as_sent(rows: &str) -> String {
    let mut v: Value = serde_json::from_str(rows).expect("a page's JSON");
    for r in v.get_mut("rows").and_then(Value::as_array_mut).into_iter().flatten() {
        if r.get("id").and_then(Value::as_str).is_some_and(|id| id.starts_with("window:")) {
            if let Some(t) = r.get("text").and_then(Value::as_str).map(spark_theme::lang::tr) {
                r["text"] = Value::from(t);
            }
        }
    }
    v.to_string()
}

/// One page of the sheet in the window: the page as it rests, then with each row that can be lit lit in turn.
pub fn page_text(label: &str, rows: &str) -> String {
    let rows = &as_sent(rows);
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

/// Each setting on the sheet by the control it draws and where the control starts: the same in every language
/// (rule B 2), kept once in controls.txt. A control is what stands right of the stop on the row: a pick (a value
/// and a chevron), a look (samples), a gauge (an amount's cells, more than two), a switch (its two cells).
pub fn controls() -> String {
    use spark_dialog::draw::Step;
    use spark_dialog::scene::Target;
    let mut out = String::new();
    for (label, rows) in PAGES {
        // tall enough for every row of a page in one look
        let s = page_scene(label, &as_sent(rows), SIZE.0, 3000.0);
        for h in &s.hits {
            let Target::Pick(n) = h.target else { continue };
            let within = |y: f64| y >= h.y && y < h.y + h.h;
            let mut x0 = f64::MAX;
            let (mut look, mut cells, mut chevron) = (false, 0, false);
            // a look has a caption under each sample, in the small text; no other control has words under it
            let mut captions: Vec<i64> = vec![];
            for st in &s.steps {
                match st {
                    Step::Specimen { x, base, .. } if within(*base) => (look, x0) = (true, x0.min(*x)),
                    Step::Text { x, y, text, size, .. } if within(*y) && *x >= h.x + 200.0 => {
                        cells += text.chars().filter(|c| matches!(c, '\u{25b0}' | '\u{25b1}')).count();
                        // a gauge's mark is a size larger, centred on its cell: its cell's left edge is where it stands
                        let lead = spark_dialog::draw::Size::Lead;
                        x0 = x0.min(if *size == lead {
                            *x - (super::common::M.cw - super::common::M.adv(lead)) / 2.0
                        } else {
                            *x
                        });
                        if *size == spark_dialog::draw::Size::Small && !captions.contains(&(*x as i64)) {
                            captions.push(*x as i64);
                        }
                    }
                    Step::Sign { x, y, .. } if within(*y) && *x >= h.x + 200.0 => chevron |= *x > h.x + 400.0,
                    _ => {}
                }
            }
            // a row that only opens (a chevron, no value) is no pick
            if x0 == f64::MAX {
                continue;
            }
            // a name on two lines makes a row taller, never a look
            let kind = match (look || captions.len() >= 3, cells, chevron) {
                (true, _, _) => "look",
                (_, 1..=2, _) => "switch",
                (_, 3.., _) => "gauge",
                (_, _, true) => "pick",
                _ => continue,
            };
            out.push_str(&format!("{label} row {n}: {kind} at {x0}\n"));
        }
    }
    out
}

/// The controls against controls.txt; English writes it (UPDATE_GOLDEN=1).
pub fn controls_kept(lang: &str) {
    let path = format!("{SHEET}/controls.txt");
    let now = controls();
    // the end state (rule B 11): every control on the sheet, each at the stop
    for kind in ["pick", "look", "gauge", "switch"] {
        assert!(now.contains(&format!(": {kind} at 248\n")), "no {kind} at the stop in {lang}");
    }
    assert!(now.lines().all(|l| l.ends_with(" at 248")), "a control off the stop in {lang}:\n{now}");
    if lang == "en" && std::env::var("UPDATE_GOLDEN").is_ok() {
        std::fs::write(&path, &now).unwrap();
    } else {
        assert_eq!(
            std::fs::read_to_string(&path).unwrap_or_default(),
            now,
            "a pick draws another control in {lang}"
        );
    }
}

/// The speed's fastest value in use, as the catalog says it (pt_BR's and es's "very fast"): the provider sends the
/// English, the catalog's words come after the parser's checks, and the gauge ends where the touchpad's does.
#[allow(dead_code)]
pub fn fastest_in_use(word: &str) {
    let amount = include_str!("amount.json");
    let page = amount.replacen(r#""at": 2, "set": {"name": "mouse_speed""#, r#""at": 4, "set": {"name": "mouse_speed""#, 1);
    assert_ne!(page, amount, "the mouse's speed on the sheet");
    let s = page_scene("amount", &page, SIZE.0, 3000.0);
    let ws = super::common::words(&s);
    let value = ws.iter().find(|w| w.0 == word).unwrap_or_else(|| panic!("{word} drawn: {ws:?}"));
    // the touchpad's speed: the next row of the same name, its value in the same color
    let name = ws.iter().find(|w| w.1 == 48.0 && (w.2 - value.2).abs() < 8.0).expect("the row's name");
    let twin = ws
        .iter()
        .find(|w| w.0 == name.0 && w.1 == 48.0 && w.2 > value.2 + 8.0)
        .expect("the touchpad's speed");
    let other = ws
        .iter()
        .filter(|w| (w.2 - twin.2).abs() < 8.0 && w.1 > 248.0 && w.4 == value.4)
        .max_by(|a, b| a.1.total_cmp(&b.1))
        .expect("its value, after its gauge");
    assert_eq!(value.1, other.1, "{word}: the two speeds' values at one place");
}
