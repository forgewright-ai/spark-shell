//! The path line's names (#a6-home-redesign, R7): what the line says, apart from where it is drawn. Today it is fed
//! from the page's titles; arc 1's second half feeds it from the page tree (crate::pages).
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
    let mut trail = of_titles(app, place, sub, holds, crumbs);
    trail.names.remove(0);
    trail
}

/// The trail from home through the place's title and its subtitle; a viewed file's folder and name, a folder's
/// folders, or a screen's modes in their place. `holds`: the subtitle is what the place holds now, no level.
fn of_titles(app: &App, place: String, sub: String, holds: bool, crumbs: Option<Vec<(String, Option<Target>)>>) -> Trail {
    let mut names = vec![(spark_theme::lang::tr("home"), Some(Target::Home))];
    // the view of a file: its folder, then the file's own name, which is where you are
    let viewed = (app.view == View::Preview)
        .then(|| app.preview.as_ref().map(|pv| pv.row().text.clone()))
        .flatten()
        .filter(|n| !n.trim().is_empty());
    let folders = viewed.is_none() && crumbs.is_some();
    if let Some(file) = &viewed {
        names.push((place, Some(Target::Back)));
        if !sub.trim().is_empty() {
            names.push((sub, Some(Target::Back)));
        }
        names.push((file.clone(), None));
    } else if let Some(folders) = crumbs {
        names.extend(folders);
    } else if let Some(screen) = crate::appearance::modes_of(app) {
        names.push((place, Some(Target::BackBy(2))));
        names.push((screen, Some(Target::Back)));
        names.push((sub, None));
    } else if sub.trim().is_empty() {
        names.push((place, None));
    } else {
        names.push((place, (!holds).then_some(Target::Back)));
        names.push((sub, None));
    }
    Trail {
        names,
        viewed: viewed.is_some(),
        folders,
    }
}
