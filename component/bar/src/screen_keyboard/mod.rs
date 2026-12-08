//! The on-screen keyboard (A3.2): the program's keyboard job, a strip docked at the screen's foot that types
//! into the focused app through the compositor's virtual keyboard. Pure here, and tested: the keymap handed to
//! the compositor, each key's place from A2's rows (spark-keyboard), what a press sends, the app it types into.
//! It keeps no text: a press becomes a key sent to the compositor, and nothing else. The surface is `ui`.

use serde_json::Value;
use spark_keyboard::{controls, rows, Control, Keypad, Layer, Press, COLS, GAP, HIGH};

#[cfg(target_os = "linux")]
pub mod ui;

/// The strip's own line above the keys: the app it types into, and hide.
pub const STRIP: f64 = 26.0;
/// The keys' widest: on a wider screen they stand in the middle of the strip.
pub const WIDEST: f64 = 1200.0;
const ENTER: &str = "enter";
const HIDE: &str = "hide";
/// The real modifiers' bits in an xkb keymap: Control, then Mod1 (Alt).
pub const CTRL_MASK: u32 = 1 << 2;
pub const ALT_MASK: u32 = 1 << 3;

/// A key the compositor is handed: a character, or one that types none.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Sym {
    Char(char),
    BackSpace,
    Return,
    Escape,
    Tab,
    Left,
    Down,
    Up,
    Right,
    Ctrl,
    Alt,
}

const NAMED: [Sym; 10] = [
    Sym::BackSpace,
    Sym::Return,
    Sym::Escape,
    Sym::Tab,
    Sym::Left,
    Sym::Down,
    Sym::Up,
    Sym::Right,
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
            Sym::Return => "Return".into(),
            Sym::Escape => "Escape".into(),
            Sym::Tab => "Tab".into(),
            Sym::Left => "Left".into(),
            Sym::Down => "Down".into(),
            Sym::Up => "Up".into(),
            Sym::Right => "Right".into(),
            Sym::Ctrl => "Control_L".into(),
            Sym::Alt => "Alt_L".into(),
        }
    }

    /// Its evdev code in this keymap: its place, from 1. None for a character the keymap lacks.
    pub fn code(self) -> Option<u32> {
        syms().position(|s| s == self).map(|i| i as u32 + 1)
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
         xkb_symbols \"spark\" {{\n{keys}modifier_map Control {{ <K{}> }};\nmodifier_map Mod1 {{ <K{}> }};\n}};\n}};\n",
        code(Sym::Ctrl),
        code(Sym::Alt)
    )
}

/// What a key on the strip does.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Act {
    Key(Sym),
    /// A layer key of A2's: ABC, #+=, abc.
    Layer(Press),
    Ctrl,
    Alt,
    Hide,
}

/// How a key is drawn: a character in the text's color, a word muted, enter in the accent, a held Ctrl or Alt lit.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Look {
    Char,
    Word,
    Action,
    On,
}

/// One key where it stands on the strip.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Cap {
    pub x: f64,
    pub y: f64,
    pub w: f64,
    pub h: f64,
    pub label: &'static str,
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

/// The strip's height: its line, the controls' row and A2's five, the air under them.
pub fn height() -> f64 {
    STRIP + 6.0 * HIGH + 6.0 * GAP
}

fn act_of(press: Press) -> Act {
    match press {
        Press::Char(c) => Act::Key(Sym::Char(c)),
        Press::Delete => Act::Key(Sym::BackSpace),
        Press::Enter => Act::Key(Sym::Return),
        other => Act::Layer(other),
    }
}

fn control_act(c: Control) -> Act {
    match c {
        Control::Escape => Act::Key(Sym::Escape),
        Control::Tab => Act::Key(Sym::Tab),
        Control::Ctrl => Act::Ctrl,
        Control::Alt => Act::Alt,
        Control::Left => Act::Key(Sym::Left),
        Control::Down => Act::Key(Sym::Down),
        Control::Up => Act::Key(Sym::Up),
        Control::Right => Act::Key(Sym::Right),
    }
}

/// The keyboard's state: A2's layer, Ctrl and Alt held for the next key, the app it types into, and
/// whether sway can no longer say where the focus is.
#[derive(Debug, Default)]
pub struct Board {
    pad: Keypad,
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
    pub fn layer(&self) -> Layer {
        self.pad.layer
    }

    /// Every key on a strip `width` wide: hide in its line, then the controls' row and the layer's five rows,
    /// each row ten units across the keys' width.
    pub fn caps(&self, width: f64) -> Vec<Cap> {
        let kw = (width - 2.0 * GAP).clamp(COLS, WIDEST);
        let x0 = ((width - kw) / 2.0).round();
        let unit = (kw + GAP) / COLS;
        let mut out = vec![Cap {
            x: (x0 + kw - 2.0 * unit).round(),
            y: 0.0,
            w: (2.0 * unit - GAP).round(),
            h: STRIP,
            label: HIDE,
            act: Act::Hide,
            look: Look::Word,
        }];
        let top: Vec<(&'static str, Act, f64)> = controls().iter().map(|(l, c, u)| (*l, control_act(*c), *u)).collect();
        let layer: Vec<Vec<(&'static str, Act, f64)>> = rows(self.pad.layer, ENTER)
            .iter()
            .map(|row| row.iter().map(|k| (k.label, act_of(k.press), k.units)).collect())
            .collect();
        for (r, row) in std::iter::once(&top).chain(layer.iter()).enumerate() {
            let y = STRIP + r as f64 * (HIGH + GAP);
            let mut x = x0;
            for (i, (label, act, units)) in row.iter().enumerate() {
                let w = if i + 1 == row.len() { x0 + kw - x } else { (unit * units - GAP).round() };
                out.push(Cap {
                    x,
                    y,
                    w,
                    h: HIGH,
                    label,
                    act: *act,
                    look: self.look(label, *act),
                });
                x += w + GAP;
            }
        }
        out
    }

    fn look(&self, label: &str, act: Act) -> Look {
        match act {
            Act::Key(Sym::Return) => Look::Action,
            Act::Ctrl if self.ctrl => Look::On,
            Act::Alt if self.alt => Look::On,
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

    /// A key pressed: a layer key or Ctrl and Alt change the board, any other is sent with the held modifiers,
    /// which it lets go. The upper case is for one letter, as A2's.
    pub fn press(&mut self, act: Act) -> Option<Out> {
        match act {
            Act::Hide => Some(Out::Hide),
            // a focus that moves unseen could carry them into another window: they are not held then
            Act::Ctrl => {
                self.ctrl = !self.ctrl && !self.focus_unseen;
                None
            }
            Act::Alt => {
                self.alt = !self.alt && !self.focus_unseen;
                None
            }
            Act::Layer(p) => {
                self.pad.press(p);
                None
            }
            Act::Key(sym) => {
                if let Sym::Char(c) = sym {
                    self.pad.press(Press::Char(c));
                }
                let mods = if self.ctrl { CTRL_MASK } else { 0 } | if self.alt { ALT_MASK } else { 0 };
                (self.ctrl, self.alt) = (false, false);
                Some(Out::Send { sym, mods })
            }
        }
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
    fn the_keymap_names_each_key_once_and_maps_ctrl_and_alt() {
        let k = keymap();
        assert!(k.starts_with("xkb_keymap {") && k.ends_with("};\n"));
        assert!(k.contains("<K1> = 9;") && k.contains("key <K1> { [ U0020 ] };"));
        assert!(k.contains("key <K34> { [ U0041 ] };"), "A is the 34th: space is 0x20");
        assert!(k.contains(&format!("key <K{}> {{ [ BackSpace ] }};", Sym::BackSpace.code().unwrap())));
        assert!(k.contains(&format!("modifier_map Control {{ <K{}> }};", Sym::Ctrl.code().unwrap())));
        assert!(k.contains(&format!("modifier_map Mod1 {{ <K{}> }};", Sym::Alt.code().unwrap())));
        assert_eq!(k.matches("key <K").count(), 105);
    }

    #[test]
    fn every_row_fills_the_keys_width_and_hide_sits_in_the_strip_line() {
        let b = Board::default();
        for width in [800.0, 1280.0, 3840.0] {
            let caps = b.caps(width);
            let kw = (width - 2.0 * GAP).min(WIDEST);
            let x0 = ((width - kw) / 2.0).round();
            assert_eq!(caps[0].act, Act::Hide);
            assert!(caps[0].y + caps[0].h <= STRIP);
            for r in 0..6 {
                let y = STRIP + r as f64 * (HIGH + GAP);
                let row: Vec<&Cap> = caps.iter().filter(|c| c.y == y).collect();
                assert_eq!(row[0].x, x0, "{width} row {r}");
                let last = row[row.len() - 1];
                assert!((last.x + last.w - (x0 + kw)).abs() < 1e-9, "{width} row {r}");
            }
            let bottom = caps.iter().map(|c| c.y + c.h).fold(0.0, f64::max);
            assert!(bottom < height());
        }
    }

    #[test]
    fn every_printable_character_is_on_some_layer() {
        let mut typed = std::collections::BTreeSet::new();
        for layer in [Press::Letters, Press::Shift, Press::Symbols] {
            let mut b = Board::default();
            b.press(Act::Layer(layer));
            for c in b.caps(1280.0) {
                if let Act::Key(Sym::Char(ch)) = c.act {
                    typed.insert(ch);
                }
            }
        }
        let missing: String = (0x20u8..=0x7e).map(char::from).filter(|c| !typed.contains(c)).collect();
        assert_eq!(missing, "", "characters no key types");
    }

    #[test]
    fn a_key_takes_the_held_ctrl_and_alt_then_lets_them_go() {
        let mut b = Board::default();
        assert_eq!(b.press(Act::Ctrl), None);
        assert_eq!(b.caps(1280.0).iter().find(|c| c.act == Act::Ctrl).unwrap().look, Look::On);
        assert_eq!(b.press(Act::Alt), None);
        assert_eq!(
            b.press(Act::Key(Sym::Char('c'))),
            Some(Out::Send {
                sym: Sym::Char('c'),
                mods: CTRL_MASK | ALT_MASK
            })
        );
        assert!(!b.ctrl && !b.alt);
        assert_eq!(b.press(Act::Key(Sym::Tab)), Some(Out::Send { sym: Sym::Tab, mods: 0 }));
        assert_eq!(b.press(Act::Hide), Some(Out::Hide));
    }

    fn window(id: i64, app: &str) -> Target {
        Target { id, app: app.into() }
    }

    #[test]
    fn a_window_with_no_name_is_still_a_window() {
        let mut b = Board::default();
        b.focus(window(4, "foot"));
        b.press(Act::Ctrl);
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
        b.press(Act::Ctrl);
        b.press(Act::Alt);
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
        b.press(Act::Ctrl);
        b.press(Act::Alt);
        assert!(!b.ctrl && !b.alt);
        assert_eq!(b.caps(1280.0).iter().find(|c| c.act == Act::Ctrl).unwrap().look, Look::Word);
        // the focus moves elsewhere, unseen: the next key goes out plain
        assert_eq!(b.press(Act::Key(Sym::Char('w'))), Some(Out::Send { sym: Sym::Char('w'), mods: 0 }));
    }

    #[test]
    fn a_focus_on_another_window_lets_go_of_ctrl_and_alt() {
        let mut b = Board::default();
        b.focus(window(4, "foot"));
        b.press(Act::Ctrl);
        b.press(Act::Alt);
        b.focus(window(4, "foot"));
        assert!(b.ctrl && b.alt, "the same window keeps them");
        b.focus(window(7, "foot"));
        assert!(!b.ctrl && !b.alt, "a second window of the same app lets go");
        b.press(Act::Ctrl);
        b.focus(window(9, "a dialog"));
        assert!(!b.ctrl);
        assert_eq!(b.press(Act::Key(Sym::Char('w'))), Some(Out::Send { sym: Sym::Char('w'), mods: 0 }));
    }

    #[test]
    fn the_upper_case_is_for_one_letter_as_a2s() {
        let mut b = Board::default();
        b.press(Act::Layer(Press::Shift));
        assert_eq!(b.layer(), Layer::Upper);
        assert_eq!(b.press(Act::Key(Sym::Char('A'))), Some(Out::Send { sym: Sym::Char('A'), mods: 0 }));
        assert_eq!(b.layer(), Layer::Lower);
    }

    #[test]
    fn the_strip_line_starts_at_the_keys_and_ends_before_hide() {
        for width in [800.0, 1920.0] {
            let caps = Board::default().caps(width);
            let (x, w) = line_box(&caps);
            let hide = caps.iter().find(|c| c.act == Act::Hide).unwrap();
            assert_eq!(x, caps[1].x, "{width}");
            assert!(x + w < hide.x, "{width}: the words run into hide");
        }
    }

    #[test]
    fn a_tap_between_keys_is_no_key() {
        let caps = Board::default().caps(1280.0);
        let q = caps.iter().position(|c| c.act == Act::Key(Sym::Char('q'))).unwrap();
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
