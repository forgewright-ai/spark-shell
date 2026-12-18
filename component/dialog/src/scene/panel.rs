//! The actions panel drawn (#a6-home-redesign, lines 104 and 105): 320 px on the right of the window, over the list's
//! values, from the path line's rule to the keys'. The list under it keeps its width, so no name moves. It leads with
//! the row's name and one line of facts, then each action with its key as a chip; the lit one wears the lit band.
use super::frame::{self, Act};
use super::{list, retarget, Area, Geo, ListSpec, Pen, Target};
use crate::app::{App, HintKey};
use crate::draw::Size;

/// The panel's width, and where its words start inside it, in the sheets' pixels.
const WIDTH: f64 = 320.0;
const IN: f64 = 51.0;
/// The name's and the facts' baselines under the panel's top, and where the actions start.
const NAME: f64 = 26.0;
const FACTS: f64 = 46.0;
const ACTIONS: f64 = 60.0;

pub(super) fn draw(app: &App, pen: &mut Pen, g: &Geo) {
    let Some(panel) = app.panel() else { return };
    let m = *pen.m;
    let left = (g.w - m.px(WIDTH)).round();
    let (top, bottom) = (g.top, g.foot);
    let edge = m.px(2.0).round();
    pen.fill(left, top, g.w - left, bottom - top, pen.t.panel);
    pen.fill(left, top, edge, bottom - top, pen.t.accent);
    // a press on the panel's air is the panel's, never the row hidden under it
    pen.hit(left, top, g.w - left, bottom - top, Target::PanelAir);
    let (x, right) = (left + m.px(IN), g.w - g.inset);
    let look = frame::place_row(app, pen, panel.prov, &panel.row, right - x);
    let facts = if look.what.is_empty() {
        look.facts.iter().map(|(_, v)| v.as_str()).collect::<Vec<_>>().join(crate::ui::SEP)
    } else {
        look.what.clone()
    };
    let (accent, muted) = (pen.t.accent, pen.t.muted);
    let name = pen.fit(&look.name, Size::Small, right - x);
    pen.text(x, top + m.px(NAME), &name, Size::Small, accent, true);
    let facts = pen.fit_words(&facts, Size::Small, right - x);
    pen.text(x, top + m.px(FACTS), &facts, Size::Small, muted, false);
    let own = panel.row.tool.is_some();
    let rows: Vec<_> = panel
        .actions()
        .enumerate()
        .map(|(k, c)| {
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
            row.pick = Some(k);
            row
        })
        .collect();
    let area = Area {
        left: x - m.px(frame::STILL.pad),
        right,
        top: top + m.px(ACTIONS),
        bottom,
        from: left + edge,
        to: g.w,
    };
    let mark = pen.hits.len();
    list(
        pen,
        &rows,
        ListSpec {
            area,
            lit: Some(panel.lit),
            // the lit action has the band and no underline: underline means in use (line 061)
            focus: false,
            shape: frame::STILL,
            scroll: 0,
            key: format!("panel\u{1f}{}", panel.row.id),
        },
    );
    retarget(pen, mark, Target::Act);
}
