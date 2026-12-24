//! The bar, pure: the modules a status line says, each with its facts, and the look it says; the levels as
//! they are drawn, the hand's change at once and the number's flow; where everything stands, the
//! workspaces' ten places and their plate among them; what a bar short of width gives up; what the pointer
//! and the keys reach and what they send back, and when the pointer off the bar gives the keys back; what
//! a frame shows, each thing in its tone; and the text of the state file. No Wayland, no sway, no file, no
//! environment, no clock: the time is handed in.

use serde_json::Value;

/// The name a click on home's menu, or on the three dots, is sent under: it opens home.
pub const MENU: &str = "menu";
/// The object that is the look, by its name: never a module or a target.
pub const LOOK: &str = "look";
/// The module that says windows wait on the pad and its place is this bar: nothing is drawn for it, and the bar
/// keeps the pad's room (its grip and one cell) before any module of its own (v0.166).
pub const PAD_ROOM: &str = "room";
/// The group of the time and the notifications' sign: a hairline stands before it, and it stays on a bar
/// short of width.
pub const TIME: &str = "time";
/// The id of the cell that stands for the modules left out.
pub const MORE: &str = "more";
/// The click that asks spark-shell to move a module or its group: its part is the move's own word.
pub const MOVE: &str = "move";
/// How long a bar holds the order it drew at a drop, in milliseconds, while no line says it: a line that says an
/// older order in that time is not drawn, and after it the line's word stands again. Two seconds: spark-shell reads
/// the click, writes the config and builds a whole line before the order comes back, near a second on a busy machine.
pub const HOLD_MS: u64 = 2000;
/// What the cell for the modules left out shows, and the cell before the first line: three dots.
pub const ELLIPSIS: &str = "\u{2026}";
/// What stands where the status would be while spark-shell's status is broken: a warning sign, as text.
pub const WARNING: &str = "\u{26a0}\u{fe0e}";
/// The cells a note (the dots before the first line, the warning) keeps.
const NOTE_CELLS: i32 = 2;
/// The most cells one text may keep, and the most characters read of one.
const CELLS_MOST: usize = 400;
/// The most places the workspaces may always have: 1 to 10, the numbers Super+1 to Super+0 go to.
pub const PLACES: i32 = 10;
/// The places by default: 1 to 5. A workspace past them has a place while it is there.
pub const WORKSPACES: i32 = 5;
/// A place's cells, the plate's too: its two digits stand in the middle two.
const PLACE_CELLS: i32 = 3;
/// A gauge's cells.
pub const GAUGE_CELLS: i32 = 5;
/// An icon's cells: it stands in the middle of them, the text's size.
pub const ICON_CELLS: i32 = 2;
/// A number's cells before its unit: two digits. Its digits stand at the left, one cell after the icon or the gauge,
/// and its unit follows them; 100 takes the unit's cell, and its unit gives way.
pub const DIGIT_CELLS: i32 = 2;
/// What follows a number where its line names no unit: the percent sign.
pub const PERCENT: &str = "%";
/// The most cells a unit keeps: degrees Celsius are two.
const UNIT_MOST: usize = 2;
/// The cells between a module's parts, between the modules of a group, and between groups: an icon and the
/// next one of its group are four cells apart, a finger's width on a touch screen.
const PART_GAP: i32 = 1;
/// The module that gives way before the pad's room does: what plays, whose title is as long as its track's.
pub const ELASTIC: &str = "media";
/// The running timer in Time has its own count (#407).
pub const TIMER: &str = "timer";
/// A text cut for that room says four cells at least: with fewer it is left out, and the sign stands alone.
const TEXT_LEAST: i32 = 4;
/// The pad's cells that what plays leaves room for, at most: a pad with more windows folds them while a title shows.
const PAD_MOST: i32 = 3;
pub const MODULE_GAP: i32 = 2;
/// Between groups: three cells, the group's grip in the middle one.
pub const GROUP_GAP: i32 = 3;
/// How far a part's target reaches into the room beside it, in cells: a click that far from a part is on it, so
/// two parts of a group leave no dead room between them.
const REACH_CELLS: i32 = 1;
/// The cell of room at the bar's right edge, as the mark has one at the left.
const EDGE_CELLS: i32 = 1;
/// What a wheel step, or Up or Down, changes a level by, and what a click on a gauge is rounded to.
pub const STEP: i32 = 5;
/// How far the pointer goes with the button held on the bar's own ground before the press is a drag of the bar.
pub const DRAG_START: f64 = 6.0;
/// How thick the line is that shows, at the screen's other edge, where a dragged bar would land.
pub const GUIDE: i32 = 3;
/// The name a drop of the bar is sent under, its instance the edge: spark-shell stands the bar there.
pub const BAR: &str = "bar";
/// How far the pointer may travel off the bar, in cells, before a bar that has the keys gives them back.
pub const TRAVEL_CELLS: i32 = 3;
/// How far a dim part on a chip is raised from the dim color toward the text's: halfway.
pub const RAISE: f64 = 0.5;
/// How long a digit takes to flow, in milliseconds.
pub const FLOW_MS: u64 = 120;
/// How long a step of the hand waits for the status's answer, in milliseconds: within that time a line
/// that says its value, while a later step waits too, is an old answer.
pub const HAND_MS: u64 = 1000;
/// The star family's gauge pair, full and light: the bar's until the environment or a line says one.
pub const PAIR: (&str, &str) = ("\u{2501}", "\u{2500}");

/// A rectangle in the surface's logical pixels.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Rect {
    pub x: i32,
    pub y: i32,
    pub w: i32,
    pub h: i32,
}

impl Rect {
    pub const fn new(x: i32, y: i32, w: i32, h: i32) -> Rect {
        Rect { x, y, w, h }
    }

    /// Whether a point is inside: the left and top edges are, the right and bottom ones are not.
    pub fn contains(&self, x: f64, y: f64) -> bool {
        x >= self.x as f64 && x < (self.x + self.w) as f64 && y >= self.y as f64 && y < (self.y + self.h) as f64
    }

    pub fn right(&self) -> i32 {
        self.x + self.w
    }
}

/// The screen edge the bar stands at.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Edge {
    #[default]
    Top,
    Bottom,
    Left,
    Right,
}

mod rail;
impl Edge {
    pub fn side(self) -> bool {
        matches!(self, Self::Left | Self::Right)
    }
    /// BAR_POSITION: bottom, or the top for anything else.
    pub fn parse(s: Option<&str>) -> Edge {
        match s.map(str::trim) {
            Some("bottom") => Edge::Bottom,
            Some("left") => Edge::Left,
            Some("right") => Edge::Right,
            _ => Edge::Top,
        }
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

/// How a module is, as spark-shell says it: the bar picks each part's tone by it.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum State {
    #[default]
    Ok,
    Muted,
    Off,
    Missing,
    Wrong,
    Asks,
    Records,
}

impl State {
    fn of(word: Option<&str>) -> State {
        match word {
            Some("muted") => State::Muted,
            Some("off") => State::Off,
            Some("missing") => State::Missing,
            Some("wrong") => State::Wrong,
            Some("asks") => State::Asks,
            Some("records") => State::Records,
            _ => State::Ok,
        }
    }

    pub fn word(self) -> &'static str {
        match self {
            State::Ok => "ok",
            State::Muted => "muted",
            State::Off => "off",
            State::Missing => "missing",
            State::Wrong => "wrong",
            State::Asks => "asks",
            State::Records => "records",
        }
    }

    /// The sign's tone: the text's color while all is well; dim when muted, as its gauge is, off or missing;
    /// red for what is wrong or records; the attention color for what asks.
    pub fn sign(self) -> Tone {
        match self {
            State::Ok => Tone::Text,
            State::Muted | State::Off | State::Missing => Tone::Dim,
            State::Wrong | State::Records => Tone::Alert,
            State::Asks => Tone::Attention,
        }
    }

    /// The tone of a module's number, and of its text beside a sign: dim when off or missing. A module with
    /// no sign has its text in the sign's tone.
    pub fn text(self) -> Tone {
        match self {
            State::Off | State::Missing => Tone::Dim,
            _ => Tone::Text,
        }
    }

    /// The tone of a gauge's full cells: dim when muted or off, so every cell is. Its light cells are always dim.
    pub fn gauge(self) -> Tone {
        match self {
            State::Muted | State::Off | State::Missing => Tone::Dim,
            _ => Tone::Text,
        }
    }

    /// Whether the number is drawn: muted or with no device its cells stay empty.
    pub fn numbered(self) -> bool {
        !matches!(self, State::Muted | State::Missing)
    }
}

/// The status as a whole: before the first line, lines coming, or the stream broken.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Status {
    Loading,
    Ok,
    Error,
}

impl Status {
    pub fn word(self) -> &'static str {
        match self {
            Status::Loading => "loading",
            Status::Ok => "ok",
            Status::Error => "error",
        }
    }
}

/// A text's glyphs, a cell each: a character with the marks that join it (a variation selector, a
/// combining mark, a joiner).
pub fn glyphs(s: &str) -> Vec<String> {
    let mut out: Vec<String> = vec![];
    for c in s.chars() {
        let joins = matches!(c as u32, 0x0300..=0x036f | 0x200d | 0x20d0..=0x20ff | 0xfe00..=0xfe0f);
        match out.last_mut() {
            Some(last) if joins => last.push(c),
            _ => out.push(c.to_string()),
        }
    }
    out
}

/// A string as the bar keeps it: no control character, and no more characters than a text may keep cells.
fn plain(s: &str) -> String {
    s.chars().filter(|c| !c.is_control()).take(CELLS_MOST).collect()
}

/// A number's unit as a line says it: one or two glyphs with no blank and no control character; none (the percent
/// sign) for nothing said, or for anything else.
fn unit(said: Option<&str>) -> Vec<String> {
    let said = said.map(str::trim).unwrap_or_default();
    let one = glyphs(said);
    if one.is_empty() || one.len() > UNIT_MOST || said.chars().any(|c| c.is_control() || c.is_whitespace()) {
        return vec![];
    }
    one
}

/// One module of a status line: facts, and no word on how they look.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Module {
    pub name: String,
    /// The group it stands in: modules of one group stand closer.
    pub group: String,
    /// Its glyph, or its word; empty when it has none.
    pub sign: String,
    /// Its icon's name: drawn where the sign would stand when the bar has that drawing; empty when it has none.
    pub icon: String,
    /// The plain text after the sign; empty when none.
    pub text: String,
    /// The cells kept for the text, its widest: a text that changes moves nothing.
    pub cells: i32,
    pub bold: bool,
    pub state: State,
    /// 0 to 100 when the module has a level.
    pub level: Option<i32>,
    /// A reading of its own, signed, where the line says one: the heat (#a4-temperature). Its number is drawn from
    /// this, and its gauge from the level, which stays 0 to 100.
    pub reading: Option<i32>,
    /// The level can be set from the bar.
    pub set: bool,
    /// Its control is on the bar: the number, where it has a level.
    pub pinned: bool,
    /// A pinned level draws its gauge beside its number. A line that does not say is one from before v0.171,
    /// where every pinned level drew it.
    pub gauge: bool,
    /// What follows its number, a cell a glyph; none where the line names none, and the percent sign stands (v0.176).
    pub unit: Vec<String>,
    /// A click on its sign or its text changes something in place and opens nothing: the keys stay on it.
    pub toggle: bool,
    /// Its name and state in words.
    pub label: Option<String>,
    /// A level for each screen, by its port, where the line says one: the brightness. Each output's bar shows its own
    /// screen's, and a screen the line does not name has none of it.
    pub outputs: Vec<(String, i32)>,
    /// Each screen's label, by its port, where the line says one: a screen's target names that screen's level.
    pub labels: Vec<(String, String)>,
}

impl Module {
    /// An object with a name; anything else is no module.
    fn of(v: &Value) -> Option<Module> {
        let o = v.as_object()?;
        let said = |k: &str| o.get(k).and_then(Value::as_str).map(plain).unwrap_or_default();
        let flag = |k: &str| o.get(k).and_then(Value::as_bool).unwrap_or(false);
        let name = said("name");
        if name.is_empty() {
            return None;
        }
        let text = said("text");
        let cells = o.get("cells").and_then(Value::as_i64).filter(|n| *n >= 0);
        Some(Module {
            name,
            group: said("group"),
            sign: said("sign"),
            icon: said("icon"),
            cells: cells.map_or(glyphs(&text).len(), |n| (n as usize).min(CELLS_MOST)) as i32,
            text,
            bold: flag("bold"),
            state: State::of(o.get("state").and_then(Value::as_str)),
            level: o.get("level").and_then(Value::as_i64).map(|n| n.clamp(0, 100) as i32),
            // up to a timer's minutes in hours and minutes; a plain number is drawn within -99 to 999
            reading: o.get("number").and_then(Value::as_i64).map(|n| n.clamp(-99, HOURS_MOST as i64) as i32),
            set: flag("set"),
            pinned: flag("pinned"),
            gauge: o.get("gauge").and_then(Value::as_bool).unwrap_or_else(|| flag("pinned")),
            unit: unit(o.get("unit").and_then(Value::as_str)),
            toggle: flag("toggle"),
            label: Some(said("label").trim().to_string()).filter(|s| !s.is_empty()),
            outputs: o
                .get("outputs")
                .and_then(Value::as_object)
                .map(|ports| {
                    ports
                        .iter()
                        .filter_map(|(port, level)| Some((plain(port), level.as_i64()?.clamp(0, 100) as i32)))
                        .filter(|(port, _)| !port.is_empty())
                        .collect()
                })
                .unwrap_or_default(),
            labels: o
                .get("labels")
                .and_then(Value::as_object)
                .map(|ports| {
                    ports
                        .iter()
                        .filter_map(|(port, label)| Some((plain(port), plain(label.as_str()?).trim().to_string())))
                        .filter(|(port, label)| !port.is_empty() && !label.is_empty())
                        .collect()
                })
                .unwrap_or_default(),
        })
    }

    /// The module on an output's bar: the key its level is kept under and its level. A module with a level for each
    /// screen is kept as name@port, at that screen's level; on a screen the line does not name it is not on the bar.
    pub fn on(&self, output: &str) -> Option<(String, Option<i32>)> {
        if self.outputs.is_empty() {
            return Some((self.name.clone(), self.level));
        }
        self.outputs
            .iter()
            .find(|(port, _)| port == output)
            .map(|(port, level)| (format!("{}@{port}", self.name), Some(*level)))
    }

    /// Every level the module has, each under its key: its own, or one for each screen. A reading with no level
    /// stands for it, so its number flows as a level's does: a running timer's count (#407).
    fn keyed(&self) -> Vec<(String, i32)> {
        if self.outputs.is_empty() {
            return self.level.or(self.reading).map(|l| (self.name.clone(), l)).into_iter().collect();
        }
        self.outputs.iter().map(|(port, level)| (format!("{}@{port}", self.name), *level)).collect()
    }

    /// The module's name and state in words: its label, else its name; never empty.
    pub fn title(&self) -> String {
        self.label.clone().unwrap_or_else(|| self.name.clone())
    }

    /// Its title on an output's bar: that screen's label where the line says one, else its title.
    pub fn title_on(&self, output: &str) -> String {
        self.labels
            .iter()
            .find(|(port, _)| port == output)
            .map_or_else(|| self.title(), |(_, label)| label.clone())
    }

    /// What follows its number: its unit, the percent sign where it has none.
    pub fn units(&self) -> Vec<String> {
        if self.unit.is_empty() {
            vec![PERCENT.into()]
        } else {
            self.unit.clone()
        }
    }
}

pub use spark_theme::{dark_ground, hex, Rgb as Color};

/// The ground's alpha said as a number, kept within 0 to 1; None for anything else. BAR_ALPHA and a
/// status line's look are both read by this.
pub fn alpha(s: &str) -> Option<f64> {
    s.trim().parse::<f64>().ok().filter(|a| a.is_finite()).map(|a| a.clamp(0.0, 1.0))
}

/// One glyph of the family's gauge pair, the blanks around it dropped; None for anything that is not one
/// glyph. BAR_GAUGE_FULL, BAR_GAUGE_LIGHT and a status line's look are read by this.
pub fn pair_glyph(s: &str) -> Option<String> {
    let s = s.trim();
    let one = glyphs(s);
    (one.len() == 1 && !s.chars().any(char::is_control)).then(|| s.to_string())
}

/// Whether the digits flow, said as yes or no; None for anything else. BAR_MOTION and a status line's look
/// are read by this.
pub fn motion(s: &str) -> Option<bool> {
    match s.trim() {
        "yes" => Some(true),
        "no" => Some(false),
        _ => None,
    }
}

/// The look a status line says, in its object named look: the palette's slots, a color each, the ground's
/// alpha, the family's gauge pair and whether the digits flow, each a string in the form the environment
/// has it. A slot the line leaves out or gets wrong is None: the environment's stands for it.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Look {
    pub fg: Option<Color>,
    pub accent: Option<Color>,
    /// The dim tone.
    pub muted: Option<Color>,
    pub ground: Option<Color>,
    pub lit: Option<Color>,
    pub attention: Option<Color>,
    /// Red: what is wrong, what records.
    pub alert: Option<Color>,
    /// What is written on the accent: the plate's digits, and the keys' line on it.
    pub ink: Option<Color>,
    pub alpha: Option<f64>,
    /// The pair's full glyph and its light one: the gauges' cells and the workspaces' places.
    pub full: Option<String>,
    pub light: Option<String>,
    pub motion: Option<bool>,
    /// The font, as pango names it: a theme's typeface or a text size, worn with no start again.
    pub font: Option<String>,
}

/// A font's name as a line says it: plain text, some, and not long.
fn font_name(s: &str) -> Option<String> {
    let s = s.trim();
    (!s.is_empty() && s.len() <= 120 && !s.chars().any(char::is_control)).then(|| s.to_string())
}

impl Look {
    fn of(v: &Value) -> Look {
        let color = |k: &str| v[k].as_str().and_then(hex);
        Look {
            fg: color("fg"),
            accent: color("accent"),
            muted: color("muted"),
            ground: color("ground"),
            lit: color("lit"),
            attention: color("attention"),
            alert: color("alert"),
            ink: color("ink"),
            alpha: v["alpha"].as_str().and_then(alpha),
            full: v["full"].as_str().and_then(pair_glyph),
            light: v["light"].as_str().and_then(pair_glyph),
            motion: v["motion"].as_str().and_then(motion),
            font: v["font"].as_str().and_then(font_name),
        }
    }
}

/// One line of the status stream: the modules of a refresh, in the line's order, and the look it says, or
/// None for the header, the opening bracket and anything that is not an array. A comma before or after the
/// array is the stream's own. The object named look is the look and no module; of several, the last. An
/// object without a name is no module, and of two modules under one name the first stands.
pub fn parse_refresh(line: &str) -> Option<(Vec<Module>, Look)> {
    let line = line.trim();
    let line = line.strip_prefix(',').unwrap_or(line);
    let line = line.strip_suffix(',').unwrap_or(line).trim();
    let v: Value = serde_json::from_str(line).ok()?;
    let (mut modules, mut look): (Vec<Module>, Look) = (vec![], Look::default());
    for v in v.as_array()? {
        if v["name"] == LOOK {
            look = Look::of(v);
        } else if let Some(m) = Module::of(v) {
            if !modules.iter().any(|have| have.name == m.name) {
                modules.push(m);
            }
        }
    }
    Some((modules, look))
}

/// A line's modules alone.
pub fn parse_line(line: &str) -> Option<Vec<Module>> {
    parse_refresh(line).map(|(modules, _)| modules)
}

/// A level as the bar draws it: what the last line said, or what the hand set since, and the level
/// before it while the number flows from one to the other.
#[derive(Clone, Debug, PartialEq, Eq)]
struct Drawn {
    name: String,
    level: i32,
    from: i32,
    /// When the level changed, in milliseconds; none for a level that never did.
    since: Option<u64>,
    /// The steps of the hand the status has not answered yet: the values it set within the last HAND_MS,
    /// each with its time, in the order they were set.
    hand: Vec<(i32, u64)>,
}

impl Drawn {
    /// The steps the hand made longer ago than HAND_MS are forgotten: no answer to them is waited for.
    fn forget(&mut self, at: u64) {
        self.hand.retain(|(_, set)| at.saturating_sub(*set) < HAND_MS);
    }

    /// A line's level taken as the status's answer to the hand's steps, which it answers in turn: the
    /// earliest step that set this value is answered by it, and every step before that one with it. True
    /// when a later step is still unanswered: the line is an old answer and is not drawn. The answer to the
    /// last step leaves none: the burst is answered, and every line after it is news. A value no step set
    /// is news too, and answers none.
    fn answers(&mut self, level: i32) -> bool {
        match self.hand.iter().position(|set| set.0 == level) {
            Some(step) => {
                self.hand.drain(..=step);
                !self.hand.is_empty()
            }
            None => false,
        }
    }

    /// The level drawn from a time on, the number flowing to it from the one before.
    fn draw(&mut self, level: i32, at: u64) {
        (self.from, self.level, self.since) = (self.level, level, Some(at));
    }
}

/// A number on its way: from the level before to the level drawn, and how far, 0 to 1, eased out.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Flow {
    pub from: i32,
    pub to: i32,
    pub part: f64,
}

/// The levels the bar draws, by module. A wheel step, an arrow or a click on a gauge changes one at once;
/// the status's lines are the truth, and replace it, all but the old answers: in a burst of steps the
/// status answers each in turn, and a line that says the value of a step the hand made in the last
/// second, while a later step is still unanswered, is the answer to the earlier one and is not drawn. Once
/// the last step is answered the burst is over, and every line is news again. A level that changes,
/// either way, has its number flow for FLOW_MS from then.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Levels {
    all: Vec<Drawn>,
}

impl Levels {
    /// A line's levels, at a time in milliseconds. Each replaces the one drawn, the number flowing from one
    /// to the other, unless it is an old answer: the value of a step the hand made within the last second,
    /// with a later step still unanswered. The line that says the hand's last step confirms it, and with it
    /// the burst is answered: what a line says after that is news, a value the hand passed through too. A
    /// value no unanswered step set is the truth, as a change that failed is. A module the line does not
    /// name, or names without a level, has none. True when a drawn level changed, or a level came or went.
    pub fn said(&mut self, modules: &[Module], at: u64) -> bool {
        let mut all: Vec<Drawn> = vec![];
        let mut changed = false;
        for (name, level) in modules.iter().flat_map(Module::keyed) {
            let mut d = self.all.iter().find(|d| d.name == name).cloned().unwrap_or_else(|| {
                changed = true;
                Drawn {
                    name: name.clone(),
                    level,
                    from: level,
                    since: None,
                    hand: vec![],
                }
            });
            d.forget(at);
            let old = d.answers(level);
            if d.level != level && !old {
                d.draw(level, at);
                changed = true;
            }
            all.push(d);
        }
        changed |= all.len() != self.all.len();
        self.all = all;
        changed
    }

    /// The hand's change, at once: a module's level drawn as `level` from now, kept within 0 to 100, and
    /// remembered for HAND_MS as a step the status has yet to answer. True when the level drawn changed; a
    /// module with no level has none to set.
    pub fn set(&mut self, name: &str, level: i32, at: u64) -> bool {
        let level = level.clamp(0, 100);
        let Some(d) = self.all.iter_mut().find(|d| d.name == name) else {
            return false;
        };
        d.forget(at);
        d.hand.push((level, at));
        if d.level == level {
            return false;
        }
        d.draw(level, at);
        true
    }

    /// A module's level as it is drawn.
    pub fn level(&self, name: &str) -> Option<i32> {
        self.all.iter().find(|d| d.name == name).map(|d| d.level)
    }

    /// Every level drawn, in the line's order.
    pub fn each(&self) -> impl Iterator<Item = (&str, i32)> {
        self.all.iter().map(|d| (d.name.as_str(), d.level))
    }

    /// A module's number on its way at a time; none once FLOW_MS have passed, and for a level that never changed.
    pub fn flow(&self, name: &str, at: u64) -> Option<Flow> {
        let d = self.all.iter().find(|d| d.name == name)?;
        let passed = at.saturating_sub(d.since?);
        (passed < FLOW_MS).then(|| Flow {
            from: d.from,
            to: d.level,
            part: ease(passed as f64 / FLOW_MS as f64),
        })
    }
}

/// How far a move is at `t` of its time, 0 to 1: eased out, fast at first and slow into place.
pub fn ease(t: f64) -> f64 {
    let t = if t.is_finite() { t.clamp(0.0, 1.0) } else { 1.0 };
    1.0 - (1.0 - t).powi(3)
}

/// A number's cells: its digits from the left, then its unit, and the cells after them empty. Two digits and a unit
/// fill the cells of a percentage; 100 fills them with its digits, and its unit gives way, as it does for a reading
/// of three characters with its minus (-40).
/// The unit h says minutes in hours and minutes, as a timer's length is typed: 150 is 2h30m, 120 is 2h (#407).
pub fn number(level: i32, unit: &[String]) -> Vec<Option<String>> {
    let room = number_cells(unit) as usize;
    let said = if hours(unit) {
        let m = level.clamp(0, HOURS_MOST);
        if m % 60 == 0 {
            format!("{}h", m / 60)
        } else {
            format!("{}h{}m", m / 60, m % 60)
        }
    } else {
        level.clamp(-99, 999).to_string()
    };
    let mut out: Vec<Option<String>> = said.chars().map(|c| Some(c.to_string())).collect();
    if !hours(unit) && out.len() + unit.len() <= room {
        out.extend(unit.iter().cloned().map(Some));
    }
    out.resize(room, None);
    out
}

/// The most minutes the unit h says: 99h59m, in its six cells.
const HOURS_MOST: i32 = 99 * 60 + 59;

/// Whether a number says minutes in hours and minutes: its unit is h.
fn hours(unit: &[String]) -> bool {
    unit.len() == 1 && unit[0] == "h"
}

/// The cells a number takes: two digits and its unit, or six for hours and minutes.
pub fn number_cells(unit: &[String]) -> i32 {
    if hours(unit) {
        6
    } else {
        DIGIT_CELLS + unit.len() as i32
    }
}

/// The cells a gauge of five draws full for a level: level x 5 / 100, rounded, and at least one above zero.
pub fn full_cells(level: i32) -> i32 {
    match level.clamp(0, 100) {
        0 => 0,
        l => ((l * GAUGE_CELLS + 50) / 100).max(1),
    }
}

/// The level a click on a gauge asks for: the place clicked along its width, to the nearest STEP, in the
/// whole numbers spark-shell reckons it in: (x * 100 / width + 2) / 5 * 5, each division dropping its
/// remainder, kept within 0 to 100. So the level drawn at once is the one the status sets. None for a
/// gauge of no width: spark-shell sets nothing from one.
pub fn level_at(x: i32, width: i32) -> Option<i32> {
    (width > 0).then(|| ((x.saturating_mul(100) / width + STEP / 2) / STEP * STEP).clamp(0, 100))
}

/// A glyph of a number in its cell: where it stands below its place, in cell heights; above it when negative.
#[derive(Clone, Debug, PartialEq)]
pub struct Roll {
    pub glyph: String,
    pub shift: f64,
}

/// What a number's cells show `part` of the way (0 to 1) from one level to another, its unit after its digits. A
/// cell whose glyph does not change shows it, still. In a cell whose glyph changes, the old one leaves, upward
/// when the level rose and downward when it fell, and the new one follows it in from the other side, a cell's
/// height behind: from 9 to 10 the unit rolls a cell on.
pub fn rolls(from: i32, to: i32, unit: &[String], part: f64) -> Vec<Vec<Roll>> {
    let (old, new) = (number(from, unit), number(to, unit));
    let part = if part.is_finite() { part.clamp(0.0, 1.0) } else { 1.0 };
    let way = if to > from { -1.0 } else { 1.0 };
    old.into_iter()
        .zip(new)
        .map(|(old, new)| {
            if old == new || part >= 1.0 {
                return new.map(|glyph| Roll { glyph, shift: 0.0 }).into_iter().collect();
            }
            let leaves = old.map(|glyph| Roll { glyph, shift: way * part });
            let comes = new.map(|glyph| Roll {
                glyph,
                shift: way * (part - 1.0),
            });
            leaves.into_iter().chain(comes).collect()
        })
        .collect()
}

/// A workspace as sway lists it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Workspace {
    /// Its number; none when its name has none.
    pub num: Option<i32>,
    pub name: String,
    pub output: String,
    /// Shown on its output now.
    pub visible: bool,
    /// The one workspace sway has the focus on.
    pub focused: bool,
    pub urgent: bool,
}

/// The app id of spark-shell's dialog: home's window.
pub const HOME_APP: &str = "spark-dialog";
/// The start of the mark a minimized window wears, the pad's: the desktop's way and the window's id follow it.
pub const MINIMIZED: &str = "_spark-shell.min.";

/// Whether home is minimized, from sway's tree: a window of the dialog's wears the minimized mark. Home then
/// waits on the menu, not on the pad.
pub fn home_minimized(tree: &Value) -> bool {
    let mut stack = vec![tree];
    while let Some(n) = stack.pop() {
        let marked = n["marks"]
            .as_array()
            .is_some_and(|m| m.iter().any(|m| m.as_str().is_some_and(|m| m.starts_with(MINIMIZED))));
        if marked && n["app_id"].as_str() == Some(HOME_APP) {
            return true;
        }
        for key in ["nodes", "floating_nodes"] {
            stack.extend(n[key].as_array().into_iter().flatten());
        }
    }
    false
}

/// Whether a window event of sway's is about home's window: the tree is read again for it, and for no other.
pub fn about_home(event: &Value) -> bool {
    event["container"]["app_id"].as_str() == Some(HOME_APP)
}

/// sway's answer to get_workspaces, in number order; the ones without a number after, as sway has them.
pub fn workspaces(v: &Value) -> Vec<Workspace> {
    let mut all: Vec<Workspace> = v
        .as_array()
        .map(|a| {
            a.iter()
                .map(|w| Workspace {
                    num: w["num"].as_i64().filter(|n| (0..=i32::MAX as i64).contains(n)).map(|n| n as i32),
                    name: w["name"].as_str().unwrap_or("").to_string(),
                    output: w["output"].as_str().unwrap_or("").to_string(),
                    visible: w["visible"] == true,
                    focused: w["focused"] == true,
                    urgent: w["urgent"] == true,
                })
                .collect()
        })
        .unwrap_or_default();
    all.sort_by_key(|w| w.num.map_or((1, 0), |n| (0, n)));
    all
}

/// Whether a workspace's name is a rest name: the rest name itself, or the rest name, a space and more
/// (idle, idle DP-1). With no rest name, none is.
pub fn rests(rest: &str, name: &str) -> bool {
    !rest.is_empty() && name.strip_prefix(rest).is_some_and(|more| more.is_empty() || more.starts_with(' '))
}

/// Whether an output rests: the workspace it shows now has a rest name. Such an output has no bar.
pub fn resting(rest: &str, workspaces: &[Workspace], output: &str) -> bool {
    workspaces.iter().any(|w| w.output == output && w.visible && rests(rest, &w.name))
}

/// A name as sway's command line takes it whole, no word of it a command: in double quotes, where sway reads a
/// separator, an apostrophe and a backslash as they are (it reads no escape there). A double quote stands
/// between apostrophes of its own, and sway joins the pieces. With the quotes and the backslashes dropped, as
/// they were, a click on such a workspace showed another one, named without them.
fn quoted(name: &str) -> String {
    let whole: String = name.chars().filter(|c| !c.is_control()).collect();
    if whole.is_empty() {
        return "\"\"".to_string();
    }
    let piece = |p: &str| if p.is_empty() { String::new() } else { format!("\"{p}\"") };
    whole.split('"').map(piece).collect::<Vec<_>>().join("'\"'")
}

/// sway's binding mode, from its answer to get_binding_state: its name, or None in the default mode.
pub fn mode(v: &Value) -> Option<String> {
    v["name"].as_str().filter(|n| !n.is_empty() && *n != "default").map(String::from)
}

/// The key that leaves a binding mode, from sway's config text (get_config): a binding in the mode's block that goes
/// back to default, Escape where there is one. Named as the keys are said elsewhere: Esc, Enter.
pub fn mode_exit(config: &str, name: &str) -> Option<String> {
    let words = |l: &str| l.split_whitespace().map(|w| w.trim_matches('"').to_string()).collect::<Vec<_>>();
    let mut depth = 0usize;
    let mut keys: Vec<String> = vec![];
    for line in config.lines() {
        let w = words(line);
        let opens = line.trim_end().ends_with('{');
        if depth == 0 {
            // mode [--pango_markup] "NAME" {
            let own = w.first().is_some_and(|m| m == "mode") && w.iter().skip(1).find(|x| !x.starts_with("--")) == Some(&name.to_string());
            if own && opens {
                depth = 1;
            }
            continue;
        }
        if opens {
            depth += 1;
        } else if line.trim() == "}" {
            depth -= 1;
            if depth == 0 {
                break;
            }
        } else if depth == 1 && w.first().is_some_and(|b| b == "bindsym" || b == "bindcode") {
            let rest: Vec<&String> = w.iter().skip(1).filter(|x| !x.starts_with("--")).collect();
            if rest.len() == 3 && rest[1] == "mode" && rest[2] == "default" {
                keys.push(rest[0].clone());
            }
        }
    }
    let key = keys.iter().find(|k| *k == "Escape").or(keys.first())?;
    Some(match key.as_str() {
        "Escape" => "Esc".into(),
        "Return" => "Enter".into(),
        k => k.into(),
    })
}

/// What the bar says for a binding mode: its name and the key out of it, in the person's language.
pub fn mode_words(name: &str, exit: Option<&str>) -> String {
    let name = spark_theme::lang::tr(name);
    match exit {
        Some(key) => format!("{name} \u{b7} {}", spark_theme::lang::tr(key)),
        None => name,
    }
}

/// Whether a full-screen window hides an output's bar, by sway's tree: one on the workspace the output shows, or one
/// over every output. A workspace's own mode is no window's: sway says 1 of each.
pub fn covered(tree: &Value, output: &str) -> bool {
    fn kids<'a>(n: &'a Value, k: &str) -> impl Iterator<Item = &'a Value> {
        n[k].as_array().into_iter().flatten()
    }
    fn full(n: &Value, least: i64) -> bool {
        let own = n["type"] != "workspace" && n["fullscreen_mode"].as_i64() >= Some(least);
        own || kids(n, "nodes").chain(kids(n, "floating_nodes")).any(|k| full(k, least))
    }
    let shown = kids(tree, "nodes").filter(|o| o["name"] == output);
    full(tree, 2)
        || shown
            .flat_map(|o| kids(o, "nodes").filter(|w| w["name"] == o["current_workspace"]))
            .any(|w| full(w, 1))
}

impl Workspace {
    /// workspace:N, or workspace:NAME without a number.
    pub fn id(&self) -> String {
        match self.num {
            Some(n) => format!("workspace:{n}"),
            None => format!("workspace:{}", self.name),
        }
    }

    /// Its name as a control: "workspace 2", the word in the person's language as spark-shell hands it
    /// (BAR_WORKSPACE_WORD); the bar keeps no catalog of its own.
    pub fn title(&self) -> String {
        let word = std::env::var("BAR_WORKSPACE_WORD")
            .ok()
            .filter(|w| !w.trim().is_empty() && w.chars().count() <= 32 && !w.chars().any(char::is_control));
        let word = word.as_deref().unwrap_or("workspace");
        match self.num {
            Some(n) => format!("{word} {n}"),
            None => format!("{word} {}", self.name).trim().to_string(),
        }
    }

    /// The sway command that shows it.
    pub fn command(&self) -> String {
        match self.num {
            Some(n) => format!("workspace number {n}"),
            None => format!("workspace {}", quoted(&self.name)),
        }
    }

    /// What its plate says, in two cells: its number's last two digits (02, 10, 23), or without a number
    /// its name's first two characters.
    pub fn plate(&self) -> String {
        match self.num {
            Some(n) => format!("{:02}", n % 100),
            None => glyphs(&plain(&self.name)).into_iter().take(2).collect(),
        }
    }
}

/// Whether a workspace has one of the `count` places that always stand.
fn placed(w: &Workspace, count: i32) -> bool {
    w.num.is_some_and(|n| (1..=count).contains(&n))
}

/// A place in the workspaces' run, on one output's bar.
struct Place {
    id: String,
    name: String,
    command: String,
    label: String,
    /// A workspace exists there, on any output.
    full: bool,
    urgent: bool,
    /// This output shows it: it is the plate.
    plate: bool,
    focused: bool,
}

impl Place {
    fn of(id: String, name: String, command: String, label: String, there: &[&Workspace], output: &str) -> Place {
        let here = |w: &&&Workspace| w.output == output && w.visible;
        Place {
            id,
            name,
            command,
            label,
            full: !there.is_empty(),
            urgent: there.iter().any(|w| w.urgent),
            plate: there.iter().any(|w| here(&w)),
            focused: there.iter().filter(here).any(|w| w.focused),
        }
    }
}

/// The run's places on an output's bar: one for each of 1 to `count`, whether a workspace is there or not,
/// then one for every other workspace (a higher number, a name), in the order sway's list was put in. A
/// workspace with a rest name is left out, on every output's bar.
fn places(workspaces: &[Workspace], output: &str, rest: &str, count: i32) -> Vec<Place> {
    let workspaces: Vec<&Workspace> = workspaces.iter().filter(|w| !rests(rest, &w.name)).collect();
    let mut out = vec![];
    for n in 1..=count {
        let there: Vec<&Workspace> = workspaces.iter().copied().filter(|w| w.num == Some(n)).collect();
        out.push(Place::of(
            format!("workspace:{n}"),
            format!("workspace {n}"),
            format!("workspace number {n}"),
            format!("{n:02}"),
            &there,
            output,
        ));
    }
    for w in workspaces.iter().copied().filter(|w| !placed(w, count)) {
        // the number names it where no other has it, else its whole name
        let mut by = w.clone();
        by.num = by.num.filter(|n| workspaces.iter().filter(|o| o.num == Some(*n)).count() == 1);
        out.push(Place::of(by.id(), by.title(), by.command(), w.plate(), &[w], output));
    }
    out
}

/// What the owner chose for the bar itself: the order modules leave in when the width is short, the room
/// kept clear at the right end for another program's tray, and how many workspaces always have a place. What
/// is on the bar, and which controls are pinned, the status line says.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Prefs {
    pub overflow: Vec<String>,
    pub tray_width: i32,
    pub tray_output: String,
    /// The places that always stand, 1 to PLACES; any other (0, the default) is WORKSPACES.
    pub workspaces: i32,
}

impl Prefs {
    /// BAR_OVERFLOW (names apart by blanks), BAR_TRAY_WIDTH and BAR_TRAY_OUTPUT.
    pub fn new(overflow: &str, tray_width: i32, tray_output: &str) -> Prefs {
        Prefs {
            overflow: overflow.split_whitespace().map(String::from).collect(),
            tray_width: tray_width.max(0),
            tray_output: tray_output.trim().to_string(),
            workspaces: 0,
        }
    }

    /// BAR_WORKSPACES, the places that always stand: 1 to PLACES, any other value WORKSPACES.
    pub fn with_workspaces(self, count: &str) -> Prefs {
        let workspaces = count.trim().parse::<i32>().ok().filter(|n| (1..=PLACES).contains(n)).unwrap_or(WORKSPACES);
        Prefs { workspaces, ..self }
    }

    /// The places that always stand.
    pub fn places(&self) -> i32 {
        if (1..=PLACES).contains(&self.workspaces) {
            self.workspaces
        } else {
            WORKSPACES
        }
    }

    /// The pixels kept clear at the right end of an output's bar.
    pub fn tray_on(&self, output: &str) -> i32 {
        if self.tray_output.is_empty() || self.tray_output == output {
            self.tray_width
        } else {
            0
        }
    }
}

/// The bar's sizes, from its text's: one character cell, the bar's height and the mark's side.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Metrics {
    pub cell: i32,
    pub height: i32,
    pub mark: i32,
}

/// One bar placement covers every output. The preview and the shell's final check
/// both need six touch rows and space for the rail and its inward controls.
pub fn rail_fits(height: i32, (w, h): (i32, i32)) -> bool {
    height > 0 && w >= height.saturating_mul(3) && h >= height.max(44).saturating_mul(6)
}

#[test]
fn rail_minimum_tracks_text_and_touch_size() {
    assert!(!rail_fits(36, (1100, 234)));
    assert!(rail_fits(36, (108, 264)));
    assert!(!rail_fits(36, (107, 264)));
    assert!(!rail_fits(54, (162, 323)));
    assert!(rail_fits(54, (162, 324)));
}

impl Metrics {
    /// From the text's size in pixels and the width of "0" in the font: at 16 px, 36 high with a mark of 24.
    pub fn for_text(px: f64, zero: f64) -> Metrics {
        let px = if px.is_finite() && px >= 1.0 { px.min(256.0) } else { 16.0 };
        let zero = if zero.is_finite() && zero >= 1.0 { zero.min(256.0) } else { px * 0.6 };
        Metrics {
            cell: zero.ceil() as i32,
            height: (px * 2.25).round() as i32,
            mark: (px * 1.5).round() as i32,
        }
    }

    /// How far the plate's box stands in from the bar's top and bottom: a ninth of the height, 4 px of 36.
    pub fn inset(&self) -> i32 {
        (self.height as f64 / 9.0).round() as i32
    }

    /// An icon's side: the text's size, four ninths of the height, 16 px of 36.
    pub fn icon(&self) -> i32 {
        (self.height as f64 * 4.0 / 9.0).round() as i32
    }
}

/// The menu's three bars in a square of `side` device pixels: how far they stand in from its left and right,
/// how thick each is, and where each one's top is. They follow the icon set's drawing (12 by 2 at 1, 7 and 13
/// of 16) on whole pixels, the two gaps equal: a bar's thickness takes the side's parity, so the middle bar
/// is in the middle. None for a square too small for three bars and two gaps.
pub fn menu_bars(side: i32) -> Option<(i32, i32, [i32; 3])> {
    let unit = side as f64 / crate::icons::BOX;
    let (inset, edge) = ((2.0 * unit).round() as i32, unit.round() as i32);
    let mut thick = ((2.0 * unit).round() as i32).max(1);
    if (side - thick) % 2 != 0 {
        thick += if 2.0 * unit < thick as f64 && thick > 1 { -1 } else { 1 };
    }
    let middle = (side - thick) / 2;
    // a small square has no room for the set's margin above and below
    let edge = if middle - edge - thick >= 1 { edge } else { 0 };
    (middle - edge - thick >= 1 && side - 2 * inset >= 1).then_some((inset, thick, [edge, middle, side - edge - thick]))
}

/// Where a bar dragged by its ground is let go: the bottom with the pointer in the screen's lower half, else
/// the top. `y` is the pointer in the bar's own frame, which a held button keeps past the bar: under 0 above
/// it. `height` is the bar's and `screen` the screen's.
pub fn dropped(edge: Edge, y: f64, height: i32, screen: i32) -> Edge {
    let down = match edge {
        Edge::Top | Edge::Left => y,
        Edge::Bottom | Edge::Right => (screen - height) as f64 + y,
    };
    if down >= screen as f64 / 2.0 {
        Edge::Bottom
    } else {
        Edge::Top
    }
}

/// The edge a dragged bar's guide line shows at: where a drop now would stand the bar, when that is not where it
/// stands; none while it would stay. The same reading of the pointer as `dropped`.
pub fn guide_at(edge: Edge, y: f64, height: i32, screen: i32) -> Option<Edge> {
    let to = dropped(edge, y, height, screen);
    (to != edge).then_some(to)
}

/// Where the top of a dragged bar's copy stands on its screen, in the screen's own rows from its top: under the
/// pointer, held where the bar was pressed (`grab`, the press's y in the bar), and never past either edge. `y` is
/// the pointer in the bar's own frame, read as `dropped` reads it.
pub fn follow_top(edge: Edge, y: f64, grab: f64, height: i32, screen: i32) -> i32 {
    let down = match edge {
        Edge::Top | Edge::Left => y,
        Edge::Bottom | Edge::Right => (screen - height) as f64 + y,
    };
    ((down - grab).round() as i32).clamp(0, (screen - height).max(0))
}

/// The click that asks spark-shell to stand the bar at an edge: what a drop at the other edge sends.
pub fn stand_at(edge: Edge) -> Click {
    Click {
        name: BAR.into(),
        instance: edge.word().into(),
        button: 1,
        x: 0,
        y: 0,
        relative_x: 0,
        relative_y: 0,
        width: 0,
        height: 0,
        output: String::new(),
    }
}

/// The click that asks spark-shell for a move: the verb's own words in the part's place, a colon between.
pub fn move_click(mv: &crate::arrange::Move) -> Click {
    Click {
        name: MOVE.into(),
        instance: mv.word(),
        button: 1,
        x: 0,
        y: 0,
        relative_x: 0,
        relative_y: 0,
        width: 0,
        height: 0,
        output: String::new(),
    }
}

/// What a target is, in the state file's words.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Menu,
    Workspace,
    /// The sign or the text of a module that says toggle: a click changes something in place, and the keys stay.
    Toggle,
    /// The gauge of a level that can be set: a click sets it to the place clicked, Home and End to its ends.
    Level,
    Open,
}

impl Kind {
    pub fn word(self) -> &'static str {
        match self {
            Kind::Menu => "menu",
            Kind::Workspace => "workspace",
            Kind::Toggle => "toggle",
            Kind::Level => "level",
            Kind::Open => "open",
        }
    }
}

/// A color of the look, by what it is for: the surface has the color itself.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tone {
    /// The text's color: all that is well.
    Text,
    /// The dim color: what is off or missing, a place with no workspace, a gauge's light cells, the hairline.
    Dim,
    /// Red: what is wrong, what records.
    Alert,
    /// What asks for you: a module that asks, a workspace with an urgent window, the binding mode.
    Attention,
    /// The plate and the keys' line, and nothing else.
    Accent,
    /// The ground's color: the plate's digits, and the keys' line on it, when the look says no ink.
    Ground,
    /// The look's ink: the plate's digits, and the keys' line on it.
    Ink,
    /// The chip under the pointer.
    Lit,
    /// A dim part on a chip: the dim color raised toward the text's by RAISE, so the pointer never lowers
    /// its contrast.
    Raised,
}

/// Where a target's click goes: to spark-shell as a click on a part, or to sway as a command.
#[derive(Clone, Debug, PartialEq, Eq)]
enum To {
    Shell { name: String, instance: String },
    Sway(String),
}

/// What a target shows.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum What {
    /// Home's menu: three bars in an icon's square; `minimized` when home waits on it.
    Menu { rect: Rect, minimized: bool },
    /// A workspace's place: three cells of the pair's full glyph where a workspace exists, of its light one
    /// where none does.
    Place { full: bool },
    /// The workspace this output shows: its place as the plate, and its two characters.
    Plate(String),
    /// A sign, a text or the three dots: glyphs, a cell each.
    Text { glyphs: Vec<String>, bold: bool },
    /// A text longer than the cells it has, all of it: it rolls through them, by the time since its module said it.
    Roll { glyphs: Vec<String>, module: String },
    /// An icon, by its drawing's name: a sign drawn, in the middle of its two cells.
    Icon(String),
    /// A gauge: so many of its five cells full.
    Gauge { full: i32 },
    /// A level's number: its module, the level, where the cells kept for it begin, and the unit after its digits.
    Number { module: String, level: i32, x: i32, unit: Vec<String> },
}

/// Something the pointer and the keys reach: a part as it is drawn, what it is, how it is and its name.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Target {
    pub id: String,
    /// The part as wide as it is drawn, the bar's whole height: what the pointer hits.
    pub rect: Rect,
    pub kind: Kind,
    pub state: State,
    /// The control's name, never empty.
    pub name: String,
    /// A workspace: the one this output shows, with the focus.
    pub selected: bool,
    pub urgent: bool,
    /// A workspace: the one this output shows, the plate.
    pub visible: bool,
    /// A workspace's place with no workspace.
    pub empty: bool,
    /// The part's own tone: what it is drawn in, at rest and on its chip.
    pub tone: Tone,
    pub what: What,
    to: To,
    /// The module whose level a wheel step here changes at once; none where no level can be set.
    sets: Option<String>,
}

impl Target {
    #[cfg(target_os = "linux")]
    pub(crate) fn tray(id: &str, name: &str, mark: &str, rect: Rect) -> Self {
        Self::new(
            id.into(),
            rect,
            Kind::Menu,
            name.into(),
            Tone::Text,
            What::Text {
                glyphs: vec![mark.into()],
                bold: false,
            },
            To::Shell {
                name: id.into(),
                instance: String::new(),
            },
        )
    }
    fn new(id: String, rect: Rect, kind: Kind, name: String, tone: Tone, what: What, to: To) -> Target {
        Target {
            id,
            rect,
            kind,
            state: State::Ok,
            name,
            selected: false,
            urgent: false,
            visible: false,
            empty: false,
            tone,
            what,
            to,
            sets: None,
        }
    }
}

/// One thing a frame draws.
#[derive(Clone, Debug, PartialEq)]
pub enum Draw {
    /// A box filled: the plate, a chip, the keys' line, the hairline.
    Fill { rect: Rect, tone: Tone },
    /// The pad's count over the top right of the menu's box: home minimized on it, as winpad marks a group. `chip`:
    /// on the pointer's chip, so the disc under the digit is the chip's color, not the ground's.
    Badge { rect: Rect, chip: bool },
    /// A glyph (or a plate's two) in the middle of its box. `fit`: one of the family's pair, drawn as wide
    /// as its cell and cut at it, so a run of them joins and ends with its cells. `shift`: a digit on its
    /// way, so far below its place in box heights (above when negative), and cut at its box.
    Glyph {
        rect: Rect,
        text: String,
        tone: Tone,
        bold: bool,
        fit: bool,
        shift: f64,
    },
    /// An icon in its square, by its drawing's name.
    Icon { rect: Rect, name: String, tone: Tone },
}

/// What a bar shows: an output's width and workspaces, and the status every output repeats.
pub struct Scene<'a> {
    pub output: &'a str,
    pub width: i32,
    pub edge: Edge,
    pub status: Status,
    pub modules: &'a [Module],
    /// The levels as they are drawn; a module it does not have is drawn at the level the line said.
    pub levels: &'a Levels,
    /// Every output's workspaces.
    pub workspaces: &'a [Workspace],
    /// sway's binding mode, on every output; none in the default one.
    pub mode: Option<&'a str>,
    /// The rest name: a workspace named so has no place; empty for none.
    pub rest: &'a str,
    /// Whether home is minimized: it waits on the menu, not on the pad.
    pub home_minimized: bool,
}

/// A group's grip, the pad's own: a line in the middle of the gap before the group's first module. A press there
/// and a move drag the whole group, as the pad's grip drags the pad; the time's group stays where it is.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Grip {
    pub group: String,
    /// The group's modules, as they stand.
    pub modules: Vec<String>,
    /// The line: a tenth of a cell wide and half the bar's height, as the pad's.
    pub line: Rect,
    /// What the pointer hits: the gap's middle cell, the bar's whole height. The parts beside reach the other two.
    pub rect: Rect,
    /// A person can drag the group by it: every group's grip but the time's.
    pub movable: bool,
}

/// A bar laid out: its targets in the keys' order (left to right), the groups' grips, what stands whatever the
/// pointer and the keys do (the binding mode, a note), and what was left out for width, in the order it went.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Layout {
    /// The output it is laid out for: a click says it, so a level for each screen is set on this one.
    pub output: String,
    pub width: i32,
    pub height: i32,
    pub edge: Edge,
    cell: i32,
    inset: i32,
    icon: i32,
    /// The room for the pad's windows, Apps: after the run, up to the status or the mode's name.
    pub apps: Rect,
    pub targets: Vec<Target>,
    pub grips: Vec<Grip>,
    pub module_grips: Vec<Grip>,
    pub fixed: Vec<Draw>,
    pub dropped: Vec<String>,
}

/// A module on the bar, with the parts it still has: on a bar short of width a pinned control gives up
/// its number, then its gauge.
struct Piece<'a> {
    m: &'a Module,
    /// The key its level is kept under on this output: its name, or name@port.
    key: String,
    /// Its sign is an icon the bar has a drawing of: it stands for the sign's glyphs.
    icon: bool,
    sign: Vec<String>,
    level: i32,
    /// What its number says: its reading where it has one, else its level.
    reading: i32,
    gauge: bool,
    number: bool,
    /// The cells of its text that stay: all of them, but for the one that gives way (ELASTIC).
    text: i32,
}

impl Piece<'_> {
    /// The cells its parts take, each part's own and one between two.
    fn cells(&self) -> i32 {
        let parts = [
            if self.icon { ICON_CELLS } else { self.sign.len() as i32 },
            if self.gauge { GAUGE_CELLS } else { 0 },
            if self.number { number_cells(&self.m.units()) } else { 0 },
            self.text,
        ];
        let n = parts.iter().filter(|p| **p > 0).count() as i32;
        parts.iter().sum::<i32>() + (n - 1).max(0) * PART_GAP
    }
}

/// Whether a glyph is wider than a cell in the bar's face: a Chinese, Japanese or Korean character, most emoji. A
/// title is any track's own words: such a glyph is drawn as wide as its cell, never over the ones beside it.
fn wide(glyph: &str) -> bool {
    glyph.chars().next().and_then(unicode_width::UnicodeWidthChar::width) == Some(2)
}

/// The cells between two modules next to each other: two inside a group, three between groups.
fn gap(a: &Module, b: &Module) -> i32 {
    if a.group == b.group {
        MODULE_GAP
    } else {
        GROUP_GAP
    }
}

/// The cells the status takes: its modules and their gaps, and the cell for the modules left out a
/// group's gap before them.
fn status_cells(pieces: &[Piece], more: bool) -> i32 {
    let mut n: i32 = pieces.iter().map(Piece::cells).sum();
    n += pieces.windows(2).map(|p| gap(p[0].m, p[1].m)).sum::<i32>();
    if more {
        n += 1 + if pieces.is_empty() { 0 } else { GROUP_GAP };
    }
    n
}

/// What never leaves a bar short of width, named or not: the clock and the notifications.
const STAYS: [&str; 2] = ["time", "notifications"];

/// The order modules leave in when the width is short: the ones BAR_OVERFLOW does not name first, from the
/// left of the line, then the named ones in BAR_OVERFLOW's order. Of the time's group only the named ones leave
/// (the keyboard and the battery beside the clock), and the clock and the notifications never do.
fn drop_order(pieces: &[Piece], overflow: &[String]) -> Vec<String> {
    let named = |p: &&Piece| overflow.iter().position(|o| *o == p.m.name);
    let may: Vec<&Piece> = pieces
        .iter()
        .filter(|p| {
            !matches!((p.m.name.as_str(), p.m.state), ("microphone", State::Records) | ("battery", State::Wrong))
                && !STAYS.contains(&p.m.name.as_str())
                && (p.m.group != TIME || named(p).is_some())
        })
        .collect();
    let mut order: Vec<&Piece> = may.iter().copied().filter(|p| named(p).is_none()).collect();
    let mut rest: Vec<&Piece> = may.iter().copied().filter(|p| named(p).is_some()).collect();
    rest.sort_by_key(|p| named(p));
    order.extend(rest);
    order.iter().map(|p| p.m.name.clone()).collect()
}

/// The bar laid out, in cells of the bar's font.
///
/// From the left: one cell, the mark, one cell, then the workspaces' run: a place of three cells for each
/// of 1 to 10 and for every other workspace after them, none between, so the run of ten is thirty cells.
/// The place this output shows is the plate, in its own three cells: no place moves when another
/// workspace is shown.
///
/// From the right: one cell of room (after the tray's), as the mark has at the left, then the status in the
/// line's order: one cell between a module's parts, two between the modules of a group, three between groups.
/// A part's target reaches one cell into the room beside it. A module's parts
/// are its sign, a cell a glyph, or its icon in two; pinned and with a level, its gauge of five cells and its number
/// (its digits from the left, then its unit, in two cells and the unit's: 100 takes the unit's cell); then the cells
/// kept for its text. With no device a pinned level keeps its gauge's and its number's cells empty. Each group's grip, the pad's line, stands in the middle of the three cells before it.
///
/// Short of width, with three cells kept between the run and the status: every gauge goes, then every
/// number, then whole modules in the overflow order, three dots standing for them at the status's left
/// end. The run, the clock and the notifications stay; a bar with no room even for those shows no status.
///
/// sway's binding mode stands in the room the status leaves, its name's end three cells before the status:
/// the status is fitted as if there were no mode, so a mode moves no module and drops none. A name longer
/// than the room after the pad's least room (its grip and a cell, wherever the pad stands) is cut at its end. It is
/// no target.
///
/// The room for the pad's windows (Apps) begins one cell after the run and ends three cells before the
/// status, or one cell before the mode's name: the pad stands there when it is on the bar, and the bar
/// draws nothing in it. While the line says the pad stands on the bar (PAD_ROOM), that room is the pad's grip
/// and one cell at least: numbers, gauges, modules and the mode's name leave first, so the pad never leaves the bar.
/// What plays (ELASTIC) gives way before any of them, and on every bar: its title takes only the room the pad does
/// not need, and its sign stays.
pub fn layout(scene: &Scene, prefs: &Prefs, m: &Metrics) -> Layout {
    layout_run(scene, prefs, m, false)
}

// Only when even More would disappear beside the compact tray. Home
// still opens the complete list and no saved workspace count changes.
#[cfg(target_os = "linux")]
pub(crate) fn beside_tray(scene: &Scene, prefs: &Prefs, m: &Metrics) -> Layout {
    let full = layout(scene, prefs, m);
    if !scene.edge.side()
        && !full.dropped.is_empty()
        && full.find(MORE).is_none()
        && full.dropped.iter().any(|id| scene.modules.iter().any(|module| module.name == *id))
    {
        return layout_run(scene, prefs, m, true);
    }
    full
}

fn layout_run(scene: &Scene, prefs: &Prefs, m: &Metrics, active_only: bool) -> Layout {
    let (cell, h) = (m.cell.max(1), m.height);
    let mut lay = Layout {
        output: scene.output.to_string(),
        width: scene.width,
        height: h,
        edge: scene.edge,
        cell,
        inset: m.inset(),
        icon: m.icon(),
        ..Layout::default()
    };
    let home = || To::Shell {
        name: MENU.into(),
        instance: String::new(),
    };
    // Home owns the padding at both sides of its mark.
    let side = m.mark.min(h - 2 * m.inset());
    let menu = Rect::new(cell + (m.mark - side) / 2, (h - side) / 2, side, side);
    lay.targets.push(Target::new(
        "menu".into(),
        Rect::new(0, 0, 2 * cell + m.mark, h),
        Kind::Menu,
        "Home".into(),
        Tone::Text,
        What::Menu {
            rect: menu,
            minimized: scene.home_minimized,
        },
        home(),
    ));

    // the workspaces' run
    let mut x = cell + m.mark + cell;
    for p in places(scene.workspaces, scene.output, scene.rest, prefs.places()) {
        if active_only && !p.plate {
            continue;
        }
        let rect = Rect::new(x, 0, PLACE_CELLS * cell, h);
        x += PLACE_CELLS * cell;
        if rect.right() > scene.width {
            continue;
        }
        let (tone, what) = match (p.plate, p.urgent, p.full) {
            (true, ..) => (Tone::Accent, What::Plate(p.label)),
            (_, true, _) => (Tone::Attention, What::Place { full: true }),
            (_, _, full) => (if full { Tone::Text } else { Tone::Dim }, What::Place { full }),
        };
        lay.targets.push(Target {
            selected: p.plate && p.focused,
            urgent: p.urgent,
            visible: p.plate,
            empty: !p.full,
            ..Target::new(p.id, rect, Kind::Workspace, p.name, tone, what, To::Sway(p.command))
        });
    }
    let run_end = x;

    // the status: what the line says is on the bar, then what the width lets stay
    let right = (scene.width - prefs.tray_on(scene.output)).max(0) - EDGE_CELLS * cell;
    let mut pieces: Vec<Piece> = vec![];
    if scene.status == Status::Ok {
        for module in scene.modules.iter().filter(|module| module.name != MENU && module.name != PAD_ROOM) {
            // a level for each screen: this output's, and none of the module on a screen the line does not name
            let Some((key, said)) = module.on(scene.output) else { continue };
            let level = scene.levels.level(&key).or(said);
            let control = module.pinned && level.is_some();
            let icon = crate::icons::shapes(&module.icon).is_some();
            // a running timer's count is a number, drawn and rolled as a pinned level's is
            let counts = module.name == TIMER && module.reading.is_some();
            let piece = Piece {
                m: module,
                key,
                icon,
                sign: if icon { vec![] } else { glyphs(&module.sign) },
                level: level.unwrap_or(0),
                reading: module.reading.or(level).unwrap_or(0),
                gauge: control && module.gauge,
                number: control || counts,
                text: if counts { 0 } else { module.cells },
            };
            if piece.cells() > 0 {
                pieces.push(piece);
            }
        }
    }
    if scene.edge.side() {
        return rail::arrange(lay, scene, prefs, m, pieces);
    }
    // the pad's room, while it stands here: one cell after the run, then its grip and one cell (the pad's lengths at
    // the bar's text, 20 and 36 at 16 px, as the bar is 36 high: 14 ninths of the height, and 2 for their rounding)
    let room = scene
        .modules
        .iter()
        .find(|module| module.name == PAD_ROOM)
        .filter(|_| scene.status == Status::Ok);
    let least = cell + (h * 14 + 8) / 9 + 2;
    let keep = if room.is_some() { least } else { 0 };
    let fits = |cells: i32| cells == 0 || run_end + keep + (GROUP_GAP + cells) * cell <= right;
    let mut dropped: Vec<String> = vec![];
    let mut more = false;
    // what plays takes only the room the pad does not need: a cell (the bar's height) for each window that waits on a
    // pad standing here, as the line says how many, PAD_MOST at most; the least where the pad stands elsewhere, so one
    // dragged to this bar finds its room. Its title is cut a cell at a time and left out when four cells would not
    // stay. Its sign, play and pause, stays: it leaves only in the overflow order, as any module does
    if let Some(i) = pieces.iter().position(|p| p.m.name == ELASTIC) {
        let wanted = least + room.map_or(0, |r| (r.cells.clamp(1, PAD_MOST) - 1) * h);
        let roomy = |cells: i32| run_end + wanted + (GROUP_GAP + cells) * cell <= right;
        while pieces[i].text > 0 && !roomy(status_cells(&pieces, false)) {
            pieces[i].text = if pieces[i].text > TEXT_LEAST { pieces[i].text - 1 } else { 0 };
        }
        if pieces[i].text <= 0 && pieces[i].m.cells > 0 {
            dropped.push(format!("{}.text", pieces[i].m.name));
        }
        if pieces[i].cells() == 0 {
            pieces.remove(i);
        }
    }
    // the gauges go first: a number says the level in three cells, a gauge in five
    if !fits(status_cells(&pieces, more)) {
        for p in pieces.iter_mut().filter(|p| p.gauge) {
            p.gauge = false;
            dropped.push(format!("{}.gauge", p.m.name));
        }
    }
    if !fits(status_cells(&pieces, more)) {
        for p in pieces.iter_mut().filter(|p| p.number) {
            p.number = false;
            dropped.push(format!("{}.pct", p.m.name));
        }
    }
    for name in drop_order(&pieces, &prefs.overflow) {
        if fits(status_cells(&pieces, more)) {
            break;
        }
        pieces.retain(|p| p.m.name != name);
        dropped.push(name);
        more = true;
    }
    // If even Time cannot fit, keep access to the displaced controls and any live warnings.
    if !fits(status_cells(&pieces, more)) {
        pieces.retain_mut(|p| {
            if matches!((p.m.name.as_str(), p.m.state), ("microphone", State::Records) | ("battery", State::Wrong)) {
                if p.icon || !p.sign.is_empty() {
                    p.text = 0;
                }
                true
            } else {
                dropped.push(p.m.name.clone());
                more = true;
                false
            }
        });
    }
    let note = match scene.status {
        Status::Loading => Some(ELLIPSIS),
        Status::Error => Some(WARNING),
        Status::Ok => None,
    };
    let mut cells = if note.is_some() { NOTE_CELLS } else { status_cells(&pieces, more) };
    if !fits(cells) {
        // nothing of the status fits, the time neither: what is left is dropped too, and said so in the state
        dropped.extend(pieces.drain(..).map(|p| p.m.name.clone()));
        (more, cells) = (false, 0);
    }
    let start = right - cells * cell;

    // the binding mode, in the room between the run and the status: its end three cells before the status. It keeps the
    // pad's least room wherever the pad stands, as what plays does: one dragged to this bar in resize mode finds it
    let limit = if cells > 0 { start - GROUP_GAP * cell } else { right };
    let mut room_end = limit;
    if let Some(name) = scene.mode {
        let said = glyphs(&plain(name));
        let n = ((limit - run_end - least - cell) / cell).clamp(0, said.len() as i32);
        for (i, glyph) in said.into_iter().take(n as usize).enumerate() {
            lay.fixed.push(Draw::Glyph {
                rect: Rect::new(limit - (n - i as i32) * cell, 0, cell, h),
                text: glyph,
                tone: Tone::Attention,
                bold: false,
                fit: false,
                shift: 0.0,
            });
        }
        if n > 0 {
            room_end = limit - (n + 1) * cell;
        }
    }
    // the room for the pad's windows: from one cell after the run
    lay.apps = Rect::new(run_end + cell, 0, (room_end - run_end - cell).max(0), h);
    let mut x = start;
    if let (Some(sign), true) = (note, cells > 0) {
        lay.fixed.push(Draw::Glyph {
            rect: Rect::new(x, 0, NOTE_CELLS * cell, h),
            text: sign.into(),
            tone: Tone::Dim,
            bold: false,
            fit: false,
            shift: 0.0,
        });
    }
    let mut before: Option<&Module> = None;
    // Insert the overflow control at the boundary of the fixed group, even if Time is empty.
    let split = pieces.iter().position(|p| p.m.group == TIME).unwrap_or(pieces.len());
    for i in 0..=pieces.len() {
        if more && i == split {
            if before.is_some() {
                x += GROUP_GAP * cell;
            }
            lay.targets.push(Target::new(
                MORE.into(),
                Rect::new(x, 0, cell, h),
                Kind::Open,
                "More".into(),
                Tone::Text,
                What::Text {
                    glyphs: vec![ELLIPSIS.into()],
                    bold: false,
                },
                To::Shell {
                    name: MORE.into(),
                    instance: String::new(),
                },
            ));
            x += (1 + GROUP_GAP) * cell;
            before = None;
        }
        let Some(p) = pieces.get(i) else { break };
        if let Some(b) = before {
            x += gap(b, p.m) * cell;
        }
        // the group's grip: in the middle of the three cells before its first module, a tenth of a cell wide, a
        // quarter of the bar's height from its top and as far from its bottom. The first group's stands in the room
        // the status keeps before it, after the pad's room or the dots
        if before.is_none_or(|b| b.group != p.m.group) {
            let (room, wide, top) = (GROUP_GAP * cell, ((cell + 5) / 10).max(1), (h + 2) / 4);
            let reach = REACH_CELLS * cell;
            lay.grips.push(Grip {
                group: p.m.group.clone(),
                modules: pieces.iter().filter(|q| q.m.group == p.m.group).map(|q| q.m.name.clone()).collect(),
                line: Rect::new(x - room + (room - wide + 1) / 2, top, wide, h - 2 * top),
                rect: Rect::new(x - room + reach, 0, (room - 2 * reach).max(0), h),
                movable: p.m.group != TIME,
            });
        }
        if before.is_some_and(|b| b.group == p.m.group && b.group != TIME) {
            lay.module_grips.push(Grip {
                group: p.m.group.clone(),
                modules: vec![p.m.name.clone()],
                movable: true,
                line: Rect::new(x - cell, 0, 1, h),
                rect: Rect::new(x - cell - cell / 2, 0, cell, h),
            });
        }
        before = Some(p.m);
        parts(&mut lay, scene, p, x);
        x += p.cells() * cell;
    }
    lay.dropped = dropped;
    lay
}

/// A module's parts drawn from x: its sign or icon, its gauge, its number and its text, each a target.
fn parts(lay: &mut Layout, scene: &Scene, p: &Piece, mut x: i32) {
    let (cell, h) = (lay.cell, lay.height);
    let state = p.m.state;
    let sets = (p.m.set && scene.levels.level(&p.key).is_some()).then(|| p.key.clone());
    let part = |word: &str, rect: Rect, kind: Kind, tone: Tone, what: What| Target {
        state,
        sets: sets.clone(),
        ..Target::new(
            format!("{}.{word}", p.m.name),
            rect,
            kind,
            p.m.title_on(scene.output),
            tone,
            what,
            To::Shell {
                name: p.m.name.clone(),
                instance: word.into(),
            },
        )
    };
    // the sign and the text of a module that says toggle switch something in place; any other open something
    let switch = if p.m.toggle { Kind::Toggle } else { Kind::Open };
    // a module with no sign says its state on its text: red for what is wrong, the attention color for what asks
    let worded = if p.sign.is_empty() && !p.icon { state.sign() } else { state.text() };
    if p.icon {
        let w = ICON_CELLS * cell;
        let icon = What::Icon(p.m.icon.clone());
        lay.targets.push(part("name", Rect::new(x, 0, w, h), switch, state.sign(), icon));
        x += w + PART_GAP * cell;
    } else if !p.sign.is_empty() {
        let w = p.sign.len() as i32 * cell;
        let sign = What::Text {
            glyphs: p.sign.clone(),
            bold: false,
        };
        lay.targets.push(part("name", Rect::new(x, 0, w, h), switch, state.sign(), sign));
        x += w + PART_GAP * cell;
    }
    if p.gauge {
        // with no device there is no level: the gauge's cells stay, empty, so nothing beside them moves
        if state != State::Missing {
            let (kind, full) = if p.m.set {
                (Kind::Level, full_cells(p.level))
            } else {
                (Kind::Open, full_cells(p.level))
            };
            let gauge = What::Gauge { full };
            lay.targets
                .push(part("gauge", Rect::new(x, 0, GAUGE_CELLS * cell, h), kind, state.gauge(), gauge));
        }
        x += (GAUGE_CELLS + PART_GAP) * cell;
    }
    let unit = p.m.units();
    let room = number_cells(&unit);
    if p.number {
        // with no device the number's cells stay empty too (State::numbered)
        if state.numbered() {
            // as wide as it is drawn: its digits and its unit, from the left
            let shown = number(p.reading, &unit).iter().filter(|g| g.is_some()).count() as i32;
            let number = What::Number {
                module: p.key.clone(),
                level: p.reading,
                x,
                unit,
            };
            lay.targets
                .push(part("pct", Rect::new(x, 0, shown * cell, h), Kind::Open, state.text(), number));
        }
        x += (room + PART_GAP) * cell;
    }
    let said = glyphs(&p.m.text);
    let kept = p.text.max(0) as usize;
    if kept > 0 && !p.m.text.trim().is_empty() {
        // a text longer than the cells it has, its own or what the pad's room left it, rolls through them while
        // its module is well (what plays, playing); in any other state it is cut, and ends in an ellipsis
        let rect = Rect::new(x, 0, said.len().min(kept) as i32 * cell, h);
        let text = if crate::roll::rolls(said.len(), kept) && state == State::Ok {
            What::Roll {
                glyphs: said,
                module: p.m.name.clone(),
            }
        } else {
            What::Text {
                glyphs: crate::roll::cut(&said, kept),
                bold: p.m.bold,
            }
        };
        lay.targets.push(part("text", rect, switch, worded, text));
    }
}

/// A click as swaybar writes it to the status program: the module and its part, the button, and where, in
/// pixels of the bar and of the part.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Click {
    pub name: String,
    pub instance: String,
    pub button: u32,
    pub x: i32,
    pub y: i32,
    pub relative_x: i32,
    pub relative_y: i32,
    pub width: i32,
    pub height: i32,
    /// The output whose bar it is on, after swaybar's keys: a level for each screen is set on that one. Empty for a
    /// click of no bar's own, a move or a drop.
    pub output: String,
}

impl Click {
    /// The click as one JSON object, its keys in swaybar's order, then the output where it has one.
    pub fn json(&self) -> String {
        let text = |s: &str| serde_json::to_string(s).unwrap_or_else(|_| "\"\"".into());
        let output = if self.output.is_empty() {
            String::new()
        } else {
            format!(",\"output\":{}", text(&self.output))
        };
        format!(
            "{{\"name\":{},\"instance\":{},\"button\":{},\"x\":{},\"y\":{},\"relative_x\":{},\"relative_y\":{},\"width\":{},\"height\":{}{output}}}",
            text(&self.name),
            text(&self.instance),
            self.button,
            self.x,
            self.y,
            self.relative_x,
            self.relative_y,
            self.width,
            self.height
        )
    }
}

/// The line a click is on the status program's stdin: the opening bracket before the first, a comma
/// before every other.
pub fn click_line(click: &Click, first: bool) -> String {
    format!("{}{}\n", if first { "[\n" } else { "," }, click.json())
}

/// What a click or a key asks the surface to do.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub enum Act {
    /// A click for spark-shell.
    Send(Click),
    /// A command for sway.
    Sway(String),
    #[default]
    Nothing,
}

/// What a button on the bar does: what is sent, and the level it changes at once, by module.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Press {
    pub act: Act,
    pub set: Option<(String, i32)>,
}

/// A key the bar reads while it has the keyboard.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Key {
    Tab,
    /// Shift+Tab.
    BackTab,
    Left,
    Right,
    Up,
    Down,
    Home,
    End,
    /// Enter or Space.
    Activate,
    Escape,
    /// Ctrl+Left and Ctrl+Right: the module the keys are on moves a place, as home's move keys move a row.
    MoveLeft,
    MoveRight,
    /// F9, actions everywhere: the module's row in home's bar section.
    Actions,
}

impl Key {
    /// A keysym (X11's keysymdef.h, as libxkbcommon gives it), with Shift held or not.
    pub fn of_sym(sym: u32, shift: bool) -> Option<Key> {
        Some(match sym {
            0xff51 => Key::Left,
            0xff53 => Key::Right,
            0xff52 => Key::Up,
            0xff54 => Key::Down,
            0xff50 => Key::Home,
            0xff57 => Key::End,
            0xff0d | 0xff8d | 0x20 => Key::Activate,
            0xff1b => Key::Escape,
            0xfe20 => Key::BackTab,
            0xff09 if shift => Key::BackTab,
            0xff09 => Key::Tab,
            0xffc6 => Key::Actions,
            _ => return None,
        })
    }

    /// The key as it is with Ctrl held: Left and Right move what the keys are on.
    pub fn with_ctrl(self, ctrl: bool) -> Key {
        match (self, ctrl) {
            (Key::Left, true) => Key::MoveLeft,
            (Key::Right, true) => Key::MoveRight,
            (k, _) => k,
        }
    }

    /// An evdev code read as its place on a US keyboard: when no keymap can be read.
    pub fn of_evdev(code: u32, shift: bool) -> Option<Key> {
        Some(match code {
            105 => Key::Left,
            106 => Key::Right,
            103 => Key::Up,
            108 => Key::Down,
            102 => Key::Home,
            107 => Key::End,
            28 | 96 | 57 => Key::Activate,
            1 => Key::Escape,
            15 if shift => Key::BackTab,
            15 => Key::Tab,
            67 => Key::Actions,
            _ => return None,
        })
    }
}

/// What a key does on a bar that has the keyboard.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum KeyAct {
    /// The focus moves to that target.
    Focus(usize),
    /// The target acts; `leave`: the keyboard goes back after it (what opens something takes the keys
    /// itself); a toggle keeps it.
    Do {
        press: Press,
        leave: bool,
    },
    /// The keyboard goes back.
    Leave,
    /// A module moves a step, to the left or to the right; the keys stay on it.
    Step {
        module: String,
        left: bool,
    },
    Nothing,
}

/// A module, or its group, while it is dragged: the modules that move, how far the pointer has gone since the
/// press, and where the line that shows the landing stands, when a drop now would move something.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Dragged {
    pub names: Vec<String>,
    pub dx: i32,
    pub line: Option<i32>,
}

/// What a frame is drawn with: where the pointer and the keys are, the family's pair, and the numbers on
/// their way at a time in milliseconds.
pub struct View<'a> {
    pub hover: Option<usize>,
    pub focus: Option<usize>,
    /// The pair's full glyph and its light one.
    pub full: &'a str,
    pub light: &'a str,
    pub levels: &'a Levels,
    /// Whether the digits flow; when not, a number changes in place.
    pub motion: bool,
    /// Whether the look says an ink.
    pub ink: bool,
    pub at: u64,
    /// What is dragged on this bar, when something is.
    pub drag: Option<&'a Dragged>,
    /// Since when each module's text stands: a roll counts from there.
    pub rolls: &'a crate::roll::Rolls,
}

impl View<'_> {
    /// The tone of what is written on the accent: the look's ink, or the ground's color when it says none.
    fn written(&self) -> Tone {
        if self.ink {
            Tone::Ink
        } else {
            Tone::Ground
        }
    }
}

impl Layout {
    /// The target under a point, or the part of the status the point is beside: a sign, a number or a text reaches
    /// one cell into the room at its sides, the nearer one's where two reach (the left one's where they are as
    /// near), counted in whole pixels. A gauge reaches no farther than it stands: a click sets its level by where
    /// it falls. None farther from a part, on the bar's own ground, or outside.
    pub fn hit(&self, x: f64, y: f64) -> Option<usize> {
        if let Some(i) = self.targets.iter().position(|t| t.rect.contains(x, y)) {
            return Some(i);
        }
        if self.edge.side() {
            return None;
        }
        let (px, reach) = (x.floor() as i32, REACH_CELLS * self.cell);
        let beside = |t: &Target| if px < t.rect.x { t.rect.x - px } else { px - t.rect.right() + 1 };
        self.targets
            .iter()
            .enumerate()
            .filter(|(_, t)| matches!(t.kind, Kind::Toggle | Kind::Open) && y >= t.rect.y as f64 && y < (t.rect.y + t.rect.h) as f64)
            .map(|(i, t)| (i, beside(t)))
            .filter(|(_, d)| *d <= reach)
            .min_by_key(|(_, d)| *d)
            .map(|(i, _)| i)
    }

    /// The grip under a point that drags its group: none on the time's, which stays where it is.
    pub fn grip_at(&self, x: f64, y: f64) -> Option<&Grip> {
        self.grips.iter().find(|g| g.movable && g.rect.contains(x, y))
    }

    /// The target with that id.
    pub fn find(&self, id: &str) -> Option<usize> {
        self.targets.iter().position(|t| t.id == id)
    }

    /// The plate's box over a slot: as wide, and in from the bar's top and bottom by a ninth of its height.
    pub fn boxed(&self, slot: Rect) -> Rect {
        if self.edge.side() {
            let side = (slot.h - 2 * self.inset).min(slot.w);
            return Rect::new(slot.x + (slot.w - side) / 2, slot.y + self.inset, side, slot.h - 2 * self.inset);
        }
        Rect::new(slot.x, self.inset, slot.w, self.height - 2 * self.inset)
    }

    /// The chip under a part the pointer is on, the plate's height: a place's own three cells, and no wider;
    /// any other part's width and half a cell at each side.
    pub fn chip(&self, t: &Target) -> Rect {
        if self.edge.side() {
            return Rect::new(t.rect.x, t.rect.y + self.inset, t.rect.w, t.rect.h - 2 * self.inset);
        }
        let half = if matches!(t.what, What::Place { .. } | What::Menu { .. }) {
            0
        } else {
            self.cell / 2
        };
        self.boxed(Rect::new(t.rect.x - half, 0, t.rect.w + 2 * half, self.height))
    }

    /// How thick the keys' line is: a fifth of a cell, 2 px of 10.
    fn stroke(&self) -> i32 {
        ((self.cell + 2) / 5).max(1)
    }

    /// The line under the part the keys are on: the last pixels inside the plate's box, as wide as the chip.
    pub fn line(&self, t: &Target) -> Rect {
        let (chip, stroke) = (self.chip(t), self.stroke());
        Rect::new(chip.x, chip.y + chip.h - stroke, chip.w, stroke)
    }

    /// The keys' line on the plate: as wide as the plate, and raised from its foot by its own thickness. It is
    /// drawn in the plate's digits' tone there, the accent on the accent could not be seen, and the strip of
    /// accent left under it makes it a line and not a shorter plate.
    pub fn plate_line(&self, plate: Rect) -> Rect {
        let (plate, stroke) = (self.boxed(plate), self.stroke());
        Rect::new(plate.x, plate.y + plate.h - 2 * stroke, plate.w, stroke)
    }

    /// A button on a target, the pointer `rx`, `ry` inside it. On a module whose level can be set, the
    /// wheel changes the level drawn by a step, on any of its parts, and the left button on its gauge sets
    /// it to the place clicked: at once, whatever the status says later.
    fn act(&self, target: usize, button: u32, rx: i32, ry: i32, levels: &Levels) -> Press {
        let Some(t) = self.targets.get(target) else { return Press::default() };
        let act = match &t.to {
            To::Sway(command) if button == 1 => Act::Sway(command.clone()),
            To::Sway(_) => Act::Nothing,
            To::Shell { name, instance } => Act::Send(Click {
                name: name.clone(),
                instance: instance.clone(),
                button,
                x: t.rect.x + rx,
                y: t.rect.y + ry,
                relative_x: rx,
                relative_y: ry,
                width: t.rect.w,
                height: t.rect.h,
                output: self.output.clone(),
            }),
        };
        let set = t.sets.as_ref().and_then(|module| {
            let now = levels.level(module)?;
            let level = match button {
                4 => now + STEP,
                5 => now - STEP,
                1 if matches!(t.what, What::Gauge { .. }) => level_at(rx, t.rect.w)?,
                _ => return None,
            };
            Some((module.clone(), level.clamp(0, 100)))
        });
        Press { act, set }
    }

    /// A pointer button (1 left, 2 middle, 3 right, 4 wheel up, 5 wheel down) at a point: a click for
    /// spark-shell on a module's part, the mark or the three dots; a workspace shown on the left button.
    pub fn press(&self, x: f64, y: f64, button: u32, levels: &Levels) -> Press {
        let Some(i) = self.hit(x, y) else { return Press::default() };
        let r = self.targets[i].rect;
        self.act(i, button, x.floor() as i32 - r.x, y.floor() as i32 - r.y, levels)
    }

    /// The module a target is a part of, and the part's word; none for the mark, a workspace and the three dots.
    pub fn part(&self, target: usize) -> Option<(&str, &str)> {
        match &self.targets.get(target)?.to {
            To::Shell { name, instance } if !instance.is_empty() => Some((name, instance)),
            _ => None,
        }
    }

    /// Whether the left button on a target waits for its release: a module's sign, number or text, which a press
    /// held and moved drags. A gauge that sets a level acts at the press, as do shell controls. Tray clicks wait so churn cannot move a held item.
    pub fn waits(&self, target: usize) -> bool {
        self.targets[target].id.starts_with("tray") || (self.part(target).is_some() && self.targets[target].kind != Kind::Level)
    }

    /// The left button let go on the part it was pressed on, `rx`, `ry` inside it: the part by its id, since a
    /// line may have laid the bar out again in between. Nothing when the part is gone.
    pub fn click_on(&self, id: &str, rx: i32, ry: i32, levels: &Levels) -> Press {
        self.find(id).map_or_else(Press::default, |i| self.act(i, 1, rx, ry, levels))
    }

    /// A key with the focus on a target. Tab and Shift+Tab go round the targets, left to right, and Left
    /// and Right do too, on every part. Up and Down are the wheel's step up and down on any part of a
    /// module whose level can be set, and the keys stay; elsewhere they do nothing. Home and End set a
    /// level to its ends on its gauge; Enter or Space is the left button at the part's center, and nothing
    /// on such a gauge. After it the keyboard goes back, except on a toggle, to be switched again. Ctrl+Left
    /// and Ctrl+Right move the module a step, and F9 is the right button on it: its row in home.
    pub fn key(&self, focus: usize, k: Key, levels: &Levels) -> KeyAct {
        let k = if self.edge.side() {
            match k {
                Key::Down => Key::Right,
                Key::Up => Key::Left,
                Key::Right => Key::Up,
                Key::Left => Key::Down,
                k => k,
            }
        } else {
            k
        };
        let n = self.targets.len();
        if n == 0 {
            return if k == Key::Escape { KeyAct::Leave } else { KeyAct::Nothing };
        }
        let focus = focus.min(n - 1);
        let t = &self.targets[focus];
        let level = t.kind == Kind::Level;
        let (cx, cy) = (t.rect.w / 2, t.rect.h / 2);
        let stay = |press| KeyAct::Do { press, leave: false };
        match k {
            Key::Escape => KeyAct::Leave,
            Key::Tab | Key::Right => KeyAct::Focus((focus + 1) % n),
            Key::BackTab | Key::Left => KeyAct::Focus((focus + n - 1) % n),
            Key::Up if t.sets.is_some() => stay(self.act(focus, 4, cx, cy, levels)),
            Key::Down if t.sets.is_some() => stay(self.act(focus, 5, cx, cy, levels)),
            Key::Up | Key::Down => KeyAct::Nothing,
            Key::Home if level => stay(self.act(focus, 1, 0, cy, levels)),
            Key::End if level => stay(self.act(focus, 1, t.rect.w, cy, levels)),
            Key::Home | Key::End => KeyAct::Nothing,
            Key::Activate if level => KeyAct::Nothing,
            Key::Activate => KeyAct::Do {
                press: self.act(focus, 1, cx, cy, levels),
                leave: t.kind != Kind::Toggle && t.id != MORE && !t.id.starts_with("tray"),
            },
            Key::MoveLeft | Key::MoveRight => match self.part(focus) {
                Some((module, _)) => KeyAct::Step {
                    module: module.to_string(),
                    left: k == Key::MoveLeft,
                },
                None => KeyAct::Nothing,
            },
            // the right button's click, which opens the module's row in home: home takes the keys itself
            Key::Actions if t.id.starts_with("tray-") => stay(self.act(focus, 3, cx, cy, levels)),
            Key::Actions if self.part(focus).is_some() => KeyAct::Do {
                press: self.act(focus, 3, cx, cy, levels),
                leave: true,
            },
            Key::Actions => KeyAct::Nothing,
        }
    }

    /// What a target shows, in its own tone, on its chip too; but a dim part on its chip is raised
    /// halfway to the text's color. A gauge's cells keep their tones there.
    fn show(&self, t: &Target, chip: bool, v: &View, out: &mut Vec<Draw>) {
        let (cell, h) = (self.cell, t.rect.h);
        let tone = if chip && t.tone == Tone::Dim { Tone::Raised } else { t.tone };
        let glyph = |rect: Rect, text: &str, tone: Tone, bold: bool, fit: bool, shift: f64| Draw::Glyph {
            rect,
            text: text.to_string(),
            tone,
            bold,
            fit,
            shift,
        };
        let cells = match &t.what {
            What::Place { .. } => PLACE_CELLS,
            What::Text { glyphs, .. } => glyphs.len() as i32,
            What::Gauge { .. } => GAUGE_CELLS,
            _ => t.rect.w / cell,
        };
        let start = if self.edge.side() { (t.rect.w - cells * cell) / 2 } else { 0 };
        let slot = |i: i32| Rect::new(t.rect.x + start + i * cell, t.rect.y, cell, h);
        match &t.what {
            What::Menu { rect, minimized } => {
                // the menu is the icon set's drawing, as the dialog draws it: three bars in its 16 box, scaled whole
                // to the square, so every size keeps the same gaps (no rounding of the bars by hand)
                let r = *rect;
                out.push(Draw::Icon {
                    rect: r,
                    name: "menu".into(),
                    tone,
                });
                if *minimized {
                    out.push(Draw::Badge { rect: r, chip });
                }
            }
            What::Place { full } => {
                for i in 0..PLACE_CELLS {
                    out.push(glyph(slot(i), if *full { v.full } else { v.light }, tone, false, true, 0.0));
                }
            }
            What::Plate(label) => {
                out.push(Draw::Fill {
                    rect: self.boxed(t.rect),
                    tone: Tone::Accent,
                });
                out.push(glyph(t.rect, label, v.written(), true, false, 0.0));
            }
            What::Text { glyphs, bold } => {
                for (i, g) in glyphs.iter().enumerate() {
                    out.push(glyph(slot(i as i32), g, tone, *bold, wide(g), 0.0));
                }
            }
            What::Roll { glyphs, module } => {
                // the window by the time since the text came; cut, with no motion or before any line said it
                let cells = (t.rect.w / cell.max(1)).max(0) as usize;
                let shown = match v.rolls.since(module).filter(|_| v.motion) {
                    Some(since) => crate::roll::window(glyphs, cells, crate::roll::offset(glyphs.len(), v.at.saturating_sub(since))),
                    None => crate::roll::cut(glyphs, cells),
                };
                for (i, g) in shown.iter().enumerate() {
                    out.push(glyph(slot(i as i32), g, tone, false, wide(g), 0.0));
                }
            }
            What::Icon(name) => out.push(Draw::Icon {
                rect: Rect::new(t.rect.x + (t.rect.w - self.icon) / 2, t.rect.y + (h - self.icon) / 2, self.icon, self.icon),
                name: name.clone(),
                tone,
            }),
            What::Gauge { full } => {
                for i in 0..GAUGE_CELLS {
                    let (pair, tone) = if i < *full { (v.full, t.tone) } else { (v.light, Tone::Dim) };
                    out.push(glyph(slot(i), pair, tone, false, true, 0.0));
                }
            }
            What::Number { module, level, x, unit } => {
                // a digit's cell is as tall as the plate: one on its way is cut there, on a chip too
                let digit = |i: i32| Rect::new(x + i * cell, t.rect.y + self.inset, cell, h - 2 * self.inset);
                let flow = v.levels.flow(module, v.at).filter(|f| v.motion && f.to == *level);
                let cells = flow.map_or_else(|| rolls(*level, *level, unit, 1.0), |f| rolls(f.from, f.to, unit, f.part));
                for (i, rolling) in cells.iter().enumerate() {
                    for roll in rolling {
                        out.push(glyph(digit(i as i32), &roll.glyph, tone, false, false, roll.shift));
                    }
                }
            }
        }
    }

    /// What a drag draws over the bar: a copy of what is dragged, on a chip, as far from its place as the pointer
    /// has gone and never past the bar's ends; and over it a line in the accent where a drop now would land.
    fn show_drag(&self, d: &Dragged, dragged: &dyn Fn(&Target) -> bool, v: &View, out: &mut Vec<Draw>) {
        if self.edge.side() {
            let parts: Vec<_> = self.targets.iter().filter(|t| dragged(t)).collect();
            if let (Some(a), Some(b)) = (parts.first(), parts.last()) {
                let dy = d.dx.clamp(-a.rect.y, (self.height - b.rect.y - b.rect.h).max(-a.rect.y));
                for t in parts {
                    let mut copy = t.clone();
                    copy.rect.y += dy;
                    out.push(Draw::Fill {
                        rect: copy.rect,
                        tone: Tone::Lit,
                    });
                    self.show(&copy, true, v, out);
                }
            }
            if let Some(y) = d.line {
                out.push(Draw::Fill {
                    rect: Rect::new(0, y, self.width, GUIDE),
                    tone: Tone::Accent,
                });
            }
            return;
        }
        let parts: Vec<&Target> = self.targets.iter().filter(|t| dragged(t)).collect();
        if let (Some(first), Some(last)) = (parts.iter().map(|t| t.rect.x).min(), parts.iter().map(|t| t.rect.right()).max()) {
            let half = self.cell / 2;
            let dx = d.dx.clamp(half - first, (self.width - half - last).max(half - first));
            out.push(Draw::Fill {
                rect: self.boxed(Rect::new(first - half + dx, 0, last - first + 2 * half, self.height)),
                tone: Tone::Lit,
            });
            for t in parts {
                let mut copy = t.clone();
                copy.rect.x += dx;
                if let What::Number { x, .. } = &mut copy.what {
                    *x += dx;
                }
                self.show(&copy, true, v, out);
            }
        }
        // the line last, over the copy: the copy is under the pointer, often on the very room the line stands in
        if let Some(x) = d.line {
            out.push(Draw::Fill {
                rect: Rect::new(x - GUIDE / 2, self.inset, GUIDE, self.height - 2 * self.inset),
                tone: Tone::Accent,
            });
        }
    }

    /// A frame: everything the bar draws over its ground, in order. What stands whatever happens, then
    /// each target in its tone; the part under the pointer last, on a chip of the lit tone (the plate does
    /// not change); and over all, the line under the part the keys are on, in the accent, or on the plate
    /// in the plate's digits' tone and its own thickness higher.
    pub fn frame(&self, v: &View) -> Vec<Draw> {
        let mut out = self.fixed.clone();
        for g in self.grips.iter().chain(&self.module_grips).filter(|g| g.movable) {
            let on = |i| self.part(i).is_some_and(|(name, _)| g.modules.iter().any(|m| m == name));
            let focused = v.focus.is_some_and(on);
            if g.modules.len() > 1 && v.focus.or(v.hover).and_then(|i| self.part(i)).is_some_and(|(m, _)| m != g.modules[0]) {
                continue;
            }
            if focused || v.hover.is_some_and(on) {
                let dot = self.stroke();
                for i in -1..=1 {
                    out.push(Draw::Fill {
                        rect: if self.edge.side() {
                            Rect::new((self.width - dot) / 2 + i * dot * 3, g.line.y - dot / 2, dot, dot)
                        } else {
                            Rect::new(g.line.x - dot / 2, (self.height - dot) / 2 + i * dot * 3, dot, dot)
                        },
                        tone: if focused { Tone::Accent } else { Tone::Dim },
                    });
                }
            }
        }
        let hover = v.hover.filter(|i| self.targets.get(*i).is_some_and(|t| !matches!(t.what, What::Plate(_))));
        let dragged = |t: &Target| {
            v.drag
                .is_some_and(|d| d.names.iter().any(|n| t.id.strip_prefix(n.as_str()).is_some_and(|part| part.starts_with('.'))))
        };
        for (i, t) in self.targets.iter().enumerate() {
            if dragged(t) {
                if t.state == State::Records {
                    continue;
                }
                // what is dragged keeps its place, dim: nothing moves until it is let go
                self.show(&Target { tone: Tone::Dim, ..t.clone() }, false, v, &mut out);
            } else if hover != Some(i) {
                self.show(t, false, v, &mut out);
            }
        }
        if let Some(d) = v.drag {
            self.show_drag(d, &dragged, v, &mut out);
        }
        if let Some(t) = hover.map(|i| &self.targets[i]) {
            out.push(Draw::Fill {
                rect: self.chip(t),
                tone: Tone::Lit,
            });
            self.show(t, true, v, &mut out);
        }
        if let Some(t) = v.focus.and_then(|i| self.targets.get(i)) {
            out.push(match t.what {
                What::Plate(_) => Draw::Fill {
                    rect: self.plate_line(t.rect),
                    tone: v.written(),
                },
                _ => Draw::Fill {
                    rect: self.line(t),
                    tone: Tone::Accent,
                },
            });
        }
        out
    }

    /// The milliseconds until a text that rolls on this bar stands a cell farther: the surface draws again then,
    /// and at no other time for it. None while nothing rolls: no text is longer than its cells, or the look says
    /// motion no.
    pub fn next_roll(&self, v: &View) -> Option<u64> {
        if !v.motion {
            return None;
        }
        self.targets
            .iter()
            .filter_map(|t| match &t.what {
                What::Roll { glyphs, module } => v.rolls.since(module).map(|since| crate::roll::next(glyphs.len(), v.at.saturating_sub(since))),
                _ => None,
            })
            .min()
    }

    /// Whether a frame drawn with this view shows a number on its way: the surface asks for the next frame
    /// while one does, and for none after. Only a number that is on this bar moves: a level that is not
    /// pinned, or whose number was given up for width or is not drawn muted or missing, changes without a
    /// frame of its own, and so does every number when the look says motion no.
    pub fn moving(&self, v: &View) -> bool {
        v.motion
            && self.targets.iter().any(|t| match &t.what {
                What::Number { module, level, .. } => v.levels.flow(module, v.at).is_some_and(|f| f.to == *level),
                _ => false,
            })
    }
}

/// What the pointer does off the bar while a bar has the keys.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Off {
    /// It came off the bar at a point, or the keys were taken with it there.
    Came(f64, f64),
    /// It moved to a point.
    Moved(f64, f64),
    /// A button went down.
    Pressed,
    /// It left: onto the bar, or onto another screen.
    Left,
}

/// The keys asked for and not yet given: the bar shows them on, and says so in its state, only once sway's keyboard
/// has entered the keyer, the surface that asks for it. Until then a key goes where the keyboard is, and a bar that
/// said the keys were on would say what sway has not given (#a4-touch, v0.212's car). No enter at all (a keyboard
/// refused, a full-screen window) is no keys: they go back when the wait is over, and nothing stays half on.
#[derive(Debug, Default)]
pub struct KeysEntry {
    /// The keys asked for, the target to pick once they come, and which asking it is.
    waiting: Option<(Option<String>, u64)>,
    asked: u64,
    entered: bool,
    /// The keyboard left while the keys were given, and which leave it was: gone for good when no enter follows.
    away: Option<u64>,
    leaves: u64,
}

/// How long the bar waits for sway's keyboard on the keyer before it gives the keys back: long, as nothing shows the
/// keys on meanwhile, and a compositor under a machine's heavy swap stalls past two seconds.
pub const KEYS_WAIT_MS: u64 = 5000;

/// How long the bar keeps the keys after sway's keyboard left it with no enter after: sway leaves and enters again
/// within a few ms whenever a keyboard is configured or the focus moves under the keyer, and that must not end the
/// keys; a keyboard another surface took (a lock, a second exclusive layer) does not come back, and a mark left
/// with no keyboard is a dead one (#207, the product manager's time: one second, 2026-12-12).
pub const KEYS_LEFT_MS: u64 = 1000;

impl KeysEntry {
    /// The keys asked for, with the target to pick: the asking's number, for its wait. Asked again while the keyer
    /// already holds the keyboard, the target is picked at once (Some), as no new enter comes.
    pub fn ask(&mut self, first: Option<String>) -> (u64, Option<Option<String>>) {
        self.asked += 1;
        if self.entered {
            self.waiting = None;
            return (self.asked, Some(first));
        }
        self.waiting = Some((first, self.asked));
        (self.asked, None)
    }

    /// Sway's keyboard entered a surface: on the keyer, the target to pick now, once; elsewhere, or again (sway
    /// leaves and enters when a keyboard is configured), nothing.
    pub fn enter(&mut self, on_keyer: bool) -> Option<Option<String>> {
        if !on_keyer {
            return None;
        }
        self.entered = true;
        self.away = None;
        self.waiting.take().map(|(first, _)| first)
    }

    /// Sway's keyboard left the bar: with the keys given, the leave's number, for its wait; nothing otherwise (the
    /// keys asked and not yet come have their own wait).
    pub fn leave(&mut self) -> Option<u64> {
        if !self.given() {
            return None;
        }
        self.leaves += 1;
        self.away = Some(self.leaves);
        self.away
    }

    /// The wait of leave `n` over: whether the keys go back, the keyboard not having come back to the keyer since.
    pub fn gone(&self, n: u64) -> bool {
        self.away == Some(n)
    }

    /// The wait of asking `n` over: whether the keys go back, no enter having come for it.
    pub fn expired(&mut self, n: u64) -> bool {
        if self.waiting.as_ref().is_some_and(|(_, at)| *at == n) {
            self.waiting = None;
            return true;
        }
        false
    }

    /// Whether the bar has the keys in full: entered, nothing waited for.
    pub fn given(&self) -> bool {
        self.entered && self.waiting.is_none()
    }

    /// The keys gone back: the next asking waits for an enter again.
    pub fn off(&mut self) {
        self.waiting = None;
        self.entered = false;
        self.away = None;
    }
}

/// The pointer off the bar while a bar has the keys: where its travel is counted from.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Astray {
    from: Option<(f64, f64)>,
}

impl Astray {
    /// Whether the keys go back, as on Escape: at a button, or once the pointer is more than TRAVEL_CELLS
    /// cells from where it came off the bar. A hand that rests on the mouse moves it less, and keeps them.
    pub fn back(&mut self, what: Off, cell: i32) -> bool {
        match what {
            Off::Pressed => true,
            Off::Came(x, y) => {
                self.from = Some((x, y));
                false
            }
            Off::Left => {
                self.from = None;
                false
            }
            Off::Moved(x, y) => {
                let (fx, fy) = *self.from.get_or_insert((x, y));
                (x - fx).hypot(y - fy) > (TRAVEL_CELLS * cell.max(1)) as f64
            }
        }
    }
}

/// One output's bar as it stands, for the state file: its layout, its scale, and the targets the keys
/// and the pointer are on.
pub struct Shown<'a> {
    pub output: &'a str,
    pub scale: i32,
    pub layout: &'a Layout,
    pub focus: Option<usize>,
    pub hover: Option<usize>,
}

/// A field of the state file: no tab and no line end inside.
fn field(s: &str) -> String {
    s.replace(['\t', '\n', '\r'], " ")
}

/// The state file's text: the status, sway's binding mode while one is on, each level as it is drawn,
/// each output that rests, then each output that has a bar with the room it keeps for the pad's
/// windows, its targets and what it left out.
pub fn state_text(status: Status, mode: Option<&str>, levels: &Levels, resting: &[&str], bars: &[Shown]) -> String {
    let mut out = format!("bar\t1\nstatus\t{}\n", status.word());
    if let Some(name) = mode {
        out += &format!("mode\t{}\n", field(name));
    }
    for (module, level) in levels.each() {
        out += &format!("level\t{}\t{level}\n", field(module));
    }
    for output in resting {
        out += &format!("rest\t{}\n", field(output));
    }
    for b in bars {
        let (l, name) = (b.layout, field(b.output));
        out += &format!("output\t{name}\t{}\t{}\t{}\t{}\n", l.width, l.height, l.edge.word(), b.scale);
        out += &format!(
            "apps\t{name}\t{}\t{}\n",
            if l.edge.side() { l.apps.y } else { l.apps.x },
            if l.edge.side() { l.apps.h } else { l.apps.w }
        );
        for (i, t) in l.targets.iter().enumerate() {
            let flags: Vec<&str> = [
                (b.focus == Some(i), "focused"),
                (b.hover == Some(i), "hover"),
                (t.selected, "selected"),
                (t.urgent, "urgent"),
                (t.visible, "visible"),
                (t.empty, "empty"),
            ]
            .iter()
            .filter(|f| f.0)
            .map(|f| f.1)
            .collect();
            out += &format!(
                "target\t{name}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                field(&t.id),
                t.rect.x,
                t.rect.y,
                t.rect.w,
                t.rect.h,
                t.kind.word(),
                t.state.word(),
                if flags.is_empty() { "-".to_string() } else { flags.join(",") },
                field(&t.name)
            );
        }
        for d in &l.dropped {
            out += &format!("dropped\t{name}\t{}\n", field(d));
        }
    }
    out
}

/// The seconds before spark-shell's status is started again after it ended `failures` times in a row:
/// 1, 2, 4 and so on, 30 at most.
pub fn backoff(failures: u32) -> u64 {
    (1u64 << failures.saturating_sub(1).min(5)).min(30)
}

/// Whether a status child that has lived `seconds` is a steady one: a line of its clears the count of
/// failures. One that says a line and ends sooner is started again later each time, not every second.
pub fn steady(seconds: u64) -> bool {
    seconds >= 10
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The sizes at 16 px text with a cell of 10: 36 high, a mark of 24.
    const M: Metrics = Metrics {
        cell: 10,
        height: 36,
        mark: 24,
    };

    /// The star family's pair.
    const FULL: &str = "\u{2501}";
    const LIGHT: &str = "\u{2500}";

    /// The sheet's line: the wire, bluetooth and wifi; the speaker pinned at 55 and the microphone; the
    /// brightness and the keyboard's layout; the time, bold, and the flag. 49 cells.
    const SHEET: &str = r#"[{"name":"look","fg":"ebdbb2","accent":"fe8019","muted":"928374","ground":"282828","lit":"3c3836","attention":"fabd2f","alert":"fb4934","alpha":"0.95","full":"\u2501","light":"\u2500","motion":"yes"},
        {"name":"wired","group":"connections","sign":"\u21c5","text":"","cells":0,"bold":false,"state":"ok","set":false,"pinned":false,"label":"wired network"},
        {"name":"bluetooth","group":"connections","sign":"\u2726","text":"","cells":0,"bold":false,"state":"ok","set":false,"pinned":false,"label":"bluetooth on"},
        {"name":"wifi","group":"connections","sign":"\u25e0","text":"","cells":0,"bold":false,"state":"ok","level":70,"set":false,"pinned":false,"label":"wifi home 70%"},
        {"name":"volume","group":"sound","sign":"\u25c0","text":"","cells":0,"bold":false,"state":"ok","level":55,"set":true,"pinned":true,"label":"output 55%"},
        {"name":"microphone","group":"sound","sign":"\u25c9","text":"","cells":0,"bold":false,"state":"ok","level":40,"set":true,"pinned":false,"label":"microphone 40%"},
        {"name":"brightness","group":"seat","sign":"\u263c","text":"","cells":0,"bold":false,"state":"ok","level":80,"set":true,"pinned":false,"label":"brightness 80%"},
        {"name":"keyboard","group":"seat","sign":"\u2317","text":"us","cells":2,"bold":false,"state":"ok","set":false,"pinned":false,"label":"keyboard us"},
        {"name":"time","group":"time","sign":"","text":"13:29","cells":5,"bold":true,"state":"ok","set":false,"pinned":false,"label":"13:29"},
        {"name":"notifications","group":"time","sign":"\u2691","text":"","cells":0,"bold":false,"state":"ok","set":false,"pinned":false,"label":"no notifications"}],"#;

    /// The speaker pinned at 55, the time and the flag: 24 cells.
    const SHORT: &str = r#"[{"name":"volume","group":"sound","sign":"\u25c0","state":"ok","level":55,"set":true,"pinned":true,"label":"output 55%"},
        {"name":"time","group":"time","text":"13:29","cells":5,"bold":true,"label":"13:29"},
        {"name":"notifications","group":"time","sign":"\u2691","state":"asks","label":"2 notifications"}]"#;

    fn mods(line: &str) -> Vec<Module> {
        parse_line(line).expect("a line")
    }

    /// The levels a line says, as the first line's are: none on its way.
    fn levels_of(modules: &[Module]) -> Levels {
        let mut levels = Levels::default();
        levels.said(modules, 0);
        levels
    }

    fn ws(num: i32, name: &str, output: &str, visible: bool, focused: bool, urgent: bool) -> Workspace {
        Workspace {
            num: (num >= 0).then_some(num),
            name: name.into(),
            output: output.into(),
            visible,
            focused,
            urgent,
        }
    }

    /// The sheet's workspaces: 1, 2, 3, 4 and 7 exist; A shows 2, with the focus, and B shows 4.
    fn five() -> Vec<Workspace> {
        vec![
            ws(1, "1", "A", false, false, false),
            ws(2, "2", "A", true, true, false),
            ws(3, "3", "A", false, false, false),
            ws(4, "4", "B", true, false, false),
            ws(7, "7", "A", false, false, false),
        ]
    }

    #[allow(clippy::too_many_arguments)]
    fn lay_on(
        output: &str,
        width: i32,
        edge: Edge,
        status: Status,
        modules: &[Module],
        levels: &Levels,
        workspaces: &[Workspace],
        mode: Option<&str>,
        prefs: &Prefs,
    ) -> Layout {
        let scene = Scene {
            output,
            width,
            edge,
            status,
            modules,
            levels,
            workspaces,
            mode,
            rest: "",
            home_minimized: false,
        };
        layout(&scene, prefs, &M)
    }

    /// The bar's prefs with ten places that always stand, the most: the run the layout's tests measure.
    fn ten() -> Prefs {
        Prefs::default().with_workspaces("10")
    }

    fn lay_with(width: i32, status: Status, modules: &[Module], workspaces: &[Workspace], prefs: &Prefs) -> Layout {
        lay_on("A", width, Edge::Top, status, modules, &levels_of(modules), workspaces, None, prefs)
    }

    fn lay(width: i32, modules: &[Module], workspaces: &[Workspace]) -> Layout {
        lay_with(width, Status::Ok, modules, workspaces, &ten())
    }

    fn sheet(width: i32) -> Layout {
        lay(width, &mods(SHEET), &five())
    }

    /// The 1200 bar on A laid out with the levels as they are drawn now, as the surface lays it out after a change.
    fn laid(modules: &[Module], levels: &Levels) -> Layout {
        lay_on("A", 1200, Edge::Top, Status::Ok, modules, levels, &five(), None, &ten())
    }

    /// Whether a frame of a bar at a time is followed by another: a number on it is on its way.
    fn moves(l: &Layout, levels: &Levels, at: u64) -> bool {
        l.moving(&View { at, ..view(levels) })
    }

    /// The sheet's bar on A at another size of text.
    fn sized(m: &Metrics, width: i32, workspaces: &[Workspace], mode: Option<&str>) -> Layout {
        let modules = mods(SHEET);
        let scene = Scene {
            output: "A",
            width,
            edge: Edge::Top,
            status: Status::Ok,
            modules: &modules,
            levels: &levels_of(&modules),
            workspaces,
            mode,
            rest: "",
            home_minimized: false,
        };
        layout(&scene, &ten(), m)
    }

    fn target<'a>(l: &'a Layout, id: &str) -> &'a Target {
        &l.targets[l.find(id).unwrap_or_else(|| panic!("no target {id}"))]
    }

    fn rect_of(l: &Layout, id: &str) -> Rect {
        target(l, id).rect
    }

    fn ids(l: &Layout) -> Vec<&str> {
        l.targets.iter().map(|t| t.id.as_str()).collect()
    }

    /// The ids of the status's targets: every one after the mark and the workspaces.
    fn status_ids(l: &Layout) -> Vec<&str> {
        l.targets
            .iter()
            .filter(|t| !matches!(t.kind, Kind::Menu | Kind::Workspace))
            .map(|t| t.id.as_str())
            .collect()
    }

    fn send(act: Act) -> Click {
        match act {
            Act::Send(c) => c,
            other => panic!("not a click: {other:?}"),
        }
    }

    /// A frame at rest: no pointer, no keys, the star pair, the digits free to flow, no ink.
    fn view(levels: &Levels) -> View<'_> {
        View {
            hover: None,
            focus: None,
            full: FULL,
            light: LIGHT,
            levels,
            motion: true,
            ink: false,
            at: 0,
            drag: None,
            rolls: &NO_ROLLS,
        }
    }

    /// No text has rolled: what a test's frame is drawn with unless it says another.
    static NO_ROLLS: crate::roll::Rolls = crate::roll::Rolls::new();

    /// What one target draws at rest, or on its chip.
    fn shows(l: &Layout, id: &str, chip: bool, v: &View) -> Vec<Draw> {
        let mut out = vec![];
        l.show(target(l, id), chip, v, &mut out);
        out
    }

    fn glyph(rect: Rect, text: &str, tone: Tone) -> Draw {
        Draw::Glyph {
            rect,
            text: text.into(),
            tone,
            bold: false,
            fit: false,
            shift: 0.0,
        }
    }

    /// One of the pair, as wide as its cell.
    fn pair(rect: Rect, text: &str, tone: Tone) -> Draw {
        Draw::Glyph {
            rect,
            text: text.into(),
            tone,
            bold: false,
            fit: true,
            shift: 0.0,
        }
    }

    fn fill(rect: Rect, tone: Tone) -> Draw {
        Draw::Fill { rect, tone }
    }

    /// The tones of what a target draws, in order.
    fn tones(draws: &[Draw]) -> Vec<Tone> {
        draws
            .iter()
            .filter_map(|d| match d {
                Draw::Glyph { tone, .. } | Draw::Fill { tone, .. } | Draw::Icon { tone, .. } => Some(*tone),
                Draw::Badge { .. } => None,
            })
            .collect()
    }

    #[test]
    fn a_line_is_read_as_modules_with_their_facts() {
        let m = mods(SHEET);
        let names: Vec<&str> = m.iter().map(|m| m.name.as_str()).collect();
        assert_eq!(
            names,
            [
                "wired",
                "bluetooth",
                "wifi",
                "volume",
                "microphone",
                "brightness",
                "keyboard",
                "time",
                "notifications"
            ]
        );
        let out = &m[3];
        assert_eq!(
            (out.group.as_str(), out.sign.as_str(), out.text.as_str(), out.cells),
            ("sound", "\u{25c0}", "", 0)
        );
        assert_eq!((out.state, out.level, out.set, out.pinned, out.bold), (State::Ok, Some(55), true, true, false));
        assert_eq!(out.label.as_deref(), Some("output 55%"));
        // a reading: a level that cannot be set; a module with no level
        assert_eq!((m[2].level, m[2].set, m[2].pinned), (Some(70), false, false));
        assert_eq!((m[6].level, m[6].text.as_str(), m[6].cells), (None, "us", 2));
        assert!(m[7].bold && m[7].sign.is_empty() && m[7].group == TIME);
        // every state by its word, and ok for any other
        for (word, state) in [
            ("ok", State::Ok),
            ("muted", State::Muted),
            ("off", State::Off),
            ("missing", State::Missing),
            ("wrong", State::Wrong),
            ("asks", State::Asks),
            ("records", State::Records),
            ("odd", State::Ok),
        ] {
            let m = mods(&format!(r#"[{{"name":"a","sign":"x","state":"{word}"}}]"#));
            assert_eq!(m[0].state, state, "{word}");
            assert!(state.word() == word || word == "odd");
        }
    }

    #[test]
    fn what_a_module_leaves_out_falls_to_its_default() {
        let m = &mods(r#"[{"name":"a"}]"#)[0];
        assert_eq!(
            *m,
            Module {
                name: "a".into(),
                ..Module::default()
            }
        );
        assert_eq!((m.state, m.level, m.cells, m.title().as_str()), (State::Ok, None, 0, "a"));
        // a text with no cells said keeps as many as it has glyphs
        assert_eq!(mods(r#"[{"name":"a","text":"13:29"}]"#)[0].cells, 5);
        assert_eq!(mods(r#"[{"name":"a","text":"13:29","cells":8}]"#)[0].cells, 8);
    }

    #[test]
    fn the_header_the_bracket_and_bad_lines_are_no_refresh() {
        assert_eq!(parse_line(r#"{"version":1,"click_events":true}"#), None);
        assert_eq!(parse_line("["), None);
        assert_eq!(parse_line(""), None);
        assert_eq!(parse_line("[{\"name\":"), None);
        assert_eq!(parse_line("not json"), None);
        // an empty refresh is one; a comma before the array is the stream's too
        assert_eq!(parse_line("[],"), Some(vec![]));
        assert_eq!(parse_line(r#",[{"name":"a","sign":"x"}]"#).unwrap().len(), 1);
    }

    #[test]
    fn bad_fields_fall_to_their_defaults_and_what_is_no_module_is_none() {
        let line = r##"[{"name":7,"sign":"x"}, 5, "text", null, [], {"sign":"x"}, {"name":"","sign":"x"},
            {"name":"a","group":3,"sign":["x"],"text":null,"cells":-3,"bold":"yes","state":7,"level":"55","set":1,"pinned":"no","label":"  ",
             "full_text":"old","instance":"old","markup":"pango","color":"#ff0000"},
            {"name":"big","text":"x","cells":100000,"level":250},
            {"name":"low","level":-4},
            {"name":"a","sign":"again"},
            {"name":"ctl\tname","sign":"a\u0000b","text":"one\ntwo","label":" said \r\n"}]"##;
        let m = mods(line);
        let names: Vec<&str> = m.iter().map(|m| m.name.as_str()).collect();
        assert_eq!(names, ["a", "big", "low", "ctlname"], "no name, no module; of two under one name, the first");
        assert_eq!(
            m[0],
            Module {
                name: "a".into(),
                ..Module::default()
            }
        );
        // the most cells a text keeps, and a level kept within 0 to 100
        assert_eq!((m[1].cells, m[1].level, m[2].level), (400, Some(100), Some(0)));
        // no control character stays in a name, a sign, a text or a label
        assert_eq!((m[3].sign.as_str(), m[3].text.as_str(), m[3].label.as_deref()), ("ab", "onetwo", Some("said")));
        let long = "x".repeat(5000);
        let m = mods(&format!(r#"[{{"name":"a","sign":"{long}","text":"{long}"}}]"#));
        assert_eq!((m[0].sign.len(), m[0].text.len(), m[0].cells), (400, 400, 400));
    }

    #[test]
    fn a_glyph_is_a_character_with_the_marks_that_join_it() {
        assert_eq!(glyphs("13:29"), ["1", "3", ":", "2", "9"]);
        assert_eq!(glyphs(WARNING).len(), 1, "the sign and its text selector");
        assert_eq!(glyphs("e\u{301}a"), ["e\u{301}", "a"]);
        assert_eq!(glyphs(""), Vec::<String>::new());
        assert_eq!(glyphs("\u{fe0e}x").len(), 2, "a mark with nothing before it stands alone");
    }

    #[test]
    fn the_sizes_follow_the_text() {
        assert_eq!(Metrics::for_text(16.0, 9.6), M);
        assert_eq!(M.inset(), 4, "a ninth of 36");
        let big = Metrics::for_text(24.0, 14.4);
        assert_eq!(
            big,
            Metrics {
                cell: 15,
                height: 54,
                mark: 36
            }
        );
        assert_eq!(big.inset(), 6);
        assert_eq!(Metrics::for_text(f64::NAN, 0.0), Metrics::for_text(16.0, 9.6));
    }

    #[test]
    fn the_left_end_is_a_cell_the_menu_a_cell_and_the_run_from_44() {
        let l = sheet(1200);
        let menu = &l.targets[0];
        assert_eq!(
            (menu.id.as_str(), menu.rect, menu.kind, menu.name.as_str()),
            ("menu", Rect::new(0, 0, 44, 36), Kind::Menu, "Home")
        );
        // an icon's square, 16 px, in the middle of the mark's room: 14 to 30 across, 10 to 26 down
        assert_eq!(
            menu.what,
            What::Menu {
                rect: Rect::new(10, 6, 24, 24),
                minimized: false
            }
        );
        assert_eq!(rect_of(&l, "workspace:1"), Rect::new(44, 0, 30, 36));
        // the menu is never dropped and never made smaller
        for width in [0, 1, 30, 60, 200, 513, 4000] {
            assert_eq!(sheet(width).targets[0], *menu, "at {width}");
        }
    }

    #[test]
    fn the_menus_bars_stand_on_whole_pixels_with_even_gaps() {
        // three bar heights: the 16 px text's, a smaller and a larger one; the set's own box is 16
        let side = |height| Metrics { cell: 8, height, mark: 18 }.icon();
        assert_eq!((side(27), side(36), side(45)), (12, 16, 20));
        assert_eq!(menu_bars(16), Some((2, 2, [1, 7, 13])), "the icon set's drawing as it is");
        assert_eq!(menu_bars(12), Some((2, 2, [1, 5, 9])));
        assert_eq!(menu_bars(20), Some((3, 2, [1, 9, 17])));
        // every size, a fractional scale's too (16 at 1.5 is 24): equal gaps, the same room above and below
        for s in 7..=64 {
            let (inset, thick, [a, b, c]) = menu_bars(s).unwrap_or_else(|| panic!("no bars at {s}"));
            assert_eq!(b - (a + thick), c - (b + thick), "gaps at {s}");
            assert_eq!(a, s - (c + thick), "room above and below at {s}");
            assert!(thick >= 1 && b - (a + thick) >= 1 && inset >= 0 && s - 2 * inset >= thick, "bars at {s}");
        }
        assert_eq!(menu_bars(3), None);
    }

    #[test]
    fn a_minimized_home_puts_the_pads_count_on_the_menu() {
        let mut l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let marks = |l: &Layout, hover: Option<usize>| {
            let f = l.frame(&View { hover, ..view(&levels) });
            f.into_iter()
                .filter(|d| matches!(d, Draw::Badge { .. }) || matches!(d, Draw::Icon { name, .. } if name == "menu"))
                .collect::<Vec<_>>()
        };
        // the menu's drawing is the icon set's three bars, in the icon's square and the text's tone
        assert_eq!(crate::icons::shapes("menu").map(<[_]>::len), Some(3));
        let mark = vec![Draw::Icon {
            rect: Rect::new(10, 6, 24, 24),
            name: "menu".into(),
            tone: Tone::Text,
        }];
        assert_eq!(marks(&l, None), mark, "open: the mark, no count");
        l.targets[0].what = What::Menu {
            rect: Rect::new(10, 6, 24, 24),
            minimized: true,
        };
        let mut minimized = mark.clone();
        minimized.push(Draw::Badge {
            rect: Rect::new(10, 6, 24, 24),
            chip: false,
        });
        assert_eq!(marks(&l, None), minimized, "the count after the mark, over it");
        // under the pointer the disc under the digit is the chip's color
        let on_chip = marks(&l, Some(0));
        assert_eq!(
            on_chip.last(),
            Some(&Draw::Badge {
                rect: Rect::new(10, 6, 24, 24),
                chip: true
            })
        );
    }

    #[test]
    fn the_run_is_ten_places_three_cells_each_whether_a_workspace_is_there_or_not() {
        let l = sheet(1200);
        let run: Vec<&Target> = l.targets.iter().filter(|t| t.kind == Kind::Workspace).collect();
        let want: Vec<String> = (1..=10).map(|n| format!("workspace:{n}")).collect();
        assert_eq!(run.iter().map(|t| t.id.clone()).collect::<Vec<_>>(), want);
        // three cells each from 44, none between, the plate (2) as wide as any: the run ends at 344
        let xs: Vec<(i32, i32)> = run.iter().map(|t| (t.rect.x, t.rect.w)).collect();
        let want: Vec<(i32, i32)> = (0..10).map(|i| (44 + i * 30, 30)).collect();
        assert_eq!(xs, want);
        assert!(run.iter().all(|t| (t.rect.y, t.rect.h) == (0, 36)));
        assert_eq!(run.last().unwrap().rect.right() - run[0].rect.x, 300, "thirty cells");
        // full where a workspace exists, on any output (4 is on B); light and dim where none does
        let full: Vec<bool> = run.iter().map(|t| !t.empty).collect();
        assert_eq!(full, [true, true, true, true, false, false, true, false, false, false]);
        for t in &run {
            match &t.what {
                What::Plate(label) => assert_eq!((t.id.as_str(), label.as_str(), t.tone), ("workspace:2", "02", Tone::Accent)),
                What::Place { full } => assert_eq!((*full, t.tone), (!t.empty, if t.empty { Tone::Dim } else { Tone::Text }), "{}", t.id),
                other => panic!("{other:?}"),
            }
            assert_eq!(t.name, t.id.replace(':', " "));
        }
        // with no workspace at all, and no output of that name, the ten places stand, light
        let none = lay(1200, &mods(SHEET), &[]);
        let run: Vec<&Target> = none.targets.iter().filter(|t| t.kind == Kind::Workspace).collect();
        assert_eq!(run.len(), 10);
        assert!(run.iter().all(|t| t.empty && t.what == What::Place { full: false } && t.rect.w == 30));
    }

    #[test]
    fn the_plate_is_its_place_30_by_28_and_no_place_moves_with_the_workspace_shown() {
        let places: Vec<Rect> = (0..10).map(|i| Rect::new(44 + i * 30, 0, 30, 36)).collect();
        for n in 1..=10 {
            let here = [ws(n, &n.to_string(), "A", true, true, false)];
            let l = lay_on("A", 1200, Edge::Top, Status::Ok, &[], &Levels::default(), &here, Some("r"), &ten());
            let run: Vec<&Target> = l.targets.iter().filter(|t| t.kind == Kind::Workspace).collect();
            assert_eq!(run.len(), 10);
            let plate = run[n as usize - 1];
            assert_eq!(plate.what, What::Plate(format!("{n:02}")), "two digits");
            assert_eq!(l.boxed(plate.rect), Rect::new(plate.rect.x, 4, 30, 28), "{n}");
            assert!(plate.visible && plate.selected && !plate.empty);
            // every place where it always is, the plate's too, and no room beside it
            assert_eq!(run.iter().map(|t| t.rect).collect::<Vec<_>>(), places, "{n}");
            // the run ends at 344 wherever the plate is: the pad's room begins one cell after it
            assert_eq!(l.apps.x, 354, "{n}");
        }
        // nor with which workspaces exist, or ask
        let mut all = five();
        all[4].urgent = true;
        for workspaces in [vec![], five(), all] {
            let l = lay(1200, &[], &workspaces);
            let run: Vec<Rect> = l.targets.iter().filter(|t| t.kind == Kind::Workspace).map(|t| t.rect).collect();
            assert_eq!(run, places);
        }
    }

    #[test]
    fn each_output_has_its_own_plate_and_the_same_places() {
        let all = five();
        let on = |output: &str| lay_on(output, 1200, Edge::Top, Status::Ok, &[], &Levels::default(), &all, None, &ten());
        let (a, b) = (on("A"), on("B"));
        assert_eq!(ids(&a), ids(&b));
        // A shows 2 and sway's focus is there; B shows 4 without it
        let two = target(&a, "workspace:2");
        assert_eq!((two.what.clone(), two.visible, two.selected), (What::Plate("02".into()), true, true));
        let four = target(&b, "workspace:4");
        assert_eq!(
            (four.rect, four.what.clone(), four.visible, four.selected),
            (Rect::new(134, 0, 30, 36), What::Plate("04".into()), true, false)
        );
        // the other output's plate is a full place here, and no plate
        let there = target(&b, "workspace:2");
        assert_eq!(
            (there.rect, there.what.clone(), there.visible, there.selected),
            (Rect::new(74, 0, 30, 36), What::Place { full: true }, false, false)
        );
        assert_eq!(target(&a, "workspace:4").what, What::Place { full: true });
        // every place stands in the same cells on both
        for (here, there) in a.targets.iter().zip(&b.targets) {
            assert_eq!(here.rect, there.rect, "{}", here.id);
        }
    }

    #[test]
    fn an_urgent_workspace_is_its_full_glyph_in_the_attention_color() {
        let mut all = five();
        all[4].urgent = true;
        let l = lay(1200, &[], &all);
        let seven = target(&l, "workspace:7");
        assert_eq!(
            (seven.tone, seven.what.clone(), seven.urgent, seven.empty),
            (Tone::Attention, What::Place { full: true }, true, false)
        );
        let levels = Levels::default();
        assert_eq!(
            shows(&l, "workspace:7", false, &view(&levels)),
            [
                pair(Rect::new(224, 0, 10, 36), FULL, Tone::Attention),
                pair(Rect::new(234, 0, 10, 36), FULL, Tone::Attention),
                pair(Rect::new(244, 0, 10, 36), FULL, Tone::Attention)
            ]
        );
        // the plate stays the plate when the workspace shown is urgent
        all[1].urgent = true;
        let l = lay(1200, &[], &all);
        assert_eq!((target(&l, "workspace:2").tone, target(&l, "workspace:2").urgent), (Tone::Accent, true));
    }

    #[test]
    fn the_run_is_drawn_in_the_familys_pair_and_the_plate_bold_on_the_accent() {
        let l = sheet(1200);
        let levels = Levels::default();
        let v = view(&levels);
        // a place is three cells of the pair, each as wide as its cell, so the line is unbroken from place to place
        let three = |x: i32, text: &str, tone: Tone| [0, 1, 2].map(|i| pair(Rect::new(x + i * 10, 0, 10, 36), text, tone));
        assert_eq!(shows(&l, "workspace:1", false, &v), three(44, FULL, Tone::Text));
        assert_eq!(shows(&l, "workspace:5", false, &v), three(164, LIGHT, Tone::Dim));
        // the plate is its place: the accent's box, and its two bold digits in the middle of the three cells
        assert_eq!(
            shows(&l, "workspace:2", false, &v),
            [
                fill(Rect::new(74, 4, 30, 28), Tone::Accent),
                Draw::Glyph {
                    rect: Rect::new(74, 0, 30, 36),
                    text: "02".into(),
                    tone: Tone::Ground,
                    bold: true,
                    fit: false,
                    shift: 0.0
                }
            ]
        );
        // another family's pair is the look's to say
        let stone = View {
            full: "\u{25b0}",
            light: "\u{25b1}",
            ..view(&levels)
        };
        assert_eq!(shows(&l, "workspace:5", false, &stone), three(164, "\u{25b1}", Tone::Dim));
    }

    #[test]
    fn the_run_is_five_places_by_default_and_a_workspace_past_them_has_one_while_it_is_there() {
        let all = vec![ws(2, "2", "A", true, true, false), ws(7, "7", "A", false, false, false)];
        let l = lay_with(1200, Status::Ok, &[], &all, &Prefs::default());
        let run: Vec<&str> = ids(&l).into_iter().filter(|i| i.starts_with("workspace:")).collect();
        assert_eq!(run, ["workspace:1", "workspace:2", "workspace:3", "workspace:4", "workspace:5", "workspace:7"]);
        // right after the fifth place, three cells, as any place
        assert_eq!(rect_of(&l, "workspace:7"), Rect::new(194, 0, 30, 36));
        let gone = lay_with(1200, Status::Ok, &[], &all[..1], &Prefs::default());
        assert!(!ids(&gone).contains(&"workspace:7"));
    }

    #[test]
    fn bar_workspaces_is_1_to_10_and_any_other_value_five() {
        let n = |v: &str| Prefs::default().with_workspaces(v).places();
        assert_eq!([n("1"), n("10"), n(" 7 "), n("0"), n("11"), n("numbers"), n("")], [1, 10, 7, 5, 5, 5, 5]);
        assert_eq!(Prefs::default().places(), WORKSPACES);
    }

    #[test]
    fn a_workspace_outside_1_to_10_gets_a_place_after_the_tenth() {
        let all = vec![
            ws(2, "2", "A", true, true, false),
            ws(11, "11", "A", false, false, false),
            ws(123, "123:web", "B", true, false, false),
            ws(-1, "mail", "A", false, false, true),
            ws(-1, "x", "A", false, false, false),
        ];
        let a = lay(1200, &[], &all);
        assert_eq!(ids(&a)[11..], ["workspace:11", "workspace:123", "workspace:mail", "workspace:x"]);
        // three cells each from 344, full, none between
        assert_eq!(rect_of(&a, "workspace:11"), Rect::new(344, 0, 30, 36));
        assert_eq!(rect_of(&a, "workspace:x"), Rect::new(434, 0, 30, 36));
        assert_eq!(
            (target(&a, "workspace:11").what.clone(), target(&a, "workspace:mail").tone),
            (What::Place { full: true }, Tone::Attention)
        );
        // on a plate: the number's last two digits, or the name's first two characters; in the same place
        let b = lay_on("B", 1200, Edge::Top, Status::Ok, &[], &Levels::default(), &all, None, &ten());
        assert_eq!(
            (rect_of(&b, "workspace:11").x, rect_of(&b, "workspace:123"), rect_of(&b, "workspace:mail").x),
            (344, Rect::new(374, 0, 30, 36), 404)
        );
        assert_eq!(rect_of(&a, "workspace:123"), rect_of(&b, "workspace:123"));
        assert_eq!(target(&b, "workspace:123").what, What::Plate("23".into()));
        assert_eq!(
            (ws(-1, "mail", "A", true, true, false).plate(), ws(-1, "x", "A", true, true, false).plate()),
            ("ma".into(), "x".into())
        );
        assert_eq!(
            (
                ws(5, "5", "A", true, true, false).plate(),
                ws(10, "10", "A", true, true, false).plate(),
                ws(0, "0", "A", true, true, false).plate()
            ),
            ("05".into(), "10".into(), "00".into())
        );
        assert_eq!(ws(3, "3:web", "A", true, true, false).plate(), "03");
    }

    #[test]
    fn two_workspaces_of_one_number_are_told_apart_by_their_names() {
        let all = vec![
            ws(2, "2", "A", true, true, false),
            ws(11, "11:web", "A", false, false, false),
            ws(11, "11:mail", "B", true, false, false),
            ws(12, "12:notes", "A", false, false, false),
        ];
        let l = lay(1200, &[], &all);
        assert_eq!(ids(&l)[11..], ["workspace:11:web", "workspace:11:mail", "workspace:12"]);
        let names: Vec<&str> = l.targets[11..].iter().map(|t| t.name.as_str()).collect();
        assert_eq!(names, ["workspace 11:web", "workspace 11:mail", "workspace 12"]);
        // each goes to its own, and the keys find each: a click on either showed the first, and the keys stayed on it
        let goes = |x: f64| l.press(x, 10.0, 1, &Levels::default()).act;
        assert_eq!(goes(350.0), Act::Sway("workspace \"11:web\"".into()));
        assert_eq!(goes(380.0), Act::Sway("workspace \"11:mail\"".into()));
        assert_eq!(goes(410.0), Act::Sway("workspace number 12".into()));
        assert_eq!(l.key(l.find("workspace:11:mail").unwrap(), Key::Right, &Levels::default()), KeyAct::Focus(13));
        // the plate says the number, whatever the name
        let b = lay_on("B", 1200, Edge::Top, Status::Ok, &[], &Levels::default(), &all, None, &ten());
        assert_eq!(target(&b, "workspace:11:mail").what, What::Plate("11".into()));
    }

    #[test]
    fn a_click_on_a_place_goes_to_its_workspace_even_where_none_exists() {
        let mut all = five();
        all.push(ws(11, "11", "A", false, false, false));
        all.push(ws(-1, "mail \"box\"", "A", false, false, false));
        let l = lay(1200, &mods(SHEET), &all);
        let levels = Levels::default();
        let press = |x: f64, button: u32| l.press(x, 10.0, button, &levels);
        assert_eq!(press(50.0, 1).act, Act::Sway("workspace number 1".into()));
        assert_eq!(press(170.0, 1).act, Act::Sway("workspace number 5".into()), "no workspace 5 yet: as Super+5");
        assert_eq!(press(80.0, 1).act, Act::Sway("workspace number 2".into()), "the plate");
        assert_eq!(press(350.0, 1).act, Act::Sway("workspace number 11".into()));
        // a name's own quotes stay in it, each between apostrophes of its own: sway joins the pieces, and reads
        // a backslash, an apostrophe and a separator inside double quotes as they are (shown on sway 1.12)
        assert_eq!(press(380.0, 1).act, Act::Sway("workspace \"mail \"'\"'\"box\"'\"'".into()));
        assert_eq!(quoted("mail box"), "\"mail box\"");
        assert_eq!(quoted("c\\d; exec x, it's"), "\"c\\d; exec x, it's\"");
        assert_eq!(quoted("\"; exec x; \""), "'\"'\"; exec x; \"'\"'");
        assert_eq!(quoted("a\nb"), "\"ab\"");
        assert_eq!(quoted(""), "\"\"");
        // the left button alone, and no level is set by it
        for button in [2, 3, 4, 5] {
            assert_eq!(press(50.0, button), Press::default());
        }
        assert_eq!(press(50.0, 1).set, None);
        // no room beside the plate: the pixel before it is the first place's, and the one after it the third's
        assert_eq!((l.hit(73.9, 10.0), l.hit(74.0, 10.0), l.hit(104.0, 10.0)), (Some(1), Some(2), Some(3)));
        assert_eq!(target(&l, "workspace:mail \"box\"").name, "workspace mail \"box\"");
    }

    #[test]
    fn the_status_stands_one_cell_from_the_right_edge_in_gaps_of_1_2_and_3_cells() {
        let l = sheet(1200);
        assert_eq!(
            status_ids(&l),
            [
                "wired.name",
                "bluetooth.name",
                "wifi.name",
                "volume.name",
                "volume.gauge",
                "volume.pct",
                "microphone.name",
                "brightness.name",
                "keyboard.name",
                "keyboard.text",
                "time.text",
                "notifications.name"
            ]
        );
        let at = |id: &str| (rect_of(&l, id).x, rect_of(&l, id).right());
        // the sheet's 1200 bar: the flag one cell from the edge, the time two cells before it
        assert_eq!(at("notifications.name"), (1180, 1190));
        assert_eq!(at("time.text"), (1110, 1160));
        // three cells between groups; one cell between the keyboard's sign and its text
        assert_eq!((at("keyboard.name"), at("keyboard.text")), ((1040, 1050), (1060, 1080)));
        // two cells between the modules of a group
        assert_eq!(at("brightness.name"), (1010, 1020));
        assert_eq!(at("microphone.name"), (970, 980));
        // the speaker: its sign, a cell, five cells of gauge, a cell, and three cells of number, the 55% from their left
        assert_eq!((at("volume.name"), at("volume.gauge"), at("volume.pct")), ((840, 850), (860, 910), (920, 950)));
        assert_eq!(
            target(&l, "volume.pct").what,
            What::Number {
                module: "volume".into(),
                level: 55,
                x: 920,
                unit: vec!["%".into()]
            }
        );
        assert_eq!((at("wired.name"), at("bluetooth.name"), at("wifi.name")), ((740, 750), (770, 780), (800, 810)));
        assert!(l.targets.iter().all(|t| (t.rect.y, t.rect.h) == (0, 36)));
        assert!(l.dropped.is_empty());
        // a grip in the middle of the three cells before each group, the first's too: its line a pixel wide and half
        // the bar's height, what the pointer hits the middle cell, and every grip but the time's drags its group
        let grips: Vec<(&str, i32, Rect, bool)> = l.grips.iter().map(|g| (g.group.as_str(), g.line.x, g.rect, g.movable)).collect();
        assert_eq!(
            grips,
            [
                ("connections", 725, Rect::new(720, 0, 10, 36), true),
                ("sound", 825, Rect::new(820, 0, 10, 36), true),
                ("seat", 995, Rect::new(990, 0, 10, 36), true),
                ("time", 1095, Rect::new(1090, 0, 10, 36), false)
            ]
        );
        assert!(l.grips.iter().all(|g| (g.line.y, g.line.w, g.line.h) == (9, 1, 18)));
        assert_eq!(l.grips[1].modules, ["volume", "microphone"]);
        // the wide bar keeps the same places from its own right edge
        let wide = sheet(1920);
        assert_eq!(
            (
                rect_of(&wide, "notifications.name").x,
                rect_of(&wide, "time.text").x,
                rect_of(&wide, "wired.name").x
            ),
            (1900, 1830, 1460)
        );
    }

    #[test]
    fn a_level_has_its_gauge_and_number_only_when_it_is_pinned() {
        let l = sheet(1200);
        // the microphone, the brightness and wifi have levels and are not pinned: the sign alone
        for name in ["microphone", "brightness", "wifi"] {
            assert_eq!((l.find(&format!("{name}.gauge")), l.find(&format!("{name}.pct"))), (None, None), "{name}");
        }
        // pinned without a level: nothing to draw a gauge from
        let m = mods(r#"[{"name":"keyboard","group":"seat","sign":"\u2317","text":"us","cells":2,"pinned":true}]"#);
        assert_eq!(status_ids(&lay(1200, &m, &[])), ["keyboard.name", "keyboard.text"]);
        // a reading pinned: its gauge is no level to set
        let m = mods(r#"[{"name":"wifi","group":"connections","sign":"\u25e0","level":70,"set":false,"pinned":true}]"#);
        let l = lay(1200, &m, &[]);
        assert_eq!(status_ids(&l), ["wifi.name", "wifi.gauge", "wifi.pct"]);
        assert_eq!(
            (target(&l, "wifi.gauge").kind, target(&l, "wifi.gauge").what.clone()),
            (Kind::Open, What::Gauge { full: 4 })
        );
        assert_eq!(target(&sheet(1200), "volume.gauge").kind, Kind::Level);
    }

    #[test]
    fn a_pinned_level_draws_its_gauge_only_where_the_line_says_so() {
        // pinned, the gauge off: the sign and the number, its three cells after one of room, and no gauge
        let m = mods(r#"[{"name":"volume","group":"sound","sign":"\u25c0","level":55,"set":true,"pinned":true,"gauge":false}]"#);
        let l = lay(1200, &m, &[]);
        assert_eq!(status_ids(&l), ["volume.name", "volume.pct"]);
        assert_eq!(
            target(&l, "volume.pct").rect.x - target(&l, "volume.name").rect.right(),
            M.cell,
            "one cell of room, the digits from the left"
        );
        // the gauge on: the control as it was
        let m = mods(r#"[{"name":"volume","group":"sound","sign":"\u25c0","level":55,"set":true,"pinned":true,"gauge":true}]"#);
        assert_eq!(status_ids(&lay(1200, &m, &[])), ["volume.name", "volume.gauge", "volume.pct"]);
        // a line from before v0.171 says nothing of the gauge: every pinned level draws it
        let m = mods(r#"[{"name":"volume","group":"sound","sign":"\u25c0","level":55,"set":true,"pinned":true}]"#);
        assert_eq!(status_ids(&lay(1200, &m, &[])), ["volume.name", "volume.gauge", "volume.pct"]);
        // a gauge with no pin is nothing: the sign alone
        let m = mods(r#"[{"name":"volume","group":"sound","sign":"\u25c0","level":55,"set":true,"pinned":false,"gauge":true}]"#);
        assert_eq!(status_ids(&lay(1200, &m, &[])), ["volume.name"]);
    }

    /// #a4-temperature: a reading draws its number as measured, the level its gauge; the bar keeps its width.
    #[test]
    fn a_reading_draws_its_number_and_the_level_its_gauge() {
        let line = |level: i32, reading: i32| {
            mods(&format!(
                r#"[{{"name":"temperature","group":"vitals","sign":"t","state":"ok","level":{level},"number":{reading},"pinned":true,"gauge":true,"unit":"\u00b0"}},{{"name":"time","group":"time","text":"12:00","cells":5}}]"#
            ))
        };
        let hot = line(100, 105);
        assert_eq!((hot[0].level, hot[0].reading), (Some(100), Some(105)));
        let drawn = |l: &Layout| match (&target(l, "temperature.pct").what, &target(l, "temperature.gauge").what) {
            (What::Number { level, .. }, What::Gauge { full }) => (*level, *full),
            other => panic!("not a number and a gauge: {other:?}"),
        };
        let (l_hot, l_cold, l_mild) = (lay(1200, &hot, &[]), lay(1200, &line(0, -5), &[]), lay(1200, &line(47, 47), &[]));
        assert_eq!(drawn(&l_hot), (105, 5), "105 drawn as measured, the gauge full");
        assert_eq!(drawn(&l_cold), (-5, 0), "below zero: its minus, the gauge empty");
        assert_eq!(drawn(&l_mild), (47, 2));
        let clock = |l: &Layout| target(l, "time.text").rect;
        assert_eq!(
            (clock(&l_hot), clock(&l_cold)),
            (clock(&l_mild), clock(&l_mild)),
            "every module drawn, and nothing moved"
        );
        assert_eq!(
            mods(r#"[{"name":"temperature","level":47}]"#)[0].reading,
            None,
            "a line with no reading: the level is the number"
        );
    }

    #[test]
    fn a_gauge_is_the_level_in_five_cells_rounded_and_never_empty_above_zero() {
        let cells: Vec<i32> = [0, 1, 9, 10, 29, 30, 49, 50, 55, 69, 70, 89, 90, 100].iter().map(|l| full_cells(*l)).collect();
        assert_eq!(cells, [0, 1, 1, 1, 1, 2, 2, 3, 3, 3, 4, 4, 5, 5]);
        assert_eq!((full_cells(-5), full_cells(400)), (0, 5));
        // drawn in the pair: the full cells in the text's color, the light ones dim, each as wide as its cell
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let cell = |i: i32| Rect::new(860 + i * 10, 0, 10, 36);
        assert_eq!(
            shows(&l, "volume.gauge", false, &view(&levels)),
            [
                pair(cell(0), FULL, Tone::Text),
                pair(cell(1), FULL, Tone::Text),
                pair(cell(2), FULL, Tone::Text),
                pair(cell(3), LIGHT, Tone::Dim),
                pair(cell(4), LIGHT, Tone::Dim)
            ]
        );
    }

    #[test]
    fn a_number_is_its_digits_from_the_left_then_its_unit_in_three_cells() {
        let pct = vec![PERCENT.to_string()];
        let some = |g: &[&str]| g.iter().map(|g| (!g.is_empty()).then(|| g.to_string())).collect::<Vec<_>>();
        assert_eq!(number(5, &pct), some(&["5", "%", ""]));
        assert_eq!(number(55, &pct), some(&["5", "5", "%"]));
        assert_eq!(number(100, &pct), some(&["1", "0", "0"]), "100 takes the unit's cell");
        assert_eq!(number(0, &pct), some(&["0", "%", ""]));
        let degrees = vec!["\u{b0}".to_string(), "C".to_string()];
        assert_eq!(number(45, &degrees), some(&["4", "5", "\u{b0}", "C"]));
        assert_eq!(number(100, &degrees), some(&["1", "0", "0", ""]), "a unit gives way whole");
        assert_eq!(number(105, &degrees), some(&["1", "0", "5", ""]), "a heat over 100 as measured");
        assert_eq!(number(-5, &degrees), some(&["-", "5", "\u{b0}", "C"]), "below zero, its minus and its unit");
        assert_eq!(number(-40, &degrees), some(&["-", "4", "0", ""]), "three characters: the unit gives way");
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        // each glyph in its own cell, as tall as the plate, from the number's first cell
        let Some(What::Number { x, .. }) = l.targets.iter().find(|t| t.id == "volume.pct").map(|t| t.what.clone()) else {
            panic!("no number")
        };
        let cell = |i: i32| Rect::new(x + i * 10, 4, 10, 28);
        assert_eq!(
            shows(&l, "volume.pct", false, &view(&levels)),
            [
                glyph(cell(0), "5", Tone::Text),
                glyph(cell(1), "5", Tone::Text),
                glyph(cell(2), "%", Tone::Text)
            ]
        );
        assert_eq!(x - target(&l, "volume.gauge").rect.right(), 10, "one cell after the gauge");
        // the target is as wide as what is drawn: 100 and 55% take the three cells, 5% two
        for (level, rect) in [
            (100, Rect::new(x, 0, 30, 36)),
            (55, Rect::new(x, 0, 30, 36)),
            (5, Rect::new(x, 0, 20, 36)),
            (0, Rect::new(x, 0, 20, 36)),
        ] {
            let m = mods(&SHEET.replace(r#""level":55"#, &format!(r#""level":{level}"#)));
            let l = lay(1200, &m, &five());
            assert_eq!(rect_of(&l, "volume.pct"), rect, "{level}");
            // and nothing else moves with it
            for t in sheet(1200).targets.iter().filter(|t| t.id != "volume.pct") {
                assert_eq!(rect_of(&l, &t.id), t.rect, "{} at {level}", t.id);
            }
        }
    }

    /// v0.176: a line may name a number's unit, one or two glyphs; the temperature's is degrees Celsius. Its cells follow
    /// the three digits' and the module is as much wider; a unit of more, or with a blank, is the percent sign.
    #[test]
    fn a_number_says_its_unit_in_its_own_cells() {
        let warm = r#"{"name":"temperature","group":"vitals","sign":"t","state":"ok","level":47,"set":false,"pinned":true,"gauge":false,"unit":"\u00b0C","label":"temperature 47 degrees"}"#;
        let line = |unit: &str| format!("[{}]", warm.replace(r#""\u00b0C""#, unit));
        let m = mods(&line(r#""\u00b0C""#));
        assert_eq!(m[0].units(), ["\u{b0}", "C"]);
        for (said, unit) in [
            (r#""%""#, vec!["%"]),
            (r#""""#, vec!["%"]),
            (r#""\u00b0C x""#, vec!["%"]),
            (r#""abc""#, vec!["%"]),
            (r#""\u00b0 ""#, vec!["\u{b0}"]),
        ] {
            assert_eq!(mods(&line(said))[0].units(), unit, "{said}");
        }
        let plain = mods(&format!("[{}]", warm.replace(r#","unit":"\u00b0C""#, "")));
        assert_eq!(
            (plain[0].unit.is_empty(), plain[0].units()),
            (true, vec!["%".to_string()]),
            "a line from before v0.176 names no unit"
        );
        let (l, p) = (lay(1200, &m, &five()), lay(1200, &plain, &five()));
        let (degrees, percent) = (rect_of(&l, "temperature.pct"), rect_of(&p, "temperature.pct"));
        // the digits stand where they stood; the unit's two cells end one cell later, and so does the module
        assert_eq!((degrees.w - percent.w, degrees.right() - percent.right()), (10, 0));
        assert_eq!(rect_of(&l, "temperature.name").x, rect_of(&p, "temperature.name").x - 10);
        let levels = levels_of(&m);
        let drawn = shows(&l, "temperature.pct", false, &view(&levels));
        let said: Vec<&str> = drawn
            .iter()
            .filter_map(|d| if let Draw::Glyph { text, .. } = d { Some(text.as_str()) } else { None })
            .collect();
        assert_eq!(said, ["4", "7", "\u{b0}", "C"]);
    }

    #[test]
    fn a_text_is_drawn_a_glyph_a_cell_and_the_time_alone_is_bold() {
        let l = sheet(1200);
        let levels = Levels::default();
        let v = view(&levels);
        assert_eq!(
            shows(&l, "keyboard.text", false, &v),
            [
                glyph(Rect::new(1060, 0, 10, 36), "u", Tone::Text),
                glyph(Rect::new(1070, 0, 10, 36), "s", Tone::Text)
            ]
        );
        assert_eq!(
            shows(&l, "keyboard.name", false, &v),
            [glyph(Rect::new(1040, 0, 10, 36), "\u{2317}", Tone::Text)]
        );
        let time = shows(&l, "time.text", false, &v);
        assert_eq!(time.len(), 5);
        for (i, d) in time.iter().enumerate() {
            let Draw::Glyph { rect, text, bold, tone, .. } = d else { panic!() };
            assert_eq!(
                (*rect, text.as_str(), *bold, *tone),
                (Rect::new(1110 + i as i32 * 10, 0, 10, 36), &"13:29"[i..=i], true, Tone::Text)
            );
        }
        // nothing else on the bar is bold but the plate's number
        let bold = l.frame(&v).iter().filter(|d| matches!(d, Draw::Glyph { bold: true, .. })).count();
        assert_eq!(bold, 6);
        // a sign that is a word keeps a cell a letter
        let m = mods(r#"[{"name":"volume","group":"sound","sign":"vol","level":55,"set":true,"pinned":true}]"#);
        let l = lay(1200, &m, &[]);
        assert_eq!((rect_of(&l, "volume.name"), rect_of(&l, "volume.gauge").x), (Rect::new(1060, 0, 30, 36), 1100));
    }

    #[test]
    fn a_text_keeps_its_cells_whatever_it_says() {
        let line = |text: &str| mods(&SHEET.replace(r#""text":"13:29""#, &format!(r#""text":"{text}""#)));
        let before = sheet(1200);
        // a shorter text is drawn from the left of its cells, and moves nothing else
        let after = lay(1200, &line("9:05"), &five());
        assert_eq!(rect_of(&after, "time.text"), Rect::new(1110, 0, 40, 36));
        for t in before.targets.iter().filter(|t| t.id != "time.text") {
            assert_eq!(rect_of(&after, &t.id), t.rect, "{}", t.id);
        }
        // a longer one is cut at its cells
        let long = lay(1200, &line("13:29:59"), &five());
        assert_eq!(
            (rect_of(&long, "time.text"), rect_of(&long, "notifications.name")),
            (Rect::new(1110, 0, 50, 36), Rect::new(1180, 0, 10, 36))
        );
        // no text, or blanks: its cells stay and nothing is there to reach
        for text in ["", "     "] {
            let none = lay(1200, &line(text), &five());
            assert_eq!(none.find("time.text"), None, "{text:?}");
            assert_eq!(rect_of(&none, "keyboard.text"), rect_of(&before, "keyboard.text"));
        }
        // the notifications' count: two cells kept beside the flag, empty until something waits
        let m = mods(r#"[{"name":"notifications","group":"time","sign":"\u2691","text":"","cells":2}]"#);
        let l = lay(1200, &m, &[]);
        assert_eq!(
            (status_ids(&l), rect_of(&l, "notifications.name")),
            (vec!["notifications.name"], Rect::new(1150, 0, 10, 36))
        );
        let m = mods(r#"[{"name":"notifications","group":"time","sign":"\u2691","text":"9+","cells":2}]"#);
        let l = lay(1200, &m, &[]);
        assert_eq!(
            (rect_of(&l, "notifications.name"), rect_of(&l, "notifications.text")),
            (Rect::new(1150, 0, 10, 36), Rect::new(1170, 0, 20, 36))
        );
    }

    #[test]
    fn a_module_with_nothing_to_show_takes_no_room_and_menu_is_none() {
        let line = SHEET.replacen(
            r#"{"name":"wired""#,
            r#"{"name":"none","group":"connections","sign":"","text":"","cells":0},{"name":"menu","group":"windows","sign":"S"},{"name":"wired""#,
            1,
        );
        let (with, without) = (lay(1200, &mods(&line), &five()), sheet(1200));
        assert_eq!(with, without);
        // a module appearing at the left moves nothing at its right
        let line = SHEET.replacen(r#"{"name":"wired""#, r#"{"name":"pad","group":"windows","sign":"\u229f"},{"name":"wired""#, 1);
        let with = lay(1200, &mods(&line), &five());
        assert_eq!(rect_of(&with, "pad.name"), Rect::new(700, 0, 10, 36), "three cells before the connections");
        for t in &without.targets {
            assert_eq!(rect_of(&with, &t.id), t.rect, "{}", t.id);
        }
    }

    #[test]
    fn a_module_with_an_icon_draws_it_in_two_cells() {
        // the flag as an icon, with more than nine not seen: the icon's two cells, a cell, the text's two
        let m = mods(r#"[{"name":"notifications","group":"time","sign":"\u2691","icon":"flag","text":"9+","cells":2}]"#);
        assert_eq!(m[0].icon, "flag");
        let l = lay(1200, &m, &[]);
        assert_eq!(
            (rect_of(&l, "notifications.name"), rect_of(&l, "notifications.text")),
            (Rect::new(1140, 0, 20, 36), Rect::new(1170, 0, 20, 36))
        );
        // drawn the text's size, 16 px of 36, in the middle of its cells and in the sign's tone
        let levels = Levels::default();
        let v = view(&levels);
        let icon = |x: i32, tone: Tone| Draw::Icon {
            rect: Rect::new(x, 10, 16, 16),
            name: "flag".into(),
            tone,
        };
        assert_eq!(shows(&l, "notifications.name", false, &v), vec![icon(1142, Tone::Text)]);
        // dim when off, and raised on its chip as a dim glyph is
        let m = mods(r#"[{"name":"notifications","group":"time","sign":"\u2691","icon":"flag","state":"off"}]"#);
        let l = lay(1200, &m, &[]);
        assert_eq!(shows(&l, "notifications.name", false, &v), vec![icon(1172, Tone::Dim)]);
        assert_eq!(shows(&l, "notifications.name", true, &v), vec![icon(1172, Tone::Raised)]);
        // an icon the bar has no drawing of: the sign's glyph stands, in its one cell
        let m = mods(r#"[{"name":"notifications","group":"time","sign":"\u2691","icon":"no such drawing","text":"9+","cells":2}]"#);
        let l = lay(1200, &m, &[]);
        assert_eq!(rect_of(&l, "notifications.name"), Rect::new(1150, 0, 10, 36));
        // an icon with no sign said is a sign all the same: it says the state, and the text beside it stays the text's
        let m = mods(r#"[{"name":"battery","group":"seat","icon":"battery-low","text":"9%","cells":4,"state":"wrong"}]"#);
        let l = lay(1200, &m, &[]);
        assert_eq!((target(&l, "battery.name").tone, target(&l, "battery.text").tone), (Tone::Alert, Tone::Text));
        assert_eq!(rect_of(&l, "battery.name").w, ICON_CELLS * 10);
        // the icon's side follows the text's size: 12 px on a bar 27 high
        assert_eq!((M.icon(), Metrics { cell: 8, height: 27, mark: 18 }.icon()), (16, 12));
    }
    #[test]
    fn movable_grips_only_show_on_hover_or_focus() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let dots = |v: &View| {
            l.frame(v)
                .into_iter()
                .filter(|d| matches!(d, Draw::Fill{rect,..} if rect.w==2 && rect.h==2))
                .count()
        };
        assert_eq!(dots(&view(&levels)), 0);
        for (id, n) in [("microphone.name", 3), ("time.text", 0), ("workspace:1", 0)] {
            assert_eq!(
                dots(&View {
                    focus: l.find(id),
                    ..view(&levels)
                }),
                n
            );
            assert_eq!(
                dots(&View {
                    hover: l.find(id),
                    ..view(&levels)
                }),
                n
            );
        }
        // the time's grip follows the time, not the width
        assert_eq!(sheet(1920).grips.last().map(|g| g.line.x), Some(1815));
        // the time alone has its grip too; with the three dots, it stands between them and the time
        let alone = mods(r#"[{"name":"time","group":"time","text":"13:29","cells":5,"bold":true},{"name":"notifications","group":"time","sign":"\u2691"}]"#);
        let l = lay(1200, &alone, &five());
        assert_eq!(
            l.grips.iter().map(|g| (g.line.x, g.movable)).collect::<Vec<_>>(),
            [(rect_of(&l, "time.text").x - 15, false)]
        );
        let l = sheet(570);
        assert_eq!(status_ids(&l), ["more", "time.text", "notifications.name"]);
        assert_eq!((rect_of(&l, MORE), rect_of(&l, "time.text").x), (Rect::new(440, 0, 10, 36), 480));
        assert_eq!(l.grips.iter().map(|g| g.line.x).collect::<Vec<_>>(), [465]);
        // a group named time anywhere on the line has its grip before its first module, once, and it drags nothing
        let m = mods(
            r#"[{"name":"a","group":"g","sign":"a"},{"name":"t","group":"time","sign":"t"},{"name":"u","group":"time","sign":"u"},{"name":"b","group":"h","sign":"b"}]"#,
        );
        let l = lay(1200, &m, &[]);
        let grips: Vec<(&str, i32, bool)> = l.grips.iter().map(|g| (g.group.as_str(), g.line.x, g.movable)).collect();
        let x = |id: &str| rect_of(&l, id).x - 15;
        assert_eq!(grips, [("g", x("a.name"), true), ("time", x("t.name"), false), ("h", x("b.name"), true)]);
        // the pointer finds a grip that drags, and never the time's
        let (y, on) = (18.0, |id: &str| (x(id) as f64) + 0.5);
        assert_eq!(l.grip_at(on("a.name"), y).map(|g| g.group.as_str()), Some("g"));
        assert_eq!(l.grip_at(on("t.name"), y), None);
        assert_eq!(l.grip_at(on("a.name") + 10.0, y), None, "the cell after it is the module's reach");
    }

    /// The speaker pinned at 55 with a text, in a state.
    fn in_state(state: &str) -> (Layout, Levels) {
        let m = mods(&format!(
            r#"[{{"name":"volume","group":"sound","sign":"\u25c0","text":"hd","cells":2,"state":"{state}","level":55,"set":true,"pinned":true}}]"#
        ));
        (lay(1200, &m, &[]), levels_of(&m))
    }

    #[test]
    fn each_part_takes_its_tone_from_the_modules_state() {
        use Tone::{Alert, Attention, Dim, Text};
        // the sign, a gauge's full cells (its light ones are always dim), the number, the text
        let want = [
            ("ok", Text, Some(Text), Some(Text), Text),
            ("muted", Dim, Some(Dim), None, Text),
            ("off", Dim, Some(Dim), Some(Dim), Dim),
            ("missing", Dim, None, None, Dim),
            ("wrong", Alert, Some(Text), Some(Text), Text),
            ("records", Alert, Some(Text), Some(Text), Text),
            ("asks", Attention, Some(Text), Some(Text), Text),
        ];
        for (state, sign, gauge, number, text) in want {
            let (l, levels) = in_state(state);
            let v = view(&levels);
            assert_eq!(tones(&shows(&l, "volume.name", false, &v)), [sign], "{state}: the sign");
            assert_eq!(tones(&shows(&l, "volume.text", false, &v)), [text, text], "{state}: the text");
            match gauge {
                // the level stays in a muted gauge: three cells are still the full glyph
                Some(full) => {
                    let cells = shows(&l, "volume.gauge", false, &v);
                    assert_eq!(tones(&cells), [full, full, full, Dim, Dim], "{state}: the gauge");
                    let said: Vec<&str> = cells
                        .iter()
                        .map(|d| if let Draw::Glyph { text, .. } = d { text.as_str() } else { "" })
                        .collect();
                    assert_eq!(said, [FULL, FULL, FULL, LIGHT, LIGHT], "{state}");
                }
                // with no device there is no level to show: the gauge's cells stay empty (a first-run walk read five
                // empty cells and a dash as a broken gauge)
                None => assert_eq!(l.find("volume.gauge"), None, "{state}: no gauge"),
            }
            match number {
                Some(tone) => assert_eq!(tones(&shows(&l, "volume.pct", false, &v)), [tone, tone, tone], "{state}: the number"),
                // muted or with no device, the number's cells stay empty
                None => assert_eq!(l.find("volume.pct"), None, "{state}: the number is not drawn"),
            }
            // its cells stay whatever is drawn in them: nothing moves between states
            assert_eq!(
                (rect_of(&l, "volume.name"), rect_of(&l, "volume.text")),
                (Rect::new(1050, 0, 10, 36), Rect::new(1170, 0, 20, 36)),
                "{state}"
            );
            // every part says the module's state
            assert!(
                l.targets.iter().filter(|t| t.id.starts_with("out.")).all(|t| t.state.word() == state),
                "{state}"
            );
        }
        // the accent is the plate's and the keys' line's alone: no part of a module ever takes it
        for (state, ..) in want {
            let (l, levels) = in_state(state);
            assert!(!tones(&l.frame(&view(&levels))).contains(&Tone::Accent), "{state}");
        }
    }

    #[test]
    fn a_module_with_no_sign_says_its_state_on_its_text() {
        use Tone::{Alert, Attention, Dim, Text};
        // the battery is its number as text and no sign: low, it must not read as well
        for (state, tone) in [
            ("ok", Text),
            ("muted", Dim),
            ("off", Dim),
            ("missing", Dim),
            ("wrong", Alert),
            ("records", Alert),
            ("asks", Attention),
        ] {
            let m = mods(&format!(
                r#"[{{"name":"battery","group":"seat","sign":"","text":"9%","cells":4,"state":"{state}"}}]"#
            ));
            let l = lay(1200, &m, &[]);
            let levels = Levels::default();
            assert_eq!(status_ids(&l), ["battery.text"], "{state}");
            assert_eq!(target(&l, "battery.text").tone, tone, "{state}");
            assert_eq!(
                shows(&l, "battery.text", false, &view(&levels)),
                [glyph(Rect::new(1150, 0, 10, 36), "9", tone), glyph(Rect::new(1160, 0, 10, 36), "%", tone)],
                "{state}"
            );
            // and on its chip under the pointer it keeps that tone, the dim one raised
            let v = View {
                hover: l.find("battery.text"),
                ..view(&levels)
            };
            let on_chip = if tone == Dim { Tone::Raised } else { tone };
            let f = l.frame(&v);
            assert_eq!(
                f[f.len() - 3..],
                [
                    fill(Rect::new(1145, 4, 30, 28), Tone::Lit),
                    glyph(Rect::new(1150, 0, 10, 36), "9", on_chip),
                    glyph(Rect::new(1160, 0, 10, 36), "%", on_chip)
                ],
                "{state}"
            );
        }
        // beside a sign the text keeps the text's color: the sign says the state
        for (state, sign) in [("wrong", Alert), ("asks", Attention), ("records", Alert)] {
            let m = mods(&format!(
                r#"[{{"name":"battery","group":"seat","sign":"\u25ae","text":"9%","cells":4,"state":"{state}"}}]"#
            ));
            let l = lay(1200, &m, &[]);
            assert_eq!((target(&l, "battery.name").tone, target(&l, "battery.text").tone), (sign, Text), "{state}");
        }
        // a number is no text: with no sign and a pinned level it keeps the number's tone
        let m = mods(r#"[{"name":"x","group":"g","sign":"","text":"t","cells":1,"state":"wrong","level":50,"pinned":true}]"#);
        let l = lay(1200, &m, &[]);
        assert_eq!(
            (target(&l, "x.pct").tone, target(&l, "x.gauge").tone, target(&l, "x.text").tone),
            (Text, Text, Alert)
        );
        // the time has no sign and is well: the text's color, as it was
        assert_eq!(target(&sheet(1200), "time.text").tone, Text);
    }

    /// 12 px text with a cell of 8: 27 high, a mark of 18.
    const M8: Metrics = Metrics { cell: 8, height: 27, mark: 18 };

    /// 24 px text with a cell of 15, an odd number of pixels: 54 high, a mark of 36.
    const M15: Metrics = Metrics {
        cell: 15,
        height: 54,
        mark: 36,
    };

    /// The plate's rect on a bar.
    fn plate_of(l: &Layout) -> Rect {
        l.targets.iter().find(|t| matches!(t.what, What::Plate(_))).expect("a plate").rect
    }

    #[test]
    fn at_12_px_text_everything_stands_in_cells_of_8_on_a_bar_of_27() {
        assert_eq!((Metrics::for_text(12.0, 7.2), M8.inset()), (M8, 3));
        let l = sized(&M8, 1000, &five(), Some("resize"));
        assert_eq!((l.height, l.targets.iter().all(|t| (t.rect.y, t.rect.h) == (0, 27))), (27, true));
        // a cell, the mark in the bar's middle, a cell; the menu an icon's square of 12 in the middle of it
        assert_eq!(
            (l.targets[0].rect, l.targets[0].what.clone()),
            (
                Rect::new(0, 0, 34, 27),
                What::Menu {
                    rect: Rect::new(8, 4, 18, 18),
                    minimized: false
                }
            )
        );
        // the run from 34: places of 24, the plate one of them, thirty cells in all
        assert_eq!(
            (rect_of(&l, "workspace:1"), plate_of(&l), rect_of(&l, "workspace:3")),
            (Rect::new(34, 0, 24, 27), Rect::new(58, 0, 24, 27), Rect::new(82, 0, 24, 27))
        );
        assert_eq!((rect_of(&l, "workspace:10").right(), rect_of(&l, "workspace:10").right() - 34), (274, 30 * 8));
        // the plate's box: a ninth of the height in from the top and the bottom
        assert_eq!(l.boxed(plate_of(&l)), Rect::new(58, 3, 24, 21));
        // the status one cell from the edge, in gaps of 1, 2 and 3 cells
        let at = |id: &str| rect_of(&l, id);
        assert_eq!(
            (at("notifications.name"), at("time.text")),
            (Rect::new(984, 0, 8, 27), Rect::new(928, 0, 40, 27))
        );
        assert_eq!(
            (at("keyboard.text"), at("keyboard.name"), at("brightness.name").x, at("microphone.name").x),
            (Rect::new(888, 0, 16, 27), Rect::new(872, 0, 8, 27), 848, 816)
        );
        assert_eq!(
            (at("volume.pct"), at("volume.gauge"), at("volume.name")),
            (Rect::new(776, 0, 24, 27), Rect::new(728, 0, 40, 27), Rect::new(712, 0, 8, 27))
        );
        assert_eq!((at("wifi.name").x, at("bluetooth.name").x, at("wired.name").x), (680, 656, 632));
        // the time's grip: 12 px into the 24 before the time, one pixel wide, as far from the top as from the bottom
        assert_eq!(l.grips.last().map(|g| g.line), Some(Rect::new(916, 7, 1, 13)));
        assert_eq!((7, 27 - 7 - 13), (7, 7));
        // the mode's end three cells before the status, a glyph a cell
        assert_eq!(l.fixed[0], glyph(Rect::new(560, 0, 8, 27), "r", Tone::Attention));
        // a chip: half a cell at each side, the plate's height; the keys' line the last two pixels inside it
        let bt = target(&l, "bluetooth.name");
        assert_eq!((l.chip(bt), l.line(bt)), (Rect::new(652, 3, 16, 21), Rect::new(652, 22, 16, 2)));
        assert_eq!(
            (l.chip(target(&l, "volume.gauge")), l.chip(target(&l, "menu"))),
            (Rect::new(724, 3, 48, 21), Rect::new(0, 3, 34, 21))
        );
        // a place's chip is its own three cells, and its line as wide
        let three = target(&l, "workspace:3");
        assert_eq!((l.chip(three), l.line(three)), (Rect::new(82, 3, 24, 21), Rect::new(82, 22, 24, 2)));
        assert_eq!(l.plate_line(plate_of(&l)), Rect::new(58, 20, 24, 2), "two pixels of the accent under it");
        // a digit's cell is as tall as the plate
        let levels = levels_of(&mods(SHEET));
        assert_eq!(
            shows(&l, "volume.pct", false, &view(&levels))[0],
            glyph(Rect::new(776, 3, 8, 21), "5", Tone::Text)
        );
        // the run 274, three cells, the status's 45 and the edge's one: 666 fits whole, and 665 gives up the gauge
        assert!(sized(&M8, 666, &five(), None).dropped.is_empty());
        assert_eq!(sized(&M8, 665, &five(), None).dropped, ["volume.gauge"]);
    }

    #[test]
    fn at_a_cell_of_an_odd_number_of_pixels_the_places_are_whole_cells_too() {
        assert_eq!((Metrics::for_text(24.0, 14.4), M15.inset()), (M15, 6));
        let l = sized(&M15, 2000, &five(), None);
        // places of 45, the plate one of them
        assert_eq!(
            (rect_of(&l, "workspace:1"), plate_of(&l), rect_of(&l, "workspace:3")),
            (Rect::new(66, 0, 45, 54), Rect::new(111, 0, 45, 54), Rect::new(156, 0, 45, 54))
        );
        assert_eq!(l.boxed(plate_of(&l)), Rect::new(111, 6, 45, 42));
        // the run is thirty cells, to the pixel, wherever the plate is
        for n in 1..=10 {
            let here = [ws(n, &n.to_string(), "A", true, true, false)];
            let l = sized(&M15, 2000, &here, Some("r"));
            let run: Vec<Rect> = l.targets.iter().filter(|t| t.kind == Kind::Workspace).map(|t| t.rect).collect();
            let want: Vec<Rect> = (0..10).map(|i| Rect::new(66 + i * 45, 0, 45, 54)).collect();
            assert_eq!(run, want, "{n}");
            assert_eq!(l.apps.x, 66 + 30 * 15 + 15, "{n}: the pad's room one cell after the run");
        }
        // the status: whole cells from one cell before the edge
        let at = |id: &str| rect_of(&l, id);
        assert_eq!(
            (at("notifications.name"), at("time.text"), at("wired.name").x),
            (Rect::new(1970, 0, 15, 54), Rect::new(1865, 0, 75, 54), 1310)
        );
        // the time's grip: a tenth of a cell wide, in the middle of the 45 before the time (a pixel left over at its
        // left), 14 from the top and from the bottom
        assert_eq!(l.grips.last().map(|g| g.line), Some(Rect::new(1842, 14, 2, 26)));
        assert_eq!((1842 - (1865 - 45), 1865 - 1844), (22, 21));
        // a chip: 7 at each side, where half a cell is 7 and a pixel is left over; the keys' line a fifth of a
        // cell thick, the last pixels inside the plate's box
        let flag = target(&l, "notifications.name");
        assert_eq!((l.chip(flag), l.line(flag)), (Rect::new(1963, 6, 29, 42), Rect::new(1963, 45, 29, 3)));
        assert_eq!(l.plate_line(plate_of(&l)), Rect::new(111, 42, 45, 3), "three pixels of the accent under it");
        // the chips of two parts a cell apart do not meet, at any size, and a place's chip ends with its cells
        for (m, width) in [(&M8, 1000), (&M, 1200), (&M15, 2000)] {
            let l = sized(m, width, &five(), None);
            let (sign, gauge) = (l.chip(target(&l, "volume.name")), l.chip(target(&l, "volume.gauge")));
            assert!(sign.right() <= gauge.x, "{sign:?} {gauge:?}");
            let place = target(&l, "workspace:3");
            assert_eq!(l.chip(place), l.boxed(place.rect));
        }
    }

    #[test]
    fn at_any_size_and_width_nothing_lies_over_another_and_the_look_keeps_its_shape() {
        let sizes = [
            (8.0, 4.8),
            (9.0, 5.4),
            (10.0, 6.0),
            (11.0, 6.6),
            (12.0, 7.2),
            (13.0, 7.8),
            (14.67, 8.8),
            (16.0, 9.6),
            (17.33, 10.4),
            (18.67, 11.2),
            (24.0, 14.4),
            (32.0, 19.2),
            (40.0, 24.0),
        ];
        for (px, zero) in sizes {
            let m = Metrics::for_text(px, zero);
            let (cell, h, half) = (m.cell, m.height, m.cell / 2);
            for width in (0..=3200).step_by(37).chain([cell * 80, cell * 120]) {
                let l = sized(&m, width, &five(), Some("resize"));
                let mut rects: Vec<Rect> = l.targets.iter().map(|t| t.rect).collect();
                rects.extend(l.fixed.iter().map(|d| match d {
                    Draw::Fill { rect, .. } | Draw::Badge { rect, .. } | Draw::Glyph { rect, .. } | Draw::Icon { rect, .. } => *rect,
                }));
                // a grip's room, its line inside it
                for g in &l.grips {
                    let inside = g.line.x >= g.rect.x && g.line.right() <= g.rect.right();
                    assert!(inside, "{:?} outside {:?} at {px} px, {width}", g.line, g.rect);
                    rects.push(g.rect);
                }
                rects.sort_by_key(|r| r.x);
                for r in &rects {
                    assert!(r.w > 0 && r.h > 0 && r.x >= 0 && r.y >= 0 && r.y + r.h <= h, "{r:?} at {px} px, {width}");
                }
                for pair in rects.windows(2) {
                    assert!(!over(&pair[0], &pair[1]), "{:?} over {:?} at {px} px, {width}", pair[0], pair[1]);
                }
            }
            // on a bar wide enough for all of it: the plate in its place, its box, the grips and the line, by the same rules
            let l = sized(&m, cell * 120, &five(), None);
            assert!(l.dropped.is_empty(), "{px} px");
            let plate = plate_of(&l);
            assert_eq!(
                (
                    plate.x - rect_of(&l, "workspace:1").right(),
                    rect_of(&l, "workspace:3").x - plate.right(),
                    plate.w
                ),
                (0, 0, 3 * cell),
                "{px} px"
            );
            assert_eq!(rect_of(&l, "workspace:10").right() - rect_of(&l, "workspace:1").x, 30 * cell, "{px} px");
            let boxed = l.boxed(plate);
            assert_eq!(
                (boxed.y, boxed.y + boxed.h),
                (m.inset(), h - m.inset()),
                "{px} px: as far from the top as from the bottom"
            );
            assert!((boxed.y * 9 - h).abs() <= 4, "{px} px: a ninth of the height");
            assert_eq!(l.fixed, [], "{px} px");
            let Some(line) = l.grips.last().map(|g| g.line) else {
                panic!("{px} px: no grip")
            };
            let (before, after) = (line.x - rect_of(&l, "keyboard.text").right(), rect_of(&l, "time.text").x - line.right());
            assert!(
                before + line.w + after == 3 * cell && (before - after).abs() <= 1,
                "{px} px: {before} {} {after}",
                line.w
            );
            assert_eq!(line.y, h - line.y - line.h, "{px} px: the grip as far from the top as from the bottom");
            assert!(
                (line.y * 4 - h).abs() <= 2 && line.w >= 1 && (line.w * 10 - cell).abs() <= 5,
                "{px} px: {line:?}"
            );
            let part = target(&l, "bluetooth.name");
            let (chip, under) = (l.chip(part), l.line(part));
            assert_eq!(
                (chip.x, chip.right(), chip.y, chip.h),
                (part.rect.x - half, part.rect.right() + half, boxed.y, boxed.h),
                "{px} px"
            );
            assert_eq!((under.x, under.w, under.y + under.h), (chip.x, chip.w, chip.y + chip.h), "{px} px");
            assert!(under.h >= 1 && (under.h * 5 - cell).abs() <= 2 && under.h < chip.h, "{px} px: {under:?}");
            let on_plate = l.plate_line(plate);
            assert_eq!(
                (on_plate.x, on_plate.w, on_plate.h, on_plate.y + 2 * on_plate.h),
                (boxed.x, boxed.w, under.h, boxed.y + boxed.h),
                "{px} px"
            );
            assert!(on_plate.y > boxed.y, "{px} px: inside the plate");
        }
    }

    #[test]
    fn under_the_pointer_a_part_stands_on_a_lit_chip_in_its_own_tone() {
        use Tone::{Alert, Attention, Dim, Lit, Raised, Text};
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let rest = l.frame(&view(&levels));
        let over = |id: &str| {
            let v = View {
                hover: l.find(id),
                ..view(&levels)
            };
            l.frame(&v)
        };
        // the chip: the part's width and half a cell at each side, the plate's height
        assert_eq!(l.chip(target(&l, "bluetooth.name")), Rect::new(765, 4, 20, 28));
        // a sign: the chip in the lit tone and the glyph in its own, as at rest; drawn last, over what is beside it
        let f = over("bluetooth.name");
        assert_eq!(
            f[f.len() - 2..],
            [fill(Rect::new(765, 4, 20, 28), Lit), glyph(Rect::new(770, 0, 10, 36), "\u{2726}", Text)]
        );
        assert_eq!(f.len(), rest.len() + 4, "three dots, one chip, and each part lights alone");
        // a gauge: its cells keep their tones, the full ones the text's and the light ones dim
        let f = over("volume.gauge");
        assert_eq!(f[f.len() - 6], fill(Rect::new(855, 4, 60, 28), Lit));
        assert_eq!(f[f.len() - 5..], shows(&l, "volume.gauge", false, &view(&levels))[..]);
        assert_eq!(tones(&f[f.len() - 5..]), [Text, Text, Text, Dim, Dim]);
        // a number: as wide as the digits drawn and the percent sign
        let f = over("volume.pct");
        assert_eq!(f[f.len() - 4], fill(Rect::new(915, 4, 40, 28), Lit));
        assert_eq!(tones(&f[f.len() - 3..]), [Text; 3]);
        // a text: the time stays bold on its chip
        let f = over("time.text");
        assert_eq!(f[f.len() - 6], fill(Rect::new(1105, 4, 60, 28), Lit));
        assert!(f[f.len() - 5..].iter().all(|d| matches!(d, Draw::Glyph { tone: Text, bold: true, .. })));
        // a place: its chip is its own three cells in the plate's box, and no wider; a workspace's glyphs as at rest
        let f = over("workspace:7");
        assert_eq!(f[f.len() - 4], fill(Rect::new(224, 4, 30, 28), Lit));
        assert_eq!(f[f.len() - 3..], shows(&l, "workspace:7", false, &view(&levels))[..]);
        assert_eq!(tones(&f[f.len() - 3..]), [Text; 3]);
        // an empty place is dim: on its chip the dim tone is raised halfway to the text's
        let f = over("workspace:5");
        assert_eq!(f[f.len() - 4], fill(Rect::new(164, 4, 30, 28), Lit));
        assert_eq!(f[f.len() - 3..], [0, 1, 2].map(|i| pair(Rect::new(164 + i * 10, 0, 10, 36), LIGHT, Raised)));
        // the chips of the places beside the plate end where its box begins and begin where it ends
        assert_eq!((l.chip(target(&l, "workspace:1")).right(), l.chip(target(&l, "workspace:3")).x), (74, 104));
        // the plate does not change
        assert_eq!(over("workspace:2"), rest);
        // the menu: a chip in the lit tone behind its mark, in the text's tone
        let f = over("menu");
        assert_eq!(
            f[f.len() - 2..],
            [
                fill(Rect::new(0, 4, 44, 28), Lit),
                Draw::Icon {
                    rect: Rect::new(10, 6, 24, 24),
                    name: "menu".into(),
                    tone: Text,
                },
            ]
        );
        // a sign keeps its tone on its chip whatever it is: red for what is wrong, the attention color for what asks;
        // a dim one, muted, off or missing, is raised
        for (state, tone) in [
            ("ok", Text),
            ("wrong", Alert),
            ("records", Alert),
            ("asks", Attention),
            ("muted", Raised),
            ("off", Raised),
            ("missing", Raised),
        ] {
            let (l, levels) = in_state(state);
            let v = View {
                hover: l.find("volume.name"),
                ..view(&levels)
            };
            let f = l.frame(&v);
            assert_eq!(
                f[f.len() - 2..],
                [fill(Rect::new(1045, 4, 20, 28), Lit), glyph(Rect::new(1050, 0, 10, 36), "\u{25c0}", tone)],
                "{state}"
            );
        }
        // off: the number and the text are dim, and raised on their chips; the gauge's cells keep the dim tone
        let (off, off_levels) = in_state("off");
        let on = |id: &str| {
            let v = View {
                hover: off.find(id),
                ..view(&off_levels)
            };
            tones(&off.frame(&v))
        };
        assert_eq!(on("volume.pct")[on("volume.pct").len() - 4..], [Lit, Raised, Raised, Raised]);
        assert_eq!(on("volume.text")[on("volume.text").len() - 3..], [Lit, Raised, Raised]);
        assert_eq!(on("volume.gauge")[on("volume.gauge").len() - 6..], [Lit, Dim, Dim, Dim, Dim, Dim]);
        // an urgent workspace keeps the attention color on its chip, and the three dots, dim, are raised
        let mut all = five();
        all[4].urgent = true;
        let l = lay(1200, &[], &all);
        let v = View {
            hover: l.find("workspace:7"),
            ..view(&levels)
        };
        let f = l.frame(&v);
        assert_eq!(tones(&f[f.len() - 4..]), [Lit, Attention, Attention, Attention]);
        let l = sheet(570);
        let v = View {
            hover: l.find(MORE),
            ..view(&levels)
        };
        let f = l.frame(&v);
        assert_eq!(
            f[f.len() - 2..],
            [fill(Rect::new(435, 4, 20, 28), Lit), glyph(Rect::new(440, 0, 10, 36), ELLIPSIS, Text)]
        );
        // nothing is drawn in the ground's color on a chip, and the lit and the raised tones are a chip's alone
        let l = sheet(1200);
        assert!(!tones(&rest).iter().any(|t| matches!(t, Lit | Raised)));
        for i in 0..l.targets.len() {
            let v = View {
                hover: Some(i),
                ..view(&levels)
            };
            let f = l.frame(&v);
            let plate = matches!(l.targets[i].what, What::Plate(_));
            assert_eq!(tones(&f).iter().filter(|t| **t == Lit).count(), usize::from(!plate), "{}", l.targets[i].id);
            assert_eq!(tones(&f).iter().filter(|t| **t == Tone::Ground).count(), 1, "the plate's digits alone");
        }
        // no pointer, or one past the last target: no chip
        let v = View {
            hover: Some(999),
            ..view(&levels)
        };
        assert_eq!(sheet(1200).frame(&v), rest);
    }

    #[test]
    fn the_keys_line_is_two_pixels_of_accent_at_the_plates_foot() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        // the last two pixels inside the plate's box, as wide as the chip: the part and half a cell at each side,
        // a place's own three cells
        assert_eq!(l.line(target(&l, "bluetooth.name")), Rect::new(765, 30, 20, 2));
        let rest = l.frame(&view(&levels));
        for (id, line) in [
            ("bluetooth.name", Rect::new(765, 30, 20, 2)),
            ("volume.name", Rect::new(835, 30, 20, 2)),
            ("volume.gauge", Rect::new(855, 30, 60, 2)),
            ("volume.pct", Rect::new(915, 30, 40, 2)),
            ("time.text", Rect::new(1105, 30, 60, 2)),
            ("workspace:7", Rect::new(224, 30, 30, 2)),
            ("workspace:5", Rect::new(164, 30, 30, 2)),
            ("menu", Rect::new(0, 30, 44, 2)),
        ] {
            let v = View {
                focus: l.find(id),
                ..view(&levels)
            };
            let f = l.frame(&v);
            // over everything, and nothing else changes but the grip of the part's group, the accent
            assert_eq!(f.last(), Some(&fill(line, Tone::Accent)), "{id}");
            assert!(f[..f.len() - 1].ends_with(&rest));
        }
        // the keys on the gauge, the pointer on its number: the chip, then the line
        let v = View {
            focus: l.find("volume.gauge"),
            hover: l.find("volume.pct"),
            ..view(&levels)
        };
        let f = l.frame(&v);
        assert_eq!(f.last(), Some(&fill(Rect::new(855, 30, 60, 2), Tone::Accent)));
        assert!(f.contains(&fill(Rect::new(915, 4, 40, 28), Tone::Lit)));
        // the accent is on the sound's grip, the plate and the line, and nowhere else
        let accents: Vec<&Draw> = f.iter().filter(|d| tones(std::slice::from_ref(d)) == [Tone::Accent]).collect();
        assert_eq!(
            accents,
            [
                &fill(Rect::new(824, 11, 2, 2), Tone::Accent),
                &fill(Rect::new(824, 17, 2, 2), Tone::Accent),
                &fill(Rect::new(824, 23, 2, 2), Tone::Accent),
                &fill(Rect::new(74, 4, 30, 28), Tone::Accent),
                &fill(Rect::new(855, 30, 60, 2), Tone::Accent)
            ]
        );
    }

    #[test]
    fn on_the_plate_the_keys_line_is_the_grounds_color() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let rest = l.frame(&view(&levels));
        // the accent on the accent could not be seen: two pixels as wide as the plate, in the ground's color, raised
        // by their own thickness so that two pixels of the accent show under them
        let line = l.plate_line(Rect::new(74, 0, 30, 36));
        assert_eq!(line, Rect::new(74, 28, 30, 2));
        assert_eq!(
            (line.y + line.h, l.boxed(Rect::new(74, 0, 30, 36)).y + 28),
            (30, 32),
            "the plate's foot is two pixels lower"
        );
        // every other part's line stays at the plate's foot, two pixels lower
        assert_eq!(l.line(target(&l, "workspace:3")).y, 30);
        let v = View {
            focus: l.find("workspace:2"),
            ..view(&levels)
        };
        let f = l.frame(&v);
        assert_eq!((f.last(), &f[..f.len() - 1]), (Some(&fill(Rect::new(74, 28, 30, 2), Tone::Ground)), &rest[..]));
        // it lies inside the plate's fill, which is drawn before it, and the plate's own accent is the only one
        let plate = fill(Rect::new(74, 4, 30, 28), Tone::Accent);
        assert!(f.iter().position(|d| *d == plate).unwrap() < f.len() - 1);
        assert_eq!(f.iter().filter(|d| tones(std::slice::from_ref(*d)) == [Tone::Accent]).count(), 1);
        // the plate wherever it is, and on a workspace past the tenth
        let all = [ws(123, "123", "A", true, true, false)];
        let l = lay(1200, &[], &all);
        let v = View {
            focus: l.find("workspace:123"),
            ..view(&levels)
        };
        assert_eq!(l.frame(&v).last(), Some(&fill(Rect::new(344, 28, 30, 2), Tone::Ground)));
        // every other target keeps the accent: no other line is the ground's color
        let l = sheet(1200);
        for i in (0..l.targets.len()).filter(|i| l.targets[*i].id != "workspace:2") {
            let v = View {
                focus: Some(i),
                ..view(&levels)
            };
            assert!(matches!(l.frame(&v).last(), Some(Draw::Fill { tone: Tone::Accent, .. })), "{}", l.targets[i].id);
        }
    }

    #[test]
    fn with_an_ink_the_plates_digits_and_its_keys_line_are_the_ink() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let inked = View { ink: true, ..view(&levels) };
        // the digits on the plate: the ink when the look says one, the ground's color when it says none
        let digits = |tone: Tone| Draw::Glyph {
            rect: Rect::new(74, 0, 30, 36),
            text: "02".into(),
            tone,
            bold: true,
            fit: false,
            shift: 0.0,
        };
        let plate = fill(Rect::new(74, 4, 30, 28), Tone::Accent);
        assert_eq!(shows(&l, "workspace:2", false, &inked), [plate.clone(), digits(Tone::Ink)]);
        assert_eq!(shows(&l, "workspace:2", false, &view(&levels)), [plate, digits(Tone::Ground)]);
        // the keys' line on the plate too, where it was
        let keyed = |ink: bool| {
            l.frame(&View {
                focus: l.find("workspace:2"),
                ink,
                ..view(&levels)
            })
        };
        assert_eq!(keyed(true).last(), Some(&fill(Rect::new(74, 28, 30, 2), Tone::Ink)));
        assert_eq!(keyed(false).last(), Some(&fill(Rect::new(74, 28, 30, 2), Tone::Ground)));
        // those two alone: with an ink nothing is drawn in the ground's color, without one nothing in the ink,
        // and no other tone changes
        let (with, without) = (tones(&keyed(true)), tones(&keyed(false)));
        assert_eq!(with.iter().filter(|t| **t == Tone::Ink).count(), 2);
        assert!(!with.contains(&Tone::Ground) && !without.contains(&Tone::Ink));
        let grounded: Vec<Tone> = with.iter().map(|t| if *t == Tone::Ink { Tone::Ground } else { *t }).collect();
        assert_eq!(grounded, without);
        // any other part's line is the accent, with an ink too
        let v = View {
            focus: l.find("workspace:3"),
            ..inked
        };
        assert_eq!(l.frame(&v).last(), Some(&fill(Rect::new(104, 30, 30, 2), Tone::Accent)));
    }

    #[test]
    fn short_of_width_the_gauges_go_then_the_numbers_then_whole_modules() {
        // the run ends at 344, three cells of room, the status's 450 and the edge's 10: 834 fits whole
        assert!(sheet(834).dropped.is_empty());
        // one pixel less: every pinned control gives up its gauge, and nothing else
        let l = sheet(833);
        assert_eq!(l.dropped, ["volume.gauge"]);
        assert_eq!((l.find("volume.gauge"), l.find(MORE)), (None, None));
        assert_eq!(
            (rect_of(&l, "volume.name").right() + 10, rect_of(&l, "volume.pct").x),
            (553, 553),
            "the number a cell after the sign"
        );
        assert_eq!(
            (rect_of(&l, "volume.pct").right(), rect_of(&l, "microphone.name").x),
            (583, 603),
            "two cells to the next module"
        );
        assert_eq!(sheet(774).dropped, ["volume.gauge"]);
        // then its number: the sign alone stays
        let l = sheet(773);
        assert_eq!(l.dropped, ["volume.gauge", "volume.pct"]);
        assert_eq!(
            (l.find("volume.pct"), rect_of(&l, "volume.name").right(), rect_of(&l, "microphone.name").x),
            (None, 523, 543)
        );
        assert_eq!(sheet(734).dropped, ["volume.gauge", "volume.pct"]);
        // then modules, from the left: the dots' cell and its gap take the room of the first, so the second goes with it
        let l = sheet(733);
        assert_eq!(l.dropped, ["volume.gauge", "volume.pct", "wired", "bluetooth"]);
        assert_eq!(status_ids(&l)[0], "wifi.name");
        assert_eq!(sheet(714).dropped.len(), 4);
        assert_eq!(sheet(713).dropped[4..], ["wifi"]);
        assert_eq!(sheet(673).dropped[4..], ["wifi", "volume"]);
        assert_eq!(sheet(643).dropped[4..], ["wifi", "volume", "microphone"]);
        assert_eq!(sheet(603).dropped[4..], ["wifi", "volume", "microphone", "brightness"]);
        // the time's group stays, and the run: nothing of either is ever named
        let l = sheet(573);
        assert_eq!(
            l.dropped,
            [
                "volume.gauge",
                "volume.pct",
                "wired",
                "bluetooth",
                "wifi",
                "volume",
                "microphone",
                "brightness",
                "keyboard"
            ]
        );
        assert_eq!(status_ids(&l), ["more", "time.text", "notifications.name"]);
        assert_eq!(sheet(504).targets, {
            let mut same = l.targets.clone();
            for t in same.iter_mut().filter(|t| t.kind == Kind::Open) {
                t.rect.x -= 573 - 504;
            }
            same
        });
        // a bar with no room even for the time shows the mark and the run alone, and its state says the time's
        // group is off it too: left out, a reader of the state took the clock as on the bar
        let l = sheet(503);
        assert_eq!(status_ids(&l), [MORE]);
        assert_eq!(l.dropped[9..], ["time", "notifications"]);
        assert_eq!(l.targets.len(), 12);
        assert!(l.fixed.is_empty());
        // every pinned control gives up its gauge at once, in the line's order, and then every number
        let two = mods(&SHEET.replace(r#""level":40,"set":true,"pinned":false"#, r#""level":40,"set":true,"pinned":true"#));
        // the microphone's gauge and number are 10 cells more: 934 fits whole
        assert!(lay(934, &two, &five()).dropped.is_empty());
        assert_eq!(lay(933, &two, &five()).dropped, ["volume.gauge", "microphone.gauge"]);
        assert!(lay(814, &two, &five()).dropped.len() == 2);
        assert_eq!(
            lay(813, &two, &five()).dropped,
            ["volume.gauge", "microphone.gauge", "volume.pct", "microphone.pct"]
        );
    }

    #[test]
    fn active_warnings_survive_displacement() {
        let modules = mods(
            r#"[{"name":"microphone","group":"sound","sign":"\u25cf","state":"records"},{"name":"battery","group":"time","sign":"!","state":"wrong","text":"10%","cells":4},{"name":"time","group":"time","text":"13:29","cells":5}]"#,
        );
        let l = lay(480, &modules, &five());
        assert_eq!(status_ids(&l), ["microphone.name", "more", "battery.name"]);
        assert_eq!(l.dropped, ["time"]);
    }

    #[test]
    fn more_ends_the_movable_groups_and_has_its_own_action() {
        let l = sheet(733);
        let i = l.find(MORE).unwrap();
        assert_eq!(l.targets[i + 1].id, "time.text");
        let r = l.targets[i].rect;
        let c = send(l.press(r.x as f64, 5., 1, &Levels::default()).act);
        assert_eq!(c.name, MORE);
        // a number or a gauge given up is no module left out: no dots
        assert_eq!(sheet(773).find(MORE), None);
    }

    #[test]
    fn the_overflow_order_names_what_leaves_last_and_the_rest_leave_first() {
        let prefs = Prefs::new("keyboard  volume time", 0, "").with_workspaces("10");
        let at = |width: i32| lay_with(width, Status::Ok, &mods(SHEET), &five(), &prefs).dropped;
        // lan, bt, wifi, mic and light are not named: they leave first, from the left
        assert_eq!(at(673)[2..], ["wired", "bluetooth", "wifi", "microphone"]);
        assert_eq!(at(643)[2..], ["wired", "bluetooth", "wifi", "microphone", "brightness"]);
        // then the named ones in BAR_OVERFLOW's order; the clock stays though it is named
        assert_eq!(at(613)[2..], ["wired", "bluetooth", "wifi", "microphone", "brightness", "keyboard"]);
        assert_eq!(at(543)[2..], ["wired", "bluetooth", "wifi", "microphone", "brightness", "keyboard", "volume"]);
        assert_eq!(at(504).len(), 9);
        let l = lay_with(504, Status::Ok, &mods(SHEET), &five(), &prefs);
        assert_eq!(status_ids(&l), ["more", "time.text", "notifications.name"]);
        // a module of the time's group leaves where it is named, the keyboard beside the clock: unnamed it stays
        let end = SHEET.replace(r#""name":"keyboard","group":"seat""#, r#""name":"keyboard","group":"time""#);
        let named = |overflow: &str, width: i32| {
            let prefs = Prefs::new(overflow, 0, "").with_workspaces("10");
            lay_with(width, Status::Ok, &mods(&end), &five(), &prefs).dropped
        };
        assert!(named("keyboard", 563).contains(&"keyboard".to_string()));
        assert!(!named("", 564).contains(&"keyboard".to_string()));
        assert_eq!(Prefs::new("", 0, "").with_workspaces("10").overflow, Vec::<String>::new());
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn compact_tray_keeps_both_warnings_and_more_in_minimum_space() {
        let modules = mods(
            r#"[{"name":"volume","group":"sound","sign":"o"},{"name":"microphone","group":"sound","sign":"*","state":"records"},{"name":"battery","group":"time","sign":"!","state":"wrong"},{"name":"time","group":"time","text":"13:29","cells":20}]"#,
        );
        for (edge, width) in [(Edge::Top, 296), (Edge::Bottom, 336), (Edge::Left, 220), (Edge::Right, 220)] {
            let scene = Scene {
                output: "A",
                width,
                edge,
                status: Status::Ok,
                modules: &modules,
                levels: &levels_of(&modules),
                workspaces: &five(),
                mode: None,
                rest: "",
                home_minimized: false,
            };
            let l = beside_tray(&scene, &ten(), &M);
            assert!(l.targets.iter().any(|t| t.visible));
            assert_eq!(status_ids(&l), ["microphone.name", "more", "battery.name"]);
            for t in &l.targets {
                assert!(!l
                    .targets
                    .iter()
                    .any(|other| t.id != other.id && t.rect.contains(other.rect.x as f64, other.rect.y as f64)));
            }
        }
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn both_tray_buttons_hold_their_place_until_release() {
        let mut layout = lay_with(1200, Status::Ok, &mods(SHEET), &five(), &Prefs::new("", 96, "A"));
        for id in ["tray-1", "tray"] {
            layout.targets.push(Target::tray(id, "App", "", Rect::new(1104, 0, 44, 36)));
            assert!(layout.waits(layout.find(id).unwrap()));
        }
    }

    #[test]
    fn the_trays_room_is_kept_clear_at_the_right_end() {
        let prefs = Prefs::new("", 96, "").with_workspaces("10");
        let l = lay_with(1200, Status::Ok, &mods(SHEET), &five(), &prefs);
        assert_eq!(rect_of(&l, "notifications.name").right(), 1094);
        assert_eq!(rect_of(&l, "menu").x, 0);
        // on the named output alone
        assert_eq!(
            (
                Prefs::new("", 96, "A").with_workspaces("10").tray_on("A"),
                Prefs::new("", 96, "B").with_workspaces("10").tray_on("A")
            ),
            (96, 0)
        );
        let other = lay_with(1200, Status::Ok, &mods(SHEET), &five(), &Prefs::new("", 96, "B").with_workspaces("10"));
        assert_eq!(rect_of(&other, "notifications.name").right(), 1190);
        // the room counts against the width: what fits at 834 does not with 96 px less
        assert_eq!(lay_with(834, Status::Ok, &mods(SHEET), &five(), &prefs).dropped, ["volume.gauge", "volume.pct"]);
        assert_eq!(Prefs::new("", -5, "").with_workspaces("10").tray_width, 0);
        // a tray wider than the bar leaves the mark and the run
        let l = lay_with(400, Status::Ok, &mods(SHEET), &five(), &Prefs::new("", 5000, "").with_workspaces("10"));
        assert_eq!(l.targets.len(), 11);
    }

    #[test]
    fn the_top_and_the_bottom_lay_out_the_same() {
        let on = |edge: Edge| {
            lay_on(
                "A",
                800,
                edge,
                Status::Ok,
                &mods(SHEET),
                &levels_of(&mods(SHEET)),
                &five(),
                Some("resize"),
                &ten(),
            )
        };
        let (top, bottom) = (on(Edge::Top), on(Edge::Bottom));
        assert_eq!((top.edge, bottom.edge), (Edge::Top, Edge::Bottom));
        assert_eq!((&top.targets, &top.fixed, &top.dropped), (&bottom.targets, &bottom.fixed, &bottom.dropped));
        // the chip and the keys' line stand in the plate's box at either edge
        let part = target(&top, "time.text");
        assert_eq!((top.chip(part), top.line(part)), (bottom.chip(part), bottom.line(part)));
        assert_eq!(Edge::parse(Some("bottom")), Edge::Bottom);
        assert_eq!(Edge::parse(Some(" top ")), Edge::Top);
        assert_eq!(Edge::parse(Some("left")), Edge::Left);
        assert_eq!(Edge::parse(Some("right")), Edge::Right);
        assert_eq!(Edge::parse(Some("invalid")), Edge::Top);
        assert_eq!(Edge::parse(None), Edge::Top);
    }

    #[test]
    fn upright_rails_keep_the_same_order_and_actions() {
        let modules = mods(SHEET);
        let levels = levels_of(&modules);
        for length in [400, 620, 760, 1200, 1800] {
            let on = |edge| lay_on("A", length, edge, Status::Ok, &modules, &levels, &five(), None, &Prefs::default());
            let l = on(Edge::Left);
            assert_eq!(l.targets, on(Edge::Right).targets);
            assert_eq!((l.width, l.height), (60, length));
            assert!(l.targets.windows(2).all(|p| p[0].rect.y + p[0].rect.h <= p[1].rect.y));
            for (i, t) in l.targets.iter().enumerate() {
                let r = t.rect;
                assert!(r.w >= 44 && r.h >= 44 && r.y >= 0 && r.y + r.h <= length);
                assert_eq!(l.hit(20., (r.y + 20) as f64), Some(i));
                assert_eq!(l.key(i, Key::Down, &levels), KeyAct::Focus((i + 1) % l.targets.len()));
            }
            assert!(l.apps.y + l.apps.h <= length);
            assert!(l.find("time.text").is_some() || l.find(MORE).is_some());
        }
    }

    #[test]
    fn the_pointer_hits_parts_and_the_cell_beside_a_modules_part_and_misses_the_rest() {
        let l = sheet(1200);
        let id = |x: f64, y: f64| l.hit(x, y).map(|i| l.targets[i].id.as_str());
        assert_eq!(id(9.9, 10.0), Some("menu"), "the left edge");
        assert_eq!(id(10.0, 0.0), Some("menu"));
        assert_eq!(id(33.9, 35.9), Some("menu"));
        assert_eq!(id(34.0, 10.0), Some("menu"), "the cell after the mark");
        assert_eq!(id(44.0, 10.0), Some("workspace:1"));
        assert_eq!(id(104.0, 0.0), Some("workspace:3"), "the bar's first row of pixels");
        assert_eq!((id(133.9, 10.0), id(134.0, 10.0)), (Some("workspace:3"), Some("workspace:4")), "places touch");
        assert_eq!(id(344.0, 10.0), None, "the free room");
        assert_eq!(id(500.0, 10.0), None, "the bar's own ground, far from any part");
        assert_eq!(
            (id(729.0, 10.0), id(730.0, 10.0)),
            (None, Some("wired.name")),
            "one cell before the status's first part"
        );
        assert_eq!(
            (id(850.0, 10.0), id(859.0, 10.0)),
            (Some("volume.name"), Some("volume.name")),
            "the cell between a sign and its gauge is the sign's: a gauge reaches no farther than it stands"
        );
        assert_eq!(id(860.0, 10.0), Some("volume.gauge"));
        assert_eq!(
            (id(909.0, 10.0), id(910.0, 10.0)),
            (Some("volume.gauge"), Some("volume.pct")),
            "the cell after the gauge is the number's, whose digits start a cell on"
        );
        assert_eq!(id(920.0, 10.0), Some("volume.pct"));
        assert_eq!(
            (id(950.0, 10.0), id(969.0, 10.0)),
            (Some("volume.pct"), Some("microphone.name")),
            "the two cells between modules"
        );
        assert_eq!(id(825.0, 10.0), None, "the grip in the middle of the three cells between groups");
        assert_eq!(id(1189.9, 10.0), Some("notifications.name"));
        assert_eq!(id(1190.0, 10.0), Some("notifications.name"), "the right edge's one cell");
        // the tray's room past that cell is no part's
        let tray = lay_with(1200, Status::Ok, &mods(SHEET), &five(), &Prefs::new("", 96, "").with_workspaces("10"));
        assert_eq!(
            (tray.hit(1103.0, 10.0), tray.hit(1104.0, 10.0)),
            (tray.find("notifications.name"), None),
            "the right end"
        );
        assert_eq!(id(850.0, 36.0), None, "under the bar");
        assert_eq!(id(850.0, -0.1), None, "over the bar");
    }

    #[test]
    fn a_part_reaches_one_cell_into_the_room_beside_it_and_the_nearer_part_has_the_pointer() {
        assert_eq!(REACH_CELLS, 1);
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let id = |x: i32, y: f64| l.hit(x as f64, y).map(|i| l.targets[i].id.as_str());
        // two modules of a group stand two cells apart, the speaker's number to 950 and the microphone from 970:
        // every pixel between them is the nearer part's, a cell each, and none is no part's
        for x in 950..970 {
            assert_eq!(id(x, 10.0), Some(if x < 960 { "volume.pct" } else { "microphone.name" }), "at {x}");
        }
        // the one cell between a module's parts, the speaker's sign to 850 and its gauge from 860: the sign's, whole,
        // for a gauge reaches no farther than it stands; after the gauge, to 910, the number from 920: the cell
        // between is the number's
        for x in 850..860 {
            assert_eq!(id(x, 10.0), Some("volume.name"), "at {x}");
        }
        for x in 910..920 {
            assert_eq!(id(x, 10.0), Some("volume.pct"), "at {x}");
        }
        // between two pixels as on them
        assert_eq!(
            (l.hit(959.5, 10.0), l.hit(959.99, 10.0), l.hit(1199.5, 10.0)),
            (l.find("volume.pct"), l.find("volume.pct"), l.find("notifications.name"))
        );
        // three cells between groups, wifi to 810 and the speaker from 840: the cell beside each is its own, and the
        // grip's cell in the middle is no part's
        for x in 810..840 {
            let want = if x < 820 {
                Some("wifi.name")
            } else if x < 830 {
                None
            } else {
                Some("volume.name")
            };
            assert_eq!(id(x, 10.0), want, "at {x}");
            assert_eq!(l.grip_at(x as f64, 10.0).is_some(), want.is_none(), "at {x}");
        }
        // the status's ends: one cell before its first part and no more, and the edge's cell after its last
        assert_eq!((id(729, 10.0), id(730, 10.0), id(739, 10.0)), (None, Some("wired.name"), Some("wired.name")));
        assert_eq!((id(1190, 10.0), id(1199, 10.0)), (Some("notifications.name"), Some("notifications.name")));
        // along the bar alone: over it and under it nothing is hit
        assert_eq!((id(825, -1.0), id(825, 36.0), id(935, 36.0)), (None, None, None));
        // the mark and a place reach no farther than they stand
        assert_eq!(
            (id(9, 10.0), id(34, 10.0), id(43, 10.0), id(344, 10.0)),
            (Some("menu"), Some("menu"), Some("menu"), None)
        );
        // what is hit there is the part: the wheel beside the speaker's sign is its step, and a click beside its
        // number goes out under the number's word
        assert_eq!(l.press(852.0, 20.0, 4, &levels).set, Some(("volume".into(), 60)));
        let c = send(l.press(955.0, 20.0, 1, &levels).act);
        assert_eq!((c.name.as_str(), c.instance.as_str(), c.width), ("volume", "pct", 30));
        // at a cell of 15 px the sign ends at 1475 and the gauge starts at 1490: the cell between them is the sign's
        let odd = sized(&M15, 2000, &five(), None);
        assert_eq!((rect_of(&odd, "volume.name").right(), rect_of(&odd, "volume.gauge").x), (1475, 1490));
        for x in 1475..1490 {
            assert_eq!(odd.hit(x as f64, 20.0), odd.find("volume.name"), "at {x}");
        }
        // and two cells apart there, the number to 1625 and the microphone from 1655: fifteen pixels each
        for x in 1625..1655 {
            let want = if x < 1640 { "volume.pct" } else { "microphone.name" };
            assert_eq!(odd.hit(x as f64, 20.0), odd.find(want), "at {x}");
        }
    }

    #[test]
    fn a_click_is_sent_as_swaybar_writes_it_with_the_module_and_the_part() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let c = send(l.press(882.6, 9.2, 1, &levels).act);
        // swaybar's keys, then the output whose bar it is
        assert_eq!(
            c.json(),
            r#"{"name":"volume","instance":"gauge","button":1,"x":882,"y":9,"relative_x":22,"relative_y":9,"width":50,"height":36,"output":"A"}"#
        );
        // each part under its word: the sign is name, then gauge, pct and text
        let part = |x: f64| {
            let c = send(l.press(x, 20.0, 1, &levels).act);
            (c.name, c.instance, c.relative_x, c.width)
        };
        assert_eq!(part(845.0), ("volume".into(), "name".into(), 5, 10));
        assert_eq!(part(925.0), ("volume".into(), "pct".into(), 5, 30));
        assert_eq!(part(1065.0), ("keyboard".into(), "text".into(), 5, 20));
        assert_eq!(part(1045.0), ("keyboard".into(), "name".into(), 5, 10));
        assert_eq!(part(1120.0), ("time".into(), "text".into(), 10, 50));
        assert_eq!(part(1185.0), ("notifications".into(), "name".into(), 5, 10));
        // every button goes to spark-shell, the wheel too
        for button in [2, 3, 4, 5] {
            assert_eq!(send(l.press(1120.0, 20.0, button, &levels).act).button, button);
        }
        assert_eq!(
            l.press(825.0, 20.0, 1, &levels),
            Press::default(),
            "the grip in the middle of a gap between groups"
        );
        // the stream: the bracket before the first click, a comma before the others
        assert_eq!(click_line(&c, true), format!("[\n{}\n", c.json()));
        assert_eq!(click_line(&c, false), format!(",{}\n", c.json()));
        // a name is written as JSON writes it
        let odd = Click { name: "a\"b".into(), ..c };
        assert!(odd.json().starts_with(r#"{"name":"a\"b","instance":"gauge""#));
    }

    #[test]
    fn the_wheel_on_any_part_of_a_level_that_can_be_set_changes_it_at_once() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let wheel = |x: f64, button: u32| l.press(x, 20.0, button, &levels);
        // the speaker at 55: five a step on its sign, its gauge and its number, and the click still goes out
        for (x, part) in [(845.0, "name"), (880.0, "gauge"), (930.0, "pct")] {
            let up = wheel(x, 4);
            assert_eq!(up.set, Some(("volume".into(), 60)), "{part}");
            let c = send(up.act);
            assert_eq!((c.name.as_str(), c.instance.as_str(), c.button), ("volume", part, 4));
            assert_eq!(wheel(x, 5).set, Some(("volume".into(), 50)), "{part}");
        }
        // a level that is not pinned is set by its sign: the microphone at 40
        assert_eq!(wheel(975.0, 4).set, Some(("microphone".into(), 45)));
        assert_eq!(wheel(1015.0, 5).set, Some(("brightness".into(), 75)));
        // a reading (wifi) and a module with no level are sent the wheel and nothing is set
        for x in [805.0, 1045.0, 1120.0, 20.0] {
            assert_eq!((wheel(x, 4).set, wheel(x, 5).set), (None, None), "at {x}");
            assert_eq!(send(wheel(x, 4).act).button, 4);
        }
        // no other button sets a level from a sign or a number
        for button in [1, 2, 3] {
            assert_eq!((wheel(845.0, button).set, wheel(930.0, button).set), (None, None));
        }
        // the ends hold
        let mut full = levels.clone();
        full.set("volume", 100, 0);
        assert_eq!(l.press(845.0, 20.0, 4, &full).set, Some(("volume".into(), 100)));
        full.set("volume", 2, 0);
        assert_eq!(l.press(845.0, 20.0, 5, &full).set, Some(("volume".into(), 0)));
        // the step is from the level drawn, not the one the line said
        full.set("volume", 70, 0);
        assert_eq!(l.press(845.0, 20.0, 4, &full).set, Some(("volume".into(), 75)));
    }

    #[test]
    fn a_click_on_a_gauge_sets_the_level_the_shell_sets_for_that_place() {
        // spark-shell's own reckoning (src/bar.sh, bar_click): whole numbers, each division dropping its remainder
        let shell = |x: i32, w: i32| {
            let hundredths = x * 100 / w;
            let fives = (hundredths + 2) / 5;
            (fives * 5).clamp(0, 100)
        };
        // a gauge of five cells at cells of 7, 8, 9, 10, 16 and 20 px: every place along each
        for w in [35, 40, 45, 50, 80, 100] {
            let all: Vec<i32> = (0..=w).map(|x| level_at(x, w).unwrap()).collect();
            for (x, level) in all.iter().enumerate() {
                assert_eq!(*level, shell(x as i32, w), "{x} of {w}");
                assert!(level % 5 == 0 && (0..=100).contains(level), "{x} of {w}: {level}");
            }
            assert_eq!((all[0], all[w as usize]), (0, 100), "the ends of {w}");
            assert!(
                all.windows(2).all(|p| p[0] <= p[1] && p[1] - p[0] <= 5),
                "{w}: never back, never past a step: {all:?}"
            );
        }
        // worked by hand, at each width
        let at = |w: i32, xs: &[i32]| xs.iter().map(|x| level_at(*x, w).unwrap()).collect::<Vec<_>>();
        assert_eq!(at(35, &[1, 2, 17, 18, 19, 34]), [0, 5, 50, 50, 55, 95]);
        assert_eq!(at(40, &[1, 2, 20, 39]), [0, 5, 50, 95]);
        assert_eq!(at(45, &[1, 2, 22, 23, 24, 44]), [0, 5, 50, 50, 55, 95]);
        assert_eq!(
            at(50, &[0, 1, 2, 3, 11, 12, 13, 25, 37, 38, 47, 48, 49, 50]),
            [0, 0, 5, 5, 20, 25, 25, 50, 75, 75, 95, 95, 100, 100]
        );
        assert_eq!(at(80, &[1, 2, 3, 40, 78, 79]), [0, 0, 5, 50, 95, 100]);
        assert_eq!(at(100, &[2, 3, 50, 97, 98]), [0, 5, 50, 95, 100]);
        // past its ends it is kept within them; a gauge of no width sets nothing, as the shell sets nothing from one
        assert_eq!((level_at(-9, 50), level_at(900, 50), level_at(i32::MAX, 50)), (Some(0), Some(100), Some(100)));
        assert_eq!((level_at(3, 0), level_at(3, -5)), (None, None));
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        // the gauge stands from 860 to 910
        let p = l.press(885.5, 20.0, 1, &levels);
        assert_eq!(p.set, Some(("volume".into(), 50)));
        let c = send(p.act);
        assert_eq!((c.instance.as_str(), c.button, c.relative_x, c.width), ("gauge", 1, 25, 50));
        assert_eq!(l.press(860.0, 20.0, 1, &levels).set, Some(("volume".into(), 0)));
        assert_eq!(l.press(909.0, 20.0, 1, &levels).set, Some(("volume".into(), 100)));
        // the other buttons on it set nothing but the wheel's step
        assert_eq!((l.press(885.0, 20.0, 2, &levels).set, l.press(885.0, 20.0, 3, &levels).set), (None, None));
        // a reading's gauge is sent the click and sets nothing
        let m = mods(r#"[{"name":"wifi","group":"connections","sign":"\u25e0","level":70,"set":false,"pinned":true}]"#);
        let l = lay(1200, &m, &[]);
        let p = l.press(rect_of(&l, "wifi.gauge").x as f64 + 10.0, 20.0, 1, &levels_of(&m));
        assert_eq!((send(p.act).instance.as_str(), p.set), ("gauge", None));
    }

    #[test]
    fn the_hands_change_is_drawn_at_once_and_the_next_line_is_the_truth() {
        let m = mods(SHEET);
        let mut levels = levels_of(&m);
        let l = lay_on("A", 1200, Edge::Top, Status::Ok, &m, &levels, &five(), None, &ten());
        assert_eq!(
            (levels.level("volume"), levels.level("microphone"), levels.level("keyboard")),
            (Some(55), Some(40), None)
        );
        // a wheel step: the level drawn changes before the status says a word
        let (name, level) = l.press(880.0, 20.0, 4, &levels).set.unwrap();
        assert!(levels.set(&name, level, 1000));
        assert_eq!(levels.level("volume"), Some(60));
        let l = lay_on("A", 1200, Edge::Top, Status::Ok, &m, &levels, &five(), None, &ten());
        assert_eq!(
            target(&l, "volume.pct").what,
            What::Number {
                module: "volume".into(),
                level: 60,
                x: 920,
                unit: vec!["%".into()]
            },
            "the line still says 55"
        );
        assert_eq!(levels.flow("volume", 1000), Some(Flow { from: 55, to: 60, part: 0.0 }));
        // a click at the gauge's end: 100 at once, the gauge full and the number's three cells too
        assert!(levels.set("volume", 100, 2000));
        let l = lay_on("A", 1200, Edge::Top, Status::Ok, &m, &levels, &five(), None, &ten());
        assert_eq!(
            (target(&l, "volume.gauge").what.clone(), rect_of(&l, "volume.pct")),
            (What::Gauge { full: 5 }, Rect::new(920, 0, 30, 36))
        );
        // the same level again changes nothing and starts no flow; past its ends it is kept within them
        assert!(!levels.set("volume", 100, 3000));
        assert!(!levels.set("volume", 250, 3000));
        assert_eq!(levels.flow("volume", 3000), None);
        assert!(levels.set("volume", -20, 3000));
        assert_eq!(levels.level("volume"), Some(0));
        // a module with no level has none to set
        assert!(!levels.set("keyboard", 50, 3000) && !levels.set("nothing", 50, 3000));
        assert_eq!(levels.level("keyboard"), None);

        // the line that agrees with the hand changes nothing: no second flow
        let mut levels = levels_of(&m);
        levels.set("volume", 60, 1000);
        let agrees = mods(&SHEET.replace(r#""level":55"#, r#""level":60"#));
        assert!(!levels.said(&agrees, 1050));
        assert_eq!(
            levels.flow("volume", 1050),
            Some(Flow {
                from: 55,
                to: 60,
                part: ease(50.0 / 120.0)
            })
        );
        // the line that differs is the truth: the level is the line's, and the number flows to it from what was drawn
        let mut levels = levels_of(&m);
        levels.set("volume", 60, 1000);
        assert!(levels.said(&m, 5000), "the same line as before, and the drawn level changed");
        assert_eq!(levels.level("volume"), Some(55));
        assert_eq!(levels.flow("volume", 5000), Some(Flow { from: 60, to: 55, part: 0.0 }));
        let other = mods(&SHEET.replace(r#""level":55"#, r#""level":35"#));
        assert!(levels.said(&other, 9000));
        assert_eq!(
            (levels.level("volume"), levels.flow("volume", 9000)),
            (Some(35), Some(Flow { from: 55, to: 35, part: 0.0 }))
        );
        // a module that leaves the line takes its level with it; one that comes has no flow
        assert!(levels.said(&mods(SHORT), 9500));
        assert_eq!(levels.each().collect::<Vec<_>>(), [("volume", 55)]);
        assert!(levels.said(&m, 9600));
        assert_eq!((levels.level("microphone"), levels.flow("microphone", 9600)), (Some(40), None));
        assert_eq!(levels.each().map(|l| l.0).collect::<Vec<_>>(), ["wifi", "volume", "microphone", "brightness"]);
    }

    #[test]
    fn only_the_digits_that_change_move_up_when_the_level_rose_and_down_when_it_fell() {
        let roll = |glyph: &str, shift: f64| Roll { glyph: glyph.into(), shift };
        let pct = [PERCENT.to_string()];
        // 55 to 60, a quarter of the way: both digits leave upward, the new ones a cell's height behind them
        assert_eq!(
            rolls(55, 60, &pct, 0.25),
            [
                vec![roll("5", -0.25), roll("6", 0.75)],
                vec![roll("5", -0.25), roll("0", 0.75)],
                vec![roll("%", 0.0)]
            ]
        );
        // 60 to 55: downward, the new ones coming from above
        assert_eq!(
            rolls(60, 55, &pct, 0.25),
            [
                vec![roll("6", 0.25), roll("5", -0.75)],
                vec![roll("0", 0.25), roll("5", -0.75)],
                vec![roll("%", 0.0)]
            ]
        );
        // a digit that stays is still: 55 to 65 moves the tens alone
        assert_eq!(
            rolls(55, 65, &pct, 0.5),
            [vec![roll("5", -0.5), roll("6", 0.5)], vec![roll("5", 0.0)], vec![roll("%", 0.0)]]
        );
        // a number that gains a digit moves its unit on a cell: 95 to 100, and back
        assert_eq!(
            rolls(95, 100, &pct, 0.5),
            [
                vec![roll("9", -0.5), roll("1", 0.5)],
                vec![roll("5", -0.5), roll("0", 0.5)],
                vec![roll("%", -0.5), roll("0", 0.5)]
            ]
        );
        assert_eq!(rolls(100, 95, &pct, 0.5)[2], [roll("0", 0.5), roll("%", -0.5)]);
        assert_eq!(rolls(9, 10, &pct, 0.5)[2], [roll("%", 0.5)], "an empty cell fills");
        // at the start the old digits stand in place, at the end the new ones do, alone
        assert_eq!(rolls(55, 60, &pct, 0.0)[0], [roll("5", 0.0), roll("6", 1.0)]);
        for part in [1.0, 7.0, f64::NAN] {
            assert_eq!(
                rolls(55, 60, &pct, part),
                [vec![roll("6", 0.0)], vec![roll("0", 0.0)], vec![roll("%", 0.0)]],
                "{part}"
            );
        }
        assert_eq!(rolls(55, 55, &pct, 0.3), rolls(55, 55, &pct, 1.0));
        assert_eq!(rolls(55, 60, &pct, -3.0), rolls(55, 60, &pct, 0.0));
    }

    #[test]
    fn a_number_flows_for_120_ms_eased_out_and_then_rests() {
        assert_eq!(FLOW_MS, 120);
        // eased out: fast at first, slow into place
        assert_eq!((ease(0.0), ease(0.5), ease(1.0)), (0.0, 0.875, 1.0));
        assert_eq!((ease(-1.0), ease(9.0), ease(f64::NAN)), (0.0, 1.0, 1.0));
        let steps: Vec<f64> = (0..=10).map(|i| ease(i as f64 / 10.0)).collect();
        assert!(steps.windows(2).all(|p| p[0] < p[1]), "{steps:?}");
        assert!(steps[1] - steps[0] > steps[10] - steps[9]);

        let m = mods(SHEET);
        let mut levels = levels_of(&m);
        // the first line's levels do not flow: nothing was drawn before them
        assert!(levels.flow("volume", 0).is_none() && !moves(&laid(&m, &levels), &levels, 0));
        assert!(levels.set("volume", 60, 1000));
        assert_eq!(levels.flow("volume", 1000), Some(Flow { from: 55, to: 60, part: 0.0 }));
        assert_eq!(levels.flow("volume", 1060), Some(Flow { from: 55, to: 60, part: 0.875 }));
        assert!(levels.flow("volume", 1119).is_some_and(|f| f.part > 0.99 && f.part < 1.0));
        assert_eq!(levels.flow("volume", 1120), None);
        // the surface draws frames while a number moves, and none after: an idle bar does not wake
        let l = laid(&m, &levels);
        assert!(moves(&l, &levels, 1000) && moves(&l, &levels, 1119));
        assert!(!moves(&l, &levels, 1120) && !moves(&l, &levels, 999_999));
        // and at rest a frame is the same frame whatever the time: nothing on the bar moves by itself
        let at = |at: u64| l.frame(&View { at, ..view(&levels) });
        assert_eq!((at(1120), at(4120)), (at(999_999), at(999_999)));
        assert_ne!(at(1060), at(1120));
        assert_eq!(levels.flow("microphone", 1060), None, "the other levels stand still");
        // a clock that went back does not break it
        assert_eq!(levels.flow("volume", 900), Some(Flow { from: 55, to: 60, part: 0.0 }));
        // a change before the last one came to rest flows from the level drawn
        assert!(levels.set("volume", 65, 1050));
        assert_eq!(levels.flow("volume", 1050), Some(Flow { from: 60, to: 65, part: 0.0 }));
        let l = laid(&m, &levels);
        assert!(moves(&l, &levels, 1169) && !moves(&l, &levels, 1170));
    }

    #[test]
    fn only_a_number_that_is_on_the_bar_moves_and_asks_for_frames() {
        let m = mods(SHEET);
        let shifted = |l: &Layout, levels: &Levels, at: u64| {
            let v = View { at, ..view(levels) };
            l.frame(&v).iter().filter(|d| matches!(d, Draw::Glyph { shift, .. } if *shift != 0.0)).count()
        };
        // the microphone has a level and is not pinned: its change is drawn once, and nothing moves for it
        let mut levels = levels_of(&m);
        assert!(levels.set("microphone", 45, 1000));
        let l = laid(&m, &levels);
        assert!(levels.flow("microphone", 1010).is_some(), "the level itself changed 10 ms ago");
        for at in [1000, 1010, 1060, 1119, 1120] {
            assert!(!moves(&l, &levels, at), "at {at}");
            assert_eq!(shifted(&l, &levels, at), 0, "at {at}");
        }
        // nor for the brightness, nor for a reading the status changed
        assert!(levels.set("brightness", 85, 2000));
        let other = mods(&SHEET.replace(r#""level":70"#, r#""level":40"#));
        assert!(levels.said(&other, 2000));
        let l = laid(&other, &levels);
        assert!(!moves(&l, &levels, 2010) && shifted(&l, &levels, 2010) == 0);
        // the speaker's number is on the bar: it moves, and the frames show it
        let mut levels = levels_of(&m);
        assert!(levels.set("volume", 60, 1000));
        let l = laid(&m, &levels);
        assert!(moves(&l, &levels, 1010) && shifted(&l, &levels, 1010) == 4);
        // on a bar that gave up the gauge and the number for width the same change moves nothing: each output by what
        // it shows
        let narrow = lay_on("A", 773, Edge::Top, Status::Ok, &m, &levels, &five(), None, &ten());
        assert_eq!((narrow.find("volume.pct"), narrow.find("volume.gauge")), (None, None));
        assert!(!moves(&narrow, &levels, 1010) && shifted(&narrow, &levels, 1010) == 0);
        // nor where the number is not drawn: muted, or with no device (a dash stands there); off draws it, dim, and it
        // moves
        for (state, moving) in [("muted", false), ("missing", false), ("off", true), ("wrong", true)] {
            let m = mods(&SHEET.replace(r#""state":"ok","level":55"#, &format!(r#""state":"{state}","level":55"#)));
            let mut levels = levels_of(&m);
            assert!(levels.set("volume", 60, 1000));
            let l = laid(&m, &levels);
            let number = l.find("volume.pct").is_some_and(|i| matches!(l.targets[i].what, What::Number { .. }));
            assert_eq!((moves(&l, &levels, 1010), number), (moving, moving), "{state}");
        }
        // nor when the look says motion no
        let still = View {
            at: 1010,
            motion: false,
            ..view(&levels)
        };
        assert!(!l.moving(&still));
        // a bar with no status at all, and one with no level
        assert!(!moves(&Layout::default(), &levels, 1010));
        assert!(!moves(&lay(1200, &mods(SHORT), &five()), &Levels::default(), 1010));
    }

    #[test]
    fn a_frame_shows_the_digits_on_their_way_and_none_without_motion() {
        let m = mods(SHEET);
        let mut levels = levels_of(&m);
        levels.set("volume", 60, 1000);
        let l = lay_on("A", 1200, Edge::Top, Status::Ok, &m, &levels, &five(), None, &ten());
        let cell = |i: i32| Rect::new(920 + i * 10, 4, 10, 28);
        let moving = |rect: Rect, text: &str, shift: f64| Draw::Glyph {
            rect,
            text: text.into(),
            tone: Tone::Text,
            bold: false,
            fit: false,
            shift,
        };
        // halfway through its time the flow is seven eighths done: the 5s nearly out at the top, 6 and 0 nearly in
        let at = |at: u64, motion: bool| View { at, motion, ..view(&levels) };
        assert_eq!(
            shows(&l, "volume.pct", false, &at(1060, true)),
            [
                moving(cell(0), "5", -0.875),
                moving(cell(0), "6", 0.125),
                moving(cell(1), "5", -0.875),
                moving(cell(1), "0", 0.125),
                moving(cell(2), "%", 0.0)
            ]
        );
        // the percent sign, the gauge and every other part stand still through it
        let still = [moving(cell(0), "6", 0.0), moving(cell(1), "0", 0.0), moving(cell(2), "%", 0.0)];
        assert_eq!(shows(&l, "volume.pct", false, &at(1120, true)), still, "at rest after 120 ms");
        assert_eq!(shows(&l, "volume.pct", false, &at(1060, false)), still, "the look says motion no");
        let shifted = |f: &[Draw]| f.iter().filter(|d| matches!(d, Draw::Glyph { shift, .. } if *shift != 0.0)).count();
        assert_eq!(
            (
                shifted(&l.frame(&at(1060, true))),
                shifted(&l.frame(&at(1060, false))),
                shifted(&l.frame(&at(1120, true)))
            ),
            (4, 0, 0)
        );
        // on its chip the digits flow as they do at rest, in their own tone, cut at the same cells
        let v = View {
            hover: l.find("volume.pct"),
            ..at(1060, true)
        };
        let f = l.frame(&v);
        assert_eq!(f[f.len() - 6], fill(Rect::new(915, 4, 40, 28), Tone::Lit));
        assert_eq!(f[f.len() - 5..], shows(&l, "volume.pct", false, &at(1060, true))[..]);
        // a fall goes the other way
        levels.set("volume", 55, 2000);
        let l = lay_on("A", 1200, Edge::Top, Status::Ok, &m, &levels, &five(), None, &ten());
        let v = View { at: 2060, ..view(&levels) };
        assert_eq!(
            shows(&l, "volume.pct", false, &v)[..2],
            [moving(cell(0), "6", 0.875), moving(cell(0), "5", -0.125)]
        );
    }

    #[test]
    fn the_keys_go_round_the_targets_left_to_right() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let key = |focus: usize, k: Key| l.key(focus, k, &levels);
        let last = l.targets.len() - 1;
        assert_eq!(last, 22, "the mark, ten places and twelve parts");
        assert_eq!(key(0, Key::Tab), KeyAct::Focus(1));
        assert_eq!(key(last, Key::Tab), KeyAct::Focus(0), "past the last, the first");
        assert_eq!(key(0, Key::BackTab), KeyAct::Focus(last), "before the first, the last");
        assert_eq!(key(3, Key::BackTab), KeyAct::Focus(2));
        assert_eq!(key(1, Key::Right), KeyAct::Focus(2));
        assert_eq!(key(1, Key::Left), KeyAct::Focus(0));
        assert_eq!(key(last, Key::Right), KeyAct::Focus(0));
        assert_eq!(key(0, Key::Escape), KeyAct::Leave);
        // the order is the one on the screen
        let xs: Vec<i32> = l.targets.iter().map(|t| t.rect.x).collect();
        assert!(xs.windows(2).all(|p| p[0] < p[1]), "{xs:?}");
        // Left and Right always move, on the gauge of a level that can be set too: every target is the same to them
        for focus in 0..=last {
            assert_eq!(key(focus, Key::Right), key(focus, Key::Tab), "{}", l.targets[focus].id);
            assert_eq!(key(focus, Key::Left), key(focus, Key::BackTab), "{}", l.targets[focus].id);
        }
        let gauge = l.find("volume.gauge").unwrap();
        assert_eq!(
            (key(gauge, Key::Right), key(gauge, Key::Left)),
            (KeyAct::Focus(gauge + 1), KeyAct::Focus(gauge - 1))
        );
        // a focus past the last target is the last; a bar with no target at all
        assert_eq!(key(999, Key::Tab), KeyAct::Focus(0));
        let none = Layout::default();
        assert_eq!(
            (none.key(0, Key::Tab, &levels), none.key(0, Key::Escape, &levels)),
            (KeyAct::Nothing, KeyAct::Leave)
        );
    }

    #[test]
    fn up_and_down_are_the_wheel_on_any_part_of_a_level_that_can_be_set_and_the_keys_stay() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let does = |id: &str, k: Key| match l.key(l.find(id).unwrap(), k, &levels) {
            KeyAct::Do { press, leave: false } => (send(press.act), press.set),
            other => panic!("{id}: {other:?}"),
        };
        // the speaker at 55, on its sign, its gauge and its number: Up is the wheel up and Down the wheel down, at
        // the part's center, five a step, at once
        for (part, x, width) in [("name", 845, 10), ("gauge", 885, 50), ("pct", 935, 30)] {
            let id = format!("volume.{part}");
            let (c, set) = does(&id, Key::Up);
            assert_eq!((c.name.as_str(), c.instance.as_str(), c.button, c.x, c.width), ("volume", part, 4, x, width));
            assert_eq!(set, Some(("volume".into(), 60)), "{part}");
            let (c, set) = does(&id, Key::Down);
            assert_eq!((c.instance.as_str(), c.button, set), (part, 5, Some(("volume".into(), 50))), "{part}");
            // and it is the wheel's own step there
            let wheel = l.press(x as f64, 18.0, 4, &levels);
            assert_eq!((send(wheel.act), wheel.set), does(&id, Key::Up), "{part}");
        }
        // a level that is not pinned is set on its sign: the microphone at 40, the brightness at 80
        assert_eq!(does("microphone.name", Key::Up).1, Some(("microphone".into(), 45)));
        assert_eq!(does("brightness.name", Key::Down).1, Some(("brightness".into(), 75)));
        // the step is from the level drawn, and the ends hold
        let mut drawn = levels.clone();
        drawn.set("volume", 100, 0);
        let gauge = l.find("volume.gauge").unwrap();
        assert!(matches!(
            l.key(gauge, Key::Up, &drawn),
            KeyAct::Do {
                press: Press { set: Some((_, 100)), .. },
                leave: false
            }
        ));
        assert!(matches!(
            l.key(gauge, Key::Down, &drawn),
            KeyAct::Do {
                press: Press { set: Some((_, 95)), .. },
                leave: false
            }
        ));
        // elsewhere they do nothing: the mark, a place, the plate, a reading (wifi), a module with no level
        for id in [
            "menu",
            "workspace:1",
            "workspace:2",
            "wired.name",
            "wifi.name",
            "keyboard.name",
            "keyboard.text",
            "time.text",
            "notifications.name",
        ] {
            let focus = l.find(id).unwrap();
            assert_eq!(
                (l.key(focus, Key::Up, &levels), l.key(focus, Key::Down, &levels)),
                (KeyAct::Nothing, KeyAct::Nothing),
                "{id}"
            );
        }
        // a reading's gauge is no level to set, pinned or not
        let m = mods(r#"[{"name":"wifi","group":"connections","sign":"\u25e0","level":70,"set":false,"pinned":true}]"#);
        let reading = lay(1200, &m, &[]);
        let gauge = reading.find("wifi.gauge").unwrap();
        assert_eq!(reading.key(gauge, Key::Up, &levels_of(&m)), KeyAct::Nothing);
        assert_eq!(reading.key(gauge, Key::Right, &levels_of(&m)), KeyAct::Focus(gauge + 1));
        // and on a bar with no target at all
        assert_eq!(Layout::default().key(0, Key::Up, &levels), KeyAct::Nothing);
    }

    #[test]
    fn on_a_gauge_home_and_end_set_the_level_to_its_ends() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let gauge = l.find("volume.gauge").unwrap();
        let does = |k: Key| match l.key(gauge, k, &levels) {
            KeyAct::Do { press, leave: false } => (send(press.act), press.set),
            other => panic!("{other:?}"),
        };
        // Home: the left button at the gauge's start, 0; End: at its width, 100
        let (c, set) = does(Key::Home);
        assert_eq!((c.button, c.relative_x, c.x, c.relative_y, set), (1, 0, 860, 18, Some(("volume".into(), 0))));
        let (c, set) = does(Key::End);
        assert_eq!((c.button, c.relative_x, c.x, c.width, set), (1, 50, 910, 50, Some(("volume".into(), 100))));
        assert_eq!(l.key(gauge, Key::Activate, &levels), KeyAct::Nothing);
        // Home and End are a level's gauge's alone
        assert_eq!(l.key(l.find("volume.name").unwrap(), Key::Home, &levels), KeyAct::Nothing);
        assert_eq!(l.key(0, Key::End, &levels), KeyAct::Nothing);
    }

    #[test]
    fn enter_and_space_are_the_left_button_at_the_parts_center_and_give_the_keys_back() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let does = |id: &str| match l.key(l.find(id).unwrap(), Key::Activate, &levels) {
            KeyAct::Do { press, leave } => (press, leave),
            other => panic!("{other:?}"),
        };
        let (press, leave) = does("volume.name");
        let c = send(press.act);
        assert_eq!(
            (
                c.name.as_str(),
                c.instance.as_str(),
                c.button,
                c.x,
                c.y,
                c.relative_x,
                c.relative_y,
                c.width,
                c.height
            ),
            ("volume", "name", 1, 845, 18, 5, 18, 10, 36)
        );
        assert_eq!((press.set, leave), (None, true));
        let (press, leave) = does("time.text");
        assert_eq!((send(press.act).relative_x, leave), (25, true));
        let (press, leave) = does("menu");
        let c = send(press.act);
        assert_eq!((c.name.as_str(), c.instance.as_str(), c.button, c.relative_x, leave), ("menu", "", 1, 22, true));
        assert_eq!(
            does("workspace:2"),
            (
                Press {
                    act: Act::Sway("workspace number 2".into()),
                    set: None
                },
                true
            )
        );
        assert_eq!(does("workspace:9").0.act, Act::Sway("workspace number 9".into()));
    }

    #[test]
    fn on_a_toggle_enter_and_space_click_and_the_keys_stay() {
        // the speaker's sign mutes and the keyboard's sign and text take the next layout: a click changes them in place
        let line = SHEET
            .replace(r#""label":"output 55%""#, r#""toggle":true,"label":"output 55%""#)
            .replace(r#""label":"keyboard us""#, r#""toggle":true,"label":"keyboard us""#);
        let m = mods(&line);
        assert!(
            m[3].toggle && m[6].toggle && !m[4].toggle && !mods(SHEET)[3].toggle,
            "false unless the line says true"
        );
        for wrong in [r#""yes""#, "1", "null", r#"["true"]"#] {
            assert!(!mods(&format!(r#"[{{"name":"a","sign":"x","toggle":{wrong}}}]"#))[0].toggle, "{wrong}");
        }
        let l = lay(1200, &m, &five());
        let levels = levels_of(&m);
        let does = |id: &str| match l.key(l.find(id).unwrap(), Key::Activate, &levels) {
            KeyAct::Do { press, leave } => (send(press.act), press.set, leave),
            other => panic!("{id}: {other:?}"),
        };
        // the click goes out as on any part, and the keyboard stays, to switch it again
        for id in ["volume.name", "keyboard.name", "keyboard.text"] {
            let (c, set, leave) = does(id);
            assert_eq!((c.button, set, leave, target(&l, id).kind), (1, None, false, Kind::Toggle), "{id}");
        }
        let (c, ..) = does("keyboard.text");
        assert_eq!((c.name.as_str(), c.instance.as_str(), c.relative_x, c.width), ("keyboard", "text", 10, 20));
        // only the sign and the text: the speaker's number opens something, and its gauge is the level, where Enter does nothing
        assert_eq!((does("volume.pct").2, target(&l, "volume.pct").kind), (true, Kind::Open));
        let gauge = l.find("volume.gauge").unwrap();
        assert_eq!((l.key(gauge, Key::Activate, &levels), l.targets[gauge].kind), (KeyAct::Nothing, Kind::Level));
        // a module that does not say toggle gives the keys back, as the mark and a workspace do
        for id in ["wired.name", "microphone.name", "time.text", "notifications.name", "menu"] {
            assert_eq!((does(id).2, target(&l, id).kind == Kind::Toggle), (true, false), "{id}");
        }
        assert!(matches!(l.key(2, Key::Activate, &levels), KeyAct::Do { leave: true, .. }));
        // the arrows and Tab pass a toggle as any part, and Home and End are a level's alone
        let sign = l.find("volume.name").unwrap();
        assert_eq!(
            (l.key(sign, Key::Right, &levels), l.key(sign, Key::Tab, &levels)),
            (KeyAct::Focus(sign + 1), KeyAct::Focus(sign + 1))
        );
        assert_eq!(l.key(sign, Key::Home, &levels), KeyAct::Nothing);
        // nothing stands or looks otherwise for it, and the pointer's click is the same click
        let plain = sheet(1200);
        for (t, was) in l.targets.iter().zip(&plain.targets) {
            assert_eq!((&t.id, t.rect, t.tone, &t.what, t.state), (&was.id, was.rect, was.tone, &was.what, was.state));
        }
        assert_eq!(l.press(815.0, 20.0, 1, &levels), plain.press(815.0, 20.0, 1, &levels));
        // the state file says which targets are toggles
        let bars = [Shown {
            output: "A",
            scale: 1,
            layout: &l,
            focus: None,
            hover: None,
        }];
        let text = state_text(Status::Ok, None, &levels, &[], &bars);
        assert!(text.contains("target\tA\tvolume.name\t840\t0\t10\t36\ttoggle\tok\t-\toutput 55%\n"), "{text}");
        assert!(text.contains("target\tA\tkeyboard.text\t1060\t0\t20\t36\ttoggle\tok\t-\tkeyboard us\n"));
        assert_eq!(text.matches("\ttoggle\t").count(), 3);
    }

    #[test]
    fn each_screen_shows_and_sets_its_own_brightness() {
        // the line says a level for each screen: A at 30, B at 80; the focused one's is the module's own
        let line = r#"[{"name":"brightness","group":"screen","sign":"\u263c","level":80,"set":true,"pinned":true,"outputs":{"A":30,"B":80,"":5,"C":"x"},"label":"brightness 80%","labels":{"A":"brightness 30%","B":"brightness 80%","":"x","C":3}}]"#;
        let m = mods(line);
        assert_eq!(
            m[0].labels,
            [("A".to_string(), "brightness 30%".to_string()), ("B".to_string(), "brightness 80%".to_string())],
            "a port with no name or no label is none"
        );
        assert_eq!(
            m[0].outputs,
            [("A".to_string(), 30), ("B".to_string(), 80)],
            "a port with no name or no level is none"
        );
        let mut levels = levels_of(&m);
        assert_eq!(
            (levels.level("brightness@A"), levels.level("brightness@B"), levels.level("brightness")),
            (Some(30), Some(80), None)
        );
        let on = |output: &str, levels: &Levels| lay_on(output, 1200, Edge::Top, Status::Ok, &m, levels, &five(), None, &ten());
        let number = |l: &Layout| match &target(l, "brightness.pct").what {
            What::Number { module, level, .. } => (module.clone(), *level),
            other => panic!("{other:?}"),
        };
        let (a, b) = (on("A", &levels), on("B", &levels));
        assert_eq!((number(&a), number(&b)), (("brightness@A".to_string(), 30), ("brightness@B".to_string(), 80)));
        assert_eq!(target(&a, "brightness.gauge").what, What::Gauge { full: 2 });
        // each screen's targets name that screen's level, not the focused one's
        for (l, name) in [(&a, "brightness 30%"), (&b, "brightness 80%")] {
            for id in ["brightness.name", "brightness.pct", "brightness.gauge"] {
                assert_eq!(target(l, id).name, name, "{id}");
            }
        }
        // a screen the line does not name has no brightness on its bar
        assert_eq!(on("C", &levels).find("brightness.name"), None);
        // the wheel on A's bar steps A's level, and its click says A
        let x = target(&a, "brightness.name").rect.x as f64 + 5.0;
        let up = a.press(x, 18.0, 4, &levels);
        assert_eq!(up.set, Some(("brightness@A".to_string(), 35)));
        let c = send(up.act);
        assert_eq!((c.name.as_str(), c.output.as_str()), ("brightness", "A"));
        assert!(c.json().ends_with(r#""height":36,"output":"A"}"#), "{}", c.json());
        assert!(levels.set("brightness@A", 35, 1000));
        assert_eq!((number(&on("A", &levels)).1, number(&on("B", &levels)).1), (35, 80), "B stays");
        // a click of no output's own says none: the shell takes the focused screen
        assert!(!stand_at(Edge::Top).json().contains("output"));
        // a line with no screens' levels is one level for every bar, as before
        let plain = mods(r#"[{"name":"brightness","group":"screen","sign":"\u263c","level":60,"set":true,"pinned":true}]"#);
        let levels = levels_of(&plain);
        for output in ["A", "C"] {
            let l = lay_on(output, 1200, Edge::Top, Status::Ok, &plain, &levels, &five(), None, &ten());
            assert_eq!(number(&l), ("brightness".to_string(), 60), "{output}");
            assert_eq!(
                target(&l, "brightness.name").name,
                "brightness",
                "no labels: the module's own title on every bar"
            );
        }
    }

    /// The sheet's line with the speaker at a level.
    fn speaker_at(level: i32) -> Vec<Module> {
        mods(&SHEET.replace(r#""level":55"#, &format!(r#""level":{level}"#)))
    }

    #[test]
    fn a_burst_of_steps_is_not_pulled_back_by_the_answers_to_its_earlier_steps() {
        assert_eq!(HAND_MS, 1000);
        // the speaker at 40 and three wheel steps up, 30 ms apart: 45, 50 and 55 are drawn at once
        let mut levels = levels_of(&speaker_at(40));
        for (level, at) in [(45, 1000), (50, 1030), (55, 1060)] {
            assert!(levels.set("volume", level, at));
        }
        assert_eq!(levels.level("volume"), Some(55));
        // the status answers each step in turn, late: 45 and 50 are old answers and are not drawn
        assert!(!levels.said(&speaker_at(45), 1200));
        assert_eq!(
            (levels.level("volume"), levels.flow("volume", 1200)),
            (Some(55), None),
            "no jump back, and no flow"
        );
        assert!(!levels.said(&speaker_at(50), 1300));
        assert_eq!(levels.level("volume"), Some(55));
        // 55 is the latest the hand set: the line confirms it, and nothing moves
        assert!(!levels.said(&speaker_at(55), 1400));
        assert_eq!((levels.level("volume"), levels.flow("volume", 1400)), (Some(55), None));
        // the bar laid out through it shows 55 all along, though the line it is laid out from says 45
        let old = speaker_at(45);
        let l = lay_on("A", 1200, Edge::Top, Status::Ok, &old, &levels, &five(), None, &ten());
        assert_eq!(
            target(&l, "volume.pct").what,
            What::Number {
                module: "volume".into(),
                level: 55,
                x: 920,
                unit: vec!["%".into()]
            }
        );
        // the burst is answered: a value it passed through, said after that and within the second, is news
        assert!(levels.said(&speaker_at(45), 1500));
        assert_eq!(
            (levels.level("volume"), levels.flow("volume", 1500)),
            (Some(45), Some(Flow { from: 55, to: 45, part: 0.0 }))
        );
        // a step waits a second for its answer and no longer: a burst the status never answered ignores 45 at
        // 999 ms after it was set, and takes it for the truth at 1000
        let burst = || {
            let mut levels = levels_of(&speaker_at(40));
            for (level, at) in [(45, 1000), (50, 1500), (55, 1900)] {
                levels.set("volume", level, at);
            }
            levels
        };
        let mut levels = burst();
        assert!(!levels.said(&speaker_at(45), 1999));
        assert_eq!(levels.level("volume"), Some(55));
        let mut levels = burst();
        assert!(levels.said(&speaker_at(45), 2000), "45 was set a second ago: no answer is waited for any more");
        assert_eq!(levels.level("volume"), Some(45));
        // each step by its own time: 50, set at 1500, is still waited for, and 55 is still the hand's last
        assert!(!levels.said(&speaker_at(50), 2001), "an old answer: not drawn");
        assert_eq!(levels.level("volume"), Some(45));
        assert!(levels.said(&speaker_at(55), 2002), "the answer to the last step: drawn");
        assert_eq!(levels.level("volume"), Some(55));
    }

    #[test]
    fn once_the_last_step_is_answered_a_line_is_news_again() {
        // the wheel from 40 to 45 and 50, and the line says 50: the burst is answered
        let mut levels = levels_of(&speaker_at(40));
        assert!(levels.set("volume", 45, 1000) && levels.set("volume", 50, 1030));
        assert!(!levels.said(&speaker_at(50), 1200));
        assert_eq!(levels.level("volume"), Some(50));
        // then a line says 45, a value the hand passed through within the second: the device was set from
        // outside, and 45 is drawn at once
        assert!(levels.said(&speaker_at(45), 1300));
        assert_eq!(
            (levels.level("volume"), levels.flow("volume", 1300)),
            (Some(45), Some(Flow { from: 50, to: 45, part: 0.0 }))
        );
        // the same when the status answered each step in turn: 45 (an old answer), 50, and then 45 is news
        let mut levels = levels_of(&speaker_at(40));
        levels.set("volume", 45, 1000);
        levels.set("volume", 50, 1030);
        assert!(!levels.said(&speaker_at(45), 1100) && !levels.said(&speaker_at(50), 1200));
        assert_eq!(levels.level("volume"), Some(50));
        assert!(levels.said(&speaker_at(45), 1300));
        assert_eq!(levels.level("volume"), Some(45));

        // the wheel to 45 and the line says 45; then a step to 50 that fails: the line says 45 again
        let mut levels = levels_of(&speaker_at(40));
        assert!(levels.set("volume", 45, 1000));
        assert!(!levels.said(&speaker_at(45), 1100));
        assert!(levels.set("volume", 50, 1200));
        assert_eq!(levels.level("volume"), Some(50));
        // 45 answered its own step long since: it is no old answer now but the truth, drawn at once
        assert!(levels.said(&speaker_at(45), 1300));
        assert_eq!(
            (levels.level("volume"), levels.flow("volume", 1300)),
            (Some(45), Some(Flow { from: 50, to: 45, part: 0.0 }))
        );
        // and a step that goes through after it is answered as any step is
        assert!(levels.set("volume", 50, 1400));
        assert!(!levels.said(&speaker_at(50), 1500));
        assert_eq!(levels.level("volume"), Some(50));

        // an unanswered burst still ignores its old answers: 45 and 50 while 55 is waited for
        let mut levels = levels_of(&speaker_at(40));
        for (level, at) in [(45, 1000), (50, 1030), (55, 1060)] {
            levels.set("volume", level, at);
        }
        assert!(!levels.said(&speaker_at(45), 1100) && !levels.said(&speaker_at(50), 1150));
        assert_eq!(levels.level("volume"), Some(55));
        // a status that answers the last step alone has answered the burst: the steps before it are not waited for
        let mut levels = levels_of(&speaker_at(40));
        for (level, at) in [(45, 1000), (50, 1030), (55, 1060)] {
            levels.set("volume", level, at);
        }
        assert!(!levels.said(&speaker_at(55), 1200));
        assert!(levels.said(&speaker_at(50), 1300), "news: no step is waiting");
        assert_eq!(levels.level("volume"), Some(50));
    }

    #[test]
    fn a_change_that_failed_shows_when_the_line_says_what_the_hand_never_set() {
        let mut levels = levels_of(&speaker_at(40));
        assert!(levels.set("volume", 45, 1000));
        // the status could not change it: its line says 40, a value the hand did not set, and the number flows back
        assert!(levels.said(&speaker_at(40), 1100));
        assert_eq!(
            (levels.level("volume"), levels.flow("volume", 1100)),
            (Some(40), Some(Flow { from: 45, to: 40, part: 0.0 }))
        );
        // the same line again changes nothing
        assert!(!levels.said(&speaker_at(40), 1150));
        // when the change goes through after all, the line that says the hand's latest is drawn
        assert!(levels.said(&speaker_at(45), 1200));
        assert_eq!(
            (levels.level("volume"), levels.flow("volume", 1200)),
            (Some(45), Some(Flow { from: 40, to: 45, part: 0.0 }))
        );
        // another program's change in the middle of a burst is the truth too
        let mut levels = levels_of(&speaker_at(40));
        levels.set("volume", 45, 1000);
        levels.set("volume", 50, 1030);
        assert!(levels.said(&speaker_at(80), 1100));
        assert_eq!(levels.level("volume"), Some(80));
        // and of the burst's own answers after it, 45 is old and 50, the latest, is drawn
        assert!(!levels.said(&speaker_at(45), 1150));
        assert_eq!(levels.level("volume"), Some(80));
        assert!(levels.said(&speaker_at(50), 1200));
        assert_eq!(levels.level("volume"), Some(50));
        // with nothing set by the hand every line is the truth, as it always was
        let mut levels = levels_of(&speaker_at(40));
        assert!(levels.said(&speaker_at(45), 10) && levels.said(&speaker_at(40), 20) && levels.said(&speaker_at(45), 30));
        assert_eq!(levels.level("volume"), Some(45));
    }

    #[test]
    fn a_burst_up_and_down_again_holds_through_its_answers() {
        // the speaker at 40: up to 45, up to 50, down to 45
        let mut levels = levels_of(&speaker_at(40));
        for (level, at) in [(45, 1000), (50, 1030), (45, 1060)] {
            assert!(levels.set("volume", level, at));
        }
        // the answers in turn: 45 (the first step's, and the hand's latest too), 50 (an old answer), 45
        for (said, at) in [(45, 1200), (50, 1250), (45, 1300)] {
            assert!(!levels.said(&speaker_at(said), at), "{said} at {at}");
            assert_eq!((levels.level("volume"), levels.flow("volume", at)), (Some(45), None), "{said} at {at}");
        }
        // down and up again, back to where it began: 40 is the hand's latest and 35 its old answer
        let mut levels = levels_of(&speaker_at(40));
        levels.set("volume", 35, 1000);
        levels.set("volume", 40, 1030);
        for (said, at) in [(35, 1200), (40, 1250)] {
            assert!(!levels.said(&speaker_at(said), at), "{said} at {at}");
            assert_eq!(levels.level("volume"), Some(40));
        }
        // a step at the gauge's end sets the same value again: it is the hand's latest still
        let mut levels = levels_of(&speaker_at(90));
        assert!(levels.set("volume", 95, 1000) && levels.set("volume", 100, 1030));
        assert!(!levels.set("volume", 100, 1060), "nothing to draw anew");
        for (said, at) in [(95, 1200), (100, 1250), (100, 1300)] {
            assert!(!levels.said(&speaker_at(said), at), "{said} at {at}");
            assert_eq!(levels.level("volume"), Some(100));
        }
        // each level has its own hand: the speaker's burst makes no old answer of the microphone's line
        let mut levels = levels_of(&speaker_at(40));
        levels.set("volume", 45, 1000);
        levels.set("volume", 50, 1030);
        let line = mods(&SHEET.replace(r#""level":55"#, r#""level":45"#).replace(r#""level":40"#, r#""level":45"#));
        assert!(levels.said(&line, 1100), "the microphone went from 40 to 45");
        assert_eq!((levels.level("volume"), levels.level("microphone")), (Some(50), Some(45)));
        // a clock that went back forgets nothing early and breaks nothing
        let mut levels = levels_of(&speaker_at(40));
        levels.set("volume", 45, 5000);
        levels.set("volume", 50, 5030);
        assert!(!levels.said(&speaker_at(45), 10));
        assert_eq!(levels.level("volume"), Some(50));
    }

    #[test]
    fn keysyms_and_positions_name_the_same_keys() {
        assert_eq!(Key::of_sym(0xff09, false), Some(Key::Tab));
        assert_eq!(Key::of_sym(0xff09, true), Some(Key::BackTab));
        assert_eq!(Key::of_sym(0xfe20, true), Some(Key::BackTab), "ISO_Left_Tab");
        assert_eq!(Key::of_sym(0x20, false), Some(Key::Activate));
        assert_eq!(Key::of_sym(0xff0d, false), Some(Key::Activate));
        assert_eq!(Key::of_sym(0xff1b, false), Some(Key::Escape));
        assert_eq!(Key::of_sym(0x61, false), None);
        assert_eq!((Key::of_evdev(15, false), Key::of_evdev(15, true)), (Some(Key::Tab), Some(Key::BackTab)));
        assert_eq!((Key::of_sym(0xff51, false), Key::of_sym(0xff53, false)), (Some(Key::Left), Some(Key::Right)));
        assert_eq!((Key::of_sym(0xff52, false), Key::of_sym(0xff54, true)), (Some(Key::Up), Some(Key::Down)));
        assert_eq!((Key::of_evdev(105, false), Key::of_evdev(106, false)), (Some(Key::Left), Some(Key::Right)));
        assert_eq!((Key::of_evdev(103, false), Key::of_evdev(108, false)), (Some(Key::Up), Some(Key::Down)));
        assert_eq!((Key::of_evdev(102, false), Key::of_evdev(107, false)), (Some(Key::Home), Some(Key::End)));
        assert_eq!((Key::of_evdev(57, false), Key::of_evdev(1, false)), (Some(Key::Activate), Some(Key::Escape)));
    }

    #[test]
    fn a_button_off_the_bar_gives_the_keys_back_and_so_does_travel_past_three_cells() {
        assert_eq!(TRAVEL_CELLS, 3);
        // a button anywhere off the bar, wherever the pointer was seen or not seen before
        assert!(Astray::default().back(Off::Pressed, 10));
        let mut seen = Astray::default();
        assert!(!seen.back(Off::Came(400.0, 300.0), 10));
        assert!(seen.back(Off::Pressed, 10));
        // travel is counted from where the pointer came off the bar, as the crow flies: three cells of 10 px keep
        // the keys, a little more gives them back, in any direction
        for (dx, dy, back) in [
            (0.0, 0.0, false),
            (30.0, 0.0, false),
            (30.5, 0.0, true),
            (-30.0, 0.0, false),
            (-31.0, 0.0, true),
            (0.0, 30.0, false),
            (0.0, -30.01, true),
            (18.0, 24.0, false),
            (18.0, 24.1, true),
            (21.3, 21.3, true),
            (-21.0, 21.0, false),
            (900.0, 500.0, true),
        ] {
            let mut p = Astray::default();
            assert!(!p.back(Off::Came(400.0, 300.0), 10), "coming off the bar is no travel");
            assert_eq!(p.back(Off::Moved(400.0 + dx, 300.0 + dy), 10), back, "{dx} {dy}");
        }
        // a hand resting on the mouse: many small moves around one place never add up
        let mut p = Astray::default();
        p.back(Off::Came(400.0, 300.0), 10);
        for i in 0..1000 {
            let (dx, dy) = ([0.0, 9.0, -9.0, 4.0][i % 4], [5.0, -7.0, 0.0, 8.0][i % 4]);
            assert!(!p.back(Off::Moved(400.0 + dx, 300.0 + dy), 10), "{i}");
        }
        // and a slow move away does, once it is far enough from where it began
        let far: Vec<bool> = (1..=8).map(|i| p.back(Off::Moved(400.0 + 5.0 * i as f64, 300.0), 10)).collect();
        assert_eq!(far, [false, false, false, false, false, false, true, true]);
        // three cells of the bar's own text: at a cell of 8, 24 px; of 15, 45
        for (cell, keeps, gives) in [(8, 24.0, 24.5), (15, 45.0, 45.5), (1, 3.0, 3.5)] {
            let mut p = Astray::default();
            p.back(Off::Came(0.0, 0.0), cell);
            assert!(!p.back(Off::Moved(keeps, 0.0), cell) && p.back(Off::Moved(gives, 0.0), cell), "{cell}");
        }
        // back on the bar and off it again, travel is counted anew from where it came off
        let mut p = Astray::default();
        p.back(Off::Came(400.0, 300.0), 10);
        assert!(!p.back(Off::Moved(425.0, 300.0), 10));
        assert!(!p.back(Off::Left, 10));
        assert!(!p.back(Off::Came(425.0, 40.0), 10));
        assert!(!p.back(Off::Moved(440.0, 60.0), 10), "25 px from where it came off this time");
        assert!(p.back(Off::Moved(425.0, 71.0), 10));
        // a move with no coming before it starts the count where it is
        let mut p = Astray::default();
        assert!(!p.back(Off::Moved(900.0, 900.0), 10));
        assert!(!p.back(Off::Moved(930.0, 900.0), 10) && p.back(Off::Moved(931.0, 900.0), 10));
        // a cell of no size is a cell of one pixel, and nothing here panics
        let mut p = Astray::default();
        p.back(Off::Came(0.0, 0.0), 0);
        assert!(!p.back(Off::Moved(3.0, 0.0), 0) && p.back(Off::Moved(3.1, 0.0), -7));
        assert!(!p.back(Off::Moved(f64::NAN, 0.0), 10));
    }

    #[test]
    fn every_target_has_a_name_and_a_module_says_its_own_on_every_part() {
        let l = sheet(1200);
        let names: Vec<&str> = l.targets[11..].iter().map(|t| t.name.as_str()).collect();
        assert_eq!(
            names,
            [
                "wired network",
                "bluetooth on",
                "wifi home 70%",
                "output 55%",
                "output 55%",
                "output 55%",
                "microphone 40%",
                "brightness 80%",
                "keyboard us",
                "keyboard us",
                "13:29",
                "no notifications"
            ]
        );
        // without a label, the module's name
        let nameless = r#"[{"name":"a","sign":"x","label":""},{"name":"b","sign":"y","text":"z","level":5,"pinned":true}]"#;
        let mut all = five();
        all.push(ws(-1, "", "A", false, false, false));
        for width in [120, 300, 473, 1000] {
            for line in [SHEET, nameless] {
                let l = lay(width, &mods(line), &all);
                for t in &l.targets {
                    assert!(!t.name.trim().is_empty(), "{} at {width}", t.id);
                    assert!(!t.id.is_empty());
                }
            }
        }
        assert_eq!(target(&lay(1000, &mods(nameless), &[]), "b.gauge").name, "b");
    }

    #[test]
    fn workspaces_are_read_from_sway_in_number_order() {
        let v: Value = serde_json::from_str(
            r#"[{"num":3,"name":"3:<3> mail","output":"A","visible":false,"focused":false,"urgent":true},
                {"num":-1,"name":"notes","output":"A","visible":false,"focused":false,"urgent":false},
                {"num":1,"name":"1","output":"B","visible":true,"focused":true,"urgent":false},
                {"num":2,"name":"2:","output":"A","visible":true,"focused":false,"urgent":false}]"#,
        )
        .unwrap();
        let all = workspaces(&v);
        let seen: Vec<(Option<i32>, &str, &str)> = all.iter().map(|w| (w.num, w.name.as_str(), w.output.as_str())).collect();
        assert_eq!(
            seen,
            [(Some(1), "1", "B"), (Some(2), "2:", "A"), (Some(3), "3:<3> mail", "A"), (None, "notes", "A")]
        );
        assert!(all[2].urgent && all[0].focused && all[1].visible);
        assert_eq!(workspaces(&Value::Null), vec![]);
        // two workspaces under one number share its place: full, urgent or the plate when either is
        let twice = vec![ws(3, "3:a", "B", false, false, true), ws(3, "3:b", "A", true, true, false)];
        let l = lay(1200, &[], &twice);
        let three = target(&l, "workspace:3");
        assert_eq!((three.what.clone(), three.urgent, three.selected), (What::Plate("03".into()), true, true));
        assert_eq!(l.targets.len(), 11);
    }

    #[test]
    fn an_output_rests_while_it_shows_a_workspace_with_the_rest_name() {
        // the rest name itself, or the rest name, a space and more
        for name in ["idle", "idle DP-1", "idle ", "idle two words"] {
            assert!(rests("idle", name), "{name:?}");
        }
        for name in ["idler", "", "Idle", " idle", "idle\tDP-1", "idle-DP-1", "1:idle", "1", "id"] {
            assert!(!rests("idle", name), "{name:?}");
        }
        // BAR_REST unset or empty: no name rests, the empty one neither
        for name in ["", " ", "idle", " idle", "1"] {
            assert!(!rests("", name), "{name:?}");
        }
        // an output rests by the workspace it shows now, each output by its own
        let mut all = vec![
            ws(1, "1", "A", false, false, false),
            ws(-1, "idle", "A", true, true, false),
            ws(2, "2", "B", true, false, false),
            ws(-1, "idle B", "B", false, false, false),
        ];
        assert!(resting("idle", &all, "A"));
        assert!(!resting("idle", &all, "B"), "its rest workspace is there and not shown");
        assert!(!resting("idle", &all, "C") && !resting("", &all, "A") && !resting("idler", &all, "A"));
        (all[2].visible, all[3].visible) = (false, true);
        assert!(resting("idle", &all, "A") && resting("idle", &all, "B"));
        (all[0].visible, all[1].visible) = (true, false);
        assert!(!resting("idle", &all, "A") && resting("idle", &all, "B"));
        assert!(!resting("idle", &five(), "A") && !resting("idle", &[], "A"));
    }

    #[test]
    fn a_full_screen_window_hides_its_outputs_bar() {
        // output A shows workspace 1, which holds a window in a group and a floating one; workspace 2 is A's too and not
        // shown; B shows 3
        let tree = |grouped: i32, floats: i32, behind: i32, other: i32| {
            let win = |kind: &str, full: i32| serde_json::json!({"type": kind, "fullscreen_mode": full, "nodes": [], "floating_nodes": []});
            let ws = |name: &str, nodes: Vec<Value>, floats: Vec<Value>| serde_json::json!({"type": "workspace", "name": name, "fullscreen_mode": 1, "nodes": nodes, "floating_nodes": floats});
            let group = serde_json::json!({"type": "con", "fullscreen_mode": 0, "nodes": [win("con", 0), win("con", grouped)]});
            serde_json::json!({"type": "root", "nodes": [
                {"type": "output", "name": "A", "current_workspace": "1", "nodes": [ws("1", vec![group], vec![win("floating_con", floats)]), ws("2", vec![win("con", behind)], vec![])]},
                {"type": "output", "name": "B", "current_workspace": "3", "nodes": [ws("3", vec![win("con", other)], vec![])]}
            ]})
        };
        let hides = |t: Value| (covered(&t, "A"), covered(&t, "B"));
        assert_eq!(hides(tree(0, 0, 0, 0)), (false, false));
        assert_eq!((hides(tree(1, 0, 0, 0)), hides(tree(0, 1, 0, 0))), ((true, false), (true, false)));
        assert_eq!(hides(tree(0, 0, 1, 0)), (false, false), "on a workspace that is not shown");
        assert_eq!(hides(tree(0, 0, 0, 1)), (false, true));
        assert_eq!(hides(tree(0, 0, 0, 2)), (true, true), "over every output");
        assert_eq!(hides(Value::Null), (false, false));
    }

    #[test]
    fn home_is_minimized_when_its_window_wears_the_pads_mark() {
        let tree = |app: &str, marks: Value, floating: bool| {
            let win = serde_json::json!({"app_id": app, "marks": marks});
            let (nodes, floating_nodes) = if floating { (vec![], vec![win]) } else { (vec![win], vec![]) };
            serde_json::json!({"nodes": [{"name": "__i3", "nodes": [{"name": "__i3_scratch", "floating_nodes": floating_nodes, "nodes": nodes}]}]})
        };
        let min = serde_json::json!(["_spark-shell.min.tiled.42"]);
        assert!(home_minimized(&tree("spark-dialog", min.clone(), true)), "in the scratchpad");
        assert!(home_minimized(&tree("spark-dialog", min.clone(), false)));
        // put away with Esc: in the scratchpad with no mark, it is not minimized
        assert!(!home_minimized(&tree("spark-dialog", serde_json::json!([]), true)));
        assert!(!home_minimized(&tree("spark-dialog", serde_json::json!(["_spark-shell.other"]), true)));
        // another app minimized is the pad's
        assert!(!home_minimized(&tree("foot", min, true)));
        assert!(!home_minimized(&Value::Null));
        assert!(about_home(&serde_json::json!({"change": "mark", "container": {"app_id": "spark-dialog"}})));
        assert!(!about_home(&serde_json::json!({"change": "mark", "container": {"app_id": "foot"}})));
        assert!(!about_home(&Value::Null));
    }

    #[test]
    fn a_rest_workspace_has_no_place_on_any_bar() {
        let two = vec![ws(1, "1", "A", true, true, false), ws(2, "2", "A", false, false, false)];
        let mut three = two.clone();
        three.push(ws(-1, "idle DP-1", "DP-1", true, false, true));
        let on = |output: &str, rest: &str, workspaces: &[Workspace]| {
            let scene = Scene {
                output,
                width: 1200,
                edge: Edge::Top,
                status: Status::Ok,
                modules: &[],
                levels: &Levels::default(),
                workspaces,
                mode: None,
                rest,
                home_minimized: false,
            };
            layout(&scene, &ten(), &M)
        };
        // with it the run is the run of 1 and 2 alone, on the bar of the screen that shows it too
        for output in ["A", "DP-1"] {
            assert_eq!(on(output, "idle", &three), on(output, "idle", &two), "{output}");
            assert_eq!(on(output, "idle", &three).targets.len(), 11);
        }
        // BAR_REST unset: a place after the tenth as any workspace with a name has, the plate on its own screen
        let (a, own) = (on("A", "", &three), on("DP-1", "", &three));
        let place = target(&a, "workspace:idle DP-1");
        assert_eq!(
            (a.targets.len(), place.rect, place.what.clone(), place.urgent),
            (12, Rect::new(344, 0, 30, 36), What::Place { full: true }, true)
        );
        assert_eq!(target(&own, "workspace:idle DP-1").what, What::Plate("id".into()));
        // a name that only begins with the rest name keeps its place
        three[2].name = "idler".into();
        assert_eq!(on("A", "idle", &three).targets.len(), 12);
        // one of the ten places stands when its workspace has the rest name, with no workspace in it
        let nine = [ws(9, "9", "A", true, true, false)];
        let l = on("A", "9", &nine);
        assert_eq!((l.targets.len(), target(&l, "workspace:9").what.clone()), (11, What::Place { full: false }));
    }

    #[test]
    fn before_the_first_line_and_after_a_break_a_dim_sign_stands_for_the_status() {
        for (status, sign) in [(Status::Loading, ELLIPSIS), (Status::Error, WARNING)] {
            // the last line's modules are not shown: the mark and the run are
            let l = lay_with(1200, status, &mods(SHEET), &five(), &ten());
            assert_eq!(l.targets.len(), 11);
            assert_eq!(l.targets, sheet(1200).targets[..11]);
            assert_eq!(
                l.fixed,
                [glyph(Rect::new(1170, 0, 20, 36), sign, Tone::Dim)],
                "two cells, one cell from the edge"
            );
            assert!(l.dropped.is_empty());
            // no room for it after the run: none
            assert_eq!(lay_with(404, status, &mods(SHEET), &five(), &ten()).fixed.len(), 1);
            assert_eq!(lay_with(403, status, &mods(SHEET), &five(), &ten()).fixed, []);
        }
        assert!(ELLIPSIS == "\u{2026}" && WARNING.starts_with('\u{26a0}'));
    }

    #[test]
    fn the_state_file_names_every_output_target_level_and_drop() {
        let m = mods(SHORT);
        let mut all = five();
        all[4].urgent = true;
        let levels = levels_of(&m);
        let l = lay_on("A", 770, Edge::Top, Status::Ok, &m, &levels, &all, None, &ten());
        let bars = [Shown {
            output: "A",
            scale: 2,
            layout: &l,
            focus: l.find("workspace:2"),
            hover: l.find("volume.gauge"),
        }];
        let want = "bar\t1\n\
            status\tok\n\
            level\tvolume\t55\n\
            output\tA\t770\t36\ttop\t2\n\
            apps\tA\t354\t156\n\
            target\tA\tmenu\t0\t0\t44\t36\tmenu\tok\t-\tHome\n\
            target\tA\tworkspace:1\t44\t0\t30\t36\tworkspace\tok\t-\tworkspace 1\n\
            target\tA\tworkspace:2\t74\t0\t30\t36\tworkspace\tok\tfocused,selected,visible\tworkspace 2\n\
            target\tA\tworkspace:3\t104\t0\t30\t36\tworkspace\tok\t-\tworkspace 3\n\
            target\tA\tworkspace:4\t134\t0\t30\t36\tworkspace\tok\t-\tworkspace 4\n\
            target\tA\tworkspace:5\t164\t0\t30\t36\tworkspace\tok\tempty\tworkspace 5\n\
            target\tA\tworkspace:6\t194\t0\t30\t36\tworkspace\tok\tempty\tworkspace 6\n\
            target\tA\tworkspace:7\t224\t0\t30\t36\tworkspace\tok\turgent\tworkspace 7\n\
            target\tA\tworkspace:8\t254\t0\t30\t36\tworkspace\tok\tempty\tworkspace 8\n\
            target\tA\tworkspace:9\t284\t0\t30\t36\tworkspace\tok\tempty\tworkspace 9\n\
            target\tA\tworkspace:10\t314\t0\t30\t36\tworkspace\tok\tempty\tworkspace 10\n\
            target\tA\tvolume.name\t540\t0\t10\t36\topen\tok\t-\toutput 55%\n\
            target\tA\tvolume.gauge\t560\t0\t50\t36\tlevel\tok\thover\toutput 55%\n\
            target\tA\tvolume.pct\t620\t0\t30\t36\topen\tok\t-\toutput 55%\n\
            target\tA\ttime.text\t680\t0\t50\t36\topen\tok\t-\t13:29\n\
            target\tA\tnotifications.name\t750\t0\t10\t36\topen\tasks\t-\t2 notifications\n";
        assert_eq!(state_text(Status::Ok, None, &levels, &[], &bars), want);
        // what a bar short of width gave up, in the order it went
        let l = lay_on("A", 603, Edge::Bottom, Status::Ok, &m, &levels, &all, None, &ten());
        let bars = [Shown {
            output: "A",
            scale: 1,
            layout: &l,
            focus: None,
            hover: None,
        }];
        let text = state_text(Status::Ok, None, &levels, &[], &bars);
        assert!(
            text.contains("output\tA\t603\t36\tbottom\t1\n") && text.ends_with("\t2 notifications\ndropped\tA\tvolume.gauge\n"),
            "{text}"
        );
        assert!(!text.contains("out.gauge\t"));
        let l = sheet(573);
        let bars = [Shown {
            output: "A",
            scale: 1,
            layout: &l,
            focus: None,
            hover: None,
        }];
        let text = state_text(Status::Ok, None, &levels_of(&mods(SHEET)), &[], &bars);
        assert!(text.contains("target\tA\tmore\t443\t0\t10\t36\topen\tok\t-\tMore\n"), "{text}");
        assert!(text.ends_with("dropped\tA\tvolume.gauge\ndropped\tA\tvolume.pct\ndropped\tA\twired\ndropped\tA\tbluetooth\ndropped\tA\twifi\ndropped\tA\tvolume\ndropped\tA\tmicrophone\ndropped\tA\tbrightness\ndropped\tA\tkeyboard\n"));
        // every level drawn, pinned or not, in the line's order; the hand's change at once
        let mut levels = levels_of(&mods(SHEET));
        levels.set("volume", 60, 10);
        assert!(state_text(Status::Ok, None, &levels, &[], &bars)
            .starts_with("bar\t1\nstatus\tok\nlevel\twifi\t70\nlevel\tvolume\t60\nlevel\tmicrophone\t40\nlevel\tbrightness\t80\noutput\tA\t"));
        // no output yet, and a broken status
        assert_eq!(state_text(Status::Loading, None, &Levels::default(), &[], &[]), "bar\t1\nstatus\tloading\n");
        assert!(state_text(Status::Error, None, &Levels::default(), &[], &bars).starts_with("bar\t1\nstatus\terror\noutput\tA\t"));
        // every state by its own word
        for state in ["ok", "muted", "off", "missing", "wrong", "asks", "records"] {
            let (l, levels) = in_state(state);
            let bars = [Shown {
                output: "A",
                scale: 1,
                layout: &l,
                focus: None,
                hover: None,
            }];
            assert!(
                state_text(Status::Ok, None, &levels, &[], &bars).contains(&format!("target\tA\tvolume.name\t1050\t0\t10\t36\topen\t{state}\t-\tvolume\n")),
                "{state}"
            );
        }
    }

    #[test]
    fn the_state_file_names_an_output_that_rests_and_gives_it_no_bar() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let bars = [Shown {
            output: "A",
            scale: 1,
            layout: &l,
            focus: None,
            hover: None,
        }];
        let (both, one) = (
            state_text(Status::Ok, None, &levels, &["B"], &bars),
            state_text(Status::Ok, None, &levels, &[], &bars),
        );
        // one line after the levels, before the outputs that have a bar, and nothing else differs
        assert!(both.contains("level\tbrightness\t80\nrest\tB\noutput\tA\t1200\t36\ttop\t1\n"), "{both}");
        assert_eq!(both.replacen("rest\tB\n", "", 1), one);
        assert!(!one.contains("rest\t") && !both.contains("output\tB") && !both.contains("target\tB"));
        // every output at rest, and a name that would break the file
        assert_eq!(
            state_text(Status::Ok, Some("m"), &Levels::default(), &["A", "B\tC"], &[]),
            "bar\t1\nstatus\tok\nmode\tm\nrest\tA\nrest\tB C\n"
        );
    }

    #[test]
    fn a_tab_or_a_line_end_in_a_name_cannot_break_the_state_file() {
        let m = mods(r#"[{"name":"a\tb","group":"g","sign":"x","text":"c\nd","level":5,"pinned":true,"label":"one\ttwo\r\nthree"}]"#);
        let levels = levels_of(&m);
        let l = lay_on(
            "A\tB",
            1000,
            Edge::Bottom,
            Status::Ok,
            &m,
            &levels,
            &[ws(-1, "tab\there", "A\tB", true, true, false), ws(-1, "line\nend", "A\tB", false, false, false)],
            None,
            &ten(),
        );
        let text = state_text(
            Status::Ok,
            None,
            &levels,
            &[],
            &[Shown {
                output: "A\tB",
                scale: 1,
                layout: &l,
                focus: None,
                hover: None,
            }],
        );
        for line in text.lines().skip(2) {
            let want = match line.split('\t').next() {
                Some("output") => 6,
                Some("apps") => 4,
                Some("level") => 3,
                _ => 11,
            };
            assert_eq!(line.split('\t').count(), want, "{line:?}");
        }
        assert_eq!(text.lines().count(), 2 + 1 + 1 + 1 + 1 + 12 + 4);
        assert!(text.contains("\tbottom\t1\n") && text.contains("\tworkspace tab here\n") && text.contains("\tworkspace:line end\t"));
    }

    /// Whether two boxes share a pixel.
    fn over(a: &Rect, b: &Rect) -> bool {
        a.x < b.right() && b.x < a.right() && a.y < b.y + b.h && b.y < a.y + a.h
    }

    #[test]
    fn no_width_panics_or_lays_one_thing_over_another() {
        let odd = r#"[{"name":"a","sign":"a long sign with no group","text":"and a long text","pinned":true,"level":100,"set":true},{"name":"x","group":"time","text":"bold","bold":true,"state":"off"}]"#;
        let mut many = five();
        many.push(ws(17, "17:writing a long name", "A", false, false, true));
        many.push(ws(-1, "notes", "B", false, false, false));
        let prefs = [
            ten(),
            Prefs::new("time wired", 120, "").with_workspaces("10"),
            Prefs::new("volume", 0, "A").with_workspaces("10"),
        ];
        for width in 0..=2400 {
            for (line, status) in [(SHEET, Status::Ok), (odd, Status::Ok), (SHEET, Status::Loading), ("[]", Status::Error)] {
                for p in &prefs {
                    for mode in [None, Some("resize"), Some("a mode with a long name to stand in the bar")] {
                        let m = mods(line);
                        let levels = levels_of(&m);
                        let l = lay_on("A", width, Edge::Top, status, &m, &levels, &many, mode, p);
                        let mut rects: Vec<Rect> = l.targets.iter().map(|t| t.rect).collect();
                        rects.extend(l.fixed.iter().map(|d| match d {
                            Draw::Fill { rect, .. } | Draw::Badge { rect, .. } | Draw::Glyph { rect, .. } | Draw::Icon { rect, .. } => *rect,
                        }));
                        rects.sort_by_key(|r| r.x);
                        for r in &rects {
                            assert!(r.w > 0 && r.h > 0 && r.x >= 0 && r.y >= 0 && r.y + r.h <= 36, "{r:?} at {width}");
                        }
                        for pair in rects.windows(2) {
                            assert!(!over(&pair[0], &pair[1]), "{:?} over {:?} at {width}", pair[0], pair[1]);
                        }
                        // all but the mark stands inside the bar, and the status clear of the tray's room and the edge
                        for t in l.targets.iter().filter(|t| t.kind != Kind::Menu) {
                            assert!(t.rect.right() <= width, "{} past {width}", t.id);
                        }
                        for t in l.targets.iter().filter(|t| !matches!(t.kind, Kind::Menu | Kind::Workspace)) {
                            assert!(t.rect.right() <= width - p.tray_on("A") - 10, "{} at {width}", t.id);
                        }
                        // a frame draws at any width, the pointer and the keys on any target
                        let v = View {
                            hover: Some(width as usize % (l.targets.len() + 1)),
                            focus: Some(width as usize % 7),
                            at: 50,
                            ..view(&levels)
                        };
                        assert!(!l.frame(&v).is_empty());
                    }
                }
            }
        }
    }

    #[test]
    fn malformed_lines_never_panic() {
        let many = five();
        // a line read, laid out, drawn, pressed and keyed, whatever it says
        let run = |line: &str| {
            let Some((modules, _)) = parse_refresh(line) else { return };
            let mut levels = Levels::default();
            levels.said(&modules, 0);
            levels.said(&modules, 60);
            for width in [0, 90, 400, 800, 1920] {
                let l = lay_on(
                    "A",
                    width,
                    Edge::Top,
                    Status::Ok,
                    &modules,
                    &levels,
                    &many,
                    Some("m"),
                    &Prefs::new("a b", 30, "").with_workspaces("10"),
                );
                for i in 0..=l.targets.len() {
                    let v = View {
                        hover: Some(i),
                        focus: Some(i),
                        at: 100,
                        ..view(&levels)
                    };
                    let _ = l.frame(&v);
                    for k in [
                        Key::Tab,
                        Key::BackTab,
                        Key::Left,
                        Key::Right,
                        Key::Up,
                        Key::Down,
                        Key::Home,
                        Key::End,
                        Key::Activate,
                        Key::Escape,
                    ] {
                        let _ = l.key(i, k, &levels);
                    }
                }
                for t in &l.targets {
                    for button in 0..=6 {
                        let p = l.press(t.rect.x as f64 + 0.5, 1.0, button, &levels);
                        if let Some((name, level)) = p.set {
                            assert!((0..=100).contains(&level), "{name} {level}");
                        }
                    }
                }
                let bars = [Shown {
                    output: "A",
                    scale: 1,
                    layout: &l,
                    focus: Some(3),
                    hover: Some(900),
                }];
                assert!(state_text(Status::Ok, Some("m"), &levels, &[], &bars).starts_with("bar\t1\n"));
            }
        };
        let odd = [
            "",
            "[",
            "]",
            "[[]]",
            "[[[[[[[[[[",
            "{}",
            "null",
            "0",
            "\"[]\"",
            "[null,true,1,\"x\",[],{}]",
            r#"[{"name":null}]"#,
            r#"[{"name":"look"}]"#,
            r#"[{"name":"look","fg":7,"alpha":[],"full":{},"light":null,"motion":1}]"#,
            r#"[{"name":"a","sign":"","text":"","cells":0,"level":50,"pinned":true}]"#,
            r#"[{"name":"a","sign":"x","level":1e400,"cells":1e400}]"#,
            r#"[{"name":"a","sign":"x","level":-99999999999999999999,"cells":99999999999999999999,"pinned":true,"set":true}]"#,
            r#"[{"name":"a","sign":"x","level":55.5,"cells":2.5,"pinned":true,"set":true}]"#,
            r#"[{"name":"a","sign":"x","level":9223372036854775807,"cells":9223372036854775807,"pinned":true,"set":true}]"#,
            r#"[{"name":"a","sign":"\ud83d\ude00\u200d\ufe0f\u0301","text":"\u0301\u0301","cells":3,"group":"time","bold":true}]"#,
            r#"[{"name":"a","group":"time","sign":"x"},{"name":"b","group":"time","sign":"y"},{"name":"c","group":"time","sign":"z"}]"#,
            r#"[{"name":"more","sign":"x"},{"name":"menu","sign":"y"},{"name":"workspace:1","sign":"z"},{"name":"logo","sign":"l"}]"#,
            r#"[{"name":"a.b.c","sign":"x","text":"\t\n","cells":400,"level":100,"pinned":true,"set":true,"state":"missing"}]"#,
            r#",[{"name":"a","sign":"x"}],"#,
            r#",,[{"name":"a","sign":"x"}],,"#,
        ];
        for line in odd {
            run(line);
        }
        // every start of the sheet's line, and the line with any one character taken out or made another
        let cuts: Vec<usize> = SHEET.char_indices().map(|(i, _)| i).collect();
        for &i in &cuts {
            run(&SHEET[..i]);
        }
        for pair in cuts.windows(2).step_by(3) {
            let (before, after) = (&SHEET[..pair[0]], &SHEET[pair[1]..]);
            run(&format!("{before}{after}"));
            for other in ["\"", "{", "[", "9", "x", ",", ":", "\u{2501}"] {
                run(&format!("{before}{other}{after}"));
            }
        }
        // the look alone is read from any of them without a panic too
        for &i in cuts.iter().step_by(7) {
            let _ = parse_refresh(&SHEET[i..]);
        }
    }

    #[test]
    fn the_status_is_started_again_later_each_time() {
        let waits: Vec<u64> = (1..=8).map(backoff).collect();
        assert_eq!(waits, [1, 2, 4, 8, 16, 30, 30, 30]);
        assert_eq!(backoff(0), 1);
        assert_eq!(backoff(u32::MAX), 30);
    }

    #[test]
    fn a_ground_is_dark_below_half() {
        assert!(dark_ground(0x28, 0x2a, 0x38) && !dark_ground(0xeb, 0xeb, 0xec));
        assert!(dark_ground(127, 127, 127) && !dark_ground(128, 128, 128), "the line at half");
    }

    #[test]
    fn a_child_is_steady_once_it_has_lived_ten_seconds() {
        assert!(!steady(0) && !steady(9));
        assert!(steady(10) && steady(u64::MAX));
    }

    fn look_of(line: &str) -> Look {
        parse_refresh(line).expect("a line").1
    }

    #[test]
    fn colors_the_alpha_the_pair_and_the_motion_are_read_as_the_environment_has_them() {
        assert_eq!(hex("ff0080"), Some([255, 0, 128]));
        assert_eq!(hex("#000000"), Some([0, 0, 0]));
        assert_eq!(hex(" ABCdef\n"), Some([0xab, 0xcd, 0xef]));
        for bad in ["", "fff", "ff00800", "gg0000", "+f0080", "ff 080", "#"] {
            assert_eq!(hex(bad), None, "{bad:?}");
        }
        assert_eq!((alpha("0.95"), alpha(" 1 "), alpha("0")), (Some(0.95), Some(1.0), Some(0.0)));
        // past its ends it is kept within them
        assert_eq!((alpha("2"), alpha("-0.5")), (Some(1.0), Some(0.0)));
        for bad in ["", "half", "nan", "inf", "0,5", "50%"] {
            assert_eq!(alpha(bad), None, "{bad:?}");
        }
        // one glyph of the pair, the blanks around it dropped
        assert_eq!(
            (pair_glyph("\u{2501}"), pair_glyph(" \u{25b0}\n"), pair_glyph("#")),
            (Some("\u{2501}".into()), Some("\u{25b0}".into()), Some("#".into()))
        );
        for bad in ["", " ", "\u{2501}\u{2501}", "ab", "a\tb", "\u{7}"] {
            assert_eq!(pair_glyph(bad), None, "{bad:?}");
        }
        assert_eq!((motion("yes"), motion(" no "), motion("")), (Some(true), Some(false), None));
        for bad in ["Yes", "1", "true", "off", "maybe"] {
            assert_eq!(motion(bad), None, "{bad:?}");
        }
    }

    #[test]
    fn a_line_says_the_font_a_theme_brings() {
        let said = |font: &str| look_of(&format!(r#"[{{"name":"look","font":{font}}},{{"name":"now","full_text":"12:00"}}]"#)).font;
        assert_eq!(said(r#""Monaspace Krypton 12""#), Some("Monaspace Krypton 12".into()));
        assert_eq!(
            said(r#"" Monaspace Xenon 11 ""#),
            Some("Monaspace Xenon 11".into()),
            "the blanks around it dropped"
        );
        for bad in [r#""""#, r#""  ""#, r#""a\u0007b""#, "12", "null"] {
            assert_eq!(said(bad), None, "{bad}");
        }
        assert_eq!(said(&format!("\"{}\"", "x".repeat(121))), None, "a name past 120 is none");
    }

    #[test]
    fn a_line_says_the_whole_look_first_and_it_is_no_module() {
        let (modules, look) = parse_refresh(SHEET).unwrap();
        assert_eq!(
            look,
            Look {
                fg: Some([0xeb, 0xdb, 0xb2]),
                accent: Some([0xfe, 0x80, 0x19]),
                muted: Some([0x92, 0x83, 0x74]),
                ground: Some([0x28, 0x28, 0x28]),
                lit: Some([0x3c, 0x38, 0x36]),
                attention: Some([0xfa, 0xbd, 0x2f]),
                alert: Some([0xfb, 0x49, 0x34]),
                ink: None,
                alpha: Some(0.95),
                full: Some("\u{2501}".into()),
                light: Some("\u{2500}".into()),
                motion: Some(true),
                font: None,
            }
        );
        assert!(!modules.iter().any(|m| m.name == LOOK));
        // no target, no drop and no level under its name, at any width, though it says a sign and a level as a module would
        let line = SHEET.replacen(
            r#"{"name":"look","#,
            r#"{"name":"look","sign":"L","text":"look","cells":9,"level":50,"pinned":true,"group":"time","#,
            1,
        );
        assert_eq!(mods(&line), mods(SHEET));
        for width in [0, 524, 773, 884, 1200] {
            let l = lay(width, &mods(&line), &five());
            assert_eq!(l, sheet(width), "at {width}");
            assert!(!l.targets.iter().any(|t| t.id.starts_with(LOOK)) && !l.dropped.iter().any(|d| d.starts_with(LOOK)));
        }
        assert_eq!(levels_of(&mods(&line)).level(LOOK), None);
        // alone on its line: a refresh with no module
        assert_eq!(mods(r#"[{"name":"look","fg":"abb2bf"}]"#), vec![]);
    }

    #[test]
    fn a_look_names_the_slots_it_says_and_no_other() {
        let look = look_of(r#"[{"name":"look","ground":"282c34","alpha":"0.5","motion":"no"}]"#);
        assert_eq!(
            look,
            Look {
                ground: Some([0x28, 0x2c, 0x34]),
                alpha: Some(0.5),
                motion: Some(false),
                ..Look::default()
            }
        );
        // a look with nothing in it, a line without one, and of two looks the last, whole
        assert_eq!(look_of(r#"[{"name":"look"}]"#), Look::default());
        assert_eq!(look_of(SHORT), Look::default());
        assert_eq!(look_of("[]"), Look::default());
        let two = look_of(r#"[{"name":"look","fg":"abb2bf","alpha":"0.5"},{"name":"a","sign":"x"},{"name":"look","alert":"e06c75","full":"\u25ae"}]"#);
        assert_eq!(
            two,
            Look {
                alert: Some([0xe0, 0x6c, 0x75]),
                full: Some("\u{25ae}".into()),
                ..Look::default()
            }
        );
        // an object is the look by its name alone, and what is no refresh says no look either
        assert_eq!(
            look_of(r#"[{"name":"Look","fg":"abb2bf"},{"group":"look","fg":"abb2bf"},"look"]"#),
            Look::default()
        );
        assert_eq!(parse_refresh(r#"{"version":1,"click_events":true}"#), None);
        assert_eq!(parse_refresh("["), None);
    }

    #[test]
    fn a_slot_a_look_gets_wrong_is_left_and_the_others_are_taken() {
        // too short, not hex, a number, null: left; with a # or blanks around it, as the environment takes it
        let look = look_of(
            r##"[{"name":"look","fg":"abb2b","accent":"gggggg","muted":7,"ground":null,"lit":"#3E4451","attention":" e06c75 ","alert":"red","alpha":"half",
                "full":"\u2501\u2501","light":"","motion":"maybe"}]"##,
        );
        assert_eq!(
            look,
            Look {
                lit: Some([0x3e, 0x44, 0x51]),
                attention: Some([0xe0, 0x6c, 0x75]),
                ..Look::default()
            }
        );
        // every value is a string, as the environment's are: a number or a boolean is none
        let said = |key: &str, value: &str| look_of(&format!(r#"[{{"name":"look","{key}":{value}}}]"#));
        assert_eq!(
            (
                said("alpha", r#""1.5""#).alpha,
                said("alpha", r#""-1""#).alpha,
                said("alpha", r#"" 0.25 ""#).alpha
            ),
            (Some(1.0), Some(0.0), Some(0.25))
        );
        for bad in [r#""nan""#, r#""inf""#, r#""""#, "0.5", "true", "null", r#"["0.5"]"#] {
            assert_eq!(said("alpha", bad).alpha, None, "{bad}");
        }
        assert_eq!(
            (said("motion", r#""no""#).motion, said("motion", "false").motion, said("motion", "0").motion),
            (Some(false), None, None)
        );
        assert_eq!(
            (said("full", r#""\u25b0""#).full, said("full", "7").full, said("light", r#"" \u25b1 ""#).light),
            (Some("\u{25b0}".into()), None, Some("\u{25b1}".into()))
        );
        assert_eq!(
            (said("alert", r#""fb4934""#).alert, said("alert", "16468276").alert),
            (Some([0xfb, 0x49, 0x34]), None)
        );
        // the ink is a color as the others are; left out, empty or wrong it is none, and the ground stands for it
        assert_eq!(said("ink", r#""1F2430""#).ink, Some([0x1f, 0x24, 0x30]));
        assert_eq!(look_of(SHEET).ink, None);
        for bad in [r#""""#, r#""1f243""#, r#""ground""#, "2041904", "null"] {
            assert_eq!(said("ink", bad).ink, None, "{bad}");
        }
    }

    #[test]
    fn the_binding_mode_is_sways_and_default_is_none() {
        let of = |s: &str| mode(&serde_json::from_str(s).unwrap());
        assert_eq!(of(r#"{"name":"resize"}"#), Some("resize".into()));
        assert_eq!(of(r#"{"name":"default"}"#), None);
        // a name is taken as it is, markup too
        assert_eq!(of(r#"{"name":"<b>move</b> it"}"#), Some("<b>move</b> it".into()));
        for none in [r#"{"name":""}"#, r#"{"name":7}"#, r#"{"success":false}"#, "null", "[]"] {
            assert_eq!(of(none), None, "{none}");
        }
    }

    #[test]
    fn a_binding_mode_names_the_key_that_leaves_it() {
        // the shipped config's resize mode: Return and Escape both go back, Escape is said
        let shipped = include_str!("../../../template/.config/sway/config");
        assert_eq!(mode_exit(shipped, "resize").as_deref(), Some("Esc"));
        assert_eq!(mode_words("resize", Some("Esc")), "resize \u{b7} Esc");
        // a mode left by Return alone, flags before its name and its keys; a mode the config does not hold says none
        let own = "mode --pango_markup \"move\" {\n    bindsym --to-code h move left\n    bindsym --release Return mode \"default\"\n}\nbindsym $mod+m mode \"move\"\n";
        assert_eq!(mode_exit(own, "move").as_deref(), Some("Enter"));
        assert_eq!(mode_exit(own, "resize"), None);
        assert_eq!(mode_words("move", None), "move");
    }

    /// The sheet's bar on A in a binding mode.
    fn in_mode(width: i32, status: Status, mode: &str, workspaces: &[Workspace]) -> Layout {
        let m = mods(SHEET);
        lay_on("A", width, Edge::Top, status, &m, &levels_of(&m), workspaces, Some(mode), &ten())
    }

    /// The mode's name as it stands: where its first glyph is, and the glyphs drawn.
    fn mode_said(l: &Layout) -> Option<(i32, String)> {
        let said: Vec<(i32, &str)> = l
            .fixed
            .iter()
            .filter_map(|d| match d {
                Draw::Glyph {
                    rect,
                    text,
                    tone: Tone::Attention,
                    ..
                } => Some((rect.x, text.as_str())),
                _ => None,
            })
            .collect();
        said.first().map(|first| (first.0, said.iter().map(|s| s.1).collect()))
    }

    #[test]
    fn a_binding_mode_stands_three_cells_before_the_status_in_the_attention_color_and_is_no_target() {
        let (with, without) = (in_mode(1200, Status::Ok, "resize", &five()), sheet(1200));
        // the status starts at 740: plain text that ends at 710, a glyph a cell, no fill behind it
        assert_eq!(mode_said(&with), Some((650, "resize".into())));
        assert_eq!(with.fixed[0], glyph(Rect::new(650, 0, 10, 36), "r", Tone::Attention));
        assert_eq!(with.fixed.len(), 6, "six glyphs");
        assert_eq!(mode_said(&without), None);
        // no target: every target is where it was, the pointer reaches nothing there and the keys pass it by
        assert_eq!((&with.targets, &with.dropped), (&without.targets, &without.dropped));
        let levels = Levels::default();
        assert_eq!((with.hit(660.0, 10.0), with.press(660.0, 10.0, 1, &levels)), (None, Press::default()));
        assert_eq!(with.key(10, Key::Tab, &levels), KeyAct::Focus(11));
        assert_eq!(with.targets[11].id, "wired.name");
        // a name with markup in it is plain text
        assert_eq!(mode_said(&in_mode(1200, Status::Ok, "<b>r</b>", &five())), Some((630, "<b>r</b>".into())));
        // before the first line and after a break it stands too, three cells before the note
        for status in [Status::Loading, Status::Error] {
            assert_eq!(mode_said(&in_mode(1200, status, "resize", &five())), Some((1080, "resize".into())));
        }
        // a workspace past the tenth makes the run longer and moves no mode
        let mut all = five();
        all.push(ws(11, "11", "A", false, false, false));
        assert_eq!(mode_said(&in_mode(1200, Status::Ok, "resize", &all)), Some((650, "resize".into())));
    }

    #[test]
    fn a_bar_dragged_by_its_ground_lands_at_the_edge_of_the_half_it_is_let_go_in() {
        // a bar of 36 at the top of a screen 1080 high: the pointer in its own frame, down the screen
        assert_eq!(dropped(Edge::Top, 20.0, 36, 1080), Edge::Top);
        assert_eq!(dropped(Edge::Top, 539.0, 36, 1080), Edge::Top);
        assert_eq!(dropped(Edge::Top, 540.0, 36, 1080), Edge::Bottom);
        assert_eq!(dropped(Edge::Top, 1079.0, 36, 1080), Edge::Bottom);
        // at the bottom its frame begins 1044 down: above the bar the pointer is under 0
        assert_eq!(dropped(Edge::Bottom, 10.0, 36, 1080), Edge::Bottom);
        assert_eq!(dropped(Edge::Bottom, -504.0, 36, 1080), Edge::Bottom);
        assert_eq!(dropped(Edge::Bottom, -505.0, 36, 1080), Edge::Top);
        assert_eq!(dropped(Edge::Bottom, -1044.0, 36, 1080), Edge::Top);
        // the drop is a click for spark-shell under the bar's own name, the edge its instance
        let click = stand_at(Edge::Bottom);
        assert_eq!((click.name.as_str(), click.instance.as_str(), click.button), ("bar", "bottom", 1));
        assert_eq!(stand_at(Edge::Top).instance, "top");
        assert!(
            click_line(&click, true).contains(r#""name":"bar","instance":"bottom","button":1"#),
            "{}",
            click_line(&click, true)
        );
    }

    #[test]
    fn a_dragged_bars_guide_is_at_the_other_edge_while_a_drop_would_stand_it_there() {
        // a bar at the top: no line with the pointer in the upper half, one at the bottom from the middle down
        assert_eq!(guide_at(Edge::Top, 20.0, 36, 1080), None);
        assert_eq!(guide_at(Edge::Top, 539.0, 36, 1080), None);
        assert_eq!(guide_at(Edge::Top, 540.0, 36, 1080), Some(Edge::Bottom));
        assert_eq!(guide_at(Edge::Top, 1079.0, 36, 1080), Some(Edge::Bottom));
        // a bar at the bottom: none in the lower half, one at the top above the middle
        assert_eq!(guide_at(Edge::Bottom, 10.0, 36, 1080), None);
        assert_eq!(guide_at(Edge::Bottom, -504.0, 36, 1080), None);
        assert_eq!(guide_at(Edge::Bottom, -505.0, 36, 1080), Some(Edge::Top));
        assert_eq!(guide_at(Edge::Bottom, -1044.0, 36, 1080), Some(Edge::Top));
        // never at the bar's own edge; and the line's edge, or with no line the bar's own, is where a drop stands the
        // bar: at every row, from either edge
        for edge in [Edge::Top, Edge::Bottom] {
            for row in -1100..1100 {
                let line = guide_at(edge, row as f64, 36, 1080);
                assert_ne!(line, Some(edge), "{edge:?} {row}");
                assert_eq!(line.unwrap_or(edge), dropped(edge, row as f64, 36, 1080), "{edge:?} {row}");
            }
        }
        assert_eq!(GUIDE, 3);
    }

    #[test]
    fn a_dragged_bars_copy_stands_under_the_pointer_where_the_bar_was_pressed() {
        // pressed at its row 20 and not yet moved: the copy stands where the bar does, at either edge
        assert_eq!(follow_top(Edge::Top, 20.0, 20.0, 36, 1080), 0);
        assert_eq!(follow_top(Edge::Bottom, 20.0, 20.0, 36, 1080), 1044);
        // it goes with the pointer, row for row
        assert_eq!(follow_top(Edge::Top, 320.0, 20.0, 36, 1080), 300);
        assert_eq!(follow_top(Edge::Bottom, -280.0, 20.0, 36, 1080), 744);
        // and never past the screen's edges, wherever the pointer goes
        assert_eq!(follow_top(Edge::Top, -50.0, 20.0, 36, 1080), 0);
        assert_eq!(follow_top(Edge::Top, 5000.0, 20.0, 36, 1080), 1044);
        assert_eq!(follow_top(Edge::Bottom, -5000.0, 20.0, 36, 1080), 0);
        assert_eq!(follow_top(Edge::Bottom, 500.0, 20.0, 36, 1080), 1044);
        // let go at the other edge, the copy is where the bar will stand: from either edge, on the last row it
        // reaches before a drop
        assert_eq!(
            (follow_top(Edge::Top, 1079.0, 20.0, 36, 1080), dropped(Edge::Top, 1079.0, 36, 1080)),
            (1044, Edge::Bottom)
        );
        assert_eq!(
            (follow_top(Edge::Bottom, -1044.0, 20.0, 36, 1080), dropped(Edge::Bottom, -1044.0, 36, 1080)),
            (0, Edge::Top)
        );
        // a screen shorter than the bar: its top, never under it
        assert_eq!(follow_top(Edge::Top, 10.0, 0.0, 36, 20), 0);
    }

    /// The sheet's line with what plays in it, before the output (none: nothing plays); and with the word that the pad
    /// stands on the bar with so many windows.
    fn playing(title: Option<&str>, pad: Option<i32>) -> Vec<Module> {
        let mut line = SHEET.to_string();
        if let Some(title) = title {
            let media = format!(
                r#"{{"name":"media","group":"sound","sign":"\u25b6","text":"{title}","cells":{},"bold":false,"state":"ok","set":false,"pinned":false,"label":"playing"}},{{"name":"volume""#,
                title.chars().count()
            );
            line = line.replacen(r#"{"name":"volume""#, &media, 1);
        }
        if let Some(n) = pad {
            let room = format!(
                r#"{{"name":"room","group":"pad","sign":"","text":"","cells":{n},"bold":false,"state":"ok","set":false,"pinned":false,"label":"the pad on the bar"}},{{"name":"wired""#
            );
            line = line.replacen(r#"{"name":"wired""#, &room, 1);
        }
        mods(&line)
    }

    /// What the bar says of what plays: its title as drawn, none when it is left out. One that rolls is as it
    /// stands with no motion: cut to its window.
    fn title(l: &Layout) -> Option<String> {
        l.targets.iter().find(|t| t.id == "media.text").map(|t| match &t.what {
            What::Text { glyphs, .. } => glyphs.concat(),
            What::Roll { glyphs, .. } => crate::roll::cut(glyphs, (t.rect.w / M.cell) as usize).concat(),
            _ => String::new(),
        })
    }

    /// What plays alone before the time, its title in a window of 24 cells, playing or paused.
    fn window_of(title: &str, state: &str) -> Vec<Module> {
        mods(&format!(
            r#"[{{"name":"media","group":"now","sign":"\u25b6","text":"{title}","cells":24,"state":"{state}","toggle":true}},{{"name":"wired","group":"network","sign":"\u21c5"}},{{"name":"time","group":"time","text":"13:29","cells":5,"bold":true}}]"#
        ))
    }

    /// What a frame draws in a part's cells, left to right.
    fn drawn_in(l: &Layout, id: &str, v: &View) -> String {
        let r = rect_of(l, id);
        let mut cells: Vec<(i32, String)> = l
            .frame(v)
            .into_iter()
            .filter_map(|d| match d {
                Draw::Glyph { rect, text, .. } if rect.x >= r.x && rect.x < r.right() => Some((rect.x, text)),
                _ => None,
            })
            .collect();
        cells.sort();
        cells.into_iter().map(|(_, g)| g).collect()
    }

    #[test]
    fn what_plays_keeps_a_window_of_its_cells_and_a_longer_title_rolls_in_it() {
        const TRACK: &str = "A Love Supreme, Pt. 1 - Acknowledgement";
        let (short, long) = (lay(1200, &window_of("Blue in Green", "ok"), &[]), lay(1200, &window_of(TRACK, "ok"), &[]));
        // the sign and what stands beside it are where they were, whatever the title's length
        for id in ["media.name", "wired.name", "time.text"] {
            assert_eq!(rect_of(&short, id), rect_of(&long, id), "{id}");
        }
        assert_eq!((rect_of(&short, "media.text").w, rect_of(&long, "media.text").w), (13 * M.cell, 24 * M.cell));
        assert!(matches!(&target(&long, "media.text").what, What::Roll { glyphs, module } if glyphs.len() == 39 && module == "media"));
        assert!(matches!(target(&short, "media.text").what, What::Text { .. }));
        // it rolls by the time since a line said it: at rest for two seconds, then a cell each quarter of one
        let levels = Levels::default();
        let mut rolls = crate::roll::Rolls::new();
        rolls.said(&window_of(TRACK, "ok"), 1000);
        let at = |ms: u64| {
            drawn_in(
                &long,
                "media.text",
                &View {
                    at: ms,
                    rolls: &rolls,
                    ..view(&levels)
                },
            )
        };
        assert_eq!(at(1000), "A Love Supreme, Pt. 1 - ");
        assert_eq!(at(2999), "A Love Supreme, Pt. 1 - ");
        assert_eq!(at(3000), " Love Supreme, Pt. 1 - A");
        assert_eq!(at(3000 + 8 * 250), "preme, Pt. 1 - Acknowled");
        assert_eq!(at(3000 + 17 * 250), ". 1 - Acknowledgement   ", "its end, and the gap before it comes round");
        assert_eq!(
            long.next_roll(&View {
                at: 1000,
                rolls: &rolls,
                ..view(&levels)
            }),
            Some(2000)
        );
        assert_eq!(
            long.next_roll(&View {
                at: 3100,
                rolls: &rolls,
                ..view(&levels)
            }),
            Some(150)
        );
        assert_eq!(
            short.next_roll(&View {
                at: 3100,
                rolls: &rolls,
                ..view(&levels)
            }),
            None,
            "a title that fits asks for no frame"
        );
        // with no motion it never rolls: cut, the last cell an ellipsis; and no frame is asked for
        let still = View {
            motion: false,
            at: 5000,
            rolls: &rolls,
            ..view(&levels)
        };
        assert_eq!(drawn_in(&long, "media.text", &still), format!("A Love Supreme, Pt. 1 -{ELLIPSIS}"));
        assert_eq!(long.next_roll(&still), None);
        // paused it stands cut too, and a title a cell or two too long is cut, never rolled
        let paused = lay(1200, &window_of(TRACK, "muted"), &[]);
        assert_eq!(title(&paused), Some(format!("A Love Supreme, Pt. 1 -{ELLIPSIS}")));
        assert!(matches!(target(&paused, "media.text").what, What::Text { .. }));
        let near = lay(1200, &window_of("Twenty-six cells of title!", "ok"), &[]);
        assert_eq!(title(&near), Some(format!("Twenty-six cells of tit{ELLIPSIS}")));
        assert!(matches!(target(&near, "media.text").what, What::Text { .. }));
        assert_eq!(rect_of(&near, "media.name"), rect_of(&long, "media.name"));
    }

    const LONG: &str = "A long artist name - A title!!";

    #[test]
    fn what_plays_cuts_its_title_before_the_pads_room_goes() {
        // the pad's least room at 36 px: its grip and one cell, 56, and two for their rounding
        let least = 58;
        assert_eq!(LONG.chars().count(), 30);
        // a short title stands whole, and the room is what the status leaves
        let l = lay(1200, &playing(Some("Song"), None), &five());
        assert_eq!((l.apps.w, title(&l).as_deref(), l.dropped.len()), (276, Some("Song"), 0));
        // a long one is cut, with the pad elsewhere too: the room a pad dragged here needs stays, and nothing else leaves
        let l = lay(1200, &playing(Some(LONG), None), &five());
        let said = title(&l).unwrap();
        assert!(l.apps.w >= least && l.apps.w < least + 10, "{}", l.apps.w);
        assert!(
            said.ends_with(ELLIPSIS) && LONG.starts_with(said.trim_end_matches(ELLIPSIS)) && said.chars().count() == 25,
            "{said}"
        );
        assert_eq!(l.dropped, Vec::<String>::new());
        assert!(l.targets.iter().any(|t| t.id == "volume.pct"), "the output keeps its number");
        // with one window on a pad that stands here the title is cut the same; with three it leaves a cell for each
        let on = lay(1200, &playing(Some(LONG), Some(1)), &five());
        assert_eq!((title(&on), on.apps.w, on.dropped.len()), (title(&l), l.apps.w, 0));
        let three = lay(1200, &playing(Some(LONG), Some(3)), &five());
        assert!(
            three.apps.w >= least + 2 * 36 && title(&three).unwrap().chars().count() == 18,
            "{} {:?}",
            three.apps.w,
            title(&three)
        );
        // and no more than three: a pad with nine windows folds them while a title shows
        assert_eq!(lay(1200, &playing(Some(LONG), Some(9)), &five()).apps.w, three.apps.w);
        // a bar too narrow for four cells of it: the sign alone, play and pause, said in the state
        let l = lay(981, &playing(Some(LONG), None), &five());
        assert_eq!((title(&l), l.dropped.as_slice()), (None, ["media.text".to_string()].as_slice()));
        assert!(l.targets.iter().any(|t| t.id == "media.name") && l.apps.w >= least, "{}", l.apps.w);
        assert!(title(&lay(982, &playing(Some(LONG), None), &five())).is_some(), "four cells of it");
        // narrower still, the sign stays: the output's gauge and number leave first, and the sign leaves in the
        // overflow order, as any module does, with the dots
        let l = lay(863, &playing(Some(LONG), None), &five());
        assert_eq!(l.dropped, ["media.text", "volume.gauge"]);
        assert!(l.targets.iter().any(|t| t.id == "media.name"));
        let l = lay(700, &playing(Some(LONG), None), &five());
        assert_eq!(l.dropped, ["media.text", "volume.gauge", "volume.pct", "wired", "bluetooth", "wifi", "media"]);
        assert!(l.find(MORE).is_some());
        // nothing plays: every bar as it was
        assert_eq!(sheet(1200).apps, Rect::new(354, 0, 356, 36));
    }

    #[test]
    fn what_plays_title_costs_no_one_else_their_place() {
        // the title gives way first: with it, the bar is the bar with play and pause alone
        for width in (600..=2000).step_by(20) {
            for pad in [None, Some(1), Some(3)] {
                let quiet = lay(width, &playing(Some(""), pad), &five());
                let needs = 58 + (pad.unwrap_or(1) - 1) * 36;
                for n in [0, 1, 4, 5, 12, 30] {
                    let l = lay(width, &playing(Some(&LONG[..n]), pad), &five());
                    let at = format!("{width} wide, {n} cells, pad {pad:?}");
                    // the pad has the room it needs, wherever the bar had it with nothing playing
                    assert!(l.apps.w >= needs.min(quiet.apps.w), "{at}: {} of {}", l.apps.w, quiet.apps.w);
                    // nothing else left the bar for it
                    let others = |l: &Layout| l.dropped.iter().filter(|d| !d.starts_with("media")).cloned().collect::<Vec<_>>();
                    assert_eq!(others(&l), others(&quiet), "{at}");
                    // and nothing at its right moved
                    for t in quiet
                        .targets
                        .iter()
                        .filter(|t| ["volume.name", "volume.pct", "time.text"].contains(&t.id.as_str()))
                    {
                        assert_eq!(l.targets.iter().find(|x| x.id == t.id).map(|x| x.rect), Some(t.rect), "{at}: {}", t.id);
                    }
                }
            }
        }
    }

    #[test]
    fn the_pads_least_room_holds_its_grip_and_a_cell_at_every_text_size() {
        // the pad's own lengths (component/winpad, pad.rs): 20 and 36 at 16 px of text, rounded; the bar is 2.25 times its text high
        for px in 8..=40 {
            let h = (px as f64 * 2.25).round() as i32;
            let (lead, tool) = ((20.0 * px as f64 / 16.0 + 0.5) as i32, (36.0 * px as f64 / 16.0 + 0.5) as i32);
            assert!((h * 14 + 8) / 9 + 2 >= lead + tool, "{px} px: {} under {}", (h * 14 + 8) / 9 + 2, lead + tool);
        }
        // a character wider than a cell is fitted to its cell, never drawn over its neighbors
        assert!(wide("\u{65e5}") && wide("\u{1f3b5}") && !wide("a") && !wide("\u{25b6}") && !wide("\u{2026}"));
    }

    #[test]
    fn the_room_for_the_pads_windows_is_after_the_run() {
        // the run ends at 344 and the status starts at 740: from one cell after the run to three before the status
        assert_eq!(sheet(1200).apps, Rect::new(354, 0, 356, 36));
        // a mode's name takes the room's end, and a cell before it
        assert_eq!(in_mode(1200, Status::Ok, "resize", &five()).apps, Rect::new(354, 0, 286, 36));
        // a longer run leaves less, a status that fits whole none, and with no status the room goes to the edge's
        let mut all = five();
        all.push(ws(11, "11", "A", false, false, false));
        assert_eq!(lay(1200, &mods(SHEET), &all).apps, Rect::new(384, 0, 326, 36));
        assert_eq!(sheet(834).apps, Rect::new(354, 0, 0, 36));
        assert_eq!(lay(1200, &[], &five()).apps, Rect::new(354, 0, 836, 36));
        // the state file says it for each bar, after its output
        let l = sheet(1200);
        let bars = [Shown {
            output: "A",
            scale: 1,
            layout: &l,
            focus: None,
            hover: None,
        }];
        let text = state_text(Status::Ok, None, &Levels::default(), &[], &bars);
        assert!(text.contains("output\tA\t1200\t36\ttop\t1\napps\tA\t354\t356\ntarget\tA\tmenu\t"), "{text}");
    }

    /// v0.166: while windows wait on a pad whose place is the bar, the line says so (PAD_ROOM) and the bar keeps the
    /// pad's grip and one cell, 56 px at 36 high, before its own numbers, gauges and modules: the pad never leaves the
    /// bar for want of room. Nothing is drawn for it, and with no such module the bar is as it was.
    #[test]
    fn the_bar_keeps_the_pads_room_while_the_pad_stands_on_it() {
        let room = SHEET.replacen(
            r#"{"name":"wired""#,
            r#"{"name":"room","group":"pad","sign":"","text":"","cells":0,"bold":false,"state":"ok","set":false,"pinned":false,"label":"1 minimized windows on the bar"},{"name":"wired""#,
            1,
        );
        let need = 20 + 36;
        for width in [834, 900, 950, 1000, 1200] {
            let kept = lay(width, &mods(&room), &five());
            assert!(kept.apps.w >= need, "{width}: the pad's room is {} px", kept.apps.w);
            assert!(!kept.targets.iter().any(|t| t.name == "room"), "{width}: nothing is drawn for it");
        }
        // where the sheet already leaves the room, nothing of the bar's leaves for it
        assert_eq!(lay(1200, &mods(&room), &five()).dropped, sheet(1200).dropped);
        // at 834 the sheet leaves none: the bar's own parts leave first
        assert_eq!(sheet(834).apps.w, 0);
        assert!(lay(834, &mods(&room), &five()).dropped.len() > sheet(834).dropped.len());
    }

    /// v0.176: with the pad elsewhere, a mode's name took the room the pad lands in when it is dragged to the bar, all of
    /// it on a bar short of width. It takes its own cells and one before them, never the pad's grip and a cell.
    #[test]
    fn a_mode_takes_its_own_width_and_never_the_pads_least_room_while_the_pad_stands_elsewhere() {
        let need = 20 + 36;
        for width in 0..=1300 {
            let plain = sheet(width);
            for mode in ["resize", "a mode with a long name to stand in the bar here"] {
                let l = in_mode(width, Status::Ok, mode, &five());
                assert!(l.apps.w >= plain.apps.w.min(need), "{width}, {mode}: {} px of {}", l.apps.w, plain.apps.w);
                // what the name takes is its glyphs' cells and the one before them, no more
                let taken = mode_said(&l).map_or(0, |(_, said)| (glyphs(&said).len() as i32 + 1) * 10);
                assert_eq!(l.apps.w, plain.apps.w - taken, "{width}, {mode}");
                assert_eq!((&l.targets, &l.dropped), (&plain.targets, &plain.dropped), "{width}, {mode}");
            }
        }
        // with room for both, resize stands whole and the room ends a cell before it, as before
        assert_eq!(mode_said(&in_mode(1200, Status::Ok, "resize", &five())), Some((650, "resize".into())));
        assert_eq!(in_mode(1200, Status::Ok, "resize", &five()).apps, Rect::new(354, 0, 286, 36));
    }

    #[test]
    fn a_mode_and_a_reminder_leave_the_pads_room_while_the_pad_stands_on_the_bar() {
        // the sheet with the pad's room, and the same with a reminder due before the seat's
        let sheet = SHEET.replacen(r#"{"name":"wired""#, r#"{"name":"room","group":"pad"},{"name":"wired""#, 1);
        let asks = r#"{"name":"reminder","group":"tasks","sign":"!","state":"asks"},{"name":"brightness""#;
        let (room, due) = (mods(&sheet), mods(&sheet.replacen(r#"{"name":"brightness""#, asks, 1)));
        assert_eq!(due.len(), room.len() + 1);
        let at = |width: i32, m: &[Module], mode| lay_on("A", width, Edge::Top, Status::Ok, m, &levels_of(m), &five(), mode, &ten());
        let need = 20 + 36;
        for width in 0..=1300 {
            let least = at(width, &room, None).apps.w.min(need);
            assert!(width < 834 || least == need, "{width}");
            for m in [&room, &due] {
                let plain = at(width, m, None);
                assert!(plain.apps.w >= least, "{width}: {} px", plain.apps.w);
                for mode in ["resize", "a mode with a long name to stand in the bar here"] {
                    let l = at(width, m, Some(mode));
                    assert!(l.apps.w >= least, "{width}, {mode}: {} px", l.apps.w);
                    assert_eq!((&l.targets, &l.dropped), (&plain.targets, &plain.dropped), "{width}, {mode}");
                }
            }
        }
        // with the width for both, the mode stands whole and the pad's room ends one cell before it
        assert_eq!(
            mode_said(&at(1200, &room, Some("resize"))),
            mode_said(&in_mode(1200, Status::Ok, "resize", &five()))
        );
        assert_eq!(at(1200, &room, Some("resize")).apps, Rect::new(354, 0, 286, 36));
    }

    #[test]
    fn a_mode_is_cut_at_its_end_and_takes_nothing_from_the_status() {
        // the status starts at 740 on the 1200 bar: a long name has the room from the pad's least room's end (412) to
        // 710, whole glyphs only
        let long = "a mode with a long name to stand in the bar here";
        let l = in_mode(1200, Status::Ok, long, &five());
        let (x, said) = mode_said(&l).unwrap();
        assert_eq!((x, said.as_str()), (430, &long[..28]));
        assert_eq!(l.targets, sheet(1200).targets);
        // the status is fitted as if there were no mode: at 834 it fits whole and leaves the mode no room
        let l = in_mode(834, Status::Ok, "resize", &five());
        assert_eq!((mode_said(&l), l.dropped.len()), (None, 0));
        // the pad's least room and seven cells more, and the mode stands whole; one pixel less and its last glyph is cut
        assert_eq!(mode_said(&in_mode(972, Status::Ok, "resize", &five())), Some((422, "resize".into())));
        assert_eq!(mode_said(&in_mode(971, Status::Ok, "resize", &five())), Some((431, "resiz".into())));
        // at any width the status with a mode is the status without one
        for width in 0..=1300 {
            for status in [Status::Ok, Status::Loading, Status::Error] {
                let with = in_mode(width, status, long, &five());
                let without = lay_with(width, status, &mods(SHEET), &five(), &ten());
                assert_eq!((&with.targets, &with.dropped), (&without.targets, &without.dropped), "at {width}");
                let rest: Vec<&Draw> = with.fixed.iter().filter(|d| !matches!(d, Draw::Glyph { tone: Tone::Attention, .. })).collect();
                assert_eq!(rest, without.fixed.iter().collect::<Vec<_>>(), "at {width}");
            }
        }
    }

    #[test]
    fn the_state_file_says_the_mode_while_one_is_on() {
        let l = in_mode(1200, Status::Ok, "resize", &five());
        let bars = [Shown {
            output: "A",
            scale: 1,
            layout: &l,
            focus: None,
            hover: None,
        }];
        let levels = Levels::default();
        let (on, off) = (
            state_text(Status::Ok, Some("resize"), &levels, &[], &bars),
            state_text(Status::Ok, None, &levels, &[], &bars),
        );
        // one line after the status, and nothing else differs: the mode is no target
        assert!(on.starts_with("bar\t1\nstatus\tok\nmode\tresize\noutput\tA\t1200\t36\ttop\t1\n"));
        assert_eq!(on.replacen("mode\tresize\n", "", 1), off);
        assert!(!off.contains("mode"));
        // with no output yet, and a name that would break the file
        assert_eq!(
            state_text(Status::Loading, Some("resize"), &levels, &[], &[]),
            "bar\t1\nstatus\tloading\nmode\tresize\n"
        );
        assert_eq!(
            state_text(Status::Error, Some("re\tsize\r\nnow"), &levels, &[], &[]),
            "bar\t1\nstatus\terror\nmode\tre size  now\n"
        );
    }

    #[test]
    fn a_modules_sign_number_and_text_wait_for_the_release_and_a_gauge_acts_at_the_press() {
        let l = sheet(1200);
        let waits = |id: &str| l.waits(l.find(id).unwrap());
        assert!(waits("volume.name") && waits("volume.pct") && waits("keyboard.text") && waits("time.text"));
        assert!(!waits("volume.gauge"), "a gauge sets its level where the button goes down");
        assert!(!waits("menu") && !l.waits(1), "the mark and a workspace are the bar's own");
        assert_eq!(l.part(l.find("volume.pct").unwrap()), Some(("volume", "pct")));
        assert_eq!((l.part(0), l.part(1), l.part(999)), (None, None, None));
        // let go where it went down: the click on that part, by its id, the place in it as it was pressed
        let levels = levels_of(&mods(SHEET));
        let click = send(l.click_on("volume.name", 3, 7, &levels).act);
        assert_eq!(
            (click.name.as_str(), click.instance.as_str(), click.button, click.relative_x, click.relative_y),
            ("volume", "name", 1, 3, 7)
        );
        // a part a new line took off the bar: nothing
        assert_eq!(l.click_on("media.text", 1, 1, &levels), Press::default());
    }

    #[test]
    fn ctrl_and_an_arrow_step_the_module_and_f9_is_the_right_button_on_it() {
        assert_eq!(Key::of_sym(0xff51, false).map(|k| k.with_ctrl(true)), Some(Key::MoveLeft));
        assert_eq!(Key::of_sym(0xff53, false).map(|k| k.with_ctrl(true)), Some(Key::MoveRight));
        assert_eq!(Key::of_sym(0xff53, false).map(|k| k.with_ctrl(false)), Some(Key::Right));
        assert_eq!(
            Key::of_sym(0xff52, false).map(|k| k.with_ctrl(true)),
            Some(Key::Up),
            "Ctrl changes the two arrows alone"
        );
        assert_eq!((Key::of_sym(0xffc6, false), Key::of_evdev(67, false)), (Some(Key::Actions), Some(Key::Actions)));
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let on = |id: &str| l.find(id).unwrap();
        assert_eq!(
            l.key(on("microphone.name"), Key::MoveLeft, &levels),
            KeyAct::Step {
                module: "microphone".into(),
                left: true
            }
        );
        assert_eq!(
            l.key(on("volume.gauge"), Key::MoveRight, &levels),
            KeyAct::Step {
                module: "volume".into(),
                left: false
            },
            "on any part of the module"
        );
        assert_eq!(l.key(on("menu"), Key::MoveLeft, &levels), KeyAct::Nothing);
        assert_eq!(l.key(on("menu"), Key::Actions, &levels), KeyAct::Nothing);
        match l.key(on("keyboard.text"), Key::Actions, &levels) {
            KeyAct::Do { press, leave } => {
                let click = send(press.act);
                assert_eq!((click.name.as_str(), click.button, leave, press.set), ("keyboard", 3, true, None));
            }
            other => panic!("F9 on a module: {other:?}"),
        }
    }

    #[test]
    fn a_drag_draws_its_module_dim_in_place_a_line_where_it_lands_and_a_copy_under_the_pointer() {
        let l = sheet(1200);
        let levels = levels_of(&mods(SHEET));
        let mic = rect_of(&l, "microphone.name");
        let drag = Dragged {
            names: vec!["microphone".into()],
            dx: -30,
            line: Some(500),
        };
        let frame = l.frame(&View {
            drag: Some(&drag),
            ..view(&levels)
        });
        let glyphs: Vec<(i32, Tone)> = frame
            .iter()
            .filter_map(|d| match d {
                Draw::Glyph { rect, text, tone, .. } if text == "\u{25c9}" => Some((rect.x, *tone)),
                _ => None,
            })
            .collect();
        assert_eq!(
            glyphs,
            [(mic.x, Tone::Dim), (mic.x - 30, Tone::Text)],
            "in its place dim, then the copy as far as the pointer went"
        );
        let fills: Vec<(Rect, Tone)> = frame
            .iter()
            .filter_map(|d| match d {
                Draw::Fill { rect, tone } if matches!(tone, Tone::Accent | Tone::Lit) => Some((*rect, *tone)),
                _ => None,
            })
            .collect();
        let chip = l.boxed(Rect::new(mic.x - M.cell / 2 - 30, 0, mic.w + M.cell, M.height));
        assert!(
            fills.contains(&(Rect::new(500 - GUIDE / 2, M.inset(), GUIDE, M.height - 2 * M.inset()), Tone::Accent)),
            "{fills:?}"
        );
        assert!(fills.contains(&(chip, Tone::Lit)), "{fills:?}");
        // no line while a drop would move nothing, and the copy never leaves the bar
        let drag = Dragged {
            names: vec!["microphone".into()],
            dx: -100_000,
            line: None,
        };
        let frame = l.frame(&View {
            drag: Some(&drag),
            ..view(&levels)
        });
        let lit: Vec<Rect> = frame
            .iter()
            .filter_map(|d| match d {
                Draw::Fill { rect, tone: Tone::Lit } => Some(*rect),
                _ => None,
            })
            .collect();
        assert_eq!(lit.iter().map(|r| r.x).collect::<Vec<_>>(), [0]);
        assert!(!frame.iter().any(|d| matches!(d, Draw::Fill { rect, tone: Tone::Accent } if rect.w == GUIDE)));
        // a whole group dragged: one chip over its modules
        let drag = Dragged {
            names: vec!["volume".into(), "microphone".into()],
            dx: 0,
            line: None,
        };
        let frame = l.frame(&View {
            drag: Some(&drag),
            ..view(&levels)
        });
        let (first, last) = (rect_of(&l, "volume.name").x, mic.right());
        assert!(frame.contains(&Draw::Fill {
            rect: l.boxed(Rect::new(first - M.cell / 2, 0, last - first + M.cell, M.height)),
            tone: Tone::Lit
        }));
        // the click that says a move
        let mv = crate::arrange::Move {
            what: "screen".into(),
            side: crate::arrange::Side::Before,
            other: "sound".into(),
            group: true,
        };
        let click = move_click(&mv);
        assert_eq!((click.name.as_str(), click.instance.as_str(), click.button), ("move", "screen:before:sound", 1));
    }

    #[test]
    fn the_keys_come_on_at_the_keyers_enter_once_and_go_back_when_none_comes() {
        let mut k = KeysEntry::default();
        let (n, now) = k.ask(Some("menu".into()));
        assert_eq!(now, None, "asked: nothing picked before sway gives the keyboard");
        assert!(!k.given());
        assert_eq!(k.enter(false), None, "an enter on another surface is not the keys");
        assert_eq!(k.enter(true), Some(Some("menu".into())), "the keyer's enter picks the target");
        assert!(k.given());
        assert_eq!(k.enter(true), None, "sway's leave and enter on a configured keyboard picks nothing again");
        assert!(!k.expired(n), "a wait over after the enter gives nothing back");
        // asked again while the keyer has the keyboard: picked at once, no new enter to wait for
        assert_eq!(k.ask(Some("menu".into())).1, Some(Some("menu".into())));
        k.off();
        // no enter at all: the keys go back when the wait is over, and only that asking's wait counts
        let (first, _) = k.ask(None);
        let (second, _) = k.ask(None);
        assert!(!k.expired(first), "an older asking's wait is not this one's");
        assert!(k.expired(second));
        assert!(!k.given());
    }

    #[test]
    fn the_keys_go_back_when_the_keyboard_left_and_did_not_come_back() {
        let mut k = KeysEntry::default();
        assert_eq!(k.leave(), None, "a leave with no keys asked is nothing to wait on");
        k.ask(Some("menu".into()));
        assert_eq!(k.leave(), None, "a leave before the keys came has the asking's own wait");
        k.enter(true);
        // sway's leave and enter on a configured keyboard: the keys stay
        let first = k.leave().expect("a leave with the keys given is waited on");
        assert_eq!(k.enter(true), None);
        assert!(!k.gone(first), "the keyboard came back: nothing goes");
        assert!(k.given());
        // an enter on another of the bar's surfaces is not the keyer's
        let second = k.leave().unwrap();
        k.enter(false);
        let third = k.leave().unwrap();
        assert!(!k.gone(second), "an older leave's wait is not the last one's");
        assert!(k.gone(third), "no enter on the keyer since: the keys go back");
        k.off();
        assert!(!k.gone(third), "given back already: the wait finds nothing");
    }

    /// A running timer stays with Time, even as its number gives way.
    #[test]
    fn a_running_timer_precedes_the_clock() {
        let timer = r#"{"name":"timer","group":"time","sign":"\u23f1","icon":"stopwatch","text":"","cells":0,"bold":false,"state":"ok","number":4,"unit":"m","set":false,"pinned":false,"label":"timer: 4 min left"},
        {"name":"time""#;
        let with = SHEET.replacen(r#"{"name":"time""#, timer, 1);
        for width in [834, 1200, 1920] {
            let l = lay(width, &mods(&with), &five());
            let i = l.find("timer.name").unwrap();
            let clock = l.find("time.text").unwrap();
            assert!(i < clock);
            if width > 834 {
                assert_eq!(l.find("timer.pct"), Some(i + 1));
            }
            assert!(l.targets.windows(2).all(|p| p[0].rect.right() <= p[1].rect.x));
        }
    }

    /// The timer's count rolls through the bar's one number flow, as the volume's percentage does (#407).
    #[test]
    fn a_running_timers_count_flows_as_a_level_does() {
        let line = |n: i32, unit: &str| {
            mods(&format!(
                r#"[{{"name":"timer","group":"time","icon":"stopwatch","number":{n},"unit":"{unit}","label":"timer"}},{{"name":"time","group":"time","text":"13:29","cells":5}}]"#
            ))
        };
        let mut levels = levels_of(&line(5, "m"));
        assert_eq!(levels.flow("timer", 0), None, "the first line draws it still");
        assert!(levels.said(&line(4, "m"), 1000));
        assert_eq!(levels.flow("timer", 1000), Some(Flow { from: 5, to: 4, part: 0.0 }));
        assert_eq!(levels.flow("timer", 1000 + FLOW_MS), None);
        let l = laid(&line(4, "m"), &levels);
        let pct = &l.targets[l.find("timer.pct").expect("its number")];
        assert!(matches!(&pct.what, What::Number { module, level: 4, unit, .. } if module == "timer" && unit == &["m"]));
        // the last minute: seconds, each line one less, through the same flow
        assert!(levels.said(&line(59, "s"), 2000) && levels.said(&line(58, "s"), 3000));
        assert_eq!(levels.flow("timer", 3000), Some(Flow { from: 59, to: 58, part: 0.0 }));
        // past 99 minutes: hours and minutes, as a length is typed, through the same flow
        let h = [String::from("h")];
        let said = |n: i32| number(n, &h).into_iter().flatten().collect::<String>();
        assert_eq!([150, 120, 100, 1440].map(said), ["2h30m", "2h", "1h40m", "24h"]);
        assert_eq!(number(150, &h).len(), 6, "six cells, its widest: 99h59m");
        assert!(levels.said(&line(150, "h"), 4000) && levels.said(&line(149, "h"), 5000));
        assert_eq!(levels.flow("timer", 5000), Some(Flow { from: 150, to: 149, part: 0.0 }));
        let rolled: String = rolls(150, 149, &h, 1.0).iter().flatten().map(|r| r.glyph.as_str()).collect();
        assert_eq!(rolled, "2h29m");
    }

    /// The bar in words (bar words rows 92 to 110): each sign its short word as spark-shell sends it in names view
    /// (mini, remind, wired, wi-fi, vol, osk among them), on a bar 1200 px wide at the size auto, 12 px (a cell of 8,
    /// the zero of a 12 px face), with five workspaces. As the page's drawing has it (the vitals and the on-screen
    /// keyboard hidden, wi-fi a number, the volume a gauge) every module holds, a title giving way first; with every
    /// module shown the title and the first modules leave, as a short bar's do. Either way no two parts overlap.
    #[test]
    fn a_bar_1200_wide_in_words_holds_the_short_words_apart() {
        let m = |name: &str, group: &str, sign: &str, text: &str, cells: i32, more: &str| {
            format!(
                r#"{{"name":"{name}","group":"{group}","sign":"{sign}","icon":"","text":"{text}","cells":{cells},"bold":false,"state":"ok","set":false,"label":"{name}"{more}}}"#
            )
        };
        let all = [
            m("pad", "now", "mini", "3", 2, ""),
            m("reminder", "now", "remind", "", 0, ""),
            m("media", "now", "media", "a song", 16, ""),
            m("wired", "network", "wired", "", 0, ""),
            m("bluetooth", "network", "bt", "", 0, ""),
            m("wifi", "network", "wi-fi", "", 0, r#","level":70,"pinned":true"#),
            m("brightness", "screen", "light", "", 0, r#","level":80"#),
            m("microphone", "sound", "mic", "", 0, r#","level":40"#),
            m("volume", "sound", "vol", "", 0, r#","level":55,"pinned":true,"gauge":true"#),
            m("cpu", "vitals", "cpu", "", 0, r#","level":20"#),
            m("memory", "vitals", "memory", "", 0, r#","level":40"#),
            m("temperature", "vitals", "temp", "", 0, r#","level":50"#),
            m("disk", "vitals", "disk", "", 0, r#","level":60"#),
            m("keyboard", "time", "kb", "us", 2, ""),
            m("osk", "time", "osk", "", 0, ""),
            m("battery", "time", "bat", "80%", 5, ""),
            m("timer", "time", "timer", "4m", 2, ""),
            m("time", "time", "", "13:29", 5, r#","bold":true"#),
            m("notifications", "time", "notes", "", 0, ""),
        ];
        let laid = |hidden: &[&str]| {
            let line: Vec<&String> = all.iter().filter(|j| !hidden.iter().any(|h| j.contains(&format!(r#""name":"{h}""#)))).collect();
            let modules = mods(&format!("[{}]", line.iter().map(|s| s.as_str()).collect::<Vec<_>>().join(",")));
            assert_eq!(modules.len(), all.len() - hidden.len(), "each module on the line");
            let levels = levels_of(&modules);
            let scene = Scene {
                output: "A",
                width: 1200,
                edge: Edge::Top,
                status: Status::Ok,
                modules: &modules,
                levels: &levels,
                workspaces: &five(),
                mode: None,
                rest: "",
                home_minimized: false,
            };
            let l = layout(&scene, &Prefs::default().with_workspaces("5"), &Metrics::for_text(12.0, 7.2));
            for (i, a) in l.targets.iter().enumerate() {
                assert!(a.rect.x >= 0 && a.rect.x + a.rect.w <= 1200, "{} inside the bar: {:?}", a.id, a.rect);
                for b in &l.targets[i + 1..] {
                    let apart = a.rect.x + a.rect.w <= b.rect.x || b.rect.x + b.rect.w <= a.rect.x;
                    assert!(apart, "{} {:?} and {} {:?} overlap", a.id, a.rect, b.id, b.rect);
                }
            }
            l
        };
        let drawn = laid(&["cpu", "memory", "temperature", "disk", "osk"]);
        // the title is the part that gives way first (ELASTIC); no module leaves
        assert!(
            drawn.dropped.iter().all(|d| d == "media.text"),
            "the drawing's bar holds every module: {:?}",
            drawn.dropped
        );
        for name in ["pad", "reminder", "wired", "wifi", "volume", "time", "notifications"] {
            assert!(
                drawn.targets.iter().any(|t| t.id.split(['.', ':']).next() == Some(name)),
                "{name} has its place"
            );
        }
        let every = laid(&[]);
        // every module shown: the title, the numbers and gauges, then the first modules leave (today's words lost
        // the pad alone; the longer remind takes the reminder too)
        assert_eq!(
            every.dropped,
            ["media.text", "wifi.gauge", "volume.gauge", "wifi.pct", "volume.pct", "pad", "reminder"],
            "every module shown: what leaves, in order"
        );
    }
}
