// The login screen: greetd's whole flow against a stub greetd on a
// socket pair, and the golden renders of its three views in the two
// palettes the records name, at the box's 176 by 49 cells.
// UPDATE_GOLDEN=1 writes the files after a change that was looked at.
mod common;
use common::palette;
use serde_json::{json, Value};
use spark_dialog::auth::Turn;
use spark_dialog::greetd::{self, Talk};
use spark_dialog::grid::Buffer;
use spark_dialog::grid::Rect;
use spark_dialog::login::ui as login_ui;
use spark_dialog::login::{Field, Key, Login, Note, Power, Session, Spot, View};
use spark_dialog::secret::Secret;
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

#[test]
fn a_right_password_starts_the_session() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "success"}),
        json!({"type": "success"}),
    ]);
    let env = vec!["SPARK_SHELL_SESSION=shell".to_string()];
    let (_t, turn) = Talk::start(s, "w", secret("pw"), &shell(), &env);
    assert_eq!(turn, Turn::Accepted);
    let got = h.join().unwrap();
    assert_eq!(got[0], json!({"type": "create_session", "username": "w"}));
    assert_eq!(got[1], json!({"type": "post_auth_message_response", "response": "pw"}));
    assert_eq!(
        got[2],
        json!({"type": "start_session", "cmd": ["/bin/bash", "-l"], "env": ["SPARK_SHELL_SESSION=shell"]})
    );
}

#[test]
fn an_info_message_is_answered_with_nothing_and_kept_for_the_screen() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "info", "auth_message": "Last login: today"}),
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "success"}),
        json!({"type": "success"}),
    ]);
    let (t, turn) = Talk::start(s, "w", secret("pw"), &shell(), &[]);
    assert_eq!(turn, Turn::Accepted);
    assert_eq!(t.said, vec!["Last login: today".to_string()]);
    let got = h.join().unwrap();
    assert_eq!(got[1], json!({"type": "post_auth_message_response", "response": null}));
    assert_eq!(got[3]["env"], json!([]));
}

#[test]
fn a_wrong_password_cancels_the_session() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "error", "error_type": "auth_error", "description": "pam_authenticate: AUTH_ERR"}),
        json!({"type": "success"}),
    ]);
    assert_eq!(Talk::start(s, "w", secret("nope"), &shell(), &[]).1, Turn::Wrong);
    let got = h.join().unwrap();
    assert_eq!(got[2], json!({"type": "cancel_session"}));
}

#[test]
fn a_second_prompt_is_asked_and_its_answer_starts_the_session() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Verification code: "}),
        json!({"type": "success"}),
        json!({"type": "success"}),
    ]);
    let (mut t, turn) = Talk::start(s, "w", secret("pw"), &shell(), &[]);
    assert_eq!(
        turn,
        Turn::Ask {
            prompt: "Verification code".into(),
            shown: false
        }
    );
    assert_eq!(t.answer(&secret("424242")), Turn::Accepted);
    let got = h.join().unwrap();
    assert_eq!(got[1]["response"], "pw", "the form's password answers the first secret prompt");
    assert_eq!(got[2], json!({"type": "post_auth_message_response", "response": "424242"}));
    assert_eq!(got[3]["type"], "start_session");
}

#[test]
fn a_visible_prompt_is_asked_shown() {
    let (s, _h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "auth_message", "auth_message_type": "visible", "auth_message": "Token serial: "}),
        json!({"type": "success"}),
    ]);
    let (_t, turn) = Talk::start(s, "w", secret("pw"), &shell(), &[]);
    assert_eq!(
        turn,
        Turn::Ask {
            prompt: "Token serial".into(),
            shown: true
        }
    );
}

#[test]
fn cancelling_a_question_starts_nothing() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Code: "}),
        json!({"type": "success"}),
    ]);
    let (mut t, _) = Talk::start(s, "w", secret("pw"), &shell(), &[]);
    assert_eq!(t.cancel(), Turn::Cancelled);
    drop(t);
    let got = h.join().unwrap();
    assert_eq!(got.last().unwrap(), &json!({"type": "cancel_session"}));
    assert!(got.iter().all(|m| m["type"] != "start_session"), "no session after a cancel");
}

#[test]
fn a_wrong_answer_is_wrong_and_starts_nothing() {
    let (s, h) = stub(vec![
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password: "}),
        json!({"type": "auth_message", "auth_message_type": "secret", "auth_message": "Code: "}),
        json!({"type": "error", "error_type": "auth_error", "description": "AUTH_ERR"}),
        json!({"type": "success"}),
    ]);
    let (mut t, _) = Talk::start(s, "w", secret("pw"), &shell(), &[]);
    assert_eq!(t.answer(&secret("000000")), Turn::Wrong);
    drop(t);
    let got = h.join().unwrap();
    assert_eq!(got.last().unwrap(), &json!({"type": "cancel_session"}));
}

#[test]
fn another_error_carries_greetd_words_on_one_line() {
    let (s, _h) = stub(vec![
        json!({"type": "error", "error_type": "error", "description": "no\nsuch user \u{1b}[2J"}),
        json!({"type": "success"}),
    ]);
    match Talk::start(s, "x", secret("pw"), &shell(), &[]).1 {
        Turn::Failed(why) => assert_eq!(why, "nosuch user [2J"),
        o => panic!("{:?}", o),
    }
}

#[test]
fn a_closed_socket_is_a_failure_not_a_hang() {
    let (s, theirs) = UnixStream::pair().unwrap();
    drop(theirs);
    assert!(matches!(Talk::start(s, "w", secret("pw"), &shell(), &[]).1, Turn::Failed(_)));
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

fn base() -> Login {
    let mut l = Login::new("void", "Void Linux \u{b7} kernel 6.18.54");
    l.spark = Some(true);
    l.can_restart = true;
    l.can_shutdown = true;
    l.user = "ada".into();
    l.field = Field::Password;
    l
}

fn render(l: &Login, name: &str) {
    let mut grids = vec![];
    for pal in ["tokyonight-night", "solarized-light"] {
        let p = palette(pal);
        let mut b = Buffer::empty(Rect::new(0, 0, 176, 49));
        login_ui::draw(l, &p, CLOCK, &mut b);
        if let Ok(dir) = std::env::var("RENDER_HTML") {
            std::fs::write(format!("{}/{}-{}.html", dir, name, pal), html(&b, &p, pal)).unwrap();
        }
        let s = login_ui::snapshot(&b, &p);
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

#[test]
fn login_typing_the_password() {
    let mut l = base();
    for c in "secret-pw".chars() {
        l.key(Key::Char(c));
    }
    render(&l, "login");
}

#[test]
fn login_after_a_wrong_password() {
    let mut l = base();
    l.turn(Turn::Wrong, &[]);
    assert!(matches!(l.note, Some(Note::Wrong(_))));
    render(&l, "login-wrong");
}

#[test]
fn login_shut_down_asks_for_yes() {
    let mut l = base();
    l.key(Key::F(12));
    assert_eq!(l.view, View::Confirm(Power::Shutdown));
    render(&l, "login-off");
}

#[test]
fn login_asks_the_account_s_second_question() {
    let mut l = base();
    for c in "pw".chars() {
        l.key(Key::Char(c));
    }
    l.key(Key::Enter);
    let _ = l.take_password();
    let said = vec!["Your password expires in 3 days".to_string()];
    assert!(!l.turn(
        Turn::Ask {
            prompt: "Verification code".into(),
            shown: false
        },
        &said
    ));
    assert_eq!(l.view, View::Ask);
    for c in "4242".chars() {
        l.key(Key::Char(c));
    }
    assert!(!l.takes_paste(), "a hidden answer takes no paste");
    render(&l, "login-ask");
}

#[test]
fn login_with_no_desktop_and_no_spark() {
    let mut l = base();
    l.desktop = false;
    l.spark = None;
    l.can_restart = false;
    render(&l, "login-shell");
}

/// The row of a drawn screen as text, one char a cell.
fn row(b: &Buffer, y: u16) -> String {
    (0..b.area.width).map(|x| b[(x, y)].symbol().chars().next().unwrap_or(' ')).collect()
}

/// Where `word` is drawn on the screen: its first cell.
fn find(b: &Buffer, word: &str) -> (u16, u16) {
    for y in 0..b.area.height {
        if let Some(i) = row(b, y).find(word) {
            return (row(b, y)[..i].chars().count() as u16, y);
        }
    }
    panic!("{} is not on the screen", word);
}

#[test]
fn a_click_lands_on_what_is_drawn_there() {
    let p = palette("tokyonight-night");
    let (w, h) = (176, 49);
    let mut l = base();
    let mut b = Buffer::empty(Rect::new(0, 0, w, h));
    login_ui::draw(&l, &p, CLOCK, &mut b);
    let at = |b: &Buffer, l: &Login, word: &str| {
        let (x, y) = find(b, word);
        login_ui::spot(l, w, h, x, y)
    };
    assert_eq!(at(&b, &l, "desktop"), Some(Spot::Pick(Session::Desktop)));
    assert_eq!(at(&b, &l, "shell"), Some(Spot::Pick(Session::Shell)));
    let (x, y) = find(&b, "shell");
    assert_eq!(login_ui::spot(&l, w, h, x - 2, y), Some(Spot::Pick(Session::Shell)), "the sign picks it too");
    assert_eq!(login_ui::spot(&l, w, h, x + 5, y), None, "past the name");
    assert_eq!(at(&b, &l, "session"), Some(Spot::Focus(Field::Session)));
    assert_eq!(at(&b, &l, "user"), Some(Spot::Focus(Field::User)));
    let (x, y) = find(&b, "ada");
    assert_eq!(login_ui::spot(&l, w, h, x + 20, y), Some(Spot::Focus(Field::User)), "the field's empty cells");
    assert_eq!(at(&b, &l, "password"), Some(Spot::Focus(Field::Password)));
    assert_eq!(at(&b, &l, " Tab "), Some(Spot::Press(Key::Tab)));
    let (x, y) = find(&b, "Enter  log in");
    assert_eq!(
        login_ui::spot(&l, w, h, x + 9, y),
        Some(Spot::Press(Key::Enter)),
        "the words go with their chip"
    );
    assert_eq!(at(&b, &l, "log in"), None, "the title is no target");
    assert_eq!(at(&b, &l, " F11 "), Some(Spot::Press(Key::F(11))));
    assert_eq!(at(&b, &l, "shut down"), Some(Spot::Press(Key::F(12))));
    assert_eq!(at(&b, &l, "void"), None, "the machine's name is no target");
    assert_eq!(login_ui::spot(&l, w, h, 120, 20), None, "the wallpaper is no target");

    let s = at(&b, &l, "shell").unwrap();
    l.click(s);
    login_ui::draw(&l, &p, CLOCK, &mut b);
    let (x, y) = find(&b, "shell");
    assert_eq!(b[(x - 2, y)].fg, p.accent, "the click lit shell's sign");

    l.key(Key::F(12));
    let mut b = Buffer::empty(Rect::new(0, 0, w, h));
    login_ui::draw(&l, &p, CLOCK, &mut b);
    assert_eq!(at(&b, &l, " Esc "), Some(Spot::Press(Key::Esc)));
    assert_eq!(at(&b, &l, "confirm"), None, "the confirm view has its one field");
    assert_eq!(at(&b, &l, " F11 "), Some(Spot::Press(Key::F(11))));
}

#[test]
fn login_in_a_window_fills_its_height_and_nothing_right_of_the_strip() {
    use spark_dialog::draw::{Cell, Step};
    let mut l = Login::new("box", "Void Linux");
    l.can_restart = true;
    let p = palette("tokyonight-night");
    let cell = Cell { w: 12.0, h: 23.0 };
    // 1080 pixels are 46 rows of 23 and 22 pixels more: the strip's ground covers them too
    let steps = login_ui::steps(&l, &p, CLOCK, cell, 1080.0);
    assert_eq!(login_ui::rows_in(1080.0, cell), 46);
    assert!(matches!(steps[0], Step::Fill { x, y, w, h, .. } if (x, y, w, h) == (0.0, 0.0, 58.0 * 12.0, 1080.0)));
    for s in &steps {
        let (x, w) = match s {
            Step::Fill { x, w, .. } | Step::Under { x, w, .. } => (*x, *w),
            Step::Symbol { x, cells, .. } => (*x, *cells as f64 * cell.w),
            _ => (0.0, 0.0),
        };
        assert!(x >= 0.0 && x + w <= 58.0 * 12.0, "{s:?} is right of the strip");
    }
    // a window of no height is one row, and draws
    assert_eq!(login_ui::rows_in(0.0, cell), 1);
    assert!(!login_ui::steps(&l, &p, CLOCK, cell, 0.0).is_empty());
}
