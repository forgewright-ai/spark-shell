// The dialog's own words in Brazilian Portuguese: the catalog is read from lang/pt_BR.po (SPARK_LANG_DIR, SPARK_LANG),
// which a process reads once, so these tests stand alone in their own process and set it before anything is said.
mod common;
mod grid;
mod network;
mod pictures;
mod sheet;
use serde_json::json;
use spark_dialog::app::{App, Config, Provider, View};
use spark_dialog::draw::Step;
use spark_dialog::scene::{build, size, Metrics};
use spark_theme::lang::{tr, trf};

fn portuguese() {
    static ONCE: std::sync::Once = std::sync::Once::new();
    ONCE.call_once(|| {
        let dir = format!("{}/../../lang", env!("CARGO_MANIFEST_DIR"));
        std::env::set_var("SPARK_LANG_DIR", dir);
        std::env::set_var("SPARK_LANG", "pt_BR");
        std::env::remove_var("SPARK_UI_LANG");
    });
    assert_eq!(tr("select"), "selecionar", "the catalog is read");
}

/// A device whose name is empty after the scrub is named in the language: "dispositivo sem nome" in pt_BR.
#[test]
fn a_device_with_no_name_is_named_in_portuguese() {
    portuguese();
    let rows = json!({"rows": [{"id": "output:row:device", "text": "output", "step": {"values": [
        {"shown": "Jabra", "sent": "51", "tool": {"name": "output_use", "arguments": {"device": "51"}}},
        {"shown": "", "sent": "53", "tool": {"name": "output_use", "arguments": {"device": "53"}}}], "at": 1, "key": "", "kind": "pick"}}]});
    let st = spark_dialog::model::rows(&rows.to_string()).unwrap().rows[0]
        .step
        .clone()
        .expect("the pick stays");
    assert_eq!(st.values[st.at].shown, "dispositivo sem nome");
}

/// #a4-space-hint: the select chip in Brazilian Portuguese, its key the binding's.
#[test]
fn the_select_chip_speaks_brazilian_portuguese() {
    portuguese();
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
    app.size = size(&app, &Metrics::SHEET, 900.0, 700.0);
    let s = build(&app, &common::nord(), &Metrics::SHEET, 900.0, 700.0, &[]);
    let said: Vec<String> = s
        .steps
        .iter()
        .filter_map(|st| match st {
            Step::Text { text, .. } => Some(text.clone()),
            _ => None,
        })
        .collect();
    assert!(said.iter().any(|w| w == "selecionar") && said.iter().any(|w| w == "Space"), "{:?}", said);
}

/// The grid holds on every page at three sizes in this language too (line 021).
#[test]
fn every_page_in_portuguese_holds_the_grid() {
    portuguese();
    let found = grid::every_page(&common::PAGE_SIZES);
    assert!(found.is_empty(), "{} problems: {found:#?}", found.len());
}

/// The component sheet in this language (line 022).
#[test]
fn the_sheet_in_portuguese_draws_each_kind_as_kept() {
    portuguese();
    sheet::as_kept("pt_BR");
}

/// Each pick on the sheet draws the control it draws in English, at the stop (rule B 2).
#[test]
fn each_pick_in_portuguese_draws_the_english_control() {
    portuguese();
    sheet::controls_kept("pt_BR");
}

/// Every page as a picture at the three sizes (PAGE_PICTURES=DIR, Linux; line 008).
#[test]
fn every_page_in_portuguese_as_a_picture() {
    portuguese();
    pictures::every_page(&common::PAGE_SIZES, "pt_BR");
}

/// Home's ask row speaks the language, and a refusal too long for the window is cut at a word, never inside one
/// (a first-run walk of v0.231.2 read "ask spark" in English and "...continuam fun...").
#[test]
fn the_ask_row_and_its_refusal_speak_portuguese_and_keep_whole_words() {
    portuguese();
    let mut app = App::new(Config::default(), &[]);
    app.pixels = true;
    app.cfg.model = true;
    app.view = View::Home;
    for c in "resuma isto".chars() {
        app.typed(c);
    }
    assert!(app.picks().contains(&spark_dialog::app::Item::Ask), "{:?}", app.picks());
    let h = 700.0;
    let texts = |app: &mut App, w: f64| -> Vec<String> {
        app.size = size(app, &Metrics::SHEET, w, h);
        build(app, &common::nord(), &Metrics::SHEET, w, h, &[])
            .steps
            .iter()
            .filter_map(|st| match st {
                Step::Text { text, .. } => Some(text.clone()),
                _ => None,
            })
            .collect()
    };
    let said = texts(&mut app, 600.0);
    assert!(said.iter().any(|t| t == "perguntar ao spark"), "{said:?}");
    assert!(!said.iter().any(|t| t == "ask spark"), "{said:?}");
    app.model_name = None;
    app.ask();
    let full = tr("no model is available: the draft stays, and the rows still work");
    for w in [400.0, 440.0, 480.0, 520.0, 560.0, 600.0] {
        let said = texts(&mut app, w);
        let line = said.iter().find(|t| t.starts_with("n\u{e3}o h\u{e1} modelo")).expect("the refusal is drawn");
        let kept = line.strip_suffix('\u{2026}').unwrap_or(line);
        assert!(full.starts_with(kept), "{line}");
        assert!(kept == full || full[kept.len()..].starts_with(' '), "cut inside a word at {w}: {line}");
    }
}

/// The firewall page in Brazilian Portuguese (#395): its rules and the row that adds one, and the defaults as blocked
/// and allowed.
#[test]
fn the_firewall_page_says_its_rules_and_defaults_in_portuguese() {
    portuguese();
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
            "tr\u{e1}fego de entrada|bloqueado|",
            "tr\u{e1}fego de sa\u{ed}da|permitido|",
            "adicionar uma regra||regras"
        ]
    );
}

/// The sign-in and lock cards say every word in the language, the PAM question too, and the day in
/// its order; the session choices and the keys stay on the card however long the words.
#[test]
fn the_sign_in_and_lock_cards_speak_portuguese() {
    use spark_session::auth::Turn;
    use spark_session::card::{self, Mark};
    portuguese();
    let words = |c: &card::Card| -> Vec<String> {
        c.marks
            .iter()
            .filter_map(|m| match m {
                Mark::Text { text, .. } => Some(text.clone()),
                _ => None,
            })
            .collect()
    };
    let ask = || Turn::Ask {
        prompt: "password".into(),
        shown: false,
    };
    let mut l = spark_session::login::Login::new("void", "Void Linux", Some("ada"));
    l.desktop = true;
    l.spark = Some(true);
    l.can_restart = true;
    l.can_shutdown = true;
    l.turn(ask());
    for cols in [card::MIN_WIDTH, card::WIDTH] {
        let c = card::login(&l, "09:41", cols);
        let w = words(&c);
        for want in ["senha", "\u{e1}rea de trabalho", "terminal", "pronta", "reiniciar", "desligar"] {
            assert!(cols < card::WIDTH || w.iter().any(|x| x == want), "{want} on the card: {w:?}");
        }
        assert!(
            !w.iter()
                .any(|x| ["password", "desktop", "shell", "ready", "restart", "shut down"].contains(&x.as_str())),
            "{w:?}"
        );
        for m in &c.marks {
            if let Mark::Text { col, text, big: false, .. } = m {
                assert!(
                    col + spark_session::auth::cells(text) as f64 <= cols,
                    "{text:?} at {col} passes a {cols}-cell card"
                );
            }
        }
    }
    let mut k = spark_session::lock::Lock::new("ada", "void", "Void Linux");
    k.touched();
    k.turn(ask());
    let w = words(&card::lock(&k, "09:41", card::WIDTH));
    assert!(w.contains(&"bloqueado".to_string()) && w.contains(&"senha".to_string()), "{w:?}");
    assert_eq!(spark_dialog::machine::day(3, 11, 23), "quarta-feira, 23 de dezembro");
}

/// The speed at its fastest, in the catalog's own spelling: the gauge keeps its control and its stop.
#[test]
fn the_fastest_speed_in_portuguese_keeps_its_gauge() {
    portuguese();
    sheet::fastest_in_use("muito r\u{e1}pida");
}

/// A network, a bluetooth device, a player's title and a sound device keep their names; our own value words are said.
#[test]
fn names_from_the_machine_stay_in_portuguese() {
    portuguese();
    common::names_stay_and_our_words_are_said("desativado", "oculto");
}

/// The bar's page in Brazilian Portuguese: the place's hidden agrees with the bar (oculta), a module's hidden with itself (oculto),
/// and a module's number, the header and the minimized count say the localizer's words.
#[test]
fn the_bar_page_says_its_values_and_names_in_portuguese() {
    portuguese();
    assert_eq!(
        common::bar_page_words(),
        ["oculta", "oculto", "n\u{fa}mero", "cabe\u{e7}alho", "n\u{fa}m. de minimizadas", "minimizadas"].map(String::from)
    );
}

/// The same pages draw the same control on every row in Portuguese as in English (an amount is always a gauge).
#[test]
fn every_row_keeps_its_control_in_portuguese() {
    portuguese();
    common::every_row_keeps_its_control();
}

/// A network's security "open" says the adjective in Portuguese; the plain "open" stays the verb.
#[test]
fn an_open_network_is_said_as_open_not_to_open_in_portuguese() {
    portuguese();
    assert_eq!(common::open_said(), ("aberta".to_string(), "abrir".to_string()));
}

/// Time & language's name and line, and the minimized windows' search, in the catalog's words (the designer,
/// 2026-12-24: Spanish said them in English, its catalog lacked both).
#[test]
fn time_and_language_and_minimized_windows_say_their_names_in_portuguese() {
    portuguese();
    let (_, name, line) = spark_dialog::app::SETTINGS
        .iter()
        .find(|s| s.1 == "time & language")
        .copied()
        .expect("the setting");
    assert_ne!(tr(name), name, "the name");
    assert_ne!(tr(line), line, "the line");
    let mut a = App::new(Config::default(), &[]);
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

/// A player's row in Portuguese, at 12 and 16 points in the window: the title up to the name at the row's end.
#[test]
fn a_players_title_takes_the_row_up_to_its_name_in_portuguese() {
    portuguese();
    let found: Vec<String> = [12.0, 16.0].into_iter().flat_map(common::player_rows_hold).collect();
    assert!(found.is_empty(), "{found:#?}");
}

/// A place's name longer than its column keeps a space before its words ("espacos de trabalho").
#[test]
fn every_place_of_home_keeps_a_space_after_its_name() {
    portuguese();
    common::home_names_keep_a_space();
}

#[test]
fn home_ranks_names_with_or_without_accents_in_portuguese() {
    portuguese();
    common::home_app_accent("calculo", "c\u{e1}lculo");
    common::home_app_accent("c\u{e1}lculo", "calculo");
    common::home_app_accent("acao", "a\u{e7}\u{e3}o");
}

#[test]
fn home_finds_settings_without_accents_in_portuguese() {
    portuguese();
    common::home_settings_accent("configuracoes");
}

/// Home's search says a found setting's page and "N more" in Portuguese ("energia", "mais 2").
#[test]
fn home_search_speaks_portuguese() {
    portuguese();
    common::home_search_speaks_the_language();
}

/// Each fact beside a picture, a page or a sound, and a color's contrast, in Portuguese.
#[test]
fn preview_facts_speak_portuguese() {
    portuguese();
    common::preview_facts_are_said_in_the_language(&[
        ("contrast", "contraste 4.5:1".into()),
        ("hard", "contraste 2.1:1, dif\u{ed}cil de ler".into()),
        ("pages", "14 p\u{e1}ginas".into()),
        ("palette", "paleta  Nord".into()),
        ("page of", "p\u{e1}gina 3 de 14".into()),
        ("turned", "girado 90\u{b0}".into()),
        ("of", "0:10 de 3:00".into()),
    ]);
}

/// Files' sheet (group six, L9): every action, the kind and the day in the language, no word cut.
#[test]
fn files_sheet_speaks_portuguese() {
    portuguese();
    common::files_sheet_is_said_in_the_language(&[
        "abrir no aplicativo",
        "renomear",
        "copiar o caminho",
        "mover para a lixeira",
        "nova pasta",
        "imagem",
        "hoje 20:44",
        "modificado",
    ]);
}

#[test]
fn rename_app_category_in_portuguese() {
    portuguese();
    common::rename_app_category("utilit\u{e1}rios");
}

#[test]
fn saved_app_categories_in_portuguese() {
    portuguese();
    common::saved_app_categories([
        "web",
        "utilit\u{e1}rios",
        "desenvolvimento",
        "sistema",
        "escrit\u{f3}rio",
        "gr\u{e1}ficos",
        "m\u{ed}dia",
        "educa\u{e7}\u{e3}o",
        "jogos",
        "outros",
    ]);
}

/// The apps page (group six): headings, facts and the lit app's actions in the language, no word cut.
#[test]
fn apps_page_speaks_portuguese() {
    portuguese();
    common::apps_page_is_said_in_the_language(&[
        "utilit\u{e1}rios",
        "sistema",
        "aplicativos ocultos",
        "nenhum",
        "atualizar aplicativos",
        "abrir",
        "detalhes",
        "ocultar",
        "mover",
    ]);
}

/// Help (group six): its parts whole, a long name wrapped, the count once at full screen.
#[test]
fn help_is_whole_in_portuguese() {
    portuguese();
    common::help_is_whole_in_the_language(&["aplicativos e", "janelas", "teclas"]);
}

/// The network pages at 600 wide: no word of ours cut, and the network named as the network, never a color (the UI/UX
/// manager, 2026-12-25).
#[test]
fn the_network_pages_cut_none_of_our_words_at_600_wide() {
    portuguese();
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

/// A settings page is named as its row names it, under the setting context: printing is "impressao", never the
/// printer's state word "imprimindo", which the catalog holds under the same English word. The other pages of the
/// system group have no second entry and read their one word.
#[test]
fn the_system_group_s_pages_are_named_as_their_rows_in_portuguese() {
    portuguese();
    for (label, name) in [
        ("printers", "impress\u{e3}o"),
        ("storage", "armazenamento"),
        ("notifications", "notifica\u{e7}\u{f5}es"),
        ("power", "energia"),
        ("accounts", "contas"),
    ] {
        let a = common::tree_page(label, 600.0, 834.0);
        assert_eq!(a.title(), name, "{label}");
    }
    assert_eq!(tr("printing"), "imprimindo", "the state word stays the printer's");
}

/// Every settings page is found on home by its name in the language, and stands first when typed whole.
#[test]
fn every_page_is_found_by_its_name_in_the_language() {
    portuguese();
    let missed = network::pages_not_found_by_their_names();
    assert!(missed.is_empty(), "{missed:?}");
}

/// A fact's value is read whole at 600 wide: a long one takes the lines under its name.
#[test]
fn a_long_fact_value_is_whole_at_600_wide() {
    portuguese();
    let cut = network::facts_cut_at_600();
    assert!(cut.is_empty(), "{cut:?}");
}

/// A row's long name stands whole at 600 wide; its value moves over, and is the one cut.
#[test]
fn a_long_row_name_is_whole_at_600_wide() {
    portuguese();
    let cut = network::names_cut_at_600();
    assert!(cut.is_empty(), "{cut:?}");
}

/// About's values stand whole at 600 wide: a long one wraps at the row's size, never drawn small or cut.
#[test]
fn about_is_whole_at_600_wide() {
    portuguese();
    let cut = network::about_cut_at_600();
    assert!(cut.is_empty(), "{cut:?}");
    // and the lit row's pane at full screen, turned too
    for (w, h) in [(1920.0, 1080.0), (1200.0, 1920.0)] {
        let cut = network::about_cut(w, h);
        assert!(cut.is_empty(), "{w}x{h}: {cut:?}");
    }
}

/// Power's battery facts stand at a row's pitch, each value whole on its line.
#[test]
fn battery_facts_are_one_fact_look() {
    portuguese();
    let (pitch, cut) = network::battery_facts();
    assert_eq!(pitch, vec![44.0, 44.0]);
    assert!(cut.is_empty(), "{cut:?}");
}

/// A drive's own name is the person's word, never translated.
#[test]
fn a_drives_own_name_is_never_translated() {
    portuguese();
    assert_eq!(network::drive_names(), ["media", "backup", "photos", "media"]);
}

/// The map of the screens names each workspace in the language, as the list's heading does (group five: "workspace 1"
/// stood in English under the map in pt_BR).
#[test]
fn the_map_names_its_workspaces_in_portuguese() {
    portuguese();
    let mut a = App::new(
        Config {
            band: false,
            ..Config::default()
        },
        &[],
    );
    let mut p = Provider::new("window");
    p.ready = true;
    p.rows = spark_dialog::model::rows(
        &json!({"rows": [
            {"id": "window:focus 21", "text": "foot", "columns": ["stat"], "group": "workspace 1 \u{b7} current \u{b7} Dell U2723QE",
             "tool": {"name": "window_focus", "arguments": {"name": "21"}}},
            {"id": "window:none", "text": "no windows here", "group": "workspace 2 \u{b7} built-in screen", "muted": true}]})
        .to_string(),
    )
    .unwrap();
    a.providers.push(p);
    a.view = View::Dest(spark_dialog::app::WORKSPACE_DEST);
    a.came_from = vec![View::Home];
    a.pixels = true;
    a.window_focused = true;
    a.framed = true;
    let (w, h) = (1920.0, 1080.0);
    a.pane_fits = spark_dialog::scene::splits(&common::M, w);
    a.wide = spark_dialog::scene::wide(&common::M, w);
    a.wide3 = spark_dialog::scene::wide3(&common::M, w);
    a.rest_light();
    let said: Vec<(String, f64)> = common::words(&common::frame(&mut a, w, h)).into_iter().map(|(t, x, ..)| (t, x)).collect();
    let pane: Vec<&str> = said.iter().filter(|(_, x)| *x > 1480.0).map(|(t, _)| t.as_str()).collect();
    assert!(pane.contains(&"espa\u{e7}o de trabalho 1"), "{pane:?}");
    assert!(!pane.iter().any(|t| t.starts_with("workspace")), "{pane:?}");
}

#[test]
fn custom_app_categories_keep_their_spelling() {
    portuguese();
    let mut a = common::apps_page_app(800., 900.);
    a.apps.prefs.rename("System", "system").unwrap();
    a.apps.prefs.rename("Utilities", "Minhas \u{c1}reas").unwrap();
    a.apps.prefs.rename("Web", "current").unwrap();
    let said = common::words(&common::frame(&mut a, 800., 900.));
    for (key, label) in [("system", "system"), ("Minhas \u{c1}reas", "minhas \u{e1}reas"), ("current", "current")] {
        assert!(said.iter().any(|w| w.0 == label), "{label} in {said:?}");
        assert!(a.apps.visible(label).iter().any(|entry| a.apps.category_of(entry) == key));
    }
}

#[path = "common/file_words.rs"]
mod file_words;

#[test]
fn files_metadata_and_new_folder_in_portuguese() {
    portuguese();
    file_words::metadata("\u{2039} voltar", "imagem", "hoje", "nova pasta", "nome da pasta");
}

#[test]
fn files_destination_and_conflict_in_portuguese() {
    portuguese();
    file_words::picker(
        "mover copy %s here aqui",
        "copiar 2 arquivos aqui",
        "pasta para copy %s here",
        "copy %s here j\u{e1} existe",
        "substituir",
    );
}

#[test]
fn files_progress_and_receipts_in_portuguese() {
    portuguese();
    file_words::receipts(
        "movendo para a lixeira copy %s \u{b7} 1 de 3",
        "1 de 3 na lixeira, 1 pulado, 1 recusado: b %s, 1 pendente: interrompido",
        [
            "2 arquivos copiados para ~/copy %s",
            "2 arquivos movidos para ~/copy %s",
            "2 arquivos na lixeira",
            "2 arquivos restaurados",
            "2 arquivos exclu\u{ed}dos definitivamente; n\u{e3}o pode ser desfeito",
            "2 desfeitos",
        ],
    );
}

#[test]
fn mixed_file_counts_fit_beside_undo_in_portuguese() {
    portuguese();
    file_words::mixed("1 copiado, 1 pulado, 1 recusado", "1 movido, 1 pulado, 1 recusado");
}

#[test]
fn empty_notes_keeps_all_three_keys_in_portuguese_at_minimum_width() {
    portuguese();
    common::empty_notes_keys("voltar", "nova nota", "a\u{e7}\u{f5}es");
}
