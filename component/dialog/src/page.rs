//! One line of a section's own page, in the row shapes the dialog has: a group's heading, the page's
//! subject, a note, a fact (a label and a value, no action), or a row with a sign, a label, a value, an
//! arrow and a key chip. Apps and files build their pages from it; ui.rs draws it the one way.

#[derive(Clone, Debug, PartialEq)]
pub struct Line<A> {
    pub sign: &'static str,
    pub label: String,
    pub value: String,
    pub value_x: u16,
    pub action: Option<A>,
    pub indent: u16,
    pub heading: bool,
    /// The saved name behind an app category heading, even when a search makes it unselectable.
    pub group: Option<String>,
    pub title: bool,
    pub muted: bool,
    pub value_muted: bool,
    /// A wrapped value's next line: one target with the line it continues.
    pub continuation: bool,
    pub disabled: bool,
    /// The key that does what the row does, drawn as a chip at the row's right (files' check: Insert).
    pub key: String,
    /// An app's icon before its words (#230): its two cells at the indent, the words three cells further on.
    pub icon: Option<Icon>,
    /// An object (the click rule): a click lights it, a second acts. An app in the list, or found from home.
    pub object: bool,
}

/// An app's icon in its row (#230): the picture the apps adapter cached at the cell's size, drawn as sixel in the
/// app's own colors, or a tile with the name's first letter for an app that names no icon. Or one of the dialog's
/// own drawings (icons.rs) by its name, at a row's start in the window: muted at rest, the accent on the lit row.
#[derive(Clone, Debug, PartialEq)]
pub enum Icon {
    Picture(String),
    Letter(char),
    Drawn(&'static str),
}

/// The cells an icon takes before a row's words: two, and one of air after them.
pub const ICON_CELLS: u16 = 2;

impl<A> Default for Line<A> {
    fn default() -> Self {
        Self {
            sign: "",
            label: String::new(),
            value: String::new(),
            value_x: 0,
            action: None,
            indent: 0,
            heading: false,
            group: None,
            title: false,
            muted: false,
            value_muted: false,
            continuation: false,
            disabled: false,
            key: String::new(),
            icon: None,
            object: false,
        }
    }
}

/// Where a page was left: the words typed, the row lit, the scroll; put back when the page comes back.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Navigation {
    pub query: String,
    pub selected: usize,
    pub in_list: bool,
    pub scroll: usize,
}
