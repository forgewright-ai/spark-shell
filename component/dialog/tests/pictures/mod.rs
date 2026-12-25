#![allow(dead_code)] // each test crate takes what it needs
//! Every page as a picture at its full size, for the arc's before and after (#a6-home-redesign, line 008):
//! PAGE_PICTURES=DIR writes DIR/LABEL-WxH[.LANG].png. Cairo and pango, so Linux; nothing is checked.

/// Each page at each size in the language the process reads, `tag` naming it in the file's name ("" for English).
#[cfg(target_os = "linux")]
pub fn every_page(sizes: &[(f64, f64)], tag: &str) {
    use spark_dialog::paint::{self, Font, Lib};
    let Ok(dir) = std::env::var("PAGE_PICTURES") else { return };
    std::fs::create_dir_all(&dir).unwrap();
    let lib = Lib::open().expect("cairo and pango");
    let font = Font::new(&lib, "Monaspace Krypton 12", 1.0).expect("the font");
    let tail = if tag.is_empty() { String::new() } else { format!(".{tag}") };
    for (label, _) in super::common::page_fixtures() {
        for &(w, h) in sizes {
            let file = format!("{dir}/{label}-{w}x{h}{tail}.png");
            // among every recorded section, as the dialog runs them: the settings list whole, a page's parent at hand
            let a = super::common::tree_page(&label, w, h);
            let s = spark_dialog::scene::build(&a, &super::common::nord(), &super::common::M, w, h, &[]);
            // the window's own ground under the page, as the compositor shows it (the palette's PANEL_BG)
            let mut steps = vec![spark_dialog::draw::Step::Fill {
                x: 0.0,
                y: 0.0,
                w,
                h,
                color: [0x3d, 0x43, 0x4f],
            }];
            steps.extend(s.steps);
            assert!(paint::png(&lib, &font, w as i32, h as i32, &steps, &file), "{file}");
        }
    }
}

#[cfg(not(target_os = "linux"))]
pub fn every_page(_sizes: &[(f64, f64)], _tag: &str) {}
