//! Connect files' pages, checks, panes and batches to home's prompt, selection, status row and job
//! queue. The folder list stays View::Folder with all its machinery; this is what the files section adds.
use super::*;
use crate::app::{App, FolderShape, HintKey, Item, Mode, Who, WIDTH};
use crate::mcp::{self, Kind};
use crate::reply::Mark;
use serde_json::{json, Value};

/// What F5, F6, F8 and F9 say while the folder they would act on is loading.
const NOT_COME: &str = "the rows have not come yet: a moment";

impl App {
    /// The files provider and its folder on screen: the active pane, when the view is one.
    /// The folder shown sorted by an order (v0.169): the provider keeps it, and its list comes back in it.
    pub fn files_sort(&mut self, by: crate::files::SortBy) {
        if self.key_held() {
            return;
        }
        let here = self.folder.as_ref().and_then(|(_, _, rows)| rows.here.clone());
        let (Some((p, _)), Some(path)) = (self.files_pane_view(), here) else {
            return self.refuse(&spark_theme::lang::tr("nothing to sort here"));
        };
        let mut arguments = serde_json::Map::new();
        arguments.insert("path".into(), Value::String(path));
        arguments.insert("by".into(), Value::String(by.word().into()));
        let call = Call {
            name: "files_sort".into(),
            arguments,
            ask: vec![],
            said: None,
            pick: None,
            value: None,
            children: None,
            key: None,
        };
        let line = format!("sort by {}", by.word());
        self.run(Step {
            contract: None,
            prov: p,
            call,
            who: Who::Person,
            line,
            typed: false,
        });
    }

    /// A click on the folder's order on the location line: the next order.
    pub fn files_sort_next(&mut self) {
        let state = self.folder.as_ref().and_then(|(_, _, rows)| rows.state.clone()).unwrap_or_default();
        self.files_sort(crate::files::SortBy::after(&state));
    }

    // Coalesce external directory changes on the existing UI tick. No redraw or
    // provider call while metadata is unchanged, at most one read per pane.
    pub(crate) fn files_changed(&mut self, now: std::time::Instant) {
        let Some((p, uri)) = self.files_pane_view() else {
            self.files.directories.clear();
            self.files.probes.retain(|_, task| !task.is_finished());
            return;
        };
        if self
            .files
            .checked_at
            .is_some_and(|at| now.saturating_duration_since(at) < std::time::Duration::from_secs(1))
            || self.files_page_open()
            || self.picking.is_some()
            || self.attaching.is_some()
            || self.mode != Mode::Normal
            || !self.files.folder_reads.is_empty()
        {
            return;
        }
        self.files.checked_at = Some(now);
        let active = self.folder.as_ref().filter(|(_, u, _)| u == &uri).and_then(|(_, _, r)| r.here.clone());
        let other = self.files.other.as_ref().and_then(Pane::here);
        // A network mount can block stat indefinitely. Count even obsolete
        // probes against the two-pane limit until they finish. Never wait for
        // a running probe, and only refresh paths that are still visible.
        let visible = |path: &String| active.as_ref() == Some(path) || other.as_ref() == Some(path);
        self.files.directories.retain(|path, _| visible(path));
        self.files.probes.retain(|path, task| visible(path) || !task.is_finished());
        for path in [active.as_ref(), other.as_ref()].into_iter().flatten() {
            if !self.files.directory_changed(path) {
                continue;
            }
            if active.as_ref() == Some(path) {
                self.refresh_folder(p, &uri);
            }
            if other.as_ref() == Some(path) {
                self.files_refresh_other(p);
            }
        }
    }

    pub fn files_pane_view(&self) -> Option<(usize, String)> {
        match &self.view {
            View::Folder(p, uri) if self.providers.get(*p).is_some_and(|x| x.label == "files") => Some((*p, uri.clone())),
            _ => None,
        }
    }

    /// A page of files stands over the list: the actions, a conflict, a form.
    pub fn files_page_open(&self) -> bool {
        self.files_pane_view().is_some() && self.files.page != Page::List
    }

    /// Two panes stand and are the list's shape now: the view is a files folder and no pick or attach is on. A page
    /// of files draws inside the active pane, and a form keeps both. Below a column of 60 cells ui.rs draws the active
    /// pane alone, and nothing is said.
    pub fn two_panes(&self) -> bool {
        self.files_pane_view().is_some() && self.files.other.is_some() && self.picking.is_none() && self.attaching.is_none()
    }

    /// The width a page of files is drawn at: the active pane's while two stand, else the frame's.
    pub(crate) fn files_page_width(&self) -> u16 {
        let w = self.col_w();
        if !self.panes_drawn() {
            return w;
        }
        let (left, right) = crate::ui::pane_widths(w);
        if self.files.other_side == Side::Right {
            left
        } else {
            right
        }
    }

    /// The two panes are what the list draws: two stand, and the column has the 60 cells for them.
    pub fn panes_drawn(&self) -> bool {
        self.two_panes() && self.col_w() >= WIDTH
    }

    /// Where the list stands behind a form of files: the form keeps it on screen, lit as it was.
    pub fn files_form_nav(&self) -> Option<&Navigation> {
        self.files_pane_view()?;
        self.files.form_nav()
    }

    /// The checks of the folder on screen; none of another's.
    pub fn files_checks_shown(&self) -> &[String] {
        if self.files_checks_any() {
            &self.files.checks
        } else {
            &[]
        }
    }

    /// The active pane's checks stand on rows of the folder on screen.
    pub fn files_checks_any(&self) -> bool {
        self.files_pane_view().is_some_and(|(_, uri)| uri == self.files.checks_uri) && !self.files.checks.is_empty()
    }

    fn files_navigation(&self) -> Navigation {
        Navigation {
            query: self.input.clone(),
            selected: self.sel,
            in_list: self.in_list,
            scroll: self.scroll,
        }
    }

    fn files_restore(&mut self, nav: Navigation) {
        self.set_input(nav.query);
        self.sel = nav.selected;
        self.in_list = nav.in_list;
        self.scroll = nav.scroll;
        self.chip_focus = None;
        self.keep_lit = None;
        self.last_click = None;
    }

    /// A page opened: the list's place kept, the page's first row lit.
    fn files_open(&mut self, page: Page) {
        let nav = self.files_navigation();
        self.files.navigate(page, nav);
        self.files_restore(Navigation {
            in_list: true,
            ..Default::default()
        });
        self.reply = None;
        self.want_cancel();
        self.target = None;
    }

    /// Back from a page: the list with the row lit again.
    pub(crate) fn files_back(&mut self) {
        if let Some(nav) = self.files.back() {
            self.files_restore(nav);
        }
        self.reply = None;
    }

    fn files_to_list(&mut self) {
        if let Some(nav) = self.files.back_to_list() {
            self.files_restore(nav);
        }
    }

    /// F9 on a row of the active pane, Enter on the summary row: the actions page, of the selected set while a
    /// selection stands, else of the row (the folder's alone on `..`, the summary row, and with nothing lit). False
    /// outside a files folder; a page with nothing to offer says so.
    pub(crate) fn files_actions(&mut self, row: Option<Row>) -> bool {
        if self.files_pane_view().is_none() || self.mode != Mode::Normal || self.picking.is_some() || self.attaching.is_some() || self.files.page != Page::List
        {
            return false;
        }
        let Some(actions) = self.files_actions_of(row) else {
            self.refuse(NOT_COME);
            return true;
        };
        if !self.files.offers(&actions, &self.cfg.keys) {
            self.refuse(&spark_theme::lang::tr("no actions here"));
            return true;
        }
        // full screen shows them beside the list, with what the file shows; a window has the panel over the list
        if self.pixels && self.wide && !self.two_panes() {
            self.files.pane = true;
        }
        self.files_open(Page::Actions(Box::new(actions)));
        self.panel_shows = self.cfg.previews;
        true
    }

    /// What an actions page of this row would be of: the selected set while a selection stands, else the row, the
    /// folder alone on `..`, the summary row and no row. None while the folder's rows have not come.
    fn files_actions_of(&self, row: Option<Row>) -> Option<Actions> {
        let (_, _, rows) = self.folder.as_ref()?;
        let checked: Vec<Row> = if self.files_checks_any() { self.files_checked_rows(rows) } else { vec![] };
        let folder = folder_actions(rows);
        let row = row.filter(|r| !is_summary(r) && !is_up(r) && !r.job);
        let title = if !checked.is_empty() {
            spark_theme::lang::trn(checked.len() as u64, "%s selected", "%s selected")
        } else if let Some(r) = &row {
            r.text.clone()
        } else {
            rows.title.clone()
        };
        Some(Actions {
            notes: self.notes_here().is_some(),
            row: if checked.is_empty() { row } else { None },
            checked,
            folder,
            title,
        })
    }

    /// The file or the folder lit in the list, while the list is the folder's own and a row of it is lit. An archive
    /// job's row is no file: no details, no preview, no file's keys (correction 8).
    fn files_lit_file(&self) -> Option<Row> {
        match self.picks().get(self.sel).filter(|_| self.in_list && self.files.page == Page::List) {
            Some(Item::Folder(i)) => self.folder.as_ref().and_then(|(_, _, r)| r.rows.get(*i)).filter(|r| !r.job).cloned(),
            _ => None,
        }
    }

    /// Whether the row lit is an archive job's, waiting or running: Enter stops it (correction 8).
    pub fn files_lit_job(&self) -> bool {
        self.in_list
            && match self.picks().get(self.sel) {
                Some(Item::Folder(i)) => self.folder.as_ref().and_then(|(_, _, r)| r.rows.get(*i)).is_some_and(|r| r.job),
                _ => false,
            }
    }

    /// The details stand beside the list (the layout in pixels): asked for, one pane, a window that holds both, and
    /// the list or the details holding the keys, or a form typed over them.
    pub fn files_details_beside(&self) -> bool {
        self.pixels
            && self.pane_fits
            && self.files.pane
            && self.files_pane_view().is_some()
            && (!self.two_panes() || self.wide3)
            && self.attaching.is_none()
            && !matches!(self.files.page, Page::Conflict(_))
            && !matches!(self.mode, Mode::Confirm(_))
    }

    /// What the details beside the list are of: the page's own row or set while the details hold the keys, else
    /// the row lit in the list, which they follow.
    pub fn files_about(&self) -> Option<Actions> {
        match &self.files.page {
            Page::Actions(a) => Some((**a).clone()),
            Page::Conflict(_) => None,
            Page::List => self.files_actions_of(self.files_lit_file()),
            Page::Form(_) => {
                let (_, _, rows) = self.folder.as_ref()?;
                let lit = self.files_lit_id().and_then(|id| rows.rows.iter().find(|r| r.id == id).cloned());
                self.files_actions_of(lit)
            }
        }
    }

    /// The lines the details say of what they are of, the list holding the keys: the actions page's own, not open.
    pub fn files_about_lines(&self, a: &Actions) -> Vec<Line> {
        if self.picking.is_some() {
            return self.files.pick_lines(a, 60, &self.cfg.keys);
        }
        self.files.actions_lines(a, 60, &self.cfg.keys)
    }

    /// Before a frame of the layout in pixels: what the file the details are of shows is asked of its provider, once,
    /// and one at a time, so a list walked fast asks for the file it rests on.
    pub fn files_follow(&mut self) {
        // a wide window shows the lit file beside the list at once (v0.160): its details open by themselves, beside
        // two panes too where the window holds the three, and close by themselves when it no longer does. A pick
        // too (v0.174.1): the file you are about to pick stands in the page, what Enter does at the right
        if self.pixels && self.files_pane_view().is_some() && self.files.page == Page::List && self.attaching.is_none() {
            let room = self.pane_fits && if self.two_panes() { self.wide3 } else { self.wide || self.tall2 };
            if room {
                (self.files.pane, self.files_pane_wide) = (true, true);
            } else if self.files_pane_wide {
                (self.files.pane, self.files_pane_wide) = (false, false);
            }
        }
        let want = if let Some(page) = self.panel_page() {
            Some(page)
        } else if self.files_details_beside() && self.cfg.previews {
            match self.files_about() {
                Some(a) if a.row.is_some() => a.row.and_then(|r| r.page).zip(self.files()),
                // the folder itself, nothing lit (v0.174): its own page, what it holds, in a wide window
                Some(a) if a.checked.is_empty() && self.wide => self
                    .folder
                    .as_ref()
                    .and_then(|(_, _, rows)| rows.here.clone())
                    .map(|here| format!("spark-shell://files/preview/{}", crate::search::b64(&here)))
                    .zip(self.files()),
                _ => None,
            }
        } else if self.pixels {
            crate::appearance::poster(self)
                .and_then(|(p, r)| r.page.clone().map(|uri| (uri, p)))
                .or_else(|| self.wide_page().filter(|_| self.cfg.previews))
        } else {
            None
        };
        let Some((uri, p)) = want else {
            self.files.peek = None;
            return;
        };
        if self.files.peek.as_ref().is_none_or(|pk| pk.uri != uri) {
            self.files.peek = Some(Peek { uri: uri.clone(), page: None });
        }
        if self.files.peek.as_ref().is_some_and(|pk| pk.page.is_none()) && self.files.peek_asked.is_none() {
            let id = self
                .server(p)
                .and_then(|s| s.request("resources/read", json!({"uri": uri}), Kind::Peek, mcp::T_READ));
            match id {
                Some(id) => self.files.peek_asked = Some((p, id, uri)),
                // no provider to ask: nothing is shown
                None => {
                    self.files.peek = Some(Peek {
                        uri,
                        page: Some(Default::default()),
                    })
                }
            }
        }
    }

    /// A click on a row of the details while the list holds the keys: the details take them, on that row.
    pub fn files_pane_row(&mut self, n: usize, now: std::time::Instant) {
        // while a pick waits the page's one step is what Enter does on the lit row: a folder opens, a file is picked
        if self.picking.is_some() {
            if n == 0 && self.in_list {
                self.enter();
            }
            return;
        }
        if self.files.page == Page::List && self.files_actions(self.files_lit_file()) && self.files.page != Page::List {
            self.clicked(n, now);
        }
    }

    /// A click on a row of the list while the file's details hold the keys: the list takes them, on that row.
    pub fn files_list_row(&mut self, n: usize, now: std::time::Instant) {
        if matches!(self.files.page, Page::Actions(_)) {
            self.files_back();
        }
        if self.steps_beside() {
            self.steps_leave();
        }
        if self.files.page == Page::List {
            self.clicked(n, now);
        }
    }

    /// A folder's name on the location line: that folder, back through the folders you came by where it is one of
    /// them, else opened from here.
    pub fn files_go_to(&mut self, uri: &str) {
        let Some((p, here)) = self.files_pane_view() else { return };
        // a file's details give the keys back to the list first, and stay open
        if matches!(self.files.page, Page::Actions(_)) {
            self.files_back();
        }
        if self.mode != Mode::Normal || self.files.page != Page::List || here == uri {
            return;
        }
        let to = View::Folder(p, uri.to_string());
        // a folder being picked keeps its way back: Esc cancels the pick, it never walks the folders
        let picking = self.picking.is_some() || self.attaching.is_some();
        // the details beside the list stay open for the folder come to, as they do through a folder opened
        let pane = self.files.pane;
        if !picking && self.came_from.contains(&to) {
            for _ in 0..64 {
                if self.view == to || !self.can_go_back() {
                    break;
                }
                self.back_key();
            }
        }
        if self.view != to {
            self.go(to);
        }
        self.files.pane = pane && self.files_pane_view().is_some();
    }

    /// Tab in a list of files with something beside it: the other pane, or the file's details, and back. The line's
    /// controls are Shift+Tab's from the list, each Tab then the next one and the list after the last. False where
    /// one list stands alone: Tab is the controls' there.
    pub(crate) fn files_tab(&mut self, back: bool) -> bool {
        if self.files_pane_view().is_none() || self.mode != Mode::Normal || self.picking.is_some() || self.attaching.is_some() {
            return false;
        }
        let panes = self.panes_drawn() && self.files.page == Page::List;
        let details = self.files_details_beside() && matches!(self.files.page, Page::List | Page::Actions(_));
        if !panes && !details {
            return false;
        }
        // the two stops beside each other: the first is the left pane or the list, the second what stands at its right
        let second = if panes {
            self.files.other_side == Side::Left
        } else {
            self.files.page != Page::List
        };
        let c = self.chips();
        let at = self.chip_focus.and_then(|f| c.iter().position(|x| *x == f));
        // where the keys go: Ok(false) the first stop, Ok(true) the second, Err(i) a control
        let to = match (at, second, back) {
            (None, _, false) => Ok(!second),
            (None, false, true) => c.len().checked_sub(1).map(Err).unwrap_or(Ok(true)),
            (None, true, true) => Ok(false),
            (Some(i), _, false) if i + 1 < c.len() => Err(i + 1),
            (Some(0), _, true) | (Some(_), _, false) => Ok(second),
            (Some(i), _, true) => Err(i - 1),
        };
        match to {
            Err(i) => {
                // a control of the line: the details give the keys back to the list first, and stay open
                if !panes && self.files.page != Page::List {
                    self.files_back();
                }
                self.chip_focus = Some(c[i]);
            }
            Ok(side) => {
                self.chip_focus = None;
                if side != second {
                    if panes {
                        self.files_pane();
                    } else if side {
                        let row = self.files_lit_file();
                        self.files_actions(row);
                    } else {
                        // the list again, the details left open beside it
                        self.files_back();
                    }
                }
                (self.in_list, self.list_keys) = (true, true);
            }
        }
        true
    }

    /// Ctrl+Tab hides or restores the passive pane. Tab switches focus.
    pub(crate) fn files_pane_key(&mut self) {
        if self.files_pane_view().is_none() {
            return self.refuse(&spark_theme::lang::tr("no other pane here"));
        }
        if self.files.page != Page::List {
            return self.refuse(&spark_theme::lang::tr("Esc goes back to the list first"));
        }
        let lit = self.files_lit_id();
        if self.files.other.is_some() {
            self.files.parked = self.files.other.take();
            self.files_relight(lit);
            return;
        }
        if self.files.parked.is_none() {
            return self.files_second_pane();
        }
        if self.col_w() < WIDTH {
            return self.refuse(&spark_theme::lang::tr("two panes need a window 60 cells wide"));
        }
        self.files.other = self.files.parked.take();
        self.files.pane = false;
        self.files_relight(lit);
        if let Some(p) = self.files() {
            self.files_refresh_other(p);
        }
    }

    /// A row's action on the menu: the list again with the page's own row lit by its id, or its set checked against
    /// the rows, whatever landed under the page. False, said, where it left: nothing else may take its place.
    fn files_menu_target(&mut self, action: &Action) -> bool {
        let Page::Actions(a) = &self.files.page else { return true };
        let on_row = |c: &Call| a.row.as_ref().is_some_and(|r| r.tool.iter().chain(r.more.iter()).any(|s| s == c));
        let aimed = match action {
            Action::FullName | Action::View | Action::CopyPath | Action::Transfer(_) | Action::Compress | Action::Check(_) => true,
            Action::Open(uri) => a.row.as_ref().is_some_and(|r| r.children.as_ref() == Some(uri)),
            Action::Step(call) | Action::Ask(call, _) => on_row(call),
            Action::NewNote
            | Action::NameWidth
            | Action::CheckAll
            | Action::UncheckAll
            | Action::ClosePane
            | Action::OpenPane
            | Action::Answer(..)
            | Action::Pick => false,
        };
        if !aimed {
            return true;
        }
        let set: Vec<String> = a.checked.iter().map(|r| r.id.clone()).collect();
        let row = a.row.as_ref().map(|r| r.id.clone());
        self.files_to_list();
        let stands = |id: &String| self.folder.as_ref().is_some_and(|(_, _, rows)| rows.rows.iter().any(|r| r.id == *id));
        let there = set.iter().all(stands) && row.as_ref().is_none_or(stands);
        if !there || !row.is_none_or(|id| self.files_light_id(&id)) {
            self.refuse(&spark_theme::lang::tr("this file is gone: read the list again"));
            return false;
        }
        true
    }

    pub fn files_activate(&mut self, action: Action) {
        let Some(p) = self.files() else { return };
        if !self.files_menu_target(&action) {
            return;
        }
        match action {
            Action::Open(uri) => {
                self.files_to_list();
                self.open_children(p, &uri);
            }
            Action::Step(call) => {
                self.files_to_list();
                if call.name.ends_with("_preview") {
                    self.open_preview();
                    return;
                }
                // a files step from the actions page says its receipt on the status row with undo, as apps' changes do:
                // the words carry what a row cannot (as notes 2.md, the one there is in the trash)
                let text = call.arguments.get("path").and_then(Value::as_str).map(name_of).unwrap_or_default();
                let line = self.step_line(p, &call, &text);
                self.run(Step {
                    contract: None,
                    prov: p,
                    call,
                    who: Who::Person,
                    line,
                    typed: true,
                });
            }
            Action::View => {
                self.files_to_list();
                if !self.open_preview() {
                    self.refuse(&spark_theme::lang::tr("nothing to view here"));
                }
            }
            Action::Ask(call, words) => {
                let line = self.step_line(p, &call, "");
                let step = Step {
                    contract: None,
                    prov: p,
                    call,
                    who: Who::Person,
                    line,
                    typed: false,
                };
                if !self.files_form(step) {
                    self.files_to_list();
                    self.refuse(&format!("{} is not offered here now", words));
                }
            }
            Action::Check(id) => {
                self.files_to_list();
                self.files_toggle(&id);
                if self.sel + 1 < self.picks().len() {
                    self.sel += 1;
                }
            }
            Action::CheckAll => {
                self.files_to_list();
                self.files_check_shown();
            }
            Action::UncheckAll => {
                self.files_to_list();
                self.files.clear_checks();
            }
            Action::CopyPath => {
                self.files_to_list();
                self.files_copy_path();
            }
            Action::NewNote => {
                self.files_to_list();
                if let Some(here) = self.notes_here() {
                    self.notes_new_here(here);
                }
            }
            Action::NameWidth => {
                self.files_to_list();
                self.files.wide_names = !self.files.wide_names;
            }
            Action::FullName => {
                self.files_to_list();
                let Some((_, mut row)) = self.lit_row() else { return };
                row.page = Some("local:filename".into());
                let title = spark_theme::lang::tr("full name");
                let Some(mut pv) = crate::preview::Preview::new(p, &title, std::slice::from_ref(&row), &row.id) else {
                    return;
                };
                pv.shown = Some(crate::preview::Page {
                    uri: pv.uri(),
                    title,
                    lines: crate::ui::conversation_rows(&row.text, 20),
                    ..Default::default()
                });
                self.preview = Some(pv);
                self.preview_pages = 1;
                self.go(View::Preview);
            }
            Action::ClosePane => {
                self.files_to_list();
                self.files_close_pane();
            }
            Action::OpenPane => {
                self.files_to_list();
                self.files_pane_key();
            }
            Action::Transfer(verb) => {
                self.files_to_list();
                self.files_transfer_now(verb);
            }
            Action::Compress => {
                self.files_to_list();
                self.files_compress_now();
            }
            Action::Answer(answer, all) => self.files_conflict_answer(answer, all),
            Action::Pick => {
                self.files_to_list();
                self.enter();
            }
        }
    }

    // ---- the checks

    /// Space: the lit file or folder selected or let go, and the bar a row down, as Norton Commander's Insert did. On
    /// a row's actions page it is the select row's key; any other page has nothing to select, and says so.
    pub fn files_check(&mut self) {
        if self.files_pane_view().is_none() || self.mode != Mode::Normal {
            return;
        }
        if self.picking.is_some() || self.attaching.is_some() {
            return self.refuse(&spark_theme::lang::tr("finish this first: Enter picks, Esc cancels"));
        }
        match &self.files.page {
            Page::List => {}
            Page::Actions(a) if a.row.as_ref().is_some_and(checkable) => {
                let id = a.row.as_ref().map(|r| r.id.clone()).unwrap_or_default();
                return self.files_activate(Action::Check(id));
            }
            _ => return self.refuse(&spark_theme::lang::tr("nothing to select here: Esc goes back to the list")),
        }
        if !self.in_list {
            return self.refuse(&spark_theme::lang::tr("nothing is lit: an arrow or a click lights a row"));
        }
        let row = match self.picks().get(self.sel) {
            Some(Item::Folder(i)) => self.folder.as_ref().and_then(|(_, _, r)| r.rows.get(*i)).cloned(),
            _ => None,
        };
        let Some(row) = row.filter(checkable) else {
            return self.refuse(&spark_theme::lang::tr("this row can't be selected"));
        };
        self.reply = None;
        self.files_toggle(&row.id);
        self.keep_lit = None;
        self.list_keys = true;
        if self.sel + 1 < self.picks().len() {
            self.sel += 1;
        }
    }

    /// A click on row `n`'s check area: the row is lit, and selected or let go; it never opens. Where no check can stand now
    /// (a folder being picked, a question) the click is the row's; so is a finger's long press, and a double click's second
    /// on the page its first opened (the click rule).
    pub fn check_clicked(&mut self, n: usize, now: std::time::Instant) {
        let id = match self.picks().get(n) {
            Some(Item::Folder(i)) => self
                .folder
                .as_ref()
                .and_then(|(_, _, r)| r.rows.get(*i))
                .filter(|r| checkable(r))
                .map(|r| r.id.clone()),
            _ => None,
        };
        let bounced = self
            .last_click
            .as_ref()
            .is_some_and(|c| c.page != self.click_page() && now.saturating_duration_since(c.at) < crate::app::DOUBLE_CLICK);
        let free =
            !self.long_press && !bounced && self.mode == Mode::Normal && self.files.page == Page::List && self.picking.is_none() && self.attaching.is_none();
        let Some(id) = id.filter(|_| free) else { return self.clicked(n, now) };
        self.reply = None;
        self.last_click = None; // a click on the name after it is a first one
        self.light(n);
        self.files_toggle(&id);
    }

    /// The select all and deselect all keys: the list's while it holds the keys, as Space; on the actions page their
    /// own rows.
    pub(crate) fn files_all_key(&mut self, key: HintKey) {
        if self.key_held() {
            return;
        }
        if self.files_pane_view().is_none() {
            return self.refuse(&Self::files_key_words(key));
        }
        if self.files_page_key(key) {
            return;
        }
        if !self.input.is_empty() && !self.list_keys {
            return self.refuse(&spark_theme::lang::tr("nothing is lit: an arrow or a click lights a row"));
        }
        self.files_activate(if key == HintKey::SelectAll { Action::CheckAll } else { Action::UncheckAll });
    }

    /// Every row the list shows that takes a check is checked: the ones found, while words are typed.
    fn files_check_shown(&mut self) {
        let shown: Vec<String> = self
            .picks()
            .iter()
            .filter_map(|it| self.row_ref(it))
            .filter(|r| checkable(r))
            .map(|r| r.id.clone())
            .collect();
        if shown.is_empty() {
            return self.refuse(&Self::files_key_words(HintKey::SelectAll));
        }
        self.reply = None;
        self.files_checks_here();
        for id in shown {
            if !self.files.checked(&id) {
                self.files.checks.push(id);
            }
        }
    }

    /// The checks are the folder on screen's: another folder's go.
    fn files_checks_here(&mut self) {
        let Some((_, uri)) = self.files_pane_view() else { return };
        if self.files.checks_uri != uri {
            self.files.checks.clear();
            self.files.checks_uri = uri;
        }
    }

    pub(crate) fn files_toggle(&mut self, id: &str) {
        self.files_checks_here();
        match self.files.checks.iter().position(|c| c == id) {
            Some(i) => {
                self.files.checks.remove(i);
            }
            None => self.files.checks.push(id.to_string()),
        }
    }

    /// Esc with nothing typed: the checks go first; true when there were any. A pick or an attach on is Esc's
    /// to cancel first: the checked set waits for its folder through it.
    pub(crate) fn files_checks_clear(&mut self) -> bool {
        if !self.files_checks_any() || self.files.page != Page::List || self.picking.is_some() || self.attaching.is_some() {
            return false;
        }
        self.files.clear_checks();
        true
    }

    /// The checked rows of the folder on screen, each file once: your home lists a recent file under `recent`
    /// and under `home` with one id, and a check on either is one check on one file. Two panes draw no recent row, so
    /// none of those counts then.
    pub(crate) fn files_checked_rows(&self, rows: &Rows) -> Vec<Row> {
        let own = self.panes_drawn();
        let mut seen: Vec<&str> = vec![];
        rows.rows
            .iter()
            .filter(|r| {
                self.files.checked(&r.id) && checkable(r) && !(own && is_recent(r)) && !seen.contains(&r.id.as_str()) && {
                    seen.push(r.id.as_str());
                    true
                }
            })
            .cloned()
            .collect()
    }

    /// Words typed hide selected rows: no key reaches a row off the list, and this says how many and how to see them.
    /// True when it said so.
    fn files_hidden_refused(&mut self) -> bool {
        let Some((_, _, rows)) = self.folder.as_ref().filter(|_| self.files_checks_any()) else {
            return false;
        };
        let shown = self.picks();
        let on_list = |id: &str| shown.iter().any(|it| self.row_ref(it).is_some_and(|r| r.id == id));
        let hidden = self.files_checked_rows(rows).iter().filter(|r| !on_list(&r.id)).count();
        match hidden {
            0 => return false,
            1 => self.refuse("1 selected row is hidden: Esc clears the words"),
            n => self.refuse(&format!("{} selected rows are hidden: Esc clears the words", n)),
        }
        true
    }

    /// The status row while a selection stands: `2 selected . 4.5 MB`, the selected files' sizes summed.
    pub fn files_checked_line(&self) -> Option<String> {
        if !self.files_checks_any() || self.files.page != Page::List || self.mode != Mode::Normal {
            return None;
        }
        let rows = &self.folder.as_ref()?.2;
        let checked = self.files_checked_rows(rows);
        if checked.is_empty() {
            return None;
        }
        let size: u64 = checked.iter().map(row_size).sum();
        let mut s = spark_theme::lang::trn(checked.len() as u64, "%s selected", "%s selected");
        if size > 0 {
            s.push_str(&format!("{}{}", crate::ui::SEP, size_words(size)));
        }
        Some(s)
    }

    /// The status row's place for a files row: its own folder where it carries one, else the folder on screen.
    pub(crate) fn files_place(&self, it: &Item, row: &Row) -> Option<String> {
        place_of(row).or_else(|| match it {
            Item::Folder(_) => self.folder.as_ref().map(|(_, _, r)| r.title.clone()).filter(|t| !t.is_empty()),
            _ => None,
        })
    }

    /// The checks keep to the folder they were made in: another folder opened takes them away; a preview or the
    /// conversation and back leaves them.
    pub(crate) fn files_on_view(&mut self) {
        self.notes_leave(&self.view.clone());
        match &self.view {
            View::Folder(_, uri) if *uri == self.files.checks_uri => {}
            View::Preview | View::Conversation => {}
            _ => self.files.clear_checks(),
        }
        // the details beside the list stay through the folders, and go with the place
        if !matches!(self.view, View::Folder(..) | View::Preview | View::Conversation) {
            self.files.pane = false;
            self.files.parked = None;
        }
    }

    // ---- two panes

    /// Ctrl+Tab in one pane: the second pane opens at the right on the same folder, and the bar goes to it. The
    /// first pane drops what is not its folder's own (your home's recent files), its lit row kept by its id, and the
    /// selection on those rows goes with them.
    fn files_second_pane(&mut self) {
        let Some((p, uri)) = self.files_pane_view() else { return };
        if self.col_w() < WIDTH {
            return self.refuse(&spark_theme::lang::tr("two panes need a window 60 cells wide"));
        }
        let lit = self.lit_row().filter(|_| self.in_list).map(|(_, r)| r.id);
        let rows = self.folder.as_ref().map(|(_, _, r)| r.clone());
        if let Some(r) = &rows {
            self.files.checks.retain(|c| r.rows.iter().any(|row| row.id == *c && !is_recent(row)));
        }
        self.files.other = Some(Pane {
            uri,
            rows,
            sel: 0,
            scroll: 0,
            in_list: false,
            checks: vec![],
            came_from: self.came_from.clone(),
        });
        self.files.other_side = Side::Right;
        // two panes take the room the details had
        self.files.pane = false;
        self.files_relight(lit);
        self.files_refresh_other(p);
        self.reply = None;
        self.files_pane();
    }

    /// The list changed under the bar, a pane opened or closed, fresh rows landed: the lit row kept by its id, or the
    /// bar on a row that is there.
    fn files_relight(&mut self, lit: Option<String>) {
        if lit.is_some_and(|id| !self.files_light_id(&id)) {
            self.sel = self.sel.min(self.picks().len().saturating_sub(1));
        }
    }

    /// The bar on the row of this id, where the list draws one: the row it stands on if that is it. False where none is.
    fn files_light_id(&mut self, id: &str) -> bool {
        let picks = self.picks();
        let is_it = |it: &Item| self.row_ref(it).is_some_and(|r| r.id == id);
        let at = picks
            .get(self.sel)
            .filter(|it| is_it(it))
            .map(|_| self.sel)
            .or_else(|| picks.iter().position(is_it));
        if let Some(n) = at {
            self.sel = n;
            self.in_list = true;
        }
        at.is_some()
    }

    /// The rows a bar walks over in this folder, by id: as the list draws them at these words, in a pane's shape or not.
    fn files_bar_ids(&self, p: usize, rows: &Rows, words: &str, own: bool) -> Vec<String> {
        let shape = FolderShape { own, ..FolderShape::default() };
        let row = |it: &Item| match it {
            Item::Folder(i) => rows.rows.get(*i).filter(|r| App::pickable(r)).map(|r| r.id.clone()),
            _ => None,
        };
        self.folder_items(p, rows, words, &shape).iter().filter_map(row).collect()
    }

    /// The list's lit row by id, as the list stands now, under a page or not.
    fn files_lit_id(&self) -> Option<String> {
        let Some(nav) = self.files.list_nav() else {
            return self
                .in_list
                .then(|| self.picks().get(self.sel).and_then(|it| self.row_ref(it)).map(|r| r.id.clone()))
                .flatten();
        };
        let (p, _, rows) = self.folder.as_ref().filter(|_| nav.in_list)?;
        self.files_bar_ids(*p, rows, &nav.query, self.panes_drawn()).get(nav.selected).cloned()
    }

    /// `close pane`: the second pane closes, the one at the right; the bar stands in the first.
    fn files_close_pane(&mut self) {
        if self.files.other_side == Side::Left {
            self.files_pane();
        }
        let lit = self.lit_row().filter(|_| self.in_list).map(|(_, r)| r.id);
        self.files.other = None;
        self.files.other_side = Side::Right;
        self.files_relight(lit);
    }

    /// Tab, a click on the other pane: the other pane becomes active, the active one waits aside. False when
    /// nothing switched: no other pane, a page open, a pick or a question on.
    pub fn files_pane(&mut self) -> bool {
        let Some((p, uri)) = self.files_pane_view() else { return false };
        if self.mode != Mode::Normal || self.files.page != Page::List || self.picking.is_some() || self.attaching.is_some() {
            return false;
        }
        let Some(other) = self.files.other.take() else { return false };
        self.prompt_depart();
        let active = Pane {
            uri,
            rows: self.folder.take().map(|(_, _, r)| r),
            sel: self.sel,
            scroll: self.scroll,
            in_list: self.in_list,
            checks: std::mem::take(&mut self.files.checks),
            came_from: std::mem::take(&mut self.came_from),
        };
        self.files.other = Some(active);
        self.files.other_side = match self.files.other_side {
            Side::Right => Side::Left,
            Side::Left => Side::Right,
        };
        self.view = View::Folder(p, other.uri.clone());
        self.came_from = other.came_from;
        self.files.checks = other.checks;
        self.files.checks_uri = other.uri.clone();
        self.sel = other.sel;
        self.scroll = other.scroll;
        self.keep_lit = None;
        self.target = None;
        self.reply = None;
        self.last_click = None;
        match other.rows {
            Some(r) => {
                self.folder = Some((p, other.uri.clone(), r));
                self.refresh_folder(p, &other.uri);
            }
            None => self.read_folder(p, &other.uri),
        }
        self.prompt_arrive();
        self.in_list = true;
        self.list_keys = true;
        true
    }

    /// A click on a row of the other pane: it becomes active and that row is selected; a second click opens it.
    /// A click the switch declines falls on nothing.
    pub fn pane_clicked(&mut self, n: usize, now: std::time::Instant) {
        if !self.files_pane() {
            return;
        }
        self.last_click = None;
        self.clicked(n, now);
    }

    /// The row `n` of the other pane, or of the list beside open details, by its id: a press keeps it while rows move.
    /// Counted as they are drawn: the rows that pane's own words match.
    pub fn files_row_key(&self, n: usize, other: bool) -> Option<String> {
        if other {
            let (pane, p) = (self.files.other.as_ref()?, self.files()?);
            let words = self.prompts.restore(&View::Folder(p, pane.uri.clone()));
            return self.files_bar_ids(p, pane.rows.as_ref()?, &words, true).get(n).cloned();
        }
        if let Some(b) = self.behind.as_ref().filter(|_| self.steps_beside()) {
            let it = b.items.iter().filter(|it| self.pickable_item(it)).nth(n)?;
            return self.row_ref(it).map(|r| r.id.clone());
        }
        let (nav, (p, _, rows)) = (self.files.list_nav()?, self.folder.as_ref()?);
        self.files_bar_ids(*p, rows, &nav.query, self.panes_drawn()).get(n).cloned()
    }

    /// The row `n` of the details beside a list: what it does to what is lit, for apps; the lit file's own, for files.
    pub fn details_row_key(&self, n: usize) -> Option<String> {
        if self.view != View::Apps {
            return self.pick_key(self.sel).map(|k| format!("{k} {n}"));
        }
        self.apps_pane_action(n).map(|a| format!("{a:?}"))
    }

    /// The other pane's rows read again: its own read of its own folder.
    pub(crate) fn files_refresh_other(&mut self, p: usize) {
        let Some(uri) = self.files.other.as_ref().map(|o| o.uri.clone()) else {
            return;
        };
        if let Some(id) = self
            .server(p)
            .and_then(|s| s.request("resources/read", crate::app::folder_read(&uri), Kind::Folder, mcp::T_READ))
        {
            self.files.folder_reads.push((p, id, Landing::Other(uri)));
        }
    }

    /// A folder's rows came for request `n` of provider `idx`: into the pane they are for. The lit row keeps by its
    /// id and the checks by theirs; an answer for a folder neither pane shows lands nowhere.
    pub(crate) fn files_land(&mut self, idx: usize, n: u64, of: Option<String>, rows: Option<Rows>, error: Option<String>) {
        let landing = self
            .files
            .folder_reads
            .iter()
            .position(|(p, id, _)| *p == idx && *id == n)
            .map(|k| self.files.folder_reads.remove(k).2);
        let view_uri = match &self.view {
            View::Folder(p, uri) if *p == idx => Some(uri.clone()),
            _ => None,
        };
        let other_uri = self
            .files
            .other
            .as_ref()
            .map(|o| o.uri.clone())
            .filter(|_| self.files().is_some_and(|f| f == idx));
        let uri = match &landing {
            Some(Landing::Active(u)) | Some(Landing::Other(u)) => Some(u.clone()),
            None => of.or_else(|| view_uri.clone()),
        };
        let to_other = match (&landing, &uri) {
            (Some(Landing::Other(_)), Some(u)) if other_uri.as_deref() == Some(u.as_str()) => true,
            (_, Some(u)) if view_uri.as_deref() == Some(u.as_str()) => false,
            (_, Some(u)) if other_uri.as_deref() == Some(u.as_str()) => true,
            _ => return,
        };
        let Some(uri) = uri else { return };
        let Some(rows) = rows else {
            if !to_other {
                self.refuse(&error.unwrap_or_else(|| spark_theme::lang::tr("that folder could not be read")));
            }
            return;
        };
        let mut rows = rows;
        if let (Some(floor), true) = (self.notes_floor.as_deref(), self.files() == Some(idx)) {
            crate::notes::floored(&mut rows, floor);
        }
        if self.files() == Some(idx) {
            if let (Some(path), Some(time)) = (&rows.here, rows.directory_mtime) {
                self.files.directories.entry(path.clone()).or_insert(time);
            }
        }
        let ids: Vec<&str> = rows.rows.iter().map(|r| r.id.as_str()).collect();
        if to_other {
            let keep: Vec<String> = ids.iter().map(|s| s.to_string()).collect();
            let words = self.prompts.restore(&View::Folder(idx, uri.clone()));
            let bar = self.files_bar_ids(idx, &rows, &words, true);
            let lit = self.files.other.as_ref().and_then(|o| {
                let was = self.files_bar_ids(idx, o.rows.as_ref()?, &words, true);
                was.get(o.sel).cloned()
            });
            if let Some(o) = self.files.other.as_mut() {
                o.checks.retain(|c| keep.contains(c));
                o.sel = lit
                    .and_then(|id| bar.iter().position(|b| *b == id))
                    .unwrap_or(o.sel.min(bar.len().saturating_sub(1)));
                o.rows = Some(rows);
            }
            return;
        }
        let lit = self.files_lit_id();
        // the row a provider's page opens on: lit when the page first comes and when a read names another row
        let named = rows.opens_on.clone();
        let named_before = self
            .folder
            .as_ref()
            .filter(|(p, u, _)| *p == idx && *u == uri)
            .map(|(_, _, r)| r.opens_on.clone());
        if self.files.checks_uri == uri {
            let keep: Vec<String> = ids.iter().map(|s| s.to_string()).collect();
            self.files.checks.retain(|c| keep.contains(c));
        }
        self.folder = Some((idx, uri, rows));
        self.hold_rows(idx);
        if named.is_some() && named_before.as_ref() != Some(&named) && self.files() != Some(idx) {
            self.sel = self.opens_on();
            return;
        }
        self.folder_opens_on();
        // a page over the list: the list's place is behind it, and keeps by id as the bar does
        let Some(nav) = self.files.list_nav().cloned() else {
            return self.files_relight(lit);
        };
        let Some((_, _, rows)) = &self.folder else { return };
        let bar = self.files_bar_ids(idx, rows, &nav.query, self.panes_drawn());
        let at = lit.and_then(|id| bar.iter().position(|b| *b == id));
        self.files.list_lit(at.unwrap_or(nav.selected.min(bar.len().saturating_sub(1))));
    }

    /// The panes of this provider read again: the folder on screen, and the other pane's.
    pub(crate) fn refresh_panes(&mut self, p: usize) {
        if let View::Folder(fp, uri) = self.view.clone() {
            if fp == p {
                self.refresh_folder(fp, &uri);
            }
        }
        if self.files() == Some(p) {
            self.files_refresh_other(p);
        }
    }

    // ---- the form

    /// A files step that asks for a name: the form, typed in the prompt (the dialog design notes); the row's name
    /// prefilled for a rename. False for any other ask, which keeps Mode::Ask.
    pub(crate) fn files_form(&mut self, step: Step) -> bool {
        if self.providers.get(step.prov).is_none_or(|p| p.label != "files") || !step.call.ask.iter().any(|a| a == "name") || self.files_pane_view().is_none() {
            return false;
        }
        // the header's words: the dialog's own for what it names, else the provider's
        let words = match step.call.name.as_str() {
            "files_rename" => spark_theme::lang::tr("rename").to_string(),
            "files_new_folder" => "new folder".to_string(),
            "files_new_text" => spark_theme::lang::tr("new file").to_string(),
            _ => step.call.said.clone().unwrap_or_else(|| crate::app::verb_of(&step.call.name).to_lowercase()),
        };
        let current = if step.call.name == "files_rename" {
            step.call.arguments.get("path").and_then(Value::as_str).map(name_of).unwrap_or_default()
        } else {
            String::new()
        };
        // from the actions page: that page gives way, so Esc lets the form go and the list is back with its row lit
        let nav = match self.files.page {
            Page::List => self.files_navigation(),
            _ => self.files.back().unwrap_or_else(|| self.files_navigation()),
        };
        self.files.navigate(
            Page::Form(Box::new(Form {
                step,
                field: "name".into(),
                words,
            })),
            nav,
        );
        self.offer_name(current);
        self.in_list = false;
        self.sel = 0;
        self.scroll = 0;
        self.chip_focus = None;
        self.reply = None;
        true
    }

    /// Enter on the form: the step runs with the name typed.
    pub(crate) fn files_submit(&mut self) {
        let Page::Form(f) = self.files.page.clone() else { return };
        let f = *f;
        let mut typed = self.input.trim().to_string();
        if typed.is_empty() {
            return self.refuse(&spark_theme::lang::tr("type a name, or Esc cancels"));
        }
        let mut step = f.step;
        // Only a note keeps its ending. A folder named with .md is still a folder.
        if step.call.name == "files_rename" && self.notes_here().is_some() && !typed.ends_with(".md") {
            let source = step.call.arguments.get("path").and_then(Value::as_str);
            if source.is_some_and(|path| path.ends_with(".md"))
                && self
                    .folder
                    .as_ref()
                    .is_some_and(|(_, _, rows)| rows.rows.iter().any(|r| r.children.is_none() && path_of(r).as_deref() == source))
            {
                typed.push_str(".md");
            }
        }
        step.call.arguments.insert(f.field.clone(), Value::String(typed));
        step.call.ask.retain(|a| a != &f.field);
        step.typed = true; // the receipt says what was made or renamed
        self.files_to_list();
        self.run(step);
    }

    /// What the form's empty prompt takes.
    pub fn files_placeholder(&self) -> Option<String> {
        let Page::Form(f) = &self.files.page else { return None };
        self.files_pane_view()?;
        Some(match f.step.call.name.as_str() {
            "files_rename" => spark_theme::lang::tr("new name"),
            "files_new_folder" => spark_theme::lang::tr("folder name"),
            "files_new_text" => spark_theme::lang::tr("file name"),
            _ => spark_theme::lang::tr("a name"),
        })
    }

    /// Whether the row lit is a file or a folder a check can take (#a4-space-hint): not the way up, nor a summary.
    pub fn files_lit_checkable(&self) -> bool {
        self.in_list
            && match self.picks().get(self.sel) {
                Some(Item::Folder(i)) => self.folder.as_ref().and_then(|(_, _, r)| r.rows.get(*i)).is_some_and(checkable),
                _ => false,
            }
    }

    /// The key bar of a page of files; None on the list, whose keys are the folder's.
    pub fn files_hint(&self) -> Option<Vec<crate::key_row::Part>> {
        self.files_pane_view()?;
        let pair = crate::key_row::pair;
        let add = |k: &mut Vec<crate::key_row::Part>, w: &str, key: &[HintKey]| {
            k.push(crate::key_row::Part::Gap);
            k.extend(pair(w, key));
        };
        let beside = self.files_details_beside();
        match &self.files.page {
            // the layout in pixels: four keys, the rest on the details' rows and in help
            Page::List if self.pixels => {
                let mut k = pair(&self.esc_word(), &[HintKey::Escape]);
                if self.in_list {
                    add(&mut k, if self.files_lit_job() { "Stop" } else { "Open" }, &[HintKey::Enter]);
                }
                // how to select, before anything is: the select key as bound, always in its place (nothing moves), dimmed
                // on a row no check takes (#a4-space-hint)
                add(&mut k, "Select", &[HintKey::Select]);
                add(&mut k, "View", &[HintKey::View]);
                // F9, as on every other page (the owner, v0.221); Tab still opens the details beside one pane
                add(&mut k, "Actions", &[HintKey::Actions]);
                if self.panes_drawn() {
                    add(&mut k, "Pane", &[HintKey::Tab]);
                }
                Some(k)
            }
            Page::List => None,
            Page::Form(_) => {
                let mut k = pair("Cancel", &[HintKey::Escape]);
                k.push(crate::key_row::Part::Gap);
                k.extend(pair("Save", &[HintKey::Enter]));
                Some(k)
            }
            // the details beside the list: Enter does the row lit, which says what; Tab is the list's
            Page::Actions(_) if beside => {
                let mut k = pair(&self.esc_word(), &[HintKey::Escape]);
                let lit = match self.picks().get(self.sel).filter(|_| self.in_list) {
                    Some(Item::Files(l)) if l.action.is_some() && crate::scrub::cells(&l.label) <= 12 => Some(l.label.clone()),
                    _ => None,
                };
                if let Some(label) = lit {
                    let mut c = label.chars();
                    let word: String = c.next().map(|f| f.to_uppercase().chain(c).collect()).unwrap_or_default();
                    add(&mut k, &word, &[HintKey::Enter]);
                }
                add(&mut k, "List", &[HintKey::Tab]);
                Some(k)
            }
            Page::Actions(_) => Some(pair(&self.esc_word(), &[HintKey::Escape])),
            Page::Conflict(_) => Some(pair("Cancel", &[HintKey::Escape])),
        }
    }

    // ---- the keys

    /// F4 outside a folder: in the view the file on screen goes to its app, as from the list, a sound stopping as Enter
    /// stops it; a row that names no path, and every other place, has nothing to open.
    fn files_view_open(&mut self) {
        let call = self.files_viewed_app();
        let Some(call) = call.filter(|_| self.view == View::Preview) else {
            return self.refuse(&spark_theme::lang::tr("nothing to open here"));
        };
        self.stop_sound();
        self.files_activate(Action::Step(call));
    }

    /// The viewed row's step to its app: the row's own, or its path handed to the provider's tool.
    fn files_viewed_app(&self) -> Option<Call> {
        let pv = self.preview.as_ref()?;
        let row = pv.row();
        let path = path_of(row)?;
        if self.files() != Some(pv.prov) || !self.providers[pv.prov].tools.iter().any(|t| t.name == "files_app") {
            return None;
        }
        let own = row.tool.iter().chain(row.more.iter()).find(|c| c.name == "files_app").cloned();
        Some(own.unwrap_or_else(|| Call {
            name: "files_app".into(),
            arguments: serde_json::Map::from_iter([("path".to_string(), Value::String(path))]),
            ask: vec![],
            said: None,
            pick: None,
            value: None,
            children: None,
            key: None,
        }))
    }

    /// The key's refusal where it has nothing to act on.
    fn files_key_words(key: HintKey) -> String {
        match key {
            HintKey::Rename => spark_theme::lang::tr("nothing to rename here"),
            HintKey::View => spark_theme::lang::tr("nothing to view here"),
            HintKey::Open => spark_theme::lang::tr("this cannot be opened here"),
            HintKey::Copy | HintKey::CopyPath => spark_theme::lang::tr("nothing to copy here"),
            HintKey::Move => spark_theme::lang::tr("nothing to move here"),
            HintKey::New => spark_theme::lang::tr("no new folder here"),
            HintKey::Trash => spark_theme::lang::tr("nothing to remove here"),
            HintKey::Compress => spark_theme::lang::tr("nothing to compress here"),
            HintKey::SelectAll | HintKey::DeselectAll => spark_theme::lang::tr("nothing to select here"),
            _ => spark_theme::lang::tr("no actions here"),
        }
    }

    /// The key on a page of files: on the menu the row that carries it acts, as a click does; a conflict takes its rows.
    /// True when the page answered the key.
    pub(crate) fn files_page_key(&mut self, key: HintKey) -> bool {
        match self.files.page {
            Page::List | Page::Form(_) => false,
            Page::Conflict(_) => {
                self.refuse(&spark_theme::lang::tr("choose a row, or Esc cancels"));
                true
            }
            Page::Actions(_) => {
                let label = self.cfg.keys.label(key).to_string();
                let lines = self.files.lines(self.files_page_width(), &self.cfg.keys, "");
                match lines.into_iter().find(|l| !label.is_empty() && l.key == label).and_then(|l| l.action) {
                    Some(action) => self.files_activate(action),
                    None => self.refuse(&Self::files_key_words(key)),
                }
                true
            }
        }
    }

    /// A key that wants a row, with none lit, says how to light one; else its own words.
    pub(crate) fn files_nothing(&mut self, key: HintKey) {
        if self.files_pane_view().is_some() && self.files.page == Page::List && !self.in_list {
            return self.refuse(&spark_theme::lang::tr("nothing is lit: an arrow or a click lights a row"));
        }
        self.refuse(&Self::files_key_words(key));
    }

    /// F4 to F8 and Ctrl+C in a files folder: outside one each says there is nothing for it.
    pub(crate) fn files_key(&mut self, key: HintKey) {
        let Some((p, _)) = self.files_pane_view() else {
            return match key {
                HintKey::Open => self.files_view_open(),
                _ => self.refuse(&Self::files_key_words(key)),
            };
        };
        if self.files_page_key(key) {
            return;
        }
        match key {
            HintKey::Open => {
                let lit = self.lit_row().filter(|_| self.in_list).map(|(_, r)| r);
                let Some(row) = lit else { return self.files_nothing(key) };
                match row.tool.iter().chain(row.more.iter()).find(|c| c.name == "files_app") {
                    Some(call) => self.files_activate(Action::Step(call.clone())),
                    None => self.refuse(&Self::files_key_words(key)),
                }
            }
            HintKey::Copy => self.files_transfer_now(Verb::Copy),
            HintKey::Move => self.files_transfer_now(Verb::Move),
            HintKey::Trash => self.files_transfer_now(Verb::Trash),
            HintKey::CopyPath => self.files_copy_path(),
            HintKey::Compress => self.files_compress_now(),
            // on the notes page F7 is a new note, no question; a new folder is in the folder's actions (crate::notes)
            HintKey::New if self.notes_here().is_some() && self.picking.is_none() && self.attaching.is_none() && self.mode == Mode::Normal => {
                if let Some(here) = self.notes_here() {
                    self.notes_new_here(here);
                }
            }
            HintKey::New => {
                let rows = self.folder.as_ref().map(|(_, _, r)| folder_actions(r)).unwrap_or_default();
                match rows.into_iter().find(|c| c.name == "files_new_folder") {
                    Some(call) => {
                        let line = self.step_line(p, &call, "");
                        let step = Step {
                            contract: None,
                            prov: p,
                            call,
                            who: Who::Person,
                            line,
                            typed: false,
                        };
                        self.files_form(step);
                    }
                    None => self.refuse(&Self::files_key_words(key)),
                }
            }
            _ => {}
        }
    }

    /// Ctrl+C: the lit row's path, or the selected rows', one a line, to the clipboard through the apps adapter.
    fn files_copy_path(&mut self) {
        let Some((_, _, rows)) = self.folder.clone() else {
            return self.files_nothing(HintKey::CopyPath);
        };
        if self.files_hidden_refused() {
            return;
        }
        let chosen: Vec<Row> = if self.files_checks_any() {
            self.files_checked_rows(&rows)
        } else {
            self.lit_row().filter(|_| self.in_list).map(|(_, r)| r).into_iter().collect()
        };
        let paths: Vec<String> = chosen.iter().filter_map(path_of).collect();
        if paths.is_empty() {
            return self.files_nothing(HintKey::CopyPath);
        }
        if self.apps.pending.is_some() {
            return self.refuse(&spark_theme::lang::tr("the apps are busy: a moment"));
        }
        let n = paths.len();
        self.apps.copy_said = Some(if n == 1 {
            spark_theme::lang::tr("path copied")
        } else {
            format!("{} paths copied", n)
        });
        self.apps_request(json!({"op": "copy", "text": paths.join("\n")}));
    }

    // ---- the operation

    /// Copy, move or trash: the checked set, else the lit row; to the other pane's folder while two are on screen, else
    /// the folder is picked as today.
    fn files_transfer_now(&mut self, verb: Verb) {
        let Some((p, _)) = self.files_pane_view() else { return };
        let Some((_, _, rows)) = self.folder.clone() else {
            return self.refuse(NOT_COME);
        };
        if self.running.is_some() || self.files.batch.is_some() {
            return self.reply(Mark::Note, &spark_theme::lang::tr("wait for the current action's result"));
        }
        if self.files_hidden_refused() {
            return;
        }
        let mut chosen: Vec<Row> = if self.files_checks_any() { self.files_checked_rows(&rows) } else { vec![] };
        if chosen.is_empty() {
            if let Some(Item::Folder(i)) = self.picks().get(self.sel).filter(|_| self.in_list) {
                if let Some(r) = rows.rows.get(*i).filter(|r| checkable(r)) {
                    chosen.push(r.clone());
                }
            }
        }
        if chosen.is_empty() {
            return self.refuse(&spark_theme::lang::tr("nothing to act on: light a file or a folder, or select some"));
        }
        // F8 in the trash deletes for good: what is there is trashed already (#a4-trash-select)
        let verb = if verb == Verb::Trash && chosen.iter().all(trashed) {
            Verb::Purge
        } else {
            verb
        };
        if matches!(verb, Verb::Trash | Verb::Restore | Verb::Purge) {
            let transfers = self.files_steps(p, verb, &chosen, None);
            return self.files_start(verb, None, transfers);
        }
        let Some(other) = self.files.other.clone().filter(|_| self.panes_drawn()) else {
            return self.files_pick_folder(p, verb, chosen);
        };
        if other.rows.is_none() {
            return self.refuse(&spark_theme::lang::tr("the other pane's rows have not come yet: a moment"));
        }
        let Some(here) = other.here() else {
            return self.refuse(&spark_theme::lang::tr("the other pane is not a folder"));
        };
        if Some(here.as_str()) == rows.here.as_deref() {
            return self.refuse(&spark_theme::lang::tr("the other pane shows this folder: open another there"));
        }
        let transfers = self.files_steps(p, verb, &chosen, Some(&here));
        let dest = other.rows.clone().unwrap_or_default();
        self.files_transfer(verb, transfers, Some((other.title(), dest)));
    }

    /// Alt+F5 (v0.194): the selected files and folders, else the lit one, in one zip beside them, or in the other pane
    /// where two stand, as copy and move go there. One step: its receipt and its undo are the zip's.
    fn files_compress_now(&mut self) {
        let Some((p, _)) = self.files_pane_view() else { return };
        let Some((_, _, rows)) = self.folder.clone() else {
            return self.refuse(NOT_COME);
        };
        if self.running.is_some() || self.files.batch.is_some() {
            return self.reply(Mark::Note, &spark_theme::lang::tr("wait for the current action's result"));
        }
        if self.files_hidden_refused() {
            return;
        }
        let mut chosen: Vec<Row> = if self.files_checks_any() { self.files_checked_rows(&rows) } else { vec![] };
        if chosen.is_empty() {
            if let Some(Item::Folder(i)) = self.picks().get(self.sel).filter(|_| self.in_list) {
                chosen.extend(rows.rows.get(*i).filter(|r| checkable(r)).cloned());
            }
        }
        let call = chosen.iter().find_map(|r| r.more.iter().find(|c| c.name == "files_compress").cloned());
        let (Some(mut call), Some(first)) = (call, chosen.iter().find_map(path_of)) else {
            return self.files_nothing(HintKey::Compress);
        };
        let rest: Vec<Value> = chosen.iter().filter_map(path_of).filter(|q| *q != first).map(Value::String).collect();
        call.arguments.insert("path".into(), Value::String(first.clone()));
        if !rest.is_empty() {
            call.arguments.insert("with".into(), Value::Array(rest));
        }
        let line = self.step_line(p, &call, &name_of(&first));
        self.run(Step {
            contract: None,
            prov: p,
            call,
            who: Who::Person,
            line,
            typed: true,
        });
        // the checks go once it is sent, as copy's do
        if self.running.is_some() || matches!(self.mode, Mode::Confirm(_)) {
            self.files.clear_checks();
        }
    }

    /// A person's extract or compress lands in the other pane where two stand and it shows another folder, as copy and
    /// move do; the pane in front keeps its place (v0.194). A step that says where already keeps it.
    pub(crate) fn files_aim(&self, step: &mut Step) {
        let ours = matches!(step.call.name.as_str(), "files_extract" | "files_compress");
        if !ours || step.who == Who::Model || step.call.arguments.contains_key("to") || !self.panes_drawn() {
            return;
        }
        if self.providers.get(step.prov).is_none_or(|p| p.label != "files") {
            return;
        }
        let Some(here) = self.files.other.as_ref().and_then(|o| o.here()) else {
            return;
        };
        if self.folder.as_ref().and_then(|(_, _, r)| r.here.as_deref()) != Some(here.as_str()) {
            step.call.arguments.insert("to".into(), Value::String(here));
        }
    }

    /// Each chosen row's step for the verb, its destination filled; a row with no such step is refused by name.
    fn files_steps(&self, p: usize, verb: Verb, rows: &[Row], to: Option<&str>) -> Vec<Transfer> {
        rows.iter()
            .map(|r| {
                let name = r.text.clone();
                let Some(mut call) = r.tool.iter().chain(r.more.iter()).find(|c| c.name == verb.tool()).cloned() else {
                    return Transfer {
                        step: None,
                        name: name.clone(),
                        conflict: false,
                        answer: None,
                        refused: Some(format!("{}: not offered", name)),
                    };
                };
                if let Some(t) = to {
                    call.arguments.insert("to".into(), Value::String(t.into()));
                }
                call.pick = None;
                let name = call.arguments.get("path").and_then(Value::as_str).map(name_of).unwrap_or(name);
                let line = self.step_line(p, &call, &r.text);
                Transfer {
                    step: Some(Step {
                        contract: None,
                        prov: p,
                        call,
                        who: Who::Person,
                        line,
                        typed: false,
                    }),
                    name,
                    conflict: false,
                    answer: None,
                    refused: None,
                }
            })
            .collect()
    }

    /// One pane: the folder is picked as today, with the first file's step; every chosen file goes where the
    /// pick lands.
    fn files_pick_folder(&mut self, p: usize, verb: Verb, chosen: Vec<Row>) {
        let transfers = self.files_steps(p, verb, &chosen, None);
        let Some(first) = transfers.iter().find_map(|t| t.step.clone()) else {
            return self.refuse(&format!("{} is not offered for these", verb.tool().trim_start_matches("files_")));
        };
        let n = transfers.len();
        let mut step = first;
        step.call.pick = Some("to".into());
        self.run(step);
        // the pick is on: the files wait for its folder; refused (a step under way), nothing waits
        if !self.picking.as_ref().is_some_and(|pk| pk.step.is_some()) {
            return;
        }
        self.files.pending = Some((verb, transfers));
        if n > 1 {
            if let Some(pk) = self.picking.as_mut() {
                pk.what = format!("{} {} files here", verb.tool().trim_start_matches("files_"), n);
            }
        }
    }

    /// The folder picked (Enter on the row that lands the step here): the step, or the batch waiting, goes there,
    /// the names already in it asked about first. False for a step that is no files copy or move.
    pub(crate) fn files_picked(&mut self, step: Step, here: &str) -> bool {
        let is_files = self.providers.get(step.prov).is_some_and(|p| p.label == "files");
        let verb = match step.call.name.as_str() {
            "files_copy" => Verb::Copy,
            "files_move" => Verb::Move,
            _ => {
                self.files.pending = None;
                return false;
            }
        };
        if !is_files {
            self.files.pending = None;
            return false;
        }
        let Some((_, _, rows)) = self.folder.clone() else { return false };
        let dest = (rows.title.clone(), rows);
        let transfers = match self.files.pending.take() {
            Some((v, mut ts)) if v == verb => {
                for t in ts.iter_mut() {
                    if let Some(s) = t.step.as_mut() {
                        s.call.arguments.insert("to".into(), Value::String(here.into()));
                    }
                }
                ts
            }
            _ => {
                let name = step.call.arguments.get("path").and_then(Value::as_str).map(name_of).unwrap_or_default();
                vec![Transfer {
                    step: Some(step),
                    name,
                    conflict: false,
                    answer: None,
                    refused: None,
                }]
            }
        };
        self.files_transfer(verb, transfers, Some(dest));
        true
    }

    /// A copy or a move: the names already in the destination asked about first, each a page of choices; then
    /// the operation.
    fn files_transfer(&mut self, verb: Verb, mut transfers: Vec<Transfer>, dest: Option<(String, Rows)>) {
        if let Some((title, rows)) = &dest {
            // the folder's own rows alone: a recent file, a drive, the trash, `..` are no names in it
            let taken: Vec<String> = rows.rows.iter().filter(|r| in_folder(r)).map(|r| r.text.clone()).collect();
            // a file in its own folder already is no conflict: the provider says so, as today
            let here = rows.here.clone().unwrap_or_default();
            for t in transfers.iter_mut() {
                let own = t
                    .step
                    .as_ref()
                    .and_then(|s| s.call.arguments.get("path").and_then(Value::as_str))
                    .and_then(|p| p.rsplit_once('/').map(|(d, _)| d.to_string()))
                    .is_some_and(|d| d == here);
                t.conflict = t.step.is_some() && !own && taken.contains(&t.name);
            }
            if let Some(at) = transfers.iter().position(|t| t.conflict) {
                self.files_open(Page::Conflict(Box::new(Conflicts {
                    verb,
                    dest_title: title.clone(),
                    items: transfers,
                    at,
                })));
                return;
            }
        }
        self.files_start(verb, dest.map(|(t, _)| t), transfers);
    }

    /// A choice on the conflict page, for this file or for all that remain; the last answer starts the operation.
    fn files_conflict_answer(&mut self, answer: Answer, all: bool) {
        let Page::Conflict(c) = self.files.page.clone() else { return };
        let mut c = *c;
        for (i, t) in c.items.iter_mut().enumerate() {
            if t.conflict && t.answer.is_none() && (all || i == c.at) {
                t.answer = Some(answer);
            }
        }
        match c.items.iter().position(|t| t.conflict && t.answer.is_none()) {
            Some(next) => {
                c.at = next;
                self.files.page = Page::Conflict(Box::new(c));
                self.sel = 0;
                self.scroll = 0;
            }
            None => {
                self.files_to_list();
                self.files_start(c.verb, Some(c.dest_title), c.items);
            }
        }
    }

    /// The operation: one file through the provider's step as today; several as a batch, one step a file through
    /// the queue, a skipped file left out and counted, a kept or replaced one saying so to the provider.
    fn files_start(&mut self, verb: Verb, dest_title: Option<String>, transfers: Vec<Transfer>) {
        let skipped = transfers.iter().filter(|t| t.answer == Some(Answer::Skip)).count();
        let mut steps: Vec<(Step, String)> = vec![];
        let mut seeded: Vec<(String, Result<(), String>)> = vec![];
        for t in transfers {
            if t.answer == Some(Answer::Skip) {
                continue;
            }
            match (t.step, t.refused) {
                (Some(mut step), None) => {
                    match t.answer {
                        Some(Answer::Keep) => {
                            step.call.arguments.insert("there".into(), Value::String("keep".into()));
                        }
                        Some(Answer::Replace) => {
                            step.call.arguments.insert("there".into(), Value::String("replace".into()));
                        }
                        _ => {}
                    }
                    steps.push((step, t.name));
                }
                (_, Some(why)) => seeded.push((t.name, Err(why))),
                _ => {}
            }
        }
        if steps.len() == 1 && seeded.is_empty() && skipped == 0 {
            // one file: the provider's step, its receipt on the status row; the checks go once it is sent
            let (mut step, _) = steps.remove(0);
            step.typed = true;
            self.run(step);
            if self.running.is_some() || matches!(self.mode, Mode::Confirm(_)) {
                self.files.clear_checks();
            }
            return;
        }
        // the checks go as the batch starts, as one file's do: this is the source's pane, and the end may find another. A
        // purge's stay until its question is answered yes: one let go changes nothing (#a4-trash-select)
        if verb != Verb::Purge {
            self.files.clear_checks();
        }
        // the batch's undo is its own: the undo standing before it is put by, so a refused step can never take it. A
        // purge's stands until its question is answered yes: one let go changes nothing
        let asks = verb == Verb::Purge && !steps.is_empty();
        if !asks {
            self.undo_put_by();
        }
        let calls: Vec<(Call, String)> = steps.iter().map(|(s, n)| (s.call.clone(), n.clone())).collect();
        let mut batch = Batch::new(verb, dest_title, calls, skipped);
        batch.total += seeded.len();
        batch.done = seeded;
        self.files.batch = Some(batch);
        if steps.is_empty() {
            return self.files_finish_batch();
        }
        self.queue.extend(steps.into_iter().map(|(s, _)| s));
        self.next_step();
        // a purge that asked nothing is under way
        if asks && !matches!(self.mode, Mode::Confirm(_)) && self.files.batch.is_some() {
            self.undo_put_by();
        }
    }

    /// A batch purge's question answered yes: its other steps ask nothing more, and the checks go (#a4-trash-select).
    pub(crate) fn files_batch_approve(&mut self, call: &Call) {
        if let Some(b) = self.files.batch.as_mut().filter(|b| b.owns(call) && b.verb == Verb::Purge) {
            b.approved = true;
            self.files.clear_checks();
            self.undo_put_by();
        }
    }

    /// Whether a batch's step was approved with its batch's one question.
    pub(crate) fn files_batch_approved(&self, call: &Call) -> bool {
        self.files.batch.as_ref().is_some_and(|b| b.owns(call) && b.approved)
    }

    /// A batch purge's question let go before its yes: nothing ran, so nothing is said and the checks stay.
    pub(crate) fn files_batch_unasked(&mut self) -> bool {
        let Some(b) = self.files.batch.as_ref().filter(|b| b.verb == Verb::Purge && !b.approved) else {
            return false;
        };
        let owned: Vec<Call> = b.steps.iter().map(|(c, _)| c.clone()).collect();
        self.queue.retain(|s| !owned.contains(&s.call));
        self.files.batch = None;
        true
    }

    /// The question of a delete for good, with its note (#a4-trash-select): a batch's names its count and up to three
    /// files, one alone names its file; both say it cannot be undone. None for any other step.
    pub(crate) fn files_purge_question(&self, call: &Call) -> Option<(String, String)> {
        if let Some(b) = self.files.batch.as_ref().filter(|b| b.owns(call) && b.verb == Verb::Purge && b.steps.len() > 1) {
            return Some(b.question());
        }
        let name = (call.name == Verb::Purge.tool()).then(|| call.arguments.get("path").and_then(Value::as_str).map(name_of))??;
        Some((
            spark_theme::lang::tr("Delete %s for good?").replace("%s", &name),
            spark_theme::lang::tr("this can't be undone").to_string(),
        ))
    }

    /// A batch's step its provider cancelled (the file was gone from the trash meanwhile): counted as skipped.
    pub(crate) fn files_step_skipped(&mut self, step: &Step) {
        let Some(b) = self.files.batch.as_mut() else { return };
        let Some(k) = b.steps.iter().position(|(c, _)| *c == step.call) else {
            return;
        };
        b.steps.remove(k);
        b.total -= 1;
        b.skipped += 1;
        b.current = None;
        self.reply = None;
        if b.steps.is_empty() {
            self.files_finish_batch();
        }
    }

    /// A batch's step was sent: the march counts it from now.
    pub(crate) fn files_step_sent(&mut self, call: &Call) {
        if let Some(b) = self.files.batch.as_mut() {
            if let Some((_, name)) = b.steps.iter().find(|(c, _)| c == call) {
                b.current = Some(name.clone());
                b.since = std::time::Instant::now();
            }
        }
    }

    /// Whether a step is the batch's: its receipt and its refusal are the batch's to count, never the queue's to stop.
    pub(crate) fn files_batch_owns(&self, call: &Call) -> bool {
        self.files.batch.as_ref().is_some_and(|b| b.owns(call))
    }

    /// A batch's step landed: counted, its undo kept, nothing said; the last one ends the batch with its receipt.
    pub(crate) fn files_step_done(&mut self, step: &Step, outcome: Result<(), String>) {
        // a step done leaves its undo; a refused one leaves none, and takes none that stood before
        let undo = if outcome.is_ok() { self.undo.take() } else { None };
        let Some(b) = self.files.batch.as_mut() else { return };
        let Some(k) = b.steps.iter().position(|(c, _)| *c == step.call) else {
            return;
        };
        let (_, name) = b.steps.remove(k);
        b.done.push((name, outcome));
        b.current = None;
        b.undos.extend(undo);
        self.reply = None;
        if b.steps.is_empty() {
            self.files_finish_batch();
        }
    }

    /// The batch ended: one receipt for the whole, undo for the whole newest first, both panes read again.
    fn files_finish_batch(&mut self) {
        let Some(b) = self.files.batch.take() else { return };
        let text = b.receipt();
        self.reply(Mark::Done, &text);
        let mut undos = b.undos;
        undos.reverse();
        self.undo = undos.first().cloned();
        self.files.undo_more = undos.into_iter().skip(1).collect();
        if let Some(r) = self.reply.as_mut() {
            r.undo = self.undo.is_some();
        }
        self.undo_next();
        if let Some(p) = self.files() {
            self.providers[p].dirty = true;
        }
    }

    /// Esc or the x while a batch runs, wherever you are: it stops after the file under way, and the receipt says
    /// what was done. True while a batch is being stopped.
    pub(crate) fn files_stop_batch(&mut self) -> bool {
        let running: Option<Call> = self.running.as_ref().map(|(_, _, s)| s.call.clone());
        let Some(b) = self.files.batch.as_mut() else { return false };
        let keep = running.filter(|c| b.owns(c));
        let owned: Vec<Call> = b.steps.iter().map(|(c, _)| c.clone()).collect();
        let before = b.steps.len();
        b.steps.retain(|(c, _)| keep.as_ref() == Some(c));
        b.stopped += before - b.steps.len();
        b.stopping = true;
        let done = b.steps.is_empty();
        self.queue.retain(|s| !owned.contains(&s.call));
        if matches!(&self.mode, Mode::Confirm(s) if owned.contains(&s.call)) {
            self.mode = Mode::Normal;
            self.input.clear();
            self.unstash();
        }
        if done {
            self.files_finish_batch();
        }
        true
    }

    /// A batch's step that got no answer (the provider stopped, or kept silent): counted as refused with its reason,
    /// then the rest not run, and the receipt says so. False for a step of no batch.
    pub(crate) fn files_batch_broken(&mut self, step: &Step, why: &str) -> bool {
        if !self.files_batch_owns(&step.call) {
            return false;
        }
        self.running = None;
        self.files_step_done(step, Err(why.to_string()));
        self.files_stop_batch();
        true
    }

    /// The batch's undo, from the status row or typed: every step back, newest first, as a batch of its own; the
    /// receipt says how many were undone. False when the undo at hand is one step, run as today.
    pub(crate) fn files_undo_batch(&mut self) -> bool {
        if self.files.undo_more.is_empty() {
            return false;
        }
        if self.running.is_some() {
            self.reply(Mark::Note, &spark_theme::lang::tr("wait for the current action's result"));
            return true;
        }
        let Some(head) = self.undo.take() else {
            self.files.undo_more.clear();
            return false;
        };
        let mut steps = vec![head];
        steps.append(&mut self.files.undo_more);
        let calls: Vec<(Call, String)> = steps
            .iter()
            .map(|s| {
                (
                    s.call.clone(),
                    s.call.arguments.get("path").and_then(Value::as_str).map(name_of).unwrap_or_default(),
                )
            })
            .collect();
        self.reply = None;
        self.files.batch = Some(Batch::new(Verb::PutBack, None, calls, 0));
        self.queue.extend(steps);
        self.next_step();
        true
    }
}
