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

/// The shaded panes: grounds taller than the body's half and wider than a rule, each with its left edge, width and color.
fn panes(s: &scene::Scene) -> Vec<(f64, f64, [u8; 3])> {
    use spark_dialog::draw::Step;
    s.steps
        .iter()
        .filter_map(|st| match st {
            Step::Fill { x, y, w, h, color } if *h > 800.0 && *w > 100.0 && *y > 60.0 => Some((*x, *w, *color)),
            _ => None,
        })
        .collect()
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

/// The bar's page with its switches alone: no row with a level under it, no pick or look.
fn switches_only(a: &mut App) {
    let View::Section(p) = a.view else { panic!("the bar's page") };
    let switch = |name: &str| {
        serde_json::json!({"id": format!("bar:row:{name}"), "sign": "blank", "text": name, "row_kind": "switch",
        "switch": {"on": true, "turn_on": {"name": "bar_tray", "arguments": {"state": "on"}}, "turn_off": {"name": "bar_tray", "arguments": {"state": "off"}}}})
    };
    let rows = serde_json::json!({"title": "bar", "rows": [switch("place"), switch("size"), switch("workspaces")]});
    a.providers[p].rows = spark_dialog::model::rows(&rows.to_string()).unwrap();
}

/// cyan, v0.231: on the turned screen, Enter on a setting whose page has no level under it and no control with options
/// leaves the two columns where they stood, the settings' list and the page; only the light moves into the page. The
/// page jumped left and the right half stood empty.
#[test]
fn on_the_turned_screen_a_page_with_no_third_column_opens_in_place() {
    use spark_dialog::app::Item;
    let (w, h) = (1200.0, 1920.0);
    let mut a = bar_page();
    switches_only(&mut a);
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

/// Rule B 10, as bar-wide2 and bar-tall2 draw it. Landscape is files' full screen: the settings' list in the shaded left
/// pane, bar lit in it; the page's name large over its sentence, then its controls, names at 792 and the stop at 992;
/// the lit place's options in the shaded right pane, the one in use checked. The turned screen: the page, then a pane
/// headed by the control's name and where it stands ("bar", a dot, "top"), then its options. Each page's list is the first drawn.
#[test]
fn full_screen_is_the_parents_list_the_page_and_the_next_level() {
    let mut a = bar_page();
    let wide = at(&mut a, 1920.0, 1080.0);
    let page = &wide.lists[0];
    assert_eq!((page.x, page.w), (696.0, 784.0), "the page in the middle");
    let shades = panes(&wide);
    assert_eq!(shades.len(), 2, "{shades:?}");
    assert_eq!((shades[0].0, shades[0].1), (0.0, 696.0), "the left pane");
    assert_eq!(
        (shades[1].0, shades[1].1, shades[0].2),
        (1480.0, 440.0, shades[1].2),
        "the right pane, the same shade"
    );
    let bar = words(&wide)
        .into_iter()
        .find(|w| w.0 == "bar" && w.1 < 696.0 && w.2 > 90.0)
        .expect("bar in the settings' list");
    assert!(
        fills(&wide, LIT)
            .iter()
            .any(|f| f.0 == 0.0 && f.2 == 696.0 && f.1 <= bar.2 && f.1 + f.3 > bar.2),
        "bar lit there"
    );
    assert!(words(&wide).iter().any(|w| w.0 == "time & language" && w.1 < 696.0), "the settings' list");
    let title = words(&wide).into_iter().find(|w| w.0 == "bar" && w.1 > 696.0).unwrap_or_else(|| {
        panic!(
            "the page's name: {:?}",
            words(&wide).into_iter().filter(|w| w.1 > 696.0 && w.2 < 400.0).collect::<Vec<_>>()
        )
    });
    assert!(matches!(title.3, Size::Title | Size::Title2 | Size::Title3), "large: {title:?}");
    assert!(
        words(&wide).iter().any(|w| w.0 == "the status bar" && w.1 == title.1 && w.2 > title.2),
        "its sentence under it"
    );
    let place = words(&wide)
        .into_iter()
        .find(|w| w.0 == "place" && w.1 > 696.0 && w.1 < 1480.0)
        .expect("the place");
    assert_eq!(place.1, 792.0, "names at 792");
    assert!(words(&wide).iter().any(|w| w.0 == "top" && w.1 == 992.0 && w.2 == place.2), "the stop at 992");
    let opts: Vec<_> = words(&wide)
        .into_iter()
        .filter(|w| w.1 > 1480.0 && ["top", "bottom", "hidden"].contains(&w.0.as_str()))
        .collect();
    assert_eq!(
        opts.iter().map(|w| w.0.as_str()).collect::<Vec<_>>(),
        ["top", "bottom", "hidden"],
        "the options at the right"
    );
    // rule B 10 (cyan, 2026-12-24): the pane says the control's name over its options, as every row's pane does
    assert!(words(&wide).iter().any(|w| w.1 > 1480.0 && w.0 == "place"), "its name heads the right pane");
    let tall = at(&mut a, 1200.0, 1920.0);
    let page = &tall.lists[0];
    assert_eq!((page.x, page.w), (0.0, 640.0), "the page first");
    let shades = panes(&tall);
    assert_eq!(
        (shades.len(), shades[0].0, shades[0].1, shades[0].2),
        (1, 640.0, 560.0, panes(&wide)[0].2),
        "a shaded pane beside it"
    );
    let head = words(&tall).into_iter().find(|w| w.0 == "place" && w.1 > 640.0).expect("the control's name");
    assert_eq!(head.3, Size::Small, "small");
    let at_ = words(&tall).into_iter().find(|w| w.0 == "bar \u{b7} top").expect("where it stands");
    assert!(at_.2 > head.2 && at_.1 == head.1);
    let opts: Vec<_> = words(&tall)
        .into_iter()
        .filter(|w| w.1 > 640.0 && w.2 > at_.2 && ["top", "bottom", "hidden"].contains(&w.0.as_str()))
        .collect();
    assert_eq!(opts.len(), 3, "its options under it");
    // the bar's own rows and the one that opens the minimized windows' page show without a scroll (line 127); its 19
    // modules go on below
    let first: Vec<_> = words(&tall).into_iter().filter(|w| w.1 < 640.0 && w.2 > page.y).collect();
    for name in ["place", "size", "workspaces", "show", "system tray", "motion", "minimized windows"] {
        assert!(
            first.iter().any(|w| w.0 == name),
            "{name}: {:?}",
            first.iter().map(|w| &w.0).collect::<Vec<_>>()
        );
    }
}

/// Lines 126 and 131: a row with no level under it and no options says its sentence in the third column, written for a person,
/// never the tool's description; the window's foot says nothing of it in full screen (line 133).
#[test]
fn a_rows_sentence_stands_in_the_third_column_never_its_tools_description() {
    let mut a = bar_page();
    let bar = a.providers.iter().position(|p| p.label == "bar").unwrap();
    a.providers[bar].tools = spark_dialog::model::tools(&serde_json::json!({"tools": [
        {"name": "bar_top", "description": "Put the bar at the top edge. Requires human authorization."}]}));
    // a switch: no options, so its sentence stands where a pick's options would
    let place = a.providers[bar].rows.rows.iter().position(|r| r.text == "system tray").expect("the tray row");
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

/// Rule B 10 on every page (cyan, 2026-12-24): landscape draws the frame whether or not the parent's list is at hand,
/// and the large title is the page's own, not its row found in the parent's list. about and undo had no title, the
/// battery no parent list and the firewall no panes at all; the firewall is on network now, its title.
#[test]
fn every_page_in_landscape_has_its_panes_and_its_own_title() {
    let (w, h) = (1920.0, 1080.0);
    for (label, name) in [("about", "about"), ("undo", "undo"), ("bat", "battery"), ("firewall", "network")] {
        let (_, rows) = page_fixtures().into_iter().find(|(l, _)| l == label).unwrap();
        let mut a = page_app(label, &rows, w, h);
        let s = at(&mut a, w, h);
        let shades = panes(&s);
        assert!(
            shades.iter().any(|p| p.0 == 0.0) && shades.iter().any(|p| p.0 == 1480.0),
            "{label}: the left and right panes: {shades:?}"
        );
        assert!(
            words(&s)
                .iter()
                .any(|t| t.0 == name && t.1 > 696.0 && t.1 < 1480.0 && matches!(t.3, Size::Title | Size::Title2 | Size::Title3)),
            "{label}: its name large: {:?}",
            words(&s).into_iter().filter(|t| t.1 > 696.0 && t.2 < 400.0).collect::<Vec<_>>()
        );
    }
    // the battery with its parent at hand: power's list at the left, battery lit in it
    let mut a = bar_page();
    a.view = View::Section(a.providers.iter().position(|p| p.label == "bat").unwrap());
    a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
    let s = at(&mut a, w, h);
    assert!(
        words(&s).iter().any(|t| t.0 == "battery" && t.1 < 696.0 && t.2 > 90.0),
        "battery in power's list"
    );
}

/// Rule B 10 turned (cyan, 2026-12-24): the page, then one shaded pane under a rule in the accent, whatever row is
/// lit; it was flat with a grey rule but for a pick or a look, and the theme had no pane at all.
#[test]
fn turned_every_page_has_one_shaded_pane_under_the_accent_rule() {
    let (w, h) = (1200.0, 1920.0);
    let accent = [0x88, 0xc0, 0xd0];
    for label in ["system", "about", "keyboard", "firewall", "bat", "theme", "bar"] {
        let (_, rows) = page_fixtures().into_iter().find(|(l, _)| l == label).unwrap();
        let mut a = page_app(label, &rows, w, h);
        let s = at(&mut a, w, h);
        let shades = panes(&s);
        assert!(shades.iter().any(|p| p.0 == 640.0 && p.1 == 560.0), "{label}: the shaded pane: {shades:?}");
        assert!(
            fills(&s, accent).iter().any(|f| f.0 == 640.0 && f.2 == 1.0 && f.3 > 800.0),
            "{label}: the accent rule beside it"
        );
    }
}

/// The pictures draw a page among every recorded section, as the box runs them (cyan, 2026-12-24): the bar's settings
/// list held two entries, this page and spark, where the live list holds every settings page under its four groups.
#[test]
fn a_page_drawn_among_every_section_lists_every_settings_page() {
    let (w, h) = (1920.0, 1080.0);
    let mut a = tree_page("bar", w, h);
    let s = at(&mut a, w, h);
    let left: Vec<String> = words(&s).into_iter().filter(|t| t.1 < 696.0 && t.2 > 90.0).map(|t| t.0).collect();
    for name in ["appearance", "theme", "display", "bar", "connect", "devices", "sound", "you", "power"] {
        assert!(left.iter().any(|t| t == name), "{name} in the settings list: {left:?}");
    }
}

/// A long list a pick opens fills the pane it stands in (the owner, 2026-12-24, turned: twelve names and "589 more"
/// over a pane two-thirds empty): in full screen, landscape and turned, its names run down to the list's foot, and "N
/// more" counts only the names past it.
#[test]
fn a_long_list_a_pick_opens_fills_its_pane() {
    const ZONES: &str = "spark-shell://clock/rows/zones";
    let zones: Vec<serde_json::Value> = (0..600)
        .map(|k| {
            serde_json::json!({"id": format!("clock:zone:R{}/C{k:03}", k / 50), "sign": if k == 0 { "check" } else { "blank" },
                "text": format!("city {k:03}"), "also": format!("R{}/C{k:03}", k / 50), "group": format!("region {}", k / 50),
                "columns": ["10:00"], "more": [], "children": null, "back": true,
                "tool": if k == 0 { serde_json::Value::Null } else { serde_json::json!({"name": "time_zone", "arguments": {"zone": format!("{k}")}}) }})
        })
        .collect();
    let zones = spark_dialog::model::rows(&serde_json::json!({"title": "time zone", "rows": zones}).to_string()).unwrap();
    for (w, h) in [(1920.0, 1080.0), (1200.0, 1920.0)] {
        let mut a = bar_page();
        let clock = a.providers.iter().position(|p| p.label == "clock").unwrap();
        a.providers[clock].rows = spark_dialog::model::rows(
            &serde_json::json!({"title": "clock", "rows": [
                {"id": "clock:row:zone", "sign": "opens", "text": "time zone", "children": ZONES, "choice": true, "row_kind": "choice", "columns": ["city 000"]}
            ]})
            .to_string(),
        )
        .unwrap();
        a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST), View::Section(clock)];
        a.view = View::Folder(clock, ZONES.to_string());
        a.folder = Some((clock, ZONES.to_string(), zones.clone()));
        (a.in_list, a.sel, a.list_keys) = (true, 0, true);
        let s = at(&mut a, w, h);
        let ws = words(&s);
        let more = ws.iter().find(|x| x.0.ends_with(" more")).unwrap_or_else(|| panic!("{w}x{h}: no more line"));
        // the list's own names: the column the more line stands in
        let names: Vec<_> = ws.iter().filter(|x| x.0.starts_with("city ") && x.1 == more.1 && x.3 != Size::Lead).collect();
        let last = names.iter().map(|x| x.2).fold(0.0, f64::max);
        let n: usize = more.0.trim_end_matches(" more").parse().unwrap();
        assert_eq!(names.len() + n, 600, "{w}x{h}: {} drawn and {n} more", names.len());
        assert!(more.2 > h - 120.0, "{w}x{h}: the more line at the list's foot, {} of {h}", more.2);
        assert!(
            more.2 - last < 2.0 * 44.0,
            "{w}x{h}: the names run to the foot: the last at {last}, more at {}",
            more.2
        );
        assert!(names.len() > 12, "{w}x{h}: {} names", names.len());
    }
}

#[test]
fn a_pick_of_hundreds_lists_in_its_pane_from_the_one_in_use() {
    // the layout pick (input, 2026-12-24): yours first, then every layout after air alone; 600 values, the one in use
    // deep in a long list when a zone is; the pane draws the options, the value column beside, and counts the rest
    let values: Vec<serde_json::Value> = (0..600)
        .map(|k| {
            let group = if k < 2 { serde_json::Value::Null } else if k < 300 { serde_json::json!("") } else { serde_json::json!(format!("region {}", k / 100)) };
            serde_json::json!({"shown": format!("name {k:03}"), "sent": format!("c{k:03}"), "columns": [format!("c{k:03}")], "group": group,
                "more": if k < 2 { serde_json::json!([{"name": "keyboard_remove", "arguments": {"layout": format!("c{k:03}")}, "said": "remove"}]) } else { serde_json::json!([]) }})
        })
        .collect();
    for (now, first) in [(1usize, "name 000"), (305, "name 300"), (450, "name 450")] {
        let mut a = bar_page();
        let kb = a.providers.iter().position(|p| p.label == "clock").unwrap();
        a.providers[kb].rows = spark_dialog::model::rows(
            &serde_json::json!({"title": "keyboard", "rows": [
                {"id": "keyboard:row:layout", "sign": "blank", "text": "layout", "row_kind": "choice",
                 "step": {"values": values, "at": now, "set": {"name": "keyboard_use", "arguments": {}}, "key": "layout", "kind": "pick"}}
            ]})
            .to_string(),
        )
        .unwrap();
        let step = a.providers[kb].rows.rows[0].step.as_ref().expect("600 values are a pick, not cut at 64");
        assert_eq!(step.values.len(), 600);
        assert_eq!(step.values[0].columns, ["c000"]);
        assert_eq!(step.values[2].group.as_deref(), Some(""));
        assert_eq!(step.values[0].more.len(), 1, "a chosen one carries its remove");
        a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
        a.view = View::Section(kb);
        (a.in_list, a.sel, a.list_keys) = (true, 0, true);
        let s = at(&mut a, 1920.0, 1080.0);
        let ws = words(&s);
        let more = ws.iter().find(|x| x.0.ends_with(" more")).unwrap_or_else(|| panic!("no more line: {ws:?}"));
        let names: Vec<_> = ws.iter().filter(|x| x.0.starts_with("name ") && x.1 > 1400.0).collect();
        let n: usize = more.0.trim_end_matches(" more").parse().unwrap();
        assert_eq!(names.len() + n, 600, "{} drawn and {n} more", names.len());
        assert!(names.iter().any(|x| x.0 == first), "at {now}, from {first}: {:?}", names.first());
        assert!(names.iter().any(|x| x.0 == format!("name {now:03}")), "the one in use is drawn");
        assert!(ws.iter().any(|x| x.0 == "c000" || x.0 == format!("c{now:03}")), "the code beside the name");
    }
}

/// A list a pick of time & language opens, at full screen (the designer, 2026-12-24: the time zone's list stood beside
/// the clock's timers): the level beside it is time & language's own rows, the pick that opened it lit; the time
/// format's, the first day's and the language's lists alike.
#[test]
fn a_list_opened_from_time_and_language_stands_beside_its_rows() {
    const PAGE: &str = "spark-shell://clock/rows/settings";
    let page = spark_dialog::model::rows(&sub_fixture("clock-settings")).unwrap();
    for (w, h) in [(1920.0, 1080.0), (1200.0, 1920.0)] {
        for id in ["clock:row:zone", "clock:row:format", "clock:row:week", "clock:row:language"] {
            let mut a = bar_page();
            let clock = a.providers.iter().position(|p| p.label == "clock").unwrap();
            a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
            a.view = View::Folder(clock, PAGE.to_string());
            a.folder = Some((clock, PAGE.to_string(), page.clone()));
            let at_row = a
                .picks()
                .iter()
                .position(|it| matches!(it, spark_dialog::app::Item::Folder(i) if page.rows[*i].id == id))
                .unwrap_or_else(|| panic!("{id} among {:?}", a.picks()));
            (a.in_list, a.sel, a.list_keys) = (true, at_row, true);
            a.hint_key(spark_dialog::app::HintKey::Enter);
            assert!(
                matches!(&a.view, View::Folder(_, uri) if uri.starts_with(spark_dialog::app::VALUES)),
                "{id}: its list {:?}",
                a.view
            );
            let level = a.parent_level().expect("the level beside the list");
            let rows: Vec<_> = level
                .items
                .iter()
                .filter_map(|it| match it {
                    spark_dialog::app::Item::Parent(i) => Some(page.rows[*i].id.as_str()),
                    _ => None,
                })
                .collect();
            assert_eq!(
                rows,
                page.rows.iter().map(|r| r.id.as_str()).collect::<Vec<_>>(),
                "{w}x{h} {id}: time & language's rows"
            );
            let picks: Vec<_> = level
                .items
                .iter()
                .filter(|it| matches!(it, spark_dialog::app::Item::Parent(i) if !page.rows[*i].muted))
                .collect();
            let lit = level.lit.and_then(|k| picks.get(k)).expect("one lit");
            assert!(
                matches!(lit, spark_dialog::app::Item::Parent(i) if page.rows[*i].id == id),
                "{w}x{h}: {id} lit, not {lit:?}"
            );
            let ws = body(&at(&mut a, w, h), h);
            for name in ["time format", "first day of week"] {
                assert!(ws.iter().any(|x| x.0 == name), "{w}x{h} {id}: {name} beside the list {ws:?}");
            }
        }
    }
}

/// A fact among settings (the designer, 2026-12-24: time & language's automatic time, date and time stood dimmed and
/// small): its name full strength as every setting's, its value at the values' column in their size, muted.
#[test]
fn a_fact_among_settings_says_its_name_full_and_its_value_muted() {
    const PAGE: &str = "spark-shell://clock/rows/settings";
    let page = spark_dialog::model::rows(&sub_fixture("clock-settings")).unwrap();
    for (w, h) in [(600.0, 834.0), (1920.0, 1080.0), (1200.0, 1920.0)] {
        let mut a = bar_page();
        let clock = a.providers.iter().position(|p| p.label == "clock").unwrap();
        a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
        a.view = View::Folder(clock, PAGE.to_string());
        a.folder = Some((clock, PAGE.to_string(), page.clone()));
        (a.in_list, a.sel, a.list_keys) = (true, 0, true);
        let ws = words(&at(&mut a, w, h));
        let zone = ws.iter().find(|x| x.0 == "time zone" && x.3 == Size::Main).expect("the time zone's name");
        let value_x = ws.iter().find(|x| (x.2 - zone.2).abs() < 8.0 && x.1 > zone.1).expect("its value").1;
        for r in page
            .rows
            .iter()
            .filter(|r| r.muted && r.step.is_none() && r.switch.is_none() && !r.columns.is_empty())
        {
            let name = ws
                .iter()
                .find(|x| x.0 == r.text && x.1 == zone.1)
                .unwrap_or_else(|| panic!("{w}x{h}: {}", r.text));
            assert_eq!((name.3, name.4), (Size::Main, [0xd8, 0xde, 0xe9]), "{w}x{h}: {} full strength", r.text);
            let value = ws.iter().find(|x| (x.2 - name.2).abs() < 8.0 && x.1 > name.1).expect("its value");
            assert_eq!(
                (value.1, value.3, value.4),
                (value_x, Size::Main, [174, 181, 194]),
                "{w}x{h}: {}'s value {value:?}",
                r.text
            );
        }
    }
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
    let time_page = spark_dialog::model::rows(&sub_fixture("clock-settings")).unwrap();
    let pad_page = spark_dialog::model::rows(&sub_fixture("bar-pad")).unwrap();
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
            // group one's pages: time & language (its facts), its time zone's list beside its rows, the minimized
            // windows' page with four rows muted
            let clock = a.providers.iter().position(|p| p.label == "clock").unwrap();
            let bar_p = a.providers.iter().position(|p| p.label == "bar").unwrap();
            let time = "spark-shell://clock/rows/settings".to_string();
            let pad = "spark-shell://bar/rows/pad".to_string();
            views.push((View::Folder(clock, time.clone()), vec![View::Home, View::Dest(SETTINGS_DEST)]));
            views.push((View::Folder(clock, format!("{}clock:row:zone", spark_dialog::app::VALUES)), vec![]));
            views.push((
                View::Folder(bar_p, pad.clone()),
                vec![View::Home, View::Dest(SETTINGS_DEST), View::Section(bar_p)],
            ));
            for (view, came_from) in views {
                (a.view, a.came_from) = (view.clone(), came_from);
                if let View::Folder(p, uri) = &view {
                    if uri.starts_with(spark_dialog::app::VALUES) {
                        // the list as Enter on the time zone opens it, from time & language
                        (a.view, a.came_from) = (View::Folder(*p, time.clone()), vec![View::Home, View::Dest(SETTINGS_DEST)]);
                        a.folder = Some((*p, time.clone(), time_page.clone()));
                        let zone = a
                            .picks()
                            .iter()
                            .position(|it| matches!(it, spark_dialog::app::Item::Folder(i) if time_page.rows[*i].id == "clock:row:zone"));
                        (a.in_list, a.sel) = (true, zone.expect("the time zone"));
                        a.hint_key(spark_dialog::app::HintKey::Enter);
                    } else {
                        let rows = if *uri == pad { pad_page.clone() } else { time_page.clone() };
                        a.folder = Some((*p, uri.clone(), rows));
                    }
                }
                // a long list: its first rows and the one in use
                let n = a.picks().len();
                let sels: Vec<usize> = if n > 40 { (0..8).chain([a.sel]).collect() } else { (0..n).collect() };
                for sel in sels {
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
                                    View::Folder(_, uri) => uri.clone(),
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

/// The sound page (group two) at the sizes the icon test walks: with each of its rows lit, in the window, the turned
/// screen and full screen on his three screens, from 6 to 40 points, no title, value or player's name has a letter
/// on a chevron or an icon.
#[test]
fn the_sound_pages_words_stand_clear_of_its_chevrons_and_icons() {
    use spark_dialog::draw::Step;
    let mut screens = vec![(600.0, 834.0), (1200.0, 1920.0)];
    for (pw, ph) in [(1920.0, 1080.0), (1920.0, 1200.0), (2560.0, 1600.0)] {
        for scale in [1.0_f64, 1.25, 1.5, 1.75, 2.0] {
            screens.push(((pw / scale).round(), (ph / scale).round()));
        }
    }
    let mut found = std::collections::BTreeMap::new();
    for points in [6.0, 10.0, 12.0, 13.0, 16.0, 18.0, 40.0] {
        let m = at_points(points);
        for &(w, h) in &screens {
            let mut a = tree_page("output", w, h);
            (a.pane_fits, a.wide, a.wide3) = (scene::splits(&m, w), scene::wide(&m, w), scene::wide3(&m, w));
            a.size = scene::size(&a, &m, w, h);
            for sel in 0..a.picks().len() {
                (a.in_list, a.sel, a.list_keys) = (true, sel, true);
                let s = scene::build(&a, &nord(), &m, w, h, &[]);
                for st in &s.steps {
                    let Step::Sign { x, y, side, .. } = st else { continue };
                    for t in &s.steps {
                        let Step::Text { x: tx, y: ty, text, size, .. } = t else { continue };
                        let adv = face_adv(points, *size);
                        let lead = (text.len() - text.trim_start().len()) as f64 * adv;
                        let (from, to) = (tx + lead, tx + lead + text.trim().chars().count() as f64 * adv);
                        let beside = *ty < y + side && ty + m.ch > *y;
                        if beside && !text.trim().is_empty() && from < x + side && to > *x {
                            found
                                .entry(format!("{w}x{h} at {points} points"))
                                .or_insert_with(|| format!("{:?} from {from} to {to}, a sign {x} to {}", text.trim(), x + side));
                        }
                    }
                }
            }
        }
    }
    assert!(found.is_empty(), "words on a chevron or an icon: {found:#?}");
}
