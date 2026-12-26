//! The card: one component for the login screen and the lock. A band at
//! its head (what the card is for, the time), the account's name large,
//! the machine under it, the question PAM asks and its field, one line for
//! what was said, and the keys. Every part has its own place, kept whatever
//! the step: nothing on the card moves when PAM turns, and the card never
//! moves when the keyboard comes (it stands where it will stand with the
//! keyboard's panel under it).
//!
//! The card is drawn in the text's cells: a place is a column and a row,
//! halves allowed for the eye. A window turns them into pixels, a terminal
//! keeps the whole cells. Colors are roles, the palette's own.

use crate::auth::{cells, cut, Device};
use crate::lock::{Lock, Stage};
use crate::login::{Key, Login, Note, Power, Session, Step, View};

/// The card's width, and the room either side of what it holds, in cells: narrower on a screen too narrow for it,
/// down to MIN_WIDTH.
pub const WIDTH: f64 = 56.0;
pub const MIN_WIDTH: f64 = 36.0;
pub const INNER: f64 = 3.0;

const BAND: f64 = 0.0;
const TITLE: f64 = 4.0;
const SUB: f64 = 6.2;
const PROMPT: f64 = 8.7;
const FIELD: f64 = 10.0;
const NOTE: f64 = 13.0;
const SESSION: f64 = 15.0;
const LOCK_HINT: f64 = 15.0;
const LOGIN_HINT: f64 = 17.0;
const FOOT: f64 = 20.0;
/// The cards' heights, in rows: the same for every step of each.
pub const LOCK_ROWS: f64 = 18.0;
pub const LOGIN_ROWS: f64 = 23.0;
/// The gap between key chips, in cells.
const GAP: f64 = 3.0;
/// How tall a device's sign is, in rows: 32 pixels at a 20-pixel row.
pub const SIGN_ROWS: f64 = 1.6;

pub const BULLET: &str = "\u{2022}";
pub const CURSOR: &str = "\u{258f}";
pub const DOT: &str = "\u{25cf}";
pub const RING: &str = "\u{25cb}";
pub const CROSS: &str = "\u{2717}";

/// A palette's role.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tone {
    /// The card's own ground: the panel's.
    Ground,
    Band,
    Lit,
    Fg,
    Muted,
    Accent,
    Alarm,
    Ok,
}

/// A sign of the bar's family (session/src/icons.rs).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Sign {
    Lock,
    Finger,
    Token,
    Card,
}

impl Sign {
    pub fn of(d: Device) -> Sign {
        match d {
            Device::Finger => Sign::Finger,
            Device::Token => Sign::Token,
            Device::Card => Sign::Card,
        }
    }
    /// Its drawing's name in icons.rs.
    pub fn name(self) -> &'static str {
        match self {
            Sign::Lock => "lock",
            Sign::Finger => "finger",
            Sign::Token => "token",
            Sign::Card => "card",
        }
    }
}

/// One thing drawn, at a column and a row of the card.
#[derive(Clone, Debug, PartialEq)]
pub enum Mark {
    Fill {
        col: f64,
        row: f64,
        cols: f64,
        rows: f64,
        tone: Tone,
    },
    /// Words; `big` ones are the account's name, a size and a half and more (a terminal draws them bold).
    Text {
        col: f64,
        row: f64,
        text: String,
        tone: Tone,
        bold: bool,
        big: bool,
    },
    /// A sign, square, `rows` tall.
    Sign {
        col: f64,
        row: f64,
        rows: f64,
        sign: Sign,
        tone: Tone,
    },
}

/// What a click or a tap on the card lands on.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Hit {
    /// The field: a touch brings the keyboard.
    Field,
    /// The account's name: another account (the login screen's).
    Name,
    Session(Session),
    /// A key chip and its words: what its key does.
    Key(Key),
}

#[derive(Clone, Debug, PartialEq)]
pub struct Spot {
    pub col: f64,
    pub row: f64,
    pub cols: f64,
    pub rows: f64,
    pub hit: Hit,
}

#[derive(Clone, Debug, PartialEq, Default)]
pub struct Card {
    /// Its width and height, in cells.
    pub cols: f64,
    pub rows: f64,
    pub marks: Vec<Mark>,
    pub spots: Vec<Spot>,
}

impl Card {
    /// What the card holds is this wide.
    fn room(&self) -> f64 {
        self.cols - 2.0 * INNER
    }

    /// What the card's cell (col, row) holds, counted from its corner.
    pub fn hit(&self, col: f64, row: f64) -> Option<Hit> {
        self.spots
            .iter()
            .find(|s| col >= s.col && col < s.col + s.cols && row >= s.row && row < s.row + s.rows)
            .map(|s| s.hit)
    }

    fn fill(&mut self, col: f64, row: f64, cols: f64, rows: f64, tone: Tone) {
        self.marks.push(Mark::Fill { col, row, cols, rows, tone });
    }

    fn text(&mut self, col: f64, row: f64, text: &str, tone: Tone, bold: bool) {
        if !text.is_empty() {
            self.marks.push(Mark::Text {
                col,
                row,
                text: text.into(),
                tone,
                bold,
                big: false,
            });
        }
    }

    fn band(&mut self, word: &str, clock: &str) {
        self.fill(0.0, BAND, self.cols, 2.0, Tone::Band);
        self.text(INNER, BAND + 0.5, word, Tone::Fg, true);
        let c = cut(clock, (self.room() - cells(word) as f64 - 2.0).max(0.0) as usize);
        self.text(self.cols - INNER - cells(&c) as f64, BAND + 0.5, &c, Tone::Fg, false);
    }

    /// The account's name, large; with `typing`, the name being typed, its cursor after it.
    fn title(&mut self, name: &str, typing: bool, spot: bool) {
        let shown = if typing {
            tail(name, self.room() as usize - 2)
        } else {
            cut(name, self.room() as usize - 2)
        };
        self.marks.push(Mark::Text {
            col: INNER,
            row: TITLE,
            text: shown.clone(),
            tone: Tone::Fg,
            bold: true,
            big: true,
        });
        if typing {
            // the cursor stands where the large name ends: a terminal's cell, a window's measured run
            self.marks.push(Mark::Text {
                col: INNER,
                row: TITLE,
                text: format!("{}{}", " ".repeat(cells(&shown)), CURSOR),
                tone: Tone::Accent,
                bold: false,
                big: true,
            });
        }
        if spot {
            self.spots.push(Spot {
                col: INNER,
                row: TITLE - 0.5,
                cols: self.room(),
                rows: 2.5,
                hit: Hit::Name,
            });
        }
    }

    fn sub(&mut self, words: &str) {
        self.text(INNER, SUB, &cut(words, self.room() as usize), Tone::Muted, false);
    }

    /// The step's place: its words over the field, then the field, a device's wait, or nothing.
    fn step(&mut self, step: &Step, answer: usize, shown: &str, busy: bool) {
        match step {
            Step::None | Step::Pending => {}
            Step::Field { prompt, shown: visible, .. } => {
                self.text(INNER, PROMPT, &cut(&prompt_said(prompt), self.room() as usize), Tone::Muted, false);
                self.fill(INNER, FIELD, self.room(), 2.0, Tone::Lit);
                let room = self.room() as usize - 3;
                let t = if *visible { tail(shown, room) } else { BULLET.repeat(answer.min(room)) };
                self.text(INNER + 1.0, FIELD + 0.5, &t, Tone::Fg, false);
                if !busy {
                    self.text(INNER + 1.0 + cells(&t) as f64, FIELD + 0.5, CURSOR, Tone::Accent, false);
                }
                self.spots.push(Spot {
                    col: INNER,
                    row: FIELD,
                    cols: self.room(),
                    rows: 2.0,
                    hit: Hit::Field,
                });
            }
            Step::Wait(d) => {
                self.text(INNER, PROMPT, &d.label(), Tone::Muted, false);
                self.marks.push(Mark::Sign {
                    col: INNER,
                    row: FIELD + (2.0 - SIGN_ROWS) / 2.0,
                    rows: SIGN_ROWS,
                    sign: Sign::of(*d),
                    tone: Tone::Fg,
                });
                self.text(INNER + 5.0, FIELD + 0.5, &d.words(), Tone::Fg, false);
            }
        }
    }

    /// The keyboard layout at the end of the question's row, where it fits beside the question's words (#502).
    fn layout(&mut self, asked: &str, layout: &str) {
        if layout.is_empty() {
            return;
        }
        let said = format!("{} {}", spark_theme::lang::tr("keyboard"), layout);
        let at = self.cols - INNER - cells(&said) as f64;
        if at >= INNER + cells(asked) as f64 + GAP {
            self.text(at, PROMPT, &said, Tone::Muted, false);
        }
    }

    fn note(&mut self, n: Option<&Note>) {
        match n {
            Some(Note::Wrong(t)) => {
                self.text(INNER, NOTE, CROSS, Tone::Alarm, false);
                self.text(INNER + 2.0, NOTE, &cut(&spark_theme::lang::tr(t), self.room() as usize - 2), Tone::Fg, false);
            }
            Some(Note::Plain(t)) => self.text(INNER, NOTE, &cut(&spark_theme::lang::tr(t), self.room() as usize), Tone::Muted, false),
            None => {}
        }
    }

    /// Key chips and their words on one row from `col`: each chip and its words a spot of its own.
    fn keys(&mut self, col: f64, row: f64, keys: &[(&str, &str, Key)]) -> f64 {
        let mut x = col;
        for (i, (k, w, key)) in keys.iter().enumerate() {
            if i > 0 {
                x += GAP;
            }
            // a chip that would pass the card's edge is left out: its key works all the same
            if x + Card::keys_width(&[(k, w, *key)]) > self.cols - INNER {
                break;
            }
            let from = x;
            let chip = cells(k) as f64 + 2.0;
            self.fill(x, row, chip, 1.0, Tone::Lit);
            self.text(x + 1.0, row, k, Tone::Fg, false);
            x += chip;
            if !w.is_empty() {
                self.text(x + 1.0, row, w, Tone::Muted, false);
                x += 1.0 + cells(w) as f64;
            }
            self.spots.push(Spot {
                col: from,
                row,
                cols: x - from,
                rows: 1.0,
                hit: Hit::Key(*key),
            });
        }
        x
    }

    fn keys_width(keys: &[(&str, &str, Key)]) -> f64 {
        keys.iter()
            .map(|(k, w, _)| cells(k) as f64 + 2.0 + if w.is_empty() { 0.0 } else { 1.0 + cells(w) as f64 })
            .sum::<f64>()
            + GAP * keys.len().saturating_sub(1) as f64
    }

    fn ground(cols: f64, rows: f64) -> Card {
        let mut c = Card { cols, rows, ..Card::default() };
        c.fill(0.0, 0.0, cols, rows, Tone::Ground);
        c
    }
}

/// PAM's question as the card says it: the plain password question and the card's own in the person's language,
/// any other in PAM's words (a module's own question is its own).
fn prompt_said(prompt: &str) -> String {
    match prompt {
        "password" | "answer" | crate::lock::VAULT => spark_theme::lang::tr(prompt),
        _ => prompt.to_string(),
    }
}

/// The end of a text that fits `n` cells: a field shows where the typing is.
fn tail(s: &str, n: usize) -> String {
    let chars: Vec<char> = s.chars().collect();
    let mut w = 0;
    let mut from = chars.len();
    while from > 0 {
        let cw = unicode_width::UnicodeWidthChar::width(chars[from - 1]).unwrap_or(0);
        if w + cw > n {
            break;
        }
        w += cw;
        from -= 1;
    }
    chars[from..].iter().collect()
}

/// The card's width on a screen `cols` cells wide: WIDTH, or what the screen has, down to MIN_WIDTH.
pub fn width(cols: f64) -> f64 {
    WIDTH.min((cols - 2.0).floor()).max(MIN_WIDTH)
}

/// The lock's card, `cols` wide (width()).
pub fn lock(l: &Lock, clock: &str, cols: f64) -> Card {
    let mut c = Card::ground(cols, LOCK_ROWS);
    c.band(&spark_theme::lang::tr(if l.stage == Stage::Vault { "unlocked" } else { "locked" }), clock);
    c.title(&l.user, false, false);
    c.sub(&format!("{} \u{b7} {}", l.host, l.distro));
    // an answer PAM shows as typed (a code) is drawn as typed
    let shown = match &l.step {
        Step::Field { shown: true, .. } => String::from_utf8_lossy(l.answer.expose()).into_owned(),
        _ => String::new(),
    };
    c.step(&l.step, l.busy.unwrap_or(l.answer.len()), &shown, l.busy.is_some());
    c.note(l.note.as_ref());
    let said: Vec<(&str, String, Key)> = match (l.stage, &l.step) {
        (Stage::Vault, _) => vec![
            ("Enter", spark_theme::lang::tr("open"), Key::Enter),
            ("Esc", spark_theme::lang::tr("not now"), Key::Esc),
        ],
        (_, Step::Wait(_)) => vec![("Esc", spark_theme::lang::tr("cancel"), Key::Esc)],
        (_, Step::Field { .. }) => vec![
            ("Enter", spark_theme::lang::tr("unlock"), Key::Enter),
            ("Esc", spark_theme::lang::tr("clear"), Key::Esc),
        ],
        _ => vec![("Esc", spark_theme::lang::tr("back"), Key::Esc)],
    };
    let hint: Vec<(&str, &str, Key)> = said.iter().map(|(k, w, e)| (*k, w.as_str(), *e)).collect();
    c.keys(INNER, LOCK_HINT, &hint);
    c
}

/// The login screen's card.
pub fn login(l: &Login, clock: &str, cols: f64) -> Card {
    let mut c = Card::ground(cols, LOGIN_ROWS);
    let shown = match &l.step {
        Step::Field { shown: true, .. } => String::from_utf8_lossy(l.answer.expose()).into_owned(),
        _ => String::new(),
    };
    let machine = format!("{} \u{b7} {}", l.host, l.distro);
    match l.view {
        View::Name => {
            c.band(&spark_theme::lang::tr("log in"), clock);
            c.title(&l.name, true, false);
            c.sub(&machine);
            let asks = spark_theme::lang::tr("account name");
            c.text(INNER, PROMPT, &asks, Tone::Muted, false);
            c.layout(&asks, &l.keyboard);
        }
        View::Talk => {
            c.band(&spark_theme::lang::tr("log in"), clock);
            c.title(&l.user, false, true);
            c.sub(&machine);
            c.step(&l.step, l.busy.unwrap_or(l.answer.len()), &shown, l.busy.is_some());
            if let Step::Field { prompt, .. } = &l.step {
                c.layout(&prompt_said(prompt), &l.keyboard);
            }
        }
        View::Confirm(p) => {
            let (word, says) = match p {
                Power::Restart => (spark_theme::lang::tr("restart"), spark_theme::lang::tr("type yes to restart")),
                Power::Shutdown => (spark_theme::lang::tr("shut down"), spark_theme::lang::tr("type yes to shut down")),
            };
            c.band(&word, clock);
            c.title(&l.host, false, false);
            c.sub(&l.distro);
            c.step(
                &Step::Field {
                    prompt: says,
                    shown: true,
                    pin: false,
                },
                0,
                &l.confirm,
                false,
            );
        }
    }
    if l.view == View::Talk && l.step == Step::Pending && l.note.is_none() {
        c.text(INNER, NOTE, &spark_theme::lang::tr("waiting"), Tone::Muted, false);
    } else {
        c.note(l.note.as_ref());
    }
    if l.desktop && l.view == View::Talk {
        // the second choice stands after the first's words, however long the language makes them
        let desktop = spark_theme::lang::tr("desktop");
        let shell_col = INNER + 13.0_f64.max(cells(&desktop) as f64 + 4.0);
        let mut end = INNER;
        for (s, name, col) in [(Session::Desktop, desktop, INNER), (Session::Shell, spark_theme::lang::tr("shell"), shell_col)] {
            let on = l.session == s;
            let name = cut(&name, (c.cols - INNER - col - 2.0).max(0.0) as usize);
            c.text(col, SESSION, if on { DOT } else { RING }, if on { Tone::Accent } else { Tone::Muted }, false);
            c.text(col + 2.0, SESSION, &name, if on { Tone::Fg } else { Tone::Muted }, false);
            c.spots.push(Spot {
                col,
                row: SESSION,
                cols: 2.0 + cells(&name) as f64,
                rows: 1.0,
                hit: Hit::Session(s),
            });
            end = col + 2.0 + cells(&name) as f64;
        }
        let arrows = [("\u{2190} \u{2192}", "", Key::Right)];
        c.keys((c.cols - INNER - Card::keys_width(&arrows)).max(INNER + 21.0).max(end + GAP), SESSION, &arrows);
    }
    let said: Vec<(&str, String, Key)> = match l.view {
        View::Name if l.user.is_empty() => vec![("Enter", spark_theme::lang::tr("continue"), Key::Enter)],
        View::Name => vec![
            ("Enter", spark_theme::lang::tr("continue"), Key::Enter),
            ("Esc", spark_theme::lang::tr("back"), Key::Esc),
        ],
        View::Confirm(Power::Restart) => vec![
            ("Enter", spark_theme::lang::tr("restart"), Key::Enter),
            ("Esc", spark_theme::lang::tr("back"), Key::Esc),
        ],
        View::Confirm(Power::Shutdown) => vec![
            ("Enter", spark_theme::lang::tr("shut down"), Key::Enter),
            ("Esc", spark_theme::lang::tr("back"), Key::Esc),
        ],
        View::Talk => match &l.step {
            Step::Pending | Step::Wait(_) => vec![
                ("Esc", spark_theme::lang::tr("cancel"), Key::Esc),
                ("Tab", spark_theme::lang::tr("another account"), Key::Tab),
            ],
            Step::Field { prompt, .. } if prompt != "password" => vec![
                ("Enter", spark_theme::lang::tr("continue"), Key::Enter),
                ("Tab", spark_theme::lang::tr("another account"), Key::Tab),
            ],
            _ => vec![
                ("Enter", spark_theme::lang::tr("log in"), Key::Enter),
                ("Tab", spark_theme::lang::tr("another account"), Key::Tab),
            ],
        },
    };
    let hint: Vec<(&str, &str, Key)> = said.iter().map(|(k, w, e)| (*k, w.as_str(), *e)).collect();
    c.keys(INNER, LOGIN_HINT, &hint);
    let mut foot = INNER + 16.0;
    if let Some(ready) = l.spark {
        let said = spark_theme::lang::tr(if ready { "ready" } else { "off" });
        c.text(INNER, FOOT, if ready { DOT } else { RING }, if ready { Tone::Ok } else { Tone::Muted }, false);
        c.text(INNER + 2.0, FOOT, "spark", Tone::Fg, false);
        c.text(INNER + 9.0, FOOT, &said, Tone::Muted, false);
        foot = foot.max(INNER + 9.0 + cells(&said) as f64 + GAP);
    }
    let (restart, shutdown) = (spark_theme::lang::tr("restart"), spark_theme::lang::tr("shut down"));
    let mut power: Vec<(&str, &str, Key)> = vec![];
    if l.can_restart && l.view != View::Confirm(Power::Restart) {
        power.push(("F11", &restart, Key::F(11)));
    }
    if l.can_shutdown && l.view != View::Confirm(Power::Shutdown) {
        power.push(("F12", &shutdown, Key::F(12)));
    }
    c.keys((c.cols - INNER - Card::keys_width(&power)).max(foot), FOOT, &power);
    c
}

/// Where the card stands on a screen `cols` by `rows` cells: in the middle across, and in the middle of what is
/// left above the keyboard's panel (`keep` rows kept free for it, whether it shows or not), whole cells.
pub fn place(cols: f64, rows: f64, card_cols: f64, card_rows: f64, keep: f64) -> (f64, f64) {
    let col = ((cols - card_cols) / 2.0).floor().max(0.0);
    let row = ((rows - keep - card_rows) / 2.0).floor().max(1.0_f64.min((rows - card_rows).max(0.0)));
    (col, row)
}

/// The lock's sign at rest, on a screen `w` by `h` pixels with rows `row` pixels tall: its corner and its side, in the
/// foot's middle.
pub fn rest_sign(w: f64, h: f64, row: f64) -> (f64, f64, f64) {
    let side = (SIGN_ROWS * row).round();
    (((w - side) / 2.0).round(), (h - side - 2.8 * row).round(), side)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::auth::Turn;

    fn words(c: &Card) -> Vec<String> {
        c.marks
            .iter()
            .filter_map(|m| match m {
                Mark::Text { text, .. } => Some(text.clone()),
                _ => None,
            })
            .collect()
    }

    fn at(c: &Card, w: &str) -> Option<(f64, f64)> {
        c.marks.iter().find_map(|m| match m {
            Mark::Text { col, row, text, .. } if text == w => Some((*col, *row)),
            _ => None,
        })
    }

    #[test]
    fn every_step_of_the_lock_keeps_the_cards_parts_in_their_places() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.touched();
        let mut cards = vec![lock(&l, "09:41", WIDTH)];
        l.turn(Turn::Ask {
            prompt: "password".into(),
            shown: false,
        });
        cards.push(lock(&l, "09:41", WIDTH));
        l.turn(Turn::Told("Place your finger on the reader".into()));
        cards.push(lock(&l, "09:41", WIDTH));
        l.turn(Turn::Wrong);
        cards.push(lock(&l, "09:41", WIDTH));
        for c in &cards {
            assert_eq!(c.rows, LOCK_ROWS, "the card is one size");
            assert_eq!(at(c, "ada"), Some((INNER, TITLE)), "the name stands still");
            assert_eq!(at(c, "locked"), Some((INNER, BAND + 0.5)));
        }
        assert_eq!(at(&cards[1], "password"), Some((INNER, PROMPT)));
        assert_eq!(
            at(&cards[2], "fingerprint"),
            Some((INNER, PROMPT)),
            "the device's name where PAM's question stood"
        );
        assert!(words(&cards[2]).contains(&"place your finger on the reader".to_string()));
        assert!(cards[2].marks.iter().any(|m| matches!(m, Mark::Sign { sign: Sign::Finger, .. })));
        assert!(words(&cards[3]).contains(&"wrong password.".to_string()));
    }

    #[test]
    fn the_dots_count_and_never_the_password() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        for c in "sekret".chars() {
            l.key(crate::login::Key::Char(c));
        }
        l.turn(Turn::Ask {
            prompt: "password".into(),
            shown: false,
        });
        let c = lock(&l, "09:41", WIDTH);
        let all = words(&c).join(" ");
        assert!(all.contains(&BULLET.repeat(6)));
        assert!(!all.contains("sekret"));
    }

    #[test]
    fn the_login_card_names_the_last_account_and_tab_types_another() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.spark = Some(true);
        l.can_restart = true;
        l.can_shutdown = true;
        l.turn(Turn::Ask {
            prompt: "password".into(),
            shown: false,
        });
        let c = login(&l, "09:41", WIDTH);
        assert_eq!(c.rows, LOGIN_ROWS);
        let w = words(&c);
        for want in [
            "log in",
            "ada",
            "password",
            "desktop",
            "shell",
            "another account",
            "spark",
            "ready",
            "restart",
            "shut down",
        ] {
            assert!(w.iter().any(|x| x == want), "{want} is on the card: {w:?}");
        }
        assert_eq!(c.hit(INNER + 1.0, TITLE), Some(Hit::Name));
        assert_eq!(c.hit(INNER + 1.0, FIELD + 1.0), Some(Hit::Field));
        assert_eq!(c.hit(INNER + 14.0, SESSION), Some(Hit::Session(Session::Shell)));
        assert_eq!(c.hit(INNER + 1.0, LOGIN_HINT), Some(Hit::Key(Key::Enter)));
        let f12 = at(&c, "F12").unwrap();
        assert_eq!(c.hit(f12.0, FOOT), Some(Hit::Key(Key::F(12))));
        l.another();
        let n = login(&l, "09:41", WIDTH);
        assert!(words(&n).contains(&"account name".to_string()));
        assert_eq!(n.rows, LOGIN_ROWS);
    }

    #[test]
    fn the_layout_in_use_stands_beside_the_question() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.keyboard = "br".into();
        l.turn(Turn::Ask {
            prompt: "password".into(),
            shown: false,
        });
        let c = login(&l, "09:41", WIDTH);
        assert_eq!(at(&c, "keyboard br"), Some((WIDTH - INNER - 11.0, PROMPT)), "at the end of the question's row");
        assert_eq!(at(&c, "password"), Some((INNER, PROMPT)), "the question where it stood");
        l.another();
        assert!(
            words(&login(&l, "09:41", WIDTH)).contains(&"keyboard br".to_string()),
            "a name typed is in the layout too"
        );
        // a card that keeps us names it too (#502): the layout from no environment is us, and the card says so
        let mut u = Login::new("void", "Void Linux", Some("ada"));
        u.keyboard = crate::login::layout_said(None, None);
        u.turn(Turn::Ask {
            prompt: "password".into(),
            shown: false,
        });
        assert!(words(&login(&u, "09:41", WIDTH)).contains(&"keyboard us".to_string()), "keyboard us named");
        // a card too narrow for both says the question alone
        let mut n = Login::new("void", "Void Linux", None);
        n.keyboard = "us+altgr-intl".into();
        assert!(!words(&login(&n, "09:41", 20.0)).iter().any(|w| w.starts_with("keyboard")));
    }

    #[test]
    fn a_shown_answer_is_drawn_as_typed_and_continue_goes_on() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.turn(Turn::Ask {
            prompt: "verification code".into(),
            shown: true,
        });
        for ch in "481920".chars() {
            l.key(Key::Char(ch));
        }
        let w = words(&login(&l, "09:41", WIDTH));
        assert!(w.contains(&"481920".to_string()));
        assert!(w.contains(&"continue".to_string()));
    }

    #[test]
    fn everything_fits_the_card() {
        let mut l = Login::new(&"h".repeat(80), &"d".repeat(80), Some("ada"));
        l.spark = Some(false);
        l.can_restart = true;
        l.can_shutdown = true;
        l.note = Some(Note::Wrong("x".repeat(200)));
        l.turn(Turn::Ask {
            prompt: "p".repeat(200),
            shown: true,
        });
        for _ in 0..300 {
            l.key(Key::Char('z'));
        }
        let c = login(&l, &"c".repeat(80), WIDTH);
        for m in &c.marks {
            if let Mark::Text { col, text, big: false, .. } = m {
                assert!(col + cells(text) as f64 <= WIDTH, "{text:?} at {col} passes the card's edge");
            }
        }
    }

    #[test]
    fn a_narrow_screen_gets_a_narrow_card_and_everything_still_fits() {
        assert_eq!(width(200.0), WIDTH);
        assert_eq!(width(42.0), 40.0);
        assert_eq!(width(10.0), MIN_WIDTH);
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.spark = Some(false);
        l.can_restart = true;
        l.can_shutdown = true;
        l.turn(Turn::Ask {
            prompt: "password".into(),
            shown: false,
        });
        for cols in [MIN_WIDTH, 40.0, 48.0, WIDTH] {
            let c = login(&l, "Wednesday, September 30 \u{b7} 12:45 PM", cols);
            assert_eq!(c.cols, cols);
            for m in &c.marks {
                match m {
                    Mark::Text { col, text, big: false, .. } => assert!(col + cells(text) as f64 <= cols, "{text:?} at {col} passes a {cols}-cell card"),
                    Mark::Fill { col, cols: w, .. } => assert!(col + w <= cols, "a box at {col} passes a {cols}-cell card"),
                    _ => {}
                }
            }
            assert!(c.hit(INNER + 1.0, FIELD + 1.0) == Some(Hit::Field), "the field is there at {cols}");
        }
    }

    #[test]
    fn the_card_stands_above_the_keyboards_room() {
        // 1920 by 1080 at 10 by 20 pixels a cell: 192 by 54 cells, the panel 15 rows
        let (col, row) = place(192.0, 54.0, WIDTH, LOCK_ROWS, 15.0);
        assert_eq!(col, 68.0);
        assert_eq!(row, 10.0);
        assert!(row + LOCK_ROWS <= 54.0 - 15.0);
        // a terminal: no panel, the card in the middle
        assert_eq!(place(80.0, 24.0, WIDTH, LOCK_ROWS, 0.0), (12.0, 3.0));
        // a screen too small for both: the card stays on it
        let (_, r) = place(60.0, 20.0, WIDTH, LOGIN_ROWS, 15.0);
        assert!(r >= 0.0);
    }

    #[test]
    fn the_rest_sign_stands_in_the_foots_middle() {
        assert_eq!(rest_sign(1920.0, 1080.0, 20.0), (944.0, 992.0, 32.0));
    }
}
