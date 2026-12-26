//! Full screen's columns (#a6-home-redesign, lines 126 to 133). The window is one column. From TWO_MIN wide, two: the
//! page whole, then the lit control's options in a shaded pane under its name and where it stands ("bar", a dot, "top"), or
//! the lit row's next level, or its sentence. From THREE_MIN, files' full screen (rule B 10): the parent's list in the
//! shaded left pane, this page lit in it; the page's name large over its sentence and its controls in the middle; the
//! lit control's options in the shaded right pane. Each control is drawn as the window draws it, once; the columns only
//! place lists. Theme, the gallery, the wallpaper picker and the calendar keep their own bodies (line 135).

use super::frame::{self, Act, Frame};
use super::{list, page_in, place_in, rows_of, settings_in, Area, Geo, Kind, ListSpec, Metrics, Pen, Row, Shape, Target, K, SETTINGS_SHAPE};
use crate::app::{App, Item, Mode, View};
use crate::draw::Size;

/// Two columns begin at this width (line 128, the founder's 1200).
const TWO_MIN: f64 = 1200.0;
/// Three columns begin at this width: the parent's list at its narrowest, a page of 640 and a next level of 520
/// (line 128 leaves it to the builder; cyan reads it).
const THREE_MIN: f64 = 1600.0;
/// The page's column: 600 of rows and its margins on the turned screen, up to 720 on a wide one (f-tall, f-wide).
const PAGE_MIN: f64 = 640.0;
const PAGE_MAX: f64 = 720.0;
/// The parent's column at its widest (f-wide).
const PARENT_MAX: f64 = 520.0;

/// The width of the page's column when no parent stands before it: files' list beside its panel too.
pub(super) fn page_width(m: &Metrics) -> f64 {
    m.px(PAGE_MIN)
}

/// How many columns a window this wide holds.
pub(super) fn count(m: &Metrics, w: f64) -> usize {
    if w >= m.px(THREE_MIN) {
        3
    } else if w >= m.px(TWO_MIN) {
        2
    } else {
        1
    }
}

/// Whether the page shown takes the columns: settings, a section's page and a place's, but a question, a color
/// being picked, a row's steps beside it, and the theme's own views and the calendar, which keep their bodies.
pub(super) fn takes(app: &App, k: Kind, _n: usize) -> bool {
    if matches!(app.mode, Mode::Confirm(_)) || app.picker.is_some() || app.steps_beside() || app.motion.is_some() {
        return false;
    }
    // the theme's pages are the frame as built (group five): only the poster pages (the gallery, a work, its wallpaper)
    // and the wallpaper list under its picture keep their own body
    let theme = crate::appearance::gallery(&app.view) || crate::appearance::wallpaper(app).is_some();
    match k {
        Kind::Settings | Kind::Place => true,
        Kind::Page => !theme,
        _ => false,
    }
}

/// The lit control's options, when it is a pick: its name, the words of the one in use, and the options as actions,
/// each a click away, the one in use checked. A look does not open (rule B 4): its pane is its name and sentence.
fn lit_options(app: &App) -> Option<(String, String, Vec<Act>)> {
    let n = app.shown_pick()?;
    let it = app.picks().get(n)?.clone();
    let row = app.row_ref(&it)?;
    // the theme's own pages list a look's values and an amount's in the pane too, a check on the one in use (group
    // five: fonts and icons, interface): each value a click away, as a pick's
    let theme = matches!(&app.view, View::Folder(_, uri) if uri.starts_with("spark-shell://theme/rows/"));
    if let Some(st) = row
        .step
        .as_ref()
        .filter(|st| theme && !row.muted && matches!(st.kind, crate::model::StepKind::Look(_) | crate::model::StepKind::Amount))
    {
        let opts: Vec<Act> = st
            .values
            .iter()
            .enumerate()
            .map(|(k, v)| Act::Do {
                words: v.shown.clone(),
                key: String::new(),
                value: String::new(),
                on: k == st.at,
                target: Some(Target::Option(n, k)),
            })
            .collect();
        return Some((row.text.clone(), st.value().to_string(), opts));
    }
    // a muted pick lists nothing: its pane says its name and its reason, as a look's says its name and sentence
    if row.muted
        || crate::row_kind::of(row) != crate::row_kind::RowKind::Choice
        // a look of sizes lists them, as a pick (group six: home dialog's text size); any other look does not open
        || row.step.as_ref().is_none_or(|s| matches!(s.kind, crate::model::StepKind::Look(l) if l != crate::model::Look::Size))
    {
        return None;
    }
    let opts = frame::options(app, &it, n);
    let on = opts.iter().find_map(|a| match a {
        Act::Do { words, on: true, .. } => Some(words.clone()),
        _ => None,
    })?;
    // the sound page's two devices are named by their groups, as the list they open is (output . device)
    let name = app.prov_of(&it).and_then(|p| app.merged_pick_name(p, row)).unwrap_or_else(|| row.text.clone());
    Some((name, on, opts))
}

/// The name and the words of the lit row of a level: the page's title and its sentence.
fn title(app: &App, pen: &Pen, level: &crate::levels::Level) -> Option<(String, String)> {
    // the light is a row's pick, as parent_list draws it
    let shape = if level.settings { SETTINGS_SHAPE } else { Shape::PLACE };
    let rows = rows_of(app, pen, &level.items, shape, pen.m.px(600.0));
    // help's keys say what the count is of under their title: "58 shortcuts", never a bare number (group six)
    let keys = level
        .lit
        .and_then(|n| level.items.iter().filter(|it| app.pickable_item(it)).nth(n))
        .is_some_and(|it| matches!(it, crate::app::Item::HelpPart(k) if k == "keys"));
    rows.into_iter().find(|r| r.pick.is_some() && r.pick == level.lit).and_then(|r| match r.k {
        K::One { name, words, .. } | K::App(name, words, ..) | K::Dest(name, words, _) => Some((name, words)),
        K::Link(name, count) if keys => Some((name, spark_theme::lang::trf("%s shortcuts", &count))),
        K::Link(name, count) => Some((name, count)),
        _ => None,
    })
}

/// The page's own name and sentence, as the path line names it and its row says it where it stands (rule B 10): never
/// found by its row in the parent's list, where about, undo and the battery stand on no row.
fn own_title(app: &App, pen: &Pen, level: Option<&crate::levels::Level>) -> (String, String) {
    use crate::pages::PageId;
    let name = app.path().map_or_else(|| app.title(), |p| p.here);
    let what = match &app.view {
        View::Section(p) => match PageId::of_section(&app.providers[*p].label) {
            Some(PageId::Setting(i)) => crate::ui::setting_words(app, crate::app::SETTINGS[i].0, crate::app::SETTINGS[i].2),
            Some(PageId::Under(_)) => app.below_words(*p),
            _ => app
                .dest_of(*p)
                .filter(|d| crate::app::DESTS[*d].sections.first() == Some(&app.providers[*p].label.as_str()))
                .map(|d| dest_words(app, d))
                .unwrap_or_default(),
        },
        View::Dest(d) => dest_words(app, *d),
        View::Folder(..) => app
            .own_setting()
            .map(|i| crate::ui::setting_words(app, crate::app::SETTINGS[i].0, crate::app::SETTINGS[i].2))
            .unwrap_or_default(),
        _ => String::new(),
    };
    if !what.is_empty() {
        return (name, what);
    }
    // a page a pick opens (the minimized windows'): what its row says it is set to, as the row says it
    let picked = level
        .and_then(|l| l.lit.and_then(|n| l.items.iter().filter(|it| app.pickable_item(it)).nth(n)))
        .and_then(|it| app.row_ref(it))
        .filter(|r| r.choice && matches!(app.view, View::Folder(..)))
        .map(|r| r.columns.join(crate::ui::SEP));
    if let Some(words) = picked.filter(|w| !w.is_empty()) {
        return (name, words);
    }
    // a page of the dialog's own (spark's): its row's words, where its row says its name
    let found = level
        .and_then(|l| title(app, pen, l))
        .filter(|t| t.0 == name)
        .map(|t| t.1)
        .filter(|w| !w.is_empty());
    // else what the page's rows say it is set to: colors says the palette in use (group five)
    let state = || match (&app.view, &app.folder) {
        (View::Folder(_, uri), Some((_, u, rows))) if u == uri => rows.state.clone().unwrap_or_default(),
        _ => String::new(),
    };
    (name, found.unwrap_or_else(state))
}

/// A place's words, as its row on home says them.
fn dest_words(app: &App, d: usize) -> String {
    app.dest_state(d).unwrap_or_else(|| spark_theme::lang::tr(crate::app::DESTS[d].purpose))
}

/// Whether a page at `n` columns stands where it stood beside its parent's list: at two, a page with no level under any
/// row and no control's options lit, opened from a page of columns, keeps that list first and only the light moves
/// (cyan, v0.231: the page jumped left and the right half stood empty). Its lit row's sentence is then the foot's, as
/// in the window.
pub(super) fn in_place(app: &App, n: usize, items: &[Item]) -> bool {
    n == 2
        && app.panel().is_none()
        && lit_options(app).is_none()
        && app.came_from.last().is_some_and(|v| *v != View::Home)
        && app.parent_level().is_some()
        && !items.iter().any(|it| app.next_level(it).is_some())
        // nor one whose items have actions of their own beside Enter's: a device's disconnect and forget show in the pane, as a wi-fi
        // network's and a printer's do (the UI/UX manager, 2026-12-25)
        && !items.iter().any(|it| app.row_ref(it).is_some_and(|r| r.tool.is_some() && r.step.is_none() && r.switch.is_none() && !r.more.is_empty()))
}

/// The columns drawn, when the window is wide enough and the page takes them; false leaves the page to its body.
pub(super) fn draw(app: &App, pen: &mut Pen, g: &Geo, items: &[Item], k: Kind) -> bool {
    let m = *pen.m;
    let n = count(&m, g.w);
    if n < 2 || !takes(app, k, n) {
        return false;
    }
    if n == 3 {
        // every page, its parent's list at hand or not (rule B 10: the firewall stood on a flat ground)
        wide(app, pen, g, items, k, app.parent_level().as_ref());
        return true;
    }
    let in_place = in_place(app, n, items);
    let parent = if in_place { app.parent_level() } else { None };
    let (left, page_w) = match &parent {
        Some(_) if in_place => (m.px(PAGE_MIN), g.w - m.px(PAGE_MIN)),
        Some(_) => (
            (g.w * 0.27).min(m.px(PARENT_MAX)).round(),
            (g.w * 0.375).clamp(m.px(PAGE_MIN), m.px(PAGE_MAX)).round(),
        ),
        None => (0.0, m.px(PAGE_MIN)),
    };
    let column = |from: f64, to: f64| Area {
        left: from + g.inset,
        right: to - g.inset,
        top: g.top,
        bottom: g.bottom,
        from,
        to,
    };
    // the page first: its list is the window's own, the one its keys, clicks and scrolling are for
    let page = column(left, left + page_w);
    match k {
        Kind::Settings => settings_in(app, pen, page, items),
        Kind::Place => place_in(app, pen, page, items, format!("place\u{1f}{:?}\u{1f}{}", app.view, app.input)),
        _ => page_in(app, pen, page, items, false),
    }
    if let Some(level) = parent {
        if in_place {
            // the list as it stood, its rule beside it
            pen.fill(left, g.top + m.px(8.0), 1.0, g.bottom - g.top - m.px(16.0), pen.t.lit);
        } else {
            pen.fill(0.0, g.top, left, g.foot - g.top, pen.t.panel);
        }
        parent_list(app, pen, column(0.0, left), &level);
        if in_place {
            return true;
        }
    }
    let next = column(left + page_w, g.w);
    if app.panel().is_some() {
        // F9's panel is the third column (line 134): it covers nothing of the page
        let at = super::panel::column(pen, next);
        super::panel::draw_at(app, pen, g, at);
        return true;
    }
    if let Some((name, on, opts)) = lit_options(app) {
        // the lit control's pane: shaded, under a rule in the accent, its name, where it stands, its sentence, its
        // options
        pen.fill(next.from, g.top, g.w - next.from, g.foot - g.top, pen.t.panel);
        pen.fill(next.from, g.top, 1.0, g.foot - g.top, pen.t.accent);
        let page = app.parent_level().and_then(|l| title(app, pen, &l)).map(|t| t.0);
        let at = page.map_or(on.clone(), |p| format!("{p} \u{b7} {on}"));
        let head = pick_head(app, pen, next, &name, Some(&at));
        options_pane(app, pen, next, head, opts, &format!("columns\u{1f}options\u{1f}{:?}", app.view));
        return true;
    }
    // one shaded pane under the accent's rule, whatever row is lit (rule B 10)
    pen.fill(next.from, g.top, g.w - next.from, g.foot - g.top, pen.t.panel);
    pen.fill(next.from, g.top, 1.0, g.foot - g.top, pen.t.accent);
    next_level(app, pen, next, k, items);
    true
}

/// Three columns as files' full screen draws them (rule B 10): its panes and grounds, the parent's list in the left one,
/// the page's name and sentence large over its controls in the middle, the lit control's options in the right one, else
/// the lit row's next level, else F9's panel.
fn wide(app: &App, pen: &mut Pen, g: &Geo, items: &[Item], k: Kind, level: Option<&crate::levels::Level>) {
    let m = *pen.m;
    let f = Frame::new(pen, g);
    let (name, what) = own_title(app, pen, level);
    let look = frame::Look {
        name,
        what,
        ..Default::default()
    };
    let key = format!("columns\u{1f}wide\u{1f}{:?}", app.view);
    // the page's list first: it is the window's own, the one its keys, clicks and scrolling are for; its controls under
    // the name, the lit row's ground from pane to pane
    let page = Area {
        // the names under the page's name
        left: f.page.left + m.px(frame::STILL.pad) - m.px(Shape::PAGE.pad),
        top: (f.page.top + frame::head_h(&m, &look)).min(f.page.bottom),
        ..f.page
    };
    match k {
        Kind::Settings => settings_in(app, pen, page, items),
        Kind::Place => place_in(app, pen, page, items, format!("place\u{1f}{:?}\u{1f}{}", app.view, app.input)),
        _ => page_in(app, pen, page, items, false),
    }
    if let Some(level) = level {
        parent_list(app, pen, f.list, level);
    }
    frame::page(pen, &f, &look, &key);
    if app.panel().is_some() {
        let at = super::panel::column(pen, f.acts);
        super::panel::draw_at(app, pen, g, at);
        return;
    }
    let next = Area {
        left: f.acts.left - m.px(Shape::PAGE.pad),
        ..f.acts
    };
    if let Some((name, _, opts)) = lit_options(app) {
        let head = pick_head(app, pen, next, &name, None);
        options_pane(app, pen, next, head, opts, &key);
        return;
    }
    next_level(app, pen, next, k, items);
}

/// The parent's list, still: it shows where the page stands, and the page's own keys and clicks stay the page's.
pub(super) fn parent_list(app: &App, pen: &mut Pen, area: Area, level: &crate::levels::Level) {
    let m = *pen.m;
    let shape = if level.settings { SETTINGS_SHAPE } else { Shape::PLACE };
    let rows = rows_of(app, pen, &level.items, shape, area.right - area.left - m.px(36.0));
    let mark = pen.hits.len();
    let column = pen.column;
    if level.settings {
        pen.column = Some(super::settings_column(&m, &rows));
    }
    // one light: the page's row holds the keys, so this one keeps a quiet ground
    pen.quiet = true;
    list(
        pen,
        &rows,
        ListSpec {
            area,
            lit: level.lit,
            shape,
            scroll: 0,
            key: format!("columns\u{1f}parent\u{1f}{:?}", app.view),
        },
    );
    pen.column = column;
    pen.hits.truncate(mark);
}

/// The lit row's next level, still, when its rows are at hand (line 126). Else the row itself: its name, its sentence,
/// what its page holds, then its own steps, a click away (line 134); a setting's options and the key bar's keys are not
/// repeated here, nor its tool's description (lines 130, 131).
fn next_level(app: &App, pen: &mut Pen, area: Area, k: Kind, items: &[Item]) {
    let m = *pen.m;
    let Some(n) = app.shown_pick() else { return };
    let Some(it) = app.picks().get(n).cloned() else { return };
    let mark = pen.hits.len();
    let room = area.right - area.left - m.px(36.0);
    let level = app.next_level(&it);
    let (rows, acts) = match &level {
        Some(items) => (rows_of(app, pen, items, Shape::PAGE, room), vec![]),
        None => about(app, pen, &it, area, k, items),
    };
    // one value stop a page (line 066), as the level's own page has it: a row with no options says its words at the
    // options' column
    if level.is_some() {
        pen.column = Some(m.px(Shape::PAGE.pad) + super::layout::value_stop(&m));
    }
    let key = format!("columns\u{1f}next\u{1f}{:?}", app.view);
    let used = list(
        pen,
        &rows,
        ListSpec {
            area,
            lit: None,
            shape: Shape::PAGE.still(),
            scroll: 0,
            key: key.clone(),
        },
    );
    // a level under the row opens with it, a click anywhere on it; beside the settings' list a setting's option is a
    // click away there too (v0.161), as option_at sets it. No other row of it takes a click: its picks are not the page's
    let options: Vec<super::Hit> = pen
        .hits
        .split_off(mark)
        .into_iter()
        .filter(|h| matches!(h.target, super::Target::Option(..)) && app.view == View::Dest(crate::app::SETTINGS_DEST))
        .collect();
    if level.is_some() {
        pen.hit(area.from, area.top, area.to - area.from, area.bottom - area.top, super::Target::Pick(n));
        pen.hits.extend(options);
    }
    acts_under(app, pen, area, &rows, used, acts, &key);
}

/// Actions under rows a list drew in `area`, `used` of their height scrolled away.
fn acts_under(app: &App, pen: &mut Pen, area: Area, rows: &[Row], used: f64, acts: Vec<Act>, key: &str) {
    if acts.is_empty() {
        return;
    }
    let m = *pen.m;
    let h: f64 = rows.iter().map(|r| r.h).sum::<f64>() - used;
    let below = Area {
        top: (area.top + h + m.px(24.0)).min(area.bottom),
        ..area
    };
    let f = Frame {
        list: below,
        page: below,
        acts: below,
    };
    frame::acts(app, pen, &f, acts, key);
}

/// A pick's pane over its options, as every row's pane starts (rule B 10): its name small in the accent, where it
/// stands where the page is not beside it ("bar", a dot, "top"), and its sentence.
fn pick_head(app: &App, pen: &Pen, area: Area, name: &str, at: Option<&str>) -> Vec<Row> {
    let m = *pen.m;
    let mut rows = vec![Row {
        h: m.px(36.0),
        pick: None,
        k: K::Head(name.to_string(), None),
    }];
    if let Some(at) = at {
        rows.push(Row {
            h: m.px(22.0),
            pick: None,
            k: K::Words(at.to_string(), Size::Small, true, false),
        });
    }
    let room = area.right - area.left - m.px(36.0);
    // the one reader of a row's line is App::selected_line (arc 2); a page lit nowhere yet says the lit row's own line
    let line = if app.in_list {
        app.selected_line()
    } else {
        app.shown_pick()
            .and_then(|n| app.picks().get(n).and_then(|it| app.row_ref(it)).and_then(|r| r.line.clone()))
    };
    if let Some(said) = line.as_deref().map(str::trim).filter(|l| !l.is_empty()) {
        let cols = (room / m.cw).floor().max(10.0) as usize;
        rows.extend(sentence(&m, super::layout::value_lines(said, cols)));
    }
    rows
}

/// A sentence wrapped in a pane: its lines 24 apart, as a wrapped name's are, in the room one row takes and 24 more
/// a line after the first.
fn sentence(m: &Metrics, lines: Vec<String>) -> Vec<Row> {
    let (line, air) = (m.px(24.0), ((m.row() - m.px(24.0)) / 2.0).max(0.0));
    let gap = |h: f64| Row { h, pick: None, k: K::Gap(h) };
    let mut rows = vec![gap(air)];
    rows.extend(lines.into_iter().map(|l| Row {
        h: line,
        pick: None,
        k: K::Words(l, Size::Main, false, false),
    }));
    rows.push(gap(air));
    rows
}

/// A pick's pane: its head, still, then its options to the pane's foot, a click away.
fn options_pane(app: &App, pen: &mut Pen, area: Area, rows: Vec<Row>, opts: Vec<Act>, key: &str) {
    let m = *pen.m;
    let mark = pen.hits.len();
    let used = list(
        pen,
        &rows,
        ListSpec {
            area,
            lit: None,
            shape: Shape::PAGE.still(),
            scroll: 0,
            key: format!("{key}\u{1f}head"),
        },
    );
    pen.hits.truncate(mark);
    let h: f64 = rows.iter().map(|r| r.h).sum::<f64>() - used;
    let below = Area {
        top: (area.top + h + m.px(24.0)).min(area.bottom),
        ..area
    };
    frame::options_list(app, pen, below, opts, key);
}

/// What full screen says of a row with no level under it: its name, small in the accent; its sentence; what its page
/// holds; and its own steps as actions, where it is no setting's control.
fn about(app: &App, pen: &Pen, it: &Item, area: Area, k: Kind, items: &[Item]) -> (Vec<Row>, Vec<Act>) {
    let m = *pen.m;
    let room = area.right - area.left - m.px(36.0);
    let f = Frame {
        list: area,
        page: area,
        acts: area,
    };
    // a model of the model pick's list: its name, its size, memory and score on one line, then choose
    if let Item::Model(i) = it {
        let Some((name, state)) = app.models.get(*i) else { return (vec![], vec![]) };
        let mut rows = vec![Row {
            h: m.px(36.0),
            pick: None,
            k: K::Head(name.clone(), None),
        }];
        if let Some(line) = app.model_line(name) {
            rows.extend(sentence(&m, crate::ui::wrap(&line, (room / m.cw).floor().max(10.0) as usize)));
        }
        let acts = if state == "-" {
            vec![]
        } else {
            vec![Act::Do {
                words: spark_theme::lang::trc("hint", "choose"),
                key: app.cfg.keys.label(crate::app::HintKey::Enter).to_string(),
                value: String::new(),
                on: false,
                target: Some(super::Target::Key(crate::app::HintKey::Enter)),
            }]
        };
        return (rows, acts);
    }
    let row = app.prov_of(it).zip(app.row_ref(it));
    let look = match row {
        // a key of help is said whole on its row: no pane repeats it (group six, built)
        _ if matches!(it, crate::app::Item::Key(..)) => return (vec![], vec![]),
        _ if k == Kind::Place => frame::place(app, pen, &f, items),
        Some((p, r)) => frame::row(app, pen, p, r, room),
        None => return (vec![], vec![]),
    };
    let mut rows = vec![Row {
        h: m.px(36.0),
        pick: None,
        k: K::Head(look.name.clone(), None),
    }];
    // the one reader of a row's line is App::selected_line (arc 2); a page lit nowhere yet says its first row's own line
    let line = if app.in_list {
        app.selected_line()
    } else {
        row.and_then(|(_, r)| r.line.clone())
    };
    // a line that says only what the row says (a window's "foot . stat") is not said twice (group five)
    let echo = row.map(|(_, r)| {
        std::iter::once(r.text.as_str())
            .chain(r.columns.iter().map(String::as_str))
            .collect::<Vec<_>>()
            .join(crate::ui::SEP)
    });
    let said = line.as_deref().map(str::trim).filter(|l| !l.is_empty() && echo.as_deref() != Some(*l));
    let cols = (room / m.cw).floor().max(10.0) as usize;
    if let Some(said) = said {
        rows.extend(sentence(&m, super::layout::value_lines(said, cols)));
    }
    let does = row.map(|(p, r)| frame::does(app, p, r)).unwrap_or_default();
    if !look.what.is_empty() && Some(look.what.as_str()) != said && !model_words(&look.what, &does) {
        rows.extend(frame::prose(&m, &look.what, room, true));
    }
    if !look.facts.is_empty() {
        rows.push(Row {
            h: m.px(72.0),
            pick: None,
            k: K::Facts(look.facts.clone()),
        });
    }
    rows.extend(without(look.body, &does));
    // a control's pane has no actions; a pick whose list is a page of its own (the gallery) opens it, so it keeps its
    // open line as every row that opens a page has
    let control = row.is_some_and(|(_, r)| match crate::row_kind::of(r) {
        crate::row_kind::RowKind::Choice => r.step.is_some() || r.children.is_none(),
        kind => matches!(
            kind,
            crate::row_kind::RowKind::Switch | crate::row_kind::RowKind::Amount | crate::row_kind::RowKind::Text
        ),
    });
    let acts = if control { vec![] } else { look.acts };
    if rows.len() == 1 && acts.is_empty() {
        return (vec![], vec![]); // a name alone says nothing the page does not
    }
    (rows, acts)
}

/// A page's rows without its tool's description: the words written for the model are never full screen's sentence
/// (lines 131, 157). The description whole goes, and each line that is one of its sentences; the page's own lines stay,
/// whatever words they share with it.
fn without(body: Vec<Row>, does: &str) -> Vec<Row> {
    let words: Vec<&str> = body
        .iter()
        .filter_map(|b| match &b.k {
            K::Words(w, ..) => Some(w.as_str()),
            _ => None,
        })
        .collect();
    let whole = !does.trim().is_empty() && flat(&words.join(" ")) == flat(does);
    // a paragraph wrapped over lines goes whole when its sentences are the description's: a narrow column wraps them
    let mut out: Vec<Row> = vec![];
    let mut run: Vec<Row> = vec![];
    let flush = |run: &mut Vec<Row>, out: &mut Vec<Row>| {
        let text: Vec<&str> = run
            .iter()
            .filter_map(|b| match &b.k {
                K::Words(w, ..) => Some(w.as_str()),
                _ => None,
            })
            .collect();
        let text = text.join(" ");
        let theirs = whole || (!text.trim().is_empty() && text.split(". ").all(|s| model_words(s, does)));
        if !theirs {
            out.append(run);
        }
        run.clear();
    };
    for b in body {
        if matches!(b.k, K::Words(..)) {
            run.push(b);
        } else {
            flush(&mut run, &mut out);
            out.push(b);
        }
    }
    flush(&mut run, &mut out);
    out
}

/// Whether words are one of the sentences of the tool's description, whatever the case and the spaces.
fn model_words(words: &str, does: &str) -> bool {
    let w = flat(words);
    let w = w.trim_end_matches('.');
    !w.is_empty() && flat(does).split('.').any(|sentence| sentence.trim() == w)
}

/// Words with one space between them, in lower case.
fn flat(t: &str) -> String {
    t.split_whitespace().collect::<Vec<_>>().join(" ").to_lowercase()
}
