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

/// Only the local greeter understands these keys. No credentials enter a virtual keyboard.
pub fn local_key(keys: &mut spark_keyboard::standard::Keys, does: spark_keyboard::standard::Does) -> Option<Key> {
    use spark_keyboard::standard::{Named, Stroke};
    let held = *keys;
    let key = match keys.press(does)? {
        Stroke::Char(c) => KeyCode::Char(c),
        Stroke::Named(n) => match n {
            Named::Escape => KeyCode::Esc,
            Named::Tab if held.shift => KeyCode::BackTab,
            Named::Tab => KeyCode::Tab,
            Named::Return => KeyCode::Enter,
            Named::BackSpace | Named::Delete => KeyCode::Backspace,
            Named::Up => KeyCode::Up,
            Named::Down => KeyCode::Down,
            Named::Left => KeyCode::Left,
            Named::Right => KeyCode::Right,
            Named::Function(n) => KeyCode::F(n),
            Named::PageUp | Named::PageDown | Named::Home | Named::End => return None,
        },
    };
    let mut mods = KeyModifiers::NONE;
    mods.set(KeyModifiers::CONTROL, held.ctrl);
    mods.set(KeyModifiers::ALT, held.alt);
    key_of(key, mods)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn login_uses_its_own_layers_and_field_commands() {
        use spark_keyboard::standard::{Does, Keys, Named};
        let mut keys = Keys::default();
        let eq = Does::Char { plain: '=', shifted: '+' };
        assert_eq!(local_key(&mut keys, Does::Fn), None);
        assert_eq!(local_key(&mut keys, eq), Some(Key::F(12)));
        assert_eq!(local_key(&mut keys, eq), Some(Key::Char('=')));
        assert_eq!(local_key(&mut keys, Does::Shift), None);
        assert_eq!(local_key(&mut keys, eq), Some(Key::Char('+')));
        assert_eq!(local_key(&mut keys, Does::Named(Named::BackSpace)), Some(Key::Backspace));
        assert_eq!(local_key(&mut keys, Does::Ctrl), None);
        assert_eq!(local_key(&mut keys, eq), None);
    }

    #[test]
    fn ctrl_u_empties_and_no_other_ctrl_key_acts() {
        assert_eq!(key_of(KeyCode::Char('u'), KeyModifiers::CONTROL), Some(Key::Kill));
        assert_eq!(key_of(KeyCode::Char('c'), KeyModifiers::CONTROL), None);
        assert_eq!(key_of(KeyCode::Char('x'), KeyModifiers::ALT), None);
        assert_eq!(key_of(KeyCode::Char('x'), KeyModifiers::NONE), Some(Key::Char('x')));
        assert_eq!(key_of(KeyCode::BackTab, KeyModifiers::SHIFT), Some(Key::BackTab));
    }
}
