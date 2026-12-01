//! The lock's drawing: the login screen's sibling. On the main screen a strip
//! down the left side in the panel's ground holds the machine, the time,
//! "locked", the person's name, the password field, the keypad when a finger
//! asked for it, and the hint; the rest of every screen is its wallpaper.
//! Every color is a slot of the palette.

use crate::draw::{rows_steps, Cell, Rgb, Step, Tones};
use crate::grid::{Buffer, Color, Modifier, Rect, Style};
use crate::keypad::{self, Press};
use crate::lock::{Lock, View};
use crate::login::ui::{rows, BULLET, COL, CURSOR, FIELD_COL, FIELD_W, STRIP};
use crate::login::{Key, Note};
use crate::palette::Palette;
use crate::scrub::{cells, cut};
use crate::ui::CROSS;

/// The action key's word on the keypad.
pub const ENTER: &str = "unlock";

/// What a click or a tap lands on.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Hit {
    /// The field: a tap there brings the keypad up.
    Field,
    Pad(Press),
    Key(Key),
}

/// Where the main screen's pieces are, in pixels: the field's row, the keypad's corner, the hint's chips.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Layout {
    pub field: (f64, f64, f64, f64),
    pub pad: Option<(f64, f64)>,
    pub chips: Vec<(f64, f64, f64, f64, Key)>,
}

fn rgb(c: Color, or: Rgb) -> Rgb {
    match c {
        Color::Rgb(r, g, b) => [r, g, b],
        _ => or,
    }
}

/// The hint under the form: its chips, their words, the key each stands for.
fn hint(l: &Lock) -> [(&'static str, &'static str, Key); 2] {
    match l.view {
        View::Form => [("Enter", "unlock", Key::Enter), ("Esc", "clear", Key::Esc)],
        View::Ask => [("Enter", "go on", Key::Enter), ("Esc", "cancel", Key::Esc)],
    }
}

const HINT_GAP: u16 = 3;

/// The main screen: the strip's steps over the picture, and where its pieces are. `w` by `h` pixels, the screen's
/// own size; `clock` is the time as the login screen says it.
pub fn main(l: &Lock, pal: &Palette, cell: Cell, h: f64, clock: &str) -> (Vec<Step>, Layout) {
    let n = (h / cell.h).floor().max(1.0) as u16;
    let mut b = Buffer::empty(Rect::new(0, 0, STRIP, n));
    let st = |c: Color| Style::default().fg(c).bg(pal.surface);
    for y in 0..n {
        b.set_string(0, y, &" ".repeat(STRIP as usize), st(pal.fg));
    }
    let put = |b: &mut Buffer, x: u16, y: u16, t: &str, s: Style| -> u16 {
        if y >= n || x >= STRIP - 2 {
            return x;
        }
        let t = cut(t, (STRIP - 2 - x) as usize);
        b.set_string(x, y, &t, s);
        x + cells(&t) as u16
    };
    put(&mut b, COL, 3, &l.host, st(pal.fg).add_modifier(Modifier::BOLD));
    put(&mut b, COL, 4, &l.distro, st(pal.muted));
    put(&mut b, COL, 6, clock, st(pal.muted));
    let (r0, _, _) = rows(n);
    put(&mut b, COL, r0, "locked", st(pal.fg).add_modifier(Modifier::BOLD));
    put(&mut b, COL, r0 + 3, "user", st(pal.muted));
    put(&mut b, FIELD_COL + 1, r0 + 3, &l.user, st(pal.fg));
    let field = |b: &mut Buffer, y: u16, label: &str, text: &str, focus: bool| {
        put(b, COL, y, label, st(if focus { pal.accent } else { pal.muted }));
        let lit = Style::default().fg(pal.fg).bg(pal.lit);
        b.set_string(FIELD_COL, y, &" ".repeat(FIELD_W as usize), lit);
        let room = FIELD_W.saturating_sub(3) as usize;
        let shown: String = if cells(text) > room {
            text.chars().skip(text.chars().count() - room).collect()
        } else {
            text.into()
        };
        b.set_string(FIELD_COL + 1, y, &shown, lit);
        if focus {
            b.set_string(FIELD_COL + 1 + cells(&shown) as u16, y, CURSOR, Style::default().fg(pal.accent).bg(pal.lit));
        }
    };
    let field_row = match l.view {
        View::Form => {
            let dots = BULLET.repeat(l.busy.unwrap_or(l.password.len()));
            field(&mut b, r0 + 5, "password", &dots, l.busy.is_none());
            r0 + 5
        }
        View::Ask => {
            put(&mut b, COL, r0 + 5, &l.question, st(pal.fg));
            let shown = if l.shown {
                // PAM shows this answer as it is typed (a code): it is no secret
                String::from_utf8_lossy(l.answer.expose()).into_owned()
            } else {
                BULLET.repeat(l.busy.unwrap_or(l.answer.len()))
            };
            field(&mut b, r0 + 7, "answer", &shown, l.busy.is_none());
            r0 + 7
        }
    };
    match &l.note {
        Some(Note::Wrong(t)) => {
            let x = put(&mut b, COL, field_row + 2, CROSS, st(pal.alarm));
            put(&mut b, x, field_row + 2, &format!(" {}", t), st(pal.fg));
        }
        Some(Note::Plain(t)) => {
            put(&mut b, COL, field_row + 2, t, st(pal.muted));
        }
        None => {}
    }
    let pad_row = field_row + 4;
    let (_, pad_h) = keypad::size();
    let hint_row = if l.keypad.shown {
        pad_row + (pad_h / cell.h).ceil() as u16 + 2
    } else {
        pad_row
    };
    let mut chips = vec![];
    let mut x = COL;
    for (i, (k, w, key)) in hint(l).iter().enumerate() {
        if i > 0 {
            x = put(&mut b, x, hint_row, &" ".repeat(HINT_GAP as usize), st(pal.muted));
        }
        let from = x;
        x = put(&mut b, x, hint_row, &format!(" {} ", k), Style::default().fg(pal.fg).bg(pal.lit));
        x = put(&mut b, x, hint_row, &format!(" {}", w), st(pal.muted));
        chips.push((from as f64 * cell.w, hint_row as f64 * cell.h, (x - from) as f64 * cell.w, cell.h, *key));
    }
    let t = Tones {
        ground: rgb(pal.surface, [0x1f; 3]),
        ink: rgb(pal.fg, [0xaa; 3]),
        slot: &|_| [0xaa; 3],
    };
    let mut out = vec![Step::Fill {
        x: 0.0,
        y: 0.0,
        w: STRIP as f64 * cell.w,
        h,
        color: t.ground,
    }];
    out.extend(rows_steps(&b, cell, &t, 0, n));
    let pad = l.keypad.shown.then_some((COL as f64 * cell.w, pad_row as f64 * cell.h));
    if let Some((px, py)) = pad {
        out.extend(keypad::steps(l.keypad, ENTER, pal, cell, px, py));
    }
    let layout = Layout {
        field: (
            COL as f64 * cell.w,
            field_row as f64 * cell.h,
            (FIELD_COL + FIELD_W - COL) as f64 * cell.w,
            cell.h,
        ),
        pad,
        chips,
    };
    (out, layout)
}

/// What a click or a tap at (x, y) of the main screen lands on.
pub fn hit(l: &Lock, at: &Layout, x: f64, y: f64) -> Option<Hit> {
    let inside = |(bx, by, bw, bh): (f64, f64, f64, f64)| x >= bx && x < bx + bw && y >= by && y < by + bh;
    if let Some((px, py)) = at.pad {
        if let Some(p) = keypad::hit(l.keypad.layer, ENTER, px, py, x, y) {
            return Some(Hit::Pad(p));
        }
    }
    if inside(at.field) {
        return Some(Hit::Field);
    }
    at.chips.iter().find(|(bx, by, bw, bh, _)| inside((*bx, *by, *bw, *bh))).map(|c| Hit::Key(c.4))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pal() -> Palette {
        Palette::from(|k| match k {
            "HEX_FG" => Some("c4e4cb".into()),
            "HEX_ACCENT" => Some("7beba2".into()),
            "PANEL_BG" => Some("1c2a24".into()),
            "PANEL_HI" => Some("2d3c34".into()),
            _ => None,
        })
    }

    const CELL: Cell = Cell { w: 10.0, h: 20.0 };

    #[test]
    fn a_tap_on_the_field_a_key_or_a_chip_lands_on_it() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        let (_, at) = main(&l, &pal(), CELL, 1080.0, "now");
        assert_eq!(at.pad, None, "no keypad until a finger asks");
        let (fx, fy, _, _) = at.field;
        assert_eq!(hit(&l, &at, fx + 200.0, fy + 5.0), Some(Hit::Field));
        let (cx, cy, _, _, _) = at.chips[0];
        assert_eq!(hit(&l, &at, cx + 1.0, cy + 1.0), Some(Hit::Key(Key::Enter)));
        l.touched();
        let (_, at) = main(&l, &pal(), CELL, 1080.0, "now");
        let (px, py) = at.pad.expect("the keypad is up");
        assert_eq!(hit(&l, &at, px + 1.0, py + 1.0), Some(Hit::Pad(Press::Char('1'))));
        let (_, cy2, _, _, _) = at.chips[0];
        assert!(cy2 > py + keypad::size().1, "the hint goes under the keypad");
        assert_eq!(hit(&l, &at, 1500.0, 500.0), None, "the wallpaper is no target");
    }

    #[test]
    fn the_strip_draws_no_password_character() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        for c in "hunter2".chars() {
            l.key(Key::Char(c));
        }
        let (steps, _) = main(&l, &pal(), CELL, 1080.0, "now");
        let drawn: String = steps
            .iter()
            .filter_map(|s| match s {
                Step::Symbol { text, .. } | Step::Text { text, .. } => Some(text.as_str()),
                _ => None,
            })
            .collect();
        assert!(!drawn.contains("hunter"), "only dots stand for the password");
        assert_eq!(drawn.matches(BULLET).count(), 7);
    }
}
