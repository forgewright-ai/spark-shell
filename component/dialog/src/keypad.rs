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

/// The login card has its own tint. Both keyboards use the desktop keyboard's
/// ground and secondary ink, including the gaps between keys.
pub fn keyboard_palette(get: impl Fn(&str) -> Option<String>) -> Palette {
    Palette::from(|key| match key {
        "PANEL_BG" => get("HEX_BG").or_else(|| get(key)),
        "PANEL_MUTED" => get("HEX_MUTED").or_else(|| get(key)),
        _ => get(key),
    })
}

/// A centered panel at the foot. Drawing and hit testing share the same keys and origin.
pub struct StandardPanel {
    pub caps: Vec<standard::Cap>,
    pub top: f64,
    x: f64,
    width: f64,
    height: f64,
}

pub fn standard_panel(keys: &standard::Keys, w: f64, h: f64) -> StandardPanel {
    let sizing = standard::Sizing::new(w, h, standard::MM_PER_PX_AT_96_DPI);
    let width = (sizing.layout.units() * sizing.pitch + 2.0 * standard::GAP).min(w);
    StandardPanel {
        caps: keys.caps(sizing, w),
        top: h - sizing.height(),
        x: ((w - width) / 2.0).round(),
        width,
        height: sizing.height(),
    }
}

/// Login shares the desktop's key faces and accent roles. Only the PIN pad has a different layout.
pub fn standard_steps(panel: &StandardPanel, pal: &Palette, cell: Cell, small: Cell) -> Vec<Step> {
    let lit = rgb(pal.lit, [0x33; 3]);
    let fg = rgb(pal.fg, [0xaa; 3]);
    let muted = rgb(pal.muted, [0x7f; 3]);
    let accent = rgb(pal.accent, [0x55, 0x55, 0xff]);
    let mut steps = vec![Step::Fill {
        x: panel.x,
        y: panel.top,
        w: panel.width,
        h: panel.height,
        color: rgb(pal.surface, [0x1f; 3]),
    }];
    for cap in &panel.caps {
        let y = panel.top + cap.y;
        let hide = cap.act == standard::Act::Hide;
        let inset = if hide { standard::GAP } else { 0.0 };
        steps.push(Step::Fill {
            x: cap.x,
            y: y + inset,
            w: cap.w,
            h: cap.h - 2.0 * inset,
            color: lit,
        });
        if hide {
            let label = spark_theme::lang::tr("hide");
            let caption = label.chars().count() as f64 * cell.w;
            let left = standard::Control::Hide.icon(cap.w, caption, |dx, dy, w, h| {
                steps.push(Step::Fill {
                    x: cap.x + dx,
                    y: y + dy,
                    w,
                    h,
                    color: accent,
                });
            });
            if let Some(dx) = left {
                steps.push(Step::Text {
                    x: cap.x + dx,
                    y: (y + (cap.h - cell.h) / 2.0).round(),
                    text: label,
                    size: Size::Main,
                    color: fg,
                    bold: true,
                });
            }
            continue;
        }
        let bold = matches!(cap.look, standard::Look::Action | standard::Look::On);
        let count = cap.label.chars().count() as f64;
        let (size, font) = if count * cell.w > cap.w || cell.h > cap.h {
            (Size::Small, small)
        } else {
            (Size::Main, cell)
        };
        steps.push(Step::Text {
            x: (cap.x + (cap.w - count * font.w) / 2.0).round(),
            y: (y + (cap.h - font.h) / 2.0).round(),
            text: cap.label.into(),
            size,
            color: if bold { accent } else { fg },
            bold,
        });
        for (text, right) in cap.legends(small.h) {
            let x = if right {
                cap.x + cap.w - 4.0 - small.w * text.chars().count() as f64
            } else {
                cap.x + 4.0
            };
            steps.push(Step::Text {
                x,
                y: if right { y + cap.h - small.h } else { y },
                text: text.into(),
                size: Size::Small,
                color: if right { accent } else { muted },
                bold: false,
            });
        }
    }
    steps
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn login_keyboard_covers_the_strip_and_gaps_in_the_desktop_ground() {
        let cell = Cell { w: 9.0, h: 17.0 };
        for (ground, expected) in [("fdf6e3", [253, 246, 227]), ("2e3440", [46, 52, 64])] {
            let pal = keyboard_palette(|k| {
                Some(
                    match k {
                        "HEX_BG" => ground,
                        "PANEL_BG" => "123456",
                        "PANEL_HI" => "dfdcce",
                        _ => return None,
                    }
                    .into(),
                )
            });
            for (w, h) in [(1280.0, 800.0), (800.0, 1280.0)] {
                let p = standard_panel(&standard::Keys::default(), w, h);
                let steps = standard_steps(&p, &pal, cell, cell);
                let Step::Fill {
                    x,
                    y,
                    w: width,
                    h: height,
                    color,
                } = steps[0]
                else {
                    panic!("missing keyboard ground")
                };
                assert_eq!(color, expected);
                assert_eq!(y + height, h);
                assert!(height <= h * 0.33 && x >= 0.0 && x + width <= w);
                assert!(p.caps.iter().all(|c| c.x >= x && c.x + c.w <= x + width && c.y >= 0.0 && c.y + c.h <= height));
                assert!(matches!(steps[1], Step::Fill { color: [223, 220, 206], h, .. } if h >= 44.0));
                assert!(steps
                    .iter()
                    .any(|s| matches!(s, Step::Text { y, bold:true,.. } if *y < p.top + standard::STRIP)));
            }
        }
    }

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
