//! The component sheet (#a6-home-redesign, line 022) in English; Spanish and Brazilian Portuguese keep theirs in
//! spanish.rs and portuguese.rs.
mod common;
mod sheet;

#[test]
fn the_sheet_draws_each_kind_as_kept() {
    sheet::as_kept("en");
}

/// Each pick on the sheet draws one control at the stop, kept in controls.txt, which Spanish and Portuguese match
/// (rule B 2).
#[test]
fn each_pick_draws_its_control_at_the_stop() {
    sheet::controls_kept("en");
}

/// The check row on a sub page of the theme's, an old form its page's own step takes off (cyan, 2026-12-24): the sheet
/// no longer shows it.
const LEFT_FOR_ITS_PAGE: [&str; 1] = ["theme:show:terminal default colors"];

/// Every form a recorded page sends is on the sheet: a row of a new form fails here until the sheet shows it. A row a
/// pick holds as one of its values (its "members") is drawn as that pick, never as a row of its own (rule B 7).
#[test]
fn every_form_on_a_recorded_page_is_on_the_sheet() {
    let on_sheet: std::collections::BTreeSet<String> = sheet::PAGES.iter().flat_map(|(_, rows)| sheet::signatures(rows)).map(|(s, _)| s).collect();
    let missing: Vec<String> = common::page_fixtures()
        .into_iter()
        .flat_map(|(label, json)| {
            let page: serde_json::Value = serde_json::from_str(&json).expect("a page's JSON");
            let held: Vec<String> = page["rows"]
                .as_array()
                .into_iter()
                .flatten()
                .flat_map(|r| r["members"].as_array().into_iter().flatten().filter_map(|m| m.as_str().map(String::from)))
                .collect();
            sheet::signatures(&json)
                .into_iter()
                .filter(move |(_, id)| !held.contains(id) && !LEFT_FOR_ITS_PAGE.contains(&id.as_str()))
                .map(move |(s, id)| (s, format!("{label}: {id}")))
        })
        .filter(|(s, _)| !on_sheet.contains(s))
        .map(|(s, at)| format!("{s} ({at})"))
        .collect();
    assert!(
        missing.is_empty(),
        "a recorded row's form is not on the sheet -- copy the row into tests/sheet:\n{}",
        missing.join("\n")
    );
}

/// The sheet is the reference (rules B 5, 7 and 8): no check row on any of its pages, the old forms of a pick's
/// values (the screensaver's five, "english") taken off it.
#[test]
fn the_sheet_holds_no_check_row() {
    for (label, rows) in sheet::PAGES {
        let page: serde_json::Value = serde_json::from_str(rows).expect("a page's JSON");
        let checks: Vec<&str> = page["rows"]
            .as_array()
            .into_iter()
            .flatten()
            .filter(|r| r["sign"] == "check")
            .filter_map(|r| r["id"].as_str())
            .collect();
        assert!(checks.is_empty(), "{label}: {checks:?}");
    }
}

/// The sheet's pages as pictures for people to look at (SHEET_PICTURES=DIR, one PNG a page, named for the language
/// SPARK_LANG sets; cairo and pango, so Linux). The window's width, and tall enough that a page shows every row in
/// one look; the goldens keep the window's own height.
#[cfg(target_os = "linux")]
#[test]
fn the_sheet_as_pictures() {
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(dir) = std::env::var("SHEET_PICTURES") else { return };
    let lang = std::env::var("SPARK_LANG").ok().filter(|l| !l.is_empty()).unwrap_or("en".into());
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
    std::fs::create_dir_all(&dir).unwrap();
    let save = |label: &str, w: f64, h: f64, scene: spark_dialog::scene::Scene| {
        // on the window's own ground, as the pages' pictures are: on white the sheet was hard to read
        let mut steps = vec![spark_dialog::draw::Step::Fill {
            x: 0.0,
            y: 0.0,
            w,
            h,
            color: [0x3d, 0x43, 0x4f],
        }];
        steps.extend(scene.steps);
        assert!(paint::png(&lib, &font, w as i32, h as i32, &steps, &format!("{dir}/{label}-{lang}.png")));
    };
    for (label, rows) in sheet::PAGES {
        let (w, h) = (sheet::SIZE.0, sheet::SIZE.1.max(200.0 + 64.0 * sheet::signatures(rows).len() as f64));
        save(label, w, h, common::page_scene(label, rows, w, h));
    }
    // The same names in both languages, in the window and in each full-screen layout.
    for (label, w, h) in [("files-window", 600., 800.), ("files-landscape", 1920., 1080.), ("files-turned", 1200., 1920.)] {
        let mut a = common::files_sheet_app(w, h);
        let rows = &mut a.folder.as_mut().unwrap().2.rows;
        let name = "2026 - Research report - November - main entrance and surrounding gardens.png";
        rows[0].text = name.into();
        let mut next = rows[0].clone();
        next.id = "files:file:second".into();
        next.text = name.replace("November", "December");
        rows.insert(1, next);
        save(label, w, h, common::frame(&mut a, w, h));
    }
}
