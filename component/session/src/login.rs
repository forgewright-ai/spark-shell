//! The login screen's state: who signs in (the account that signed in last,
//! or a name typed), each step PAM takes as greetd hands it over, the
//! session to start, the confirm before a restart or a shut down, what the
//! card says after a try. No terminal, no window and no greetd here: the
//! screen runs what an action asks for and hands each turn back, so all of
//! it is tested without them.

use crate::auth::{cut, one_line, pin, Device, Turn};
use crate::secret::Secret;
use spark_keyboard::{Keypad, Press};
use spark_theme::scrub::scrub;

/// The longest user name the card takes, in characters.
pub const USER_MOST: usize = 64;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Session {
    Desktop,
    Shell,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Power {
    Restart,
    Shutdown,
}

/// What the card holds.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum View {
    /// Another account's name, typed where the account's name stands.
    Name,
    /// PAM's steps for the account.
    Talk,
    Confirm(Power),
}

/// What PAM asks now.
#[derive(Clone, Debug, PartialEq)]
pub enum Step {
    /// Nothing yet: the talk is on its way, or there is none.
    None,
    /// The greeter has shown the account, but PAM has not sent a question. No input field.
    Pending,
    /// A question: its words, whether the answer is drawn as typed, whether it is a PIN.
    Field { prompt: String, shown: bool, pin: bool },
    /// A wait for a device.
    Wait(Device),
}

/// A key, as the login screen and the lock read it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Key {
    Tab,
    BackTab,
    Up,
    Down,
    Left,
    Right,
    Enter,
    Esc,
    Backspace,
    /// Ctrl+U: the field emptied.
    Kill,
    F(u8),
    Char(char),
}

/// One line under the field: a refusal in the alarm color with its cross, or a plain one muted.
#[derive(Clone, Debug, PartialEq)]
pub enum Note {
    Wrong(String),
    Plain(String),
}

/// What the screen is asked to do.
#[derive(Debug, PartialEq, Eq)]
pub enum Action {
    /// A talk begun for the account (the screen ends any other first).
    Begin,
    /// The answer to PAM's question, handed over with take_answer.
    Answer,
    /// After a message: nothing to answer, the talk goes on.
    GoOn,
    /// The account is through: the session chosen starts.
    Start,
    /// The talk ended: nothing starts.
    Cancel,
    Power(Power),
}

pub const WRONG: &str = "wrong user name or password.";
pub const CANCELLED: &str = "cancelled. nothing started.";
pub const CHECKING: &str = "checking.";

pub struct Login {
    pub host: String,
    pub distro: String,
    /// The account the card is for: empty until a name is typed, on a machine's first sign-in.
    pub user: String,
    /// A name being typed for another account.
    pub name: String,
    pub view: View,
    pub step: Step,
    pub answer: Secret,
    pub note: Option<Note>,
    /// An answer on its way: the dots it had, while the keys wait.
    pub busy: Option<usize>,
    /// A talk with greetd is on.
    pub talking: bool,
    /// The person answered a question since the talk began: a refusal after one asks again, one before none
    /// (a locked account, a stack that refuses all) does not, or the card would ask greetd over and over.
    pub answered: bool,
    /// The account is in: the screen ends.
    pub done: bool,
    pub session: Session,
    /// The session row: off when this machine has no desktop.
    pub desktop: bool,
    pub can_restart: bool,
    pub can_shutdown: bool,
    /// spark's state: None when no port was given, else ready or not.
    pub spark: Option<bool>,
    /// The keyboard layout in use, said beside the question (br, us+intl): a password typed in another layout is not a
    /// silent refusal. Empty says nothing.
    pub keyboard: String,
    pub confirm: String,
    /// The secure keyboard: it comes on a touch, in its own panel at the screen's foot.
    pub keypad: Keypad,
    pub keys: spark_keyboard::standard::Keys,
}

impl Login {
    /// The card for `last`, the account that signed in last; with none, it asks for a name.
    pub fn new(host: &str, distro: &str, last: Option<&str>) -> Login {
        let user = last.filter(|u| user_ok(u)).unwrap_or("").to_string();
        Login {
            host: host.into(),
            distro: distro.into(),
            view: if user.is_empty() { View::Name } else { View::Talk },
            user,
            name: String::new(),
            step: Step::None,
            answer: Secret::new(),
            note: None,
            busy: None,
            talking: false,
            answered: false,
            done: false,
            session: Session::Desktop,
            desktop: true,
            can_restart: false,
            can_shutdown: false,
            spark: None,
            keyboard: String::new(),
            confirm: String::new(),
            keypad: Keypad::default(),
            keys: Default::default(),
        }
    }

    /// The first talk, as the screen opens: for the last account, when there is one.
    pub fn open(&mut self) -> Option<Action> {
        if self.view == View::Talk && !self.user.is_empty() && !self.talking {
            self.talking = true;
            return Some(Action::Begin);
        }
        None
    }

    /// Only the first frame may wait for the first question. Once a wait is
    /// visible, discard type-ahead and take no answer until a real prompt arrives.
    pub fn prepare_card(&mut self, opening: bool) -> bool {
        if self.view == View::Talk && self.talking && self.step == Step::None && self.busy.is_none() {
            if opening && self.note.is_none() {
                return false;
            }
            self.answer.clear();
            self.step = Step::Pending;
        }
        true
    }

    /// The session greetd starts: always the shell when there is no desktop.
    pub fn session(&self) -> Session {
        if self.desktop {
            self.session
        } else {
            Session::Shell
        }
    }

    fn power_ok(&self, p: Power) -> bool {
        match p {
            Power::Restart => self.can_restart,
            Power::Shutdown => self.can_shutdown,
        }
    }

    pub fn key(&mut self, k: Key) -> Option<Action> {
        if self.busy.is_some() {
            // while it checks: Esc ends the talk (a module that never answers), Tab asks another name; nothing else
            return match k {
                Key::Esc if self.view == View::Talk && self.talking => {
                    self.busy = None;
                    self.talking = false;
                    self.answered = false;
                    self.step = Step::None;
                    self.note = Some(Note::Plain(CANCELLED.into()));
                    Some(Action::Cancel)
                }
                Key::Tab | Key::BackTab if self.view == View::Talk => self.another(),
                _ => None,
            };
        }
        let power = match k {
            Key::F(11) => Some(Power::Restart),
            Key::F(12) => Some(Power::Shutdown),
            _ => None,
        };
        if let Some(p) = power {
            if self.power_ok(p) && !matches!(self.view, View::Confirm(_)) {
                self.view = View::Confirm(p);
                self.confirm.clear();
                self.note = None;
            }
            return None;
        }
        match self.view {
            View::Confirm(p) => self.confirm_key(p, k),
            View::Name => self.name_key(k),
            View::Talk => self.talk_key(k),
        }
    }

    /// Another account: its name is typed where the account's name stands, and the talk on now ends.
    pub fn another(&mut self) -> Option<Action> {
        // a check on its way ends with the talk: its turn, if it comes, is dropped
        self.busy = None;
        self.answered = false;
        self.view = View::Name;
        self.name.clear();
        self.answer.clear();
        self.step = Step::None;
        self.note = None;
        self.keypad.ask(false);
        if std::mem::take(&mut self.talking) {
            return Some(Action::Cancel);
        }
        None
    }

    fn talk_key(&mut self, k: Key) -> Option<Action> {
        let typing = !matches!(self.step, Step::Pending | Step::Wait(_));
        match k {
            Key::Tab | Key::BackTab => return self.another(),
            Key::Left | Key::Right if self.desktop => {
                self.session = match self.session {
                    Session::Desktop => Session::Shell,
                    Session::Shell => Session::Desktop,
                }
            }
            Key::Enter => match self.step {
                Step::Field { .. } => {
                    self.busy = Some(self.answer.len());
                    self.note = Some(Note::Plain(CHECKING.into()));
                    self.answered = true;
                    return Some(Action::Answer);
                }
                // no talk: the last one failed, and Enter begins another
                Step::None if !self.talking && !self.user.is_empty() => {
                    self.talking = true;
                    self.note = None;
                    return Some(Action::Begin);
                }
                _ => {}
            },
            Key::Esc => {
                if !self.answer.is_empty() {
                    self.answer.clear();
                } else if matches!(self.step, Step::Pending | Step::Wait(_)) && self.talking {
                    self.talking = false;
                    self.step = Step::None;
                    self.note = Some(Note::Plain(CANCELLED.into()));
                    return Some(Action::Cancel);
                } else {
                    self.note = None;
                }
            }
            Key::Backspace if typing => self.answer.pop(),
            Key::Kill if typing => self.answer.clear(),
            Key::Char(c) if typing && !c.is_control() => {
                self.answer.push(c);
            }
            _ => {}
        }
        None
    }

    fn name_key(&mut self, k: Key) -> Option<Action> {
        match k {
            Key::Enter if user_ok(&self.name) => {
                self.user = std::mem::take(&mut self.name);
                self.view = View::Talk;
                self.step = Step::None;
                self.note = None;
                self.talking = true;
                return Some(Action::Begin);
            }
            // back to the account the card was for, when there was one
            Key::Esc if !self.user.is_empty() => {
                self.name.clear();
                self.view = View::Talk;
                self.talking = true;
                return Some(Action::Begin);
            }
            Key::Backspace => {
                self.name.pop();
            }
            Key::Kill => self.name.clear(),
            Key::Char(c) if !c.is_control() && !c.is_whitespace() && self.name.chars().count() < USER_MOST => self.name.push(c),
            _ => {}
        }
        None
    }

    fn confirm_key(&mut self, p: Power, k: Key) -> Option<Action> {
        match k {
            Key::Esc => {
                self.view = if self.user.is_empty() { View::Name } else { View::Talk };
                self.confirm.clear();
                self.note = None;
            }
            Key::Enter => {
                if matches!(self.confirm.to_lowercase().as_str(), "yes" | "si" | "s\u{ed}" | "sim") {
                    self.note = Some(Note::Plain(
                        match p {
                            Power::Restart => "restarting.",
                            Power::Shutdown => "shutting down.",
                        }
                        .into(),
                    ));
                    return Some(Action::Power(p));
                }
                self.note = Some(Note::Plain(spark_theme::lang::tr("type yes, or Esc to go back.")));
            }
            Key::Backspace => {
                self.confirm.pop();
            }
            Key::Kill => self.confirm.clear(),
            Key::Char(c) if !c.is_control() && self.confirm.chars().count() < 8 => self.confirm.push(c),
            _ => {}
        }
        None
    }

    /// A key of the secure keyboard: a layer key changes the keyboard, the rest type as the keyboard's keys do.
    pub fn press(&mut self, p: Press) -> Option<Action> {
        if self.busy.is_some() {
            return None;
        }
        match self.keypad.press(p)? {
            Press::Char(c) => self.key(Key::Char(c)),
            Press::Delete => self.key(Key::Backspace),
            Press::Enter => self.key(Key::Enter),
            Press::Shift | Press::Symbols | Press::Letters => None,
        }
    }

    /// A finger on the screen: the keyboard comes, in its own panel, and stays until a key of the keyboard is used.
    pub fn touched(&mut self) {
        self.keypad.shown = true;
    }

    /// A key of the keyboard (the real one): the panel goes, nothing else moves.
    pub fn typed(&mut self) {
        self.keys = Default::default();
        self.keypad.shown = false;
    }

    /// The answer to PAM's question, moved out (the field keeps its dots while it is checked).
    pub fn take_answer(&mut self) -> Secret {
        std::mem::take(&mut self.answer)
    }

    /// The talk's next turn: what the screen does next, if anything.
    pub fn turn(&mut self, t: Turn) -> Option<Action> {
        self.busy = None;
        if matches!(self.note, Some(Note::Plain(ref n)) if n == CHECKING) {
            self.note = None;
        }
        match t {
            Turn::Ask { prompt, shown } => {
                let pin = pin(&prompt);
                self.keypad.ask(pin);
                self.step = Step::Field { prompt, shown, pin };
                None
            }
            Turn::Told(words) => {
                // the field goes until greetd asks again: nothing typed now answers a question not yet shown
                match Device::of(&words) {
                    Some(d) => self.step = Step::Wait(d),
                    None => {
                        self.step = Step::None;
                        self.note = Some(Note::Plain(words));
                    }
                }
                Some(Action::GoOn)
            }
            Turn::Through => {
                // the session starts: the keys wait for it
                self.step = Step::None;
                self.busy = Some(0);
                Some(Action::Start)
            }
            Turn::Accepted => {
                self.done = true;
                None
            }
            // wrong: said, and the account is asked again from PAM's first step
            Turn::Wrong => {
                self.note = Some(Note::Wrong(WRONG.into()));
                self.answer.clear();
                self.step = Step::None;
                // asked again after a wrong answer; refused before any (a locked account): Enter tries again
                self.talking = std::mem::take(&mut self.answered);
                self.talking.then_some(Action::Begin)
            }
            Turn::Cancelled => {
                self.talking = false;
                self.answered = false;
                self.step = Step::None;
                None
            }
            Turn::Failed(why) => {
                self.answered = false;
                self.note = Some(Note::Wrong(one_line(&why)));
                self.answer.clear();
                self.step = Step::None;
                self.talking = false;
                None
            }
        }
    }

    /// Whether a paste may land where the typing goes: never in a password, a PIN or any hidden answer.
    pub fn takes_paste(&self) -> bool {
        match self.view {
            View::Name | View::Confirm(_) => true,
            View::Talk => matches!(self.step, Step::Field { shown: true, .. }),
        }
    }

    /// A restart or a shut down that did not run.
    pub fn power_failed(&mut self, p: Power, why: &str) {
        let said = match p {
            Power::Restart => spark_theme::lang::trf("the restart did not run: %s", why),
            Power::Shutdown => spark_theme::lang::trf("the shut down did not run: %s", why),
        };
        self.note = Some(Note::Wrong(one_line(&said)));
    }
}

/// A user name the card takes: no space, no control, no slash, not too long, not a dash first.
pub fn user_ok(u: &str) -> bool {
    !u.is_empty() && u.chars().count() <= USER_MOST && !u.starts_with('-') && u.chars().all(|c| !c.is_control() && !c.is_whitespace() && c != '/' && c != ':')
}

/// The one person's account, where the machine has one (#503): the card is for it on a first sign-in, with no account
/// signed in last. A person's account is one of a uid from login.defs' UID_MIN to UID_MAX (1000 to 60000 where it says
/// none) and a shell that logs in; two or none give nothing, and the card asks for a name.
pub fn only_account(passwd: &str, login_defs: &str) -> Option<String> {
    let def = |k: &str, d: u32| {
        login_defs
            .lines()
            .find_map(|l| {
                let mut w = l.split_whitespace();
                (w.next() == Some(k)).then(|| w.next().and_then(|v| v.parse::<u32>().ok())).flatten()
            })
            .unwrap_or(d)
    };
    let (lo, hi) = (def("UID_MIN", 1000), def("UID_MAX", 60000));
    let mut people = passwd.lines().filter_map(|l| {
        let f: Vec<&str> = l.split(':').collect();
        let uid = f.get(2)?.parse::<u32>().ok()?;
        let shell = f.get(6).copied().unwrap_or("");
        let shut = ["nologin", "false", "sync", "shutdown", "halt"]
            .iter()
            .any(|n| shell.rsplit('/').next() == Some(n));
        (uid >= lo && uid <= hi && !shut && user_ok(f[0])).then(|| f[0].to_string())
    });
    let one = people.next()?;
    people.next().is_none().then_some(one)
}

/// The keyboard layout the login screen's session gave sway (XKB_DEFAULT_LAYOUT and XKB_DEFAULT_VARIANT), as the card
/// says it: the first layout, a variant after a plus (br, us+intl); sway's own us where the session gave none.
pub fn layout_said(layout: Option<&str>, variant: Option<&str>) -> String {
    let ok = |s: &str| s.len() <= 64 && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-' || c == ',');
    let l = layout.filter(|l| ok(l)).and_then(|l| l.split(',').next()).filter(|l| !l.is_empty());
    let Some(l) = l else { return "us".into() };
    match variant.filter(|v| ok(v)).and_then(|v| v.split(',').next()).filter(|v| !v.is_empty()) {
        Some(v) => format!("{}+{}", l, v),
        None => l.to_string(),
    }
}

/// The distro line: os-release's PRETTY_NAME (NAME, then Linux), and for a distro with no version of its own
/// (VERSION_ID absent: a rolling one), the kernel's release cut at its first _ or -.
pub fn distro(os_release: &str, kernel: &str) -> String {
    let get = |k: &str| {
        os_release.lines().find_map(|l| {
            let v = l.strip_prefix(k)?.strip_prefix('=')?;
            let v = v.trim().trim_matches('"').trim_matches('\'').trim();
            (!v.is_empty()).then(|| scrub(v))
        })
    };
    let name = get("PRETTY_NAME").or_else(|| get("NAME")).unwrap_or_else(|| "Linux".into());
    if get("VERSION_ID").is_some() {
        return name;
    }
    let k = kernel.split(['_', '-']).next().unwrap_or("").trim();
    if k.is_empty() {
        name
    } else {
        format!("{} \u{b7} kernel {}", name, scrub(k))
    }
}

/// The machine's short name: up to its first dot.
pub fn short_host(h: &str) -> String {
    let s = scrub(h.split('.').next().unwrap_or("").trim());
    if s.is_empty() {
        spark_theme::lang::tr("this machine")
    } else {
        cut(&s, 40)
    }
}

/// The argv a --restart or --shutdown names: words split on spaces, an absolute path first.
pub fn power_argv(words: &str) -> Result<Vec<String>, String> {
    let argv: Vec<String> = words.split_whitespace().map(String::from).collect();
    match argv.first() {
        None => Err("a power command needs a program".into()),
        Some(p) if !p.starts_with('/') => Err(format!("{}: a power command is an absolute path", p)),
        Some(p) if p.chars().any(|c| c.is_control()) => Err("a power command holds a control character".into()),
        _ => Ok(argv),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ask(prompt: &str) -> Turn {
        Turn::Ask {
            prompt: prompt.into(),
            shown: false,
        }
    }

    fn typed(l: &mut Login, s: &str) {
        for c in s.chars() {
            l.key(Key::Char(c));
        }
    }

    #[test]
    fn the_last_account_is_asked_for_at_once_and_a_first_sign_in_asks_a_name() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        assert_eq!((l.view, l.user.as_str()), (View::Talk, "ada"));
        assert_eq!(l.open(), Some(Action::Begin));
        assert_eq!(l.open(), None, "one talk at a time");
        let mut f = Login::new("void", "Void Linux", None);
        assert_eq!(f.view, View::Name);
        assert_eq!(f.open(), None);
        let bad = Login::new("void", "Void Linux", Some("bad name"));
        assert_eq!(bad.view, View::Name, "a remembered name that is no user name is not taken");
    }

    #[test]
    fn pam_leads_and_the_card_follows() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.open();
        typed(&mut l, "pw");
        assert_eq!(l.answer.len(), 2, "typed before the question came: kept for it");
        assert_eq!(l.turn(ask("password")), None);
        assert!(matches!(l.step, Step::Field { pin: false, .. }));
        assert_eq!(l.key(Key::Enter), Some(Action::Answer));
        assert_eq!(l.busy, Some(2));
        assert_eq!(l.key(Key::Char('x')), None, "keys wait while it checks");
        assert_eq!(l.take_answer().expose(), b"pw");
        assert_eq!(l.turn(Turn::Told("Place your finger on the fingerprint reader".into())), Some(Action::GoOn));
        assert_eq!(l.step, Step::Wait(Device::Finger));
        assert_eq!(l.note, None, "the check's word goes when PAM turns");
        assert_eq!(l.turn(Turn::Told("Your password expires in 3 days".into())), Some(Action::GoOn));
        assert_eq!(l.note, Some(Note::Plain("Your password expires in 3 days".into())));
        assert_eq!(l.turn(ask("PIN")), None);
        assert_eq!(l.keypad.layer, spark_keyboard::Layer::Numbers, "a PIN gets the number pad");
        assert_eq!(l.turn(Turn::Through), Some(Action::Start));
        assert_eq!(l.turn(Turn::Accepted), None);
        assert!(l.done);
    }

    #[test]
    fn a_wrong_answer_is_said_and_pam_asks_again() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.open();
        l.turn(ask("password"));
        typed(&mut l, "nope");
        l.key(Key::Enter);
        assert_eq!(l.turn(Turn::Wrong), Some(Action::Begin));
        assert_eq!(l.note, Some(Note::Wrong(WRONG.into())));
        assert!(l.answer.is_empty());
        assert_eq!(l.step, Step::None);
    }

    #[test]
    fn a_refusal_before_any_answer_is_said_once_and_not_asked_again() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.open();
        assert_eq!(l.turn(Turn::Wrong), None);
        assert!(!l.talking);
        assert_eq!(l.key(Key::Enter), Some(Action::Begin));
    }

    #[test]
    fn another_account_while_it_checks_never_wedges_the_card() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.open();
        l.turn(ask("password"));
        typed(&mut l, "nope");
        assert_eq!(l.key(Key::Enter), Some(Action::Answer));
        assert_eq!(l.another(), Some(Action::Cancel), "the name clicked while it checks");
        assert_eq!(l.busy, None);
        typed(&mut l, "sam");
        assert_eq!(l.key(Key::Enter), Some(Action::Begin), "the keys work");
        let mut m = Login::new("void", "Void Linux", Some("ada"));
        m.open();
        m.turn(ask("password"));
        typed(&mut m, "pw");
        m.key(Key::Enter);
        assert_eq!(m.key(Key::Char('x')), None, "keys wait while it checks");
        assert_eq!(m.key(Key::Esc), Some(Action::Cancel), "Esc ends a check that never answers");
        assert_eq!(m.key(Key::Enter), Some(Action::Begin), "and Enter begins again");
    }

    #[test]
    fn tab_asks_another_name_and_esc_comes_back() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.open();
        l.turn(ask("password"));
        typed(&mut l, "half");
        assert_eq!(l.key(Key::Tab), Some(Action::Cancel), "the talk for ada ends");
        assert_eq!(l.view, View::Name);
        assert!(l.answer.is_empty(), "what was typed for ada is gone");
        typed(&mut l, "sam");
        assert_eq!(l.key(Key::Esc), Some(Action::Begin));
        assert_eq!((l.view, l.user.as_str()), (View::Talk, "ada"));
        l.key(Key::Tab);
        typed(&mut l, "sam");
        assert_eq!(l.key(Key::Enter), Some(Action::Begin));
        assert_eq!((l.view, l.user.as_str()), (View::Talk, "sam"));
        let mut f = Login::new("void", "Void Linux", None);
        assert_eq!(f.key(Key::Esc), None, "no account to go back to");
        assert_eq!(f.key(Key::Enter), None, "no name, no talk");
        typed(&mut f, "a b");
        assert_eq!(f.name, "ab", "no space in a name");
    }

    #[test]
    fn esc_ends_a_wait_and_enter_begins_again() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.open();
        l.turn(Turn::Told("Please touch the device.".into()));
        assert_eq!(l.step, Step::Wait(Device::Token));
        assert_eq!(l.key(Key::Char('x')), None);
        assert!(l.answer.is_empty(), "a wait takes no typing");
        assert_eq!(l.key(Key::Esc), Some(Action::Cancel));
        assert_eq!(l.turn(Turn::Cancelled), None);
        assert_eq!(l.key(Key::Enter), Some(Action::Begin));
    }

    #[test]
    fn a_failure_ends_the_talk_and_enter_tries_again() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.open();
        assert_eq!(l.turn(Turn::Failed("greetd: no such\nfile".into())), None);
        assert_eq!(l.note, Some(Note::Wrong("greetd: no such file".into())));
        assert!(!l.talking);
        assert_eq!(l.key(Key::Enter), Some(Action::Begin));
    }

    #[test]
    fn the_session_turns_with_the_arrows_and_the_shell_alone_has_no_desktop() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.key(Key::Right);
        assert_eq!(l.session(), Session::Shell);
        l.key(Key::Left);
        assert_eq!(l.session(), Session::Desktop);
        l.desktop = false;
        assert_eq!(l.session(), Session::Shell);
    }

    #[test]
    fn a_shut_down_asks_for_yes() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        assert_eq!(l.key(Key::F(12)), None);
        assert_eq!(l.view, View::Talk, "no shut down here: nothing happens");
        l.can_shutdown = true;
        l.key(Key::F(12));
        assert_eq!(l.view, View::Confirm(Power::Shutdown));
        typed(&mut l, "no");
        assert_eq!(l.key(Key::Enter), None);
        l.key(Key::Kill);
        typed(&mut l, "yes");
        assert_eq!(l.key(Key::Enter), Some(Action::Power(Power::Shutdown)));
        l.key(Key::Esc);
        assert_eq!(l.view, View::Talk);
    }

    #[test]
    fn a_paste_never_lands_in_a_hidden_answer() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.turn(ask("password"));
        assert!(!l.takes_paste());
        l.turn(Turn::Ask {
            prompt: "code".into(),
            shown: true,
        });
        assert!(l.takes_paste());
        l.another();
        assert!(l.takes_paste(), "a name may be pasted");
    }

    #[test]
    fn the_keyboard_comes_on_a_touch_and_goes_on_a_key() {
        let mut l = Login::new("void", "Void Linux", Some("ada"));
        l.turn(ask("password"));
        l.touched();
        assert!(l.keypad.shown);
        assert_eq!(l.press(Press::Char('p')), None);
        assert_eq!(l.press(Press::Enter), Some(Action::Answer));
        l.typed();
        assert!(!l.keypad.shown);
    }

    #[test]
    fn a_user_name_is_one_word() {
        assert!(user_ok("ada"));
        assert!(user_ok("ada.lovelace"));
        assert!(!user_ok(""));
        assert!(!user_ok("a b"));
        assert!(!user_ok("-root"));
        assert!(!user_ok("a/b"));
        assert!(!user_ok(&"a".repeat(USER_MOST + 1)));
    }

    #[test]
    fn the_one_persons_account() {
        let sys = "root:x:0:0::/root:/bin/bash\n_greetd:x:901:901::/var/lib/greetd:/bin/false\nnobody:x:65534:65534::/:/usr/sbin/nologin\n";
        assert_eq!(only_account(&format!("{}ana:x:1000:1000:Ana:/h/a:/bin/bash\n", sys), ""), Some("ana".into()));
        assert_eq!(
            only_account(&format!("{}ana:x:1000:1000::/h/a:/bin/bash\nbia:x:1001:1001::/h/b:/bin/sh\n", sys), ""),
            None
        );
        assert_eq!(only_account(sys, ""), None);
        // an account that cannot log in, or one outside the range login.defs gives, is no person's
        assert_eq!(
            only_account(&format!("{}ana:x:1000:1000::/h/a:/bin/bash\nsvc:x:1001:1001::/:/usr/sbin/nologin\n", sys), ""),
            Some("ana".into())
        );
        assert_eq!(
            only_account(&format!("{}ana:x:500:500::/h/a:/bin/bash\n", sys), "UID_MIN 500\nUID_MAX 60000\n"),
            Some("ana".into())
        );
        assert_eq!(only_account(&format!("{}ana:x:500:500::/h/a:/bin/bash\n", sys), ""), None);
        assert_eq!(only_account("ana bia:x:1000:1000::/h/a:/bin/sh\n", ""), None);
    }

    #[test]
    fn the_layout_the_card_says() {
        assert_eq!(layout_said(Some("br"), Some("")), "br");
        assert_eq!(layout_said(Some("br,us"), Some(",intl")), "br");
        assert_eq!(layout_said(Some("us,br"), Some("intl,")), "us+intl");
        assert_eq!(layout_said(None, None), "us");
        assert_eq!(layout_said(Some("$(x)"), None), "us");
    }

    #[test]
    fn the_distro_line_and_the_host() {
        assert_eq!(distro("NAME=\"Void\"\n", "6.18.64_1"), "Void \u{b7} kernel 6.18.64");
        assert_eq!(
            distro("PRETTY_NAME=\"Debian GNU/Linux 13 (trixie)\"\nVERSION_ID=\"13\"\n", "6.12.0-1-amd64"),
            "Debian GNU/Linux 13 (trixie)"
        );
        assert_eq!(short_host("void.local"), "void");
        assert_eq!(short_host(""), "this machine");
    }
}
