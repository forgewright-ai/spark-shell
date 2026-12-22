//! The lock's state. At rest the screens show the wallpaper and the lock's
//! sign; a key or a touch brings the card, and with it a talk with PAM,
//! which leads: the card asks what PAM asks (a password, a PIN, a code) and
//! waits where PAM waits (a finger, a key, a card). Through, the lock lets
//! go, unless the vault stayed closed (a finger opens no keyring): then the
//! card asks the password once more, for the vault alone, and Esc lets go
//! without it. No Wayland and no PAM here: run.rs runs what an action asks
//! for and hands each turn back, so all of it is tested without either.

use crate::auth::{one_line, pin, Device, Turn};
use crate::login::{Key, Note, Step, CHECKING};
use crate::secret::Secret;
use spark_keyboard::{Keypad, Press};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Stage {
    /// The wallpaper and the lock's sign: no card, no talk.
    Rest,
    /// The card, with PAM's steps.
    Card,
    /// Unlocked, but the vault stayed closed: its password, or Esc.
    Vault,
}

/// What run.rs is asked to do.
#[derive(Debug, PartialEq, Eq)]
pub enum Action {
    /// A talk with PAM begun (run.rs ends any other first).
    Begin,
    /// The answer to PAM's question, handed over with take_answer.
    Answer,
    /// After a message: nothing to answer, the talk goes on.
    GoOn,
    /// The talk ended, the card gone: back to rest, still locked.
    Rest,
    /// Through: is the vault open? run.rs answers with vault().
    Through,
    /// The vault's password, handed over with take_answer.
    OpenVault,
    /// Let the session go.
    Unlock,
}

pub const WRONG: &str = "Wrong password.";
/// The vault's question, in the card's own words.
pub const VAULT: &str = "password, to open your passwords";

pub struct Lock {
    pub user: String,
    pub host: String,
    pub distro: String,
    pub stage: Stage,
    pub step: Step,
    pub answer: Secret,
    pub note: Option<Note>,
    /// An answer on its way: the dots it had, while the keys wait.
    pub busy: Option<usize>,
    pub talking: bool,
    /// The person answered a question since the talk began: a refusal after one asks again, one before none
    /// (a locked account, a stack that refuses all) does not, or the card would ask PAM over and over.
    pub answered: bool,
    /// The secure keyboard: it comes on a touch, in its own panel at the screen's foot.
    pub keypad: Keypad,
    pub keys: spark_keyboard::standard::Keys,
}

impl Lock {
    pub fn new(user: &str, host: &str, distro: &str) -> Lock {
        Lock {
            user: user.into(),
            host: host.into(),
            distro: distro.into(),
            stage: Stage::Rest,
            step: Step::None,
            answer: Secret::new(),
            note: None,
            busy: None,
            talking: false,
            answered: false,
            keypad: Keypad::default(),
            keys: Default::default(),
        }
    }

    /// The card comes, and with it the talk.
    fn wake(&mut self) -> Option<Action> {
        self.stage = Stage::Card;
        self.step = Step::None;
        self.note = None;
        self.talking = true;
        Some(Action::Begin)
    }

    /// Back to rest: the card, its talk and what was typed go. A check on its way is ended too (a module that never
    /// answers): its turn, if it comes, is dropped. The vault's card goes back to rest as well, never to the session:
    /// the next card begins with PAM again.
    pub fn rest(&mut self) -> Option<Action> {
        if self.stage == Stage::Rest {
            return None;
        }
        self.busy = None;
        self.stage = Stage::Rest;
        self.step = Step::None;
        self.note = None;
        self.answer.clear();
        self.keys = Default::default();
        self.keypad = Keypad::default();
        self.talking = false;
        // the next talk starts with no answer given: a refusal before its first question asks nothing again
        self.answered = false;
        Some(Action::Rest)
    }

    pub fn key(&mut self, k: Key) -> Option<Action> {
        if self.busy.is_some() {
            // while it checks, Esc alone: the card goes back to rest and the check with it
            return if k == Key::Esc && self.stage == Stage::Card { self.rest() } else { None };
        }
        match self.stage {
            Stage::Rest => {
                let a = self.wake();
                // a letter that woke the card is its first: the person typed it for the password
                if let Key::Char(c) = k {
                    if !c.is_control() {
                        self.answer.push(c);
                    }
                }
                a
            }
            Stage::Card => self.card_key(k),
            Stage::Vault => self.vault_key(k),
        }
    }

    fn card_key(&mut self, k: Key) -> Option<Action> {
        let typing = !matches!(self.step, Step::Wait(_));
        match k {
            Key::Enter => match self.step {
                Step::Field { .. } => {
                    self.busy = Some(self.answer.len());
                    self.note = Some(Note::Plain(CHECKING.into()));
                    self.answered = true;
                    return Some(Action::Answer);
                }
                Step::None if !self.talking => {
                    self.talking = true;
                    self.note = None;
                    return Some(Action::Begin);
                }
                _ => {}
            },
            Key::Esc => {
                if self.answer.is_empty() {
                    return self.rest();
                }
                self.answer.clear();
                self.note = None;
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

    fn vault_key(&mut self, k: Key) -> Option<Action> {
        match k {
            Key::Enter if !self.answer.is_empty() => {
                self.busy = Some(self.answer.len());
                self.note = Some(Note::Plain(CHECKING.into()));
                return Some(Action::OpenVault);
            }
            // the vault stays closed: the session is the person's already
            Key::Esc => return Some(Action::Unlock),
            Key::Backspace => self.answer.pop(),
            Key::Kill => self.answer.clear(),
            Key::Char(c) if !c.is_control() => {
                self.answer.push(c);
            }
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

    /// A finger on the screen: the card comes if it was at rest, and the keyboard with it, in its own panel.
    pub fn touched(&mut self) -> Option<Action> {
        self.keypad.shown = true;
        if self.stage == Stage::Rest {
            return self.wake();
        }
        None
    }

    /// A key of the keyboard (the real one): the panel goes, nothing else moves.
    pub fn typed(&mut self) {
        self.keys = Default::default();
        self.keypad.shown = false;
    }

    /// The answer, moved out (the field keeps its dots while it is checked).
    pub fn take_answer(&mut self) -> Secret {
        std::mem::take(&mut self.answer)
    }

    /// PAM's next turn: what run.rs does next, if anything.
    pub fn turn(&mut self, t: Turn) -> Option<Action> {
        self.keys = Default::default();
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
                // the field goes until PAM asks again: nothing typed now answers a question not yet shown
                match Device::of(&words) {
                    Some(d) => self.step = Step::Wait(d),
                    None => {
                        self.step = Step::None;
                        self.note = Some(Note::Plain(words));
                    }
                }
                Some(Action::GoOn)
            }
            Turn::Through | Turn::Accepted => {
                self.talking = false;
                self.answered = false;
                self.answer.clear();
                self.step = Step::None;
                // the vault's state is asked next: a moment, and the keys wait for it
                self.busy = Some(0);
                self.note = Some(Note::Plain(CHECKING.into()));
                Some(Action::Through)
            }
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

    /// Through, and the vault's state: open (or none), the lock lets go; closed, the card asks its password.
    pub fn vault(&mut self, closed: bool) -> Option<Action> {
        // an answer nobody waits for (the card went back to rest meanwhile) changes nothing
        if self.stage != Stage::Card || self.busy.is_none() || self.talking {
            return None;
        }
        self.busy = None;
        if !closed {
            return Some(Action::Unlock);
        }
        self.stage = Stage::Vault;
        self.answer.clear();
        self.note = None;
        self.keys = Default::default();
        self.keypad.ask(false);
        self.step = Step::Field {
            prompt: VAULT.into(),
            shown: false,
            pin: false,
        };
        None
    }

    /// The vault's password tried: open, the lock lets go; else it is said, and asked again.
    pub fn vault_opened(&mut self, ok: bool) -> Option<Action> {
        if self.stage != Stage::Vault || self.busy.is_none() {
            return None;
        }
        self.busy = None;
        if ok {
            return Some(Action::Unlock);
        }
        self.note = Some(Note::Wrong(WRONG.into()));
        self.answer.clear();
        None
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

    #[test]
    fn a_key_at_rest_brings_the_card_and_types_into_it() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        assert_eq!(l.stage, Stage::Rest);
        assert_eq!(l.key(Key::Char('p')), Some(Action::Begin));
        assert_eq!(l.stage, Stage::Card);
        assert_eq!(l.answer.len(), 1, "the key that woke the card is the password's first");
        let mut e = Lock::new("ada", "void", "Void Linux");
        assert_eq!(e.key(Key::Esc), Some(Action::Begin));
        assert!(e.answer.is_empty(), "Esc wakes, and types nothing");
    }

    #[test]
    fn a_touch_at_rest_brings_the_card_and_the_keyboard() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        assert_eq!(l.touched(), Some(Action::Begin));
        assert!(l.keypad.shown);
        assert_eq!(l.touched(), None, "one talk");
        l.typed();
        assert!(!l.keypad.shown);
    }

    #[test]
    fn the_right_password_with_an_open_vault_unlocks() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.key(Key::Char('p'));
        assert_eq!(l.turn(ask("password")), None);
        l.key(Key::Char('w'));
        assert_eq!(l.key(Key::Enter), Some(Action::Answer));
        assert_eq!(l.take_answer().expose(), b"pw");
        assert_eq!(l.turn(Turn::Through), Some(Action::Through));
        assert_eq!(l.vault(false), Some(Action::Unlock));
    }

    #[test]
    fn a_finger_leaves_the_vault_closed_and_the_card_asks_for_it_once() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.touched();
        assert_eq!(l.turn(Turn::Told("Place your finger on the fingerprint reader".into())), Some(Action::GoOn));
        assert_eq!(l.step, Step::Wait(Device::Finger));
        assert_eq!(l.turn(Turn::Through), Some(Action::Through));
        assert_eq!(l.vault(true), None);
        assert_eq!(l.stage, Stage::Vault);
        assert!(matches!(&l.step, Step::Field { prompt, .. } if prompt == VAULT));
        assert_eq!(l.key(Key::Enter), None, "an empty password opens nothing");
        l.key(Key::Char('x'));
        assert_eq!(l.key(Key::Enter), Some(Action::OpenVault));
        assert_eq!(l.vault_opened(false), None);
        assert_eq!(l.note, Some(Note::Wrong(WRONG.into())));
        l.key(Key::Char('y'));
        l.key(Key::Enter);
        assert_eq!(l.vault_opened(true), Some(Action::Unlock));
        let mut m = Lock::new("ada", "void", "Void Linux");
        m.touched();
        m.turn(Turn::Through);
        m.vault(true);
        assert_eq!(m.key(Key::Esc), Some(Action::Unlock), "Esc lets go and the vault stays closed");
    }

    #[test]
    fn an_answer_let_go_with_esc_is_not_the_next_talks() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.key(Key::Char('p'));
        l.turn(ask("password"));
        assert_eq!(l.key(Key::Enter), Some(Action::Answer));
        l.take_answer();
        assert_eq!(l.key(Key::Esc), Some(Action::Rest), "Esc while it checks");
        // a new talk that PAM refuses before any question (a locked account): it is not begun again by itself
        assert_eq!(l.key(Key::Esc), Some(Action::Begin));
        assert_eq!(l.turn(Turn::Wrong), None);
        assert!(!l.talking && !l.answered);
    }

    #[test]
    fn a_wrong_password_is_said_and_pam_asks_again() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.key(Key::Char('x'));
        l.turn(ask("password"));
        l.key(Key::Enter);
        assert_eq!(l.turn(Turn::Wrong), Some(Action::Begin));
        assert_eq!(l.note, Some(Note::Wrong(WRONG.into())));
        assert_eq!(l.stage, Stage::Card);
    }

    #[test]
    fn a_refusal_before_any_answer_is_said_once_and_not_asked_again() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.key(Key::Esc);
        assert_eq!(l.turn(Turn::Wrong), None, "a locked account: no talk begun again by itself");
        assert_eq!(l.note, Some(Note::Wrong(WRONG.into())));
        assert!(!l.talking);
        assert_eq!(l.key(Key::Enter), Some(Action::Begin), "Enter tries again");
    }

    #[test]
    fn esc_clears_then_goes_back_to_rest() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.key(Key::Char('x'));
        l.turn(ask("password"));
        assert_eq!(l.key(Key::Esc), None);
        assert!(l.answer.is_empty());
        assert_eq!(l.key(Key::Esc), Some(Action::Rest));
        assert_eq!(l.stage, Stage::Rest);
        assert!(!l.talking);
    }

    #[test]
    fn a_wait_takes_no_typing_and_esc_ends_it() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.touched();
        l.turn(Turn::Told("Please insert your smart card".into()));
        assert_eq!(l.step, Step::Wait(Device::Card));
        l.key(Key::Char('x'));
        assert!(l.answer.is_empty());
        assert_eq!(l.key(Key::Esc), Some(Action::Rest));
    }

    #[test]
    fn the_keys_wait_for_the_vaults_state_and_never_wedge_its_card() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.key(Key::Char('p'));
        l.turn(ask("password"));
        l.key(Key::Enter);
        assert_eq!(l.turn(Turn::Through), Some(Action::Through));
        assert_eq!(l.key(Key::Enter), None, "a second Enter while the vault is asked does nothing");
        assert_eq!(l.press(Press::Enter), None);
        assert_eq!(l.vault(true), None);
        assert_eq!(l.busy, None, "the vault's card takes keys");
        l.key(Key::Char('x'));
        assert_eq!(l.key(Key::Enter), Some(Action::OpenVault));
    }

    #[test]
    fn the_vaults_card_left_alone_goes_back_to_rest_never_to_the_session() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.touched();
        l.turn(Turn::Through);
        l.vault(true);
        assert_eq!(l.rest(), Some(Action::Rest));
        assert_eq!(l.stage, Stage::Rest);
        assert_eq!(l.key(Key::Esc), Some(Action::Begin), "the next card begins with PAM again");
    }

    #[test]
    fn a_vaults_answer_after_rest_changes_nothing() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.touched();
        l.turn(Turn::Through);
        l.rest();
        assert_eq!(l.vault(false), None, "no session for an answer nobody waits for");
        assert_eq!(l.vault(true), None);
        assert_eq!(l.stage, Stage::Rest);
        assert_eq!(l.vault_opened(true), None);
    }

    #[test]
    fn esc_ends_a_check_that_never_answers() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.key(Key::Char('p'));
        l.turn(ask("password"));
        l.key(Key::Enter);
        assert_eq!(l.key(Key::Char('x')), None, "keys wait while it checks");
        assert_eq!(l.key(Key::Esc), Some(Action::Rest), "but Esc ends it");
        assert_eq!(l.busy, None);
        assert_eq!(l.stage, Stage::Rest);
    }

    #[test]
    fn a_message_takes_the_field_away_until_pam_asks_again() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.key(Key::Char('p'));
        l.turn(ask("password"));
        l.key(Key::Enter);
        assert_eq!(l.turn(Turn::Told("Your password expires in 3 days".into())), Some(Action::GoOn));
        assert_eq!(l.step, Step::None);
        assert_eq!(l.key(Key::Enter), None, "no answer goes to a question not shown yet");
    }

    #[test]
    fn a_pin_gets_the_number_pad() {
        let mut l = Lock::new("ada", "void", "Void Linux");
        l.touched();
        l.turn(ask("smart card PIN"));
        assert_eq!(l.keypad.layer, spark_keyboard::Layer::Numbers);
        assert_eq!(l.press(Press::Char('1')), None);
        assert_eq!(l.answer.len(), 1);
    }
}
