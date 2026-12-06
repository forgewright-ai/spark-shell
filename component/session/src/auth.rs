//! A sign-in as the person sees it, whoever runs it: greetd for the login
//! screen, the PAM worker for the lock. PAM leads: each step is a turn,
//! a question for the person (a password, a PIN, a code), a message on
//! the way (put your finger on the reader, touch your key), or the end.
//! The screen shows what PAM asks, in PAM's words where this file does
//! not know the step, in its own where it does.

use spark_theme::scrub::scrub;

/// The most a question's words may take, in characters.
pub const PROMPT_MOST: usize = 50;

/// What a sign-in turns to next.
#[derive(Clone, Debug, PartialEq)]
pub enum Turn {
    /// A question for the person, in PAM's words; `shown` when the answer is drawn as it is typed (a user name, a
    /// code), not as dots.
    Ask { prompt: String, shown: bool },
    /// PAM said this on the way and goes on (a message, or a wait for a finger, a key, a card): the talk answers
    /// with nothing and turns again.
    Told(String),
    /// The account is through: the login screen starts the session, the lock lets go.
    Through,
    /// The session started.
    Accepted,
    /// The password or an answer is wrong (PAM does not say which).
    Wrong,
    /// The talk was ended: nothing started, nothing unlocked.
    Cancelled,
    /// Anything else, in the words of whoever ran it.
    Failed(String),
}

/// A question's words for the screen: one line, no control characters, cut to fit, the first letter of a plain word
/// in the lower case ("Password" is "password", "PIN" stays), and a plain word when PAM sent none.
pub fn prompt_words(s: &str) -> String {
    let t = one_line(s);
    let t = t.trim_end_matches(':').trim().to_string();
    if t.is_empty() {
        "answer".into()
    } else {
        cut(&lower_first(&t), PROMPT_MOST)
    }
}

/// A message PAM shows on the way (an expiry warning, a lockout) as one line for the screen; none when empty.
pub fn said_words(s: &str) -> Option<String> {
    let t = one_line(s);
    (!t.is_empty()).then(|| cut(&t, PROMPT_MOST + 10))
}

/// The first letter in the lower case, unless the first word is all capitals (PIN, OTP) or a name (YubiKey).
fn lower_first(s: &str) -> String {
    let first = s.split_whitespace().next().unwrap_or("");
    let capitals = first.chars().filter(|c| c.is_uppercase()).count();
    if capitals != 1 || !first.chars().next().is_some_and(char::is_uppercase) {
        return s.to_string();
    }
    let mut c = s.chars();
    match c.next() {
        Some(f) => f.to_lowercase().chain(c).collect(),
        None => String::new(),
    }
}

/// The words on one line: a line break or any other control character is a space, then the rest is scrubbed.
pub fn one_line(s: &str) -> String {
    let spaced: String = s.chars().map(|c| if c.is_control() { ' ' } else { c }).collect();
    scrub(&spaced).split_whitespace().collect::<Vec<_>>().join(" ")
}

/// The text cut to `cells` terminal cells, a wide character never split.
pub fn cut(s: &str, cells: usize) -> String {
    let mut out = String::new();
    let mut w = 0;
    for c in s.chars() {
        let cw = unicode_width::UnicodeWidthChar::width(c).unwrap_or(0);
        if w + cw > cells {
            break;
        }
        w += cw;
        out.push(c);
    }
    out
}

/// How many terminal cells the text takes.
pub fn cells(s: &str) -> usize {
    unicode_width::UnicodeWidthStr::width(s)
}

/// A device a step waits for: PAM's module says so in its message, and the card shows the device's sign and this
/// file's words for it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Device {
    Finger,
    /// A security key: a USB stick to touch (FIDO, U2F, a YubiKey).
    Token,
    /// A smart card: its chip, in a reader.
    Card,
}

impl Device {
    /// The step's name over the field.
    pub fn label(self) -> String {
        match self {
            Device::Finger => spark_theme::lang::tr("fingerprint"),
            Device::Token => spark_theme::lang::tr("security key"),
            Device::Card => spark_theme::lang::tr("smart card"),
        }
    }

    /// What the person does, in this file's words.
    pub fn words(self) -> String {
        match self {
            Device::Finger => spark_theme::lang::tr("place your finger on the reader"),
            Device::Token => spark_theme::lang::tr("touch your security key"),
            Device::Card => spark_theme::lang::tr("insert your smart card"),
        }
    }

    /// The device a message speaks of, by its words (English, as the modules ship): none for any other message,
    /// which the card shows as PAM said it.
    pub fn of(words: &str) -> Option<Device> {
        let w = words.to_lowercase();
        let has = |s: &str| w.contains(s);
        if has("fingerprint") || has("finger") || has("swipe") {
            return Some(Device::Finger);
        }
        if has("smart card") || has("smartcard") || (has("insert") && has("card")) {
            return Some(Device::Card);
        }
        if has("security key")
            || has("yubikey")
            || has("u2f")
            || has("fido")
            || (has("touch") && (has("device") || has("key") || has("token") || has("authenticator")))
        {
            return Some(Device::Token);
        }
        None
    }
}

/// Whether a question asks for a PIN: the keyboard shows its number pad for one.
pub fn pin(prompt: &str) -> bool {
    prompt.split(|c: char| !c.is_alphanumeric()).any(|w| w.eq_ignore_ascii_case("pin"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_prompt_is_one_clean_line_in_the_lower_case() {
        assert_eq!(prompt_words("Verification code: "), "verification code");
        assert_eq!(prompt_words("Password: "), "password");
        assert_eq!(prompt_words("PIN for YubiKey: "), "PIN for YubiKey");
        assert_eq!(prompt_words("Smart card PIN: "), "smart card PIN");
        assert_eq!(prompt_words("YubiKey PIN: "), "YubiKey PIN");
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

    #[test]
    fn the_modules_messages_name_their_devices() {
        assert_eq!(Device::of("Place your right index finger on the fingerprint reader"), Some(Device::Finger));
        assert_eq!(Device::of("Swipe your finger across the reader"), Some(Device::Finger));
        assert_eq!(Device::of("Please touch the device."), Some(Device::Token));
        assert_eq!(Device::of("Touch your YubiKey"), Some(Device::Token));
        assert_eq!(Device::of("Please insert your smart card"), Some(Device::Card));
        assert_eq!(Device::of("Your password expires in 3 days"), None);
        assert_eq!(Device::of("Account locked for 10 minutes"), None);
    }

    #[test]
    fn a_pin_is_a_word_of_its_own() {
        assert!(pin("PIN"));
        assert!(pin("smart card PIN"));
        assert!(pin("Enter PIN for 'token'"));
        assert!(!pin("password"));
        assert!(!pin("spinner"), "a word that holds the letters is no PIN");
    }
}
