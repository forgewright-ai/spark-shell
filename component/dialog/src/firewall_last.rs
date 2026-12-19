//! The firewall's last known state, as network's firewall row says it (#a6-home-redesign, line 138; red's conditions of
//! 2026-12-18). It is read from the file spark-shell writes after each read of the firewall's own page, never from the
//! firewall, so opening network asks for no authorization. The file is the person's own and any of their programs may
//! write it: only a fixed word and a time are taken from it, anything else reads as no state, and the words drive
//! nothing but the row's summary.

/// The states the file may say, as the row says them.
const WORDS: [&str; 3] = ["on", "off", "interrupted"];

/// The file: spark-shell's state folder, beside the dialog's.
fn path() -> Option<std::path::PathBuf> {
    let base = std::env::var("XDG_STATE_HOME")
        .ok()
        .filter(|s| s.starts_with('/'))
        .or_else(|| crate::app::home().map(|h| h + "/.local/state"))?;
    Some(std::path::PathBuf::from(base).join("spark-shell").join("firewall.last"))
}

/// The state the file says and how long ago, `now` in seconds since the epoch: "on, 2 h ago". None for no file, a word
/// not of the set, a time that is no number or lies ahead.
pub fn said(text: &str, now: u64) -> Option<String> {
    let mut parts = text.trim_end_matches('\n').split(' ');
    let (word, at, rest) = (parts.next()?, parts.next()?, parts.next());
    if rest.is_some() || !WORDS.contains(&word) || at.is_empty() || !at.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let at: u64 = at.parse().ok()?;
    let ago = now.checked_sub(at)?;
    Some(
        spark_theme::lang::tr("%s, %s")
            .replacen("%s", &spark_theme::lang::tr(word), 1)
            .replacen("%s", &age(ago), 1),
    )
}

/// How long ago, in the words a person uses: "just now", "5 min ago", "2 h ago", "3 days ago".
fn age(secs: u64) -> String {
    match secs {
        0..60 => spark_theme::lang::tr("just now"),
        60..3600 => spark_theme::lang::trf("%s min ago", &(secs / 60).to_string()),
        3600..86400 => spark_theme::lang::trf("%s h ago", &(secs / 3600).to_string()),
        _ => spark_theme::lang::trn(secs / 86400, "%s day ago", "%s days ago"),
    }
}

/// The row's summary now: the file's state and its age, or none.
pub fn now() -> Option<String> {
    let text = std::fs::read_to_string(path()?).ok().filter(|t| t.len() <= 64)?;
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).ok()?.as_secs();
    said(&text, now)
}

#[cfg(test)]
mod tests {
    use super::said;

    #[test]
    fn only_a_fixed_word_and_its_age_are_said() {
        assert_eq!(said("on 1000\n", 1000 + 7200).as_deref(), Some("on, 2 h ago"));
        assert_eq!(said("off 1000", 1030).as_deref(), Some("off, just now"));
        assert_eq!(said("interrupted 0", 3 * 86400).as_deref(), Some("interrupted, 3 days ago"));
        for bad in ["", "on", "on 12 x", "maybe 1000", "on -5", "on 99999", "on 1e3", "<b>on</b> 1000", "on  1000"] {
            assert_eq!(said(bad, 2000), None, "{bad:?}");
        }
    }
}
