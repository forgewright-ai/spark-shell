// A key's chip stands at 3 to 1 or more against what it sits on (v0.182, WCAG 2.1 non-text contrast), in every theme
// of the gallery, dark and light: the key bar's chips on the window's ground, a row's on the list's and the lit row's.
mod common;
use common::{theme_file, theme_palette as palette, Rgb, M};
use serde_json::json;
use spark_dialog::app::{App, Config, Provider, View};
use spark_dialog::draw::Step;
use spark_dialog::model;
use spark_dialog::picker::contrast;
use spark_dialog::scene::{self, Metrics, Scene};
use std::collections::HashMap;

fn themes() -> Vec<(String, HashMap<String, String>)> {
    let dir = format!("{}/../../gallery/theme", env!("CARGO_MANIFEST_DIR"));
    let mut out: Vec<(String, HashMap<String, String>)> = std::fs::read_dir(&dir)
        .unwrap()
        .filter_map(|e| e.ok())
        .filter(|e| e.path().extension().is_some_and(|x| x == "env"))
        .map(|e| (e.path().file_stem().unwrap().to_string_lossy().to_string(), theme_file(&e.path())))
        .collect();
    out.sort_by(|a, b| a.0.cmp(&b.0));
    out
}

/// The light palette the goldens and pictures draw in is the gallery's solarized-light as the dialog wears it, never a
/// copy by hand: the copy kept the tones the gallery lifted, its text at 3.7 to 1 on its ground (#395).
#[test]
fn the_tests_light_palette_is_the_shipped_solarized_light() {
    let (_, kv) = themes().into_iter().find(|(n, _)| n == "solarized-light").expect("the shipped theme");
    let (want, got) = (palette(&kv), common::palette("solarized-light"));
    assert_eq!(
        (got.fg, got.muted, got.surface, got.lit, got.accent),
        (want.fg, want.muted, want.surface, want.lit, want.accent)
    );
}

/// A chip drawn: where it starts and how wide, its ground, the color of its top edge (none where it has no edge).
type Chip = ((f64, f64, f64), Rgb, Option<Rgb>);

fn chips(s: &Scene, m: &Metrics) -> Vec<Chip> {
    let fills: Vec<(f64, f64, f64, f64, Rgb)> = s
        .steps
        .iter()
        .filter_map(|st| match st {
            Step::Fill { x, y, w, h, color } => Some((*x, *y, *w, *h, *color)),
            _ => None,
        })
        .collect();
    fills
        .iter()
        .filter(|f| f.3 == m.px(21.0))
        .map(|f| {
            let edge = fills.iter().find(|e| e.0 == f.0 && e.1 == f.1 && e.2 == f.2 && e.3 == 1.0).map(|e| e.4);
            ((f.0, f.1, f.2), f.4, edge)
        })
        .collect()
}

/// System's running page, a program lit: its key bar says back, view and actions.
fn running() -> App {
    let program = |name: &str| {
        json!({"id": format!("system:program:{name}"), "object": true, "sign": "blank", "text": name, "children": null, "group": null,
            "columns": ["1%", "84 MB"], "tool": null, "page": format!("spark-shell://system/page/{name}"),
            "more": [{"name": "system_end", "arguments": {"name": name}, "said": "end"}]})
    };
    let mut app = App::new(Config::default(), &[]);
    let mut p = Provider::new("system");
    p.rows = model::rows(&json!({"title": "system", "state": "", "rows": [], "short": []}).to_string()).unwrap();
    p.tools = model::tools(&json!({"tools": [{"name": "system_end", "annotations": {"readOnlyHint": false, "destructiveHint": true}}]}));
    p.ready = true;
    app.providers = vec![p];
    let uri = "spark-shell://system/rows/running".to_string();
    let page = json!({"title": "running", "state": "", "rows": [program("foot"), program("sway")], "short": []});
    app.came_from = vec![View::Home, View::Section(0)];
    app.view = View::Folder(0, uri.clone());
    app.folder = Some((0, uri, model::rows(&page.to_string()).unwrap()));
    app.in_list = true;
    app.sel = 0;
    app
}

#[test]
fn every_key_chip_stands_at_three_to_one_in_every_theme() {
    let all = themes();
    assert!(all.len() >= 10, "the gallery's themes: {}", all.len());
    let light = all.iter().filter(|(_, kv)| !palette(kv).dark).count();
    assert!(light > 0 && light < all.len(), "dark themes and light ones: {light} light of {}", all.len());
    for (name, kv) in all {
        let pal = palette(&kv);
        let rgb = |c| match c {
            spark_dialog::grid::Color::Rgb(r, g, b) => [r, g, b],
            _ => unreachable!(),
        };
        let (ground, lit) = (rgb(pal.surface), rgb(pal.lit));
        let panel: Rgb = std::array::from_fn(|i| ((f64::from(ground[i]) + f64::from(lit[i])) / 2.0).round() as u8);
        // the running page: the key bar's chips, back, view and actions
        let mut app = running();
        let w = 600.0;
        app.size = scene::size(&app, &M, w, 834.0);
        let s = scene::build(&app, &pal, &M, w, 834.0, &[]);
        let drawn = chips(&s, &M);
        assert!(drawn.len() >= 3, "{name}: chips drawn: {}", drawn.len());
        for (at, fill, edge) in drawn {
            let edge = edge.unwrap_or_else(|| panic!("{name}: the chip at {at:?} has no edge"));
            // a chip sits on the window's ground, the list's or a lit row: its edge stands against each
            for (what, under) in [("the ground", ground), ("the list's ground", panel), ("the lit row", lit), ("the chip", fill)] {
                let c = contrast(edge, under);
                assert!(c >= 300, "{name}: a chip's edge {edge:?} on {what} {under:?} is {c} of 300");
            }
        }
    }
}

/// Every bundled theme: the gallery's palettes and the core's, 39 of them (#a6-home-redesign, line 023).
fn bundled() -> Vec<(String, HashMap<String, String>)> {
    let core = format!("{}/../../gallery/core", env!("CARGO_MANIFEST_DIR"));
    let mut out = themes();
    for e in std::fs::read_dir(&core).unwrap().filter_map(|e| e.ok()) {
        let file = e.path().join("palette.env");
        if file.is_file() {
            out.push((e.file_name().to_string_lossy().to_string(), theme_file(&file)));
        }
    }
    out.sort_by(|a, b| a.0.cmp(&b.0));
    out
}

/// The pairs that fall short today, each named (line 023): none since arc 1 lifted the 13 it found, each color's
/// lightness alone. A new shortfall fails the test, and so does one fixed and left on this list.
const SHORT_TODAY: [&str; 0] = [];

/// Text, muted words and the accent stand on the ground and on the lit row in every bundled theme (line 023): text
/// at 4.5 to 1 on both; muted words at 4.5 on the ground, and on the lit row they turn to ink (line 150); the accent
/// at 3 on both, and a drawn icon on the lit row takes lit_accent's; the dim tone at 3 on the ground (lines 097, 151).
#[test]
fn every_tone_stands_on_the_ground_and_the_lit_row_in_every_bundled_theme() {
    use spark_theme::contrast::{lit_accent, ratio, unlit};
    let all = bundled();
    assert_eq!(all.len(), 39, "the bundled themes: {:?}", all.iter().map(|t| &t.0).collect::<Vec<_>>());
    let mut low = vec![];
    for (name, kv) in all {
        let pal = palette(&kv);
        let rgb = |c| match c {
            spark_dialog::grid::Color::Rgb(r, g, b) => [r, g, b],
            _ => unreachable!(),
        };
        let (ground, lit, ink, muted, accent) = (rgb(pal.surface), rgb(pal.lit), rgb(pal.fg), rgb(pal.muted), rgb(pal.accent));
        let dim = unlit(muted, ground, ground);
        for (what, a, b, least) in [
            ("text on the ground", ink, ground, 450),
            ("text on the lit row", ink, lit, 450),
            ("muted words on the ground", muted, ground, 450),
            ("the accent on the ground", accent, ground, 300),
            ("an icon on the lit row", lit_accent(accent, ink, lit), lit, 300),
            ("the dim tone on the ground", dim, ground, 300),
        ] {
            let c = ratio(a, b);
            if c < least {
                low.push((format!("{name}: {what}"), format!("{c} of {least}")));
            }
        }
    }
    let new: Vec<_> = low.iter().filter(|(k, _)| !SHORT_TODAY.contains(&k.as_str())).collect();
    assert!(new.is_empty(), "short of its ratio: {new:#?}");
    let fixed: Vec<_> = SHORT_TODAY.iter().filter(|k| !low.iter().any(|(l, _)| l == *k)).collect();
    assert!(fixed.is_empty(), "stands now, off the list: {fixed:?}");
}
