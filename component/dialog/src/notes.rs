//! Notes (#a5-notes-on-files): the notes page is files' own view of the notes folder, with a floor. The notes provider
//! makes the folder and names it; files lists it, with its rows, keys, steps, receipts and undo. This module keeps the
//! floor: no `..` at the notes folder, none of the three rows that leave it, the location line from it, and F7, a new
//! note in the folder on screen.
use crate::app::{App, Step, View, Who};
use crate::files::is_up;
use crate::model::{Call, Rows};
use serde_json::Value;

/// The notes provider's read that makes the notes folder when it is missing and names it: the notes page opens on it.
pub const FOLDER: &str = "spark-shell://notes/rows/folder";

/// The rows that leave the floor: the system file manager, reveal, and a folder opened in an app.
fn leaves(call: &Call, folder: bool) -> bool {
    call.name == "files_browse" || call.name == "files_reveal" || (folder && call.name == "files_app")
}

/// PATH under FLOOR: the part after it, "" for the floor itself; None when PATH is not in it.
pub fn under<'a>(path: &'a str, floor: &str) -> Option<&'a str> {
    let rest = path.strip_prefix(floor)?;
    if rest.is_empty() {
        return Some("");
    }
    rest.strip_prefix('/')
}

/// A folder's rows as the notes page lists them: files' own, but `..` at the floor and the rows that leave it.
pub fn floored(rows: &mut Rows, floor: &str) {
    let Some(here) = rows.here.clone() else { return };
    if under(&here, floor).is_none() {
        return;
    }
    if here == floor {
        rows.rows.retain(|r| !is_up(r));
    }
    for r in rows.rows.iter_mut() {
        let folder = r.children.is_some();
        if r.tool.as_ref().is_some_and(|c| leaves(c, folder)) {
            r.tool = None;
        }
        r.more.retain(|c| !leaves(c, folder));
    }
}

impl App {
    /// The notes provider named the notes folder: files' view of it stands in the page's place, with its floor.
    pub(crate) fn notes_arrive(&mut self, idx: usize) {
        if self.view != View::Folder(idx, FOLDER.to_string()) || self.providers[idx].label != "notes" {
            return;
        }
        let here = self.folder.as_ref().and_then(|(_, _, rows)| rows.here.clone());
        let (Some(here), Some(f)) = (here, self.files()) else { return };
        if !self.providers[f].ready {
            return;
        }
        let uri = format!("spark-shell://files/rows/{}", crate::search::b64(&here));
        self.notes_floor = Some(here);
        self.view = View::Folder(f, uri.clone());
        self.files_on_view();
        self.read_folder(f, &uri);
    }

    /// The folder on screen, when it is the notes folder or one in it.
    pub fn notes_here(&self) -> Option<String> {
        let floor = self.notes_floor.as_deref()?;
        self.files_pane_view()?;
        let here = self.folder.as_ref()?.2.here.clone()?;
        under(&here, floor).is_some().then_some(here)
    }

    /// The floor goes with the page: home, a place, a section, apps or what a search found shows; help and a preview
    /// come back to it.
    pub(crate) fn notes_leave(&mut self, to: &View) {
        if matches!(to, View::Home | View::Dest(_) | View::Section(_) | View::Apps | View::Found(..)) {
            self.notes_floor = None;
        }
    }

    /// F7 on the notes page: a new note in the folder on screen, named by the date and time, open in the editor.
    pub(crate) fn notes_new_here(&mut self, here: String) {
        let Some(p) = self.providers.iter().position(|x| x.label == "notes" && x.dead.is_none()) else {
            return self.refuse(&spark_theme::lang::tr("notes is not running"));
        };
        let mut arguments = serde_json::Map::new();
        arguments.insert("folder".into(), Value::String(here));
        let call = Call {
            name: "notes_new".into(),
            arguments,
            ask: vec![],
            said: None,
            pick: None,
            value: None,
            children: None,
            key: None,
        };
        self.run(Step {
            contract: None,
            prov: p,
            call,
            who: Who::Person,
            line: spark_theme::lang::tr("new note"),
            typed: true,
        });
    }
}
