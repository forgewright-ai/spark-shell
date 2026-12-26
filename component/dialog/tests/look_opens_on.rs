//! What each page of the look group opens on (page-changes, group five): the gallery on the theme in use, your themes
//! on the first theme of yours, a theme's page on apply theme, the theme in use on terminal palette, publish on its one
//! step. The rows are the provider's (tests/look_opens_on, read from a scratch home with nord in use and a theme of
//! yours, evening).
mod common;
use common::*;
use spark_dialog::app::{App, Config, Item, Provider, View};
use spark_dialog::scene;

const OWN: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/look_opens_on");

/// The page at `uri` as it lands: the theme section's folder, its rows the provider's.
fn landed(name: &str, uri: &str) -> App {
    let (w, h) = (600.0, 834.0);
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("theme");
    p.ready = true;
    a.providers.push(p);
    let rows = spark_dialog::model::rows(&std::fs::read_to_string(format!("{OWN}/{name}.json")).unwrap()).unwrap();
    a.view = View::Folder(0, uri.into());
    a.came_from = vec![View::Home];
    a.folder = Some((0, uri.into(), rows));
    a.pixels = true;
    a.window_focused = true;
    a.framed = true;
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    a.size = scene::size(&a, &M, w, h);
    a.folder_opens_on();
    a.rest_light();
    a
}

/// The row lit as the page opens: every page of the look group lights one (group five; v0.172 lit none on a theme's pages).
/// The key row says Enter's word for it, never Enter alone.
fn lit(a: &App) -> String {
    assert!(a.in_list, "a row is lit: {:?}", a.view);
    let said: String = a.hint().iter().map(|(t, _)| t.as_str()).collect::<Vec<_>>().join(" ");
    assert!(
        said.contains("Enter") && !said.trim_start().starts_with("Enter"),
        "an Enter word for the lit row: {said}"
    );
    match a.picks().get(a.sel) {
        Some(Item::Folder(i)) => a.folder.as_ref().unwrap().2.rows[*i].id.clone(),
        Some(Item::Row(p, r)) => a.providers[*p].rows.rows[*r].id.clone(),
        other => panic!("not a row: {other:?}"),
    }
}

#[test]
fn each_page_of_the_look_group_opens_on_its_row() {
    let a = landed("gallery", "spark-shell://theme/rows/gallery");
    assert_eq!(lit(&a), "theme:entry:nord", "the gallery opens on the theme in use, the dot on it");
    let a = landed("your-themes", "spark-shell://theme/rows/yours");
    assert_eq!(lit(&a), "theme:entry:evening", "your themes opens on the first theme of yours");
    let a = landed("a-theme", "spark-shell://theme/rows/gallery/rose-pine");
    assert_eq!(lit(&a), "theme:apply:rose-pine", "a theme's page opens on apply theme");
    let a = landed("a-theme-in-use", "spark-shell://theme/rows/gallery/nord");
    assert_eq!(
        lit(&a),
        "theme:terminal-palette",
        "the theme in use has no apply: its page opens on terminal palette"
    );
    let a = landed("publish", "spark-shell://theme/rows/publish/evening");
    assert_eq!(lit(&a), "theme:publish:go", "publish opens on its one step");
}

#[test]
fn the_theme_root_opens_on_the_gallery_lit() {
    let (w, h) = (600.0, 834.0);
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("theme");
    p.ready = true;
    p.rows = spark_dialog::model::rows(&std::fs::read_to_string(format!("{OWN}/theme.json")).unwrap()).unwrap();
    a.providers.push(p);
    a.view = View::Home;
    a.pixels = true;
    a.window_focused = true;
    a.framed = true;
    a.size = scene::size(&a, &M, w, h);
    a.go(View::Section(0));
    a.rest_light();
    assert_eq!(lit(&a), "theme:gallery:open", "the theme root opens on the gallery, lit");
}

#[test]
fn display_opens_on_its_main_screen_pick() {
    let (w, h) = (600.0, 834.0);
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("display");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &serde_json::json!({"title": "display", "rows": [
            {"id": "display:map", "text": "screens", "group": "screens", "object": true, "move": {"name": "display_position", "arguments": {}},
             "screens": [{"name": "eDP-1", "text": "built-in screen", "x": 0, "y": 0, "w": 1920, "h": 1080, "on": true, "main": true, "children": "spark-shell://display/rows/screen/eDP-1"},
                         {"name": "HDMI-A-1", "text": "Lenovo T24i-30", "x": 1920, "y": 0, "w": 1920, "h": 1080, "on": true, "main": false, "children": "spark-shell://display/rows/screen/HDMI-A-1"}]},
            {"id": "display:main", "text": "main screen", "group": "screens", "row_kind": "choice",
             "step": {"values": [{"shown": "built-in screen", "sent": "eDP-1"}, {"shown": "Lenovo T24i-30", "sent": "HDMI-A-1"}], "at": 0,
                      "set": {"name": "display_main", "arguments": {}}, "key": "screen", "words": ["back", "next"], "kind": "pick"}},
            {"id": "display:screen:eDP-1", "text": "built-in screen", "group": "screens", "sign": "opens", "columns": ["1920x1080"], "children": "spark-shell://display/rows/screen/eDP-1"},
            {"id": "display:screen:HDMI-A-1", "text": "Lenovo T24i-30", "group": "screens", "sign": "opens", "columns": ["1920x1080"], "children": "spark-shell://display/rows/screen/HDMI-A-1"}]})
        .to_string(),
    )
    .unwrap();
    a.providers.push(p);
    a.view = View::Home;
    a.pixels = true;
    a.window_focused = true;
    a.framed = true;
    a.size = scene::size(&a, &M, w, h);
    a.go(View::Section(0));
    let Some(Item::Row(_, r)) = a.picks().get(a.sel).cloned() else {
        panic!("a row")
    };
    assert_eq!(
        a.providers[0].rows.rows[r].id, "display:main",
        "display opens on the main screen, not the picture"
    );
}

#[test]
fn a_page_under_a_page_names_that_page_on_the_path_line() {
    // the gallery's theme lit, Enter: its page under the gallery, where back goes (theme / Rose Pine, main before)
    let mut a = landed("gallery", "spark-shell://theme/rows/gallery");
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Folder(i) if a.folder.as_ref().unwrap().2.rows[*i].id == "theme:entry:rose-pine"))
        .unwrap();
    (a.in_list, a.sel) = (true, at);
    a.hint_key(spark_dialog::app::HintKey::Enter);
    let View::Folder(p, uri) = a.view.clone() else { panic!("{:?}", a.view) };
    let rows = spark_dialog::model::rows(&std::fs::read_to_string(format!("{OWN}/a-theme.json")).unwrap()).unwrap();
    let title = rows.title.clone();
    a.folder = Some((p, uri, rows));
    let path = a.path().expect("a path");
    assert_eq!((path.parent.as_str(), path.here.as_str()), ("the gallery", title.as_str()));
}

#[test]
fn publish_stands_beside_its_themes_rows_with_publish_lit() {
    // full screen's parent list for a page opened from a page of the same section: that page's rows, not the root's
    let mut a = landed("your-theme", "spark-shell://theme/rows/gallery/evening");
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Folder(i) if a.folder.as_ref().unwrap().2.rows[*i].id == "theme:manage:publish"))
        .unwrap();
    (a.in_list, a.sel) = (true, at);
    a.hint_key(spark_dialog::app::HintKey::Enter);
    let View::Folder(p, uri) = a.view.clone() else { panic!("{:?}", a.view) };
    assert_eq!(uri, "spark-shell://theme/rows/publish/evening");
    let rows = spark_dialog::model::rows(&std::fs::read_to_string(format!("{OWN}/publish.json")).unwrap()).unwrap();
    a.folder = Some((p, uri, rows));
    let level = a.parent_level().expect("a parent list");
    let lit = level.lit.expect("a row lit");
    let Some(Item::Parent(i)) = level.items.iter().filter(|it| a.pickable_item(it)).nth(lit) else {
        panic!("a row of the page")
    };
    assert_eq!(a.values_from.as_ref().unwrap().1.rows[*i].id, "theme:manage:publish");
    assert_eq!(a.path().unwrap().parent, "evening");
}

#[test]
fn the_gallery_at_full_screen_shows_the_lit_works_poster() {
    // browsing leaves a window's page whole for the list; full screen has a middle, and it holds the lit work's poster
    let mut a = landed("gallery", "spark-shell://theme/rows/gallery");
    let (w, h) = (1920.0, 1080.0);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    let s = frame(&mut a, w, h);
    let nord: Vec<f64> = words(&s).into_iter().filter(|(t, ..)| t == "Nord").map(|(_, x, ..)| x).collect();
    assert!(nord.iter().any(|x| *x > 700.0), "the poster names the work in the middle: {nord:?}");
}

#[test]
fn a_themes_pane_never_calls_its_wallpaper_a_size() {
    // your themes lit on evening: its columns are its wallpaper and its source, not a file's size and time
    let mut a = landed("your-themes", "spark-shell://theme/rows/yours");
    let (w, h) = (1920.0, 1080.0);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    let page = spark_dialog::preview::page(
        "spark-shell://theme/preview/evening",
        r#"{"title":"evening","facts":["ripples","Rose Pine, main"],"full":false}"#,
    );
    a.files.peek = Some(spark_dialog::files::Peek {
        uri: "spark-shell://theme/preview/evening".into(),
        page,
    });
    let said: Vec<String> = words(&frame(&mut a, w, h)).into_iter().map(|(t, ..)| t).collect();
    assert!(!said.iter().any(|t| t == "size" || t == "changed"), "{said:?}");
}

#[test]
fn colors_says_the_palette_in_use_under_its_title() {
    let mut a = landed("colors", "spark-shell://theme/rows/colors");
    let (w, h) = (1920.0, 1080.0);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    let said = words(&frame(&mut a, w, h));
    let title = said
        .iter()
        .find(|(t, _, _, size, _)| t == "colors" && *size == spark_dialog::draw::Size::Title)
        .expect("the title")
        .clone();
    let under = said.iter().find(|(t, x, y, ..)| t == "Nord" && (*x - title.1).abs() < 1.0 && *y > title.2);
    assert!(under.is_some(), "Nord under the title: {said:?}");
}

#[test]
fn a_turned_screen_puts_a_works_poster_over_its_rows() {
    let mut a = landed("a-theme", "spark-shell://theme/rows/gallery/rose-pine");
    let (w, h) = (1200.0, 1920.0);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    let said = words(&frame(&mut a, w, h));
    let y = |word: &str, size: spark_dialog::draw::Size| {
        said.iter()
            .find(|(t, _, _, s, _)| t == word && *s == size)
            .map(|w| w.2)
            .unwrap_or_else(|| panic!("{word}: {said:?}"))
    };
    let poster = y("Rose Pine, main", spark_dialog::draw::Size::Lead);
    assert!(y("apply theme", spark_dialog::draw::Size::Main) > poster, "the rows under the poster's name");
}

#[test]
fn a_looks_values_stand_in_the_pane_at_full_screen() {
    // fonts and icons lit on font: the pane lists the six fonts, the sixth too, one checked (group five)
    let mut a = landed("fonts-and-icons", "spark-shell://theme/rows/settings/type");
    let (w, h) = (1920.0, 1080.0);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    let said = words(&frame(&mut a, w, h));
    let pane: Vec<&str> = said.iter().filter(|(_, x, ..)| *x > 1480.0).map(|(t, ..)| t.as_str()).collect();
    for font in ["the theme's", "neon", "krypton"] {
        assert!(pane.contains(&font), "{font} in the pane: {pane:?}");
    }
}

#[test]
fn a_windows_page_lights_its_window_in_the_list_beside_it() {
    // full screen: a window's page stands beside workspaces' rows, the window it is the page of lit (group five)
    let uri = "spark-shell://window/rows/window/21";
    let mut a = App::new(Config::default(), &[]);
    let mut p = Provider::new("window");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &serde_json::json!({"rows": [
            {"id": "window:focus 11", "text": "firefox", "group": "workspace 1", "tool": {"name": "window_focus", "arguments": {"name": "11"}},
             "more": [{"name": "window_view", "arguments": {"name": "11"}, "said": "view", "children": "spark-shell://window/rows/window/11"}]},
            {"id": "window:focus 21", "text": "foot", "group": "workspace 1", "tool": {"name": "window_focus", "arguments": {"name": "21"}},
             "more": [{"name": "window_view", "arguments": {"name": "21"}, "said": "view", "children": uri}]}]})
        .to_string(),
    )
    .unwrap();
    a.providers.push(p);
    let mut l = Provider::new("layout");
    l.ready = true;
    l.rows = spark_dialog::model::rows(
        &serde_json::json!({"rows": [{"id": "layout:open writing", "text": "writing", "group": "layouts", "tool": {"name": "layout_open", "arguments": {"name": "writing"}}}]})
            .to_string(),
    )
    .unwrap();
    a.providers.push(l);
    a.came_from = vec![View::Home, View::Dest(spark_dialog::app::WORKSPACE_DEST)];
    a.view = View::Folder(0, uri.into());
    let level = a.parent_level().expect("the list beside it");
    // the whole place beside it, its layouts too, as workspaces lists them (group five)
    assert!(level.items.iter().any(|it| matches!(it, Item::Row(1, 0))), "{:?}", level.items);
    let lit = level.lit.expect("a row lit");
    let item = level
        .items
        .iter()
        .filter(|it| a.pickable_item(it))
        .nth(lit)
        .or_else(|| level.items.get(lit))
        .cloned();
    assert!(matches!(item, Some(Item::Row(0, 1))), "{item:?} lit in {:?}", level.items);
}

#[test]
fn the_turned_gallery_shows_the_poster_its_rows_and_their_actions() {
    let mut a = landed("gallery", "spark-shell://theme/rows/gallery");
    let (w, h) = (1200.0, 1920.0);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    let said = words(&frame(&mut a, w, h));
    assert!(
        said.iter().any(|(t, _, _, s, _)| t == "Nord" && *s == spark_dialog::draw::Size::Lead),
        "the poster names the work"
    );
    assert!(
        said.iter().any(|(t, x, y, ..)| t == "open" && *x > 900.0 && *y < 1800.0),
        "the lit row's actions beside the rows"
    );
}

#[test]
fn a_turned_works_page_has_its_actions_beside_its_rows() {
    let mut a = landed("a-theme", "spark-shell://theme/rows/gallery/rose-pine");
    let (w, h) = (1200.0, 1920.0);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    let said = words(&frame(&mut a, w, h));
    assert!(said.iter().any(|(t, x, y, ..)| t == "apply" && *x > 900.0 && *y < 1800.0), "{said:?}");
}

#[test]
fn export_palette_lit_lists_its_formats_in_the_pane() {
    // one key, one word (group five): the pane lists the five formats, the key row says the first's word on Enter
    let mut a = landed("terminal-palette", "spark-shell://theme/rows/palette/rose-pine");
    let (w, h) = (1920.0, 1080.0);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    assert_eq!(lit(&a), "theme:palette:export");
    let said: Vec<String> = words(&frame(&mut a, w, h)).into_iter().map(|(t, ..)| t).collect();
    for f in ["spark-shell .env", "foot .ini", "kitty .conf", "Ghostty theme file", "Alacritty .toml"] {
        assert!(said.iter().any(|t| t == f), "{f} in {said:?}");
    }
    assert!(!said.iter().any(|t| t == "open"), "{said:?}");
    // the key row says export, the row's own word: the designer's read of b85ae7fc found copy hex there
    let places = a.key_places(1).expect("the key row");
    assert_eq!(places.enter.word, "export");
    // Enter opens the list of the five, which the chevron says in a window
    assert!(a.opens_page(&a.picks()[a.sel].clone()));
    a.hint_key(spark_dialog::app::HintKey::Enter);
    assert!(matches!(a.view, View::Steps(_)), "{:?}", a.view);
}

#[test]
fn wallpapers_rows_say_view_on_enter_and_nothing_under_the_poster() {
    // group five: Enter views a screen's wallpaper, in F3's word, with no second key for one job; no palette line
    let mut a = landed("wallpaper", "spark-shell://theme/rows/art/rose-pine");
    // the picture the dialog asked for has landed, as it has on a person's screen
    let uri = "spark-shell://theme/preview/rose-pine".to_string();
    a.files.peek = Some(spark_dialog::files::Peek {
        uri: uri.clone(),
        page: spark_dialog::preview::page(&uri, "{\"title\": \"landscape screen\"}"),
    });
    let (w, h) = (1920.0, 1080.0);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    let said: Vec<String> = words(&frame(&mut a, w, h)).into_iter().map(|(t, ..)| t).collect();
    assert!(said.iter().any(|t| t == "view"), "{said:?}");
    assert!(!said.iter().any(|t| t == "open" || t == "F3" || t.starts_with("Palette")), "{said:?}");
    // the key row, which a poster page's actions repeat: view on Enter, no F3 beside it
    let places = a.key_places(1).expect("the key row");
    assert_eq!(places.enter.word, "view");
    assert_ne!(places.third.key, "F3");
}

#[test]
fn a_windows_page_opens_on_its_workspace() {
    // group five: the pane holds the workspaces at full screen
    let uri = "spark-shell://window/rows/window/21";
    let mut a = App::new(Config::default(), &[]);
    let mut p = Provider::new("window");
    p.ready = true;
    a.providers.push(p);
    let rows = spark_dialog::model::rows(
        &serde_json::json!({"title": "foot", "rows": [
            {"id": "window:page:front", "text": "put in front", "tool": {"name": "window_focus", "arguments": {"name": "21"}}},
            {"id": "window:page:workspace", "text": "workspace", "row_kind": "choice", "step": {"values": [{"shown": "1", "sent": "1"}, {"shown": "2", "sent": "2"}],
             "at": 0, "set": {"name": "window_move", "arguments": {"name": "21"}}, "key": "to", "words": ["back", "next"], "kind": "pick"}}]})
        .to_string(),
    )
    .unwrap();
    a.view = View::Folder(0, uri.into());
    a.came_from = vec![View::Home, View::Dest(spark_dialog::app::WORKSPACE_DEST)];
    a.folder = Some((0, uri.into(), rows));
    a.folder_opens_on();
    assert!(a.in_list);
    let id = match a.picks().get(a.sel) {
        Some(Item::Folder(i)) => a.folder.as_ref().unwrap().2.rows[*i].id.clone(),
        other => format!("{other:?}"),
    };
    assert_eq!(id, "window:page:workspace");
}

#[test]
fn wallpaper_reached_from_a_theme_says_view_on_enter() {
    let mut a = landed("a-theme", "spark-shell://theme/rows/gallery/rose-pine");
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Folder(i) if a.folder.as_ref().unwrap().2.rows[*i].id == "theme:compositions"))
        .unwrap();
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    a.hint_key(spark_dialog::app::HintKey::Enter);
    let View::Folder(p, uri) = a.view.clone() else { panic!("{:?}", a.view) };
    let rows = spark_dialog::model::rows(&std::fs::read_to_string(format!("{OWN}/wallpaper.json")).unwrap()).unwrap();
    a.folder = Some((p, uri, rows));
    a.in_list = false;
    a.folder_opens_on();
    a.rest_light();
    let places = a.key_places(1).expect("the key row");
    assert_eq!(places.enter.word, "view", "{:?}", a.hint());
    // the poster's actions beside it say the same
    let uri = "spark-shell://theme/preview/rose-pine".to_string();
    a.files.peek = Some(spark_dialog::files::Peek {
        uri: uri.clone(),
        page: spark_dialog::preview::page(&uri, "{\"title\": \"landscape screen\", \"picture\": \"/tmp/rose.png\"}"),
    });
    let (w, h) = (1920.0, 1080.0);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    let said: Vec<String> = words(&frame(&mut a, w, h)).into_iter().map(|(t, ..)| t).collect();
    assert!(!said.iter().any(|t| t == "open"), "{said:?}");
}
