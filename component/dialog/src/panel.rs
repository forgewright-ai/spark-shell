//! The actions panel (#a6-home-redesign, lines 104 to 109): F9, a right click, a long press or a tap on "actions"
//! opens the lit row's actions on the right of the window, over the list's values. The page under it stays as it
//! was; the panel holds the keys until Esc, F9, an action, another key, or the light on another row.
use crate::app::{App, HintKey, Mode, View};
use crate::model::{Call, Row};

/// The panel over a page: the page, the row and whose it is, and the action lit.
pub struct Panel {
    pub view: View,
    pub prov: usize,
    pub row: Row,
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
}

impl App {
    /// The panel while it stands: on its page, its row still lit, nothing asked.
    pub fn panel(&self) -> Option<&Panel> {
        let p = self.panel.as_ref()?;
        let (_, lit) = self.lit_row().filter(|_| self.in_list)?;
        (self.mode == Mode::Normal && p.view == self.view && lit.id == p.row.id).then_some(p)
    }

    /// The lit row's actions in the panel; false where its one action is its own, which Enter does (line 109).
    pub(crate) fn open_panel(&mut self) -> bool {
        let Some((prov, row)) = self.lit_steps() else { return false };
        self.panel = Some(Panel {
            view: self.view.clone(),
            prov,
            row,
            lit: 0,
        });
        self.panel_shows = self.cfg.previews;
        true
    }

    /// Space in files' panel: what the file shows, on top of the panel, or hidden again (lines 110 and 112). False
    /// elsewhere: in the list Space selects.
    pub(crate) fn files_panel_key(&mut self, key: HintKey) -> bool {
        if !self.files_panel() || !matches!(key, HintKey::Char(' ') | HintKey::Select) {
            return false;
        }
        self.panel_shows = !self.panel_shows;
        true
    }

    /// The page the panel shows, while Space asked for it: the uri and whose it is.
    pub fn panel_page(&self) -> Option<(String, usize)> {
        if !self.panel_shows {
            return None;
        }
        if let Some(p) = self.panel() {
            return p.row.page.clone().map(|uri| (uri, p.prov));
        }
        match &self.files.page {
            crate::files::Page::Actions(a) if self.files_panel() => a.row.as_ref()?.page.clone().zip(self.files()),
            _ => None,
        }
    }

    /// A key while the panel stands -> whether the panel took it. Up and Down light an action, Enter does it, Esc and
    /// F9 close the panel; any other key closes it and does on the page what it does there.
    pub(crate) fn panel_key(&mut self, key: HintKey) -> bool {
        let Some(n) = self.panel().map(|p| p.actions().len()) else {
            self.panel = None;
            return false;
        };
        let lit = self.panel.as_ref().map_or(0, |p| p.lit);
        match key {
            HintKey::Up => self.panel_light(lit.saturating_sub(1)),
            HintKey::Down => self.panel_light((lit + 1).min(n - 1)),
            HintKey::Enter => {
                let step = self.panel().and_then(|p| p.actions().get(lit).map(|(k, _)| *k)).unwrap_or(lit);
                self.act_step(step)
            }
            HintKey::Escape | HintKey::Actions => self.panel = None,
            HintKey::Char(' ') | HintKey::Select => self.panel_shows = !self.panel_shows,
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
            p.actions().get(p.lit).map(|(_, c)| self.step_words(c))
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
