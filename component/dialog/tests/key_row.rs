//! The key row's four places (#a6-home-redesign, lines 096 to 099, 101 and 149): Esc, Enter, the arrows, actions, each
//! at its own quarter of the row on every page, a key the lit row does not take dimmed in its place.
mod common;
use common::*;
use spark_dialog::app::HintKey;
use spark_dialog::key_row::{Places, Slot};
use spark_dialog::scene::Target;

/// The words the key row draws on its first line: the line of Esc's chip, the lowest one.
fn key_words(s: &spark_dialog::scene::Scene) -> Vec<(String, f64, f64, [u8; 3])> {
    let all = words(s);
    let line = all.iter().filter(|w| w.0 == "Esc").map(|w| w.2).fold(f64::MIN, f64::max);
    all.into_iter().filter(|w| w.2 == line).map(|w| (w.0, w.1, w.2, w.4)).collect()
}

#[test]
fn the_key_strip_starts_at_the_margin_and_stays_in_order() {
    for (label, rows) in page_fixtures() {
        for (w, h) in PAGE_SIZES {
            let s = page_scene(&label, &rows, w, h);
            let keys = key_words(&s);
            let esc = keys
                .iter()
                .find(|k| k.0 == "Esc")
                .unwrap_or_else(|| panic!("{label} {w}x{h}: no Esc in {keys:?}"));
            let f9 = keys
                .iter()
                .find(|k| k.0 == "F9")
                .unwrap_or_else(|| panic!("{label} {w}x{h}: no F9 in {keys:?}"));
            // One band across every page, including note, clock and preview shortcuts.
            let band = s.hits.iter().rev().find(|hit| hit.target == Target::Key(HintKey::Escape)).expect("Esc");
            assert_eq!(band.y + band.h, h);
            for hit in s.hits.iter().filter(|hit| hit.y >= h - 48.) {
                if matches!(hit.target, Target::Key(_)) {
                    assert_eq!((hit.y, hit.h), (band.y, band.h), "{label} {w}x{h} {hit:?}");
                    assert!(hit.x >= 0. && hit.x + hit.w <= w, "{label} {w}x{h} {hit:?}");
                }
            }
            let inset = keys.iter().map(|k| k.1).fold(f64::MAX, f64::min);
            let room = w - 2.0 * inset;
            assert!(esc.1 < inset + room / 4.0 && esc.1 < f9.1 && f9.1 < w - inset);
            assert!(keys.windows(2).all(|k| k[0].1 < k[1].1));
            if room > 850.0 {
                assert!(f9.1 < inset + room * 0.75, "{label} {keys:?}");
            }
        }
    }
}

#[test]
fn each_place_is_a_target_the_bands_height() {
    let (label, rows) = page_fixtures().into_iter().find(|(l, _)| l == "bar").expect("the bar's page");
    let s = page_scene(&label, &rows, 600.0, 834.0);
    let keys = key_words(&s);
    let esc = keys.iter().find(|k| k.0 == "Esc").expect("Esc");
    let hit = s.hit(esc.1 + 2.0, esc.2 - 12.0).cloned();
    assert_eq!(hit, Some(Target::Key(HintKey::Escape)), "a tap above the chip, in the band, is Esc");
    let hit = s.hit(esc.1 + 2.0, esc.2 + 26.0).cloned();
    assert_eq!(hit, Some(Target::Key(HintKey::Escape)), "and under it");
}

#[test]
fn a_key_the_row_does_not_take_keeps_its_place_dimmed() {
    let group = |w: &str, k: HintKey| vec![(format!("{w} "), false, vec![]), (w.to_string(), true, vec![k])];
    let label = |k: HintKey| format!("{k:?}");
    let p = Places::of(
        vec![group("back", HintKey::Escape), group("change", HintKey::Left)],
        label,
        |s| s != Slot::Third,
        None,
    );
    assert!(p.esc.live && !p.third.live, "{p:?}");
    assert!(
        !p.enter.live && p.enter.word.is_empty(),
        "Enter with nothing to do: its chip alone, dimmed: {p:?}"
    );
    assert!(!p.actions.live && p.actions.word == "actions", "{p:?}");
}

/// A page's fixture with the row `text` lit, as a key lights it.
fn lit(label: &str, text: &str) -> spark_dialog::app::App {
    let (label, rows) = match label {
        "bar-pad" => ("bar", pad_page(false)),
        _ => (label, page_fixtures().into_iter().find(|(l, _)| l == label).expect("the page").1),
    };
    let mut a = page_app(label, &rows, 600.0, 834.0);
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(0, r) if a.providers[0].rows.rows[*r].text == text))
        .unwrap_or_else(|| panic!("{label}: {text} among {:?}", a.picks()));
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    a
}

/// "change" is live on every row the arrows change (line 097): an amount and a look. A pick and a switch take no
/// arrow: Enter opens the list or turns the switch.
#[test]
fn change_is_live_on_every_row_the_arrows_change() {
    for (label, text) in [
        ("bar", "size"),
        ("bar-pad", "width"),
        ("keyboard", "repeat delay"),
        ("mouse", "speed"),
        ("touchpad", "scroll speed"),
    ] {
        let a = lit(label, text);
        let p = a.key_places(1).expect("the four places");
        assert!(p.third.live, "{label} {text}: {:?}", p.third);
        assert_eq!(p.third.actions, [HintKey::Left, HintKey::Right], "{label} {text}");
    }
    let a = lit("firewall", "add a rule");
    assert!(!a.key_places(1).unwrap().third.live, "a row that asks for words takes no arrow");
}

/// A pick of words (rule B 3 and 5): Enter says open and opens its values as a list, a check on the one in use, lit,
/// each other one its own tool and the one in use none (the bar's place); a look (the bar's size) does not open.
#[test]
fn enter_opens_a_pick_as_a_list_and_a_look_stays() {
    let mut a = lit("bar", "place");
    let p = a.key_places(1).expect("the four places");
    assert!(p.enter.live && p.enter.word == "open", "{:?}", p.enter);
    assert!(p.third.key.is_empty(), "a pick has one key, Enter: no change chip {:?}", p.third);
    a.hint_key(HintKey::Enter);
    let rows = &a.folder.as_ref().expect("the list").2.rows;
    let got: Vec<(&str, &str, Option<&str>)> = rows
        .iter()
        .map(|r| (r.text.as_str(), r.sign.as_str(), r.tool.as_ref().map(|t| t.name.as_str())))
        .collect();
    assert_eq!(
        got,
        [
            ("top", "check", None),
            ("bottom", "blank", Some("bar_bottom")),
            ("left", "blank", Some("bar_left")),
            ("right", "blank", Some("bar_right")),
            ("hidden", "blank", Some("bar_off"))
        ]
    );
    // drawn as bar-opened-en.png: the path ends on the pick's name, the one in use lit, checked and bold
    let s = frame(&mut a, 600.0, 834.0);
    let ws = words(&s);
    let path: Vec<&str> = ws.iter().filter(|w| w.2 > 60.0 && w.2 < 96.0).map(|w| w.0.as_str()).collect();
    assert_eq!(path.last(), Some(&"place"), "{path:?}");
    let top = ws.iter().find(|w| w.0 == "top").expect("top");
    assert!(
        ws.iter().any(|w| w.0 == "\u{2713}" && w.2 == top.2 && w.1 < top.1),
        "the check on the one in use"
    );
    assert!(
        fills(&s, LIT).iter().any(|f| f.1 <= top.2 && top.2 < f.1 + f.3 && f.2 > 500.0),
        "the one in use lit"
    );
    assert!(
        top.3 == spark_dialog::draw::Size::Main
            && s.steps
                .iter()
                .any(|st| matches!(st, spark_dialog::draw::Step::Text { text, bold: true, .. } if text == "top")),
        "and bold"
    );
    let order: Vec<&str> = ws
        .iter()
        .filter(|w| ["top", "bottom", "hidden"].contains(&w.0.as_str()))
        .map(|w| w.0.as_str())
        .collect();
    assert_eq!(order, ["top", "bottom", "hidden"]);
    let p = a.key_places(1).expect("the four places");
    // the drawing's key bar says "use Enter"; line 099 retired "use" for "choose" in a list (cyan, v0.231), kept here
    assert!(p.enter.live && p.enter.word == "choose", "{:?}", p.enter);
    // Enter on the one in use calls nothing and closes the list
    a.hint_key(HintKey::Enter);
    assert!(
        a.folder.as_ref().is_none_or(|f| !f.1.starts_with(spark_dialog::app::VALUES)),
        "the list closed: {:?}",
        a.view
    );
    // a call here has no server, so it would say the part that does it stopped (scene.rs)
    assert!(a.reply.is_none() && a.mode == spark_dialog::app::Mode::Normal, "no call: {:?}", a.reply);
    let a = lit("bar", "size");
    assert!(!a.key_places(1).unwrap().enter.live, "a look does not open");
}

/// Enter is named on a switch, which it turns over (line 099).
#[test]
fn enter_is_named_on_a_switch() {
    for (label, text) in [("bat", "warning"), ("firewall", "firewall"), ("bar", "motion")] {
        let a = lit(label, text);
        let on = a.providers[0].rows.rows.iter().find(|r| r.text == text).unwrap().switch.as_ref().unwrap().on;
        let want = if on { "turn off" } else { "turn on" };
        let p = a.key_places(1).expect("the four places");
        assert!(p.enter.live && p.enter.word == want, "{label} {text}: {:?}", p.enter);
    }
}

#[test]
fn enter_says_open_where_a_row_opens_and_a_sentence_goes_to_the_path_line() {
    let group = |w: &str, k: HintKey| vec![(format!("{w} "), false, vec![]), ("k".to_string(), true, vec![k])];
    let label = |k: HintKey| format!("{k:?}");
    let p = Places::of(
        vec![
            vec![("Pick a file (.png)".to_string(), false, vec![])],
            group("Explore", HintKey::Enter),
            group("New", HintKey::New),
        ],
        label,
        |_| true,
        None,
    );
    assert_eq!(p.enter.word, "open", "explore, details, view and use go (line 099)");
    assert_eq!(p.status.as_deref(), Some("Pick a file (.png)"), "the key row holds keys only (line 101)");
    assert_eq!(p.more.len(), 1, "a key no place holds waits beside them: {p:?}");
}

/// After a jump to settings, Esc's word that does not fit its quarter is "back": never a cut word, never a bare Esc
/// (#393, a 600 px window at 16 points).
#[test]
fn esc_says_back_where_back_to_a_page_does_not_fit() {
    use spark_dialog::app::{View, SETTINGS_DEST};
    use spark_dialog::scene;
    let m = at_points(16.0);
    let (w, h) = (600.0, 834.0);
    let rows = std::fs::read_to_string(format!("{PAGES}/system.json")).unwrap();
    let mut a = page_app("system", &rows, w, h);
    a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
    a.pane_fits = scene::splits(&m, w);
    a.wide = scene::wide(&m, w);
    a.wide3 = scene::wide3(&m, w);
    a.size = scene::size(&a, &m, w, h);
    assert_eq!(a.hint()[0].0.trim(), "back to settings", "a jump");
    let keys = key_words(&scene::build(&a, &nord(), &m, w, h, &[]));
    let esc = keys.iter().find(|k| k.0 == "Esc").expect("Esc's chip").1;
    let word: Vec<_> = keys.iter().filter(|k| k.1 < esc).map(|k| k.0.as_str()).collect();
    assert!(word.is_empty() || word == ["back"], "Esc's word: {keys:?}");
}

/// In the narrowest window at 16 points, MIN_WIDTH cells, Esc says "back" or, where even that does not fit its
/// quarter, nothing; no key row word runs into the next (yellow, #393).
#[test]
fn at_the_narrowest_width_esc_keeps_back_only_where_it_fits() {
    use spark_dialog::app::{View, MIN_WIDTH, SETTINGS_DEST};
    use spark_dialog::scene;
    let m = at_points(16.0);
    let (w, h) = (MIN_WIDTH as f64 * m.cw, 834.0);
    let rows = std::fs::read_to_string(format!("{PAGES}/system.json")).unwrap();
    let mut a = page_app("system", &rows, w, h);
    a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
    a.pane_fits = scene::splits(&m, w);
    a.wide = scene::wide(&m, w);
    a.wide3 = scene::wide3(&m, w);
    a.size = scene::size(&a, &m, w, h);
    let mut keys = key_words(&scene::build(&a, &nord(), &m, w, h, &[]));
    keys.sort_by(|x, y| x.1.total_cmp(&y.1));
    let esc = keys.iter().find(|k| k.0 == "Esc").expect("Esc's chip").1;
    let word: Vec<_> = keys.iter().filter(|k| k.1 < esc).map(|k| k.0.as_str()).collect();
    assert!(word.is_empty() || word == ["back"], "Esc's word: {keys:?}");
    for pair in keys.windows(2) {
        let end = pair[0].1 + pair[0].0.chars().count() as f64 * m.sw;
        assert!(end <= pair[1].1, "{w}: {:?} runs into {:?}", pair[0].0, pair[1].0);
    }
}

/// Every recorded section as a running provider, sized for `w` by `h` as main.rs has it.
fn tree(w: f64, h: f64) -> spark_dialog::app::App {
    use spark_dialog::app::{App, Config, Provider};
    use spark_dialog::scene;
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
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    a.size = scene::size(&a, &M, w, h);
    a
}

/// Enter's place on each lit row, each page's own rows and the dialog's: (page, row, word, live). A row Enter opens a
/// page from adds a line whose word starts "opens: ".
fn enter_on_every_row() -> Vec<(String, String, String, bool)> {
    use spark_dialog::app::{Item, View, SETTINGS_DEST};
    let mut out = vec![];
    let mut walk = |a: &mut spark_dialog::app::App, page: &str| {
        for n in 0..a.picks().len() {
            (a.in_list, a.sel, a.list_keys) = (true, n, true);
            let it = a.picks()[n].clone();
            if !a.pickable_item(&it) {
                continue;
            }
            let name = match &it {
                Item::Row(p, r) => a.providers[*p].rows.rows[*r].text.clone(),
                other => format!("{other:?}"),
            };
            let enter = a.key_places(1).unwrap().enter;
            if a.enter_opens(&it) {
                out.push((page.to_string(), name.clone(), format!("opens: {}", enter.word), enter.live));
            }
            out.push((page.to_string(), name, enter.word, enter.live));
        }
    };
    for (label, rows) in page_fixtures() {
        walk(&mut page_app(&label, &rows, 600.0, 834.0), &label);
    }
    let mut a = tree(600.0, 834.0);
    a.view = View::Dest(SETTINGS_DEST);
    a.came_from = vec![View::Home];
    walk(&mut a, "settings");
    a.view = View::Connections;
    a.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
    walk(&mut a, "spark");
    out
}

/// Line 099: Enter is named on every row that takes it, the dialog's own rows too (cyan, v0.231: the settings list
/// with "bar" lit, spark's "spark, this computer").
#[test]
fn enter_is_named_on_every_row_that_opens() {
    let dim: Vec<_> = enter_on_every_row()
        .into_iter()
        .filter(|(_, _, w, live)| w.starts_with("opens: ") && (!live || !["opens: open", "opens: choose"].contains(&w.as_str())))
        .collect();
    assert!(dim.is_empty(), "rows that open with Enter dim or not \"open\": {dim:#?}");
}

/// Line 099: "use", "explore", "details" and "view" go from Enter; an action says its own verb, a pick "open" as it
/// opens its list (rule B 3), the project's link "open" (cyan, v0.231).
#[test]
fn enter_says_the_rows_own_verb() {
    let all = enter_on_every_row();
    let gone: Vec<_> = all
        .iter()
        .filter(|(_, _, w, _)| ["use", "explore", "details", "view"].contains(&w.as_str()))
        .collect();
    assert!(gone.is_empty(), "Enter's words that go: {gone:#?}");
    for (page, row, word) in [
        ("clock", "new timer", "start"),
        ("clock", "stopwatch", "start"),
        ("keyboard", "layout", "opens: open"),
        ("about", "project", "open"),
        ("reminders", "new reminder", "add"),
    ] {
        let found = all
            .iter()
            .find(|(p, r, ..)| p == page && r == row)
            .unwrap_or_else(|| panic!("no {page} / {row}"));
        assert_eq!((found.2.as_str(), found.3), (word, true), "{page} / {row}");
    }
}

/// The words drawn just left of each Enter chip: the key row's place and the actions column's line.
fn words_before_enter(s: &spark_dialog::scene::Scene) -> Vec<String> {
    let all = words(s);
    all.iter()
        .filter(|w| w.0 == "Enter")
        .filter_map(|e| {
            all.iter()
                .filter(|w| (w.2 - e.2).abs() < 6.0 && w.1 < e.1 && !w.0.trim().is_empty())
                .max_by(|a, b| a.1.total_cmp(&b.1))
                .map(|w| w.0.clone())
        })
        .collect()
}

/// One key, one word on one screen (cyan, v0.231): the actions column says Enter's word as the key row does, on every
/// page at 1920 and in the gallery ("explore" beside "open").
#[test]
fn the_actions_column_says_the_key_rows_word_for_enter() {
    use spark_dialog::app::{App, Config, Provider, View};
    use spark_dialog::scene;
    let (w, h) = (1920.0, 1080.0);
    let check = |a: &App, page: &str| {
        let s = scene::build(a, &nord(), &M, w, h, &[]);
        let said = words_before_enter(&s);
        let first = said.first().cloned();
        assert!(said.iter().all(|x| Some(x) == first.as_ref()), "{page}: Enter's words on one screen {said:?}");
    };
    for (label, rows) in page_fixtures() {
        let mut a = page_app(&label, &rows, w, h);
        for n in 0..a.picks().len().min(8) {
            (a.in_list, a.sel, a.list_keys) = (true, n, true);
            check(&a, &format!("{label} row {n}"));
        }
    }
    let gallery = "spark-shell://theme/rows/gallery";
    let work = |name: &str| {
        serde_json::json!({"id": format!("theme:entry:{name}"), "text": name, "sign": "opens", "children": format!("{gallery}/{name}"),
            "page": format!("spark-shell://theme/preview/{name}"), "chip": ["#2e3440", "#d8dee9", "#88c0d0"]})
    };
    let rows = serde_json::json!({"title": "The Gallery", "rows": [work("nord"), work("harbor")]});
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("theme");
    p.ready = true;
    a.providers = vec![p];
    a.view = View::Folder(0, gallery.into());
    a.came_from = vec![View::Home];
    a.folder = Some((0, gallery.into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    (a.pixels, a.window_focused, a.framed) = (true, true, true);
    (a.in_list, a.sel, a.list_keys) = (true, 0, true);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    a.size = scene::size(&a, &M, w, h);
    check(&a, "the gallery");
    let s = scene::build(&a, &nord(), &M, w, h, &[]);
    assert!(!words(&s).iter().any(|x| x.0 == "explore"), "{:?}", words_before_enter(&s));
}

#[test]
fn every_chip_on_the_strip_says_its_word_on_every_page() {
    // a shortcut that cannot keep its word leaves the strip whole and stays in Actions (v0.235.1's notes: "[Space] [F7]")
    for (label, rows) in page_fixtures() {
        for w in (400..=1400).step_by(40) {
            let (w, h) = (w as f64, 834.0);
            let mut a = page_app(&label, &rows, w, h);
            let n = a.picks().len();
            for sel in 0..n.min(6) {
                (a.in_list, a.sel, a.list_keys) = (true, sel, true);
                let s = spark_dialog::scene::build(&a, &nord(), &M, w, h, &[]);
                // a shortcut joins only once the four places have their words; with none on the strip, Esc, Enter and
                // F9 stay with their chip alone where their word does not fit its quarter (#393)
                let places = a.key_places(1).expect("the key row");
                let own = [places.esc.key, places.enter.key, places.actions.key];
                let shortcut = strip_has_shortcut(&a, &s);
                let bare: Vec<String> = chips_without_words(&a, &s).into_iter().filter(|k| shortcut || !own.contains(k)).collect();
                assert_eq!(bare, Vec::<String>::new(), "{label} row {sel} at {w}px, a shortcut on the strip: {shortcut}");
            }
        }
    }
}

/// The bar's page as its provider sends it (designer C and D, 2026-12-23): a module is a pick of the provider's own
/// words, two values or four; a move only where the wire says movable, so the last group's take no Ctrl+Up or
/// Ctrl+Down; F9 only where the module has a move or a page, dim on one with neither.
#[test]
fn a_module_is_a_pick_and_moves_and_acts_only_where_the_wire_says() {
    use spark_dialog::display::screens::Side;
    let a = lit("bar", "volume");
    let p = a.key_places(1).expect("the four places");
    assert!(p.enter.live && p.enter.word == "open" && p.third.key.is_empty(), "{:?} {:?}", p.enter, p.third);
    let a2 = lit("bar", "wired network");
    let row = &a2.providers[0].rows.rows.iter().find(|r| r.text == "wired network").unwrap().clone();
    let shown: Vec<_> = row.step.as_ref().unwrap().values.iter().map(|v| v.shown.as_str()).collect();
    assert_eq!(shown, ["hidden", "shown"], "two values, the words the provider sends");
    // a module of the status moves; one of the last group does not, and Ctrl+Up asks for nothing there
    let mut a = lit("bar", "volume");
    a.hint_key(HintKey::Place(Side::Above));
    // (the recorded page has no tools, so the move asked for is refused: proof it was asked)
    assert!(format!("{:?}", a.reply).contains("this is not offered here now"), "volume moves: {:?}", a.reply);
    let mut a = lit("bar", "time");
    a.hint_key(HintKey::Place(Side::Above));
    a.hint_key(HintKey::Place(Side::Below));
    assert!(
        format!("{:?}", a.reply).contains("nothing to move here") && a.running.is_none() && a.queue.is_empty(),
        "the time does not move: {:?}",
        a.reply
    );
    // F9: the time has its page; the on-screen keyboard has neither a move nor a page, so F9 is dim there
    assert!(lit("bar", "time").key_places(1).unwrap().actions.live, "the time's settings");
    assert!(!lit("bar", "on-screen keyboard").key_places(1).unwrap().actions.live, "nothing on F9");
}

/// The value in use is on its row and in its opened list even off the stops (designer C 3): the minimized windows set
/// free after a drag, and a width, a width at a side and a height of their own (172, 183 and 64 px).
#[test]
fn the_value_in_use_shows_and_is_in_the_list_off_the_stops() {
    for (text, value) in [("width", "172 px"), ("width at a side", "183 px"), ("height", "64 px")] {
        let a = lit("bar-pad", text);
        let row = a.providers[0].rows.rows.iter().find(|r| r.text == text).unwrap();
        let st = row.step.as_ref().unwrap();
        assert_eq!(st.values[st.at].shown, value, "{text}");
        let s = frame(&mut lit("bar-pad", text), 600.0, 834.0);
        assert!(words(&s).iter().any(|w| w.0 == value), "{text}: {value} drawn");
    }
    // the place: free is the one in use; the opened list has it, checked
    let mut a = lit("bar-pad", "place");
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(0, r) if a.providers[0].rows.rows[*r].id == "bar:row:pad-place"))
        .unwrap();
    a.sel = at;
    let s = frame(&mut a, 600.0, 834.0);
    assert!(words(&s).iter().any(|w| w.0 == "free"), "free on the row");
    a.hint_key(HintKey::Enter);
    let rows = &a.folder.as_ref().expect("the list").2.rows;
    assert!(
        rows.iter().any(|r| r.text == "free" && r.sign == "check"),
        "{:?}",
        rows.iter().map(|r| (&r.text, &r.sign)).collect::<Vec<_>>()
    );
}

/// The lit row of a sheet's page, by its words.
fn lit_sheet(json: &str, text: &str) -> spark_dialog::app::App {
    let mut a = page_app("settings", json, 600.0, 834.0);
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(0, r) if a.providers[0].rows.rows[*r].text == text))
        .unwrap_or_else(|| panic!("{text} among {:?}", a.picks()));
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    a
}

/// What the theme gives is a value of its own on a look (the designer, 2026-12-24): the first sample, in the theme's
/// own glyphs or face, captioned "the theme's". The transparency is a plain scale of amounts: its gauge stands at the
/// theme's own amount, and the way back to the theme is the row's action, as the text size has it.
#[test]
fn the_theme_value_is_the_first_sample_or_stop() {
    // the font as the provider sends it, the theme's face first, each face measured as the window measures it
    let font = serde_json::json!({"title": "t", "rows": [{"id": "theme:row:font", "sign": "blank", "text": "font", "row_kind": "choice",
        "step": {"values": [{"shown": "the theme's", "sent": "theme", "face": "Monaspace Argon"}, {"shown": "neon", "sent": "neon", "face": "Monaspace Neon"},
            {"shown": "argon", "sent": "argon", "face": "Monaspace Argon"}, {"shown": "xenon", "sent": "xenon", "face": "Monaspace Xenon"}],
            "at": 0, "set": {"name": "theme_face", "arguments": {}}, "key": "to", "words": ["back", "next"], "kind": "look", "look": "face"}}]});
    let mut fa = lit_sheet(&font.to_string(), "font");
    for f in ["Monaspace Neon", "Monaspace Argon", "Monaspace Xenon"] {
        fa.faces.insert(f.to_string(), Some(41.0));
    }
    for (text, mut a) in [("icon set", lit_sheet(include_str!("sheet/pick.json"), "icon set")), ("font", fa)] {
        let row = a.providers[0].rows.rows.iter().find(|r| r.text == text).unwrap().clone();
        let st = row.step.as_ref().unwrap();
        assert_eq!((st.values[0].shown.as_str(), st.values[0].sent.as_str()), ("the theme's", "theme"), "{text}");
        assert_eq!(
            st.values[0].specimen,
            st.values[if text == "font" { 2 } else { 1 }].specimen,
            "{text}: drawn in what the theme gives"
        );
        let s = frame(&mut a, 600.0, 834.0);
        picture(&a, 600.0, 834.0, &format!("theme-value-{}", text.replace(' ', "-")));
        let name = words(&s).into_iter().find(|w| w.0 == text).unwrap();
        let cap = words(&s)
            .into_iter()
            .find(|w| w.0 == "the theme's" && w.3 == spark_dialog::draw::Size::Small && w.2 > name.2 && w.2 < name.2 + 120.0)
            .unwrap_or_else(|| panic!("{text}: its caption"));
        assert!(
            cap.1 == 248.0 && cap.2 > name.2,
            "{text}: the first sample at the stop, its caption under it: {cap:?}"
        );
    }
    let mut a = lit_sheet(include_str!("sheet/amount.json"), "transparency");
    let s = frame(&mut a, 600.0, 834.0);
    picture(&a, 600.0, 834.0, "theme-value-transparency");
    let ws = words(&s);
    let row = ws.iter().find(|w| w.0 == "transparency").expect("the row").2;
    let on_row: Vec<_> = ws.iter().filter(|w| (w.2 - row).abs() < 8.0).map(|w| w.0.as_str()).collect();
    assert!(
        !on_row.contains(&"the theme's") && on_row.contains(&"5%"),
        "a plain scale at the theme's 5%: {on_row:?}"
    );
}

/// While a row follows the theme, what the theme gives is its sentence, never words on the row (rule 5): said once
/// when it is lit, in the foot in the window and in the pane in full screen, and not at all when another row is lit.
/// The transparency's gauge stands at the theme's own amount, that amount its value.
#[test]
fn what_the_theme_gives_is_the_lit_rows_sentence() {
    for (sheet, id, said) in [
        (include_str!("sheet/pick.json"), "bar:row:show", "the theme gives icons"),
        (include_str!("sheet/pick.json"), "home:row:show", "the theme gives icons"),
        (include_str!("sheet/pick.json"), "theme:row:icon-set", "the theme gives stone"),
        (include_str!("sheet/amount.json"), "theme:row:transparency", "the theme gives 5%"),
    ] {
        let other = serde_json::from_str::<serde_json::Value>(sheet).unwrap()["rows"]
            .as_array()
            .unwrap()
            .iter()
            .map(|r| r["id"].as_str().unwrap().to_string())
            .find(|r| r != id && !r.contains(":row:show"))
            .unwrap();
        for (w, h, pane) in [(600.0, 834.0, None), (1920.0, 1080.0, Some(1480.0))] {
            let count = |s: &spark_dialog::scene::Scene| words(s).iter().filter(|x| x.0.contains(said)).count();
            let s = frame(&mut lit_id(sheet, &other, w, h), w, h);
            assert_eq!(count(&s), 0, "{id} {w}x{h}: not said while {other} is lit");
            let s = frame(&mut lit_id(sheet, id, w, h), w, h);
            let ws = words(&s);
            let at: Vec<_> = ws.iter().filter(|x| x.0.contains(said)).collect();
            assert_eq!(at.len(), 1, "{id} {w}x{h}: said once when lit: {at:?}");
            match pane {
                Some(x) => assert!(at[0].1 >= x, "{id} {w}x{h}: in the pane: {at:?}"),
                None => assert!(at[0].2 > h - 120.0, "{id} {w}x{h}: in the foot: {at:?}"),
            }
        }
    }
    let s = frame(&mut lit_sheet(include_str!("sheet/amount.json"), "transparency"), 600.0, 834.0);
    let ws = words(&s);
    let row = ws.iter().find(|w| w.0 == "transparency").expect("the row").2;
    let on_row: Vec<_> = ws.iter().filter(|w| (w.2 - row).abs() < 8.0).map(|w| w.0.as_str()).collect();
    assert_eq!(on_row.last(), Some(&"5%"), "the gauge at the theme's 5%, its value: {on_row:?}");
}

/// The value in use in full screen's column stands clear of its check, as a list's names do (the bar's picture drew
/// the check against "top").
#[test]
fn the_check_in_the_actions_column_stands_clear_of_its_value() {
    for (w, h) in [(1920.0, 1080.0), (1200.0, 1920.0)] {
        let s = frame(&mut lit("bar", "place"), w, h);
        let ws = words(&s);
        let check = ws.iter().find(|w| w.0 == "\u{2713}").expect("the check");
        let top = ws.iter().find(|w| w.0 == "top" && w.2 == check.2).expect("top beside the check");
        let ends = check.1 + M.cw;
        assert!(top.1 - ends >= 8.0, "{w}x{h}: the check ends at {ends}, top starts at {}", top.1);
    }
}

/// Rule 4 in full screen: a look does not open, so its pane says its name and its sentence and lists nothing (its
/// sizes read "12 10 12 14 16", the check on the first).
#[test]
fn a_look_of_sizes_lit_in_full_screen_lists_its_sizes() {
    for (w, h, pane) in [(1920.0, 1080.0, 1480.0), (1200.0, 1920.0, 640.0)] {
        let s = frame(&mut lit("home", "text size"), w, h);
        let ws: Vec<_> = words(&s).into_iter().filter(|x| x.1 >= pane).collect();
        // a look of sizes lists them in its pane, as a pick its values (group six, built: home dialog's text size)
        assert!(ws.iter().any(|x| x.0 == "\u{2713}"), "{w}x{h}: the size in use checked: {ws:?}");
        for size in ["auto 12", "10", "12", "14", "16"] {
            assert_eq!(ws.iter().filter(|x| x.0 == size).count(), 1, "{w}x{h}: {size} once: {ws:?}");
        }
        // home's rows have no sentence (group six): the pane says the name and the sizes, nothing more
        assert!(!ws.iter().any(|x| x.0.starts_with("how large the words")), "{w}x{h}: {ws:?}");
    }
}

/// Rule 10: a pick's pane starts as every row's does, its name in the accent and its sentence, then its options; turned,
/// its context line ("bar", a dot, "top") under the name too.
#[test]
fn a_picks_pane_says_its_name_over_its_options() {
    for (w, h, pane) in [(1920.0, 1080.0, 1480.0), (1200.0, 1920.0, 640.0)] {
        let s = frame(&mut lit("bar", "place"), w, h);
        let ws: Vec<_> = words(&s).into_iter().filter(|x| x.1 >= pane && x.2 > 90.0).collect();
        let name = ws
            .iter()
            .find(|x| x.0 == "place" && x.4 == [0x88, 0xc0, 0xd0])
            .unwrap_or_else(|| panic!("{w}x{h}: the name: {ws:?}"));
        // the place list has no line at its foot or above it (2026-12-24): the name, then the options
        assert!(!ws.iter().any(|x| x.0.starts_with("hidden: Super+Space")), "{w}x{h}: no sentence: {ws:?}");
        let top = ws.iter().find(|x| x.0 == "top").unwrap_or_else(|| panic!("{w}x{h}: the options: {ws:?}"));
        assert!(name.2 < top.2, "{w}x{h}: name, options: {ws:?}");
        if w < 1600.0 {
            assert!(ws.iter().any(|x| x.0 == "bar \u{b7} top"), "{w}x{h}: the context line: {ws:?}");
        }
    }
}

/// Rule B 4, the slot line: a look's slot is as wide as its caption and two letters, so a long caption never runs into
/// the next ("the theme's neon", "the theme's stone").
#[test]
fn a_looks_caption_keeps_two_letters_before_the_next() {
    let mut a = lit_sheet(include_str!("sheet/pick.json"), "icon set");
    let s = frame(&mut a, 600.0, 834.0);
    let ws = words(&s);
    let at = ws
        .iter()
        .find(|w| w.0 == "the theme's" && w.3 == spark_dialog::draw::Size::Small)
        .expect("the caption");
    let mut line: Vec<_> = ws
        .iter()
        .filter(|w| w.2 == at.2 && w.3 == spark_dialog::draw::Size::Small && w.1 >= at.1)
        .collect();
    line.sort_by(|a, b| a.1.total_cmp(&b.1));
    for pair in line.windows(2) {
        let end = pair[0].1 + pair[0].0.chars().count() as f64 * M.sw;
        assert!(
            pair[1].1 - end >= 2.0 * M.sw,
            "{:?} ends at {end}, {:?} starts at {}",
            pair[0].0,
            pair[1].0,
            pair[1].1
        );
    }
    assert!(line.len() >= 3, "{line:?}");
}

/// Rule B 1, one stop, one gauge length: a gauge row has no chevron, so its value runs to the row's edge and no gauge
/// gives up a cell for a long value (pt_BR's "very fast", 12 letters, took one off the mouse's speed). Words with
/// accents weigh their letters, never their bytes: it draws in use as the same words without the accent do, and a provider
/// that sends it itself keeps the control (the parser dropped a value past 12 bytes).
#[test]
fn a_gauge_keeps_its_length_beside_a_long_value() {
    let drawn = |fastest: &str| {
        let (_, rows) = page_fixtures().into_iter().find(|(l, _)| l == "mouse").unwrap();
        let mut page: serde_json::Value = serde_json::from_str(&rows).unwrap();
        for r in page["rows"].as_array_mut().unwrap() {
            if r["text"] == "speed" {
                r["step"]["values"][4]["shown"] = fastest.into();
                r["step"]["at"] = 4.into();
            }
        }
        let mut a = page_app("mouse", &page.to_string(), 600.0, 834.0);
        let ws = words(&frame(&mut a, 600.0, 834.0));
        let row = |name: &str| ws.iter().find(|w| w.0 == name).unwrap_or_else(|| panic!("{name}")).2;
        let (speed, scroll) = (row("speed"), row("scroll speed"));
        let value = ws
            .iter()
            .find(|w| w.0 == fastest && (w.2 - speed).abs() < 8.0)
            .unwrap_or_else(|| panic!("{fastest}: no value on the speed row {ws:?}"))
            .1;
        let standard = ws
            .iter()
            .find(|w| w.0 == "standard" && (w.2 - scroll).abs() < 8.0)
            .expect("scroll speed's value")
            .1;
        let cells = ws.iter().filter(|w| (w.2 - speed).abs() < 8.0 && w.1 >= 248.0 && w.1 < value).count();
        (value, standard, cells)
    };
    for (real, plain) in [("muito r\u{e1}pida", "muito rapida"), ("muy r\u{e1}pida", "muy rapida")] {
        let (value, standard, cells) = drawn(real);
        assert_eq!(value, standard, "{real}: the two gauges end at one place");
        assert_eq!(
            (value, cells),
            (drawn(plain).0, drawn(plain).2),
            "{real} draws as {plain}: its stop and its length"
        );
    }
}

/// A pick whose words have accents draws as any other: its value in use at the stop with the chevron, and its list in
/// the full screen pane with the check on that value (the bar's pt_BR words for automatic, number and header).
#[test]
fn a_pick_with_accents_draws_its_value_and_its_list() {
    let (_, rows) = page_fixtures().into_iter().find(|(l, _)| l == "mouse").unwrap();
    let mut page: serde_json::Value = serde_json::from_str(&rows).unwrap();
    for r in page["rows"].as_array_mut().unwrap() {
        if r["text"] == "acceleration" {
            r["step"]["values"] = serde_json::json!([
                {"shown": "autom\u{e1}tica", "sent": "auto"},
                {"shown": "n\u{fa}mero", "sent": "number"},
                {"shown": "cabe\u{e7}alho", "sent": "head"}
            ]);
            r["step"]["at"] = 0.into();
        }
    }
    let mut a = page_app("mouse", &page.to_string(), 1920.0, 1080.0);
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(0, r) if a.providers[0].rows.rows[*r].text == "acceleration"))
        .expect("acceleration");
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    let s = frame(&mut a, 1920.0, 1080.0);
    let ws = words(&s);
    let row = ws.iter().find(|w| w.0 == "acceleration" && w.1 < 1480.0).expect("the row");
    let value = ws
        .iter()
        .find(|w| w.0 == "autom\u{e1}tica" && (w.2 - row.2).abs() < 8.0)
        .unwrap_or_else(|| panic!("the value {ws:?}"));
    assert_eq!(value.1 - row.1, 200.0, "the value at the stop");
    let pane: Vec<_> = ws.iter().filter(|w| w.1 >= 1480.0).collect();
    for word in ["autom\u{e1}tica", "n\u{fa}mero", "cabe\u{e7}alho"] {
        assert!(pane.iter().any(|w| w.0 == word), "{word} in the list: {pane:?}");
    }
    let check = pane.iter().find(|w| w.0 == "\u{2713}").unwrap_or_else(|| panic!("the check {pane:?}"));
    let used = pane.iter().find(|w| w.0 == "autom\u{e1}tica").unwrap();
    assert!((check.2 - used.2).abs() < 8.0, "the check on the value in use");
}

/// A look's caption with accents keeps its slot: two letters before the next caption, counted in letters.
#[test]
fn a_looks_caption_with_accents_keeps_its_slot() {
    let sheet = include_str!("sheet/pick.json").replace(r#""shown": "the theme's""#, r#""shown": "padr\u00e3o do tema""#);
    let mut a = lit_sheet(&sheet, "icon set");
    let ws = words(&frame(&mut a, 600.0, 834.0));
    let at = ws
        .iter()
        .find(|w| w.0 == "padr\u{e3}o do tema" && w.3 == spark_dialog::draw::Size::Small)
        .unwrap_or_else(|| panic!("the caption {ws:?}"));
    let next = ws
        .iter()
        .filter(|w| w.2 == at.2 && w.3 == spark_dialog::draw::Size::Small && w.1 > at.1)
        .min_by(|a, b| a.1.total_cmp(&b.1))
        .expect("the next caption");
    assert!(
        next.1 - (at.1 + 14.0 * M.sw) >= 2.0 * M.sw,
        "{next:?} starts {} after the caption",
        next.1 - at.1
    );
}

/// The minimized windows' page (bar / minimized windows), as the provider sends it with them free; with `muted`, as
/// it sends it with them on the bar: their sizes and header muted, each keeping its control, the reason its sentence.
fn pad_page(muted: bool) -> String {
    let mut page: serde_json::Value = serde_json::from_str(&sub_fixture("bar-pad")).unwrap();
    for r in page["rows"].as_array_mut().unwrap() {
        if muted && ["bar:row:pad-width", "bar:row:pad-side", "bar:row:pad-height", "bar:row:pad-band"].contains(&r["id"].as_str().unwrap_or("")) {
            r["muted"] = true.into();
            r["line"] = "minimized windows are on the bar".into();
        }
    }
    page.to_string()
}

/// The bar's page with the minimized windows' module muted, as it is while they are on the bar.
fn bar_module_muted() -> String {
    let (_, rows) = page_fixtures().into_iter().find(|(l, _)| l == "bar").unwrap();
    let mut page: serde_json::Value = serde_json::from_str(&rows).unwrap();
    for r in page["rows"].as_array_mut().unwrap() {
        if r["id"] == "bar:row:module-pad" {
            r["muted"] = true.into();
            r["line"] = "minimized windows are on the bar".into();
        }
    }
    page.to_string()
}

/// A page's app with the row of `id` lit.
fn lit_id(json: &str, id: &str, w: f64, h: f64) -> spark_dialog::app::App {
    let mut a = page_app("bar", json, w, h);
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(0, r) if a.providers[0].rows.rows[*r].id == id))
        .unwrap_or_else(|| panic!("{id} among the picks"));
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    a
}

/// The words on the row named `name` (the n-th of that name), left of `right`: their text and place.
fn row_words(s: &spark_dialog::scene::Scene, name: &str, n: usize, right: f64) -> Vec<(String, f64, [u8; 3])> {
    let ws = words(s);
    let y = ws
        .iter()
        .filter(|w| w.0 == name && w.1 < right)
        .nth(n)
        .unwrap_or_else(|| panic!("{name} #{n}"))
        .2;
    ws.iter()
        .filter(|w| (w.2 - y).abs() < 8.0 && w.1 < right)
        .map(|w| (w.0.clone(), w.1, w.4))
        .collect()
}

/// Rule B 5: a muted row keeps its control, dimmed, where it stands live: a gauge, a switch and a pick at the same
/// stops, nothing moving and no words in their place; the reason once, in the sentence's place, only when the row is
/// lit; and no key changes it.
#[test]
fn a_muted_row_keeps_its_control_dimmed_and_its_reason_is_its_sentence() {
    let (live, muted) = (pad_page(false), pad_page(true));
    let dim = [174, 181, 194];
    // lit on the place at the top, so none of the muted rows is lit
    let (w, h) = (1920.0, 3000.0);
    let s_live = frame(&mut lit_id(&live, "bar:row:pad-place", w, h), w, h);
    let s_muted = frame(&mut lit_id(&muted, "bar:row:pad-place", w, h), w, h);
    for (name, n) in [("width", 0), ("header", 0), ("height", 0)] {
        let (a, b) = (row_words(&s_live, name, n, 1480.0), row_words(&s_muted, name, n, 1480.0));
        let place = |v: &[(String, f64, [u8; 3])]| v.iter().map(|w| (w.0.clone(), w.1)).collect::<Vec<_>>();
        assert_eq!(place(&a), place(&b), "{name}: the control where it stands live");
        // dimmed: nothing in the accent or the ink, the name and the value muted
        assert!(
            b.len() >= 2 && b.iter().all(|w| w.2 != [0x88, 0xc0, 0xd0] && w.2 != [0xd8, 0xde, 0xe9]),
            "{name}: dimmed {b:?}"
        );
        assert!(
            b.first().is_some_and(|w| w.2 == dim) && b.last().is_some_and(|w| w.2 == dim),
            "{name}: its name and value muted {b:?}"
        );
    }
    // the module's row among the bar's modules: a pick, its value at the stop and dimmed
    let module = |s: &spark_dialog::scene::Scene| {
        let ws = words(s);
        ws.iter()
            .find(|w| w.0 == "minimized count" && w.1 < 1480.0)
            .map(|w| w.2)
            .expect("the module's row")
    };
    let at = |s: &spark_dialog::scene::Scene, y: f64| {
        words(s)
            .into_iter()
            .filter(|w| (w.2 - y).abs() < 8.0 && w.1 < 1480.0)
            .map(|w| (w.0, w.1, w.4))
            .collect::<Vec<_>>()
    };
    let (_, bar_live) = page_fixtures().into_iter().find(|(l, _)| l == "bar").unwrap();
    let b_live = frame(&mut lit_id(&bar_live, "bar:row:place", w, h), w, h);
    let b_muted = frame(&mut lit_id(&bar_module_muted(), "bar:row:place", w, h), w, h);
    let (pl, pm) = (at(&b_live, module(&b_live)), at(&b_muted, module(&b_muted)));
    assert_eq!(
        pl.iter().map(|w| (&w.0, w.1)).collect::<Vec<_>>(),
        pm.iter().map(|w| (&w.0, w.1)).collect::<Vec<_>>(),
        "the module's pick where it stands live"
    );
    assert!(pm.len() >= 2 && pm.iter().all(|w| w.2 == dim), "the module's pick dimmed {pm:?}");
    let reason = |s: &spark_dialog::scene::Scene| words(s).iter().filter(|w| w.0.contains("minimized windows are on the bar")).count();
    assert_eq!(reason(&s_muted), 0, "no reason on a row: {:?}", row_words(&s_muted, "width", 0, 1480.0));
    for (w, h) in [(1920.0, 1080.0), (600.0, 834.0)] {
        let s = frame(&mut lit_id(&muted, "bar:row:pad-width", w, h), w, h);
        let ws = words(&s);
        let said: Vec<_> = ws
            .iter()
            .filter(|x| x.0.contains("minimized windows are on the bar") || x.0.contains("bar."))
            .collect();
        assert_eq!(reason(&s), 1, "{w}x{h}: the reason once when lit: {said:?}");
    }
    // Right and Enter change nothing on a muted gauge, a muted switch and a muted pick, nor Left on the gauge (on a
    // switch and a pick Left goes back a level, as on every row); live, Right does
    let module_muted = bar_module_muted();
    for id in ["bar:row:pad-width", "bar:row:pad-band", "bar:row:module-pad"] {
        let page = if id == "bar:row:module-pad" { &module_muted } else { &muted };
        let mut a = lit_id(page, id, 1920.0, 3000.0);
        let before = words(&frame(&mut a, 1920.0, 3000.0));
        let view = a.view.clone();
        if id == "bar:row:pad-width" {
            a.left();
        }
        a.right();
        a.enter();
        assert_eq!(a.view, view, "{id}: Enter opened nothing");
        assert_eq!(words(&frame(&mut a, 1920.0, 3000.0)), before, "{id}: nothing changed");
    }
    // the key row says so: change dimmed on the muted width, live on the width that acts
    let third = lit_id(&muted, "bar:row:pad-width", 1920.0, 1080.0)
        .key_places(1)
        .expect("the four places")
        .third;
    assert!(!third.live, "change dimmed on a muted row: {third:?}");
    let mut a = lit_id(&live, "bar:row:pad-width", 1920.0, 3000.0);
    assert!(a.key_places(1).expect("the four places").third.live, "change live on the width");
    let before = words(&frame(&mut a, 1920.0, 3000.0));
    a.right();
    assert_ne!(words(&frame(&mut a, 1920.0, 3000.0)), before, "live, Right steps the width");
}

/// Rule B 10: a pick whose list is a page of its own (the theme's gallery) says what Enter does in its pane, as every
/// row that opens a page does: its name, its value, then its open line.
#[test]
fn the_gallerys_pane_has_its_open_line() {
    // turned; the theme's landscape keeps its own pattern
    let mut a = lit("theme", "the gallery");
    let ws: Vec<_> = words(&frame(&mut a, 1200.0, 1920.0))
        .into_iter()
        .filter(|x| x.1 >= 640.0 && x.2 > 90.0)
        .collect();
    let name = ws.iter().find(|x| x.0 == "the gallery").unwrap_or_else(|| panic!("the name {ws:?}"));
    let open = ws.iter().find(|x| x.0 == "open").unwrap_or_else(|| panic!("the open line {ws:?}"));
    assert!(open.2 > name.2, "under its name");
}

/// A sentence that wraps in the pane sets its lines 24 apart, as a wrapped name does (rule B 10).
#[test]
fn a_wrapped_sentence_in_the_pane_keeps_its_lines_24_apart() {
    for (w, h, pane) in [(1920.0, 1080.0, 1480.0), (1200.0, 1920.0, 640.0)] {
        let ws: Vec<_> = words(&frame(&mut lit("display", "idle screen"), w, h))
            .into_iter()
            .filter(|x| x.1 >= pane && x.3 == spark_dialog::draw::Size::Main && x.2 > 90.0)
            .collect();
        let first = ws
            .iter()
            .position(|x| x.0.starts_with("how long the screen"))
            .unwrap_or_else(|| panic!("{w}x{h}: {ws:?}"));
        let next = &ws[first + 1];
        assert!(next.0.ends_with("it."), "{w}x{h}: its second line {ws:?}");
        assert_eq!(next.2 - ws[first].2, 24.0, "{w}x{h}: 24 apart");
    }
}

/// Light the item whose row has `id` among the picks, in the list.
fn light_id(a: &mut spark_dialog::app::App, id: &str) {
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(p, r) if a.providers[*p].rows.rows[*r].id == id))
        .unwrap_or_else(|| panic!("{id} among {:?}", a.picks()));
    (a.in_list, a.sel) = (true, at);
}

/// Rule B 5 with words typed: a muted switch found by its name, on its page or by a search at home, is not turned by
/// Enter, and no call leaves for it; the same switch live sends its call (here no provider runs, so the dialog says
/// it could not be changed: the call left).
#[test]
fn a_muted_switch_found_by_words_is_not_turned() {
    for (rows, turns) in [(pad_page(true), false), (pad_page(false), true)] {
        // on the minimized windows' page, "header" typed
        let mut a = page_app("bar", &rows, 1920.0, 1080.0);
        for c in "header".chars() {
            a.typed(c);
        }
        light_id(&mut a, "bar:row:pad-band");
        a.enter();
        assert_eq!(
            a.reply.is_some(),
            turns,
            "the minimized windows' page, words typed: a call left {}",
            a.reply.is_some()
        );
        // at home, "header" typed: the setting found among every section
        let mut h = tree_page("bar", 1920.0, 1080.0);
        let bar = h.providers.iter().position(|p| p.label == "bar").unwrap();
        h.providers[bar].rows = spark_dialog::model::rows(&rows).unwrap();
        h.view = spark_dialog::app::View::Home;
        h.came_from.clear();
        for c in "header".chars() {
            h.typed(c);
        }
        light_id(&mut h, "bar:row:pad-band");
        let view = h.view.clone();
        h.enter();
        let acted = h.view != view || h.reply.is_some();
        assert_eq!(acted, turns, "a search at home, Enter on header: acted {acted}");
    }
}

/// Every row of a kind on the recorded pages ("pick", "amount" or "look" by its step's kind, or "switch"): the page's
/// name, its rows and the row's id.
fn recorded_picks(kind: &str) -> Vec<(String, String, String)> {
    let is = |r: &serde_json::Value| match kind {
        "switch" => r["switch"].is_object(),
        _ => r["step"].is_object() && r["step"]["kind"].as_str().unwrap_or("amount") == kind,
    };
    let mut all = vec![];
    for (label, rows) in page_fixtures() {
        let v: serde_json::Value = serde_json::from_str(&rows).expect("a page's rows");
        for r in v["rows"].as_array().into_iter().flatten() {
            if is(r) {
                all.push((label.clone(), rows.clone(), r["id"].as_str().unwrap().to_string()));
            }
        }
    }
    all
}

/// A recorded page in the window with the row `id` lit, as a key lights it; none where the row is on a page under the
/// section (the theme's).
fn page_lit(label: &str, rows: &str, id: &str) -> Option<spark_dialog::app::App> {
    let mut a = page_app(label, rows, 600.0, 834.0);
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, spark_dialog::app::Item::Row(p, r) if a.providers[*p].rows.rows[*r].id == id))?;
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    Some(a)
}

/// The value in use on the row `id`.
fn at(a: &spark_dialog::app::App, id: &str) -> usize {
    a.providers[0]
        .rows
        .rows
        .iter()
        .find(|r| r.id == id)
        .and_then(|r| r.step.as_ref())
        .map(|st| st.at)
        .unwrap()
}

/// A pick changes by its list (the owner, 2026-12-24): Left goes back a level, as on every row, and Right opens its
/// list, as Right opens any row with a chevron; neither sends a call (with no provider running, a call would come back
/// said: the reply) nor changes the value.
#[test]
fn a_lit_pick_goes_back_on_left_and_opens_its_list_on_right() {
    let picks = recorded_picks("pick");
    assert!(picks.len() >= 20, "the recorded pages' picks: {}", picks.len());
    let mut back = 0;
    for (label, rows, id) in picks {
        let Some(mut a) = page_lit(&label, &rows, &id) else { continue };
        let (was, view) = (at(&a, &id), a.view.clone());
        a.right();
        assert!(a.reply.is_none(), "{label} {id}: a call left: {:?}", a.reply);
        assert_eq!(
            a.view,
            spark_dialog::app::View::Folder(0, format!("{}{id}", spark_dialog::app::VALUES)),
            "{label} {id}: Right opens its list"
        );
        let Some(mut a) = page_lit(&label, &rows, &id) else { continue };
        let goes = a.can_go_back();
        a.left();
        assert!(a.reply.is_none(), "{label} {id}: a call left: {:?}", a.reply);
        if let Some(now) = at_any(&a, &id) {
            assert_eq!(now, was, "{label} {id}: the value as it was");
        }
        assert_eq!(a.view != view, goes, "{label} {id}: Left goes back a level where there is one");
        back += usize::from(goes);
    }
    assert!(back >= 1, "no pick had a level to go back to");
}

/// The value in use on the row `id`, if the page on screen has it.
fn at_any(a: &spark_dialog::app::App, id: &str) -> Option<usize> {
    a.providers
        .iter()
        .flat_map(|p| p.rows.rows.iter())
        .find(|r| r.id == id)
        .and_then(|r| r.step.as_ref())
        .map(|st| st.at)
}

/// A lit pick: the key row has no "change" chip, Enter says open, and Enter opens its list.
#[test]
fn a_lit_pick_has_no_change_chip_and_enter_opens_its_list() {
    for (label, rows, id) in recorded_picks("pick") {
        let Some(mut a) = page_lit(&label, &rows, &id) else { continue };
        let p = a.key_places(1).expect("the four places");
        assert!(p.third.key.is_empty() && !p.third.live, "{label} {id}: {:?}", p.third);
        assert!(p.enter.live && p.enter.word == "open", "{label} {id}: {:?}", p.enter);
        let drawn = key_words(&frame(&mut a, 600.0, 834.0));
        assert!(!drawn.iter().any(|k| k.0 == "change" || k.0.contains('\u{2190}')), "{label} {id}: {drawn:?}");
        a.hint_key(HintKey::Enter);
        assert_eq!(
            a.view,
            spark_dialog::app::View::Folder(0, format!("{}{id}", spark_dialog::app::VALUES)),
            "{label} {id}: its list"
        );
    }
}

/// An amount, a gauge, keeps the arrows: "change" live on the key row, and Left and Right step it.
#[test]
fn an_amount_steps_with_the_arrows_and_says_change() {
    let amounts = recorded_picks("amount");
    assert!(amounts.len() >= 10, "the recorded pages' amounts: {}", amounts.len());
    for (label, rows, id) in amounts {
        let Some(mut a) = page_lit(&label, &rows, &id) else { continue };
        let p = a.key_places(1).expect("the four places");
        assert!(p.third.live && p.third.word == "change", "{label} {id}: {:?}", p.third);
        assert_eq!(p.third.actions, [HintKey::Left, HintKey::Right], "{label} {id}");
        let drawn = key_words(&frame(&mut a, 600.0, 834.0));
        assert!(drawn.iter().any(|k| k.0 == "change"), "{label} {id}: {drawn:?}");
        // one of the two steps it (an end of its list does nothing): with no provider running, its call comes back said
        a.right();
        a.left();
        assert_eq!(a.keep_lit.as_deref(), Some(id.as_str()), "{label} {id}: the light stays on it");
        assert!(a.reply.is_some(), "{label} {id}: its call left");
    }
}

/// A switch has one key too (the owner, 2026-12-24): Right does nothing on a lit switch, Left goes back a level as on
/// every row, neither sends a call or turns it, the key row has no "change" chip on it, and Enter turns it.
#[test]
fn a_lit_switch_turns_by_enter_alone_and_left_goes_back() {
    let on = |a: &spark_dialog::app::App, id: &str| {
        a.providers[0]
            .rows
            .rows
            .iter()
            .find(|r| r.id == id)
            .and_then(|r| r.switch.as_ref())
            .map(|sw| sw.on)
            .unwrap()
    };
    let mut seen = 0;
    for (label, rows, id) in recorded_picks("switch") {
        let Some(mut a) = page_lit(&label, &rows, &id) else { continue };
        if a.providers[0].rows.rows.iter().any(|r| r.id == id && r.muted) {
            continue;
        }
        seen += 1;
        let p = a.key_places(1).expect("the four places");
        assert!(p.third.key.is_empty() && !p.third.live, "{label} {id}: {:?}", p.third);
        let word = if on(&a, &id) { "turn off" } else { "turn on" };
        assert!(p.enter.live && p.enter.word == word, "{label} {id}: {:?}", p.enter);
        let drawn = key_words(&frame(&mut a, 600.0, 834.0));
        assert!(!drawn.iter().any(|k| k.0 == "change" || k.0.contains('\u{2190}')), "{label} {id}: {drawn:?}");
        let (was, view) = (on(&a, &id), a.view.clone());
        a.right();
        a.hint_key(HintKey::Right);
        assert!(a.reply.is_none() && a.keep_lit.is_none(), "{label} {id}: a call left: {:?}", a.reply);
        assert_eq!((on(&a, &id), &a.view), (was, &view), "{label} {id}: Right changed nothing");
        let Some(mut b) = page_lit(&label, &rows, &id) else { continue };
        let goes = b.can_go_back();
        b.left();
        assert!(b.reply.is_none(), "{label} {id}: a call left: {:?}", b.reply);
        assert_eq!(b.view != view, goes, "{label} {id}: Left goes back a level where there is one");
        // Enter turns it: with no provider running, its call comes back said
        a.hint_key(HintKey::Enter);
        assert!(a.reply.is_some(), "{label} {id}: Enter sent its call");
    }
    assert!(seen >= 10, "the recorded pages' switches: {seen}");
}

/// The minimized windows' page as a person reaches it, Enter on the bar's row (the designer's review of 2026-12-24):
/// with them on the bar, width, width at a side, height and header are dimmed where they stand, at the window and at
/// full screen, and take no Enter and no arrow; the place stays live.
#[test]
fn the_minimized_windows_page_dims_what_the_bar_place_leaves_nothing_to_do() {
    let (_, bar) = page_fixtures().into_iter().find(|(l, _)| l == "bar").unwrap();
    let dim = [174, 181, 194];
    let dim2 = [158, 165, 178];
    // the place's options, in the pane beside the page where it stands
    const OPTIONS: [&str; 6] = ["\u{2713}", "on the bar", "top", "bottom", "left", "right"];
    for (w, h) in [(600.0, 834.0), (1920.0, 1080.0), (1200.0, 1920.0)] {
        let mut a = page_app("bar", &bar, w, h);
        let at = a
            .picks()
            .iter()
            .position(|it| matches!(it, spark_dialog::app::Item::Row(0, r) if a.providers[0].rows.rows[*r].id == "bar:row:pad"))
            .expect("the minimized windows' row");
        (a.in_list, a.sel, a.list_keys) = (true, at, true);
        a.hint_key(HintKey::Enter);
        let uri = match a.view.clone() {
            spark_dialog::app::View::Folder(_, uri) => uri,
            v => panic!("Enter opens their page, not {v:?}"),
        };
        a.folder = Some((0, uri, spark_dialog::model::rows(&pad_page(true)).unwrap()));
        let lit_on = |a: &mut spark_dialog::app::App, id: &str| {
            let at = a
                .picks()
                .iter()
                .position(|it| match it {
                    spark_dialog::app::Item::Folder(i) => a.folder.as_ref().is_some_and(|f| f.2.rows.get(*i).is_some_and(|r| r.id == id)),
                    _ => false,
                })
                .unwrap_or_else(|| panic!("{id} among {:?}", a.picks()));
            (a.in_list, a.sel, a.list_keys) = (true, at, true);
        };
        lit_on(&mut a, "bar:row:pad-place");
        let s = frame(&mut a, w, h);
        let right = if w > 1000.0 { 1480.0 } else { w };
        for name in ["width", "width at a side", "height", "header"] {
            let ws = words(&s);
            let y = ws.iter().find(|x| x.0 == name && x.1 < right).unwrap_or_else(|| panic!("{w}: {name}")).2;
            let row: Vec<_> = ws
                .iter()
                .filter(|x| (x.2 - y).abs() < 8.0 && x.1 < right && !OPTIONS.contains(&x.0.as_str()))
                .map(|x| (x.0.clone(), x.4))
                .collect();
            assert!(row.iter().all(|x| x.1 == dim || x.1 == dim2), "{w}x{h}: {name} dimmed {row:?}");
        }
        let place: Vec<_> = row_words(&s, "place", 0, right);
        assert!(place.iter().any(|x| x.2 != dim), "{w}x{h}: the place live {place:?}");
        for id in ["bar:row:pad-width", "bar:row:pad-band"] {
            lit_on(&mut a, id);
            let p = a.key_places(1).expect("the four places");
            assert!(!p.enter.live && !p.third.live, "{w}x{h}: {id} takes no Enter and no arrow {p:?}");
        }
    }
}

/// The sound page's device (group two): a pick named device under its group, Enter opens its list. There the path
/// says the page and the pick by its group (sound / output . device), and F9 is dimmed: a device has no actions.
#[test]
fn the_device_list_is_named_by_its_group_and_has_no_actions() {
    use spark_dialog::app::Item;
    for (label, group) in [("output", "output"), ("microphone", "microphone")] {
        // the sound page as it runs: every recorded section, so the page holds both devices
        let mut a = common::tree_page(label, 600.0, 834.0);
        let id = format!("{label}:row:device");
        let at = a
            .picks()
            .iter()
            .position(|it| matches!(it, Item::Row(p, r) if a.providers[*p].rows.rows[*r].id == id))
            .expect("the device");
        (a.in_list, a.sel, a.list_keys) = (true, at, true);
        // full screen: the options pane beside the lit device is headed by the same name
        let mut w = common::tree_page(label, 1920.0, 1080.0);
        (w.in_list, w.sel, w.list_keys) = (true, at, true);
        let s = spark_dialog::scene::build(&w, &common::nord(), &common::M, 1920.0, 1080.0, &[]);
        // the heading's group in the accent, the pick's name beside it, as every heading with words after it
        let pane: Vec<String> = s
            .steps
            .iter()
            .filter_map(|st| match st {
                spark_dialog::draw::Step::Text { x, text, .. } if *x > 1400.0 => Some(text.trim().to_string()),
                _ => None,
            })
            .collect();
        assert!(pane.windows(2).any(|w| w == [group, "device"]), "{label}: the pane's heading {pane:?}");
        let p = a.key_places(1).expect("the four places");
        assert!(p.enter.live && p.enter.word == "open", "{label}: {:?}", p.enter);
        assert!(!p.actions.live, "{label}: a pick has no actions {:?}", p.actions);
        a.hint_key(HintKey::Enter);
        assert!(a.folder.is_some(), "{label}: the list");
        let path = a.path().expect("the path");
        assert_eq!(
            (path.parent.as_str(), path.here),
            ("sound", format!("{group}{}device", spark_dialog::ui::SEP)),
            "{label}"
        );
        let p = a.key_places(1).expect("the four places");
        assert!(!p.actions.live, "{label}: on the list F9 is dimmed {:?}", p.actions);
        let s = frame(&mut a, 600.0, 834.0);
        let ws = words(&s);
        let line: Vec<&str> = ws.iter().filter(|w| w.2 > 60.0 && w.2 < 96.0).map(|w| w.0.as_str()).collect();
        assert!(
            line.first() == Some(&"sound") && line.last().is_some_and(|l| l.contains(group) && l.ends_with("device")),
            "{label}: {line:?}"
        );
    }
}

/// A player's row (the sound page's media, group two): Enter says what it does to the player, pause or play; change
/// is live, Left and Right skip; stop is under F9.
#[test]
fn a_players_row_says_pause_or_play_and_skips() {
    let a = lit("media", "Nina Simone - Feeling Good");
    let p = a.key_places(1).expect("the four places");
    assert!(p.enter.live && p.enter.word == "pause", "{:?}", p.enter);
    assert!(p.third.live && p.third.actions == [HintKey::Left, HintKey::Right], "{:?}", p.third);
    assert!(p.actions.live, "{:?}", p.actions);
    let a = lit("media", "A lecture on maps");
    assert_eq!(a.key_places(1).unwrap().enter.word, "play");
}

/// A player's row in the window, at 12 and 16 points: its title takes the width up to the player's name, which ends
/// at the row's end; they never touch (the sound page, group two).
#[test]
fn a_players_title_takes_the_row_up_to_its_name() {
    let found: Vec<String> = [12.0, 16.0].into_iter().flat_map(common::player_rows_hold).collect();
    assert!(found.is_empty(), "{found:#?}");
}
