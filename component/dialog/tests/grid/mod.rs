#![allow(dead_code)] // each test crate takes the rules it needs
//! The grid's rules (#a6-home-redesign, line 021), read off a page's scene: no word outside the window, no two words
//! over each other, every line of the list starting at one of the two left edges, the lit row's bar end to end, "N
//! more" at a cut foot, and every target a finger's size. Each page of the page fixtures is walked at three sizes, in
//! each language.
use super::common::{page_fixtures, page_scene, page_scene_at, under_a_finger, LIT, M};
use spark_dialog::draw::{Size, Step};
use spark_dialog::scene::{Metrics, Scene, Target};

/// Where every name starts (line 064) and where a row with a picture starts its name (line 065), in the window.
const NAME_EDGES: [f64; 2] = [48.0, 71.0];
/// The margin's right edge: a sign or a drawing stands left of it (line 063).
const MARGIN: f64 = 45.0;
/// Where a value stands at the least (line 066).
const STOP: f64 = 248.0;

/// A word drawn: its left edge, its top, its width, its size, its words.
type Drawn = (f64, f64, f64, Size, String);

/// What breaks the grid on a page drawn `w` wide at the desk's text size, each a line naming the page.
pub fn problems(label: &str, s: &Scene, w: f64) -> Vec<String> {
    problems_at(label, s, w, &M)
}

/// The same at the text size `m` (line 072): every length of the grid grows with the text.
pub fn problems_at(label: &str, s: &Scene, w: f64, m: &Metrics) -> Vec<String> {
    let texts: Vec<Drawn> = s
        .steps
        .iter()
        .filter_map(|st| match st {
            Step::Text { x, y, text, size, .. } => Some((*x, *y, spark_dialog::scrub::cells(text) as f64 * m.adv(*size), *size, text.clone())),
            _ => None,
        })
        .collect();
    let mut found = outside_or_over(label, &texts, w);
    found.extend(cut_rows(label, &texts, s, w, m));
    if let Some(list) = s.lists.first() {
        if w <= 600.0 {
            found.extend(edges(label, &texts, list.y, list.y + list.h, w, m));
            found.extend(lit_bar(label, s, w));
        }
        let foot = list.y + list.h;
        if list.most > 0.0 && !texts.iter().any(|t| t.3 == Size::Small && t.1 >= foot - 1.0 && t.1 <= foot + 24.0) {
            found.push(format!("{label} at {w}: cut at its foot with no N more"));
        }
    }
    // a gauge is one target a finger slides along, its stops as narrow as they are many (line 049)
    let mut s = s.clone();
    let gauges = gauge_lines(&s);
    s.hits
        .retain(|h| !matches!(h.target, Target::Option(n, _) if gauges.contains(&(n, h.y as i64))));
    found.extend(under_a_finger(&s).into_iter().map(|t| format!("{label} at {w}: {t} is under a finger's size")));
    found
}

/// The rows and lines whose options are a gauge's stops: three or more on a line, each starting where the one before
/// it ends.
fn gauge_lines(s: &Scene) -> Vec<(usize, i64)> {
    let mut lines: Vec<(usize, i64)> = s
        .hits
        .iter()
        .filter_map(|h| match h.target {
            Target::Option(n, _) => Some((n, h.y as i64)),
            _ => None,
        })
        .collect();
    lines.dedup();
    lines
        .into_iter()
        .filter(|(n, y)| {
            let stops: Vec<_> = s
                .hits
                .iter()
                .filter(|h| matches!(h.target, Target::Option(m, _) if m == *n) && h.y as i64 == *y)
                .collect();
            stops.len() >= 3 && stops.windows(2).all(|p| (p[0].x + p[0].w - p[1].x).abs() < 0.5)
        })
        .collect()
}

/// Words outside the window, and two words over each other on one line.
fn outside_or_over(label: &str, texts: &[Drawn], w: f64) -> Vec<String> {
    let mut found = vec![];
    for (x, y, tw, _, text) in texts {
        if *x < 0.0 || x + tw > w + 0.5 {
            found.push(format!("{label} at {w}: {text:?} at {x},{y} is outside the window"));
        }
    }
    for (i, a) in texts.iter().enumerate() {
        for b in &texts[i + 1..] {
            let same_line = (a.1 - b.1).abs() < 2.0 && a.3 == b.3;
            let over = a.0 < b.0 + b.2 - 1.0 && b.0 < a.0 + a.2 - 1.0;
            if same_line && over && !a.4.trim().is_empty() && !b.4.trim().is_empty() {
                found.push(format!("{label} at {w}: {:?} and {:?} overlap at {}", a.4, b.4, a.1));
            }
        }
    }
    // a key place's word that does not fit its quarter gives way whole, its chip alone; never a cut word
    let keys = texts.iter().filter(|t| t.4 == "Esc").map(|t| t.1).fold(f64::NAN, f64::max);
    for (_, y, _, _, text) in texts.iter().filter(|t| (t.1 - keys).abs() < 2.0) {
        if text.ends_with('\u{2026}') {
            found.push(format!("{label} at {w}: the key row cuts {text:?} at {y}"));
        }
    }
    found
}

/// Words a list's edge cuts: a row is drawn whole or not at all (cyan, v0.231: half of a row under "mais 3").
fn cut_rows(label: &str, texts: &[Drawn], s: &Scene, w: f64, m: &Metrics) -> Vec<String> {
    let base = |size: Size| match size {
        Size::Main => m.up,
        Size::Small => m.sup,
        big => m.big[big.big().unwrap_or(0)].1,
    };
    let mut found = vec![];
    for l in &s.lists {
        let (top, foot) = (l.y, l.y + l.h);
        for (x, y, _, size, text) in texts {
            let inside = *x >= l.x - 0.5 && *x < l.x + l.w;
            let across = (*y < foot - 0.5 && y + base(*size) > foot + 0.5) || (*y < top - 0.5 && y + base(*size) > top + 0.5);
            if inside && across && !text.trim().is_empty() {
                found.push(format!("{label} at {w}: {text:?} at {x},{y} is cut by its list's edge"));
            }
        }
    }
    found
}

/// Each line of the list starts with a sign in the margin, a name at one of the two edges, or a value.
fn edges(label: &str, texts: &[Drawn], top: f64, bottom: f64, w: f64, m: &Metrics) -> Vec<String> {
    let mut lines: Vec<(f64, f64)> = vec![];
    // a gauge's mark is a size larger and starts its line; a size's specimen letters stand in their columns, no line's
    // start
    let mark = |t: &Drawn| t.3 == Size::Lead && !t.4.chars().any(char::is_alphanumeric);
    for (x, y, ..) in texts.iter().filter(|t| (t.3 == Size::Main || mark(t)) && t.1 >= top && t.1 < bottom) {
        match lines.iter_mut().find(|l| (l.0 - y).abs() < m.px(6.0)) {
            Some(l) => l.1 = l.1.min(*x),
            None => lines.push((*y, *x)),
        }
    }
    lines
        .into_iter()
        // a gauge's mark, a size larger, stands centered on its cell: a few pixels left of the edge
        .filter(|(_, x)| !(*x < m.px(MARGIN) || NAME_EDGES.iter().any(|e| (x - m.px(*e)).abs() <= 3.0) || *x >= m.px(STOP) - 3.0))
        .map(|(y, x)| format!("{label} at {w}: a line at {y} starts at {x}, at no edge"))
        .collect()
}

/// The lit row's bar fills the line end to end.
fn lit_bar(label: &str, s: &Scene, w: f64) -> Option<String> {
    let lit: Vec<(f64, f64)> = s
        .steps
        .iter()
        .filter_map(|st| match st {
            Step::Fill { x, w: fw, h, color, .. } if *color == LIT && *h >= 40.0 => Some((*x, *fw)),
            _ => None,
        })
        .collect();
    lit.iter()
        .any(|(x, fw)| *x > 0.5 || (x + fw - w).abs() > 0.5)
        .then(|| format!("{label} at {w}: the lit bar is not end to end: {lit:?}"))
}

/// Every page at every size, its problems together.
pub fn every_page(sizes: &[(f64, f64)]) -> Vec<String> {
    let mut found = vec![];
    for (label, rows) in page_fixtures() {
        for &(w, h) in sizes {
            found.extend(problems(&label, &page_scene(&label, &rows, w, h), w));
        }
    }
    found
}

/// Every page in the window at each of home's text sizes (line 072).
pub fn every_size_of_text(points: &[f64]) -> Vec<String> {
    let mut found = vec![];
    for (label, rows) in page_fixtures() {
        for &p in points {
            let m = super::common::at_points(p);
            let s = page_scene_at(&label, &rows, 600.0, 834.0, &m);
            found.extend(problems_at(&format!("{label} at {p} points"), &s, 600.0, &m));
        }
    }
    found
}
