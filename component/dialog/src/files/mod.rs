//! Files: the manager's own state inside the folder list (the dialog design notes, "Files"): the selection on
//! several rows (`checks` here), the actions page of a row or of the selected set, the second pane beside
//! the first, the batch that copies, moves or trashes the selected files one after another, the list of
//! choices a conflict opens, and the form rename and new folder type in the prompt. The folder list itself
//! stays the dialog's View::Folder: this module adds to it and draws nothing new.
mod presentation;
mod surface;

use crate::app::{Step, View};
use crate::model::{Call, Row, Rows};
use std::time::Instant;

pub use crate::page::Navigation;

pub type Line = crate::page::Line<Action>;

/// Split a selected name at cell boundaries, keeping every grapheme and space. Only the
/// first line shares its room with the size and day.
pub(crate) fn name_lines(name: &str, first: usize, rest: usize) -> Vec<&str> {
    use unicode_segmentation::UnicodeSegmentation;
    let mut lines = Vec::new();
    let (mut start, mut used, mut room) = (0, 0, first);
    for (i, g) in name.grapheme_indices(true) {
        let width = crate::scrub::cells(g);
        if used + width > room && i > start {
            lines.push(&name[start..i]);
            (start, used, room) = (i, 0, rest);
        }
        used += width;
    }
    lines.push(&name[start..]);
    lines
}

/// What a batch does to each file, and the words of it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Verb {
    Copy,
    Move,
    Trash,
    /// Trashed files back where they were (#a4-trash-select).
    Restore,
    /// Trashed files deleted for good, after one question for all of them (#a4-trash-select).
    Purge,
    /// The batch's undo: every step taken back, newest first.
    PutBack,
}

impl Verb {
    pub fn doing(self) -> &'static str {
        match self {
            Verb::Copy => "copying",
            Verb::Move => "moving",
            Verb::Trash => "trashing",
            Verb::Restore => "restoring",
            Verb::Purge => "deleting",
            Verb::PutBack => "undoing",
        }
    }
    fn result(self, ok: usize, total: usize) -> String {
        use spark_theme::lang::{fill, tr, trn};
        let n = ok as u64;
        if total == 0 {
            return tr(match self {
                Verb::Copy => "nothing copied",
                Verb::Move => "nothing moved",
                Verb::Trash => "nothing trashed",
                Verb::Restore => "nothing restored",
                Verb::Purge => "nothing deleted for good",
                Verb::PutBack => "nothing undone",
            });
        }
        if ok < total {
            // The first count controls agreement. Fill the total after choosing the plural.
            let msg = match self {
                Verb::Copy => "%d of %d copied",
                Verb::Move => "%d of %d moved",
                Verb::Trash => "%d of %d trashed",
                Verb::Restore => "%d of %d restored",
                Verb::Purge => "%d of %d deleted for good",
                Verb::PutBack => "%d of %d undone",
            };
            return fill(&trn(n, msg, msg), &[&total.to_string()]);
        }
        match self {
            Verb::Copy => trn(n, "%d file copied", "%d files copied"),
            Verb::Move => trn(n, "%d file moved", "%d files moved"),
            Verb::Trash => trn(n, "%d file trashed", "%d files trashed"),
            Verb::Restore => trn(n, "%d file restored", "%d files restored"),
            Verb::Purge => trn(n, "%d file deleted for good", "%d files deleted for good"),
            Verb::PutBack => trn(n, "%d undone", "%d undone"),
        }
    }
    /// The provider's tool a row's steps hold for it.
    pub fn tool(self) -> &'static str {
        match self {
            Verb::Copy => "files_copy",
            Verb::Move => "files_move",
            Verb::Trash => "files_trash",
            Verb::Restore => "files_restore",
            Verb::Purge => "files_purge",
            Verb::PutBack => "",
        }
    }
}

/// A choice on the conflict page.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Answer {
    Skip,
    Keep,
    Replace,
}

/// One file of a copy or a move: its step, its name and size, and the answer where its name is in the
/// destination already.
#[derive(Clone, Debug, PartialEq)]
pub struct Transfer {
    /// None for a row that has no step for the verb: refused by name, never run.
    pub step: Option<Step>,
    pub name: String,
    pub conflict: bool,
    pub answer: Option<Answer>,
    pub refused: Option<String>,
}

/// The conflicts of a copy or a move, asked one by one before it starts.
#[derive(Clone, Debug, PartialEq)]
pub struct Conflicts {
    pub verb: Verb,
    pub dest_title: String,
    pub items: Vec<Transfer>,
    /// The conflict being asked: an index into items.
    pub at: usize,
}

impl Conflicts {
    /// The conflicts not answered yet, the one asked included.
    pub fn remaining(&self) -> usize {
        self.items.iter().filter(|t| t.conflict && t.answer.is_none()).count()
    }
    pub fn current(&self) -> Option<&Transfer> {
        self.items.get(self.at)
    }
}

/// The actions page: of one row, of the folder alone (`..`, the summary row), or of the checked set.
#[derive(Clone, Debug, PartialEq)]
pub struct Actions {
    pub notes: bool,
    pub row: Option<Row>,
    pub checked: Vec<Row>,
    /// The folder's own actions: the summary row's steps, and the rows of the "this folder" group.
    pub folder: Vec<Call>,
    pub title: String,
}

/// A form typed in the prompt: the step waiting for its name.
#[derive(Clone, Debug, PartialEq)]
pub struct Form {
    pub step: Step,
    pub field: String,
    /// The action's words: the header and the title.
    pub words: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub enum Page {
    #[default]
    List,
    Actions(Box<Actions>),
    Conflict(Box<Conflicts>),
    Form(Box<Form>),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Action {
    /// A folder's children: opened in the active pane.
    Open(String),
    /// A provider's step of the row, run as a pick: a preview step opens the preview.
    Step(Call),
    /// A step that asks for a name: the form.
    Ask(Call, String),
    /// The lit row in the view.
    View,
    Check(String),
    CheckAll,
    UncheckAll,
    /// The lit row's path, or the selected rows', one a line.
    CopyPath,
    /// The second pane closes.
    ClosePane,
    NewNote,
    /// The second pane opens beside the first, as its key opens it.
    OpenPane,
    /// Copy, move or trash: the lit row to the other pane, or the selected set.
    Transfer(Verb),
    /// The lit row, or the selected set, in one zip: beside them, or in the other pane (v0.194).
    Compress,
    /// The conflict page's choice, for this file or for all.
    Answer(Answer, bool),
    /// The lit file picked, while a pick waits: what Enter on it does.
    Pick,
}

impl Action {
    /// Whether it goes to a page: the folder, the view, the folders to pick from. The rest act where they stand.
    pub fn opens_page(&self) -> bool {
        match self {
            Action::Open(_) | Action::View => true,
            Action::Step(c) => crate::app::App::step_opens(c),
            _ => false,
        }
    }
}

/// The passive pane while two stand: what the active pane would be, kept aside.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Pane {
    pub uri: String,
    pub rows: Option<Rows>,
    pub sel: usize,
    pub scroll: usize,
    pub in_list: bool,
    pub checks: Vec<String>,
    pub came_from: Vec<View>,
}

impl Pane {
    pub fn title(&self) -> String {
        self.rows.as_ref().map(|r| r.title.clone()).unwrap_or_default()
    }
    /// Its folder's path: None for the trash, a search, or rows not read yet.
    pub fn here(&self) -> Option<String> {
        self.rows.as_ref().and_then(|r| r.here.clone())
    }
}

/// What a file shows, beside the list with its details (the layout in pixels): the provider's page of it, asked
/// for once it is lit. None while it is on its way.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Peek {
    pub uri: String,
    pub page: Option<crate::preview::Page>,
}

/// Which side the other pane stands on.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Side {
    Left,
    Right,
}

/// A batch under way: one step a file through the queue, tracked here for the march and the receipt.
#[derive(Clone, Debug, PartialEq)]
pub struct Batch {
    pub verb: Verb,
    pub dest_title: Option<String>,
    pub total: usize,
    /// The calls still to run or running: the call and the file's name.
    pub steps: Vec<(Call, String)>,
    pub done: Vec<(String, Result<(), String>)>,
    pub skipped: usize,
    pub stopped: usize,
    pub stopping: bool,
    /// When the step under way began: the march shows once the wait is felt.
    pub since: Instant,
    pub current: Option<String>,
    pub undos: Vec<Step>,
    /// A purge's one question answered yes: its steps after the first ask nothing more (#a4-trash-select).
    pub approved: bool,
}

impl Batch {
    pub fn new(verb: Verb, dest_title: Option<String>, steps: Vec<(Call, String)>, skipped: usize) -> Batch {
        Batch {
            verb,
            dest_title,
            total: steps.len(),
            steps,
            done: vec![],
            skipped,
            stopped: 0,
            stopping: false,
            since: Instant::now(),
            current: None,
            undos: vec![],
            approved: false,
        }
    }
    /// Whether a step is one of this batch's.
    pub fn owns(&self, call: &Call) -> bool {
        self.steps.iter().any(|(c, _)| c == call)
    }
    pub fn ok(&self) -> usize {
        self.done.iter().filter(|(_, r)| r.is_ok()).count()
    }
    /// The step under way, counted: "copying photo-0412.jpg . 2 of 5"; "stopping after photo-0412.jpg . 2 of 5"
    /// once Esc or the x asked the batch to stop.
    pub fn march(&self) -> String {
        use spark_theme::lang::{fill, tr};
        let name = self.current.as_deref().unwrap_or_default();
        let doing = tr(if self.stopping { "stopping after" } else { self.verb.doing() });
        let count = fill(&tr("%s of %s"), &[&(self.done.len() + 1).to_string(), &self.total.to_string()]);
        format!("{doing} {name}{}{count}", crate::ui::SEP)
    }
    /// The one receipt for the whole, with the real counts.
    pub fn receipt(&self) -> String {
        use spark_theme::lang::{tr, trf, trn};
        let ok = self.ok();
        // The total excludes skips. When both skips and refusals occur, count each outcome
        // directly so all three fit beside Undo before the path or the reason can be cut.
        let mut s = match self.verb {
            Verb::Copy if self.skipped > 0 && ok < self.total => trn(ok as u64, "%d copied", "%d copied"),
            Verb::Move if self.skipped > 0 && ok < self.total => trn(ok as u64, "%d moved", "%d moved"),
            _ => self.verb.result(ok, self.total),
        };
        if self.skipped > 0 {
            s.push_str(if self.total == 0 { ": " } else { ", " });
            s.push_str(&trn(self.skipped as u64, "%d skipped", "%d skipped"));
        }
        let prefix = format!("{}: ", tr("files"));
        // the first reason or two, the provider's label dropped: "notes.md already exists"
        let refused: Vec<&str> = self
            .done
            .iter()
            .filter_map(|(_, r)| r.as_ref().err())
            .map(|e| e.strip_prefix(&prefix).or_else(|| e.strip_prefix("files: ")).unwrap_or(e))
            .collect();
        if !refused.is_empty() {
            let why: Vec<&str> = refused.iter().take(2).copied().collect();
            let count = trn(refused.len() as u64, "%d refused", "%d refused");
            s.push_str(&format!(", {}: {}", count, why.join("; ")));
        }
        if self.stopped > 0 {
            s.push_str(&format!(", {}", trn(self.stopped as u64, "%d not: stopped", "%d not: stopped")));
        }
        if self.total > 0 {
            if let (Some(t), Verb::Copy | Verb::Move) = (&self.dest_title, self.verb) {
                s.push_str(if ok == self.total && self.skipped == 0 { " " } else { crate::ui::SEP });
                s.push_str(&trf("to %s", t));
            }
        }
        if self.verb == Verb::Purge && ok > 0 {
            s.push_str(&format!("; {}", spark_theme::lang::tr("this can't be undone")));
        }
        s
    }

    /// A batch purge's one question (#a4-trash-select): the count, up to three names then how many more, and that it
    /// cannot be undone: "Delete 5 for good?", "a.txt, b.pdf, c.zip and 2 more. this can't be undone".
    pub fn question(&self) -> (String, String) {
        let n = self.steps.len();
        let names: Vec<&str> = self.steps.iter().take(3).map(|(_, name)| name.as_str()).collect();
        let more = n.saturating_sub(names.len());
        let listed = if more > 0 {
            format!("{} {}", names.join(", "), spark_theme::lang::tr("and %d more").replace("%d", &more.to_string()))
        } else {
            names.join(", ")
        };
        (
            spark_theme::lang::tr("Delete %d for good?").replace("%d", &n.to_string()),
            format!("{}. {}", listed, spark_theme::lang::tr("this can't be undone")),
        )
    }
}

/// Where a folder read lands: the active pane's rows, or the other pane's.
#[derive(Clone, Debug, PartialEq)]
pub enum Landing {
    Active(String),
    Other(String),
}

pub struct State {
    pub page: Page,
    stack: Vec<(Page, Navigation)>,
    /// The active pane's checks: the rows' ids, for the folder at checks_uri.
    pub checks: Vec<String>,
    pub checks_uri: String,
    /// The other pane while two stand, and the side it is on.
    pub other: Option<Pane>,
    parked: Option<Pane>,
    checked_at: Option<std::time::Instant>,
    directories: std::collections::HashMap<String, std::time::SystemTime>,
    probes: std::collections::HashMap<String, std::thread::JoinHandle<Option<std::time::SystemTime>>>,
    pub other_side: Side,
    pub batch: Option<Batch>,
    /// A batch's undo past the first step (App::undo): newest first.
    pub undo_more: Vec<Step>,
    /// The folder reads on their way: the provider, the request, and where the rows land.
    pub folder_reads: Vec<(usize, u64, Landing)>,
    /// A copy or a move of several files waiting for the folder the picker lands in (one pane).
    pub pending: Option<(Verb, Vec<Transfer>)>,
    /// The details stand beside the list (the layout in pixels): of the lit file, following it.
    pub pane: bool,
    /// What the file the details are of shows, and the request for it on its way: the provider, the request.
    pub peek: Option<Peek>,
    pub peek_asked: Option<(usize, u64, String)>,
}

impl Default for State {
    fn default() -> Self {
        Self {
            page: Page::List,
            stack: vec![],
            checks: vec![],
            checks_uri: String::new(),
            other: None,
            parked: None,
            checked_at: None,
            directories: Default::default(),
            probes: Default::default(),
            other_side: Side::Right,
            batch: None,
            undo_more: vec![],
            folder_reads: vec![],
            pending: None,
            pane: false,
            peek: None,
            peek_asked: None,
        }
    }
}

impl State {
    /// Consume the last completed sample and start the next one. An error
    /// preserves the previous timestamp so recovery can still trigger a read.
    fn directory_changed(&mut self, path: &str) -> bool {
        if self.probes.get(path).is_some_and(|task| !task.is_finished()) {
            return false;
        }
        let sample = self.probes.remove(path).and_then(|task| task.join().ok().flatten());
        if self.probes.len() < 2 {
            let dir = path.to_owned();
            if let Ok(task) = std::thread::Builder::new().spawn(move || std::fs::metadata(dir).and_then(|m| m.modified()).ok()) {
                self.probes.insert(path.to_owned(), task);
            }
        }
        // Without a listing timestamp, refresh once on the first successful
        // sample to cover mutations between enumeration and that sample.
        sample.is_some_and(|time| self.directories.insert(path.to_owned(), time) != Some(time))
    }

    pub fn form(&self) -> bool {
        matches!(self.page, Page::Form(_))
    }
    /// Where the list stood when a form opened: the form keeps it on screen as it was.
    pub fn form_nav(&self) -> Option<&Navigation> {
        self.stack.last().filter(|_| self.form()).map(|(_, nav)| nav)
    }
    pub fn has_back(&self) -> bool {
        !self.stack.is_empty()
    }
    pub fn navigate(&mut self, page: Page, nav: Navigation) {
        self.stack.push((self.page.clone(), nav));
        self.page = page;
    }
    pub fn back(&mut self) -> Option<Navigation> {
        self.stack.pop().map(|(page, nav)| {
            self.page = page;
            nav
        })
    }
    /// The list's place while a page stands over it.
    pub fn list_nav(&self) -> Option<&Navigation> {
        self.stack.first().map(|(_, nav)| nav)
    }
    /// The list's lit row behind the pages, moved to where it stands now.
    pub fn list_lit(&mut self, selected: usize) {
        if let Some((_, nav)) = self.stack.first_mut() {
            nav.selected = selected;
        }
    }
    /// Back to the list, whatever pages stand: the list's own navigation.
    pub fn back_to_list(&mut self) -> Option<Navigation> {
        let mut last = None;
        while let Some(nav) = self.back() {
            last = Some(nav);
        }
        last
    }
    pub fn checked(&self, id: &str) -> bool {
        self.checks.iter().any(|c| c == id)
    }
    /// The checks go: another folder opened, an operation ended, Esc.
    pub fn clear_checks(&mut self) {
        self.checks.clear();
    }
}

/// A row of your home's recent files: two panes draw none.
pub fn is_recent(row: &Row) -> bool {
    row.group.as_deref() == Some("recent")
}

/// What a file is, in a word, by its name's ending: the provider's own kinds (src/preview.sh, FILES_KINDS), an
/// office file by what it is, and the archives. Nothing for an ending it does not know: the row then says the
/// size and the date alone.
pub fn kind_word(name: &str) -> &'static str {
    let Some((stem, ext)) = name.rsplit_once('.') else { return "" };
    if stem.is_empty() {
        return "";
    }
    match ext.to_ascii_lowercase().as_str() {
        "md" | "markdown" => "markdown",
        "json" => "JSON",
        "sh" | "bash" | "zsh" | "fish" | "py" | "rb" | "pl" | "lua" | "js" | "mjs" | "cjs" | "ts" | "tsx" | "jsx" | "c" | "h" | "cc" | "cpp" | "hpp" | "cs"
        | "java" | "kt" | "go" | "rs" | "swift" | "sql" | "html" | "htm" | "css" | "scss" | "xml" | "yaml" | "yml" | "toml" | "ini" | "cfg" | "conf"
        | "env" | "diff" | "patch" => "code",
        "txt" | "text" | "log" | "csv" | "tsv" | "jsonl" | "ndjson" | "rst" | "org" | "tex" | "srt" | "vtt" => "text",
        "png" | "jpg" | "jpeg" | "webp" | "gif" | "svg" | "bmp" | "tif" | "tiff" => "picture",
        "pdf" => "PDF",
        "mp3" | "wav" | "flac" | "ogg" | "oga" | "opus" | "m4a" | "aac" | "aif" | "aiff" | "aifc" | "ac3" | "eac3" | "dts" | "caf" | "mka" | "wv" => "sound",
        "mp4" | "m4v" | "mov" | "webm" | "mkv" | "avi" | "mpg" | "mpeg" | "mts" | "m2ts" | "wmv" | "ogv" | "mxf" | "3gp" => "video",
        "docx" | "odt" => "document",
        "pptx" | "odp" => "slides",
        "xlsx" | "ods" => "spreadsheet",
        "zip" | "tar" | "gz" | "tgz" | "xz" | "bz2" | "zst" | "7z" | "rar" => "archive",
        _ => "",
    }
}

/// The row that is the folder's own: its summary, which opens the folder's actions.
pub fn is_summary(row: &Row) -> bool {
    row.tool.is_none() && row.children.is_none() && (row.id == "files:here" || row.id == "files:total")
}

/// The row that opens the folder above.
pub fn is_up(row: &Row) -> bool {
    row.id == "files:up" || row.text == ".."
}

/// A row a check can stand on: a file (a page of its own, or the open step), a folder (children and steps) or a file
/// in the trash (#a4-trash-select); not `..`, the summary row, a drive, a next-page row.
pub fn checkable(row: &Row) -> bool {
    let file = row.page.is_some() || row.tool.as_ref().is_some_and(|t| t.name == "files_open");
    let folder = row.children.is_some() && !row.more.is_empty();
    !is_up(row) && !is_summary(row) && (file || folder || trashed(row))
}

/// A file in the trash: its step brings it back.
pub fn trashed(row: &Row) -> bool {
    row.tool.as_ref().is_some_and(|t| t.name == "files_restore")
}

/// The path a row names: a file's or a folder's, the folder's own on its summary row; `..`, a drive and a trashed file
/// name none.
pub fn path_of(row: &Row) -> Option<String> {
    if is_up(row) || row.tool.as_ref().is_some_and(|t| t.name == "files_restore") {
        return None;
    }
    row.tool
        .iter()
        .chain(row.more.iter())
        .find_map(|c| c.arguments.get("path").and_then(serde_json::Value::as_str))
        .map(str::to_string)
}

/// The folder's summary as a pane under 40 cells writes it: `this folder . 1 folder . 3 files . 4.5 MB` reads
/// `4 items . 4.5 MB`, the provider's own counts added up, its size kept. None for words that hold no count.
pub fn short_summary(text: &str) -> Option<String> {
    let sep = crate::ui::SEP;
    let (mut items, mut size, mut counted) = (0u64, None, false);
    for part in text.split(sep).skip(1) {
        if part == "empty" || part == spark_theme::lang::tr("empty") {
            counted = true;
        } else if bytes(part).is_some() {
            size = Some(part);
        } else {
            let n: String = part.split_whitespace().next()?.chars().filter(|c| *c != ',').collect();
            items += n.parse::<u64>().ok()?;
            counted = true;
        }
    }
    if !counted {
        return None;
    }
    let count = spark_theme::lang::trn(items, "%s item", "%s items");
    Some(size.map_or(count.clone(), |z| format!("{}{}{}", count, sep, z)))
}

/// The orders a folder is sorted in (v0.169): the provider keeps each folder's, the same order again reversing it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SortBy {
    Name,
    Kind,
    Date,
    Size,
}

impl SortBy {
    /// The provider's word for it.
    pub fn word(self) -> &'static str {
        match self {
            SortBy::Name => "name",
            SortBy::Kind => "kind",
            SortBy::Date => "date",
            SortBy::Size => "size",
        }
    }

    /// The order a folder's state says it is in ("newest first"), and the one a click on it takes next: name, date,
    /// size, kind, then name again.
    pub fn after(state: &str) -> SortBy {
        let s = state.to_lowercase();
        if s.contains("newest") || s.contains("oldest") {
            SortBy::Size
        } else if s.contains("largest") || s.contains("smallest") {
            SortBy::Kind
        } else if s.contains("by kind") || s.contains(&spark_theme::lang::tr("by kind").to_lowercase()) {
            SortBy::Name
        } else {
            SortBy::Date
        }
    }
}

/// A row of the folder's own: a file or a folder in it, never a recent file, a drive, the trash, `..`, the
/// next page or the summary. The names a copy or a move may run into are these rows' alone.
pub fn in_folder(row: &Row) -> bool {
    !matches!(row.group.as_deref(), Some("recent") | Some("drives"))
        && !matches!(
            row.id.as_str(),
            "files:trash" | "files:recent" | "files:up" | "files:more" | "files:here" | "files:total"
        )
        && !is_up(row)
        && (row.tool.is_some() || row.children.is_some())
}

/// A row's size in bytes, from its size column; a folder's count is no size.
pub fn row_size(row: &Row) -> u64 {
    let col = match &row.wide {
        Some(w) if w.len() >= 2 => w.get(1),
        _ => row.columns.first(),
    };
    col.and_then(|c| bytes(c)).unwrap_or(0)
}

/// The row's own folder, where it carries one (a recent file, a file found).
pub fn place_of(row: &Row) -> Option<String> {
    let col = match &row.wide {
        Some(w) if w.len() >= 4 => w.get(3),
        _ => row.columns.get(2),
    };
    col.filter(|c| !c.is_empty()).cloned()
}

/// The folder's own actions: the summary row's steps, then the tools of the rows under "this folder".
pub fn folder_actions(rows: &Rows) -> Vec<Call> {
    let mut v: Vec<Call> = vec![];
    for r in &rows.rows {
        if is_summary(r) {
            v.extend(r.more.iter().cloned());
        }
    }
    for r in rows.rows.iter().filter(|r| r.group.as_deref() == Some(&spark_theme::lang::tr("this folder"))) {
        if let Some(t) = &r.tool {
            if !v.iter().any(|c| c.name == t.name) {
                v.push(t.clone());
            }
        }
    }
    v
}

/// A size column as bytes: "2 KB", "4.8 MB", "3 B", "14.2 GB free"; a count is none.
pub fn bytes(col: &str) -> Option<u64> {
    let mut it = col.split_whitespace();
    let n: f64 = it.next()?.replace(',', ".").parse().ok()?; // a decimal comma in a language that writes one
    let unit = match it.next()? {
        "B" => 1.0,
        "KB" => 1024.0,
        "MB" => 1024.0 * 1024.0,
        "GB" => 1024.0 * 1024.0 * 1024.0,
        _ => return None,
    };
    Some((n * unit).round() as u64)
}

/// Bytes in the provider's own words: 14 KB, 2.1 MB.
pub fn size_words(n: u64) -> String {
    let n = n as f64;
    if n < 1024.0 {
        format!("{} B", n as u64)
    } else if n < 1024.0 * 1024.0 {
        format!("{} KB", (n / 1024.0) as u64)
    } else if n < 1024.0 * 1024.0 * 1024.0 {
        spark_theme::lang::num(&format!("{:.1} MB", n / 1024.0 / 1024.0))
    } else {
        spark_theme::lang::num(&format!("{:.1} GB", n / 1024.0 / 1024.0 / 1024.0))
    }
}

/// A path's last part: the file's name.
pub fn name_of(path: &str) -> String {
    path.trim_end_matches('/').rsplit('/').next().unwrap_or(path).to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn blocked_directory_samples_are_neither_waited_on_nor_duplicated() {
        let mut state = State::default();
        let (release, gate) = std::sync::mpsc::channel();
        let blocked = std::thread::spawn(move || {
            gate.recv_timeout(std::time::Duration::from_secs(5)).ok();
            None
        });
        let id = blocked.thread().id();
        state.probes.insert("slow".into(), blocked);
        assert!(!state.directory_changed("slow"));
        assert_eq!(state.probes["slow"].thread().id(), id);
        assert!(!state.directory_changed("."));
        assert!(!state.directory_changed("another"));
        assert!(state.probes.contains_key("."));
        assert!(!state.probes.contains_key("another"));
        release.send(()).unwrap();
    }

    #[test]
    fn sizes_read_and_write_in_the_providers_words() {
        assert_eq!(bytes("2 KB"), Some(2048));
        assert_eq!(bytes("3 B"), Some(3));
        assert_eq!(bytes("12 items"), None);
        assert_eq!(bytes("14.2 GB free"), Some((14.2 * 1024.0 * 1024.0 * 1024.0_f64).round() as u64));
        assert_eq!(size_words(3), "3 B");
        assert_eq!(size_words(2048), "2 KB");
        assert_eq!(size_words(bytes("4.8 MB").unwrap() + bytes("120 KB").unwrap()), "4.9 MB");
    }

    #[test]
    fn a_short_summary_adds_the_counts_up_and_keeps_the_size() {
        let dot = crate::ui::SEP;
        let said = |parts: &[&str]| short_summary(&parts.join(dot));
        assert_eq!(
            said(&["this folder", "1 folder", "3 files", "4.5 MB"]).as_deref(),
            Some("4 items \u{b7} 4.5 MB")
        );
        assert_eq!(said(&["this folder", "1 file", "12 B"]).as_deref(), Some("1 item \u{b7} 12 B"));
        assert_eq!(said(&["this folder", "2 folders"]).as_deref(), Some("2 items"));
        assert_eq!(said(&["this folder", "1,204 files", "2.1 GB"]).as_deref(), Some("1204 items \u{b7} 2.1 GB"));
        assert_eq!(said(&["this folder", "empty"]).as_deref(), Some("0 items"));
        assert_eq!(said(&["the trash", "3 items", "2.1 MB"]).as_deref(), Some("3 items \u{b7} 2.1 MB"));
        assert_eq!(short_summary("find notes"), None, "words with no count stay as they are");
    }
}
