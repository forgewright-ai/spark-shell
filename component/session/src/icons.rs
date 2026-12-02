//! The session's signs, of the bar's family, each drawn in a box of 16: written by component/bar/icons.py (SESSION) from its drawings, never by
//! hand. A shape is a path, filled or stroked with flat ends and sharp corners; its ink is the part's tone,
//! the tone faint (a wifi band the signal does not reach), or none: a hole cut in what is under it.

/// The side of the box the icons are drawn in.
pub const BOX: f64 = 16.0;
/// How far a stroke's corner may reach before it is cut flat, in widths.
pub const MITER: f64 = 6.0;

/// A step of a path: move, line, curve, close.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Seg {
    M(f64, f64),
    L(f64, f64),
    C(f64, f64, f64, f64, f64, f64),
    Z,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Ink {
    On,
    Faint,
    Off,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Shape {
    pub ink: Ink,
    /// How wide the path is stroked; 0 for a filled one.
    pub stroke: f64,
    pub path: &'static [Seg],
}

/// Every drawing's name: an icon, or an icon and its form.
pub const NAMES: [&str; 4] = ["lock", "finger", "token", "card"];

/// A drawing by its name; none for a name the session does not know.
pub fn shapes(name: &str) -> Option<&'static [Shape]> {
    Some(match name {
        "lock" => LOCK,
        "finger" => FINGER,
        "token" => TOKEN,
        "card" => CARD,
        _ => return None,
    })
}

#[rustfmt::skip]
const LOCK: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.8, path: &[Seg::M(5.0, 7.4), Seg::L(5.0, 5.0), Seg::C(5.0, 3.343, 6.343, 2.0, 8.0, 2.0), Seg::C(9.657, 2.0, 11.0, 3.343, 11.0, 5.0), Seg::L(11.0, 7.4)] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.6, 7.0), Seg::L(11.4, 7.0), Seg::C(12.284, 7.0, 13.0, 7.716, 13.0, 8.6), Seg::L(13.0, 12.8), Seg::C(13.0, 13.684, 12.284, 14.4, 11.4, 14.4), Seg::L(4.6, 14.4), Seg::C(3.716, 14.4, 3.0, 13.684, 3.0, 12.8), Seg::L(3.0, 8.6), Seg::C(3.0, 7.716, 3.716, 7.0, 4.6, 7.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 9.3), Seg::L(9.4, 10.7), Seg::L(8.0, 12.1), Seg::L(6.6, 10.7), Seg::Z] },
];

#[rustfmt::skip]
const FINGER: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.6, path: &[Seg::M(2.6, 13.4), Seg::L(2.6, 8.2), Seg::C(2.6, 5.218, 5.018, 2.8, 8.0, 2.8), Seg::C(10.982, 2.8, 13.4, 5.218, 13.4, 8.2), Seg::L(13.4, 11.2)] },
    Shape { ink: Ink::On, stroke: 1.6, path: &[Seg::M(5.4, 15.2), Seg::L(5.4, 8.4), Seg::C(5.4, 6.964, 6.564, 5.8, 8.0, 5.8), Seg::C(9.436, 5.8, 10.6, 6.964, 10.6, 8.4), Seg::L(10.6, 14.2)] },
    Shape { ink: Ink::On, stroke: 1.6, path: &[Seg::M(8.0, 8.2), Seg::L(8.0, 15.4)] },
    Shape { ink: Ink::On, stroke: 1.6, path: &[Seg::M(4.2, 2.6), Seg::C(6.551, 1.242, 9.449, 1.242, 11.8, 2.6)] },
];

#[rustfmt::skip]
const TOKEN: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(5.6, 0.8), Seg::L(10.4, 0.8), Seg::C(11.284, 0.8, 12.0, 1.516, 12.0, 2.4), Seg::L(12.0, 9.0), Seg::C(12.0, 9.884, 11.284, 10.6, 10.4, 10.6), Seg::L(5.6, 10.6), Seg::C(4.716, 10.6, 4.0, 9.884, 4.0, 9.0), Seg::L(4.0, 2.4), Seg::C(4.0, 1.516, 4.716, 0.8, 5.6, 0.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 3.8), Seg::L(9.9, 5.7), Seg::L(8.0, 7.6), Seg::L(6.1, 5.7), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(5.4, 10.6), Seg::L(10.6, 10.6), Seg::L(10.6, 15.2), Seg::L(5.4, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(6.4, 12.2), Seg::L(7.6, 12.2), Seg::L(7.6, 13.6), Seg::L(6.4, 13.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.4, 12.2), Seg::L(9.6, 12.2), Seg::L(9.6, 13.6), Seg::L(8.4, 13.6), Seg::Z] },
];

#[rustfmt::skip]
const CARD: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 2.8), Seg::L(13.6, 2.8), Seg::C(14.484, 2.8, 15.2, 3.516, 15.2, 4.4), Seg::L(15.2, 11.6), Seg::C(15.2, 12.484, 14.484, 13.2, 13.6, 13.2), Seg::L(2.4, 13.2), Seg::C(1.516, 13.2, 0.8, 12.484, 0.8, 11.6), Seg::L(0.8, 4.4), Seg::C(0.8, 3.516, 1.516, 2.8, 2.4, 2.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(3.4, 5.2), Seg::L(7.2, 5.2), Seg::C(7.531, 5.2, 7.8, 5.469, 7.8, 5.8), Seg::L(7.8, 9.0), Seg::C(7.8, 9.331, 7.531, 9.6, 7.2, 9.6), Seg::L(3.4, 9.6), Seg::C(3.069, 9.6, 2.8, 9.331, 2.8, 9.0), Seg::L(2.8, 5.8), Seg::C(2.8, 5.469, 3.069, 5.2, 3.4, 5.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.8, 7.0), Seg::L(7.8, 7.0), Seg::L(7.8, 7.9), Seg::L(2.8, 7.9), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.9, 5.2), Seg::L(5.8, 5.2), Seg::L(5.8, 9.6), Seg::L(4.9, 9.6), Seg::Z] },
];

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_name_has_its_drawing() {
        for name in NAMES {
            let drawn = shapes(name).unwrap_or_else(|| panic!("{name} has no drawing"));
            assert!(!drawn.is_empty(), "{name} is empty");
            for s in drawn {
                assert!(matches!(s.path.first(), Some(Seg::M(..))), "{name}: a path begins with a move");
                assert!(s.stroke >= 0.0 && s.stroke < 4.0, "{name}: a stroke of {}", s.stroke);
                for seg in s.path {
                    let at = match *seg {
                        Seg::M(x, y) | Seg::L(x, y) | Seg::C(.., x, y) => (x, y),
                        Seg::Z => (0.0, 0.0),
                    };
                    let near = |v: f64| v > -1.0 && v < BOX + 1.0;
                    assert!(near(at.0) && near(at.1), "{name}: {at:?} is off the box");
                }
            }
        }
        assert_eq!(shapes("no such icon"), None);
        assert_eq!(shapes(""), None);
    }
}
