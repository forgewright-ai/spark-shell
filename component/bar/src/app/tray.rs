//! The bar owns allocation, focus, drawing and input. No extra layer for app icons.
use super::*;
use bar::{Rect, Target};
use notifier::{Action, Item, Update};

#[derive(Default)]
pub(super) struct Tray {
    link: Option<notifier::Link>,
    items: Vec<Item>,
    pending: Option<Vec<Item>>,
    settled: bool,
    compact: Option<(String, Edge, i32, i32, i32)>,
}
#[derive(Clone)]
pub(super) struct Row {
    pub id: String,
    pub label: String,
    pub branch: bool,
    pub action: Action,
}
impl App {
    pub fn start_tray(&mut self) {
        if std::env::var("BAR_SNI").as_deref() != Ok("1") {
            return;
        }
        let (tx, rx) = calloop::channel::channel();
        self.tray.link = notifier::connect(tx);
        if self
            .handle
            .insert_source(rx, |ev, _, app: &mut App| match ev {
                calloop::channel::Event::Msg(Update::Items(items)) => {
                    let start = app.tray.pending.replace(items).is_none();
                    if start {
                        let _ = app.handle.insert_source(Timer::from_duration(Duration::from_millis(75)), |_, _, app| {
                            app.tray.settled = true;
                            TimeoutAction::Drop
                        });
                    }
                }
                calloop::channel::Event::Msg(Update::Revised(key)) => {
                    let reload = app.outs.iter_mut().filter_map(|o| o.menu.as_mut()).find_map(|menu| {
                        let (id, node) = menu.exported.as_ref()?;
                        if *id != key || menu.waiting.is_some() {
                            return None;
                        }
                        menu.press = None;
                        menu.waiting = Some((key.clone(), *node));
                        Some(Action::Reload(key.clone(), *node))
                    });
                    if let Some(action) = reload {
                        app.send_tray(action);
                    }
                }
                calloop::channel::Event::Msg(Update::Choices(key, node, choices)) => {
                    let rows = choices
                        .into_iter()
                        .map(|m| Row {
                            id: m.id.to_string(),
                            label: m.label,
                            branch: m.branch,
                            action: if m.branch {
                                Action::Menu(key.clone(), m.id)
                            } else {
                                Action::Event(key.clone(), m.id)
                            },
                        })
                        .collect::<Vec<_>>();
                    if let Some(oi) = app.outs.iter().position(|o| {
                        o.menu
                            .as_ref()
                            .is_some_and(|m| m.waiting.as_ref().is_some_and(|(id, n)| id == &key && *n == node))
                    }) {
                        if rows.is_empty() {
                            app.keys_off();
                            app.send_tray(Action::Click(key, 3, 0, 0));
                        } else if let Some(m) = app.outs[oi].menu.as_mut() {
                            let retain = m.exported.as_ref().is_some_and(|(id, n)| *id == key && *n == node);
                            m.exported = Some((key, node));
                            m.extra = rows;
                            m.waiting = None;
                            if !retain {
                                m.first = 0;
                                m.selected.clear();
                            }
                            app.dirty = true;
                        }
                    }
                }
                calloop::channel::Event::Closed => {
                    std::process::exit(75);
                }
            })
            .is_err()
        {
            std::process::exit(75);
        }
    }
    // Apply one coalesced snapshot on the next input or bus dispatch after
    // release. An open menu freezes layout unless its source has gone away.
    pub fn finish_tray_update(&mut self) {
        if !self.tray.settled || self.finger.held() || self.pointer.as_ref().is_some_and(|p| p.held.is_some() || p.part.is_some()) {
            return;
        }
        let Some(items) = &self.tray.pending else { return };
        if let Some(menu) = self.outs.iter().find_map(|o| o.menu.as_ref()) {
            let source = menu.waiting.as_ref().map(|(id, _)| id).or_else(|| menu.exported.as_ref().map(|(id, _)| id));
            if source.map_or(!items.is_empty() || menu.anchor.is_empty(), |id| items.iter().any(|item| &item.id == id)) {
                return;
            }
            self.keys_off();
        }
        self.tray.settled = false;
        if let Some(items) = self.tray.pending.take() {
            self.tray.items = items;
            self.relayout();
        }
    }
    pub(super) fn send_tray(&mut self, action: Action) {
        if !self.tray.link.as_mut().is_some_and(|link| link.send(action)) {
            self.keys_off();
        }
    }
    pub(super) fn tray_click(&mut self, click: bar::Click) {
        let Some(oi) = self.outs.iter().position(|o| o.name == click.output) else {
            return;
        };
        let id = click.name;
        let popup = |app: &mut Self| {
            if app.keys.as_ref() != Some(&click.output) {
                app.keys_off();
                app.take_keys(click.output.clone(), Some(id.clone()));
            }
            app.outs[oi].menu = Some(more::Menu::tray(id.clone()));
            app.dirty = true;
        };
        if id == "tray" {
            popup(self);
            self.outs[oi].menu.as_mut().unwrap().extra = self
                .tray
                .items
                .iter()
                .map(|it| Row {
                    id: it.id.clone(),
                    label: it.title.clone(),
                    branch: it.menu.is_some(),
                    action: if it.menu.is_some() {
                        Action::Menu(it.id.clone(), 0)
                    } else {
                        Action::Click(it.id.clone(), 1, click.x, click.y)
                    },
                })
                .collect();
        } else if let Some(it) = self.tray.items.iter().find(|i| i.id == id) {
            if it.menu.is_some() && (click.button == 3 || click.button == 1 && it.only) {
                popup(self);
                self.outs[oi].menu.as_mut().unwrap().waiting = Some((id.clone(), 0));
                self.send_tray(Action::Menu(id, 0));
            } else {
                self.keys_off();
                self.send_tray(Action::Click(id, click.button, click.x, click.y));
            }
        }
    }
}
impl Tray {
    pub fn arrange(&mut self, scene: &Scene, prefs: &Prefs, m: &Metrics, eligible: bool) -> Layout {
        let base = bar::layout(scene, prefs, m);
        if !eligible || self.items.is_empty() || scene.status != Status::Ok {
            return base;
        }
        let axis = scene.width;
        let slot = m.height.max(44);
        let key = (scene.output.to_owned(), scene.edge, axis, m.height, m.cell);
        let mut compact = self.compact.as_ref() == Some(&key);
        let trial = |count: usize| {
            let room = axis.saturating_sub((count as i32).saturating_mul(slot));
            let gap = if scene.edge.side() { m.cell.min((room - 5 * slot).max(0)) } else { m.cell };
            let left = room.saturating_sub(gap);
            if left < slot * 3 {
                return None;
            }
            let reduced = Scene { width: left, ..*scene };
            let mut l = bar::beside_tray(&reduced, prefs, m);
            if scene.edge.side() {
                l.height = axis
            } else {
                l.width = axis
            }
            Some(l)
        };
        let fits = |l: &Layout| {
            base.targets.iter().all(|t| {
                matches!(t.what, bar::What::Gauge { .. } | bar::What::Number { .. })
                    || t.id.ends_with(".text") && base.find(&t.id.replace(".text", ".name")).is_some()
                    || l.find(&t.id).is_some()
            })
        };
        if !compact && self.compact.is_some() && !trial(self.items.len() + 2).as_ref().is_some_and(fits) {
            compact = true
        }
        let inline = if compact { None } else { trial(self.items.len()).filter(fits) };
        let mut l = if let Some(l) = inline {
            self.compact = None;
            l
        } else {
            self.compact = Some(key);
            compact = true;
            let Some(l) = trial(1) else { return base };
            l
        };
        let count = if compact { 1 } else { self.items.len() };
        for (idx, it) in self.items.iter().take(count).enumerate() {
            let start = axis - (count - idx) as i32 * slot;
            let rect = if scene.edge.side() {
                Rect::new(0, start, l.width, slot)
            } else {
                Rect::new(start, 0, slot, l.height)
            };
            let (id, label, mark) = if compact {
                ("tray", "Tray", "\u{25a6}")
            } else {
                (it.id.as_str(), it.title.as_str(), if it.icon.is_some() { "" } else { "\u{25c7}" })
            };
            l.targets.push(Target::tray(id, label, mark, rect));
        }
        l
    }
    pub fn paint(&self, l: &Layout, data: &mut [u8], stride: i32, scale: i32) {
        for it in &self.items {
            let Some(t) = l.find(&it.id).map(|i| &l.targets[i]) else { continue };
            let Some(im) = &it.icon else { continue };
            Self::paint_icon(im, t.rect, data, stride, scale);
        }
    }
    pub(super) fn has_primary(&self, id: &str) -> bool {
        self.items.iter().any(|it| it.id == id && !it.only)
    }
    pub(super) fn paint_row(&self, id: &str, r: Rect, data: &mut [u8], stride: i32, scale: i32) {
        if let Some(im) = self.items.iter().find(|it| it.id == id).and_then(|it| it.icon.as_ref()) {
            Self::paint_icon(im, r, data, stride, scale);
        }
    }
    fn paint_icon(im: &notifier::Image, r: Rect, data: &mut [u8], stride: i32, scale: i32) {
        if r.w <= 0 || r.h <= 0 || r.right() > stride {
            return;
        }
        let side = r.w.min(r.h) * 2 * scale / 3;
        let x0 = (r.x * scale + (r.w * scale - side) / 2) as usize;
        let y0 = (r.y * scale + (r.h * scale - side) / 2) as usize;
        let side = side as usize;
        for y in 0..side {
            for x in 0..side {
                let j = ((y0 + y) * stride as usize + x0 + x) * 4;
                let p = (y * im.h / side * im.w + x * im.w / side) * 4;
                let alpha = im.data[p] as u32;
                if let Some(dst) = data.get_mut(j..j + 4) {
                    for (i, channel) in dst.iter_mut().take(3).enumerate() {
                        *channel = ((im.data[p + 3 - i] as u32 * alpha + *channel as u32 * (255 - alpha)) / 255) as u8;
                    }
                    dst[3] = (alpha + dst[3] as u32 * (255 - alpha) / 255) as u8;
                }
            }
        }
    }
}
