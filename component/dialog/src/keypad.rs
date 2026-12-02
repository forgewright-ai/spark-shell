//! The secure keyboard (component/keyboard) as the dialog paints it: each key a box of the lit color, its word in the
//! middle, a letter in the text's color, a word (del, ABC) muted, the action key's word bold in the accent.

pub use spark_keyboard::*;

use crate::draw::{Cell, Rgb, Size, Step};
use crate::palette::Palette;

fn rgb(c: crate::grid::Color, or: Rgb) -> Rgb {
    match c {
        crate::grid::Color::Rgb(r, g, b) => [r, g, b],
        _ => or,
    }
}

/// The keys of the keyboard's layer drawn at (x, y).
pub fn steps(pad: Keypad, enter: &'static str, pal: &Palette, cell: Cell, x: f64, y: f64) -> Vec<Step> {
    steps_at(pad, enter, pal, cell, x, y, 1.0)
}

/// steps, with the keys at `k` times their size (a narrow screen's).
pub fn steps_at(pad: Keypad, enter: &'static str, pal: &Palette, cell: Cell, x: f64, y: f64, k: f64) -> Vec<Step> {
    let lit = rgb(pal.lit, [0x33; 3]);
    let fg = rgb(pal.fg, [0xaa; 3]);
    let muted = rgb(pal.muted, [0x7f; 3]);
    let accent = rgb(pal.accent, [0x55, 0x55, 0xff]);
    let mut out = vec![];
    for f in faces_at(pad.layer, enter, x, y, k) {
        out.push(Step::Fill {
            x: f.x,
            y: f.y,
            w: f.w,
            h: f.h,
            color: lit,
        });
        let tw = f.label.chars().count() as f64 * cell.w;
        out.push(Step::Text {
            x: (f.x + (f.w - tw) / 2.0).round(),
            y: (f.y + (f.h - cell.h) / 2.0).round(),
            text: f.label.into(),
            size: Size::Main,
            color: match f.look {
                Look::Action => accent,
                Look::Word => muted,
                Look::Char => fg,
            },
            bold: f.look == Look::Action,
        });
    }
    out
}

/// The keyboard in its own panel at the screen's foot, in the card's ground: its steps.
pub fn panel_steps(pad: Keypad, enter: &'static str, pal: &Palette, cell: Cell, p: &Panel) -> Vec<Step> {
    let mut out = vec![Step::Fill {
        x: p.x,
        y: p.y,
        w: p.w,
        h: p.h,
        color: rgb(pal.surface, [0x1f; 3]),
    }];
    out.extend(steps_at(pad, enter, pal, cell, p.keys.0, p.keys.1, p.scale));
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_key_is_a_box_and_its_word() {
        let pal = Palette::from(|_| None);
        let cell = Cell { w: 10.0, h: 20.0 };
        let s = steps(Keypad::default(), "unlock", &pal, cell, 0.0, 0.0);
        let keys = faces(Layer::Lower, "unlock", 0.0, 0.0).len();
        assert_eq!(s.len(), 2 * keys);
        assert!(s.iter().any(|x| matches!(x, Step::Text { text, bold: true, .. } if text == "unlock")));
    }
}
