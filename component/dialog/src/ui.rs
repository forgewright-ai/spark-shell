//! The drawing: one grid the terminal's size (60 by 40 cells as made), every character a cell, every
//! color a slot of the palette. No frame. The header's one row (the title, the progress, the date and
//! the time, close); the prompt of two rows; what a key does now; the content (the exchange, the newest
//! turn first, then the view's list), scrolled as it needs; a rule; the footer's controls (Attach, the
//! model, the mic).

use crate::animation::Reel;
use crate::app::{App, FolderShape, HintKey, Item, Mode, Sign, Talk, View, DESTS, FRAME, MIN_HEIGHT, MIN_WIDTH, SETTINGS, WIDTH};
use crate::files::{Pane, Side};
use crate::grid::{Buffer, CellDiffOption, Color, Modifier, Rect, Style};
use crate::page::Line as PageLine;
use crate::palette::Palette;
use crate::progress;
use crate::reply::Mark;
use crate::scrub::{cells, cut, cut_middle, cut_words};
use crate::sixel::Viewport;

pub const DOT: &str = "\u{25cf}";
pub const RING: &str = "\u{25cb}";
pub const CHECK: &str = "\u{2713}";
/// A file row no check stands on, while another has one.
const EMPTY_SQUARE: &str = "\u{25a1}";
pub const CROSS: &str = "\u{2717}";
pub const PROMPT: &str = "\u{276f}";
pub const CLOSE: &str = "\u{d7}";
/// The header's minimize, just left of the x (v0.134.3): the minus, the pad's own hide sign.
pub const MINIMIZE: &str = "\u{2212}";
pub const BELOW: &str = "\u{2193}";
pub const ABOVE: &str = "\u{2191}";
pub const MORE: &str = "\u{203a}";
/// The header's back, the mirror of MORE: where there is a level above this one (the dialog design notes).
pub const BACK: &str = "\u{2039} back";
pub const RULE: &str = "\u{2500}";
/// The line between two panes (the dialog design notes).
pub const DIVIDE: &str = "\u{2502}";
/// A color's sample: two full blocks, about a square in a terminal cell's shape.
pub const SAMPLE: &str = "\u{2588}\u{2588}";
pub const SEP: &str = " \u{b7} ";
/// The head's rows, fixed whatever is typed, attached or lit (#196): the line, which is the whole head, and
/// where the list starts. The line holds the prompt and, at its end, what else it takes (attach, talk); a draft
/// too long for it runs onto the row under it, which is air else. A band of the dialog's own takes the first row.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Head {
    pub prompt: u16,
    pub content: u16,
}
pub fn head(app: &App) -> Head {
    let top = u16::from(app.cfg.band);
    Head {
        prompt: top + 1,
        content: top + 3,
    }
}
/// The bottom: air, the status row, the plain rule, a blank row, the key bar, its second line.
pub const BOTTOM: u16 = 6;
/// The status row: the last row above the rule, the one place a message is written (the reply, a note, the
/// selected object's line).
pub fn status_y(h: u16) -> u16 {
    h.saturating_sub(5)
}
/// The key bar: the view's keys, the last thing in the frame, as every terminal program places them; a second
/// line under it when the keys need one.
pub fn keys_y(h: u16) -> u16 {
    h.saturating_sub(2)
}
/// Where a destination's purpose starts: past the longest name (notifications) at column 4 and two cells of air.
pub const PURPOSE_X: u16 = 19;
/// How long a wait goes before the progress indicator shows it: a quick answer shows its receipt alone.
pub const LAUNCH_FELT: std::time::Duration = std::time::Duration::from_millis(300);
/// A palette's chip: a small terminal in the palette's own colors, this many cells wide.
pub const CHIP: u16 = 9;
pub const LESS: &str = "\u{2039}";
struct Pen<'a> {
    buf: &'a mut Buffer,
    pal: &'a Palette,
    w: u16,
    h: u16,
    /// A wide list's right edge (#141): its band and its arrows end where its words end, never at the
    /// screen's edge.
    right: u16,
    /// A pane of two: its rows keep their size at the pane's edge (the dialog design notes).
    pane: bool,
    /// The theme's glyph family (#248): the signs a row, a switch and the model's rule draw.
    g: crate::glyphs::Glyphs,
}

impl Pen<'_> {
    fn style(&self, fg: Color, bold: bool, lit: bool) -> Style {
        let mut s = Style::default().fg(fg);
        if bold {
            s = s.add_modifier(Modifier::BOLD);
        }
        if lit {
            s = s.bg(self.pal.lit);
        }
        s
    }
    /// Text at (x, y) in a color; returns the column after it; nothing past the grid.
    fn end(&self, _y: u16) -> u16 {
        self.w.min(self.right)
    }
    fn put(&mut self, x: u16, y: u16, text: &str, fg: Color, bold: bool, lit: bool) -> u16 {
        if x >= self.end(y) || y >= self.h {
            return x;
        }
        let room = (self.end(y) - x) as usize;
        let t = cut(text, room);
        let st = self.style(fg, bold, lit);
        self.buf.set_string(x, y, &t, st);
        x + cells(&t) as u16
    }
    /// A key, as a chip: the only thing drawn as one. It is a helper, a label for the key: never lit, never in
    /// focus. A click on it sends the key, and the pointer's shape alone says so.
    fn chip(&mut self, x: u16, y: u16, text: &str) -> u16 {
        if x >= self.w || y >= self.h {
            return x;
        }
        let st = Style::default().fg(self.pal.fg).bg(self.pal.lit);
        let t = cut(&format!(" {} ", text), (self.w - x) as usize);
        self.buf.set_string(x, y, &t, st);
        x + cells(&t) as u16
    }
    /// A control (Attach, the model, Talk, the mic, Remove): plain text, for it is no key. The one Tab
    /// focuses wears the band, as a lit row does; one that is on (a file attached, listening) is in the
    /// accent. A cell of air each side, lit with it, so the place a click takes is the place drawn. Nothing
    /// is underlined: the dialog has no links.
    fn control(&mut self, x: u16, y: u16, text: &str, focus: bool, on: bool, quiet: bool) -> u16 {
        if x >= self.w || y >= self.h {
            return x;
        }
        let fg = if quiet && !on {
            self.pal.muted
        } else if focus || on {
            self.pal.accent
        } else {
            self.pal.fg
        };
        let mut st = Style::default().fg(fg);
        if focus {
            st = st.bg(self.pal.lit);
        }
        let t = cut(&format!(" {} ", text), (self.w - x) as usize);
        self.buf.set_string(x, y, &t, st);
        x + cells(&t) as u16
    }
}

/// A row's sign in the theme's family (#248): a choice's on and off, a row that opens; a check and a cross are
/// every family's.
fn sign(g: &crate::glyphs::Glyphs, pal: &Palette, s: &str) -> (&'static str, Color) {
    match s {
        "dot" => (g.dot, pal.accent),
        "ring" => (g.ring, pal.fg),
        "check" => (CHECK, pal.accent),
        "cross" => (CROSS, pal.alarm),
        "opens" => (g.opens, pal.fg),
        _ => (" ", pal.fg),
    }
}

/// Words wrapped to `w` cells, a long word cut.
pub fn wrap(text: &str, w: usize) -> Vec<String> {
    let mut out = vec![];
    let mut line = String::new();
    for word in text.split_whitespace() {
        let word = cut(word, w);
        if !line.is_empty() && cells(&line) + 1 + cells(&word) > w {
            out.push(std::mem::take(&mut line));
        }
        if !line.is_empty() {
            line.push(' ');
        }
        line.push_str(&word);
    }
    if !line.is_empty() {
        out.push(line);
    }
    out
}

/// Readable conversation lines: keep paragraphs and every byte of long tokens.
/// Prefer a word boundary; unlike compact labels, answers must not be cut.
pub fn conversation_rows(text: &str, w: usize) -> Vec<String> {
    let mut rows = vec![];
    for mut line in text.split('\n') {
        loop {
            let prefix = cut(line, w.max(2));
            if prefix.len() == line.len() {
                rows.push(line.to_string());
                break;
            }
            let end = prefix
                .rfind(' ')
                .filter(|&i| !prefix[..i].trim().is_empty())
                .map(|i| i + 1)
                .unwrap_or(prefix.len());
            rows.push(line[..end].to_string());
            line = &line[end..];
        }
    }
    rows
}

/// Where things landed, for a click: the cursor, each pickable row's line and its index, each
/// control's cells and row, close, the prompt's rows.
#[derive(Clone, Debug, Default)]
pub struct Drawn {
    pub cursor: (u16, u16),
    pub picks: Vec<(u16, usize)>,
    pub chips: Vec<(u16, u16, u16, usize)>,
    pub keys: Vec<(u16, u16, u16, HintKey)>,
    pub close: Option<(u16, u16)>,
    /// The header's minimize, its cells on row 0: a click puts the dialog on the pad (v0.134.3).
    pub minimize: Option<(u16, u16)>,
    /// The header's place name, its cells on row 0: a click there goes back a level (the dialog design notes).
    pub title: Option<(u16, u16)>,
    /// The header's back, its cells on row 0, where there is a level above this one.
    pub back: Option<(u16, u16)>,
    /// The category headings of the list of apps, their cells (x0, x1, y) and the heading as drawn: a click
    /// narrows the list to that category (the dialog design notes, v0.124.4). Not picks: the arrows skip them.
    pub heads: Vec<(u16, u16, u16, String)>,
    pub prompt: (u16, u16),
    /// A picture to draw beside the list, or a preview's page.
    pub preview: Option<Picture>,
    /// A preview's text, the pages it takes at this size (#120).
    pub pages: usize,
    /// A sound's waveform, its cells (x, y, w, h): a click there plays from that point.
    pub wave: Option<(u16, u16, u16, u16)>,
    /// A transition playing (#122): its cells (x, y, w, h), which one, and since when.
    pub film: Option<(u16, u16, u16, u16, Reel, std::time::Instant)>,
    /// The reply row's Undo (#196): its cells (x0, x1, y), for a click.
    pub reply_undo: Option<(u16, u16, u16)>,
    /// The two controls of a change on trial (v0.167): each one's cells (x0, x1, y), and whether it keeps the change.
    pub trial: Vec<(u16, u16, u16, bool)>,
    /// A value row's arrows (#175): each one's cells (x0, x1, y), its pick, and whether it steps the value up.
    pub steps: Vec<(u16, u16, u16, usize, bool)>,
    /// The dialog's own column, its first cell and the cell after its last (#131): a click's row is its list's only there.
    pub columns: (u16, u16),
    /// The opening plays alone (#142): nothing else drawn, no cursor.
    pub alone: bool,
    /// The list's rows, the first and the one after its last: the pointer outside them dims the lit row.
    pub body: (u16, u16),
    /// The other pane's rows while two panes stand (the dialog design notes): each pickable row's line and its index in
    /// that pane's list; a click there makes the pane active and selects the row.
    pub other_picks: Vec<(u16, usize)>,
    /// The other pane's path line, its cells (x0, x1, y): a click there makes the pane active.
    pub other_path: Option<(u16, u16, u16)>,
    /// The other pane's half of the column, its first cell and the one after its last.
    pub other_columns: (u16, u16),
    /// The apps' icons in their rows (#230): main.rs draws each as sixel in its cells, which the buffer skips.
    pub icons: Vec<IconAt>,
    /// The color picker's swatches (v0.172): each one's cells (x0, x1, y), its strip and its place on it.
    pub swatches: Vec<(u16, u16, u16, crate::picker::Strip, usize)>,
}

/// An app's icon where it is drawn (#230): its first cell, its file, and whether its row is the lit one, since the
/// icon is blended on its row's ground.
#[derive(Clone, Debug, PartialEq)]
pub struct IconAt {
    pub x: u16,
    pub y: u16,
    pub file: String,
    pub lit: bool,
}

/// A picture main.rs draws in sixel over cells the buffer skips: where (x, y, w, h in cells), its file,
/// how it is shown, and whether it is a sound's spectrogram (the lower part of its file, in the palette).
#[derive(Clone, Debug, PartialEq)]
pub struct Picture {
    pub x: u16,
    pub y: u16,
    pub w: u16,
    pub h: u16,
    pub file: String,
    pub view: Viewport,
    pub spectrogram: bool,
}

/// The draft as the prompt shows it: its lines, each wrapped to `w` cells, and where the cursor is in
/// them (row, cells from the row's start).
pub fn draft_rows(text: &str, cursor: usize, w: usize) -> (Vec<String>, (usize, usize)) {
    let w = w.max(1);
    let mut rows: Vec<String> = vec![];
    let mut at = (0, 0);
    let mut n = 0; // characters before the row being built
    for line in text.split('\n') {
        let mut row = String::new();
        let mut row_start = n;
        for c in line.chars() {
            // Literal text fields retain tabs and may carry CR from a native
            // value. Draw their escapes, never terminal control characters.
            let shown = match c {
                '\t' => "\\t".to_string(),
                '\r' => "\\r".to_string(),
                _ => c.to_string(),
            };
            let cw = cells(&shown);
            if cells(&row) + cw > w {
                rows.push(std::mem::take(&mut row));
                row_start = n;
            }
            if n == cursor {
                at = (rows.len(), cells(&row));
            }
            row.push_str(&shown);
            n += 1;
        }
        if n == cursor {
            at = (rows.len(), cells(&row));
            if cells(&row) >= w {
                // the cursor after a full row sits at the start of the next
                rows.push(std::mem::take(&mut row));
                at = (rows.len(), 0);
            }
        }
        let _ = row_start;
        rows.push(row);
        n += 1; // the newline
    }
    (rows, at)
}

/// Full screen (#141): one flow, the dialog's own column as wide as a list's columns want, this many cells at most, in
/// the middle of the screen; nothing beside or under it, nothing stretched to the screen's edge.
pub const FULL_WIDTH: u16 = 120;

/// The frame's width in this view at this size: the dialog's own (WIDTH) for the home, apps, help, about, the
/// conversation and a list of choices; the whole window for a preview; up to FULL_WIDTH for a list with
/// columns. The header, the prompt, the keys, the list, the status row and the footer share it, in the
/// middle of the window: one column, never a narrow list inside a wide frame.
pub fn column_width(w: u16, view: &View) -> u16 {
    match view {
        View::Home | View::Apps | View::Help | View::About | View::Conversation | View::Models | View::Talk | View::Connections | View::Steps(_) => {
            w.min(WIDTH)
        }
        View::Preview => w,
        _ => w.min(FULL_WIDTH),
    }
}

/// The frame's width now: a page of files (the actions, a conflict) keeps the dialog's own width over a list that
/// may be wider; in two panes it draws inside the active pane, and a form keeps the list behind it (the dialog design notes).
pub fn frame_width(w: u16, app: &App) -> u16 {
    if app.files_page_open() && !app.files.form() && !app.two_panes() {
        w.min(WIDTH)
    } else {
        column_width(w, &app.view)
    }
}

/// The two panes of a column of `w` cells: their widths, with a cell for the line between them (the dialog design notes):
/// 29 and 30 at 60 cells, 59 and 60 at 120.
pub fn pane_widths(w: u16) -> (u16, u16) {
    let left = w.saturating_sub(1) / 2;
    (left, w.saturating_sub(1 + left))
}

/// A column wider than the dialog's own size: a list there shows its rows' wide columns and whole names (#141).
pub fn wide(w: u16) -> bool {
    w > WIDTH
}

impl Drawn {
    /// The row a click at (x, y) takes: the band is the whole column, so the row is the only target on it.
    pub fn pick_at(&self, x: u16, y: u16) -> Option<usize> {
        self.picks
            .iter()
            .find(|(row, _)| *row == y && x >= self.columns.0 && x < self.columns.1)
            .map(|(_, n)| *n)
    }
    /// The file row whose check a click at (x, y) takes: the cells before its name. `checks`: a row is checked, so the names
    /// stand two cells further in.
    pub fn check_at(&self, x: u16, y: u16, checks: bool) -> Option<usize> {
        self.pick_at(x, y).filter(|_| x < self.columns.0 + if checks { 6 } else { 4 })
    }
    /// The row of the other pane a click at (x, y) takes, while two panes stand.
    pub fn other_pick_at(&self, x: u16, y: u16) -> Option<usize> {
        self.other_picks
            .iter()
            .find(|(row, _)| *row == y && x >= self.other_columns.0 && x < self.other_columns.1)
            .map(|(_, n)| *n)
    }
    /// Every place moved right by `dx` cells: the column drawn apart, then laid at its place on the screen.
    fn shift(&mut self, dx: u16) {
        self.cursor.0 += dx;
        for c in &mut self.chips {
            c.0 += dx;
            c.1 += dx;
        }
        for k in &mut self.keys {
            k.0 += dx;
            k.1 += dx;
        }
        self.close = self.close.map(|(a, b)| (a + dx, b + dx));
        self.minimize = self.minimize.map(|(a, b)| (a + dx, b + dx));
        self.title = self.title.map(|(a, b)| (a + dx, b + dx));
        self.back = self.back.map(|(a, b)| (a + dx, b + dx));
        for hd in &mut self.heads {
            hd.0 += dx;
            hd.1 += dx;
        }
        if let Some(p) = self.preview.as_mut() {
            p.x += dx;
        }
        self.wave = self.wave.map(|(x, y, w, h)| (x + dx, y, w, h));
        self.film = self.film.map(|(x, y, w, h, r, t)| (x + dx, y, w, h, r, t));
        self.reply_undo = self.reply_undo.map(|(a, b, y)| (a + dx, b + dx, y));
        for t in &mut self.trial {
            t.0 += dx;
            t.1 += dx;
        }
        for st in &mut self.steps {
            st.0 += dx;
            st.1 += dx;
        }
        self.columns = (self.columns.0 + dx, self.columns.1 + dx);
        for icon in &mut self.icons {
            icon.x += dx;
        }
        self.other_path = self.other_path.map(|(a, b, y)| (a + dx, b + dx, y));
        self.other_columns = (self.other_columns.0 + dx, self.other_columns.1 + dx);
    }
}

/// `part`'s cells laid on `buf` with its corner at (x, y), each as it is, the cells a picture keeps included.
fn blit(buf: &mut Buffer, part: &Buffer, x: u16, y: u16) {
    for yy in 0..part.area.height {
        for xx in 0..part.area.width {
            if x + xx < buf.area.width && y + yy < buf.area.height {
                buf[(x + xx, y + yy)] = part[(xx, yy)].clone();
            }
        }
    }
}

/// The rows `from` up to `to` of `part` laid on `buf` at column x, in their own rows: a pane's content, the frame
/// around it left as it is.
fn blit_rows(buf: &mut Buffer, part: &Buffer, x: u16, from: u16, to: u16) {
    for yy in from..to.min(part.area.height) {
        for xx in 0..part.area.width {
            if x + xx < buf.area.width && yy < buf.area.height {
                buf[(x + xx, yy)] = part[(xx, yy)].clone();
            }
        }
    }
}

/// The local date and time as the person's locale writes them; main.rs makes it, this draws it. The pointer
/// resting on the window changes nothing drawn: a row lights by a key or a click, and its shape alone says
/// where a click acts.
pub fn draw(app: &App, pal: &Palette, clock: &str, buf: &mut Buffer) -> Drawn {
    if app.logging_out() {
        let (w, h) = (buf.area.width, buf.area.height);
        let words = spark_theme::lang::tr("logging out");
        let x = w.saturating_sub(cells(&words) as u16) / 2;
        if w > 0 && h > 0 {
            buf.set_string(x, h / 2, &words, Style::default().fg(pal.fg).bg(pal.surface));
        }
        return Drawn {
            alone: true,
            ..Drawn::default()
        };
    }
    draw_layout(app, pal, clock, buf)
}

fn draw_layout(app: &App, pal: &Palette, clock: &str, buf: &mut Buffer) -> Drawn {
    let (w, h) = (buf.area.width, buf.area.height);
    buf.set_style(Rect::new(0, 0, w, h), Style::default().fg(pal.fg));
    // the opening, and the wait after it while the home loads, play alone in the middle of the window: nothing
    // else is drawn until they end, then the whole dialog at once (#142)
    if let Some((Reel::Open, since)) = app.motion {
        let mut drawn = Drawn {
            alone: true,
            ..Drawn::default()
        };
        let (x, y, bw, bh) = (2, 2, w.saturating_sub(4), h.saturating_sub(4));
        for yy in y..(y + bh).min(h) {
            for xx in x..(x + bw).min(w) {
                buf[(xx, yy)].set_diff_option(CellDiffOption::Skip);
            }
        }
        drawn.film = Some((x, y, bw, bh, Reel::Open, since));
        return drawn;
    }
    // a preview opened on Space keeps the whole screen: its zoom and its drag want the room (#120); elsewhere one
    // column in the middle, the view's width (#141)
    let cw = frame_width(w, app);
    if cw == w {
        return draw_column(app, pal, clock, buf, true);
    }
    // the column in the middle; the frame's chrome, the header, the two rules and the key bar, at the window's
    // width, so a wide or a full screen is the frame and the column keeps its measure (the dialog design notes, v0.124.4)
    let x = (w - cw) / 2;
    let mut col = Buffer::empty(Rect::new(0, 0, cw, h));
    let mut drawn = draw_column(app, pal, clock, &mut col, false);
    blit(buf, &col, x, 0);
    drawn.shift(x);
    if holds(app, cw, h) {
        let mut pen = Pen {
            buf,
            pal,
            w,
            h,
            right: w,
            pane: false,
            g: app.glyphs,
        };
        header(app, &mut pen, &mut drawn);
        rules(&mut pen);
        contextual_keys(app, &mut pen, &mut drawn);
    }
    drawn
}

/// The header (the dialog design notes, v0.124.4): back at the left where there is a level above this one, the place's
/// name centered with its state after it, minimize and the x at the right (v0.134.3). No clock: the bar has it. In
/// a window wider than the column it takes the window's width. The row is a band (v0.124.5): the band slot, the
/// accent at a quarter over the surface, from the window's first cell to its last; its words are in the text color,
/// since muted does not read on the tint, the title bold.
fn header(app: &App, pen: &mut Pen, drawn: &mut Drawn) {
    indicator(app, pen);
    let w = pen.w;
    let pal = pen.pal.clone();
    if !app.cfg.band {
        // the window wears the band: no row of the dialog's own, and nothing on the first row to click
        return;
    }
    pen.buf.set_style(Rect::new(0, 0, w, 1), Style::default().bg(pal.band));
    let mut right = if app.cfg.close { w - 3 } else { w - 1 };
    // the title's air before the controls: a cell before the x alone, two before minimize, so the pair stands apart
    let mut air = 1;
    if app.cfg.close {
        pen.put(w - 3, 0, CLOSE, pal.fg, false, false);
        drawn.close = Some((w - 4, w - 1));
        // minimize just left of the x, a cell of air between them, as the x is drawn
        if minimize_fits(app, w) {
            pen.put(w - 5, 0, MINIMIZE, pal.fg, false, false);
            drawn.minimize = Some((w - 6, w - 4));
            right = w - 5;
            air = 2;
        }
    }
    let mut left = 2;
    if app.can_go_back() {
        let e = pen.put(2, 0, BACK, pal.fg, false, false);
        drawn.back = Some((2, e));
        left = e + 2;
    }
    let end = right.saturating_sub(air);
    // the title centered in the frame, its state plain after it; cut at a word where the room is short
    let title = app.title();
    let sub = app.subtitle();
    let full = if sub.is_empty() { title.clone() } else { format!("{}{}{}", title, SEP, sub) };
    let room = end.saturating_sub(left) as usize;
    let shown = cut_words(&full, room);
    let width = cells(&shown) as u16;
    let x = ((w.saturating_sub(width)) / 2).clamp(left, end.saturating_sub(width).max(left));
    let tx = pen.put(x, 0, &cut_words(&title, room), pal.fg, true, false);
    drawn.title = Some((x, tx));
    if shown.len() > title.len() && shown.starts_with(title.as_str()) {
        pen.put(tx, 0, &shown[title.len()..], pal.fg, false, false);
    }
}

/// The one progress indicator (2026-12-04): every wait once it is felt, its name muted before the family's eight
/// cells (#248), at the right end of the row above the line, where the controls' labels end. Under the band where
/// the dialog draws one, so the title never moves; never a label's and never the status row's. The name is cut in
/// its middle: a file's type and a batch's count stay.
fn indicator(app: &App, pen: &mut Pen) {
    let Some((work, name)) = app.progress().filter(|_| app.cfg.progress) else {
        return;
    };
    let y = head(app).prompt - 1;
    let bar = progress::bar(work, &app.glyphs, app.frame);
    let bx = pen.w.saturating_sub(2 + cells(&bar) as u16);
    pen.put(bx, y, &bar, pen.pal.accent, false, false);
    let words = cut_middle(&name, bx.saturating_sub(5) as usize);
    pen.put(bx.saturating_sub(cells(&words) as u16 + 1), y, &words, pen.pal.muted, false, false);
}

/// Whether the header has room for minimize beside the x (v0.134.3): the place's name whole between back's room and
/// the march's, both counted whether they show or not, so minimize never comes and goes as words are typed or
/// spark thinks. Where the header is too narrow for both, the x wins.
fn minimize_fits(app: &App, w: u16) -> bool {
    let left = 2 + cells(BACK) as u16 + 2;
    let end = w.saturating_sub(5).saturating_sub(if app.cfg.progress { 14 } else { 2 });
    cells(&app.title()) as u16 <= end.saturating_sub(left)
}

/// The frame's rule (the dialog design notes): above the key bar, plain. In a window wider than the column it
/// takes the window's width.
fn rules(pen: &mut Pen) {
    let (w, h) = (pen.w, pen.h);
    let lit = pen.pal.lit;
    for x in 2..w - 2 {
        pen.put(x, h - 4, RULE, lit, false, false);
    }
}

/// The dialog's own column.
/// The dialog's own column. With `chrome` it draws the frame's header, rules and key bar too, at its own width;
/// without, draw_layout draws them at the window's.
/// Whether a size holds the prompt, a list and the footer: the least window, less what the layout in pixels takes of it.
fn holds(app: &App, w: u16, h: u16) -> bool {
    let (dw, dh) = if app.framed { FRAME } else { (0, 0) };
    w + dw >= MIN_WIDTH && h + dh >= MIN_HEIGHT
}

fn draw_column(app: &App, pal: &Palette, clock: &str, buf: &mut Buffer, chrome: bool) -> Drawn {
    let mut drawn = Drawn::default();
    let hd = head(app);
    let (w, h) = (buf.area.width, buf.area.height);
    drawn.columns = (0, w);
    let area = Rect::new(0, 0, w, h);
    buf.set_style(area, Style::default().fg(pal.fg));
    let mut pen = Pen {
        buf,
        pal,
        w,
        h,
        right: w,
        pane: false,
        g: app.glyphs,
    };
    if !holds(app, w, h) {
        // too small to hold the prompt, a list and the footer without cutting one: say so, plainly
        let t = "Make this window larger";
        pen.put(w.saturating_sub(cells(t) as u16) / 2, h / 2, t, pal.muted, false, false);
        return drawn;
    }
    if chrome {
        header(app, &mut pen, &mut drawn);
    }

    // the prompt: two rows always; a longer draft scrolls inside them (#196)
    // what else the line takes stands at its end; the draft has the cells before it, a cell of air between
    let tx = 4;
    let tools_x = tools(app, &mut pen, hd.prompt, &mut drawn);
    let tw = tools_x.saturating_sub(tx + 1) as usize;
    pen.put(2, hd.prompt, PROMPT, pal.fg, true, false);
    let masked = matches!(&app.mode, Mode::Ask { masked: true, .. }) || matches!(&app.mode, Mode::Pair { kind, .. } if kind == "pin" || kind == "passkey");
    let shown: String = if masked {
        "\u{2022}".repeat(app.input.chars().count())
    } else {
        app.input.clone()
    };
    let (rows, (cr, cc)) = draft_rows(&shown, app.cursor, tw);
    let n = 2;
    let top = cr.saturating_sub(n - 1).min(rows.len().saturating_sub(n));
    drawn.prompt = (hd.prompt, hd.prompt + n as u16 - 1);
    if app.input.is_empty() && (app.mode == Mode::Normal || app.prompt_form()) {
        pen.put(tx, hd.prompt, &app.placeholder(), pal.muted, false, false);
    } else {
        for (k, r) in rows.iter().skip(top).take(n).enumerate() {
            let y = hd.prompt + k as u16;
            pen.put(tx, y, r, pal.fg, false, false);
            // a rename's name, whole: the selection's own background, what the first letter typed replaces
            if app.name_is_lit() {
                for x in tx..tx + cells(r) as u16 {
                    pen.buf[(x, y)].set_bg(pal.lit);
                }
            }
        }
        if top > 0 {
            pen.put(tx + tw as u16, hd.prompt, ABOVE, pal.muted, false, false);
        }
        if top + n < rows.len() {
            pen.put(tx + tw as u16, hd.prompt + n as u16 - 1, BELOW, pal.muted, false, false);
        }
    }
    drawn.cursor = (tx + cc as u16, hd.prompt + (cr - top) as u16);

    if chrome {
        rules(&mut pen);
    }

    // the content first: a preview's text decides the pages its key row offers
    let bottom = h - BOTTOM;
    let content_y = hd.content;
    if let Some((reel, since)) = app.motion {
        // a transition: the content area is its, in its middle (main.rs draws it)
        let (x, y, w, h) = (2, content_y, pen.w.saturating_sub(4), bottom.saturating_sub(content_y));
        skip(
            &mut pen,
            Picture {
                x,
                y,
                w,
                h,
                file: String::new(),
                view: Viewport::FIT,
                spectrogram: false,
            },
        );
        drawn.film = Some((x, y, w, h, reel, since));
    } else if app.view == View::Preview {
        let (picks, picture, pages) = preview(app, &mut pen, content_y, bottom, &mut drawn);
        drawn.picks = picks;
        drawn.preview = picture;
        drawn.pages = pages;
    } else if app.panes_drawn() {
        // two panes (the dialog design notes): the content area split in two halves of the column; below 60 cells the active
        // pane alone is drawn, and the other waits
        drawn.picks = panes(app, &mut pen, content_y, bottom, &mut drawn);
    } else {
        let mut top = content_y;
        if app.is_calendar() {
            top = calendar(app, &mut pen, clock, content_y, bottom) + 1;
        }
        drawn.picks = content(app, &mut pen, top, bottom, &mut drawn);
    }

    // the status row: the reply, a note or the selected object's line, the one place a message is written; then
    // the plain rule, a blank row, and the key bar, the last thing in the frame
    reply_row(app, &mut pen, status_y(h), &mut drawn);
    if chrome {
        contextual_keys(app, &mut pen, &mut drawn);
    }
    drawn
}

/// The key bar: the view's keys, Esc first. Complete groups wrap together onto a second line when they need it,
/// and keycaps are never clipped; secondary shortcuts remain in Help. The window's last row is its bottom edge
/// (v0.124.5: no air of foot's own), so a bar that wraps takes the row of air above it, h-3 and h-2, and the last
/// row stays empty at every size.
fn contextual_keys(app: &App, pen: &mut Pen, drawn: &mut Drawn) {
    if let Some(places) = app.key_places(drawn.pages.max(1)) {
        return key_places(app, pen, drawn, &places);
    }
    let right = pen.w.saturating_sub(2);
    // the cells a group's words and keys take; a chip's closing cell of air may stand on the margin
    let span = |parts: &[(String, bool, Vec<HintKey>)]| {
        let width = parts.iter().map(|(t, k, _)| cells(t) + if *k { 2 } else { 0 }).sum::<usize>() as u16;
        width - parts.last().is_some_and(|(_, k, _)| *k) as u16
    };
    let mut groups = key_groups(app, drawn.pages.max(1));
    // does the bar need its second line: the first group that does not fit the first line, and would fit a line
    let wraps_of = |groups: &[KeyGroup]| {
        let mut x = 2u16;
        let mut second = false;
        for parts in groups {
            let width = span(parts);
            if x + width > right {
                second = width <= right - 2;
                break;
            }
            x += width + 2;
        }
        second
    };
    // the undo chip never adds a line: the receipt's line names its key, and nothing moves as an undo comes and goes
    if groups.last().is_some_and(is_undo) && wraps_of(&groups) && !wraps_of(&groups[..groups.len() - 1]) {
        groups.pop();
    }
    let wraps = wraps_of(&groups);
    let last_y = keys_y(pen.h);
    let (mut x, mut y) = (2, if wraps { last_y - 1 } else { last_y });
    for parts in groups {
        let width = span(&parts);
        if x + width > right && y < last_y && width <= right - 2 {
            x = 2;
            y += 1;
        }
        if x + width > right {
            // Explanatory text can end at a word; an action is shown whole or
            // left to Help, never as a label without its configured key.
            if parts.iter().all(|(_, k, _)| !k) {
                let text = parts.iter().map(|(t, ..)| t.as_str()).collect::<String>();
                pen.put(x, y, &cut_words(&text, right.saturating_sub(x) as usize), pen.pal.fg, false, false);
            }
            continue;
        }
        let group_start = x;
        if app.trial_keys() && trials(&parts) {
            x += width + 2; // the trial's for now: its place is kept
            continue;
        }
        if inert(app, &parts) {
            for (text, key, _) in parts {
                let shown = if key { format!(" {text} ") } else { text.to_lowercase() };
                x = pen.put(x, y, &shown, pen.pal.muted, false, false); // its place, dimmed, and no click
            }
            x += 2;
            continue;
        }
        for (text, key, actions) in parts {
            let start = x;
            x = if key {
                pen.chip(x, y, &text)
            } else {
                pen.put(x, y, &text.to_lowercase(), pen.pal.fg, false, false)
            };
            let n = actions.len() as u16;
            for (i, action) in actions.into_iter().enumerate() {
                let i = i as u16;
                let a = if n == 1 { group_start } else { start + (x - start) * i / n };
                drawn.keys.push((a, start + (x - start) * (i + 1) / n, y, action));
            }
        }
        x += 2;
    }
}

/// The key row's four places in cells, as the window draws them (line 096): each at its quarter of the line, a key the
/// lit row does not take dimmed in its place and taken by no click; a sentence the builders said stands in the third
/// and fourth quarters; the keys no place holds on the line above, where no actions list holds them.
/// The places' words as the line has room for them: each whole while the places end by `right`, else the longest cut
/// until they do, so a long word ("put in front") never pushes a key off the line.
fn fitted_words(places: &crate::key_row::Places, shown: usize, cell: u16, right: u16) -> Vec<String> {
    let four = places.four();
    let mut words: Vec<String> = four.iter().map(|(_, p)| p.word.clone()).collect();
    loop {
        let mut end = 0;
        for (i, (_, p)) in four.iter().enumerate().take(shown) {
            let start = (2 + cell * i as u16).max(if i == 0 { 2 } else { end + 2 });
            let word = cells(&words[i]) as u16;
            end = start + if word > 0 { word + 1 } else { 0 } + cells(&p.key) as u16 + 2;
        }
        let Some(long) = (0..shown).max_by_key(|i| cells(&words[*i])) else {
            return words;
        };
        let len = cells(&words[long]);
        if end <= right || len <= 2 {
            return words;
        }
        words[long] = cut_words(&words[long], len.saturating_sub((end - right) as usize).max(2));
    }
}

fn key_places(app: &App, pen: &mut Pen, drawn: &mut Drawn, places: &crate::key_row::Places) {
    let right = pen.w.saturating_sub(2);
    let cell = right.saturating_sub(2) / 4;
    let last_y = keys_y(pen.h);
    // undo alone never adds a line: the receipt's line names its key, as in the window; a page of rows lists its other
    // keys with F9's actions, never on a line of their own (line 103)
    let more: Vec<&KeyGroup> = places
        .more
        .iter()
        .filter(|g| !app.keys_in_panel() && !(places.more.len() == 1 && is_undo(g)))
        .collect();
    let (y, above) = if more.is_empty() { (last_y, None) } else { (last_y, Some(last_y - 1)) };
    if let Some(said) = &places.status {
        let x = 2 + 2 * cell;
        pen.put(x, y, &cut_words(said, right.saturating_sub(x) as usize), pen.pal.fg, false, false);
    }
    let shown = if places.status.is_some() { 2 } else { 4 };
    let words = fitted_words(places, shown, cell, right);
    let mut end = 0;
    for (i, (_, place)) in places.four().into_iter().enumerate() {
        if i >= shown {
            break;
        }
        // at its quarter, or past the place before it where the line is too short for four quarters
        let start = (2 + cell * i as u16).max(if i == 0 { 2 } else { end + 2 });
        let live = place.live && !(app.trial_keys() && matches!(place.actions.first(), Some(HintKey::Enter | HintKey::Escape)));
        let mut x = start;
        if !words[i].is_empty() {
            x = pen.put(x, y, &words[i], if live { pen.pal.fg } else { pen.pal.muted }, false, false) + 1;
        }
        x = if live {
            pen.chip(x, y, &place.key)
        } else {
            pen.put(x, y, &format!(" {} ", place.key), pen.pal.muted, false, false)
        };
        // the place is one target; the two arrows split it, the left half Left and the right half Right
        let (n, to) = (place.actions.len() as u16, x.max(start + cell.saturating_sub(1)).min(right));
        for (i, action) in place.actions.iter().enumerate().filter(|_| live && to > start) {
            let i = i as u16;
            drawn.keys.push((start + (to - start) * i / n, start + (to - start) * (i + 1) / n, y, *action));
        }
        end = x;
    }
    let Some(y) = above else { return };
    let mut x = 2;
    for parts in more {
        let width = parts.iter().map(|(t, k, _)| cells(t) + if *k { 2 } else { 1 }).sum::<usize>() as u16;
        if x + width > right {
            break;
        }
        let group_start = x;
        for (text, key, actions) in parts {
            let start = x;
            x = if *key {
                pen.chip(x, y, text)
            } else {
                pen.put(x, y, &text.trim_end().to_lowercase(), pen.pal.fg, false, false) + 1
            };
            let n = actions.len() as u16;
            for (i, action) in actions.iter().enumerate() {
                let i = i as u16;
                let a = if n == 1 { group_start } else { start + (x - start) * i / n };
                drawn.keys.push((a, start + (x - start) * (i + 1) / n, y, *action));
            }
        }
        x += 2;
    }
}

/// One group of the key bar: its parts, each its words, whether they name a key, and the actions a click does.
pub(crate) type KeyGroup = Vec<(String, bool, Vec<HintKey>)>;

/// The undo chip's group (#a4-trash-undo): shown only where it fits the lines the bar has without it.
pub(crate) fn is_undo(group: &KeyGroup) -> bool {
    group.iter().any(|(_, _, actions)| actions.contains(&HintKey::Undo))
}

/// The key bar's groups, Esc's first, each key under the words a person's own keys give it: what the grid draws a
/// cell a symbol and the layout in pixels (scene.rs) draws in chips.
pub(crate) fn key_groups(app: &App, pages: usize) -> Vec<KeyGroup> {
    use crate::key_row::Part;
    let mut groups: Vec<Vec<Part>> = vec![vec![]];
    for part in app.hint_with(pages) {
        match part {
            Part::Gap => groups.push(vec![]),
            Part::Words(w) if w.trim().is_empty() => groups.push(vec![]),
            part => groups.last_mut().unwrap().push(part),
        }
    }
    groups.retain(|g| !g.is_empty());
    if let Some(i) = groups.iter().position(|g| g.iter().any(|p| p.names(HintKey::Escape))) {
        let back = groups.remove(i);
        groups.insert(0, back);
    }
    groups
        .into_iter()
        .map(|group| {
            group
                .into_iter()
                .map(|part| match part {
                    // an action a person's own keys left with no key has no chip: its label goes with it
                    Part::Keys(named) => {
                        let actions: Vec<_> = named.into_iter().filter(|a| !app.cfg.keys.label(*a).is_empty()).collect();
                        (app.cfg.keys.labels(&actions), true, actions)
                    }
                    Part::Words(w) => (hint_words(&w), false, vec![]),
                    Part::Gap => (String::new(), false, vec![]),
                })
                .collect()
        })
        .filter(|group: &KeyGroup| group.iter().all(|(t, k, _)| !*k || !t.is_empty()))
        .collect()
}

/// The words of a key hint in the person's language: the catalog holds them in lowercase, as the bar draws them; a
/// sentence it does not hold stays as it is, its trailing space too.
fn hint_words(t: &str) -> String {
    let low = t.trim_end().to_lowercase();
    let said = spark_theme::lang::trc("hint", &low); // an action's word, where the same word is a noun elsewhere (view, trash)
    if said == low {
        return t.to_string();
    }
    format!("{}{}", said, &t[t.trim_end().len()..])
}

/// Whether a group of the key bar is one of the keys a change on trial takes: Enter, Esc.
pub(crate) fn trials(group: &KeyGroup) -> bool {
    group
        .iter()
        .any(|(_, _, actions)| actions.iter().any(|a| matches!(a, HintKey::Enter | HintKey::Escape)))
}

/// The select chip's key on a page of files (#a4-space-hint): the action, never a key's name, so the chip says the
/// key the person bound, and Space's own chip stays play and pause.
pub(crate) const SELECT_CHIP: &str = "select";

/// Whether a group of the key bar is drawn and taken as nothing (#a4-space-hint): select while the row lit on a page of
/// files takes no check, actions while the row lit has none. It keeps its place, dimmed, and a click or a tap on it
/// does nothing.
pub(crate) fn inert(app: &App, group: &KeyGroup) -> bool {
    let has = |key: HintKey| group.iter().any(|(_, _, actions)| actions.contains(&key));
    (has(HintKey::Select) && app.files_pane_view().is_some() && !app.files_lit_checkable()) || (has(HintKey::Actions) && !app.actions_here())
}

/// The undo chip's key (#a4-trash-undo): the action, never a key's name, so the chip says the key the person bound.
pub(crate) const UNDO_CHIP: &str = "undo";

/// The cells the draft keeps on the line whatever stands at its end.
pub const DRAFT_MIN: u16 = 8;
/// What else the line takes, at its end: attach (the file's name once one is attached, with remove), then talk.
/// Controls, not keys: Tab cycles them. The model has no control here: its name and its choice are settings'. Returns
/// the cell the first control starts at, the end of the draft's room.
fn tools(app: &App, pen: &mut Pen, y: u16, drawn: &mut Drawn) -> u16 {
    let w = pen.w;
    let chips = app.chips();
    let mic_said = spark_theme::lang::tr(if app.mode == Mode::Listening { "cancel" } else { "talk" });
    let mic = mic_said.as_str();
    // the mic while talk is click to talk; how talk works is a setting
    let mic_on = app.cfg.talk && app.talk == Talk::Click;
    let mic_w = if mic_on { cells(mic) as u16 + 2 } else { 0 };
    let mic_x = w - 1 - mic_w;
    // attach's controls end where talk starts
    let end = if mic_on { mic_x } else { w - 1 };
    let remove_w: u16 = if chips.contains(&4) { 8 } else { 0 };
    let mut start = end;
    if chips.contains(&0) {
        // a long file name never takes remove, talk or the draft's room: a quarter of the line at most, and less
        // where the line is short, so the draft keeps DRAFT_MIN cells at every width the dialog draws at
        let left = end.saturating_sub(remove_w).saturating_sub(4 + 1 + DRAFT_MIN + 2);
        let room = (w / 4).min(left) as usize;
        let name = app.attachment.as_deref().map(|a| cut_middle(a.rsplit('/').next().unwrap_or(""), room));
        let attach = spark_theme::lang::tr("attach");
        let words = name.as_deref().unwrap_or(&attach);
        if !words.is_empty() {
            let x = end.saturating_sub(remove_w + cells(words) as u16 + 2);
            let e = pen.control(x, y, words, app.chip_focus == Some(0), name.is_some(), false);
            drawn.chips.push((x, e, y, 0));
            start = x;
        }
    }
    if chips.contains(&4) {
        let x = end - remove_w;
        let e = pen.control(x, y, "remove", app.chip_focus == Some(4), false, false);
        drawn.chips.push((x, e, y, 4));
        start = start.min(x);
    }
    if mic_on {
        let live = chips.contains(&3);
        let e = pen.control(mic_x, y, mic, app.chip_focus == Some(3), app.mode == Mode::Listening, !live);
        if live {
            drawn.chips.push((mic_x, e, y, 3));
        }
        start = start.min(mic_x);
    }
    start
}

/// The status row, the last above the divider (#196): a check or a cross, the words, Undo at the right where
/// the rows' arrows stand; a note (the row the words are for) when there is no reply; blank when there is
/// nothing to say. One row, cut to the window: it never moves the list, and nothing else is written between
/// the keys and the list or among the list's rows.
fn reply_row(app: &App, pen: &mut Pen, y: u16, drawn: &mut Drawn) {
    // a change on trial: what it is and the seconds left, keep and back its two controls at the row's right
    if let Some((said, left)) = app.trial_card() {
        let mut x = pen.w.saturating_sub(2);
        for (word, keep) in [("back", false), ("keep", true)] {
            x = x.saturating_sub(cells(word) as u16 + 2);
            let e = pen.control(x, y, word, true, false, false);
            drawn.trial.push((x, e, y, keep));
            x = x.saturating_sub(1);
        }
        let words = format!("{}{}{}", said, SEP, crate::scene::card::seconds(left));
        pen.put(4, y, &cut_words(&words, x.saturating_sub(5) as usize), pen.pal.fg, false, false);
        return;
    }
    let Some(r) = &app.reply else {
        // nothing said: the note of the row the words are for, else the selected object's line, Norton Commander's
        // mini-status (the dialog design notes), muted, moving only with the bar
        if let Some(t) = app.target_label().or_else(|| app.selected_line()) {
            pen.put(4, y, &cut_words(&t, pen.w.saturating_sub(6) as usize), pen.pal.muted, false, false);
        }
        return;
    };
    if r.mark == Mark::Answer && app.view == View::Conversation {
        return;
    }
    let pal = pen.pal.clone();
    let w = pen.w;
    // undo is a control, not a key's chip (the dialog design notes, v0.124.4): the controls' own brush, lowercase, right
    // after the receipt's words, where the eye is (#a4-trash-undo); the words are cut to leave it room
    let undo = r.undo && (app.undo.is_some() || app.apps.undo.is_some());
    // the key rides with undo on the receipt's line, at every width (#a4-trash-undo, correction 11): the binding in use
    let key = app.cfg.keys.label(HintKey::Undo);
    let undo_w = cells(&format!(" {} ", spark_theme::lang::tr("undo"))) as u16 + 1 + cells(key) as u16;
    match r.mark {
        Mark::Done if !r.text.is_empty() => {
            pen.put(2, y, CHECK, pal.accent, false, false);
        }
        Mark::Refused => {
            pen.put(2, y, CROSS, pal.alarm, false, false);
        }
        _ => {}
    }
    let room = if undo { w.saturating_sub(2 + undo_w + 2) } else { w - 2 }.saturating_sub(4);
    let words = cut_words(&r.text, room as usize);
    let end = pen.put(
        4,
        y,
        &words,
        if matches!(r.mark, Mark::Note | Mark::Answer) { pal.muted } else { pal.fg },
        false,
        false,
    );
    if undo {
        let undo_x = end + 2;
        let e = pen.control(undo_x, y, &spark_theme::lang::tr("undo"), false, false, false);
        pen.put(e + 1, y, key, pal.muted, false, false);
        drawn.reply_undo = Some((undo_x, e, y));
    }
}

/// A line of the exchange: the command as it ran at the left, in muted after its prompt sign; what came
/// of it under it, after its sign (#53).
fn said_line(pen: &mut Pen, s: &Sign, text: &str, first: bool, y: u16, lit: bool) {
    let pal = pen.pal.clone();
    // the model's sign, the family's (#248), stands where the model answers: before its words
    let model = pen.g.model_on;
    let (ind, sg, sc, tc) = match s {
        Sign::You => (2, PROMPT, pal.muted, pal.muted),
        Sign::Done => (4, CHECK, pal.accent, pal.fg),
        Sign::Refused => (4, CROSS, pal.alarm, pal.fg),
        Sign::Says => (4, model, pal.accent, pal.fg),
    };
    if first {
        pen.put(ind, y, sg, sc, false, lit);
    }
    pen.put(ind + 2, y, text, tc, false, lit);
}

/// One content row: what it shows, lit when it is the row picked.
/// A list's columns: their widths, which line up on their right edge, whether rows carry a sample, a chip, a
/// control, and the column the rows' words start at (4, or 6 after a sign that means something).
type Cols<'a> = (&'a [usize], &'a [bool], bool, bool, bool, u16);

/// One item of a list; a value row gives back where its arrows are drawn (#175).
fn item_line(app: &App, pen: &mut Pen, it: &Item, y: u16, lit: bool, cols: Cols) -> Option<(u16, u16)> {
    let (widths, right, samples, chips, controls, base) = cols;
    let pal = pen.pal.clone();
    let w = pen.w;
    let mut arrows = None;
    let opens = app.opens_page(it);
    let room = if opens { 2 } else { 0 }; // the chevron's, at the row's end, so no word runs under it
    match it {
        Item::Apps(line) => page_line(pen, line, y, lit, opens),
        Item::Files(line) => page_line(pen, line, y, lit, opens),
        // help's row (the dialog design notes, v0.127): what you do at the row column, the key a chip at the right, where
        // the rows' arrows stand; the words cut before it, whole on the status row while the row is lit. A row that opens
        // a page (a task, a key whose subject has one) in the text's color; a reference row muted (#a4-help-rework)
        Item::Key(words, key, go) => help_line(pen, y, words, key, go.is_some(), opens, lit),
        Item::HelpGo(_, words, key) => help_line(pen, y, words, key, true, opens, lit),
        Item::HelpAll(_, words) => help_line(pen, y, words, "", true, opens, lit),
        Item::Heading(h) => {
            pen.put(2, y, &spark_theme::lang::tr(h), pal.muted, false, false);
        }
        Item::Blank => {}
        Item::Said(s, text, first) => said_line(pen, s, text, *first, y, false),
        Item::Dest(d) => {
            // a place's name at the row column, 4; what it holds now, else what it is for, both muted: one color for
            // the column, so the name leads and the words after it read as its line (the dialog design notes)
            pen.put(4, y, &spark_theme::lang::tr(DESTS[*d].name), pal.fg, false, lit);
            let words = app.dest_state(*d).unwrap_or_else(|| spark_theme::lang::tr(DESTS[*d].purpose));
            let e = pen.end(y);
            // among the about's rows (help, the dialog design notes v0.127) its column is theirs, so the four line up
            let px = if app.view == View::About {
                base + widths.first().copied().unwrap_or(0) as u16 + 2
            } else {
                PURPOSE_X
            };
            pen.put(px, y, &cut_words(&words, e.saturating_sub(px + 2 + room) as usize), pal.muted, false, lit);
        }
        Item::Setting(i) => {
            let (label, name, purpose) = SETTINGS[*i];
            // a setting's row sits under its group's heading in Settings (#137) and under the settings' heading when
            // found from the home (#169): the row column either way, its state or its purpose muted after it
            pen.put(4, y, &spark_theme::lang::trc("setting", name), pal.fg, false, lit);
            let words = setting_words(app, label, purpose);
            pen.put(
                PURPOSE_X,
                y,
                &cut_words(&words, pen.end(y).saturating_sub(PURPOSE_X + 2 + room) as usize),
                pal.muted,
                false,
                lit,
            );
        }
        Item::Below(p) => {
            let name = spark_theme::lang::trc("setting", &crate::app::section_name(&app.providers[*p].label));
            pen.put(4, y, &name, pal.fg, false, lit);
            let words = app.below_words(*p);
            pen.put(
                PURPOSE_X,
                y,
                &cut_words(&words, pen.end(y).saturating_sub(PURPOSE_X + 2 + room) as usize),
                pal.muted,
                false,
                lit,
            );
        }
        Item::Title(t) => {
            pen.put(2, y, t, pal.fg, false, false);
        }
        Item::Text(t, muted) => {
            pen.put(2, y, t, if *muted { pal.muted } else { pal.fg }, false, false);
        }
        Item::Note(t) => {
            pen.put(4, y, t, pal.muted, false, false);
        }
        Item::Model(i) => {
            let (n, st) = &app.models[*i];
            let (g, c, said) = match st.as_str() {
                "serving" => (app.glyphs.dot, pal.accent, spark_theme::lang::tr("in use")),
                "downloaded" => (app.glyphs.ring, pal.fg, spark_theme::lang::tr("installed")),
                _ => (" ", pal.muted, spark_theme::lang::tr("not downloaded")),
            };
            pen.put(4, y, g, c, false, lit);
            let x = pen.put(6, y, n, if st == "-" { pal.muted } else { pal.fg }, false, lit);
            pen.put(x, y, &format!("{}{}", SEP, said), pal.muted, false, lit);
        }
        Item::TalkOpt | Item::ModelOpt => {
            if let Some((name, on)) = app.own_switch(it) {
                let stands = !matches!(it, Item::TalkOpt) || app.voice_on;
                let x = pen.put(4, y, &spark_theme::lang::tr(name), if stands { pal.fg } else { pal.muted }, false, lit);
                switch_cells(pen, x + 2, y, on && stands, lit);
            }
        }
        Item::Question(verb) => {
            // the question's rows (the dialog design notes, v0.127): the verb, then keep working; a menu's rows at the row
            // column, nothing drawn beside them
            let words = if *verb {
                app.question_verb()
            } else {
                spark_theme::lang::tr("keep working").to_string()
            };
            pen.put(4, y, &words, pal.fg, false, lit);
        }
        Item::Conn(k) => {
            if *k == 0 {
                pen.put(4, y, app.glyphs.dot, pal.accent, false, false);
                let at = match &app.server {
                    Some(s) => spark_theme::lang::trf("your spark server, %s", s),
                    None => spark_theme::lang::tr("this computer"),
                };
                let x = pen.put(6, y, &cut(&at, (w - 18) as usize), pal.fg, false, false);
                pen.put(x, y, &format!("{}{}", SEP, spark_theme::lang::tr("in use")), pal.muted, false, false);
            } else {
                let x = pen.put(6, y, &spark_theme::lang::tr("another server, a cloud provider"), pal.muted, false, false);
                pen.put(
                    x,
                    y,
                    &cut(&format!("{}{}", SEP, spark_theme::lang::tr("not yet")), (w.saturating_sub(x + 2)) as usize),
                    pal.muted,
                    false,
                    false,
                );
            }
        }
        Item::Provider(i) => {
            let p = &app.providers[*i];
            pen.put(4, y, &p.label, pal.fg, false, false);
            pen.put(PURPOSE_X, y, &spark_theme::lang::tr("this computer, spark-shell"), pal.muted, false, false);
        }
        // spark's plan as rows is the window's (crate::plan): the terminal keeps the commands in the box
        Item::Planned(_) | Item::PlanUndo => {}
        Item::Sub(s) => {
            pen.put(4, y, &s.name(app), pal.fg, false, lit);
        }
        Item::OpenModels => {
            let name = app.model_name.clone().unwrap_or_else(|| "spark".into());
            let x = pen.put(4, y, &name, pal.fg, false, lit);
            let at = match &app.server {
                Some(s) => s.clone(),
                None => spark_theme::lang::tr("this computer"),
            };
            pen.put(x, y, &cut(&format!("{}{}", SEP, at), (w.saturating_sub(x + 4)) as usize), pal.muted, false, lit);
        }
        Item::Row(p, r) => {
            arrows = row_line(
                pen,
                &app.providers[*p].rows.rows[*r],
                y,
                lit,
                (widths, right, samples, chips, controls, base),
                opens,
            )
        }
        Item::Folder(i) => {
            if let Some(row) = app.folder.as_ref().and_then(|(_, _, rows)| rows.rows.get(*i)) {
                if pen.pane {
                    pane_row(pen, row, y, lit, base, panes_wide(app));
                } else {
                    arrows = row_line(pen, row, y, lit, (widths, right, samples, chips, controls, base), opens);
                }
                file_mark(pen, row, y, lit, base, app.files_checks_shown());
            }
        }
        Item::Hit(i) => {
            if let Some((_, row)) = app.hits.get(*i) {
                arrows = row_line(pen, row, y, lit, (widths, right, samples, chips, controls, base), opens);
            }
        }
        Item::More(_, n) => {
            // the rest of one kind a search found (#169): a row as a section's own "N more" is, with its arrow, for
            // a list opens there
            pen.put(4, y, &format!("{} more", n), pal.fg, false, lit);
        }
        Item::StepOf(k) => {
            // one of a row's steps, in the provider's words: a row of its own, no sign
            if let Some(c) = app.steps_row.as_ref().and_then(|r| r.tool.iter().chain(r.more.iter()).nth(*k)) {
                pen.put(4, y, &app.step_words(c), pal.fg, false, lit);
                if let Some(k) = c.key.as_deref().filter(|_| c.children.is_none()) {
                    pen.chip(pen.end(y).saturating_sub(cells(k) as u16 + 4), y, k);
                    // the key that runs it too, as a row's key is drawn (#a5-bar-module-row)
                }
                if c.children.is_some() {
                    // a choice: what it has now, then the arrow that says a list opens
                    let end = pen.end(y).saturating_sub(2);
                    let v = c.value.as_deref().unwrap_or("");
                    pen.put(end.saturating_sub(cells(v) as u16 + 2), y, v, pal.muted, false, lit);
                }
            }
        }
        Item::Step(p, name) => {
            // a step found by what the words mean (v0.130): its title's words, then what it does, muted
            if let Some(t) = app.providers.get(*p).and_then(|x| x.tools.iter().find(|t| &t.name == name)) {
                let e = pen.end(y);
                pen.put(
                    4,
                    y,
                    &cut(&crate::app::step_title(&t.title), PURPOSE_X.saturating_sub(6) as usize),
                    pal.fg,
                    false,
                    lit,
                );
                pen.put(
                    PURPOSE_X,
                    y,
                    &cut(&t.description, e.saturating_sub(PURPOSE_X + 2) as usize),
                    pal.muted,
                    false,
                    lit,
                );
            }
        }
        Item::Here => {
            // the row that lands a step in the folder shown (#112): it opens nothing, it does
            let what = app.picking.as_ref().map(|pk| pk.what.clone()).unwrap_or_default();
            pen.put(4, y, &cut_words(&what, pen.end(y).saturating_sub(6) as usize), pal.fg, false, lit);
        }
        Item::Calc(crate::calc::Calc::Answer(answer)) => {
            // a sum's answer (#a5-calculator): what Enter does, muted beside it
            pen.put(4, y, &format!("= {answer}"), pal.fg, false, lit);
            pen.put(PURPOSE_X, y, &spark_theme::lang::tr("Enter copies it"), pal.muted, false, lit);
        }
        Item::Calc(crate::calc::Calc::Reason(why)) => {
            // a sum written wrong: why, muted, and nothing to pick
            pen.put(4, y, &cut(why, pen.end(y).saturating_sub(6) as usize), pal.muted, false, false);
        }
        Item::Ask => {
            // asking is a row (the dialog design notes): the words echoed muted beside it, so you see what will be sent
            pen.put(4, y, &spark_theme::lang::tr("ask spark"), pal.fg, false, lit);
            let words: String = app.input.split_whitespace().collect::<Vec<_>>().join(" ");
            let e = pen.end(y);
            pen.put(PURPOSE_X, y, &cut(&words, e.saturating_sub(PURPOSE_X + 2) as usize), pal.muted, false, lit);
        }
    }
    // one column for every row that opens a page, at its end, as the window's; a value between its arrows has them there
    if opens && arrows.is_none() {
        pen.put(pen.end(y).saturating_sub(3), y, pen.g.opens, pal.muted, false, lit);
    }
    arrows
}

/// A line of a section's own page (apps', files'), in the shapes every list has: a heading muted at 2, a title in
/// the text color, a note muted, a fact (its label muted, its value in the text color), a row with its sign at 4
/// and its words at 6, a switch's dot or ring and its word at the value column, a choice's value before its arrow,
/// a key chip at the row's right where the row has a key.
fn page_line<A>(pen: &mut Pen, line: &PageLine<A>, y: u16, lit: bool, opens: bool) {
    let pal = pen.pal.clone();
    if line.heading {
        pen.put(line.indent, y, &line.label, pal.muted, false, false);
        return;
    }
    if line.title {
        pen.put(line.indent, y, &line.label, pal.fg, false, false);
        return;
    }
    if line.muted {
        pen.put(line.indent, y, &line.label, pal.muted, false, false);
        return;
    }
    let e = pen.end(y);
    let switch = matches!(line.sign, "dot" | "ring") && !line.value.is_empty();
    // a pick's check keeps its column, with the words after it; every other row's words start at the indent:
    // there is no pointer sign, the selection bar says which row is selected (the dialog design notes)
    let picked = matches!(line.sign, "check" | "blank") && !line.continuation;
    if picked {
        let (g, c) = sign(&pen.g, &pal, line.sign);
        pen.put(line.indent, y, g, c, false, lit);
    }
    let label_color = if line.disabled || (line.action.is_none() && !line.continuation) {
        pal.muted
    } else {
        pal.fg
    };
    // an app's icon (#230): a picture's cells are main.rs's to draw; a letter is a tile of text in the band's color
    let mut x = if picked { line.indent + 2 } else { line.indent };
    if let Some(icon) = &line.icon {
        if let crate::page::Icon::Letter(c) = icon {
            pen.put(x, y, &format!("{c} "), pal.fg, false, false);
            for k in 0..crate::page::ICON_CELLS {
                if x + k < pen.w {
                    pen.buf[(x + k, y)].set_bg(pal.band);
                }
            }
        }
        x += crate::page::ICON_CELLS + 1;
    }
    pen.put(x, y, &line.label, label_color, false, lit);
    if switch {
        let (g, gc) = if line.sign == "dot" {
            (pen.g.dot, pal.accent)
        } else {
            (pen.g.ring, pal.muted)
        };
        pen.put(line.value_x, y, g, gc, false, lit);
        let wc = if line.value_muted { pal.muted } else { pal.fg };
        pen.put(line.value_x + 2, y, &line.value, wc, false, lit);
    } else if !line.value.is_empty() {
        pen.put(line.value_x, y, &line.value, if line.value_muted { pal.muted } else { pal.fg }, false, lit);
    }
    if !line.key.is_empty() {
        // the key that does what the row does, at the right, muted: as every menu draws its shortcuts (the dialog design notes)
        let room = if opens { 2 } else { 0 };
        pen.put(e.saturating_sub(3 + room + cells(&line.key) as u16), y, &line.key, pal.muted, false, lit);
    }
}

/// The row an item stands for, where it is a provider's row or a folder's.
fn row_of<'a>(app: &'a App, it: &Item) -> Option<&'a crate::model::Row> {
    match it {
        Item::Row(p, r) => app.providers[*p].rows.rows.get(*r),
        Item::Folder(i) => app.folder.as_ref().and_then(|(_, _, rows)| rows.rows.get(*i)),
        Item::Hit(i) => app.hits.get(*i).map(|(_, r)| r),
        _ => None,
    }
}

type Preview = Option<Picture>;

/// A line folded to `w` cells for a preview: every character kept, an indent too, broken after the
/// last space that fits past the indent, else where it must be.
pub fn fold(text: &str, w: usize) -> Vec<String> {
    let w = w.max(2);
    let mut out = vec![];
    let mut rest = text;
    while cells(rest) > w {
        let head = cut(rest, w);
        if head.is_empty() {
            break; // a character wider than the room: the line as it is, cut where it is drawn
        }
        let indent = head.len() - head.trim_start().len();
        let at = head[indent..].rfind(' ').map(|i| indent + i + 1).unwrap_or(head.len());
        out.push(rest[..at].trim_end().to_string());
        rest = &rest[at..];
    }
    out.push(rest.to_string());
    out
}

/// The preview (#120): what was said and the Ask row first, as in any view; under them the page as
/// large as the area allows, and its facts on the area's last row, muted. Returns the rows to click,
/// the picture to draw, and the pages a text takes at this size.
fn preview(app: &App, pen: &mut Pen, top: u16, bottom: u16, drawn: &mut Drawn) -> (Vec<(u16, usize)>, Preview, usize) {
    let said = app.items().len() as u16;
    let (picks, y) = if said > 0 {
        let end = (top + said).min(bottom.saturating_sub(6));
        (content(app, pen, top, end, drawn), end + 1)
    } else {
        (vec![], top)
    };
    let pal = pen.pal.clone();
    let Some(pv) = app.preview.as_ref() else { return (picks, None, 1) };
    let Some(pg) = pv.shown.as_ref() else {
        // a page slow to come: the message's row says the wait with the march, as an app opening has it
        // (App::view_wait); the page's place stays empty
        return (picks, None, 1);
    };
    let (x0, w) = (2u16, pen.w.saturating_sub(4));
    let foot = bottom.saturating_sub(1);
    // a blank row between the page and its facts
    let rows = foot.saturating_sub(y + 1);
    let mut facts = vec![];
    let mut pages = 1;
    let mut picture = None;
    if let Some(png) = &pg.picture {
        picture = Some(skip(
            pen,
            Picture {
                x: x0,
                y,
                w,
                h: rows,
                file: png.clone(),
                view: pv.viewport(),
                spectrogram: false,
            },
        ));
        if pg.pages > 1 {
            facts.push(format!("page {} of {}", pg.page, pg.pages));
        }
        facts.extend(pv.percent().map(|p| format!("{}%", p)));
        if pv.turn > 0 {
            facts.push(format!("turned {}\u{b0}", pv.turn as u32 * 90));
        }
    } else if let (Some((file, _)), Some(heard)) = (&pg.sound, &pv.heard) {
        let now = std::time::Instant::now();
        let at = pv.position(now);
        facts.push(format!("{} of {}", clock_of(at), clock_of(pg.seconds)));
        picture = sound(pen, pv, pg, heard, at, (x0, y, w, rows), file, drawn);
    } else if pg.sound.is_some() {
        // a long sound's waveform, still being drawn: its length now, the picture the moment it is there (#124)
        facts.push(format!("{} of {}", clock_of(pv.position(std::time::Instant::now())), clock_of(pg.seconds)));
        let said = pg.lines.len().min(rows.saturating_sub(3) as usize);
        for (k, l) in pg.lines.iter().take(said).enumerate() {
            pen.put(x0, y + k as u16, &cut_words(l, w as usize), pal.fg, pg.bold.contains(&k), false);
        }
        // the message's row says the waveform is being drawn, with the march (App::view_wait): the picture's place
        // stays empty until it is there
    } else if let Some(say) = &pg.say {
        // no preview: why, in the middle of the area
        let t = cut_words(say, w as usize);
        pen.put(x0 + w.saturating_sub(cells(&t) as u16) / 2, y + rows / 2, &t, pal.muted, false, false);
    } else {
        // a text: every line folded to the width, a page the area's rows; code numbered in a gutter
        let gutter = if pg.numbered { pg.lines.len().to_string().len() + 2 } else { 0 };
        let tw = (w as usize).saturating_sub(gutter);
        let mut folded = vec![];
        for (i, l) in pg.lines.iter().enumerate() {
            for (k, f) in fold(l, tw).into_iter().enumerate() {
                folded.push((i, f, k == 0));
            }
        }
        let per = (rows as usize).max(1);
        pages = folded.len().div_ceil(per).max(1);
        let page = pv.page.min(pages);
        for (r, (i, f, first)) in folded.iter().skip((page - 1) * per).take(per).enumerate() {
            let yy = y + r as u16;
            if pg.numbered && *first {
                pen.put(x0, yy, &format!("{:>1$}", i + 1, gutter - 2), pal.muted, false, false);
            }
            pen.put(x0 + gutter as u16, yy, f, pal.fg, pg.bold.contains(i), false);
        }
        if pages > 1 {
            facts.push(format!("page {} of {}", page, pages));
        }
    }
    facts.extend(pg.facts.iter().cloned());
    // the facts whole, as many as the row holds, the first ones first
    let mut row = String::new();
    for f in facts {
        let next = if row.is_empty() { f } else { format!("{}{}{}", row, SEP, f) };
        if cells(&next) > w as usize {
            break;
        }
        row = next;
    }
    pen.put(x0, foot, &row, pal.muted, false, false);
    (picks, picture, pages)
}

/// A picture's cells are sixel's: the buffer skips them (main.rs draws it).
fn skip(pen: &mut Pen, p: Picture) -> Picture {
    for yy in p.y..(p.y + p.h).min(pen.h) {
        for xx in p.x..(p.x + p.w).min(pen.w) {
            pen.buf[(xx, yy)].set_diff_option(CellDiffOption::Skip);
        }
    }
    p
}

/// Seconds as a clock: 3:45, 1:02:03.
fn clock_of(s: f64) -> String {
    let s = s.max(0.0) as u64;
    if s >= 3600 {
        format!("{}:{:02}:{:02}", s / 3600, s / 60 % 60, s % 60)
    } else {
        format!("{}:{:02}", s / 60, s % 60)
    }
}

/// The eighths of a cell, bottom up: a bar's top.
const EIGHTHS: [&str; 9] = [
    " ", "\u{2581}", "\u{2582}", "\u{2583}", "\u{2584}", "\u{2585}", "\u{2586}", "\u{2587}", "\u{2588}",
];
/// A sound's waveform, its spectrum and the rows between them, in cells.
const WAVE_ROWS: u16 = 4;
const BAND_ROWS: u16 = 6;
/// The spectrum's bars: a cell each, a cell between two.
const BAR_STEP: usize = 2;

/// A sound (#120): its lines (the title bold), its waveform (the part played in the accent, the rest
/// muted), its spectrum at the time played (or the whole sound's, stopped), and its spectrogram where
/// the area has room for it.
#[allow(clippy::too_many_arguments)]
fn sound(
    pen: &mut Pen,
    pv: &crate::preview::Preview,
    pg: &crate::preview::Page,
    heard: &crate::preview::Sound,
    at: f64,
    area: (u16, u16, u16, u16),
    file: &str,
    drawn: &mut Drawn,
) -> Preview {
    let pal = pen.pal.clone();
    let (x0, mut y, w, rows) = area;
    let end = y + rows;
    for (i, l) in pg.lines.iter().enumerate() {
        let bold = pg.bold.contains(&i);
        pen.put(x0, y, &cut_words(l, w as usize), if bold || i == 0 { pal.fg } else { pal.muted }, bold, false);
        y += 1;
    }
    y += 1;
    // the waveform: each cell a column's loudest, bottom up in eighths; played in the accent
    let n = heard.wave.len().max(1);
    let played = if pg.seconds > 0.0 { (at / pg.seconds).clamp(0.0, 1.0) } else { 0.0 };
    if y + WAVE_ROWS < end {
        for c in 0..w as usize {
            let (a, b) = (c * n / w as usize, ((c + 1) * n / w as usize).max(c * n / w as usize + 1).min(n));
            let loud = heard.wave[a..b].iter().cloned().fold(0.0f32, f32::max);
            let level = (loud * (WAVE_ROWS * 8) as f32).round().max(1.0) as u16;
            let color = if (c as f64 + 0.5) / w as f64 <= played { pal.accent } else { pal.muted };
            for r in 0..WAVE_ROWS {
                let fill = level.saturating_sub(r * 8).min(8) as usize;
                pen.put(x0 + c as u16, y + WAVE_ROWS - 1 - r, EIGHTHS[fill], color, false, false);
            }
        }
        drawn.wave = Some((x0, y, w, WAVE_ROWS));
        y += WAVE_ROWS + 1;
    }
    // the spectrum: its bands at the time played while it plays, else the whole sound's, low to high
    if y + BAND_ROWS < end {
        // a bar is a cell wide and a cell from the next at any width, as many as the row holds (v0.160): in a wide
        // window 28 bars stretched to five cells each. The spectrum is read from the spectrogram in that many bands
        let count = (w as usize / BAR_STEP).max(1);
        let bands: Vec<f32> = if pv.playing.is_some() {
            // between the two columns the time played falls in, blended, so the bars move and never jump (#152)
            let last = n.saturating_sub(1);
            let pos = (played * n as f64).min(last as f64);
            let (col, f) = (pos as usize, (pos - pos.floor()) as f32);
            let (a, b) = (heard.bands_at(col, count), heard.bands_at((col + 1).min(last), count));
            a.iter().zip(b.iter()).map(|(x, y)| x * (1.0 - f) + y * f).collect()
        } else {
            heard.bands(count)
        };
        for (k, v) in bands.iter().enumerate() {
            let level = (v / 255.0 * (BAND_ROWS * 8) as f32).round() as u16;
            for r in 0..BAND_ROWS {
                let fill = level.saturating_sub(r * 8).min(8) as usize;
                pen.put(x0 + (k * BAR_STEP) as u16, y + BAND_ROWS - 1 - r, EIGHTHS[fill], pal.accent, false, false);
            }
        }
        y += BAND_ROWS + 1;
    }
    // the spectrogram, where four rows or more are left
    (y + 4 <= end).then(|| {
        skip(
            pen,
            Picture {
                x: x0,
                y,
                w,
                h: end - y,
                file: file.to_string(),
                view: Viewport::FIT,
                spectrogram: true,
            },
        )
    })
}

// Wrapped control values share their label's selection and pointer target.
fn item_owner(items: &[Item], mut k: usize) -> usize {
    while k > 0 && matches!(&items[k], Item::Apps(l) if l.continuation) || k > 0 && matches!(&items[k], Item::Files(l) if l.continuation) {
        k -= 1;
    }
    k
}

/// Each item's row: one a line.
fn item_rows(items: &[Item]) -> Vec<usize> {
    (0..items.len()).collect()
}

/// A line that only frames the rows: a heading, or a line of air (an apps list draws both as its own lines).
fn framing(it: &Item) -> bool {
    match it {
        Item::Heading(_) | Item::Blank => true,
        Item::Apps(l) => l.heading || (l.label.is_empty() && l.value.is_empty()),
        Item::Files(l) => l.label.is_empty() && l.value.is_empty(),
        _ => false,
    }
}

fn content_start(items: &[Item], selected: Option<usize>, scroll: usize, room: usize) -> usize {
    let rows = item_rows(items);
    let total = rows.last().map(|r| r + 1).unwrap_or(0);
    let mut first = scroll.min(total.saturating_sub(room));
    if let Some(s) = selected.filter(|s| *s < items.len()) {
        let last = (s + 1..items.len()).take_while(|&k| item_owner(items, k) == s).last().unwrap_or(s);
        // the lit row with what frames it from above, its heading and the air before it, where they fit: walking up,
        // a group's heading comes into view with its first row, and the list's first row brings the top (v0.129.1)
        let head = (0..s).rev().take_while(|&k| framing(&items[k])).last().unwrap_or(s);
        let top = if rows[last] < rows[head] + room { rows[head] } else { rows[s] };
        first = first.min(top);
        if rows[last] >= first + room {
            first = (rows[last] + 1).saturating_sub(room).min(rows[s]);
        }
    }
    first
}

/// The current body's first line, including selection-driven scrolling. Pages
/// with long metadata use this same layout when handing focus to text scrolling.
pub fn body_scroll(app: &App) -> usize {
    let items = app.items();
    let all = app.list_room() as usize;
    let total = item_rows(&items).last().map(|r| r + 1).unwrap_or(0);
    let room = if total > all { all.saturating_sub(1) } else { all };
    let selected = app
        .in_list
        .then(|| items.iter().enumerate().filter(|(_, it)| app.pickable_item(it)).nth(app.sel).map(|(i, _)| i))
        .flatten();
    content_start(&items, selected, app.scroll, room)
}

/// A color being picked (v0.172), in cells: what it was beside what it is, its name and how it reads, then a strip
/// each for its hue, its shade and its strength and the list's other colors, a swatch two cells wide. The swatch in
/// use wears a line under it, and the strip the arrows are on is lit.
fn picker(app: &App, pen: &mut Pen, top: u16, bottom: u16, drawn: &mut Drawn, p: &crate::picker::Picker) {
    use crate::picker::Strip;
    let pal = pen.pal.clone();
    let rgb = |c: [u8; 3]| Color::Rgb(c[0], c[1], c[2]);
    let block = |pen: &mut Pen, x: u16, y: u16, c: [u8; 3]| {
        for k in 0..2 {
            if x + k < pen.end(y) && y < pen.h {
                let cell = &mut pen.buf[(x + k, y)];
                cell.set_symbol(" ");
                cell.set_bg(rgb(c));
            }
        }
    };
    let mut y = top;
    if y >= bottom {
        return;
    }
    let now = p.value();
    block(pen, 4, y, p.was);
    block(pen, 6, y, now);
    let name = app.asking_row().map_or("color", |r| r.text.as_str());
    let x = pen.put(9, y, name, pal.fg, false, false);
    if let Some(c) = p.contrast() {
        let said = format!("contrast {}.{}:1{}", c / 100, (c % 100) / 10, if c < 450 { ", hard to read" } else { "" });
        pen.put(x + 3, y, &said, if c < 450 { pal.alarm } else { pal.muted }, false, false);
    }
    y += 2;
    for strip in p.strips() {
        if y + 1 >= bottom {
            break;
        }
        let words = match strip {
            Strip::Hue => "hue",
            Strip::Shade => "shade",
            Strip::Strength => "strength",
            Strip::Theirs => &spark_theme::lang::tr("this theme"),
        };
        let on = p.strip == strip;
        pen.put(4, y, words, pal.fg, on, on);
        let at = p.at(strip);
        for (i, c) in p.swatches(strip).iter().enumerate() {
            let cx = 16 + 2 * i as u16;
            if cx + 2 > pen.end(y) {
                break;
            }
            block(pen, cx, y, *c);
            if i == at && (strip != Strip::Theirs || *c == now) {
                pen.put(cx, y + 1, "\u{2594}\u{2594}", pal.accent, false, false);
            }
            drawn.swatches.push((cx, cx + 2, y, strip, i));
        }
        y += 2;
    }
}

fn content(app: &App, pen: &mut Pen, top: u16, bottom: u16, drawn: &mut Drawn) -> Vec<(u16, usize)> {
    drawn.body = (top, bottom);
    if let Some(p) = &app.picker {
        picker(app, pen, top, bottom, drawn, p);
        return vec![];
    }
    let mut at = vec![];
    let items = app.list_items();
    let picks: Vec<usize> = items.iter().enumerate().filter(|(_, it)| app.pickable_item(it)).map(|(i, _)| i).collect();
    // a form of files keeps the list as it stood, its row lit; nothing in it takes a click while the prompt takes the name
    let form = app.files_form_nav();
    let selected = match form {
        Some(nav) => picks.get(nav.selected).copied().filter(|_| nav.in_list),
        None if app.in_list => picks.get(app.sel).copied(),
        None => None,
    };
    let n = items.len();
    let rows = item_rows(&items);
    let total = rows.last().map(|r| r + 1).unwrap_or(0);
    let all = bottom.saturating_sub(top) as usize;
    // a list longer than the area keeps its last line to say how many rows sit below
    let room = if total > all { all.saturating_sub(1) } else { all };
    let first = content_start(&items, selected, form.map_or(app.scroll, |nav| nav.scroll), room);
    let pal = pen.pal.clone();
    let below = items
        .iter()
        .enumerate()
        .filter(|(k, it)| {
            rows[*k] >= first + room
                && !matches!(it, Item::Heading(_) | Item::Blank)
                && !matches!(it, Item::Apps(line) if line.label.is_empty() && line.value.is_empty())
                && !matches!(it, Item::Files(line) if line.label.is_empty() && line.value.is_empty())
        })
        .count();
    if below > 0 {
        let y = top + room as u16;
        pen.put(4, y, BELOW, pal.muted, false, false);
        pen.put(6, y, &format!("{} more", below), pal.muted, false, false);
    }
    let (widths, right) = widths(app, &items, pen.w);
    // a row's words start at the row column, 4; in a list where rows carry a sign that means something (a check, a
    // reminder's dot or ring, a cross, a check on a file) the sign keeps that column and the words follow it at 6. The
    // sign that only said a row opens is gone: every row in a list opens (the dialog design notes)
    let base: u16 = if items
        .iter()
        .any(|it| row_of(app, it).is_some_and(|r| matches!(r.sign.as_str(), "dot" | "ring" | "check" | "cross")))
        || app.files_checks_any()
    {
        6
    } else {
        4
    };
    // a wide list ends where its words end (#141): its band, its arrows; both held while the view stays (#196)
    let end = if wide(pen.w) {
        list_end(
            app,
            &items[..n],
            &widths,
            items.iter().any(|it| row_of(app, it).is_some_and(|r| r.swatch.is_some())),
            base,
        )
        .clamp(WIDTH, pen.w)
    } else {
        pen.w
    };
    let (widths, end) = if app.searching() || pen.pane {
        (widths, end)
    } else {
        app.held_columns(widths, end)
    };
    // found from the home, each group lines up its own columns: a note's time is no file's size (#169)
    let mut parts: Vec<(usize, Vec<usize>, Vec<bool>)> = vec![];
    if app.searching() {
        let mut start = 0;
        for (k, it) in items.iter().enumerate() {
            if matches!(it, Item::Heading(_)) && k > start {
                let (w, r) = self::widths(app, &items[start..k], pen.w);
                parts.push((start, w, r));
                start = k;
            }
        }
        let (w, r) = self::widths(app, &items[start..], pen.w);
        parts.push((start, w, r));
    }
    let cols_at = |k: usize| match parts.iter().rev().find(|(s, _, _)| *s <= k) {
        Some((_, w, r)) => (w.clone(), r.clone()),
        None => (widths.clone(), right.clone()),
    };
    let samples = items.iter().any(|it| row_of(app, it).is_some_and(|r| r.swatch.is_some()));
    if wide(pen.w) {
        pen.right = end.min(pen.w);
    }
    // a group where any row carries a chip keeps the chip's column for every row, so their columns line up
    let chip_groups: Vec<Option<String>> = items
        .iter()
        .filter_map(|it| row_of(app, it))
        .filter(|r| !r.chip.is_empty())
        .map(|r| r.group.clone())
        .collect();
    // a list of settings: each control ends where the rows' arrows stand (#183)
    let controls = items.iter().any(|it| row_of(app, it).is_some_and(|r| r.step.is_some() || r.switch.is_some()));
    for (k, it) in items.iter().enumerate().filter(|(k, _)| rows[*k] >= first && rows[*k] < first + room) {
        let y = top + (rows[k] - first) as u16;
        // Hovering a shared shortcut changes its visual emphasis, not the
        // selection that gives the contextual shortcut its action.
        let lit = Some(item_owner(&items, k)) == selected;
        // the band is the list column, its first cell to the list's end: the same for every row of the list,
        // whatever the window's size, the row's glyphs and two cells of air inside it
        let band = (0, pen.end(y));
        if let Some(n) = picks.iter().position(|i| *i == item_owner(&items, k)).filter(|_| form.is_none()) {
            at.push((y, n));
        }
        if lit {
            // the selection bar: the one signal, a background and nothing else (the dialog design notes)
            for x in band.0..band.1 {
                pen.buf[(x, y)].set_bg(pal.lit);
            }
        }
        // a category's heading in the list of apps is a click's target, not a pick (the dialog design notes, v0.124.4)
        if let Item::Apps(line) = it {
            if line.heading && app.view == View::Apps && app.apps.page == crate::apps::Page::List {
                drawn.heads.push((line.indent, line.indent + cells(&line.label) as u16, y, line.label.clone()));
            }
        }
        // a heading of the workspace place is one too
        if let Item::Heading(h) = it {
            if app.view == View::Dest(crate::app::WORKSPACE_DEST) {
                drawn.heads.push((2, 2 + cells(h) as u16, y, h.clone()));
            }
        }
        let chips = row_of(app, it).is_some_and(|r| chip_groups.contains(&r.group));
        let (w, r) = cols_at(k);
        // a value's arrows take a click, each with a cell of air on either side so it is easy to hit (#175)
        if let (Some((less, more)), Some(n)) = (
            item_line(app, pen, it, y, lit, (&w, &r, samples, chips, controls, base)),
            picks.iter().position(|i| *i == k),
        ) {
            drawn.steps.push((less.saturating_sub(1), less + 2, y, n, false));
            drawn.steps.push((more - 1, more + 2, y, n, true));
        }
        // an app's icon (#230): its cells are sixel's, so the buffer skips them; main.rs draws it on the row's ground
        if let Item::Apps(line) = it {
            if let Some(crate::page::Icon::Picture(file)) = &line.icon {
                let x = line.indent;
                for k in 0..crate::page::ICON_CELLS {
                    if x + k < pen.w {
                        pen.buf[(x + k, y)].set_diff_option(CellDiffOption::Skip);
                    }
                }
                drawn.icons.push(IconAt { x, y, file: file.clone(), lit });
            }
        }
    }
    pen.right = pen.w;
    at
}

/// Two panes (the dialog design notes): each half of the column drawn into a buffer of its own and laid in place, the
/// active pane as the list is drawn at that width with the bar in its half alone and its path first in the text
/// color, the other beside it with no bar and its path muted; nothing else tells them apart.
fn panes(app: &App, pen: &mut Pen, top: u16, bottom: u16, drawn: &mut Drawn) -> Vec<(u16, usize)> {
    let pal = pen.pal;
    let h = pen.h;
    let (lw, rw) = pane_widths(pen.w);
    let ((ax, aw), (ox, ow)) = match app.files.other_side {
        Side::Right => ((0, lw), (lw + 1, rw)),
        Side::Left => ((lw + 1, rw), (0, lw)),
    };
    let mut abuf = Buffer::empty(Rect::new(0, 0, aw, h));
    abuf.set_style(Rect::new(0, 0, aw, h), Style::default().fg(pal.fg));
    let mut d = Drawn::default();
    let picks = {
        let mut p = Pen {
            buf: &mut abuf,
            pal,
            w: aw,
            h,
            right: aw,
            pane: true,
            g: app.glyphs,
        };
        let title = app.folder.as_ref().map(|(_, _, r)| r.title.clone()).unwrap_or_default();
        p.put(2, top, &cut_middle(&title, aw.saturating_sub(4) as usize), pal.fg, false, false);
        content(app, &mut p, top + 1, bottom, &mut d)
    };
    blit_rows(pen.buf, &abuf, ax, top, bottom);
    d.shift(ax);
    drawn.heads = d.heads;
    drawn.steps = d.steps;
    drawn.body = d.body;
    drawn.columns = (ax, ax + aw);
    // the line between the panes, in the rules' color
    for y in top..bottom {
        pen.put(lw, y, DIVIDE, pal.lit, false, false);
    }
    if let Some(other) = &app.files.other {
        let mut obuf = Buffer::empty(Rect::new(0, 0, ow, h));
        obuf.set_style(Rect::new(0, 0, ow, h), Style::default().fg(pal.fg));
        let (opicks, opath) = {
            let mut p = Pen {
                buf: &mut obuf,
                pal,
                w: ow,
                h,
                right: ow,
                pane: true,
                g: app.glyphs,
            };
            other_pane(app, &mut p, other, top, bottom)
        };
        blit_rows(pen.buf, &obuf, ox, top, bottom);
        drawn.other_picks = opicks;
        drawn.other_path = opath.map(|(a, b, y)| (a + ox, b + ox, y));
        drawn.other_columns = (ox, ox + ow);
    }
    picks
}

/// A span of cells on a row: (x0, x1, y).
type Cells = Option<(u16, u16, u16)>;

/// The other pane: its path muted, its rows as the list draws them with its own words' filter, no bar; the rows
/// to click and the path's cells.
fn other_pane(app: &App, pen: &mut Pen, pane: &Pane, top: u16, bottom: u16) -> (Vec<(u16, usize)>, Cells) {
    let pal = pen.pal.clone();
    let title = pane.title();
    let e = pen.put(2, top, &cut_middle(&title, pen.w.saturating_sub(4) as usize), pal.muted, false, false);
    let path = (!title.is_empty()).then_some((2, e, top));
    let (Some(rows), Some(p)) = (&pane.rows, app.files()) else {
        return (vec![], path);
    };
    let words = app.prompts.restore(&View::Folder(p, pane.uri.clone()));
    let shape = FolderShape {
        own: true,
        ..FolderShape::default()
    };
    let items = app.folder_items(p, rows, &words, &shape);
    let row_at = |it: &Item| match it {
        Item::Folder(i) => rows.rows.get(*i),
        _ => None,
    };
    let picks: Vec<usize> = items
        .iter()
        .enumerate()
        .filter(|(_, it)| row_at(it).is_some_and(App::pickable))
        .map(|(i, _)| i)
        .collect();
    let top = top + 1;
    let all = bottom.saturating_sub(top) as usize;
    let total = items.len();
    let room = if total > all { all.saturating_sub(1) } else { all };
    let selected = pane.in_list.then(|| picks.get(pane.sel).copied()).flatten();
    let first = content_start(&items, selected, pane.scroll, room);
    let below = items
        .iter()
        .enumerate()
        .filter(|(k, it)| *k >= first + room && !matches!(it, Item::Heading(_) | Item::Blank))
        .count();
    if below > 0 {
        let y = top + room as u16;
        pen.put(4, y, BELOW, pal.muted, false, false);
        pen.put(6, y, &format!("{} more", below), pal.muted, false, false);
    }
    let base: u16 = if items
        .iter()
        .filter_map(row_at)
        .any(|r| matches!(r.sign.as_str(), "dot" | "ring" | "check" | "cross"))
        || !pane.checks.is_empty()
    {
        6
    } else {
        4
    };
    let mut at = vec![];
    for (k, it) in items.iter().enumerate().filter(|(k, _)| *k >= first && *k < first + room) {
        let y = top + (k - first) as u16;
        match it {
            Item::Heading(h) => {
                pen.put(2, y, h, pal.muted, false, false);
            }
            Item::Folder(i) => {
                if let Some(row) = rows.rows.get(*i) {
                    pane_row(pen, row, y, false, base, panes_wide(app));
                    file_mark(pen, row, y, false, base, &pane.checks);
                }
                if let Some(n) = picks.iter().position(|x| *x == k) {
                    at.push((y, n));
                }
            }
            _ => {}
        }
    }
    (at, path)
}

/// A column under this many cells keeps each pane's size alone and writes the folder's summary short
/// (the dialog design notes). The column decides, not the pane: an even column splits in two widths, and both panes keep one
/// shape.
const PANES_WIDE: u16 = 80;

fn panes_wide(app: &App) -> bool {
    app.col_w() >= PANES_WIDE
}

/// The text cut to `n` cells, an ellipsis where it was cut.
fn ellipsis(text: &str, n: usize) -> String {
    if cells(text) > n {
        format!("{}\u{2026}", cut(text, n.saturating_sub(1)))
    } else {
        text.to_string()
    }
}

/// A file row's check, while a row of its list is checked: the check on an accent cell, or an empty square, in the column
/// before the name; so it reads apart from the bare check of a list of choices.
fn file_mark(pen: &mut Pen, row: &crate::model::Row, y: u16, lit: bool, base: u16, checks: &[String]) {
    if base <= 4 || checks.is_empty() || !crate::files::checkable(row) {
        return;
    }
    let pal = pen.pal.clone();
    if checks.contains(&row.id) {
        pen.buf.set_string(base - 2, y, CHECK, Style::default().fg(pal.surface).bg(pal.accent));
    } else {
        pen.put(base - 2, y, EMPTY_SQUARE, pal.muted, false, lit);
    }
}

/// A row of a pane (the dialog design notes): its name, its size or count at the pane's right edge, two cells of
/// air there; in a wide column the size stands before the date column. The name is cut in its middle where its row
/// would overflow. The folder's summary is muted, and short in a narrower column.
fn pane_row(pen: &mut Pen, row: &crate::model::Row, y: u16, lit: bool, base: u16, wide: bool) {
    let pal = pen.pal.clone();
    let edge = pen.w.saturating_sub(2);
    let room = edge.saturating_sub(base) as usize;
    if crate::files::is_summary(row) {
        let short = if wide { None } else { crate::files::short_summary(&row.text) };
        pen.put(base, y, &ellipsis(short.as_deref().unwrap_or(&row.text), room), pal.muted, false, lit);
        return;
    }
    let ink = if row.muted { pal.muted } else { pal.fg };
    let Some(size) = row.columns.first().filter(|c| !c.is_empty()) else {
        pen.put(base, y, &ellipsis(&row.text, room), ink, false, lit);
        return;
    };
    let end = if wide { pen.w.saturating_sub(14) } else { edge };
    let at = end.saturating_sub(cells(size) as u16);
    let name = crate::scrub::cut_middle(&row.text, at.saturating_sub(base + 2) as usize);
    pen.put(base, y, &name, ink, false, lit);
    pen.put(at, y, size, pal.muted, false, lit);
    if let Some(date) = row.columns.get(1).filter(|_| wide) {
        pen.put(pen.w.saturating_sub(11), y, &cut(date, 9), pal.muted, false, lit);
    }
}

/// A setting's words: its section's own state, which reads better than its purpose where it has one (on, a level, a
/// name).
pub(crate) fn setting_words(app: &App, label: &str, purpose: &str) -> String {
    let state = if label == "talk" {
        Some(spark_theme::lang::tr(if app.talk == Talk::Off { "off" } else { "click the mic" }))
    } else {
        app.providers
            .iter()
            .find(|p| p.label == label)
            .map(|p| p.title.clone())
            .filter(|t| !t.is_empty())
    };
    state.unwrap_or_else(|| spark_theme::lang::tr(purpose))
}

/// Where a wide list's words end (#141): a place's or a setting's name and state, a row's name and columns, then its
/// arrow and two cells of air.
fn list_end(app: &App, items: &[Item], widths: &[usize], samples: bool, base: u16) -> u16 {
    let cols: usize = widths.iter().enumerate().skip(1).map(|(k, w)| w + if k == 1 { 2 } else { 3 }).sum();
    let row = (if samples { base as usize + 3 } else { base as usize }) + widths.first().copied().unwrap_or(0) + cols + 4;
    let words = items
        .iter()
        .filter_map(|it| match it {
            Item::Dest(d) => Some(PURPOSE_X as usize + cells(&app.dest_state(*d).unwrap_or_else(|| spark_theme::lang::tr(DESTS[*d].purpose))) + 3),
            Item::Setting(i) => Some(PURPOSE_X as usize + cells(&setting_words(app, SETTINGS[*i].0, SETTINGS[*i].2)) + 3),
            _ => None,
        })
        .max()
        .unwrap_or(0);
    row.max(words) as u16
}

/// A cell that starts or ends with a figure: a size, a count, a time.
fn figure(col: &str) -> bool {
    // an empty folder's count is one too: an empty trash keeps the sizes beside it on their right edge (#130)
    col == "empty" || col.chars().next().is_some_and(|c| c.is_ascii_digit()) || col.chars().last().is_some_and(|c| c.is_ascii_digit())
}

/// The widths of a list's columns: the name, then each column, so they line up (the name 26 cells at most);
/// and per column whether every cell in it is a figure, so the column lines up on its right edge.
fn widths(app: &App, items: &[Item], w: u16) -> (Vec<usize>, Vec<bool>) {
    let mut cols: Vec<usize> = vec![];
    let mut right: Vec<bool> = vec![];
    let mut names = 0;
    let mut counted = false;
    for row in items.iter().filter_map(|it| row_of(app, it)) {
        let columns = row_columns(row, wide(w));
        // a palette's row has only its chip: its name still counts, so every chip stands in one column (#195)
        if columns.is_empty() && row.step.is_none() && row.key.is_none() && row.chip.is_empty() {
            continue;
        }
        counted = true;
        names = names.max(cells(&row.text));
        for (k, col) in columns.iter().enumerate() {
            if cols.len() <= k {
                cols.push(0);
                right.push(true);
            }
            cols[k] = cols[k].max(cells(col));
            right[k] = right[k] && figure(col);
        }
    }
    if !counted {
        return (vec![], vec![]);
    }
    let mut widths = vec![names.min(name_cap(w))];
    widths.extend(cols);
    (widths, right)
}

/// A name's cells at most in a list of `w` cells: 26 in the dialog's own size, up to 48 in a wide list (#141), so a long
/// name is whole and its columns still fit.
fn name_cap(w: u16) -> usize {
    if wide(w) {
        (w.saturating_sub(70) as usize).clamp(26, 48)
    } else {
        26
    }
}

/// A row's columns: its wide ones in a wide list where it has them (a file's kind, size, and date with the time,
/// #141), else its own.
fn row_columns(row: &crate::model::Row, wide: bool) -> &[String] {
    match &row.wide {
        Some(c) if wide => c,
        _ => &row.columns,
    }
}

/// A switch: on is the accent's dot and the word, off a ring and the word muted (#183).
fn switch_cells(pen: &mut Pen, x: u16, y: u16, on: bool, lit: bool) {
    // two cells and a word, off then on, as the window draws a switch (line 046)
    let (cells, cc, word, wc) = if on {
        (pen.g.gauge_on.repeat(2), pen.pal.accent, "on", pen.pal.accent)
    } else {
        (format!("{}{}", pen.g.gauge_on, pen.g.gauge_off), pen.pal.muted, "off", pen.pal.muted)
    };
    pen.put(x, y, &cells, cc, false, lit);
    pen.put(x + 3, y, &spark_theme::lang::tr(word), wc, false, lit);
}

/// One row: its sign at 4, its text at 6, its columns lined up (the first right-aligned, a size; the rest left), its arrow when it opens more.
/// A row: its sign at 4, its text at 6, or at 9 in a list where rows carry a color's sample, the sample at 6.
/// A value row gives back the cells of its two arrows (#175). In a list of settings a control ends where the rows'
/// arrows stand (#183): a value between its arrows, a switch, a choice's name before its arrow.
fn row_line(pen: &mut Pen, row: &crate::model::Row, y: u16, lit: bool, cols: Cols, opens: bool) -> Option<(u16, u16)> {
    let (widths, right, samples, chips, controls, base) = cols;
    let pal = pen.pal.clone();
    // a sign that means something keeps its column before the words; the one that said a row opens is gone (the dialog
    // design notes)
    if base > 4 && matches!(row.sign.as_str(), "dot" | "ring" | "check" | "cross") {
        let (g, c) = sign(&pen.g, &pal, &row.sign);
        pen.put(base - 2, y, g, c, false, lit);
    }
    let tx = if samples { base + 3 } else { base };
    if let Some([r, gr, b]) = row.swatch {
        pen.put(base, y, SAMPLE, Color::Rgb(r, gr, b), false, lit);
    }
    // a file's or a folder's name cut in its middle, its type kept (#140); other rows' at their end; a wide list's whole
    let columns = row_columns(row, wide(pen.w));
    let cap = name_cap(pen.w);
    // a row's words end two cells before the column's edge (#223): the window's air is the dialog's own since
    // v0.124.5, so the last column is cut there, with its ellipsis, and the bar alone reaches the edge
    let edge = pen.end(y).saturating_sub(if opens { 4 } else { 2 });
    let name = if columns.is_empty() {
        // a row that is its words alone (the folder's own row): cut with an ellipsis where it would overflow
        ellipsis(&row.text, edge.saturating_sub(tx) as usize)
    } else if row.id.starts_with("files:") {
        crate::scrub::cut_middle(&row.text, cap)
    } else {
        cut(&row.text, cap)
    };
    // the folder's own row is muted: a summary, not a row among the rows (the dialog design notes)
    let ink = if row.muted || crate::files::is_summary(row) { pal.muted } else { pal.fg };
    let mut x = pen.put(tx, y, &name, ink, false, lit);
    let name_end = tx + widths.first().copied().unwrap_or(0) as u16;
    // a control's last cell is where the rows' arrows stand
    let end = pen.end(y).saturating_sub(2);
    // what stands after the name is read from the row's kind, as the window reads it (line 019)
    use crate::row_kind::RowKind;
    match (crate::row_kind::of(row), &row.step, &row.switch) {
        (RowKind::Amount | RowKind::Choice, Some(st), _) => {
            // a value is changed on its own control: Left and Right step it, no arrows drawn beside it (line 029); it
            // keeps the room of its widest, so the name stands still as it changes
            let wv = st.width() as u16;
            let x0 = if controls { end.saturating_sub(wv) } else { name_end + 2 };
            let v = st.value_fit();
            pen.put(
                x0 + wv.saturating_sub(cells(&v) as u16),
                y,
                &v,
                if lit { pal.accent } else { pal.fg },
                false,
                lit,
            );
            return None;
        }
        (RowKind::Switch, _, Some(sw)) => {
            let (on, off) = (spark_theme::lang::tr("on"), spark_theme::lang::tr("off"));
            let room = cells(&on).max(cells(&off)) as u16 + 3; // two cells, a cell, and the longer word
            let x0 = if controls { end.saturating_sub(room) } else { name_end + 2 };
            switch_cells(pen, x0, y, sw.on, lit);
            return None;
        }
        _ => {}
    }
    if (controls || row.choice) && row.children.is_some() && !columns.is_empty() {
        // a choice among settings: its name, then its arrow where the rows' arrows stand (#183)
        let v = cut(&columns[0], 16);
        pen.put(end.saturating_sub(cells(&v) as u16 + 2), y, &v, pal.muted, false, lit);
        return None;
    }
    if !row.chip.is_empty() {
        chip(pen, name_end.max(x) + 2, y, &row.chip); // after the name, whatever the list's columns are
    }
    // the key that does what the row does, as a key is drawn everywhere: a chip (#144)
    if let Some(k) = &row.key {
        pen.chip(name_end.max(x) + 2, y, k);
    }
    // a row's columns, unless its one column is its picture's caption (the wallpaper list); a file with a picture keeps its size and date (#112)
    if !columns.is_empty() && !widths.is_empty() && (row.preview.is_none() || columns.len() > 1) {
        x = if chips { name_end + CHIP + 2 } else { name_end };
        for (k, col) in columns.iter().enumerate() {
            let w = widths.get(k + 1).copied().unwrap_or(0) as u16;
            let cw = cells(col) as u16;
            // a size, a count or a time lines up on its right edge; words (a palette's name) on their left
            let numeric = right.get(k).copied().unwrap_or(false); // a column of sizes, counts or times: its right edge
            let at = if k == 0 && numeric {
                x + 2 + w.saturating_sub(cw)
            } else if k == 0 {
                x + 2
            } else {
                x + 3
            };
            let room = edge.saturating_sub(at) as usize;
            // a number cut is no number: whole or not drawn at all (nor what follows it); words are cut at a word
            if numeric && cw as usize > room {
                break;
            }
            pen.put(at, y, &cut_words(col, room), pal.muted, false, lit);
            x = if k == 0 { x + 2 + w } else { x + 3 + w };
        }
    }
    None
}

/// A palette's chip, CHIP cells on its own ground: a dot in the accent and in each hue after it. A
/// chip's colors are the data's, as a sample's are, never the dialog's own slots. One color alone (the
/// ground, a color for the wallpaper) is a block of that color.
fn chip(pen: &mut Pen, x: u16, y: u16, c: &[[u8; 3]]) {
    chip_cells(pen, x, y, c, 0..CHIP);
}

fn chip_cells(pen: &mut Pen, x: u16, y: u16, c: &[[u8; 3]], ks: std::ops::Range<u16>) {
    let rgb = |v: &[u8; 3]| Color::Rgb(v[0], v[1], v[2]);
    let Some(ground) = c.first().map(rgb) else { return };
    for k in ks {
        if x + k >= pen.end(y) || y >= pen.h {
            return;
        }
        let (sym, fg) = match k {
            0 | 8 => (" ", ground),
            _ => (DOT, c.get(k as usize + 1).map(rgb).unwrap_or(ground)),
        };
        let cell = &mut pen.buf[(x + k, y)];
        cell.set_symbol(sym);
        cell.set_fg(fg);
        cell.set_bg(ground);
    }
}

/// A month's cells across, and the air after it: the Calendar's months start at 2, 32, 62 (#141).
const MONTH_STEP: u16 = 30;

/// The time at the end of the header's clock, after the middle dot ("10:24", or "9:05 AM" on a
/// twelve-hour clock): its figures, and AM or PM.
fn time_of(clock: &str) -> Option<(&str, Option<&str>)> {
    let t = clock.rsplit('\u{b7}').next()?.trim();
    let (hm, half) = match t.split_once(' ') {
        Some((a, b)) => (a, Some(b)),
        None => (t, None),
    };
    (hm.contains(':') && hm.chars().all(|c| c.is_ascii_digit() || c == ':')).then_some((hm, half))
}

/// The Calendar: the time in large figures, from the header's clock (#41); then this month and the
/// next side by side, today a chip and a day with a reminder in the accent; left and right move both.
/// The reminders, to add, mark done or snooze, are the content's rows below. Returns the row after
/// the months.
fn calendar(app: &App, pen: &mut Pen, clock: &str, top: u16, bottom: u16) -> u16 {
    use crate::calendar::strokes;
    let pal = pen.pal.clone();
    let mut top = top;
    // the figures where they leave room for a month under them, with a row of air between
    if let Some((hm, half)) = time_of(clock).filter(|_| bottom >= top + 6 + 8) {
        let rows = strokes(hm);
        let wide = rows.first().map(|r| cells(r)).unwrap_or(0) as u16;
        for (k, l) in rows.iter().enumerate() {
            pen.put(2, top + k as u16, l, pal.accent, false, false);
        }
        if let Some(h) = half {
            pen.put(2 + wide + 2, top + rows.len() as u16 - 1, h, pal.muted, false, false);
        }
        top += rows.len() as u16 + 1;
    }
    // as many months side by side as fit: two in the dialog's own size, more in full screen (#141), else this month alone
    let across = (pen.w.saturating_sub(2) + 2) / MONTH_STEP;
    let mut low = top;
    for k in 0..across.max(1) {
        low = low.max(month(app, pen, 2 + k * MONTH_STEP, top, bottom, k as i32).unwrap_or(top));
    }
    low
}

/// One month as weeks at (x0, top), `k` months after the first the Calendar shows: today a chip, a day with a
/// reminder in the accent. Returns the row after it; None before the day is known.
fn month(app: &App, pen: &mut Pen, x0: u16, top: u16, bottom: u16, k: i32) -> Option<u16> {
    use crate::calendar::{shift, weeks_from, ymd};
    let pal = pen.pal.clone();
    // the reminders provider's rows that are for a day
    let dated: Vec<(i32, u32, u32)> = app
        .providers
        .iter()
        .find(|p| p.label == "reminders")
        .map(|p| p.rows.rows.iter().filter_map(|r| ymd(r.date.as_deref()?)).collect())
        .unwrap_or_default();
    let (ty, tm, td) = app.today?;
    let (yr, mo) = shift(ty, tm, app.month_offset + k);
    let mut y = top;
    pen.put(x0, y, &format!("{} {}", crate::calendar::month((mo - 1) as usize), yr), pal.muted, false, false);
    y += 1;
    for i in 0..7 {
        let d = crate::calendar::day_head((i + usize::from(app.monday_first)) % 7);
        pen.put(x0 + i as u16 * 4, y, &d, pal.muted, false, false);
    }
    y += 1;
    let end = (y + 6).min(bottom);
    for wk in weeks_from(yr, mo, app.monday_first) {
        if y >= bottom {
            break;
        }
        for (i, d) in wk.iter().enumerate() {
            let Some(d) = d else { continue };
            let x = x0 + i as u16 * 4;
            let n = format!("{:>2}", d);
            if (yr, mo, *d) == (ty, tm, td) {
                pen.chip(x - 1, y, &n); // today, a cell of air each side
            } else if dated.contains(&(yr, mo, *d)) {
                pen.put(x, y, &n, pal.accent, true, false);
            } else {
                pen.put(x, y, &n, pal.fg, false, false);
            }
        }
        y += 1;
    }
    // six weeks' room whatever the month: Left and Right never move what is under it (#196)
    Some(end.max(y))
}

/// A rendered buffer as text and tokens: the 60 characters of each row,
/// then one line of two codes a cell -- the text's slot (f fg, m muted,
/// a accent, r alarm, s surface, l lit: the rule; upper case when bold) and the ground
/// (. the surface, l lit, a accent, b the header's band). A cell a picture takes is #.
pub fn snapshot(buf: &Buffer, pal: &Palette) -> String {
    let slot = |c: Color| -> char {
        if c == pal.fg || c == Color::Reset {
            'f'
        } else if c == pal.muted {
            'm'
        } else if c == pal.accent {
            'a'
        } else if c == pal.alarm {
            'r'
        } else if c == pal.surface {
            's'
        } else if c == pal.lit {
            'l'
        } else {
            '?'
        }
    };
    let mut text = String::new();
    let mut codes = String::new();
    for y in 0..buf.area.height {
        let mut skip_next = 0;
        for x in 0..buf.area.width {
            let c = &buf[(x, y)];
            if skip_next > 0 {
                skip_next -= 1;
            } else if c.diff_option == CellDiffOption::Skip {
                text.push('#');
            } else {
                let sym = c.symbol();
                text.push_str(if sym.is_empty() { " " } else { sym });
                skip_next = cells(sym).saturating_sub(1);
            }
            // a color's sample is the data's color, not a palette slot: w
            let mut f = if c.symbol() == "\u{2588}" && slot(c.fg) == '?' { 'w' } else { slot(c.fg) };
            if c.modifier.contains(Modifier::BOLD) {
                f = f.to_ascii_uppercase();
            }
            let g = if c.bg == pal.lit {
                'l'
            } else if c.bg == pal.accent {
                'a'
            } else if c.bg == pal.band {
                'b'
            } else {
                '.'
            };
            codes.push(f);
            codes.push(g);
        }
        text.push('\n');
        codes.push('\n');
    }
    format!("{}\n{}", text, codes)
}

/// A rendered buffer as an HTML page in its real colors, for a person to
/// look at before a golden is kept (the tests write it under RENDER_HTML).
pub fn html(buf: &Buffer, pal: &Palette, caption: &str) -> String {
    let hex = |c: Color, d: Color| match if c == Color::Reset { d } else { c } {
        Color::Rgb(r, g, b) => format!("#{:02x}{:02x}{:02x}", r, g, b),
        _ => "inherit".into(),
    };
    let esc = |s: &str| s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;");
    let mut out = format!(
        "<div><p style=\"color:{};font-size:13px;margin:0 0 8px\">{}</p><div style=\"background:{};padding:0;white-space:pre;width:{}ch;line-height:19px\">",
        hex(pal.muted, pal.muted),
        esc(caption),
        hex(pal.surface, pal.surface),
        buf.area.width
    );
    for y in 0..buf.area.height {
        let mut skip = 0;
        for x in 0..buf.area.width {
            let c = &buf[(x, y)];
            if skip > 0 {
                skip -= 1;
                continue;
            }
            let sym = if c.diff_option == CellDiffOption::Skip { "\u{2593}" } else { c.symbol() };
            skip = cells(sym).saturating_sub(1);
            let bold = if c.modifier.contains(Modifier::BOLD) { "font-weight:700;" } else { "" };
            out.push_str(&format!(
                "<span style=\"color:{};background:{};{}display:inline-block;width:{}ch\">{}</span>",
                hex(c.fg, pal.fg),
                hex(c.bg, pal.surface),
                bold,
                cells(sym).max(1),
                esc(if sym.is_empty() { " " } else { sym })
            ));
        }
        out.push('\n');
    }
    out.push_str("</div></div>");
    out
}

/// A row of help in the grid: its words, and its key a chip at the right where it has one; muted where it opens nothing.
fn help_line(pen: &mut Pen, y: u16, words: &str, key: &str, live: bool, opens: bool, lit: bool) {
    let e = pen.end(y).saturating_sub(if opens { 2 } else { 0 });
    // an action left with no key has no chip: the row says so by showing none
    let kx = if key.is_empty() { e } else { e.saturating_sub(3 + cells(key) as u16 + 2) };
    let ink = if live { pen.pal.fg } else { pen.pal.muted };
    pen.put(4, y, &cut_words(words, kx.saturating_sub(6) as usize), ink, false, lit);
    if !key.is_empty() {
        pen.chip(kx, y, key);
    }
}
