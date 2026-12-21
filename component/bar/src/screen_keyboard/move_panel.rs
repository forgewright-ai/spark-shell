//! The surface stays still until release, so touch and pointer coordinates always
//! have the same origin. Only the preview follows the grab.
use super::{line_box, Cap, Sizing, STRIP};
use spark_keyboard::standard::GAP;
use spark_theme::placement::{drag_edge, position, snap_along, Edge, Place, Rect, DRAG_START, SNAP, UNSNAP};

#[derive(Default, Clone, Copy)]
pub struct Screen {
    pub area: Rect,
    pub sizing: Sizing,
}

impl Screen {
    /// A floating keyboard leaves room on either side even on narrow screens.
    pub fn layout(self, place: Place) -> (Rect, Sizing) {
        let mut sizing = self.sizing;
        let a = self.area;
        if place == Place::default() {
            let h = sizing.height() as i32;
            return (Rect::new(a.x, a.y + a.h - h, a.w, h), sizing);
        }
        let units = sizing.layout.units();
        sizing.pitch = sizing.pitch.min(((f64::from(a.w) * 0.86 - 2.0 * GAP) / units).floor().max(1.0));
        sizing.row = sizing.row.min(sizing.pitch);
        let w = (units * sizing.pitch + 2.0 * GAP) as i32;
        let h = sizing.height() as i32;
        let (x, y) = position(place, w, h, a.w, a.h, 0);
        (Rect::new(a.x + x, a.y + y, w, h), sizing)
    }

    pub fn restore(self, place: Place) -> Place {
        let (r, _) = self.layout(place);
        let a = self.area;
        match place {
            Place::Bar => Place::default(),
            Place::Free(x, y) if (x, y) != (r.x - a.x, r.y - a.y) => Place::default(),
            Place::Dock(edge, spark_theme::placement::Along::At(at)) if !(0..=if edge.side() { a.h } else { a.w }).contains(&at) => Place::default(),
            _ => place,
        }
    }

    pub fn toggle(self, place: Place) -> Place {
        if place != Place::default() {
            return Place::default();
        }
        let (r, _) = self.layout(Place::Free(0, 0));
        Place::Free((self.area.w - r.w) / 2, (self.area.h - r.h) / 2)
    }
}

pub struct Controls {
    pub grip: Rect,
    pub toggle: Rect,
    pub title: Rect,
}

impl Controls {
    pub fn new(caps: &[Cap]) -> Self {
        let (x, width) = line_box(caps);
        let (x, w, h) = (x as i32, width as i32, STRIP as i32);
        let grip = Rect::new(x, 0, (w / 3).min(142), h);
        let action = (w / 3).min(142);
        let toggle = Rect::new(x + w - action, 0, action, h);
        let title = Rect::new(x + grip.w + 6, 0, (w - grip.w - toggle.w - 12).max(0), h);
        Self { grip, toggle, title }
    }
}

pub struct Drag {
    origin: (f64, f64),
    from: (f64, f64),
    offset: f64,
    held: Option<Edge>,
    pub preview: Option<Place>,
}

impl Drag {
    pub fn start(screen: Screen, place: Place, caps: &[Cap], at: (f64, f64)) -> Option<Self> {
        if !Controls::new(caps).grip.has(at.0, at.1) {
            return None;
        }
        let (r, _) = screen.layout(place);
        Some(Self {
            origin: ((r.x - screen.area.x) as f64, (r.y - screen.area.y) as f64),
            from: at,
            offset: at.0 - Controls::new(caps).grip.x as f64 + GAP,
            held: None,
            preview: None,
        })
    }

    pub fn motion(&mut self, screen: Screen, at: (f64, f64)) {
        if self.preview.is_none() && (at.0 - self.from.0).hypot(at.1 - self.from.1) < DRAG_START {
            return;
        }
        let a = screen.area;
        let pos = (self.origin.0 + at.0, self.origin.1 + at.1);
        self.held = drag_edge(self.held, pos, a.w, a.h, SNAP, UNSNAP);
        let (size, _) = screen.layout(Place::Free(0, 0));
        // Retain the point on the handle, including when leaving the full-width dock.
        let x = ((pos.0 - self.offset).round() as i32).clamp(0, (a.w - size.w).max(0));
        let y = ((pos.1 - self.from.1).round() as i32).clamp(0, (a.h - size.h).max(0));
        let r = Rect::new(x, y, size.w, size.h);
        self.preview = Some(match self.held {
            None => Place::Free(x, y),
            Some(edge) => Place::Dock(edge, snap_along(edge, r, a.w, a.h, 0, SNAP)),
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use spark_keyboard::standard::{Keys, Layout, MM_PER_PX_AT_96_DPI};

    fn screen(w: i32, h: i32) -> Screen {
        Screen {
            area: Rect::new(0, 36, w, h - 36),
            sizing: Sizing::new(w as f64, h as f64, MM_PER_PX_AT_96_DPI),
        }
    }

    #[test]
    fn only_the_grip_starts_a_drag_and_the_preview_holds_the_edge_until_unsnap() {
        let s = screen(1920, 1080);
        let dock = Place::default();
        let (rect, sizing) = s.layout(dock);
        let caps = Keys::default().caps(sizing, rect.w as f64);
        let controls = Controls::new(&caps);
        for cap in &caps {
            assert!(Drag::start(s, dock, &caps, (cap.x + 1.0, cap.y + 1.0)).is_none());
        }
        for r in [controls.title, controls.toggle] {
            assert!(Drag::start(s, dock, &caps, (r.x as f64 + 2.0, 2.0)).is_none());
        }
        let x = controls.grip.x as f64 + 10.0;
        let mut drag = Drag::start(s, dock, &caps, (x, 12.0)).unwrap();
        drag.motion(s, (x + 3.0, 12.0));
        assert_eq!(drag.preview, None);
        drag.motion(s, (x, -150.0));
        assert!(matches!(drag.preview, Some(Place::Free(..))));
        for near in [10.0, 74.0] {
            drag.motion(s, (near, -150.0));
            assert_eq!(drag.preview.unwrap().edge(), Some(Edge::Left));
        }
        drag.motion(s, (120.0, -150.0));
        assert_eq!(drag.preview.unwrap().edge(), None);
    }

    #[test]
    fn reopening_and_turning_keep_only_places_that_fit() {
        let wide = screen(1920, 1080);
        let tall = screen(1080, 1920);
        let floated = wide.toggle(Place::default());
        assert_eq!(wide.restore(Place::parse(&floated.words()).unwrap()), floated);
        assert_eq!(wide.toggle(floated), Place::default());
        assert_eq!(tall.restore(floated), Place::default());
        let safe = Place::Free(12, 40);
        assert_eq!(tall.restore(safe), safe);
        assert_eq!(tall.layout(safe).1.layout, Layout::Sixty);
        assert_eq!(tall.restore(Place::Bar), Place::default());
        for (w, h) in [(800, 480), (1280, 720), (960, 1600), (1920, 1080), (1200, 1920), (2560, 1600)] {
            let s = screen(w, h);
            for place in [
                Place::default(),
                s.toggle(Place::default()),
                Place::Dock(Edge::Right, spark_theme::placement::Along::End),
            ] {
                let (r, size) = s.layout(place);
                assert!(r.h * 100 <= h * 33 && r.y >= s.area.y && r.y + r.h <= h);
                assert!(r.x >= 0 && r.x + r.w <= w);
                for cap in Keys::default().caps(size, r.w as f64) {
                    assert!(cap.x >= 0.0 && cap.x + cap.w <= r.w as f64 && cap.y + cap.h <= r.h as f64);
                }
            }
        }
    }
}
