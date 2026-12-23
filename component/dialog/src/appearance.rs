use crate::app::{App, Item, View};
use crate::model::{Row, Rows};

pub(crate) const GALLERY: &str = "spark-shell://theme/rows/gallery";
pub(crate) const PALETTES: &str = "spark-shell://theme/rows/palette/";
pub(crate) const EXPORTS: &str = "spark-shell://theme/rows/exports/";
pub(crate) fn device(view: &View) -> bool {
    matches!(view, View::Folder(_, uri) if uri.starts_with("spark-shell://theme/rows/device"))
}
pub(crate) const COLORS: &str = "spark-shell://theme/rows/colors";
const LISTS: &str = "spark-shell://theme/rows/";

pub(crate) fn gallery(view: &View) -> bool {
    matches!(view, View::Folder(_, uri) if uri == GALLERY || uri.strip_prefix(GALLERY).is_some_and(|tail| tail.starts_with('/')))
}

pub(crate) const WALLPAPERS: &str = "spark-shell://theme/rows/wallpapers";

/// The wallpaper list's row whose picture stands over the list (v0.172): the row lit, else the one in use. A row
/// with no picture of its own (a picture to pick, a color to name) leaves the one in use standing.
pub(crate) fn wallpaper(app: &App) -> Option<&Row> {
    let View::Folder(_, uri) = &app.view else { return None };
    if uri != WALLPAPERS || !app.query().is_empty() {
        return None;
    }
    let rows = &app.folder.as_ref().filter(|(_, u, _)| u == uri)?.2.rows;
    let shown = |r: &&Row| r.preview.is_some() || !r.chip.is_empty();
    let lit = match app.picks().get(app.sel).filter(|_| app.in_list) {
        Some(Item::Folder(i)) => rows.get(*i).filter(shown),
        _ => None,
    };
    lit.or_else(|| rows.iter().find(|r| r.sign == "check" && shown(r)))
        .or_else(|| rows.iter().find(shown))
}

/// A work's compositions: each row a picture to look at, never applied.
pub(crate) fn compositions(uri: &str) -> bool {
    uri.strip_prefix(GALLERY)
        .is_some_and(|tail| tail.len() > "/art".len() && tail.ends_with("/art"))
}

/// A folder whose lit row is the poster: the gallery, a collection, a work's compositions.
fn browsing(uri: &str) -> bool {
    uri == GALLERY || uri.strip_prefix(GALLERY).is_some_and(|tail| tail.starts_with("/collection/")) || compositions(uri)
}

/// Every list of the theme's is a page in the new type: its settings, the palette and its exports, the colors, the
/// screens, your themes and the pickers (v0.165.1; the lists v0.165 added were drawn in the grid).
pub(crate) fn section(view: &View) -> bool {
    matches!(view, View::Folder(_, uri) if uri.starts_with(LISTS))
}

/// A screen's own page, and the lists under it: its resolutions (v0.167).
const SCREENS: &str = "spark-shell://display/rows/";
pub(crate) fn screen(view: &View) -> bool {
    matches!(view, View::Folder(_, uri) if uri.starts_with(SCREENS))
}

/// The display section, and a screen's pages: their groups are named small, as a theme list's are.
pub(crate) fn display(app: &App) -> bool {
    screen(&app.view) || matches!(&app.view, View::Section(p) if app.providers.get(*p).is_some_and(|x| x.label == "display"))
}

/// The screen a list of resolutions is of, as the list says it: the place above it.
pub(crate) fn modes_of(app: &App) -> Option<String> {
    let View::Folder(_, uri) = &app.view else { return None };
    if !uri.starts_with(SCREENS) || !uri.ends_with("/modes") || app.came_from.len() < 2 {
        return None;
    }
    let rows = &app.folder.as_ref().filter(|(_, u, _)| u == uri)?.2;
    rows.state.clone().filter(|s| !s.trim().is_empty())
}

/// A folder whose poster is the lit row: the poster says the row's line under its name, so the status line says
/// nothing of it, and the poster stands still as the row lit changes.
/// A work's own page too (v0.172): its poster says its kind, the line of its first row, whichever row is lit.
pub(crate) fn poster_lit(app: &App) -> bool {
    gallery(&app.view) && candidate(app).is_some_and(|(_, r)| matches!(&app.view, View::Folder(_, uri) if browsing(uri)) || r.line.is_some())
}

pub(crate) fn terminal_palette(app: &App) -> Option<(usize, String)> {
    let (p, row) = candidate(app)?;
    if row.id.starts_with("theme:room:") {
        return None; // a collection poster is not a single palette
    }
    let page = row.page.as_ref()?.strip_prefix("spark-shell://theme/preview/")?;
    let name = page.split('/').next().filter(|n| !n.is_empty())?; // a composition's page names its work first
    Some((p, format!("{PALETTES}{name}")))
}

/// A list keeps its geometry while its selection moves. F3 still inspects
/// the focused candidate even when automatic previews are disabled.
pub(crate) fn poster(app: &App) -> Option<(usize, &Row)> {
    if matches!(&app.view, View::Section(_)) || matches!(&app.view, View::Folder(_,uri) if browsing(uri) && !compositions(uri)) {
        return None;
    }
    candidate(app)
}

pub(crate) fn candidate(app: &App) -> Option<(usize, &Row)> {
    match &app.view {
        View::Section(p) if app.providers[*p].label == "theme" && app.input.is_empty() => {
            let Item::Row(_, index) = *app.picks().get(app.sel)? else { return None };
            app.providers[*p]
                .rows
                .rows
                .get(index)
                .filter(|r| r.id == "theme:gallery:open" && r.page.is_some())
                .map(|r| (*p, r))
        }
        View::Folder(p, uri) if gallery(&app.view) => {
            let rows = &app.folder.as_ref().filter(|(_, u, _)| u == uri)?.2.rows;
            if browsing(uri) {
                let id = match app.picks().get(app.sel)? {
                    Item::Folder(i) => *i,
                    _ => return None,
                };
                rows.get(id).filter(|r| r.page.is_some()).map(|r| (*p, r))
            } else {
                rows.first().filter(|r| r.id.starts_with("theme:apply:") && r.page.is_some()).map(|r| (*p, r))
            }
        }
        _ => None,
    }
}

pub(crate) fn overview(p: usize, source: &Rows, out: &mut Vec<Item>) -> bool {
    let index = |id: &str| source.rows.iter().position(|row| row.id == id);
    let Some(browse) = index("theme:gallery:open") else { return false };
    out.push(Item::Row(p, browse));
    if source.rows.iter().any(|r| r.id.starts_with("theme:settings:")) {
        out.extend(
            source
                .rows
                .iter()
                .enumerate()
                .filter(|(_, r)| r.id.starts_with("theme:settings:"))
                .map(|(i, _)| Item::Row(p, i)),
        );
        return true;
    }
    let groups: &[(&str, &[&str])] = &[
        (
            &spark_theme::lang::tr("wallpaper and motion"),
            &["theme:wallpaper", "theme:row:wallpaper-motion", "theme:row:dialog-motion"],
        ),
        ("fonts and icons", &["theme:row:font", "theme:row:text-size", "theme:row:icon-set"]),
        ("interface", &["theme:row:transparency", "theme:row:pointer"]),
        (&spark_theme::lang::tr("manage themes"), &["theme:save", "theme:picture", "theme:none"]),
    ];
    for (group, ids) in groups {
        let mut rows = ids.iter().filter_map(|id| index(id)).peekable();
        if rows.peek().is_some() {
            out.push(Item::Blank);
            out.push(Item::Heading((*group).into()));
            out.extend(rows.map(|i| Item::Row(p, i)));
        }
    }
    true
}
