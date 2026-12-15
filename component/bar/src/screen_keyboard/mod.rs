//! The on-screen keyboard (A3.2): the program's keyboard job, a strip docked at the screen's foot that types
//! into the focused app through the compositor's virtual keyboard. Pure here, and tested: the keymap handed to
//! the compositor, the screen's sizing, each key's place from the standard layouts (spark-keyboard), what a press
//! sends, the app it types into. It keeps no text: a press becomes a key sent to the compositor, and nothing else.
//! The surface is `ui`.

use serde_json::Value;
use spark_keyboard::standard::{fn_label, mm_per_px, pitch, rows, with_fn, Does, Layout, Named, GAP, MM_PER_PX_AT_96_DPI};

#[cfg(target_os = "linux")]
pub mod ui;

/// The strip's own line above the keys: the app it types into, and hide.
pub const STRIP: f64 = 26.0;
const HIDE: &str = "hide";
/// The real modifiers' bits in an xkb keymap: Shift, Control, then Mod1 (Alt).
pub const SHIFT_MASK: u32 = 1;
pub const CTRL_MASK: u32 = 1 << 2;
pub const ALT_MASK: u32 = 1 << 3;

/// A key the compositor is handed: a character, or one that types none.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Sym {
    Char(char),
    BackSpace,
    Delete,
    Return,
    Escape,
    Tab,
    Left,
    Down,
    Up,
    Right,
    Home,
    End,
    PageUp,
    PageDown,
    Shift,
    Ctrl,
    Alt,
}

const NAMED: [Sym; 16] = [
    Sym::BackSpace,
    Sym::Delete,
    Sym::Return,
    Sym::Escape,
    Sym::Tab,
    Sym::Left,
    Sym::Down,
    Sym::Up,
    Sym::Right,
    Sym::Home,
    Sym::End,
    Sym::PageUp,
    Sym::PageDown,
    Sym::Shift,
    Sym::Ctrl,
    Sym::Alt,
];

/// Every key of the keymap, in order: the printable ASCII characters, then the named keys.
fn syms() -> impl Iterator<Item = Sym> {
    (0x20u8..=0x7e).map(|b| Sym::Char(b as char)).chain(NAMED)
}

impl Sym {
    /// Its keysym's name in xkb's words: a character by its code point, the rest by name.
    fn name(self) -> String {
        match self {
            Sym::Char(c) => format!("U{:04X}", c as u32),
            Sym::BackSpace => "BackSpace".into(),
            Sym::Delete => "Delete".into(),
            Sym::Return => "Return".into(),
            Sym::Escape => "Escape".into(),
            Sym::Tab => "Tab".into(),
            Sym::Left => "Left".into(),
            Sym::Down => "Down".into(),
            Sym::Up => "Up".into(),
            Sym::Right => "Right".into(),
            Sym::Home => "Home".into(),
            Sym::End => "End".into(),
            Sym::PageUp => "Prior".into(),
            Sym::PageDown => "Next".into(),
            Sym::Shift => "Shift_L".into(),
            Sym::Ctrl => "Control_L".into(),
            Sym::Alt => "Alt_L".into(),
        }
    }

    /// Its evdev code in this keymap: its place, from 1. None for a character the keymap lacks.
    pub fn code(self) -> Option<u32> {
        syms().position(|s| s == self).map(|i| i as u32 + 1)
    }
}

impl From<Named> for Sym {
    fn from(n: Named) -> Sym {
        match n {
            Named::Escape => Sym::Escape,
            Named::BackSpace => Sym::BackSpace,
            Named::Delete => Sym::Delete,
            Named::Tab => Sym::Tab,
            Named::Return => Sym::Return,
            Named::Up => Sym::Up,
            Named::Down => Sym::Down,
            Named::Left => Sym::Left,
            Named::Right => Sym::Right,
            Named::Home => Sym::Home,
            Named::End => Sym::End,
            Named::PageUp => Sym::PageUp,
            Named::PageDown => Sym::PageDown,
        }
    }
}

/// The keymap the virtual keyboard hands the compositor before its first key: a keycode of its own for each key,
/// so a character reaches an app as itself whatever layout the person's real keyboard has.
pub fn keymap() -> String {
    let mut codes = String::new();
    let mut keys = String::new();
    for (i, s) in syms().enumerate() {
        codes.push_str(&format!("<K{}> = {};\n", i + 1, i + 9));
        keys.push_str(&format!("key <K{}> {{ [ {} ] }};\n", i + 1, s.name()));
    }
    let code = |s: Sym| s.code().unwrap_or(0);
    format!(
        "xkb_keymap {{\nxkb_keycodes \"spark\" {{\nminimum = 8;\nmaximum = 255;\n{codes}}};\n\
         xkb_types \"spark\" {{ include \"complete\" }};\nxkb_compatibility \"spark\" {{ include \"complete\" }};\n\
         xkb_symbols \"spark\" {{\n{keys}modifier_map Shift {{ <K{}> }};\nmodifier_map Control {{ <K{}> }};\n\
         modifier_map Mod1 {{ <K{}> }};\n}};\n}};\n",
        code(Sym::Shift),
        code(Sym::Ctrl),
        code(Sym::Alt)
    )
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

/// What a press asks of the surface.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Out {
    /// The key down and up, with these modifiers held.
    Send {
        sym: Sym,
        mods: u32,
    },
    Hide,
}

/// How the keyboard is laid out on its screen: the 65% or the 60%, and the key pitch in pixels.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Sizing {
    pub layout: Layout,
    pub pitch: f64,
}

impl Default for Sizing {
    /// A landscape screen of no known size, at 96 dots an inch.
    fn default() -> Self {
        Sizing {
            layout: Layout::SixtyFive,
            pitch: pitch(MM_PER_PX_AT_96_DPI, 1920.0, Layout::SixtyFive),
        }
    }
}

impl Sizing {
    /// The strip's height: its line, the layout's five rows, the air under them.
    pub fn height(self) -> f64 {
        STRIP + 5.0 * self.pitch + GAP
    }
}

/// A screen's width in centimetres from its EDID (byte 21); 0 for an EDID that is none or says none.
pub fn edid_width_cm(edid: &[u8]) -> u8 {
    const HEADER: [u8; 8] = [0x00, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x00];
    if edid.len() < 128 || edid[..8] != HEADER {
        return 0;
    }
    edid[21]
}

/// The keyboard's sizing on a screen, from sway's word on that output and its EDID: the layout by the screen's
/// shape, the pitch by the size of its pixels.
pub fn sizing_of(output: &Value, edid: &[u8]) -> Sizing {
    let num = |v: &Value| v.as_f64().unwrap_or(0.0);
    let (width, height) = (num(&output["rect"]["width"]), num(&output["rect"]["height"]));
    let scale = output["scale"].as_f64().filter(|s| *s > 0.0).unwrap_or(1.0);
    // the EDID's width is the panel's own, across its mode's pixels before any turn
    let mm = mm_per_px(edid_width_cm(edid), num(&output["current_mode"]["width"])) * scale;
    let layout = Layout::for_screen(width, height);
    Sizing {
        layout,
        pitch: pitch(mm, width, layout),
    }
}

/// The keyboard's state: its sizing, Shift, Caps, Fn, Ctrl and Alt, the app it types into, and whether sway can
/// no longer say where the focus is.
#[derive(Debug, Default)]
pub struct Board {
    pub sizing: Sizing,
    pub shift: bool,
    pub caps: bool,
    pub fn_: bool,
    pub ctrl: bool,
    pub alt: bool,
    pub target: Target,
    pub focus_unseen: bool,
}

/// The window it types into: sway's container id tells two windows of one app apart; the app names it.
#[derive(Debug, Default, Clone, PartialEq)]
pub struct Target {
    pub id: i64,
    pub app: String,
}

impl Board {
    /// Every key on a strip `width` wide: hide in its line, then the layout's rows, each key its units of the
    /// pitch, the keys in the middle of the strip.
    pub fn caps(&self, width: f64) -> Vec<Cap> {
        let p = self.sizing.pitch;
        let kw = self.sizing.layout.units() * p - GAP;
        let x0 = ((width - kw) / 2.0).round();
        let mut out = vec![Cap {
            x: (x0 + kw - 2.0 * p + GAP).round(),
            y: 0.0,
            w: (2.0 * p - GAP).round(),
            h: STRIP,
            label: HIDE,
            corner: "",
            second: None,
            act: Act::Hide,
            look: Look::Word,
        }];
        for (r, row) in rows(self.sizing.layout).iter().enumerate() {
            let y = STRIP + r as f64 * p;
            let mut x = x0;
            for k in row {
                let end = x + k.units * p - GAP;
                let (label, corner) = self.legends(k.label, k.corner, k.does);
                out.push(Cap {
                    x: x.round(),
                    y,
                    w: end.round() - x.round(),
                    h: p - GAP,
                    label,
                    corner,
                    second: fn_label(k.does),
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

    /// The focus moved to another window: Ctrl and Alt held for one are let go, never sent to the next.
    pub fn focus(&mut self, target: Target) {
        if target.id != self.target.id {
            (self.ctrl, self.alt) = (false, false);
        }
        self.target = target;
    }

    /// Sway's events ended: the focus can move unseen now, so Ctrl and Alt are let go and the window
    /// forgotten, never carried into one the person did not pick.
    pub fn unfollowed(&mut self) {
        (self.ctrl, self.alt) = (false, false);
        self.target = Target::default();
    }

    /// A key pressed: shift, caps, fn, Ctrl and Alt change the board; any other is sent as fn, shift and caps
    /// make it, with the held Ctrl and Alt, and shift, fn, Ctrl and Alt are let go. Shift and fn are for one key.
    pub fn press(&mut self, act: Act) -> Option<Out> {
        let does = match act {
            Act::Hide => return Some(Out::Hide),
            Act::Press(does) => does,
        };
        match does {
            Does::Shift => self.shift = !self.shift,
            Does::Caps => self.caps = !self.caps,
            Does::Fn => self.fn_ = !self.fn_,
            // a focus that moves unseen could carry them into another window: they are not held then
            Does::Ctrl => self.ctrl = !self.ctrl && !self.focus_unseen,
            Does::Alt => self.alt = !self.alt && !self.focus_unseen,
            Does::Char { .. } | Does::Named(_) => return Some(self.send(does)),
        }
        None
    }

    fn send(&mut self, does: Does) -> Out {
        let does = if self.fn_ { with_fn(does).unwrap_or(does) } else { does };
        let mut mods = if self.ctrl { CTRL_MASK } else { 0 } | if self.alt { ALT_MASK } else { 0 };
        let sym = match does {
            // with Ctrl or Alt held it is a shortcut: the plain character, and shift the real Shift (Ctrl+Shift+c)
            Does::Char { plain, .. } if mods != 0 => {
                if self.shift {
                    mods |= SHIFT_MASK;
                }
                Sym::Char(plain)
            }
            Does::Char { plain, shifted } => {
                let upper = if plain.is_ascii_alphabetic() { self.shift != self.caps } else { self.shift };
                Sym::Char(if upper { shifted } else { plain })
            }
            Does::Named(n) => {
                // shift on a key with no character is the real Shift: tab back, select with the arrows
                if self.shift {
                    mods |= SHIFT_MASK;
                }
                n.into()
            }
            _ => unreachable!("press sends only a character or a named key"),
        };
        (self.shift, self.fn_, self.ctrl, self.alt) = (false, false, false, false);
        Out::Send { sym, mods }
    }
}

/// Where the strip's line of words stands: from the keys' left edge to the air before hide, never over it.
pub fn line_box(caps: &[Cap]) -> (f64, f64) {
    let left = caps.iter().filter(|c| c.y >= STRIP).map(|c| c.x).fold(f64::MAX, f64::min);
    let hide = caps.iter().find(|c| c.act == Act::Hide).map_or(left, |c| c.x);
    (left, (hide - GAP - left).max(0.0))
}

/// The key under (x, y), by its place in `caps`: the air between keys is none.
pub fn hit(caps: &[Cap], x: f64, y: f64) -> Option<usize> {
    caps.iter().position(|c| x >= c.x && x < c.x + c.w && y >= c.y && y < c.y + c.h)
}

/// A window as a target: its container id, and the app it names by its Wayland app id, an X11
/// window's class, else its title, in plain text, short. A window with none of the three is still a
/// window: its id is enough, its app empty.
fn target_of(node: &Value) -> Option<Target> {
    let id = node["id"].as_i64()?;
    let name = [&node["app_id"], &node["window_properties"]["class"], &node["name"]]
        .into_iter()
        .filter_map(Value::as_str)
        .find(|s| !s.is_empty())
        .unwrap_or("");
    Some(Target {
        id,
        app: name.chars().filter(|c| !c.is_control()).take(40).collect(),
    })
}

/// The window a sway window event says took the focus; None for any other event.
pub fn focus_of(event: &Value) -> Option<Target> {
    if event["change"] != "focus" {
        return None;
    }
    target_of(&event["container"])
}

/// The focused window in sway's tree.
pub fn focused_in(tree: &Value) -> Option<Target> {
    if tree["focused"] == true {
        return target_of(tree);
    }
    ["nodes", "floating_nodes"]
        .into_iter()
        .filter_map(|k| tree[k].as_array())
        .flatten()
        .find_map(focused_in)
}

/// The strip's line: what it types into.
pub fn into_words(target: &Target) -> String {
    if target.app.is_empty() {
        String::new()
    } else {
        format!("types into {}", target.app)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn every_printable_character_and_named_key_has_its_own_keycode() {
        let all: Vec<Sym> = syms().collect();
        assert_eq!(all.len(), 95 + NAMED.len());
        for (i, s) in all.iter().enumerate() {
            assert_eq!(s.code(), Some(i as u32 + 1), "{s:?}");
        }
        assert_eq!(Sym::Char('\u{e9}').code(), None);
    }

    #[test]
    fn the_keymap_names_each_key_once_and_maps_shift_ctrl_and_alt() {
        let k = keymap();
        assert!(k.starts_with("xkb_keymap {") && k.ends_with("};\n"));
        assert!(k.contains("<K1> = 9;") && k.contains("key <K1> { [ U0020 ] };"));
        assert!(k.contains("key <K34> { [ U0041 ] };"), "A is the 34th: space is 0x20");
        assert!(k.contains(&format!("key <K{}> {{ [ BackSpace ] }};", Sym::BackSpace.code().unwrap())));
        assert!(k.contains(&format!("key <K{}> {{ [ Prior ] }};", Sym::PageUp.code().unwrap())));
        assert!(k.contains(&format!("modifier_map Shift {{ <K{}> }};", Sym::Shift.code().unwrap())));
        assert!(k.contains(&format!("modifier_map Control {{ <K{}> }};", Sym::Ctrl.code().unwrap())));
        assert!(k.contains(&format!("modifier_map Mod1 {{ <K{}> }};", Sym::Alt.code().unwrap())));
        assert_eq!(k.matches("key <K").count(), 111);
    }

    fn sized(layout: Layout, pitch: f64) -> Board {
        Board {
            sizing: Sizing { layout, pitch },
            ..Board::default()
        }
    }

    #[test]
    fn every_row_is_the_layouts_units_of_the_pitch_in_the_middle_of_the_strip() {
        for (layout, p, width) in [(Layout::SixtyFive, 69.0, 1920.0), (Layout::Sixty, 79.0, 1200.0)] {
            let caps = sized(layout, p).caps(width);
            let kw = layout.units() * p - GAP;
            let x0 = ((width - kw) / 2.0).round();
            assert_eq!(caps[0].act, Act::Hide);
            assert!(caps[0].y + caps[0].h <= STRIP);
            for r in 0..5 {
                let y = STRIP + r as f64 * p;
                let row: Vec<&Cap> = caps.iter().filter(|c| c.y == y).collect();
                assert_eq!(row[0].x, x0, "{layout:?} row {r}");
                let last = row[row.len() - 1];
                assert_eq!(last.x + last.w, (x0 + kw).round(), "{layout:?} row {r}");
            }
            let bottom = caps.iter().map(|c| c.y + c.h).fold(0.0, f64::max);
            assert!(bottom < sized(layout, p).sizing.height());
            assert!(x0 >= GAP, "{layout:?}: the keys fit the screen with air at their sides");
        }
    }

    #[test]
    fn the_strip_is_35_percent_of_a_t24i_and_22_percent_of_a_portrait_mb16fc() {
        assert_eq!(sized(Layout::SixtyFive, 69.0).sizing.height(), 376.0);
        assert_eq!(sized(Layout::Sixty, 79.0).sizing.height(), 426.0);
    }

    fn edid(width_cm: u8) -> Vec<u8> {
        let mut e = vec![0u8; 128];
        e[..8].copy_from_slice(&[0x00, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x00]);
        e[21] = width_cm;
        e
    }

    #[test]
    fn the_sizing_comes_from_the_screens_edid_and_sways_word_on_it() {
        let t24i = json!({"rect": {"width": 1920, "height": 1080}, "scale": 1.0, "current_mode": {"width": 1920}});
        assert_eq!(
            sizing_of(&t24i, &edid(53)),
            Sizing {
                layout: Layout::SixtyFive,
                pitch: 69.0
            }
        );
        // turned to portrait: the mode is the panel's own, 1920 across its 34 cm
        let mb16fc = json!({"rect": {"width": 1200, "height": 1920}, "scale": 1.0, "current_mode": {"width": 1920}});
        assert_eq!(
            sizing_of(&mb16fc, &edid(34)),
            Sizing {
                layout: Layout::Sixty,
                pitch: 79.0
            }
        );
        // no EDID, or one that says no size: 96 dpi
        let vm = json!({"rect": {"width": 1920, "height": 1080}, "scale": 1.0, "current_mode": {"width": 1920}});
        assert_eq!(sizing_of(&vm, &[]).pitch, 72.0);
        assert_eq!(sizing_of(&vm, &edid(0)).pitch, 72.0);
        assert_eq!(edid_width_cm(&[0u8; 128]), 0, "no EDID header, no size");
        // at scale 2 a logical pixel is two of the panel's
        let hidpi = json!({"rect": {"width": 1920, "height": 1080}, "scale": 2.0, "current_mode": {"width": 3840}});
        assert_eq!(sizing_of(&hidpi, &edid(53)).pitch, 69.0);
    }

    fn press(b: &mut Board, does: Does) -> Option<Out> {
        b.press(Act::Press(does))
    }

    fn ch(plain: char, shifted: char) -> Does {
        Does::Char { plain, shifted }
    }

    fn sent(sym: Sym) -> Option<Out> {
        Some(Out::Send { sym, mods: 0 })
    }

    #[test]
    fn shift_is_for_one_key_and_caps_locks_the_letters() {
        let mut b = Board::default();
        press(&mut b, Does::Shift);
        assert_eq!(press(&mut b, ch('a', 'A')), sent(Sym::Char('A')));
        assert_eq!(press(&mut b, ch('a', 'A')), sent(Sym::Char('a')), "shift is let go");
        press(&mut b, Does::Shift);
        assert_eq!(press(&mut b, ch('1', '!')), sent(Sym::Char('!')));
        press(&mut b, Does::Caps);
        assert_eq!(press(&mut b, ch('a', 'A')), sent(Sym::Char('A')));
        assert_eq!(press(&mut b, ch('b', 'B')), sent(Sym::Char('B')), "caps stays");
        assert_eq!(press(&mut b, ch('1', '!')), sent(Sym::Char('1')), "caps is for the letters");
        press(&mut b, Does::Shift);
        assert_eq!(press(&mut b, ch('a', 'A')), sent(Sym::Char('a')), "shift under caps gives the lower case");
        press(&mut b, Does::Caps);
        assert_eq!(press(&mut b, ch('a', 'A')), sent(Sym::Char('a')));
    }

    #[test]
    fn fn_gives_one_key_its_second_job() {
        let mut b = sized(Layout::Sixty, 79.0);
        press(&mut b, Does::Fn);
        assert_eq!(press(&mut b, ch('i', 'I')), sent(Sym::Up));
        assert_eq!(press(&mut b, ch('i', 'I')), sent(Sym::Char('i')), "fn is let go");
        press(&mut b, Does::Fn);
        assert_eq!(press(&mut b, Does::Named(Named::Escape)), sent(Sym::Char('`')));
        press(&mut b, Does::Shift);
        press(&mut b, Does::Fn);
        assert_eq!(press(&mut b, Does::Named(Named::Escape)), sent(Sym::Char('~')));
        press(&mut b, Does::Fn);
        assert_eq!(press(&mut b, Does::Named(Named::BackSpace)), sent(Sym::Delete));
    }

    #[test]
    fn with_ctrl_or_alt_held_shift_is_the_real_shift_on_the_plain_character() {
        // Ctrl+Shift+c is a terminal's copy: it must reach the app as Control and Shift on c, never Control+C
        let mut b = Board::default();
        press(&mut b, Does::Ctrl);
        press(&mut b, Does::Shift);
        assert_eq!(
            press(&mut b, ch('c', 'C')),
            Some(Out::Send {
                sym: Sym::Char('c'),
                mods: CTRL_MASK | SHIFT_MASK
            })
        );
        press(&mut b, Does::Alt);
        press(&mut b, Does::Shift);
        assert_eq!(
            press(&mut b, ch('1', '!')),
            Some(Out::Send {
                sym: Sym::Char('1'),
                mods: ALT_MASK | SHIFT_MASK
            })
        );
        // caps names no shortcut: with Ctrl held it gives the plain letter
        press(&mut b, Does::Caps);
        press(&mut b, Does::Ctrl);
        assert_eq!(
            press(&mut b, ch('t', 'T')),
            Some(Out::Send {
                sym: Sym::Char('t'),
                mods: CTRL_MASK
            })
        );
    }

    #[test]
    fn shift_on_a_named_key_is_the_real_shift() {
        let mut b = Board::default();
        press(&mut b, Does::Shift);
        assert_eq!(
            press(&mut b, Does::Named(Named::Tab)),
            Some(Out::Send {
                sym: Sym::Tab,
                mods: SHIFT_MASK
            })
        );
    }

    #[test]
    fn every_printable_character_is_on_a_key_of_both_layouts() {
        for (layout, p) in [(Layout::SixtyFive, 69.0), (Layout::Sixty, 79.0)] {
            let caps = sized(layout, p).caps(1920.0);
            let mut typed = std::collections::BTreeSet::new();
            for c in &caps {
                let Act::Press(does) = c.act else { continue };
                for (shift, fn_) in [(false, false), (true, false), (false, true), (true, true)] {
                    let mut b = sized(layout, p);
                    (b.shift, b.fn_) = (shift, fn_);
                    if let Some(Out::Send { sym: Sym::Char(ch), .. }) = b.press(Act::Press(does)) {
                        typed.insert(ch);
                    }
                }
            }
            let missing: String = (0x20u8..=0x7e).map(char::from).filter(|c| !typed.contains(c)).collect();
            assert_eq!(missing, "", "{layout:?}: characters no key types");
        }
    }

    #[test]
    fn shift_and_caps_show_the_capitals_and_shift_the_shifted_signs() {
        // the owner's tablet, 2026-12-15: the legends follow what a key types now
        let legend = |b: &Board, plain: char| {
            let c = *b
                .caps(1920.0)
                .iter()
                .find(|c| matches!(c.act, Act::Press(Does::Char { plain: p, .. }) if p == plain))
                .unwrap();
            (c.label, c.corner)
        };
        let mut b = Board::default();
        assert_eq!(
            (legend(&b, 'q'), legend(&b, '1')),
            (("q", ""), ("1", "!")),
            "at rest: lower case, the shifted sign in the corner"
        );
        b.shift = true;
        assert_eq!(
            (legend(&b, 'q'), legend(&b, '1')),
            (("Q", ""), ("!", "1")),
            "under Shift: capitals, the shifted sign large"
        );
        b.shift = false;
        b.caps = true;
        assert_eq!(
            (legend(&b, 'q'), legend(&b, '1')),
            (("Q", ""), ("1", "!")),
            "under Caps: capitals, digits as they are"
        );
        b.shift = true;
        assert_eq!(legend(&b, 'q'), ("q", ""), "Shift and Caps together: lower case, as they type");
    }

    #[test]
    fn a_key_takes_the_held_ctrl_and_alt_then_lets_them_go() {
        let mut b = Board::default();
        assert_eq!(press(&mut b, Does::Ctrl), None);
        assert_eq!(b.caps(1920.0).iter().find(|c| c.act == Act::Press(Does::Ctrl)).unwrap().look, Look::On);
        assert_eq!(press(&mut b, Does::Alt), None);
        assert_eq!(
            press(&mut b, ch('c', 'C')),
            Some(Out::Send {
                sym: Sym::Char('c'),
                mods: CTRL_MASK | ALT_MASK
            })
        );
        assert!(!b.ctrl && !b.alt);
        assert_eq!(press(&mut b, Does::Named(Named::Tab)), sent(Sym::Tab));
        assert_eq!(b.press(Act::Hide), Some(Out::Hide));
    }

    #[test]
    fn a_held_key_is_lit() {
        let mut b = Board::default();
        for does in [Does::Shift, Does::Caps, Does::Fn] {
            press(&mut b, does);
            assert!(
                b.caps(1920.0).iter().filter(|c| c.act == Act::Press(does)).all(|c| c.look == Look::On),
                "{does:?}"
            );
        }
    }

    #[test]
    fn the_keys_show_their_shifted_symbol_and_fn_job() {
        let caps = sized(Layout::Sixty, 79.0).caps(1200.0);
        let at = |label: &str| *caps.iter().find(|c| c.label == label).unwrap();
        assert_eq!(at("1").corner, "!");
        assert_eq!(at("q").corner, "", "a letter's upper case is not drawn");
        assert_eq!(at("esc").second, Some("`"));
        assert_eq!(at("i").second, Some("\u{2191}"));
        assert_eq!(at("q").second, None);
    }

    fn window(id: i64, app: &str) -> Target {
        Target { id, app: app.into() }
    }

    #[test]
    fn a_window_with_no_name_is_still_a_window() {
        let mut b = Board::default();
        b.focus(window(4, "foot"));
        press(&mut b, Does::Ctrl);
        let nameless = focus_of(&json!({"change": "focus", "container": {"id": 8, "app_id": null, "name": null}}));
        assert_eq!(nameless, Some(window(8, "")));
        b.focus(nameless.unwrap());
        assert!(!b.ctrl, "the nameless window gets no Ctrl it did not ask for");
        assert_eq!(into_words(&b.target), "");
    }

    #[test]
    fn sways_events_ended_let_go_of_ctrl_and_alt() {
        let mut b = Board::default();
        b.focus(window(4, "foot"));
        press(&mut b, Does::Ctrl);
        press(&mut b, Does::Alt);
        b.unfollowed();
        assert!(!b.ctrl && !b.alt);
        assert_eq!(b.target, Target::default());
    }

    #[test]
    fn a_focus_sway_no_longer_follows_holds_no_ctrl_or_alt() {
        let mut b = Board::default();
        b.focus(window(4, "foot"));
        b.unfollowed();
        b.focus_unseen = true;
        press(&mut b, Does::Ctrl);
        press(&mut b, Does::Alt);
        assert!(!b.ctrl && !b.alt);
        assert_eq!(b.caps(1920.0).iter().find(|c| c.act == Act::Press(Does::Ctrl)).unwrap().look, Look::Word);
        // the focus moves elsewhere, unseen: the next key goes out plain
        assert_eq!(press(&mut b, ch('w', 'W')), sent(Sym::Char('w')));
    }

    #[test]
    fn a_focus_on_another_window_lets_go_of_ctrl_and_alt() {
        let mut b = Board::default();
        b.focus(window(4, "foot"));
        press(&mut b, Does::Ctrl);
        press(&mut b, Does::Alt);
        b.focus(window(4, "foot"));
        assert!(b.ctrl && b.alt, "the same window keeps them");
        b.focus(window(7, "foot"));
        assert!(!b.ctrl && !b.alt, "a second window of the same app lets go");
        press(&mut b, Does::Ctrl);
        b.focus(window(9, "a dialog"));
        assert!(!b.ctrl);
        assert_eq!(press(&mut b, ch('w', 'W')), sent(Sym::Char('w')));
    }

    #[test]
    fn the_strip_line_starts_at_the_keys_and_ends_before_hide() {
        for (layout, p, width) in [(Layout::SixtyFive, 69.0, 1920.0), (Layout::Sixty, 79.0, 1200.0)] {
            let caps = sized(layout, p).caps(width);
            let (x, w) = line_box(&caps);
            let hide = caps.iter().find(|c| c.act == Act::Hide).unwrap();
            assert_eq!(x, caps[1].x, "{layout:?}");
            assert!(x + w < hide.x, "{layout:?}: the words run into hide");
        }
    }

    #[test]
    fn a_tap_between_keys_is_no_key() {
        let caps = Board::default().caps(1920.0);
        let q = caps.iter().position(|c| c.label == "q").unwrap();
        let c = caps[q];
        assert_eq!(hit(&caps, c.x + 1.0, c.y + 1.0), Some(q));
        assert_eq!(hit(&caps, c.x + c.w + GAP / 2.0, c.y + 1.0), None);
    }

    #[test]
    fn the_strip_names_the_focused_app() {
        let tree = json!({"nodes": [{"nodes": [{"id": 4, "focused": false, "app_id": "foot"}, {"id": 5, "focused": true,
            "app_id": null, "window_properties": {"class": "Chromium"}, "name": "a page"}]}]});
        assert_eq!(focused_in(&tree), Some(window(5, "Chromium")));
        assert_eq!(
            focus_of(&json!({"change": "focus", "container": {"id": 6, "app_id": "foot\u{1b}[2J"}})),
            Some(window(6, "foot[2J"))
        );
        assert_eq!(focus_of(&json!({"change": "title", "container": {"id": 6, "app_id": "foot"}})), None);
        assert_eq!(into_words(&window(6, "foot")), "types into foot");
        assert_eq!(into_words(&Target::default()), "");
    }
}
