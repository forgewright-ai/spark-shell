//! The session's card (component/session) as the dialog draws it: in a window of its own, in pixels from the
//! text's cells; in a terminal, in its cells. One drawing for the login screen and the lock.

use crate::draw::{Cell, Rgb, Size, Step};
use crate::grid::{Buffer, Color, Modifier, Style};
use crate::keypad::{self, standard, Keypad};
use crate::palette::Palette;
use spark_session::card::{Card, Mark, Sign, Tone};

fn rgb(c: Color, or: Rgb) -> Rgb {
    match c {
        Color::Rgb(r, g, b) => [r, g, b],
        _ => or,
    }
}

/// A role's color in the palette.
pub fn color(p: &Palette, t: Tone) -> Color {
    match t {
        Tone::Ground => p.surface,
        Tone::Band => p.band,
        Tone::Lit => p.lit,
        Tone::Fg => p.fg,
        Tone::Muted => p.muted,
        Tone::Accent => p.accent,
        Tone::Alarm => p.alarm,
        Tone::Ok => p.ok,
    }
}

pub fn tone(p: &Palette, t: Tone) -> Rgb {
    rgb(color(p, t), [0x80; 3])
}

/// A sign of the bar's family at (x, y), `side` pixels square.
pub fn sign(s: Sign, x: f64, y: f64, side: f64, color: Rgb) -> Step {
    Step::Sign {
        x,
        y,
        side,
        shapes: spark_session::icons::shapes(s.name()).unwrap_or(&[]),
        color,
    }
}

/// Both credential screens paint and hit-test the same card and keyboard.
/// A PIN starts with the number pad. Its letters key opens the full layout.
pub enum Target {
    Pad(keypad::Press),
    Standard(standard::Act),
    Card(spark_session::card::Hit),
}

impl Target {
    pub fn erases(&self) -> bool {
        matches!(
            self,
            Self::Standard(standard::Act::Press(standard::Does::Named(standard::Named::BackSpace))) | Self::Pad(keypad::Press::Delete)
        )
    }
}

enum Board {
    Pin(Keypad, keypad::Panel),
    Text(keypad::StandardPanel),
}

pub struct Layout {
    x: f64,
    y: f64,
    cell: Cell,
    board: Option<Board>,
}

const ENTER: &str = "enter";

impl Layout {
    pub fn new(w: f64, h: f64, cell: Cell, card: &Card, pad: Keypad, keys: &standard::Keys) -> Self {
        // Reserve the same room even when hidden. Opening the keyboard never moves the field.
        let max = (h * 0.33).floor();
        let (col, row) = spark_session::card::place(w / cell.w, h / cell.h, card.cols, card.rows, max / cell.h);
        let (x, y) = ((col * cell.w).round(), (row * cell.h).round());
        let board = if !pad.shown {
            None
        } else if pad.layer == keypad::Layer::Numbers {
            let width = (card.cols * cell.w).round();
            let mut p = keypad::panel(w, h, x + width / 2.0, width, (1.5 * cell.h).round());
            if p.h > max {
                p.scale *= max / p.h;
                p.h = max;
                p.y = h - max;
                let (kw, kh) = keypad::size();
                p.keys = ((w - kw * p.scale) / 2.0, p.y + (max - kh * p.scale) / 2.0);
            }
            Some(Board::Pin(pad, p))
        } else {
            Some(Board::Text(keypad::standard_panel(keys, w, h)))
        };
        Self { x, y, cell, board }
    }

    pub fn hit(&self, card: &Card, x: f64, y: f64) -> Option<Target> {
        match &self.board {
            Some(Board::Text(p)) if y >= p.top => standard::hit(&p.caps, x, y - p.top).map(|i| Target::Standard(p.caps[i].act)),
            Some(Board::Pin(pad, p)) if y >= p.y && x >= p.x && x < p.x + p.w => {
                keypad::hit_at(pad.layer, ENTER, p.keys.0, p.keys.1, p.scale, x, y).map(Target::Pad)
            }
            _ => card.hit((x - self.x) / self.cell.w, (y - self.y) / self.cell.h).map(Target::Card),
        }
    }

    pub fn draw(&self, card: &Card, pal: &Palette, keyboard: &Palette, small: Cell) -> Vec<Step> {
        let mut out = steps(card, pal, self.cell, self.x, self.y);
        match &self.board {
            Some(Board::Text(p)) => out.extend(keypad::standard_steps(p, keyboard, self.cell, small)),
            Some(Board::Pin(pad, p)) => out.extend(keypad::panel_steps(*pad, ENTER, keyboard, self.cell, p)),
            None => {}
        }
        out
    }
}

/// The card's steps, its corner at the pixel (x, y).
pub fn steps(card: &Card, pal: &Palette, cell: Cell, x: f64, y: f64) -> Vec<Step> {
    let px = |col: f64| (x + col * cell.w).round();
    let py = |row: f64| (y + row * cell.h).round();
    card.marks
        .iter()
        .map(|m| match m {
            Mark::Fill { col, row, cols, rows, tone: t } => Step::Fill {
                x: px(*col),
                y: py(*row),
                w: px(col + cols) - px(*col),
                h: py(row + rows) - py(*row),
                color: tone(pal, *t),
            },
            Mark::Text {
                col,
                row,
                text,
                tone: t,
                bold,
                big,
            } => Step::Text {
                x: px(*col),
                y: py(*row),
                text: text.clone(),
                size: if *big { Size::Head } else { Size::Main },
                color: tone(pal, *t),
                bold: *bold,
            },
            Mark::Sign {
                col,
                row,
                rows,
                sign: s,
                tone: t,
            } => sign(*s, px(*col), py(*row), (rows * cell.h).round(), tone(pal, *t)),
        })
        .collect()
}

/// The card in a terminal's cells, its corner at (col, row): whole cells, the large name bold, no signs.
pub fn cells(card: &Card, pal: &Palette, buf: &mut Buffer, col: u16, row: u16) {
    let area = buf.area;
    let at = |c: f64, r: f64| (col as f64 + c.floor(), row as f64 + r.floor());
    for m in &card.marks {
        match m {
            Mark::Fill {
                col: c,
                row: r,
                cols,
                rows,
                tone: t,
            } => {
                let (x0, y0) = at(*c, *r);
                let (x1, y1) = (col as f64 + (c + cols).ceil(), row as f64 + (r + rows).ceil());
                let st = Style::default().bg(color(pal, *t));
                for y in (y0 as u16)..(y1 as u16).min(area.height) {
                    for x in (x0 as u16)..(x1 as u16).min(area.width) {
                        buf[(x, y)].set_symbol(" ").set_style(st);
                    }
                }
            }
            Mark::Text {
                col: c,
                row: r,
                text,
                tone: t,
                bold,
                big,
            } => {
                // a space draws nothing, as in a window: the cursor after a large name is drawn so
                let lead = text.chars().take_while(|ch| *ch == ' ').count();
                let text = &text[lead..];
                let (x, y) = at(*c + lead as f64, *r);
                if (x as u16) < area.width && (y as u16) < area.height {
                    let mut st = Style::default().fg(color(pal, *t));
                    if *bold || *big {
                        st = st.add_modifier(Modifier::BOLD);
                    }
                    buf.set_string(x as u16, y as u16, text, st);
                }
            }
            Mark::Sign { .. } => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use spark_session::lock::Lock;

    #[test]
    fn a_pin_and_its_letters_key_use_the_same_space_on_both_screens() {
        let cell = Cell { w: 10.0, h: 20.0 };
        let mut l = Lock::new("test", "", "");
        l.touched();
        l.turn(spark_session::auth::Turn::Ask {
            prompt: "PIN".into(),
            shown: false,
        });
        let c = spark_session::card::lock(&l, "", spark_session::card::WIDTH);
        let (w, h) = (1280.0, 720.0);
        let pin = Layout::new(w, h, cell, &c, l.keypad, &l.keys);
        let Some(Board::Pin(_, p)) = &pin.board else { panic!("expected digits") };
        assert!(p.h <= h * 0.33);
        let mut found = false;
        for (x, y, width, height, _) in keypad::boxes_at(l.keypad.layer, ENTER, p.keys.0, p.keys.1, p.scale) {
            if let Some(Target::Pad(keypad::Press::Letters)) = pin.hit(&c, x + width / 2.0, y + height / 2.0) {
                found = true;
                l.press(keypad::Press::Letters);
                break;
            }
        }
        assert!(found);
        let text = Layout::new(w, h, cell, &c, l.keypad, &l.keys);
        assert!(matches!(text.board, Some(Board::Text(_))));
        assert_eq!((pin.x, pin.y), (text.x, text.y));
    }

    #[test]
    fn the_card_draws_in_pixels_and_in_cells_alike() {
        let pal = Palette::from(|k| (k == "PANEL_BG").then(|| "1c2a24".into()));
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.touched();
        l.turn(spark_session::auth::Turn::Told("Place your finger on the reader".into()));
        let c = spark_session::card::lock(&l, "09:41", spark_session::card::WIDTH);
        let s = steps(&c, &pal, Cell { w: 10.0, h: 20.0 }, 100.0, 50.0);
        assert_eq!(s.len(), c.marks.len());
        assert!(matches!(
            s[0],
            Step::Fill {
                x: 100.0,
                y: 50.0,
                color: [0x1c, 0x2a, 0x24],
                ..
            }
        ));
        assert!(s.iter().any(|x| matches!(x, Step::Sign { shapes, .. } if !shapes.is_empty())));
        assert!(s.iter().any(|x| matches!(x, Step::Text { text, size: Size::Head, .. } if text == "ada")));
        let mut b = Buffer::empty(crate::grid::Rect::new(0, 0, 80, 24));
        cells(&c, &pal, &mut b, 2, 1);
        let row: String = (0..80).map(|x| b[(x, 1 + 4)].symbol().to_string()).collect();
        assert!(row.contains("ada"), "{row}");
    }
}
