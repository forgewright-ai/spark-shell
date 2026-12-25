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

/// A word's ink on its line, as the face draws it at `points`: where its first letter starts and its last ends, its
/// spaces left out, and its top.
fn ink(s: &spark_dialog::scene::Scene, points: f64, word: &str) -> Option<(f64, f64, f64)> {
    s.steps.iter().find_map(|st| match st {
        Step::Text { x, y, text, size, .. } if text.trim() == word => {
            let adv = common::face_adv(points, *size);
            let lead = (text.len() - text.trim_start().len()) as f64 * adv;
            Some((x + lead, x + lead + word.chars().count() as f64 * adv, *y))
        }
        _ => None,
    })
}

/// The scenes of the power and window pages at `points`, in the window: power under settings (the firewall is on
/// network and the battery a group on power since groups three and four, so no page here stands a level lower).
fn scenes(points: f64) -> (spark_dialog::scene::Scene, spark_dialog::scene::Scene) {
    let pages = common::page_fixtures();
    let rows = |label: &str| pages.iter().find(|(l, _)| l == label).map(|(_, r)| r.clone()).expect("the page");
    let m = common::at_points(points);
    (
        common::page_scene_at("power", &rows("power"), 600.0, 834.0, &m),
        common::page_scene_at("window", &rows("window"), 600.0, 834.0, &m),
    )
}

/// The air between a word and its neighbor grows with the text (cyan's look at 16 points): the path line's slash, a
/// group's name and its note, a value and its chevron. Each gap is the sheet's at 12 points scaled to the size,
/// within a quarter pixel.
#[test]
fn every_gap_grows_with_the_text() {
    let mut found = vec![];
    for p in [10.0, 14.0, 16.0] {
        let m = common::at_points(p);
        let least = |v: f64| v * m.ch / 20.0 - 0.25;
        let mut check = |what: &str, gap: Option<f64>, least: f64| match gap {
            Some(g) if g >= least => {}
            g => found.push(format!("{what} at {p} points: {g:?}, under {least:.2}")),
        };
        let (power, window) = scenes(p);
        let slash = ink(&power, p, "/");
        check(
            "settings to its slash",
            ink(&power, p, "settings").zip(slash).map(|(n, s)| s.0 - n.1),
            least(7.0),
        );
        check("the slash to power", slash.zip(ink(&power, p, "power")).map(|(s, f)| f.0 - s.1), least(7.0));
        let note = ink(&window, p, "current");
        check(
            "workspace 3 to its note",
            ink(&window, p, "workspace 3").zip(note).map(|(n, c)| c.0 - n.1),
            least(12.0),
        );
        // the chevron: the nearest drawing after the value on its line
        let chevron = ink(&window, p, "side by side").and_then(|v| {
            window
                .steps
                .iter()
                .filter_map(|st| match st {
                    Step::Sign { x, y, side, .. } if *x > v.0 && *y <= v.2 + m.sh && y + side >= v.2 => Some(x - v.1),
                    _ => None,
                })
                .reduce(f64::min)
        });
        check("side by side to its chevron", chevron, least(8.0));
    }
    assert!(found.is_empty(), "{} gaps closed: {found:#?}", found.len());
}

/// A key's chip is as wide as the face draws its words plus even air each side (cyan's look at 16 points: "Shift+Print"
/// had 11 pixels left and 1 right, its "t" on the edge).
#[test]
fn a_keys_chip_holds_its_words_with_even_air() {
    let mut found = vec![];
    for p in [10.0, 14.0, 16.0] {
        let (_, window) = scenes(p);
        for key in ["Print", "Shift+Print"] {
            let chip = ink(&window, p, key).and_then(|k| {
                window.steps.iter().find_map(|st| match st {
                    Step::Fill { x, y, w, h, .. } if *h > 10.0 && *x < k.0 && *y <= k.2 && y + h >= k.2 && x + w > k.0 && *w < 300.0 => {
                        Some((k.0 - x, x + w - k.1))
                    }
                    _ => None,
                })
            });
            match chip {
                Some((left, right)) if (left - right).abs() <= 1.0 && right >= 2.0 => {}
                c => found.push(format!("{key} at {p} points: air left and right {c:?}")),
            }
        }
    }
    assert!(found.is_empty(), "{} chips: {found:#?}", found.len());
}

/// Every page draws the control its provider sent on every row in English, as in Spanish and Portuguese.
#[test]
fn every_row_keeps_its_control_in_english() {
    common::every_row_keeps_its_control();
}
