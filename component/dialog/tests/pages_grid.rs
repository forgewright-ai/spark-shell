//! The grid test (#a6-home-redesign, line 021): every page at three sizes, in English; Spanish and Brazilian
//! Portuguese walk the same pages in spanish.rs and portuguese.rs. A new page needs no new test.
mod common;
mod grid;
mod pictures;
use spark_dialog::draw::Step;

#[test]
fn every_page_holds_the_grid() {
    let found = grid::every_page(&common::PAGE_SIZES);
    assert!(found.is_empty(), "{} problems: {found:#?}", found.len());
}

/// The grid holds at the text sizes home takes, smaller and larger than the desk's (line 072).
#[test]
fn every_page_holds_the_grid_at_each_text_size() {
    let found = grid::every_size_of_text(&[10.0, 14.0, 16.0]);
    assert!(found.is_empty(), "{} problems: {found:#?}", found.len());
}

/// Every page as a picture at the three sizes (PAGE_PICTURES=DIR, Linux; line 008).
#[test]
fn every_page_in_english_as_a_picture() {
    pictures::every_page(&common::PAGE_SIZES, "");
}

/// A word's ink on its line: where its first letter starts and its last ends, its spaces left out, and its top.
fn ink(s: &spark_dialog::scene::Scene, m: &spark_dialog::scene::Metrics, word: &str) -> Option<(f64, f64, f64)> {
    s.steps.iter().find_map(|st| match st {
        Step::Text { x, y, text, size, .. } if text.trim() == word => {
            let lead = (text.len() - text.trim_start().len()) as f64 * m.adv(*size);
            Some((x + lead, x + lead + word.chars().count() as f64 * m.adv(*size), *y))
        }
        _ => None,
    })
}

/// The air between a word and its neighbor grows with the text (cyan's look at 16 points): the path line's slash, a
/// group's name and its note, a key's words and its chip's edge, a value and its chevron. Each gap is the sheet's at
/// 12 points scaled to the size, within a quarter pixel.
#[test]
fn every_gap_grows_with_the_text() {
    let pages = common::page_fixtures();
    let rows = |label: &str| pages.iter().find(|(l, _)| l == label).map(|(_, r)| r.clone()).expect("the page");
    let mut found = vec![];
    for p in [10.0, 14.0, 16.0] {
        let m = common::at_points(p);
        let least = |v: f64| v * m.ch / 20.0 - 0.25;
        let mut check = |what: &str, gap: Option<f64>, v: f64| match gap {
            Some(g) if g >= least(v) => {}
            g => found.push(format!("{what} at {p} points: {g:?}, under {:.2}", least(v))),
        };
        let firewall = common::page_scene_at("firewall", &rows("firewall"), 600.0, 834.0, &m);
        let slash = ink(&firewall, &m, "/");
        check("network to its slash", ink(&firewall, &m, "network").zip(slash).map(|(n, s)| s.0 - n.1), 7.0);
        check("the slash to firewall", slash.zip(ink(&firewall, &m, "firewall")).map(|(s, f)| f.0 - s.1), 7.0);
        let window = common::page_scene_at("window", &rows("window"), 600.0, 834.0, &m);
        let note = ink(&window, &m, "current");
        check(
            "workspace 3 to its note",
            ink(&window, &m, "workspace 3").zip(note).map(|(n, c)| c.0 - n.1),
            12.0,
        );
        // the chip: the fill under the key's words, to its right edge's line
        let edge = ink(&window, &m, "Shift+Print").and_then(|k| {
            window.steps.iter().find_map(|st| match st {
                Step::Fill { x, y, w, h, .. } if *h > 10.0 && *x < k.0 && x + w > k.1 && *y <= k.2 && y + h >= k.2 => Some(x + w - 1.0 - k.1),
                _ => None,
            })
        });
        check("Shift+Print to its chip's edge", edge, 7.0);
        // the chevron: the nearest drawing after the value on its line
        let chevron = ink(&window, &m, "side by side").and_then(|v| {
            window
                .steps
                .iter()
                .filter_map(|st| match st {
                    Step::Sign { x, y, side, .. } if *x > v.0 && *y <= v.2 + m.sh && y + side >= v.2 => Some(x - v.1),
                    _ => None,
                })
                .reduce(f64::min)
        });
        check("side by side to its chevron", chevron, 8.0);
    }
    assert!(found.is_empty(), "{} gaps closed: {found:#?}", found.len());
}
