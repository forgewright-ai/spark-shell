// A key's chip stands at 3 to 1 or more against what it sits on (v0.182, WCAG 2.1 non-text contrast), in every theme
// of the gallery, dark and light: the key bar's chips on the window's ground, a row's on the list's and the lit row's.
mod common;
use common::M;
use serde_json::json;
use spark_dialog::app::{App, Config, Provider, View};
use spark_dialog::draw::Step;
use spark_dialog::model;
use spark_dialog::palette::Palette;
use spark_dialog::picker::contrast;
use spark_dialog::scene::{self, Metrics, Scene};
use std::collections::HashMap;

type Rgb = [u8; 3];

fn hex(s: &str) -> Rgb {
    let v = u32::from_str_radix(s.trim().trim_start_matches('#'), 16).unwrap();
    [(v >> 16) as u8, (v >> 8) as u8, v as u8]
}

fn put(c: Rgb) -> String {
    format!("{:02x}{:02x}{:02x}", c[0], c[1], c[2])
}

/// look.sh's hex_mix: `a` moved `p` percent toward `b`, each channel cut to a whole number.
fn mix(a: Rgb, b: Rgb, p: i32) -> Rgb {
    std::array::from_fn(|i| (i32::from(a[i]) + (i32::from(b[i]) - i32::from(a[i])) * p / 100) as u8)
}

/// The dialog's palette as look.sh's panel_load gives it from a theme's file.
fn palette(kv: &HashMap<String, String>) -> Palette {
    let k = |n: &str| hex(&kv[n]);
    let (bg, fg, muted) = (k("THEME_BG"), k("THEME_FG"), k("THEME_MUTED"));
    let panel = mix(bg, fg, 9);
    let mut m = mix(muted, fg, 35);
    let mut p = 40;
    while p <= 100 && contrast(m, panel) < 450 {
        m = mix(muted, fg, p);
        p += 5;
    }
    let keys: HashMap<&str, String> = HashMap::from([
        ("HEX_FG", put(fg)),
        ("HEX_ACCENT", put(k("THEME_ACCENT"))),
        ("PANEL_MUTED", put(m)),
        ("PANEL_BG", put(panel)),
        ("PANEL_HI", put(mix(bg, fg, 18))),
        ("HEX_ANSI_1", put(k("THEME_ANSI_1"))),
        ("HEX_ANSI_2", put(k("THEME_ANSI_2"))),
    ]);
    Palette::from(|n| keys.get(n).cloned())
}

fn themes() -> Vec<(String, HashMap<String, String>)> {
    let dir = format!("{}/../../gallery/theme", env!("CARGO_MANIFEST_DIR"));
    let mut out: Vec<(String, HashMap<String, String>)> = std::fs::read_dir(&dir)
        .unwrap()
        .filter_map(|e| e.ok())
        .filter(|e| e.path().extension().is_some_and(|x| x == "env"))
        .map(|e| {
            let name = e.path().file_stem().unwrap().to_string_lossy().to_string();
            let kv = std::fs::read_to_string(e.path())
                .unwrap()
                .lines()
                .filter_map(|l| l.split_once('='))
                .map(|(k, v)| (k.to_string(), v.trim().to_string()))
                .collect();
            (name, kv)
        })
        .collect();
    out.sort_by(|a, b| a.0.cmp(&b.0));
    out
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
