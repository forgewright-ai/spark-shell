//! One contrast rule for every component (#a6-home-redesign): WCAG 2.1's ratio, and the colors a component derives
//! so a graphic or a control's edge stands at 3 to 1 on the grounds it sits on.
use crate::Rgb;

/// WCAG contrast of two colors, in hundredths (450 is 4.5 to 1), as spark-shell's hex_contrast gives it.
pub fn ratio(a: Rgb, b: Rgb) -> u32 {
    let lum = |c: Rgb| {
        let f = |v: u8| {
            let x = f64::from(v) / 255.0;
            if x <= 0.03928 {
                x / 12.92
            } else {
                ((x + 0.055) / 1.055).powf(2.4)
            }
        };
        0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])
    };
    let (x, y) = (lum(a), lum(b));
    let (hi, lo) = if x > y { (x, y) } else { (y, x) };
    ((hi + 0.05) / (lo + 0.05) * 100.0) as u32
}

/// `a` moved toward `b` by `share`, 0 to 1.
pub fn blend(a: Rgb, b: Rgb, share: f64) -> Rgb {
    std::array::from_fn(|i| (f64::from(a[i]) + (f64::from(b[i]) - f64::from(a[i])) * share).round() as u8)
}

/// A drawn icon's color on the lit row (sheet 2): the accent moved toward the text by twentieths until it stands at
/// 3 to 1 or more on the lit row's bar, as WCAG 2.1 asks of a graphic (Dawn's accent alone does not); else the text.
pub fn lit_accent(accent: Rgb, ink: Rgb, lit: Rgb) -> Rgb {
    (0..=20)
        .map(|p| blend(accent, ink, f64::from(p) / 20.0))
        .find(|c| ratio(*c, lit) >= 300)
        .unwrap_or(ink)
}

/// A key chip's edge (v0.182): the muted color moved toward the text by twentieths until it stands at 3 to 1 or more
/// against every ground a chip sits on, as WCAG 2.1 asks of a control's edge; else black or white, whichever stands
/// further from them.
pub fn keycap(muted: Rgb, ink: Rgb, grounds: &[Rgb]) -> Rgb {
    let least = |c: Rgb| grounds.iter().map(|g| ratio(c, *g)).min().unwrap_or(2100);
    (0..=20)
        .map(|p| blend(muted, ink, f64::from(p) / 20.0))
        .find(|c| least(*c) >= 300)
        .unwrap_or_else(|| if least([0; 3]) >= least([0xff; 3]) { [0; 3] } else { [0xff; 3] })
}

/// A control's unlit part (an amount's cells past its value): the muted color toward `ground` as far as it still
/// stands at 3 to 1 there and on `lit`, as WCAG 2.1 asks of a control's parts; the muted color where nothing dimmer
/// does.
pub fn unlit(muted: Rgb, ground: Rgb, lit: Rgb) -> Rgb {
    (0..=10)
        .rev()
        .map(|p| blend(muted, ground, f64::from(p) / 20.0))
        .find(|c| [ground, lit].iter().all(|g| ratio(*c, *g) >= 300))
        .unwrap_or(muted)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_ratio_runs_from_one_to_twenty_one() {
        assert_eq!(ratio([255, 255, 255], [0, 0, 0]), 2100);
        assert_eq!(ratio([0, 0, 0], [0, 0, 0]), 100);
    }

    #[test]
    fn a_derived_color_stands_at_three_to_one() {
        let (ground, lit, ink) = ([0x2e, 0x34, 0x40], [0x43, 0x4c, 0x5e], [0xd8, 0xde, 0xe9]);
        assert!(ratio(lit_accent([0x5e, 0x81, 0xac], ink, lit), lit) >= 300);
        assert!(ratio(keycap([0x4c, 0x56, 0x6a], ink, &[ground, lit]), ground) >= 300);
        let cell = unlit(ink, ground, lit);
        assert!(ratio(cell, ground) >= 300 && ratio(cell, lit) >= 300 && cell != ink, "{cell:?}");
        assert_eq!(
            unlit([0x4c, 0x56, 0x6a], ground, lit),
            [0x4c, 0x56, 0x6a],
            "nothing dimmer stands: the muted color"
        );
    }
}
