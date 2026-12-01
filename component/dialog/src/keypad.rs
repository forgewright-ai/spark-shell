//! The secure keypad: an on-screen keyboard for a password field, drawn by
//! the field's own screen (the lock, the login screen, the dialog), so a
//! person with a touchscreen alone can type a password. It is no input
//! method: no other program sees a key, nothing is predicted, learned or
//! kept, and a key pressed goes straight to the field's Secret.
//!
//! Three layers, ten keys wide, five rows: the lower case, the upper case
//! (ABC), and the symbols (#+=), every printable ASCII character among
//! them. Keys are square-cornered boxes in the panel's lit color, sized
//! for a finger.

use crate::draw::{Cell, Rgb, Size, Step};
use crate::palette::Palette;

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
}

/// What a key does.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Press {
    Char(char),
    /// ABC and abc: the upper case on, or off.
    Shift,
    /// #+= and abc: the symbols, or back to the letters.
    Symbols,
    Delete,
    Enter,
}

/// One key: its words on the keypad, what it does, how many units wide it is.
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

/// The keys of a layer, row by row; `enter` is the action key's word ("unlock", "log in", "save").
pub fn rows(layer: Layer, enter: &'static str) -> [Vec<Key>; ROWS] {
    let space = act("space", Press::Char(' '), 5.0);
    let go = act(enter, Press::Enter, 2.0);
    let del = act("del", Press::Delete, 1.5);
    let letters = |s: &'static [(&'static str, char)]| s.iter().map(|(l, c)| ch(l, *c)).collect::<Vec<_>>();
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
    }
}

/// The keypad's state on a screen: shown or not, and its layer.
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
            Press::Char(c) => {
                if self.layer == Layer::Upper && c.is_alphabetic() {
                    self.layer = Layer::Lower;
                }
                Some(Press::Char(c))
            }
            other => Some(other),
        }
    }
}

/// The keypad's width and height in pixels.
pub fn size() -> (f64, f64) {
    (COLS * UNIT + (COLS - 1.0) * GAP, ROWS as f64 * HIGH + (ROWS as f64 - 1.0) * GAP)
}

/// Each key's box at (x, y): (x, y, w, h, key).
pub fn boxes(layer: Layer, enter: &'static str, x: f64, y: f64) -> Vec<(f64, f64, f64, f64, Key)> {
    let mut out = vec![];
    for (r, row) in rows(layer, enter).iter().enumerate() {
        let mut kx = x;
        let ky = y + r as f64 * (HIGH + GAP);
        for k in row {
            let kw = UNIT * k.units + GAP * (k.units - 1.0);
            out.push((kx, ky, kw, HIGH, *k));
            kx += kw + GAP;
        }
    }
    out
}

/// The key under the pixel (px, py) of a keypad drawn at (x, y): the air between keys is no key.
pub fn hit(layer: Layer, enter: &'static str, x: f64, y: f64, px: f64, py: f64) -> Option<Press> {
    boxes(layer, enter, x, y)
        .into_iter()
        .find(|(kx, ky, kw, kh, _)| px >= *kx && px < kx + kw && py >= *ky && py < ky + kh)
        .map(|(.., k)| k.press)
}

fn rgb(c: crate::grid::Color, or: Rgb) -> Rgb {
    match c {
        crate::grid::Color::Rgb(r, g, b) => [r, g, b],
        _ => or,
    }
}

/// The keypad's drawing at (x, y): each key a box of the lit color, its word in the middle, a letter in the text's
/// color and a word (del, ABC) muted; the action key's word bold in the accent.
pub fn steps(pad: Keypad, enter: &'static str, pal: &Palette, cell: Cell, x: f64, y: f64) -> Vec<Step> {
    let lit = rgb(pal.lit, [0x33; 3]);
    let fg = rgb(pal.fg, [0xaa; 3]);
    let muted = rgb(pal.muted, [0x7f; 3]);
    let accent = rgb(pal.accent, [0x55, 0x55, 0xff]);
    let mut out = vec![];
    for (kx, ky, kw, kh, k) in boxes(pad.layer, enter, x, y) {
        out.push(Step::Fill {
            x: kx,
            y: ky,
            w: kw,
            h: kh,
            color: lit,
        });
        let tw = k.label.chars().count() as f64 * cell.w;
        let action = k.press == Press::Enter;
        let color = if action {
            accent
        } else if k.label.chars().count() > 1 {
            muted
        } else {
            fg
        };
        out.push(Step::Text {
            x: (kx + (kw - tw) / 2.0).round(),
            y: (ky + (kh - cell.h) / 2.0).round(),
            text: k.label.into(),
            size: Size::Main,
            color,
            bold: action,
        });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_row_is_ten_units_wide() {
        for layer in [Layer::Lower, Layer::Upper, Layer::Symbols] {
            for row in rows(layer, "unlock") {
                let units: f64 = row.iter().map(|k| k.units).sum();
                assert_eq!(units, COLS, "{:?}: {:?}", layer, row.iter().map(|k| k.label).collect::<Vec<_>>());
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
}
