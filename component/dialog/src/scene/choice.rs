//! A setting in one row (C3, v0.161): its name, then its options side by side, the one in use in the accent with the
//! line under it. An option is a word; or a specimen (v0.167), drawn as what it is (a typeface in its own face, a
//! size as an A that large, a glyph family by its signs) over its small caption. A page sets its rows of options to
//! one rhythm: they start at one column, and specimens stand the same distance apart in every row. An amount is the
//! glyph family's gauge with its value after it, as the bar draws a level; names that do not fit their row are the one
//! in use and the list's arrow: Enter or a tap opens them (v0.190).

use super::{Area, Metrics, Pen, Target};
use crate::app::{App, Item, View};
use crate::draw::{Size, Step};
use crate::model::{self, Specimen};
use crate::scrub::cells;

/// An option: what is drawn for it, its size and, for a typeface, its family and its width there; the caption under
/// it, where it is no word of its own; the option App::option_at takes, and whether it is the one in use.
#[derive(Clone, Debug, PartialEq)]
struct Opt {
    word: String,
    size: Size,
    face: Option<(String, f64)>,
    caption: String,
    /// What its number counts, small after it: said once in a list, after the last number.
    unit: String,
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

/// A row as it is laid: its name, its options each at its place from the row's words, and whether they are specimens.
#[derive(Clone, Debug, PartialEq)]
pub(super) struct Choice {
    name: String,
    opts: Vec<Placed>,
    specimens: bool,
    /// A list stands behind the one value shown: the whole row opens it, and its arrow says so.
    tail: bool,
    /// Where the name's baseline stands under the row's top.
    base: f64,
    /// An amount: its gauge, and where it stands in the row.
    gauge: Option<(Gauge, f64, f64)>,
    /// A switch: whether it is on, and where it stands in the row.
    switch: Option<(bool, f64, f64)>,
}

impl Choice {
    /// The row as it will be, which opens nothing: no arrow to the list behind it (a step of spark's plan).
    pub(super) fn still(self) -> Choice {
        Choice { tail: false, ..self }
    }
}

/// How a page sets its rows of options: where the options start, how far apart its specimens stand, and whether they
/// stand on their name's line; under it where the room is too narrow for that.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Rhythm {
    pub column: f64,
    pitch: f64,
    beside: bool,
}

/// A row's options before they are laid: specimens, words or a gauge, and the value alone for a list of words that
/// does not fit its line, its list a tap away.
struct Parts {
    name: String,
    opts: Vec<Opt>,
    specimens: bool,
    /// The columns its specimens take: a size keeps one for the size in use that is none of the usual four, so
    /// nothing moves when it is one.
    slots: usize,
    short: Option<Vec<Opt>>,
    tail: bool,
    /// Its page keeps its lists side by side.
    spread: bool,
    gauge: Option<Gauge>,
    /// A switch, on or off (line 046).
    switch: Option<bool>,
}

/// In the sheets' pixels: the options' column, the air beside an option's word, a specimen's
/// row with its baseline and its caption's, the most its specimens stand apart, and the least between two.
/// The most words a choice shows side by side (line 047).
const CHOICE_MOST: usize = 4;
/// The room a row's control has in the window, the desk's 602 pixels (line 058).
const WINDOW_ROOM: f64 = 516.0;
/// The cells a switch takes with its word, to stand on its name's line.
const SWITCH_CELLS: f64 = 6.0;
const AIR: f64 = 8.0;
const TALL: f64 = 84.0;
const TALL_BASE: f64 = 45.0;
const TALL_CAPTION: f64 = 69.0;
const PITCH: f64 = 92.0;
const PART: f64 = 10.0;
/// A gauge's cells: as many as the room holds up to CELLS, CELLS_LEAST at the fewest on its name's line.
const CELLS: usize = 18;
const CELLS_LEAST: usize = 8;
/// How far under its name's line a row of specimens starts that does not stand on it.
const UNDER: f64 = 24.0;
/// A name's second line under its first.
const LINE: f64 = 24.0;

/// The pages whose short lists always stand side by side, on a second line where the first is too short.
fn spread(app: &App) -> bool {
    matches!(&app.view, View::Folder(_, uri) if uri.starts_with("spark-shell://theme/rows/settings/")) || crate::appearance::display(app)
}

fn word(word: &str, k: usize, on: bool) -> Opt {
    Opt {
        word: word.to_string(),
        size: Size::Main,
        face: None,
        caption: String::new(),
        unit: String::new(),
        k,
        on,
    }
}

/// A list's words: numbers of one unit ("5 min", "10 min") say it once, after the last of them.
fn listed(st: &model::Step) -> Vec<Opt> {
    let of = |v: &model::StepValue| {
        let (n, unit) = v.shown.split_once(' ')?;
        let plain = n.bytes().all(|b| b.is_ascii_digit()) && unit.bytes().all(|b| b.is_ascii_lowercase()) && !unit.is_empty();
        plain.then(|| (n.to_string(), unit.to_string()))
    };
    let numbers: Vec<Option<(String, String)>> = st.values.iter().map(of).collect();
    let unit = numbers.iter().flatten().map(|(_, u)| u).next();
    let one = numbers.iter().flatten().count() > 1 && numbers.iter().flatten().all(|(_, u)| Some(u) == unit);
    let last = numbers.iter().rposition(Option::is_some);
    let opt = |(k, v): (usize, &model::StepValue)| match &numbers[k] {
        Some((n, u)) if one => Opt {
            unit: if last == Some(k) { u.clone() } else { String::new() },
            ..word(n, k, k == st.at)
        },
        _ => word(&v.shown, k, k == st.at),
    };
    st.values.iter().enumerate().map(opt).collect()
}

/// The size an A stands for, beside the four the layout has: 10, 12, 14 and 16.
fn size_of(points: &str) -> Size {
    match points.parse::<u32>().unwrap_or(12) {
        0..=10 => Size::Small,
        11..=12 => Size::Main,
        13..=14 => Size::Lead,
        _ => Size::Head,
    }
}

/// A size's row: auto where it is one, then an A at each of four sizes, larger and larger, that stand still whatever
/// is in use: 10, 12, 14 and 16 where the list holds them, else its first four; after them the size in use, where it
/// is none of these.
fn sizes(st: &model::Step) -> Vec<Opt> {
    let auto = st.values.iter().position(|v| v.sent == "auto");
    let all: Vec<usize> = (0..st.values.len()).filter(|i| Some(*i) != auto).collect();
    let usual: Vec<usize> = ["10", "12", "14", "16"]
        .iter()
        .filter_map(|s| all.iter().copied().find(|i| st.values[*i].sent == *s))
        .collect();
    let shown: Vec<usize> = if usual.len() == 4 { usual } else { all.into_iter().take(4).collect() };
    let a = |i: usize, size: Size| Opt {
        size,
        caption: st.values[i].shown.clone(),
        ..word("A", i, i == st.at)
    };
    let mut opts: Vec<Opt> = auto
        .map(|i| Opt {
            caption: st.values[i].shown.trim_start_matches("auto").trim().to_string(),
            ..word("auto", i, i == st.at)
        })
        .into_iter()
        .collect();
    let steps = [Size::Small, Size::Main, Size::Lead, Size::Head];
    opts.extend(shown.iter().zip(steps).map(|(i, step)| a(*i, step)));
    if Some(st.at) != auto && !shown.contains(&st.at) {
        opts.push(a(st.at, size_of(&st.values[st.at].sent)));
    }
    opts
}

/// A value's specimen, where it has one that can be drawn: a family this window resolves, or its signs. Else its word.
fn specimen(app: &App, k: usize, v: &model::StepValue, on: bool) -> Opt {
    match &v.specimen {
        Some(Specimen::Face(f)) => match app.faces.get(f).copied().flatten() {
            Some(w) => Opt {
                size: Size::LETTERS,
                face: Some((f.clone(), w)),
                caption: v.shown.clone(),
                ..word(crate::draw::LETTERS, k, on)
            },
            None => word(&v.shown, k, on),
        },
        Some(Specimen::Signs(s)) => Opt {
            caption: v.shown.clone(),
            ..word(s, k, on)
        },
        None => word(&v.shown, k, on),
    }
}

/// The row of one setting an item is, where it is one: a group of picks (its name, its picks side by side), a switch
/// (on, off), a size, a value of a few short choices, else a value between its two words (less 35% more).
fn parts(app: &App, item: &Item) -> Option<Parts> {
    if let Some((name, on)) = app.own_switch(item) {
        return Some(Parts {
            name: spark_theme::lang::tr(name).to_string(),
            slots: 2,
            opts: vec![],
            specimens: false,
            short: None,
            tail: false,
            spread: spread(app),
            gauge: None,
            switch: Some(on),
        });
    }
    let row = app.row_ref(item).or_else(|| app.planned_row(item))?;
    // a display row keeps its lists where settings shows its page too (v0.176.3: idle was "sooner never later" there)
    let shown = spread(app) || matches!(item, Item::Row(p, _) if app.providers.get(*p).is_some_and(|x| x.label == "display"));
    let words = |name: &str, opts: Vec<Opt>| Parts {
        name: name.to_string(),
        slots: opts.len(),
        opts,
        specimens: false,
        short: None,
        tail: false,
        spread: shown,
        gauge: None,
        switch: None,
    };
    if let Item::Row(p, r) = item {
        if let Some(run) = app.choice_group(*p, *r) {
            let rows = &app.providers[*p].rows.rows;
            let opts = run.iter().enumerate().map(|(k, i)| word(&rows[*i].text, k, rows[*i].sign == "check")).collect();
            return Some(words(row.group.as_deref().unwrap_or_default(), opts));
        }
    }
    if let Some(sw) = &row.switch {
        return Some(Parts {
            switch: Some(sw.on),
            ..words(&row.text, vec![])
        });
    }
    // a choice with a list behind it: the one in use stands where the options do
    if row.choice && row.children.is_some() && crate::appearance::display(app) {
        if let Some(now) = row.columns.first().filter(|c| !c.is_empty()) {
            return Some(Parts {
                tail: true,
                ..words(&row.text, vec![word(now, 0, true)])
            });
        }
    }
    let st = row.step.as_ref()?;
    let n = st.values.len();
    let auto = st.values.iter().any(|v| v.sent == "auto");
    if st.kind == model::StepKind::Size {
        return Some(Parts {
            specimens: true,
            slots: (n - usize::from(auto)).min(4) + 1 + usize::from(auto),
            ..words(&row.text, sizes(st))
        });
    }
    let values: Vec<Opt> = st.values.iter().enumerate().map(|(k, v)| specimen(app, k, v, k == st.at)).collect();
    if n <= 8 && values.iter().any(|o| !o.caption.is_empty()) {
        return Some(Parts {
            specimens: true,
            ..words(&row.text, values)
        });
    }
    // an amount: the family's gauge to the value, its mark there, the value after it (v0.190: "slower 25 a second
    // faster" and four numbers side by side before)
    if st.amount() {
        let g = app.glyphs;
        let gauge = Gauge {
            on: g.gauge_on.to_string(),
            off: g.gauge_off.to_string(),
            mark: if g.name == "star" { g.dot } else { g.gauge_on }.to_string(),
            at: st.at,
            stops: n,
            value: st.value().to_string(),
            widest: st.width(),
            cells: CELLS,
        };
        return Some(Parts {
            gauge: Some(gauge),
            ..words(&row.text, vec![])
        });
    }
    // names that do not fit: the one in use, and the list's arrow (v0.190: "back none next" before)
    let short = vec![word(st.value(), st.at, true)];
    // up to four short words, less to more; more, or a long one, is a list behind the one in use (line 047)
    if (st.set.name == "bar_view" || st.set.name == "bar_module" && st.set.arguments.get("name").and_then(|v| v.as_str()) == Some("wifi")) && n > 2
        || n > CHOICE_MOST
        || st.values.iter().any(|v| cells(&v.shown) > 14)
    {
        return Some(Parts {
            tail: true,
            ..words(&row.text, short)
        });
    }
    Some(Parts {
        short: Some(short),
        ..words(&row.text, listed(st))
    })
}

/// A setting's options as words, in the order its row draws them (v0.174, the actions beside a page): each one's
/// words, the option App::option_at takes, and whether it is the one in use. A size's A and a typeface's letters are
/// said by their captions; an amount's and a list's values each by its own words.
pub(super) fn opts(app: &App, item: &Item) -> Vec<(String, usize, bool)> {
    let Some(p) = parts(app, item) else { return vec![] };
    if let (false, Some(st)) = (p.specimens, app.row_ref(item).and_then(|r| r.step.as_ref())) {
        return st.values.iter().enumerate().map(|(k, v)| (v.shown.clone(), k, k == st.at)).collect();
    }
    p.opts
        .into_iter()
        .filter(|o| !(p.tail && o.on))
        .map(|o| {
            let words = if (o.face.is_some() || o.word == "A") && !o.caption.is_empty() {
                o.caption.clone()
            } else if o.unit.is_empty() {
                o.word.clone()
            } else {
                format!("{} {}", o.word, o.unit)
            };
            (words, o.k, o.on)
        })
        .collect()
}

impl Opt {
    /// The width drawn: a specimen's in its own face, as the window measured it.
    fn drawn(&self, m: &Metrics) -> f64 {
        match &self.face {
            Some((_, w)) => *w,
            None => cells(&self.word) as f64 * m.adv(self.size),
        }
    }
    /// What its unit takes, with the air before it.
    fn unit_w(&self, m: &Metrics) -> f64 {
        if self.unit.is_empty() {
            return 0.0;
        }
        m.px(AIR / 2.0) + cells(&self.unit) as f64 * m.sw
    }
    /// A word's place: its own width with air at both sides, a target a finger hits at least.
    fn width(&self, m: &Metrics, air: f64) -> f64 {
        (self.drawn(m) + self.unit_w(m) + 2.0 * air).max(m.row())
    }
}

impl Parts {
    /// Its name's width: its longest line.
    fn name_w(&self, m: &Metrics) -> f64 {
        self.name.lines().map(cells).max().unwrap_or(0) as f64 * m.cw
    }
    /// A name longer than the page's column goes on a second line, so its options stand on the column as every
    /// other row's do (v0.176.3: "app icons (the tray)" put its own 24 px past the column); a name with one long word
    /// keeps its line.
    fn wrap(&mut self, m: &Metrics, column: f64) {
        if self.specimens || self.name_w(m) + m.px(24.0) <= column {
            return;
        }
        // the break that makes the two lines most even, each in the column
        let n = ((column - m.px(24.0)) / m.cw).floor().max(4.0) as usize;
        let words: Vec<&str> = self.name.split(' ').collect();
        let best = (1..words.len())
            .map(|i| (words[..i].join(" "), words[i..].join(" ")))
            .filter(|(a, b)| cells(a) <= n && cells(b) <= n)
            .min_by_key(|(a, b)| cells(a).max(cells(b)));
        if let Some((a, b)) = best {
            self.name = format!("{a}\n{b}");
        }
    }
    /// The lines its name takes past the first.
    fn more_lines(&self) -> usize {
        self.name.lines().count().saturating_sub(1)
    }
    /// What the options' words take on one line, the last one's air let go; a gauge at its fewest cells, two cells'
    /// air and its widest value.
    fn need(&self, m: &Metrics, air: f64) -> f64 {
        if let Some(g) = &self.gauge {
            return (CELLS_LEAST + 2 + g.widest) as f64 * m.cw;
        }
        self.opts.iter().map(|o| o.width(m, air) + m.px(AIR)).sum::<f64>() - 2.0 * m.px(AIR)
    }
    /// Where its words start: the page's column, or past a longer name.
    fn column(&self, m: &Metrics, column: f64) -> f64 {
        column.max(self.name_w(m) + m.px(24.0))
    }
    /// The air its words have at each side on its name's line: the usual one, or half of it where that brings them
    /// there and the page keeps its lists side by side; none where they do not fit.
    fn fits(&self, m: &Metrics, column: f64, room: f64) -> Option<f64> {
        let room = room - self.column(m, column);
        let airs: &[f64] = if self.spread { &[AIR, AIR / 2.0] } else { &[AIR] };
        airs.iter().map(|air| m.px(*air)).find(|air| self.need(m, *air) <= room)
    }
    /// The widest of its specimens, and of their captions.
    fn widest(&self, m: &Metrics) -> f64 {
        self.opts.iter().map(|o| o.drawn(m).max(cells(&o.caption) as f64 * m.sw)).fold(0.0, f64::max)
    }
}

/// The rhythm of a page's rows of options. The column is the one every page has; on a page whose short lists always
/// stand side by side it comes in to its longest name where that brings a list onto one line, for every row of the
/// page. The specimens' distance is the widest the room holds for the row with the most of them.
pub(super) fn rhythm(app: &App, m: &Metrics, items: &[Item], room: f64) -> Rhythm {
    let rows: Vec<Parts> = items.iter().filter_map(|it| parts(app, it)).collect();
    let shown: Vec<&Parts> = rows.iter().filter(|p| p.specimens).collect();
    let slots = shown.iter().map(|p| p.slots).max().unwrap_or(1).max(1) as f64;
    let least = shown.iter().map(|p| p.widest(m) + m.px(PART)).fold(m.row(), f64::max);
    let at = |column: f64| {
        let from = shown.iter().map(|p| p.column(m, column)).fold(column, f64::max);
        let pitch = |room: f64| (room / slots).floor().min(m.px(PITCH));
        let beside = pitch(room - from) >= least;
        Rhythm {
            column: from,
            pitch: if beside { pitch(room - from) } else { pitch(room) },
            beside,
        }
    };
    // the page's one value stop (line 066), from every row's name that has words beside it, the rows of no options too
    let names = items
        .iter()
        .filter_map(|it| app.row_ref(it))
        .filter(|r| r.step.is_some() || r.switch.is_some() || !r.columns.is_empty())
        .map(|r| cells(&r.text) as f64 * m.cw)
        .chain(rows.iter().map(|p| p.name_w(m)))
        .fold(0.0, f64::max);
    at(super::layout::value_stop(m, names))
}

/// An item laid as a row of one setting, with its height; none for any other row.
pub(super) fn of(app: &App, m: &Metrics, item: &Item, room: f64, r: &Rhythm) -> Option<(f64, Choice)> {
    let mut p = parts(app, item)?;
    p.wrap(m, r.column);
    let column = p.column(m, r.column);
    let target = m.row();
    if let Some(on) = p.switch {
        // on its name's line at the column, else under the name (line 055)
        let lines = p.more_lines() as f64 * m.px(LINE);
        let (x, y) = if room - column >= SWITCH_CELLS * m.cw {
            (column, 0.0)
        } else {
            (0.0, target + lines)
        };
        let choice = Choice {
            name: p.name,
            opts: vec![],
            specimens: false,
            tail: false,
            base: m.px(28.0),
            gauge: None,
            switch: Some((on, x, y)),
        };
        return Some(((y + target).max(target + lines), choice));
    }
    if let Some(mut g) = p.gauge.take() {
        // on its name's line where all its cells and its value stand there, else under the name (lines 055, 071)
        let lines = p.more_lines() as f64 * m.px(LINE);
        let room_at = |x: f64| ((room - x) / m.cw).floor() as i64 - 2 - g.widest as i64;
        let (x, y) = if room_at(column) >= CELLS as i64 {
            (column, 0.0)
        } else {
            (0.0, target + lines)
        };
        g.cells = room_at(x).clamp(CELLS_LEAST as i64, CELLS as i64) as usize;
        let choice = Choice {
            name: p.name,
            opts: vec![],
            specimens: false,
            tail: false,
            base: m.px(28.0),
            gauge: Some((g, x, y)),
            switch: None,
        };
        return Some(((y + target).max(target + lines), choice));
    }
    if p.specimens {
        // on the name's own line, or in lines of their own under it, as many to a line as the room holds
        let (x0, y0, pitch, per) = if r.beside {
            (column, 0.0, r.pitch, p.opts.len().max(1))
        } else {
            let pitch = r.pitch.max(p.widest(m) + m.px(PART)).max(target);
            (0.0, m.px(UNDER), pitch, (room / pitch).floor().max(1.0) as usize)
        };
        let mut opts = vec![];
        let mut bottom = target;
        for (i, opt) in p.opts.into_iter().enumerate() {
            let (x, y) = (x0 + (i % per) as f64 * pitch, y0 + (i / per) as f64 * m.px(TALL));
            bottom = y + m.px(TALL);
            opts.push(Placed { opt, x, y, width: pitch });
        }
        let base = m.px(if r.beside { TALL_BASE } else { 28.0 });
        let choice = Choice {
            name: p.name,
            opts,
            specimens: true,
            tail: false,
            base,
            gauge: None,
            switch: None,
        };
        return Some((bottom, choice));
    }
    // one control at every width: words that do not fit the window are a list in full screen too (line 058)
    if p.fits(m, r.column, room.min(m.px(WINDOW_ROOM))).is_none() && !p.spread {
        if let Some(short) = p.short.take() {
            p.opts = short;
            p.tail = true;
        }
    }
    // the one in use alone ends in an ellipsis where the line ends, its list's arrow after it
    if p.tail {
        let n = ((room - column - m.px(AIR)) / m.cw).floor().max(4.0) as usize;
        for o in p.opts.iter_mut().filter(|o| cells(&o.word) > n) {
            o.word = format!("{}\u{2026}", crate::scrub::cut(&o.word, n - 1));
        }
    }
    // every option stays visible in a narrow window, its target with it: under the options before it where half the
    // room is theirs, else under the name
    let gap = m.px(AIR);
    let fits = p.fits(m, r.column, room);
    let hangs = fits.is_some() || (p.spread && column <= room / 2.0);
    let lines = p.more_lines() as f64 * m.px(LINE);
    let (x0, mut y) = if hangs { (column, 0.0) } else { (0.0, target + lines) };
    let mut x = x0;
    let mut opts = vec![];
    for opt in p.opts {
        let width = opt.width(m, fits.unwrap_or(gap));
        if x > x0 && x + width > room + 2.0 * gap {
            x = x0;
            y += target;
        }
        opts.push(Placed { opt, x, y, width });
        x += width + gap;
    }
    let choice = Choice {
        name: p.name,
        opts,
        specimens: false,
        tail: p.tail,
        base: m.px(28.0),
        gauge: None,
        switch: None,
    };
    Some(((y + target).max(target + lines), choice))
}

/// Where a row of options is drawn: its words' left edge, its top, its list's box, where the row ends (before the
/// page's word, where one stands at its end), its place among the picks, whether it is lit and whether the list holds
/// the keys.
pub(super) struct At {
    pub x: f64,
    pub top: f64,
    pub area: Area,
    pub end: f64,
    pub pick: Option<usize>,
    pub on: bool,
}

pub(super) fn draw(pen: &mut Pen, c: &Choice, at: At) {
    let m = *pen.m;
    let base = at.top + c.base;
    for (i, line) in c.name.lines().enumerate() {
        let b = base + i as f64 * m.px(LINE);
        pen.text(at.x, b, line, Size::Main, pen.t.ink, at.on);
    }
    if let Some((on, sx, sy)) = c.switch {
        let (x, y) = (at.x + sx, at.top + sy);
        let w = super::layout::switch_at(pen, on, x, y + m.px(28.0));
        // a click on the switch turns it over where the row stands (the settings list's page beside it); a click
        // elsewhere on the row is the row's, whose Enter turns it over too (line 148). The option is the side it
        // turns to: 0 off, 1 on
        if let Some(n) = at.pick {
            let (top, bottom) = (y.max(at.area.top), (y + m.row()).min(at.area.bottom));
            pen.hit(x - m.px(AIR), top, w + 2.0 * m.px(AIR), bottom - top, Target::Option(n, usize::from(!on)));
        }
    }
    if let Some((g, gx, gy)) = &c.gauge {
        let (x, y) = (at.x + gx, at.top + gy);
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
    for placed in &c.opts {
        let (x, y) = (at.x + placed.x, at.top + placed.y);
        let high = if c.specimens {
            specimen_at(pen, &placed.opt, x, y);
            m.px(TALL)
        } else {
            if c.tail {
                // the value in use ends before its list's arrow and the air before it, in a list of any width
                let reach = (m.px(16.0) * 12.0 / 16.0).round();
                let room = at.end - reach - m.px(AIR) - x - placed.opt.unit_w(&m);
                let cut = Opt {
                    word: pen.fit(&placed.opt.word, placed.opt.size, room),
                    ..placed.opt.clone()
                };
                word_at(pen, &cut, x, y + m.px(28.0), false);
            } else {
                word_at(pen, &placed.opt, x, y + m.px(28.0), true);
            }
            m.row()
        };
        if let Some(n) = at.pick.filter(|_| !c.tail) {
            let (top, bottom) = (y.max(at.area.top), (y + high).min(at.area.bottom));
            pen.hit(x - m.px(AIR), top, placed.width, bottom - top, Target::Option(n, placed.opt.k));
        }
    }
    if c.tail {
        let muted = pen.t.muted;
        pen.opens_at(at.end, (base - m.px(6.0)).floor(), muted);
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

/// A word among words, from its place's left edge: the first of every row stands on the page's column. The one in use
/// wears the line where it stands among others (`among`); alone before its list's arrow it is the accent alone.
fn word_at(pen: &mut Pen, o: &Opt, x: f64, base: f64, among: bool) {
    let m = *pen.m;
    let used = o.on;
    let color = if used { pen.t.accent } else { pen.t.muted };
    let w = pen.text(x, base, &o.word, o.size, color, false);
    if used && among {
        pen.fill(x.round(), base + m.px(5.0), w, 2.0, color);
    }
    pen.text(x + w + m.px(AIR / 2.0), base, &o.unit, Size::Small, pen.t.muted, false);
}

/// A specimen over its caption, both from its column's left edge; a value with no specimen of its own is its word.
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

    fn named(name: &str) -> Parts {
        Parts {
            name: name.to_string(),
            opts: vec![word("on", 0, true), word("off", 1, false)],
            specimens: false,
            slots: 2,
            short: None,
            tail: false,
            spread: false,
            gauge: None,
            switch: None,
        }
    }

    /// v0.176.3: a name past the page's column goes on a second line, so its options stand on the column.
    /// A list's row: its name, the value in use at the column, the arrow of the list behind it.
    fn listed_row(value: &str) -> Choice {
        Choice {
            name: "output".to_string(),
            opts: vec![Placed {
                opt: word(value, 0, true),
                x: 200.0,
                y: 0.0,
                width: 0.0,
            }],
            specimens: false,
            tail: true,
            base: 28.0,
            gauge: None,
            switch: None,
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

    #[test]
    fn a_name_longer_than_the_column_takes_a_second_line() {
        let m = Metrics::SHEET;
        let mut p = named("app icons (the tray)");
        p.wrap(&m, m.px(super::super::layout::STOP_LEAST));
        assert_eq!(p.name, "app icons\n(the tray)");
        assert_eq!(
            (p.more_lines(), p.column(&m, m.px(super::super::layout::STOP_LEAST))),
            (1, m.px(super::super::layout::STOP_LEAST))
        );
        let mut short = named("tap to click");
        short.wrap(&m, m.px(super::super::layout::STOP_LEAST));
        assert_eq!((short.name.as_str(), short.more_lines()), ("tap to click", 0));
        let mut one = named("supercalifragilisticexpialidocious");
        one.wrap(&m, m.px(super::super::layout::STOP_LEAST));
        assert_eq!(one.more_lines(), 0, "one long word keeps its line");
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
