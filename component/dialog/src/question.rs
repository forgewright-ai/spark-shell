//! The question a step asks before it runs, in plain words: what will happen to what, the choice, and what it costs. A
//! step's command is never its question; a step with no words here keeps its own line.
use serde_json::Value;
use spark_theme::lang::{fill, tr, trc, trf};

use crate::model::{Call, Row};

pub struct Question {
    /// What will happen, a question: "Remove the printer Office?"
    pub heading: String,
    /// The choice that does it: "remove".
    pub verb: String,
    /// What it costs, or what comes after.
    pub note: Option<String>,
}

/// An id no person reads: a digest, or a name that ends in one.
fn opaque(s: &str) -> bool {
    s.rsplit([':', '/', '-'])
        .next()
        .is_some_and(|t| t.len() >= 16 && t.bytes().all(|b| b.is_ascii_hexdigit()))
}

/// An argument's value as a person reads it.
fn shown(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Array(a) => a.iter().map(shown).collect::<Vec<_>>().join(" "),
        v => v.to_string(),
    }
}

/// Every value a step sets but the thing it sets them on, each with its name.
fn values(call: &Call, but: &str) -> Option<String> {
    let all = call.arguments.iter().filter(|(k, v)| k.as_str() != but && !v.is_null() && !shown(v).is_empty());
    let said: Vec<String> = all.map(|(k, v)| format!("{} {}", tr(&k.replace('_', " ")), shown(v))).collect();
    (!said.is_empty()).then(|| said.join(", "))
}

/// The argument that names what a step acts on.
fn subject(call: &Call) -> Option<(&str, &str)> {
    const KEYS: [&str; 12] = [
        "rule", "name", "layout", "address", "job", "id", "profile", "zone", "device", "target", "prepared", "scanner",
    ];
    KEYS.iter().find_map(|k| call.arguments.get(*k).and_then(Value::as_str).map(|v| (*k, v)))
}

/// What the step acts on, as its row says it: a row that holds the step among its own, then the row whose step acts on
/// the same thing; else the argument itself, where a person can read it.
fn name_of(call: &Call, rows: &[&Row]) -> Option<String> {
    let (key, value) = subject(call)?;
    let holds = |c: &Call| c.arguments.get(key).and_then(Value::as_str) == Some(value);
    let row = rows.iter().find(|r| r.more.iter().chain(r.delete.iter()).any(holds)).or_else(|| {
        rows.iter()
            .find(|r| r.tool.as_ref().is_some_and(|t| t.said.is_some() && t.name != call.name && holds(t)))
    });
    match row {
        // a layout's row says its code, and its name beside it
        Some(r) if call.name == "keyboard_remove" => Some(r.columns.first().filter(|c| !c.is_empty()).unwrap_or(&r.text).clone()),
        // a firewall's rule, whose port and interface are what tells it from the next
        Some(r) if matches!(call.name.as_str(), "firewall_remove_rule" | "firewall_rule") => {
            Some(std::iter::once(&r.text).chain(&r.columns).cloned().collect::<Vec<_>>().join(" "))
        }
        Some(r) => Some(r.text.clone()),
        None => (!opaque(value)).then(|| value.to_string()),
    }
}

/// A printer's address as the question shows it, for display only. A service found on the network
/// (ipps://Impressora%20Teste._ipps._tcp.local/) is its name: the host's percent codes decoded, the scheme, the path and
/// the service suffix gone. Any other address is shown as typed. Control and direction characters go after decoding,
/// so no code can turn or hide the words around it (the security reviewer, 2026-12-25).
pub fn printer_shown(address: &str) -> String {
    let service = address.split_once("://").and_then(|(_, rest)| {
        let host = rest.split(['/', '?', '#']).next().unwrap_or(rest);
        let host = decoded(host);
        let at = host
            .find("._ipp")
            .or_else(|| host.find("._pdl-datastream"))
            .or_else(|| host.find("._printer"))?;
        host[at..].contains("._tcp").then(|| host[..at].to_string())
    });
    let bidi = |c: &char| matches!(*c as u32, 0x061C | 0x200E | 0x200F | 0x202A..=0x202E | 0x2066..=0x2069);
    service
        .unwrap_or_else(|| address.to_string())
        .chars()
        .filter(|c| !c.is_control() && !bidi(c))
        .collect()
}

/// A found printer's address as its question shows it under the name: the host of its URI, percent codes decoded (a
/// service found by name keeps its ._ipp._tcp.local, the address CUPS uses), control and direction characters gone.
pub fn printer_address(address: &str) -> String {
    let host = address
        .split_once("://")
        .map(|(_, rest)| rest.split(['/', '?', '#']).next().unwrap_or(rest))
        .unwrap_or(address);
    let bidi = |c: &char| matches!(*c as u32, 0x061C | 0x200E | 0x200F | 0x202A..=0x202E | 0x2066..=0x2069);
    decoded(host).chars().filter(|c| !c.is_control() && !bidi(c)).collect()
}

/// Percent codes decoded as UTF-8; a code that is not one stays as it was.
fn decoded(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        let hex = |c: u8| (c as char).to_digit(16);
        if b[i] == b'%' && i + 2 < b.len() {
            if let (Some(h), Some(l)) = (hex(b[i + 1]), hex(b[i + 2])) {
                out.push((h * 16 + l) as u8);
                i += 3;
                continue;
            }
        }
        out.push(b[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// The other answer a question has beside its verb, and the step it runs: an account's remove asks whether its home
/// folder is kept or deleted, kept being the verb (page-changes, accounts 5).
pub fn other(call: &Call) -> Option<(String, Call)> {
    match call.name.as_str() {
        "accounts_remove" if call.arguments.get("home").and_then(Value::as_str) != Some("delete") => {
            let mut c = call.clone();
            c.arguments.insert("home".into(), Value::String("delete".into()));
            Some((tr("remove and delete the home folder"), c))
        }
        _ => None,
    }
}

/// The question of a step on a page's rows. None where the step has no words here, or names something no row and no
/// argument says in words: its line is shown then, so nothing runs unnamed.
/// The address line under a found printer's name: the numeric address its provider resolved, else its row's own
/// address; none for one typed.
fn found_at(call: &Call, rows: &[&Row]) -> Option<String> {
    let address = call.arguments.get("address").and_then(Value::as_str)?;
    found(call, rows).map(|r| trf("address: %s", &printer_address(r.at.as_deref().unwrap_or(address))))
}

/// The row of the add page that lists this printer: its name is the question's, its address the line under it.
fn found<'a>(call: &Call, rows: &[&'a Row]) -> Option<&'a Row> {
    let address = call.arguments.get("address").and_then(Value::as_str)?;
    rows.iter().copied().find(|r| {
        r.tool
            .as_ref()
            .is_some_and(|t| t.name == "printers_add" && t.arguments.get("address").and_then(Value::as_str) == Some(address))
    })
}

pub fn of(call: &Call, rows: &[&Row]) -> Option<Question> {
    of_on(call, rows, None)
}

/// The question of a step taken on a page titled `page`: a printer's or a scanner's remove names the thing as its page
/// does (the designer, 2026-12-25: one name everywhere, never the queue's or the device's).
pub fn of_on(call: &Call, rows: &[&Row], page: Option<&str>) -> Option<Question> {
    let arg = |k: &str| call.arguments.get(k).and_then(Value::as_str).filter(|v| !v.is_empty());
    let lost = || Some(tr("unsaved work is lost"));
    let drops = || Some(tr("the connection may drop"));
    let never = || Some(tr("this can't be undone"));
    let again = || Some(tr("you can add it again"));
    // the steps that act on one thing only
    let alone = match call.name.as_str() {
        "power_shutdown" => Some((tr("Shut the machine down?"), tr("shut down"), Some(tr("everything open closes")))),
        "power_restart" => Some((tr("Restart the machine?"), tr("restart"), Some(tr("everything open closes")))),
        "power_logout" => Some((tr("Log out?"), tr("log out"), Some(tr("every window closes")))),
        "files_empty" => Some((tr("Empty the trash?"), tr("empty the trash"), Some(tr("everything in it is deleted for good")))),
        "time_auto" if arg("state") == Some("off") => Some((tr("Set the time by hand?"), tr("turn off"), None)),
        "time_auto" => Some((tr("Set the time automatically?"), tr("turn on"), Some(tr("the clock syncs again")))),
        "wifi_power" if arg("state") == Some("off") => Some((tr("Turn off wi-fi?"), tr("turn off"), None)),
        "wifi_power" => Some((tr("Turn on wi-fi?"), tr("turn on"), None)),
        "bluetooth_power" if arg("state") == Some("off") => Some((tr("Turn off bluetooth?"), tr("turn off"), None)),
        "bluetooth_power" => Some((tr("Turn on bluetooth?"), tr("turn on"), None)),
        "wired_auto" | "wifi_auto" => Some((tr("Get the address automatically?"), tr("change"), drops())),
        "wired_method" | "wifi_method" if arg("method") == Some("link-local") => Some((tr("Use a link-local address only?"), tr("change"), drops())),
        "wired_method" | "wifi_method" => {
            let family = if arg("device").is_some_and(|d| d.starts_with("net6:")) {
                "ipv6"
            } else {
                "ipv4"
            };
            Some((trf("Turn off %s?", family), tr("turn off"), drops()))
        }
        "wired_restore" | "wifi_restore" => Some((tr("Put the ip address back as it was?"), trc("hint", "put back"), drops())),
        "firewall_enable" => Some((tr("Turn the firewall on?"), tr("turn on"), Some(tr("it goes back unless you keep it")))),
        "firewall_disable" => Some((tr("Turn the firewall off?"), tr("turn off"), Some(tr("it goes back unless you keep it")))),
        "firewall_reconcile" | "firewall_adopt" => Some((
            tr("Take the firewall as it is now?"),
            tr("take it"),
            Some(tr("the change that was cut short can't be undone")),
        )),
        "firewall_confirm" => Some((tr("Keep the firewall as it is now?"), tr("keep it"), None)),
        "firewall_cancel" | "firewall_undo" => Some((tr("Put the firewall back as it was?"), trc("hint", "put back"), None)),
        "vpn_restore" => Some((tr("Put the vpn back as it was?"), trc("hint", "put back"), drops())),
        "scanners_discard" => Some((tr("Throw the scanned pages away?"), tr("throw away"), never())),
        _ => None,
    };
    if let Some((heading, verb, note)) = alone {
        return Some(Question { heading, verb, note });
    }
    // the firewall's policy: every value it would set is in the question
    let verdict = |k: &str| arg(k).map(tr);
    if let ("firewall_defaults", Some(i), Some(o)) = (call.name.as_str(), verdict("inbound"), verdict("outbound")) {
        return Some(Question {
            heading: tr("Change what the firewall lets through?"),
            verb: tr("change"),
            note: Some(format!("{}, {}", trf("inbound %s", &i), trf("outbound %s", &o))),
        });
    }
    if let ("firewall_rule", Some(v), Some(d)) = (call.name.as_str(), verdict("verdict"), arg("direction")) {
        let d = if d == "input" { tr("inbound") } else { tr("outbound") };
        // no port and no interface named is every one of them, and the question says so
        let port = call.arguments.get("port").map(shown).filter(|p| !p.is_empty() && p != "0" && p != "null");
        let port = port.map_or_else(|| tr("all ports"), |p| trf("port %s", &p));
        let through = arg("interface").map_or_else(|| tr("all interfaces"), str::to_string);
        let rule = [v, d, arg("protocol").unwrap_or("any").to_string()].join(" ");
        if arg("rule") == Some("new") {
            return Some(Question {
                heading: trf("Add the firewall rule %s?", &rule),
                verb: tr("add"),
                note: Some(format!("{port}, {through}")),
            });
        }
        // a rule that is there already: the question names it as its row does, and the note says what it becomes
        return Some(Question {
            heading: trf("Change the firewall rule %s?", &name_of(call, rows)?),
            verb: tr("change"),
            note: Some(trf("it becomes %s", &format!("{rule}, {port}, {through}"))),
        });
    }
    // the clock set by hand: the date or the time it takes is the question
    if let ("time_date" | "time_time", Some(to)) = (call.name.as_str(), arg("date").or_else(|| arg("time"))) {
        let heading = if call.name == "time_date" {
            trf("Set the date to %s?", to)
        } else {
            trf("Set the time to %s?", to)
        };
        return Some(Question {
            heading,
            verb: tr("change"),
            note: None,
        });
    }
    // the addresses: what will be set is the question
    if let ("wired_address" | "wifi_address" | "wired_dns" | "wifi_dns", Some(to)) = (call.name.as_str(), arg("address").or_else(|| arg("servers"))) {
        let heading = match call.name.ends_with("_dns") {
            true if to == "auto" => tr("Use automatic dns servers?"),
            true => trf("Use the dns servers %s?", to),
            false => trf("Set the address to %s?", to),
        };
        let note = match arg("gateway") {
            Some(g) => Some(trf("gateway %s, the connection may drop", g)),
            None => drops(),
        };
        return Some(Question {
            heading,
            verb: tr("change"),
            note,
        });
    }
    let on_page = |r: &&Row| r.tool.as_ref().is_some_and(|t| t.name == call.name && t.arguments == call.arguments);
    let titled = page.filter(|_| matches!(call.name.as_str(), "printers_remove" | "scanners_remove") && rows.iter().any(on_page));
    let name = match titled {
        Some(t) => t.to_string(),
        None => name_of(call, rows)?,
    };
    // a printer found on the network is named as a person reads it, never its raw address (a real Debian, 2026-12-25);
    // the call keeps its address as it was
    let name = match call.name.as_str() {
        "printers_add" => printer_shown(found(call, rows).map(|r| r.text.as_str()).unwrap_or(&name)),
        _ => name,
    };
    let n = name.as_str();
    let (heading, verb, note) = match call.name.as_str() {
        "window_close" => (trf("Close %s?", n), tr("close"), never()),
        "window_end" | "system_end" => (trf("End %s?", n), tr("end"), lost()),
        "window_force" | "system_force" => (trf("Force %s to end?", n), tr("force"), lost()),
        "keyboard_remove" => (trf("Remove the %s keyboard layout?", n), tr("remove"), again()),
        "wifi_connect" => (trf("Connect to the network %s?", n), tr("connect"), None),
        "wifi_hidden" => (trf("Connect to the hidden network %s?", n), tr("connect"), drops()),
        "wifi_disconnect" => (trf("Disconnect from the network %s?", n), tr("disconnect"), None),
        "wifi_forget" => (trf("Forget the network %s?", n), tr("forget"), Some(tr("joining again needs its password"))),
        "bluetooth_pair" => (trf("Pair with %s?", n), tr("pair"), None),
        "bluetooth_connect" | "vpn_connect_saved" | "vpn_authenticate" | "vpn_connect" | "storage_connect" => (trf("Connect to %s?", n), tr("connect"), None),
        "bluetooth_disconnect" | "vpn_disconnect" | "storage_disconnect" => (trf("Disconnect from %s?", n), tr("disconnect"), None),
        "bluetooth_forget" => (trf("Forget the device %s?", n), tr("forget"), Some(tr("pair it again to connect"))),
        // one from the list says where it is before it is used: any machine on the network can take any name
        // one typed names no kind: a printer, a scanner or both may answer there
        "printers_add" if found(call, rows).is_none() => (trf("Add the device at %s?", n), tr("add"), None),
        "printers_add" => (trf("Add the printer %s?", n), tr("add"), found_at(call, rows)),
        "printers_remove" => (trf("Remove the printer %s?", n), tr("remove"), Some(tr("its settings are lost"))),
        "scanners_remove" => (trf("Remove the scanner %s?", n), tr("remove"), None),
        "printers_test" => (trf("Print a test page on %s?", n), tr("print"), None),
        "printers_cancel" => (trf("Cancel printing %s?", n), tr("cancel printing"), never()),
        "scanners_document" => (trf("Scan a document with %s?", n), tr("scan"), None),
        "scanners_page" => (trf("Scan one more page with %s?", n), tr("scan"), None),
        "scanners_photo" => (trf("Scan a photo with %s?", n), tr("scan"), None),
        "storage_mount" | "storage_open" => (trf("Open the drive %s?", n), tr("open"), None),
        "storage_unmount" => (trf("Close the drive %s?", n), tr("close"), None),
        "storage_eject" => (trf("Eject %s?", n), tr("eject"), None),
        "storage_lock" => (trf("Lock the drive %s?", n), tr("lock"), None),
        "storage_login" if arg("state") == Some("off") => (trf("Stop connecting %s at login?", n), tr("turn off"), None),
        "storage_login" => (trf("Connect %s at every login?", n), tr("turn on"), None),
        "storage_forget" => (
            trf("Forget the network drive %s?", n),
            tr("forget"),
            Some(tr("its password stays in the keyring")),
        ),
        "storage_restore" => (trf("Put the network drive %s back as it was?", n), trc("hint", "put back"), None),
        "time_zone" => (trf("Set the time zone to %s?", n), tr("change"), None),
        "theme_delete" => (trf("Delete the theme %s?", n), tr("delete"), None),
        "passwords_remove" => (trf("Remove the password %s?", n), tr("remove"), never()),
        "accounts_disable" => (trf("Stop %s from logging in?", n), tr("disable"), Some(tr("the account's files stay"))),
        "accounts_remove" if arg("home") == Some("delete") => (
            trf("Remove the account %s and its home folder?", n),
            tr("remove"),
            Some(tr("its files are deleted for good")),
        ),
        // one remove, and its question asks what becomes of the home folder: kept first, as the row's own step
        // the answers say what becomes of the home folder, so no note does (the UI/UX manager, 2026-12-25)
        "accounts_remove" => (trf("Remove the account %s?", n), tr("remove, keep the home folder"), None),
        "accounts_group_remove" => (trf("Remove the group %s?", n), tr("remove"), Some(tr("its members stay"))),
        "accounts_member_remove" => {
            let heading = fill(&tr("Take %s out of the group %s?"), &[n, arg("group")?]);
            (heading, tr("take out"), None)
        }
        "firewall_remove_rule" => (trf("Remove the firewall rule %s?", n), tr("remove"), None),
        "vpn_remove" => (trf("Remove the VPN %s?", n), tr("remove"), never()),
        "vpn_wireguard_endpoint" | "vpn_openvpn_endpoint" => (trf("Change the server of the VPN %s?", n), tr("change"), values(call, "profile")),
        "vpn_address" => (trf("Change the address of the VPN %s?", n), tr("change"), values(call, "profile")),
        "vpn_dns" => (trf("Change the DNS servers of the VPN %s?", n), tr("change"), values(call, "profile")),
        "vpn_route" | "vpn_routing" | "vpn_wireguard_routes" => (trf("Change the routes of the VPN %s?", n), tr("change"), values(call, "profile")),
        "vpn_import_create" => (trf("Save the VPN %s?", n), tr("save"), None),
        _ => return None,
    };
    Some(Question { heading, verb, note })
}
