//! The tree of home's pages (#a6-home-redesign, line 018): each page, its parent and its name. The places of home
//! (app::DESTS) stand under home, and every settings page (app::SETTINGS) under settings, in its group.
use crate::app::{setting_group, DESTS, SETTINGS, SETTINGS_DEST};
use crate::settings_tree::{page_of, UNDER};

/// A page of home's tree.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PageId {
    Home,
    /// A place of home, by its place in DESTS.
    Place(usize),
    /// A settings page, by its place in SETTINGS.
    Setting(usize),
    /// A page under a settings page, by its place in settings_tree::UNDER: battery under power.
    Under(usize),
}

impl PageId {
    /// The page one level up; none for home.
    pub fn parent(self) -> Option<PageId> {
        match self {
            PageId::Home => None,
            PageId::Place(_) => Some(PageId::Home),
            PageId::Setting(_) => Some(PageId::Place(SETTINGS_DEST)),
            PageId::Under(u) => PageId::of_section(UNDER[u].1),
        }
    }

    /// Its name, as its row and the path line say it, in the person's language.
    pub fn name(self) -> String {
        match self {
            PageId::Home => spark_theme::lang::tr("home"),
            PageId::Place(d) => spark_theme::lang::tr(DESTS[d].name),
            PageId::Setting(i) => spark_theme::lang::trc("setting", SETTINGS[i].1),
            PageId::Under(u) => spark_theme::lang::trc("setting", &crate::app::section_name(UNDER[u].0)),
        }
    }

    /// The section whose rows the page shows; none for a page of the dialog's own.
    pub fn section(self) -> Option<&'static str> {
        match self {
            PageId::Setting(i) => Some(SETTINGS[i].0),
            PageId::Under(u) => Some(UNDER[u].0),
            PageId::Place(d) => DESTS[d].sections.first().copied(),
            PageId::Home => None,
        }
    }

    /// The heading a settings page stands under on the settings list.
    pub fn group(self) -> Option<&'static str> {
        match self {
            PageId::Setting(i) => Some(setting_group(SETTINGS[i].0)),
            _ => None,
        }
    }

    /// The page that shows a section's rows: the settings page that took it in, or the page under one it is.
    pub fn of_section(label: &str) -> Option<PageId> {
        if let Some(u) = UNDER.iter().position(|(l, _)| *l == label) {
            return Some(PageId::Under(u));
        }
        let page = page_of(label);
        SETTINGS.iter().position(|(l, ..)| *l == page).map(PageId::Setting)
    }

    /// Every page, home first, then each place and the settings pages.
    pub fn all() -> impl Iterator<Item = PageId> {
        std::iter::once(PageId::Home)
            .chain((0..DESTS.len()).map(PageId::Place))
            .chain((0..SETTINGS.len()).map(PageId::Setting))
            .chain((0..UNDER.len()).map(PageId::Under))
    }

    /// The page and the pages above it, from home down.
    pub fn trail(self) -> Vec<PageId> {
        let mut up = vec![self];
        while let Some(p) = up.last().and_then(|p| p.parent()) {
            up.push(p);
        }
        up.reverse();
        up
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_page_hangs_from_home() {
        for page in PageId::all() {
            assert_eq!(page.trail().first(), Some(&PageId::Home), "{page:?}");
        }
        let bar = PageId::of_section("bar").unwrap();
        assert_eq!(bar.trail(), vec![PageId::Home, PageId::Place(SETTINGS_DEST), bar]);
        assert_eq!(bar.group(), Some("look"));
        // the merges (lines 137-143): a section taken in is on its page; battery and the firewall a level under one
        let mic = PageId::of_section("mic").unwrap();
        assert_eq!(mic.name(), "sound");
        let bat = PageId::of_section("bat").unwrap();
        assert_eq!(bat.parent(), PageId::of_section("power"));
        assert_eq!(bat.trail().len(), 4);
        assert_eq!(PageId::of_section("firewall").unwrap().parent(), PageId::of_section("vpn"));
    }
}
