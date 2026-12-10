//! A finger on the pad (#a4-touch): the pad binds touch itself, as the dialog does, so a tap is a click on every
//! sway version and a cancelled touch can be seen. One finger is the left button: down, motion, up; a second finger
//! while the first is down is no button, and a touch while the mouse holds a press neither ends nor doubles it. A
//! cancel (the compositor took the touch) lets go of what it held without acting.

/// What a finger asks of the pad's pointer code.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Act {
    Press((f64, f64)),
    Motion((f64, f64)),
    Release((f64, f64)),
    /// Let go of the press and any drag, acting on nothing.
    Cancel,
}

/// The one finger the pad follows, and where it last was.
#[derive(Debug, Default)]
pub struct Finger {
    id: Option<i32>,
    at: (f64, f64),
}

impl Finger {
    /// A finger down: the pad's press, unless a finger or the mouse already holds one.
    pub fn down(&mut self, id: i32, at: (f64, f64), mouse_held: bool) -> Option<Act> {
        if self.id.is_some() || mouse_held {
            return None;
        }
        self.id = Some(id);
        self.at = at;
        Some(Act::Press(at))
    }

    /// The finger moved: the pad's motion, for the finger it follows alone.
    pub fn motion(&mut self, id: i32, at: (f64, f64)) -> Option<Act> {
        if self.id != Some(id) {
            return None;
        }
        self.at = at;
        Some(Act::Motion(at))
    }

    /// The finger lifted: the pad's release where it last was.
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
    fn losing_touch_during_a_mouse_drag_keeps_the_drag() {
        // the seat loses its touch (a touchscreen unplugged) while the mouse holds a press: no finger is down, so
        // nothing is let go, and the pad acts on no cancel (remove_capability)
        let mut f = Finger::default();
        assert_eq!(f.down(1, (5.0, 5.0), true), None, "the mouse holds a press");
        assert_eq!(f.cancel(), None, "no cancel: the mouse's press and drag stay");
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
