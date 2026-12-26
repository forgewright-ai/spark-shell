//! The network pages as the UI/UX manager read group four's pictures (2026-12-25): wi-fi, ip address, network and
//! bluetooth, each reached from settings as a person reaches it. One look for a fact, the path naming the page, the
//! row each page opens on, Enter's word by the kind, no change by the arrows, and a removal apart.
mod common;
mod network;
use common::*;
use network::*;
use serde_json::json;
use spark_dialog::app::{HintKey, Item, Mode, SETTINGS};
use spark_dialog::draw::Size;

/// Wi-fi with its network in use as the provider sends it: a row that disconnects.
fn wifi_in_use() -> serde_json::Value {
    json!({"title": "wifi", "rows": [
        {"id": "wifi:switch:power", "sign": "blank", "text": "wi-fi", "tool": null, "more": [], "columns": [], "row_kind": "switch",
         "switch": {"on": true, "turn_on": {"name": "wifi_power", "arguments": {"state": "on"}}, "turn_off": {"name": "wifi_power", "arguments": {"state": "off"}}}},
        {"id": "wifi:disconnect wifi:home", "sign": "dot", "text": "home", "tool": {"name": "wifi_disconnect", "arguments": {"name": "wifi:home"}}, "more": [], "columns": [], "row_kind": "goes"},
        {"id": "wifi:connect wifi:cafe", "sign": "blank", "text": "cafe", "tool": {"name": "wifi_connect", "arguments": {"name": "wifi:cafe"}}, "more": [], "columns": [], "row_kind": "goes"}
    ], "short": []})
}

/// c. Each page opens on its row: network on the firewall's switch; wi-fi and bluetooth on the network or device in
/// use (page-changes, bluetooth and wi-fi 1), else the switch; ip address on its method, the first pick.
#[test]
fn each_page_opens_on_its_row() {
    let mut a = settings(&[]);
    open(&mut a, "network");
    let switch = a.picks().get(a.sel).and_then(|it| row_of(&a, it)).is_some_and(|r| r.switch.is_some());
    assert!(lit_id(&a).starts_with("firewall:") && switch, "network: {}", lit_id(&a));
    let mut a = settings(&[]);
    open(&mut a, "bluetooth");
    assert!(lit_id(&a).starts_with("bluetooth:disconnect "), "bluetooth, the device in use: {}", lit_id(&a));
    let mut a = settings(&[("wifi", wifi_in_use())]);
    open(&mut a, "wi-fi");
    assert_eq!(lit_id(&a), "wifi:disconnect wifi:home", "wi-fi, the network in use");
    let mut a = settings(&[]);
    open(&mut a, "wi-fi");
    assert_eq!(lit_id(&a), "wifi:switch:power", "wi-fi with no network to act on: the switch");
    let mut a = settings(&[]);
    ip_address(&mut a);
    assert_eq!(lit_id(&a), "method", "ip address: its method");
}

/// a. A fact is its name at the row's size in ink, its value at the value column at the same size, muted: wired's link
/// speed, the address and gateway while automatic, the firewall not read, which Enter checks.
#[test]
fn a_fact_is_its_name_and_its_value_muted_at_the_rows_size() {
    let mut a = settings(&[]);
    open(&mut a, "network");
    let s = scene_of(&mut a);
    let (name, value) = (word(&s, "link speed"), word(&s, "1000 mbit/s"));
    assert_eq!((name.2, name.3), (Size::Main, NAME), "the name");
    assert_eq!((value.0, value.2, value.3), (248.0, Size::Main, VALUE), "the value at the column, muted");
    let mut a = settings(&[]);
    ip_address(&mut a);
    let s = scene_of(&mut a);
    for v in ["192.0.2.9/24", "192.0.2.1"] {
        assert_eq!((word(&s, v).2, word(&s, v).3), (Size::Main, VALUE), "{v}: a fact while automatic");
    }
    // a typed value beside them at the same size: the dns
    let dns: Vec<_> = words(&s).into_iter().filter(|w| w.0 == "automatic" && w.1 == 248.0).map(|w| w.3).collect();
    assert!(dns.iter().all(|z| *z == Size::Main), "every value at the row's size: {dns:?}");
    // the firewall not read: a fact Enter reads
    let unread = json!({"title": "firewall", "rows": [{"id": "firewall:unread", "sign": "blank", "text": "firewall", "columns": ["on, 2 h ago"],
                        "row_kind": "fact", "tool": {"name": "firewall_read", "arguments": {}}, "more": []}], "short": ["firewall:unread"]});
    let mut a = settings(&[("firewall", unread)]);
    open(&mut a, "network");
    assert_eq!(lit_id(&a), "firewall:unread");
    let s = scene_of(&mut a);
    assert_eq!((word(&s, "on, 2 h ago").2, word(&s, "on, 2 h ago").3), (Size::Main, VALUE));
    assert_eq!(&keys(&s)[2..4], ["check", "Enter"], "Enter checks it");
}

/// b. The path names the page above, where back goes: network / ip address, and ip address / method on its list.
#[test]
fn the_path_names_the_page_back_goes_to() {
    let mut a = settings(&[]);
    ip_address(&mut a);
    assert_eq!(path(&scene_of(&mut a)), ["network", "/", "ip address"]);
    light(&mut a, "method");
    a.hint_key(HintKey::Enter);
    assert_eq!(path(&scene_of(&mut a)), ["ip address", "/", "method"]);
}

/// d. Enter's word is never empty and is the kind's own; no change by the arrows on these pages.
#[test]
fn enter_says_the_kinds_word_and_no_arrow_changes() {
    let mut a = settings(&[]);
    open(&mut a, "network");
    let s = scene_of(&mut a);
    assert_eq!(keys(&s), ["back", "Esc", "turn off", "Enter", "actions", "F9"], "a switch");
    let inbound = a
        .providers
        .iter()
        .flat_map(|p| p.rows.rows.iter())
        .find(|r| r.id.ends_with(":inbound"))
        .unwrap()
        .id
        .clone();
    light(&mut a, &inbound);
    assert_eq!(&keys(&scene_of(&mut a))[2..4], ["open", "Enter"], "a pick opens its list");
    let mut a = settings(&[]);
    ip_address(&mut a);
    light(&mut a, "method");
    a.hint_key(HintKey::Enter);
    a.hint_key(HintKey::Down);
    a.hint_key(HintKey::Down);
    assert_eq!(
        &keys(&scene_of(&mut a))[2..4],
        ["choose", "Enter"],
        "a value of the list is chosen, never its own word"
    );
    // a page of facts alone lights none and shows no Enter without a word
    let held = json!({"title": "ip address", "rows": [
        {"id": "method", "group": "ipv4", "text": "method", "columns": ["automatic"], "muted": true, "row_kind": "fact"},
        {"id": "held", "group": null, "text": "no network manager here", "muted": true}], "short": []});
    let mut a2 = settings(&[]);
    ip_address(&mut a2);
    if let Some((_, _, rows)) = a2.folder.as_mut() {
        *rows = spark_dialog::model::rows(&held.to_string()).unwrap();
    }
    a2.in_list = false;
    let k = keys(&scene_of(&mut a2));
    assert!(!k.contains(&"Enter".to_string()), "no Enter on a page of facts: {k:?}");
    for page in ["wi-fi", "bluetooth", "network"] {
        let mut a = settings(&[]);
        open(&mut a, page);
        assert!(!keys(&scene_of(&mut a)).iter().any(|k| k == "change"), "{page}: no change by the arrows");
    }
}

/// d. A question is a list of its answers: Enter says the lit answer, and no arrow changes one.
#[test]
fn a_question_says_its_lit_answer() {
    let mut a = settings(&[]);
    ip_address(&mut a);
    let call = spark_dialog::model::Call {
        name: "wired_method".into(),
        arguments: json!({"device": "net:a", "method": "off"}).as_object().unwrap().clone(),
        ask: vec![],
        said: None,
        pick: None,
        value: None,
        children: None,
        key: None,
    };
    let prov = a.providers.iter().position(|p| p.label == "wired").unwrap();
    a.mode = Mode::Confirm(spark_dialog::app::Step {
        contract: None,
        prov,
        call,
        who: spark_dialog::app::Who::Person,
        line: String::new(),
        typed: false,
    });
    a.rest_light();
    let at = a.picks().iter().position(|it| matches!(it, Item::Question(true))).unwrap();
    (a.in_list, a.sel) = (true, at);
    let k = keys(&scene_of(&mut a));
    assert_eq!(k, ["keep", "Esc", "turn off", "Enter", "actions", "F9"], "the verb, then no change");
    a.sel = a.picks().iter().position(|it| matches!(it, Item::Question(false))).unwrap();
    assert_eq!(&keys(&scene_of(&mut a))[2..4], ["keep working", "Enter"], "{:?}", keys(&scene_of(&mut a)));
}

/// e. A device's removal stands last in its actions, after a gap.
#[test]
fn forget_stands_apart_at_the_end_of_a_devices_actions() {
    let mut a = settings(&[]);
    open(&mut a, "bluetooth");
    a.hint_key(HintKey::Actions);
    let s = scene_of(&mut a);
    let at = |w: &str| {
        words(&s)
            .into_iter()
            .find(|x| x.0 == w && x.1 > 300.0)
            .map(|x| x.2)
            .unwrap_or_else(|| panic!("{w}"))
    };
    let (disconnect, view, forget) = (at("disconnect"), at("view"), at("forget"));
    assert!(disconnect < view && view < forget, "forget last: {disconnect} {view} {forget}");
    assert!(forget - view > view - disconnect, "a gap before it");
    // and it wears its key, as its row's Delete runs it
    let key = words(&s)
        .into_iter()
        .find(|x| x.1 > 300.0 && (x.2 - forget).abs() < 8.0 && x.0 != "forget")
        .map(|x| x.0);
    assert_eq!(key.as_deref(), Some("Delete"), "forget's key (the designer, 2026-12-25: Delete, not F8)");
    // and Delete on the lit device does what F8 does there, its removal, never an edit of the search words
    let after = |k: HintKey| {
        let mut b = settings(&[]);
        open(&mut b, "bluetooth");
        b.list_keys = true;
        b.hint_key(k);
        (format!("{:?}", b.mode), b.input.clone(), b.reply.is_some())
    };
    let (delete, trash) = (after(HintKey::Delete), after(HintKey::Trash));
    assert_eq!(delete, trash, "Delete is F8 on a lit device");
}

/// e. Find new devices stands apart from the devices: air before it, none between the devices.
#[test]
fn find_new_devices_stands_apart() {
    let mut a = settings(&[]);
    open(&mut a, "bluetooth");
    let s = scene_of(&mut a);
    let y = |w: &str| word(&s, w).1;
    let (major, buds, find) = (y("MAJOR V"), y("Buds"), y("find new devices"));
    assert!(find - buds > buds - major, "a gap before find new devices: {major} {buds} {find}");
}

/// b. Esc on ip address goes back to network and says back, turned too: never "back to firewall", the first of the
/// sections network holds.
#[test]
fn esc_on_ip_address_says_back_turned_too() {
    let (w, h) = (1200.0, 1920.0);
    let mut a = settings(&[]);
    ip_address(&mut a);
    a.pane_fits = spark_dialog::scene::splits(&M, w);
    a.size = spark_dialog::scene::size(&a, &M, w, h);
    let s = spark_dialog::scene::build(&a, &nord(), &M, w, h, &[]);
    let esc: Vec<String> = words(&s).into_iter().filter(|x| x.2 > h - 60.0).map(|x| x.0).take(2).collect();
    assert_eq!(esc, ["back", "Esc"]);
}

/// e. Turned, a device lit: its actions in the pane beside the page, as a printer's and a wi-fi network's are.
#[test]
fn turned_a_lit_devices_actions_show_beside_the_page() {
    let (w, h) = (1200.0, 1920.0);
    let mut a = settings(&[]);
    a.pane_fits = spark_dialog::scene::splits(&M, w);
    a.wide = spark_dialog::scene::wide(&M, w);
    a.wide3 = spark_dialog::scene::wide3(&M, w);
    open(&mut a, "bluetooth");
    a.size = spark_dialog::scene::size(&a, &M, w, h);
    let s = spark_dialog::scene::build(&a, &nord(), &M, w, h, &[]);
    let right: Vec<String> = words(&s).into_iter().filter(|x| x.1 > 640.0 && x.2 < h - 60.0).map(|x| x.0).collect();
    assert!(right.iter().any(|x| x == "forget") && right.iter().any(|x| x == "disconnect"), "{right:?}");
}

/// B1. "wi-fi" typed on home: the wi-fi page first, before the bar's wi-fi module and the page's own rows.
#[test]
fn a_search_for_a_pages_whole_name_finds_the_page_first() {
    let mut a = settings(&[]);
    a.view = spark_dialog::app::View::Home;
    a.came_from.clear();
    for w in ["wi-fi", "wifi", "bluetooth"] {
        a.input = w.into();
        let first = a.picks().first().cloned();
        assert!(matches!(first, Some(Item::Setting(i)) if SETTINGS[i].0 == w.replace('-', "")), "{w}: {first:?}");
    }
}

/// The network page says what settings says of it, the wired connection's state, never the firewall's that opens it
/// (a Debian install in Portuguese, 2026-12-25: "waiting for authorization" on the page, "connected" in settings).
#[test]
fn the_network_page_says_what_settings_says_of_it() {
    let mut a = settings(&[]);
    for p in a.providers.iter_mut() {
        p.title = p.rows.state.clone().unwrap_or_default();
        if p.label == "firewall" {
            p.title = "loading\u{2026}".into();
        }
    }
    let wired = a.providers.iter().find(|p| p.label == "wired").unwrap().title.clone();
    assert!(wired.starts_with("connected"), "{wired}");
    open(&mut a, "network");
    assert_eq!(a.subtitle(), wired);
    // with no state, the page's line is not at the path's end in a window: no page shows it there (the designer)
    for p in a.providers.iter_mut() {
        p.title.clear();
    }
    assert_eq!(a.subtitle(), "");
}

/// A vpn profile's kind and state stand at row size beside it, as every value on network does (the designer,
/// 2026-12-25: "WireGuard . not connected" was the small text).
#[test]
fn a_vpn_profiles_value_is_at_row_size() {
    let vpn = json!({"title": "vpn", "state": "not connected", "rows": [{"id": "vpn:office", "text": "Office", "sign": "blank",
        "columns": ["WireGuard", "not connected"], "tool": {"name": "vpn_connect", "arguments": {"profile": "vpn:office"}},
        "more": [{"name": "vpn_remove", "arguments": {"profile": "vpn:office"}, "said": "remove"}]}]});
    let mut a = settings(&[("vpn", vpn)]);
    open(&mut a, "network");
    let s = scene_of(&mut a);
    let vpn: Vec<_> = words(&s)
        .into_iter()
        .filter(|w| w.0.starts_with("WireGuard") || w.0.starts_with("OpenVPN"))
        .collect();
    assert!(!vpn.is_empty() && vpn.iter().all(|w| w.3 == Size::Main), "{vpn:?}");
}

/// Clear all stands at one place whether the history is empty or not: no wider gap before it when it is dimmed (the
/// designer, 2026-12-25).
#[test]
fn clear_all_stands_at_one_place_with_or_without_history() {
    let page = |history: bool| {
        let mut rows = vec![
            json!({"id": "notifications:row:dnd", "text": "do not disturb", "sign": "blank", "switch": false,
                   "tool": {"name": "notifications_dnd", "arguments": {"state": "on"}}, "more": []}),
            if history {
                json!({"id": "notifications:row:clear-all", "text": "clear all", "sign": "blank", "tool": {"name": "notifications_clear", "arguments": {}}, "more": []})
            } else {
                json!({"id": "notifications:row:clear-all", "text": "clear all", "sign": "blank", "tool": null, "muted": true, "row_kind": "does", "more": []})
            },
        ];
        if history {
            rows.push(
                json!({"id": "notifications:row:1", "text": "Build finished", "group": "history", "sign": "blank", "columns": ["foot"],
                             "tool": {"name": "notifications_restore", "arguments": {"id": "1"}}, "more": []}),
            );
        }
        let mut a = settings(&[("notifications", json!({"title": "notifications", "rows": rows}))]);
        open(&mut a, "notifications");
        let s = scene_of(&mut a);
        word(&s, "clear all").1
    };
    assert_eq!(page(false), page(true));
}

/// Network discovery's line, right under its switch: one row's pitch below it, one row's height however long its words,
/// with no gap of its own before it (the designer, 2026-12-25: one gap lower on network, two rows tall in en turned).
#[test]
fn the_line_under_the_discovery_switch_is_one_row_right_under_it() {
    let (w, h) = (1200.0, 1920.0);
    let place = |line: &str| {
        let mut page: serde_json::Value = serde_json::from_str(include_str!("pages/firewall.json")).unwrap();
        let rows = page["rows"].as_array_mut().unwrap();
        rows.push(json!({"id": "firewall:discovery", "sign": "blank", "text": "network discovery", "tool": null, "more": [], "columns": [], "group": "", "row_kind": "switch",
            "switch": {"on": true, "turn_on": {"name": "printers_discovery_on", "arguments": {}}, "turn_off": {"name": "printers_discovery_off", "arguments": {}}}}));
        rows.push(
            json!({"id": "firewall:discovery:before", "sign": "blank", "text": line, "tool": null, "more": [], "columns": [], "group": "", "muted": true}),
        );
        let mut a = settings(&[("firewall", page)]);
        a.pane_fits = spark_dialog::scene::splits(&M, w);
        a.wide = spark_dialog::scene::wide(&M, w);
        open(&mut a, "network");
        a.size = spark_dialog::scene::size(&a, &M, w, h);
        let s = spark_dialog::scene::build(&a, &nord(), &M, w, h, &[]);
        let y = |x: &str| word(&s, x).1;
        (y("inbound"), y("outbound"), y("network discovery"), y(line), y("wired"))
    };
    let long = "this computer's name is shown on the network";
    let (inbound, outbound, switch, under, wired) = place(long);
    assert!((under - switch - (outbound - inbound)).abs() < 1.0, "right under the switch: {switch} {under}");
    let (.., short_under, short_wired) = place("x");
    assert!((wired - under - (short_wired - short_under)).abs() < 1.0, "one row's height: {under} {wired}");
}

/// On the add page the line under the switch is the switch's own too: right under it, then air, then add by address.
#[test]
fn on_the_add_page_the_air_comes_after_the_line_under_the_switch() {
    let mut a = settings(&[]);
    let page = spark_dialog::model::rows(
        &json!({"title": "add a device", "rows": [
            {"id": "printers:discovery", "sign": "blank", "text": "network discovery", "tool": null, "more": [], "columns": [], "group": "", "row_kind": "switch",
             "switch": {"on": true, "turn_on": {"name": "printers_discovery_on", "arguments": {}}, "turn_off": {"name": "printers_discovery_off", "arguments": {}}}},
            {"id": "printers:discovery:before", "sign": "blank", "text": "this computer's name is shown on the network", "tool": null, "more": [], "columns": [], "group": "", "muted": true},
            {"id": "printers:address", "sign": "blank", "text": "add by address", "tool": {"name": "printers_add", "arguments": {}, "ask": ["address"]}, "more": [], "columns": [], "group": ""},
            {"id": "printers:find", "sign": "blank", "text": "find printers and scanners", "tool": {"name": "printers_look", "arguments": {}}, "more": [], "columns": [], "group": ""}]})
        .to_string(),
    )
    .unwrap();
    let q = a.providers.iter().position(|p| p.label == "printers").unwrap();
    a.view = spark_dialog::app::View::Folder(q, "spark-shell://printers/rows/add".into());
    a.folder = Some((q, "spark-shell://printers/rows/add".into(), page));
    let s = scene_of(&mut a);
    let y = |x: &str| word(&s, x).1;
    let (switch, under, address, find) = (
        y("network discovery"),
        y("this computer's name is shown on the network"),
        y("add by address"),
        y("find printers and scanners"),
    );
    let pitch = find - address;
    assert!((under - switch - pitch).abs() < 1.0, "right under the switch: {switch} {under}");
    assert!(address - under > pitch + 1.0, "air after the line: {under} {address}");
}

/// A long value in the lit row's pane at full screen stands whole over the lines it takes: an account and its server,
/// an address with no space to break at (the designer, 2026-12-25).
#[test]
fn a_long_value_in_the_pane_is_whole() {
    for value in [
        "ada.lovelace at the mail account \u{b7} imap.mail.example-provider.org",
        "https://printers.example.org/ipp/print/office-laser-second-floor",
    ] {
        let pane = network::pane_value_at_1920(value);
        let joined: String = pane.iter().map(|l| l.trim()).collect::<Vec<_>>().join(" ");
        let squeezed: String = joined.split_whitespace().collect();
        assert!(squeezed.contains(&value.split_whitespace().collect::<String>()), "{pane:?}");
        assert!(!joined.contains('\u{2026}'), "{pane:?}");
    }
}
