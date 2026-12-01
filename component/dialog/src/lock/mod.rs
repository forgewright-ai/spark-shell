//! The lock's state: the person's password, each question their account
//! asks after it, the keypad, what the screen says after a try. No Wayland
//! and no PAM here: run.rs runs what an action asks for and hands each turn
//! back, so all of it is tested without either.

use crate::auth::Turn;
use crate::keypad::{Keypad, Press};
use crate::login::{one_line, Key, Note};
use crate::secret::Secret;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum View {
    /// The password field.
    Form,
    /// A question the account asks after the password: `question` holds its words.
    Ask,
}

/// What run.rs is asked to do.
#[derive(Debug, PartialEq, Eq)]
pub enum Action {
    /// Check the password: it is handed over with take_password.
    Unlock,
    /// The answer to the account's question, handed over with take_answer.
    Answer,
    /// The person steps back from the account's questions: the lock stays.
    Cancel,
}

pub const WRONG: &str = "Wrong password.";
pub const CANCELLED: &str = "Cancelled. Still locked.";

pub struct Lock {
    pub user: String,
    pub host: String,
    pub distro: String,
    pub view: View,
    pub password: Secret,
    pub question: String,
    /// The answer is drawn as typed (a code), not as dots.
    pub shown: bool,
    pub answer: Secret,
    pub note: Option<Note>,
    /// A check on its way: the dots it had, while the keys wait.
    pub busy: Option<usize>,
    pub keypad: Keypad,
}

impl Lock {
    pub fn new(user: &str, host: &str, distro: &str) -> Lock {
        Lock {
            user: user.into(),
            host: host.into(),
            distro: distro.into(),
            view: View::Form,
            password: Secret::new(),
            question: String::new(),
            shown: false,
            answer: Secret::new(),
            note: None,
            busy: None,
            keypad: Keypad::default(),
        }
    }

    /// The field the keys type into now.
    fn field(&mut self) -> &mut Secret {
        match self.view {
            View::Form => &mut self.password,
            View::Ask => &mut self.answer,
        }
    }

    pub fn key(&mut self, k: Key) -> Option<Action> {
        if self.busy.is_some() {
            return None;
        }
        match k {
            Key::Enter => {
                let n = self.field().len();
                if self.view == View::Form && n == 0 {
                    return None;
                }
                self.busy = Some(n);
                self.note = Some(Note::Plain("Checking.".into()));
                return Some(match self.view {
                    View::Form => Action::Unlock,
                    View::Ask => Action::Answer,
                });
            }
            Key::Esc => match self.view {
                View::Form => {
                    self.password.clear();
                    self.note = None;
                }
                View::Ask => {
                    self.busy = Some(self.answer.len());
                    return Some(Action::Cancel);
                }
            },
            Key::Backspace => self.field().pop(),
            Key::Kill => self.field().clear(),
            Key::Char(c) if !c.is_control() => {
                self.field().push(c);
            }
            _ => {}
        }
        None
    }

    /// A key of the keypad: a layer key changes the keypad, the rest type as the keyboard's keys do.
    pub fn press(&mut self, p: Press) -> Option<Action> {
        if self.busy.is_some() {
            return None;
        }
        match self.keypad.press(p)? {
            Press::Char(c) => self.key(Key::Char(c)),
            Press::Delete => self.key(Key::Backspace),
            Press::Enter => self.key(Key::Enter),
            Press::Shift | Press::Symbols => None,
        }
    }

    /// A finger on the screen: the keypad comes up, and stays until the lock lets go.
    pub fn touched(&mut self) {
        self.keypad.shown = true;
    }

    /// The password, moved out for the check (the field keeps its dots while it runs).
    pub fn take_password(&mut self) -> Secret {
        std::mem::take(&mut self.password)
    }

    /// The answer to the account's question, moved out.
    pub fn take_answer(&mut self) -> Secret {
        std::mem::take(&mut self.answer)
    }

    /// The check's next turn, with what PAM said on the way: a question is asked in its own view, Accepted lets the
    /// lock go (true), anything else goes back to the password field and is said under it.
    pub fn turn(&mut self, t: Turn, said: &[String]) -> bool {
        self.busy = None;
        self.password.clear();
        self.answer.clear();
        let heard = said.last().cloned();
        if let Turn::Ask { prompt, shown } = t {
            self.view = View::Ask;
            self.question = prompt;
            self.shown = shown;
            self.note = heard.map(Note::Plain);
            return false;
        }
        self.view = View::Form;
        self.question.clear();
        self.note = match t {
            Turn::Accepted => return true,
            Turn::Wrong => Some(Note::Wrong(heard.unwrap_or_else(|| WRONG.into()))),
            Turn::Cancelled => Some(Note::Plain(CANCELLED.into())),
            Turn::Failed(why) => Some(Note::Wrong(one_line(&why))),
            Turn::Ask { .. } => None,
        };
        false
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn typed(l: &mut Lock, s: &str) {
        for c in s.chars() {
            l.key(Key::Char(c));
        }
    }

    #[test]
    fn enter_checks_the_password_and_the_keys_wait() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        assert_eq!(l.key(Key::Enter), None, "nothing typed: nothing to check");
        typed(&mut l, "pa ss");
        l.key(Key::Backspace);
        assert_eq!(l.key(Key::Enter), Some(Action::Unlock));
        assert_eq!(l.busy, Some(4));
        assert_eq!(l.key(Key::Char('x')), None);
        assert_eq!(l.take_password().expose(), b"pa s");
        assert!(!l.turn(Turn::Wrong, &[]));
        assert_eq!(l.note, Some(Note::Wrong(WRONG.into())));
        assert!(l.password.is_empty());
        typed(&mut l, "right");
        l.key(Key::Enter);
        assert!(l.turn(Turn::Accepted, &[]));
    }

    #[test]
    fn esc_clears_the_password_and_cancels_a_question() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        typed(&mut l, "abc");
        l.key(Key::Esc);
        assert!(l.password.is_empty());
        typed(&mut l, "pw");
        l.key(Key::Enter);
        let _ = l.take_password();
        assert!(!l.turn(
            Turn::Ask {
                prompt: "Code".into(),
                shown: false
            },
            &[]
        ));
        typed(&mut l, "42");
        assert_eq!(l.answer.expose(), b"42");
        assert_eq!(l.key(Key::Esc), Some(Action::Cancel));
        assert!(!l.turn(Turn::Cancelled, &[]));
        assert_eq!((l.view, l.note.clone()), (View::Form, Some(Note::Plain(CANCELLED.into()))));
    }

    #[test]
    fn the_keypad_types_as_the_keys_do() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        assert!(!l.keypad.shown);
        l.touched();
        assert!(l.keypad.shown);
        l.press(Press::Shift);
        l.press(Press::Char('A'));
        l.press(Press::Char('b'));
        l.press(Press::Symbols);
        l.press(Press::Char('!'));
        l.press(Press::Delete);
        assert_eq!(l.password.expose(), b"Ab");
        assert_eq!(l.press(Press::Enter), Some(Action::Unlock));
        assert_eq!(l.press(Press::Char('x')), None, "the keypad waits too");
    }
}

#[cfg(target_os = "linux")]
pub mod run;
pub mod ui;
