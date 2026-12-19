//! The pad's shape, place and list, pure: what the mock-up drew, in numbers. Every length is in
//! logical pixels of the screen's usable area (the part sway gives the windows: the bar left out),
//! its origin at that area's top left corner; a pad on the bar stands in the bar's own room.

use serde_json::Value;

/// The lengths the pad is drawn with, at a text size: the mock-up's at 16 px (Monaspace Neon 12),
/// in proportion at any other. The air off an edge (WINPAD_GAP), the snapping distances and the grips stay as they are.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Metrics {
    /// A titled slot at its widest: the icon and 18 cells of title.
    pub slot_max: i32,
    /// A titled slot at its narrowest: the icon and 8 cells of title.
    pub slot_min: i32,
    /// An icon's square cell.
    pub tool: i32,
    /// A titled row's height.
    pub cell: i32,
    /// The band's height (WINPAD_BAND=on).
    pub band: i32,
    /// The grip's room before the cells, at a row's left and at a column's top: its line stands in the middle.
    pub lead: i32,
    /// Hide's room at the end of the cells.
    pub ctl: i32,
    /// An icon's side.
    pub icon: i32,
    /// The air between the pad and an edge: the windows' outer gap, WINPAD_GAP.
    pub gap: i32,
    /// How near an edge or a snapping point a drop snaps to it, and how near the pointer takes an edge in a drag.
    pub snap: i32,
    /// How far the pointer goes from an edge a drag has taken before it lets the edge go.
    pub unsnap: i32,
    /// A grip's width along each side and corner of the pad, outside it.
    pub grip: i32,
    /// The room beside the pad for a label.
    pub tip_room: i32,
    /// A label's height, and a row's in a group's list.
    pub tip: i32,
}

/// The pad's margin from an edge when WINPAD_GAP says none: the desktop's outer gap.
pub const GAP: i32 = 8;

impl Metrics {
    /// The lengths for text of `px` pixels: the mock-up's at 16.
    pub fn for_text(px: f64) -> Metrics {
        let k = if px.is_finite() && px > 0.0 { (px / 16.0).clamp(0.5, 3.0) } else { 1.0 };
        let s = |v: f64| (v * k).round() as i32;
        Metrics {
            slot_max: s(228.0),
            slot_min: s(132.0),
            tool: s(36.0),
            cell: s(40.0),
            band: s(24.0),
            lead: s(20.0),
            ctl: s(24.0),
            icon: s(24.0),
            gap: GAP,
            snap: 48,
            unsnap: 96,
            grip: 8,
            tip_room: s(360.0),
            tip: s(24.0),
        }
    }
}

/// What a cell shows: an app's icon alone (the default), or its name in a titled slot (PAD_SHOW=names, #a5-cascade).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub enum View {
    #[default]
    Icons,
    Names,
}

impl View {
    /// PAD_SHOW: names is the titled slots, icons or anything else the icons; when it is not there, the old
    /// WINPAD_VIEW (titles is names), as a pad started before spark-shell on wrote the new key reads it. The new wins.
    pub fn parse(show: Option<&str>, old: Option<&str>) -> View {
        let bare = |v: &str| v.trim().trim_matches(|c| c == '"' || c == '\'').to_ascii_lowercase();
        match (show.map(bare).filter(|v| !v.is_empty()), old.map(bare)) {
            (Some(v), _) => {
                if v == "names" {
                    View::Names
                } else {
                    View::Icons
                }
            }
            (None, Some(v)) if v == "titles" => View::Names,
            _ => View::Icons,
        }
    }
}

/// What the pad is asked to be: its view, the band, a column at a side (hide under the cells) or a row elsewhere
/// (hide at the first row's end), and the most width and height it takes; 0 for the width is as wide as the room
/// allows, 0 for the height as many rows as the windows need. On the bar it is one row of icons with no band and
/// no hide, in the room the bar keeps.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Want {
    pub view: View,
    pub band: bool,
    pub column: bool,
    pub bar: bool,
    pub w: i32,
    pub h: i32,
}

/// The pad's shape: the grip's room, the band when it is on, a grid of cells, and hide at the end. A row has the
/// band across its top and the grip's room at its left; a column the grip's room at its top and the band under it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Layout {
    pub view: View,
    pub band: bool,
    /// Hide under the cells, a column's end; else at the end of the first row.
    pub column: bool,
    /// On the bar: one row, no band, no hide, no grip to size it by.
    pub bar: bool,
    pub cols: i32,
    pub rows: i32,
    /// A cell's width and height: the icon's square, or a titled slot.
    pub cw: i32,
    pub ch: i32,
    pub w: i32,
    pub h: i32,
}

/// Where the cells begin, from the left and from the top: past the grip's room and the band.
fn lead(column: bool, band: bool, m: &Metrics) -> (i32, i32) {
    let band = if band { m.band } else { 0 };
    if column {
        (0, m.lead + band)
    } else {
        (m.lead, band)
    }
}

impl Layout {
    /// Where the cells begin from the left: past the grip's room in a row.
    pub fn left(&self, m: &Metrics) -> i32 {
        lead(self.column, self.band, m).0
    }

    /// Where the cells begin from the top: under the band in a row, under the grip's room and the band in a column.
    pub fn top(&self, m: &Metrics) -> i32 {
        lead(self.column, self.band, m).1
    }

    /// The band, across the pad: at a row's top, under a column's grip.
    pub fn band_rect(&self, m: &Metrics) -> Rect {
        Rect::new(0, if self.column { m.lead } else { 0 }, self.w, if self.band { m.band } else { 0 })
    }

    /// The grip's room: at a row's left under the band, across a column's top.
    pub fn lead_rect(&self, m: &Metrics) -> Rect {
        if self.column {
            Rect::new(0, 0, self.w, m.lead)
        } else {
            Rect::new(0, self.top(m), m.lead, self.h - self.top(m))
        }
    }
}

/// The cells' and hide's lengths: a cell's least width and its height, where the cells begin from the left and from
/// the top, hide's width and height.
fn parts(want: &Want, m: &Metrics) -> (i32, i32, i32, i32, i32, i32) {
    let (cw, ch) = match want.view {
        View::Icons => (m.tool, m.tool),
        View::Names => (m.slot_min, m.cell),
    };
    let (left, top) = lead(want.column, want.band, m);
    let (end_w, end_h) = match (want.bar, want.column) {
        (true, _) => (0, 0),
        (_, true) => (0, 1 + m.ctl),
        _ => (1 + m.ctl, 0),
    };
    (cw, ch, left, top, end_w, end_h)
}

/// How many columns and rows the asked width and height hold in the room, at least one each, and the width the
/// cells may take. The bar holds one row.
fn fit(want: &Want, room: (i32, i32), m: &Metrics) -> (i32, i32, i32) {
    let (cw, ch, left, top, end_w, end_h) = parts(want, m);
    let rw = room.0.max(left + cw + end_w);
    let rh = room.1.max(top + ch + end_h);
    let w = if want.w <= 0 { rw } else { want.w.min(rw) };
    let h = if want.h <= 0 { rh } else { want.h.min(rh) };
    let rows = if want.bar { 1 } else { ((h - top - end_h) / ch).max(1) };
    (((w - left - end_w) / cw).max(1), rows, w - left - end_w)
}

/// How many cells a pad asked `want` holds in the room: past it, an app's windows fold into one (`group`).
pub fn capacity(want: &Want, room: (i32, i32), m: &Metrics) -> usize {
    let (cols, rows, _) = fit(want, room, m);
    (cols * rows) as usize
}

/// The shape of a pad of `k` cells: the width sets the columns, the height the rows. Without a height, as many
/// columns as the width holds and the rows the cells need; with one, as many rows as it holds and the columns the
/// cells need, so a pad made two rows high is two rows. Never wider or taller than its whole cells; past them
/// (when grouping cannot fold enough), rows are added, but never on the bar, where `group` folds the rest into the
/// last cell. A titled slot takes 18 cells of title at most, shrunk evenly down to 8.
pub fn layout(k: usize, want: &Want, room: (i32, i32), m: &Metrics) -> Layout {
    let k = k.max(1) as i32;
    let (fit_cols, fit_rows, inner) = fit(want, room, m);
    let cols = if want.h > 0 && !want.bar {
        let rows = k.min(fit_rows);
        ((k + rows - 1) / rows).min(fit_cols)
    } else {
        k.min(fit_cols)
    };
    let rows = if want.bar { 1 } else { (k + cols - 1) / cols };
    let (_, ch, left, top, end_w, end_h) = parts(want, m);
    let cw = match want.view {
        View::Icons => m.tool,
        View::Names => (inner / cols).clamp(m.slot_min, m.slot_max),
    };
    Layout {
        view: want.view,
        band: want.band,
        column: want.column,
        bar: want.bar,
        cols,
        rows,
        cw,
        ch,
        w: left + cols * cw + end_w,
        h: top + rows * ch + end_h,
    }
}

/// One cell's worth: a window, or the windows of one app folded into one icon (a group). Their places in the
/// window list, oldest first.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Item {
    pub wins: Vec<usize>,
    /// The app id this cell is pinned to (#a4-pad-arrange): it stands with no window waiting.
    pub pin: Option<String>,
}

impl Item {
    pub fn group(&self) -> bool {
        self.wins.len() > 1
    }
}

/// The cells for windows of these apps (each window's app's name, oldest first) when `cap` cells hold them: each
/// window its own while they fit; else the app with the most windows folds into one icon, then the next, until they
/// fit (on a tie, the app whose window came first). A group stands where its oldest window would. Made big enough
/// again, each window has its own once more. With `rest`, where no cell can be added (the bar's one row), the
/// cells that are still too many fold into the last one: a group of several apps' windows.
pub fn group(names: &[String], cap: usize, rest: bool) -> Vec<Item> {
    let cap = cap.max(1);
    let mut folded: Vec<&str> = vec![];
    let mut count = names.len();
    while count > cap {
        let mut best: Option<(&str, usize)> = None;
        for (i, name) in names.iter().enumerate() {
            if folded.contains(&name.as_str()) || names[..i].contains(name) {
                continue;
            }
            let n = names.iter().filter(|x| *x == name).count();
            if n >= 2 && best.is_none_or(|(_, b)| n > b) {
                best = Some((name, n));
            }
        }
        let Some((name, n)) = best else { break };
        folded.push(name);
        count -= n - 1;
    }
    let mut out: Vec<Item> = vec![];
    for (i, name) in names.iter().enumerate() {
        if folded.contains(&name.as_str()) {
            if let Some(it) = out.iter_mut().find(|it| names[it.wins[0]] == *name) {
                it.wins.push(i);
                continue;
            }
        }
        out.push(Item { wins: vec![i], pin: None });
    }
    if rest && out.len() > cap {
        let mut more: Vec<usize> = out.drain(cap - 1..).flat_map(|it| it.wins).collect();
        more.sort_unstable(); // oldest first, as every item's windows are: a group folded in before a single window put its later windows ahead of it
        out.push(Item { wins: more, pin: None });
    }
    out
}

/// Whether a pin (a desktop id, "foot.desktop", "org.mozilla.firefox.desktop") is a window's app ("foot",
/// "firefox"): its name without ".desktop", or that name's last part, the same letters in any case.
pub fn pin_is(pin: &str, app: &str) -> bool {
    let stem = pin.strip_suffix(".desktop").unwrap_or(pin);
    stem.eq_ignore_ascii_case(app) || stem.rsplit('.').next().is_some_and(|last| last.eq_ignore_ascii_case(app))
}

/// The cells with the pins first, in their order (#a4-pad-arrange): a pin takes the cell of its app's windows, and
/// one with no window waiting stands alone; the other cells follow as they were. `apps` is each window's app.
pub fn pinned(items: Vec<Item>, apps: &[String], pins: &[String]) -> Vec<Item> {
    let mut rest = items;
    let mut out: Vec<Item> = vec![];
    for pin in pins {
        let mine = rest
            .iter()
            .position(|it| it.wins.first().is_some_and(|&w| apps.get(w).is_some_and(|a| pin_is(pin, a))));
        let wins = mine.map(|k| rest.remove(k).wins).unwrap_or_default();
        out.push(Item { wins, pin: Some(pin.clone()) });
    }
    out.extend(rest);
    out
}

/// The filled circled number a group's icon wears at its top right: the font's own, U+2777 for two windows to
/// U+277F for ten, ten for more; none for one.
pub fn badge(n: usize) -> Option<char> {
    match n {
        0 | 1 => None,
        2..=10 => char::from_u32(0x2775 + n as u32),
        _ => Some('\u{277f}'),
    }
}

/// An edge of the usable area.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Edge {
    Top,
    Bottom,
    Left,
    Right,
}

impl Edge {
    pub fn side(self) -> bool {
        matches!(self, Edge::Left | Edge::Right)
    }

    pub fn word(self) -> &'static str {
        match self {
            Edge::Top => "top",
            Edge::Bottom => "bottom",
            Edge::Left => "left",
            Edge::Right => "right",
        }
    }
}

/// Where along its edge a docked pad stands.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Along {
    Center,
    /// At the left end, or the top of a side.
    Start,
    /// At the right end, or the bottom of a side.
    End,
    /// Its middle at this many pixels along the edge.
    At(i32),
}

/// The pad's place: on the bar, after the workspaces; docked at an edge; or free at a corner position.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Place {
    Bar,
    Dock(Edge, Along),
    Free(i32, i32),
}

impl Default for Place {
    fn default() -> Place {
        Place::Dock(Edge::Bottom, Along::Center)
    }
}

impl Place {
    /// "bar", "bottom center", "left start", "top 640", "free 120 300"; None for anything else.
    pub fn parse(s: &str) -> Option<Place> {
        let w: Vec<&str> = s.split_whitespace().collect();
        let num = |v: &str| v.parse::<i32>().ok().filter(|n| (-100_000..=100_000).contains(n));
        match w.as_slice() {
            ["bar"] => Some(Place::Bar),
            ["free", x, y] => Some(Place::Free(num(x)?, num(y)?)),
            [edge, along] => {
                let edge = match *edge {
                    "top" => Edge::Top,
                    "bottom" => Edge::Bottom,
                    "left" => Edge::Left,
                    "right" => Edge::Right,
                    _ => return None,
                };
                let along = match *along {
                    "center" => Along::Center,
                    "start" => Along::Start,
                    "end" => Along::End,
                    v => Along::At(num(v)?),
                };
                Some(Place::Dock(edge, along))
            }
            _ => None,
        }
    }

    /// The words parse reads back.
    pub fn words(&self) -> String {
        match self {
            Place::Bar => "bar".to_string(),
            Place::Free(x, y) => format!("free {x} {y}"),
            Place::Dock(e, a) => {
                let a = match a {
                    Along::Center => "center".to_string(),
                    Along::Start => "start".to_string(),
                    Along::End => "end".to_string(),
                    Along::At(n) => n.to_string(),
                };
                format!("{} {a}", e.word())
            }
        }
    }

    pub fn side(&self) -> bool {
        matches!(self, Place::Dock(e, _) if e.side())
    }

    /// The edge it is docked at.
    pub fn edge(&self) -> Option<Edge> {
        match self {
            Place::Dock(e, _) => Some(*e),
            Place::Bar | Place::Free(..) => None,
        }
    }
}

/// A rectangle: x, y, width, height.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub struct Rect {
    pub x: i32,
    pub y: i32,
    pub w: i32,
    pub h: i32,
}

impl Rect {
    pub fn new(x: i32, y: i32, w: i32, h: i32) -> Rect {
        Rect { x, y, w, h }
    }

    pub fn has(&self, x: f64, y: f64) -> bool {
        x >= self.x as f64 && y >= self.y as f64 && x < (self.x + self.w) as f64 && y < (self.y + self.h) as f64
    }
}

fn clamp(v: i32, lo: i32, hi: i32) -> i32 {
    v.max(lo).min(hi.max(lo))
}

fn along_at(along: Along, len: i32, span: i32, gap: i32) -> i32 {
    match along {
        Along::Center => (span - len) / 2,
        Along::Start => gap,
        Along::End => span - gap - len,
        Along::At(c) => clamp(c - len / 2, gap, span - gap - len),
    }
}

/// Where a pad of `w` by `h` stands in a usable area of `aw` by `ah`: its top left corner. A pad on the bar is
/// not in that area: the bar's own room says where it stands.
pub fn position(place: Place, w: i32, h: i32, aw: i32, ah: i32, m: &Metrics) -> (i32, i32) {
    match place {
        Place::Bar => (0, 0),
        Place::Dock(Edge::Bottom, a) => (along_at(a, w, aw, m.gap), ah - m.gap - h),
        Place::Dock(Edge::Top, a) => (along_at(a, w, aw, m.gap), m.gap),
        Place::Dock(Edge::Left, a) => (m.gap, along_at(a, h, ah, m.gap)),
        Place::Dock(Edge::Right, a) => (aw - m.gap - w, along_at(a, h, ah, m.gap)),
        Place::Free(x, y) => (clamp(x, 0, aw - w), clamp(y, 0, ah - h)),
    }
}

/// The edge a dragged pad holds, from the pointer at `at` in the usable area (the bar's edge counted from the
/// bar), never from the pad's own outline, which the edge changes: the nearest edge within the snapping distance;
/// an edge held stays until the pointer is `unsnap` from it, so a pointer trembling at the line never flips the
/// pad's shape. The drop docks at the edge the drag holds.
pub fn drag_edge(held: Option<Edge>, at: (f64, f64), aw: i32, ah: i32, m: &Metrics) -> Option<Edge> {
    let off = |e: Edge| match e {
        Edge::Left => at.0,
        Edge::Right => aw as f64 - at.0,
        Edge::Top => at.1,
        Edge::Bottom => ah as f64 - at.1,
    };
    if let Some(e) = held.filter(|&e| off(e) < m.unsnap as f64) {
        return Some(e);
    }
    [Edge::Left, Edge::Right, Edge::Top, Edge::Bottom]
        .into_iter()
        .map(|e| (e, off(e)))
        .filter(|&(_, d)| d <= m.snap as f64)
        .min_by(|a, b| a.1.total_cmp(&b.1))
        .map(|(e, _)| e)
}

/// Along an edge: the center within the snapping distance, or either end within it of its corner,
/// else where the pad was let go.
pub fn snap_along(edge: Edge, r: Rect, aw: i32, ah: i32, m: &Metrics) -> Along {
    let (pos, len, span) = if edge.side() { (r.y, r.h, ah) } else { (r.x, r.w, aw) };
    let c = pos + len / 2;
    if (c - span / 2).abs() <= m.snap {
        Along::Center
    } else if pos - m.gap <= m.snap {
        Along::Start
    } else if span - m.gap - (pos + len) <= m.snap {
        Along::End
    } else {
        Along::At(c)
    }
}

/// The strip a docked pad keeps, the windows tiling beside it, as thick as the pad is: its height at the top or
/// the bottom, its width at a side; 0 for a free pad, which floats over the windows.
pub fn strip_thick(place: Place, l: &Layout) -> i32 {
    match place {
        Place::Dock(e, _) if e.side() => l.w,
        Place::Dock(..) => l.h,
        Place::Bar | Place::Free(..) => 0,
    }
}

/// A bar as its state file says it: the edge it stands at, its height, and the room it keeps for the pad's
/// windows after the workspaces, from `x` and `w` wide, in the screen's pixels.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct BarAt {
    pub edge: Edge,
    pub height: i32,
    pub x: i32,
    pub w: i32,
}

/// The bars a state file names, each by its screen: an output line (its height and its edge) and an apps line
/// (the room). A screen with one of the two alone, or with a line that does not read, has none.
pub fn bars(text: &str) -> Vec<(String, BarAt)> {
    let num = |v: &str| v.parse::<i32>().ok().filter(|n| (0..=100_000).contains(n));
    let mut out: Vec<(String, BarAt)> = vec![];
    let mut seen: Vec<(String, Edge, i32)> = vec![];
    for line in text.lines() {
        let f: Vec<&str> = line.split('\t').collect();
        match f.as_slice() {
            ["output", name, _, height, edge, _] => {
                let edge = match *edge {
                    "top" => Edge::Top,
                    "bottom" => Edge::Bottom,
                    _ => continue,
                };
                if let Some(h) = num(height).filter(|h| *h > 0) {
                    seen.push((name.to_string(), edge, h));
                }
            }
            ["apps", name, x, w] => {
                if let (Some((_, edge, height)), Some(x), Some(w)) = (seen.iter().find(|s| s.0 == *name), num(x), num(w)) {
                    out.push((
                        name.to_string(),
                        BarAt {
                            edge: *edge,
                            height: *height,
                            x,
                            w,
                        },
                    ));
                }
            }
            _ => {}
        }
    }
    out
}

/// The screens whose bar is on its way, from a state file's text: each it says rests, and each of `before` where it
/// says no bar yet. A bar that says nothing has none on its way.
pub fn coming(text: &str, before: &[String]) -> Vec<String> {
    let said = |kind: &str| -> Vec<String> {
        let name = |l: &str| l.strip_prefix(kind)?.split('\t').next().map(String::from);
        text.lines().filter_map(name).collect()
    };
    let (mut out, stands) = (said("rest\t"), said("output\t"));
    for b in before.iter().filter(|_| text.starts_with("bar\t")) {
        if !stands.contains(b) && !out.contains(b) {
            out.push(b.clone());
        }
    }
    out
}

/// Whether a dragged pad holds the bar: it takes it with the pointer on the bar itself, `into` the windows' area
/// from the bar's edge under 0, and keeps it until the pointer is half the bar's height into that area, so a
/// pointer trembling at the bar's edge never flips the pad's shape. Near that edge and off the bar the pad docks
/// in a strip of its own, as at any edge.
pub fn drag_bar(held: bool, into: f64, height: i32) -> bool {
    into < if held { (height / 2) as f64 } else { 0.0 }
}

/// The sides a grip moves: x -1 the left, 1 the right; y -1 the top, 1 the bottom; 0 neither. A corner moves two.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Sides {
    pub x: i8,
    pub y: i8,
}

/// What a point of the pad (its own coordinates) is.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Hit {
    Item(usize),
    Hide,
    /// The handle: the grip's room, and the band.
    Handle,
    /// The grips just outside a side or a corner.
    Grip(Sides),
    /// A row of a group's list.
    Row(usize),
    Nothing,
}

/// A cell's rectangle in the pad's coordinates.
pub fn item_rect(l: &Layout, i: usize, m: &Metrics) -> Rect {
    let (col, row) = (i as i32 % l.cols, i as i32 / l.cols);
    Rect::new(l.left(m) + col * l.cw, l.top(m) + row * l.ch, l.cw, l.ch)
}

/// The hide button's rectangle: at the end of the first row, or under a column's cells; nothing on the bar.
pub fn hide_rect(l: &Layout, m: &Metrics) -> Rect {
    let top = l.top(m);
    if l.bar {
        Rect::default()
    } else if l.column {
        Rect::new(0, top + l.rows * l.ch + 1, l.w, m.ctl)
    } else {
        Rect::new(l.left(m) + l.cols * l.cw + 1, top, m.ctl, l.ch)
    }
}

/// What the point x, y is on a pad of `k` cells docked at `dock`: a cell, hide, the grip's room or the band (the
/// handle), or one of the grips, `m.grip` wide just outside each side and corner, a corner's reaching `m.grip`
/// along each side. A docked pad has none at its edge: it grows away from it; a pad on the bar has none at all.
pub fn hit(l: &Layout, k: usize, m: &Metrics, x: f64, y: f64, dock: Option<Edge>) -> Hit {
    let (w, h, g) = (l.w as f64, l.h as f64, m.grip as f64);
    if !Rect::new(0, 0, l.w, l.h).has(x, y) {
        if l.bar || x < -g || y < -g || x >= w + g || y >= h + g {
            return Hit::Nothing;
        }
        let mut sx = if x < g { -1 } else { i8::from(x >= w - g) };
        let mut sy = if y < g { -1 } else { i8::from(y >= h - g) };
        match dock {
            Some(Edge::Left) if sx < 0 => sx = 0,
            Some(Edge::Right) if sx > 0 => sx = 0,
            Some(Edge::Top) if sy < 0 => sy = 0,
            Some(Edge::Bottom) if sy > 0 => sy = 0,
            _ => {}
        }
        return if sx == 0 && sy == 0 {
            Hit::Nothing
        } else {
            Hit::Grip(Sides { x: sx, y: sy })
        };
    }
    if hide_rect(l, m).has(x, y) {
        return Hit::Hide;
    }
    if l.lead_rect(m).has(x, y) || l.band_rect(m).has(x, y) {
        return Hit::Handle;
    }
    (0..k).find(|&i| item_rect(l, i, m).has(x, y)).map_or(Hit::Nothing, Hit::Item)
}

/// The words the pad shows, in the person's language: spark-shell hands them over when it starts the pad
/// (WINPAD_WORD_PAD, _WINDOW, _WINDOWS and _HOME, from its catalog, as the bar takes its own), English where none.
/// The counts carry %s for the number.
pub struct Words {
    pub pad: String,
    pub window: String,
    pub windows: String,
    pub home: String,
}

pub fn words() -> &'static Words {
    static WORDS: std::sync::OnceLock<Words> = std::sync::OnceLock::new();
    WORDS.get_or_init(|| {
        let word = |key: &str, en: &str| {
            std::env::var(key)
                .ok()
                .filter(|v| !v.trim().is_empty() && v.len() <= 80)
                .unwrap_or_else(|| en.into())
        };
        let count = |key: &str, en: &str| Some(word(key, en)).filter(|v| v.matches("%s").count() == 1).unwrap_or_else(|| en.into());
        Words {
            pad: word("WINPAD_WORD_PAD", "pad"),
            window: count("WINPAD_WORD_WINDOW", "%s window"),
            windows: count("WINPAD_WORD_WINDOWS", "%s windows"),
            home: word("WINPAD_WORD_HOME", "home"),
        }
    })
}

/// How many windows, in the person's words: "1 window", "3 windows".
pub fn count_words(n: usize) -> String {
    let w = words();
    (if n == 1 { &w.window } else { &w.windows }).replacen("%s", &n.to_string(), 1)
}

/// The band's words: pad and how many windows wait, or the lit window's words (`item_line`); pad alone
/// when there is no room.
pub fn band_words(w: i32, n: usize, lit: Option<&str>, m: &Metrics) -> String {
    let pad = &words().pad;
    if !band_says(w, m) {
        return pad.clone();
    }
    match lit {
        Some(t) => format!("{pad} \u{b7} {t}"),
        None => format!("{pad} \u{b7} {}", count_words(n)),
    }
}

/// Whether a band `w` wide has the room to say the count or the lit window's words.
fn band_says(w: i32, m: &Metrics) -> bool {
    w >= m.slot_max * 160 / 228
}

/// Whether the lit window's words show in a label beside the pad: always, but where the band says them.
pub fn labeled(l: &Layout, m: &Metrics) -> bool {
    !l.band || !band_says(l.w, m)
}

/// An app's name as spark-shell's win_label makes it, as the dialog names a window: the last dot-separated word
/// of its app id or X11 class, lowercase (org.mozilla.firefox is firefox); footclient is foot, and the dialog,
/// spark-dialog, is home: its title says home and Super+Space opens it (the owner's rule of 2026-12-13, one name
/// for one thing).
pub fn app_name(app: &str) -> String {
    let name = app.trim().rsplit('.').next().unwrap_or_default().to_lowercase();
    match name.as_str() {
        "footclient" => "foot".into(),
        DIALOG => words().home.clone(),
        _ => name,
    }
}

/// The dialog's app id: home's window, never on the pad. Minimized, it waits on the bar's menu.
pub const DIALOG: &str = "spark-dialog";

/// The look's variables a look file may set (WINPAD_LOOK_FILE): its colors, its transparency and its font, never
/// the place, the files or what the pad runs.
pub const LOOK_KEYS: [&str; 16] = [
    "WINPAD_FG",
    "WINPAD_ACCENT",
    "WINPAD_MUTED",
    "WINPAD_DIM",
    "WINPAD_GROUND",
    "WINPAD_SURFACE",
    "WINPAD_LIT",
    "WINPAD_BAND_HEX",
    "WINPAD_ALPHA",
    "WINPAD_FONT",
    "WINPAD_CLOSE",
    "WINPAD_MIN",
    "WINPAD_FILL",
    "WINPAD_CLOSE_INK",
    "WINPAD_URGENT_LIT",
    "WINPAD_HALF",
];

/// A look file's text: KEY=VALUE a line, the look's variables alone, a value with no control character in it, the
/// last of a key the one that counts. A value none or empty is left to the environment's.
pub fn look_lines(text: &str) -> std::collections::HashMap<String, String> {
    let mut out = std::collections::HashMap::new();
    for line in text.lines().take(64) {
        let Some((k, v)) = line.split_once('=') else { continue };
        if LOOK_KEYS.contains(&k) && !v.is_empty() && v.len() <= 200 && !v.chars().any(char::is_control) {
            out.insert(k.to_string(), v.to_string());
        }
    }
    out
}

/// An item's words, the dialog's rule: the app's name, then the window's title when it is not the name, both
/// lowercase. The painter draws the name in the text color and the title muted, and cuts them to the slot.
pub fn item_words(app: &str, title: &str) -> (String, Option<String>) {
    let name = app_name(app);
    let title: String = title
        .trim()
        .chars()
        .map(|c| if c.is_control() { ' ' } else { c })
        .collect::<String>()
        .to_lowercase();
    if name.is_empty() {
        (title, None)
    } else if title.is_empty() || title == name {
        (name, None)
    } else {
        (name, Some(title))
    }
}

/// A group's words: its app's name, then how many windows it holds.
pub fn group_words(app: &str, n: usize) -> (String, Option<String>) {
    let name = app_name(app);
    let count = count_words(n);
    if name.is_empty() {
        (count, None)
    } else {
        (name, Some(count))
    }
}

/// Words on one line, as the band and a label say the lit item: the name, two spaces, the rest.
pub fn line((name, rest): (String, Option<String>)) -> String {
    match rest {
        Some(rest) => format!("{name}  {rest}"),
        None => name,
    }
}

/// A window's words on one line, as the band, a label and a group's list say it.
pub fn item_line(app: &str, title: &str) -> String {
    line(item_words(app, title))
}

/// Where the title goes in a slot's text box `room` wide, once the name took `name_w` of it: past the name and
/// `space`, in what is left (the painter cuts it with an ellipsis); none when less than `least` is left.
pub fn title_room(room: f64, name_w: f64, space: f64, least: f64) -> Option<(f64, f64)> {
    let x = name_w + space;
    (room - x >= least).then_some((x, room - x))
}

/// The air between the pad and what stands beside it.
pub const AIR: i32 = 6;

/// Where a label or a group's list `size` stands beside the pad, away from the edge it sits on, by the item at
/// `cell` (the pad and the cell in the coordinates of `bounds`): over a pad at the bottom, under one at the top,
/// right of one at the left and left of one at the right; a free pad's over it, or under it with no room over it,
/// and beside a pad taller than wide. Kept inside the bounds.
pub fn beside(pad: Rect, cell: Rect, size: (i32, i32), edge: Option<Edge>, bounds: (i32, i32)) -> (i32, i32) {
    let (w, h) = size;
    let mid = cell.y + (cell.h - h) / 2;
    let above = pad.y - AIR - h;
    let below = pad.y + pad.h + AIR;
    let right = pad.x + pad.w + AIR;
    let left = pad.x - AIR - w;
    let (x, y) = match edge {
        Some(Edge::Bottom) => (cell.x, above),
        Some(Edge::Top) => (cell.x, below),
        Some(Edge::Left) => (right, mid),
        Some(Edge::Right) => (left, mid),
        None if pad.h > pad.w => (if right + w <= bounds.0 || left < 0 { right } else { left }, mid),
        None => (cell.x, if above >= 0 { above } else { below }),
    };
    (x.min(bounds.0 - w).max(0), y.min(bounds.1 - h).max(0))
}

/// A group's list: one row a window, `row` high and `w` wide, beside the group's cell.
pub fn list_rect(pad: Rect, cell: Rect, rows: usize, w: i32, row: i32, edge: Option<Edge>, bounds: (i32, i32)) -> Rect {
    let h = rows as i32 * row;
    let (x, y) = beside(pad, cell, (w, h), edge, bounds);
    Rect::new(x, y, w, h)
}

/// The row of a list at `r` the point x, y is on.
pub fn list_row(r: Rect, row: i32, rows: usize, x: f64, y: f64) -> Option<usize> {
    if !r.has(x, y) || row <= 0 {
        return None;
    }
    let i = ((y - r.y as f64) / row as f64) as usize;
    (i < rows).then_some(i)
}

/// The size a grip's drag asks, from the pad's rectangle at the press and how far the pointer `moved` since: the
/// grip's side follows the pointer and the other side stays, so the size grows by the distance outward; a docked
/// pad grows away from its edge, and along it from both ends when it stands at the middle. Each between one icon's
/// cell and the room; None for a length the grip leaves alone.
pub fn grip_size(place: Place, s: Sides, start: Rect, moved: (f64, f64), room: (i32, i32), m: &Metrics) -> (Option<i32>, Option<i32>) {
    let both = |a: Along| if matches!(a, Along::Center | Along::At(_)) { 2 } else { 1 };
    let (kw, kh) = match place {
        Place::Bar | Place::Free(..) => (1, 1),
        Place::Dock(e, a) if e.side() => (1, both(a)),
        Place::Dock(_, a) => (both(a), 1),
    };
    let out = |d: f64, sign: i8| (d * sign as f64).round() as i32;
    let w = (s.x != 0).then(|| (start.w + kw * out(moved.0, s.x)).clamp(m.tool, room.0.max(m.tool)));
    let h = (s.y != 0).then(|| (start.h + kh * out(moved.1, s.y)).clamp(m.tool, room.1.max(m.tool)));
    (w, h)
}

/// A free pad resized from its left or its top keeps its other side where it was: its corner, once it is `w` by `h`.
/// A docked pad stays where it is docked.
pub fn grip_place(place: Place, s: Sides, start: Rect, w: i32, h: i32) -> Place {
    match place {
        Place::Free(..) => Place::Free(
            if s.x < 0 { (start.x + start.w - w).max(0) } else { start.x },
            if s.y < 0 { (start.y + start.h - h).max(0) } else { start.y },
        ),
        p => p,
    }
}

/// The pointer goes this far with the button held before a press is a drag.
pub const DRAG_START: f64 = 6.0;

/// What a drag does: moves the pad, or sizes it from a grip.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Grab {
    Move,
    Grip(Sides),
    /// An icon, moved within the pad (#a4-pad-arrange): the drag started on it.
    Icon(usize),
}

/// What a press does when it is let go before it becomes a drag.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Click {
    /// A cell: its window back, or a group's list opened.
    Choose(usize),
    /// A row of a group's list: its window back.
    Row(usize),
    Hide,
    Nothing,
}

/// A press on the pad until its release: a drag once the pointer has gone `DRAG_START` with the button held, from
/// anywhere on the pad (a cell, the band, the handle; a grip sizes it), else a click. So a click never moves the
/// pad, and a drag never brings a window back. A group's list never moves the pad.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Gesture {
    pub what: Hit,
    pub at: (f64, f64),
    pub grab: Option<Grab>,
}

impl Gesture {
    pub fn press(what: Hit, at: (f64, f64)) -> Gesture {
        Gesture { what, at, grab: None }
    }

    /// The pointer at `to` with the button held: the drag the press becomes, once, when it is far enough.
    pub fn moved(&mut self, to: (f64, f64)) -> Option<Grab> {
        if self.grab.is_some() || matches!(self.what, Hit::Row(_)) || (to.0 - self.at.0).hypot(to.1 - self.at.1) < DRAG_START {
            return None;
        }
        let grab = match self.what {
            Hit::Grip(s) => Grab::Grip(s),
            Hit::Item(i) => Grab::Icon(i),
            _ => Grab::Move,
        };
        self.grab = Some(grab);
        Some(grab)
    }

    /// Let go on `what`: a click on what it pressed when it never became a drag.
    pub fn released(&self, what: Hit) -> Click {
        if self.grab.is_some() || what != self.what {
            return Click::Nothing;
        }
        match what {
            Hit::Item(i) => Click::Choose(i),
            Hit::Row(i) => Click::Row(i),
            Hit::Hide => Click::Hide,
            _ => Click::Nothing,
        }
    }
}

/// A key the pad reads, by what the layout names it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Key {
    Left,
    Right,
    Up,
    Down,
    Home,
    End,
    Enter,
    Escape,
    Tab,
    /// 1 to 9: the item at that place, counted from 1.
    Digit(usize),
    /// p: the lit icon's app pinned, or unpinned (#a4-pad-arrange).
    Pin,
}

impl Key {
    /// A keysym (X11's keysymdef.h, as libxkbcommon gives it): the arrows and Home, End, Return,
    /// KP_Enter, space, Escape and Tab; 1 to 9; and h j k l as the arrows.
    pub fn of_sym(sym: u32) -> Option<Key> {
        Some(match sym {
            0xff51 | 0x68 => Key::Left,
            0xff53 | 0x6c => Key::Right,
            0xff52 | 0x6b => Key::Up,
            0xff54 | 0x6a => Key::Down,
            0xff50 => Key::Home,
            0xff57 => Key::End,
            0xff0d | 0xff8d | 0x20 => Key::Enter,
            0xff1b => Key::Escape,
            0xff09 => Key::Tab,
            0x31..=0x39 => Key::Digit((sym - 0x30) as usize),
            0x70 => Key::Pin,
            _ => return None,
        })
    }

    /// An evdev code read as its place on a US keyboard: when no keymap can be read.
    pub fn of_evdev(code: u32) -> Option<Key> {
        Some(match code {
            105 | 35 => Key::Left,
            106 | 38 => Key::Right,
            103 | 37 => Key::Up,
            108 | 36 => Key::Down,
            102 => Key::Home,
            107 => Key::End,
            28 | 96 | 57 => Key::Enter,
            1 => Key::Escape,
            15 => Key::Tab,
            2..=10 => Key::Digit((code - 1) as usize),
            25 => Key::Pin,
            _ => return None,
        })
    }
}

/// What a key does on a pad that has the keyboard.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum KeyAct {
    Pick(usize),
    /// A cell's window back, or a group's list opened.
    Choose(usize),
    /// A cell's app pinned, or unpinned when it is (#a4-pad-arrange).
    Pin(usize),
    Leave,
    Nothing,
}

/// A key on a grid of `n` cells, `cols` a row: Left and Right go through them in order, Up and Down a row (into a
/// shorter last row, to its last cell; at the first or the last row, nowhere), Home and End to the first and the
/// last, 1 to 9 choose by place, Enter chooses the one picked, Esc leaves.
pub fn key(k: Key, sel: usize, n: usize, cols: usize) -> KeyAct {
    if n == 0 {
        return if k == Key::Escape { KeyAct::Leave } else { KeyAct::Nothing };
    }
    let last = n - 1;
    let sel = sel.min(last);
    let cols = cols.max(1);
    match k {
        Key::Left => KeyAct::Pick(sel.saturating_sub(1)),
        Key::Right | Key::Tab => KeyAct::Pick((sel + 1).min(last)),
        Key::Up => KeyAct::Pick(if sel >= cols { sel - cols } else { sel }),
        Key::Down => KeyAct::Pick(if sel + cols <= last {
            sel + cols
        } else if sel / cols < last / cols {
            last
        } else {
            sel
        }),
        Key::Home => KeyAct::Pick(0),
        Key::End => KeyAct::Pick(last),
        Key::Enter => KeyAct::Choose(sel),
        Key::Escape => KeyAct::Leave,
        Key::Digit(d) if (1..=n).contains(&d) => KeyAct::Choose(d - 1),
        Key::Digit(_) => KeyAct::Nothing,
        Key::Pin => KeyAct::Pin(sel),
    }
}

/// What a key does while a group's list is open.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ListAct {
    Pick(usize),
    Restore(usize),
    Close,
    Nothing,
}

/// A key on a group's list of `n` rows: Up and Down (Left and Right too) move a row, Home and End to the first and
/// the last, 1 to 9 bring back the window at that row, Enter the one picked, Esc closes the list.
pub fn list_key(k: Key, sel: usize, n: usize) -> ListAct {
    if n == 0 {
        return ListAct::Close;
    }
    let last = n - 1;
    let sel = sel.min(last);
    match k {
        Key::Up | Key::Left => ListAct::Pick(sel.saturating_sub(1)),
        Key::Down | Key::Right | Key::Tab => ListAct::Pick((sel + 1).min(last)),
        Key::Home => ListAct::Pick(0),
        Key::End => ListAct::Pick(last),
        Key::Enter => ListAct::Restore(sel),
        Key::Escape => ListAct::Close,
        Key::Digit(d) if (1..=n).contains(&d) => ListAct::Restore(d - 1),
        Key::Digit(_) | Key::Pin => ListAct::Nothing,
    }
}

/// A window on the pad.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Win {
    pub id: i64,
    pub app: String,
    pub title: String,
}

/// The mark spark-shell gives a window it minimizes.
pub const MARK: &str = "_spark-shell.min.";

/// The windows spark-shell minimized: in sway's scratchpad, with its mark, oldest first. A window that stood in
/// a floating container went there with the container, so the mark is read at any depth under a node. Home, the
/// dialog's window, is never the pad's: minimized, it waits on the bar's menu.
pub fn minimized(tree: &Value) -> Vec<Win> {
    fn scratch(v: &Value) -> Option<&Value> {
        if v["type"] == "workspace" && v["name"] == "__i3_scratch" {
            return Some(v);
        }
        v["nodes"].as_array()?.iter().find_map(scratch)
    }
    fn walk<'a>(v: &'a Value, out: &mut Vec<&'a Value>) {
        out.push(v);
        for key in ["nodes", "floating_nodes"] {
            for c in v[key].as_array().into_iter().flatten() {
                walk(c, out);
            }
        }
    }
    let Some(ws) = scratch(tree) else { return vec![] };
    let text = |v: &Value| v.as_str().unwrap_or("").to_string();
    let mut all = vec![];
    for top in ws["floating_nodes"].as_array().into_iter().flatten() {
        walk(top, &mut all);
    }
    all.into_iter()
        .filter(|c| {
            c["marks"]
                .as_array()
                .is_some_and(|ms| ms.iter().any(|m| m.as_str().is_some_and(|m| m.starts_with(MARK))))
        })
        .filter_map(|c| {
            let app = Some(text(&c["app_id"]))
                .filter(|a| !a.is_empty())
                .unwrap_or_else(|| text(&c["window_properties"]["class"]));
            Some(Win {
                id: c["id"].as_i64()?,
                app,
                title: text(&c["name"]),
            })
        })
        .filter(|w| w.app != DIALOG)
        .collect()
}

/// Whether a workspace is the rest's: the rest name, or that name and a space before a screen's own. No
/// rest name: never.
pub fn rests(workspace: &str, rest: &str) -> bool {
    !rest.is_empty() && workspace.strip_prefix(rest).is_some_and(|more| more.is_empty() || more.starts_with(' '))
}

/// The screens at rest in sway's tree: each whose workspace in sight is the rest's. The pad shows nothing
/// there and keeps no room; it is read from the tree each time, so the pad is back with another workspace.
pub fn resting(tree: &Value, rest: &str) -> Vec<String> {
    tree["nodes"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|o| o["type"] == "output" && o["current_workspace"].as_str().is_some_and(|w| rests(w, rest)))
        .filter_map(|o| o["name"].as_str().map(String::from))
        .collect()
}

/// The app an icon is looked up by: a desktop entry's id without .desktop, or its window class.
pub fn icon_key(app: &str) -> String {
    app.trim().to_lowercase()
}

/// The apps adapter run as every Python of the shell's is: python3 -I, so no folder of the caller's and no PYTHON* of the
/// environment reaches it.
pub fn adapter_command(adapter: &std::path::Path) -> std::process::Command {
    let mut python = std::process::Command::new("python3");
    python.arg("-I").arg(adapter);
    python
}

/// A pin or unpin the shell refused, as the card that says it: "NAME cannot be pinned" and the shell's own words,
/// without its "spark-shell desktop: " (#180). None when it was done.
pub fn pin_refusal(mut shell: std::process::Command, verb: &str, name: &str) -> Option<(String, String)> {
    use std::process::Stdio;
    let out = shell.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).output();
    if out.as_ref().is_ok_and(|o| o.status.success()) {
        return None;
    }
    let said = out.map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default();
    let line = said.lines().map(str::trim).rfind(|l| !l.is_empty()).unwrap_or_default();
    let why = match line.split_once(": ") {
        Some((head, rest)) if head.starts_with("spark-shell") => rest,
        _ => line,
    };
    let why = if why.is_empty() {
        "spark-shell said no more".to_string()
    } else {
        why.chars().take(200).collect()
    };
    let done = if verb == "unpin" { "unpinned" } else { "pinned" };
    Some((format!("{name} cannot be {done}"), why))
}

/// The apps the adapter's catalog (lib/apps.py) knows, each by its id without .desktop and by its window class, as
/// icon_key has them: what a pin is checked against (#a4-pad-arrange).
pub fn app_names(catalog: &Value) -> Vec<String> {
    let apps = catalog.as_array().or_else(|| catalog["apps"].as_array());
    let mut out = vec![];
    for a in apps.into_iter().flatten() {
        if let Some(id) = a["id"].as_str() {
            out.push(icon_key(id.trim_end_matches(".desktop")));
        }
        if let Some(c) = a["wm_class"].as_str().filter(|c| !c.is_empty()) {
            out.push(icon_key(c));
        }
    }
    out
}

/// Whether the app list knows a pin: by its id, or that id's last part (#a4-pad-arrange).
pub fn pin_known(pin: &str, names: &[String]) -> bool {
    let stem = icon_key(pin.strip_suffix(".desktop").unwrap_or(pin));
    names.iter().any(|n| pin_is(pin, n) || pin_is(n, &stem))
}

/// The apps adapter's catalog (lib/apps.py): each app's id and window class to its icon's file.
pub fn icon_paths(catalog: &Value) -> Vec<(String, String)> {
    let apps = catalog.as_array().or_else(|| catalog["apps"].as_array());
    let mut out = vec![];
    for a in apps.into_iter().flatten() {
        let Some(icon) = a["icon"].as_str().filter(|p| p.starts_with('/') && p.ends_with(".png")) else {
            continue;
        };
        if let Some(id) = a["id"].as_str() {
            out.push((icon_key(id.trim_end_matches(".desktop")), icon.to_string()));
        }
        if let Some(c) = a["wm_class"].as_str().filter(|c| !c.is_empty()) {
            out.push((icon_key(c), icon.to_string()));
        }
    }
    out
}

#[cfg(test)]
mod tests {

    #[test]
    fn the_apps_adapter_runs_isolated() {
        let c = adapter_command(std::path::Path::new("/repo/lib/apps.py"));
        assert_eq!(c.get_program(), "python3");
        assert_eq!(c.get_args().collect::<Vec<_>>(), ["-I", "/repo/lib/apps.py"]);
    }

    #[test]
    fn a_pin_the_shell_refuses_says_why_on_a_card() {
        let shell = |said: &str| {
            let mut c = std::process::Command::new("sh");
            c.args(["-c", said]);
            c
        };
        // the shell's refusal of an id that fails the allowlist, as winpad_pin says it (#180)
        let refused = shell("echo 'spark-shell desktop: pad pin: an app id is letters, digits, dots, _, + and -'; exit 1");
        assert_eq!(
            pin_refusal(refused, "pin", "google chrome"),
            Some((
                "google chrome cannot be pinned".into(),
                "pad pin: an app id is letters, digits, dots, _, + and -".into()
            ))
        );
        let refused = shell("echo 'spark-shell desktop: foot is not pinned to the pad'; exit 1");
        assert_eq!(pin_refusal(refused, "unpin", "foot").map(|c| c.0).as_deref(), Some("foot cannot be unpinned"));
        assert_eq!(
            pin_refusal(shell("exit 1"), "pin", "foot").map(|c| c.1).as_deref(),
            Some("spark-shell said no more")
        );
        assert_eq!(pin_refusal(shell("echo 'foot pinned to the pad'"), "pin", "foot"), None);
    }

    /// The real adapter run as the pad runs it, python3 -I: its imports load and it answers.
    #[test]
    fn the_real_adapter_answers_when_run_isolated() {
        use std::io::Write;
        let adapter = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../lib/apps.py");
        let mut child = adapter_command(&adapter)
            .stdin(std::process::Stdio::piped())
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::piped())
            .spawn()
            .expect("python3");
        child.stdin.take().unwrap().write_all(b"[]").unwrap();
        let out = child.wait_with_output().unwrap();
        let said = String::from_utf8_lossy(&out.stdout);
        assert!(
            said.contains("Application request must be an object"),
            "{said} {}",
            String::from_utf8_lossy(&out.stderr)
        );
    }

    #[test]
    fn a_pin_the_app_list_does_not_know_is_left_out() {
        let catalog = serde_json::json!({"apps": [
            {"id": "org.mozilla.firefox.desktop", "wm_class": "firefox"},
            {"id": "foot.desktop", "wm_class": ""}
        ]});
        let names = app_names(&catalog);
        assert!(pin_known("org.mozilla.firefox.desktop", &names) && pin_known("org.mozilla.firefox", &names));
        assert!(pin_known("foot", &names) && pin_known("Foot.desktop", &names) && pin_known("firefox", &names));
        assert!(!pin_known("gone", &names) && !pin_known("footnote", &names));
    }

    #[test]
    fn p_pins_the_lit_icon_and_does_nothing_in_a_groups_list() {
        assert_eq!(Key::of_sym(0x70), Some(Key::Pin));
        assert_eq!(Key::of_evdev(25), Some(Key::Pin));
        assert_eq!(key(Key::Pin, 2, 4, 4), KeyAct::Pin(2));
        assert_eq!(key(Key::Pin, 9, 4, 4), KeyAct::Pin(3), "the last when the pick ran past it");
        assert_eq!(key(Key::Pin, 0, 0, 4), KeyAct::Nothing, "an empty pad pins nothing");
        assert_eq!(list_key(Key::Pin, 1, 3), ListAct::Nothing);
    }

    #[test]
    fn a_pin_is_its_apps_desktop_id_and_stands_first_with_or_without_a_window() {
        assert!(pin_is("foot.desktop", "foot") && pin_is("org.mozilla.firefox.desktop", "firefox") && pin_is("Foot.desktop", "foot"));
        assert!(!pin_is("foot.desktop", "footnote") && !pin_is("firefox.desktop", "foot"));
        // windows: foot, firefox, foot; pins: firefox, gimp
        let apps: Vec<String> = ["foot", "firefox", "foot"].iter().map(|s| s.to_string()).collect();
        let items = vec![Item { wins: vec![0, 2], pin: None }, Item { wins: vec![1], pin: None }];
        let pins = vec!["firefox.desktop".to_string(), "gimp.desktop".to_string()];
        let out = pinned(items, &apps, &pins);
        let shape: Vec<(Vec<usize>, Option<&str>)> = out.iter().map(|it| (it.wins.clone(), it.pin.as_deref())).collect();
        assert_eq!(
            shape,
            vec![(vec![1], Some("firefox.desktop")), (vec![], Some("gimp.desktop")), (vec![0, 2], None)],
            "the pins first in their order, one with no window alone, the rest after"
        );
    }

    use super::*;

    fn m() -> Metrics {
        Metrics::for_text(16.0)
    }

    #[test]
    fn a_look_file_sets_the_look_alone() {
        let got = look_lines(
            "WINPAD_FG=f2e4d9\nWINPAD_FONT=Monaspace Krypton 12\nWINPAD_PLACE=top\nSPARK_SHELL=/tmp/x\nWINPAD_ALPHA=\n\
             not a line\nWINPAD_ACCENT=e7a979\x1b[31m\nWINPAD_FG=201b20\n",
        );
        assert_eq!(got.get("WINPAD_FG").map(String::as_str), Some("201b20"), "the last of a key counts");
        assert_eq!(got.get("WINPAD_FONT").map(String::as_str), Some("Monaspace Krypton 12"));
        assert!(
            !got.contains_key("WINPAD_PLACE") && !got.contains_key("SPARK_SHELL"),
            "the place and the files stay the environment's"
        );
        assert!(!got.contains_key("WINPAD_ALPHA"), "an empty value is the environment's");
        assert!(!got.contains_key("WINPAD_ACCENT"), "a control character keeps a value out");
        assert_eq!(got.len(), 2);
    }

    /// The room on a 1920 by 1054 area, the gap off each side.
    const ROOM: (i32, i32) = (1904, 1038);

    fn want(view: View, column: bool, w: i32, h: i32) -> Want {
        Want {
            view,
            band: false,
            column,
            bar: false,
            w,
            h,
        }
    }

    fn names(apps: &[&str]) -> Vec<String> {
        apps.iter().map(|a| a.to_string()).collect()
    }

    fn wins(items: &[Item]) -> Vec<Vec<usize>> {
        items.iter().map(|it| it.wins.clone()).collect()
    }

    #[test]
    fn icons_at_the_bottom_are_a_row_and_at_a_side_a_column() {
        let m = m();
        // three windows at the bottom: the grip's 20 px, three cells of 36, and hide at the row's end; as high as a cell
        assert_eq!(
            layout(3, &want(View::Icons, false, 0, 0), ROOM, &m),
            Layout {
                view: View::Icons,
                band: false,
                column: false,
                bar: false,
                cols: 3,
                rows: 1,
                cw: 36,
                ch: 36,
                w: 20 + 3 * 36 + 1 + 24,
                h: 36
            }
        );
        // at a side, its 36 px: a column, the grip's room over it and hide under it
        assert_eq!(
            layout(3, &want(View::Icons, true, 36, 0), ROOM, &m),
            Layout {
                view: View::Icons,
                band: false,
                column: true,
                bar: false,
                cols: 1,
                rows: 3,
                cw: 36,
                ch: 36,
                w: 36,
                h: 20 + 3 * 36 + 1 + 24
            }
        );
        // the width no longer switches the view: a wide pad is icons, a narrow titled one titled
        assert_eq!(layout(3, &want(View::Icons, false, 1500, 0), ROOM, &m).cw, 36);
        assert_eq!(layout(3, &want(View::Names, true, 36, 0), ROOM, &m).cw, 132);
        // with no height asked the rows come as the width needs them: seven in a width of three
        let l = layout(7, &want(View::Icons, false, 20 + 3 * 36 + 25, 0), ROOM, &m);
        assert_eq!((l.cols, l.rows, l.w, l.h), (3, 3, 153, 108));
        // never wider than its cells, nor than the room
        assert_eq!(layout(2, &want(View::Icons, false, 900, 0), ROOM, &m).w, 20 + 2 * 36 + 25);
        assert_eq!(capacity(&want(View::Icons, false, 0, 0), ROOM, &m), 51 * 28);
    }

    #[test]
    fn the_width_sets_the_columns_and_the_height_the_rows() {
        let m = m();
        // a row of four made two rows high from a corner, its width as it was: two of two
        let l = layout(4, &want(View::Icons, false, 20 + 4 * 36 + 25, 72 + 4), ROOM, &m);
        assert_eq!((l.cols, l.rows, l.w, l.h), (2, 2, 20 + 2 * 36 + 25, 72));
        // three in two rows: two columns, the last row short
        let l = layout(3, &want(View::Icons, false, 0, 72), ROOM, &m);
        assert_eq!((l.cols, l.rows), (2, 2));
        // one window in a pad two rows high is one cell: never taller than its cells
        assert_eq!(layout(1, &want(View::Icons, false, 0, 72), ROOM, &m).rows, 1);
        // a square: three by three holds nine
        let square = want(View::Icons, false, 20 + 3 * 36 + 25, 3 * 36);
        assert_eq!(capacity(&square, ROOM, &m), 9);
        let l = layout(9, &square, ROOM, &m);
        assert_eq!((l.cols, l.rows), (3, 3));
        // a column at a side made two columns wide and four rows high
        let side = want(View::Icons, true, 72, 20 + 4 * 36 + 25);
        assert_eq!(capacity(&side, ROOM, &m), 8);
        let l = layout(8, &side, ROOM, &m);
        assert_eq!((l.cols, l.rows, l.w, l.h), (2, 4, 72, 20 + 144 + 25));
        // a width or a height under one cell is still one
        assert_eq!(capacity(&want(View::Icons, false, 10, 10), ROOM, &m), 1);
        // a height past the room is the room
        assert_eq!(capacity(&want(View::Icons, true, 36, 5000), ROOM, &m), 27);
        // more cells than the asked size holds (grouping could not fold enough): rows are added
        let l = layout(5, &want(View::Icons, false, 61, 78), ROOM, &m);
        assert_eq!((l.cols, l.rows), (1, 5));
    }

    #[test]
    fn titled_slots_grow_shrink_then_wrap() {
        let m = m();
        // three windows on a wide screen: the grip's room, three slots at their widest, and hide
        assert_eq!(
            layout(3, &want(View::Names, false, 0, 0), ROOM, &m),
            Layout {
                view: View::Names,
                band: false,
                column: false,
                bar: false,
                cols: 3,
                rows: 1,
                cw: 228,
                ch: 40,
                w: 20 + 684 + 1 + 24,
                h: 40
            }
        );
        // the room for the grip and for hide comes out of the width: five within 785 keep one row of 148
        let l = layout(5, &want(View::Names, false, 785, 0), ROOM, &m);
        assert_eq!((l.cols, l.rows, l.cw, l.w, l.h), (5, 1, 148, 785, 40));
        // five within 445: three slots a row of 133, two rows
        let l = layout(5, &want(View::Names, false, 445, 0), ROOM, &m);
        assert_eq!((l.cols, l.rows, l.cw, l.w, l.h), (3, 2, 133, 444, 80));
        // the band on: across the top, over the slots; in a column under the grip's room
        let band = Want {
            band: true,
            ..want(View::Names, false, 0, 0)
        };
        let l = layout(3, &band, ROOM, &m);
        assert_eq!((l.h, l.top(&m), l.left(&m)), (24 + 40, 24, 20));
        assert_eq!((l.band_rect(&m), l.lead_rect(&m)), (Rect::new(0, 0, l.w, 24), Rect::new(0, 24, 20, 40)));
        let l = layout(3, &Want { column: true, w: 36, ..band }, ROOM, &m);
        assert_eq!(
            (l.top(&m), l.left(&m), l.band_rect(&m), l.lead_rect(&m)),
            (44, 0, Rect::new(0, 20, 132, 24), Rect::new(0, 0, 132, 20))
        );
        // titled at a side: one slot at its narrowest, never under it
        let l = layout(3, &want(View::Names, true, 36, 0), ROOM, &m);
        assert_eq!((l.cols, l.rows, l.w, l.h), (1, 3, 132, 20 + 120 + 25));
        // two rows asked of a titled pad
        let l = layout(5, &want(View::Names, false, 0, 80), ROOM, &m);
        assert_eq!((l.cols, l.rows, l.cw), (3, 2, 228));
    }

    #[test]
    fn an_app_folds_only_when_the_cells_run_out_the_most_windows_first() {
        let apps = names(&["foot", "foot", "firefox", "foot", "xterm", "firefox"]);
        // room for every window: each its own, oldest first
        assert_eq!(wins(&group(&apps, 6, false)), vec![vec![0], vec![1], vec![2], vec![3], vec![4], vec![5]]);
        assert_eq!(wins(&group(&apps, 40, false)).len(), 6);
        // one cell short: foot, with the most, folds where its oldest stands
        assert_eq!(wins(&group(&apps, 5, false)), vec![vec![0, 1, 3], vec![2], vec![4], vec![5]]);
        assert_eq!(wins(&group(&apps, 4, false)), vec![vec![0, 1, 3], vec![2], vec![4], vec![5]]);
        // then firefox
        assert_eq!(wins(&group(&apps, 3, false)), vec![vec![0, 1, 3], vec![2, 5], vec![4]]);
        // the cells that are still too many fold into the last one, its windows oldest first like every item's:
        // a group folded in before a single window put its later window ahead of that one
        let mixed: Vec<String> = ["a", "b", "c", "b"].iter().map(|s| s.to_string()).collect();
        assert_eq!(wins(&group(&mixed, 1, true)), vec![vec![0, 1, 2, 3]]);
        assert_eq!(wins(&group(&mixed, 2, true)), vec![vec![0], vec![1, 2, 3]]);
        // nothing more to fold: every app one icon, whatever the room
        assert_eq!(wins(&group(&apps, 2, false)), vec![vec![0, 1, 3], vec![2, 5], vec![4]]);
        assert_eq!(wins(&group(&apps, 0, false)), vec![vec![0, 1, 3], vec![2, 5], vec![4]]);
        // a tie: the app whose window came first
        let tie = names(&["b", "a", "a", "b"]);
        assert_eq!(wins(&group(&tie, 3, false)), vec![vec![0, 3], vec![1], vec![2]]);
        // made big enough again, the group opens back into its icons
        assert_eq!(wins(&group(&tie, 4, false)), vec![vec![0], vec![1], vec![2], vec![3]]);
        assert!(group(&tie, 3, false)[0].group() && !group(&tie, 3, false)[1].group());
        assert_eq!(group(&[], 3, false), vec![]);
    }

    #[test]
    fn a_group_wears_its_count_circled() {
        assert_eq!(badge(0), None);
        assert_eq!(badge(1), None);
        assert_eq!(badge(2), Some('\u{2777}'));
        assert_eq!(badge(3), Some('\u{2778}'));
        assert_eq!(badge(9), Some('\u{277e}'));
        assert_eq!(badge(10), Some('\u{277f}'));
        assert_eq!(badge(11), Some('\u{277f}'));
        assert_eq!(badge(400), Some('\u{277f}'));
        assert_eq!(group_words("footclient", 3), ("foot".into(), Some("3 windows".into())));
        assert_eq!(line(group_words("org.mozilla.firefox", 2)), "firefox  2 windows");
        assert_eq!(line(group_words("", 2)), "2 windows");
    }

    #[test]
    fn places_read_and_write() {
        for s in ["bottom center", "top start", "left end", "right 400", "free 120 300", "free -4 0"] {
            assert_eq!(Place::parse(s).unwrap().words(), s);
        }
        assert_eq!(Place::parse("middle center"), None);
        assert_eq!(Place::parse("free 1"), None);
        assert_eq!(Place::parse("bottom here"), None);
        assert_eq!(Place::parse(""), None);
        assert_eq!(Place::default().words(), "bottom center");
        assert_eq!(Place::default().edge(), Some(Edge::Bottom));
        assert_eq!(Place::Free(1, 2).edge(), None);
    }

    #[test]
    fn views_read() {
        assert_eq!(View::parse(None, None), View::Icons);
        assert_eq!(View::parse(Some("names"), None), View::Names);
        assert_eq!(View::parse(Some(" Names "), None), View::Names);
        assert_eq!(View::parse(Some("icons"), None), View::Icons);
        assert_eq!(View::parse(Some("slots"), None), View::Icons);
        assert_eq!(View::parse(Some(""), None), View::Icons);
    }

    /// #a5-cascade part b, red's ask: the new key alone, the old key alone (quoted too), and both with the new one
    /// winning, so a pad started before spark-shell on wrote PAD_SHOW draws what the person chose.
    #[test]
    fn pad_show_reads_the_new_key_else_the_old_one() {
        assert_eq!(View::parse(Some("names"), None), View::Names, "the new key alone");
        assert_eq!(View::parse(None, Some("titles")), View::Names, "the old key alone: titles is names");
        assert_eq!(View::parse(None, Some("\"titles\"")), View::Names, "the old key quoted");
        assert_eq!(View::parse(None, Some("'titles'")), View::Names, "the old key in single quotes");
        assert_eq!(View::parse(None, Some("icons")), View::Icons);
        assert_eq!(View::parse(Some("icons"), Some("titles")), View::Icons, "both: the new one wins");
        assert_eq!(View::parse(Some("\"names\""), Some("icons")), View::Names, "the new one quoted wins");
    }

    #[test]
    fn positions_on_each_edge() {
        let m = m();
        let (aw, ah) = (1920, 1054);
        assert_eq!(position(Place::default(), 684, 64, aw, ah, &m), (618, 1054 - 8 - 64));
        assert_eq!(position(Place::Dock(Edge::Top, Along::Start), 684, 64, aw, ah, &m), (8, 8));
        assert_eq!(
            position(Place::Dock(Edge::Right, Along::End), 36, 211, aw, ah, &m),
            (1920 - 8 - 36, 1054 - 8 - 211)
        );
        assert_eq!(position(Place::Dock(Edge::Left, Along::At(100)), 36, 211, aw, ah, &m), (8, 8));
        assert_eq!(position(Place::Free(5000, -20), 200, 64, aw, ah, &m), (1720, 0));
        // WINPAD_GAP's margin
        let wide = Metrics { gap: 16, ..m };
        assert_eq!(position(Place::default(), 684, 64, aw, ah, &wide), (618, 1054 - 16 - 64));
    }

    #[test]
    fn snapping() {
        let m = m();
        let (aw, ah) = (1920, 1054);
        assert_eq!(drag_edge(None, (30.0, 400.0), aw, ah, &m), Some(Edge::Left));
        assert_eq!(drag_edge(None, (900.0, 1020.0), aw, ah, &m), Some(Edge::Bottom));
        assert_eq!(drag_edge(None, (1900.0, 1040.0), aw, ah, &m), Some(Edge::Bottom));
        assert_eq!(drag_edge(None, (900.0, 400.0), aw, ah, &m), None);
        // the edge held stays until 96 px, even with another edge nearer meanwhile
        assert_eq!(drag_edge(Some(Edge::Left), (90.0, 20.0), aw, ah, &m), Some(Edge::Left));
        assert_eq!(drag_edge(Some(Edge::Left), (96.0, 20.0), aw, ah, &m), Some(Edge::Top));
        assert_eq!(snap_along(Edge::Bottom, Rect::new(640, 0, 684, 64), aw, ah, &m), Along::Center);
        assert_eq!(snap_along(Edge::Bottom, Rect::new(40, 0, 684, 64), aw, ah, &m), Along::Start);
        assert_eq!(snap_along(Edge::Bottom, Rect::new(1200, 0, 684, 64), aw, ah, &m), Along::End);
        assert_eq!(snap_along(Edge::Bottom, Rect::new(300, 0, 400, 64), aw, ah, &m), Along::At(500));
        assert_eq!(snap_along(Edge::Left, Rect::new(16, 30, 36, 211), aw, ah, &m), Along::Start);
    }

    #[test]
    fn a_docked_pad_keeps_a_strip_as_thick_as_it_is() {
        let m = m();
        let row = layout(3, &want(View::Icons, false, 0, 0), ROOM, &m);
        let two = layout(4, &want(View::Icons, false, 0, 72), ROOM, &m);
        let column = layout(3, &want(View::Icons, true, 36, 0), ROOM, &m);
        assert_eq!(strip_thick(Place::default(), &row), 36);
        assert_eq!(strip_thick(Place::Dock(Edge::Top, Along::Start), &row), 36);
        // two rows: a strip of both
        assert_eq!(strip_thick(Place::default(), &two), 72);
        assert_eq!(strip_thick(Place::Dock(Edge::Left, Along::Center), &column), 36);
        assert_eq!(
            strip_thick(
                Place::Dock(Edge::Right, Along::End),
                &layout(8, &want(View::Icons, true, 72, 20 + 4 * 36 + 25), ROOM, &m)
            ),
            72
        );
        // free: none, it floats over the windows; and none on the bar, which keeps its own
        assert_eq!(strip_thick(Place::Free(0, 0), &row), 0);
        assert_eq!(strip_thick(Place::Bar, &row), 0);
        // the titled row's 40
        assert_eq!(strip_thick(Place::default(), &layout(3, &want(View::Names, false, 0, 0), ROOM, &m)), 40);
    }

    #[test]
    fn hits_on_a_row_of_icons() {
        let m = m();
        let l = layout(3, &want(View::Icons, false, 0, 0), ROOM, &m);
        assert_eq!((l.w, l.h), (153, 36));
        // the grip's room at the left, the handle; the cells after it, hide a pixel past them
        assert_eq!(hit(&l, 3, &m, 10.0, 20.0, None), Hit::Handle);
        assert_eq!(hit(&l, 3, &m, 38.0, 20.0, None), Hit::Item(0));
        assert_eq!(hit(&l, 3, &m, 110.0, 20.0, None), Hit::Item(2));
        assert_eq!(hit(&l, 3, &m, 128.5, 20.0, None), Hit::Nothing);
        assert_eq!(hit(&l, 3, &m, 140.0, 20.0, None), Hit::Hide);
        assert_eq!(item_rect(&l, 2, &m), Rect::new(92, 0, 36, 36));
        assert_eq!(hide_rect(&l, &m), Rect::new(129, 0, 24, 36));
        assert_eq!(l.lead_rect(&m), Rect::new(0, 0, 20, 36));
        // the grips, 8 px outside each side, a corner's reaching 8 px along each side
        let g = |x: i8, y: i8| Hit::Grip(Sides { x, y });
        assert_eq!(hit(&l, 3, &m, -3.0, 20.0, None), g(-1, 0));
        assert_eq!(hit(&l, 3, &m, -3.0, -3.0, None), g(-1, -1));
        assert_eq!(hit(&l, 3, &m, 4.0, -3.0, None), g(-1, -1));
        assert_eq!(hit(&l, 3, &m, 50.0, -5.0, None), g(0, -1));
        assert_eq!(hit(&l, 3, &m, 156.0, 20.0, None), g(1, 0));
        assert_eq!(hit(&l, 3, &m, 156.0, 38.0, None), g(1, 1));
        assert_eq!(hit(&l, 3, &m, 50.0, 39.0, None), g(0, 1));
        assert_eq!(hit(&l, 3, &m, -9.0, 20.0, None), Hit::Nothing);
        assert_eq!(hit(&l, 3, &m, 50.0, 45.0, None), Hit::Nothing);
        // docked at the bottom: no grip at the edge, the corners by it are the sides'
        let b = Some(Edge::Bottom);
        assert_eq!(hit(&l, 3, &m, 50.0, 39.0, b), Hit::Nothing);
        assert_eq!(hit(&l, 3, &m, -3.0, 39.0, b), g(-1, 0));
        assert_eq!(hit(&l, 3, &m, -3.0, -3.0, b), g(-1, -1));
        assert_eq!(hit(&l, 3, &m, 50.0, -5.0, b), g(0, -1));
        // docked at the left: none at the left
        assert_eq!(hit(&l, 3, &m, -3.0, 20.0, Some(Edge::Left)), Hit::Nothing);
        assert_eq!(hit(&l, 3, &m, -3.0, -3.0, Some(Edge::Left)), g(0, -1));
        assert_eq!(hit(&l, 3, &m, 156.0, 20.0, Some(Edge::Right)), Hit::Nothing);
        assert_eq!(hit(&l, 3, &m, 50.0, -5.0, Some(Edge::Top)), Hit::Nothing);
    }

    #[test]
    fn on_the_bar_the_pad_is_one_row_with_its_grip_and_no_hide() {
        let m = m();
        // the bar keeps 206 px after the workspaces: the grip's 20 and five cells of 36, as high as the bar
        let bar = Want {
            view: View::Icons,
            band: false,
            column: false,
            bar: true,
            w: 206,
            h: 0,
        };
        assert_eq!(capacity(&bar, (206, 36), &m), 5);
        let l = layout(3, &bar, (206, 36), &m);
        assert_eq!((l.cols, l.rows, l.w, l.h, l.bar), (3, 1, 20 + 108, 36, true));
        assert_eq!(
            (item_rect(&l, 0, &m), hide_rect(&l, &m), l.lead_rect(&m)),
            (Rect::new(20, 0, 36, 36), Rect::default(), Rect::new(0, 0, 20, 36))
        );
        // the grip is the handle, a cell a cell, and nothing sizes it: no grip outside it, nothing at its end
        assert_eq!(hit(&l, 3, &m, 10.0, 18.0, Some(Edge::Top)), Hit::Handle);
        assert_eq!(hit(&l, 3, &m, 100.0, 18.0, Some(Edge::Top)), Hit::Item(2));
        assert_eq!(hit(&l, 3, &m, -3.0, 18.0, Some(Edge::Top)), Hit::Nothing);
        assert_eq!(hit(&l, 3, &m, 131.0, 18.0, Some(Edge::Top)), Hit::Nothing);
        assert_eq!(hit(&l, 3, &m, 60.0, 39.0, Some(Edge::Top)), Hit::Nothing);
        // more cells than the row holds never make a second row, and a height asked of the pad elsewhere is not the bar's
        let l = layout(9, &Want { h: 200, ..bar }, (206, 36), &m);
        assert_eq!((l.cols, l.rows, l.w, l.h), (5, 1, 200, 36));
        // the windows the row has no cell for fold into its last one, after each app's own have folded
        let apps = names(&["a", "b", "c", "d", "e", "f", "g"]);
        assert_eq!(wins(&group(&apps, 5, true)), vec![vec![0], vec![1], vec![2], vec![3], vec![4, 5, 6]]);
        assert_eq!(wins(&group(&apps, 5, false)).len(), 7, "elsewhere a row is added");
        let apps = names(&["a", "a", "b", "c", "d", "e", "f"]);
        assert_eq!(wins(&group(&apps, 5, true)), vec![vec![0, 1], vec![2], vec![3], vec![4], vec![5, 6]]);
        assert_eq!(wins(&group(&apps, 7, true)).len(), 7);
        assert_eq!(wins(&group(&apps, 1, true)), vec![vec![0, 1, 2, 3, 4, 5, 6]]);
    }

    #[test]
    fn the_bars_state_file_says_where_each_bar_stands_and_its_room() {
        let text = "bar\t1\nstatus\tok\nlevel\tout\t40\noutput\tA\t1920\t36\ttop\t1\napps\tA\t354\t906\ntarget\tA\tmark\t10\t0\t24\t36\tmark\tok\t-\tspark\n\
                    output\tB\t1280\t27\tbottom\t2\napps\tB\t270\t0\nrest\tC\n";
        assert_eq!(
            bars(text),
            vec![
                (
                    "A".to_string(),
                    BarAt {
                        edge: Edge::Top,
                        height: 36,
                        x: 354,
                        w: 906
                    }
                ),
                (
                    "B".to_string(),
                    BarAt {
                        edge: Edge::Bottom,
                        height: 27,
                        x: 270,
                        w: 0
                    }
                ),
            ]
        );
        // what else the bar says of itself (the pointer over a target, a level it draws, its mode) is no word on
        // where it stands: the same bars, so the pad that follows this file is not laid out again for it
        let at = "bar\t3\noutput\tA\t1920\t36\ttop\t1\napps\tA\t354\t906\n";
        let said = "target\tA\tworkspace:1\t8\t0\t30\t36\tplate\trest\tselected,visible\t1\n";
        let over = "target\tA\tworkspace:1\t8\t0\t30\t36\tplate\thover\thover,selected,visible\t1\nlevel\tout\t55\nmode\tresize\n";
        assert_eq!(bars(&format!("{at}{said}")), bars(&format!("{at}{over}")));
        assert_eq!(bars(&format!("{at}{said}")).len(), 1);
        // a bar that says no room, an edge that is none of the two, a line that does not read: no bar there
        assert_eq!(bars("output\tA\t1920\t36\ttop\t1\n"), vec![]);
        assert_eq!(bars("apps\tA\t354\t906\n"), vec![]);
        assert_eq!(bars("output\tA\t1920\t36\tleft\t1\napps\tA\t354\t906\n"), vec![]);
        assert_eq!(bars("output\tA\t1920\t0\ttop\t1\napps\tA\t354\t906\n"), vec![]);
        assert_eq!(bars("output\tA\t1920\t36\ttop\t1\napps\tA\t-3\tmany\n"), vec![]);
        assert_eq!(bars(""), vec![]);
        // the place's word
        assert_eq!(Place::parse("bar"), Some(Place::Bar));
        assert_eq!(Place::Bar.words(), "bar");
        assert_eq!((Place::Bar.side(), Place::Bar.edge()), (false, None));
        assert_eq!(Place::parse("bar 3"), None);
    }

    #[test]
    fn a_pad_on_the_bar_waits_for_the_bar_of_a_screen_that_rested() {
        let says = |text: &str, before: &[&str]| coming(text, &before.iter().map(|b| b.to_string()).collect::<Vec<_>>());
        let (b, a) = (
            "output\tB\t1280\t36\ttop\t1\napps\tB\t270\t300\n",
            "output\tA\t1920\t36\ttop\t1\napps\tA\t354\t906\n",
        );
        // at rest, as the bar says it: the tree may say the screen shows another workspace before the bar has read it
        assert_eq!(says(&format!("bar\t1\nstatus\tok\nrest\tA\n{b}"), &["A", "B"]), ["A"]);
        // the bar has read it and waits for its size: neither at rest nor there yet
        assert_eq!(says(&format!("bar\t1\nstatus\tok\n{b}"), &["A", "B"]), ["A"]);
        // it stands: the pad goes there at once, and never stood at the bottom for the moment between
        assert_eq!(says(&format!("bar\t1\nstatus\tok\n{a}{b}"), &["A", "B"]), [""; 0]);
        // a bar started again has no output in its first words; one that says nothing is none on its way
        assert_eq!(says("bar\t1\nstatus\tloading\n", &["A", "B"]), ["A", "B"]);
        assert_eq!((says("", &["A", "B"]), says("bar\t1\nstatus\tloading\n", &[])), (vec![], vec![]));
        // a name is taken whole
        assert_eq!(says(&format!("bar\t1\nrest\tAB\n{a}"), &["A"]), ["AB"]);
    }

    #[test]
    fn a_drag_takes_the_bar_with_the_pointer_on_it_and_keeps_it_half_its_height_on() {
        // into the windows' area from the bar's edge: under 0 the pointer is on the bar
        assert!(drag_bar(false, -1.0, 36));
        assert!(drag_bar(false, -36.0, 36));
        // at the bar's edge and near it the pad docks at the edge, as today: the bar is not taken
        assert!(!drag_bar(false, 0.0, 36));
        assert!(!drag_bar(false, 17.0, 36));
        // held, it stays until the pointer is half the bar's height into the area
        assert!(drag_bar(true, 0.0, 36));
        assert!(drag_bar(true, 17.9, 36));
        assert!(!drag_bar(true, 18.0, 36));
        assert!(!drag_bar(true, 60.0, 36));
    }

    #[test]
    fn hits_on_a_column_and_on_titled_slots() {
        let m = m();
        let c = layout(3, &want(View::Icons, true, 36, 0), ROOM, &m);
        assert_eq!(hit(&c, 3, &m, 18.0, 3.0, Some(Edge::Left)), Hit::Handle);
        assert_eq!(hit(&c, 3, &m, 18.0, 20.0 + 36.0 + 5.0, Some(Edge::Left)), Hit::Item(1));
        assert_eq!(hide_rect(&c, &m), Rect::new(0, 20 + 108 + 1, 36, 24));
        assert_eq!(hit(&c, 3, &m, 18.0, 20.0 + 108.0 + 0.5, Some(Edge::Left)), Hit::Nothing);
        assert_eq!(hit(&c, 3, &m, 18.0, 20.0 + 108.0 + 1.0 + 5.0, Some(Edge::Left)), Hit::Hide);
        // a grid's last row: an empty cell is nothing
        let g = layout(5, &want(View::Names, false, 445, 0), ROOM, &m);
        assert_eq!(hit(&g, 5, &m, 350.0, 40.0 + 10.0, None), Hit::Nothing);
        assert_eq!(hit(&g, 5, &m, 200.0, 40.0 + 10.0, None), Hit::Item(4));
        // titled with the band: the band is the handle's, hide stands at the first row's end
        let band = layout(
            3,
            &Want {
                band: true,
                ..want(View::Names, false, 0, 0)
            },
            ROOM,
            &m,
        );
        assert_eq!(hit(&band, 3, &m, 300.0, 20.0, None), Hit::Handle);
        assert_eq!(hit(&band, 3, &m, 10.0, 40.0, None), Hit::Handle);
        assert_eq!(hit(&band, 3, &m, 300.0, 40.0, None), Hit::Item(1));
        assert_eq!(hit(&band, 3, &m, 710.0, 40.0, None), Hit::Hide);
        assert_eq!(item_rect(&band, 2, &m), Rect::new(476, 24, 228, 40));
    }

    #[test]
    fn the_band_says_the_count_or_the_lit_window_and_a_label_says_it_elsewhere() {
        let m = m();
        assert_eq!(band_words(684, 3, None, &m), "pad \u{b7} 3 windows");
        assert_eq!(band_words(228, 1, None, &m), "pad \u{b7} 1 window");
        let lit = item_line("org.mozilla.firefox", "Mozilla Firefox");
        assert_eq!(band_words(684, 3, Some(&lit), &m), "pad \u{b7} firefox  mozilla firefox");
        assert_eq!(band_words(140, 3, None, &m), "pad");
        let row = layout(3, &want(View::Icons, false, 0, 0), ROOM, &m);
        assert!(labeled(&row, &m));
        let band = |view, n| {
            layout(
                n,
                &Want {
                    band: true,
                    ..want(view, false, 0, 0)
                },
                ROOM,
                &m,
            )
        };
        // a band too narrow for the words leaves them to the label
        assert!(labeled(&band(View::Icons, 3), &m));
        assert!(!labeled(&band(View::Icons, 6), &m));
        assert!(!labeled(&band(View::Names, 1), &m));
    }

    #[test]
    fn items_are_named_as_the_dialog_names_a_window() {
        // the app's name: the last word of its id, lowercase; then its title, lowercase
        assert_eq!(
            item_words("org.mozilla.firefox", "Mozilla Firefox"),
            ("firefox".into(), Some("mozilla firefox".into()))
        );
        assert_eq!(item_line("org.mozilla.firefox", "Mozilla Firefox"), "firefox  mozilla firefox");
        // footclient is foot, and foot's title says what foot does not
        assert_eq!(item_words("footclient", "terminal"), ("foot".into(), Some("terminal".into())));
        assert_eq!(item_line("foot", "~/projects/spark"), "foot  ~/projects/spark");
        // an X11 class, as sway gives an Xwayland window's
        assert_eq!(item_words("XTerm", "Build Log"), ("xterm".into(), Some("build log".into())));
        assert_eq!(item_words("Steam", "Friends List"), ("steam".into(), Some("friends list".into())));
        // a title that is the app's name says it once
        assert_eq!(item_words("Steam", "Steam"), ("steam".into(), None));
        assert_eq!(item_line("pavucontrol", "  Pavucontrol "), "pavucontrol");
        assert_eq!(item_words("org.gnome.Nautilus", ""), ("nautilus".into(), None));
        // the dialog is spark, then its window's title
        // home's own window is home on the pad, as its title and Super+Space say (the owner, 2026-12-13)
        assert_eq!(item_words("spark-dialog", "Home"), ("home".into(), None));
        assert_eq!(item_line("spark-dialog", "home"), "home");
        assert_eq!(group_words("spark-dialog", 2), ("home".into(), Some("2 windows".into())));
        // a long title whole and lowercase: the painter cuts it to the slot with an ellipsis
        let long = "PyRadio - Title: A Song With A Title Far Longer Than Any Slot Holds";
        assert_eq!(
            item_words("pyradio", long),
            (
                "pyradio".into(),
                Some("pyradio - title: a song with a title far longer than any slot holds".into())
            )
        );
        assert_eq!(title_room(150.0, 60.0, 19.0, 16.0), Some((79.0, 71.0)));
        assert_eq!(title_room(150.0, 130.0, 19.0, 16.0), None);
        // no app id: the title alone
        assert_eq!(item_words("", "Untitled\tWindow"), ("untitled window".into(), None));
    }

    #[test]
    fn a_label_and_a_list_stand_beside_the_pad_away_from_its_edge() {
        let bounds = (1920, 1054);
        let pad = Rect::new(900, 976, 61, 78);
        let cell = Rect::new(900, 982, 36, 36);
        // at the bottom: over the pad, from the cell's left
        assert_eq!(beside(pad, cell, (200, 24), Some(Edge::Bottom), bounds), (900, 976 - 6 - 24));
        // at the top: under it
        let top = Rect::new(900, 8, 61, 78);
        assert_eq!(beside(top, Rect::new(900, 14, 36, 36), (200, 24), Some(Edge::Top), bounds), (900, 8 + 78 + 6));
        // at the left: right of it, by the cell; at the right: left of it
        let left = Rect::new(8, 400, 36, 139);
        let c = Rect::new(8, 442, 36, 36);
        assert_eq!(beside(left, c, (200, 24), Some(Edge::Left), bounds), (8 + 36 + 6, 442 + 6));
        assert_eq!(
            beside(
                Rect::new(1876, 400, 36, 139),
                Rect::new(1876, 442, 36, 36),
                (200, 24),
                Some(Edge::Right),
                bounds
            ),
            (1876 - 6 - 200, 448)
        );
        // free: over it, or under it at the area's top; beside a tall one
        assert_eq!(
            beside(Rect::new(500, 300, 133, 42), Rect::new(500, 306, 36, 36), (200, 24), None, bounds),
            (500, 270)
        );
        assert_eq!(
            beside(Rect::new(500, 10, 133, 42), Rect::new(500, 16, 36, 36), (200, 24), None, bounds),
            (500, 58)
        );
        assert_eq!(
            beside(Rect::new(500, 300, 36, 139), Rect::new(500, 306, 36, 36), (200, 24), None, bounds),
            (542, 312)
        );
        assert_eq!(
            beside(Rect::new(1800, 300, 36, 139), Rect::new(1800, 306, 36, 36), (200, 24), None, bounds),
            (1594, 312)
        );
        // kept inside: a cell near the right end
        assert_eq!(beside(pad, Rect::new(1850, 982, 36, 36), (200, 24), Some(Edge::Bottom), bounds), (1720, 946));
        // a list too tall to stand over a low pad stays inside
        assert_eq!(
            beside(Rect::new(900, 20, 61, 42), Rect::new(900, 26, 36, 36), (200, 72), None, (1920, 100)),
            (900, 28)
        );
    }

    #[test]
    fn a_group_list_picks_its_row() {
        let pad = Rect::new(900, 976, 61, 78);
        let cell = Rect::new(900, 982, 36, 36);
        let r = list_rect(pad, cell, 3, 200, 24, Some(Edge::Bottom), (1920, 1054));
        assert_eq!(r, Rect::new(900, 976 - 6 - 72, 200, 72));
        assert_eq!(list_row(r, 24, 3, 950.0, 898.0), Some(0));
        assert_eq!(list_row(r, 24, 3, 950.0, 922.0), Some(1));
        assert_eq!(list_row(r, 24, 3, 950.0, 969.9), Some(2));
        assert_eq!(list_row(r, 24, 3, 950.0, 970.0), None);
        assert_eq!(list_row(r, 24, 3, 899.0, 920.0), None);
        assert_eq!(list_row(r, 0, 3, 950.0, 920.0), None);
        // its keys: a row up and down, the ends, a row by its place, Enter the one picked, Esc closes
        assert_eq!(list_key(Key::Up, 2, 3), ListAct::Pick(1));
        assert_eq!(list_key(Key::Up, 0, 3), ListAct::Pick(0));
        assert_eq!(list_key(Key::Down, 1, 3), ListAct::Pick(2));
        assert_eq!(list_key(Key::Down, 2, 3), ListAct::Pick(2));
        assert_eq!(list_key(Key::Left, 1, 3), ListAct::Pick(0));
        assert_eq!(list_key(Key::Right, 1, 3), ListAct::Pick(2));
        assert_eq!(list_key(Key::Home, 2, 3), ListAct::Pick(0));
        assert_eq!(list_key(Key::End, 0, 3), ListAct::Pick(2));
        assert_eq!(list_key(Key::Enter, 1, 3), ListAct::Restore(1));
        assert_eq!(list_key(Key::Enter, 9, 3), ListAct::Restore(2));
        assert_eq!(list_key(Key::Digit(3), 0, 3), ListAct::Restore(2));
        assert_eq!(list_key(Key::Digit(4), 0, 3), ListAct::Nothing);
        assert_eq!(list_key(Key::Escape, 0, 3), ListAct::Close);
        assert_eq!(list_key(Key::Enter, 0, 0), ListAct::Close);
    }

    #[test]
    fn a_grip_sizes_the_pad_away_from_its_edge() {
        let m = m();
        let row = Rect::new(893, 1004, 133, 42);
        let n = Sides { x: 0, y: -1 };
        let nw = Sides { x: -1, y: -1 };
        let w = Sides { x: -1, y: 0 };
        let e = Sides { x: 1, y: 0 };
        let s = Sides { x: 0, y: 1 };
        // at the bottom's middle: the top grip 40 px up makes it 40 taller, the width left alone
        assert_eq!(grip_size(Place::default(), n, row, (3.0, -40.0), ROOM, &m), (None, Some(82)));
        // a corner: along the edge both ends move, so the width grows twice the pointer's way
        assert_eq!(grip_size(Place::default(), nw, row, (-10.0, -40.0), ROOM, &m), (Some(153), Some(82)));
        // the left side in: narrower on both ends, never under one cell
        assert_eq!(grip_size(Place::default(), w, row, (30.0, 0.0), ROOM, &m), (Some(73), None));
        assert_eq!(grip_size(Place::default(), w, row, (300.0, 0.0), ROOM, &m), (Some(36), None));
        assert_eq!(grip_size(Place::default(), n, row, (0.0, 30.0), ROOM, &m), (None, Some(36)));
        // never past the room
        assert_eq!(grip_size(Place::default(), e, row, (5000.0, 0.0), ROOM, &m), (Some(1904), None));
        // at the bottom's left end: one end moves
        assert_eq!(
            grip_size(Place::Dock(Edge::Bottom, Along::Start), e, row, (20.0, 0.0), ROOM, &m),
            (Some(153), None)
        );
        // at the left side's middle: wider to the right, taller from both ends
        let col = Rect::new(8, 400, 36, 139);
        let side = Place::Dock(Edge::Left, Along::Center);
        assert_eq!(grip_size(side, e, col, (40.0, 0.0), ROOM, &m), (Some(76), None));
        assert_eq!(grip_size(side, s, col, (0.0, 30.0), ROOM, &m), (None, Some(199)));
        // free: the side follows the pointer, and from the left or the top the other side stays
        let free = Place::Free(500, 300);
        let r = Rect::new(500, 300, 133, 42);
        assert_eq!(grip_size(free, nw, r, (-20.0, -36.0), ROOM, &m), (Some(153), Some(78)));
        assert_eq!(grip_place(free, nw, r, 169, 78), Place::Free(464, 264));
        assert_eq!(grip_place(free, e, r, 169, 42), Place::Free(500, 300));
        assert_eq!(grip_place(free, w, Rect::new(10, 0, 50, 42), 133, 42), Place::Free(0, 0));
        assert_eq!(grip_place(Place::default(), nw, row, 169, 78), Place::default());
    }

    #[test]
    fn the_edge_comes_from_the_pointer_and_stays_until_96_px() {
        let m = m();
        let (aw, ah) = (1920, 1054);
        // the shape a drag lays the pad out in: a column while it holds a side
        let column = |held: Option<Edge>| held.is_some_and(Edge::side);
        let mut held = None;
        let mut changes = vec![];
        let path: Vec<i32> = (0..=300).rev().chain(1..=300).collect();
        for x in path {
            let was = column(held);
            held = drag_edge(held, (x as f64, 500.0), aw, ah, &m);
            if column(held) != was {
                changes.push((x, column(held)));
            }
        }
        // in at 48 px from the left edge, out at 96, once each way
        assert_eq!(changes, vec![(48, true), (96, false)]);
        // trembling at the line never flips it
        let mut held = drag_edge(None, (48.0, 500.0), aw, ah, &m);
        for x in [49.0, 47.0, 50.0, 46.0, 60.0, 95.5] {
            held = drag_edge(held, (x, 500.0), aw, ah, &m);
            assert_eq!(held, Some(Edge::Left), "{x}");
        }
        // the bar's edge counted from the bar: the area's own top
        assert_eq!(drag_edge(None, (900.0, 30.0), aw, ah, &m), Some(Edge::Top));
    }

    #[test]
    fn a_press_moved_6_px_is_a_drag_and_before_it_a_click() {
        // from a cell: 5 px is still a click, and the click chooses it
        let mut g = Gesture::press(Hit::Item(1), (300.0, 20.0));
        assert_eq!(g.moved((303.0, 24.0)), None);
        assert_eq!(g.released(Hit::Item(1)), Click::Choose(1));
        // past 6 px it is a drag of that icon within the pad (#a4-pad-arrange), once, and its release brings nothing back
        let mut g = Gesture::press(Hit::Item(1), (300.0, 20.0));
        assert_eq!(g.moved((304.0, 24.5)), Some(Grab::Icon(1)));
        assert_eq!(g.moved((280.0, 10.0)), None);
        assert_eq!(g.released(Hit::Item(1)), Click::Nothing);
        // the band, the handle, hide and the pad's empty ground move the pad; a grip sizes it
        for what in [Hit::Handle, Hit::Hide, Hit::Nothing] {
            assert_eq!(Gesture::press(what, (0.0, 0.0)).moved((6.0, 0.0)), Some(Grab::Move), "{what:?}");
        }
        let nw = Sides { x: -1, y: -1 };
        assert_eq!(Gesture::press(Hit::Grip(nw), (0.0, 0.0)).moved((0.0, -7.0)), Some(Grab::Grip(nw)));
        // a list's row never moves the pad; let go on it, its window comes back
        let mut g = Gesture::press(Hit::Row(2), (0.0, 0.0));
        assert_eq!(g.moved((30.0, 0.0)), None);
        assert_eq!(g.released(Hit::Row(2)), Click::Row(2));
        assert_eq!(g.released(Hit::Row(1)), Click::Nothing);
        // hide's click hides; a press let go elsewhere is nothing
        assert_eq!(Gesture::press(Hit::Hide, (0.0, 0.0)).released(Hit::Hide), Click::Hide);
        assert_eq!(Gesture::press(Hit::Item(0), (0.0, 0.0)).released(Hit::Item(1)), Click::Nothing);
        assert_eq!(Gesture::press(Hit::Handle, (0.0, 0.0)).released(Hit::Handle), Click::Nothing);
    }

    #[test]
    fn keys_move_through_the_grid() {
        // five cells, three a row: 0 1 2 / 3 4
        assert_eq!(key(Key::Left, 2, 5, 3), KeyAct::Pick(1));
        assert_eq!(key(Key::Left, 0, 5, 3), KeyAct::Pick(0));
        assert_eq!(key(Key::Left, 3, 5, 3), KeyAct::Pick(2));
        assert_eq!(key(Key::Right, 2, 5, 3), KeyAct::Pick(3));
        assert_eq!(key(Key::Right, 4, 5, 3), KeyAct::Pick(4));
        assert_eq!(key(Key::Tab, 0, 5, 3), KeyAct::Pick(1));
        assert_eq!(key(Key::Down, 0, 5, 3), KeyAct::Pick(3));
        assert_eq!(key(Key::Down, 1, 5, 3), KeyAct::Pick(4));
        // into a shorter last row: its last cell
        assert_eq!(key(Key::Down, 2, 5, 3), KeyAct::Pick(4));
        // the last row and the first stay where they are
        assert_eq!(key(Key::Down, 3, 5, 3), KeyAct::Pick(3));
        assert_eq!(key(Key::Down, 4, 5, 3), KeyAct::Pick(4));
        assert_eq!(key(Key::Up, 4, 5, 3), KeyAct::Pick(1));
        assert_eq!(key(Key::Up, 3, 5, 3), KeyAct::Pick(0));
        assert_eq!(key(Key::Up, 2, 5, 3), KeyAct::Pick(2));
        // a row: Up and Down stay; a column: they move one
        assert_eq!(key(Key::Down, 1, 3, 3), KeyAct::Pick(1));
        assert_eq!(key(Key::Down, 1, 3, 1), KeyAct::Pick(2));
        assert_eq!(key(Key::Up, 1, 3, 1), KeyAct::Pick(0));
        assert_eq!(key(Key::Home, 4, 5, 3), KeyAct::Pick(0));
        assert_eq!(key(Key::End, 0, 5, 3), KeyAct::Pick(4));
        // Enter chooses: the window back, or a group's list
        assert_eq!(key(Key::Enter, 1, 5, 3), KeyAct::Choose(1));
        assert_eq!(key(Key::Enter, 9, 5, 3), KeyAct::Choose(4));
        assert_eq!(key(Key::Digit(2), 0, 5, 3), KeyAct::Choose(1));
        assert_eq!(key(Key::Digit(8), 0, 5, 3), KeyAct::Nothing);
        assert_eq!(key(Key::Escape, 0, 5, 3), KeyAct::Leave);
        assert_eq!(key(Key::Escape, 0, 0, 3), KeyAct::Leave);
        assert_eq!(key(Key::Enter, 0, 0, 3), KeyAct::Nothing);
    }

    #[test]
    fn keysyms_name_the_keys_whatever_the_layout() {
        // Left, Return, KP_Enter, space, Escape, Tab, 2, h, l, k, j
        assert_eq!(Key::of_sym(0xff51), Some(Key::Left));
        assert_eq!(Key::of_sym(0xff0d), Some(Key::Enter));
        assert_eq!(Key::of_sym(0xff8d), Some(Key::Enter));
        assert_eq!(Key::of_sym(0x20), Some(Key::Enter));
        assert_eq!(Key::of_sym(0xff1b), Some(Key::Escape));
        assert_eq!(Key::of_sym(0xff09), Some(Key::Tab));
        assert_eq!(Key::of_sym(0x32), Some(Key::Digit(2)));
        assert_eq!(Key::of_sym(0x30), None);
        assert_eq!(Key::of_sym(0x68), Some(Key::Left));
        assert_eq!(Key::of_sym(0x6c), Some(Key::Right));
        assert_eq!(Key::of_sym(0x6b), Some(Key::Up));
        assert_eq!(Key::of_sym(0x6a), Some(Key::Down));
        assert_eq!(Key::of_sym(0xff50), Some(Key::Home));
        assert_eq!(Key::of_sym(0xff57), Some(Key::End));
        assert_eq!(Key::of_sym(0x61), None);
        // without a keymap: evdev positions on a US keyboard
        assert_eq!(Key::of_evdev(105), Some(Key::Left));
        assert_eq!(Key::of_evdev(28), Some(Key::Enter));
        assert_eq!(Key::of_evdev(3), Some(Key::Digit(2)));
        assert_eq!(Key::of_evdev(10), Some(Key::Digit(9)));
        assert_eq!(Key::of_evdev(102), Some(Key::Home));
        assert_eq!(Key::of_evdev(11), None);
    }

    #[test]
    fn the_tree_gives_the_minimized_windows_oldest_first() {
        let tree: Value = serde_json::from_str(
            r#"{"type":"root","nodes":[
              {"type":"output","name":"__i3","nodes":[{"type":"workspace","name":"__i3_scratch","nodes":[],"floating_nodes":[
                {"type":"floating_con","id":10,"app_id":"foot","name":"~/projects/spark","marks":["_spark-shell.min.FB.10"]},
                {"type":"floating_con","id":12,"app_id":"spark-dialog","name":"spark","marks":[]},
                {"type":"floating_con","id":13,"app_id":"spark-dialog","name":"home","marks":["_spark-shell.min.float.13"]},
                {"type":"floating_con","id":14,"app_id":null,"window_properties":{"class":"Steam"},"name":"Steam","marks":["x","_spark-shell.min.tiled.14"]}
              ]}]},
              {"type":"output","name":"HDMI-A-1","nodes":[{"type":"workspace","name":"1","nodes":[],"floating_nodes":[]}]}
            ]}"#,
        )
        .unwrap();
        assert_eq!(
            minimized(&tree),
            vec![
                Win {
                    id: 10,
                    app: "foot".into(),
                    title: "~/projects/spark".into()
                },
                Win {
                    id: 14,
                    app: "Steam".into(),
                    title: "Steam".into()
                },
            ]
        );
        assert_eq!(minimized(&serde_json::json!({"type":"root","nodes":[]})), vec![]);
    }

    #[test]
    fn a_window_minimized_inside_a_floating_container_is_on_the_pad() {
        // a split or tabs key on a placed window wraps it; sway sends the container to the scratchpad whole
        let tree = serde_json::json!({"type":"root","nodes":[
            {"type":"output","name":"__i3","nodes":[{"type":"workspace","name":"__i3_scratch","floating_nodes":[
                {"type":"floating_con","id":8,"app_id":null,"name":null,"marks":[],"nodes":[
                    {"type":"con","id":7,"app_id":"foot","name":"one","marks":["_spark-shell.min.float.7"]},
                    {"type":"con","id":9,"app_id":"zed","name":"two","marks":[]},
                    {"type":"con","id":11,"app_id":null,"marks":[],"nodes":[
                        {"type":"con","id":12,"app_id":"mpv","name":"three","marks":["_spark-shell.min.tiled.12"]}]}]},
                {"type":"floating_con","id":10,"app_id":"foot","name":"~","marks":["_spark-shell.min.FB.10"]}
            ]}]}
        ]});
        let ids: Vec<(i64, String)> = minimized(&tree).into_iter().map(|w| (w.id, w.app)).collect();
        assert_eq!(ids, vec![(7, "foot".into()), (12, "mpv".into()), (10, "foot".into())]);
    }

    #[test]
    fn a_screen_rests_while_it_shows_the_rest_workspace() {
        assert!(rests("idle", "idle") && rests("idle HDMI-A-1", "idle") && rests("idle ", "idle"));
        for other in ["idler", "idle-2", "1", "", "Idle", "my idle", " idle"] {
            assert!(!rests(other, "idle"), "{other}");
        }
        // no rest name: never
        assert!(!rests("idle", "") && !rests("", "") && !rests(" 1", ""));
        let tree = |a: &str, b: &str| {
            serde_json::json!({"type": "root", "nodes": [
                {"type": "output", "name": "__i3", "nodes": []},
                {"type": "output", "name": "DP-1", "current_workspace": a, "nodes": []},
                {"type": "output", "name": "HDMI-A-1", "current_workspace": b, "nodes": []}
            ]})
        };
        assert_eq!(resting(&tree("idle", "idle HDMI-A-1"), "idle"), ["DP-1", "HDMI-A-1"]);
        assert_eq!(resting(&tree("2", "idle HDMI-A-1"), "idle"), ["HDMI-A-1"]);
        // a state of the screen: its own workspace back, or one named alike, and it rests no more
        assert!(resting(&tree("2", "idler"), "idle").is_empty());
        assert!(resting(&tree("idle", "idle HDMI-A-1"), "").is_empty());
    }

    #[test]
    fn the_catalog_gives_icons_by_id_and_class() {
        let cat = serde_json::json!([
            {"id":"foot.desktop","wm_class":"","icon":"/s/icons/24/a.png"},
            {"id":"org.mozilla.firefox.desktop","wm_class":"firefox","icon":"/s/icons/24/b.png"},
            {"id":"x.desktop","wm_class":"X","icon":""}
        ]);
        assert_eq!(
            icon_paths(&cat),
            vec![
                ("foot".into(), "/s/icons/24/a.png".into()),
                ("org.mozilla.firefox".into(), "/s/icons/24/b.png".into()),
                ("firefox".into(), "/s/icons/24/b.png".into()),
            ]
        );
    }

    #[test]
    fn the_dialogs_icon_key_is_its_app_id() {
        assert_eq!(icon_key(DIALOG), "spark-dialog");
    }

    #[test]
    fn a_full_pad_always_keeps_its_handle_to_be_moved_by() {
        // #a4-pad-arrange: a drag from an icon moves the icon, so the pad itself is moved by its handle, which no
        // number of windows takes: full as a row, a column and on the bar, in either view
        let m = m();
        for view in [View::Icons, View::Names] {
            for (column, bar) in [(false, false), (true, false), (false, true)] {
                let want = Want {
                    view,
                    band: false,
                    column,
                    bar,
                    w: 0,
                    h: 0,
                };
                let room = (900, if bar { 30 } else { 600 });
                let k = capacity(&want, room, &m) + 40;
                let l = layout(k, &want, room, &m);
                let r = l.lead_rect(&m);
                assert!(r.w > 0 && r.h > 0, "{view:?} column={column} bar={bar}: a handle's room");
                let at = (r.x as f64 + r.w as f64 / 2.0, r.y as f64 + r.h as f64 / 2.0);
                assert_eq!(hit(&l, k, &m, at.0, at.1, None), Hit::Handle, "{view:?} column={column} bar={bar}");
            }
        }
    }

    #[test]
    fn metrics_scale_with_the_text() {
        assert_eq!(Metrics::for_text(16.0).slot_max, 228);
        assert_eq!(Metrics::for_text(24.0).tool, 54);
        assert_eq!(Metrics::for_text(24.0).lead, 30);
        assert_eq!(Metrics::for_text(f64::NAN), Metrics::for_text(16.0));
        // the air, the snapping and the grips stay as they are at any text size
        let big = Metrics::for_text(24.0);
        assert_eq!((big.gap, big.snap, big.unsnap, big.grip), (8, 48, 96, 8));
    }
}
