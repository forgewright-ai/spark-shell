//! The actions panel (#a6-home-redesign, lines 104 to 109): F9, a right click, a long press or a tap on "actions"
//! opens the lit row's actions on the right of the window, over the list's values. The page under it stays as it
//! was; the panel holds the keys until Esc, F9, an action, another key, or the light on another row.
use crate::app::{App, HintKey, Mode, View};
use crate::model::{Call, Row};

/// The panel over a page: the page, the row and whose it is, the page's other keys, and the action lit.
pub struct Panel {
    pub view: View,
    pub prov: usize,
    pub row: Row,
    /// The page's keys no place of the key row holds, each a chip beside its words after the row's actions (line
    /// 103): wallpaper, palette, new, move. A key one of the row's actions wears is left to that action.
    pub keys: Vec<crate::ui::KeyGroup>,
    pub lit: usize,
}

impl Panel {
    /// The row's actions, each with its place among its steps (its tool first, then its other steps), a step that is
    /// its tool again left out: a reminder lists "done" once (line 114).
    pub fn actions(&self) -> Vec<(usize, &Call)> {
        let tool = self.row.tool.as_ref();
        tool.into_iter()
            .chain(self.row.more.iter())
            .enumerate()
            .filter(|(k, c)| *k == 0 || Some(*c) != tool)
            .collect()
    }

    /// The actions the panel lists first: all but a removal, which stands last, apart (the UI/UX manager, 2026-12-25).
    pub fn first(&self) -> Vec<(usize, &Call)> {
        self.actions()
            .into_iter()
            .filter(|(_, c)| !crate::app::REMOVALS.contains(&c.name.as_str()))
            .collect()
    }

    /// The removals, after the page's keys and a gap: forget a network or a device.
    pub fn last(&self) -> Vec<(usize, &Call)> {
        self.actions()
            .into_iter()
            .filter(|(_, c)| crate::app::REMOVALS.contains(&c.name.as_str()))
            .collect()
    }

    /// The action at row `i` of the panel, in its order: the first actions, the page's keys, then the removals.
    pub fn act_at(&self, i: usize) -> Option<(usize, &Call)> {
        let (first, keys) = (self.first().len(), self.keys.len());
        if i < first {
            self.first().get(i).copied()
        } else {
            self.last().get(i.checked_sub(first + keys)?).copied()
        }
    }

    /// How many rows the panel lists: the row's actions, then the page's keys.
    pub fn len(&self) -> usize {
        self.actions().len() + self.keys.len()
    }

    /// Whether the panel lists no row at all.
    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }

    /// The page's key at row `i` of the panel: its words, its chip and its first action; none on one of the row's
    /// actions.
    pub fn key_at(&self, i: usize) -> Option<(String, String, HintKey)> {
        let group = self.keys.get(i.checked_sub(self.first().len())?)?;
        let said = |chip: bool| {
            let parts = group.iter().filter(|(_, c, _)| *c == chip).map(|(w, ..)| w.trim());
            parts.collect::<Vec<_>>().join(" ")
        };
        let key = group.iter().find_map(|(_, _, a)| a.first().copied())?;
        // its words in the language, as the key row says them: es and pt_BR "ver" (the UI/UX manager, 2026-12-25)
        Some((spark_theme::lang::trc("hint", &said(false).to_lowercase()), said(true), key))
    }
}

impl App {
    /// The panel while it stands: on its page, its row still lit, nothing asked.
    pub fn panel(&self) -> Option<&Panel> {
        let p = self.panel.as_ref()?;
        let (_, lit) = self.lit_row().filter(|_| self.in_list)?;
        (self.mode == Mode::Normal && p.view == self.view && lit.id == p.row.id).then_some(p)
    }

    /// Whether the keys no place of the key row holds are listed with F9's actions, so the key row has its four places
    /// alone (line 103): on a page of rows, of files, of apps or home's. A preview keeps its keys on a line of their own.
    pub(crate) fn keys_in_panel(&self) -> bool {
        let rows = matches!(
            self.view,
            View::Home | View::Apps | View::Section(_) | View::Folder(..) | View::Dest(_) | View::Found(..)
        );
        self.mode == Mode::Normal && rows && !self.preview_key()
    }

    /// The page's keys no place of the key row holds (line 103), undo aside: the receipt's line names it.
    pub(crate) fn page_keys(&self) -> Vec<crate::ui::KeyGroup> {
        let label = |k: HintKey| self.cfg.keys.label(k).to_string();
        let places = crate::key_row::Places::of(crate::ui::key_groups(self, 1), label, |_| true, None);
        // view is the lit row's page: no key of a row without one
        let lit = self.lit_row().map(|(_, r)| r);
        let pageless = lit.as_ref().is_some_and(|r| r.page.is_none());
        let views = |g: &crate::ui::KeyGroup| g.iter().any(|(_, _, a)| a.contains(&HintKey::View));
        // move only where it reorders something (cyan, v0.231: the bar's place offered it and moved nothing)
        let stays = lit.as_ref().is_some_and(|r| r.place.is_none() && r.map.is_none());
        let moves = |g: &crate::ui::KeyGroup| g.iter().any(|(_, _, a)| a.iter().any(|k| matches!(k, HintKey::Place(_))));
        places
            .more
            .into_iter()
            .filter(|g| !crate::ui::is_undo(g) && !(pageless && views(g)) && !(stays && moves(g)))
            .collect()
    }

    /// The lit row's actions in the panel, then the page's other keys; false where its one action is its own, which
    /// Enter does, and the page has no other key (line 109).
    pub(crate) fn open_panel(&mut self) -> bool {
        let keys = self.page_keys();
        let Some((prov, row)) = self.lit_steps().or_else(|| self.lit_row().filter(|_| self.in_list && !keys.is_empty())) else {
            return false;
        };
        let worn: Vec<String> = row.tool.iter().chain(row.more.iter()).filter_map(|c| c.key.clone()).collect();
        let keys = keys.into_iter().filter(|g| !g.iter().any(|(t, chip, _)| *chip && worn.contains(t))).collect();
        self.panel = Some(Panel {
            view: self.view.clone(),
            prov,
            row,
            keys,
            lit: 0,
        });
        self.panel_shows = self.cfg.previews;
        true
    }

    /// View in files' panel: what the file shows, on top of the panel, or hidden again (lines 110 and 112). False
    /// elsewhere: in the list Space selects.
    pub(crate) fn files_panel_key(&mut self, key: HintKey) -> bool {
        if !self.files_panel() || key != HintKey::View {
            return false;
        }
        self.panel_shows = !self.panel_shows;
        true
    }

    /// Whether a row's page has something to show on top of the panel (line 110): a preview's (a file's, a theme's),
    /// or one read that came with a picture, a sound or lines. A page of facts (a printer's) has none: the panel says
    /// them already, and Space showed an empty box (cyan, v0.231).
    pub(crate) fn page_shows(&self, r: &crate::model::Row) -> bool {
        let Some(uri) = r.page.as_deref() else { return false };
        let read = self.files.peek.as_ref().filter(|pk| pk.uri == uri).and_then(|pk| pk.page.as_ref());
        uri.contains("/preview/") || read.is_some_and(|pg| pg.picture.is_some() || pg.sound.is_some() || !pg.lines.is_empty())
    }

    /// The page the panel shows, while View asked for it: the uri and whose it is.
    pub fn panel_page(&self) -> Option<(String, usize)> {
        if !self.panel_shows {
            return None;
        }
        if let Some(p) = self.panel() {
            return p.row.page.clone().filter(|_| self.page_shows(&p.row)).map(|uri| (uri, p.prov));
        }
        match &self.files.page {
            crate::files::Page::Actions(a) if self.files_panel() => a.row.as_ref()?.page.clone().zip(self.files()),
            _ => None,
        }
    }

    /// A key while the panel stands -> whether the panel took it. Up and Down light an action, Enter does it, Esc and
    /// F9 close the panel; any other key closes it and does on the page what it does there.
    pub(crate) fn panel_key(&mut self, key: HintKey) -> bool {
        let Some(n) = self.panel().map(Panel::len) else {
            self.panel = None;
            return false;
        };
        let lit = self.panel.as_ref().map_or(0, |p| p.lit);
        match key {
            HintKey::Up => self.panel_light(lit.saturating_sub(1)),
            HintKey::Down => self.panel_light((lit + 1).min(n - 1)),
            HintKey::Enter => {
                // a key of the page's: the panel goes and the key does what it does there
                if let Some((_, _, key)) = self.panel().and_then(|p| p.key_at(lit)) {
                    self.panel = None;
                    self.hint_key(key);
                    return true;
                }
                let step = self.panel().and_then(|p| p.act_at(lit).map(|(k, _)| k)).unwrap_or(lit);
                self.act_step(step)
            }
            HintKey::Escape | HintKey::Actions => self.panel = None,
            HintKey::View => self.panel_shows = !self.panel_shows,
            _ => {
                self.panel = None;
                return false;
            }
        }
        true
    }

    /// The key row while a panel stands: Esc closes it, Enter does the lit action by its first word, F9 closes it
    /// again (lines 105 and 106). None without a panel.
    pub(crate) fn panel_hint(&self) -> Option<Vec<crate::key_row::Part>> {
        if self.mode != Mode::Normal {
            return None;
        }
        let lit = if let Some(p) = self.panel() {
            p.key_at(p.lit).map(|(w, ..)| w).or_else(|| p.act_at(p.lit).map(|(_, c)| self.step_words(c)))
        } else if self.files_panel() || self.apps_panel() {
            match self.picks().get(self.sel).filter(|_| self.in_list) {
                Some(crate::app::Item::Files(l)) => Some(l.label.clone()),
                Some(crate::app::Item::Apps(l)) => Some(l.label.clone()),
                _ => None,
            }
        } else {
            return None;
        };
        let verb = lit.as_deref().and_then(|w| w.split_whitespace().next()).unwrap_or("").to_string();
        let mut v = crate::key_row::pair("close", &[HintKey::Escape]);
        if !verb.is_empty() {
            v.push(crate::key_row::Part::Gap);
            v.extend(crate::key_row::pair(&verb, &[HintKey::Enter]));
        }
        v.push(crate::key_row::Part::Gap);
        v.extend(crate::key_row::pair("actions", &[HintKey::Actions]));
        Some(v)
    }

    /// Whether an app's details are drawn as the panel over the list of apps: a window, opened by F9 (line 113).
    pub fn apps_panel(&self) -> bool {
        self.pixels && !self.wide && self.view == View::Apps && self.apps.panel && matches!(self.apps.page, crate::apps::Page::Details(_))
    }

    /// Whether files' page of actions is drawn as the panel over its list: in a window, not full screen.
    pub fn files_panel(&self) -> bool {
        self.pixels && !self.wide && self.files_page_open() && matches!(self.files.page, crate::files::Page::Actions(_))
    }

    /// A right click on row `n`: the row lit and its actions open, as F9 and a long press (line 107).
    pub fn right_clicked(&mut self, n: usize) {
        self.panel = None;
        self.light(n);
        self.hint_key(HintKey::Actions);
    }

    fn panel_light(&mut self, k: usize) {
        if let Some(p) = self.panel.as_mut() {
            p.lit = k;
        }
    }
}
