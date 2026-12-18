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
