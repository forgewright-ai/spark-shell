//! Full screen's columns (#a6-home-redesign, lines 126 to 133), drawn from every recorded section's rows.
mod common;
use common::*;
use spark_dialog::app::{App, Config, Provider, View, SETTINGS_DEST};
use spark_dialog::draw::Size;
use spark_dialog::scene;

/// Every recorded section as a running provider, the bar's page open with its first row lit.
fn bar_page() -> App {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    for (label, rows) in page_fixtures() {
        let mut p = Provider::new(&label);
        p.ready = true;
        p.rows = spark_dialog::model::rows(&rows).unwrap();
        a.providers.push(p);
    }
    a.pixels = true;
    a.window_focused = true;
    a.rest_light();
    a.framed = true;
    let bar = a.providers.iter().position(|p| p.label == "bar").unwrap();
    a.view = View::Section(bar);
    a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
    (a.in_list, a.sel) = (true, 0);
    a
}

fn at(a: &mut App, w: f64, h: f64) -> scene::Scene {
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    frame(a, w, h)
}

/// The words drawn in the frame's body, between the path line and the keys: each with its left edge and its top.
fn body(s: &scene::Scene, h: f64) -> Vec<(String, f64, f64)> {
    words(s)
        .into_iter()
        .filter(|w| w.2 > 90.0 && w.2 < h - 120.0 && !w.0.trim().is_empty())
        .map(|w| (w.0, w.1, w.2))
        .collect()
}

/// cyan, v0.231: on the turned screen, Enter on a setting whose page has no level under it leaves the two columns
/// where they stood, the settings' list and the page; only the light moves into the page. The page jumped left and
/// the right half stood empty.
#[test]
fn on_the_turned_screen_a_page_with_no_third_column_opens_in_place() {
    use spark_dialog::app::Item;
    let (w, h) = (1200.0, 1920.0);
    let mut a = bar_page();
    let bar = a.view.clone();
    a.view = View::Dest(SETTINGS_DEST);
    a.came_from = vec![View::Home];
    a.sel = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Setting(i) if a.setting_view(*i) == Some(bar.clone())))
        .expect("bar among the settings");
    let before = body(&at(&mut a, w, h), h);
    a.enter();
    assert_eq!(a.view, bar, "the bar's page is open");
    let after = body(&at(&mut a, w, h), h);
    let list: Vec<_> = before.iter().filter(|t| t.1 < 640.0).collect();
    let moved: Vec<_> = list.iter().filter(|t| !after.contains(t)).collect();
    assert!(moved.is_empty(), "the settings' list stays where it stood: {moved:?}");
    for name in ["place", "size", "workspaces"] {
        let was = before.iter().find(|t| t.0 == name && t.1 >= 640.0);
        let is = after.iter().find(|t| t.0 == name && t.1 >= 640.0);
        assert!(
            is.is_some() && was.map(|t| t.1) == is.map(|t| t.1),
            "the bar's {name} in the right column: {was:?} then {is:?}"
        );
    }
}

/// Line 128: one column in the window, two from 1200, three from 1600.
#[test]
fn the_window_is_one_column_two_from_1200_three_from_1600() {
    for (w, n) in [(600.0, 1), (1199.0, 1), (1200.0, 2), (1599.0, 2), (1600.0, 3), (1920.0, 3)] {
        assert_eq!(scene::columns(&M, w), n, "{w}");
    }
}

/// Lines 126 and 127: on the wide screen the settings' list, the bar's page, then its lit row's level or sentence; on
/// the turned screen the settings' list and the page beside it, as they stood before Enter (cyan, v0.231), since no
/// row of the bar's page has a level under it. Each page's list is the first drawn.
#[test]
fn full_screen_is_the_parents_list_the_page_and_the_next_level() {
    let mut a = bar_page();
    let wide = at(&mut a, 1920.0, 1080.0);
    let page = &wide.lists[0];
    assert_eq!((page.x, page.w), (518.0, 720.0), "the page in the middle");
    let bar = words(&wide)
        .into_iter()
        .find(|w| w.0 == "bar" && w.1 < 518.0 && w.2 > page.y)
        .expect("bar in the settings' list");
    assert!(
        fills(&wide, LIT)
            .iter()
            .any(|f| f.0 == 0.0 && f.2 == 518.0 && f.1 <= bar.2 && f.1 + f.3 > bar.2),
        "bar lit there"
    );
    assert!(words(&wide).iter().any(|w| w.0 == "language & region" && w.1 < 518.0), "the settings' list");
    let tall = at(&mut a, 1200.0, 1920.0);
    let page = &tall.lists[0];
    assert_eq!((page.x, page.w), (640.0, 560.0), "the page beside the settings' list");
    assert!(
        words(&tall).iter().any(|w| w.0 == "language & region" && w.1 < 640.0),
        "the settings' list first on the turned screen"
    );
    // every row of the bar's page shows without a scroll (line 127)
    let rows = a.items().len();
    let drawn = words(&tall).into_iter().filter(|w| w.1 >= 640.0 && w.2 > page.y).count();
    assert!(drawn >= rows / 2, "{drawn} words for {rows} rows");
    assert!(!words(&tall).iter().any(|w| w.0.ends_with(" more")), "nothing cut");
}

/// Lines 126 and 131: a row with no level under it says its sentence in the third column, written for a person,
/// never the tool's description; the window's foot says nothing of it in full screen (line 133).
#[test]
fn a_rows_sentence_stands_in_the_third_column_never_its_tools_description() {
    let mut a = bar_page();
    let bar = a.providers.iter().position(|p| p.label == "bar").unwrap();
    a.providers[bar].tools = spark_dialog::model::tools(&serde_json::json!({"tools": [
        {"name": "bar_top", "description": "Put the bar at the top edge. Requires human authorization."}]}));
    let place = a.providers[bar].rows.rows.iter().position(|r| r.text == "place").expect("the place row");
    a.providers[bar].rows.rows[place].line = Some("Where the bar sits on the screen.".into());
    let lit = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(_, r) if *r == place))
        .unwrap();
    a.sel = lit;
    {
        let (w, h) = (1920.0, 1080.0);
        let s = at(&mut a, w, h);
        let said = words(&s)
            .into_iter()
            .find(|t| t.0 == "Where the bar sits on the screen.")
            .expect("the sentence");
        assert!(said.1 > 640.0 && said.3 == Size::Main, "in the next column: {said:?}");
        assert!(!words(&s).iter().any(|t| t.0.contains("Requires human authorization")), "no model text");
        let foot = s
            .steps
            .iter()
            .filter(|st| matches!(st, spark_dialog::draw::Step::Text { y, text, .. } if *y > h - 120.0 && text.contains("Where the bar")))
            .count();
        assert_eq!(foot, 0, "nothing at the foot at {w}");
    }
    // the turned screen keeps the settings' list and the page (cyan, v0.231): the sentence is the foot's, as in the window
    let s = at(&mut a, 1200.0, 1920.0);
    let said = words(&s)
        .into_iter()
        .find(|t| t.0.contains("Where the bar sits"))
        .expect("the sentence at the foot");
    assert!(said.2 > 1920.0 - 120.0, "above the keys: {said:?}");
    // line 129: the window is one column, the lit row's sentence the line above the keys
    let s = at(&mut a, 600.0, 834.0);
    let said = words(&s)
        .into_iter()
        .find(|t| t.0.contains("Where the bar sits"))
        .expect("the sentence in the window");
    assert!(said.2 > 834.0 - 120.0, "above the keys: {said:?}");
}

/// One light: the row that holds the keys wears the accent edge and a bold name. The parent's row keeps a quiet
/// ground, no edge, its name not bold.
#[test]
fn only_the_row_that_holds_the_keys_wears_the_light() {
    use spark_dialog::draw::Step;
    let mut a = bar_page();
    let bar = a.providers.iter().position(|p| p.label == "bar").unwrap();
    let place = a.providers[bar].rows.rows.iter().position(|r| r.text == "place").unwrap();
    a.sel = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(_, r) if *r == place))
        .unwrap();
    a.list_keys = true;
    for (w, h) in [(1920.0, 1080.0), (1200.0, 1920.0)] {
        let s = at(&mut a, w, h);
        let page = s.lists[0].x;
        let edges: Vec<f64> = fills(&s, ACCENT).iter().filter(|f| f.2 == 3.0 && f.3 > 20.0).map(|f| f.0).collect();
        assert_eq!(edges, [page], "{w}: one accent edge, the page's");
        // the name on a lit ground, and whether it is bold
        let grounds: Vec<_> = fills(&s, LIT).into_iter().filter(|f| f.3 > 20.0).collect();
        let bold = |name: &str| {
            s.steps
                .iter()
                .find_map(|st| match st {
                    Step::Text { text, bold, x, y, .. }
                        if text == name && grounds.iter().any(|f| f.0 <= *x && *x < f.0 + f.2 && f.1 <= *y && *y < f.1 + f.3) =>
                    {
                        Some(*bold)
                    }
                    _ => None,
                })
                .unwrap_or_else(|| panic!("{w}: {name} on a lit ground"))
        };
        assert!(bold("place"), "{w}: the lit row's name is bold");
        if w == 1920.0 {
            assert!(!bold("bar"), "{w}: the parent's row keeps a quiet ground, its name not bold");
        }
    }
}

/// Cyan, v0.231: the bar at 1920 ended its list on the heading "network", then "14 more". A heading is drawn only with
/// at least one of its rows under it, at every height.
#[test]
fn a_heading_is_drawn_only_with_a_row_under_it() {
    let groups = ["alpha", "network", "power"];
    let rows: Vec<serde_json::Value> = groups
        .iter()
        .flat_map(|g| {
            (0..6).map(move |k| {
                serde_json::json!({"id": format!("t:{g}{k}"), "sign": "blank", "text": format!("{g} row {k}"),
                "tool": null, "more": [], "columns": [], "children": null, "group": g})
            })
        })
        .collect();
    let page = serde_json::json!({"title": "t", "rows": rows}).to_string();
    for h in (400..900).step_by(3) {
        let s = page_scene("t", &page, 600.0, h as f64);
        let ws = words(&s);
        for g in &groups[1..] {
            let Some(head) = ws.iter().find(|w| w.0 == *g) else { continue };
            let under = ws.iter().any(|w| w.0.starts_with(&format!("{g} row")) && w.2 > head.2);
            assert!(
                under,
                "{h}: the heading {g} alone at the list's foot: {:?}",
                ws.iter().map(|w| &w.0).collect::<Vec<_>>()
            );
        }
    }
}

/// December review, dialog-scene-5: in full screen the lit setting's next level stands at one value stop, as its own
/// page does: a plain row's words at the options' column, though an option's name is longer than 18 letters.
#[test]
fn the_next_level_keeps_one_value_stop_as_its_page_does() {
    use spark_dialog::app::Item;
    let mut a = bar_page();
    let bar = a.view.clone();
    let View::Section(p) = bar else { panic!("the bar's page") };
    let switch = serde_json::json!({"on": true,
        "turn_on": {"name": "bar_idle", "arguments": {"state": "on"}},
        "turn_off": {"name": "bar_idle", "arguments": {"state": "off"}}});
    let rows = serde_json::json!({"title": "bar", "rows": [
        {"id": "bar:idle", "sign": "blank", "text": "keep the screen on while idle", "row_kind": "switch", "switch": switch},
        {"id": "bar:name", "sign": "blank", "text": "computer name", "columns": ["ada-desk"], "row_kind": "text",
         "tool": {"name": "system_hostname", "arguments": {}, "ask": ["name"]}}
    ]});
    a.providers[p].rows = spark_dialog::model::rows(&rows.to_string()).unwrap();
    // the bar's own page: both at one stop
    let (w, h) = (1920.0, 1080.0);
    let stops = |s: &scene::Scene, from: f64| {
        let at = |t: &str| words(s).into_iter().find(|w| w.0 == t && w.1 >= from).map(|w| w.1);
        (at("ada-desk").expect("the name's value"), at("on").expect("the switch's word") - 3.0 * M.cw)
    };
    let page = at(&mut a, w, h);
    let (value, option) = stops(&page, page.lists[0].x);
    assert_eq!(value, option, "the page's one stop");
    // the settings' list with the bar lit: its rows as the next level, in the third column
    a.view = View::Dest(SETTINGS_DEST);
    a.came_from = vec![View::Home];
    a.sel = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Setting(i) if a.setting_view(*i) == Some(View::Section(p))))
        .expect("bar among the settings");
    let s = at(&mut a, w, h);
    let third = s.lists.iter().map(|l| l.x).fold(0.0, f64::max);
    let (value, option) = stops(&s, third);
    assert_eq!(value, option, "the next level's one stop");
}

/// The owner's photo of v0.236.1: on his notebook at full screen, settings lit in home's list, each row's icon in the
/// middle pane stood on the first letter of its name. In every pane of full screen a row's icon ends left of its name:
/// home with each place lit, settings with each setting lit, a page of settings; on his three screens at each scale,
/// the window and the turned screen, at the text's sizes from 6 to 40 (theme.sh's limits). At each size also the
/// narrowest width where a middle pane appears (home's frame, the settings' columns, files' three) and one pixel over.
#[test]
fn a_rows_icon_ends_left_of_its_name_in_every_pane() {
    use spark_dialog::draw::Step;
    let mut screens = vec![(600.0, 834.0), (1200.0, 1920.0)];
    for (pw, ph) in [(1920.0, 1080.0), (1920.0, 1200.0), (2560.0, 1600.0)] {
        for scale in [1.0_f64, 1.25, 1.5, 1.75, 2.0] {
            screens.push(((pw / scale).round(), (ph / scale).round()));
        }
    }
    let draw = |a: &mut App, m: &scene::Metrics, w: f64, h: f64| {
        (a.pane_fits, a.wide, a.wide3) = (scene::splits(m, w), scene::wide(m, w), scene::wide3(m, w));
        a.size = scene::size(a, m, w, h);
        scene::build(a, &nord(), m, w, h, &[])
    };
    let mut found = std::collections::BTreeMap::new();
    let mut edges_seen = 0;
    for points in [6.0, 10.0, 12.0, 13.0, 16.0, 18.0, 40.0] {
        let m = at_points(points);
        // the narrowest width each middle pane is drawn at: walked down a pixel at a time to where it goes
        let panes: [&dyn Fn(f64) -> bool; 3] = [&|w| scene::wide(&m, w), &|w| scene::columns(&m, w) >= 2, &|w| scene::wide3(&m, w)];
        let mut sizes = screens.clone();
        for on in panes {
            let mut w = 8000.0;
            assert!(on(w), "a middle pane at {points} points by 8000");
            while on(w - 1.0) {
                w -= 1.0;
            }
            let h = (w * 0.625_f64).round().max(834.0);
            sizes.extend([(w, h), (w + 1.0, h)]);
            edges_seen += 1;
        }
        for (w, h) in sizes {
            let mut a = bar_page();
            let bar = a.view.clone();
            let mut views = vec![(View::Home, vec![]), (View::Dest(SETTINGS_DEST), vec![View::Home])];
            views.push((bar, vec![View::Home, View::Dest(SETTINGS_DEST)]));
            for (view, came_from) in views {
                (a.view, a.came_from) = (view.clone(), came_from);
                for sel in 0..a.picks().len() {
                    (a.in_list, a.sel) = (true, sel);
                    let s = draw(&mut a, &m, w, h);
                    for st in &s.steps {
                        let Step::Sign { x, y, side, .. } = st else { continue };
                        for t in &s.steps {
                            let Step::Text { x: tx, y: ty, text, .. } = t else { continue };
                            let beside = *ty < y + side && ty + m.ch > *y;
                            if beside && *tx >= *x && *tx < x + side {
                                let name = match &view {
                                    View::Section(_) => "a page of settings".to_string(),
                                    v => format!("{v:?}"),
                                };
                                found
                                    .entry(format!("{name} {w}x{h} at {points} points"))
                                    .or_insert_with(|| format!("{text:?} at {tx}, its icon {x} to {}", x + side));
                            }
                        }
                    }
                }
            }
        }
    }
    assert_eq!(edges_seen, 21, "three edges at each of seven sizes");
    assert!(found.is_empty(), "names under their icons: {found:#?}");
}

/// The 40-point fix leaves a place's words out only when no letter fits before the chevron: at 12 and 16 points, in
/// the window and at full screen, every place home shows says its words, cut where they run long but never to nothing.
#[test]
fn a_places_words_stay_whole_at_12_and_16_points() {
    use spark_dialog::app::{Item, DESTS};
    for points in [12.0, 16.0] {
        let m = at_points(points);
        for (w, h) in [(600.0, 834.0), (1920.0, 1080.0)] {
            let mut a = bar_page();
            (a.view, a.came_from) = (View::Home, vec![]);
            (a.in_list, a.sel) = (true, 0);
            (a.pane_fits, a.wide, a.wide3) = (scene::splits(&m, w), scene::wide(&m, w), scene::wide3(&m, w));
            a.size = scene::size(&a, &m, w, h);
            let s = scene::build(&a, &nord(), &m, w, h, &[]);
            let all = words(&s);
            let mut said = 0;
            for it in a.picks() {
                let Item::Dest(d) = it else { continue };
                let Some(name) = all.iter().find(|t| t.0 == DESTS[d].name && t.3 == Size::Main) else {
                    continue;
                };
                // the nearest small words right of its name on its line: the actions' column further right is not its own
                let beside = all
                    .iter()
                    .filter(|t| t.3 == Size::Small && t.1 > name.1 && (t.2 - name.2).abs() < m.ch)
                    .min_by(|x, y| x.1.total_cmp(&y.1));
                assert!(
                    beside.is_some_and(|b| b.0.trim_end_matches('\u{2026}').chars().count() >= 1),
                    "{} at {points} points in {w}x{h}: its words {beside:?}",
                    DESTS[d].name
                );
                said += 1;
            }
            assert!(said >= 5, "the places drawn at {points} points in {w}x{h}: {said}");
        }
    }
}
