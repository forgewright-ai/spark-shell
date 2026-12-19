//! The component sheet (#a6-home-redesign, line 022): each kind of row in each state, plain and lit, a name on two
//! lines among them, drawn in the window as a page draws it. Its words and fills are kept as text a language; a
//! change to how a kind is drawn shows here once, whichever page has it.
use super::common::{page_scene, scene_text};

const ROWS: &str = include_str!("rows.json");
const SHEET: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/sheet");

/// The sheet in the window: the page as it rests, then with each of its rows lit in turn.
pub fn text() -> String {
    let (w, h) = (600.0, 834.0);
    let rest = page_scene("sheet", ROWS, w, h);
    let mut out = format!("# at rest\n{}", scene_text(&rest));
    let picks = rest.hits.iter().filter_map(|h| match h.target {
        spark_dialog::scene::Target::Pick(n) => Some(n),
        _ => None,
    });
    let mut lit: Vec<usize> = picks.collect();
    lit.sort_unstable();
    lit.dedup();
    for n in lit {
        let s = super::common::page_scene_lit("sheet", ROWS, w, h, n);
        out.push_str(&format!("# row {n} lit\n{}", scene_text(&s)));
    }
    out
}

/// The sheet against its golden for `lang` ("en", "es", "pt_BR"); UPDATE_GOLDEN=1 writes it after a look.
pub fn as_kept(lang: &str) {
    let path = format!("{SHEET}/{lang}.txt");
    let now = text();
    if std::env::var("UPDATE_GOLDEN").is_ok() {
        std::fs::write(&path, &now).unwrap();
    } else {
        assert_eq!(
            std::fs::read_to_string(&path).ok().as_deref(),
            Some(now.as_str()),
            "{path} differs (UPDATE_GOLDEN=1 after a look)"
        );
    }
}
