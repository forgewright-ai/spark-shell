//! The network pages reached from settings as a person reaches them: wi-fi, ip address, network and bluetooth. Shared
//! by network_pages and the Spanish and Portuguese tests, each in its own process for its language.
#![allow(dead_code)]
use super::common::*;
use spark_dialog::app::{App, Config, HintKey, Item, Provider, View, SETTINGS, SETTINGS_DEST};
use spark_dialog::scene::{self, Scene};

pub const W: f64 = 600.0;
pub const H: f64 = 834.0;
pub const NAME: [u8; 3] = [0xd8, 0xde, 0xe9];
pub const VALUE: [u8; 3] = [0xae, 0xb5, 0xc2];

/// Settings, every recorded section at hand, `swap` putting other rows in a section's place.
pub fn settings(swap: &[(&str, serde_json::Value)]) -> App {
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
        let rows = swap.iter().find(|(l, _)| *l == label).map_or(rows, |(_, v)| v.to_string());
        p.rows = spark_dialog::model::rows(&rows).unwrap();
        a.key_rows(&mut p.rows.rows);
        a.providers.push(p);
    }
    a.view = View::Dest(SETTINGS_DEST);
    a.came_from = vec![View::Home];
    a.pixels = true;
    a.window_focused = true;
    a.rest_light();
    a.framed = true;
    a.pane_fits = scene::splits(&M, W);
    a.size = scene::size(&a, &M, W, H);
    a
}

/// The settings page named `name` opened with Enter, as the main loop then lights its row.
pub fn open(a: &mut App, name: &str) {
    let at = a
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Setting(i) if SETTINGS[*i].1 == name))
        .unwrap();
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
    a.hint_key(HintKey::Enter);
    a.rest_light();
}

/// The row an item is, on a page or in an opened folder.
pub fn row_of<'a>(a: &'a App, it: &Item) -> Option<&'a spark_dialog::model::Row> {
    match it {
        Item::Row(p, r) => a.providers[*p].rows.rows.get(*r),
        Item::Folder(i) => a.folder.as_ref().and_then(|f| f.2.rows.get(*i)),
        _ => None,
    }
}

pub fn lit_id(a: &App) -> String {
    a.picks()
        .get(a.sel)
        .filter(|_| a.in_list)
        .and_then(|it| row_of(a, it))
        .map(|r| r.id.clone())
        .unwrap_or_default()
}

pub fn light(a: &mut App, id: &str) {
    let at = a
        .picks()
        .iter()
        .position(|it| row_of(a, it).is_some_and(|r| r.id == id))
        .unwrap_or_else(|| panic!("{id} is not among the rows"));
    (a.in_list, a.sel, a.list_keys) = (true, at, true);
}

pub fn scene_of(a: &mut App) -> Scene {
    a.size = scene::size(a, &M, W, H);
    scene::build(a, &nord(), &M, W, H, &[])
}

/// The key row's words, left to right.
pub fn keys(s: &Scene) -> Vec<String> {
    words(s).into_iter().filter(|w| w.2 > 790.0).map(|w| w.0).collect()
}

/// The path line's words.
pub fn path(s: &Scene) -> Vec<String> {
    words(s)
        .into_iter()
        .filter(|w| (w.2 - 70.0).abs() < 2.0)
        .map(|w| w.0.trim().to_string())
        .collect()
}

/// The ip address page under network's wired row.
pub fn ip_address(a: &mut App) {
    open(a, "network");
    light(a, "wired:network-settings eth0");
    a.hint_key(HintKey::Enter);
    if let View::Folder(p, uri) = a.view.clone() {
        a.folder = Some((p, uri, spark_dialog::model::rows(&sub_fixture("wired-ip")).unwrap()));
    }
    a.rest_light();
}

/// Every settings page typed on home by its name in the language, whole and by its first five letters: the page
/// comes first ("energia" found nothing on a Debian install in Portuguese, 2026-12-25). The names it missed.
pub fn pages_not_found_by_their_names() -> Vec<String> {
    let mut a = settings(&[]);
    a.view = View::Home;
    a.came_from.clear();
    let mut missed = vec![];
    for i in a.settings() {
        let name = spark_theme::lang::trc("setting", SETTINGS[i].1);
        for typed in [name.clone(), name.chars().take(5).collect()] {
            a.input = typed.clone();
            let found = a.picks().iter().any(|it| matches!(it, Item::Setting(j) if *j == i));
            // home's own place of the same name may stand first: power is a place and a settings page
            let first = match a.picks().first() {
                Some(Item::Setting(j)) => *j == i,
                Some(Item::Dest(d)) => spark_theme::lang::tr(spark_dialog::app::DESTS[*d].name) == name,
                _ => false,
            };
            if !found || (typed == name && !first) {
                missed.push(format!("{typed} ({})", SETTINGS[i].0));
            }
        }
    }
    missed
}

/// The facts with long values at 600 wide, each on its page: the words cut, none wanted (a Debian install in
/// Portuguese, 2026-12-25: "inicie o ..." cut). Wi-fi with no service, printing with no cups client.
pub fn facts_cut_at_600() -> Vec<String> {
    let states = [
        (
            "wi-fi",
            "wifi",
            serde_json::json!({"title": "wi-fi", "rows": [{"id": "wifi:fault", "sign": "blank", "text": "no wi-fi service is running",
            "columns": ["start NetworkManager, iwd or wpa_supplicant"], "row_kind": "fact", "muted": true, "tool": null, "more": []}]}),
        ),
        (
            "printing",
            "printers",
            serde_json::json!({"title": "printers", "rows": [{"id": "printers:why", "sign": "blank", "text": "printers",
            "columns": ["cups client missing"], "row_kind": "fact", "muted": true, "tool": null, "more": []}]}),
        ),
    ];
    let mut cut = vec![];
    // and every settings page as recorded: a value in a value's ink, cut
    let names: Vec<&str> = SETTINGS.iter().map(|s| s.1).collect();
    for page in names {
        let mut a = settings(&[]);
        if !a.picks().iter().any(|it| matches!(it, Item::Setting(i) if SETTINGS[*i].1 == page)) {
            continue;
        }
        open(&mut a, page);
        let s = scene_of(&mut a);
        cut.extend(
            words(&s)
                .into_iter()
                .filter(|w| w.4 == VALUE && w.0.contains('\u{2026}') && w.0 != spark_theme::lang::tr("loading\u{2026}"))
                .map(|w| format!("{page}: {}", w.0)),
        );
    }
    for (page, label, rows) in states {
        let mut a = settings(&[(label, rows)]);
        open(&mut a, page);
        let s = scene_of(&mut a);
        cut.extend(
            super::common::words(&s)
                .into_iter()
                .map(|w| w.0)
                .filter(|w| w.contains('\u{2026}'))
                .map(|w| format!("{page}: {w}")),
        );
    }
    cut
}

/// Rows whose names are long in the language, each with a value, on a page at 600 wide: the names cut, none wanted
/// (a Debian install in Portuguese, 2026-12-25: "caches de aplica...", "perguntar ao spa..."); and a long value
/// beside a chevron and a fault's long fix (the designer: "administrador, com sessao in...", "gnome-keyri...").
pub fn names_cut_at_600() -> Vec<String> {
    let tr = spark_theme::lang::tr;
    let rows = serde_json::json!({"title": "printers", "rows": [
        {"id": "x:caches", "sign": "blank", "text": tr("app caches"), "columns": ["1.2 GB"], "tool": {"name": "printers_test", "arguments": {}}, "more": []},
        {"id": "x:ask", "sign": "blank", "text": tr("ask spark"), "columns": [tr("spark is off")], "tool": {"name": "printers_test", "arguments": {}}, "more": []},
        {"id": "x:admin", "sign": "blank", "text": "w", "columns": [spark_theme::lang::trf("%s, logged in", &tr("administrator"))], "tool": null, "more": [], "children": "spark-shell://printers/rows/x"},
        {"id": "x:fault", "sign": "blank", "text": tr("finish setup to install gnome-keyring"), "columns": [], "tool": null, "more": []},
        {"id": "x:typed", "sign": "blank", "text": tr("ask spark"), "columns": ["what does the firewall do when it is off and a rule is added to it"], "tool": {"name": "printers_test", "arguments": {}}, "more": []}]});
    let mut a = settings(&[("printers", rows)]);
    open(&mut a, "printing");
    let s = scene_of(&mut a);
    // what was typed after ask spark is the one cut wanted; a value too long for its column keeps the row's size and
    // wraps (the designer, 2026-12-25: never drawn small), so a small piece of it is a fault too
    let admin = spark_theme::lang::trf("%s, logged in", &tr("administrator"));
    let drawn = words(&s);
    let mut faults: Vec<String> = drawn
        .iter()
        .map(|w| w.0.clone())
        .filter(|w| w.contains('\u{2026}') && !w.starts_with("what does"))
        .collect();
    let pieces: Vec<_> = drawn.iter().filter(|w| !w.0.trim().is_empty() && admin.contains(w.0.trim())).collect();
    faults.extend(
        pieces
            .iter()
            .filter(|w| w.3 != spark_dialog::draw::Size::Main)
            .map(|w| format!("small: {}", w.0)),
    );
    if pieces.iter().map(|w| w.0.trim()).collect::<Vec<_>>().join(" ") != admin {
        faults.push(format!("not whole: {admin}"));
    }
    faults
}

/// Power's battery facts in the language: their pitch and each value on its line, whole (the coordinator,
/// 2026-12-25: one look for a fact everywhere; "charge" wrapped at 30 pixels a row). The pitches and the cut words.
pub fn battery_facts() -> (Vec<f64>, Vec<String>) {
    let tr = spark_theme::lang::tr;
    let f = |id: &str, t: &str, v: &str| serde_json::json!({"id": id, "text": tr(t), "columns": [v], "row_kind": "fact", "group": "battery", "sign": "blank", "tool": null, "more": []});
    let charge = format!("80% \u{b7} {} \u{b7} 2:00", tr("discharging"));
    let rows = serde_json::json!({"title": "power", "rows": [
        {"id": "power:lock", "text": tr("lock"), "sign": "blank", "tool": {"name": "power_lock", "arguments": {}}, "more": []},
        f("power:charge", "charge", &charge), f("power:health", "maximum capacity", "83%"), f("power:cycles", "charge cycles", "123")]});
    let mut a = settings(&[("power", rows)]);
    open(&mut a, "power");
    let s = scene_of(&mut a);
    let names: Vec<_> = words(&s)
        .into_iter()
        .filter(|w| w.1 == 48.0 && [tr("charge"), tr("maximum capacity"), tr("charge cycles")].contains(&w.0))
        .map(|w| w.2)
        .collect();
    let pitch = names.windows(2).map(|p| p[1] - p[0]).collect();
    let whole = words(&s).into_iter().any(|w| w.0 == charge);
    (pitch, if whole { vec![] } else { vec![charge] })
}

/// A drive's and a network drive's own names on storage, as the language draws them: the person's words, never
/// translated ("media" was "midia" in pt_BR, the coordinator, 2026-12-25).
pub fn drive_names() -> Vec<String> {
    let rows = serde_json::json!({"title": "storage", "rows": [
        {"id": "storage:open fs:aa", "sign": "dot", "text": "media", "group": "ATA ST2000", "columns": ["12.4 gb free"], "tool": {"name": "storage_open", "arguments": {"id": "fs:aa"}}, "more": []},
        {"id": "storage:connect nas:bb", "sign": "blank", "text": "backup", "group": "network drives", "columns": ["not connected"], "tool": {"name": "storage_connect", "arguments": {"id": "nas:bb"}}, "more": []},
        {"id": "storage:mount fs:cc", "sign": "blank", "text": "photos", "group": "ATA ST2000", "columns": ["12.4 gb"], "tool": {"name": "storage_mount", "arguments": {"id": "fs:cc"}}, "more": []}]});
    let mut a = settings(&[("storage", rows)]);
    open(&mut a, "storage");
    let p = a.providers.iter().position(|p| p.label == "storage").unwrap();
    let mut names: Vec<String> = a.providers[p].rows.rows.iter().map(|r| r.text.clone()).collect();
    // and a network drive's page, titled by its name
    let uri = "spark-shell://storage/rows/drive/c21iOi8vbmFzL21lZGlh".to_string();
    let page =
        serde_json::json!({"title": "media", "rows": [{"id": "storage:drive:address", "text": "address", "columns": ["smb://nas/media"], "row_kind": "fact"}]});
    a.folder = Some((p, uri.clone(), spark_dialog::model::rows(&page.to_string()).unwrap()));
    a.view = View::Folder(p, uri);
    names.push(a.subpage_title().unwrap_or_default());
    names
}

/// About opened from system at 600 wide: the words cut, none wanted (the designer, 2026-12-25: "project" was drawn
/// small, then cut; a value keeps the row's size and wraps).
pub fn about_cut_at_600() -> Vec<String> {
    about_cut(W, H)
}

/// About at a size, the project row lit: the words cut anywhere on the page and in the pane beside it (the designer,
/// 2026-12-25: at 1920 the lit row's pane cut "github.com/forgewright-ai/spar" at its edge). A word drawn past the
/// edge of the window counts as cut too.
pub fn about_cut(w: f64, h: f64) -> Vec<String> {
    let mut a = settings(&[]);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    let p = a.providers.iter().position(|p| p.label == "system").unwrap();
    let uri = "spark-shell://system/rows/details".to_string();
    let tr = spark_theme::lang::tr;
    let row = |id: &str, t: &str, v: &str| serde_json::json!({"id": id, "sign": "blank", "text": tr(t), "tool": null, "more": [], "columns": [v], "children": null, "group": "spark-shell", "row_kind": "fact"});
    // as system_details_page says it (src/system.sh)
    let about = serde_json::json!({"title": "about", "state": "", "rows": [
        row("system:version", "version", &tr("no version given")), row("system:folder", "install folder", "/var/tmp/u41pics4/repo"),
        {"id": "system:project", "sign": "blank", "text": tr("project"), "tool": {"name": "about_site", "arguments": {}, "said": "open"}, "more": [],
         "columns": ["github.com/forgewright-ai/spark-shell"], "children": null, "group": "spark-shell", "row_kind": "does"},
        {"id": "system:license", "sign": "blank", "text": tr("license"), "tool": null, "more": [], "columns": ["mit"], "children": null, "group": "spark-shell",
         "page": "spark-shell://system/page/x", "row_kind": "goes"},
        row("system:cpu", "processor", "Linux")]});
    a.folder = Some((p, uri.clone(), spark_dialog::model::rows(&about.to_string()).unwrap()));
    a.view = View::Folder(p, uri);
    a.came_from = vec![View::Section(p)];
    let mut cut = vec![];
    for lit in [None, Some("system:project")] {
        if let Some(id) = lit {
            light(&mut a, id);
        }
        a.size = scene::size(&a, &M, w, h);
        let s = scene::build(&a, &nord(), &M, w, h, &[]);
        let drawn = words(&s);
        cut.extend(drawn.iter().map(|d| d.0.clone()).filter(|t| t.contains('\u{2026}')));
        // the address whole somewhere on each line it takes: every piece of it must stand inside the window
        let url = "github.com/forgewright-ai/spark-shell";
        let pieces: Vec<_> = drawn.iter().filter(|d| !d.0.trim().is_empty() && url.contains(d.0.trim())).collect();
        // each place it stands (its column: the page's value, the pane's) says it whole, over the lines it takes
        for start in pieces.iter().filter(|d| d.0.trim().starts_with("github")) {
            let x = start.1;
            let joined: String = pieces
                .iter()
                .filter(|d| d.1 == x && d.2 >= start.2 && d.2 <= start.2 + 90.0)
                .map(|d| d.0.trim())
                .collect();
            if !joined.contains(url) {
                cut.push(format!("not whole at {x}: {joined}"));
            }
        }
        for d in pieces {
            if d.1 + d.0.chars().count() as f64 * M.cw > w - 24.0 {
                cut.push(format!("past the edge at {}: {}", d.1, d.0));
            }
        }
    }
    cut
}

/// A long value in the lit row's pane at full screen: a saved password's account and server, an address. What the pane
/// draws of it, line by line (the designer, 2026-12-25: the pane cut what the page wrapped).
pub fn pane_value_at_1920(value: &str) -> Vec<String> {
    let (w, h) = (1920.0, 1080.0);
    let rows = serde_json::json!({"title": "printers", "rows": [
        {"id": "x:entry", "sign": "blank", "text": "mail", "columns": [value], "tool": {"name": "printers_test", "arguments": {}}, "more": []},
        {"id": "x:other", "sign": "blank", "text": "other", "columns": ["1"], "tool": {"name": "printers_test", "arguments": {}}, "more": []}]});
    let mut a = settings(&[("printers", rows)]);
    a.pane_fits = scene::splits(&M, w);
    a.wide = scene::wide(&M, w);
    a.wide3 = scene::wide3(&M, w);
    open(&mut a, "printing");
    light(&mut a, "x:entry");
    a.size = scene::size(&a, &M, w, h);
    let s = scene::build(&a, &nord(), &M, w, h, &[]);
    words(&s).into_iter().filter(|d| d.1 > 1400.0 && d.2 < 300.0).map(|d| d.0).collect::<Vec<_>>()
}
