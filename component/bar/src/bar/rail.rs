//! Upright rail. Use the strip's pieces, part actions, overflow order and painter.
use super::*;

impl Metrics {
    pub fn thickness(&self, edge: Edge) -> i32 {
        if edge.side() {
            (6 * self.cell).max(self.height).max(44)
        } else {
            self.height
        }
    }
}

pub(super) fn arrange(mut l: Layout, scene: &Scene, prefs: &Prefs, m: &Metrics, mut pieces: Vec<Piece>) -> Layout {
    let (w, h) = (m.thickness(scene.edge), scene.width);
    let row = m.height.max(44);
    // Leave the five essential rows intact on a minimum-height rail.
    let gap = m.cell.min((h - 5 * row).max(0) / 3);
    l.width = w;
    l.height = h;
    let want_pad = scene.modules.iter().any(|p| p.name == PAD_ROOM);
    let warnings = |p: &Piece| matches!((p.m.name.as_str(), p.m.state), ("microphone", State::Records) | ("battery", State::Wrong));
    let essential = (2 + pieces.iter().filter(|p| warnings(p)).count() as i32) * (row + gap);
    let pad = if want_pad && h >= essential + 4 * row { 2 * row } else { 0 };
    let reserve = pad + essential;
    if l.targets.len() as i32 * row + reserve > h {
        l.targets.retain(|t| t.kind == Kind::Menu || t.visible);
    }
    for (i, t) in l.targets.iter_mut().enumerate() {
        t.rect = Rect::new(0, i as i32 * row, w, row);
        if let What::Menu { rect, .. } = &mut t.what {
            rect.x = (w - rect.w) / 2;
            rect.y = (row - rect.h) / 2;
        }
    }
    let start = l.targets.len() as i32 * row;
    let room = h - start - pad;
    let size = |ps: &[Piece], more: bool| {
        let mut last = None;
        let mut length = if more { row + gap } else { 0 };
        for p in ps {
            if last != Some(&p.m.group) || p.m.group != TIME {
                length += gap;
            }
            last = Some(&p.m.group);
            let count = i32::from(p.icon || !p.sign.is_empty()) + i32::from(p.gauge) + i32::from(p.number) + i32::from(p.text > 0);
            length += row * count;
        }
        length
    };
    for p in &mut pieces {
        p.text = p.text.min(w / m.cell);
    }
    for step in 0..4 {
        if size(&pieces, false) <= room {
            break;
        }
        for p in &mut pieces {
            let part = match step {
                0 if p.m.name == ELASTIC && p.text > 0 => {
                    p.text = 0;
                    "text"
                }
                1 if p.gauge => {
                    p.gauge = false;
                    "gauge"
                }
                2 if p.number => {
                    p.number = false;
                    "pct"
                }
                3 if (p.icon || !p.sign.is_empty()) && p.text > 0 => {
                    p.text = 0;
                    "text"
                }
                _ => continue,
            };
            l.dropped.push(format!("{}.{part}", p.m.name));
        }
    }
    let mut order = drop_order(&pieces, &prefs.overflow);
    order.extend(pieces.iter().rev().filter(|p| !warnings(p)).map(|p| p.m.name.clone()));
    let mut more = false;
    for name in order {
        if size(&pieces, more) <= room {
            break;
        }
        if let Some(i) = pieces.iter().position(|p| p.m.name == name) {
            pieces.remove(i);
            l.dropped.push(name);
            more = true;
        }
    }
    let mut y = h - size(&pieces, more);
    l.apps = Rect::new(0, start, w, (y - start).max(0));
    let mut last = None;
    for i in 0..=pieces.len() {
        if more && pieces.get(i).is_none_or(|p| p.m.group == TIME) {
            y += gap;
            l.targets.push(Target::new(
                MORE.into(),
                Rect::new(0, y, w, row),
                Kind::Open,
                "More".into(),
                Tone::Text,
                What::Text {
                    glyphs: vec![ELLIPSIS.into()],
                    bold: false,
                },
                To::Shell {
                    name: MORE.into(),
                    instance: String::new(),
                },
            ));
            y += row;
            more = false;
        }
        let Some(p) = pieces.get(i) else { break };
        if last != Some(&p.m.group) {
            l.grips.push(Grip {
                group: p.m.group.clone(),
                modules: pieces.iter().filter(|q| q.m.group == p.m.group).map(|q| q.m.name.clone()).collect(),
                rect: Rect::new(0, y, w, gap),
                line: Rect::new(0, y + gap / 2, w, 1),
                movable: p.m.group != TIME,
            });
            y += gap;
        } else if p.m.group != TIME {
            l.module_grips.push(Grip {
                group: p.m.group.clone(),
                modules: vec![p.m.name.clone()],
                rect: Rect::new(0, y, w, gap),
                line: Rect::new(0, y + gap / 2, w, 1),
                movable: true,
            });
            y += gap;
        }
        last = Some(&p.m.group);
        let at = l.targets.len();
        parts(&mut l, scene, p, 0);
        for t in &mut l.targets[at..] {
            if let What::Number { x, .. } = &mut t.what {
                *x = (w - t.rect.w) / 2
            }
            t.rect = Rect::new(0, y, w, row);
            y += row;
        }
    }
    l
}
