// The dialog's own words in Brazilian Portuguese: the catalog is read from lang/pt_BR.po (SPARK_LANG_DIR, SPARK_LANG),
// which a process reads once, so these tests stand alone in their own process and set it before anything is said.
mod common;
mod grid;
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
    assert_eq!(said, ["entrada|bloqueado|", "sa\u{ed}da|permitido|", "adicionar uma regra||regras"]);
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
