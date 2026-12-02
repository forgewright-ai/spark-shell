//! The login screen's state is the session's (component/session); here, the keys as a terminal or the dialog's
//! window says them, read into the session's.

pub use spark_session::login::*;

use ratatui::crossterm::event::{KeyCode, KeyModifiers};

/// A terminal's key as the login screen and the lock read it: Ctrl+U empties the field, any other Ctrl or Alt key
/// does nothing (neither screen ever ends on a key).
pub fn key_of(code: KeyCode, m: KeyModifiers) -> Option<Key> {
    if m.contains(KeyModifiers::CONTROL) {
        // Ctrl+C and the rest do nothing here: neither screen ends on a key
        return (code == KeyCode::Char('u')).then_some(Key::Kill);
    }
    if m.contains(KeyModifiers::ALT) {
        return None;
    }
    Some(match code {
        KeyCode::Tab => Key::Tab,
        KeyCode::BackTab => Key::BackTab,
        KeyCode::Up => Key::Up,
        KeyCode::Down => Key::Down,
        KeyCode::Left => Key::Left,
        KeyCode::Right => Key::Right,
        KeyCode::Enter => Key::Enter,
        KeyCode::Esc => Key::Esc,
        KeyCode::Backspace => Key::Backspace,
        KeyCode::F(n) => Key::F(n),
        KeyCode::Char(c) => Key::Char(c),
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ctrl_u_empties_and_no_other_ctrl_key_acts() {
        assert_eq!(key_of(KeyCode::Char('u'), KeyModifiers::CONTROL), Some(Key::Kill));
        assert_eq!(key_of(KeyCode::Char('c'), KeyModifiers::CONTROL), None);
        assert_eq!(key_of(KeyCode::Char('x'), KeyModifiers::ALT), None);
        assert_eq!(key_of(KeyCode::Char('x'), KeyModifiers::NONE), Some(Key::Char('x')));
        assert_eq!(key_of(KeyCode::BackTab, KeyModifiers::SHIFT), Some(Key::BackTab));
    }
}
