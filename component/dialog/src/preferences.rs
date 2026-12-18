//! Literal presentation preferences shared with spark-shell's config.

/// The room around the apps where they wear their icons (#232): none, around the categories' headings, or
/// between the apps' rows too. DIALOG_SPACING in the config; groups when the line is absent.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Spacing {
    None,
    #[default]
    Groups,
    Rows,
}

#[derive(Clone, Default, PartialEq, Eq)]
pub struct Preferences {
    pub twelve: bool,
    pub monday: bool,
    /// HOME_SHOW=names: the apps listed by their names alone, no icons (#230, #a5-cascade). Icons when the line is
    /// absent. A config from before names it DIALOG_ICONS (off is names), read when HOME_SHOW is not there.
    pub names: bool,
    pub spacing: Spacing,
    /// Home's switches (v0.193): DIALOG_ATTACH=no, DIALOG_MODEL=no and DIALOG_SEMANTIC=no turn off the composer's
    /// plus, its model and the search by meaning while the dialog runs. On when the line is absent.
    pub attach_off: bool,
    pub model_off: bool,
    pub semantic_off: bool,
    /// DIALOG_ATTACH_TYPES: the file endings attach offers, as config_load holds them; None when absent or not that shape.
    pub attach_types: Option<Vec<String>>,
    /// DIALOG_PREVIEWS=yes: what a row shows, shown by itself (#a6-home-redesign, line 111). Off when absent.
    pub previews: bool,
}

/// File endings as spark-shell keeps them: words of 1 to 8 lower case letters and digits, a space between.
fn attach_types(v: &str) -> Option<Vec<String>> {
    let v = v.trim_matches('"');
    let w: Vec<String> = v.split(' ').map(String::from).collect();
    let ok = !v.is_empty()
        && w.iter()
            .all(|t| (1..=8).contains(&t.len()) && t.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit()));
    ok.then_some(w)
}

impl Preferences {
    pub fn parse(text: &str) -> Self {
        let mut p = Self::default();
        // the one choice by its new name, else its old one (spark-shell on writes the new one once): the new wins
        let (mut show, mut old): (Option<bool>, Option<bool>) = (None, None);
        for line in text.lines() {
            // a value as config_load reads it: quotes around it taken off, so DIALOG_ATTACH="no" is no as well
            let line = match line.trim().split_once('=') {
                Some((k, v)) => format!("{}={}", k.trim(), v.trim().trim_matches(|c| c == '"' || c == '\'')),
                None => line.trim().to_string(),
            };
            match line.as_str() {
                "CLOCK_FORMAT=12" => p.twelve = true,
                "CLOCK_FORMAT=24" => p.twelve = false,
                "WEEK_START=monday" => p.monday = true,
                "WEEK_START=sunday" => p.monday = false,
                "HOME_SHOW=names" => show = Some(true),
                "HOME_SHOW=icons" => show = Some(false),
                "DIALOG_ICONS=off" => old = Some(true),
                "DIALOG_ICONS=on" => old = Some(false),
                "DIALOG_SPACING=none" => p.spacing = Spacing::None,
                "DIALOG_SPACING=groups" => p.spacing = Spacing::Groups,
                "DIALOG_SPACING=rows" => p.spacing = Spacing::Rows,
                "DIALOG_ATTACH=no" => p.attach_off = true,
                "DIALOG_ATTACH=yes" => p.attach_off = false,
                "DIALOG_MODEL=no" => p.model_off = true,
                "DIALOG_MODEL=yes" => p.model_off = false,
                "DIALOG_SEMANTIC=no" => p.semantic_off = true,
                "DIALOG_SEMANTIC=yes" => p.semantic_off = false,
                "DIALOG_PREVIEWS=yes" => p.previews = true,
                "DIALOG_PREVIEWS=no" => p.previews = false,
                l => {
                    if let Some(v) = l.strip_prefix("DIALOG_ATTACH_TYPES=") {
                        p.attach_types = attach_types(v);
                    }
                }
            }
        }
        p.names = show.or(old).unwrap_or(false);
        p
    }
}

pub fn read() -> Preferences {
    let dir = std::env::var_os("XDG_CONFIG_HOME")
        .map(std::path::PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(|h| std::path::PathBuf::from(h).join(".config")));
    dir.and_then(|d| std::fs::read_to_string(d.join("spark-shell/config")).ok())
        .map(|s| Preferences::parse(&s))
        .unwrap_or_default()
}

/// localtime_r may cache the native zone until tzset is called.
pub fn refresh_zone() {
    unsafe extern "C" {
        fn tzset();
    }
    unsafe {
        tzset();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_literal_preferences_are_read_and_the_last_one_wins() {
        let p = Preferences::parse("CLOCK_FORMAT=12\nWEEK_START=monday\nCLOCK_FORMAT=24\nUNKNOWN=yes\n");
        assert!(!p.twelve);
        assert!(p.monday);
        assert!(!Preferences::parse("CLOCK_FORMAT=$(echo 12)\nWEEK_START=other").twelve);
        // icons unless the config says names (#230, #a5-cascade)
        assert!(!Preferences::parse("").names);
        assert!(Preferences::parse("HOME_SHOW=names\n").names);
        assert!(!Preferences::parse("HOME_SHOW=names\nHOME_SHOW=icons\n").names);
        assert!(!Preferences::parse("HOME_SHOW=no\n").names);
        // the room around the apps: groups unless the config says none or rows
        assert_eq!(Preferences::parse("").spacing, Spacing::Groups);
        assert_eq!(Preferences::parse("DIALOG_SPACING=rows\n").spacing, Spacing::Rows);
        assert_eq!(Preferences::parse("DIALOG_SPACING=none\n").spacing, Spacing::None);
        // home's switches (v0.193): on unless the config says no
        let p = Preferences::parse("");
        assert!(!p.attach_off && !p.model_off && !p.semantic_off && p.attach_types.is_none());
        let p = Preferences::parse("DIALOG_ATTACH=no\nDIALOG_MODEL=no\nDIALOG_SEMANTIC=no\nDIALOG_ATTACH_TYPES=\"txt md\"\n");
        assert!(p.attach_off && p.model_off && p.semantic_off);
        assert_eq!(p.attach_types, Some(vec!["txt".to_string(), "md".to_string()]));
        assert!(!Preferences::parse("DIALOG_ATTACH=off\n").attach_off);
        assert!(Preferences::parse("DIALOG_ATTACH_TYPES=$(x)\n").attach_types.is_none());
        assert!(Preferences::parse("DIALOG_ATTACH_TYPES=TXT\n").attach_types.is_none());
        assert_eq!(Preferences::parse("DIALOG_SPACING=lots\n").spacing, Spacing::Groups);
        // a value in quotes, as a hand may write it and config_load reads it (v0.193; v0.192 read it so)
        let p = Preferences::parse("DIALOG_ATTACH=\"no\"\nDIALOG_MODEL='no'\nDIALOG_SEMANTIC=\"no\"\nDIALOG_ICONS=\"off\"\n");
        assert!(p.attach_off && p.model_off && p.semantic_off && p.names);
        // show previews (#a6-home-redesign, line 111): off unless the config says yes
        assert!(!Preferences::parse("").previews);
        assert!(Preferences::parse("DIALOG_PREVIEWS=\"yes\"\n").previews);
        assert!(!Preferences::parse("DIALOG_PREVIEWS=yes\nDIALOG_PREVIEWS=no\n").previews);
        assert_eq!(Preferences::parse("DIALOG_SPACING=\"rows\"\n").spacing, Spacing::Rows);
    }

    /// #a5-cascade part b, red's ask: the new key alone, the old key alone (quoted too), and both with the new one
    /// winning wherever it stands, so a dialog started before spark-shell on wrote the new key draws what the person chose.
    #[test]
    fn home_show_reads_the_new_key_else_the_old_one() {
        assert!(Preferences::parse("HOME_SHOW=names\n").names, "the new key alone");
        assert!(Preferences::parse("DIALOG_ICONS=off\n").names, "the old key alone: off is names");
        assert!(Preferences::parse("DIALOG_ICONS=\"off\"\n").names, "the old key quoted");
        assert!(Preferences::parse("DIALOG_ICONS='off'\n").names, "the old key in single quotes");
        assert!(!Preferences::parse("DIALOG_ICONS=on\n").names);
        assert!(!Preferences::parse("HOME_SHOW=icons\nDIALOG_ICONS=off\n").names, "both: the new one wins");
        assert!(
            !Preferences::parse("DIALOG_ICONS=off\nHOME_SHOW=icons\n").names,
            "both, the old one first: the new one wins"
        );
        assert!(Preferences::parse("DIALOG_ICONS=on\nHOME_SHOW=\"names\"\n").names, "the new one quoted wins");
    }
}
