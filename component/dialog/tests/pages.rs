//! Prep B of the home redesign (#a6-home-redesign): every section's page, recorded from its provider under the suite's
//! stand-ins, drawn at the window and both full screens, its words and fills kept as text. Spanish and Brazilian
//! Portuguese are in spanish.rs and portuguese.rs, where the catalog is read once for the process.
mod common;
use common::*;

#[test]
fn every_page_draws_as_its_baseline() {
    let pages = page_fixtures();
    assert!(pages.len() >= 30, "every section's page: {}", pages.len());
    pages_as_kept(&PAGE_SIZES, "");
}

/// Red's condition: the fixtures hold no machine's data. A private address, a hardware address, this machine's host and
/// user names, a serial number's shape, and the words of SPARK_PRIVACY_TERMS (the gate's list) each fail.
#[test]
fn the_pages_hold_no_machine_data() {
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
    let mut found = vec![];
    for (label, rows) in page_fixtures() {
        let low = rows.to_lowercase();
        let mut hit = |what: &str| found.push(format!("{label}: {what}"));
        if low.contains("192.168.") {
            hit("a private address");
        }
        if let Some(u) = &user {
            if low.contains(&format!("/home/{u}")) || low.contains(&format!("{u}@")) {
                hit("this machine's user");
            }
        }
        for word in rows.split(|c: char| !(c.is_ascii_alphanumeric() || c == ':' || c == '-' || c == '_' || c == '.')) {
            let w = word.trim_matches(|c: char| c == ':' || c == '.');
            if host
                .as_deref()
                .is_some_and(|h| w.split(['.', ':', '-', '_']).any(|p| p.eq_ignore_ascii_case(h)))
            {
                hit("this machine's host name");
            }
            let parts: Vec<&str> = w.split([':', '-']).collect();
            if parts.len() == 6 && parts.iter().all(|p| p.len() == 2 && p.chars().all(|c| c.is_ascii_hexdigit())) {
                hit(&format!("a hardware address {w}"));
            }
            // a serial number: capitals and digits, both, eight or more (a page's id is mixed case, a hash lowercase)
            for p in w.split(['.', ':', '-', '_']) {
                let digits = p.chars().filter(char::is_ascii_digit).count();
                let capitals = p.chars().filter(char::is_ascii_uppercase).count();
                if p.len() >= 8 && digits >= 3 && capitals >= 2 && digits + capitals == p.len() {
                    hit(&format!("a serial's shape {p}"));
                }
            }
        }
        for term in &terms {
            if low.contains(term.as_str()) {
                hit("a listed word");
            }
        }
    }
    assert!(found.is_empty(), "{found:?}");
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
