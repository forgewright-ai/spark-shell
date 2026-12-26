//! Settings in 16 pages (#a6-home-redesign, lines 136 to 146): the founder's merges, every row kept on some page, and
//! network, which holds the firewall since 2026-12-24 and reads it only while it is shown.
mod common;
use common::*;
use serde_json::json;
use spark_dialog::app::{App, Config, Item, Provider, View, SETTINGS, SETTINGS_DEST};
use spark_dialog::draw::Size;
use spark_dialog::settings_tree::{held, page_of, MOVED};
use std::sync::{Arc, Mutex};
use std::time::Duration;

/// Every recorded section as a running provider: home's tree as the box has it.
fn tree() -> App {
    let mut a = App::new(Config::default(), &[]);
    for (label, rows) in page_fixtures() {
        let mut p = Provider::new(&label);
        p.ready = true;
        p.rows = spark_dialog::model::rows(&rows).unwrap_or_else(|| panic!("{label}: its rows"));
        a.providers.push(p);
    }
    a.pixels = true;
    a
}

fn at(a: &App, label: &str) -> usize {
    a.providers.iter().position(|p| p.label == label).unwrap_or_else(|| panic!("{label}"))
}

/// The rows a page shows, by id.
fn shown(a: &mut App, view: View) -> Vec<String> {
    a.view = view;
    a.items()
        .iter()
        .filter_map(|it| match it {
            Item::Row(p, r) => Some(a.providers[*p].rows.rows[*r].id.clone()),
            _ => None,
        })
        .collect()
}

/// Lines 137 to 141: each merged page holds every row of the sections it took in, each section under its heading.
#[test]
fn every_row_of_a_merged_section_is_on_its_page_under_its_heading() {
    let mut a = tree();
    for (label, ..) in SETTINGS {
        let Some(sections) = held(label) else { continue };
        let Some(View::Section(p)) = a.setting_view(SETTINGS.iter().position(|(l, ..)| *l == label).unwrap()) else {
            panic!("{label} opens a section")
        };
        let ids = shown(&mut a, View::Section(p));
        let titles: Vec<String> = a
            .items()
            .iter()
            .filter_map(|it| match it {
                Item::Heading(t) => Some(t.clone()),
                _ => None,
            })
            .collect();
        for s in sections.iter().filter(|s| !spark_dialog::settings_tree::below(s)) {
            let q = at(&a, s);
            for r in a.providers[q].rows.rows.iter() {
                if MOVED.iter().all(|(id, _)| *id != r.id) {
                    assert!(ids.contains(&r.id), "{label}: {} is not on the page", r.id);
                }
            }
            assert!(
                spark_dialog::settings_tree::bare(s) || titles.iter().any(|t| *t == spark_dialog::app::section_name(s)),
                "{label}: no heading {s}: {titles:?}"
            );
        }
        assert_eq!(
            a.title(),
            spark_theme::lang::tr(SETTINGS.iter().find(|(l, ..)| *l == label).unwrap().1),
            "{label}"
        );
    }
}

/// Line 145: every row of a page that moved is on a page of the tree, the one that took its section in or the one the
/// row moved to; the pages that did not move keep their own rows (prep B's baselines).
#[test]
fn every_row_of_the_twenty_four_pages_is_on_some_page() {
    let mut a = tree();
    let mut on_pages: Vec<String> = vec![];
    for i in 0..SETTINGS.len() {
        if let Some(v) = a.setting_view(i) {
            on_pages.extend(shown(&mut a, v));
        }
    }
    for p in 0..a.providers.len() {
        on_pages.extend(shown(&mut a, View::Section(p)));
    }
    on_pages.extend(shown(&mut a, View::Connections));
    let moved = SETTINGS.iter().map(|(l, ..)| *l).filter(|l| held(l).is_some() || *l == "home");
    for label in moved {
        let sections: Vec<&str> = held(label).map(|h| h.to_vec()).unwrap_or_else(|| vec![label]);
        for s in sections {
            let Some(q) = a.providers.iter().position(|p| p.label == s) else { continue };
            for r in a.providers[q].rows.rows.iter() {
                assert!(on_pages.contains(&r.id), "{s}: {} is on no page", r.id);
            }
        }
    }
    // home's model and talk rows are spark's, and only spark's (line 142)
    let h = at(&a, "home");
    let home = shown(&mut a, View::Section(h));
    let spark = shown(&mut a, View::Connections);
    for (id, page) in MOVED {
        assert_eq!(page, "connections");
        assert!(spark.contains(&id.to_string()) && !home.contains(&id.to_string()), "{id}");
    }
    assert_eq!(page_of("microphone"), "output");
}

/// Line 145: the wire contract names every moved row: each row MOVED names is one the provider gives, as recorded.
#[test]
fn every_moved_row_is_one_its_provider_gives() {
    let a = tree();
    for (id, _) in MOVED {
        let section = id.split(':').next().unwrap();
        let p = at(&a, section);
        assert!(a.providers[p].rows.rows.iter().any(|r| r.id == id), "{id} is no row of {section}");
    }
}

/// A section's own name still opens where it is (line 145: every setting keeps its row): the firewall the network
/// page, which opens on it, and the microphone the sound page that took it in; battery is a group on power, no section,
/// so its name opens nothing.
#[test]
fn a_sections_own_name_opens_where_it_is() {
    let a = tree();
    assert_eq!(a.section_named("battery"), None);
    assert_eq!(a.section_named("firewall"), Some(View::Section(at(&a, "firewall"))));
    assert_eq!(a.section_named("microphone"), Some(View::Section(at(&a, "output"))));
    assert_eq!(a.section_named("touchpad"), Some(View::Section(at(&a, "keyboard"))));
    assert_eq!(a.section_named("nothing"), None);
}

/// Line 136: in the window, settings' foot names the pages that do not fit.
#[test]
fn the_settings_foot_names_the_pages_cut() {
    let mut a = tree();
    a.view = View::Dest(SETTINGS_DEST);
    let s = frame(&mut a, 600.0, 900.0);
    let foot = words(&s).into_iter().find(|w| w.0.contains(" more")).expect("a foot under the cut list");
    let (count, names) = foot.0.split_once(" more: ").unwrap_or_else(|| panic!("no names: {:?}", foot.0));
    let names: Vec<&str> = names.split(", ").collect();
    assert_eq!(count.parse::<usize>().unwrap(), names.len());
    assert_eq!(names.last(), Some(&"spark"), "the last page is the last named");
    let drawn = words(&s);
    assert!(
        names.iter().all(|n| !drawn.iter().any(|w| w.0 == *n && w.3 == Size::Main)),
        "a named page is not drawn too"
    );
}

/// Line 142: the model's page is a level under spark; spark is named so on the list and over its page.
#[test]
fn spark_holds_the_connections_and_the_model() {
    let mut a = tree();
    a.view = View::Dest(SETTINGS_DEST);
    let last = a.items().into_iter().rev().find_map(|it| match it {
        Item::Setting(i) => Some(SETTINGS[i].1),
        _ => None,
    });
    assert_eq!(last, Some("spark"));
    a.view = View::Connections;
    assert_eq!(a.title(), "spark");
    assert!(a.items().iter().any(|it| matches!(it, Item::OpenModels)));
    // the model's page and talk's read "spark / model" and "spark / talk" on the path line
    for (view, here) in [(View::Models, "model"), (View::Talk, "talk")] {
        a.view = view;
        let p = a.path().expect("a path line");
        assert_eq!((p.parent.as_str(), p.here.as_str()), ("spark", here));
    }
}

/// The firewall on network (decision 11, 2026-12-24): its switch is on the page, so network reads it, a read that may ask
/// for authorization; leaving the page ends the read and asks nothing more.
#[test]
fn network_reads_the_firewall_only_while_it_is_shown() {
    let state = std::env::temp_dir().join(format!("a3-firewall-{}", std::process::id()));
    std::fs::create_dir_all(state.join("spark-shell")).unwrap();
    std::env::set_var("XDG_STATE_HOME", &state);
    let labels = ["wired", "vpn", "firewall"];
    let (mut app, rx, tx) = app_with(&labels);
    let firewall = Arc::new(Mutex::new(Vec::<String>::new()));
    for (i, name) in labels.into_iter().enumerate() {
        let seen = firewall.clone();
        app.servers.push(stub(
            i,
            name,
            Box::new(move |v, send| {
                if name == "firewall" {
                    if let Some(m) = v["method"].as_str() {
                        seen.lock().unwrap().push(m.into());
                    }
                }
                let rows = json!({"rows": [{"id": format!("{name}:row"), "text": name}]});
                if let Some(r) = ordinary(name, v, &json!([]), &rows) {
                    send(r);
                }
            }),
            tx.clone(),
        ));
    }
    app.start();
    assert!(pump(&mut app, &rx, |a| a.providers.iter().all(|p| p.ready)));
    firewall.lock().unwrap().clear();
    app.view = View::Dest(SETTINGS_DEST);
    let row = app
        .picks()
        .iter()
        .position(|it| matches!(it, Item::Setting(i) if SETTINGS[*i].1 == "network"))
        .expect("network");
    app.light(row);
    app.enter();
    assert_eq!(app.view, View::Section(2), "network opens on its first group, the firewall");
    pump_for(&mut app, &rx, Duration::from_millis(300), |_| false);
    let reads: Vec<String> = firewall.lock().unwrap().iter().filter(|m| m.starts_with("resources/")).cloned().collect();
    assert!(
        reads.iter().any(|m| m == "resources/read"),
        "network shows the firewall's switch: it reads it {reads:?}"
    );
    assert!(app.providers.iter().all(|p| p.subscribed.is_some()), "the firewall, wired and vpn are one page");
    firewall.lock().unwrap().clear();
    app.view = View::Dest(SETTINGS_DEST);
    pump_for(&mut app, &rx, Duration::from_millis(300), |_| false);
    let after: Vec<String> = firewall.lock().unwrap().clone();
    assert!(
        after.iter().all(|m| m != "resources/read") && app.providers[2].subscribed.is_none(),
        "left, the firewall is not read: {after:?}"
    );
    let _ = std::fs::remove_dir_all(&state);
}

/// Red's rule from arc 1's battery bug: on a merged page, a switch of a section the page took in turns through its own
/// section's provider, and its answer turns it on the page. Sound with the microphone, input with the touchpad,
/// printing with scanners, accounts with passwords, network with VPN, and spark with home's model.
#[test]
fn a_moved_switch_turns_through_its_own_section() {
    for (labels, view, moved) in [
        (&["output", "microphone", "media"][..], 0, "microphone"),
        (&["keyboard", "mouse", "touchpad"][..], 0, "touchpad"),
        (&["printers", "scanners"][..], 0, "scanners"),
        (&["passwords", "accounts"][..], 1, "passwords"),
        (&["wired", "vpn"][..], 0, "vpn"),
        (&["home"][..], usize::MAX, "home"),
    ] {
        let (mut app, rx, tx) = app_with(labels);
        let calls = Arc::new(Mutex::new(Vec::<(String, String)>::new()));
        for (i, name) in labels.iter().copied().enumerate() {
            let id = if name == "home" {
                "home:row:model".to_string()
            } else {
                format!("{name}:switch:x")
            };
            let row = move |on: bool, text: &str| {
                let set = |to: &str| json!({"name": format!("{name}_x"), "arguments": {"state": to}});
                json!({"title": name, "rows": [{"id": id, "text": text, "sign": "blank", "tool": null, "more": [],
                    "columns": [], "switch": {"on": on, "turn_on": set("on"), "turn_off": set("off")}}]})
            };
            let tools = json!([{"name": format!("{name}_x"), "title": "x", "annotations": {"destructiveHint": false},
                "inputSchema": {"type": "object", "properties": {"state": {"type": "string"}}}}]);
            let seen = calls.clone();
            app.servers.push(stub(
                i,
                name,
                Box::new(move |v, send| {
                    if v["method"] == "tools/call" {
                        seen.lock()
                            .unwrap()
                            .push((name.to_string(), v["params"]["name"].as_str().unwrap_or("").to_string()));
                        let rows = row(v["params"]["arguments"]["state"] == "on", "answered");
                        return send(json!({"jsonrpc": "2.0", "id": v["id"], "result": {"content": [], "isError": false,
                            "structuredContent": {"receipt": "done", "rows": rows}}}));
                    }
                    if let Some(r) = ordinary(name, v, &tools, &row(false, "read")) {
                        send(r);
                    }
                }),
                tx.clone(),
            ));
        }
        app.start();
        assert!(pump(&mut app, &rx, |a| a.providers.iter().all(|p| p.ready && !p.tools.is_empty())), "{moved}");
        app.came_from = vec![View::Home, View::Dest(SETTINGS_DEST)];
        app.view = if view == usize::MAX { View::Connections } else { View::Section(view) };
        let q = labels.iter().position(|l| *l == moved).unwrap();
        let at = app
            .picks()
            .iter()
            .position(|it| matches!(it, Item::Row(p, _) if *p == q))
            .unwrap_or_else(|| panic!("{moved} on its page"));
        (app.in_list, app.sel) = (true, at);
        app.enter();
        let on = |a: &App| a.providers[q].rows.rows[0].switch.as_ref().is_some_and(|s| s.on);
        assert!(pump(&mut app, &rx, |a| !a.under_way() && !calls.lock().unwrap().is_empty()), "{moved}: called");
        pump_for(&mut app, &rx, Duration::from_millis(300), |_| false);
        assert!(on(&app), "{moved}: on");
        assert_eq!(app.providers[q].rows.rows[0].text, "answered", "{moved}: its section's answer is its rows");
        assert_eq!(
            *calls.lock().unwrap(),
            [(moved.to_string(), format!("{moved}_x"))],
            "{moved}: its own section ran it"
        );
    }
}

/// Group six: the row each page opens on. Home dialog on text size, spark on model, help on its first part.
#[test]
fn group_six_pages_open_on_their_first_row() {
    let home = page_app("home", &std::fs::read_to_string(format!("{PAGES}/home.json")).unwrap(), 600.0, 834.0);
    let Item::Row(p, r) = home.picks()[home.sel] else {
        panic!("{:?}", home.picks()[home.sel])
    };
    assert_eq!(home.providers[p].rows.rows[r].text, "text size", "home dialog");
    let mut spark = page_app("home", &std::fs::read_to_string(format!("{PAGES}/home.json")).unwrap(), 600.0, 834.0);
    spark.view = View::Connections;
    spark.rest_light();
    assert_eq!(spark.picks()[spark.sel], Item::OpenModels, "spark");
    let mut help = App::new(Config::default(), &[]);
    help.view = View::Help;
    help.came_from = vec![View::Home];
    help.rest_light();
    assert_eq!(help.picks()[help.sel], Item::HelpPart("apps and windows".into()), "help");
}

/// A merged page's section whose first group has no name stands under no heading of its own (group four): accounts'
/// users first, then its own groups by their names, then passwords under its name.
#[test]
fn a_section_whose_first_group_is_unnamed_draws_no_heading_of_its_own() {
    let mut a = App::new(Config::default(), &[]);
    for (label, rows) in [
        (
            "accounts",
            json!([{"id": "accounts:ada", "text": "ada", "group": ""}, {"id": "accounts:new", "text": "add a user", "group": ""},
            {"id": "accounts:password", "text": "change password", "group": "your account"}]),
        ),
        ("passwords", json!([{"id": "passwords:keyring", "text": "keyring"}])),
    ] {
        let mut p = Provider::new(label);
        p.ready = true;
        p.rows = spark_dialog::model::rows(&json!({"title": label, "rows": rows}).to_string()).unwrap();
        a.providers.push(p);
    }
    let heads: Vec<String> = a
        .section_items(0)
        .into_iter()
        .filter_map(|it| match it {
            Item::Heading(h) => Some(h),
            _ => None,
        })
        .collect();
    assert_eq!(heads, ["your account", "passwords"], "no accounts heading over the users");
}
