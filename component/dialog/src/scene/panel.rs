//! The actions panel drawn (#a6-home-redesign, lines 104, 105 and 113): 320 px on the right of the window, over the
//! list's values, from the path line's rule to the keys'. The list under it keeps its width, so no name moves. It leads
//! with a name and one line of facts, then each action with its key as a chip; the lit one wears the lit band. A
//! provider's row and a file are its two kinds of thing: one model, the Sheet, and one drawing.
use super::frame::{self, Act};
use super::{file_facts, file_shown, list, rows_of, Area, Geo, ListSpec, Pen, Row, Shape, Target};
use crate::app::{App, HintKey, Item};
use crate::draw::Size;
use crate::files;

/// The panel's width, and where its words start inside it, in the sheets' pixels.
const WIDTH: f64 = 320.0;
const IN: f64 = 51.0;
/// The name's and the facts' baselines under the panel's top, and where the actions start.
const NAME: f64 = 26.0;
const FACTS: f64 = 46.0;
const ACTIONS: f64 = 60.0;
/// What the row shows starts this far under the panel's top.
const BOX: f64 = 0.0;

/// "preview" or "hide" and View's chip, ending at `right` on the line of `base`: View shows what the row shows on
/// top of the panel, and hides it again (line 110). -> its width, and a tap on it is View.
fn preview_chip(app: &App, pen: &mut Pen, right: f64, base: f64, shown: bool) -> f64 {
    let m = *pen.m;
    let key = app.cfg.keys.label(HintKey::View);
    let words = spark_theme::lang::trc("hint", if shown { "hide" } else { "preview" });
    let (pad, h) = (m.px(8.0), m.px(21.0));
    let kw = pen.width(key, Size::Small) + 2.0 * pad;
    let top = (base - m.px(15.0)).round();
    let x = right - kw;
    let ground = pen.t.panel;
    pen.chip(x, top, kw, h, ground);
    let ink = pen.t.ink;
    pen.text(x + pad, base, key, Size::Small, ink, false);
    let muted = pen.t.muted;
    let ww = pen.width(&words, Size::Small);
    pen.text(x - m.px(10.0) - ww, base, &words, Size::Small, muted, false);
    let w = right - (x - m.px(10.0) - ww);
    pen.touch(x - m.px(10.0) - ww, top, w, h, Target::Key(HintKey::View));
    w
}

/// What the panel shows: what its row shows when View asks (`shown`; `shows` where the row has it to show), a name,
/// one line of facts, and the actions' rows, the one lit; `key` names its list.
struct Sheet {
    shows: bool,
    shown: Option<Row>,
    name: String,
    facts: String,
    actions: Vec<Row>,
    shape: Shape,
    lit: Option<usize>,
    key: String,
}

/// Where the panel stands: its ground's left and right edges, and its words' left and right.
pub(super) struct Place {
    left: f64,
    end: f64,
    x: f64,
    right: f64,
}

/// Over the window's right side, 320 wide.
fn place(pen: &Pen, g: &Geo) -> Place {
    let m = *pen.m;
    let left = (g.w - m.px(WIDTH)).round();
    Place {
        left,
        end: g.w,
        x: left + m.px(IN),
        right: g.w - g.inset,
    }
}

/// In full screen, a column of its own beside the list, which it covers nothing of (line 134).
pub(super) fn column(pen: &Pen, area: Area) -> Place {
    Place {
        left: area.from,
        end: area.to,
        x: area.from + pen.m.px(IN),
        right: area.right,
    }
}

/// The panel of the lit provider's row, while it stands: its steps, a click on one doing it.
pub(super) fn draw(app: &App, pen: &mut Pen, g: &Geo) {
    let at = place(pen, g);
    draw_at(app, pen, g, at);
}

/// The panel of the lit provider's row, at its place.
pub(super) fn draw_at(app: &App, pen: &mut Pen, g: &Geo, at: Place) {
    let Some(panel) = app.panel() else { return };
    let m = *pen.m;
    let look = frame::place_row(app, pen, panel.prov, &panel.row, at.right - at.x);
    let facts = if look.what.is_empty() {
        look.facts.iter().map(|(_, v)| v.as_str()).collect::<Vec<_>>().join(crate::ui::SEP)
    } else {
        look.what.clone()
    };
    let shows = app.page_shows(&panel.row);
    let shown = (shows && app.panel_shows).then(|| file_shown(app, &m, &panel.row, at.right - at.x, g.foot - g.top));
    let own = panel.row.tool.is_some();
    // the page's other keys after the row's actions, each its words and its chip (line 103)
    let keys = (panel.first().len()..panel.len()).filter_map(|i| panel.key_at(i).map(|(words, chip, key)| (i, words, chip, key)));
    let keys: Vec<Row> = keys
        .map(|(i, words, chip, key)| {
            let act = Act::Do {
                words,
                key: chip,
                value: String::new(),
                on: false,
                target: Some(Target::Key(key)),
            };
            let (mut row, _) = frame::act_row(app, &m, act, false);
            row.pick = Some(i);
            row
        })
        .collect();
    // the row's actions in the panel's order: the first ones, the page's keys, then a removal apart, a gap before it
    let last = panel.keys.len() + panel.first().len();
    let action = |i: usize, (k, c): (usize, &crate::model::Call)| {
        let key = if k == 0 && own {
            app.cfg.keys.label(HintKey::Enter).to_string()
        } else {
            frame::step_key(app, c)
        };
        let act = Act::Do {
            words: app.step_words(c),
            key,
            value: String::new(),
            on: false,
            target: Some(Target::Act(k)),
        };
        let (mut row, _) = frame::act_row(app, &m, act, false);
        row.pick = Some(i);
        row
    };
    let removals: Vec<Row> = panel.last().into_iter().enumerate().map(|(j, a)| action(last + j, a)).collect();
    let mut actions: Vec<Row> = panel.first().into_iter().enumerate().map(|(i, a)| action(i, a)).collect();
    actions.extend(keys);
    if !removals.is_empty() {
        actions.push(super::Row {
            h: m.px(12.0),
            pick: None,
            k: super::K::Gap(m.px(12.0)),
        });
        actions.extend(removals);
    }
    let mark = sheet(
        app,
        pen,
        g,
        at,
        Sheet {
            shows,
            shown,
            name: look.name,
            facts,
            actions,
            shape: frame::STILL,
            lit: Some(panel.lit),
            key: format!("panel\u{1f}{}", panel.row.id),
        },
    );
    // a click on an action is its step's, by its place among the row's steps; on a key of the page's, that key
    for h in pen.hits[mark..].iter_mut() {
        if let Target::Pick(i) = h.target {
            h.target = match panel.key_at(i) {
                Some((.., key)) => Target::Key(key),
                None => Target::Act(panel.act_at(i).map_or(i, |(k, _)| k)),
            };
        }
    }
}

/// The panel of a file, a folder or a selected set: files' own page of actions, `items` its lines, lit as the page is.
pub(super) fn files(app: &App, pen: &mut Pen, g: &Geo, at: Option<Place>, about: &files::Actions, items: &[Item]) {
    let m = *pen.m;
    let at = at.unwrap_or_else(|| place(pen, g));
    let shape = Shape::DETAILS;
    let actions = rows_of(app, pen, items, shape, at.right - at.x);
    let facts = file_facts(app, &m, about, at.right - at.x);
    let row = about.row.as_ref().filter(|r| r.page.is_some() && about.checked.is_empty());
    let shown = row.filter(|_| app.panel_shows).map(|r| file_shown(app, &m, r, at.right - at.x, g.foot - g.top));
    sheet(
        app,
        pen,
        g,
        at,
        Sheet {
            shows: row.is_some(),
            shown,
            name: about.title.clone(),
            facts: facts.into_iter().map(|(_, v)| v).collect::<Vec<_>>().join(crate::ui::SEP),
            actions,
            shape,
            lit: app.in_list.then_some(app.sel),
            key: format!("panel\u{1f}files\u{1f}{}", about.title),
        },
    );
}

/// The panel of an app, over the list of apps it was opened from: the app's details page, its name and facts at the
/// head, every row of it that acts an action (line 113). `items` are the details page's lines, lit as the page is.
pub(super) fn app(app: &App, pen: &mut Pen, g: &Geo, items: &[Item]) {
    use crate::apps::{Action, Page};
    let m = *pen.m;
    let Some(id) = app.apps.subject().map(str::to_string) else { return };
    // the list under it, as it stood, the app's row lit and the keys not on it
    let root = app.apps.root().map_or(Page::List, |(p, _)| p.clone());
    let under: Vec<Item> = app.apps.lines_of(&root, app.col_w(), app.query(), 0).into_iter().map(Item::Apps).collect();
    let shape = Shape { two: true, ..Shape::LIST };
    let whole = Area {
        left: g.inset,
        right: g.w - g.inset,
        top: g.top,
        bottom: g.bottom,
        from: 0.0,
        to: g.w,
    };
    let rows = rows_of(app, pen, &under, shape, whole.right - whole.left - m.px(36.0));
    let lit = under
        .iter()
        .filter(|it| app.pickable_item(it))
        .position(|it| matches!(it, Item::Apps(l) if l.action == Some(Action::Launch(id.clone()))));
    // the list under is a picture of where you were: its rows take no click, the panel's do
    let mark = pen.hits.len();
    list(
        pen,
        &rows,
        ListSpec {
            area: whole,
            lit,
            shape,
            scroll: 0,
            key: format!("apps\u{1f}{:?}", root),
        },
    );
    pen.hits.truncate(mark);
    let at = place(pen, g);
    let acts: Vec<Item> = items.iter().filter(|it| app.pickable_item(it)).cloned().collect();
    let actions = rows_of(app, pen, &acts, Shape::DETAILS, at.right - at.x);
    let facts = app.apps.details.get(&id).map_or(String::new(), |d| {
        ["version", "installed"]
            .iter()
            .filter_map(|k| d[*k].as_str().filter(|v| !v.is_empty()))
            .collect::<Vec<_>>()
            .join(crate::ui::SEP)
    });
    let name = app.apps.entry(&id).map_or(id.clone(), |e| e.name.to_lowercase());
    sheet(
        app,
        pen,
        g,
        at,
        Sheet {
            shows: false,
            shown: None,
            name,
            facts,
            actions,
            shape: Shape::DETAILS,
            lit: app.in_list.then_some(app.sel),
            key: format!("panel\u{1f}apps\u{1f}{id}"),
        },
    );
}

/// The panel drawn: its ground and its edge, the name and the facts, then the actions. -> where its actions' hits
/// start, for the caller to aim them.
fn sheet(app: &App, pen: &mut Pen, g: &Geo, at: Place, s: Sheet) -> usize {
    let m = *pen.m;
    let (top, bottom) = (g.top, g.foot);
    let edge = m.px(2.0).round();
    pen.fill(at.left, top, at.end - at.left, bottom - top, pen.t.panel);
    pen.fill(at.left, top, edge, bottom - top, pen.t.accent);
    // a press on the panel's air is the panel's, never the row hidden under it
    pen.hit(at.left, top, at.end - at.left, bottom - top, Target::PanelAir);
    // what the row shows stands over the name, the panel's words a box lower (p-panel-open)
    let shown = s.shown.is_some();
    let head = match s.shown {
        Some(box_row) => {
            let h = box_row.h;
            let over = Area {
                left: at.x - m.px(12.0),
                right: at.right,
                top: top + m.px(BOX),
                bottom: top + m.px(BOX) + h,
                from: at.left + edge,
                to: at.end,
            };
            list(
                pen,
                &[box_row],
                ListSpec {
                    area: over,
                    lit: None,
                    shape: Shape::DETAILS.still(),
                    scroll: 0,
                    key: format!("{}\u{1f}shown", s.key),
                },
            );
            top + h
        }
        None => top,
    };
    let (accent, muted) = (pen.t.accent, pen.t.muted);
    let mut room = at.right - at.x;
    if s.shows {
        room -= preview_chip(app, pen, at.right, head + m.px(NAME), shown) + m.px(12.0);
    }
    let name = pen.fit(&s.name, Size::Small, room);
    pen.text(at.x, head + m.px(NAME), &name, Size::Small, accent, true);
    let facts = pen.fit_words(&s.facts, Size::Small, at.right - at.x);
    pen.text(at.x, head + m.px(FACTS), &facts, Size::Small, muted, false);
    let area = Area {
        left: at.x - m.px(s.shape.pad),
        right: at.right,
        top: head + m.px(ACTIONS),
        bottom,
        from: at.left + edge,
        to: at.end,
    };
    let mark = pen.hits.len();
    list(
        pen,
        &s.actions,
        ListSpec {
            area,
            lit: s.lit,
            // the lit action has the band and no underline: underline means in use (line 061)
            shape: s.shape,
            scroll: 0,
            key: s.key,
        },
    );
    mark
}
