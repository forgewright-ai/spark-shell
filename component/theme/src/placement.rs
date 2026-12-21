//! Winpad and the on-screen keyboard place a rectangle in logical output coordinates.
//! Only the caller knows about layers, reserved space and the size of its content.

pub const SNAP: i32 = 48;
pub const UNSNAP: i32 = 96;
/// The pointer goes this far with the button held before a press is a drag.
pub const DRAG_START: f64 = 6.0;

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
pub fn position(place: Place, w: i32, h: i32, aw: i32, ah: i32, gap: i32) -> (i32, i32) {
    match place {
        Place::Bar => (0, 0),
        Place::Dock(Edge::Bottom, a) => (along_at(a, w, aw, gap), ah - gap - h),
        Place::Dock(Edge::Top, a) => (along_at(a, w, aw, gap), gap),
        Place::Dock(Edge::Left, a) => (gap, along_at(a, h, ah, gap)),
        Place::Dock(Edge::Right, a) => (aw - gap - w, along_at(a, h, ah, gap)),
        Place::Free(x, y) => (clamp(x, 0, aw - w), clamp(y, 0, ah - h)),
    }
}

/// The edge a dragged pad holds, from the pointer at `at` in the usable area (the bar's edge counted from the
/// bar), never from the pad's own outline, which the edge changes: the nearest edge within the snapping distance;
/// an edge held stays until the pointer is `unsnap` from it, so a pointer trembling at the line never flips the
/// pad's shape. The drop docks at the edge the drag holds.
pub fn drag_edge(held: Option<Edge>, at: (f64, f64), aw: i32, ah: i32, snap: i32, unsnap: i32) -> Option<Edge> {
    let off = |e: Edge| match e {
        Edge::Left => at.0,
        Edge::Right => aw as f64 - at.0,
        Edge::Top => at.1,
        Edge::Bottom => ah as f64 - at.1,
    };
    if let Some(e) = held.filter(|&e| off(e) < unsnap as f64) {
        return Some(e);
    }
    [Edge::Left, Edge::Right, Edge::Top, Edge::Bottom]
        .into_iter()
        .map(|e| (e, off(e)))
        .filter(|&(_, d)| d <= snap as f64)
        .min_by(|a, b| a.1.total_cmp(&b.1))
        .map(|(e, _)| e)
}

/// Along an edge: the center within the snapping distance, or either end within it of its corner,
/// else where the pad was let go.
pub fn snap_along(edge: Edge, r: Rect, aw: i32, ah: i32, gap: i32, snap: i32) -> Along {
    let (pos, len, span) = if edge.side() { (r.y, r.h, ah) } else { (r.x, r.w, aw) };
    let c = pos + len / 2;
    if (c - span / 2).abs() <= snap {
        Along::Center
    } else if pos - gap <= snap {
        Along::Start
    } else if span - gap - (pos + len) <= snap {
        Along::End
    } else {
        Along::At(c)
    }
}
