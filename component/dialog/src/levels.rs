//! The levels around the page shown, for full screen's columns (#a6-home-redesign, lines 126 and 127): the parent's
//! list with this page lit in it, and the next level of the row lit. Both are read from rows already in memory: a
//! level whose rows would need a read (a folder, the firewall) has none here, and its row's sentence stands instead.
use crate::app::{App, Item, View, DESTS, SETTINGS, SETTINGS_DEST};
use crate::pages::PageId;

/// A list of another level: its items, the one that stands for the page shown among its picks, and whether it is the
/// settings' list (drawn in its own shape).
pub struct Level {
    pub items: Vec<Item>,
    pub lit: Option<usize>,
    pub settings: bool,
}

impl App {
    /// The list one level up, this page lit in it: none at home, and for a page the tree does not place.
    pub fn parent_level(&self) -> Option<Level> {
        match &self.view {
            // a setting whose page is a folder (time & language): the settings' list, as a section's page has it
            View::Folder(..) if self.own_setting().is_some() => self.settings_level(self.own_setting()?),
            // a list of values opened from a folder's row (time & language's time zone): that folder, its row lit
            View::Folder(_, uri) if uri.starts_with(crate::app::VALUES) && self.values_from.is_some() => self.values_level(),
            // a page opened from a page of the same section (a theme's publish): that page, the row that opened it lit
            View::Folder(p, uri) if matches!(self.came_from.last(), Some(View::Folder(q, from)) if q == p && self.values_from.as_ref().is_some_and(|(u, _)| u == from)) => {
                self.folder_level(uri)
            }
            // a page a place's row opened (a window's, a layout's): that place's whole list, its row lit (group five)
            View::Folder(p, uri) if matches!(self.came_from.last(), Some(View::Dest(d)) if self.dest_sections(*d).contains(p)) => {
                let Some(View::Dest(d)) = self.came_from.last() else { return None };
                self.dest_rows_level(*d, uri)
            }
            View::Folder(p, uri) => self.rows_level(*p, Some(uri)),
            View::Steps(p) => self.rows_level(*p, None),
            View::Section(p) => match PageId::of_section(&self.providers[*p].label) {
                Some(PageId::Setting(i)) => self.settings_level(i),
                Some(PageId::Under(_)) => self.rows_level(self.page_parent(*p)?, Some(&format!("spark-shell://{}/rows", self.providers[*p].label))),
                _ => self.home_level(self.dest_of(*p)),
            },
            View::Connections => self.settings_level(SETTINGS.iter().position(|(l, ..)| *l == "connections")?),
            // the model pick's list: spark's page, its model lit
            View::Models => {
                let mut items = vec![];
                self.connections_items(&mut items);
                let at = items.iter().position(|it| matches!(it, Item::OpenModels));
                Some(self.level(items, at, false))
            }
            View::Dest(d) => self.home_level(Some(*d)),
            View::Help => self.home_level(Some(crate::app::HELP_DEST)),
            // the apps' list at full screen (group six): home's list, apps lit
            View::Apps if matches!(self.apps.page, crate::apps::Page::List | crate::apps::Page::Hidden) => self.home_level(Some(0)),
            View::HelpPart(k) => {
                let mut items = vec![];
                self.help_items_whole(&mut items);
                let at = items.iter().position(|it| matches!(it, Item::HelpPart(x) if x == k));
                Some(self.level(items, at, false))
            }
            _ => None,
        }
    }

    /// The level under an item, when its rows are in memory: a setting's page, a place's sections, a section's page.
    pub fn next_level(&self, it: &Item) -> Option<Vec<Item>> {
        let mut items = vec![];
        match it {
            Item::Setting(i) => match self.setting_view(*i)? {
                View::Section(p) => self.page_rows(p, &mut items),
                _ => return None,
            },
            Item::Dest(d) if *d == SETTINGS_DEST => self.settings_items(&mut items),
            // a part of help: its rows, under its name
            Item::HelpPart(k) => {
                items.push(Item::Heading(k.clone()));
                items.extend(self.help_part_rows(k, false));
            }
            // spark's model: its list, under the pick's name
            Item::OpenModels => {
                items.push(Item::Heading("model".into()));
                self.models_items(&mut items);
            }
            Item::Dest(d) => {
                for p in self.dest_sections(*d) {
                    self.page_rows(p, &mut items);
                }
            }
            Item::Row(_, _) => {
                let uri = self.row_ref(it)?.children.clone()?;
                let label = uri.strip_prefix("spark-shell://")?.strip_suffix("/rows")?;
                let p = self.providers.iter().position(|x| x.label == label && x.dead.is_none() && x.ready)?;
                if crate::settings_tree::below(label) {
                    return None; // its rows come only from a read of its own page
                }
                self.page_rows(p, &mut items);
            }
            _ => return None,
        }
        (!items.is_empty()).then_some(items)
    }

    /// A place's list as its page draws it, every section of it, the row that opens `uri` lit.
    fn dest_rows_level(&self, d: usize, uri: &str) -> Option<Level> {
        let mut items = vec![];
        if d == crate::app::WORKSPACE_DEST {
            self.workspace_rows(&mut items);
        } else {
            for p in self.dest_sections(d) {
                if !items.is_empty() {
                    items.push(Item::Blank);
                }
                self.page_rows(p, &mut items);
            }
        }
        let at = items.iter().position(|it| {
            self.row_ref(it)
                .is_some_and(|r| r.children.as_deref() == Some(uri) || r.more.iter().any(|m| m.children.as_deref() == Some(uri)))
        });
        Some(self.level(items, at, false))
    }

    /// Section `p`'s page, the row that opens `uri` lit: a row's children, or a section a level below the page.
    fn rows_level(&self, p: usize, uri: Option<&str>) -> Option<Level> {
        let mut items = vec![];
        self.page_rows(p, &mut items);
        let below = |it: &Item| matches!(it, Item::Below(q) if uri == Some(format!("spark-shell://{}/rows", self.providers[*q].label).as_str()));
        let at = uri.and_then(|u| {
            items
                .iter()
                // the row whose children it is, or whose step opens it (a window's view, group five)
                .position(|it| {
                    below(it)
                        || self
                            .row_ref(it)
                            .is_some_and(|r| r.children.as_deref() == Some(u) || r.more.iter().any(|m| m.children.as_deref() == Some(u)))
                })
        });
        Some(self.level(items, at, false))
    }

    /// The folder a list of values was opened from, its rows as that page lists them, the row of the values lit.
    fn values_level(&self) -> Option<Level> {
        let (_, rows) = self.values_from.as_ref()?;
        let id = self.values_row.as_ref().map(|(_, r)| r.id.as_str());
        let mut items = vec![];
        let mut at = None;
        for (i, r) in rows.rows.iter().enumerate() {
            if r.group.is_some() && i > 0 && rows.rows[i - 1].group != r.group {
                items.push(Item::Blank);
                if r.group.as_deref().is_some_and(|g| !g.is_empty()) {
                    items.push(Item::Heading(r.group.clone().unwrap_or_default()));
                }
            }
            if Some(r.id.as_str()) == id {
                at = Some(items.len());
            }
            items.push(Item::Parent(i));
        }
        Some(self.level(items, at, false))
    }

    /// The page this one was opened from, its rows as that page lists them, the row that opens `uri` lit.
    fn folder_level(&self, uri: &str) -> Option<Level> {
        let (_, rows) = self.values_from.as_ref()?;
        let mut items = vec![];
        let mut at = None;
        for (i, r) in rows.rows.iter().enumerate() {
            if r.group.is_some() && i > 0 && rows.rows[i - 1].group != r.group {
                items.push(Item::Blank);
                if r.group.as_deref().is_some_and(|g| !g.is_empty()) {
                    items.push(Item::Heading(r.group.clone().unwrap_or_default()));
                }
            }
            if at.is_none() && (r.children.as_deref() == Some(uri) || r.more.iter().any(|m| m.children.as_deref() == Some(uri))) {
                at = Some(items.len());
            }
            items.push(Item::Parent(i));
        }
        Some(self.level(items, at, false))
    }

    /// The setting whose own page is the folder shown, where one is.
    pub fn own_setting(&self) -> Option<usize> {
        matches!(self.view, View::Folder(..)).then_some(())?;
        (0..SETTINGS.len()).find(|i| self.setting_view(*i).as_ref() == Some(&self.view))
    }

    /// The settings' list, setting `i` lit.
    fn settings_level(&self, i: usize) -> Option<Level> {
        let mut items = vec![];
        self.settings_items(&mut items);
        let at = items.iter().position(|it| matches!(it, Item::Setting(k) if *k == i));
        Some(self.level(items, at, true))
    }

    /// Home's places, place `d` lit.
    fn home_level(&self, d: Option<usize>) -> Option<Level> {
        let items: Vec<Item> = (0..DESTS.len()).map(Item::Dest).collect();
        let at = d.and_then(|d| items.iter().position(|it| matches!(it, Item::Dest(x) if *x == d)));
        Some(self.level(items, at, false))
    }

    /// A list and the item that stands for the page shown, counted among its picks as the list counts its rows.
    fn level(&self, items: Vec<Item>, at: Option<usize>, settings: bool) -> Level {
        let lit = at.map(|at| items[..at].iter().filter(|it| self.pickable_item(it)).count());
        Level { items, lit, settings }
    }

    /// The running section whose page holds section `p` as a row a level below it: network's for the firewall.
    fn page_parent(&self, p: usize) -> Option<usize> {
        let (_, page) = crate::settings_tree::UNDER.iter().find(|(l, _)| *l == self.providers[p].label)?;
        self.page_sections(page)
            .into_iter()
            .find(|q| !crate::settings_tree::below(&self.providers[*q].label))
    }

    /// The place of home that holds section `p`.
    pub(crate) fn dest_of(&self, p: usize) -> Option<usize> {
        let label = self.providers[p].label.as_str();
        DESTS.iter().position(|d| d.sections.contains(&label))
    }
}
