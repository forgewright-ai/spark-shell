//! The keyboard surface doubles as the overflow list. Its exclusive zone stays zero.
use super::*;
use bar::{Click, Key, MORE};

#[derive(Default)]
pub(super) struct Menu {
    pub(super) press: Option<(f64, f64)>,
    pub(super) extra: Vec<tray::Row>,
    pub(super) waiting: Option<(String, i32)>,
    pub(super) exported: Option<(String, i32)>,
    pub(super) anchor: String,
    pub(super) selected: String,
    pub(super) first: usize,
    width: i32,
    pub(super) visible: usize,
}

impl Menu {
    pub(super) fn tray(anchor: String) -> Self {
        Self { anchor, ..Self::default() }
    }
}
impl App {
    fn rows<'a>(modules: &'a [Module], layout: &Layout) -> Vec<&'a Module> {
        modules.iter().filter(|m| layout.dropped.contains(&m.name)).collect()
    }

    pub(super) fn open_more(&mut self, oi: usize) {
        let name = self.outs[oi].name.clone();
        if self.keys.as_ref() != Some(&name) {
            self.keys_off();
            self.take_keys(name, Some(MORE.into()));
        }
        self.outs[oi].menu = Some(Menu::default());
        self.dirty = true;
    }

    pub(super) fn draw_more(&mut self, oi: usize) {
        let Some(mut menu) = self.outs[oi].menu.take() else { return };
        let o = &self.outs[oi];
        let Some(l) = o.keyer.as_ref() else {
            self.outs[oi].menu = Some(menu);
            return;
        };
        let apps = !menu.anchor.is_empty();
        let Some(index) = o.layout.find(if apps { &menu.anchor } else { MORE }) else {
            self.draw_keyer(oi);
            return;
        };
        let (sw, sh) = o.catcher.as_ref().and_then(|c| c.usable).unwrap_or((o.width, self.m.height.max(44)));
        let rows = Self::rows(&self.modules, &self.outs[oi].layout);
        let row = self.m.height.max(44);
        let cell = self.m.cell;
        let side = self.cfg.edge.side();
        let w = (cell * 36).min(sw).max(1);
        let n = if apps { menu.extra.len().max(1) } else { rows.len() + 1 };
        let at = if apps {
            menu.extra.iter().position(|r| r.id == menu.selected).unwrap_or_default()
        } else {
            rows.iter()
                .position(|m| m.name == menu.selected)
                .unwrap_or(if menu.selected == "bar" { n - 1 } else { 0 })
        };
        menu.selected = if apps {
            menu.extra.get(at).map(|r| r.id.clone()).unwrap_or_default()
        } else {
            rows.get(at).map_or("bar", |m| &m.name).into()
        };
        menu.width = w;
        let slots = (sh / row).max(1);
        let hint_row = i32::from(slots > 1);
        menu.visible = n.min((slots - hint_row) as usize);
        menu.first = menu.first.min(n - menu.visible).clamp((at + 1).saturating_sub(menu.visible), at);
        let h = (row * (menu.visible as i32 + hint_row)).min(sh);
        let scale = o.scale.max(1);
        let (bw, bh) = (w * scale, h * scale);
        let Ok((buf, data)) = self.pool.create_buffer(bw, bh, bw * 4, wl_shm::Format::Argb8888) else {
            return;
        };
        let Some(c) = Canvas::new(&self.lib, &self.font, data, bw, bh, bw * 4, scale as f64) else {
            return;
        };
        let look = &self.look;
        c.fill(0., 0., w as f64, h as f64, look.ground, 1.);
        let mut hint = "open Enter";
        for i in menu.first..menu.first + menu.visible {
            let y = ((i - menu.first) as i32 * row) as f64;
            let focus = i == at;
            let module = rows.get(i).filter(|_| !apps);
            let label = module.map_or_else(|| "Bar settings".into(), |m| m.title_on(&o.name));
            if focus {
                c.fill(0., y, w as f64, row as f64, look.lit, 1.);
                c.fill(0., y, 2., row as f64, look.accent, 1.);
            }
            if apps {
                if let Some(r) = menu.extra.get(i) {
                    if focus {
                        hint = if r.branch { "menu Enter" } else { "open Enter" };
                    }
                    let inset = if r.id.starts_with("tray-") { row } else { cell };
                    c.text(inset as f64, y, (w - inset - 3 * cell).max(0) as f64, row as f64, &r.label, look.fg, focus, 1.);
                    if r.branch {
                        c.text((w - 3 * cell) as f64, y, (2 * cell) as f64, row as f64, "\u{203a}", look.fg, false, 1.);
                    }
                }
                continue;
            }
            let set = module.is_some_and(|m| m.set);
            let toggle = module.is_some_and(|m| m.toggle && !set);
            let level = module.and_then(|m| m.on(&o.name)).and_then(|(k, v)| self.levels.level(&k).or(v));
            let end = if toggle { "" } else { "\u{203a}" };
            if focus {
                hint = if set {
                    "\u{2190} \u{2192} adjust    open Enter"
                } else if toggle {
                    "toggle Enter"
                } else {
                    "open Enter"
                };
            }
            let value = if let Some(v) = level.filter(|_| set) {
                let full = bar::full_cells(v);
                format!("{}{} {v}% {end}", look.full.repeat(full as usize), look.light.repeat((5 - full) as usize))
            } else {
                end.to_owned()
            };
            let right = if set { 14 } else { 3 } * cell;
            c.text(cell as f64, y, (w - right - cell).max(0) as f64, row as f64, &label, look.fg, focus, 1.);
            c.text((w - right) as f64, y, right as f64, row as f64, &value, look.fg, false, 1.);
        }
        if hint_row != 0 {
            c.text(cell as f64, (h - row) as f64, (w - cell) as f64, row as f64, hint, look.muted, false, 1.);
        }
        drop(c);
        if apps {
            for (i, r) in menu.extra.iter().skip(menu.first).take(menu.visible).enumerate() {
                self.tray.paint_row(&r.id, bar::Rect::new(0, i as i32 * row, w.min(row), row), data, bw, scale);
            }
        }
        if side {
            l.set_anchor(anchor(self.cfg.edge) | Anchor::TOP);
            l.set_margin((o.layout.targets[index].rect.y - h / 2).clamp(0, (sh - h).max(0)), 0, 0, 0);
        } else {
            l.set_anchor(anchor(self.cfg.edge) | Anchor::LEFT);
            l.set_margin(0, 0, 0, (o.layout.targets[index].rect.x - w / 2).clamp(0, sw - w));
        }
        // Keep the list above the transparent outside-click catcher. Sway
        // versions differ in how they pick between surfaces on the same layer.
        l.set_layer(Layer::Overlay);
        l.set_size(w as u32, h as u32);
        let surface = l.wl_surface();
        surface.set_input_region(None);
        surface.set_buffer_scale(scale);
        if buf.attach_to(surface).is_ok() {
            surface.damage_buffer(0, 0, bw, bh);
            l.commit();
        }
        self.outs[oi].menu = Some(menu);
    }

    // A touch arrives as the left button. Wait for release so dragging a row
    // scrolls the list without opening a device or setting a level.
    pub(super) fn menu_release(&mut self, oi: usize, (x, y): (f64, f64)) {
        let o = &mut self.outs[oi];
        let Some(menu) = o.menu.as_mut() else { return };
        let Some((px, py)) = menu.press.take() else { return };
        let row = self.m.height.max(44) as f64;
        let delta = ((py - y) / row).round() as isize;
        if delta == 0 {
            if (x - px).abs() < row / 2. && x >= 0. && x < menu.width as f64 && y >= 0. && (py / row).floor() == (y / row).floor() {
                self.menu_input(oi, Key::Activate, Some((x, y)));
            }
            return;
        }
        let rows = Self::rows(&self.modules, &o.layout);
        let n = if menu.anchor.is_empty() { rows.len() + 1 } else { menu.extra.len() };
        let first = menu.first.saturating_add_signed(delta).min(n.saturating_sub(menu.visible));
        if first != menu.first {
            menu.first = first;
            let at = if delta > 0 { first + menu.visible.saturating_sub(1) } else { first };
            menu.selected = menu
                .extra
                .get(at)
                .map_or_else(|| rows.get(at).map_or("bar", |m| &m.name).into(), |r| r.id.clone());
            self.dirty = true;
        }
    }

    pub(super) fn menu_input(&mut self, oi: usize, key: Key, point: Option<(f64, f64)>) {
        let Some(menu) = &self.outs[oi].menu else { return };
        let rows = Self::rows(&self.modules, &self.outs[oi].layout);
        let apps = !menu.anchor.is_empty();
        let n = if apps { menu.extra.len().max(1) } else { rows.len() + 1 };
        let mut i = if apps {
            menu.extra.iter().position(|r| r.id == menu.selected).unwrap_or(0)
        } else {
            rows.iter().position(|m| m.name == menu.selected).unwrap_or(n - 1)
        };
        let mut button = 1;
        let mut x = 0;
        let width = self.m.cell * 5;
        if let Some((px, py)) = point {
            let k = py as usize / self.m.height.max(44) as usize;
            if k >= menu.visible {
                return;
            }
            i = (menu.first + k).min(n - 1);
            x = px as i32 - (menu.width - self.m.cell * 14);
        }
        match key {
            Key::Up | Key::BackTab => i = (i + n - 1) % n,
            Key::Down | Key::Tab => i = (i + 1) % n,
            Key::Escape => {
                self.outs[oi].menu = None;
                self.draw_keyer(oi);
                self.dirty = true;
                return;
            }
            Key::Left => button = 5,
            Key::Right => button = 4,
            Key::Activate => {}
            _ => return,
        }
        if apps {
            if menu.waiting.is_some() {
                return;
            }
            let Some(r) = menu.extra.get(i).cloned() else { return };
            let m = self.outs[oi].menu.as_mut().unwrap();
            m.selected = r.id.clone();
            self.dirty = true;
            // The icon retains the inline primary and wheel actions. The
            // row and Enter open an exported menu. Up/Down move in the list.
            if r.id.starts_with("tray-") && matches!(key, Key::Left | Key::Right) {
                self.send_tray(notifier::Action::Click(r.id, button, 0, 0));
                return;
            }
            if key == Key::Activate {
                if let Some((px, py)) = point.filter(|(px, _)| *px < self.m.height.max(44) as f64 && self.tray.has_primary(&r.id)) {
                    self.keys_off();
                    self.send_tray(notifier::Action::Click(r.id, 1, px as i32, py as i32));
                    return;
                }
                if let notifier::Action::Menu(id, node) = &r.action {
                    m.waiting = Some((id.clone(), *node));
                } else {
                    self.keys_off();
                }
                self.send_tray(r.action);
            }
            return;
        }
        let m = rows.get(i);
        let name = m.map_or("bar", |m| &m.name).to_owned();
        let set = m.is_some_and(|m| m.set);
        let gauge = set && point.is_some() && (0..width).contains(&x);
        let stay = gauge || button != 1 || m.is_some_and(|m| m.toggle && !set);
        self.outs[oi].menu.as_mut().unwrap().selected = name.clone();
        self.dirty = true;
        if key != Key::Activate && (button == 1 || !set) {
            return;
        }
        let click = Click {
            name,
            instance: if gauge {
                "gauge"
            } else if set {
                "pct"
            } else {
                "name"
            }
            .into(),
            button,
            x,
            y: 0,
            relative_x: x,
            relative_y: 0,
            width,
            height: self.m.height,
            output: self.outs[oi].name.clone(),
        };
        if !stay {
            self.keys_off();
        }
        self.act(Press {
            act: Act::Send(click),
            set: None,
        });
    }
}
