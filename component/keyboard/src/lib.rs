//! The secure keyboard: an on-screen keyboard for a password, a PIN or a
//! code, drawn by the screen that asks (the login screen, the lock, the
//! dialog), so a person with a touchscreen alone can type it. It is no
//! input method: no other program sees a key, nothing is predicted,
//! learned or kept, and a key pressed goes straight to the asking field.
//!
//! Four layers, five rows each, all the same size: the lower case, the
//! upper case (ABC), the symbols (#+=), every printable ASCII character
//! among those three, and a number pad for a PIN. The keys are
//! square-cornered boxes sized for a finger. This crate says where each
//! key stands and what it does; the screen paints them.

/// A key's width and height, and the air between keys, in pixels: 46 by 44, a finger's size at a screen's own scale.
pub const UNIT: f64 = 46.0;
pub const HIGH: f64 = 44.0;
pub const GAP: f64 = 5.0;
pub const COLS: f64 = 10.0;
pub const ROWS: usize = 5;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Layer {
    Lower,
    Upper,
    Symbols,
    /// A PIN's: the digits in a phone's order, three across.
    Numbers,
}

/// What a key does.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Press {
    Char(char),
    /// ABC and abc: the upper case on, or off.
    Shift,
    /// #+= and abc: the symbols, or back to the letters.
    Symbols,
    /// abc on the number pad: the letters.
    Letters,
    Delete,
    Enter,
}

/// One key: its words on the keyboard, what it does, how many units wide it is.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Key {
    pub label: &'static str,
    pub press: Press,
    pub units: f64,
}

const fn ch(label: &'static str, c: char) -> Key {
    Key {
        label,
        press: Press::Char(c),
        units: 1.0,
    }
}

const fn act(label: &'static str, press: Press, units: f64) -> Key {
    Key { label, press, units }
}

const DIGITS: [Key; 10] = [
    ch("1", '1'),
    ch("2", '2'),
    ch("3", '3'),
    ch("4", '4'),
    ch("5", '5'),
    ch("6", '6'),
    ch("7", '7'),
    ch("8", '8'),
    ch("9", '9'),
    ch("0", '0'),
];

/// A third of a row: the number pad's keys.
const THIRD: f64 = COLS / 3.0;

fn letters(s: &[(&'static str, char)]) -> Vec<Key> {
    s.iter().map(|(l, c)| ch(l, *c)).collect()
}

/// The keys of a layer, row by row; `enter` is the action key's word ("unlock", "log in", "enter").
pub fn rows(layer: Layer, enter: &'static str) -> [Vec<Key>; ROWS] {
    let space = act("space", Press::Char(' '), 5.0);
    let go = act(enter, Press::Enter, 2.0);
    let del = act("del", Press::Delete, 1.5);
    match layer {
        Layer::Lower => [
            DIGITS.to_vec(),
            letters(&[
                ("q", 'q'),
                ("w", 'w'),
                ("e", 'e'),
                ("r", 'r'),
                ("t", 't'),
                ("y", 'y'),
                ("u", 'u'),
                ("i", 'i'),
                ("o", 'o'),
                ("p", 'p'),
            ]),
            letters(&[
                ("a", 'a'),
                ("s", 's'),
                ("d", 'd'),
                ("f", 'f'),
                ("g", 'g'),
                ("h", 'h'),
                ("j", 'j'),
                ("k", 'k'),
                ("l", 'l'),
                ("-", '-'),
            ]),
            [
                vec![act("ABC", Press::Shift, 1.5)],
                letters(&[("z", 'z'), ("x", 'x'), ("c", 'c'), ("v", 'v'), ("b", 'b'), ("n", 'n'), ("m", 'm')]),
                vec![del],
            ]
            .concat(),
            vec![act("#+=", Press::Symbols, 2.0), space, ch("@", '@'), go],
        ],
        Layer::Upper => [
            DIGITS.to_vec(),
            letters(&[
                ("Q", 'Q'),
                ("W", 'W'),
                ("E", 'E'),
                ("R", 'R'),
                ("T", 'T'),
                ("Y", 'Y'),
                ("U", 'U'),
                ("I", 'I'),
                ("O", 'O'),
                ("P", 'P'),
            ]),
            letters(&[
                ("A", 'A'),
                ("S", 'S'),
                ("D", 'D'),
                ("F", 'F'),
                ("G", 'G'),
                ("H", 'H'),
                ("J", 'J'),
                ("K", 'K'),
                ("L", 'L'),
                ("_", '_'),
            ]),
            [
                vec![act("abc", Press::Shift, 1.5)],
                letters(&[("Z", 'Z'), ("X", 'X'), ("C", 'C'), ("V", 'V'), ("B", 'B'), ("N", 'N'), ("M", 'M')]),
                vec![del],
            ]
            .concat(),
            vec![act("#+=", Press::Symbols, 2.0), space, ch("@", '@'), go],
        ],
        Layer::Symbols => [
            letters(&[
                ("!", '!'),
                ("@", '@'),
                ("#", '#'),
                ("$", '$'),
                ("%", '%'),
                ("^", '^'),
                ("&", '&'),
                ("*", '*'),
                ("(", '('),
                (")", ')'),
            ]),
            letters(&[
                ("~", '~'),
                ("`", '`'),
                ("+", '+'),
                ("=", '='),
                ("[", '['),
                ("]", ']'),
                ("{", '{'),
                ("}", '}'),
                ("\\", '\\'),
                ("|", '|'),
            ]),
            letters(&[
                (";", ';'),
                (":", ':'),
                ("'", '\''),
                ("\"", '"'),
                ("<", '<'),
                (">", '>'),
                ("?", '?'),
                ("/", '/'),
                (",", ','),
                (".", '.'),
            ]),
            vec![
                act("ABC", Press::Shift, 2.5),
                act("-", Press::Char('-'), 2.5),
                act("_", Press::Char('_'), 2.5),
                act("del", Press::Delete, 2.5),
            ],
            vec![act("abc", Press::Symbols, 2.5), space, act(enter, Press::Enter, 2.5)],
        ],
        Layer::Numbers => {
            let n = |l: &'static str, c: char| act(l, Press::Char(c), THIRD);
            [
                vec![n("1", '1'), n("2", '2'), n("3", '3')],
                vec![n("4", '4'), n("5", '5'), n("6", '6')],
                vec![n("7", '7'), n("8", '8'), n("9", '9')],
                vec![act("abc", Press::Letters, THIRD), n("0", '0'), act("del", Press::Delete, THIRD)],
                vec![act(enter, Press::Enter, COLS)],
            ]
        }
    }
}

/// A key an app needs that a password never does: the system-wide keyboard's row above the layers. The
/// secure keypad has none of them.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Control {
    Escape,
    Tab,
    Ctrl,
    Alt,
    Left,
    Down,
    Up,
    Right,
}

/// The system-wide keyboard's top row, ten units as every row: Esc, Tab, Ctrl, Alt and the arrows.
pub fn controls() -> [(&'static str, Control, f64); 8] {
    [
        ("esc", Control::Escape, 1.0),
        ("tab", Control::Tab, 1.5),
        ("ctrl", Control::Ctrl, 1.5),
        ("alt", Control::Alt, 1.5),
        ("\u{2190}", Control::Left, 1.125),
        ("\u{2193}", Control::Down, 1.125),
        ("\u{2191}", Control::Up, 1.125),
        ("\u{2192}", Control::Right, 1.125),
    ]
}

/// The keyboard's state on a screen: shown or not, and its layer.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Keypad {
    pub shown: bool,
    pub layer: Layer,
}

impl Default for Keypad {
    fn default() -> Self {
        Keypad {
            shown: false,
            layer: Layer::Lower,
        }
    }
}

impl Keypad {
    /// A key pressed: the layer keys change the layer here, and what the field takes is handed back. The upper case
    /// is for one letter, as a phone's is: it goes back to the lower case after it.
    pub fn press(&mut self, k: Press) -> Option<Press> {
        match k {
            Press::Shift => {
                self.layer = match self.layer {
                    Layer::Upper => Layer::Lower,
                    _ => Layer::Upper,
                };
                None
            }
            Press::Symbols => {
                self.layer = match self.layer {
                    Layer::Symbols => Layer::Lower,
                    _ => Layer::Symbols,
                };
                None
            }
            Press::Letters => {
                self.layer = Layer::Lower;
                None
            }
            Press::Char(c) => {
                if self.layer == Layer::Upper && c.is_alphabetic() {
                    self.layer = Layer::Lower;
                }
                Some(Press::Char(c))
            }
            other => Some(other),
        }
    }

    /// The layer a question asks for: the number pad for a PIN, the letters for anything else.
    pub fn ask(&mut self, pin: bool) {
        self.layer = if pin { Layer::Numbers } else { Layer::Lower };
    }
}

/// The keys' width and height in pixels: every layer the same, so nothing moves when the layer changes.
pub fn size() -> (f64, f64) {
    (COLS * UNIT + (COLS - 1.0) * GAP, ROWS as f64 * HIGH + (ROWS as f64 - 1.0) * GAP)
}

/// Each key's box at (x, y): (x, y, w, h, key). A key ends on a whole pixel, the last of a row at the keys' edge.
pub fn boxes(layer: Layer, enter: &'static str, x: f64, y: f64) -> Vec<(f64, f64, f64, f64, Key)> {
    boxes_at(layer, enter, x, y, 1.0)
}

/// The boxes at `k` times their size: a screen narrower than the keys gets them smaller, every key on it.
pub fn boxes_at(layer: Layer, enter: &'static str, x: f64, y: f64, k: f64) -> Vec<(f64, f64, f64, f64, Key)> {
    let (w, _) = size();
    let (unit, high, gap) = (UNIT * k, HIGH * k, GAP * k);
    let mut out = vec![];
    for (r, row) in rows(layer, enter).iter().enumerate() {
        let mut kx = x;
        let ky = (y + r as f64 * (high + gap)).round();
        let n = row.len();
        for (i, key) in row.iter().enumerate() {
            let kw = if i + 1 == n {
                (x + w * k).round() - kx
            } else {
                (unit * key.units + gap * (key.units - 1.0)).round()
            };
            out.push((kx, ky, kw, high.round(), *key));
            kx += kw + gap.round();
        }
    }
    out
}

/// The key under the pixel (px, py) of keys drawn at (x, y): the air between keys is no key.
pub fn hit(layer: Layer, enter: &'static str, x: f64, y: f64, px: f64, py: f64) -> Option<Press> {
    hit_at(layer, enter, x, y, 1.0, px, py)
}

/// hit, for keys at `k` times their size.
pub fn hit_at(layer: Layer, enter: &'static str, x: f64, y: f64, k: f64, px: f64, py: f64) -> Option<Press> {
    boxes_at(layer, enter, x, y, k)
        .into_iter()
        .find(|(kx, ky, kw, kh, _)| px >= *kx && px < kx + kw && py >= *ky && py < ky + kh)
        .map(|(.., k)| k.press)
}

/// How a key's word is drawn: a character in the text's color, a word (del, ABC) muted, the action bold in the
/// accent.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Look {
    Char,
    Word,
    Action,
}

/// One key as the screen paints it: its box in the lit color, its word in the middle.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Face {
    pub x: f64,
    pub y: f64,
    pub w: f64,
    pub h: f64,
    pub label: &'static str,
    pub look: Look,
    pub press: Press,
}

/// Every key of a layer drawn at (x, y).
pub fn faces(layer: Layer, enter: &'static str, x: f64, y: f64) -> Vec<Face> {
    faces_at(layer, enter, x, y, 1.0)
}

/// faces, at `k` times their size.
pub fn faces_at(layer: Layer, enter: &'static str, x: f64, y: f64, k: f64) -> Vec<Face> {
    boxes_at(layer, enter, x, y, k)
        .into_iter()
        .map(|(x, y, w, h, k)| Face {
            x,
            y,
            w,
            h,
            label: k.label,
            look: if k.press == Press::Enter {
                Look::Action
            } else if k.label.chars().count() > 1 {
                Look::Word
            } else {
                Look::Char
            },
            press: k.press,
        })
        .collect()
}

/// The keyboard as its own panel, apart from what asks: flush with the screen's foot, as wide as `width` (the
/// card above it, its edges the card's) or the keys and a gap either side, whichever is wider, its middle under the
/// card's. `air` is the room
/// around the keys (a row and a half of the text, say). It comes and goes; the card never moves for it.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Panel {
    pub x: f64,
    pub y: f64,
    pub w: f64,
    pub h: f64,
    /// Where the keys start, and their size: 1, or less on a screen narrower than the keys.
    pub keys: (f64, f64),
    pub scale: f64,
}

pub fn panel(screen_w: f64, screen_h: f64, middle: f64, width: f64, air: f64) -> Panel {
    let (kw, kh) = size();
    // a screen narrower than the keys and a gap either side gets them smaller: every key stays on it
    let scale = ((screen_w - 2.0 * GAP) / kw).clamp(0.3, 1.0);
    let (kw, kh) = (kw * scale, kh * scale);
    // the card's width when the keys fit it: the panel's edges are the card's
    let w = width.max(kw + 2.0 * GAP).min(screen_w).round();
    let h = (kh + 2.0 * air).round();
    let x = (middle - w / 2.0).clamp(0.0, (screen_w - w).max(0.0)).round();
    let y = (screen_h - h).max(0.0);
    Panel {
        x,
        y,
        w,
        h,
        keys: ((x + (w - kw) / 2.0).round(), (y + air).round()),
        scale,
    }
}

/// The panel's height for `air`: a screen keeps this much room under its card, so the card stands where it will
/// stand when the keys come.
pub fn panel_height(air: f64) -> f64 {
    (size().1 + 2.0 * air).round()
}

#[cfg(test)]
mod tests {
    use super::*;

    const ALL: [Layer; 4] = [Layer::Lower, Layer::Upper, Layer::Symbols, Layer::Numbers];

    #[test]
    fn the_controls_row_is_ten_units_wide_and_names_each_key_once() {
        let row = controls();
        let units: f64 = row.iter().map(|(_, _, u)| u).sum();
        assert!((units - COLS).abs() < 1e-9);
        for (i, (_, c, _)) in row.iter().enumerate() {
            assert!(row[i + 1..].iter().all(|(_, d, _)| d != c), "{c:?} twice");
        }
    }

    #[test]
    fn every_row_is_ten_units_wide() {
        for layer in ALL {
            for row in rows(layer, "unlock") {
                let units: f64 = row.iter().map(|k| k.units).sum();
                assert!(
                    (units - COLS).abs() < 1e-9,
                    "{:?}: {:?}",
                    layer,
                    row.iter().map(|k| k.label).collect::<Vec<_>>()
                );
            }
        }
    }

    #[test]
    fn every_row_ends_at_the_keys_edge() {
        let (w, _) = size();
        for layer in ALL {
            let b = boxes(layer, "unlock", 10.0, 0.0);
            for r in 0..ROWS {
                let last = b.iter().rfind(|(_, y, ..)| *y == r as f64 * (HIGH + GAP)).unwrap();
                assert_eq!(last.0 + last.2, 10.0 + w, "{:?} row {}", layer, r);
            }
        }
    }

    #[test]
    fn every_printable_ascii_character_has_a_key() {
        let mut have = std::collections::HashSet::new();
        for layer in [Layer::Lower, Layer::Upper, Layer::Symbols] {
            for row in rows(layer, "unlock") {
                for k in row {
                    if let Press::Char(c) = k.press {
                        have.insert(c);
                    }
                }
            }
        }
        let missing: String = (' '..='~').filter(|c| !have.contains(c)).collect();
        assert!(missing.is_empty(), "no key for {:?}", missing);
    }

    #[test]
    fn the_keys_land_where_they_are_drawn_and_the_air_is_no_key() {
        assert_eq!(hit(Layer::Lower, "unlock", 0.0, 0.0, 1.0, 1.0), Some(Press::Char('1')));
        assert_eq!(hit(Layer::Lower, "unlock", 0.0, 0.0, UNIT + 1.0, 1.0), None, "the gap after the first key");
        let (w, h) = size();
        assert_eq!(hit(Layer::Lower, "unlock", 0.0, 0.0, w - 1.0, h - 1.0), Some(Press::Enter));
        assert_eq!(
            hit(Layer::Lower, "unlock", 100.0, 100.0, 101.0, 100.0 + HIGH + GAP + 1.0),
            Some(Press::Char('q'))
        );
        assert_eq!(hit(Layer::Lower, "unlock", 0.0, 0.0, w + 1.0, 1.0), None);
        assert_eq!(hit(Layer::Numbers, "unlock", 0.0, 0.0, w - 1.0, 1.0), Some(Press::Char('3')));
        assert_eq!(
            hit(Layer::Numbers, "unlock", 0.0, 0.0, 1.0, h - 1.0),
            Some(Press::Enter),
            "the PIN's action key is the row"
        );
    }

    #[test]
    fn the_upper_case_is_for_one_letter_and_the_symbols_stay() {
        let mut p = Keypad::default();
        assert_eq!(p.press(Press::Shift), None);
        assert_eq!(p.layer, Layer::Upper);
        assert_eq!(p.press(Press::Char('Q')), Some(Press::Char('Q')));
        assert_eq!(p.layer, Layer::Lower, "back to the lower case after one letter");
        p.press(Press::Symbols);
        assert_eq!(p.press(Press::Char('#')), Some(Press::Char('#')));
        assert_eq!(p.layer, Layer::Symbols, "the symbols stay until abc");
        p.press(Press::Symbols);
        assert_eq!(p.layer, Layer::Lower);
        assert_eq!(p.press(Press::Delete), Some(Press::Delete));
    }

    #[test]
    fn a_pin_gets_the_number_pad_and_abc_leaves_it() {
        let mut p = Keypad::default();
        p.ask(true);
        assert_eq!(p.layer, Layer::Numbers);
        assert_eq!(p.press(Press::Char('7')), Some(Press::Char('7')));
        assert_eq!(p.layer, Layer::Numbers, "a digit keeps the pad");
        assert_eq!(p.press(Press::Letters), None);
        assert_eq!(p.layer, Layer::Lower);
        p.ask(false);
        assert_eq!(p.layer, Layer::Lower);
    }

    #[test]
    fn the_faces_say_how_each_word_is_drawn() {
        let f = faces(Layer::Lower, "unlock", 0.0, 0.0);
        assert_eq!(f.iter().find(|k| k.label == "q").unwrap().look, Look::Char);
        assert_eq!(f.iter().find(|k| k.label == "del").unwrap().look, Look::Word);
        assert_eq!(f.iter().find(|k| k.label == "unlock").unwrap().look, Look::Action);
    }

    #[test]
    fn the_panel_stands_on_the_screens_foot_under_the_card() {
        let p = panel(1920.0, 1080.0, 960.0, 565.0, 30.0);
        let (kw, kh) = size();
        assert_eq!(p.y + p.h, 1080.0, "flush with the foot");
        assert_eq!(p.w, 565.0, "the card's width");
        assert_eq!(p.x, (960.0 - 565.0 / 2.0_f64).round());
        assert!(p.keys.0 >= p.x && p.keys.0 + kw <= p.x + p.w);
        assert_eq!(p.keys.1, p.y + 30.0);
        assert_eq!(p.h, panel_height(30.0));
        assert_eq!(p.h, (kh + 60.0).round());
        // a narrow card: the panel is as wide as the keys and a gap either side
        let n = panel(1920.0, 1080.0, 960.0, 200.0, 30.0);
        assert_eq!(n.w, (kw + 2.0 * GAP).round());
        // a screen narrower than the keys: the panel fills it, from its left edge, and every key is on it
        for sw in [400.0, 360.0, 320.0] {
            let s = panel(sw, 800.0, sw / 2.0, 565.0, 30.0);
            assert_eq!((s.x, s.w), (0.0, sw));
            assert!(s.scale < 1.0);
            for layer in ALL {
                for (x, y, w, h, k) in boxes_at(layer, "unlock", s.keys.0, s.keys.1, s.scale) {
                    assert!(x >= 0.0 && x + w <= sw && y + h <= 800.0, "{:?} at {x} is off a {sw}-pixel screen", k.label);
                }
            }
            assert_eq!(
                hit_at(Layer::Lower, "unlock", s.keys.0, s.keys.1, s.scale, s.keys.0 + 1.0, s.keys.1 + 1.0),
                Some(Press::Char('1'))
            );
        }
        assert_eq!(panel(1920.0, 1080.0, 960.0, 565.0, 30.0).scale, 1.0);
    }
}
