//! Settings in 16 pages (#a6-home-redesign, lines 136 to 145, the founder's merges of 2026-12-17): a merged page holds
//! the sections it took in, each under its own name as a heading. Nothing is removed: every section keeps its rows,
//! its tools and its gating; only the page it is shown on changes.
use crate::app::{App, View, SETTINGS};

/// The pages that hold more than one section: the page's label (its first section's, as app::SETTINGS names it),
/// then every section it shows, in order.
const HELD: [(&str, &[&str]); 5] = [
    ("output", &["output", "microphone", "media"]),
    ("wired", &["firewall", "wired", "vpn"]),
    ("keyboard", &["keyboard", "mouse", "touchpad"]),
    ("printers", &["printers", "scanners"]),
    ("accounts", &["accounts", "passwords"]),
];

/// A section's own name, the heading it stands under on the page that holds it; the page's name is app::SETTINGS'.
const HEADINGS: [(&str, &str); 13] = [
    ("output", "output"),
    ("microphone", "microphone"),
    ("media", "media"),
    ("wired", "wired"),
    ("vpn", "vpn"),
    ("firewall", "firewall"),
    ("keyboard", "keyboard"),
    ("mouse", "mouse"),
    ("touchpad", "touchpad"),
    ("printers", "printers"),
    ("scanners", "scanners"),
    ("passwords", "passwords"),
    ("accounts", "accounts"),
];

/// Rows a page shows that are another section's: home's model and talk rows stand on spark's page (line 142).
pub const MOVED: [(&str, &str); 2] = [("home:row:model", "connections"), ("home:row:talk", "connections")];

/// The sections a merged page holds as one row that opens their own page, so their rows are read only there. None
/// since the firewall's switch and defaults moved onto network (the owner, 2026-12-24). The firewall's read follows the
/// security ruling of 2026-12-25: its provider first asks polkit with pkcheck, which never prompts, and reads only on
/// its 0; else the row is one fact, its last known state and age or "not read", with no switch and no picks, and only
/// the person's Enter on it reads, which may ask for a password. A refused, cancelled or ended read stays so until the
/// next Enter: no timer, redraw, return of focus or search starts it again. Searching settings from home and the
/// settings list beside a page never read it; the observing helper lives while network is on screen and ends when
/// it is left.
const BELOW: [&str; 0] = [];

/// The section that leads its page under no heading: the firewall's switch is network's first row.
const BARE: [&str; 1] = ["firewall"];

/// Whether a section stands on its merged page under no heading.
pub fn bare(section: &str) -> bool {
    BARE.contains(&section)
}

/// Whether a section stands on its page as one row that opens it.
pub fn below(section: &str) -> bool {
    BELOW.contains(&section)
}

/// The pages under a settings page, not on the settings list: none since the firewall is on network (group three) and
/// the battery a group on power (group four).
pub const UNDER: [(&str, &str); 0] = [];

/// The sections a settings page shows, by its label: the page's own alone, but for a merged page.
pub fn held(label: &str) -> Option<&'static [&'static str]> {
    HELD.iter().find(|(l, _)| *l == label).map(|(_, s)| *s)
}

/// The settings page that shows a section: its label. A section of no merged page is its own page; the language is a
/// row of time & language, the clock's page.
pub fn page_of(section: &str) -> &str {
    if section == "language" {
        return "clock";
    }
    HELD.iter().find(|(_, s)| s.contains(&section)).map_or(section, |(l, _)| l)
}

/// The name of the settings page that shows a section: "input" for the mouse.
pub fn page_name(section: &str) -> &'static str {
    let page = page_of(section);
    SETTINGS.iter().find(|(l, ..)| *l == page).map_or("settings", |(_, n, _)| n)
}

/// A section's own name, as its heading says it on the page that holds it.
pub fn heading(section: &str) -> Option<&'static str> {
    HEADINGS.iter().find(|(l, _)| *l == section).map(|(_, n)| *n)
}

/// The page a row is shown on when it is not its section's own.
pub fn moved(id: &str) -> Option<&'static str> {
    MOVED.iter().find(|(i, _)| *i == id).map(|(_, p)| *p)
}

impl App {
    /// The running sections a settings page shows, by its label: none when none runs.
    pub fn page_sections(&self, label: &str) -> Vec<usize> {
        let own = [label];
        held(label)
            .unwrap_or(&own)
            .iter()
            .filter_map(|s| self.providers.iter().position(|p| p.label == *s && p.dead.is_none()))
            .collect()
    }

    /// The sections whose rows section `p`'s page shows: all of a merged page's but the ones a level below it, else `p`
    /// alone. A section below a page, opened, is a page of its own.
    pub fn with_page(&self, p: usize) -> Vec<usize> {
        let label = self.providers[p].label.as_str();
        if below(label) {
            return vec![p];
        }
        match held(page_of(label)) {
            Some(_) => self
                .page_sections(page_of(label))
                .into_iter()
                .filter(|q| !below(&self.providers[*q].label))
                .collect(),
            None => vec![p],
        }
    }

    /// The sections section `p`'s page holds as one row each, opened a level down: the firewall on network.
    pub fn below_page(&self, p: usize) -> Vec<usize> {
        let label = self.providers[p].label.as_str();
        if below(label) || held(page_of(label)).is_none() {
            return vec![];
        }
        self.page_sections(page_of(label))
            .into_iter()
            .filter(|q| below(&self.providers[*q].label))
            .collect()
    }

    /// Whether section `p` is shown on a page that holds others too, each under its heading.
    pub fn merged(&self, p: usize) -> bool {
        !below(&self.providers[p].label) && held(page_of(&self.providers[p].label)).is_some()
    }

    /// The view a settings page opens: spark's own page, else its first running section's, one whose rows it shows
    /// before one a level below.
    pub fn setting_view(&self, i: usize) -> Option<View> {
        let label = SETTINGS[i].0;
        if label == "connections" {
            return Some(View::Connections);
        }
        // time & language: the clock's settings and the language, the page the Calendar's time row opens (one page, two
        // doors)
        if label == "clock" {
            return self
                .page_sections(label)
                .first()
                .map(|p| View::Folder(*p, "spark-shell://clock/rows/settings".into()));
        }
        let all = self.page_sections(label);
        all.iter()
            .find(|p| !below(&self.providers[**p].label))
            .or(all.first())
            .map(|p| View::Section(*p))
    }

    /// The one row a setting's page would hold, where it holds that and nothing else and the row is a step or a fact:
    /// the settings list's own row carries it, and the page does not open (cyan's ruling for the first-hour steps,
    /// 2026-12-25: no page of one row). A page with a section a level below it, or a row of any other kind, opens.
    pub fn setting_alone(&self, i: usize) -> Option<(usize, usize)> {
        let label = SETTINGS.get(i)?.0;
        if label == "connections" || label == "clock" {
            return None;
        }
        let mut one = None;
        for p in self.page_sections(label) {
            let pr = &self.providers[p];
            if below(&pr.label) || !pr.ready {
                return None;
            }
            for r in 0..pr.rows.rows.len() {
                if one.replace((p, r)).is_some() {
                    return None;
                }
            }
        }
        let (p, r) = one?;
        let row = &self.providers[p].rows.rows[r];
        let lone = row.children.is_none() && row.step.is_none() && row.switch.is_none() && row.more.is_empty() && row.page.is_none();
        // the kind its provider says (row_kind), never one guessed: a page whose builders said nothing opens as before
        match row.kind {
            Some(crate::row_kind::RowKind::Does) if lone && row.tool.is_some() => Some((p, r)),
            Some(crate::row_kind::RowKind::Fact) if lone && row.tool.is_none() => Some((p, r)),
            _ => None,
        }
    }

    /// The setting whose page shows section `p`, where that page would hold one row alone (setting_alone).
    pub fn alone_setting_of(&self, p: usize) -> Option<usize> {
        let page = page_of(&self.providers.get(p)?.label);
        let i = SETTINGS.iter().position(|s| s.0 == page)?;
        self.setting_alone(i).map(|_| i)
    }

    /// Whether a settings page stands on the list: one of its sections runs here; spark always.
    pub fn setting_runs(&self, i: usize) -> bool {
        SETTINGS[i].0 == "connections" || !self.page_sections(SETTINGS[i].0).is_empty()
    }

    /// What a row a level below says beside its name: the firewall's last known state and its age, from spark-shell's
    /// own file, never its provider's state, which only a read of its page brings; nothing when none is kept.
    pub fn below_words(&self, p: usize) -> String {
        match self.providers[p].label.as_str() {
            "firewall" => crate::firewall_last::now().unwrap_or_default(),
            _ => self.providers[p].title.clone(),
        }
    }

    /// The page a section's own name opens: a page under another (battery, the firewall) is its own; a section a merged
    /// page took in opens that page.
    pub fn section_named(&self, word: &str) -> Option<View> {
        let label = HEADINGS.iter().find(|(_, n)| n.to_lowercase() == word)?.0;
        if UNDER.iter().any(|(l, _)| *l == label) {
            let p = self.providers.iter().position(|x| x.label == label && x.ready && x.dead.is_none())?;
            return Some(View::Section(p));
        }
        self.setting_view(App::setting_of(label)?)
    }

    /// The settings page a section is shown on, its place in SETTINGS.
    pub fn setting_of(label: &str) -> Option<usize> {
        let page = page_of(label);
        SETTINGS.iter().position(|(l, ..)| *l == page)
    }
}

/// The words a settings page is found by besides its name: its label and the names of the sections it took in.
pub fn also(i: usize) -> String {
    let label = SETTINGS[i].0;
    let mut words = vec![label.to_string()];
    words.extend(
        held(label)
            .unwrap_or(&[])
            .iter()
            .filter(|s| !below(s))
            .filter_map(|s| heading(s))
            .map(spark_theme::lang::tr),
    );
    words.join(" ")
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Line 136: 16 pages, time & language since 2026-12-24; every section of today's 24 pages on one of them or under one.
    #[test]
    fn settings_are_sixteen_pages_holding_every_section() {
        assert_eq!(SETTINGS.len(), 16);
        let before = [
            "theme",
            "display",
            "bar",
            "home",
            "output",
            "microphone",
            "media",
            "wifi",
            "bluetooth",
            "wired",
            "vpn",
            "firewall",
            "storage",
            "keyboard",
            "mouse",
            "touchpad",
            "printers",
            "scanners",
            "notifications",
            "power",
            "passwords",
            "accounts",
            "language",
            "connections",
        ];
        for s in before {
            let page = page_of(s);
            let on_list = SETTINGS.iter().any(|(l, ..)| *l == page);
            let under = UNDER.iter().any(|(l, p)| *l == s && SETTINGS.iter().any(|(x, ..)| x == p));
            assert!(on_list || under, "{s} is on no page");
        }
        for (page, sections) in HELD {
            assert!(SETTINGS.iter().any(|(l, ..)| *l == page), "{page}");
            assert!(sections.iter().all(|s| heading(s).is_some()), "{page}: a heading each");
        }
    }

    #[test]
    fn the_merges_are_the_founders() {
        assert_eq!(held("output"), Some(&["output", "microphone", "media"][..]));
        assert_eq!(held("wired"), Some(&["firewall", "wired", "vpn"][..]));
        assert!(bare("firewall") && !below("firewall"), "the firewall leads network, read while it is on screen");
        assert_eq!(held("keyboard"), Some(&["keyboard", "mouse", "touchpad"][..]));
        assert_eq!(held("printers"), Some(&["printers", "scanners"][..]));
        assert_eq!(held("accounts"), Some(&["accounts", "passwords"][..]));
        assert_eq!(page_of("microphone"), "output");
        assert_eq!(page_of("wifi"), "wifi");
        assert_eq!(page_of("language"), "clock", "a row of time & language");
        assert_eq!(moved("home:row:talk"), Some("connections"));
    }
}
