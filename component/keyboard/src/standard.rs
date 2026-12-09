//! The system-wide keyboard's two standard layouts (A3.2, v0.203): a 65% for a landscape screen and a 60% for a
//! portrait one, US ANSI, staggered rows with standard key widths in units. A unit is one key's pitch: 19.05 mm on
//! a real keyboard, the largest that fits on a screen too narrow for it. This module says what each key does and
//! how wide it is; the screen lays the keys out from the pitch and paints them.

/// A real keyboard's key pitch, in millimetres.
pub const STANDARD_PITCH_MM: f64 = 19.05;
/// The air between two keys and at the keyboard's sides, in pixels.
pub const GAP: f64 = 5.0;
/// A screen with no physical size, a VM's or a projector's, is taken as 96 dots an inch.
pub const MM_PER_PX_AT_96_DPI: f64 = 25.4 / 96.0;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Layout {
    /// 16 units wide: the 60%'s keys and a column on the right, for a landscape screen.
    SixtyFive,
    /// 15 units wide, for a portrait screen.
    Sixty,
}

impl Layout {
    /// A landscape screen gets the 65%, a portrait one the 60%.
    pub fn for_screen(width: f64, height: f64) -> Layout {
        if width < height {
            Layout::Sixty
        } else {
            Layout::SixtyFive
        }
    }

    /// Every row's width, in units.
    pub fn units(self) -> f64 {
        match self {
            Layout::SixtyFive => 16.0,
            Layout::Sixty => 15.0,
        }
    }
}

/// A key that types no character.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Named {
    Escape,
    BackSpace,
    Delete,
    Tab,
    Return,
    Up,
    Down,
    Left,
    Right,
    Home,
    End,
    PageUp,
    PageDown,
}

/// What a key does.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Does {
    /// A character, and the one shift gives.
    Char {
        plain: char,
        shifted: char,
    },
    Named(Named),
    /// Shifts the next key.
    Shift,
    /// Locks the letters in the upper case until tapped again.
    Caps,
    /// Gives the next key its second job, for the keys a standard layout lacks.
    Fn,
    Ctrl,
    Alt,
}

/// One key: the words on it, the shifted symbol in its corner ("" for none), what it does, its width in units.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Key {
    pub label: &'static str,
    pub corner: &'static str,
    pub does: Does,
    pub units: f64,
}

/// A row's letters, each its own key: shift and caps give the upper case, which is not drawn in the corner.
fn letters(row: &'static str) -> impl Iterator<Item = Key> {
    (0..row.len()).map(move |i| {
        let plain = char::from(row.as_bytes()[i]);
        Key {
            label: &row[i..=i],
            corner: "",
            does: Does::Char {
                plain,
                shifted: plain.to_ascii_uppercase(),
            },
            units: 1.0,
        }
    })
}

/// A symbol or digit key: its shifted symbol drawn small in its corner.
const fn symbol(label: &'static str, plain: char, corner: &'static str, shifted: char) -> Key {
    Key {
        label,
        corner,
        does: Does::Char { plain, shifted },
        units: 1.0,
    }
}

const fn named(label: &'static str, n: Named, units: f64) -> Key {
    key(label, Does::Named(n), units)
}

const fn key(label: &'static str, does: Does, units: f64) -> Key {
    Key {
        label,
        corner: "",
        does,
        units,
    }
}

const SPACE: Key = Key {
    label: "space",
    corner: "",
    does: Does::Char { plain: ' ', shifted: ' ' },
    units: 6.25,
};

/// The keys of a layout, row by row from the top. The 65% is the 60% with a column on its right, a 2u backspace
/// and a shorter right shift, and fn in place of the right alt (the owner, 2026-12-08: fn on both, so ` and ~ are
/// on both).
pub fn rows(layout: Layout) -> [Vec<Key>; 5] {
    let wide = layout == Layout::SixtyFive;
    let mut digits = vec![named("esc", Named::Escape, 1.0)];
    digits.extend([
        symbol("1", '1', "!", '!'),
        symbol("2", '2', "@", '@'),
        symbol("3", '3', "#", '#'),
        symbol("4", '4', "$", '$'),
        symbol("5", '5', "%", '%'),
        symbol("6", '6', "^", '^'),
        symbol("7", '7', "&", '&'),
        symbol("8", '8', "*", '*'),
        symbol("9", '9', "(", '('),
        symbol("0", '0', ")", ')'),
        symbol("-", '-', "_", '_'),
        symbol("=", '=', "+", '+'),
        named("backspace", Named::BackSpace, 2.0),
    ]);
    let mut top = vec![named("tab", Named::Tab, 1.5)];
    top.extend(letters("qwertyuiop"));
    top.extend([
        symbol("[", '[', "{", '{'),
        symbol("]", ']', "}", '}'),
        Key {
            units: 1.5,
            ..symbol("\\", '\\', "|", '|')
        },
    ]);
    let mut home = vec![key("caps", Does::Caps, 1.75)];
    home.extend(letters("asdfghjkl"));
    home.extend([symbol(";", ';', ":", ':'), symbol("'", '\'', "\"", '"'), named("enter", Named::Return, 2.25)]);
    let mut bottom = vec![key("shift", Does::Shift, 2.25)];
    bottom.extend(letters("zxcvbnm"));
    bottom.extend([symbol(",", ',', "<", '<'), symbol(".", '.', ">", '>'), symbol("/", '/', "?", '?')]);
    let space_row = if wide {
        digits.push(named("del", Named::Delete, 1.0));
        top.push(named("pgup", Named::PageUp, 1.0));
        home.push(named("pgdn", Named::PageDown, 1.0));
        bottom.extend([
            key("shift", Does::Shift, 1.75),
            named("\u{2191}", Named::Up, 1.0),
            named("end", Named::End, 1.0),
        ]);
        vec![
            key("ctrl", Does::Ctrl, 1.75),
            key("alt", Does::Alt, 1.75),
            SPACE,
            key("fn", Does::Fn, 1.5),
            key("ctrl", Does::Ctrl, 1.75),
            named("\u{2190}", Named::Left, 1.0),
            named("\u{2193}", Named::Down, 1.0),
            named("\u{2192}", Named::Right, 1.0),
        ]
    } else {
        bottom.push(key("shift", Does::Shift, 2.75));
        vec![
            key("ctrl", Does::Ctrl, 1.5),
            key("fn", Does::Fn, 1.5),
            key("alt", Does::Alt, 1.5),
            SPACE,
            key("alt", Does::Alt, 1.5),
            key("fn", Does::Fn, 1.25),
            key("ctrl", Does::Ctrl, 1.5),
        ]
    };
    [digits, top, home, bottom, space_row]
}

/// A key's second job under fn, the same on both layouts: the arrows on i j k l, home and end on h and ;, page up
/// and down on u and o, ` on esc (shift: ~) and delete on backspace. None for a key with no second job.
pub fn with_fn(does: Does) -> Option<Does> {
    let second = match does {
        Does::Named(Named::Escape) => Does::Char { plain: '`', shifted: '~' },
        Does::Named(Named::BackSpace) => Does::Named(Named::Delete),
        Does::Char { plain, .. } => Does::Named(match plain {
            'i' => Named::Up,
            'j' => Named::Left,
            'k' => Named::Down,
            'l' => Named::Right,
            'h' => Named::Home,
            ';' => Named::End,
            'u' => Named::PageUp,
            'o' => Named::PageDown,
            _ => return None,
        }),
        _ => return None,
    };
    Some(second)
}

/// The words for a key's second job, drawn small in the accent color.
pub fn fn_label(does: Does) -> Option<&'static str> {
    Some(match with_fn(does)? {
        Does::Char { .. } => "`",
        Does::Named(Named::Delete) => "del",
        Does::Named(Named::Up) => "\u{2191}",
        Does::Named(Named::Left) => "\u{2190}",
        Does::Named(Named::Down) => "\u{2193}",
        Does::Named(Named::Right) => "\u{2192}",
        Does::Named(Named::Home) => "home",
        Does::Named(Named::End) => "end",
        Does::Named(Named::PageUp) => "pgup",
        Does::Named(Named::PageDown) => "pgdn",
        _ => return None,
    })
}

/// The key pitch in pixels: 19.05 mm where the layout fits at it, else the largest whole pitch that fits in the
/// screen's `width`, its sides' air left out. `mm_per_px` is the screen's size of one pixel.
pub fn pitch(mm_per_px: f64, width: f64, layout: Layout) -> f64 {
    let standard = STANDARD_PITCH_MM / mm_per_px;
    let fits = (width - 2.0 * GAP) / layout.units();
    standard.min(fits).floor().max(1.0)
}

/// A screen's size of one pixel in millimetres, from its width in centimetres (an EDID's byte 21) and its
/// width in pixels; 96 dots an inch where the EDID says none.
pub fn mm_per_px(width_cm: u8, width_px: f64) -> f64 {
    if width_cm == 0 || width_px <= 0.0 {
        MM_PER_PX_AT_96_DPI
    } else {
        f64::from(width_cm) * 10.0 / width_px
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn widths(layout: Layout) -> Vec<f64> {
        rows(layout).iter().map(|r| r.iter().map(|k| k.units).sum()).collect()
    }

    #[test]
    fn every_row_of_the_65_is_16_units_and_of_the_60_is_15() {
        assert_eq!(widths(Layout::SixtyFive), vec![16.0; 5]);
        assert_eq!(widths(Layout::Sixty), vec![15.0; 5]);
    }

    /// What a layout types: each key's characters, plain and shifted, and under fn.
    fn typed(layout: Layout) -> String {
        let mut out: Vec<char> = Vec::new();
        for k in rows(layout).iter().flatten() {
            for d in std::iter::once(k.does).chain(with_fn(k.does)) {
                if let Does::Char { plain, shifted } = d {
                    out.extend([plain, shifted]);
                }
            }
        }
        out.sort_unstable();
        out.dedup();
        out.into_iter().collect()
    }

    #[test]
    fn both_layouts_type_every_printable_ascii_character() {
        let all: String = (0x20u8..=0x7e).map(char::from).collect();
        assert_eq!(typed(Layout::SixtyFive), all);
        assert_eq!(typed(Layout::Sixty), all);
    }

    #[test]
    fn fn_gives_the_keys_a_standard_layout_lacks() {
        let fn_of = |c: char| with_fn(Does::Char { plain: c, shifted: c });
        assert_eq!(fn_of('i'), Some(Does::Named(Named::Up)));
        assert_eq!(fn_of('j'), Some(Does::Named(Named::Left)));
        assert_eq!(fn_of('k'), Some(Does::Named(Named::Down)));
        assert_eq!(fn_of('l'), Some(Does::Named(Named::Right)));
        assert_eq!(fn_of('h'), Some(Does::Named(Named::Home)));
        assert_eq!(fn_of(';'), Some(Does::Named(Named::End)));
        assert_eq!(fn_of('u'), Some(Does::Named(Named::PageUp)));
        assert_eq!(fn_of('o'), Some(Does::Named(Named::PageDown)));
        assert_eq!(with_fn(Does::Named(Named::Escape)), Some(Does::Char { plain: '`', shifted: '~' }));
        assert_eq!(with_fn(Does::Named(Named::BackSpace)), Some(Does::Named(Named::Delete)));
        assert_eq!(fn_of('a'), None);
        assert_eq!(fn_label(Does::Named(Named::Escape)), Some("`"));
    }

    #[test]
    fn the_65_has_fn_in_place_of_the_right_alt() {
        let last = &rows(Layout::SixtyFive)[4];
        let words: Vec<&str> = last.iter().map(|k| k.label).collect();
        assert_eq!(words, ["ctrl", "alt", "space", "fn", "ctrl", "\u{2190}", "\u{2193}", "\u{2192}"]);
    }

    #[test]
    fn the_pitch_is_19_05_mm_where_it_fits_and_the_largest_that_fits_elsewhere() {
        // a Lenovo T24i: 53 cm over 1920 px
        let t24i = mm_per_px(53, 1920.0);
        assert_eq!(pitch(t24i, 1920.0, Layout::SixtyFive), 69.0);
        // an ASUS MB16FC turned to portrait: 34 cm over its 1920 px, 1200 px across
        let mb16fc = mm_per_px(34, 1920.0);
        let p = pitch(mb16fc, 1200.0, Layout::Sixty);
        assert_eq!(p, 79.0);
        assert!((p * mb16fc - 14.0).abs() < 0.5, "about 14 mm, 75% of standard: {}", p * mb16fc);
    }

    #[test]
    fn a_screen_with_no_edid_size_is_taken_as_96_dpi() {
        assert_eq!(mm_per_px(0, 1920.0), MM_PER_PX_AT_96_DPI);
        assert_eq!(pitch(mm_per_px(0, 1920.0), 1920.0, Layout::SixtyFive), 72.0);
    }

    #[test]
    fn a_landscape_screen_gets_the_65_and_a_portrait_one_the_60() {
        assert_eq!(Layout::for_screen(1920.0, 1080.0), Layout::SixtyFive);
        assert_eq!(Layout::for_screen(1200.0, 1920.0), Layout::Sixty);
        assert_eq!(Layout::for_screen(1000.0, 1000.0), Layout::SixtyFive);
    }
}
