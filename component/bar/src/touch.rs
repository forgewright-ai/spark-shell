//! A finger on the bar (#a4-touch): the bar binds touch itself, as the dialog and the pad do, so a tap is a click on every
//! sway version and a cancelled touch can be seen. One finger is the left button: down, motion, up; a second finger
//! while the first is down is no button, and a touch while the mouse holds a press neither ends nor doubles it. A
//! cancel (the compositor took the touch) lets go of what it held without acting.

/// The keyboard as the bar has it, for its state file (#a4-touch).
#[derive(Debug, Default)]
pub struct KeyboardTrace {
    /// The keyboard is on a bar surface: entered and not left.
    pub on: bool,
    pub keymaps: u32,
    pub keys: u32,
    /// The last pressed key's keysym as the keymap in use read it (0 with none), and whether the bar had the keys
    /// when it came: a key mapped against another keyboard's keymap, or one that came with no keys, shows here.
    pub last_sym: u32,
    pub last_keys: bool,
    /// The last keys' wait: from Super and the bar's key to sway's keyboard on the keyer, in ms.
    pub keys_wait_ms: u64,
}

impl KeyboardTrace {
    /// The state file's line: `keyboard HELD ON KEYMAPS KEYS LAST_SYM LAST_KEYS KEYS_WAIT_MS`, a tab apart; the
    /// keysym in hex.
    pub fn line(&self, held: bool) -> String {
        format!(
            "keyboard\t{}\t{}\t{}\t{}\t0x{:x}\t{}\t{}\n",
            held as u8, self.on as u8, self.keymaps, self.keys, self.last_sym, self.last_keys as u8, self.keys_wait_ms
        )
    }
}

/// What a finger asks of the bar's pointer code.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Act {
    Press((f64, f64)),
    Motion((f64, f64)),
    Release((f64, f64)),
    /// Let go of the press and any drag, acting on nothing.
    Cancel,
}

/// The one finger the bar follows, and where it last was.
#[derive(Debug, Default)]
pub struct Finger {
    id: Option<i32>,
    at: (f64, f64),
}

impl Finger {
    /// A finger down: the bar's press, unless a finger or the mouse already holds one.
    pub fn down(&mut self, id: i32, at: (f64, f64), mouse_held: bool) -> Option<Act> {
        if self.id.is_some() || mouse_held {
            return None;
        }
        self.id = Some(id);
        self.at = at;
        Some(Act::Press(at))
    }

    /// The finger moved: the bar's motion, for the finger it follows alone.
    pub fn motion(&mut self, id: i32, at: (f64, f64)) -> Option<Act> {
        if self.id != Some(id) {
            return None;
        }
        self.at = at;
        Some(Act::Motion(at))
    }

    /// The finger lifted: the bar's release where it last was.
    pub fn up(&mut self, id: i32) -> Option<Act> {
        if self.id != Some(id) {
            return None;
        }
        self.id = None;
        Some(Act::Release(self.at))
    }

    /// The compositor took the touch: what it held is let go, and nothing acts.
    pub fn cancel(&mut self) -> Option<Act> {
        self.id.take().map(|_| Act::Cancel)
    }

    /// Whether a finger holds a press: the mouse's press is no button meanwhile.
    pub fn held(&self) -> bool {
        self.id.is_some()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_keyboard_line_says_held_on_keymaps_and_keys() {
        let t = KeyboardTrace {
            on: true,
            keymaps: 2,
            keys: 7,
            last_sym: 0xff1b,
            last_keys: true,
            keys_wait_ms: 41,
        };
        assert_eq!(t.line(true), "keyboard\t1\t1\t2\t7\t0xff1b\t1\t41\n");
        assert_eq!(KeyboardTrace::default().line(false), "keyboard\t0\t0\t0\t0\t0x0\t0\t0\n");
    }

    #[test]
    fn a_tap_is_a_press_and_a_release_where_the_finger_was() {
        let mut f = Finger::default();
        assert_eq!(f.down(3, (10.0, 20.0), false), Some(Act::Press((10.0, 20.0))));
        assert_eq!(f.motion(3, (12.0, 21.0)), Some(Act::Motion((12.0, 21.0))));
        assert_eq!(f.up(3), Some(Act::Release((12.0, 21.0))));
        assert!(!f.held());
    }

    #[test]
    fn a_cancelled_touch_acts_on_nothing() {
        let mut f = Finger::default();
        f.down(1, (5.0, 5.0), false);
        assert_eq!(f.cancel(), Some(Act::Cancel), "what it held is let go");
        assert_eq!(f.up(1), None, "no release after it: no click comes of it");
        assert_eq!(f.cancel(), None, "a cancel with no finger down is nothing");
    }

    #[test]
    fn a_second_finger_while_the_first_is_down_is_ignored() {
        let mut f = Finger::default();
        f.down(1, (5.0, 5.0), false);
        assert_eq!(f.down(2, (50.0, 5.0), false), None);
        assert_eq!(f.motion(2, (60.0, 5.0)), None);
        assert_eq!(f.up(2), None);
        assert_eq!(f.up(1), Some(Act::Release((5.0, 5.0))), "the first finger's own release");
    }

    #[test]
    fn a_touch_during_a_mouse_drag_neither_ends_nor_doubles_it() {
        let mut f = Finger::default();
        assert_eq!(f.down(1, (5.0, 5.0), true), None, "the mouse holds a press: no second press");
        assert_eq!(f.motion(1, (9.0, 9.0)), None);
        assert_eq!(f.up(1), None, "and no release that would end the mouse's drag");
        assert!(!f.held());
    }
}
