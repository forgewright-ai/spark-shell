//! A Wi-Fi network's signal, 0 to 100 as its provider gives it (the rows' "signal"): the bar's own icon for it in the
//! window, drawn from the bar's drawings (component/bar/icons.py writes them into crate::icons), and the four rising
//! bars in a terminal, which draws no icon.

/// The bar's drawing for a signal, as src/bar.sh's bar_wifi_sign picks it: three bands from 67, two from 34, the tip
/// alone below.
pub fn icon(signal: u8) -> &'static str {
    match signal {
        67.. => "wifi",
        34..=66 => "wifi-fair",
        _ => "wifi-weak",
    }
}

/// The four rising bars a terminal shows, the unlit ones a light shade: a step a quarter, rounded.
pub fn bars(signal: u8) -> String {
    let lit = ((u32::from(signal.min(100)) + 12) / 25) as usize;
    ["\u{2582}", "\u{2584}", "\u{2586}", "\u{2588}"]
        .iter()
        .enumerate()
        .map(|(i, b)| if i < lit { *b } else { "\u{2591}" })
        .collect()
}

/// A network's row words around its signal: the name, then the " \u{2713} saved" its provider ends a saved one's
/// words with, where the page wrote the signal as characters.
pub fn around(text: &str) -> (&str, &str) {
    text.rfind(" \u{2713}").map_or((text, ""), |at| text.split_at(at))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_signal_stands_between_a_name_and_its_saved() {
        assert_eq!(around("home \u{2713} saved"), ("home", " \u{2713} saved"));
        assert_eq!(around("cafe"), ("cafe", ""));
        assert_eq!(around("my \u{2713} net \u{2713} saved"), ("my \u{2713} net", " \u{2713} saved"));
    }

    #[test]
    fn each_signal_takes_the_bar_s_icon_for_it() {
        let shown: Vec<(u8, &str)> = [0, 1, 33, 34, 50, 66, 67, 90, 100].iter().map(|s| (*s, icon(*s))).collect();
        assert_eq!(
            shown,
            [
                (0, "wifi-weak"),
                (1, "wifi-weak"),
                (33, "wifi-weak"),
                (34, "wifi-fair"),
                (50, "wifi-fair"),
                (66, "wifi-fair"),
                (67, "wifi"),
                (90, "wifi"),
                (100, "wifi")
            ]
        );
        for s in 0..=100 {
            assert!(crate::icons::shapes(icon(s)).is_some(), "{s}: {} is drawn", icon(s));
        }
    }

    #[test]
    fn the_bar_picks_its_icon_at_the_same_numbers() {
        // one rule in two languages: the bar's shell picks the icon it draws, the dialog the one it draws
        let bar = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/../../src/bar.sh")).expect("src/bar.sh");
        let rule = bar.lines().find(|l| l.starts_with("bar_wifi_sign() {")).expect("bar_wifi_sign");
        assert!(
            rule.contains(r#"_wfi=wifi; [ "$1" -ge 67 ]"#) && rule.contains(r#"_wfi=wifi-fair; [ "$1" -ge 34 ]"#) && rule.contains("_wfi=wifi-weak"),
            "{rule}"
        );
    }

    #[test]
    fn a_terminal_shows_the_bars_the_page_showed() {
        assert_eq!(bars(0), "\u{2591}\u{2591}\u{2591}\u{2591}");
        assert_eq!(bars(40), "\u{2582}\u{2584}\u{2591}\u{2591}");
        assert_eq!(bars(100), "\u{2582}\u{2584}\u{2586}\u{2588}");
    }
}
