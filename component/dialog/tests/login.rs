// The login screen and the lock: greetd's whole talk against a stub greetd on a socket pair, the session's card
// for each step, and the golden renders of the card in a terminal's cells in the two palettes the records name, at
// the box's 176 by 49 cells. UPDATE_GOLDEN=1 writes the files after a change that was looked at.
mod common;
use common::palette;
use serde_json::{json, Value};
use spark_dialog::auth::Turn;
use spark_dialog::card::{self, Card, Hit};
use spark_dialog::greetd::{self, Talk};
use spark_dialog::grid::{Buffer, Color, Modifier, Rect};
use spark_dialog::login::{Action, Key, Login, Note, Power, Session, View};
use spark_dialog::secret::Secret;
use spark_session::lock::Lock;
use std::os::unix::net::UnixStream;

/// A stub greetd: `answers` is what it says after each message it reads,
/// in order; it hands back every message it was sent.
fn stub(answers: Vec<Value>) -> (UnixStream, std::thread::JoinHandle<Vec<Value>>) {
    let (ours, mut theirs) = UnixStream::pair().unwrap();
    let h = std::thread::spawn(move || {
        let mut got = vec![];
        for a in answers {
            match greetd::recv(&mut theirs) {
                Ok(v) => got.push(v),
                Err(_) => break,
            }
            greetd::send(&mut theirs, a.to_string().as_bytes()).unwrap();
        }
        got
    });
    (ours, h)
}

fn secret(s: &str) -> Secret {
    let mut p = Secret::new();
    for c in s.chars() {
        p.push(c);
    }
    p
}

fn shell() -> Vec<String> {
    vec!["/bin/bash".into(), "-l".into()]
}

fn ask(prompt: &str, shown: bool) -> Turn {
    Turn::Ask { prompt: prompt.into(), shown }
}

#[test]
fn pam_leads_and_a_right_password_starts_the_session() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "success"}),
        json!({"type": "success"}),
    ]);
    let (mut t, turn) = Talk::begin(s, "greetd", "w");
    assert_eq!(turn, ask("password", false), "PAM's first question, before anything is typed");
    assert_eq!(t.answer(&secret("pw")), Turn::Through);
    let env = vec!["SPARK_SHELL_SESSION=shell".to_string()];
    assert_eq!(t.start(&shell(), &env), Turn::Accepted);
    let got = h.join().unwrap();
    assert_eq!(got[0], json!({"type": "create_session", "username": "w"}));
    assert_eq!(got[1], json!({"type": "post_auth_message_response", "response": "pw"}));
    assert_eq!(
        got[2],
        json!({"type": "start_session", "cmd": ["/bin/bash", "-l"], "env": ["SPARK_SHELL_SESSION=shell"]})
    );
}

#[test]
fn a_message_is_told_and_answered_with_nothing_when_the_screen_goes_on() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "info", "auth_message": "Place your finger on the reader"}),
        json!({"type": "auth_message", "auth_message_type": "info", "auth_message": "  "}),
        json!({"type": "success"}),
    ]);
    let (mut t, turn) = Talk::begin(s, "greetd", "w");
    assert_eq!(turn, Turn::Told("Place your finger on the reader".into()));
    assert_eq!(t.go_on(), Turn::Through, "an empty message goes on by itself");
    let got = h.join().unwrap();
    assert_eq!(got[1], json!({"type": "post_auth_message_response", "response": null}));
    assert_eq!(got[2], json!({"type": "post_auth_message_response", "response": null}));
}

#[test]
fn a_wrong_password_cancels_the_session() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "error", "error_type": "auth_error", "description": "pam_authenticate: AUTH_ERR"}),
        json!({"type": "success"}),
    ]);
    let (mut t, _) = Talk::begin(s, "greetd", "w");
    assert_eq!(t.answer(&secret("nope")), Turn::Wrong);
    let got = h.join().unwrap();
    assert_eq!(got[2], json!({"type": "cancel_session"}));
}

#[test]
fn a_second_question_is_asked_and_a_visible_one_shown() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "auth_message", "auth_message_type": "visible", "auth_message": "Verification code: "}),
        json!({"type": "success"}),
    ]);
    let (mut t, _) = Talk::begin(s, "greetd", "w");
    assert_eq!(t.answer(&secret("pw")), ask("verification code", true));
    assert_eq!(t.answer(&secret("424242")), Turn::Through);
    let got = h.join().unwrap();
    assert_eq!(got[2], json!({"type": "post_auth_message_response", "response": "424242"}));
}

#[test]
fn cancelling_starts_nothing() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "success"}),
    ]);
    let (mut t, _) = Talk::begin(s, "greetd", "w");
    assert_eq!(t.cancel(), Turn::Cancelled);
    drop(t);
    let got = h.join().unwrap();
    assert_eq!(got.last().unwrap(), &json!({"type": "cancel_session"}));
    assert!(got.iter().all(|m| m["type"] != "start_session"), "no session after a cancel");
}

#[test]
fn another_error_carries_greetd_words_on_one_line() {
    let (s, _h) = stub(vec![
        json!({"type": "error", "error_type": "error", "description": "no\nsuch user \u{1b}[2J"}),
        json!({"type": "success"}),
    ]);
    match Talk::begin(s, "greetd", "x").1 {
        Turn::Failed(why) => assert_eq!(why, "no such user [2J"),
        o => panic!("{:?}", o),
    }
}

#[test]
fn a_closed_socket_is_a_failure_not_a_hang() {
    let (s, theirs) = UnixStream::pair().unwrap();
    drop(theirs);
    assert!(matches!(Talk::begin(s, "greetd", "w").1, Turn::Failed(_)));
}

/// The screen in its real colors over the palette's wallpaper, for a person to look at before a golden is kept.
fn html(b: &Buffer, p: &spark_dialog::palette::Palette, pal: &str) -> String {
    use spark_dialog::grid::{Color, Modifier};
    let hex = |c: Color| match c {
        Color::Rgb(r, g, b) => format!("#{:02x}{:02x}{:02x}", r, g, b),
        _ => "transparent".into(),
    };
    let wall = if pal == "tokyonight-night" { "skyline" } else { "morning" };
    let fg = hex(p.fg);
    let mut out = format!(
        "<!doctype html><meta charset=utf-8><style>body{{margin:0;width:1920px;height:1080px;background:url(../wall/{}.png) center/cover;font:18px 'DejaVu Sans Mono',Menlo,monospace;line-height:22px}}.r{{height:22px;white-space:pre}}.r span{{display:inline-block;height:22px;vertical-align:top}}</style><body>",
        wall
    );
    for y in 0..b.area.height {
        out.push_str("<div class=r>");
        for x in 0..b.area.width {
            let c = &b[(x, y)];
            let sym = c.symbol();
            let col = if c.fg == Color::Reset { fg.clone() } else { hex(c.fg) };
            let bold = if c.modifier.contains(Modifier::BOLD) { "font-weight:700;" } else { "" };
            out.push_str(&format!(
                "<span style=\"width:1ch;color:{};background:{};{}\">{}</span>",
                col,
                hex(c.bg),
                bold,
                if sym.is_empty() || sym == " " {
                    "&nbsp;".to_string()
                } else {
                    sym.replace('&', "&amp;").replace('<', "&lt;")
                }
            ));
        }
        out.push_str("</div>");
    }
    out
}

const CLOCK: &str = "Sunday, October 18 \u{b7} 14:32";

/// The grid as text, then each cell's colors as two letters: the text's slot (upper case when bold) and the
/// ground's. A color that is no slot of the palette is '?'.
fn snapshot(buf: &Buffer, pal: &spark_dialog::palette::Palette) -> String {
    let slot = |c: Color| -> char {
        if c == pal.fg || c == Color::Reset {
            'f'
        } else if c == pal.muted {
            'm'
        } else if c == pal.accent {
            'a'
        } else if c == pal.alarm {
            'r'
        } else if c == pal.ok {
            'g'
        } else if c == pal.surface {
            's'
        } else {
            '?'
        }
    };
    let area = buf.area;
    let mut text = String::new();
    let mut codes = String::new();
    for y in 0..area.height {
        for x in 0..area.width {
            let c = &buf[(x, y)];
            let sym = c.symbol();
            text.push_str(if sym.is_empty() { " " } else { sym });
            let mut f = slot(c.fg);
            if c.modifier.contains(Modifier::BOLD) {
                f = f.to_ascii_uppercase();
            }
            let g = if c.bg == pal.lit {
                'l'
            } else if c.bg == pal.band {
                'b'
            } else if c.bg == pal.surface {
                's'
            } else if c.bg == Color::Reset {
                '.'
            } else {
                '?'
            };
            codes.push(f);
            codes.push(g);
        }
        text.push('\n');
        codes.push('\n');
    }
    format!("{}\n{}", text, codes)
}

/// The card on a terminal of the box's 176 by 49 cells, where the login screen puts it.
fn drawn(c: &Card, p: &spark_dialog::palette::Palette) -> Buffer {
    let mut b = Buffer::empty(Rect::new(0, 0, 176, 49));
    let (col, row) = card::place(176.0, 49.0, c.cols, c.rows, 0.0);
    spark_dialog::session::cells(c, p, &mut b, col as u16, row as u16);
    b
}

fn render(c: &dyn Fn() -> Card, name: &str) {
    let mut grids = vec![];
    for pal in ["tokyonight-night", "solarized-light"] {
        let p = palette(pal);
        let b = drawn(&c(), &p);
        if let Ok(dir) = std::env::var("RENDER_HTML") {
            std::fs::write(format!("{}/{}-{}.html", dir, name, pal), html(&b, &p, pal)).unwrap();
        }
        let s = snapshot(&b, &p);
        assert!(!s.contains('?'), "{} in {}: a color that is no slot of the palette\n{}", name, pal, s);
        grids.push(s);
    }
    assert_eq!(grids[0], grids[1], "{}: the two palettes draw different grids", name);
    let path = format!("{}/tests/golden/{}.txt", env!("CARGO_MANIFEST_DIR"), name);
    if std::env::var("UPDATE_GOLDEN").is_ok() {
        std::fs::write(&path, &grids[0]).unwrap();
    }
    let want = std::fs::read_to_string(&path).unwrap_or_default();
    assert_eq!(grids[0], want, "{} differs from {} (UPDATE_GOLDEN=1 after looking at it)", name, path);
}

fn base() -> Login {
    let mut l = Login::new("void", "Void Linux \u{b7} kernel 6.18.54", Some("ada"));
    l.spark = Some(true);
    l.can_restart = true;
    l.can_shutdown = true;
    l.open();
    l.turn(ask("password", false));
    l
}

fn typed(l: &mut Login, s: &str) {
    for c in s.chars() {
        l.key(Key::Char(c));
    }
}

#[test]
fn a_silent_first_question_has_a_way_out_but_no_field() {
    let mut l = Login::new("host", "Linux", Some("ada"));
    l.can_restart = true;
    l.can_shutdown = true;
    assert_eq!(l.open(), Some(Action::Begin));
    assert!(!l.prepare_card(true));
    typed(&mut l, "x");
    assert!(l.prepare_card(false));
    let card = card::login(&l, CLOCK, card::WIDTH);
    assert!(card.marks.iter().any(|m| matches!(m, card::Mark::Text { text, .. } if text == "waiting")));
    let has = |hit| card.spots.iter().any(|s| s.hit == hit);
    assert!(!has(Hit::Field) && !has(Hit::Key(Key::Enter)));
    for key in [Key::Esc, Key::Tab, Key::F(11), Key::F(12)] {
        assert!(has(Hit::Key(key)));
    }
    for (key, power) in [(Key::F(11), Power::Restart), (Key::F(12), Power::Shutdown)] {
        assert_eq!(l.key(key), None);
        assert_eq!(l.view, View::Confirm(power));
        assert_eq!(l.key(Key::Esc), None);
        assert_eq!(l.view, View::Talk);
    }
    typed(&mut l, "x");
    assert!(!l.takes_paste());
    assert_eq!(l.key(Key::Enter), None);
    assert!(l.answer.is_empty());
    assert_eq!(l.key(Key::Esc), Some(Action::Cancel));
    assert_eq!(l.key(Key::Enter), Some(Action::Begin));
    assert!(l.prepare_card(false), "a retry stays visible");
    assert_eq!(l.key(Key::Tab), Some(Action::Cancel));
    assert_eq!(l.view, View::Name);
    assert_eq!(l.key(Key::Esc), Some(Action::Begin));
    assert!(l.prepare_card(false));
    l.turn(ask("password", false));
    assert!(l.answer.is_empty());
    assert!(card::login(&l, CLOCK, card::WIDTH).spots.iter().any(|s| s.hit == Hit::Field));
}

#[test]
fn login_typing_the_password() {
    render(
        &|| {
            let mut l = base();
            typed(&mut l, "secret-pw");
            card::login(&l, CLOCK, card::WIDTH)
        },
        "login",
    );
}

#[test]
fn login_after_a_wrong_password() {
    render(
        &|| {
            let mut l = base();
            typed(&mut l, "nope");
            assert_eq!(l.key(Key::Enter), Some(Action::Answer));
            let _ = l.take_answer();
            assert_eq!(l.turn(Turn::Wrong), Some(Action::Begin), "asked again after a wrong answer");
            assert!(matches!(l.note, Some(Note::Wrong(_))));
            l.turn(ask("password", false));
            card::login(&l, CLOCK, card::WIDTH)
        },
        "login-wrong",
    );
}

#[test]
fn login_shut_down_asks_for_yes() {
    render(
        &|| {
            let mut l = base();
            l.key(Key::F(12));
            assert_eq!(l.view, View::Confirm(Power::Shutdown));
            typed(&mut l, "ye");
            card::login(&l, CLOCK, card::WIDTH)
        },
        "login-off",
    );
}

#[test]
fn login_asks_the_account_s_second_question() {
    render(
        &|| {
            let mut l = base();
            typed(&mut l, "pw");
            l.key(Key::Enter);
            let _ = l.take_answer();
            assert_eq!(l.turn(Turn::Told("Your password expires in 3 days".into())), Some(Action::GoOn));
            l.turn(ask("verification code", true));
            typed(&mut l, "4242");
            card::login(&l, CLOCK, card::WIDTH)
        },
        "login-ask",
    );
}

#[test]
fn login_with_no_desktop_and_no_spark() {
    render(
        &|| {
            let mut l = base();
            l.desktop = false;
            l.spark = None;
            l.can_restart = false;
            card::login(&l, CLOCK, card::WIDTH)
        },
        "login-shell",
    );
}

#[test]
fn login_for_another_account_types_its_name() {
    render(
        &|| {
            let mut l = base();
            assert_eq!(l.key(Key::Tab), Some(Action::Cancel));
            typed(&mut l, "sam");
            card::login(&l, CLOCK, card::WIDTH)
        },
        "login-name",
    );
}

#[test]
fn login_waits_for_a_security_key() {
    render(
        &|| {
            let mut l = base();
            l.turn(Turn::Told("Please touch the device.".into()));
            card::login(&l, CLOCK, card::WIDTH)
        },
        "login-key",
    );
}

#[test]
fn lock_typing_the_password() {
    render(
        &|| {
            let mut l = Lock::new("ada", "void", "Void Linux \u{b7} kernel 6.18.54");
            for c in "secret".chars() {
                l.key(Key::Char(c));
            }
            l.turn(ask("password", false));
            card::lock(&l, CLOCK, card::WIDTH)
        },
        "lock",
    );
}

#[test]
fn lock_after_a_finger_asks_for_the_vault() {
    render(
        &|| {
            let mut l = Lock::new("ada", "void", "Void Linux \u{b7} kernel 6.18.54");
            l.touched();
            l.turn(Turn::Told("Place your finger on the fingerprint reader".into()));
            l.turn(Turn::Through);
            l.vault(true);
            card::lock(&l, CLOCK, card::WIDTH)
        },
        "lock-vault",
    );
}

#[test]
fn a_click_lands_on_what_is_drawn_there() {
    let p = palette("tokyonight-night");
    let mut l = base();
    let c = card::login(&l, CLOCK, card::WIDTH);
    let b = drawn(&c, &p);
    let (col, row) = card::place(176.0, 49.0, c.cols, c.rows, 0.0);
    let find = |b: &Buffer, word: &str| -> (f64, f64) {
        for y in 0..b.area.height {
            let r: String = (0..b.area.width).map(|x| b[(x, y)].symbol().chars().next().unwrap_or(' ')).collect();
            if let Some(i) = r.find(word) {
                return (r[..i].chars().count() as f64 - col, y as f64 - row);
            }
        }
        panic!("{} is not on the screen", word);
    };
    let at = |word: &str| {
        let (x, y) = find(&b, word);
        c.hit(x + 0.5, y + 0.5)
    };
    assert_eq!(at("desktop"), Some(Hit::Session(Session::Desktop)));
    assert_eq!(at("shell"), Some(Hit::Session(Session::Shell)));
    assert_eq!(at("ada"), Some(Hit::Name), "the account's name: another account");
    assert_eq!(at(" Tab "), Some(Hit::Key(Key::Tab)));
    assert_eq!(at(" F11 "), Some(Hit::Key(Key::F(11))));
    assert_eq!(at("shut down"), Some(Hit::Key(Key::F(12))), "the words go with their chip");
    assert_eq!(at("void"), None, "the machine's name is no target");
    assert_eq!(c.hit(-3.0, 2.0), None, "the wallpaper is no target");
    l.session = Session::Shell;
    let b = drawn(&card::login(&l, CLOCK, card::WIDTH), &p);
    let (x, y) = find(&b, "shell");
    assert_eq!(b[((x + col) as u16 - 2, (y + row) as u16)].fg, p.accent, "the chosen session's sign is lit");
}

#[test]
fn the_card_in_a_window_stays_in_its_box() {
    use spark_dialog::draw::{Cell, Step};
    let p = palette("tokyonight-night");
    let cell = Cell { w: 12.0, h: 23.0 };
    let c = card::login(&base(), CLOCK, card::WIDTH);
    let steps = spark_dialog::session::steps(&c, &p, cell, 600.0, 200.0);
    let (w, h) = (card::WIDTH * cell.w, c.rows * cell.h);
    for s in &steps {
        if let Step::Fill { x, y, w: fw, h: fh, .. } = s {
            assert!(
                *x >= 600.0 && x + fw <= 600.0 + w + 0.5 && *y >= 200.0 && y + fh <= 200.0 + h + 0.5,
                "{s:?} leaves the card"
            );
        }
    }
}
