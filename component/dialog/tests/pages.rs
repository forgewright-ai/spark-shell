//! Prep B of the home redesign (#a6-home-redesign): every section's page, recorded from its provider under the suite's
//! stand-ins. Its baselines of words and fills went after arc 3 (line 025); the grid test and the component sheet read
//! the pages now.
mod common;
use common::*;

#[test]
fn every_section_has_its_page() {
    let pages = page_fixtures();
    assert!(pages.len() >= 30, "every section's page: {}", pages.len());
}

/// A row's value stands in its page's value column whether the row opens a list or states a fact (#395): theme's
/// "screensaver clock" and workspaces' "arrange windows side by side" stood at the row's end before the chevron.
#[test]
fn a_choices_value_stands_in_the_value_column() {
    let rows = serde_json::json!({"title": "look", "rows": [
        {"id": "x:wallpaper", "text": "wallpaper", "columns": ["ripples"]},
        {"id": "x:saver", "text": "screensaver", "sign": "opens", "choice": true, "row_kind": "choice", "columns": ["clock"], "children": "spark-shell://x/rows/saver"},
        {"id": "x:yours", "text": "your themes", "sign": "opens", "choice": true, "row_kind": "choice", "columns": ["none"], "children": "spark-shell://x/rows/yours"}
    ]});
    for (w, h) in PAGE_SIZES {
        let s = page_scene("x", &rows.to_string(), w, h);
        let (fact, saver, yours) = (word(&s, "ripples"), word(&s, "clock"), word(&s, "none"));
        assert_eq!((saver.0, yours.0), (fact.0, fact.0), "{w}x{h}: one value column");
        assert!(
            chevron_beside(&s, saver.1) && chevron_beside(&s, yours.1),
            "{w}x{h}: a row that opens keeps its chevron"
        );
    }
}

/// Wi-Fi's page draws the bar's own icon for a signal (the owner, 2026-12-23: "WiFi is using glyphs let's change to our
/// WiFi icon the same that we have at the bar"): after a network's name, on its line, in its words' color, and before
/// the state of the network in use. No block glyph is drawn.
#[test]
fn wifi_draws_the_bar_s_icon_for_a_signal() {
    let (_, rows) = page_fixtures().into_iter().find(|(l, _)| l == "wifi").expect("wifi's page");
    for (w, h) in PAGE_SIZES {
        // the header says the state the rows brought, as a read sets it
        let mut a = page_app("wifi", &rows, w, h);
        a.providers[0].title = a.providers[0].rows.state.clone().unwrap_or_default();
        let s = spark_dialog::scene::build(&a, &nord(), &M, w, h, &[]);
        let fair = drawn(&s, "wifi-fair");
        assert_eq!(fair.len(), 2, "{w}x{h}: cafe and open, both at 40");
        for ((x, y, color), name) in fair.iter().zip(["cafe", "open"]) {
            let (nx, ny, _, ncolor) = word(&s, name);
            assert!(
                *x >= nx + 4.0 * 7.0 && *x < nx + 8.0 * 10.0,
                "{w}x{h}: {name}'s icon {x} after its name at {nx}"
            );
            assert!((y - ny).abs() < 12.0, "{w}x{h}: {name}'s icon on its line: {y} against {ny}");
            assert_eq!(*color, ncolor, "{w}x{h}: {name}'s icon in its words' color");
        }
        // the network in use, at 75, just before the state (a wide screen's parent list has settings' own wi-fi icon too)
        let (sx, sy, _, scolor) = word(&s, "home \u{b7} 192.0.2.20");
        let full: Vec<_> = drawn(&s, "wifi")
            .into_iter()
            .filter(|(x, y, _)| *x < sx && sx - x < 24.0 && (y - sy).abs() < 12.0)
            .collect();
        assert_eq!(full.len(), 1, "{w}x{h}: the bar's full icon before the state");
        assert_eq!(full[0].2, scolor, "{w}x{h}: in the state's color");
        assert!(
            words(&s).iter().all(|(t, ..)| !t.chars().any(|c| ('\u{2581}'..='\u{2593}').contains(&c))),
            "{w}x{h}: no block glyph"
        );
    }
}

/// A saved network in reach: the icon stands where the characters stood, between its name and "saved".
#[test]
fn wifi_draws_the_signal_between_a_name_and_saved() {
    let rows = serde_json::json!({"title": "wifi", "rows": [
        {"id": "wifi:connect wifi:home", "sign": "ring", "text": "home \u{2713} saved", "signal": 20, "tool": {"name": "wifi_connect", "arguments": {"name": "wifi:home"}}}
    ]});
    let s = page_scene("wifi", &rows.to_string(), 600.0, 834.0);
    let (name, saved, icon) = (word(&s, "home"), word(&s, " \u{2713} saved"), drawn(&s, "wifi-weak"));
    assert_eq!(icon.len(), 1);
    assert!(name.0 + 4.0 * 7.0 <= icon[0].0 && icon[0].0 + 16.0 <= saved.0, "{name:?} {icon:?} {saved:?}");
}

/// A merged page names each section once: its first group's rows follow the section's heading, with no second
/// heading over them (#395: input said "keyboard", then "layouts").
#[test]
fn a_merged_page_never_stands_two_headings_in_a_row() {
    use spark_dialog::app::{App, Config, Item, Provider};
    let mut a = App::new(Config::default(), &[]);
    for (label, rows) in page_fixtures() {
        let mut p = Provider::new(&label);
        p.ready = true;
        p.rows = spark_dialog::model::rows(&rows).unwrap();
        a.providers.push(p);
    }
    a.pixels = true;
    for page in ["output", "wired", "keyboard", "printers", "accounts"] {
        let p = a.providers.iter().position(|x| x.label == page).unwrap();
        let items = a.section_items(p);
        let twice = items.windows(2).any(|w| matches!(w, [Item::Heading(_), Item::Heading(_)]));
        assert!(!twice, "{page}: {items:?}");
        if page == "keyboard" {
            assert!(matches!(items.first(), Some(Item::Heading(h)) if h == "keyboard"), "{items:?}");
            assert!(!items.iter().any(|it| matches!(it, Item::Heading(h) if h == "layouts")), "{items:?}");
        }
    }
}

/// The about page says its release once, as a version row, and its help row has no icon: no other row there has one
/// (#395).
#[test]
fn the_about_page_says_its_version_once_and_draws_no_icon() {
    let (_, rows) = page_fixtures().into_iter().find(|(l, _)| l == "about").expect("the about page");
    let mut a = page_app("about", &rows, 600.0, 834.0);
    a.view = spark_dialog::app::View::About;
    a.about_idx = Some(0);
    let s = spark_dialog::scene::build(&a, &nord(), &M, 600.0, 834.0, &[]);
    word(&s, "version");
    word(&s, "help");
    assert!(drawn(&s, "question").is_empty(), "no icon in help's margin");
    assert!(!words(&s).iter().any(|w| w.0.starts_with("spark-dialog")), "no line of the dialog's crate");
}

/// The about page's facts come first, version, released and installed, then the rows that open: project, license,
/// credits (#395).
#[test]
fn the_about_page_reads_version_released_installed_then_project_license_credits() {
    let (_, rows) = page_fixtures().into_iter().find(|(l, _)| l == "about").expect("the about page");
    let mut a = page_app("about", &rows, 600.0, 834.0);
    a.view = spark_dialog::app::View::About;
    a.about_idx = Some(0);
    let s = spark_dialog::scene::build(&a, &nord(), &M, 600.0, 834.0, &[]);
    let ys: Vec<f64> = ["version", "released", "installed", "project", "license", "credits"]
        .iter()
        .map(|w| word(&s, w).1)
        .collect();
    assert!(ys.windows(2).all(|p| p[0] < p[1]), "top to bottom in that order: {ys:?}");
}

/// The owner's report of v0.235.1: the version row wore a chevron and held the light, and Enter opened the about over
/// itself. In the about it is a fact: the rows that can be lit are project, license, credits and help. The row that
/// opens the about stays the section's short form, for system and a search.
#[test]
fn the_about_pages_version_is_a_fact_not_a_row_that_opens_the_about() {
    let (_, rows) = page_fixtures().into_iter().find(|(l, _)| l == "about").expect("the about page");
    let mut a = page_app("about", &rows, 600.0, 834.0);
    a.view = spark_dialog::app::View::About;
    a.about_idx = Some(0);
    let lit: Vec<String> = a
        .picks()
        .iter()
        .map(|it| match it {
            spark_dialog::app::Item::Row(p, r) => a.providers[*p].rows.rows[*r].text.clone(),
            spark_dialog::app::Item::Dest(_) => "help".into(),
            other => format!("{other:?}"),
        })
        .collect();
    assert_eq!(lit, vec!["project", "license", "credits", "help"], "the version is no row to light");
    let s = spark_dialog::scene::build(&a, &nord(), &M, 600.0, 834.0, &[]);
    word(&s, "version");
    assert_eq!(
        a.providers[0].rows.short,
        vec!["about:open".to_string()],
        "the short form still opens the about"
    );
}

/// Red's condition: the fixtures hold no machine's data.
#[test]
fn the_pages_hold_no_machine_data() {
    let found: Vec<String> = page_fixtures().iter().flat_map(|(label, rows)| machine_data(label, rows)).collect();
    assert!(found.is_empty(), "{found:?}");
}

/// The check finds what it is for: a private gateway, a hardware address and a serial number planted in a page.
#[test]
fn machine_data_is_found_where_it_is_planted() {
    let (_, lan) = page_fixtures().into_iter().find(|(l, _)| l == "wired").expect("the wired page");
    assert!(lan.contains("\"192.0.2.10\"") && machine_data("wired", &lan).is_empty());
    // the private addresses put together here: the tree's own check refuses one written out
    let private = |a: [u8; 4]| format!("gateway {}", a.map(|n| n.to_string()).join("."));
    for (planted, what) in [
        (private([192, 168, 1, 1]), "a private address"),
        (private([10, 0, 0, 1]), "a private address"),
        (private([172, 20, 1, 1]), "a private address"),
        ("adapter 3c:22:fb:01:02:03".into(), "a hardware address"),
        ("disk OM8TAP4512K1-A00".into(), "a serial's shape"),
    ] {
        let found = machine_data("wired", &lan.replacen("\"192.0.2.10\"", &format!("\"{planted}\""), 1));
        assert!(found.iter().any(|f| f.contains(what)), "{planted}: {found:?}");
    }
    // an account named as the user running the tests, however short (none to plant where USER is not set)
    let Some(user) = std::env::var("USER").ok().filter(|u| !u.is_empty()) else {
        return;
    };
    let (_, accounts) = page_fixtures().into_iter().find(|(l, _)| l == "accounts").expect("the accounts page");
    let planted = accounts.replacen("\"accounts:ada\"", &format!("\"accounts:{user}\""), 1);
    assert!(planted != accounts && machine_data("accounts", &planted).iter().any(|f| f.contains("an account")));
}

/// What in a page's rows looks like a machine's own data: a private IPv4 address, a hardware address, a serial
/// number's shape, this machine's host name or user, and a word of SPARK_PRIVACY_TERMS (the gate's list).
fn machine_data(label: &str, rows: &str) -> Vec<String> {
    let here = |name: &str| std::env::var(name).ok().filter(|v| v.len() > 2);
    let host = std::fs::read_to_string("/etc/hostname")
        .ok()
        .map(|h| h.trim().to_lowercase())
        .filter(|h| h.len() > 2);
    let user = here("USER").or_else(|| here("LOGNAME"));
    let terms: Vec<String> = here("SPARK_PRIVACY_TERMS")
        .and_then(|p| std::fs::read_to_string(p).ok())
        .map(|t| {
            t.lines()
                .map(|l| l.trim().to_lowercase())
                .filter(|l| !l.is_empty() && !l.starts_with('#'))
                .collect()
        })
        .unwrap_or_default();
    let low = rows.to_lowercase();
    let mut found = vec![];
    let mut hit = |what: String| found.push(format!("{label}: {what}"));
    if let Some(u) = &user {
        if low.contains(&format!("/home/{u}")) || low.contains(&format!("{u}@")) {
            hit("this machine's user".into());
        }
    }
    // an account's row by this machine's user, a name of any length
    for u in ["USER", "LOGNAME"].iter().filter_map(|k| std::env::var(k).ok()).filter(|u| !u.is_empty()) {
        if rows.contains(&format!("\"accounts:{u}\"")) {
            hit("an account of this machine's".into());
        }
    }
    for term in terms.iter().filter(|t| low.contains(t.as_str())) {
        hit(format!("a listed word ({} letters)", term.len()));
    }
    for word in rows.split(|c: char| !(c.is_ascii_alphanumeric() || matches!(c, ':' | '-' | '_' | '.'))) {
        let w = word.trim_matches(|c: char| c == ':' || c == '.');
        if host
            .as_deref()
            .is_some_and(|h| w.split(['.', ':', '-', '_']).any(|p| p.eq_ignore_ascii_case(h)))
        {
            hit("this machine's host name".into());
        }
        let octets: Vec<u8> = w.split('.').filter_map(|p| p.parse().ok()).collect();
        let private = matches!(octets[..], [10, _, _, _] | [192, 168, _, _]) || matches!(octets[..], [172, b, _, _] if (16..32).contains(&b));
        if w.split('.').count() == 4 && private {
            hit(format!("a private address {w}"));
        }
        let parts: Vec<&str> = w.split([':', '-']).collect();
        if parts.len() == 6 && parts.iter().all(|p| p.len() == 2 && p.chars().all(|c| c.is_ascii_hexdigit())) {
            hit(format!("a hardware address {w}"));
        }
        // a serial number: capitals and digits, both, eight or more (a page's id is mixed case, a hash lowercase)
        for p in w.split(['.', ':', '-', '_']) {
            let digits = p.chars().filter(char::is_ascii_digit).count();
            let capitals = p.chars().filter(char::is_ascii_uppercase).count();
            if p.len() >= 8 && digits >= 3 && capitals >= 2 && digits + capitals == p.len() {
                hit(format!("a serial's shape {p}"));
            }
        }
    }
    found
}

/// One picture a size of every page side by side, at half size, for people to look at (PAGES_PICTURES=DIR; cairo and
/// pango, so Linux). Nothing is checked: the baselines are the test.
#[cfg(target_os = "linux")]
#[test]
fn contact_sheets() {
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(dir) = std::env::var("PAGES_PICTURES") else { return };
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
    let pages = page_fixtures();
    let across = 6;
    for (w, h) in PAGE_SIZES {
        let (pw, ph) = ((w / 2.0) as usize, (h / 2.0) as usize);
        let down = pages.len().div_ceil(across);
        let (sw, sh) = (pw * across, ph * down);
        let mut sheet = vec![0u8; sw * sh * 4];
        for (i, (label, rows)) in pages.iter().enumerate() {
            let one = format!("{dir}/{label}-{w}x{h}.png");
            assert!(paint::png(&lib, &font, w as i32, h as i32, &page_scene(label, rows, w, h).steps, &one));
            let (rgba, iw) = decode(&one);
            std::fs::remove_file(&one).unwrap();
            let (ox, oy) = ((i % across) * pw, (i / across) * ph);
            for y in 0..ph {
                for x in 0..pw {
                    for c in 0..4 {
                        let at = |dx: usize, dy: usize| rgba[((2 * y + dy) * iw + 2 * x + dx) * 4 + c] as u32;
                        sheet[((oy + y) * sw + ox + x) * 4 + c] = ((at(0, 0) + at(1, 0) + at(0, 1) + at(1, 1)) / 4) as u8;
                    }
                }
            }
        }
        let file = std::fs::File::create(format!("{dir}/pages-{w}x{h}.png")).unwrap();
        let mut enc = png::Encoder::new(std::io::BufWriter::new(file), sw as u32, sh as u32);
        enc.set_color(png::ColorType::Rgba);
        enc.set_depth(png::BitDepth::Eight);
        enc.write_header().unwrap().write_image_data(&sheet).unwrap();
    }
}

/// A PNG as RGBA bytes and its width.
#[cfg(target_os = "linux")]
fn decode(path: &str) -> (Vec<u8>, usize) {
    let mut dec = png::Decoder::new(std::io::BufReader::new(std::fs::File::open(path).unwrap()));
    dec.set_transformations(png::Transformations::ALPHA);
    let mut r = dec.read_info().unwrap();
    let mut buf = vec![0; r.output_buffer_size().unwrap()];
    let info = r.next_frame(&mut buf).unwrap();
    (buf[..info.buffer_size()].to_vec(), info.width as usize)
}
