//! Where a list's rows go (#a6-home-redesign): the rows come in made (scene::rows_of says what is on the screen),
//! and this module places and draws them in their box. It never sees the app.
use super::{
    cells, choice, cut_middle, frame, screens, Area, End, Icon, ListBox, Mark, Pen, PictureAt, Row, Scrolled, Shape, Size, Step, Target, DRAWN, DRAWN_AIR, K,
    ROW, ROW_MAX,
};

/// The grid's lengths, in the sheets' pixels (R9): what 1b's grid makes one place of.
/// The least a group's second words' column stands from the list's edge.
const COLUMN_LEAST: f64 = 176.0;
/// The air before a group's longest name and after it, to its second words' column.
const NAME_AIR: f64 = 24.0;
/// How far a row's end stands in from its list's right edge.
pub(super) const END_INSET: f64 = 12.0;
/// From a row's middle down to its words' baseline.
const BASELINE: f64 = 6.0;
/// The air left of what stands at a row's end: the chevron, a key, a value.
const END_AIR: f64 = 8.0;
/// The least air between a name and its value.
const VALUE_AIR: f64 = 16.0;

/// The value stop (line 066; B's rule 1), from where a page's names start: 200 (248 in the window) on every page, for
/// values, picks, gauges and switches alike. A name is one line of 18 letters; a longer one takes two.
pub(super) const STOP_LEAST: f64 = 200.0;

/// The page's one value stop.
pub(super) fn value_stop(m: &super::Metrics) -> f64 {
    m.px(STOP_LEAST)
}

/// Where a row with a picture starts its name, from the list's edge: the one other left edge (line 065).
const PICTURE_NAME: f64 = 47.0;

impl Pen<'_> {
    /// A row's icon in the margin (lines 063, 065): a drawing under the menu sign, the name where every name starts;
    /// a picture from the margin line, the name at the picture's edge. How far past `x` the name starts. A list whose
    /// names start nearer its margin line than a list's pad (a page beside home's list) keeps the drawing that far
    /// left of its names, in the margin before the line (the owner's photo of v0.236.1: icons over the names).
    fn margin_icon(&mut self, icon: &Icon, c: &Placed, side: f64) -> f64 {
        let m = *self.m;
        match icon {
            Icon::Drawn(_) => {
                let at = c.area.left.min(c.x - m.px(Shape::LIST.pad)).max(c.area.from);
                self.row_icon(icon, at, c.mid, 0.0, 0.0, c.on);
                0.0
            }
            _ => {
                self.row_icon(icon, c.area.left, c.mid, side, 0.0, c.on);
                (c.area.left + m.px(PICTURE_NAME) - c.x).max(0.0)
            }
        }
    }

    /// A row's sign in the margin (lines 052, 053, 062): the tick of the one in use, a live dot, a cross; a ring is
    /// never drawn.
    fn margin_sign(&mut self, sign: &str, c: &Placed, base: f64) {
        let (t, g) = (self.t, self.glyphs);
        let (glyph, color) = match sign {
            "dot" => (g.dot, t.accent),
            "check" => (crate::ui::CHECK, t.accent),
            "cross" => (crate::ui::CROSS, t.alarm),
            _ => return,
        };
        let x = c.area.left + ((self.m.px(16.0) - self.width(glyph, Size::Main)) / 2.0).round();
        self.text(x, base, glyph, Size::Main, color, false);
    }
}

/// The "N more" line's height under a cut list, and its baseline from the list's foot (line 070).
pub(super) const MORE_FOOT: f64 = 24.0;
pub(super) const MORE_BASE: f64 = 17.0;
/// The lit row's bar at the list's edge (line 068).
const LIT_BAR: f64 = 3.0;
/// The chevron's box at the desk's size: its stroke reaches 12 of its 16 (line 027).
const CHEVRON: f64 = 16.0;

impl Pen<'_> {
    /// The "opens" chevron (line 028), its stroke ending at `right` and its middle on `mid`; the room it takes.
    pub(super) fn opens_at(&mut self, right: f64, mid: f64, color: super::Rgb) -> f64 {
        let side = self.m.px(CHEVRON);
        let reach = (side * 12.0 / 16.0).round();
        self.drawn("opens", right - reach, (mid - side / 2.0).round(), side, color);
        reach
    }
}

/// A switch (lines 046, 060): two cells and one word, off then on. On, both cells and the word in the accent; off, the
/// first cell in the unlit tone, the second empty, and the word muted. Its state shows three ways: the filled cell, its
/// color and the word. Drawn from `x`, its baseline on `base`; its width.
pub(super) fn switch_at(pen: &mut Pen, on: bool, x: f64, base: f64) -> f64 {
    let (m, g, t) = (*pen.m, pen.glyphs, pen.t);
    let unlit = spark_theme::contrast::unlit(t.muted, t.panel, t.lit);
    if on {
        pen.text(x, base, &g.gauge_on.repeat(2), Size::Main, t.accent, false);
    } else {
        pen.text(x, base, g.gauge_on, Size::Main, unlit, false);
        pen.text(x + m.cw, base, g.gauge_off, Size::Main, unlit, false);
    }
    let (word, color) = if on { ("on", t.accent) } else { ("off", t.muted) };
    3.0 * m.cw + pen.text(x + 3.0 * m.cw, base, &spark_theme::lang::tr(word), Size::Main, color, false)
}

/// Where a list is drawn and how: its area, the row lit, its rows' shape, how many rows it is scrolled by, and its
/// name among the frame's lists.
pub(super) struct ListSpec {
    pub area: Area,
    pub lit: Option<usize>,
    pub shape: Shape,
    pub scroll: usize,
    pub key: String,
}

/// What a row is drawn with once it is placed: its box, its words' start and end, the list's second words' column,
/// and whether it is lit.
#[derive(Clone, Copy)]
struct Placed {
    area: Area,
    shape: Shape,
    /// Where its words start and where what ends it stands.
    x: f64,
    end: f64,
    right: f64,
    top: f64,
    h: f64,
    /// Its middle, on a whole pixel.
    mid: f64,
    /// Where the group's second words stand, from the list's left edge.
    column: f64,
    pick: Option<usize>,
    on: bool,
    /// The lit row's name is bold, but in a quiet list.
    bold: bool,
    /// Every key keeps the chevron's room.
    beside: bool,
}

impl Placed {
    /// A click reaches no further than the list's box.
    fn inside(&self, y: f64) -> f64 {
        y.max(self.area.top).min(self.area.bottom)
    }
}

/// A list drawn in its box: the rows in view, the lit one filled (its name underlined while the list holds the
/// keys). A list longer than its box is cut at the box's edge, a part of the next row in view: no bar says it. `key`
/// names the list, so it keeps its place from frame to frame; how far it is scrolled is given back.
pub(super) fn list(pen: &mut Pen, rows: &[Row], spec: ListSpec) -> f64 {
    let anchor = spec.lit;
    list_at(pen, rows, spec, anchor)
}

/// A click lights the new file now, keeping the previous row's wrap and scroll until the second click.
pub(super) fn list_at(pen: &mut Pen, rows: &[Row], spec: ListSpec, anchor: Option<usize>) -> f64 {
    let ListSpec {
        area,
        lit,
        shape,
        scroll: lines,
        key,
    } = spec;
    let m = *pen.m;
    let files = rows.iter().any(|r| matches!(r.k, K::File { .. }));
    let total: f64 = rows.iter().map(|r| r.h).sum();
    let foot = foot_of(&m, rows, area, shape);
    let area = Area {
        bottom: area.bottom - foot,
        ..area
    };
    let view = area.bottom - area.top;
    let width = area.right - area.left;
    let off = scrolled(&m, rows, anchor, width, view, lines, pen.was.iter().find(|w| w.key == key));
    pen.lists.push(ListBox {
        x: area.from,
        y: area.top,
        w: area.to - area.from,
        h: view,
        most: (total - view).max(0.0),
        at: Scrolled {
            key,
            off,
            lines,
            lit: anchor,
            width,
            view,
        },
    });
    pen.steps.push(Step::Clip {
        x: area.from,
        y: area.top,
        w: area.to - area.from,
        h: view,
    });
    let said = pen.column.take();
    let quiet = std::mem::take(&mut pen.quiet);
    // where a row has both a key and the chevron, every key keeps the chevron's room, so the keys stand in one line
    let beside = rows.iter().any(|r| matches!(&r.k, K::One { tail: true, key, .. } if !key.is_empty()));
    let mut column = said.unwrap_or_else(|| page_column(pen, shape));
    let mut end = (area.right - m.px(if shape.two && shape.narrow { 4.0 } else { END_INSET })).min(area.left + m.px(ROW_MAX));
    let shown = in_view(rows, area, off);
    let mut y = area.top - off;
    for (at, row) in rows.iter().enumerate() {
        if files && (matches!(row.k, K::Head(..)) || at == 0) {
            (column, end) = file_columns(pen, &rows[at..], area);
        }
        let (top, h) = (y, row.h);
        y += h;
        if !shown[at] {
            continue;
        }
        let on = row.pick.is_some() && row.pick == lit;
        lit_bar(pen, area, top, h, row.pick, on, quiet);
        let c = Placed {
            area,
            shape,
            x: area.left + m.px(shape.pad),
            // a column of names keeps its room for the names; in a wide window what ends a row stays beside its name
            end,
            right: area.right,
            top,
            h,
            // on a whole pixel: a row of an odd height would set its words half a pixel down, blurred. A name on
            // several lines (scene::lines_apart) sets each line 24 px under the one before: its first line at the
            // foot of its row, the lines after it at the head of theirs
            mid: match lines_of(rows, at) {
                Lines::First => (top + h - m.px(12.0)).floor(),
                Lines::After => (top + m.px(12.0)).floor(),
                Lines::Alone => (top + h / 2.0).floor(),
            },
            column,
            pick: row.pick,
            on,
            bold: on && !quiet,
            beside,
        };
        draw_row(pen, &row.k, &c);
    }
    let over = std::mem::take(&mut pen.over);
    pen.steps.extend(over);
    pen.steps.push(Step::Unclip);
    if foot > 0.0 {
        more_line(pen, rows, area, shape, off);
    }
    off
}

enum Lines {
    Alone,
    First,
    After,
}

/// Where a row stands among the lines of one name (scene::lines_apart): the lines after its first are K::Then.
fn lines_of(rows: &[Row], at: usize) -> Lines {
    if matches!(rows[at].k, K::Then(_)) {
        Lines::After
    } else if rows.get(at + 1).is_some_and(|next| matches!(next.k, K::Then(_))) {
        Lines::First
    } else {
        Lines::Alone
    }
}

/// The room of the "N more" line: a list cut at its foot ends on one muted line that says how many rows follow (line
/// 070); it keeps its room while the list is scrolled to its end, so nothing moves.
fn foot_of(m: &super::Metrics, rows: &[Row], area: Area, shape: Shape) -> f64 {
    let files = rows.iter().any(|r| matches!(r.k, K::File { .. }));
    let total: f64 = rows.iter().map(|r| r.h).sum();
    if total > area.bottom - area.top && !shape.still && !files {
        m.px(MORE_FOOT)
    } else {
        0.0
    }
}

/// Which rows a list draws in `area`, scrolled by `off`, as list() does: what takes a row's click asks here, so a row
/// not drawn takes none.
pub(super) fn drawn(m: &super::Metrics, rows: &[Row], area: Area, shape: Shape, off: f64) -> Vec<bool> {
    let area = Area {
        bottom: area.bottom - foot_of(m, rows, area, shape),
        ..area
    };
    in_view(rows, area, off)
}

/// The rows drawn in a list's box, the "N more" line's room already taken from it.
fn in_view(rows: &[Row], area: Area, off: f64) -> Vec<bool> {
    let view = area.bottom - area.top;
    let mut y = area.top - off;
    let mut out = Vec::with_capacity(rows.len());
    for (at, row) in rows.iter().enumerate() {
        let (top, h) = (y, row.h);
        y += h;
        // a row is drawn whole or not at all (cyan, v0.231: half a row under "mais 3"); one taller than the box is cut,
        // and so is one that stops at the list's foot by itself
        let whole = top >= area.top - 0.5 && top + h <= area.bottom + 0.5;
        if top + h <= area.top || top >= area.bottom || (!whole && h <= view + 0.5 && !cuts_itself(&row.k)) {
            out.push(false);
            continue;
        }
        // a heading is drawn only with a row of its own whole under it (cyan, v0.231: "network" alone over "14 more"),
        // or one that stops at the foot by itself, its top in view
        if matches!(row.k, K::Head(..)) {
            let mut below = y;
            let first = rows[at + 1..].iter().find(|r| {
                below += r.h;
                !matches!(r.k, K::Gap(_) | K::Rule)
            });
            let alone = first.is_some_and(|r| match &r.k {
                K::Head(..) => false,
                k if cuts_itself(k) => below - r.h >= area.bottom,
                _ => below > area.bottom + 0.5,
            });
            if alone {
                out.push(false);
                continue;
            }
        }
        out.push(true);
    }
    out
}

/// A row that stops at its list's foot by itself: the screens and their workspaces leave out what the foot would cut,
/// a month its last weeks, a file's picture or text what is past it. The list draws it though it is not whole.
fn cuts_itself(k: &K) -> bool {
    matches!(k, K::Desk(_) | K::Month(_) | K::Map(_) | K::Shown { .. })
}

/// "16 more" under a cut list: the rows whose foot is past the list's (line 070). A list of pages names them too, when
/// they fit on the line: "5 more: notifications, power" (line 136).
fn more_line(pen: &mut Pen, rows: &[Row], area: Area, shape: Shape, off: f64) {
    let m = *pen.m;
    let mut y = area.top - off;
    let mut cut = vec![];
    for (at, r) in rows.iter().enumerate() {
        let under = y > area.bottom + 0.5;
        y += r.h;
        // a note or a fact on several lines is one row to a person: its air and the lines after its first, where that
        // one is under the foot too, are not counted again
        let goes_on = match (&r.k, at.checked_sub(1).map(|b| &rows[b].k)) {
            (K::Words(text, ..), _) if text.is_empty() => true,
            (K::Words(..), Some(K::Words(before, ..))) => under && !before.is_empty(),
            (K::Pair(label, _), Some(K::Pair(..))) => under && label.is_empty(),
            // a wrapped name's next line is the same row, lit and clicked as it (group six: "61 more" in pt_BR where
            // en said "51 more" over the same rows)
            _ => matches!(r.k, K::Then(_)),
        };
        if y > area.bottom + 0.5 && !goes_on && !matches!(r.k, K::Gap(_) | K::Rule | K::Head(..)) {
            cut.push(match &r.k {
                K::One { name, .. } => name.as_str(),
                _ => "",
            });
        }
    }
    if cut.is_empty() {
        return;
    }
    let left = area.left + m.px(shape.pad);
    let mut words = spark_theme::lang::trf("%s more", &cut.len().to_string());
    let named = format!("{words}: {}", cut.join(", "));
    if shape.names_cut && cut.iter().all(|n| !n.is_empty()) && pen.width(&named, Size::Small) <= area.right - left - m.px(shape.pad) {
        words = named;
    }
    let muted = pen.t.muted;
    pen.text(left, area.bottom + m.px(MORE_BASE), &words, Size::Small, muted, false);
}

/// A page's one value stop (line 066), from the list's edge: the same on every page, so a search or a live row never
/// moves it. A list of files keeps a column a group, as its body does (line 026).
fn page_column(pen: &Pen, shape: Shape) -> f64 {
    pen.m.px(shape.pad) + value_stop(pen.m)
}

/// Keep a group's size and day together. A long name can use the rest of the pane,
/// while short names keep their facts nearby even on a large screen.
fn file_columns(pen: &Pen, rows: &[Row], area: Area) -> (f64, f64) {
    let m = pen.m;
    let (mut names, mut facts) = (0_f64, 0_f64);
    for row in rows
        .iter()
        .skip(usize::from(matches!(rows[0].k, K::Head(..))))
        .take_while(|r| !matches!(r.k, K::Head(..)))
    {
        if let K::File { name, dir, what, when, .. } = &row.k {
            names = names.max((cells(name) + usize::from(*dir)) as f64 * m.cw);
            let day = if when.is_empty() {
                0.0
            } else {
                pen.width(when, Size::Small) + m.px(VALUE_AIR)
            };
            facts = facts.max(pen.width(what, Size::Small).min(m.px(COLUMN_LEAST)) + day);
        }
    }
    let start = m.px(NAME_AIR) + m.px(DRAWN) + m.px(DRAWN_AIR);
    let natural = (start + names + m.px(VALUE_AIR)).max(m.px(COLUMN_LEAST));
    let end = (area.right - m.px(END_INSET)).min(area.left + (natural + facts).max(m.px(ROW_MAX)));
    (natural.min(end - area.left - facts).max(start + 6.0 * m.cw), end)
}

/// Set the height before scrolling and hit testing. The whole name is one row and
/// the lines below the first use the space under the size and day too.
pub(super) fn wrap_file(pen: &Pen, rows: &mut [Row], area: Area, lit: Option<usize>) {
    let Some(at) = lit.and_then(|n| rows.iter().position(|r| r.pick == Some(n))) else {
        return;
    };
    let first = rows[..at].iter().rposition(|r| matches!(r.k, K::Head(..))).unwrap_or(0);
    let (column, end) = file_columns(pen, &rows[first..], area);
    let m = pen.m;
    let row = &mut rows[at];
    let K::File {
        name, lines, dir, what, when, ..
    } = &mut row.k
    else {
        return;
    };
    let x = area.left + m.px(NAME_AIR) + m.px(DRAWN) + m.px(DRAWN_AIR);
    let day = if when.is_empty() {
        0.0
    } else {
        pen.width(when, Size::Small) + m.px(VALUE_AIR)
    };
    let stop = if what.is_empty() { end - day } else { area.left + column - m.px(VALUE_AIR) };
    let width = |right: f64| ((right - x) / m.cw).floor().max(4.0) as usize - usize::from(*dir);
    if cells(name) > width(stop) {
        *lines = crate::files::name_lines(name, width(stop), width(end)).into_iter().map(str::to_owned).collect();
        row.h += (lines.len() - 1) as f64 * m.px(24.0);
    }
}

/// The lit row's bar fills the line end to end, and the whole of a row that can be lit takes the click. A quiet list's
/// lit row keeps the ground alone.
fn lit_bar(pen: &mut Pen, area: Area, top: f64, h: f64, pick: Option<usize>, on: bool, quiet: bool) {
    if on {
        let (lit, accent) = (pen.t.lit, pen.t.accent);
        pen.fill(area.from, top, area.to - area.from, h, lit);
        // the lit row's bar in the accent at the list's edge (line 068); its name wears no line (line 061)
        if !quiet {
            pen.fill(area.from, top, pen.m.px(LIT_BAR), h, accent);
        }
    }
    if let Some(n) = pick {
        pen.hit(
            area.from,
            top.max(area.top),
            area.to - area.from,
            (top + h).min(area.bottom) - top.max(area.top),
            Target::Pick(n),
        );
    }
}

/// Small muted words, in ink on the lit row: muted there falls under 4.5 to 1 (line 150).
fn small(t: super::Tones, on: bool) -> super::Rgb {
    if on {
        t.ink
    } else {
        t.muted
    }
}

/// One row, by what it is.
fn draw_row(pen: &mut Pen, k: &K, c: &Placed) {
    match k {
        K::Gap(_) => {}
        K::Then(line) => draw_row(pen, line, c),
        K::Rule => {
            let (m, lit) = (*pen.m, pen.t.lit);
            pen.fill(c.area.left, c.top + m.px(8.0), c.right - c.area.left, 1.0, lit);
        }
        K::Color(name, hex, color) => color_row(pen, c, name, hex, *color),
        K::Palette(name, colors) => palette_row(pen, c, name, colors),
        K::Head(text, group) => head(pen, c, text, group.as_ref()),
        K::Dest(name, words, icon) => dest(pen, c, name, words, icon),
        K::App(name, role, icon, id) => app_row(pen, c, name, role, icon.as_ref(), id),
        K::One { .. } => one(pen, c, k),
        K::Words(text, size, muted, bold) => words(pen, c, text, *size, *muted, *bold),
        K::Pair(label, value) => pair(pen, c, label, value),
        K::Fact(label, value) => fact(pen, c, label, value),
        K::Stated(name, value) => stated(pen, c, name, value),
        K::Link(name, value) => {
            let (m, t) = (*pen.m, pen.t);
            pen.opens_at(c.end, c.mid, t.muted);
            let _ = m;
            stated(pen, c, name, value);
        }
        K::Aside(inner, word) => {
            let (m, t) = (*pen.m, pen.t);
            let base = c.mid + m.px(BASELINE);
            let w = pen.text_end(c.end, base, word, Size::Small, t.muted, false);
            let mut c = *c;
            c.end -= w + m.air(END_AIR);
            draw_row(pen, inner, &c);
        }
        K::Choice(ch) => choice::draw(
            pen,
            ch,
            choice::At {
                x: c.x,
                top: c.top,
                area: c.area,
                end: c.end,
                pick: c.pick,
                on: c.on,
            },
        ),
        K::Map(map) => screens::draw(
            pen,
            map,
            screens::At {
                top: c.top,
                h: c.h,
                area: c.area,
                pick: c.pick,
                on: c.on,
            },
        ),
        K::Month(mo) => frame::draw_month(pen, mo, c.x, c.top, c.right - c.x, c.area.bottom),
        K::Desk(d) => frame::draw_desk(pen, d, c.x, c.top, c.right - c.x, c.area.bottom),
        K::Name { icon, name, what } => large_name(pen, c, icon.as_ref(), name, what),
        K::Facts(pairs) => facts(pen, c, pairs),
        K::Identity(icon, name, lines) => identity(pen, c, icon.as_ref(), name, lines),
        K::File { .. } => file(pen, c, k),
        K::Shown {
            picture,
            lines,
            say,
            large: true,
        } => shown_large(pen, c, picture.as_ref(), lines, say),
        K::Shown { picture, lines, say, .. } => shown_boxed(pen, c, picture.as_ref(), lines, say),
    }
}

fn color_row(pen: &mut Pen, c: &Placed, name: &str, hex: &str, color: [u8; 3]) {
    // the swatch stands in the sign's column and the name where every row's name starts (group five: x 48, not 32)
    let (m, t, x, mid) = (*pen.m, pen.t, c.x, c.mid);
    let chip = m.px(18.0);
    pen.fill(c.area.left, (mid - chip / 2.0).round(), chip, chip, color);
    let label = x;
    let bound = c.right - m.px(8.0);
    let word = pen.fit(name, Size::Main, bound - label - m.sw * 8.0);
    pen.text(label, mid + m.up / 2.0, &word, Size::Main, t.ink, false);
    pen.text_end(bound, mid + m.sup / 2.0, hex, Size::Small, t.muted, false);
}

fn palette_row(pen: &mut Pen, c: &Placed, name: &str, colors: &[[u8; 3]]) {
    // on the page's value column, as a value is (line 144)
    let x = (c.area.left + c.column).max(c.x);
    let (m, top, h, mid) = (*pen.m, c.top, c.h, c.mid);
    let w = (c.right - x).max(0.0);
    pen.fill(x, top, w, h - m.px(12.0), colors[0]);
    let pad = m.px(12.0);
    let prompt = pen.text(x + pad, mid, ">", Size::Lead, colors[2], true);
    let sample = pen.fit(name, Size::Lead, w - prompt - 3.0 * pad);
    pen.text(x + prompt + 2.0 * pad, mid, &sample, Size::Lead, colors[1], false);
    let hues = &colors[2..];
    for (i, col) in hues.iter().enumerate() {
        let edge = |n: usize| (w * n as f64 / hues.len() as f64).round();
        pen.fill(x + edge(i), top + h - m.px(20.0), edge(i + 1) - edge(i), m.px(8.0), *col);
    }
}

/// A group's name, small and in the accent, as every list has it (v0.169); what follows a workspace's name (this one,
/// its screen) stands after it, muted, both cut to the room. One the list's edge would cut is left out: its rows say
/// where they are. One that takes a click is a finger high, its name still right over its rows.
fn head(pen: &mut Pen, c: &Placed, text: &str, group: Option<&(String, bool)>) {
    let (m, t, x, top, h, end) = (*pen.m, pen.t, c.x, c.top, c.h, c.end);
    let foot = top + h.max(m.px(36.0));
    let w = if foot - m.px(28.0) >= c.area.top && foot - m.px(6.0) <= c.area.bottom {
        // A saved app category is one literal name, even if it says "current" or contains a middle dot.
        let words;
        let (name, rest) = if group.is_some() {
            (text, "")
        } else {
            words = super::heading_said(&super::heading_words(text));
            super::heading_parts(&words)
        };
        let base = foot - m.px(12.0);
        let name = pen.fit(name, Size::Small, end - x);
        let w = pen.text(x, base, &name, Size::Small, t.accent, true);
        let rx = x + w + m.air(12.0);
        let rest = pen.fit(rest, Size::Small, end - rx);
        if cells(&rest) > 1 {
            w + m.air(12.0) + pen.text(rx, base, &rest, Size::Small, t.muted, false)
        } else {
            w
        }
    } else {
        0.0
    };
    if let Some((label, true)) = group {
        let (a, b) = (c.inside(top), c.inside(top + h));
        pen.across(x - m.px(6.0), a, w + m.px(12.0), b - a, Target::Head(label.to_string()));
    }
}

fn dest(pen: &mut Pen, c: &Placed, name: &str, words: &str, icon: &'static str) {
    let (m, t, on) = (*pen.m, pen.t, c.on);
    let base = c.mid + m.px(BASELINE);
    let x = c.x + if icon.is_empty() { 0.0 } else { pen.margin_icon(&Icon::Drawn(icon), c, 0.0) };
    pen.text(x, base, name, Size::Main, t.ink, c.bold);
    // every place opens a page: the chevron at the row's end, the words before it
    let end = c.end - pen.opens_at(c.end, c.mid, t.muted) - m.air(END_AIR);
    // a name longer than the column (pt_BR "espacos de trabalho") keeps a space before its words: the words give way
    let wx = (c.area.left + c.column).max(x + cells(name) as f64 * m.cw + m.cw);
    // no room for a letter and the ellipsis (40 points in a small window): no words, never an ellipsis on the chevron
    if end - wx >= 2.0 * m.sw {
        let words = pen.fit(words, Size::Small, end - wx);
        pen.text(wx, base, &words, Size::Small, small(t, on), false);
    }
}

fn app_row(pen: &mut Pen, c: &Placed, name: &str, role: &str, icon: Option<&Icon>, id: &str) {
    let (m, t, x, mid, on) = (*pen.m, pen.t, c.x, c.mid, c.on);
    let side = m.px(32.0);
    let mut nx = x;
    // a setting (no app id: settings' own list) opens its page: the chevron at the row's end
    let end = if id.is_empty() {
        c.end - pen.opens_at(c.end, mid, t.muted) - m.air(END_AIR)
    } else {
        c.end
    };
    if let Some(icon) = icon {
        nx += pen.margin_icon(icon, c, side);
    }
    let (nb, rb) = if role.is_empty() {
        (mid + m.px(6.0), 0.0)
    } else {
        (mid - m.px(5.0), mid + m.px(16.0))
    };
    let name = pen.fit(name, Size::Main, end - nx);
    pen.text(nx, nb, &name, Size::Main, t.ink, c.bold);
    if !role.is_empty() {
        let role = pen.fit(role, Size::Small, end - nx);
        pen.text(nx, rb, &role, Size::Small, small(t, on), false);
    }
    if c.shape.still {
        let area = c.area;
        pen.hit(
            area.from,
            c.top.max(area.top),
            area.to - area.from,
            (c.top + c.h).min(area.bottom) - c.top.max(area.top),
            Target::ListApp(id.to_string()),
        );
    }
}

/// A row of one line: its picture, its sign, its sample, its name, the words beside it; from its end backward the
/// chevron, the key, then the value or the control.
fn one(pen: &mut Pen, c: &Placed, k: &K) {
    let K::One {
        icon,
        sign,
        swatch,
        name,
        muted,
        words,
        end: at_end,
        tail,
        accent,
        key,
        signal,
        far,
    } = k
    else {
        return;
    };
    let (m, t, x, on) = (*pen.m, pen.t, c.x, c.on);
    // a value too long for its column keeps the row's size and takes the lines under its first, at the column: the
    // row is that much taller, its name, chevron and key on the first line (the designer, 2026-12-25)
    let line = m.ch * 1.2;
    let extra = if !words.is_empty() && c.h > m.row() + 1.0 {
        // whole lines only: a row taller by its spacing alone (the apps' "rows", 56) holds one line of words
        ((c.h - m.row()) / line + 0.01).floor() as usize
    } else {
        0
    };
    let mid = c.mid - extra as f64 * line / 2.0;
    let base = mid + m.px(BASELINE);
    let mut nx = x;
    match icon {
        // an app's tile in the gutter, 8 px clear of the name, which stays in the column every page has (group six)
        Some(pic @ (Icon::Picture(..) | Icon::Letter(..))) => {
            pen.row_icon(pic, x - m.px(8.0 + 28.0), mid, m.px(28.0), 0.0, on);
        }
        Some(icon) => nx += pen.margin_icon(icon, c, m.px(24.0)),
        None => {}
    }
    pen.margin_sign(sign, c, base);
    if !swatch.is_empty() {
        let s = m.px(12.0);
        for (i, col) in swatch.iter().take(6).enumerate() {
            pen.fill(nx + i as f64 * s, (mid - s / 2.0).round(), s, s, *col);
        }
        nx += swatch.len().min(6) as f64 * s + m.px(10.0);
    }
    let mut e = c.end;
    if *tail {
        // a dimmed row's chevron is dimmed with it
        e -= pen.opens_at(e, mid, if *muted { t.dim } else { t.muted }) + m.air(END_AIR);
    } else if c.beside && !key.is_empty() {
        e -= (m.px(CHEVRON) * 12.0 / 16.0).round() + m.air(END_AIR);
    }
    if !key.is_empty() {
        let w = pen.width(key, Size::Small) + 2.0 * m.air(8.0);
        pen.chip(e - w, base - m.px(15.0), w, m.px(21.0), if on { t.ground } else { t.lit });
        pen.text(e - w + m.air(8.0), base, key, Size::Small, t.ink, false);
        e -= w + m.air(END_AIR);
    }
    e = row_end(pen, c, at_end, e, nx, base, name);
    // a player's name ends at the row's end, where a device's state stands, and its title takes the width up to it;
    // any other row's words start at the column
    let wx = if *far && !words.is_empty() {
        e - pen.width(words, Size::Small).min((e - nx - 6.0 * m.cw - m.air(VALUE_AIR)).max(4.0 * m.sw))
    } else {
        // a long name (pt "caches de aplicativos", "perguntar ao spark") puts its words further, as far as they
        // still stand whole; a name past half the row is cut, as a process's long name is (a Debian install, 2026-12-25)
        let at = (c.area.left + c.column).max(nx);
        let whole = nx + pen.width(name, Size::Main) + m.air(VALUE_AIR) + if signal.is_some() { 2.0 * (m.cw + m.up.round()) } else { 0.0 };
        if words.is_empty() || whole <= at {
            at
        } else {
            let size = if c.shape.values && words.matches(crate::ui::SEP).count() < 2 {
                Size::Main
            } else {
                Size::Small
            };
            // a name of half the row or less is a label and stays whole (ask spark, what was typed cut after it)
            let keep = if whole - nx <= (e - nx) / 2.0 {
                pen.width(words, size).min(8.0 * m.cw)
            } else {
                pen.width(words, size)
            };
            whole.min(e - keep).max(at)
        }
    };
    // a Wi-Fi network's signal: the bar's icon after the name, a space after it, as tall as the text stands
    let mark = signal.map(|v| (crate::signal::icon(v.level), m.up.round()));
    let lock = signal.is_some_and(|v| v.lock);
    let mark_w = mark.map_or(0.0, |(_, side)| (m.cw + side) * if lock { 2.0 } else { 1.0 });
    let room = if words.is_empty() {
        e - nx
    } else {
        (wx - m.air(VALUE_AIR) - nx).max(6.0 * m.cw)
    } - mark_w;
    let ink = if *muted { t.muted } else { t.ink };
    let signed = |pen: &mut Pen, x: f64, base: f64| {
        if let Some((drawing, side)) = mark {
            let y = (base - m.px(BASELINE) - side / 2.0).round();
            pen.drawn(drawing, x + m.cw, y, side, ink);
            if lock {
                pen.drawn("lock", x + 2.0 * m.cw + side, y, side, ink);
            }
        }
    };
    // a row two rows high or more holds a name too long for one: cut at a word, the rest under it, a line a row
    // (line 164)
    if words.is_empty() && c.h >= 2.0 * m.row() && pen.width(name, Size::Main) > room {
        let lines = super::name_lines(&m, name, room, (c.h / m.row()).round() as usize);
        let first = base - (lines.len() - 1) as f64 * m.row() / 2.0;
        for (i, line) in lines.iter().enumerate() {
            let line = pen.fit(line, Size::Main, room);
            let y = first + i as f64 * m.row();
            let w = pen.text(nx, y, &line, Size::Main, ink, c.bold);
            if i + 1 == lines.len() {
                signed(pen, nx + w, y);
            }
        }
        return;
    }
    // the icon stands where the signal's characters stood: after the name, before " saved"
    let (head, rest) = if mark.is_some() { crate::signal::around(name) } else { (name.as_str(), "") };
    let name = pen.fit(&format!("{head}{rest}"), Size::Main, room);
    let (head, rest) = if name.starts_with(head) {
        name.split_at(head.len())
    } else {
        (name.as_str(), "")
    };
    let mut w = pen.text(nx, base, head, Size::Main, ink, c.bold);
    signed(pen, nx + w, base);
    w += mark_w;
    w += pen.text(nx + w, base, rest, Size::Main, ink, c.bold);
    // no room for a letter and the ellipsis before the row's end (a setting's words at 40 points in a small window):
    // no words, never an ellipsis on the chevron, as a place's
    let wx = wx.max(nx + w + m.air(VALUE_AIR));
    if !words.is_empty() && e - wx >= 2.0 * m.sw {
        // on a section's page and those it opens a row's one value is the text's size, as a fact's and a pick's
        // beside it: a device's paired, ip address's dns, a vpn profile's kind and state (the UI/UX manager and the
        // designer, 2026-12-25); in a list, home's finds, and a summary of three or more (a program's processes), the
        // smaller text
        let size = if c.shape.values && !*far && words.matches(crate::ui::SEP).count() < 2 {
            Size::Main
        } else {
            Size::Small
        };
        let ink = if *accent { t.accent } else { small(t, on) };
        if extra > 0 && size == Size::Main {
            // pt_BR "administrador, com sessao iniciada": whole, on the lines the row was given
            let lines = value_lines(words, ((e - wx) / m.cw).floor().max(8.0) as usize);
            for (i, l) in lines.iter().take(extra + 1).enumerate() {
                let l = pen.fit(l, size, e - wx);
                pen.text(wx, base + i as f64 * line, &l, size, ink, false);
            }
        } else {
            let words = pen.fit(words, size, e - wx);
            pen.text(wx, base, &words, size, ink, false);
        }
    }
}

/// What stands at a row's end, drawn back from `e`: a value, a switch. Where the row's name may end.
fn row_end(pen: &mut Pen, c: &Placed, at_end: &End, mut e: f64, nx: f64, base: f64, name: &str) -> f64 {
    let (m, t, on) = (*pen.m, pen.t, c.on);
    match at_end {
        End::None => {}
        End::Words(v) => {
            // the value keeps its room while the name keeps twelve letters: a day stands whole, a long title is cut
            let v = pen.fit(
                v,
                Size::Small,
                (e - nx - pen.width(name, Size::Main).min(12.0 * m.cw) - m.px(16.0)).max(4.0 * m.sw),
            );
            e -= pen.text_end(e, base, &v, Size::Small, small(t, on), false) + m.air(END_AIR);
        }
        End::Switch(is_on) => {
            let w = 3.0 * m.cw + pen.width(&spark_theme::lang::tr(if *is_on { "on" } else { "off" }), Size::Main);
            switch_at(pen, *is_on, e - w, base);
            e -= w + m.air(END_AIR);
        }
    }
    e
}

fn words(pen: &mut Pen, c: &Placed, text: &str, size: Size, muted: bool, bold: bool) {
    let (m, t) = (*pen.m, pen.t);
    let base = c.mid + if size == Size::Main { m.px(6.0) } else { m.px(5.0) };
    // words alone in a row reach the list's own edge: a page's wrapped lines are its measure, not ROW_MAX's
    let text = pen.fit(text, size, c.end.max(c.right - m.px(12.0)) - c.x);
    pen.text(c.x, base, &text, size, if muted { t.muted } else { t.ink }, bold);
}

/// A fact of a page: one look with every fact (the UI/UX manager, 2026-12-25), its name in the text's size and ink, its
/// value at the value column in the same size, muted; a long value's next lines under it at that column.
fn pair(pen: &mut Pen, c: &Placed, label: &str, value: &str) {
    if !label.is_empty() {
        return stated(pen, c, &spark_theme::lang::tr(label), value);
    }
    let (m, t, x) = (*pen.m, pen.t, c.x);
    let vx = (c.area.left + c.column).max(x);
    let value = pen.fit(value, Size::Main, (c.end - vx).max(4.0 * m.cw));
    pen.text(vx, c.mid + m.px(BASELINE), &value, Size::Main, t.muted, false);
}

fn fact(pen: &mut Pen, c: &Placed, label: &str, value: &str) {
    let (m, t, x) = (*pen.m, pen.t, c.x);
    let base = c.mid + m.px(5.0);
    let label = &spark_theme::lang::tr(label);
    let w = pen.text(x, base, label, Size::Small, t.muted, false);
    // a value longer than its room is cut in its middle: both its ends are kept
    let n = ((c.end - x - w - m.px(16.0)) / m.sw).floor().max(4.0) as usize;
    pen.text_end(c.end, base, &cut_middle(value, n), Size::Small, t.ink, false);
}

/// The lines a fact's value takes under its name when it cannot stand beside it: wrapped at the value column's room.
/// A value's lines of `n` cells at most: at its spaces, and a word longer than a line (an address,
/// github.com/forgewright-ai/spark-shell) after a slash, a dot or a dash where one falls, else at the line's end. Never
/// cut: a page's values, a pane's sentence and its facts (the designer, 2026-12-25)
pub(super) fn value_lines(value: &str, n: usize) -> Vec<String> {
    let n = n.max(1);
    // its words, a word longer than a line in pieces that fit
    // (a piece, whether it goes on from the one before with no space)
    let mut pieces: Vec<(String, bool)> = vec![];
    for word in value.split_whitespace() {
        let mut rest: Vec<char> = word.chars().collect();
        let mut glued = false;
        while rest.len() > n {
            let cut = rest[..n].iter().rposition(|c| matches!(c, '/' | '.' | '-')).map_or(n, |i| i + 1);
            pieces.push((rest[..cut].iter().collect(), glued));
            rest.drain(..cut);
            glued = true;
        }
        pieces.push((rest.into_iter().collect(), glued));
    }
    let mut out: Vec<String> = vec![];
    let mut line = String::new();
    for (p, glued) in pieces {
        let gap = usize::from(!glued);
        if !line.is_empty() && line.chars().count() + gap + p.chars().count() > n {
            out.push(std::mem::take(&mut line));
        } else if !line.is_empty() && !glued {
            line.push(' ');
        }
        line.push_str(&p);
    }
    if !line.is_empty() {
        out.push(line);
    }
    out
}

pub(super) fn fact_lines(m: &super::Metrics, value: &str, room: f64) -> usize {
    1 + value_lines(value, (room / m.cw).floor().max(8.0) as usize).len()
}

/// A fact among settings: its name in the text's size and ink, its value at the value column in the same size, muted.
/// A value too long for the line beside the name takes the lines under it, whole, at the value column.
fn stated(pen: &mut Pen, c: &Placed, name: &str, value: &str) {
    let (m, t, x) = (*pen.m, pen.t, c.x);
    let vx = (c.area.left + c.column).max(x);
    let line = m.ch * 1.2;
    if c.h > m.row() + 1.0 {
        let lines = value_lines(value, ((c.end - vx) / m.cw).floor().max(8.0) as usize);
        // the name's line and the value's, centered on the row: line k's middle at top + (k + 0.5) lines
        let top = c.mid - (lines.len() + 1) as f64 * line / 2.0;
        let at = |k: usize| (top + (k as f64 + 0.5) * line).round() + m.px(BASELINE);
        let name = pen.fit(name, Size::Main, c.end - x);
        pen.text(x, at(0), &name, Size::Main, t.ink, c.bold);
        for (i, l) in lines.iter().enumerate() {
            pen.text(vx, at(i + 1), l, Size::Main, t.muted, false);
        }
        return;
    }
    let base = c.mid + m.px(BASELINE);
    // the name is our word, whole where the row holds it: a long one (es "velocidad del enlace") puts its value
    // further, and the value is cut, never the name (the UI/UX manager, 2026-12-25)
    let value_w = pen.width(value, Size::Main).min(8.0 * m.cw);
    let name = pen.fit(
        name,
        Size::Main,
        (c.end - x - m.air(VALUE_AIR) - value_w).max(vx - m.air(VALUE_AIR) - x).max(6.0 * m.cw),
    );
    let w = pen.text(x, base, &name, Size::Main, t.ink, c.bold);
    let vx = vx.max(x + w + m.air(VALUE_AIR));
    let value = pen.fit(value, Size::Main, c.end - vx);
    pen.text(vx, base, &value, Size::Main, t.muted, false);
}

/// What a page in a wide window is about, in large type.
pub(super) fn name_height(lines: usize) -> f64 {
    if lines <= 1 {
        193.0
    } else {
        118.0 + 36.0 * (lines - 1) as f64
    }
}

fn large_name(pen: &mut Pen, c: &Placed, icon: Option<&Icon>, lines: &[String], what: &str) {
    let (m, t, top) = (*pen.m, pen.t, c.top);
    let mut nx = c.x;
    if let Some(icon) = icon {
        let side = m.px(64.0);
        pen.icon(icon, nx, top + m.px(58.0), side);
        nx += side + m.px(20.0);
    }
    let room = c.right - nx;
    let base = top + m.px(115.0);
    if let [name] = lines {
        let size = [Size::Title, Size::Title2, Size::Title3]
            .into_iter()
            .find(|s| pen.width(name, *s) <= room)
            .unwrap_or(Size::Title3);
        let n = (room / m.adv(size)).floor().max(4.0) as usize;
        pen.text(nx, base, &cut_middle(name, n), size, t.ink, false);
    } else {
        for (i, line) in lines.iter().enumerate() {
            pen.text(nx, top + m.px(40.0 + 36.0 * i as f64), line, Size::Title3, t.ink, false);
        }
    }
    let top = top + m.px(name_height(lines.len()) - 193.0);
    // what it is, on its line; longer, in the text's size on two (v0.176.3: cut mid-word)
    if pen.width(what, Size::Lead) <= room {
        pen.text(nx, top + m.px(165.0), what, Size::Lead, t.muted, false);
    } else {
        let lines = crate::ui::wrap(what, (room / m.cw).floor().max(8.0) as usize);
        for (i, line) in lines.iter().take(2).enumerate() {
            let line = if i == 1 && lines.len() > 2 { lines[1..].join(" ") } else { line.clone() };
            let line = pen.fit(&line, Size::Main, room);
            pen.text(nx, top + m.px(158.0 + 24.0 * i as f64), &line, Size::Main, t.muted, false);
        }
    }
}

fn facts(pen: &mut Pen, c: &Placed, pairs: &[(String, String)]) {
    let (m, t, top, right) = (*pen.m, pen.t, c.top, c.right);
    let mut fx = c.x;
    for (label, value) in pairs {
        if right - fx < 6.0 * m.cw {
            break;
        }
        let label = &spark_theme::lang::tr(label);
        pen.text(fx, top + m.px(28.0), label, Size::Small, t.muted, false);
        let value = pen.fit(value, Size::Main, right - fx);
        let w = pen.text(fx, top + m.px(54.0), &value, Size::Main, t.ink, false);
        fx += w.max(pen.width(label, Size::Small)).max(m.px(96.0)) + m.px(56.0);
    }
}

fn identity(pen: &mut Pen, c: &Placed, icon: Option<&Icon>, name: &str, lines: &[String]) {
    let (m, t, top) = (*pen.m, pen.t, c.top);
    let side = m.px(48.0);
    let mut nx = c.area.left;
    if let Some(icon) = icon {
        pen.icon(icon, nx, top + m.px(16.0), side);
        nx += side + m.px(12.0);
    }
    let name = pen.fit(name, Size::Main, c.end - nx);
    pen.text(nx, top + m.px(36.0), &name, Size::Main, t.ink, true);
    for (i, l) in lines.iter().enumerate() {
        pen.text(nx, top + m.px(56.0) + i as f64 * m.px(17.0), l, Size::Small, t.muted, false);
    }
}

/// A file or a folder: from the end backward its day; then the name, cut in its middle so its type stays, a folder's
/// slash after it, muted; then what it holds in the list's column.
fn file(pen: &mut Pen, c: &Placed, k: &K) {
    let K::File {
        name,
        lines,
        dir,
        what,
        when,
        mark,
        muted,
        icon,
    } = k
    else {
        return;
    };
    let (m, t, on, end) = (*pen.m, pen.t, c.on, c.end);
    let mid = (c.top + m.row() / 2.0).floor();
    let base = mid + m.px(BASELINE);
    pen.mark(*mark, c.x, mid);
    let x = c.x + pen.row_icon(&Icon::Drawn(icon), c.x, mid, 0.0, 0.0, on);
    if let (Some(n), true) = (c.pick, *mark != Mark::None) {
        let (a, b) = (c.inside(c.top), c.inside(c.top + c.h));
        pen.hit(c.area.from, a, (x - c.area.from).max(ROW), b - a, Target::Check(n));
    }
    let e = if when.is_empty() {
        end
    } else {
        end - pen.text_end(end, base, when, Size::Small, t.muted, false) - m.px(16.0)
    };
    let slash = if *dir { m.cw } else { 0.0 };
    let wx = (c.area.left + c.column).max(x + 6.0 * m.cw);
    let room = if what.is_empty() { e - x } else { wx - m.px(16.0) - x };
    let cells_wide = ((room - slash) / m.cw).floor().max(4.0) as usize;
    let ink = if *muted { t.muted } else { t.ink };
    let (w, last) = if lines.is_empty() {
        (pen.text(x, base, &cut_middle(name, cells_wide), Size::Main, ink, c.bold), base)
    } else {
        let mut last = (0.0, base);
        for (i, line) in lines.iter().enumerate() {
            let y = base + i as f64 * m.px(24.0);
            last = (pen.text(x, y, line, Size::Main, ink, c.bold), y);
        }
        last
    };
    if *dir {
        pen.text(x + w, last, "/", Size::Main, t.muted, false);
    }
    if !what.is_empty() {
        let what = pen.fit(what, Size::Small, e - wx);
        pen.text(wx, base, &what, Size::Small, t.muted, false);
    }
}

/// What a file shows on a page in large type: no box, the picture at the corner, the lines in the text's size.
fn shown_large(pen: &mut Pen, c: &Placed, picture: Option<&(String, Option<u32>)>, lines: &[String], say: &str) {
    let (m, t, x, top) = (*pen.m, pen.t, c.x, c.top);
    let (bw, bh) = (c.right - x, (top + c.h).min(c.area.bottom) - top);
    if let Some((file, wave)) = picture {
        pen.pictures.push(PictureAt {
            x,
            y: top,
            w: bw,
            h: if wave.is_some() { bh.min(m.px(140.0)) } else { bh },
            file: file.clone(),
            wave: *wave,
            corner: true,
        });
    } else if !lines.is_empty() {
        let pitch = m.px(26.0);
        for (i, l) in lines.iter().take((bh / pitch).floor().max(0.0) as usize).enumerate() {
            let l = pen.fit(l, Size::Main, bw);
            pen.text(x, top + m.up + i as f64 * pitch, &l, Size::Main, t.ink, false);
        }
    } else if !say.is_empty() {
        let say = pen.fit(say, Size::Main, bw);
        pen.text(x, top + m.up, &say, Size::Main, t.muted, false);
    }
}

/// What a file shows, in a box over its details.
fn shown_boxed(pen: &mut Pen, c: &Placed, picture: Option<&(String, Option<u32>)>, lines: &[String], say: &str) {
    let (m, t) = (*pen.m, pen.t);
    let (bx, by, bw, bh) = (c.area.left, c.top + m.px(16.0), c.right - c.area.left, c.h - m.px(16.0));
    pen.fill(bx, by, bw, bh, t.lit);
    if let Some((file, wave)) = picture {
        pen.pictures.push(PictureAt {
            x: bx,
            y: by,
            w: bw,
            h: bh,
            file: file.clone(),
            wave: *wave,
            corner: false,
        });
    } else if !lines.is_empty() {
        let n = ((bh - m.px(16.0)) / m.sh).floor().max(0.0) as usize;
        for (i, l) in lines.iter().take(n).enumerate() {
            let l = pen.fit(l, Size::Small, bw - m.px(24.0));
            pen.text(bx + m.px(12.0), by + m.px(8.0) + m.sup + i as f64 * m.sh, &l, Size::Small, t.ink, false);
        }
    } else if !say.is_empty() {
        let said = crate::ui::wrap(say, ((bw - m.px(24.0)) / m.sw).floor().max(8.0) as usize);
        let first = by + ((bh - said.len() as f64 * m.sh) / 2.0).round().max(m.px(8.0)) + m.sup;
        for (i, l) in said.iter().enumerate() {
            pen.text(bx + m.px(12.0), first + i as f64 * m.sh, l, Size::Small, t.muted, false);
        }
    }
}

/// How far a list is scrolled. It keeps the place it had in the frame before (a drag moves it there), moved by
/// what the app's own count of lines changed. When the lit row changes or its box resizes, the lit row is brought
/// into view: with the heading over it where both fit, and with a part of the next row under it, which says
/// the list goes on. A list drawn for the first time starts from the app's count of lines.
pub(super) fn scrolled(m: &super::Metrics, rows: &[Row], lit: Option<usize>, width: f64, view: f64, lines: usize, was: Option<&Scrolled>) -> f64 {
    let total: f64 = rows.iter().map(|r| r.h).sum();
    let most = (total - view).max(0.0);
    let (mut off, seek) = match was {
        Some(w) => (
            w.off + (lines as f64 - w.lines as f64) * m.ch,
            w.lit != lit || w.width != width || w.view != view,
        ),
        None => (lines as f64 * m.ch, true),
    };
    off = off.clamp(0.0, most);
    let Some(at) = lit.and_then(|n| rows.iter().position(|r| r.pick == Some(n))).filter(|_| seek) else {
        return off;
    };
    let top: f64 = rows[..at].iter().map(|r| r.h).sum();
    let bottom = top + rows[at].h;
    // a part of the row before and of the row after stays in view: the list is seen to go on
    let peek = m.px(24.0);
    // what frames the row from above comes into view with it
    let framed = (0..at).rev().take_while(|k| matches!(rows[*k].k, K::Head(..) | K::Gap(_))).last().unwrap_or(at);
    let head: f64 = rows[..framed].iter().map(|r| r.h).sum();
    let above = if framed < at && bottom - head <= view { head } else { (top - peek).max(0.0) };
    let kept = off;
    off = off.min(above);
    let under = if at + 1 < rows.len() { peek } else { 0.0 };
    if bottom + under > off + view {
        off = (bottom + under - view).min(top);
    }
    let off = off.clamp(0.0, most);
    // a list that did not have to move stands still: a click's row stays under the pointer for the second click
    if (off - kept).abs() < 0.5 && was.is_some() {
        return off;
    }
    whole_top(rows, off, most, bottom + under, view)
}

/// The box's top on a row's top (v0.176.3: a row cut under the rule showed the lower half of its words): the row
/// above in view whole where the lit row and what shows under it still fit, else not at all.
pub(super) fn whole_top(rows: &[Row], off: f64, most: f64, need: f64, view: f64) -> f64 {
    let (mut down, mut up, mut y) = (0.0, f64::INFINITY, 0.0);
    for r in rows {
        if y <= off + 0.5 {
            down = y;
        } else {
            up = y;
            break;
        }
        y += r.h;
    }
    if off - down < 0.5 {
        off
    } else if need <= down + view + 0.5 {
        down
    } else if up <= most + 0.5 {
        up.min(most)
    } else {
        off
    }
}
