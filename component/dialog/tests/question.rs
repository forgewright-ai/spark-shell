//! The question a step asks before it runs: plain words on every one, the thing named, never the command.
use serde_json::json;
use spark_dialog::model::{self, Call, Row};
use spark_dialog::question::of;

fn call(name: &str, args: serde_json::Value) -> Call {
    model::call(&json!({"name": name, "arguments": args})).unwrap()
}

fn rows(rows: serde_json::Value) -> Vec<Row> {
    model::rows(&json!({"title": "t", "rows": rows}).to_string()).unwrap().rows
}

/// Every tool rows.sh lets ask (destructive, or a grant) has a question here: a new one fails this until it has its words.
#[test]
fn every_step_that_can_ask_has_its_question_in_plain_words() {
    let specs = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/../../src/rows.sh")).unwrap();
    // asked in a form of their own, or never shown as a question: a purge names its files, a VPN's form is its review
    let own = [
        "files_purge",
        "vpn_prepare_wireguard",
        "vpn_prepare_openvpn",
        "vpn_prepare_import",
        "vpn_import_cancel",
    ];
    let mut seen = 0;
    for line in specs.lines() {
        let Some((names, rest)) = line.trim().split_once(") ") else { continue };
        if !names
            .split('|')
            .all(|n| n.contains('_') && n.bytes().all(|b| b.is_ascii_lowercase() || b == b'_'))
            || !rest.contains("_td=")
        {
            continue;
        }
        let family = names.starts_with("vpn_") || names.starts_with("firewall_"); // their hints stand at the top of the family
        let hints = rest
            .split("_th=")
            .nth(1)
            .and_then(|h| h.split(' ').next())
            .unwrap_or(if family { "fda" } else { "" });
        if !hints.contains(['d', 'a']) {
            continue;
        }
        for name in names.split('|').filter(|n| !own.contains(n)) {
            let args = json!({"name": "x", "address": "192.0.2.2/24", "servers": "1.1.1.1", "group": "g", "state": "on", "layout": "br", "job": "x", "zone": "x", "inbound": "drop", "outbound": "accept", "verdict": "accept", "direction": "input", "protocol": "tcp", "port": "22", "rule": "x", "date": "2026-12-24", "time": "14:05"});
            let q = of(&call(name, args), &[]).unwrap_or_else(|| panic!("{name} asks with its command's words"));
            assert!(q.heading.ends_with('?') && q.heading.starts_with(char::is_uppercase), "{name}: {}", q.heading);
            assert!(
                !q.heading.contains(['%', '_']) && !q.verb.contains(['%', '_']),
                "{name}: {} / {}",
                q.heading,
                q.verb
            );
            // a verb of three words at most; a question of three answers says each one's whole consequence
            let three = spark_dialog::question::other(&call(name, json!({"name": "x"}))).is_some();
            assert!(!q.verb.is_empty() && (three || q.verb.split(' ').count() <= 3), "{name}: {}", q.verb);
            seen += 1;
        }
    }
    assert!(seen >= 50, "{seen} steps read from rows.sh");
}

/// The clock's own steps say the value they set, and turning set automatically off says so.
#[test]
fn the_clock_steps_say_what_they_set() {
    let q = of(&call("time_date", json!({"date": "2026-12-24"})), &[]).unwrap();
    assert_eq!((q.heading.as_str(), q.verb.as_str()), ("Set the date to 2026-12-24?", "change"));
    let q = of(&call("time_time", json!({"time": "2:05 pm"})), &[]).unwrap();
    assert_eq!(q.heading, "Set the time to 2:05 pm?");
    assert_eq!(
        of(&call("time_auto", json!({"state": "on"})), &[]).unwrap().heading,
        "Set the time automatically?"
    );
    assert_eq!(of(&call("time_auto", json!({"state": "off"})), &[]).unwrap().heading, "Set the time by hand?");
}

#[test]
fn a_question_names_what_its_row_says() {
    let id = format!("bt:{}", "ab".repeat(32));
    let r = rows(json!([
        {"id": "a", "text": "br", "columns": ["Portuguese (Brazil)"], "more": [{"name": "keyboard_remove", "arguments": {"layout": "br"}}]},
        {"id": "b", "text": "MAJOR V", "tool": {"name": "bluetooth_connect", "arguments": {"name": id}}, "more": [{"name": "bluetooth_forget", "arguments": {"name": id}}]}
    ]));
    let r: Vec<&Row> = r.iter().collect();
    let q = of(&call("keyboard_remove", json!({"layout": "br"})), &r).unwrap();
    assert_eq!(
        (q.heading.as_str(), q.verb.as_str()),
        ("Remove the Portuguese (Brazil) keyboard layout?", "remove")
    );
    assert_eq!(
        of(&call("bluetooth_forget", json!({"name": id})), &r).unwrap().heading,
        "Forget the device MAJOR V?"
    );
    // an id no row names is said by no plain question: the step's own line stands
    assert!(of(&call("bluetooth_forget", json!({"name": format!("bt:{}", "cd".repeat(32))})), &r).is_none());
}

/// What a planned step would set is in its question: a server or a gateway is never left out.
#[test]
fn a_question_says_the_values_it_sets() {
    let q = of(
        &call("wired_address", json!({"device": "x", "address": "192.0.2.9/24", "gateway": "192.0.2.1"})),
        &[],
    )
    .unwrap();
    assert!(q.heading.contains("192.0.2.9/24") && q.note.unwrap().contains("192.0.2.1"));
    assert!(of(&call("wifi_dns", json!({"device": "x", "servers": "6.6.6.6"})), &[])
        .unwrap()
        .heading
        .contains("6.6.6.6"));
    let q = of(
        &call(
            "firewall_rule",
            json!({"target": "t", "rule": "new", "direction": "input", "verdict": "accept", "protocol": "tcp", "port": "22", "interface": "eth0"}),
        ),
        &[],
    )
    .unwrap();
    assert_eq!(
        (q.heading.as_str(), q.note.as_deref()),
        ("Add the firewall rule accept inbound tcp?", Some("port 22, eth0"))
    );
    assert_eq!(q.verb, "add");
    // a rule that is there already is changed, and the question names it as its row does
    let held = rows(json!([{"id": "r", "text": "input accept tcp", "columns": ["port 22", "eth0"],
        "tool": {"name": "firewall_rule", "arguments": {"target": "t", "rule": "r1"}},
        "more": [{"name": "firewall_remove_rule", "arguments": {"target": "t", "rule": "r1"}, "said": "remove rule"}]}]));
    let change = json!({"target": "t", "rule": "r1", "direction": "input", "verdict": "drop", "protocol": "tcp", "port": 443, "interface": ""});
    let q = of(&call("firewall_rule", change.clone()), &held.iter().collect::<Vec<_>>()).unwrap();
    assert_eq!(
        (q.heading.as_str(), q.verb.as_str(), q.note.as_deref()),
        (
            "Change the firewall rule input accept tcp port 22 eth0?",
            "change",
            Some("it becomes drop inbound tcp, port 443, all interfaces")
        )
    );
    let q = of(
        &call(
            "firewall_rule",
            json!({"target": "t", "rule": "new", "direction": "input", "verdict": "accept", "protocol": "tcp", "port": 0, "interface": ""}),
        ),
        &[],
    )
    .unwrap();
    assert_eq!(q.note.as_deref(), Some("all ports, all interfaces"), "an open port is never left unsaid");
    let q = of(&call("vpn_dns", json!({"profile": "work", "servers": ["6.6.6.6"]})), &[]).unwrap();
    assert_eq!(
        (q.heading.as_str(), q.note.as_deref()),
        ("Change the DNS servers of the VPN work?", Some("servers 6.6.6.6"))
    );
    assert_eq!(
        of(&call("firewall_defaults", json!({"target": "t", "inbound": "accept", "outbound": "drop"})), &[])
            .unwrap()
            .note
            .unwrap(),
        "inbound accept, outbound drop"
    );
    let q = of(&call("accounts_remove", json!({"name": "ada", "home": "delete"})), &[]).unwrap();
    assert_eq!(q.heading, "Remove the account ada and its home folder?");
}

/// Each name stands in its own place, whatever it holds: a name with %s in it never takes the next name's place.
#[test]
fn a_question_fills_its_names_in_one_pass() {
    for (who, group) in [("cafe %s", "wlan0"), ("100%", "%d"), ("back\\", "it's \"q\""), ("two\nlines", "%s%s")] {
        let q = of(&call("accounts_member_remove", json!({"name": who, "group": group})), &[]).unwrap();
        assert_eq!(q.heading, format!("Take {who} out of the group {group}?"));
    }
}

/// A printer found on the network is asked about by its name, decoded for display alone; the call keeps the address
/// (a real Debian, 2026-12-25: "Adicionar a impressora ipps://Impressora%20Teste._ipps._tcp.local/?").
#[test]
fn a_printers_add_names_the_printer_as_a_person_reads_it() {
    use spark_dialog::question::printer_shown;
    assert_eq!(printer_shown("ipps://Impressora%20Teste._ipps._tcp.local/"), "Impressora Teste");
    assert_eq!(
        printer_shown("dnssd://Impressora%20S%C3%A3o%20Jo%C3%A3o%20(n%C2%BA%202)._ipp._tcp.local/?uuid=1"),
        "Impressora S\u{e3}o Jo\u{e3}o (n\u{ba} 2)"
    );
    // codes that decode to control or direction characters show without them
    assert_eq!(printer_shown("ipp://Evil%E2%80%AEtxt.exe%0A%1B[2J._ipp._tcp.local/"), "Eviltxt.exe[2J");
    // a typed address, as typed
    assert_eq!(printer_shown("ipp://192.0.2.20/ipp/print"), "ipp://192.0.2.20/ipp/print");
    assert_eq!(printer_shown("printer.local"), "printer.local");
    let call = call("printers_add", json!({"address": "ipps://Impressora%20Teste._ipps._tcp.local/"}));
    let q = of(&call, &[]).unwrap();
    assert!(q.heading.contains("Impressora Teste") && !q.heading.contains("%20"), "{}", q.heading);
    assert_eq!(
        call.arguments["address"], "ipps://Impressora%20Teste._ipps._tcp.local/",
        "the address used stays the raw one"
    );
}

/// A printer from the list says where it is under its name before it is added; one typed has no such line (the address is
/// what was typed).
#[test]
fn a_found_printer_s_question_shows_its_address_under_the_name() {
    let uri = "dnssd://HP%20DeskJet%202800%20series%20%5BA6D4D3%5D._ipp._tcp.local/?uuid=1";
    let found = rows(json!([{"id": "printers:found:x", "text": "HP DeskJet 2800 series [A6D4D3]",
        "tool": {"name": "printers_add", "arguments": {"address": uri}}}]));
    let listed: Vec<&Row> = found.iter().collect();
    let q = of(&call("printers_add", json!({"address": uri})), &listed).unwrap();
    assert_eq!(
        q.note.as_deref(),
        Some("address: HP DeskJet 2800 series [A6D4D3]._ipp._tcp.local"),
        "unresolved: its own"
    );
    // resolved by its provider: the numeric address, never the service's ._ipp._tcp.local name (the designer)
    let resolved = rows(json!([{"id": "printers:found:x", "text": "HP DeskJet 2800 series [A6D4D3]", "at": "192.0.2.30",
        "tool": {"name": "printers_add", "arguments": {"address": uri}}}]));
    let listed_at: Vec<&Row> = resolved.iter().collect();
    let q = of(&call("printers_add", json!({"address": uri})), &listed_at).unwrap();
    assert_eq!(q.note.as_deref(), Some("address: 192.0.2.30"));
    // the question names the row's printer, and a socket's address is the line under it alone
    let sock = rows(json!([{"id": "printers:found:s", "text": "Brother HL-L2350DW series",
        "tool": {"name": "printers_add", "arguments": {"address": "socket://198.51.100.30:9100"}}}]));
    let listed_sock: Vec<&Row> = sock.iter().collect();
    let q = of(&call("printers_add", json!({"address": "socket://198.51.100.30:9100"})), &listed_sock).unwrap();
    assert_eq!(
        (q.heading.as_str(), q.note.as_deref()),
        ("Add the printer Brother HL-L2350DW series?", Some("address: 198.51.100.30:9100"))
    );
    let q = of(&call("printers_add", json!({"address": "ipp://192.0.2.20/ipp/print"})), &listed).unwrap();
    assert_eq!(q.note, None, "typed: no address line");
    // typed: a printer, a scanner or both may answer there, so the question names no kind (the writer, 2026-12-25)
    assert_eq!(q.heading, "Add the device at ipp://192.0.2.20/ipp/print?");
    // a name from the network cannot turn or hide the words: control and direction characters go
    let odd = "ipp://a%E2%80%AEb%0A.local/ipp/print";
    let found = rows(json!([{"id": "p", "text": "a", "tool": {"name": "printers_add", "arguments": {"address": odd}}}]));
    let listed: Vec<&Row> = found.iter().collect();
    assert_eq!(
        of(&call("printers_add", json!({"address": odd})), &listed).unwrap().note.as_deref(),
        Some("address: ab.local")
    );
}

/// Remove on a printer's page and on a scanner's kept by address: each named as its page names it, never by its queue
/// or device name (the designer, 2026-12-25: one name everywhere; "remove scanner" with the look of "remove printer").
#[test]
fn remove_names_the_printer_and_the_scanner_as_their_pages_do() {
    use spark_dialog::question::of_on;
    let page = rows(json!([
        {"id": "printers:192_0_2_20:test", "text": "print a test page", "tool": {"name": "printers_test", "arguments": {"name": "192_0_2_20"}, "said": "print"}},
        {"id": "printers:192_0_2_20:remove", "text": "remove printer", "tool": {"name": "printers_remove", "arguments": {"name": "192_0_2_20"}}}]));
    let listed: Vec<&Row> = page.iter().collect();
    let q = of_on(
        &call("printers_remove", json!({"name": "192_0_2_20"})),
        &listed,
        Some("Brother HL-L2350DW series"),
    )
    .unwrap();
    assert_eq!(
        (q.heading.as_str(), q.verb.as_str()),
        ("Remove the printer Brother HL-L2350DW series?", "remove")
    );
    let id = "escl:http://192.0.2.40:8080";
    let page = rows(json!([
        {"id": "scanners:scan:document", "text": "scan a document with Office scanner", "tool": {"name": "scanners_document", "arguments": {"scanner": id}}},
        {"id": "scanners:remove", "text": "remove scanner", "tool": {"name": "scanners_remove", "arguments": {"scanner": id}}}]));
    let listed: Vec<&Row> = page.iter().collect();
    let q = of_on(&call("scanners_remove", json!({"scanner": id})), &listed, Some("Office scanner")).unwrap();
    assert_eq!(
        (q.heading.as_str(), q.verb.as_str(), q.note.as_deref()),
        ("Remove the scanner Office scanner?", "remove", None)
    );
    // a remove proposed for another printer than the page's is named as before, never by this page's title
    let q = of_on(&call("printers_remove", json!({"name": "Desk"})), &listed, Some("Office scanner")).unwrap();
    assert!(!q.heading.contains("Office scanner"), "{}", q.heading);
}
