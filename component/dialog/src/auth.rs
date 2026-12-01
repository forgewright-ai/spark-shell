//! An authentication as the person sees it, whoever runs it: greetd for the
//! login screen, PAM itself for the lock. Each step is a turn: a question
//! for the person (the password, then whatever else the account asks, a
//! code, a second factor), or the end.

use crate::scrub::{cut, scrub};

/// The most a question's words may take, in characters.
pub const PROMPT_MOST: usize = 50;

/// What an authentication turns to next.
#[derive(Clone, Debug, PartialEq)]
pub enum Turn {
    /// A question for the person, in PAM's words; `shown` when the answer is drawn as it is typed (a user name, a
    /// code), not as dots.
    Ask { prompt: String, shown: bool },
    /// Through: greetd starts the session, the lock lets go.
    Accepted,
    /// The password or an answer is wrong (PAM does not say which).
    Wrong,
    /// The person stepped back: nothing started, nothing unlocked.
    Cancelled,
    /// Anything else, in the words of whoever ran it.
    Failed(String),
}

/// A question's words for the screen: one line, no control characters, cut to fit, and a plain word when PAM
/// sent none.
pub fn prompt_words(s: &str) -> String {
    let t = one_line(s);
    let t = t.trim_end_matches(':').trim().to_string();
    if t.is_empty() {
        "answer".into()
    } else {
        cut(&t, PROMPT_MOST)
    }
}

/// A message PAM shows on the way (an expiry warning, a lockout) as one line for the screen; none when empty.
pub fn said_words(s: &str) -> Option<String> {
    let t = one_line(s);
    (!t.is_empty()).then(|| cut(&t, PROMPT_MOST + 10))
}

/// The words on one line: a line break or any other control character is a space, then the rest is scrubbed.
fn one_line(s: &str) -> String {
    let spaced: String = s.chars().map(|c| if c.is_control() { ' ' } else { c }).collect();
    scrub(&spaced).split_whitespace().collect::<Vec<_>>().join(" ")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_prompt_is_one_clean_line() {
        assert_eq!(prompt_words("Verification code: "), "Verification code");
        assert_eq!(prompt_words("  "), "answer");
        assert_eq!(prompt_words("one\ntwo\u{1b}[2J"), "one two [2J");
        assert_eq!(prompt_words(&"x".repeat(80)).chars().count(), PROMPT_MOST);
    }

    #[test]
    fn an_empty_message_is_not_said() {
        assert_eq!(said_words(" \n "), None);
        assert_eq!(
            said_words("Your password expires in 3 days").as_deref(),
            Some("Your password expires in 3 days")
        );
    }
}
