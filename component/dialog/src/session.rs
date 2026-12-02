//! The session's card (component/session) as the dialog draws it: in a window of its own, in pixels from the
//! text's cells; in a terminal, in its cells. One drawing for the login screen and the lock.

use crate::draw::{Cell, Rgb, Size, Step};
use crate::grid::{Buffer, Color, Modifier, Style};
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

/// The room around the keyboard's keys in its panel: a row and a half of the text.
pub fn air(cell: Cell) -> f64 {
    (1.5 * cell.h).round()
}

/// The card's corner in pixels on a screen `w` by `h`: in the middle across, and in the middle of what is left
/// above the keyboard's panel, whether the panel shows or not, so the card never moves for it.
pub fn corner(w: f64, h: f64, cell: Cell, card: &spark_session::card::Card) -> (f64, f64) {
    let keep = crate::keypad::panel_height(air(cell)) / cell.h;
    let (col, row) = spark_session::card::place(w / cell.w, h / cell.h, card.cols, card.rows, keep);
    ((col * cell.w).round(), (row * cell.h).round())
}

/// The keyboard's panel under a card whose corner is at `x`: the card's width, flush with the screen's foot.
pub fn panel(w: f64, h: f64, cell: Cell, x: f64, card_cols: f64) -> crate::keypad::Panel {
    let width = (card_cols * cell.w).round();
    crate::keypad::panel(w, h, x + width / 2.0, width, air(cell))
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
