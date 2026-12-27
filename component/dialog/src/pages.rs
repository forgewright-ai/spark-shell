//! The tree of home's pages (#a6-home-redesign, line 018): each page, its parent and its name. The places of home
//! (app::DESTS) stand under home, and every settings page (app::SETTINGS) under settings, in its group.
use crate::app::{setting_group, App, Mode, View, DESTS, SETTINGS, SETTINGS_DEST, SYSTEM_DEST};
use crate::settings_tree::{page_of, UNDER};
use spark_theme::lang::tr;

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

/// The path line's two names (lines 032, 037-039): the page above this one, then this one. The tree, never the way
/// you came.
pub struct Path {
    pub parent: String,
    pub here: String,
}

impl App {
    /// Where this page stands in the tree: its parent's name and its own. None at home, which has no line, and on a
    /// page of files, whose line is its folder's path (line 041).
    pub fn path(&self) -> Option<Path> {
        let path = |parent: String, here: String| Some(Path { parent, here });
        if self.view == View::Home || self.files_pane_view().is_some() {
            return None;
        }
        let title = self.title();
        let sub = self.subtitle();
        // a question asked on a page of one thing says that page, then the action: grace / remove (the coordinator,
        // 2026-12-25), never the place and the answer's words
        if let Mode::Confirm(_) = self.mode {
            let page = match &self.view {
                View::Folder(..) => self.folder.as_ref().map(|(_, _, r)| r.title.trim().to_string()).filter(|t| !t.is_empty()),
                _ => None,
            };
            return path(page.unwrap_or(title), sub);
        }
        if let Some(screen) = crate::appearance::modes_of(self) {
            return path(screen, sub);
        }
        match &self.view {
            View::Apps => self.apps_path(),
            // a list opened on a page under a page: under that page, where back goes (ip address / method)
            View::Folder(p, uri) if uri.starts_with(crate::app::VALUES) && self.values_from.as_ref().is_some_and(|(_, r)| !r.title.trim().is_empty()) => {
                path(self.values_from.as_ref().map(|(_, r)| r.title.clone()).unwrap_or_default(), self.list_name(*p))
            }
            // a merged page's list: under the page, the sound page's device (sound / output . device)
            View::Folder(p, uri) if uri.starts_with(crate::app::VALUES) && self.merged(*p) => path(
                spark_theme::lang::trc("setting", crate::settings_tree::page_name(&self.providers[*p].label)),
                self.list_name(*p),
            ),
            View::Folder(p, uri) if uri.starts_with(crate::app::VALUES) => path(title, self.list_name(*p)),
            // a page under a page of the same section: under that page, where back goes (the gallery / Rose Pine, main)
            View::Folder(p, _) if !sub.trim().is_empty() && self.parent_folder(*p).is_some() => path(self.parent_folder(*p).unwrap_or_default(), sub),
            View::Folder(..) | View::Steps(_) if !sub.trim().is_empty() => path(title, sub),
            // a workspace shown alone is a level under the place
            View::Dest(_) if self.ws_filter.is_some() => path(title, sub),
            View::Preview => self.preview.as_ref().map(|pv| Path {
                parent: if sub.trim().is_empty() { title.clone() } else { sub.clone() },
                here: pv.row().text.clone(),
            }),
            View::Found(_, _) => path(tr("home"), title),
            // a part of help is a level under help: "help / keys" (group six)
            View::HelpPart(_) => path(tr("help"), title),
            _ => path(self.parent_page().map_or_else(|| tr("home"), PageId::name), title),
        }
    }

    /// The title of the page this one was opened from, where that was a page of the same section.
    fn parent_folder(&self, p: usize) -> Option<String> {
        match self.came_from.last() {
            Some(View::Folder(q, uri)) if *q == p => self.folder_titles.get(uri).cloned(),
            _ => None,
        }
    }

    /// The page above this one in the tree, where it is one of its pages.
    fn parent_page(&self) -> Option<PageId> {
        match &self.view {
            View::Section(p) | View::Folder(p, _) | View::Steps(p) => PageId::of_section(&self.providers[*p].label).and_then(PageId::parent),
            View::About => Some(PageId::Place(SYSTEM_DEST)),
            View::Connections => Some(PageId::Place(SETTINGS_DEST)),
            // home's model and talk rows stand on spark's page (line 142)
            View::Models | View::Talk => PageId::of_section("connections"),
            _ => Some(PageId::Home),
        }
    }

    /// A list behind a value is named by its row; where the page has two rows of that name, its heading joins it: "pad
    /// place" (line 037). A row named by its own group stands alone: the bar's "place" (bar-opened-en.png).
    fn list_name(&self, p: usize) -> String {
        let Some((_, row)) = &self.values_row else { return self.subtitle() };
        if let Some(name) = self.merged_pick_name(p, row) {
            return name;
        }
        let twice = self.providers[p].rows.rows.iter().filter(|r| r.text == row.text).count() > 1;
        match row.group.as_deref().filter(|g| twice && *g != row.text) {
            Some(group) => format!("{group} {}", row.text),
            None => row.text.clone(),
        }
    }

    /// A pick on a merged page whose name another of its sections' rows has too, named with its group: the sound
    /// page's two devices, output . device and microphone . device. None anywhere else.
    pub(crate) fn merged_pick_name(&self, p: usize, row: &crate::model::Row) -> Option<String> {
        if !self.merged(p) {
            return None;
        }
        let page = crate::settings_tree::page_of(&self.providers[p].label);
        let rows = self.providers.iter().filter(|q| crate::settings_tree::page_of(&q.label) == page);
        let twice = rows.flat_map(|q| q.rows.rows.iter()).filter(|r| r.text == row.text).count() > 1;
        let group = row.group.as_deref().filter(|g| twice && !g.is_empty() && *g != row.text)?;
        Some(format!("{group}{}{}", crate::ui::SEP, row.text))
    }

    /// The pages of apps: each under the one a person came down through (lines 037-039).
    fn apps_path(&self) -> Option<Path> {
        use crate::apps::{Form, Page};
        let name = |id: &str| self.apps.entry(id).map(|a| a.name.to_lowercase()).unwrap_or_default();
        let (parent, here) = match &self.apps.page {
            Page::List => match &self.apps.filter {
                Some(c) => (tr("apps"), crate::apps::category_name(c)),
                None => (tr("home"), tr("apps")),
            },
            Page::Hidden => (tr("apps"), tr("hidden")),
            Page::Details(id) => (tr("apps"), name(id)),
            Page::Technical(id) => (name(id), tr("details")),
            Page::CategoryPicker(id) => (name(id), tr("category")),
            Page::LaunchPicker(id) => (name(id), tr("launch")),
            Page::Categories => (tr("apps"), tr("categories")),
            Page::Category(c) => (tr("categories"), crate::apps::category_name(c)),
            Page::Mappings => (tr("categories"), tr("mappings")),
            Page::Mapping(s) => (tr("mappings"), s.clone()),
            Page::Form(Form::AddCategory) => (tr("categories"), tr("new category")),
            Page::Form(Form::RenameApp(_)) => (tr("apps"), tr("rename app")),
            Page::Form(Form::RenameCategory(_)) => (tr("categories"), tr("rename category")),
            Page::Form(Form::AddMapping) => (tr("mappings"), tr("add mapping")),
        };
        Some(Path { parent, here })
    }

    /// The page a person jumped from, by its name, where it is not this page's parent in the tree: a help row that
    /// opened a settings page, system's trash (line 036).
    pub(crate) fn jumped_from(&self) -> Option<String> {
        let from = self.came_from.last()?;
        let name = match from {
            View::Help | View::HelpPart(_) => tr("help"),
            View::About => tr("about"),
            View::Dest(d) => tr(DESTS[*d].name),
            // a merged page by its own name (network, never its first section's, firewall)
            View::Section(p) if self.merged(*p) => tr(crate::settings_tree::page_name(&self.providers.get(*p)?.label)),
            View::Section(p) => crate::app::section_name(&self.providers.get(*p)?.label).to_lowercase(),
            _ => return None,
        };
        let parent = self.path().map(|p| p.parent);
        // a page opened from the page that holds it is its own: ip address from network, wherever its row's section
        // stands there (the UI/UX manager, 2026-12-25: es Esc said "de vuelta a firewall")
        let page_of = |q: usize| self.providers.get(q).map(|x| crate::settings_tree::page_of(&x.label));
        let own =
            matches!((from, &self.view), (View::Section(a), View::Folder(b, _) | View::Steps(b)) if a == b || (self.merged(*a) && page_of(*a) == page_of(*b)));
        let page = matches!(self.view, View::Section(_) | View::Folder(..) | View::Dest(_));
        (page && !own && parent.as_deref() != Some(name.as_str())).then_some(name)
    }

    /// Up one level (line 034): back the way you came where that is the parent; else to the parent itself, so a page
    /// opened from the bar or by name goes to its place in the tree (line 035).
    pub fn go_up(&mut self) {
        let parent = match self.parent_page() {
            Some(PageId::Place(d)) if matches!(self.view, View::Section(_) | View::About | View::Connections) => Some(View::Dest(d)),
            Some(PageId::Home) if matches!(self.view, View::Dest(_)) => Some(View::Home),
            _ => None,
        };
        match parent {
            Some(v) if self.came_from.last() != Some(&v) && self.input.is_empty() && self.mode == Mode::Normal => self.go(v),
            _ if self.can_go_back() => self.back_key(),
            _ => {}
        }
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
        assert_eq!(bar.group(), Some("appearance"));
        // the merges (lines 137-143): a section taken in is on its page; the battery is a group on power
        let mic = PageId::of_section("microphone").unwrap();
        assert_eq!(mic.name(), "sound");
        assert!(PageId::of_section("bat").is_none(), "the battery is a group on power, no page");
        assert_eq!(PageId::of_section("firewall"), PageId::of_section("vpn"), "the firewall is on network");
    }
}
