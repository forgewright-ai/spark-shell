//! The path line's names (#a6-home-redesign, R7): what the line says, apart from where it is drawn: the page tree's
//! parent and page (crate::pages), or a page of files' own folders.
use super::Target;
use crate::app::{App, View};

/// The names on the path line, each with where a click on it goes.
pub(super) struct Trail {
    pub names: Vec<(String, Option<Target>)>,
    /// The last name is a viewed file's: it is cut in its middle, so its type stays.
    pub viewed: bool,
    /// The names past the place are folders: a path too long for the line loses its middle.
    pub folders: bool,
}

/// The path line's names: the page's parent and itself, from the tree (line 032); a page of files its folders,
/// from the place down (line 041).
pub(super) fn of(app: &App, place: String, sub: String, holds: bool, crumbs: Option<Vec<(String, Option<Target>)>>) -> Trail {
    if let Some(path) = app.path() {
        return Trail {
            names: vec![(path.parent, Some(Target::Up)), (path.here, None)],
            viewed: app.view == View::Preview,
            folders: false,
        };
    }
    // a page of files: its folders from the place down; a page that stands alone over the list, the place and what
    // it is (line 041)
    let names = match crumbs {
        Some(folders) => folders,
        None if sub.trim().is_empty() => vec![(place, None)],
        None => vec![(place, (!holds).then_some(Target::Back)), (sub, None)],
    };
    Trail {
        folders: names.len() > 1,
        names,
        viewed: false,
    }
}
