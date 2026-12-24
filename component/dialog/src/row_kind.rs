//! What a row is (#a6-home-redesign): one of nine kinds, said by its provider as "row_kind" on the wire. The dialog
//! draws a row from its kind; where a provider says none yet, `guess` reads it from the row's fields as the dialog
//! always has. The kind is for drawing only: who may run a row's tool stays with the tool.
use crate::model::{Row, StepKind};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RowKind {
    /// Opens a page.
    Goes,
    /// An action.
    Does,
    /// On or off.
    Switch,
    /// One of a few words, or a value with a list behind it.
    Choice,
    /// A value on a scale.
    Amount,
    /// Words a person types.
    Text,
    /// A name and a value nothing acts on.
    Fact,
    /// A group's name.
    Head,
    /// One muted sentence.
    Note,
}

impl RowKind {
    /// The kind a provider's word names; none for a word that is not one of the nine.
    pub fn of_word(word: &str) -> Option<RowKind> {
        Some(match word {
            "goes" => RowKind::Goes,
            "does" => RowKind::Does,
            "switch" => RowKind::Switch,
            "choice" => RowKind::Choice,
            "amount" => RowKind::Amount,
            "text" => RowKind::Text,
            "fact" => RowKind::Fact,
            "head" => RowKind::Head,
            "note" => RowKind::Note,
            _ => return None,
        })
    }
}

/// A row's kind: the one its provider said, else the guess.
pub fn of(r: &Row) -> RowKind {
    r.kind.unwrap_or_else(|| guess(r))
}

/// The kind a row's fields make it, for a row that says none: one the dialog makes itself (a list of values) or a
/// test writes by hand. Every provider says its rows' kinds (rows.sh's ROW_KINDS, the same rules), so no recorded
/// row reaches here (tests/row_kind.rs).
pub fn guess(r: &Row) -> RowKind {
    if r.switch.is_some() {
        RowKind::Switch
    } else if let Some(st) = &r.step {
        if matches!(st.kind, StepKind::Pick | StepKind::Look(crate::model::Look::Face | crate::model::Look::Signs)) {
            RowKind::Choice
        } else {
            RowKind::Amount
        }
    } else if says_only(r) {
        RowKind::Note
    } else if states(r) {
        RowKind::Fact
    } else if r.children.is_some() || r.pick.is_some() || r.page.is_some() || (r.tool.is_none() && !r.more.is_empty()) {
        RowKind::Goes
    } else if r.tool.as_ref().is_some_and(|c| !c.ask.is_empty()) {
        RowKind::Text
    } else if r.tool.is_some() || r.back || r.place.is_some() {
        RowKind::Does
    } else {
        RowKind::Fact
    }
}

/// A row that only says something: muted, with no step, value, list or key of its own.
pub fn says_only(r: &Row) -> bool {
    r.muted
        && r.tool.is_none()
        && r.more.is_empty()
        && r.pick.is_none()
        && r.children.is_none()
        && r.step.is_none()
        && r.switch.is_none()
        && r.columns.is_empty()
        && r.key.is_none()
        && r.map.is_none()
}

/// A row nothing acts on that says a value: a small label beside its value, as a page has it (v0.182: updates'
/// releases, space's disk, about's machine).
pub fn states(r: &Row) -> bool {
    !crate::app::App::pickable(r) && !r.muted && r.key.is_none() && r.columns.iter().any(|c| !c.is_empty())
}
