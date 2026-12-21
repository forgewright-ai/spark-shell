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
    Function(u8),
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
            '1'..='9' => Named::Function(plain as u8 - b'0'),
            '0' => Named::Function(10),
            '-' => Named::Function(11),
            '=' => Named::Function(12),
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
        Does::Named(Named::Function(n @ 1..=12)) => ["f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12"][usize::from(n - 1)],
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

/// What a key on the strip does: a key of the layout, or hide.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Act {
    Press(Does),
    Hide,
}

/// How a key is drawn: a character in the text's color, a word muted, enter in the accent, a held modifier lit.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Look {
    Char,
    Word,
    Action,
    On,
}

/// The letters in the upper case, as a key's legend under Shift or Caps.
const UPPER: [&str; 26] = [
    "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N", "O", "P", "Q", "R", "S", "T", "U", "V", "W", "X", "Y", "Z",
];

/// One key where it stands on the strip: its words, the shifted symbol in its corner and its fn job's words.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Cap {
    pub x: f64,
    pub y: f64,
    pub w: f64,
    pub h: f64,
    pub label: &'static str,
    pub corner: &'static str,
    pub second: Option<&'static str>,
    pub act: Act,
    pub look: Look,
}

impl Cap {
    /// Shift at top left and fn at bottom right. On short rows show the active layer alone.
    pub fn legends(&self, high: f64) -> impl Iterator<Item = (&'static str, bool)> {
        let room = self.h >= high * 2.0 && self.w >= 32.0;
        [(!self.corner.is_empty()).then_some((self.corner, false)), self.second.map(|s| (s, true))]
            .into_iter()
            .flatten()
            .filter(move |_| room)
    }
}

/// Controls and all five rows share one budget. Short screens keep their horizontal key widths.
pub const STRIP: f64 = 54.0;

/// Controls have a key face with the usual gap above and below. The whole
/// strip height takes a tap. Icons stay legible even without a symbol font.
#[derive(Clone, Copy)]
pub enum Control {
    Float,
    Redock,
    Hide,
}

impl Control {
    /// Draw a 20-pixel sign and return the left edge of the centered caption
    /// when it fits. Both login and the desktop use these same shapes.
    pub fn icon(self, width: f64, caption: f64, mut fill: impl FnMut(f64, f64, f64, f64)) -> Option<f64> {
        let fits = caption + 44.0 <= width;
        let x = ((width - if fits { caption + 28.0 } else { 20.0 }) / 2.0).round();
        let y = STRIP / 2.0 - 9.0;
        match self {
            Self::Float | Self::Redock => {
                fill(x, y, 20.0, 2.0);
                fill(x, y + 16.0, 20.0, 2.0);
                fill(x, y + 2.0, 2.0, 14.0);
                fill(x + 18.0, y + 2.0, 2.0, 14.0);
                match self {
                    Self::Float => fill(x + 6.0, y + 5.0, 8.0, 8.0),
                    _ => fill(x + 4.0, y + 10.0, 12.0, 4.0),
                }
            }
            Self::Hide => {
                for i in 0..9 {
                    let d = f64::from(i);
                    fill(x + d, y + 3.0 + d, 3.0, 3.0);
                    fill(x + 17.0 - d, y + 3.0 + d, 3.0, 3.0);
                }
            }
        }
        fits.then_some(x + 28.0)
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Sizing {
    pub layout: Layout,
    pub pitch: f64,
    pub row: f64,
}

impl Default for Sizing {
    fn default() -> Self {
        Self::new(1920.0, 1080.0, MM_PER_PX_AT_96_DPI)
    }
}

impl Sizing {
    pub fn new(w: f64, h: f64, mm: f64) -> Self {
        let layout = Layout::for_screen(w, h);
        let pitch = pitch(mm, w, layout);
        let row = ((h * 0.33 - STRIP - GAP) / 5.0).floor().clamp(0.0, pitch);
        Self { layout, pitch, row }
    }

    pub fn height(self) -> f64 {
        STRIP + 5.0 * self.row + GAP
    }
}

/// A local stroke. The greeter interprets it in its own field, only the desktop encodes it for Wayland.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Stroke {
    Char(char),
    Named(Named),
}

impl Stroke {
    pub fn repeats(self) -> bool {
        matches!(
            self,
            Self::Char(_) | Self::Named(Named::BackSpace | Named::Delete | Named::Left | Named::Right | Named::Up | Named::Down)
        )
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Keys {
    pub shift: bool,
    pub caps: bool,
    pub fn_: bool,
    pub ctrl: bool,
    pub alt: bool,
}

impl Keys {
    /// A layer is latched by a tap. Only caps survives the next stroke.
    pub fn press(&mut self, does: Does) -> Option<Stroke> {
        let does = if self.fn_ { with_fn(does).unwrap_or(does) } else { does };
        match does {
            Does::Shift => self.shift = !self.shift,
            Does::Caps => self.caps = !self.caps,
            Does::Fn => self.fn_ = !self.fn_,
            Does::Ctrl => self.ctrl = !self.ctrl,
            Does::Alt => self.alt = !self.alt,
            Does::Char { plain, shifted } => {
                let upper = self.shift ^ (plain.is_ascii_alphabetic() && self.caps);
                let ch = if upper && !self.ctrl && !self.alt { shifted } else { plain };
                self.consume();
                return Some(Stroke::Char(ch));
            }
            Does::Named(n) => {
                self.consume();
                return Some(Stroke::Named(n));
            }
        }
        None
    }

    fn consume(&mut self) {
        *self = Self {
            caps: self.caps,
            ..Self::default()
        };
    }

    /// Every key on a strip `width` wide: hide in its line, then the layout's rows, each key its units of the
    /// pitch, the keys in the middle of the strip.
    pub fn caps(&self, sizing: Sizing, width: f64) -> Vec<Cap> {
        let p = sizing.pitch;
        let kw = sizing.layout.units() * p - GAP;
        let x0 = ((width - kw) / 2.0).round();
        let hide = ((kw - 2.0 * GAP) / 3.0).floor().clamp(1.0, 152.0);
        let mut out = vec![Cap {
            x: (x0 + kw - hide).round(),
            y: 0.0,
            w: hide,
            h: STRIP,
            label: "\u{2304}",
            corner: "",
            second: None,
            act: Act::Hide,
            look: Look::Word,
        }];
        for (r, row) in rows(sizing.layout).iter().enumerate() {
            let y = STRIP + r as f64 * sizing.row;
            let mut x = x0;
            for k in row {
                let end = x + k.units * p - GAP;
                let (label, corner) = self.legends(k.label, k.corner, k.does);
                out.push(Cap {
                    x: x.round(),
                    y,
                    w: end.round() - x.round(),
                    h: sizing.row - GAP,
                    label,
                    corner,
                    second: if self.fn_ { None } else { fn_label(k.does) },
                    act: Act::Press(k.does),
                    look: self.look(k.label, k.does),
                });
                x += k.units * p;
            }
        }
        out
    }

    /// A key's legends as it types now (the owner's tablet, 2026-12-15: Shift and Caps showed no capitals): a letter
    /// in the upper case under Shift or Caps, not both; a symbol key's shifted sign under Shift, its plain one in the
    /// corner then.
    fn legends(&self, label: &'static str, corner: &'static str, does: Does) -> (&'static str, &'static str) {
        if self.fn_ {
            if let Some(second) = fn_label(does) {
                return (if self.shift && second == "`" { "~" } else { second }, "");
            }
        }
        match does {
            Does::Char { plain, .. } if plain.is_ascii_lowercase() && corner.is_empty() => {
                if self.shift != self.caps {
                    (UPPER[(plain as u8 - b'a') as usize], "")
                } else {
                    (label, "")
                }
            }
            Does::Char { .. } if self.shift && !corner.is_empty() => (corner, label),
            _ => (label, corner),
        }
    }

    fn look(&self, label: &str, does: Does) -> Look {
        let held = match does {
            Does::Shift => self.shift,
            Does::Caps => self.caps,
            Does::Fn => self.fn_,
            Does::Ctrl => self.ctrl,
            Does::Alt => self.alt,
            _ => false,
        };
        match does {
            _ if held => Look::On,
            Does::Named(Named::Return) => Look::Action,
            _ if label.chars().count() > 1 => Look::Word,
            _ => Look::Char,
        }
    }
}

/// The key under (x, y), by its place in `caps`: the air between keys is none.
pub fn hit(caps: &[Cap], x: f64, y: f64) -> Option<usize> {
    caps.iter().position(|c| x >= c.x && x < c.x + c.w && y >= c.y && y < c.y + c.h)
}

/// One active contact. A late timer gives one pulse, never a burst of missed input.
#[derive(Debug)]
pub struct Repeat<T> {
    value: T,
    next: std::time::Instant,
}

impl<T: Copy> Repeat<T> {
    pub fn new(value: T, now: std::time::Instant) -> Self {
        Self {
            value,
            next: now + std::time::Duration::from_millis(420),
        }
    }

    pub fn wait(&self) -> std::time::Duration {
        self.next.saturating_duration_since(std::time::Instant::now())
    }

    pub fn due(&mut self, now: std::time::Instant) -> Option<T> {
        if now < self.next {
            return None;
        }
        self.next = now + std::time::Duration::from_millis(50);
        Some(self.value)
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
