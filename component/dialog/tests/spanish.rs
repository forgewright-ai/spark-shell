// The dialog's own words in Spanish: the catalog is read from lang/es.po (SPARK_LANG_DIR, SPARK_LANG), which a process
// reads once, so these tests stand alone in their own process and set it before anything is said. Spanish words
// are the catalog's own, read back through it; the English goldens are untouched.
mod common;
mod grid;
mod network;
mod pictures;
mod sheet;
use serde_json::json;
use spark_dialog::app::{App, Config, Provider, View};
use spark_dialog::draw::{Size, Step};
use spark_dialog::scene::{build, size, Metrics, Scene};
use spark_theme::lang::{tr, trf};

const M: Metrics = Metrics::SHEET;

fn spanish() {
    static ONCE: std::sync::Once = std::sync::Once::new();
    ONCE.call_once(|| {
        let dir = format!("{}/../../lang", env!("CARGO_MANIFEST_DIR"));
        std::env::set_var("SPARK_LANG_DIR", dir);
        std::env::set_var("SPARK_LANG", "es");
        std::env::remove_var("SPARK_UI_LANG");
    });
    assert_eq!(tr("on"), "activado", "the catalog is read");
}

fn home() -> App {
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    a.pixels = true;
    a.pane_fits = true;
    a.window_focused = true;
    a.rest_light();
    a
}

fn scene(a: &mut App, w: f64, h: f64) -> Scene {
    a.size = size(a, &M, w, h);
    build(a, &common::nord(), &M, w, h, &[])
}

fn texts(s: &Scene) -> Vec<(String, f64, f64, Size)> {
    s.steps
        .iter()
        .filter_map(|st| match st {
            Step::Text { x, y, text, size, .. } => Some((text.clone(), *x, *y, *size)),
            _ => None,
        })
        .collect()
}

/// A page of a provider named `label`, its rows as given, its state as the shell words it (the section's state
/// is the header's detail).
fn page(label: &str, state: &str, rows: serde_json::Value) -> App {
    let mut a = home();
    let mut p = Provider::new(label);
    p.ready = true;
    p.rows = spark_dialog::model::rows(&json!({"title": label, "state": state, "rows": rows}).to_string()).unwrap();
    p.title = state.into();
    a.providers = vec![p];
    a.view = View::Section(0);
    a.came_from = vec![View::Home];
    (a.in_list, a.sel) = (true, 0);
    a
}

fn switch(id: &str, text: &str, on: bool) -> serde_json::Value {
    json!({"id": id, "sign": "blank", "text": text, "tool": null, "group": "settings",
        "switch": {"on": on, "turn_on": {"name": "set", "arguments": {"to": "on"}}, "turn_off": {"name": "set", "arguments": {"to": "off"}}}})
}

/// The two-word switch (a tray, a screen's in use and duplicate, a pointer's natural scroll) says its words in the
/// person's language, as the dot-and-word switch does; the English ids it sends are not touched.
#[test]
fn the_two_word_switch_says_its_words_in_spanish() {
    spanish();
    let mut a = page(
        "mouse",
        "",
        json!([switch("mouse:natural-scroll", "natural scroll", false), switch("mouse:tray", "app icons", true)]),
    );
    let s = scene(&mut a, 600.0, 800.0);
    let t = texts(&s);
    let (on, off) = (tr("on"), tr("off"));
    assert_eq!(t.iter().filter(|w| w.0 == on).count(), 1, "activado on the row that is on: {t:?}");
    assert_eq!(t.iter().filter(|w| w.0 == off).count(), 1, "desactivado on the row that is off");
    assert!(!t.iter().any(|w| w.0 == "on" || w.0 == "off"), "no English word left: {t:?}");
}

/// A workspace's heading says "current" in the language; the window facts write that word, not "this one".
#[test]
fn a_workspace_headings_current_says_itself_in_spanish() {
    spanish();
    let group = "workspace 2 \u{b7} current \u{b7} eDP-1";
    let mut a = page(
        "window",
        "1 window",
        json!([{"id": "window:focus 11", "sign": "opens", "text": "firefox", "group": group, "columns": ["docs"], "children": null,
            "tool": {"name": "window_focus", "arguments": {"name": "11"}}, "more": []}]),
    );
    let s = scene(&mut a, 1280.0, 800.0);
    let want = format!("{} \u{b7} eDP-1", tr("current"));
    assert_ne!(tr("current"), "current");
    assert!(texts(&s).iter().any(|w| w.0 == want), "{want:?} in {:?}", texts(&s));
    assert!(!texts(&s).iter().any(|w| w.0.contains("current")), "no English word left");
}

/// The mouse's and the touchpad's page headers (their state, on the line under the title) are whole words at any
/// window width: cut at a word with an ellipsis, never in the middle of one.
#[test]
fn a_pointer_pages_header_is_never_cut_inside_a_word() {
    spanish();
    let off = tr("off");
    let mouse = format!("{} \u{b7} {}", trf("speed %s", &tr("standard")), trf("natural scroll %s", &off));
    let touchpad = format!("{} \u{b7} {}", trf("tap to click %s", &off), trf("natural scroll %s", &off));
    for (label, state) in [("mouse", mouse), ("touchpad", touchpad)] {
        for w in [480.0, 600.0, 1280.0] {
            let mut a = page(label, &state, json!([switch("p:natural-scroll", "natural scroll", false)]));
            let s = scene(&mut a, w, 800.0);
            let shown = texts(&s)
                .into_iter()
                .find(|t| t.3 == Size::Small && t.0.starts_with(state.split(' ').next().unwrap()))
                .unwrap_or_else(|| panic!("no header detail at {w}: {:?}", texts(&s)));
            let words: Vec<&str> = state.split(' ').collect();
            for word in shown.0.trim_end_matches('\u{2026}').split(' ').filter(|x| !x.is_empty()) {
                assert!(words.contains(&word), "{word:?} is cut inside a word at {w}: {:?} of {state:?}", shown.0);
            }
            // cut at a whole setting: a name never stands without its state
            let dot = '\u{b7}';
            let parts = shown.0.trim_end_matches('\u{2026}').split(dot).count();
            assert!(parts == state.split(dot).count() || shown.0.ends_with('\u{2026}'), "{:?}", shown.0);
            if shown.0.ends_with('\u{2026}') {
                let kept = shown.0.trim_end_matches('\u{2026}').trim_end();
                assert!(
                    state.starts_with(kept) && state[kept.len()..].starts_with(" \u{b7} "),
                    "a whole setting kept: {:?}",
                    shown.0
                );
            }
            if w >= 1280.0 {
                assert_eq!(shown.0, state, "whole at {w}");
            }
        }
    }
    // the mouse's header keeps its first setting whole at the window's own width; the second, longer since the
    // localizer's names, may go
    let mut a = page(
        "mouse",
        &format!("{} \u{b7} {}", trf("speed %s", &tr("standard")), trf("natural scroll %s", &off)),
        json!([]),
    );
    let s = scene(&mut a, 540.0, 800.0);
    assert!(texts(&s).iter().any(|t| t.0.starts_with("velocidad est\u{e1}ndar")), "{:?}", texts(&s));
}

/// #a4-space-hint: the select chip in Spanish, its key the binding's.
#[test]
fn the_select_chip_speaks_spanish() {
    spanish();
    let mut app = files_page();
    let s = scene(&mut app, 900.0, 700.0);
    let said: Vec<String> = texts(&s).into_iter().map(|t| t.0).collect();
    assert!(said.iter().any(|w| w == &tr("select")) && tr("select") == "seleccionar", "{:?}", said);
}

fn files_page() -> App {
    let rows = json!({"title": "~", "here": "/h", "rows": [
        {"id": "files:file:home:notes.md", "object": true, "sign": "blank", "text": "notes.md", "columns": ["2 KB"], "page": "spark-shell://files/preview/notes.md",
         "tool": {"name": "files_open", "arguments": {"path": "/h/notes.md"}}, "more": []}]});
    let mut app = App::new(Config::default(), &[]);
    app.pixels = true;
    let mut p = Provider::new("files");
    p.ready = true;
    app.providers = vec![p];
    app.view = View::Folder(0, "spark-shell://files/rows/aA".into());
    app.came_from = vec![View::Home];
    app.folder = Some((0, "spark-shell://files/rows/aA".into(), spark_dialog::model::rows(&rows.to_string()).unwrap()));
    app.in_list = true;
    app.sel = 0;
    app
}

/// The grid holds on every page at three sizes in this language too (line 021).
#[test]
fn every_page_in_spanish_holds_the_grid() {
    spanish();
    let found = grid::every_page(&common::PAGE_SIZES);
    assert!(found.is_empty(), "{} problems: {found:#?}", found.len());
}

/// The component sheet in this language (line 022).
#[test]
fn the_sheet_in_spanish_draws_each_kind_as_kept() {
    spanish();
    sheet::as_kept("es");
}

/// Each pick on the sheet draws the control it draws in English, at the stop (rule B 2).
#[test]
fn each_pick_in_spanish_draws_the_english_control() {
    spanish();
    sheet::controls_kept("es");
}

/// Every page as a picture at the three sizes (PAGE_PICTURES=DIR, Linux; line 008).
#[test]
fn every_page_in_spanish_as_a_picture() {
    spanish();
    pictures::every_page(&common::PAGE_SIZES, "es");
}

/// The firewall page in Spanish (#395): its rules and the row that adds one, and the defaults as blocked and allowed.
#[test]
fn the_firewall_page_says_its_rules_and_defaults_in_spanish() {
    spanish();
    let rows = json!({"title": "firewall", "rows": [
        {"id": "firewall:r:inbound", "text": "inbound", "columns": ["blocked"]},
        {"id": "firewall:r:outbound", "text": "outbound", "columns": ["allowed"]},
        {"id": "firewall:r:add", "text": "add a rule", "columns": [], "group": "rules"}]});
    let r = spark_dialog::model::rows(&rows.to_string()).unwrap().rows;
    let said: Vec<String> = r
        .iter()
        .map(|r| format!("{}|{}|{}", r.text, r.columns.join(","), r.group.as_deref().unwrap_or("")))
        .collect();
    assert_eq!(
        said,
        [
            "tr\u{e1}fico entrante|bloqueado|",
            "tr\u{e1}fico saliente|permitido|",
            "a\u{f1}adir una regla||reglas"
        ]
    );
}

/// The speed at its fastest, in the catalog's own spelling: the gauge keeps its control and its stop.
#[test]
fn the_fastest_speed_in_spanish_keeps_its_gauge() {
    spanish();
    sheet::fastest_in_use("muy r\u{e1}pida");
}

/// A network, a bluetooth device, a player's title and a sound device keep their names; our own value words are said.
#[test]
fn names_from_the_machine_stay_in_spanish() {
    spanish();
    common::names_stay_and_our_words_are_said("desactivado", "oculto");
}

/// The bar's page in Spanish: the place's hidden agrees with the bar (oculta), a module's hidden with itself (oculto),
/// and a module's number, the header and the minimized count say the localizer's words.
#[test]
fn the_bar_page_says_its_values_and_names_in_spanish() {
    spanish();
    assert_eq!(
        common::bar_page_words(),
        [
            "oculta",
            "oculto",
            "n\u{fa}mero",
            "encabezado",
            "n\u{fa}m. de minimizadas",
            "ventanas minimizadas"
        ]
        .map(String::from)
    );
}

/// A heading is translated once (the owner, 2026-12-24): the bar's network modules sit under "red", never "rojo" (red
/// said again, the colour).
#[test]
fn the_bar_pages_network_heading_reads_red_once() {
    spanish();
    let s = common::page_scene("bar", include_str!("pages/bar.json"), 600.0, 3000.0);
    let heads: Vec<String> = common::words(&s).into_iter().map(|w| w.0).collect();
    assert!(heads.iter().any(|w| w == "red") && !heads.iter().any(|w| w == "rojo"), "{heads:?}");
}

/// The same pages draw the same control on every row in Spanish as in English (an amount is always a gauge).
#[test]
fn every_row_keeps_its_control_in_spanish() {
    spanish();
    common::every_row_keeps_its_control();
}

/// A network's security "open" says the adjective in Spanish; the plain "open" stays the verb.
#[test]
fn an_open_network_is_said_as_open_not_to_open_in_spanish() {
    spanish();
    assert_eq!(common::open_said(), ("abierta".to_string(), "abrir".to_string()));
}

/// Time & language's name and line, and the minimized windows' search, in the catalog's words (the designer,
/// 2026-12-24: Spanish said them in English, its catalog lacked both).
#[test]
fn time_and_language_and_minimized_windows_say_their_names_in_spanish() {
    spanish();
    let (_, name, line) = spark_dialog::app::SETTINGS
        .iter()
        .find(|s| s.1 == "time & language")
        .copied()
        .expect("the setting");
    assert_ne!(tr(name), name, "the name");
    assert_ne!(tr(line), line, "the line");
    let mut a = home();
    let mut p = Provider::new("bar");
    p.ready = true;
    a.providers.push(p);
    let uri = "spark-shell://bar/rows/pad".to_string();
    a.view = View::Folder(0, uri.clone());
    a.folder = Some((
        0,
        uri,
        spark_dialog::model::rows(&json!({"title": "minimized windows", "rows": []}).to_string()).unwrap(),
    ));
    assert_eq!(a.placeholder(), trf("search %s", &tr("minimized windows")));
    assert_ne!(tr("minimized windows"), "minimized windows");
}

/// A player's row in Spanish, at 12 and 16 points in the window: the title up to the name at the row's end.
#[test]
fn a_players_title_takes_the_row_up_to_its_name_in_spanish() {
    spanish();
    let found: Vec<String> = [12.0, 16.0].into_iter().flat_map(common::player_rows_hold).collect();
    assert!(found.is_empty(), "{found:#?}");
}

/// A place's name longer than its column keeps a space before its words.
#[test]
fn every_place_of_home_keeps_a_space_after_its_name() {
    spanish();
    common::home_names_keep_a_space();
}

#[test]
fn home_ranks_names_with_or_without_accents_in_spanish() {
    spanish();
    common::home_app_accent("ano", "a\u{f1}o");
    common::home_app_accent("ping\u{fc}ino", "pinguino");
    common::home_app_accent("ca\u{301}lculo", "calculo");
}

#[test]
fn home_finds_settings_without_accents_in_spanish() {
    spanish();
    common::home_settings_accent("configuracion");
}

/// Home's search says a found setting's page and "N more" in Spanish.
#[test]
fn home_search_speaks_spanish() {
    spanish();
    common::home_search_speaks_the_language();
}

/// Each fact beside a picture, a page or a sound, and a color's contrast, in Spanish.
#[test]
fn preview_facts_speak_spanish() {
    spanish();
    common::preview_facts_are_said_in_the_language(&[
        ("contrast", "contraste 4.5:1".into()),
        ("hard", "contraste 2.1:1, dif\u{ed}cil de leer".into()),
        ("pages", "14 p\u{e1}ginas".into()),
        ("palette", "paleta  Nord".into()),
        ("page of", "p\u{e1}gina 3 de 14".into()),
        ("turned", "girado 90\u{b0}".into()),
        ("of", "0:10 de 3:00".into()),
    ]);
}

/// Files' sheet (group six, L9): every action, the kind and the day in the language, no word cut.
#[test]
fn files_sheet_speaks_spanish() {
    spanish();
    common::files_sheet_is_said_in_the_language(&[
        "renombrar",
        "copiar la ruta",
        "mover a la papelera",
        "nueva carpeta",
        "imagen",
        "hoy 20:44",
        "modificado",
    ]);
}

#[test]
fn rename_app_category_in_spanish() {
    spanish();
    common::rename_app_category("utilidades");
}

#[test]
fn saved_app_categories_in_spanish() {
    spanish();
    common::saved_app_categories([
        "web",
        "utilidades",
        "desarrollo",
        "sistema",
        "oficina",
        "gr\u{e1}ficos",
        "multimedia",
        "educaci\u{f3}n",
        "juegos",
        "otros",
    ]);
}

/// The apps page (group six): headings, facts and the lit app's actions in the language, no word cut.
#[test]
fn apps_page_speaks_spanish() {
    spanish();
    common::apps_page_is_said_in_the_language(&["sistema", "aplicaciones ocultas", "ninguna", "abrir", "detalles", "ocultar", "mover"]);
}

/// Help (group six): its parts whole, a long name wrapped, the count once at full screen.
#[test]
fn help_is_whole_in_spanish() {
    spanish();
    common::help_is_whole_in_the_language(&["teclas"]);
}

/// The network pages at 600 wide: no word of ours cut, and the network named as the network, never a color (the UI/UX
/// manager, 2026-12-25).
#[test]
fn the_network_pages_cut_none_of_our_words_at_600_wide() {
    spanish();
    for page in ["network", "wi-fi", "bluetooth", "ip address"] {
        let mut a = network::settings(&[]);
        if page == "ip address" {
            network::ip_address(&mut a);
        } else {
            network::open(&mut a, page);
        }
        let s = network::scene_of(&mut a);
        let cut: Vec<String> = common::words(&s).into_iter().map(|w| w.0).filter(|w| w.contains('\u{2026}')).collect();
        assert!(cut.is_empty(), "{page}: {cut:?}");
        let all: Vec<String> = common::words(&s).into_iter().map(|w| w.0).collect();
        assert!(
            !all.iter().any(|w| w.contains("rojo") || w.contains("vermelh")),
            "{page}: the network as a color: {all:?}"
        );
    }
}

/// A found printer's kind is the network it is on: "red" in Spanish, never the color "rojo", which the catalog holds
/// for the English word red; and printing's page is "impresion", never the state word "imprimiendo".
#[test]
fn a_found_printer_on_the_network_says_red_and_printing_is_impresion() {
    spanish();
    let rows = serde_json::json!({"rows": [
        {"id": "printers:found:socket://198.51.100.30:9100", "text": "Brother", "columns": ["network"], "end": true},
        {"id": "printers:found:usb://Zebra", "text": "Zebra", "columns": ["usb"], "end": true}]});
    let rows = spark_dialog::model::rows(&rows.to_string()).unwrap().rows;
    assert_eq!((rows[0].columns[0].as_str(), rows[1].columns[0].as_str()), ("red", "usb"));
    assert_eq!(common::tree_page("printers", 600.0, 834.0).title(), "impresi\u{f3}n");
}

/// Every settings page is found on home by its name in the language, and stands first when typed whole.
#[test]
fn every_page_is_found_by_its_name_in_the_language() {
    spanish();
    let missed = network::pages_not_found_by_their_names();
    assert!(missed.is_empty(), "{missed:?}");
}

/// A fact's value is read whole at 600 wide: a long one takes the lines under its name.
#[test]
fn a_long_fact_value_is_whole_at_600_wide() {
    spanish();
    let cut = network::facts_cut_at_600();
    assert!(cut.is_empty(), "{cut:?}");
}

/// A row's long name stands whole at 600 wide; its value moves over, and is the one cut.
#[test]
fn a_long_row_name_is_whole_at_600_wide() {
    spanish();
    let cut = network::names_cut_at_600();
    assert!(cut.is_empty(), "{cut:?}");
}

/// Power's battery facts stand at a row's pitch, each value whole on its line.
#[test]
fn battery_facts_are_one_fact_look() {
    spanish();
    let (pitch, cut) = network::battery_facts();
    assert_eq!(pitch, vec![44.0, 44.0]);
    assert!(cut.is_empty(), "{cut:?}");
}

/// A drive's own name is the person's word, never translated.
#[test]
fn a_drives_own_name_is_never_translated() {
    spanish();
    assert_eq!(network::drive_names(), ["media", "backup", "photos", "media"]);
}

#[test]
fn a_saved_layouts_count_says_diseno_and_the_keyboards_distribucion() {
    // the writer, group five: one es term for a saved window layout; the keyboard keeps its own
    spanish();
    assert_eq!(spark_theme::lang::trnc("workspaces", 2, "%s layout", "%s layouts"), "2 dise\u{f1}os");
    assert_eq!(spark_theme::lang::trnc("workspaces", 1, "%s layout", "%s layouts"), "1 dise\u{f1}o");
    assert_eq!(trf("%s", &spark_theme::lang::trn(2, "%s layout", "%s layouts")), "2 distribuciones");
    assert_eq!(tr("layouts"), "dise\u{f1}os");
}

#[path = "common/file_words.rs"]
mod file_words;

#[test]
fn files_metadata_and_new_folder_in_spanish() {
    spanish();
    file_words::metadata("\u{2039} atr\u{e1}s", "imagen", "hoy", "nueva carpeta", "nombre de la carpeta");
}

#[test]
fn files_destination_and_conflict_in_spanish() {
    spanish();
    file_words::picker(
        "mover copy %s here aqu\u{ed}",
        "copiar 2 archivos aqu\u{ed}",
        "carpeta para copy %s here",
        "copy %s here ya existe",
        "reemplazar",
    );
}

#[test]
fn files_progress_and_receipts_in_spanish() {
    spanish();
    file_words::receipts(
        "moviendo a la papelera copy %s \u{b7} 1 de 3",
        "1 de 3 en la papelera, 1 omitido, 1 rechazado: b %s, 1 pendiente: detenido",
        [
            "2 archivos copiados a ~/copy %s",
            "2 archivos movidos a ~/copy %s",
            "2 archivos en la papelera",
            "2 archivos restaurados",
            "2 archivos eliminados definitivamente; no se puede deshacer",
            "2 deshechos",
        ],
    );
}

#[test]
fn mixed_file_counts_fit_beside_undo_in_spanish() {
    spanish();
    file_words::mixed("1 copiado, 1 omitido, 1 rechazado", "1 movido, 1 omitido, 1 rechazado");
}

#[test]
fn empty_notes_keeps_all_three_keys_in_spanish_at_minimum_width() {
    spanish();
    common::empty_notes_keys("atr\u{e1}s", "nueva nota", "acciones");
}
