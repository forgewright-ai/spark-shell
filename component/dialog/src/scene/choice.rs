//! A setting in one row (C3, v0.161; B, the drawing rule of 2026-12-23): its name, then its control at the page's one
//! stop, the same on every page and in every language. A pick of words or names is the value in use in the accent
//! and a chevron at the row's end: Left and Right change it in place, Enter opens the values as a list. A pick of a
//! look (a size, a typeface, an icon set) is a tall row of five samples from the stop, each over its caption, the one
//! in use underlined and always among them. An amount is the glyph family's gauge with its value after it, as the bar
//! draws a level; a switch is its two cells and its word. Nothing here reads a page's, a row's or a tool's name, nor
//! counts or measures the values: model::picks() makes every pick one shape before this sees it.

use super::{Area, Metrics, Pen, Target};
use crate::app::{App, Item};
use crate::draw::{Size, Step};
use crate::model::{self, Look, Specimen, StepKind};
use crate::scrub::cells;

/// A sample of a look: what is drawn for it, its size and, for a typeface, its family and its width there; the caption
/// under it; the value App::option_at takes, and whether it is the one in use.
#[derive(Clone, Debug, PartialEq)]
struct Opt {
    word: String,
    size: Size,
    face: Option<(String, f64)>,
    caption: String,
    k: usize,
    on: bool,
}

/// An amount as the family's gauge (v0.190): its full cell, its light one and the mark at the value; the stop in use
/// among how many; the value said after it, and the widest of the values, so the gauge stands still as it changes;
/// the cells it takes, as its row's room gives them.
#[derive(Clone, Debug, PartialEq)]
struct Gauge {
    on: String,
    off: String,
    mark: String,
    at: usize,
    stops: usize,
    value: String,
    widest: usize,
    cells: usize,
}

impl Gauge {
    /// The cell a stop stands on: the first and the last at the ends, the others spread evenly between.
    fn cell(&self, k: usize) -> usize {
        if self.stops < 2 || self.cells < 2 {
            return 0;
        }
        ((k * (self.cells - 1)) as f64 / (self.stops - 1) as f64).round() as usize
    }
    /// The part of the gauge a stop takes, in cells from its left edge: halfway to the stops beside it.
    fn span(&self, k: usize) -> (f64, f64) {
        let mid = |k: usize| self.cell(k) as f64 + 0.5;
        let left = if k == 0 { 0.0 } else { (mid(k - 1) + mid(k)) / 2.0 };
        let right = if k + 1 >= self.stops {
            self.cells as f64
        } else {
            (mid(k) + mid(k + 1)) / 2.0
        };
        (left, right)
    }
}

#[derive(Clone, Debug, PartialEq)]
struct Placed {
    opt: Opt,
    x: f64,
    y: f64,
    width: f64,
}

/// A row as it is laid: its name, where its baseline stands under the row's top, and its control at the stop.
#[derive(Clone, Debug, PartialEq)]
pub(super) struct Choice {
    name: String,
    /// A muted row (it does nothing now, its reason its sentence): its control in place, dimmed, nothing to click.
    muted: bool,
    base: f64,
    /// The stop, from the names' left edge.
    column: f64,
    control: Laid,
}

#[derive(Clone, Debug, PartialEq)]
enum Laid {
    /// A pick: the value in use, and whether the chevron of its list stands at the row's end.
    Pick(String, bool),
    /// A look's samples, each at its place from the stop.
    Look(Vec<Placed>),
    /// An amount: its gauge, and where it stands in the row.
    Gauge(Gauge, f64, f64),
    /// A switch: whether it is on.
    Switch(bool),
}

impl Choice {
    /// The row as it will be, which opens nothing: no chevron to the list behind it (a step of spark's plan).
    pub(super) fn still(self) -> Choice {
        let control = match self.control {
            Laid::Pick(v, _) => Laid::Pick(v, false),
            c => c,
        };
        Choice { control, ..self }
    }
}

/// A row's control before it is laid.
enum Control {
    Pick(String),
    /// A typed value (group six: home dialog's file types): at the stop as a pick's value, with no chevron, since
    /// Enter asks for the value and opens no list.
    Typed(String),
    Look(Vec<Opt>),
    Gauge(Gauge),
    Switch(bool),
}

/// In the sheets' pixels: the air beside a control, a look's tall row with its name's baseline and its captions', the
/// least its samples stand apart and the air between two.
const AIR: f64 = 8.0;
const TALL: f64 = 84.0;
const TALL_BASE: f64 = 45.0;
const TALL_CAPTION: f64 = 69.0;
const PITCH: f64 = 55.0;
const PART: f64 = 10.0;
/// A look's samples, and the letters a name and a value take on their line (rule 2 and 3).
const SAMPLES: usize = 5;
const NAME_MOST: usize = 18;
const VALUE_MOST: usize = 26;
/// A gauge's cells: as many as the room holds up to CELLS, one at the fewest (a narrow window at a large text size).
pub(super) const CELLS: usize = 18;
/// A name's second line under its first.
const LINE: f64 = 24.0;

fn sample(word: &str, k: usize, on: bool) -> Opt {
    Opt {
        word: word.to_string(),
        size: Size::Main,
        face: None,
        caption: String::new(),
        k,
        on,
    }
}

/// A size's samples: auto where it is one, then an A at each of four sizes, larger and larger: 10, 12, 14 and 16 where
/// the list holds them, else its first four. The size in use where it is none of these stands in for the nearest.
fn sizes(st: &model::Step) -> Vec<Opt> {
    let auto = st.values.iter().position(|v| v.sent == "auto");
    let all: Vec<usize> = (0..st.values.len()).filter(|i| Some(*i) != auto).collect();
    let usual: Vec<usize> = ["10", "12", "14", "16"]
        .iter()
        .filter_map(|s| all.iter().copied().find(|i| st.values[*i].sent == *s))
        .collect();
    let mut shown: Vec<usize> = if usual.len() == 4 { usual } else { all.into_iter().take(4).collect() };
    if Some(st.at) != auto && !shown.contains(&st.at) {
        if let Some(near) = (0..shown.len()).min_by_key(|j| shown[*j].abs_diff(st.at)) {
            shown[near] = st.at;
            shown.sort_unstable();
        }
    }
    let mut opts: Vec<Opt> = auto
        .map(|i| Opt {
            caption: st.values[i].shown.trim_start_matches("auto").trim().to_string(),
            ..sample("auto", i, i == st.at)
        })
        .into_iter()
        .collect();
    let steps = [Size::Small, Size::Main, Size::Lead, Size::Head];
    opts.extend(shown.iter().zip(steps).map(|(i, size)| Opt {
        size,
        caption: st.values[*i].shown.clone(),
        ..sample("A", *i, *i == st.at)
    }));
    opts
}

/// A typeface's or a set of signs' samples: five of its values, the one in use among them, each drawn as what it is
/// where this window can draw it (a family it resolves, or its signs), else its word.
fn samples(app: &App, st: &model::Step) -> Vec<Opt> {
    let n = st.values.len();
    let from = st.at.saturating_sub(SAMPLES / 2).min(n.saturating_sub(SAMPLES));
    (from..n.min(from + SAMPLES))
        .map(|k| {
            let (v, on) = (&st.values[k], k == st.at);
            match &v.specimen {
                Some(Specimen::Face(f)) => match app.faces.get(f).copied().flatten() {
                    Some(w) => Opt {
                        size: Size::LETTERS,
                        face: Some((f.clone(), w)),
                        caption: v.shown.clone(),
                        ..sample(crate::draw::LETTERS, k, on)
                    },
                    None => sample(&v.shown, k, on),
                },
                Some(Specimen::Signs(s)) => Opt {
                    caption: v.shown.clone(),
                    ..sample(s, k, on)
                },
                None => sample(&v.shown, k, on),
            }
        })
        .collect()
}

/// The row of one setting an item is, where it is one: its name and its control.
fn parts(app: &App, item: &Item) -> Option<(String, Control)> {
    if let Some((name, on)) = app.own_switch(item) {
        return Some((spark_theme::lang::tr(name).to_string(), Control::Switch(on)));
    }
    // spark's model, a pick whose list is a page of its own: the model in use, or none
    if matches!(item, Item::OpenModels) {
        let now = app.model_name.clone().unwrap_or_else(|| spark_theme::lang::tr("none").to_string());
        return Some((spark_theme::lang::tr("model").to_string(), Control::Pick(now)));
    }
    let row = app.row_ref(item).or_else(|| app.planned_row(item))?;
    Some((row.text.clone(), control(app, row)?))
}

/// A provider's row's control: a switch, a pick, a look or an amount, the one list both views draw from.
fn control(app: &App, row: &model::Row) -> Option<Control> {
    if let Some(sw) = &row.switch {
        return Some(Control::Switch(sw.on));
    }
    // a pick its provider says, whose list is a page of its own: its first column is the one in use
    if row.step.is_none() && row.kind == Some(crate::row_kind::RowKind::Choice) {
        return Some(Control::Pick(row.columns.first().cloned().unwrap_or_default()));
    }
    // a typed row with its value: the value at the stop
    if row.step.is_none() && crate::row_kind::of(row) == crate::row_kind::RowKind::Text {
        let value = row.columns.join(" ");
        return (!value.trim().is_empty()).then_some(Control::Typed(value));
    }
    let st = row.step.as_ref()?;
    let control = match st.kind {
        StepKind::Pick => Control::Pick(st.value().to_string()),
        StepKind::Look(Look::Size) => Control::Look(sizes(st)),
        StepKind::Look(_) => Control::Look(samples(app, st)),
        // an amount: the family's gauge to the value, its mark there, the value after it (v0.190)
        StepKind::Amount => {
            let g = app.glyphs;
            Control::Gauge(Gauge {
                on: g.gauge_on.to_string(),
                off: g.gauge_off.to_string(),
                mark: if g.name == "star" { g.dot } else { g.gauge_on }.to_string(),
                at: st.at,
                stops: st.values.len(),
                value: st.value().to_string(),
                widest: st.width(),
                cells: CELLS,
            })
        }
    };
    Some(control)
}

/// A control as the terminal draws it, in cells: a switch, or words in the accent (rule B 4: the terminal view draws
/// from the same controls).
pub(crate) enum Shown {
    Switch(bool),
    /// The words, and whether a chevron ends the row: a pick opens its list.
    Words(String, bool),
}

/// The terminal's form of a row's control: a pick its value and the chevron, a look the sample in use by its caption,
/// an amount its gauge in ten cells and its value, a switch its own.
pub(crate) fn in_cells(app: &App, row: &model::Row) -> Option<Shown> {
    Some(match control(app, row)? {
        Control::Switch(on) => Shown::Switch(on),
        Control::Pick(v) => Shown::Words(cut(&v), true),
        Control::Typed(v) => Shown::Words(cut(&v), false),
        Control::Look(opts) => {
            let on = opts.into_iter().find(|o| o.on)?;
            Shown::Words(if on.caption.is_empty() { on.word } else { on.caption }, false)
        }
        Control::Gauge(g) => {
            let g = Gauge { cells: 10, ..g };
            let mark = g.cell(g.at);
            let bar: String = (0..g.cells)
                .map(|c| {
                    if c < mark {
                        g.on.as_str()
                    } else if c == mark {
                        g.mark.as_str()
                    } else {
                        g.off.as_str()
                    }
                })
                .collect();
            Shown::Words(format!("{bar} {}", g.value), false)
        }
    })
}

/// A setting's options as words, in the order its row draws them (v0.174, the actions beside a page): each one's
/// words, the option App::option_at takes, and whether it is the one in use. A look's samples are said by their
/// captions; a pick's and an amount's values each by its own words.
pub(super) fn opts(app: &App, item: &Item) -> Vec<(String, usize, bool)> {
    match parts(app, item) {
        Some((_, Control::Look(samples))) => {
            // a list says each value whole: "auto" keeps its word with the size it gives, where its sample's caption
            // is the size alone
            let shown = |k: usize| {
                app.row_ref(item)
                    .and_then(|r| r.step.as_ref())
                    .and_then(|st| st.values.get(k))
                    .map(|v| v.shown.clone())
            };
            samples
                .into_iter()
                .map(|o| {
                    let words = if o.word == "auto" {
                        shown(o.k).unwrap_or(o.word)
                    } else if o.caption.is_empty() {
                        o.word
                    } else {
                        o.caption
                    };
                    (words, o.k, o.on)
                })
                .collect()
        }
        Some((_, Control::Pick(_) | Control::Gauge(_))) => app
            .row_ref(item)
            .and_then(|r| r.step.as_ref())
            .map(|st| st.values.iter().enumerate().map(|(k, v)| (v.shown.clone(), k, k == st.at)).collect())
            .unwrap_or_default(),
        _ => vec![],
    }
}

impl Opt {
    /// The width drawn: a specimen's in its own face, as the window measured it.
    fn drawn(&self, m: &Metrics) -> f64 {
        match &self.face {
            Some((_, w)) => *w,
            None => cells(&self.word) as f64 * m.adv(self.size),
        }
    }
}

/// A name past NAME_MOST letters (a machine's) goes on a second line at the break that makes the two most even; a name
/// of one long word keeps its line. A second line still past NAME_MOST wraps the same way, so no line runs under the
/// control. The control stays on the first.
fn wrap(name: &str) -> String {
    if cells(name) <= NAME_MOST {
        return name.to_string();
    }
    let words: Vec<&str> = name.split(' ').collect();
    (1..words.len())
        .map(|i| (words[..i].join(" "), words[i..].join(" ")))
        .min_by_key(|(a, b)| (cells(a) > NAME_MOST, cells(a).max(cells(b))))
        .map_or(name.to_string(), |(a, b)| format!("{a}\n{}", wrap(&b)))
}

/// A value past VALUE_MOST letters, cut with an ellipsis (rule 3).
fn cut(value: &str) -> String {
    if cells(value) <= VALUE_MOST {
        return value.to_string();
    }
    format!("{}\u{2026}", crate::scrub::cut(value, VALUE_MOST - 1))
}

/// An item laid as a row of one setting, its control at `column` (the page's stop), with its height; none for any other
/// row.
pub(super) fn of(app: &App, m: &Metrics, item: &Item, room: f64, column: f64) -> Option<(f64, Choice)> {
    let (name, control) = parts(app, item)?;
    let muted = app.row_ref(item).is_some_and(|r| r.muted);
    let name = wrap(&name);
    let target = m.row();
    let lines = name.lines().count().saturating_sub(1) as f64 * m.px(LINE);
    let laid = |control: Laid, base: f64| Choice {
        name: name.clone(),
        muted,
        base,
        column,
        control,
    };
    Some(match control {
        Control::Switch(on) => (target + lines, laid(Laid::Switch(on), m.px(28.0))),
        Control::Pick(value) => (target + lines, laid(Laid::Pick(cut(&value), true), m.px(28.0))),
        Control::Typed(value) => (target + lines, laid(Laid::Pick(cut(&value), false), m.px(28.0))),
        Control::Look(samples) => {
            // each sample as wide as it, or as its caption and two letters (rule B 4, the slot line): a long caption
            // ("the theme's") widens its own sample alone and never runs into the next
            let own: Vec<f64> = samples
                .iter()
                .map(|o| m.px(PITCH).max((o.drawn(m) + m.px(PART)).max((cells(&o.caption) + 2) as f64 * m.sw)))
                .collect();
            let pitch = own.iter().copied().fold(0.0, f64::max);
            // a window narrower than the stop and the samples (a phone's) has them under the name, from its edge, as
            // many to a line as it holds, each at the widest's pitch
            let n = samples.len();
            let under = column + own.iter().sum::<f64>() > room;
            let (x0, y0, per) = if under {
                (0.0, target + lines, ((room / pitch).floor() as usize).max(1))
            } else {
                (column, 0.0, n.max(1))
            };
            let mut along = 0.0;
            let placed = samples
                .into_iter()
                .zip(own)
                .enumerate()
                .map(|(i, (opt, w))| {
                    let (x, width) = if under { (x0 + (i % per) as f64 * pitch, pitch) } else { (x0 + along, w) };
                    along += w;
                    Placed {
                        opt,
                        x,
                        y: y0 + (i / per) as f64 * m.px(TALL),
                        width,
                    }
                })
                .collect();
            let base = if under { 28.0 } else { TALL_BASE };
            let lines_of = n.div_ceil(per).max(1) as f64;
            ((y0 + lines_of * m.px(TALL)).max(target + lines), laid(Laid::Look(placed), m.px(base)))
        }
        // at the stop on its name's line (rule B 1); its cells are set where it is drawn, from the row's end
        Control::Gauge(g) => (target + lines, laid(Laid::Gauge(g, column, 0.0), m.px(28.0))),
    })
}

/// Where a row of one setting is drawn: its names' left edge, its top, its list's box, where the
/// row ends (before the page's word, where one stands at its end), its place among the picks, and whether it is lit.
pub(super) struct At {
    pub x: f64,
    pub top: f64,
    pub area: Area,
    pub end: f64,
    pub pick: Option<usize>,
    pub on: bool,
}

pub(super) fn draw(pen: &mut Pen, c: &Choice, at: At) {
    // a muted row: the same control at the same place in the muted tone, and no option to click (rule B 5)
    if c.muted {
        let keep = pen.t;
        let dim = pen.t.muted;
        (pen.t.ink, pen.t.accent, pen.t.lit_accent) = (dim, dim, dim);
        drawn(pen, c, At { pick: None, ..at });
        pen.t = keep;
        return;
    }
    drawn(pen, c, at);
}

fn drawn(pen: &mut Pen, c: &Choice, at: At) {
    let m = *pen.m;
    let base = at.top + c.base;
    for (i, line) in c.name.lines().enumerate() {
        let b = base + i as f64 * m.px(LINE);
        pen.text(at.x, b, line, Size::Main, pen.t.ink, at.on);
    }
    let (x, row) = (at.x + c.column, (at.top.max(at.area.top), (at.top + m.row()).min(at.area.bottom)));
    match &c.control {
        Laid::Switch(on) => {
            let w = super::layout::switch_at(pen, *on, x, at.top + m.px(28.0));
            // a click on the switch turns it over where the row stands (the settings list's page beside it); a click
            // elsewhere on the row is the row's, whose Enter turns it over too (line 148). The option is the side it
            // turns to: 0 off, 1 on
            if let Some(n) = at.pick {
                pen.hit(x - m.px(AIR), row.0, w + 2.0 * m.px(AIR), row.1 - row.0, Target::Option(n, usize::from(!on)));
            }
        }
        Laid::Pick(value, chevron) => {
            // in a list narrower than the window the value still ends before the chevron and the air before it
            let reach = (m.px(16.0) * 12.0 / 16.0).round();
            // no room for a letter and the ellipsis (40 points in a small window): no value, never an ellipsis on the chevron
            let room = at.end - reach - m.px(AIR) - x;
            if room >= 2.0 * m.sw {
                let value = pen.fit(value, Size::Main, room);
                let accent = pen.t.accent;
                pen.text(x, base, &value, Size::Main, accent, false);
            }
            if *chevron {
                // a dimmed row's chevron dimmed with it: it opens nothing now (the UI/UX manager, 2026-12-25)
                let muted = if c.muted { pen.t.dim } else { pen.t.muted };
                pen.opens_at(at.end, (base - m.px(6.0)).floor(), muted);
            }
        }
        Laid::Gauge(g, gx, gy) => {
            let (x, y) = (at.x + gx, at.top + gy);
            // one gauge length a page (rule B 1): a gauge row has no chevron, so its value runs to the row's end, and
            // only a window too narrow for that takes cells off the gauge's end
            let edge = (at.end + m.px(super::layout::END_INSET)).min(at.area.right);
            let fit = ((edge - x) / m.cw).floor() as i64 - 2 - g.widest as i64;
            let g = &Gauge {
                cells: fit.clamp(1, CELLS as i64) as usize,
                ..g.clone()
            };
            gauge_at(pen, g, x, y + m.px(28.0));
            // a tap anywhere on the gauge sets the stop nearest it, and a drag follows the pointer (main.rs)
            if let Some(n) = at.pick {
                let (top, bottom) = (y.max(at.area.top), (y + m.row()).min(at.area.bottom));
                for k in 0..g.stops {
                    let (a, b) = g.span(k);
                    let left = if k == 0 { x - m.px(AIR) } else { x + a * m.cw };
                    let right = if k + 1 == g.stops { x + b * m.cw + m.px(AIR) } else { x + b * m.cw };
                    pen.hit(left, top, right - left, bottom - top, Target::Option(n, k));
                }
            }
        }
        Laid::Look(samples) => {
            for placed in samples {
                let (sx, sy) = (at.x + placed.x, at.top + placed.y);
                specimen_at(pen, &placed.opt, sx, sy);
                if let Some(n) = at.pick {
                    let (top, bottom) = (sy.max(at.area.top), (sy + m.px(TALL)).min(at.area.bottom));
                    pen.hit(sx - m.px(AIR), top, placed.width, bottom - top, Target::Option(n, placed.opt.k));
                }
            }
        }
    }
}

/// An amount as the family's gauge, from its left edge: its full cells in the accent to the value, the mark there a
/// size larger, light cells after, and the value two cells on (v0.190).
fn gauge_at(pen: &mut Pen, g: &Gauge, x: f64, base: f64) {
    let m = *pen.m;
    let (accent, light) = (pen.t.accent, spark_theme::contrast::unlit(pen.t.muted, pen.t.panel, pen.t.lit));
    let at = g.cell(g.at).min(g.cells.saturating_sub(1));
    pen.text(x, base, &g.on.repeat(at), Size::Main, accent, false);
    // the mark's middle on the cells' middle: its baseline as far under theirs as its larger size asks
    let lead = Size::Lead;
    let down = m.rise(lead) - m.rise(Size::Main) - m.ch * (lead.times() - 1.0) / 2.0;
    pen.text(x + at as f64 * m.cw + (m.cw - m.adv(lead)) / 2.0, base + down, &g.mark, lead, accent, false);
    pen.text(x + (at + 1) as f64 * m.cw, base, &g.off.repeat(g.cells - at - 1), Size::Main, light, false);
    pen.text(x + (g.cells + 2) as f64 * m.cw, base, &g.value, Size::Main, accent, false);
}

/// A sample over its caption, both from its place's left edge; a value with no specimen of its own is its word.
fn specimen_at(pen: &mut Pen, o: &Opt, x: f64, top: f64) {
    let m = *pen.m;
    let base = (top + m.px(TALL_BASE)).round();
    let color = if o.on {
        pen.t.accent
    } else if o.caption.is_empty() {
        pen.t.muted
    } else {
        pen.t.ink
    };
    let w = match &o.face {
        Some((family, w)) => {
            pen.steps.push(Step::Specimen {
                x: x.round(),
                base,
                text: o.word.clone(),
                face: family.clone(),
                size: o.size,
                color,
            });
            *w
        }
        None => pen.text(x, base, &o.word, o.size, color, false),
    };
    if o.on {
        pen.fill(x.round(), base + m.px(7.0), w, 2.0, color);
    }
    let caption = if o.on { pen.t.accent } else { pen.t.muted };
    pen.text(x, top + m.px(TALL_CAPTION), &o.caption, Size::Small, caption, false);
}

#[cfg(test)]
mod tests {
    use super::super::K;
    use super::*;

    /// A pick's row: its name, the value in use at the stop, the chevron of the list behind it.
    fn listed_row(value: &str) -> Choice {
        Choice {
            name: "output".to_string(),
            muted: false,
            base: 28.0,
            column: 200.0,
            control: Laid::Pick(cut(value), true),
        }
    }

    type Words = Vec<(String, f64, f64)>;

    /// The row drawn alone in a list `w` wide: the words with their left edges, and the arrow's two edges.
    fn drawn_in(k: K, w: f64) -> (Words, (f64, f64)) {
        use super::super::tests::{area, pen, said, spec};
        let mut p = pen();
        let row = super::super::Row { h: 44.0, pick: None, k };
        super::super::layout::list(&mut p, &[row], spec(area(w, 100.0), super::super::Shape::PAGE));
        let arrow = p
            .steps
            .iter()
            .find_map(|s| match s {
                Step::Sign { x, side, .. } => Some((*x, *x + (*side * 12.0 / 16.0).round())),
                _ => None,
            })
            .expect("the list's arrow");
        (said(&p), arrow)
    }

    /// December review, dialog-scene-2: the arrow of a found setting's list stands before the page's word at the row's
    /// end, not over it.
    #[test]
    fn a_lists_arrow_stands_before_the_pages_word_at_the_rows_end() {
        let (words, arrow) = drawn_in(K::Aside(Box::new(K::Choice(listed_row("speakers"))), "display".to_string()), 500.0);
        let (_, x, _) = words.iter().find(|w| w.0 == "display").expect("the page's word");
        assert!(arrow.1 <= *x, "the arrow {arrow:?} ends before the word at {x}: {words:?}");
        // with no word at its end the arrow stands where it did: 12 in from the list's edge
        let (_, arrow) = drawn_in(K::Choice(listed_row("speakers")), 500.0);
        assert_eq!(arrow.1, 488.0);
        // and in a wide list at the row's cap
        let (_, arrow) = drawn_in(K::Choice(listed_row("speakers")), 1000.0);
        assert_eq!(arrow.1, super::super::ROW_MAX);
    }

    /// December review, dialog-scene-7: in a list wider than a row's cap the value in use is cut before the arrow, which
    /// stands at the cap; it ran under and past it, cut only at the list's edge.
    #[test]
    fn a_long_value_ends_before_its_lists_arrow_in_a_wide_list() {
        let value = "a sound device with a name that goes on and on past sixty cells of the row";
        for w in [500.0, 1000.0] {
            let (words, arrow) = drawn_in(K::Choice(listed_row(value)), w);
            let (said, x, _) = words.iter().find(|w| w.0.starts_with("a sound")).expect("the value");
            let end = x + cells(said) as f64 * 10.0;
            assert!(end + 8.0 <= arrow.0, "{w}: the value ends at {end}, the arrow starts at {}: {said:?}", arrow.0);
            assert!(said.ends_with('\u{2026}'), "{w}: cut with an ellipsis: {said:?}");
        }
        // a value that fits before the arrow stands whole
        let (words, _) = drawn_in(K::Choice(listed_row("speakers")), 1000.0);
        assert!(words.iter().any(|w| w.0 == "speakers"), "{words:?}");
    }

    /// Rule 2: a name is one line of 18 letters; a longer one, from the machine, takes two at the most even break, and
    /// a name of one long word keeps its line.
    #[test]
    fn a_name_past_eighteen_letters_takes_a_second_line() {
        assert_eq!(wrap("tap to click"), "tap to click");
        assert_eq!(wrap("eighteen letters!!"), "eighteen letters!!");
        assert_eq!(wrap("app icons (the tray)"), "app icons\n(the tray)");
        assert_eq!(wrap("supercalifragilisticexpialidocious"), "supercalifragilisticexpialidocious");
        // the sheet's picture drew "while a video plays full screen" past the stop, under the switch
        let long = wrap("keep the screen on while a video plays full screen");
        assert!(long.lines().all(|l| cells(l) <= NAME_MOST), "{long}");
        assert_eq!(long.lines().count(), 3, "{long}");
    }

    /// v0.190: a gauge's stops stand on its ends and evenly between, and each takes the cells halfway to its neighbors,
    /// so a tap anywhere on it sets one.
    #[test]
    fn a_gauge_spreads_its_stops_over_its_cells() {
        let g = Gauge {
            on: "\u{25b0}".into(),
            off: "\u{25b1}".into(),
            mark: "\u{25b0}".into(),
            at: 2,
            stops: 4,
            value: "600 ms".into(),
            widest: 7,
            cells: 18,
        };
        assert_eq!((0..4).map(|k| g.cell(k)).collect::<Vec<_>>(), vec![0, 6, 11, 17]);
        assert_eq!(g.span(0), (0.0, 3.5));
        assert_eq!(g.span(3), (14.5, 18.0));
        let spans: Vec<(f64, f64)> = (0..4).map(|k| g.span(k)).collect();
        assert!(spans.windows(2).all(|w| w[0].1 == w[1].0), "no gap and no overlap between stops: {spans:?}");
        let m = Metrics { ch: 16.0, ..Metrics::SHEET };
        assert_eq!((m.px(44.0), m.row()), (35.0, 44.0), "a row a finger takes at 10 points too");
        assert_eq!(Metrics::SHEET.row(), 44.0);
    }
}
