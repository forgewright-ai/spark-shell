//! The key row as its builders make it (#a6-home-redesign, line 017): words, the keys they name as actions, and the
//! air between two groups. A key is an action from the start, never a key's name read back from the row's words.
use crate::app::HintKey;
use crate::display::screens::Side;

/// One part of the key row.
#[derive(Clone, Debug, PartialEq)]
pub enum Part {
    /// What a key does, or a sentence.
    Words(String),
    /// The keys that do it.
    Keys(Vec<HintKey>),
    /// The air between two groups.
    Gap,
}

/// Words and the keys after them, as every group of the row has them.
pub fn pair(words: &str, keys: &[HintKey]) -> Vec<Part> {
    vec![Part::Words(format!("{words} ")), Part::Keys(keys.to_vec())]
}

impl Part {
    /// Whether the part names `key`.
    pub fn names(&self, key: HintKey) -> bool {
        matches!(self, Part::Keys(k) if k.contains(&key))
    }

    /// The part as the row says it at the keys' defaults: its words, and whether they name keys.
    pub fn said(&self) -> (String, bool) {
        match self {
            Part::Words(w) => (w.clone(), false),
            Part::Keys(k) => (k.iter().map(|k| name(*k)).collect::<Vec<_>>().join(" "), true),
            Part::Gap => ("   ".to_string(), false),
        }
    }
}

/// One group of the key row as it is drawn: each part's words, whether they name a key, and the actions a click does.
pub type Group = Vec<(String, bool, Vec<HintKey>)>;

/// The four places of the key row (line 096), in their order: what Esc does, what Enter does, the arrows or the one
/// key of the moment, and actions.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Slot {
    Esc,
    Enter,
    Third,
    Actions,
}

/// What one place says: its word, its key's words, the actions a click does (the two arrows split the place between
/// them), and whether the lit row takes it.
#[derive(Clone, Debug, PartialEq)]
pub struct Place {
    pub word: String,
    pub key: String,
    pub actions: Vec<HintKey>,
    pub live: bool,
}

/// The key row in its four places. A key the lit row does not take keeps its place, dimmed (line 097). The keys no
/// place holds belong in Actions or share the strip as contextual shortcuts. A sentence said among the keys is
/// the path line's status (line 101).
#[derive(Clone, Debug, PartialEq)]
pub struct Places {
    pub esc: Place,
    pub enter: Place,
    pub third: Place,
    pub actions: Place,
    pub more: Vec<Group>,
    pub status: Option<String>,
}

impl Slot {
    /// The place a group of keys stands in, by the keys it names; none for a key no place holds.
    fn of(group: &Group) -> Option<Slot> {
        let names = |k: HintKey| group.iter().any(|(_, _, a)| a.contains(&k));
        let arrows = [HintKey::Left, HintKey::Right, HintKey::Up, HintKey::Down, HintKey::Tab];
        let moves = group.iter().any(|(_, _, a)| a.iter().any(|k| matches!(k, HintKey::Place(_))));
        if names(HintKey::Escape) {
            Some(Slot::Esc)
        } else if names(HintKey::Enter) {
            Some(Slot::Enter)
        } else if names(HintKey::Actions) {
            Some(Slot::Actions)
        } else if arrows.into_iter().any(names) || [HintKey::Char(' '), HintKey::Select].into_iter().any(names) || moves {
            // the one key of the moment (a plan's skip one, files' select), or a move with Ctrl and the arrows: the
            // third place where no change holds it (line 100)
            Some(Slot::Third)
        } else {
            None
        }
    }
}

/// Enter's word as every place says it (line 099), the key row and the actions column alike: "explore", "details" and
/// "view" go for "open" (F3's viewer keeps "view"), and "use" for "choose", one of a list.
pub fn enter_said(word: &str) -> String {
    let said = |w: &str| spark_theme::lang::trc("hint", w);
    let lower = word.trim().to_lowercase();
    let is = |w: &str| lower == w || lower == said(w);
    if is("explore") || is("details") || is("view") {
        said("open")
    } else if is("use") {
        said("choose")
    } else {
        lower
    }
}

impl Place {
    fn from_group(group: &Group) -> Self {
        let word = group
            .iter()
            .filter(|(_, key, _)| !key)
            .map(|(t, ..)| t.trim().to_lowercase())
            .collect::<Vec<_>>()
            .join(" ");

        let key = group.iter().filter(|(_, key, _)| *key).map(|(t, ..)| t.as_str()).collect::<Vec<_>>().join(" ");
        let actions = group.iter().flat_map(|(_, _, a)| a.iter().copied()).collect();
        Place {
            word,
            key,
            actions,
            live: true,
        }
    }
}

impl Places {
    /// Without a file to open or select, leave space for the way to start a note.
    pub(crate) fn empty_notes(&self) -> bool {
        self.enter.key.is_empty() && self.third.key.is_empty() && self.more.iter().flatten().any(|(_, _, keys)| keys == &[HintKey::New])
    }

    /// One strip in both renderers. Context shortcuts share the space before Actions.
    /// Prefer live bindings to placeholders, never split a key or add height on focus.
    /// Each place comes with whether it is the row's own (Esc, Enter, Actions). `width(place, word)` measures a place
    /// with its word or its chip alone. Every chip on the strip has its word: a shortcut joins only in the room left
    /// once the four places (Esc, Enter, the third, Actions) have theirs, dimmed or not. Without shortcuts, a place
    /// that still does not fit gives up its word, and only the row's own keep their chip then (#393).
    pub(crate) fn footer(self, status: bool, budget: f64, width: impl Fn(&Place, bool) -> f64) -> Vec<(Place, bool)> {
        let mut shortcuts: Vec<Place> = if status {
            vec![]
        } else {
            self.more
                .iter()
                .filter(|g| !crate::ui::is_undo(g))
                .map(Place::from_group)
                .filter(|p| !p.key.is_empty())
                .collect()
        };
        let strip = |shortcuts: Vec<Place>| {
            let mut row = vec![(self.esc.clone(), true), (self.enter.clone(), true)];
            if !status {
                row.push((self.third.clone(), false));
                row.extend(shortcuts.into_iter().map(|p| (p, false)));
                row.push((self.actions.clone(), true));
            }
            row.retain(|(p, _)| !p.key.is_empty());
            row
        };
        while !shortcuts.is_empty() {
            let row = strip(shortcuts.clone());
            if row.iter().map(|(p, _)| width(p, true)).sum::<f64>() <= budget {
                return row;
            }
            // a dimmed shortcut goes first, then the last
            let spare = shortcuts.iter().rposition(|p| !p.live).unwrap_or(shortcuts.len() - 1);
            shortcuts.remove(spare);
        }
        let mut row = strip(vec![]);
        // no shortcut: a dimmed placeholder of the row's own gives its word first, then the third goes, then the row's own words
        let over = |row: &[(Place, bool)], words: bool| row.iter().map(|(p, own)| width(p, !own || (words && p.live))).sum::<f64>() > budget;
        while over(&row, true) {
            let Some(spare) = row.iter().rposition(|(_, own)| !own) else {
                break;
            };
            row.remove(spare);
        }
        while !row.is_empty() && over(&row, false) {
            let spare = row.iter().rposition(|(p, _)| !p.live);
            row.remove(spare.unwrap_or(row.len() - 1));
        }
        row
    }

    /// The places from the row's groups. `label` names a key as a person's keys give it; `takes` says whether the lit
    /// row takes a place's key; `enter` is Enter's word for the lit row where no group names one.
    pub fn of(groups: Vec<Group>, label: impl Fn(HintKey) -> String, takes: impl Fn(Slot) -> bool, enter: Option<String>) -> Places {
        let said = |w: &str| spark_theme::lang::trc("hint", w);
        let empty = |word: &str, keys: &[HintKey]| Place {
            word: if word.is_empty() { String::new() } else { said(word) },
            key: keys.iter().map(|k| label(*k)).collect::<Vec<_>>().join(" "),
            actions: vec![],
            live: false,
        };
        let mut places = Places {
            esc: empty("back", &[HintKey::Escape]),
            enter: empty("", &[HintKey::Enter]),
            third: empty("change", &[HintKey::Left, HintKey::Right]),
            actions: empty("actions", &[HintKey::Actions]),
            more: vec![],
            status: None,
        };
        let mut sentences = vec![];
        for group in groups {
            if group.iter().all(|(_, key, _)| !key) {
                sentences.push(group.iter().map(|(t, ..)| t.trim()).collect::<Vec<_>>().join(" "));
                continue;
            }
            let Some(slot) = Slot::of(&group).filter(|s| places.at(*s).actions.is_empty()) else {
                places.more.push(group);
                continue;
            };
            let mut place = Place::from_group(&group);
            if slot == Slot::Enter {
                place.word = enter_said(&place.word);
            }
            *places.at_mut(slot) = place;
        }
        if places.enter.actions.is_empty() {
            if let Some(word) = enter {
                places.enter = Place {
                    word,
                    actions: vec![HintKey::Enter],
                    live: true,
                    ..places.enter
                };
            }
        }
        for slot in [Slot::Esc, Slot::Enter, Slot::Third, Slot::Actions] {
            let place = places.at_mut(slot);
            place.live = place.live && takes(slot);
        }
        places.status = Some(sentences.join(" ")).filter(|s| !s.is_empty());
        places
    }

    pub fn at(&self, slot: Slot) -> &Place {
        match slot {
            Slot::Esc => &self.esc,
            Slot::Enter => &self.enter,
            Slot::Third => &self.third,
            Slot::Actions => &self.actions,
        }
    }

    fn at_mut(&mut self, slot: Slot) -> &mut Place {
        match slot {
            Slot::Esc => &mut self.esc,
            Slot::Enter => &mut self.enter,
            Slot::Third => &mut self.third,
            Slot::Actions => &mut self.actions,
        }
    }

    /// The four in their order.
    pub fn four(&self) -> [(Slot, &Place); 4] {
        [Slot::Esc, Slot::Enter, Slot::Third, Slot::Actions].map(|s| (s, self.at(s)))
    }
}

/// The name a key has on its chip by default; a person's own keys give the chip theirs (ui::key_groups).
pub fn name(key: HintKey) -> &'static str {
    match key {
        HintKey::Select => crate::ui::SELECT_CHIP,
        HintKey::Undo => crate::ui::UNDO_CHIP,
        HintKey::Enter => "Enter",
        HintKey::Ask => "Ctrl+Enter",
        HintKey::Escape => "Esc",
        HintKey::Newline => "Shift+Enter",
        HintKey::Tab => "Tab",
        HintKey::Left => "\u{2190}",
        HintKey::Right => "\u{2192}",
        HintKey::Up => "\u{2191}",
        HintKey::Down => "\u{2193}",
        HintKey::Char(' ') => "Space",
        HintKey::Char('+') => "+",
        HintKey::Char('-') => "-",
        HintKey::Char('0') => "0",
        HintKey::Char('<') => "<",
        HintKey::Char('>') => ">",
        HintKey::Delete => "Delete",
        HintKey::Rename => "F2",
        HintKey::View => "F3",
        HintKey::Open => "F4",
        HintKey::Copy => "F5",
        HintKey::Move => "F6",
        HintKey::New => "F7",
        HintKey::Trash => "F8",
        HintKey::Actions => "F9",
        HintKey::Place(Side::Left) => "Ctrl+\u{2190}",
        HintKey::Place(Side::Right) => "Ctrl+\u{2192}",
        HintKey::Place(Side::Above) => "Ctrl+\u{2191}",
        HintKey::Place(Side::Below) => "Ctrl+\u{2193}",
        _ => "",
    }
}
