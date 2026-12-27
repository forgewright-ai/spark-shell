//! The dialog's state and what moves it: a key, a provider's message, a
//! helper's answer, the clock. Drawing is ui.rs; the terminal is main.rs.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum HintKey {
    Enter,
    Ask,
    Conversation,
    PreviousControl,
    Start,
    End,
    PageUp,
    PageDown,
    Backspace,
    Delete,
    Quit,
    Escape,
    Newline,
    Tab,
    Left,
    Right,
    Up,
    Down,
    /// A character a key chip stands for (a preview's + - < >), typed as the key is.
    Char(char),
    /// The named keys (the dialog design notes): the lit row's rename, view, open in app, copy, move and trash, a new folder,
    /// the actions or the details, the path to the clipboard, select, and the other pane.
    Rename,
    View,
    Open,
    Copy,
    Move,
    New,
    Trash,
    Actions,
    CopyPath,
    /// The lit file or folder, or the selected ones, in a zip (v0.194).
    Compress,
    Select,
    /// Every row the list of files shows, and the selection let go.
    SelectAll,
    DeselectAll,
    Pane,
    /// The undo at hand, anywhere in Home (#a4-trash-undo): Ctrl+Z by default.
    Undo,
    /// The lit screen moved to a side of its neighbor (the display page's map, v0.167).
    Place(Side),
    /// Help, the keys of the page it is opened from first (v0.169).
    Help,
    /// The folder shown sorted in an order; its present order again reverses it (v0.169).
    Sort(crate::files::SortBy),
}

use crate::animation::Reel;
use crate::display::screens::Side;
use crate::gate;
use crate::goto;
use crate::key_row;
use crate::mcp::{self, Incoming, Kind, Server};
use crate::model::{self, Call, Rows, Tool};
use crate::preview::{self, Preview};
use crate::progress::Work;
use crate::reply::{Mark, Reply};
use crate::scrub::{cells, scrub};
use crate::search;
use crate::semantic;
use serde_json::{json, Map, Value};
use std::collections::VecDeque;
use std::time::{Duration, Instant};

/// The size, a design token: 60 by 40 cells, 3:4 in a 9 by 18 pixel cell. The window may be smaller:
/// the drawing takes the terminal's own size, MIN_WIDTH by MIN_HEIGHT at least.
pub const WIDTH: u16 = 60;
/// How long a receipt stays on the message's row.
pub const RECEIPT_STAYS: std::time::Duration = std::time::Duration::from_secs(8);
pub const HEIGHT: u16 = 40;
pub const MIN_WIDTH: u16 = 36;
pub const MIN_HEIGHT: u16 = 20;
/// sway's title and border over home's window, in pixels: the room above the docked keyboard counts them.
pub const DOCK_TITLE_PX: u32 = 40;

/// The room home needs above the docked keyboard (#a5-touch-home): the frame at its least, the line, a list and the
/// keys (scene::fits, MIN_HEIGHT lines), and sway's title over it. Less, and the keypad comes as before.
pub fn dock_min(line_px: f64) -> u32 {
    (MIN_HEIGHT as f64 * line_px).ceil() as u32 + DOCK_TITLE_PX
}

/// The docked keyboard as home has it (#a5-touch-home): none of home's, asked for, up, or refused this time (too
/// little room above it, or no keyboard here): the keypad then, as before.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Dock {
    Off,
    Asked,
    Up,
    Refused,
}

/// A face's words parted: the family, its size and the size's unit ("Monaspace Neon 32" is ("Monaspace Neon", 32, ""),
/// "Monaspace Neon 14px" ("Monaspace Neon", 14, "px")); None where the words end in no size.
pub fn face_size(words: &str) -> Option<(&str, f64, &str)> {
    let (family, last) = words.trim().rsplit_once(' ')?;
    let (number, unit) = last.strip_suffix("px").map_or((last, ""), |n| (n, "px"));
    let size = number.parse::<f64>().ok().filter(|s| *s > 0.0)?;
    Some((family, size, unit))
}

/// The words of a face at another size, as face_size parted them.
pub fn face_at(family: &str, size: f64, unit: &str) -> String {
    format!("{family} {size}{unit}")
}

/// The text size a window draws the dialog at: the size chosen where the window holds the dialog at it, else the
/// largest smaller one that does, 6 at the least. At the largest text sizes no window held MIN_WIDTH by MIN_HEIGHT
/// cells, and every page said to make the window larger, a dead end (#177). It looks from FROM, the size in use (0:
/// none yet, the chosen one), up while the window holds the next size and down while it holds none: a drag that
/// resizes the window measures a size or two, never every size from the chosen one down.
pub fn fit_size(chosen: f64, from: f64, holds_at: impl Fn(f64) -> bool) -> f64 {
    let mut size = if from > 0.0 { from.min(chosen) } else { chosen };
    if holds_at(size) {
        while size < chosen && holds_at((size + 1.0).min(chosen)) {
            size = (size + 1.0).min(chosen);
        }
    } else {
        while size > 6.0 && !holds_at(size) {
            size = (size - 1.0).max(6.0);
        }
    }
    size
}
/// What the layout in pixels takes of the least window around a place of the grid's, in cells: its own edges and keys.
pub const FRAME: (u16, u16) = (2, 4);
/// The draft's length, in characters.
pub const INPUT_MAX: usize = 2000;
/// What the prompt says while it is empty.
/// What the prompt is for, in the two words the market settled on for a box that both filters a list and takes a
/// question (the dialog design notes): typing searches at once, and asking is a row among the results.
pub const PLACEHOLDER: &str = "search or ask";
/// What it says where no model answers (none set, or asking turned off): it searches, and offers no more.
pub const PLACEHOLDER_SEARCH: &str = "search";
/// The cells a window's title is cut to: a band holds fewer, and a provider's words have no other limit.
pub const WINDOW_TITLE_MAX: usize = 120;

impl App {
    /// What the empty prompt says it takes: a form of apps names the one thing to type (the dialog design notes).
    /// A value being typed in the prompt for a step: a form, as a category's name is in apps. Every step that asks
    /// is one (v0.172): the prompt says what it takes and holds the cursor, the rows stand as they stood, Enter does
    /// it. A layout's and a note's name were the only ones; a color or a theme's name left the prompt blank, with no
    /// cursor, and the first letter typed emptied the page as if it were a search.
    pub fn prompt_form(&self) -> bool {
        matches!(&self.mode, Mode::Ask { .. })
    }

    /// What a step asks for, in the words of its argument: the placeholder of its form.
    fn asked_words(&self) -> Option<String> {
        let Mode::Ask { step, field, masked } = &self.mode else { return None };
        match step.call.name.as_str() {
            "layout_save" => return Some(spark_theme::lang::tr("a name for this layout")),
            "layout_rename" | "files_rename" => return Some(spark_theme::lang::tr("new name")),
            _ => {}
        }
        let plain = field.replace('_', " ");
        if *masked {
            // a network's own row: the prompt says whose key it takes. A filter typed to find the row is cleared as
            // the step asks, and the row then lit may be another network's
            let whose = (step.call.name == "wifi_connect")
                .then(|| self.asked_row(step.prov, &step.call))
                .flatten()
                .filter(|r| r.tool.as_ref() == Some(&step.call))
                .map(|r| r.text.trim())
                .filter(|n| !n.is_empty() && n.chars().count() <= 32 && !n.chars().any(char::is_control));
            return Some(match whose {
                Some(name) => spark_theme::lang::fill(&spark_theme::lang::tr("the %s for %s, not shown"), &[&spark_theme::lang::tr(&plain), name]),
                None => spark_theme::lang::trf("the %s, not shown", &spark_theme::lang::tr(&plain)),
            });
        }
        let said = self
            .tool_of(step)
            .and_then(|t| t.schema.pointer(&format!("/properties/{}/description", field)))
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|d| !d.is_empty() && d.chars().count() <= 60 && !d.contains('\n'));
        Some(match said {
            Some(d) => spark_theme::lang::tr(d),
            None => spark_theme::lang::trf("the %s", &spark_theme::lang::tr(&plain)),
        })
    }

    pub fn placeholder(&self) -> String {
        if let Some(words) = self.asked_words() {
            return words;
        }
        if self.view == View::Apps {
            if let crate::apps::Page::Form(form) = &self.apps.page {
                return match form {
                    crate::apps::Form::AddCategory => spark_theme::lang::tr("a name for the category"),
                    crate::apps::Form::RenameCategory(_) | crate::apps::Form::RenameApp(_) => spark_theme::lang::tr("new name"),
                    crate::apps::Form::AddMapping => spark_theme::lang::tr("a desktop category, such as Network"),
                };
            }
        }
        if let Some(p) = self.files_placeholder() {
            return p;
        }
        let answers = self.answers();
        // a place says what its words search (v0.169): search notes or ask
        match &self.view {
            View::Apps | View::Help | View::HelpPart(_) | View::Dest(_) | View::Section(_) | View::Folder(..) | View::Connections | View::Models
                if self.cfg.title.is_none() =>
            {
                // a page a row opens says its own name (bar / minimized windows: search minimized windows)
                let title = self.subpage_title().unwrap_or_else(|| self.title());
                if answers {
                    spark_theme::lang::trf("search %s or ask", &title)
                } else {
                    spark_theme::lang::trf("search %s", &title)
                }
            }
            _ if answers => spark_theme::lang::tr(PLACEHOLDER),
            _ => spark_theme::lang::tr(PLACEHOLDER_SEARCH),
        }
    }

    /// Whether a model answers here: asking is part of this dialog, turned on, and a model is named.
    pub fn answers(&self) -> bool {
        self.cfg.model && self.model_on && self.model_name.is_some()
    }
}
/// The account's AI setting as its config says it now (accounts, A2): off, read or act. The dialog's environment
/// holds the one it was started with; a change in accounts reaches an open dialog through the file.
pub fn ai_access() -> &'static str {
    let dir = std::env::var("XDG_CONFIG_HOME")
        .ok()
        .filter(|d| d.starts_with('/'))
        .unwrap_or_else(|| format!("{}/.config", std::env::var("HOME").unwrap_or_default()));
    let from_file = std::fs::read_to_string(format!("{dir}/spark-shell/config")).ok().and_then(|t| {
        t.lines()
            .filter_map(|l| l.trim().strip_prefix("AI_ACCESS="))
            .next_back()
            .map(|v| v.trim().trim_matches(|c| c == '"' || c == '\'').to_string())
    });
    match from_file.or_else(|| std::env::var("AI_ACCESS").ok()).as_deref() {
        Some("off") => "off",
        Some("read") => "read",
        _ => "act",
    }
}

/// Steps this machine counts as risky whatever their provider says (the hint is the provider's word,
/// the risk is decided here): a saved password gone, a window closed with its work, a layout written
/// over, a new device trusted, a printer added (a person's step: no model may add one, and the person is asked).
pub const LOCAL_RISK: [&str; 4] = ["wifi_forget", "window_close", "bluetooth_pair", "printers_add"];

/// Steps a person's own pick runs with no question, though their provider asks for a person's grant: a network
/// or a device connected or let go, a radio's power, a drive mounted, opened or ejected, a network drive
/// connected, let go or set to connect at login. They asked nothing until v0.179 (a network drive, new in
/// v0.183, asked after its password) and ask nothing on any desktop: the pick is the yes, and the grant goes
/// with it. A plan's step and an undo of the same tools still wait for their question.
pub const OWN_PICK: [&str; 13] = [
    "wifi_power",
    "wifi_connect",
    "wifi_disconnect",
    "bluetooth_connect",
    "bluetooth_disconnect",
    "bluetooth_power",
    "storage_mount",
    "storage_unmount",
    "storage_open",
    "storage_eject",
    "storage_connect",
    "storage_disconnect",
    "storage_login",
];

/// The steps that remove the object a row is, by their exact names: F8 and Delete run the row's own, the first its
/// steps name, so an account keeps its home folder and a group goes whole. Files and notes trash by files' own step.
pub const REMOVALS: [&str; 16] = [
    "layout_delete",
    "reminders_delete",
    "theme_delete",
    "storage_forget",
    "clipboard_remove",
    "wifi_forget",
    "bluetooth_forget",
    "keyboard_remove",
    "printers_remove",
    "vpn_remove",
    "firewall_remove_rule",
    "passwords_remove",
    "accounts_remove",
    "accounts_group_remove",
    "timer_stop",
    "stopwatch_clear",
];

/// The removals their provider calls destructive that a person's own key or click runs with no question: each writes
/// its undo before it acts and refuses where it cannot. Their words typed or said ask, and so does the model's call.
pub const OWN_REMOVAL: [&str; 2] = ["theme_delete", "storage_forget"];

/// The undos that bring a removed thing back. One of these is kept when a later step takes its place at hand, so
/// Ctrl+Z walks back every removal; a setting's undo goes with the next step, as it always did.
const BRINGS_BACK: [&str; 6] = [
    "files_restore",
    "layout_restore",
    "reminders_restore",
    "theme_restore",
    "storage_restore",
    "clipboard_restore",
];

/// An undo a later step took the place of, at hand again once the later one is used: a removal's steps (a batch of
/// files holds several), or Apps' preferences as they were.
pub enum Older {
    Steps(Vec<Step>),
    Apps(Box<crate::apps::preferences::Preferences>),
}

/// The home's destinations: a name, what it is for, the sections it holds. Home rows are places;
/// commands are verbs; AI is what the prompt does, not a place.
pub struct Dest {
    pub name: &'static str,
    pub purpose: &'static str,
    pub sections: &'static [&'static str],
}
pub const DESTS: [Dest; 9] = [
    Dest {
        name: "apps",
        purpose: "open an application",
        sections: &["apps"],
    },
    Dest {
        name: "files",
        purpose: "browse your home",
        sections: &["files"],
    },
    Dest {
        name: "workspaces",
        purpose: "windows and layouts",
        sections: &["window", "layout"],
    },
    Dest {
        name: "notes",
        purpose: "write and find",
        sections: &["notes"],
    },
    Dest {
        name: "calendar",
        purpose: "dates and reminders",
        sections: &["reminders", "clock"],
    },
    Dest {
        name: "settings",
        purpose: "devices and appearance",
        sections: &[],
    },
    // the machine: its check, its space, what runs, its details, its updates and software, and about (v0.153;
    // named tools through v0.152, with about a place of its own)
    Dest {
        name: "system",
        purpose: "health check, disk usage, processes",
        sections: &["system"],
    },
    Dest {
        name: "help",
        purpose: "commands and shortcuts",
        sections: &[],
    },
    Dest {
        name: "power",
        purpose: "lock, log out, restart, shut down",
        sections: &["power"],
    },
];
pub const SETTINGS_DEST: usize = 5;
/// About's page: system's, its rows spark-shell's facts and the machine's (group four).
pub const ABOUT_PAGE: &str = "spark-shell://system/rows/details";
pub const HELP_DEST: usize = 7;
pub const SYSTEM_DEST: usize = 6;
pub const CALENDAR_DEST: usize = 4;
pub const WORKSPACE_DEST: usize = 2;
/// The steps of the workspace place whose receipt stands on the status row, as a change of Apps does (the dialog design notes).
const WORKSPACE_SAYS: [&str; 13] = [
    "window_split",
    "window_tabs",
    "window_stacked",
    "window_restore",
    "window_move",
    "window_place",
    "window_close",
    "window_capture",
    "layout_save",
    "layout_rename",
    "layout_delete",
    "layout_restore",
    "layout_add",
];
/// Settings: 16 pages in four groups (#a6-home-redesign, line 136): a section each, or several on one page
/// (settings_tree), then spark, which was connections. Each page by its first section's label.
pub const SETTINGS: [(&str, &str, &str); 16] = [
    ("theme", "theme", "palette, wallpaper, text"),
    ("display", "display", "screens, brightness, idle and lock"),
    ("bar", "bar", "the status bar"),
    ("home", "home dialog", "apps, search, ask"),
    ("wifi", "wi-fi", "networks"),
    ("bluetooth", "bluetooth", "devices nearby"),
    ("wired", "network", "wired, vpn, firewall"),
    ("output", "sound", "output, microphone, media"),
    ("storage", "storage", "drives, network drives, free space"),
    ("keyboard", "input", "keyboard, mouse, touchpad"),
    ("printers", "printing", "printers, scanners"),
    ("notifications", "notifications", "do not disturb, history"),
    ("power", "power", "lock, log out, shut down"),
    ("accounts", "accounts", "users, passwords, ai access"),
    // the clock's settings and the language on one page (the owner, 2026-12-24: "Why so many levels and the empty
    // screen?"), the page the Calendar's time row opens too
    ("clock", "time & language", "time zone, time format, language"),
    ("connections", "spark", "model, tools, talk"),
];

/// The sections whose rows are the person's own (A2): the keyring's entries, the accounts and the clipboard's history
/// (A4). Their rows are shown to the person and never handed to a model, the semantic search's included; their steps
/// are a person's alone.
pub const PRIVATE_SECTIONS: [&str; 3] = ["passwords", "accounts", CLIPBOARD_SECTION];
/// The clipboard's history (A4): its entries show on its own page alone, never among Home's finds.
pub const CLIPBOARD_SECTION: &str = "clipboard";

/// A network target's two sentences, whole for the catalogs: none in the list, and which one of those listed.
const NETWORK_ASKS: [(&str, &str, &str); 8] = [
    ("network", "no network here", "Which network?"),
    ("bluetooth device", "no bluetooth device here", "Which bluetooth device?"),
    ("bluetooth adapter", "no bluetooth adapter here", "Which bluetooth adapter?"),
    ("vpn profile", "no vpn profile here", "Which vpn profile?"),
    ("vpn change", "no vpn change here", "Which vpn change?"),
    ("network adapter", "no network adapter here", "Which network adapter?"),
    ("firewall", "no firewall here", "Which firewall?"),
    ("firewall rule", "no firewall rule here", "Which firewall rule?"),
];

/// The group a row of Settings sits under, its heading (#137).
pub fn setting_group(label: &str) -> &'static str {
    match label {
        "theme" | "display" | "bar" | "home" => "appearance",
        "wifi" | "bluetooth" | "wired" => "connect",
        "output" | "storage" | "keyboard" | "printers" => "devices",
        _ => "you",
    }
}
/// What a search from Home finds, in the order its groups stand (#169): a heading each, the best few
/// of each, and a row that opens the rest of that kind. Line first (#a6-home-redesign, line 115): the settings as
/// their own live rows, then the pages, then today's things, then what you can do, each with its key.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Found {
    Settings,
    /// Home's places and the settings pages: the tree's pages.
    Pages,
    Apps,
    Files,
    Notes,
    Reminders,
    Windows,
    Layouts,
    /// What you can do: help's tasks, each with its key, and a provider's steps.
    Do,
}
pub const FOUND: [Found; 9] = [
    Found::Settings,
    Found::Pages,
    Found::Apps,
    Found::Files,
    Found::Notes,
    Found::Reminders,
    Found::Windows,
    Found::Layouts,
    Found::Do,
];
/// The things of one kind a search from Home shows before the row that opens the rest (#169).
pub const FOUND_SHOWN: usize = 3;
/// How long typing rests before the providers are asked what they find for the words (#169).
pub const SEARCH_PAUSE: Duration = Duration::from_millis(250);

impl Found {
    /// The kind's heading, as the list writes it.
    pub fn name(self) -> &'static str {
        match self {
            Found::Pages => "pages",
            Found::Apps => "apps",
            Found::Files => "files",
            Found::Notes => "notes",
            Found::Reminders => "reminders",
            Found::Windows => "windows",
            Found::Layouts => "layouts",
            Found::Settings => "settings",
            Found::Do => "do",
        }
    }

    /// The kind of a section's rows: a place's own, else a setting.
    pub fn of(label: &str) -> Found {
        match label {
            "apps" => Found::Apps,
            "files" => Found::Files,
            "notes" => Found::Notes,
            "reminders" => Found::Reminders,
            "window" => Found::Windows,
            "layout" => Found::Layouts,
            _ => Found::Settings,
        }
    }
}

/// What the up and down arrows move between in a preview: the thing a section's rows are (#169).
pub fn thing_of(label: &str) -> &'static str {
    match label {
        "apps" => "App",
        "notes" => "Note",
        "reminders" => "Reminder",
        "window" => "Window",
        "layout" => "Layout",
        "wifi" => "Network",
        "bluetooth" => "Device",
        "storage" => "Drive",
        "theme" => "Theme",
        _ => "File",
    }
}

/// Elicitation's caps: a provider asks at most this often (the review's M1).
pub const ASK_PER_CALL: usize = 3;
pub const ASK_PER_MINUTE: usize = 10;
/// One redraw of a provider's rows per this long, however often it says they changed.
pub const READ_GAP: Duration = Duration::from_millis(250);
/// How often a row's watch asks how its work stands (#a4-archive-jobs).
pub const WATCH_EVERY: Duration = Duration::from_secs(1);
/// Rows older than this are read again when their place comes back on screen.
pub const STALE: Duration = Duration::from_secs(5);
/// The lists under a section that change by themselves: subscribed by their own uri while on screen (v0.129).
pub const WATCHED_LISTS: &[&str] = &["spark-shell://system/rows/running"];

/// A setting's names as a list (v0.190): the dialog makes its rows from the row's step, so no provider serves it.
pub const VALUES: &str = "spark-dialog://values/";
/// The sections whose rows the home's places say (#36): read again when the home comes back.
/// How long a launch no window confirmed may still bring its window (the desktop's own wait for a slow app).
const LAUNCH_WAIT: Duration = Duration::from_secs(30);
/// Two clicks on one object's row within this act on it (the dialog design notes).
pub const DOUBLE_CLICK: Duration = Duration::from_millis(400);

pub const HOME_STATES: [&str; 6] = ["window", "layout", "notes", "reminders", "wifi", "theme"];
/// The other sections whose state the home's lines say (dest_state): files, power, the screens beside the look, the
/// last check. Read again at once when the person chooses another language, so the home's first screen says it.
pub const HOME_LINES: [&str; 4] = ["files", "power", "display", "system"];

/// What Enter does to a row, in a word, from its tool's name: the hint says it (Use dracula, Connect a
/// network). A row that opens more is Open.
pub fn verb_of(tool: &str) -> &'static str {
    // a trashed file comes back (#130); a notification restored is shown again
    if tool == "files_restore" {
        return "Restore";
    }
    // the theme's other variant is chosen from a list, never connected to (line 160)
    if tool == "theme_pair" {
        return "Choose";
    }
    let last = tool.rsplit('_').next().unwrap_or("");
    match last {
        "open" | "terminal" | "focus" | "new" => "Open",
        "connect" | "pair" => "Connect",
        "disconnect" => "Disconnect",
        // the firewall not read: Enter checks it (the UI/UX manager, 2026-12-25)
        "read" => "Check",
        "forget" => "Forget",
        "close" => "Close",
        "mute" => "Mute",
        "unmute" => "Unmute",
        "save" => "Save",
        "delete" => "Delete",
        "done" => "Done",
        "snooze" => "Snooze",
        "capture" => "Capture",
        "mount" => "Mount",
        "unmount" => "Unmount",
        "eject" => "Eject",
        "dismiss" => "Dismiss",
        "restore" => "Show",
        "reveal" => "Reveal",
        "rename" => "Rename",
        "move" => "Move",
        "copy" => "Copy",
        "trash" => "Trash",
        "purge" => "Delete",
        "empty" => "Empty",
        "show" => "Show",
        "attach" => "Attach",
        "find" | "say" => "Find",
        "browse" => "Open",
        "folder" | "text" => "Make",
        "lock" => "Lock",
        "suspend" => "Suspend",
        "logout" => "Log out",
        "restart" => "Restart",
        "shutdown" => "Shut down",
        "keep" => "Keep",
        "go" => "Let go",
        "stop" => "Stop",
        // the row's own verb on an action (line 099): a layout or a reminder added, a timer started, the project's
        // site opened, devices found
        "add" => "Add",
        "start" | "run" => "Start",
        "site" => "Open",
        "scan" => "Find",
        "publish" => "Publish",
        _ => "Use",
    }
}

/// A step's words before the person's language: the provider's own, else its verb; a page shown is "view".
/// One of wallpaper's screens, a row that is only a picture to see: Enter views it, and F3 says nothing more.
pub(crate) fn wall_screen(r: &model::Row) -> bool {
    r.id.starts_with("theme:art:") && r.page.is_some() && r.tool.is_none() && r.children.is_none()
}

/// A step that shows its row's page (a window's, a saved layout's, a volume's): its key is F3, as a page's is.
pub(crate) fn view_step(call: &Call) -> bool {
    call.said.as_deref() == Some("view") && call.children.is_some()
}

fn step_verb(call: &Call) -> String {
    if call.name.ends_with("_preview") {
        "view".to_string()
    } else {
        call.said.clone().unwrap_or_else(|| verb_of(&call.name).to_lowercase())
    }
}

/// What Enter does with a value typed for a step, in a word: a name is saved, whatever the step does with it (a
/// rename, a copy, a new theme), and any other value by its step's own word.
pub fn ask_verb(tool: &str) -> &'static str {
    match tool.rsplit('_').next().unwrap_or("") {
        "rename" | "save" | "duplicate" => "Save",
        "add" => "Add",
        _ => verb_of(tool),
    }
}

/// HOME, the one root the dialog hands the files provider; an attachment must sit under it.
/// The one argument a command line gives a tool: its one required argument that is no secret, else
/// its one argument. None when it takes more, or none.
fn one_argument(schema: &Value) -> Option<String> {
    let props = schema.get("properties").and_then(Value::as_object)?;
    let open: Vec<&String> = props.keys().filter(|k| !gate::secret(k, props.get(*k))).collect();
    let required: Vec<&str> = schema
        .get("required")
        .and_then(Value::as_array)
        .map(|a| a.iter().filter_map(Value::as_str).filter(|k| !gate::secret(k, props.get(*k))).collect())
        .unwrap_or_default();
    match (required.as_slice(), open.as_slice()) {
        ([k], _) => Some(k.to_string()),
        ([], [k]) => Some(k.to_string()),
        _ => None,
    }
}

/// The transitions spark-shell may name (#122, #247): a whole folder path nothing climbs out of, or `draw:` and one
/// of the pieces the dialog draws itself.
pub fn transitions_ok(t: &str) -> bool {
    match t.strip_prefix("draw:") {
        Some(name) => crate::pieces::NAMES.contains(&name),
        None => t.starts_with('/') && !t.split('/').any(|c| c == "..") && !t.chars().any(char::is_control),
    }
}

/// A command line's value as the schema types it: a number for a number, a whole number for an integer
/// (a percent sign after it is the number's), the words for a string.
/// The words as spark reads a question (v0.130): one argument, so they are never one of spark's commands (`update
/// my notes` asks, it does not update); a single word ends with a question mark for the same reason; a leading @ goes,
/// since spark reads @FILE as a file to send, and only the file attached is ever sent.
pub fn chat_words(words: &str) -> String {
    let mut q = words.trim_start_matches(|c: char| c == '@' || c.is_whitespace()).trim_end().to_string();
    if !q.contains(' ') && !q.ends_with('?') {
        q.push('?');
    }
    q
}

/// A step as semantic search reads it (v0.130.1): its section's name and its verb, then the first sentence of what it
/// does, `sound adjust: Change the volume by delta percentage points from its fresh native level.` A title's first
/// word is often the section's short label (out, bt) and the rest of a description speaks to the model; with them,
/// "increase the volume a little bit" found out adjust sixth, after unmute, and with this, second.
pub fn step_text(label: &str, title: &str, description: &str) -> String {
    let title = step_title(title);
    let verb = match title.split_once(' ') {
        Some((first, rest)) if first == label => rest.to_string(),
        _ => title,
    };
    let first = description.split_inclusive(". ").next().unwrap_or(description).trim();
    format!("{} {}: {}", section_name(label), verb, first)
}

/// A step's title without its capital words: `out adjust DELTA` reads `out adjust` (v0.130).
pub fn step_title(title: &str) -> String {
    title
        .split_whitespace()
        .filter(|w| !w.bytes().all(|c| c.is_ascii_uppercase()))
        .collect::<Vec<_>>()
        .join(" ")
}

fn typed_value(schema: &Value, k: &str, value: &str) -> Option<Value> {
    let ty = schema.pointer(&format!("/properties/{}/type", k)).and_then(Value::as_str).unwrap_or("string");
    let bare = value.strip_suffix('%').filter(|n| !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit()));
    match ty {
        "integer" => bare.unwrap_or(value).parse::<i64>().ok().map(Value::from),
        "number" => value.parse::<f64>().ok().and_then(|n| serde_json::Number::from_f64(n).map(Value::Number)),
        "boolean" => match value {
            "on" | "true" | "yes" => Some(Value::Bool(true)),
            "off" | "false" | "no" => Some(Value::Bool(false)),
            _ => None,
        },
        _ => Some(Value::String(bare.unwrap_or(value).to_string())),
    }
}

/// The rows a provider finds for the words (#169): the files' names that hold them, the notes that say them.
pub fn search_uri(label: &str, kind: &str, words: &str) -> String {
    format!("spark-shell://{}/rows/{}/{}", label, kind, search::b64(words))
}

pub fn home() -> Option<String> {
    std::env::var("HOME").ok().filter(|h| h.starts_with('/') && h.len() > 1)
}

fn state_dir() -> Option<std::path::PathBuf> {
    let base = std::env::var("XDG_STATE_HOME")
        .ok()
        .filter(|s| s.starts_with('/'))
        .or_else(|| home().map(|h| h + "/.local/state"))?;
    Some(std::path::PathBuf::from(base).join("spark-shell").join("dialog"))
}

/// The folder a pick of these kinds of file starts in: the person's folder for them (XDG user dirs, else its usual
/// names), when the files' root is the home folder and that folder is in it. None: the root itself.
fn pick_start(types: &[String], root: &str) -> Option<String> {
    let has = |kinds: &[&str]| types.iter().any(|t| kinds.contains(&t.as_str()));
    let (key, names): (&str, [&str; 2]) = if has(&["jpg", "jpeg", "png", "webp", "gif"]) {
        ("XDG_PICTURES_DIR", ["pictures", "Pictures"])
    } else if has(&["mp4"]) {
        ("XDG_VIDEOS_DIR", ["videos", "Videos"])
    } else if has(&["spark-theme"]) {
        ("XDG_DOWNLOAD_DIR", ["downloads", "Downloads"])
    } else {
        return None;
    };
    let home = home()?;
    let uri = |path: &str| format!("spark-shell://files/rows/{}", search::b64(path));
    if root != uri(&home) {
        return None;
    }
    let config = std::env::var("XDG_CONFIG_HOME")
        .ok()
        .filter(|c| c.starts_with('/'))
        .unwrap_or_else(|| format!("{}/.config", home));
    let named = std::fs::read_to_string(format!("{}/user-dirs.dirs", config))
        .ok()
        .and_then(|text| user_dir(&text, key, &home));
    named
        .into_iter()
        .chain(names.iter().map(|n| format!("{}/{}", home, n)))
        .find(|d| d.len() < 1024 && d.starts_with(&format!("{}/", home)) && std::path::Path::new(d).is_dir())
        .map(|d| uri(&d))
}

/// A folder of the XDG user dirs file: the line KEY="$HOME/name" or KEY="/whole/path", with HOME in place.
fn user_dir(text: &str, key: &str, home: &str) -> Option<String> {
    let value = text.lines().find_map(|l| l.trim().strip_prefix(key)?.strip_prefix('='))?;
    let value = value.trim().trim_matches('"');
    let path = match value.strip_prefix("$HOME") {
        Some(rest) => format!("{}{}", home, rest),
        None => value.to_string(),
    };
    let path = path.trim_end_matches('/').to_string();
    (path.starts_with('/') && !path.split('/').any(|part| part == "..") && !path.chars().any(char::is_control)).then_some(path)
}

/// What a folder's list holds and leaves out.
#[derive(Default)]
pub struct FolderShape<'a> {
    /// A folder being picked for a step: the folders alone.
    pub folders: bool,
    /// Attaching or picking a file: the types offered.
    pub types: Option<&'a [String]>,
    /// A row stands before the first group, so its heading takes a row of air.
    pub lead: bool,
    /// A pane shows the folder's own contents: no `home` heading, no `recent` group (the dialog design notes).
    pub own: bool,
}

/// A section's name as a person reads it: Settings' names, and the places' own.
pub fn section_name(label: &str) -> String {
    // a section a merged page took in keeps its own name ("keyboard" on input); the page's is settings_tree::page_name
    if let Some(n) = crate::settings_tree::heading(label) {
        return n.to_string();
    }
    if let Some((_, n, _)) = SETTINGS.iter().find(|(s, _, _)| *s == label) {
        return n.to_string();
    }
    // every label the dialog writes is lowercase; a section's name is its label said whole
    match label {
        "window" => "windows".into(),
        "layout" => "layouts".into(),
        "clock" => "calendar".into(),
        l => l.to_string(),
    }
}

/// A helper's error line as the reply row says it: its own words, but a raw error of the system (a program not
/// found, a pipe broken) is said plainly (#196).
fn plain_words(line: Option<&str>, fallback: &str) -> String {
    match line.map(str::trim).filter(|l| !l.is_empty()) {
        Some(l) if l.contains("No such file or directory") || l.contains("os error 2)") => {
            format!("{}: spark is not installed here", fallback)
        }
        Some(l) if l.contains("(os error") => format!("{}: the system refused to run it", fallback),
        Some(l) => l.to_string(),
        None => fallback.to_string(),
    }
}

/// How talk works, as the person last chose it: click to talk unless they turned it off.
pub fn talk_kept() -> Talk {
    let said = state_dir().and_then(|d| std::fs::read_to_string(d.join("talk")).ok()).unwrap_or_default();
    if said.trim() == "off" {
        Talk::Off
    } else {
        Talk::Click
    }
}

fn talk_keep(t: Talk) {
    use std::os::unix::fs::DirBuilderExt;
    let Some(d) = state_dir() else { return };
    let _ = std::fs::DirBuilder::new().recursive(true).mode(0o700).create(&d);
    let _ = std::fs::write(d.join("talk"), if t == Talk::Off { "off\n" } else { "click\n" });
}

/// Whether a model answers, as the person last chose it on the model page: on unless they turned it off.
pub fn model_kept() -> bool {
    let said = state_dir().and_then(|d| std::fs::read_to_string(d.join("ask")).ok()).unwrap_or_default();
    said.trim() != "off"
}

fn model_keep(on: bool) {
    use std::os::unix::fs::DirBuilderExt;
    let Some(d) = state_dir() else { return };
    let _ = std::fs::DirBuilder::new().recursive(true).mode(0o700).create(&d);
    let _ = std::fs::write(d.join("ask"), if on { "on\n" } else { "off\n" });
}

/// A line of the exchange: the words asked of spark, then what it said.
#[derive(Clone, Debug, PartialEq)]
pub enum Sign {
    You,
    Done,
    Refused,
    Says,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Line {
    pub sign: Sign,
    pub text: String,
}

/// How far Left and Right move a sound or a video in the preview (#151).
pub const SEEK_SECONDS: f64 = 5.0;

/// A pick in progress: the view to go back to and how deep the stack was,
/// the provider and tool the file goes to, and the types offered. A folder
/// pick (#112) carries the step waiting for it, the argument it fills and
/// the words of the row that ends it ("move photo.png here").
#[derive(Clone, Debug, PartialEq)]
pub struct Picking {
    pub back: View,
    pub depth: usize,
    pub prov: usize,
    pub tool: String,
    pub types: Vec<String>,
    pub arguments: serde_json::Map<String, Value>,
    pub step: Option<Step>,
    pub field: String,
    pub what: String,
}

impl Picking {
    /// Keep the subject separate so a filename never has to be parsed out of a translated sentence.
    pub(crate) fn here(&self) -> String {
        match self.tool.as_str() {
            "files_copy" => spark_theme::lang::trf("copy %s here", &self.what),
            "files_move" => spark_theme::lang::trf("move %s here", &self.what),
            _ => format!("{} {} here", verb_of(&self.tool).to_lowercase(), self.what),
        }
    }
}

/// The longest the home's first rows have the Read bar, from the dialog's start.
const HOME_READ_MS: u128 = 10_000;

/// The page a click falls on: the view, the page of apps and of files, and whether a question is asked.
pub type ClickPage = (View, crate::apps::Page, crate::files::Page, std::mem::Discriminant<Mode>);

/// A click or a tap on a row (the click rule): its row's id, the page it fell on, when, and whether it acted.
pub struct LastClick {
    pub row: Option<String>,
    pub page: ClickPage,
    pub at: Instant,
    pub acted: bool,
    check: bool,
    /// Files keeps the original layout through a click burst, never the action or hit.
    file_anchor: Option<FileAnchor>,
}

#[derive(Clone)]
struct FileAnchor {
    // A resting pane scrolls to its selection in the terminal, but wraps no name.
    wrap: bool,
    checks: bool,
    lit: Option<usize>,
    id: Option<String>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum View {
    Home,
    Apps,
    Help,
    /// A part of help opened as a list (group six): a group of tasks, problems, keys, mouse and touch or voice, by its
    /// English name.
    HelpPart(String),
    /// The clone's README, read by help itself (#a4-help): its lines, as text.
    Readme,
    Conversation,
    /// A destination of the home that holds more than one section, or none (Settings).
    Dest(usize),
    Section(usize),
    /// A folder (or any rows resource) under a provider: its uri.
    Folder(usize, String),
    /// The steps of one row of a provider (its tool and its more), as a list: F9 on the row opens it (#112).
    Steps(usize),
    About,
    Models,
    /// How talk works: click to talk, or off.
    Talk,
    /// Settings > Connections: the tools the dialog talks to, and where the model runs.
    Connections,
    /// One file of a list, as large as the area allows (#120): the state is App::preview.
    Preview,
    /// Every thing of one kind a search from Home found for these words (#169).
    Found(Found, String),
}

/// How the person talks to the prompt. Holding a key waits for a spark that can finish a recording on
/// a signal; until then it is said, and not offered.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Talk {
    Click,
    Off,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Who {
    Person,
    Model,
    Undo,
}

/// A value shown before the provider says it (#183): a step's place in its list, a switch's state, a
/// setting kept (a palette: its row checked, the others not).
#[derive(Clone, Debug, PartialEq)]
pub enum Held {
    At(usize),
    On(bool),
    Checked,
    /// A screen's place in a map, in layout pixels (v0.167).
    Placed(String, (i32, i32)),
    /// A row on its way to another place in its list (v0.171): nothing of it is shown before the rows come back.
    Moved,
}

/// How long a value set in place is held over the rows read after its call came back.
const HOLD: Duration = Duration::from_millis(1500);

/// The person typed the undo word, in English or in their language.
fn said_undo(w: &str) -> bool {
    w.eq_ignore_ascii_case("undo") || w.eq_ignore_ascii_case(&spark_theme::lang::tr("undo"))
}

impl Who {
    pub fn word(&self) -> &'static str {
        match self {
            Who::Person => "person",
            Who::Model => "model",
            Who::Undo => "undo",
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Step {
    /// The operation's contract when its form or proposal began. Credentials
    /// keep this classification through schema refreshes and completion.
    pub contract: Option<Tool>,
    pub prov: usize,
    pub call: Call,
    pub who: Who,
    /// The step in words ("theme nord"): what a list of steps not run names. Never drawn as a line.
    pub line: String,
    /// Typed words made it, not a click: its receipt is said in the reply row (#196).
    pub typed: bool,
}

/// A list as it stood when a row's steps opened over it: its items, the row lit and where it was scrolled to.
pub struct Behind {
    pub items: Vec<Item>,
    pub lit: usize,
    pub scroll: usize,
}

/// The commands spark planned for words, in the input box where the words were typed, as spark's own
/// prompt puts a command in the line (#53): Enter runs them as they stand, a change makes them typed
/// words again, Esc drops them and gives back what was in the box.
#[derive(Clone, Debug, PartialEq)]
pub struct Staged {
    pub text: String,
    pub steps: Vec<Step>,
    pub draft: String,
    /// spark's plan in the window: each step's change to its row, none for an action (#a6-home-redesign, line 119).
    pub changes: Option<Vec<Option<crate::plan::Change>>>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Mode {
    Normal,
    /// A destructive step waits for the typed yes.
    Confirm(Step),
    /// An argument the row leaves to the person (a name; a password, masked).
    Ask {
        step: Step,
        field: String,
        masked: bool,
    },
    /// A code for the native pairing already started by the person.
    Pair {
        prov: usize,
        id: Value,
        message: String,
        kind: String,
    },
    /// A provider's elicitation: one flat field at a time.
    Elicit {
        prov: usize,
        id: Value,
        message: String,
        fields: Vec<(String, String)>,
        answers: Map<String, Value>,
        at: usize,
    },
    Listening,
    /// A model picked: Enter applies it, Esc keeps the one in use.
    Apply(String),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Helper {
    Apps(u64),
    /// spark's answer to a request, with the request's serial: an older one is dropped.
    Want(u64),
    /// spark's answer in words to the words asked (v0.130), with the request's serial.
    Chat(u64),
    /// The values spark read from the words for the one step found by them (v0.130), with the request's serial.
    Fill(u64),
    /// How close in meaning the words are to each row (v0.130), with the search's serial; 0 is the warm-up.
    Rank(u64),
    Models,
    ModelSet,
    Listen,
    Voice,
    Client,
    /// spark-shell's own minimize of the focused window, the dialog's (v0.134.3).
    Minimize,
    /// The docked keyboard brought and home fitted above it (#a5-touch-home); refused: the keypad.
    Dock,
    /// The docked keyboard home brought, gone, and home's size back.
    Undock,
}

/// What the app asks the outside world to do; main.rs runs each in a thread.
#[derive(Clone, Debug, PartialEq)]
pub enum Job {
    RunInput(Helper, Vec<String>, String),
    Run(Helper, Vec<String>),
    /// Semantic search (v0.130): the socket, the words (none to only make the rows' vectors), the rows' texts.
    Rank(Helper, String, String, Vec<String>),
    StopListening,
}

/// An explicit row selection, independent of the search results while typing.
#[derive(Clone, Debug)]
pub struct Target {
    pub view: View,
    pub provider: usize,
    pub id: String,
    pub text: String,
}

pub struct Provider {
    pub label: String,
    pub title: String,
    pub version: String,
    pub tools: Vec<Tool>,
    pub rows: Rows,
    pub ready: bool,
    pub dead: Option<String>,
    pub dirty: bool,
    pub reading: bool,
    pub last_read: Option<Instant>,
    pub read_id: Option<u64>,
    /// It checks its rows for changes: only while its rows are on screen (#37). The uri subscribed: its rows,
    /// or a list under it that changes by itself (running, v0.129).
    pub subscribed: Option<String>,
    /// It asked for the roots and has them: a read of a file under your home is answered from here on.
    pub rooted: bool,
}

impl Provider {
    pub fn new(label: &str) -> Provider {
        Provider {
            label: label.into(),
            title: String::new(),
            version: String::new(),
            tools: vec![],
            rows: Rows::default(),
            ready: false,
            dead: None,
            dirty: false,
            reading: false,
            last_read: None,
            read_id: None,
            subscribed: None,
            rooted: false,
        }
    }
}

/// What the command line chose (2.2 of the contract).
#[derive(Clone, Debug)]
pub struct Config {
    pub keys: crate::keys::Bindings,
    pub home: Option<String>,
    pub title: Option<String>,
    /// Whether the dialog draws its own band, the first row. Off where the window wears one.
    pub band: bool,
    pub close: bool,
    pub progress: bool,
    pub plus: bool,
    pub model: bool,
    pub talk: bool,
    pub attach: Vec<String>,
    pub spark_shell: String,
    pub spark: String,
    /// The folder of the transitions' piece in the palette in use (#122): open, wait and close.
    pub transitions: Option<String>,
    /// The socket of the semantic search (v0.130), when spark-shell serves it: the rows ranked by meaning.
    pub semantic: Option<String>,
    /// "show previews" (DIALOG_PREVIEWS=yes, #a6-home-redesign line 111): the panel and full screen show what a row
    /// shows by themselves. Off by default: it waits for Space.
    pub previews: bool,
}

impl Default for Config {
    fn default() -> Config {
        Config {
            keys: crate::keys::Bindings::default(),
            home: None,
            title: None,
            band: true,
            close: true,
            progress: true,
            plus: false,
            model: true,
            talk: true,
            attach: vec![],
            spark_shell: String::new(),
            spark: "spark".into(),
            transitions: None,
            semantic: None,
            previews: false,
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum Item {
    Apps(crate::apps::Line),
    /// A sum typed on Home: its answer, which Enter copies, or why it has none (#a5-calculator).
    Calc(crate::calc::Calc),
    /// A line of a page of files: the actions, a conflict's choices, a form.
    Files(crate::files::Line),
    Heading(String),
    Blank,
    Row(usize, usize),
    /// A row of the folder shown now.
    Folder(usize),
    /// A row of the page a list of values was opened from, where that page is a folder (time & language's time zone):
    /// App::values_from, the parent level full screen draws beside the list.
    Parent(usize),
    /// A row a provider found for the words typed at Home (a file by its name, a note by what it says): App::hits (#169).
    Hit(usize),
    /// The row that opens the rest of one kind a search from Home found, and how many more there are (#169).
    More(Found, usize),
    /// A step of the row whose steps are shown: its index among the row's tool and its more.
    StepOf(usize),
    /// A provider's step found by what the words mean (v0.130): the provider, the tool's name. Enter has spark read
    /// its values from the words, and asks for the ones they do not say.
    Step(usize, String),
    /// The row that ends a folder pick: the step lands in the folder shown (#112).
    Here,
    /// The row that asks spark the words typed (the dialog design notes): last among the matches, alone when nothing
    /// matches, so Enter asks; only while a model answers.
    Ask,
    /// A question's two rows (the dialog design notes, v0.127): the verb, which acts, and keep working, which lets the
    /// step go. The page stands in for the typed yes wherever a step is risky.
    Question(bool),
    /// A question's other answer, between the verb and keep working: an account's remove with its home folder deleted.
    QuestionOther,
    /// A row of help (the dialog design notes, v0.127): what you do, the key that does it, drawn as a chip, and the page
    /// its subject belongs to, which Enter opens; none for a reference row, drawn muted (#a4-help-rework).
    Key(String, String, Option<crate::help::Go>),
    /// A row of help that opens a page (#a4-help): its index among help::opens(), its words as drawn, and its key where
    /// the task is one key (#a4-help-rework).
    HelpGo(usize, String, String),
    Model(usize),
    /// A part of help, a row that opens it as a list (group six): its English name.
    HelpPart(String),
    /// A fact: a name and its value, nothing to set (help's "voice | not set up").
    Fact(String, String),
    /// A muted line under a page's title.
    Note(String),
    /// A destination of the home.
    Dest(usize),
    /// A row of Settings: its index in SETTINGS.
    Setting(usize),
    /// A line of the exchange as drawn: its sign, the words, the first of its lines.
    Said(Sign, String, bool),
    /// A way to talk.
    TalkOpt,
    /// Asking: a model answers (true), or off.
    ModelOpt,
    /// A section's name over its rows, where a view holds more than one section.
    Title(String),
    /// A line that says something and opens nothing: (words, muted).
    Text(String, bool),
    /// A provider the dialog talks to, in Connections.
    Provider(usize),
    /// Connections' row that opens the models.
    OpenModels,
    /// A section's page a level below the page shown, as one row that opens it: the firewall on network.
    Below(usize),
    /// A step of spark's plan, waiting: its place among the plan's steps (#a6-home-redesign, line 119).
    Planned(usize),
    /// The row that puts back what a plan changed (line 120).
    PlanUndo,
    /// A page no row leads to, found by the line (#a6-home-redesign, line 125).
    Sub(crate::subpages::Sub),
    /// Where the model runs: 0 the one in use (this computer, or the server spark is a client of);
    /// 1 the ones to come (another server, a cloud provider), shown and not offered.
    Conn(usize),
}

pub struct App {
    /// A test's record of each section read (#378): sent, answered, timed out. None unless the test hook is on.
    pub read_log: Option<Vec<String>>,
    pub prompts: crate::interaction::Prompts,
    pub apps: crate::apps::State,
    /// Files' own state over the folder list: checks, pages, the other pane, a batch (crate::files).
    pub files: crate::files::State,
    /// The notes folder while the notes page shows files' view of it: the floor no list, key or pick goes above (crate::notes).
    pub notes_floor: Option<String>,
    /// The display section's: the screen chosen in its map, a drag of one, a change on trial (crate::display).
    pub display: crate::display::State,
    pub window_focused: bool,
    /// The request spark is answering now; an older reply is dropped.
    pub want_serial: u64,
    pub target: Option<Target>,
    pub cfg: Config,
    pub providers: Vec<Provider>,
    pub servers: Vec<Server>,
    pub view: View,
    /// The views behind this one: Esc goes back through them.
    pub came_from: Vec<View>,
    navigation: Vec<(View, usize, bool, usize, i32)>,
    /// The folder shown now: its provider, its uri, its rows once read.
    pub folder: Option<(usize, String, Rows)>,
    /// The row whose steps are shown (View::Steps), as it was when F9 opened them.
    pub steps_row: Option<model::Row>,
    /// The list those steps were opened from, as it stood: it stays beside them where the window holds both.
    pub behind: Option<Behind>,
    /// The lit row's actions open on the right of the window (#a6-home-redesign, line 104).
    pub panel: Option<crate::panel::Panel>,
    /// The panel shows what its row shows, asked for with Space (line 110).
    pub panel_shows: bool,
    /// The row whose names are shown as a list (v0.190), with its provider: what VALUES lists.
    pub values_row: Option<(usize, model::Row)>,
    /// The folder a list of values was opened from, its uri and its rows: the level above the list.
    pub values_from: Option<(String, Rows)>,
    /// The title of each page left for a page under it, by its uri: the path line's parent (group five).
    pub folder_titles: std::collections::HashMap<String, String>,
    /// The heading shown alone in the workspace place (the dialog design notes).
    pub ws_filter: Option<String>,
    /// Plus is picking a file: the view to go back to and how deep the stack was.
    pub attaching: Option<(View, usize)>,
    /// The file the next want carries (`spark-shell want --attach`).
    pub attachment: Option<String>,
    /// A row's pick is choosing a file for a tool of its own provider (the wallpaper's picture).
    pub picking: Option<Picking>,
    /// The rows of a page left for a pick of a file, shown again on the way back while they are read again: the
    /// page stood blank the second its provider took (v0.172).
    pub left_rows: Option<(usize, String, Rows)>,
    /// Today, (year, month, day), the machine's own clock: the calendar's today.
    pub today: Option<(i32, u32, u32)>,
    /// The clock's words as the header has them (the day, a middle dot, then 19:21): the Calendar's time in the layout in pixels.
    pub clock: String,
    /// The calendar's month, as months from this one.
    pub month_offset: i32,
    pub monday_first: bool,
    pub mode: Mode,
    /// The draft; a newline in it is Shift+Enter's, never a send.
    pub input: String,
    /// The cursor in the draft, in characters.
    pub cursor: usize,
    /// The name a rename offered, while it stands lit in the prompt (App::offer_name).
    pub name_lit: Option<String>,
    /// The color being picked for a step that asks for one (v0.172): its strips stand in place of the page.
    pub picker: Option<crate::picker::Picker>,
    /// The secure keypad under the line, for a person with a touchscreen alone (A2): up once the line is tapped,
    /// or clicked for a hidden answer; each question starts without it.
    pub keypad: crate::keypad::Keypad,
    /// What the keypad came up for (App::pad_key): another question or page, or the request line again after a
    /// question, starts without it. A key, never the question's answers.
    keypad_for: Option<(u8, String, View)>,
    /// The press being handled is a finger's: the window says so before its button.
    pub finger: bool,
    /// The press being let go is a finger's long press on a row (the click rule): it lights the row and opens its
    /// actions, and never runs it.
    pub long_press: bool,
    /// The docked keyboard home brought for a plain field, and whether one can come here (spark-shell and sway).
    pub dock: Dock,
    pub dock_able: bool,
    /// An undock asked for whose answer has not come: the window's end runs it itself, as no job outlives it.
    pub undock_owed: bool,
    /// A line of the face in pixels, as the last frame drew it: the room the docked keyboard leaves is counted in it.
    pub line_px: f64,
    /// Requests from this window only. Forms and confirmations never enter here.
    prompt_history: VecDeque<String>,
    history_at: Option<usize>,
    history_draft: Option<(String, usize, Option<Target>)>,
    /// The draft kept while the prompt takes a yes, an argument or an answer for a provider.
    pub stash: Option<String>,
    /// The words and the file of the request in flight, given back if it fails.
    pub pending: Option<(String, Option<String>)>,
    /// Focus: the list (true) or the prompt (false); sel is the row in the list.
    pub in_list: bool,
    pub sel: usize,
    pub exchange: Vec<Line>,
    /// The reply row under the key row: the last receipt, refusal or note (#196).
    pub reply: Option<Reply>,
    /// The reply as the clock last saw it, and since when: a receipt leaves after RECEIPT_STAYS.
    reply_seen: Option<(Reply, Instant)>,
    pub undo: Option<Step>,
    /// The removals' undos behind the one at hand, the newest last. Never one here with none at hand.
    pub older: Vec<Older>,
    /// The undo under way is the person's own key or click, never typed, said or planned.
    undo_own: bool,
    pub queue: VecDeque<Step>,
    /// The commands spark planned, waiting in the input box for Enter (#53).
    pub staged: Option<Staged>,
    /// What spark's page shows after a plan ran or an answer came (#a6-home-redesign, lines 120 and 122).
    pub spark_said: Option<crate::plan::Said>,
    pub running: Option<(usize, u64, Step)>,
    /// A step was refused because another still runs: set by that refusal, read by the Enter that asked for it.
    waited: bool,
    /// The dialog stepped aside for a step that puts a window in front: main.rs makes the window clear
    /// while this holds, and solid again when it ends (#196).
    pub hidden: bool,
    /// The app home opened is in front: main.rs puts home away, once.
    pub stow: bool,
    /// A launch no window has confirmed, and until when the focus leaving home is taken for that app's window.
    pub launch_wait: Option<Instant>,
    /// The last click or tap on a row (the click rule): a second within DOUBLE_CLICK acts only on it.
    pub last_click: Option<LastClick>,
    pub busy_since: Option<Instant>,
    pub frame: u64,
    /// The theme's glyph family (#248): its signs, and the frames of every wait. GLYPH_FAMILY at the start, and a
    /// theme step's palette after a change.
    pub glyphs: crate::glyphs::Glyphs,
    /// Every model spark lists: (name, serving | downloaded | -).
    pub models: Vec<(String, String)>,
    pub model_name: Option<String>,
    /// Each model's size, the memory it takes and its score, by its name, as `spark model list --porcelain` says them.
    pub model_info: std::collections::HashMap<String, [String; 3]>,
    /// Where the model runs: None this computer, else the spark server's address (`spark client`).
    pub server: Option<String>,
    pub voice_on: bool,
    pub talk: Talk,
    /// Whether a model answers: the model page's choice, kept across runs (the dialog design notes).
    pub model_on: bool,
    /// Esc stopped the listening: what comes back is not said.
    pub listen_cancelled: bool,
    /// The window's size in cells, as the terminal says.
    pub size: (u16, u16),
    /// What spark or the machine is asked for and has not answered: the words (think), a model switch (swell).
    pub wait: Option<Work>,
    pub jobs: Vec<Job>,
    pub quit: Option<i32>,
    pub opened: bool,
    asks_this_call: usize,
    asks: VecDeque<Instant>,
    pub chip_focus: Option<usize>,
    pub about_idx: Option<usize>,
    /// How far the content area is scrolled by Page Up and Page Down.
    pub scroll: usize,
    /// A theme step's palette, for main.rs to repaint the window with: the colors came in the
    /// environment at start, and a new palette must not wait for the dialog to be opened again.
    pub palette: Option<Map<String, Value>>,
    /// The view the providers were last fitted to (follow_view).
    pub last_view: Option<View>,
    /// The row a value was just changed on: the light stays on it while the list around it changes
    /// (the receipt and the Undo row come in above it), until a key moves it.
    pub keep_lit: Option<String>,
    /// A page just opened that lights its row in use once its rows are read: wi-fi's network, bluetooth's device.
    pub arrive: Option<usize>,
    /// Where the bar stood when a question's page opened (its sel, in the list or not): put back when the question
    /// is answered or let go, so keep working comes back to the row it was asked from (v0.129).
    pub question_back: Option<(usize, bool)>,
    /// Words typed, then the down arrow or a click: the keys are the list's, so Space checks the lit file (#163).
    pub list_keys: bool,
    /// The dialog is drawn by the layout in pixels (scene.rs), in a window of its own: the lists are single
    /// spaced, since the layout spaces its rows itself; home keeps a row lit at the empty line; an app's details
    /// can stand beside the list. main.rs sets it.
    pub pixels: bool,
    /// The window is wide enough for an app's details beside the list. main.rs sets it.
    pub pane_fits: bool,
    /// The grid is drawn inside the layout in pixels, which has less than the window to give it. main.rs sets it.
    pub framed: bool,
    /// The window is wide (scene::wide): the lit app or file stands beside its list without being asked for.
    pub wide: bool,
    /// The details beside the list of apps were opened by the window being wide: they close when it is no longer.
    pub pane_wide: bool,
    /// The window holds two panes of files and the lit file's page beside them (scene::wide3).
    pub wide3: bool,
    /// The window holds full screen's two columns, a turned screen's (scene::columns::count): files shows the lit
    /// item's sheet beside the list by itself (group six).
    pub tall2: bool,
    /// The families a typeface's specimen was asked for, each with the width of its letters in this window's text;
    /// none where no font here is the family's own, and the value is its word. main.rs fills it.
    pub faces: std::collections::HashMap<String, Option<f64>>,
    /// The details beside the list of files were opened by the window's width: they close when it no longer holds
    /// them.
    pub files_pane_wide: bool,
    /// The preview shown (View::Preview): the list it came from, the file, its page (#120).
    pub preview: Option<Preview>,
    /// A file handed to home to view (xdg-open, goto.rs): its whole path, waiting until the files can read it.
    pub viewing: Option<String>,
    /// The files whose Enter gave home's own view (lib/launch.py: a script or text no app shows, or one its app would
    /// run): in that view Enter does nothing more, so it is dimmed there.
    pub viewed_here: std::collections::HashSet<String>,
    /// The README help read, its lines as text, for View::Readme (#a4-help).
    pub readme: Vec<String>,
    /// A sound's play or stop on its way: its request and its call, audited when it answers.
    quiet: Vec<(u64, usize, Call)>,
    /// A row's watch on its way (#a4-archive-jobs): its request and provider, one at a time, and when the last was asked.
    watching: Option<(u64, usize)>,
    watched: Option<Instant>,
    /// A value being set in place (#183): the request, its provider, its row and the call.
    setting: Option<(u64, usize, String, Call)>,
    /// The values wanted while one was being set, the last one for each row only.
    set_next: Vec<(usize, String, Call)>,
    /// Values shown before the provider's rows say them: kept over every rows read until a moment after
    /// the last one was set, so a read that left before it never shows the old value again.
    pub(crate) held: Vec<(usize, String, Held, Option<Instant>)>,
    /// The transition playing, and since when (#122); main.rs moves it on and draws it.
    pub motion: Option<(Reel, Instant)>,
    /// When the dialog started: the home's first rows have the Read bar until HOME_READ_MS from it.
    born: Instant,
    /// The transitions are loaded: Esc that closes the dialog plays the close first.
    pub films: bool,
    /// The transitions to read again, a theme step having changed them (#126): a folder, or None for none.
    pub films_want: Option<Option<String>>,
    /// A text page's count as last drawn: how far right goes (the area decides it, so ui.rs does).
    pub preview_pages: usize,
    /// The rows the providers found for the words in hits_for: the files by name, the notes by what they say (#169).
    pub hits: Vec<(usize, model::Row)>,
    pub hits_for: String,
    /// When the words typed at Home last changed, until the providers are asked about them, and the words asked.
    pub search_at: Option<Instant>,
    pub search_sent: String,
    /// Semantic search (v0.130): the words ranked last and their meaning matches, the closest first.
    pub meaning: Option<(String, Vec<(f32, Item)>)>,
    /// The search waiting for its scores: its serial, its words, and the rows sent, in the order the scores come.
    pub rank_sent: Option<(u64, String, Vec<Item>)>,
    pub rank_serial: u64,
    /// What each thing in rank_sent and in meaning is known by when the rows change under it: a row's id, an app's,
    /// none for a place, a setting or a step (anchor()).
    rank_anchors: Vec<String>,
    meaning_anchors: Vec<String>,
    /// The rows' vectors were asked for once, ahead of the first words.
    pub warmed: bool,
    /// The step whose values spark reads from the words (v0.130): its provider and its tool's name.
    pub filling: Option<(usize, String)>,
    /// The list's column widths and its right edge as last drawn, and the view they are for: held while the view
    /// stays, so a longer name or state moves no column back and forth (#196). ui.rs keeps it as it draws.
    cols_held: std::cell::RefCell<Option<(View, Vec<usize>, u16)>>,
}

/// A desktop key row is the one a task names: the task holds its English words, the row says them in the person's
/// language.
fn key_row_is(r: &model::Row, words: &str, tr: &dyn Fn(&str) -> String) -> bool {
    r.text == tr(words)
}

/// A layout row is a saved layout: by its id, or by its group, which the row says in the person's language.
fn saved_layout(r: &model::Row, tr: &dyn Fn(&str) -> String) -> bool {
    r.id.starts_with("layout:open ") || r.group.as_deref() == Some(tr("layouts").as_str())
}

/// The page a module's "its settings" step names (#a5-bar-module-row); none for any other call, or one spark made
/// with no page, which goes to the provider as the bar's settings verb.
fn module_page(call: &Call) -> Option<String> {
    (call.name == MODULE_SETTINGS)
        .then(|| call.arguments.get("page")?.as_str().map(str::to_string))
        .flatten()
}

/// The view a name opens: home's own places, the bar's clock (the Calendar), else the section of that
/// provider; none for a name nothing here answers to. The start's --home and a bar click share it.
fn view_named(providers: &[Provider], name: &str) -> Option<View> {
    match name {
        "apps" => Some(View::Apps),
        "about" => Some(View::About),
        "chat" | "spark" => Some(View::Conversation),
        "help" => Some(View::Help),
        "clock" | "reminders" => Some(View::Dest(CALENDAR_DEST)), // the bar's clock opens the Calendar
        "window" | "layout" => Some(View::Dest(WORKSPACE_DEST)),
        h => providers.iter().position(|p| p.label == h).map(View::Section),
    }
}

/// The steps that make a new thing in a place (a note, a reminder): the row that offers one wears the New key, which
/// does it there (v0.169), as F7 makes a folder among files.
const NEW_STEPS: [&str; 2] = ["notes_new", "reminders_add"];

/// The step that opens the page of a bar module's own settings (#a5-bar-module-row): the dialog goes there itself,
/// so Esc comes back to the module's row. Its "page" argument names the page, from the bar's table.
const MODULE_SETTINGS: &str = "bar_settings";

/// The open key worn by each module's "its settings" step, so the actions show it (#a5-bar-module-row).
fn key_settings_steps(rows: &mut [model::Row], key: &str) {
    if key.is_empty() {
        return;
    }
    for c in rows
        .iter_mut()
        .flat_map(|r| r.more.iter_mut())
        .filter(|c| c.name == MODULE_SETTINGS && c.key.is_none())
    {
        c.key = Some(key.to_string());
    }
}

impl App {
    /// A provider's rows as a read gives them their keys: new, a setting's open and the removal's key, each worn by its
    /// step. A test or a picture that sets rows by hand calls it so its rows show what a read's show.
    pub fn key_rows(&self, rows: &mut [model::Row]) {
        key_new_rows(rows, self.cfg.keys.label(HintKey::New));
        key_settings_steps(rows, self.cfg.keys.label(HintKey::Open));
        key_removals(rows, self.cfg.keys.label(HintKey::Delete));
    }
}

/// The removal key worn by each row's own removal, so its actions show it: Delete, which removes the lit row whenever
/// the list has the keys (a bluetooth device's forget, the designer, 2026-12-25); F8 still does.
fn key_removals(rows: &mut [model::Row], key: &str) {
    if key.is_empty() {
        return;
    }
    for r in rows.iter_mut() {
        let Some(own) = r.delete.clone() else { continue };
        if let Some(c) = r.more.iter_mut().find(|c| c.name == own.name && c.arguments == own.arguments) {
            c.key = Some(key.to_string());
        }
    }
}

/// A timer's time left in the words src/timer.sh's timer_words_left says on the bar: minutes until the last minute,
/// then seconds.
fn time_left(seconds: u64) -> String {
    let words = if seconds > 60 {
        spark_theme::lang::tr("%s min").replacen("%s", &seconds.div_ceil(60).to_string(), 1)
    } else {
        spark_theme::lang::tr("%s s").replacen("%s", &seconds.to_string(), 1)
    };
    spark_theme::lang::tr("%s left").replacen("%s", &words, 1)
}

/// A stopwatch's time run, as src/timer.sh's timer_clock says it: 05:09, or 1:05:09 from an hour.
fn stopwatch_clock(s: u64) -> String {
    if s >= 3600 {
        format!("{}:{:02}:{:02}", s / 3600, s % 3600 / 60, s % 60)
    } else {
        format!("{:02}:{:02}", s / 60, s % 60)
    }
}

fn key_new_rows(rows: &mut [model::Row], key: &str) {
    if key.is_empty() {
        return;
    }
    for r in rows
        .iter_mut()
        .filter(|r| r.key.is_none() && r.tool.as_ref().is_some_and(|t| NEW_STEPS.contains(&t.name.as_str())))
    {
        r.key = Some(key.to_string());
    }
}

/// A window's name and title are labels, lowercase (the dialog design notes); here rather than at the provider, which has
/// no lowercase past ASCII.
fn lower_titles(rows: &mut [model::Row]) {
    for r in rows.iter_mut().filter(|r| r.tool.as_ref().is_some_and(|t| t.name == "window_focus")) {
        r.text = r.text.to_lowercase();
        r.columns.iter_mut().for_each(|c| *c = c.to_lowercase());
        if let Some(w) = r.wide.as_mut() {
            w.iter_mut().for_each(|c| *c = c.to_lowercase());
        }
        r.line = r.line.as_ref().map(|l| l.to_lowercase());
    }
}

impl App {
    pub fn new(cfg: Config, labels: &[String]) -> App {
        let providers: Vec<Provider> = labels.iter().map(|l| Provider::new(l)).collect();
        let about_idx = providers.iter().position(|p| p.label == "about");
        let view = cfg.home.as_deref().and_then(|h| view_named(&providers, h)).unwrap_or(View::Home);
        let came_from: Vec<View> = if matches!(view, View::About | View::Help) { vec![View::Home] } else { vec![] }; // opened on the about (the first desktop start): Esc gives the list back
        App {
            read_log: None,
            prompts: Default::default(),
            apps: crate::apps::State::default(),
            files: crate::files::State::default(),
            notes_floor: None,
            display: Default::default(),
            window_focused: true,
            want_serial: 0,
            target: None,
            cfg,
            providers,
            servers: vec![],
            view,
            came_from,
            navigation: vec![],
            folder: None,
            attaching: None,
            attachment: None,
            picking: None,
            today: None,
            clock: String::new(),
            month_offset: 0,
            monday_first: false,
            mode: Mode::Normal,
            input: String::new(),
            cursor: 0,
            name_lit: None,
            picker: None,
            keypad: crate::keypad::Keypad::default(),
            keypad_for: None,
            finger: false,
            long_press: false,
            dock: Dock::Off,
            undock_owed: false,
            dock_able: std::env::var_os("SWAYSOCK").is_some(),
            line_px: 20.0,
            left_rows: None,
            prompt_history: VecDeque::new(),
            history_at: None,
            history_draft: None,
            stash: None,
            pending: None,
            in_list: false,
            sel: 0,
            exchange: vec![],
            reply: None,
            reply_seen: None,
            undo: None,
            older: vec![],
            undo_own: false,
            queue: VecDeque::new(),
            staged: None,
            spark_said: None,
            running: None,
            waited: false,
            hidden: false,
            stow: false,
            launch_wait: None,
            last_click: None,
            busy_since: None,
            frame: 0,
            glyphs: crate::glyphs::STONE,
            models: vec![],
            model_info: std::collections::HashMap::new(),
            model_name: None,
            server: None,
            voice_on: false,
            talk: talk_kept(),
            model_on: model_kept(),
            listen_cancelled: false,
            size: (WIDTH, HEIGHT),
            wait: None,
            jobs: vec![],
            quit: None,
            opened: false,
            asks_this_call: 0,
            asks: VecDeque::new(),
            chip_focus: None,
            about_idx,
            scroll: 0,
            palette: None,
            last_view: None,
            keep_lit: None,
            arrive: None,
            question_back: None,
            list_keys: false,
            pixels: false,
            pane_fits: false,
            framed: false,
            wide: false,
            pane_wide: false,
            wide3: false,
            tall2: false,
            faces: Default::default(),
            files_pane_wide: false,
            preview: None,
            viewing: None,
            viewed_here: Default::default(),
            readme: Vec::new(),
            quiet: vec![],
            watching: None,
            watched: None,
            setting: None,
            set_next: vec![],
            held: vec![],
            motion: None,
            born: Instant::now(),
            films: false,
            films_want: None,
            preview_pages: 1,
            steps_row: None,
            panel: None,
            panel_shows: false,
            behind: None,
            values_row: None,
            values_from: None,
            folder_titles: Default::default(),
            ws_filter: None,
            hits: vec![],
            hits_for: String::new(),
            search_at: None,
            search_sent: String::new(),
            meaning: None,
            rank_sent: None,
            rank_serial: 0,
            rank_anchors: vec![],
            meaning_anchors: vec![],
            warmed: false,
            filling: None,
            cols_held: std::cell::RefCell::new(None),
        }
    }

    /// A list's column widths and right edge, never narrower than they were drawn in this view: they grow once for a
    /// longer value and then stand still (#196).
    pub fn held_columns(&self, widths: Vec<usize>, right: u16) -> (Vec<usize>, u16) {
        let mut held = self.cols_held.borrow_mut();
        // Files budgets the remaining width for names, so a resize must release its old measurements.
        let (w, r) = match held
            .as_ref()
            .filter(|(v, _, edge)| *v == self.view && (*edge == right || self.files_pane_view().is_none()))
        {
            Some((_, old, r0)) => {
                let n = widths.len().max(old.len());
                let w = (0..n)
                    .map(|k| widths.get(k).copied().unwrap_or(0).max(old.get(k).copied().unwrap_or(0)))
                    .collect();
                (w, right.max(*r0))
            }
            None => (widths, right),
        };
        *held = Some((self.view.clone(), w.clone(), r));
        (w, r)
    }

    pub fn say(&mut self, sign: Sign, text: &str) {
        let text = text.lines().map(scrub).collect::<Vec<_>>().join("\n");
        if text.is_empty() {
            return;
        }
        self.exchange.push(Line { sign, text });
        let n = self.exchange.len();
        if n > 200 {
            self.exchange.drain(..n - 200);
        }
    }

    /// The reply row says this, in place of what it said before (#196).
    pub fn reply(&mut self, mark: Mark, text: &str) {
        self.reply = Some(Reply::new(mark, text));
    }

    /// A refusal, in the reply row.
    pub fn refuse(&mut self, text: &str) {
        self.reply(Mark::Refused, text);
    }

    /// The commands spark planned are in the box as they came: Enter runs them (#53).
    pub fn staged_now(&self) -> bool {
        self.staged.as_ref().is_some_and(|s| s.text == self.input)
    }

    /// What the list is searched by: the words typed, never the commands spark put in the box, and never a value
    /// being typed in answer: for a step (a color's hex matched no row, so the page emptied at the first letter), a
    /// pairing code or a provider's question. At home such a value, a password among them, went to the files' and
    /// the notes' search once typing rested (v0.172).
    pub(crate) fn query(&self) -> &str {
        if self.staged_now() || matches!(self.mode, Mode::Ask { .. } | Mode::Pair { .. } | Mode::Elicit { .. }) {
            ""
        } else {
            &self.input
        }
    }

    /// Work you asked for: a step, a request, a recording, or the rows of the place you opened while
    /// they come. The providers' first rows at open come quietly (#37).
    pub fn busy(&self) -> bool {
        (self.view == View::Apps && self.apps.pending.is_some())
            || self.running.is_some()
            || self.wait.is_some()
            || matches!(self.mode, Mode::Listening)
            || self.shown().iter().any(|&p| self.providers[p].reading && !self.providers[p].ready)
            || self.folder_coming().is_some()
            || self.servers.iter().any(|s| s.pending.values().any(|p| p.kind == Kind::Page))
            || self.view_wait().is_some()
    }

    /// A page shown beside a list is on its way (a theme's picture, a file's): its box shows the bar until it comes
    /// (v0.174), and the frames go on for it.
    pub fn page_coming(&self) -> bool {
        self.pixels && self.files.peek_asked.is_some() && self.files.peek.as_ref().is_some_and(|pk| pk.page.is_none())
    }

    /// Spark works on words, or the home's first rows are still coming after the open. progress() is every wait the
    /// indicator shows: these, a step, a page, a place's rows.
    pub fn thinking(&self) -> bool {
        self.wait.is_some() || self.home_reading()
    }

    /// The motion of those two waits: spark's reply is think, its model loading is swell, the home's rows are read.
    pub fn work(&self) -> Work {
        self.wait.unwrap_or(if self.home_reading() { Work::Read } else { Work::Think })
    }

    /// The one progress indicator (2026-12-04): what the dialog waits on now, as its motion and the action's name, once
    /// the wait is felt. It stands at the top right in a window and full screen; the status row says results alone. A
    /// new slow action is found here and draws nothing of its own.
    pub fn progress(&self) -> Option<(Work, String)> {
        let felt = |t: Instant| t.elapsed() >= crate::ui::LAUNCH_FELT;
        if let (Some((_, op)), Some(since)) = (&self.apps.pending, self.apps.pending_since) {
            if op == "launch" && felt(since) && !self.apps.pending_name.is_empty() {
                return Some((Work::March, format!("opening {}", self.apps.pending_name)));
            }
        }
        if let Some(b) = &self.files.batch {
            if self.running.is_some() && b.current.is_some() && felt(b.since) {
                return Some((Work::March, b.march()));
            }
        }
        // a step under way, unless it waits on the person (a password, a pairing code) or put a window in front
        let asking = matches!(self.mode, Mode::Ask { .. } | Mode::Pair { .. });
        if let Some((p, id, step)) = self.running.as_ref().filter(|_| !asking && !self.hidden) {
            if self.servers.iter().find(|s| s.idx == *p).and_then(|s| s.asked_at(*id)).is_some_and(felt) {
                let words = if step.line.trim().is_empty() {
                    self.step_words(&step.call)
                } else {
                    step.line.clone()
                };
                return Some((Work::Steps, words));
            }
        }
        if let Some(words) = self.view_wait() {
            return Some((Work::March, words));
        }
        if let Some(w) = self.wait {
            return Some((w, spark_theme::lang::tr(if w == Work::Swell { "loading the model" } else { "thinking" })));
        }
        if self.home_reading() && felt(self.born) {
            return Some((Work::Read, spark_theme::lang::tr("loading home")));
        }
        if let Some((name, since)) = self.folder_coming() {
            if felt(since) {
                return Some((Work::Read, spark_theme::lang::trf("loading %s", &name)));
            }
        }
        let first = self.shown().into_iter().find(|&p| {
            let prov = &self.providers[p];
            prov.reading && !prov.ready && felt(prov.last_read.unwrap_or(self.born))
            // the first reads go at the open
        });
        first.map(|_| (Work::Read, spark_theme::lang::trf("loading %s", &self.title())))
    }

    /// Whether each tick draws a frame: while the progress indicator stands, so it comes the moment a wait is felt
    /// and its bar moves (nothing else wakes the dialog then: a slow folder, a place's rows or a step showed no
    /// indicator, v0.188.1), while spark works or the home's first rows come, and while a page beside a list is on its way.
    pub fn redraws(&self) -> bool {
        let shown = self.cfg.progress
            && (self.thinking() || self.view == View::Apps && self.apps.pending.is_some() || self.files.batch.is_some() || self.progress().is_some());
        shown || self.view_wait().is_some() || self.page_coming()
    }

    /// The folder on screen while its rows have not come yet (System > Software, a big folder of files): its name and
    /// when it was asked. A folder read again while its rows stand is no wait.
    fn folder_coming(&self) -> Option<(String, Instant)> {
        let View::Folder(p, uri) = &self.view else { return None };
        if matches!(&self.folder, Some((fp, fu, _)) if fp == p && fu == uri) {
            return None;
        }
        let since = self.servers.iter().find(|s| s.idx == *p)?.folder_asked()?;
        let name = self.providers[*p]
            .rows
            .rows
            .iter()
            .find(|r| r.children.as_deref() == Some(uri.as_str()))
            .map(|r| r.text.clone());
        Some((name.filter(|n| !n.trim().is_empty()).unwrap_or_else(|| self.title()), since))
    }

    /// The home on screen, its open played, a provider's first rows still coming: for up to HOME_READ_MS from the
    /// dialog's start, so a provider that never answers does not hold the bar.
    fn home_reading(&self) -> bool {
        self.view == View::Home && self.motion.is_none() && !self.home_ready() && self.born.elapsed().as_millis() < HOME_READ_MS
    }

    /// The providers whose rows the view on screen shows: they check for changes while it does (#37).
    pub fn shown(&self) -> Vec<usize> {
        match &self.view {
            View::Section(p) => self.with_page(*p),
            View::Folder(p, _) | View::Steps(p) => vec![*p],
            View::Dest(d) if *d != SETTINGS_DEST => self.dest_sections(*d),
            _ => vec![],
        }
    }

    /// What provider i is subscribed to while it is on screen: a list that changes by itself when that list is
    /// the folder on screen, else its rows.
    fn watch_uri(&self, i: usize) -> String {
        match &self.view {
            View::Folder(p, uri) if *p == i && WATCHED_LISTS.contains(&uri.as_str()) => uri.clone(),
            _ => format!("spark-shell://{}/rows", self.providers[i].label),
        }
    }

    /// Subscribe what is on screen, unsubscribe what left it; the rows of a place just opened read
    /// again when they are older than a few seconds, and the home's states when it comes back (#37).
    fn follow_view(&mut self, now: Instant) {
        let shown = self.shown();
        for i in 0..self.providers.len() {
            let want = shown.contains(&i).then(|| self.watch_uri(i));
            let have = self.providers[i].subscribed.clone();
            let (ready, dead) = (self.providers[i].ready, self.providers[i].dead.is_some());
            if dead || !ready || want == have {
                continue;
            }
            if self.providers[i].label == "firewall" && have.is_some() {
                if let Some(id) = self.providers[i].read_id.take() {
                    if let Some(s) = self.server(i) {
                        if s.pending.remove(&id).is_some() {
                            s.notify("notifications/cancelled", json!({"requestId": id, "reason": "the firewall view closed"}));
                        }
                    }
                }
                self.providers[i].reading = false;
                self.providers[i].dirty = false;
            }
            // the old uri let go first: a provider watches one thing at a time
            for (method, uri) in [("resources/unsubscribe", &have), ("resources/subscribe", &want)] {
                if let (Some(uri), Some(s)) = (uri, self.server(i)) {
                    s.request(method, json!({"uri": uri}), Kind::Subscribe, mcp::T_LIST);
                }
            }
            self.providers[i].subscribed = want.clone();
            let old = self.providers[i].label == "firewall" || self.providers[i].last_read.map(|t| now.duration_since(t) >= STALE).unwrap_or(true);
            if want.is_some() && have.is_none() && old && !self.providers[i].reading {
                self.read(i);
            }
        }
        if self.view == View::Home && self.last_view.as_ref() != Some(&View::Home) {
            for i in 0..self.providers.len() {
                let p = &self.providers[i];
                if HOME_STATES.contains(&p.label.as_str())
                    && p.ready
                    && !p.reading
                    && p.dead.is_none()
                    && p.last_read.map(|t| now.duration_since(t) >= STALE).unwrap_or(true)
                {
                    self.read(i);
                }
            }
        }
        self.last_view = Some(self.view.clone());
    }

    // ---- the providers

    /// After each server is attached: initialize it.
    pub fn start(&mut self) {
        for s in self.servers.iter_mut() {
            s.request("initialize", mcp::init_params(), Kind::Init, mcp::T_INIT);
        }
        for i in 0..self.providers.len() {
            self.providers[i].reading = true;
        }
        if self.cfg.model {
            self.jobs.push(Job::Run(
                Helper::Models,
                vec![self.cfg.spark.clone(), "model".into(), "list".into(), "--porcelain".into()],
            ));
        }
        if self.cfg.model {
            self.jobs.push(Job::Run(Helper::Client, vec![self.cfg.spark.clone(), "client".into()]));
        }
        if self.cfg.talk {
            self.jobs.push(Job::Run(Helper::Voice, vec![self.cfg.spark.clone(), "voice".into()]));
        }
    }

    pub(crate) fn server(&mut self, idx: usize) -> Option<&mut Server> {
        self.servers.iter_mut().find(|s| s.idx == idx && s.alive)
    }

    pub(crate) fn read(&mut self, idx: usize) {
        // Firewall discovery is quiet. Only its visible subscription opens
        // native authentication; late notifications cannot reopen that scope.
        if self.providers[idx].label == "firewall" && (!self.shown().contains(&idx) || self.providers[idx].subscribed.is_none()) {
            self.providers[idx].dirty = false;
            return;
        }
        let uri = format!("spark-shell://{}/rows", self.providers[idx].label);
        let sent = self
            .server(idx)
            .and_then(|s| s.request("resources/read", json!({"uri": uri}), Kind::Read, mcp::T_READ));
        if let Some(id) = sent {
            self.providers[idx].reading = true;
            self.providers[idx].read_id = Some(id);
            self.providers[idx].dirty = false;
            self.providers[idx].last_read = Some(Instant::now());
            self.note_read("sent", idx, id);
        } else {
            self.providers[idx].reading = false;
        }
    }

    /// One line of the test's read record: wall-clock ms, what happened, the section's label, the request's id, and
    /// the ms since it was sent. Structure only, as the test state.
    pub(crate) fn note_read(&mut self, what: &str, idx: usize, id: u64) {
        let Some(log) = self.read_log.as_mut() else { return };
        let ms = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_millis());
        let p = &self.providers[idx];
        let since = p.last_read.map_or(0, |t| t.elapsed().as_millis());
        log.push(format!("{} {} {} {} {}", ms, what, crate::test_state::word(&p.label), id, since));
    }

    fn clear_pair(&mut self, idx: usize) {
        // its question of the other kind too (a When, a name): left up after its call ended, it held the queue and
        // sent the answer to a request nobody waited on
        if matches!(&self.mode, Mode::Pair { prov, .. } | Mode::Elicit { prov, .. } if *prov == idx) {
            self.mode = Mode::Normal;
            self.input.clear();
            self.cursor = 0;
            self.unstash();
        }
    }

    fn lose(&mut self, idx: usize, why: &str) {
        self.lose_said(idx, why, true)
    }

    /// A provider lost; `say` false keeps its stop off the message line, where its own page is not shown: its
    /// section's place says it stopped (a start that did not answer, #a5-wifi-start).
    fn lose_said(&mut self, idx: usize, why: &str, say: bool) {
        self.clear_pair(idx);
        if self.providers[idx].dead.is_some() {
            return;
        }
        let label = self.providers[idx].label.clone();
        let was_shown = self.shown().contains(&idx);
        self.providers[idx].dead = Some(why.to_string());
        self.providers[idx].rows = Rows::default();
        self.providers[idx].tools.clear();
        self.providers[idx].reading = false;
        // a value it was setting in place gets no answer: the set ends now and the next one waiting is sent. Left to
        // its deadline, it held the switches of every other section for two minutes. What waited for it goes too
        self.set_next.retain(|(np, _, _)| *np != idx);
        if let Some(n) = self.setting.as_ref().filter(|(_, p, _, _)| *p == idx).map(|(n, ..)| *n) {
            self.set_done(
                idx,
                n,
                true,
                &spark_theme::lang::tr("not changed: the part of the desktop that does it stopped"),
                false,
            );
        }
        self.held.retain(|(hp, _, _, _)| *hp != idx);
        self.trial_lost(idx);
        if self.target.as_ref().is_some_and(|t| t.provider == idx) || was_shown {
            self.want_cancel();
        }
        if let Some(s) = self.servers.iter_mut().find(|s| s.idx == idx) {
            s.close_stdin();
        }
        if self.running.as_ref().is_some_and(|(p, _, _)| *p == idx) {
            if self.logging_out() {
                self.leave_confirmation();
            }
            let step = self.running.take().map(|(_, _, s)| s);
            self.want_cancel();
            self.opened = false;
            self.hidden = false;
            let why = format!("{} stopped before it answered, so it may or may not have happened", label);
            let undo = step.as_ref().is_some_and(|s| s.who == Who::Undo);
            if step.is_some_and(|s| self.files_batch_broken(&s, &spark_theme::lang::tr("stopped before it answered, so it may or may not have happened"))) {
                return;
            }
            if undo {
                self.undo_next(); // the undo is spent either way: the one put by before it is at hand
            }
            self.refuse(&why);
            self.stop_queue();
            return self.next_step();
        }
        if say {
            self.refuse(&format!("{} stopped: {}", label, why));
        }
    }

    /// A provider's message. True when it may change what is drawn: a notice that the rows changed only marks
    /// them to be read again, and a progress note only moves a march the header may not show, so neither asks for
    /// a frame (#196).
    pub fn incoming(&mut self, m: Incoming) -> bool {
        let shows = match &m {
            Incoming::Msg(_, v) => v.get("id").is_some() || v.get("method").and_then(Value::as_str) == Some("notifications/tools/list_changed"),
            Incoming::Gone(..) => true,
        };
        match m {
            Incoming::Gone(idx, why) => self.lose(idx, &why),
            Incoming::Msg(idx, v) => self.message(idx, v),
        }
        self.follow_lit();
        shows
    }

    /// The light back on the row a value was changed on, wherever the list moved it.
    fn follow_lit(&mut self) {
        let Some(id) = self.keep_lit.clone() else { return };
        if !self.in_list {
            self.keep_lit = None;
            return;
        }
        if let Some(i) = self.picks().iter().position(|it| self.row_ref(it).is_some_and(|r| r.id == id)) {
            self.sel = i;
        }
    }

    fn message(&mut self, idx: usize, v: Value) {
        if idx >= self.providers.len() {
            return;
        }
        let method = v.get("method").and_then(Value::as_str).map(String::from);
        let id = v.get("id").cloned();
        match (method, id) {
            (Some(m), Some(id)) => self.request_from(idx, &m, id, v.get("params").cloned().unwrap_or(Value::Null)),
            (Some(m), None) => self.notification(idx, &m, v.get("params").cloned().unwrap_or(Value::Null)),
            (None, Some(id)) => self.answer(idx, id, v),
            (None, None) => {}
        }
    }

    fn notification(&mut self, idx: usize, m: &str, p: Value) {
        match m {
            "notifications/resources/updated" => {
                self.providers[idx].dirty = true;
                self.note_read("updated", idx, 0);
            }
            "notifications/tools/list_changed" => {
                if let Some(s) = self.server(idx) {
                    s.request("tools/list", json!({}), Kind::Tools, mcp::T_LIST);
                }
            }
            "notifications/progress" => {
                let tok = p.get("progressToken").and_then(Value::as_str).unwrap_or("");
                let active = self.servers.iter().any(|s| s.idx == idx && s.token_active(tok));
                if active {
                    self.frame += 1;
                    // a step that decides first (a file) said it is opening a window now: the dialog steps aside
                    let opening = p.get("message").and_then(Value::as_str) == Some("opening");
                    if opening
                        && self
                            .running
                            .as_ref()
                            .is_some_and(|(i, _, st)| *i == idx && self.tool_of(st).is_some_and(|t| t.opens && t.decides))
                    {
                        self.hidden = true;
                    }
                }
            }
            _ => {}
        }
    }

    fn request_from(&mut self, idx: usize, m: &str, id: Value, p: Value) {
        match m {
            "ping" => {
                if let Some(s) = self.server(idx) {
                    s.answer(&id, json!({}));
                }
            }
            "elicitation/create" => self.elicit(idx, id, p),
            "spark-shell/pairing" => self.pair_question(idx, id, p),
            "roots/list" => {
                let roots: Vec<Value> = home().map(|h| json!({"uri": format!("file://{}", h), "name": "home"})).into_iter().collect();
                if let Some(s) = self.server(idx) {
                    s.answer(&id, json!({"roots": roots}));
                }
                // the answer is on its way ahead of any read sent from now: a file handed to home can be read
                self.providers[idx].rooted = true;
            }
            _ => {
                if let Some(s) = self.server(idx) {
                    s.refuse(&id, -32601, &spark_theme::lang::tr("the dialog does not answer that"));
                }
            }
        }
    }

    fn pair_question(&mut self, idx: usize, id: Value, p: Value) {
        let active = self
            .running
            .as_ref()
            .is_some_and(|(provider, _, step)| *provider == idx && step.call.name == "bluetooth_pair");
        let native = !self.cfg.spark_shell.is_empty()
            && self
                .servers
                .iter()
                .any(|s| s.idx == idx && s.argv == [self.cfg.spark_shell.clone(), "provide".into(), "bluetooth".into()]);
        let kind = p.get("kind").and_then(Value::as_str).unwrap_or("");
        if active && native && kind == "dismiss" {
            if matches!(&self.mode, Mode::Pair { prov, kind, .. } if *prov == idx && kind == "display") {
                self.clear_pair(idx);
            }
            if let Some(s) = self.server(idx) {
                s.answer(&id, json!({"action": "accept"}));
            }
            return;
        }
        if !active || !native || self.mode != Mode::Normal || self.asks_this_call >= ASK_PER_CALL || !matches!(kind, "pin" | "passkey" | "confirm" | "display")
        {
            if let Some(s) = self.server(idx) {
                s.answer(&id, json!({"action": "decline"}));
            }
            return;
        }
        self.asks_this_call += 1;
        self.stash_draft(); // what was being typed comes back after the answer
        self.mode = Mode::Pair {
            prov: idx,
            id,
            message: scrub(p.get("message").and_then(Value::as_str).unwrap_or("pairing")),
            kind: kind.to_string(),
        };
    }

    fn elicit(&mut self, idx: usize, id: Value, p: Value) {
        let now = Instant::now();
        while self.asks.front().map(|t| now.duration_since(*t) > Duration::from_secs(60)).unwrap_or(false) {
            self.asks.pop_front();
        }
        let schema = p.get("requestedSchema").cloned().unwrap_or(Value::Null);
        let props = schema.get("properties").and_then(Value::as_object).cloned().unwrap_or_default();
        let credential = props
            .iter()
            .any(|(k, v)| gate::secret(k, Some(v)) || v.get("title").and_then(Value::as_str).map(|t| gate::secret(t, None)).unwrap_or(false));
        let busy = !matches!(self.mode, Mode::Normal) || !self.running.as_ref().is_some_and(|(provider, _, _)| *provider == idx);
        if credential || busy || self.asks_this_call >= ASK_PER_CALL || self.asks.len() >= ASK_PER_MINUTE || props.is_empty() {
            if credential {
                self.refuse(&format!("{} asked for a secret: declined", self.providers[idx].label));
            }
            if let Some(s) = self.server(idx) {
                s.answer(&id, json!({"action": "decline"}));
            }
            return;
        }
        self.asks_this_call += 1;
        self.asks.push_back(now);
        let fields: Vec<(String, String)> = props
            .iter()
            .map(|(k, v)| (k.clone(), scrub(v.get("title").and_then(Value::as_str).unwrap_or(k))))
            .collect();
        let message = scrub(p.get("message").and_then(Value::as_str).unwrap_or(""));
        self.stash_draft(); // what was being typed comes back after the answer, and the cursor starts at the start
        self.mode = Mode::Elicit {
            prov: idx,
            id,
            message,
            fields,
            answers: Map::new(),
            at: 0,
        };
    }

    fn answer(&mut self, idx: usize, id: Value, v: Value) {
        let Some(n) = id.as_u64() else { return };
        let Some(p) = self.servers.iter_mut().find(|s| s.idx == idx).and_then(|s| s.pending.remove(&n)) else {
            return;
        };
        let has_result = v.get("result").is_some();
        let has_error = v.get("error").is_some();
        let valid = v["jsonrpc"] == "2.0" && has_result != has_error && (!has_error || (v["error"]["code"].is_i64() && v["error"]["message"].is_string()));
        let result = if valid { v.get("result").cloned() } else { None };
        let error = if valid {
            v.get("error").and_then(|e| e.get("message")).and_then(Value::as_str).map(scrub)
        } else {
            Some(spark_theme::lang::tr("the provider returned an invalid protocol reply"))
        };
        match p.kind {
            Kind::Init => match result {
                Some(r) => {
                    let ver = r.get("protocolVersion").and_then(Value::as_str).unwrap_or("");
                    let name = r.pointer("/serverInfo/name").and_then(Value::as_str).unwrap_or("");
                    let label = self.providers[idx].label.clone();
                    if ver != mcp::PROTOCOL {
                        return self.lose(idx, &format!("it speaks {}, not {}", scrub(ver), mcp::PROTOCOL));
                    }
                    if name != label {
                        return self.lose(idx, &spark_theme::lang::tr("it gave another name than the one it was started as"));
                    }
                    self.providers[idx].title = scrub(r.pointer("/serverInfo/title").and_then(Value::as_str).unwrap_or(""));
                    self.providers[idx].version = scrub(r.pointer("/serverInfo/version").and_then(Value::as_str).unwrap_or(""));
                    if let Some(s) = self.server(idx) {
                        s.notify("notifications/initialized", json!({}));
                        s.request("tools/list", json!({}), Kind::Tools, mcp::T_LIST);
                    }
                    if label == "firewall" {
                        self.providers[idx].ready = true;
                        self.providers[idx].reading = false;
                        // follow_view subscribes before the first status read.
                    } else {
                        self.read(idx); // its subscription is follow_view's, only while its rows are on screen (#37)
                    }
                }
                None => self.lose(idx, &error.unwrap_or_else(|| spark_theme::lang::tr("it would not start"))),
            },
            Kind::Tools => {
                if let Some(r) = result {
                    self.providers[idx].tools = model::tools(&r).into_iter().filter(|t| model::title_ok(&t.title)).collect();
                }
            }
            Kind::Subscribe => {}
            Kind::Read => {
                if self.providers[idx].read_id != Some(n) {
                    self.note_read("answered-late", idx, n);
                    return;
                }
                self.note_read("answered", idx, n);
                self.providers[idx].reading = false;
                let text = result
                    .as_ref()
                    .and_then(|r| r.pointer("/contents/0/text"))
                    .and_then(Value::as_str)
                    .unwrap_or("");
                if text.len() > mcp::RESOURCE_MAX {
                    return self.lose(idx, &spark_theme::lang::tr("its rows are over 512 kB"));
                }
                if let Some(mut rows) = model::rows(text) {
                    if let Some(st) = &rows.state {
                        self.providers[idx].title = st.clone(); // the subtitle follows the section's state, step by step
                    }
                    if self.providers[idx].label == "window" {
                        lower_titles(&mut rows.rows); // a window's title is a label (the dialog design notes)
                    }
                    key_new_rows(&mut rows.rows, self.cfg.keys.label(HintKey::New));
                    key_settings_steps(&mut rows.rows, self.cfg.keys.label(HintKey::Open));
                    key_removals(&mut rows.rows, self.cfg.keys.label(HintKey::Delete));
                    // rows landing under a search move the list: the light follows the words, or the row a key lit (#339)
                    let before = self.searching().then(|| self.picks().get(self.sel).cloned()).flatten().map(|it| {
                        let key = self.prov_of(&it).zip(self.row_ref(&it).map(|r| r.id.clone()));
                        (it, key)
                    });
                    self.providers[idx].rows = rows;
                    self.hold_rows(idx);
                    self.providers[idx].ready = true;
                    self.light_in_use();
                    if self.searching() {
                        self.relight(before);
                    }
                    self.workspace_follow(idx);
                    // On a cold start Notes can name the floor before Files has initialized.
                    if self.providers[idx].label == "files" {
                        if let View::Folder(p, ref uri) = self.view {
                            if uri == crate::notes::FOLDER {
                                self.notes_arrive(p);
                            }
                        }
                    }
                    if self.view == View::About && self.providers[idx].label == "system" {
                        // opened on the about (the first desktop start): system's about page, once its provider answers
                        if let Some(View::Folder(p, uri)) = self.about_page() {
                            self.view = View::Folder(p, uri.clone());
                            self.read_folder(p, &uri);
                        }
                    }
                    if self.view == View::Section(idx) {
                        if let Some(root) = self.files_root(idx) {
                            // the section is its first folder: the same page, so a keypad up for it stays
                            let pad = self.keypad_up();
                            self.view = View::Folder(idx, root.clone());
                            if pad {
                                self.keypad_for = Some(self.pad_key());
                            }
                            self.read_folder(idx, &root);
                        } else if self.providers[idx].label == "notes" {
                            // opened on notes (--home notes): the notes page, files' view of the notes folder (crate::notes)
                            let page = crate::notes::FOLDER.to_string();
                            self.view = View::Folder(idx, page.clone());
                            self.read_folder(idx, &page);
                        }
                    }
                }
            }
            Kind::Folder => {
                let text = result
                    .as_ref()
                    .and_then(|r| r.pointer("/contents/0/text"))
                    .and_then(Value::as_str)
                    .unwrap_or("");
                if text.len() > mcp::RESOURCE_MAX {
                    return self.refuse(&spark_theme::lang::tr("that folder holds too much to show"));
                }
                // the rows of the folder on screen, or of the other pane: an answer for a folder neither shows lands
                // nowhere (#112); a pick kept in a list (a wallpaper) stays checked over the read (#191)
                let of = result.as_ref().and_then(|r| r.pointer("/contents/0/uri")).and_then(Value::as_str).map(scrub);
                let rows = model::rows(text);
                // a job that ended writing here while no page asked: its receipt, once (correction 8)
                if let Some(told) = rows.as_ref().and_then(|r| r.told.clone()) {
                    self.told(idx, &told);
                }
                self.files_land(idx, n, of, rows, error);
                self.notes_arrive(idx);
            }
            Kind::Hits => {
                // what a provider found for the words: kept for the words typed now, an answer for older words lands nowhere
                let of = result.as_ref().and_then(|r| r.pointer("/contents/0/uri")).and_then(Value::as_str).map(scrub);
                let words = self.query().trim().to_string();
                let label = self.providers[idx].label.clone();
                let kind = if label == "files" { "match" } else { "find" };
                if words.is_empty() || of.as_deref() != Some(search_uri(&label, kind, &words).as_str()) {
                    return;
                }
                let text = result
                    .as_ref()
                    .and_then(|r| r.pointer("/contents/0/text"))
                    .and_then(Value::as_str)
                    .unwrap_or("");
                let Some(rows) = model::rows(text).filter(|_| text.len() <= mcp::RESOURCE_MAX) else {
                    return;
                };
                let before = self.picks().get(self.sel).cloned().map(|it| {
                    let key = self.prov_of(&it).zip(self.row_ref(&it).map(|r| r.id.clone()));
                    (it, key)
                });
                if self.hits_for != words {
                    self.hits.clear();
                    self.hits_for = words;
                }
                self.hits.retain(|(p, _)| *p != idx);
                self.hits.extend(rows.rows.into_iter().map(|r| (idx, r)));
                self.relight(before);
            }
            Kind::Page => {
                let text = result
                    .as_ref()
                    .and_then(|r| r.pointer("/contents/0/text"))
                    .and_then(Value::as_str)
                    .unwrap_or("");
                // the page of the file and the page on screen alone: one asked for before a key moved on lands nowhere
                let of = result.as_ref().and_then(|r| r.pointer("/contents/0/uri")).and_then(Value::as_str).map(scrub);
                let Some(pv) = self.preview.as_mut().filter(|pv| pv.prov == idx) else {
                    return;
                };
                let want = pv.uri();
                if of.as_deref().is_some_and(|u| u != want) {
                    return;
                }
                match preview::page(&want, text).filter(|_| text.len() <= mcp::RESOURCE_MAX) {
                    Some(pg) => pv.shown = Some(pg),
                    None => {
                        pv.failed = true;
                        let name = pv.row().text.clone();
                        self.refuse(&error.unwrap_or_else(|| format!("{} could not be shown", name)));
                    }
                }
            }
            Kind::Peek => {
                // what the file lit shows, for its details beside the list: the answer for the file lit now alone
                let Some((_, _, asked)) = self.files.peek_asked.take_if(|(p, id, _)| (*p, *id) == (idx, n)) else {
                    return;
                };
                let text = result
                    .as_ref()
                    .and_then(|r| r.pointer("/contents/0/text"))
                    .and_then(Value::as_str)
                    .unwrap_or("");
                let of = result.as_ref().and_then(|r| r.pointer("/contents/0/uri")).and_then(Value::as_str).map(scrub);
                if let Some(pk) = self
                    .files
                    .peek
                    .as_mut()
                    .filter(|pk| pk.uri == asked && of.as_deref().is_none_or(|u| u == pk.uri))
                {
                    // a page that did not come says nothing, and is not asked for again
                    let page = preview::page(&pk.uri, text).filter(|_| text.len() <= mcp::RESOURCE_MAX);
                    pk.page = Some(page.unwrap_or_default());
                }
            }
            Kind::Watch => {
                if self.watching == Some((n, idx)) {
                    self.watching = None;
                    self.providers[idx].dirty = true; // the rows say how far it is now
                                                      // its work ended: the answer carries the receipt once, and its undo (correction 8)
                    if let Some(sc) = result.as_ref().and_then(|r| r.get("structuredContent")).cloned() {
                        self.told(idx, &sc);
                    }
                }
            }
            Kind::Quiet => {
                // a play and a stop may both be on their way: each answer finds its own, and both are audited (the review's H)
                let Some(k) = self.quiet.iter().position(|(q, p, _)| *q == n && *p == idx) else {
                    return;
                };
                let (_, p, call) = self.quiet.remove(k);
                let refused = error.is_some() || result.as_ref().and_then(|r| r.get("isError")).and_then(Value::as_bool).unwrap_or(false);
                let schema = self.providers[p]
                    .tools
                    .iter()
                    .find(|t| t.name == call.name)
                    .map(|t| t.schema.clone())
                    .unwrap_or(Value::Null);
                crate::audit::record(Who::Person.word(), &self.providers[p].label, &call.name, &schema, &call.arguments, refused);
                if refused {
                    if let Some(pv) = self.preview.as_mut() {
                        pv.playing = None;
                    }
                    let said = result
                        .as_ref()
                        .and_then(|r| r.pointer("/content/0/text"))
                        .and_then(Value::as_str)
                        .map(scrub)
                        .map(|t| spark_theme::lang::tr(&t))
                        .filter(|t| !t.is_empty())
                        .or(error)
                        .unwrap_or_else(|| spark_theme::lang::tr("not played"));
                    self.refuse(&said);
                }
            }
            Kind::Call(_) => {
                self.clear_pair(idx);
                // arguments a provider would not take (-32602) are a step refused before it began, and the provider
                // said why: its sentence is the reply. It was worded as a result that could not be reported, which
                // says the step may have run (v0.172: a name over its length, a value that is none)
                let refused = valid && has_error && v["error"]["code"] == -32602;
                match error.filter(|m| refused && !m.trim().is_empty()) {
                    Some(why) => self.called(idx, n, Some(json!({"content": [{"type": "text", "text": why}], "isError": true})), None),
                    None => {
                        let error = if valid {
                            v.get("error").and_then(|e| e.get("message")).and_then(Value::as_str).map(scrub)
                        } else {
                            Some(spark_theme::lang::tr("the provider returned an invalid protocol reply"))
                        };
                        self.called(idx, n, result, error)
                    }
                }
            }
            Kind::Set => {
                let refused = error.is_some() || result.as_ref().and_then(|r| r.get("isError")).and_then(Value::as_bool).unwrap_or(false);
                let said = result
                    .as_ref()
                    .and_then(|r| r.pointer("/content/0/text"))
                    .and_then(Value::as_str)
                    .map(scrub)
                    .map(|t| spark_theme::lang::tr(&t))
                    .filter(|t| !t.is_empty())
                    .or(error)
                    .unwrap_or_else(|| spark_theme::lang::tr("not changed"));
                let mut fresh = false;
                if !refused {
                    if let Some(sc) = result.as_ref().and_then(|r| r.get("structuredContent")) {
                        let set = self.setting.as_ref().filter(|(q, p, ..)| *q == n && *p == idx);
                        if let Some((id, tool)) = set.map(|(_, _, id, call)| (id.clone(), call.name.clone())) {
                            let privacy = result.as_ref().map(|r| gate::result_privacy(None, r)).unwrap_or_default();
                            // Gallery Apply is an in-place setting. Its check mark covers the desktop only.
                            if tool == "theme_palette" && self.providers[idx].label == "theme" {
                                if let Some(receipt) = sc.get("receipt").and_then(Value::as_str).filter(|r| r.contains('\n') && privacy.text_safe(r)) {
                                    self.reply(Mark::Done, receipt);
                                }
                            }
                            self.trial_take(idx, &tool, sc, &privacy, Instant::now());
                            // a screen put at a place and a row moved in its list are moves, and a move is taken back;
                            // so is a pick's value with a tool of its own (the bar's place), as its row's was. Another
                            // value set in place is not
                            let own = |i: usize| {
                                let row = self.providers[idx].rows.rows.iter().find(|r| r.id == id)?;
                                let tool = row.step.as_ref()?.values.get(i)?.tool.as_ref()?;
                                Some(self.step_line(idx, tool, &row.text))
                            };
                            let moved = self
                                .held
                                .iter()
                                .find(|(p, h, ..)| *p == idx && *h == id)
                                .and_then(|(_, _, held, _)| match held {
                                    Held::Placed(..) => Some(spark_theme::lang::tr("screen position")),
                                    Held::Moved => Some(spark_theme::lang::tr("the move")),
                                    Held::At(i) => own(*i),
                                    _ => None,
                                });
                            if let Some(line) = moved.filter(|_| sc.get("undo").is_some()) {
                                // as a step's: a removal's undo at hand is put by, never written over
                                self.undo_put_by();
                                self.offer_undo(idx, &line, sc, &privacy);
                                self.undo_next();
                            }
                        }
                        self.wear_theme(idx, sc);
                        fresh = self.setting.as_ref().is_some_and(|(q, p, _, _)| *q == n && *p == idx) && self.take_rows(idx, sc);
                    }
                }
                self.set_done(idx, n, refused, &said, fresh);
            }
        }
    }

    /// The clock: rows read again when they changed, deadlines kept, the subscriptions fitted to the view.
    pub fn tick(&mut self, now: Instant) {
        if self
            .last_click
            .as_ref()
            .is_some_and(|c| c.file_anchor.is_some() && now.saturating_duration_since(c.at) >= DOUBLE_CLICK)
        {
            self.last_click = None;
        }
        self.files_changed(now);
        if matches!(self.view, View::Apps | View::Home | View::Found(..)) && !self.apps.loaded && !self.apps.failed && self.apps.pending.is_none() {
            self.apps_request(json!({"op":"catalog"}));
        }
        // the march moves wherever it shows: the home's first rows coming drew it (thinking) and left it on its first
        // cell, as only work you asked for moved it (v0.174.3)
        if self.busy() || self.page_coming() || self.thinking() {
            self.frame += 1;
        }
        // a sound that has played to its end: the key row says Play again
        if let Some(pv) = self.preview.as_mut() {
            if pv.playing.is_some() && !pv.plays(now) {
                pv.playing = None;
            }
        }
        // a receipt has said its step is done: it leaves after a while, and its undo stays for the word undo. A
        // refusal and a note say why nothing happened: they stay until the next key
        match (&self.reply, &self.reply_seen) {
            (Some(r), Some((seen, since))) if r == seen => {
                if r.mark == Mark::Done && now.saturating_duration_since(*since) >= RECEIPT_STAYS {
                    self.reply = None;
                    self.reply_seen = None;
                }
            }
            (Some(r), _) => self.reply_seen = Some((r.clone(), now)),
            (None, _) => self.reply_seen = None,
        }
        self.display_tick(now);
        self.follow_view(now);
        self.watch_rows(now);
        self.search_now(now);
        self.rank_warm();
        let mut late = vec![];
        for s in self.servers.iter_mut() {
            for (id, p) in s.expired(now) {
                late.push((s.idx, id, p));
            }
        }
        for (idx, id, ask) in late {
            match ask.kind.clone() {
                Kind::Call(_) => {
                    self.clear_pair(idx);
                    if self.running.as_ref().is_some_and(|(p, n, _)| *p == idx && *n == id) {
                        if self.logging_out() {
                            self.leave_confirmation();
                        }
                        let step = self.running.take().map(|(_, _, s)| s);
                        self.want_cancel();
                        self.opened = false;
                        self.hidden = false;
                        // no answer is no proof either way: say so, and run nothing that depends on it
                        let why = format!(
                            "no answer in {} s, so it may or may not have happened: look before you try again",
                            mcp::T_CALL.as_secs()
                        );
                        let undo = step.as_ref().is_some_and(|s| s.who == Who::Undo);
                        if step.is_some_and(|s| self.files_batch_broken(&s, &why)) {
                            continue;
                        }
                        if undo {
                            self.undo_next(); // the undo is spent either way: the one put by before it is at hand
                        }
                        self.refuse(&why);
                        self.stop_queue();
                        self.next_step();
                    }
                }
                Kind::Read => {
                    self.note_read(if self.providers[idx].read_id == Some(id) { "timeout" } else { "timeout-old" }, idx, id);
                    if self.providers[idx].read_id == Some(id) {
                        self.providers[idx].reading = false;
                        // asked again in its turn: a provider slow at its start left its section empty for good,
                        // since only a section that had come once was ever read again
                        self.providers[idx].dirty = true;
                    }
                }
                Kind::Tools => {
                    // its tools asked for again too: without them every step there said it is not offered
                    if let Some(s) = self.server(idx) {
                        s.request("tools/list", json!({}), Kind::Tools, mcp::T_LIST);
                    }
                }
                Kind::Folder => {
                    let Some(k) = self.files.folder_reads.iter().position(|(p, i, _)| *p == idx && *i == id) else {
                        continue;
                    };
                    let landing = self.files.folder_reads.remove(k).2;
                    // a list no longer on screen is let go; one still there is asked once more before the words, so
                    // a read held once past the limit fills it (the system page on the box, v0.191)
                    let uri = match &landing {
                        crate::files::Landing::Active(u) if self.view == View::Folder(idx, u.clone()) => u.clone(),
                        crate::files::Landing::Other(u) if self.files.other.as_ref().is_some_and(|o| o.uri == *u) => u.clone(),
                        _ => continue,
                    };
                    if ask.tries == 0 {
                        if let Some(n) = self
                            .server(idx)
                            .and_then(|s| s.ask_again("resources/read", json!({"uri": uri}), &ask, mcp::T_READ))
                        {
                            self.files.folder_reads.push((idx, n, landing));
                            continue;
                        }
                    }
                    self.refuse(&spark_theme::lang::tr("the list did not come in time: Esc goes back"))
                }
                Kind::Page => {
                    // the page on screen alone: one left, or one a newer read of the same provider covers, is let go
                    let newer = self.server(idx).is_some_and(|s| s.pending.values().any(|q| q.kind == Kind::Page));
                    let Some(uri) = self.preview.as_ref().filter(|pv| pv.prov == idx && !newer).map(|pv| pv.uri()) else {
                        continue;
                    };
                    if ask.tries == 0
                        && self
                            .server(idx)
                            .and_then(|s| s.ask_again("resources/read", json!({"uri": uri}), &ask, mcp::T_READ))
                            .is_some()
                    {
                        continue; // asked once more, the wait still shown
                    }
                    if let Some(pv) = self.preview.as_mut() {
                        pv.failed = true; // the wait ends with the words (#124)
                    }
                    self.refuse(&spark_theme::lang::tr("the view did not come in time: Enter opens the file"))
                }
                Kind::Peek => {
                    // the details say nothing of what the file shows, and ask no more
                    if let Some((_, _, asked)) = self.files.peek_asked.take_if(|(p, n, _)| (*p, *n) == (idx, id)) {
                        if let Some(pk) = self.files.peek.as_mut().filter(|pk| pk.uri == asked) {
                            pk.page = Some(preview::Page::default());
                        }
                    }
                }
                Kind::Set => self.set_done(idx, id, true, &spark_theme::lang::tr("it did not answer in time"), false),
                Kind::Quiet => {
                    self.quiet.retain(|(q, p, _)| !(*q == id && *p == idx));
                    if let Some(pv) = self.preview.as_mut() {
                        pv.playing = None;
                    }
                    self.refuse(&spark_theme::lang::tr("the sound did not answer in time"));
                }
                Kind::Init => {
                    // twice the start's time gone (mcp::Server::expired waits once more): lost, said on its own page alone
                    let own = matches!(&self.view, View::Section(i) | View::Folder(i, _) if *i == idx);
                    self.lose_said(idx, &spark_theme::lang::tr("it did not answer"), own)
                }
                Kind::Watch => self.watching = None,
                _ => {}
            }
        }
        for i in 0..self.providers.len() {
            let p = &self.providers[i];
            if p.dirty && !p.reading && p.last_read.map(|t| now.duration_since(t) >= READ_GAP).unwrap_or(true) {
                self.read(i);
                // the folder on screen is this provider's too (the wallpaper list, a files folder): read again, kept up meanwhile, so a check moves to the row chosen (#29); the other pane with it
                self.refresh_panes(i);
            }
        }
    }

    // ---- the list

    fn matches(&self, prov: usize, row: &model::Row) -> bool {
        self.row_matches(prov, row, self.query())
    }

    /// Every word typed is in the row's words, its line, or its section's name.
    fn row_matches(&self, prov: usize, row: &model::Row, words: &str) -> bool {
        if self.takes_words(row).is_some() {
            return true;
        }
        // a theme is shown by its title (Mars Conquest) and still found by the name a command takes (mars-conquest),
        // which its row's id ends with
        let name = row.id.strip_prefix("theme:").and_then(|id| id.rsplit(':').next()).unwrap_or("");
        let hay = format!(
            "{} {} {} {} {}",
            self.providers[prov].label,
            row.text,
            row.also,
            row.line.as_deref().unwrap_or(""),
            name
        )
        .to_lowercase();
        words.to_lowercase().split_whitespace().all(|w| hay.contains(w))
    }

    /// The words typed over a place, where the row makes a new thing from words it would ask for (v0.169): over the
    /// calendar, "fri 9 call the vet" is the new reminder. None elsewhere, and on a home-wide search.
    pub fn takes_words(&self, row: &model::Row) -> Option<String> {
        let typed = self.query().trim().to_string();
        let own = matches!(self.view, View::Dest(_) | View::Section(_));
        let call = row.tool.as_ref()?;
        (own && !typed.is_empty() && call.ask.len() == 1 && NEW_STEPS.contains(&call.name.as_str())).then_some(typed)
    }

    pub fn pickable(row: &model::Row) -> bool {
        row.tool.is_some()
            || row.children.is_some()
            || row.step.is_some()
            || row.switch.is_some()
            || row.place.is_some()
            || row.map.is_some()
            || !row.more.is_empty()
            || row.back
            || row.page.is_some()
    }

    /// The sections present that a destination holds; Settings holds those of SETTINGS that run here.
    pub fn dest_sections(&self, d: usize) -> Vec<usize> {
        DESTS[d]
            .sections
            .iter()
            .filter_map(|s| self.providers.iter().position(|p| &p.label == s && p.dead.is_none()))
            .collect()
    }

    /// The rows of Settings shown here: a section that runs, Connections always.
    pub fn settings(&self) -> Vec<usize> {
        (0..SETTINGS.len()).filter(|i| self.setting_runs(*i)).collect()
    }

    /// Every root destination remains discoverable, including unavailable ones.
    pub fn dests(&self) -> Vec<usize> {
        (0..DESTS.len()).collect()
    }

    /// The exchange as content lines: the newest turn first, a turn the command as it ran (or the words
    /// of a question) and what came of it; the undo at hand is Undo at the end of the result it takes
    /// back, never a row of its own (#53); a blank row between turns. All retained
    /// answers are readable by scrolling, without a rendered-line limit.
    fn said(&self, out: &mut Vec<Item>) {
        let w = self.col_w().saturating_sub(8).max(10) as usize; // the sign at 2, the words at 4, air at the right
        let mut turns: Vec<Vec<usize>> = vec![];
        for (i, l) in self.exchange.iter().enumerate() {
            if l.sign == Sign::You || turns.is_empty() {
                turns.push(vec![]);
            }
            if let Some(t) = turns.last_mut() {
                t.push(i);
            }
        }
        for (k, t) in turns.iter().rev().enumerate() {
            let mut turn = vec![];
            if k > 0 {
                turn.push(Item::Blank); // a turn is a group: a blank row parts it from the newer one
            }
            for &i in t {
                let l = &self.exchange[i];
                for (j, part) in crate::ui::conversation_rows(&l.text, w).into_iter().enumerate() {
                    turn.push(Item::Said(l.sign.clone(), part, j == 0));
                }
            }

            out.extend(turn);
        }
    }

    /// A section's rows under their groups, as its own view shows them; under the section's name too
    /// where a view holds more than one section.
    fn section_rows(&self, p: usize, out: &mut Vec<Item>, heading: bool) {
        if !heading && self.query().is_empty() && self.providers[p].label == "theme" && crate::appearance::overview(p, &self.providers[p].rows, out) {
            return;
        }
        let mut rows = vec![];
        let mut group: Option<String> = None;
        for (i, r) in self.providers[p].rows.rows.iter().enumerate() {
            if r.children.as_deref() == Some(&format!("spark-shell://{}/rows", self.providers[p].label)) {
                continue;
            }
            // a row another page shows (home's model and talk rows are spark's: line 142)
            if crate::settings_tree::moved(&r.id).is_some() {
                continue;
            }
            if !self.query().is_empty() && !self.matches(p, r) {
                continue;
            }
            // a map is drawn by the layout in pixels alone, over the whole of its section: the rows under it name each
            // screen everywhere
            if r.map.is_some() && (!self.pixels || !self.query().is_empty()) {
                continue;
            }
            if r.group != group {
                if !rows.is_empty() {
                    rows.push(Item::Blank);
                }
                // a group of one row that its name says needs no heading: a pick named by its group (the bar's place)
                let all = &self.providers[p].rows.rows;
                let named = r.step.is_some() && r.group.as_ref() == Some(&r.text) && all.get(i + 1).is_none_or(|n| n.group != r.group);
                // a group with no name is air alone
                if let Some(g) = r.group.as_ref().filter(|g| !named && !g.is_empty()) {
                    rows.push(Item::Heading(g.clone()));
                }
                group = r.group.clone();
            }
            rows.push(Item::Row(p, i));
        }
        // the facts at a menu's end stand apart from its rows (power's uptime: the dialog design notes, v0.127)
        if let Some(last) = rows
            .iter()
            .rposition(|it| matches!(it, Item::Row(_, r) if Self::pickable(&self.providers[p].rows.rows[*r])))
        {
            // but a fact the provider names one stands among the rows, as on every page of settings: wired's link
            // speed under its ip address (the UI/UX manager, 2026-12-25)
            // and an action dimmed in place stands where it does when it works: clear all with no history (the designer)
            let named = |it: &Item| matches!(it, Item::Row(_, r) if matches!(self.providers[p].rows.rows[*r].kind, Some(crate::row_kind::RowKind::Fact | crate::row_kind::RowKind::Does)));
            // nor does the line right under a switch, which is the switch's own (network discovery's, the designer)
            let switch = matches!(rows[last], Item::Row(_, r) if self.providers[p].rows.rows[r].switch.is_some());
            if matches!(rows.get(last + 1), Some(Item::Row(..))) && !rows[last + 1..].iter().all(named) && !switch {
                rows.insert(last + 1, Item::Blank);
            }
        }
        if rows.is_empty() {
            return;
        }
        // a section whose rows begin in a group with no name stands under no heading of its own: the users on accounts
        // (group four); nor does a bare one, the firewall on network (group three)
        let unnamed = self.providers[p].rows.rows.first().is_some_and(|r| r.group.as_deref() == Some(""));
        if heading && !unnamed && !crate::settings_tree::bare(&self.providers[p].label) {
            if !out.is_empty() {
                out.push(Item::Blank);
            }
            // in the heading's own words: network's "wired" is cableada / cabeada, the bar's cable / cabo (the words file)
            out.push(Item::Heading(spark_theme::lang::trc("heading", &section_name(&self.providers[p].label))));
            // its first group's rows follow its name: no second heading over them (input's keyboard, then layouts)
            if matches!(rows.first(), Some(Item::Heading(_))) {
                rows.remove(0);
            }
        }
        out.extend(rows);
    }

    /// Whether a row of the workspace place stands: as a model answers or not, and by the words typed.
    fn workspace_keeps(&self, p: usize, r: &model::Row) -> bool {
        let model = self.cfg.model && self.model_on && self.model_name.is_some();
        r.when_model.is_none_or(|m| m == model) && (self.query().is_empty() || self.matches(p, r))
    }

    /// The workspace place (the dialog design notes): the windows under their workspaces, then the layouts, then a menu's
    /// rows. A heading shown alone keeps its rows alone.
    pub(crate) fn workspace_rows(&self, out: &mut Vec<Item>) {
        let secs = self.dest_sections(WORKSPACE_DEST);
        let mut heading: Option<&str> = None;
        for &p in &secs {
            for (i, r) in self.providers[p].rows.rows.iter().enumerate() {
                let Some(g) = r.group.as_deref() else { continue };
                if !self.workspace_keeps(p, r) || self.ws_filter.as_deref().is_some_and(|f| f != g) {
                    continue;
                }
                if heading != Some(g) {
                    if !out.is_empty() {
                        out.push(Item::Blank);
                    }
                    // a group with no name is air alone, never an empty heading's height (group five)
                    if !g.is_empty() {
                        out.push(Item::Heading(g.to_string()));
                    }
                    heading = Some(g);
                }
                out.push(Item::Row(p, i));
            }
        }
        if self.ws_filter.is_some() {
            return;
        }
        let mut first = true;
        for &p in &secs {
            for (i, r) in self.providers[p].rows.rows.iter().enumerate() {
                if r.group.is_some() || !self.workspace_keeps(p, r) {
                    continue;
                }
                if first && !out.is_empty() {
                    out.push(Item::Blank);
                }
                first = false;
                out.push(Item::Row(p, i));
            }
        }
    }

    /// A key's label as bound now, or "not bound" where no key holds the action (#a4-help).
    fn help_label(&self, actions: &[HintKey]) -> String {
        let label = self.cfg.keys.labels(actions);
        if label.is_empty() {
            spark_theme::lang::tr("not bound")
        } else {
            label
        }
    }

    /// Help's key rows (the dialog design notes, v0.127; #a4-help): a subject in English, the catalog's key, so a
    /// subject is matched in every language; what you do, translated; the key as bound now. The dialog's own first,
    /// from help's data; then the desktop's, as the about provider sends them; then the words typed at the prompt.
    pub fn help_rows(&self) -> Vec<(String, String, String)> {
        let tr = spark_theme::lang::tr;
        let mut rows: Vec<(String, String, String)> = crate::help::keys()
            .into_iter()
            .map(|k| (k.group.to_string(), tr(k.words), self.help_label(&k.actions)))
            .collect();
        for r in self.desktop_keys() {
            if let (Some(key), Some(g)) = (&r.key, &r.group) {
                let key = if key.is_empty() { tr("not bound") } else { key.clone() };
                rows.push((g.clone(), r.text.clone(), key));
            }
        }
        for (w, key) in [
            ("search this list", tr("type words")),
            ("undo the last change", tr("undo")),
            ("run a command", "display brightness 30".into()),
        ] {
            rows.push(("prompt".into(), tr(w), key));
        }
        rows
    }

    /// The desktop's key rows, as the about provider sends them; none where it sends none (a Mac, or a silent provider).
    fn desktop_keys(&self) -> Vec<&model::Row> {
        self.about_idx
            .map(|p| self.providers[p].rows.rows.iter().filter(|r| r.id.starts_with("about:key:")).collect())
            .unwrap_or_default()
    }

    /// How many keys help lists: the home's column.
    pub fn shortcuts(&self) -> usize {
        self.help_rows().iter().filter(|(g, _, _)| g != "prompt").count()
    }

    /// F1: help, the keys of the page it is opened from first; F1 on help goes back, as Esc does (v0.169). Inside a
    /// question, a form or a pick F1 does nothing, a password field's included (#a4-help).
    fn help_key(&mut self) {
        if self.key_held() {
            return;
        }
        if matches!(&self.view, View::Help | View::HelpPart(_)) {
            // F1 again leaves help: back to the page it was opened from, past help's own page
            while matches!(&self.view, View::Help | View::HelpPart(_)) && !self.came_from.is_empty() {
                self.escape();
            }
            return;
        }
        // help / keys, the page's own first (group six)
        self.go(View::Help);
        self.go(View::HelpPart("keys".into()));
    }

    /// The subject help puts first, by its English name: the page's it was opened from, where that page has keys of
    /// its own.
    fn help_first(&self) -> Option<&'static str> {
        let label = |p: &usize| self.providers.get(*p).map(|x| x.label.as_str()).unwrap_or("");
        // the page under help: F1 opens help / keys over help's own page
        let from = self.came_from.iter().rev().find(|v| !matches!(v, View::Help | View::HelpPart(_)))?;
        match from {
            View::Folder(..) if self.notes_floor.is_some() => Some("notes"),
            View::Folder(p, _) | View::Section(p) if label(p) == "files" => Some("files"),
            View::Folder(p, _) | View::Section(p) if label(p) == "display" => Some("display"),
            View::Folder(p, _) | View::Section(p) if label(p) == "bar" => Some("bar"),
            View::Dest(d) if *d == CALENDAR_DEST => Some("calendar"),
            View::Preview => Some("view"),
            View::Apps => Some("apps"),
            _ => None,
        }
    }

    /// Help (group six): a short page of its parts, none cut: under common tasks the groups, each with its count, then
    /// problems, keys, mouse and touch, voice and the readme; Enter opens a part as a list. Typing searches every task
    /// and key at once, as before, and sends nothing anywhere; a search that finds nothing says so.
    fn help_items(&self, list: &mut Vec<Item>) {
        use crate::help;
        let tr = spark_theme::lang::tr;
        if self.query().trim().is_empty() {
            return self.help_items_whole(list);
        }
        let mut out: Vec<Item> = vec![];
        let part = |out: &mut Vec<Item>, heading: String, items: Vec<Item>| {
            if items.is_empty() {
                return;
            }
            if !out.is_empty() {
                out.push(Item::Blank);
            }
            out.push(Item::Heading(heading));
            out.extend(items);
        };
        for g in self.help_groups() {
            part(&mut out, tr(g), self.help_part_rows(g, true));
        }
        for k in help::PARTS {
            let rows = self.help_part_rows(k, true);
            if k != "keys" {
                part(&mut out, tr(k), rows);
            } else if !rows.is_empty() {
                // the keys come under their subjects' own headings
                if !out.is_empty() {
                    out.push(Item::Blank);
                }
                out.extend(rows);
            }
        }
        let docs = help::opens().iter().position(|o| o.part == help::Part::Docs);
        if let Some(i) = docs.filter(|_| self.word_in(&tr("readme"))) {
            if !out.is_empty() {
                out.push(Item::Blank);
            }
            out.push(self.readme_item(i));
        }
        if !out.iter().any(|it| matches!(it, Item::Key(..) | Item::HelpGo(..) | Item::Fact(..))) {
            out.push(Item::Note(spark_theme::lang::trf(
                "help says nothing of that: %s asks spark",
                &self.help_label(&[HintKey::Ask]),
            )));
        }
        list.extend(out);
    }

    /// Help's page as it stands with nothing typed: the parent of a part's list.
    pub(crate) fn help_items_whole(&self, list: &mut Vec<Item>) {
        use crate::help::{self, Part};
        list.push(Item::Heading("common tasks".into()));
        list.extend(self.help_groups().into_iter().map(|g| Item::HelpPart(g.to_string())));
        list.push(Item::Blank);
        list.extend(help::PARTS.iter().map(|k| Item::HelpPart(k.to_string())));
        let docs = help::opens().iter().position(|o| o.part == Part::Docs);
        list.extend(docs.map(|i| self.readme_item(i)));
    }

    /// Help's README row: it opens the README; with none beside the program, a fact that says so, as voice's row is
    /// where voice is not set up (group six, built: no row that says no and still goes somewhere)
    fn readme_item(&self, i: usize) -> Item {
        let tr = spark_theme::lang::tr;
        if self.readme_path().is_none() {
            Item::Fact(tr("readme"), tr("not available"))
        } else {
            Item::HelpGo(i, tr("readme"), String::new())
        }
    }

    /// The groups of the common tasks, in their order, by their English names.
    fn help_groups(&self) -> Vec<&'static str> {
        let mut groups: Vec<&'static str> = vec![];
        for o in crate::help::opens().iter().filter(|o| o.part == crate::help::Part::Tasks) {
            if !groups.contains(&o.group) {
                groups.push(o.group);
            }
        }
        groups
    }

    /// A part of help as its list opens (group six): a group's tasks, the problems, every key (the page help was
    /// opened from first), the mouse and touch, voice. Where the desktop's keys or voice are not set up here, a fact
    /// says so. `searched` keeps only what the words typed find.
    pub(crate) fn help_part_rows(&self, k: &str, searched: bool) -> Vec<Item> {
        use crate::help::{self, Part};
        let tr = spark_theme::lang::tr;
        let keep = |text: &str| !searched || self.query().trim().is_empty() || self.word_in(text);
        let opens = help::opens();
        match k {
            "problems" => opens
                .iter()
                .enumerate()
                .filter(|(_, o)| o.part == Part::Trouble && keep(&tr(o.words)))
                .map(|(i, o)| Item::HelpGo(i, tr(o.words), String::new()))
                .collect(),
            "keys" => {
                let rows = self.help_rows();
                let mut subjects: Vec<String> = self.help_first().map(str::to_string).into_iter().collect();
                for (g, _, _) in &rows {
                    if !subjects.contains(g) {
                        subjects.push(g.clone());
                    }
                }
                let mut out = vec![];
                for g in &subjects {
                    let keys: Vec<Item> = rows
                        .iter()
                        .filter(|(group, w, key)| group == g && keep(&format!("{} {} {}", tr(group), w, key)))
                        .map(|(group, w, key)| Item::Key(w.clone(), key.clone(), help::subject_page(group)))
                        .collect();
                    if keys.is_empty() {
                        continue;
                    }
                    if !out.is_empty() {
                        out.push(Item::Blank);
                    }
                    out.push(Item::Heading(tr(g)));
                    out.extend(keys);
                }
                if self.desktop_keys().is_empty() && keep(&tr("desktop keys")) {
                    if !out.is_empty() {
                        out.push(Item::Blank);
                    }
                    out.push(Item::Fact(tr("desktop keys"), spark_theme::lang::trc("keys", "not set up")));
                }
                out
            }
            "mouse and touch" => help::pointer()
                .into_iter()
                .filter(|(g, w)| keep(&format!("{} {}", tr(g), tr(w))))
                .map(|(g, w)| Item::Key(tr(w), tr(g), None))
                .collect(),
            "voice" => match self.voice_key() {
                Some(key) => help::voice()
                    .into_iter()
                    .map(|(w, keyed)| (tr(w), if keyed { key.clone() } else { String::new() }))
                    .filter(|(w, key)| keep(&format!("{} {}", w, key)))
                    .map(|(w, key)| Item::Key(w, key, None))
                    .collect(),
                None if keep(&tr("voice")) => vec![Item::Fact(tr("voice"), spark_theme::lang::trc("voice", "not set up"))],
                None => vec![],
            },
            group => opens
                .iter()
                .enumerate()
                .filter(|(_, o)| o.part == Part::Tasks && o.group == group && keep(&format!("{} {}", tr(group), tr(o.words))))
                .map(|(i, o)| Item::HelpGo(i, tr(o.words), self.task_key(o.key)))
                .collect(),
        }
    }

    /// How many rows a part of help opens to: its tasks, its keys; none where it holds only a fact.
    pub fn help_part_count(&self, k: &str) -> Option<usize> {
        if k == "keys" {
            return Some(self.shortcuts());
        }
        let n = self
            .help_part_rows(k, false)
            .iter()
            .filter(|it| matches!(it, Item::Key(..) | Item::HelpGo(..)))
            .count();
        (n > 0).then_some(n)
    }

    /// The key that talks, where voice is set up here: the about provider's voice row carries it only then.
    fn voice_key(&self) -> Option<String> {
        let voice = self.about_idx.and_then(|p| self.providers[p].rows.rows.iter().find(|r| r.id == "about:voice"));
        voice.and_then(|r| r.key.clone()).filter(|k| !k.is_empty())
    }

    /// A task's key as bound now, where the task is one key (#a4-help-rework): the dialog's own, a desktop key by its
    /// words among the about provider's rows, or the key that talks; "not bound" where none holds it, nothing where the
    /// desktop's keys or voice are not set up here.
    fn task_key(&self, key: Option<crate::help::Keyed>) -> String {
        use crate::help::Keyed;
        match key {
            None => String::new(),
            Some(Keyed::Dialog(action)) => self.help_label(&[action]),
            Some(Keyed::Desktop(words)) => self
                .desktop_keys()
                .into_iter()
                .find(|r| key_row_is(r, words, &|w| spark_theme::lang::tr(w)))
                .and_then(|r| r.key.clone())
                .map(|k| if k.is_empty() { spark_theme::lang::tr("not bound") } else { k })
                .unwrap_or_default(),
            Some(Keyed::Voice) => self.voice_key().unwrap_or_default(),
        }
    }

    /// The README of the installed clone: the fixed name beside the spark-shell the dialog was started with, never a
    /// path a provider, the catalog or a config gives (#a4-help); none where it is not there.
    fn readme_path(&self) -> Option<std::path::PathBuf> {
        let shell = std::path::Path::new(&self.cfg.spark_shell);
        let path = shell.parent()?.join(crate::help::README);
        (!self.cfg.spark_shell.is_empty() && path.is_file()).then_some(path)
    }

    /// A row of help Enter opens (#a4-help): its page, or the README; a page this computer lacks says why, and help
    /// stays.
    fn help_open(&mut self, i: usize) {
        if let Some(open) = crate::help::opens().into_iter().nth(i) {
            self.help_go(open.go);
        }
    }

    /// Where a row of help leads, opened: a page, help's own voice part, or the README (#a4-help-rework: a key row's
    /// subject goes the same way).
    fn help_go(&mut self, go: crate::help::Go) {
        use crate::help::Go;
        let section = |label: &str| self.providers.iter().position(|p| p.label == label && p.dead.is_none());
        let lacks = |app: &mut Self, what: &str| {
            app.reply(
                Mark::Note,
                // a page by its name, never its code ("wi-fi", not "wifi")
                &spark_theme::lang::trf("this computer has no %s page", &spark_theme::lang::tr(&section_name(what))),
            );
        };
        match go {
            Go::Voice => self.go(View::HelpPart("voice".into())),
            Go::Apps => self.go(View::Apps),
            Go::Calendar => self.go(View::Dest(CALENDAR_DEST)),
            Go::Windows => match section("window") {
                Some(_) => self.go(View::Dest(WORKSPACE_DEST)),
                None => lacks(self, "window"),
            },
            Go::Files => match section("files") {
                Some(p) => self.go(View::Section(p)),
                None => lacks(self, "files"),
            },
            Go::Section(label) => match section(label) {
                Some(p) => self.go(View::Section(p)),
                None => lacks(self, label),
            },
            Go::Running => match section("system") {
                Some(p) => self.open_children(p, "spark-shell://system/rows/running"),
                None => lacks(self, "system"),
            },
            Go::Readme => match self.readme_path().and_then(|path| Self::read_most(&path, crate::help::README_MOST + 1)) {
                Some(bytes) => {
                    // read as text, and shown as text: nothing in it runs, no escape reaches the screen
                    self.readme = crate::help::readme_lines(&bytes);
                    self.go(View::Readme);
                }
                None => self.reply(
                    Mark::Note,
                    &format!(
                        "{}{}{}",
                        spark_theme::lang::tr("readme"),
                        crate::ui::SEP,
                        spark_theme::lang::tr("not available")
                    ),
                ),
            },
        }
    }

    /// A file's first `most` bytes at the most: a file far larger is never read whole.
    fn read_most(path: &std::path::Path, most: usize) -> Option<Vec<u8>> {
        use std::io::Read;
        let mut bytes = Vec::new();
        std::fs::File::open(path).ok()?.take(most as u64).read_to_end(&mut bytes).ok()?;
        Some(bytes)
    }

    /// The README's lines, as text (#a4-help).
    fn readme_items(&self, list: &mut Vec<Item>) {
        list.extend(self.readme.iter().map(|l| Item::Text(l.clone(), false)));
    }

    /// The workspace place's rows came again: a row's page follows its row, and a heading shown alone that has gone
    /// shows all.
    fn workspace_follow(&mut self, idx: usize) {
        if !matches!(self.providers[idx].label.as_str(), "window" | "layout") {
            return;
        }
        if let Some(id) = self.steps_row.as_ref().map(|r| r.id.clone()).filter(|_| self.step_prov() == Some(idx)) {
            match self.providers[idx].rows.rows.iter().find(|r| r.id == id).cloned() {
                Some(row) => self.steps_row = Some(row),
                None if matches!(self.view, View::Steps(_)) => {
                    self.steps_row = None;
                    self.behind = None;
                    if let Some(v) = self.came_from.pop() {
                        self.go_back(v);
                    }
                }
                None => {}
            }
        }
        if let Some(f) = self.ws_filter.clone() {
            let held = self
                .dest_sections(WORKSPACE_DEST)
                .iter()
                .any(|&p| self.providers[p].rows.rows.iter().any(|r| r.group.as_deref() == Some(f.as_str())));
            if !held && self.dest_sections(WORKSPACE_DEST).iter().all(|&p| self.providers[p].ready) {
                self.ws_filter = None;
            }
        }
    }

    /// The provider of the row whose steps are held: the view's, or the picker's opened from them.
    fn step_prov(&self) -> Option<usize> {
        match &self.view {
            View::Steps(p) | View::Folder(p, _) => Some(*p),
            _ => None,
        }
    }

    /// Arriving at the workspace place: the bar stands on the window that was in front, so F9 acts on it.
    fn workspace_arrive(&mut self) {
        if self.view != View::Dest(WORKSPACE_DEST) {
            return;
        }
        let front = self
            .dest_sections(WORKSPACE_DEST)
            .iter()
            .find_map(|&p| self.providers[p].rows.rows.iter().find(|r| r.front).map(|r| r.id.clone()));
        if let Some(id) = front {
            self.in_list = true;
            self.keep_lit = Some(id);
            self.follow_lit();
        }
    }

    /// A click on a heading of the workspace place: that heading alone, or all again on the one shown alone.
    fn workspace_heading(&mut self, label: &str) {
        self.ws_filter = if self.ws_filter.as_deref() == Some(label) {
            None
        } else {
            Some(label.to_string())
        };
        self.reply = None;
        self.keep_lit = None;
        self.sel = 0;
        self.scroll = 0;
    }

    /// The header's words for the heading shown alone: `2 <symbol>` of a workspace, a heading's own words else.
    fn workspace_filter_words(&self) -> Option<String> {
        let f = self.ws_filter.as_deref()?;
        let head = f.split(crate::ui::SEP).next().unwrap_or(f);
        Some(head.strip_prefix("workspace ").unwrap_or(head).to_string())
    }

    /// The about (the dialog design notes, v0.127): the facts first, the release, its day and where it is installed,
    /// each a name and its value as the rows under them are; the purpose line; then the rows that open, project,
    /// license, credits and help (#395). The provider's key rows are help's, not listed here. The dialog's crate
    /// version is no release: not shown (#395).
    fn about_items(&self, list: &mut Vec<Item>) {
        let Some(p) = self.about_idx else { return };
        let rows = &self.providers[p].rows.rows;
        let at = |id: &str| rows.iter().position(|r| r.id == id);
        // the version a fact: the row that opens the about is system's short form and a search's, not a row here
        match at("about:version").or_else(|| at("about:open")) {
            Some(i) => list.push(Item::Row(p, i)),
            None => list.push(Item::Text(format!("  {}", spark_theme::lang::tr("release unknown here")), true)),
        }
        for id in ["about:released", "about:installed"] {
            if let Some(i) = at(id) {
                list.push(Item::Row(p, i));
            }
        }
        list.push(Item::Blank);
        list.push(Item::Text(format!("  {}", spark_theme::lang::tr("a minimal desktop for Linux")), true));
        list.push(Item::Blank);
        for (i, r) in rows.iter().enumerate() {
            if matches!(r.id.as_str(), "about:project" | "about:license" | "about:credits") {
                list.push(Item::Row(p, i));
            }
        }
        list.push(Item::Dest(HELP_DEST));
    }

    /// spark's page (group six): the model a pick, answers a switch, where spark runs and the tools as facts; a gap,
    /// then home's model chip and talk. A section that stopped keeps its own row, with why (#146).
    pub(crate) fn connections_items(&self, list: &mut Vec<Item>) {
        // spark's page (group six): the model a pick, answers a switch, where spark runs and the tools as facts;
        // a gap, then home's model chip and talk. A section that stopped keeps its own row, with why (#146)
        list.push(Item::OpenModels);
        list.push(Item::ModelOpt);
        if !self.spark_missing() {
            list.push(Item::Conn(0));
        }
        list.push(Item::Conn(1));
        for p in self
            .providers
            .iter()
            .enumerate()
            .filter(|(i, p)| Some(*i) != self.about_idx && p.dead.is_some())
            .map(|(_, p)| p)
        {
            list.push(Item::Text(
                spark_theme::lang::fill(
                    &spark_theme::lang::tr("%s stopped: %s"),
                    &[&spark_theme::lang::tr(&section_name(&p.label)), p.dead.as_deref().unwrap_or_default()],
                ),
                false,
            ));
        }
        list.push(Item::Blank);
        // home's model chip, on spark's page since the 16 pages (line 142)
        for (p, prov) in self.providers.iter().enumerate().filter(|(_, x)| x.dead.is_none()) {
            for (i, r) in prov.rows.rows.iter().enumerate() {
                if crate::settings_tree::moved(&r.id) == Some("connections") {
                    list.push(Item::Row(p, i));
                }
            }
        }
        if self.cfg.talk {
            list.push(Item::TalkOpt);
        }
    }

    /// The model pick's list (group six): the installed models first, the one in use checked, each with its size;
    /// then the ones not downloaded, smallest first, under their heading, dimmed and taking no Enter.
    pub(crate) fn models_items(&self, list: &mut Vec<Item>) {
        let size = |i: &usize| {
            self.model_info
                .get(&self.models[*i].0)
                .and_then(|f| f[0].parse::<f64>().ok())
                .unwrap_or(f64::MAX)
        };
        let here: Vec<usize> = (0..self.models.len()).filter(|i| self.models[*i].1 != "-").collect();
        let mut rest: Vec<usize> = (0..self.models.len()).filter(|i| self.models[*i].1 == "-").collect();
        rest.sort_by(|a, b| size(a).total_cmp(&size(b)));
        list.extend(here.into_iter().map(Item::Model));
        if !rest.is_empty() {
            list.push(Item::Blank);
            list.push(Item::Heading("not downloaded".into()));
            list.extend(rest.into_iter().map(Item::Model));
        }
    }

    /// A model's line in the pane (group six): its size, the memory it takes and its score, as spark lists them.
    pub fn model_line(&self, name: &str) -> Option<String> {
        let f = self.model_info.get(name)?;
        let num = spark_theme::lang::num;
        let trf = spark_theme::lang::trf;
        Some([trf("%s gb", &num(&f[0])), trf("%s gb memory", &num(&f[1])), trf("score %s", &f[2])].join(crate::ui::SEP))
    }

    /// The tools spark-shell gives, every running section's: spark's page's fact.
    pub fn tool_count(&self) -> usize {
        self.providers
            .iter()
            .enumerate()
            .filter(|(i, p)| Some(*i) != self.about_idx && p.dead.is_none())
            .map(|(_, p)| p.tools.len())
            .sum()
    }

    /// Whether spark is not installed here, as home's provider reads it: its model chip a fact that needs spark, no
    /// switch. spark-shell works without it; spark's page then says so row by row and offers nothing to set.
    pub fn spark_missing(&self) -> bool {
        self.providers
            .iter()
            .filter(|p| p.label == "home")
            .flat_map(|p| p.rows.rows.iter())
            .any(|r| r.id == "home:row:model" && r.switch.is_none())
    }

    /// Why spark's page offers answers as a fact, not a switch: no spark here, or no AI on this account (accounts).
    pub fn answers_why(&self) -> Option<&'static str> {
        if self.spark_missing() {
            Some("needs spark")
        } else if ai_access() == "off" {
            Some("no AI on this account")
        } else {
            None
        }
    }

    /// Whether spark can be asked now: a model, on, and the dialog's model control not turned off.
    pub fn spark_ready(&self) -> bool {
        self.cfg.model && self.model_on && self.model_name.is_some()
    }

    /// Whether the ask row stands in the list: words typed in a view that searches by them, a model that answers,
    /// and nothing else waiting on the prompt (the dialog design notes).
    pub fn ask_row(&self) -> bool {
        let searching_view = match &self.view {
            View::Home | View::Dest(_) | View::Section(_) | View::Found(..) | View::Help | View::HelpPart(_) => true,
            View::Folder(..) => !self.files_page_open(),
            View::Apps => matches!(self.apps.page, crate::apps::Page::List | crate::apps::Page::Hidden),
            _ => false,
        };
        let words = self.query().trim().to_string();
        // words the dialog runs itself are never a question: undo with an undo at hand, and a command in the dialog's
        // own words (theme dracula, display brightness 30) run on Enter with no model, as they always did. A place's
        // name selects its row, and the ask row stands under it as under any match
        let runs_here = (said_undo(&words) && (self.undo.is_some() || self.apps.undo.is_some())) || self.commands(&words).is_some();
        // spark off, the window's row stays and says so (#a6-home-redesign, line 124): results never wait for the model
        searching_view
            && self.mode == Mode::Normal
            && (self.spark_ready() || (self.pixels && self.view == View::Home))
            && !words.is_empty()
            && !runs_here
            && !self.staged_now()
            && self.attaching.is_none()
            && self.picking.is_none()
            && self.pending.is_none()
    }

    /// The content area's items: conversation turns or the current native view.
    pub fn items(&self) -> Vec<Item> {
        // a question is a page of choices (the dialog design notes, v0.127): the step's line as the heading, one note,
        // the verb's row and keep working; it takes the whole list, whatever the view
        if let Mode::Confirm(step) = &self.mode {
            return self.question_items(step);
        }
        if let Some(list) = self.spark_items() {
            return list;
        }
        if self.view == View::Apps {
            // the list's rows: with icons the apps breathe where the window holds it (#232); the layout in pixels
            // spaces them itself
            let room = if self.pixels { 0 } else { self.list_room() as usize };
            // searched by the words typed, never by a step that waits in the box (#250)
            let mut list: Vec<Item> = self
                .apps
                .lines_in(self.col_w(), self.query(), self.cfg.progress.then_some(self.frame), room)
                .into_iter()
                .map(|l| self.apps_item(l))
                .collect();
            let tail = self.elsewhere(&list);
            list.extend(tail);
            if self.ask_row() {
                if list.iter().any(|it| matches!(it, Item::Apps(l) if l.action.is_some())) {
                    list.push(Item::Blank);
                }
                list.push(Item::Ask);
            }
            return list;
        }
        if self.files_page_open() {
            // a page of files: its lines, a menu; no ask row over it. A form has none: the list stands behind it,
            // and nothing in it is a pick while the prompt takes the name
            return self
                .files
                .lines(self.files_page_width(), &self.cfg.keys, &self.input)
                .into_iter()
                .map(Item::Files)
                .collect();
        }
        let mut out = vec![];
        if self.view == View::Conversation {
            if let Some((words, _)) = &self.pending {
                for (i, line) in crate::ui::draft_rows(words, 0, self.col_w().saturating_sub(8) as usize)
                    .0
                    .into_iter()
                    .enumerate()
                {
                    out.push(Item::Said(Sign::You, line, i == 0));
                }
                out.push(Item::Blank);
            }
            self.said(&mut out);
        }
        let mut list = vec![];
        match &self.view {
            View::Apps => {}
            View::Models => self.models_items(&mut list),
            View::Talk => {
                list.push(Item::TalkOpt);
                list.push(Item::Blank);
                self.text(&mut list, &spark_theme::lang::tr("when it is on, click the mic to talk."), true);
                self.text(&mut list, &spark_theme::lang::tr("holding a key for voice input needs a newer spark."), true);
                if !self.voice_on {
                    self.text(&mut list, &spark_theme::lang::tr("spark's voice is off: spark voice clear turns it on."), true);
                }
            }
            View::Connections => self.connections_items(&mut list),
            View::Conversation | View::Preview => {}
            View::About => self.about_items(&mut list),
            View::Help => self.help_items(&mut list),
            View::HelpPart(k) => list.extend(self.help_part_rows(k, true)),
            View::Readme => self.readme_items(&mut list),
            View::Steps(p) => {
                // a window's page, a layout's, a program's: what it is above its steps, as an app's details have it
                if matches!(self.providers[*p].label.as_str(), "window" | "layout" | "system") {
                    let tools = self.providers[*p].label == "system";
                    if let Some(r) = &self.steps_row {
                        list.push(Item::Title(r.text.clone()));
                        // a program says its cpu, its memory and its processes; a window, its first column
                        let note = if tools {
                            r.wide.as_ref().map(|w| w.join(", ")).unwrap_or_default()
                        } else {
                            r.columns.first().cloned().unwrap_or_default()
                        };
                        if !note.is_empty() {
                            list.push(Item::Note(note));
                        }
                        list.push(Item::Blank);
                    }
                }
                let n = self.steps_row.as_ref().map(|r| r.tool.iter().count() + r.more.len()).unwrap_or(0);
                for k in 0..n {
                    list.push(Item::StepOf(k));
                }
            }
            View::Folder(..) => {
                // a page read slowly (system's check) says so, never a blank page (line 161)
                let Some((p, _, rows)) = &self.folder else {
                    if self.folder_coming().is_none_or(|(_, since)| since.elapsed() >= crate::ui::LAUNCH_FELT) {
                        self.text(&mut out, &spark_theme::lang::tr("loading\u{2026}"), true);
                    }
                    return out;
                };
                // a folder being picked for a step: the row that lands it here first, then the folders alone
                let folder_pick = self.picking.as_ref().is_some_and(|pk| pk.step.is_some());
                if folder_pick && rows.here.is_some() {
                    list.push(Item::Here);
                }
                // attaching or picking, the files offered are of the types asked; the summary goes
                let types = match (&self.picking, &self.attaching) {
                    (Some(pk), _) => Some(pk.types.as_slice()),
                    (None, Some(_)) => Some(self.cfg.attach.as_slice()),
                    _ => None,
                };
                let shape = FolderShape {
                    folders: folder_pick,
                    types,
                    lead: !list.is_empty(),
                    own: self.panes_drawn(),
                };
                list.extend(self.folder_items(*p, rows, self.query(), &shape));
            }
            View::Section(p) => self.page_rows(*p, &mut list),
            View::Dest(d) if *d == SETTINGS_DEST => {
                if self.query().is_empty() {
                    self.settings_items(&mut list);
                } else {
                    // what was typed, found, with no headings
                    for i in self.settings() {
                        let group = setting_group(SETTINGS[i].0);
                        if self.word_in(SETTINGS[i].1)
                            || self.word_in(&spark_theme::lang::trc("setting", SETTINGS[i].1))
                            || self.word_in(&spark_theme::lang::tr(group))
                            || (group == "appearance" && self.query().trim().eq_ignore_ascii_case("look"))
                        {
                            list.push(Item::Setting(i));
                        }
                    }
                }
            }
            View::Dest(d) if *d == CALENDAR_DEST => {
                // the months are drawn above; under them the reminders, then the timers and the stopwatch, then the time,
                // the last row (group six: the page opens on the first reminder)
                let time = self.dest_sections(*d).into_iter().find_map(|p| {
                    let rows = &self.providers[p].rows.rows;
                    let i = rows.iter().position(|r| r.id == "clock:settings")?;
                    (self.query().is_empty() || self.matches(p, &rows[i])).then_some(Item::Row(p, i))
                });
                for p in self.dest_sections(*d) {
                    let mut rows = vec![];
                    self.section_rows(p, &mut rows, false);
                    rows.retain(|it| Some(it) != time.as_ref());
                    while matches!(rows.last(), Some(Item::Blank)) {
                        rows.pop();
                    }
                    if rows.is_empty() {
                        continue;
                    }
                    if !list.is_empty() {
                        list.push(Item::Blank);
                    }
                    list.extend(rows);
                }
                if let Some(time) = time {
                    if !list.is_empty() {
                        list.push(Item::Blank);
                    }
                    list.push(time);
                }
            }
            View::Dest(d) if *d == WORKSPACE_DEST => self.workspace_rows(&mut list),
            View::Dest(d) => {
                let secs = self.dest_sections(*d);
                let one = secs.len() == 1;
                if secs.is_empty() {
                    self.text(&mut list, &spark_theme::lang::tr("this capability is unavailable in this session."), true);
                }
                for p in secs {
                    self.section_rows(p, &mut list, !one);
                }
            }
            View::Found(k, words) => {
                let all = self.found(words);
                let q = search::words(self.query());
                let mut rows = vec![];
                for it in all.into_iter().filter(|(f, _)| f == k).map(|(_, it)| it) {
                    if q.is_empty() || self.name_of(&it).is_some_and(|n| search::score(&q, &n).is_some()) {
                        rows.push(it);
                    }
                }
                list.extend(self.found_rows(*k, rows));
            }
            View::Home => {
                if self.query().trim().is_empty() {
                    // the places in three groups: the everyday places, the machine's, then help and power (v0.187.1).
                    // A menu breathes: a row of air between its rows when the window has the rows for it, two between
                    // its groups; the minimum window single spaces, a row of air between the groups, and scrolls
                    let dests = self.dests();
                    let room = self.list_room() as usize;
                    let airy = !self.pixels && room > dests.len() * 2;
                    for (k, d) in dests.iter().enumerate() {
                        let group = *d == SETTINGS_DEST || *d == HELP_DEST;
                        if k > 0 && (airy || group) {
                            list.push(Item::Blank);
                        }
                        if airy && group {
                            list.push(Item::Blank);
                        }
                        list.push(Item::Dest(*d));
                    }
                } else {
                    // a sum: its answer first, above any row the words also find (#a5-calculator)
                    if let Some(c) = self.calc_row() {
                        list.push(Item::Calc(c));
                    }
                    // what was typed, found, in groups of a kind each (#169): the best few of each, then a row that opens the rest
                    let all = self.found(self.query());
                    // a page the words name whole stands first: "wi-fi" is the wi-fi page before the bar's wi-fi module
                    // (a Debian install in Portuguese, 2026-12-24)
                    let typed = search::fold(self.query().trim());
                    let whole = |n: &str| {
                        search::fold(n) == typed
                            || search::fold(&spark_theme::lang::trc("setting", n)) == typed
                            || search::fold(&spark_theme::lang::tr(n)) == typed
                    };
                    let named = all.iter().any(|(_, it)| match it {
                        Item::Setting(i) => whole(SETTINGS[*i].1) || SETTINGS[*i].0 == typed,
                        Item::Dest(d) => whole(DESTS[*d].name),
                        _ => false,
                    });
                    let order = FOUND.iter().copied().filter(|k| !named || *k != Found::Pages);
                    for k in named.then_some(Found::Pages).into_iter().chain(order) {
                        let of: Vec<Item> = all.iter().filter(|(f, _)| *f == k).map(|(_, it)| it.clone()).collect();
                        if of.is_empty() {
                            continue;
                        }
                        if !list.is_empty() {
                            list.push(Item::Blank);
                        }
                        list.push(Item::Heading(k.name().into()));
                        let n = of.len();
                        list.extend(self.found_rows(k, of.into_iter().take(FOUND_SHOWN).collect()));
                        if n > FOUND_SHOWN {
                            list.push(Item::More(k, n - FOUND_SHOWN));
                        }
                    }
                    // words no row answers: one note, then the ask; a search never ends on a blank page (line 118)
                    if list.is_empty() && self.pixels {
                        list.push(Item::Note(spark_theme::lang::tr("no setting, page, file or note is named that")));
                    }
                }
            }
        }
        // words that name nothing in this view: what they mean elsewhere, under their kinds (#250)
        let mut tail = self.elsewhere(&list);
        if list.is_empty() && !tail.is_empty() {
            tail.remove(0); // no row of air over the first heading
        }
        list.extend(tail);
        // asking is a row: last among the matches, with a row of air before it; alone when nothing matches
        if self.ask_row() {
            if list.iter().any(|it| self.pickable_item(it)) {
                list.push(Item::Blank);
            }
            list.push(Item::Ask);
        }
        if !out.is_empty() && !list.is_empty() {
            out.push(Item::Blank);
        }
        out.extend(list);
        out
    }

    /// What the list draws: the items, or behind a form of files the folder as it stood, so the form keeps it on screen.
    pub fn list_items(&self) -> Vec<Item> {
        match (self.files_form_nav(), &self.folder) {
            (Some(nav), Some((p, _, rows))) => self.folder_items(
                *p,
                rows,
                &nav.query,
                &FolderShape {
                    own: self.panes_drawn(),
                    ..FolderShape::default()
                },
            ),
            _ => self.items(),
        }
    }

    /// A folder's rows as items, filtered by the words: a group under its heading with air above it (and above the
    /// first where a row leads the list), the summary row apart at the end.
    pub fn folder_items(&self, p: usize, rows: &Rows, words: &str, shape: &FolderShape) -> Vec<Item> {
        // the layout in pixels says a folder's count where you are, on the location line: its summary row goes
        let counted = self.pixels && self.providers.get(p).is_some_and(|x| x.label == "files");
        let shown = |r: &model::Row| {
            !(shape.own && r.group.as_deref() == Some("recent"))
                && !(counted && crate::files::is_summary(r))
                && (words.is_empty() || self.row_matches(p, r, words))
        };
        let mut list = vec![];
        let mut trash = None;
        for (i, r) in rows.rows.iter().enumerate() {
            if !shown(r) {
                continue;
            }
            if shape.folders && r.children.is_none() {
                continue;
            }
            if let Some(t) = shape.types {
                if r.children.is_none() && r.tool.is_some() {
                    let ext = r.text.rsplit_once('.').map(|(_, e)| e.to_ascii_lowercase()).unwrap_or_default();
                    if !t.contains(&ext) {
                        continue;
                    }
                }
                if r.tool.is_none() && r.children.is_none() {
                    continue;
                }
            }
            // the summary at the end stands apart; a setting is no summary, nor the line right under a switch, which is
            // the switch's own (network discovery's, the designer 2026-12-25)
            if i + 1 == rows.rows.len()
                && i > 0
                && r.tool.is_none()
                && r.children.is_none()
                && r.page.is_none()
                && r.step.is_none()
                && r.switch.is_none()
                && rows.rows[i - 1].switch.is_none()
            {
                list.push(Item::Blank);
            }
            // the trash is a place of its own, not a folder of your home: it stands apart, last
            if counted && r.id == "files:trash" {
                trash = Some(i);
                continue;
            }
            // the line right under a switch is the switch's own: the air comes after it (network discovery's, the designer
            // 2026-12-25), where no group's air does
            let line = |j: usize| {
                let q = &rows.rows[j];
                j > 0
                    && rows.rows[j - 1].switch.is_some()
                    && q.tool.is_none()
                    && q.switch.is_none()
                    && q.step.is_none()
                    && q.children.is_none()
                    && q.page.is_none()
            };
            if i > 0 && line(i - 1) && rows.rows[i - 1].group == r.group && shown(&rows.rows[i - 1]) {
                list.push(Item::Blank);
            }
            // a group starts under its heading, with air above it, as in a section. Your home's own rows need none:
            // the location line says where they are
            let prev = rows.rows[..i].iter().rev().find(|q| shown(q)).map(|q| q.group.clone());
            let heading = !((shape.own || counted) && r.group.as_deref() == Some("home"));
            if r.group.is_some() && prev.as_ref() != Some(&r.group) && heading {
                if !list.is_empty() || shape.lead {
                    list.push(Item::Blank);
                }
                // a group with no name is air alone: the layouts you chose stand apart from the rest
                if r.group.as_deref().is_some_and(|g| !g.is_empty()) {
                    list.push(Item::Heading(r.group.clone().unwrap_or_default()));
                }
            }
            list.push(Item::Folder(i));
        }
        if let Some(i) = trash {
            if !list.is_empty() {
                list.push(Item::Blank);
            }
            list.push(Item::Folder(i));
        }
        list
    }

    /// Everything the words find, by kind: what they name, the best first in each, then what they mean (v0.130), the
    /// closest first, each thing once ("what is using my memory" finds running, "make it a bit louder" the volume's step).
    pub fn found(&self, typed: &str) -> Vec<(Found, Item)> {
        let mut all = self.found_named(typed);
        for (_, it) in self.meaning_now(typed) {
            if all.iter().any(|(_, x)| *x == it) {
                continue;
            }
            if let Some(kind) = self.kind_of(&it) {
                all.push((kind, it));
            }
        }
        all
    }

    /// The kind a thing found goes under: a place, a setting, an app, a section's row or step by its section.
    fn kind_of(&self, it: &Item) -> Option<Found> {
        match it {
            Item::Dest(_) | Item::Setting(_) | Item::Sub(_) => Some(Found::Pages),
            Item::Apps(_) => Some(Found::Apps),
            Item::Row(p, _) => Some(Found::of(&self.providers[*p].label)),
            Item::Step(..) | Item::HelpGo(..) => Some(Found::Do),
            _ => None,
        }
    }

    /// The small word at a row's end: what a plan's step was, or the page a row lives on, in a plan done or among the
    /// settings a search from home found (lines 116 and 120).
    pub fn row_end_word(&self, it: &Item) -> Option<String> {
        if let Some(word) = self.plan_aside(it) {
            return Some(word);
        }
        let Item::Row(p, r) = it else { return None };
        let prov = self.providers.get(*p)?;
        let found = self.view == View::Home && !self.input.is_empty() && !self.staged_now();
        if !found || Found::of(&prov.label) != Found::Settings {
            return None;
        }
        // a setting under a heading ends with its heading, so two of one name read apart ("place", minimized windows)
        // (a row named by its own group stands under no heading: the bar's place)
        let row = prov.rows.rows.get(*r)?;
        // in the person's language, as the heading is drawn: a group the provider said already stays as it is
        let heading = row.group.clone().filter(|g| !g.is_empty() && *g != row.text);
        Some(match heading {
            Some(g) if spark_theme::lang::is_said(&g) => g,
            Some(g) => spark_theme::lang::tr(&g),
            None => spark_theme::lang::trc("setting", &section_name(&prov.label)).to_lowercase(),
        })
    }

    /// A view that searches its own rows by the words typed, where those words may mean something elsewhere (#250):
    /// the list of apps, a place, a section, help, a folder. Home and the rest of one kind search by meaning already;
    /// a pick for a step, a file to attach, a question and the commands spark put in the box search nothing.
    fn elsewhere_view(&self) -> bool {
        let view = match &self.view {
            View::Dest(_) | View::Section(_) | View::Help | View::HelpPart(_) => true,
            View::Folder(..) => !self.files_page_open(),
            View::Apps => matches!(self.apps.page, crate::apps::Page::List | crate::apps::Page::Hidden),
            _ => false,
        };
        view && self.cfg.semantic.is_some() && self.mode == Mode::Normal && self.attaching.is_none() && self.picking.is_none() && !self.staged_now()
    }

    /// What the words mean elsewhere (#250), when they name nothing in the view: the meaning matches under their
    /// kinds, as Home groups them, each thing once. `change theme` in the list of apps names no app, and the theme's
    /// setting stands under it, before the ask row.
    fn elsewhere(&self, own: &[Item]) -> Vec<Item> {
        if !self.elsewhere_view() || self.query().trim().is_empty() {
            return vec![];
        }
        // named here: an app to open in the list of apps (its managing rows are always there), any row elsewhere
        let named = if self.view == View::Apps {
            own.iter()
                .any(|it| matches!(it, Item::Apps(l) if matches!(l.action, Some(crate::apps::Action::Launch(_)))))
        } else {
            own.iter().any(|it| self.pickable_item(it))
        };
        if named {
            return vec![];
        }
        let found: Vec<(Found, Item)> = self
            .meaning_now(self.query())
            .into_iter()
            .filter(|(_, it)| !own.contains(it))
            .filter_map(|(_, it)| self.kind_of(&it).map(|k| (k, it)))
            .collect();
        let mut out = vec![];
        for k in FOUND {
            let of: Vec<Item> = found.iter().filter(|(f, _)| *f == k).map(|(_, it)| it.clone()).collect();
            if of.is_empty() {
                continue;
            }
            out.push(Item::Blank);
            out.push(Item::Heading(k.name().into()));
            out.extend(self.found_rows(k, of));
        }
        out
    }

    /// Whether the lit row in the list of apps is something found elsewhere by meaning, not an app or its own row.
    fn lit_elsewhere(&self) -> bool {
        self.in_list && matches!(self.picks().get(self.sel), Some(it) if !matches!(it, Item::Apps(_) | Item::Ask))
    }

    /// The meaning matches of these words as the rows stand now (v0.130): a row by its id wherever it moved, an app by
    /// its own, and what is gone since the scores came left out, so a match never names another row.
    fn meaning_now(&self, words: &str) -> Vec<(f32, Item)> {
        let Some((_, found)) = self.meaning.as_ref().filter(|(w, _)| w == words.trim()) else {
            return vec![];
        };
        found
            .iter()
            .zip(&self.meaning_anchors)
            .filter_map(|((s, it), anchor)| self.resolve(it, anchor).map(|it| (*s, it)))
            .collect()
    }

    /// What a thing found is known by when the rows change: a row's id, an app's; nothing for the rest.
    fn anchor(&self, it: &Item) -> String {
        match it {
            Item::Row(p, r) => self.providers[*p].rows.rows.get(*r).map(|r| r.id.clone()).unwrap_or_default(),
            Item::Apps(line) => match &line.action {
                Some(crate::apps::Action::Launch(id)) => id.clone(),
                _ => String::new(),
            },
            _ => String::new(),
        }
    }

    /// A thing found, as it stands now: a row found again by its id, an app by its own (drawn at today's width), a
    /// step while its provider still offers it; none when it is gone.
    fn resolve(&self, it: &Item, anchor: &str) -> Option<Item> {
        match it {
            Item::Row(p, _) => {
                let prov = self.providers.get(*p).filter(|x| x.dead.is_none())?;
                let i = prov.rows.rows.iter().position(|r| r.id == anchor)?;
                self.home_finds(*p, &prov.rows.rows[i]).then_some(Item::Row(*p, i))
            }
            Item::Apps(_) => {
                let a = self.apps.entries.iter().find(|a| a.id == anchor && !self.apps.preference(&a.id).hidden)?;
                Some(self.found_app(a))
            }
            Item::Step(p, name) => {
                let prov = self.providers.get(*p).filter(|x| x.dead.is_none())?;
                prov.tools.iter().any(|t| &t.name == name).then(|| it.clone())
            }
            _ => Some(it.clone()),
        }
    }

    /// Found by what the words mean and not by name (v0.130): Enter on it opens what opens, and a step waits for Enter.
    fn by_meaning(&self, item: &Item, words: &str) -> bool {
        self.meaning_now(words).iter().any(|(_, x)| x == item) && !self.found_named(words).iter().any(|(_, x)| x == item)
    }

    /// The step a row found by meaning does: its switch's flip, else its tool; none for a row that opens a list or a
    /// picker, which opens at once.
    fn meaning_step(&self, item: &Item) -> Option<Step> {
        let Item::Row(p, r) = item else { return None };
        let row = self.providers[*p].rows.rows.get(*r)?;
        if row.children.is_some() || row.pick.is_some() || muted_setting(row) {
            return None;
        }
        let call = row.switch.as_ref().map(|s| s.flip()).or_else(|| row.tool.clone())?;
        Some(Step {
            contract: None,
            prov: *p,
            line: self.step_line(*p, &call, &row.text),
            call,
            who: Who::Person,
            typed: true,
        })
    }

    /// Everything the words name, by kind, the best first in each (#169): the places and the settings by their names, every
    /// row of every section by its words (or its section's name), and what the providers found for these words (files
    /// by name, notes by what they say). Ties favor the spelling typed, then the shorter name, then arrival order.
    fn found_named(&self, typed: &str) -> Vec<(Found, Item)> {
        let words = search::words(typed);
        if words.is_empty() {
            return vec![];
        }
        let spelling = typed.trim().to_lowercase();
        let mut all = vec![];
        let add = |k: Found, sc: u32, name: &str, it: Item, all: &mut Vec<_>| {
            let at = all.len();
            all.push((k, sc, (name.to_lowercase() != spelling, cells(name)), at, it));
        };
        // a place and a setting by their names, a setting by its section's too (wifi is Wi-Fi), and by what they are for,
        // a little ("volume" finds Sound)
        let named = |name: &str, also: &str, purpose: &str| {
            search::score(&words, name)
                .or_else(|| search::score(&words, also))
                .or_else(|| search::score(&words, purpose).map(|_| search::NEAR))
        };
        // a page by its name in the language too: "energia" is power, as the page names itself (a Debian install in
        // Portuguese, 2026-12-25: the names with a context were searched in English alone)
        let said = |name: &str| spark_theme::lang::trc("setting", name);
        for d in self.dests() {
            if let Some(sc) = named(DESTS[d].name, "", DESTS[d].purpose).or_else(|| search::score(&words, &spark_theme::lang::tr(DESTS[d].name))) {
                add(Found::Pages, sc, DESTS[d].name, Item::Dest(d), &mut all);
            }
        }
        for i in self.settings() {
            let (_, name, purpose) = SETTINGS[i];
            if let Some(sc) = named(name, &crate::settings_tree::also(i), purpose)
                .or_else(|| search::score(&words, &said(name)))
                .or_else(|| search::score(&words, &spark_theme::lang::tr(purpose)).map(|_| search::NEAR))
            {
                add(Found::Pages, sc, name, Item::Setting(i), &mut all);
            }
        }
        // the pages no row leads to, by their names (line 125)
        for (sc, name, it) in self.subpages_found(&words) {
            add(Found::Pages, sc, &name, it, &mut all);
        }
        // help's tasks, the things to do, by their words, each with its key (line 115)
        for (i, o) in crate::help::opens().iter().enumerate().filter(|(_, o)| o.part == crate::help::Part::Tasks) {
            let words = spark_theme::lang::tr(o.words);
            if let Some(sc) = named(&words, o.words, "") {
                add(Found::Do, sc, o.words, Item::HelpGo(i, words, self.task_key(o.key)), &mut all);
            }
        }
        for a in &self.apps.entries {
            if self.apps.preference(&a.id).hidden {
                continue;
            }
            if let Some(sc) = named(&a.name, &a.display_name, &self.apps.search_words(a)) {
                add(Found::Apps, sc, &a.name, self.found_app(a), &mut all);
            }
        }
        let mut seen: Vec<String> = vec![];
        for (p, prov) in self.providers.iter().enumerate() {
            if prov.dead.is_some() || prov.label == "apps" {
                continue;
            }
            // a section's name, three letters of it at least, holds its rows a little: "wifi" finds the networks, "wifi home"
            // the one; the files' rows are their roots, found by the place
            let (label, name) = (search::fold(&prov.label), search::fold(&section_name(&prov.label)));
            let names = |w: &String| prov.label != "files" && w.chars().count() >= 3 && (label.starts_with(w.as_str()) || name.starts_with(w.as_str()));
            for (i, r) in prov.rows.rows.iter().enumerate() {
                if !self.home_finds(p, r) {
                    continue;
                }
                let sc = r.score(&words).or_else(|| {
                    // every word in the row's words or the section's name, and one at least in the row's
                    let own: Vec<String> = words.iter().filter(|w| !names(w)).cloned().collect();
                    (own.len() < words.len())
                        .then(|| if own.is_empty() { Some(search::NEAR) } else { r.score(&own) })
                        .flatten()
                });
                if let Some(sc) = sc {
                    seen.push(format!("{}\u{1f}{}", p, r.id));
                    add(Found::of(&prov.label), sc, &r.text, Item::Row(p, i), &mut all);
                }
            }
        }
        if self.hits_for == typed.trim() {
            for (i, (p, r)) in self.hits.iter().enumerate() {
                if self.providers[*p].label == "apps" || seen.contains(&format!("{}\u{1f}{}", p, r.id)) || !Self::pickable(r) {
                    continue;
                }
                // the provider found it: by its name (a file), or by what it says (a note, whose name may hold none of the words)
                let sc = r.score(&words).unwrap_or(search::NEAR);
                add(Found::of(&self.providers[*p].label), sc, &r.text, Item::Hit(i), &mut all);
            }
        }
        all.sort_by(|a, b| b.1.cmp(&a.1).then(a.2.cmp(&b.2)).then(a.3.cmp(&b.3)));
        all.into_iter().map(|(k, _, _, _, it)| (k, it)).collect()
    }

    /// An app as a search from Home shows it: its name, what it is, muted; Enter launches it.
    fn found_app(&self, a: &crate::apps::Entry) -> Item {
        // its icon before its name, as in the list of apps (#230): the role's column moves as far as the icon takes
        let icon = self.apps.icon_of(a);
        let value_x = 26 + if icon.is_some() { crate::page::ICON_CELLS + 1 } else { 0 };
        Item::Apps(crate::apps::Line {
            sign: "opens",
            label: crate::scrub::cut_words(&a.name, 18),
            value: crate::scrub::cut_words(&a.generic_name, self.col_w().saturating_sub(value_x + 2) as usize),
            value_x,
            action: Some(crate::apps::Action::Launch(a.id.clone())),
            indent: 4,
            value_muted: true,
            icon,
            object: true, // whatever page the apps were left on
            ..crate::apps::Line::default()
        })
    }

    /// Apps found, with a row of air between them where they wear their icons, DIALOG_SPACING is rows and the window
    /// holds it, as the list of apps breathes (#232); every other kind of row as found.
    fn found_rows(&self, k: Found, rows: Vec<Item>) -> Vec<Item> {
        let room = self.list_room() as usize;
        if self.pixels || k != Found::Apps || !self.apps.icons || self.apps.spacing != crate::preferences::Spacing::Rows || room < crate::apps::AIRY_ROOM {
            return rows;
        }
        let mut out = vec![];
        for (i, it) in rows.into_iter().enumerate() {
            if i > 0 {
                out.push(Item::Blank);
            }
            out.push(it);
        }
        out
    }

    /// A row a search from Home may find: one you can pick. The about's own row is found, its key sentences stay
    /// out; a row that only opens its own section is left out, as the section's view leaves it (the setting opens it).
    fn home_finds(&self, p: usize, r: &model::Row) -> bool {
        Self::pickable(r)
            && r.map.is_none()
            && !(Some(p) == self.about_idx && !r.tool.as_ref().is_some_and(|t| t.name == "about_open"))
            && r.children.as_deref() != Some(format!("spark-shell://{}/rows", self.providers[p].label).as_str())
            && self.providers[p].label != CLIPBOARD_SECTION
    }

    /// Semantic search (v0.130): what the words typed at Home may find by meaning, each with the words it is known
    /// by. A place or a setting by its name and purpose, an app by its name and what it is, a row by its line or by
    /// its section and its words, a step by its title and what it does. A person's step stays out, as from a plan,
    /// and so does one that takes a path: a path is picked in the files, never said.
    pub fn candidates(&self) -> Vec<(Item, String)> {
        let mut out = vec![];
        for d in self.dests() {
            out.push((Item::Dest(d), format!("{}: {}", DESTS[d].name, DESTS[d].purpose)));
        }
        for i in self.settings() {
            let (_, name, purpose) = SETTINGS[i];
            out.push((Item::Setting(i), format!("{}: {} ({})", name, purpose, crate::settings_tree::also(i))));
        }
        for a in &self.apps.entries {
            if self.apps.preference(&a.id).hidden {
                continue;
            }
            let what: Vec<&str> = [a.generic_name.as_str(), a.description.as_str()]
                .into_iter()
                .filter(|s| !s.is_empty())
                .collect();
            let what = if what.is_empty() {
                spark_theme::lang::tr("an app").to_string()
            } else {
                what.join(". ")
            };
            out.push((self.found_app(a), format!("{}: {}", a.name, what)));
        }
        for (p, prov) in self.providers.iter().enumerate() {
            // a private section's rows (the keyring's entries, the accounts) never go to a model, nor to its vectors on disk
            if prov.dead.is_some() || !prov.ready || prov.label == "apps" || PRIVATE_SECTIONS.contains(&prov.label.as_str()) {
                continue;
            }
            let section = section_name(&prov.label);
            for (i, r) in prov.rows.rows.iter().enumerate() {
                // A human-only row may open children and carry its private
                // operation in More (a prepared VPN). Missing tool metadata
                // cannot turn that row into model context while tools load.
                let calls = r.calls();
                let human_only = !calls.is_empty() && !calls.iter().any(|call| prov.tools.iter().any(|tool| tool.name == call.name && !tool.person));
                if !human_only && self.home_finds(p, r) {
                    let text = r
                        .line
                        .clone()
                        .unwrap_or_else(|| format!("{}: {}", section, if r.also.is_empty() { &r.text } else { &r.also }));
                    out.push((Item::Row(p, i), text));
                }
            }
            for t in &prov.tools {
                let path = t
                    .schema
                    .get("required")
                    .and_then(Value::as_array)
                    .is_some_and(|r| r.iter().filter_map(Value::as_str).any(|k| gate::is_path(&t.schema, k)));
                if t.person || path || matches!(t.name.as_str(), "about_open" | "undo_all") {
                    continue;
                }
                out.push((Item::Step(p, t.name.clone()), step_text(&prov.label, &t.title, &t.description)));
            }
        }
        out
    }

    /// The words typed rested at Home: the semantic search is asked how close each row is to what they mean.
    fn rank_now(&mut self, words: &str) {
        let Some(sock) = self.cfg.semantic.clone() else { return };
        let (items, texts): (Vec<Item>, Vec<String>) = self.candidates().into_iter().unzip();
        if items.is_empty() {
            return;
        }
        self.rank_serial += 1;
        self.jobs.retain(|j| !matches!(j, Job::Rank(Helper::Rank(s), ..) if *s != 0));
        self.jobs.push(Job::Rank(Helper::Rank(self.rank_serial), sock, words.to_string(), texts));
        self.rank_anchors = items.iter().map(|it| self.anchor(it)).collect();
        self.rank_sent = Some((self.rank_serial, words.to_string(), items));
    }

    /// The rows' vectors are made once, ahead of the first words, when the providers have their rows: the first
    /// search then waits for one vector, its own.
    fn rank_warm(&mut self) {
        if self.warmed || self.cfg.semantic.is_none() || self.providers.iter().any(|p| p.dead.is_none() && !p.ready) {
            return;
        }
        self.warmed = true;
        let texts: Vec<String> = self.candidates().into_iter().map(|(_, t)| t).collect();
        if let Some(sock) = self.cfg.semantic.clone() {
            self.jobs.push(Job::Rank(Helper::Rank(0), sock, String::new(), texts));
        }
    }

    /// The scores came back for the words they were asked for: the closest rows are kept, the best first; the list
    /// changes under the light as when the providers' finds land.
    fn ranked(&mut self, serial: u64, out: Result<String, String>) {
        let Some((s, words, items)) = self.rank_sent.take() else { return };
        if s != serial {
            self.rank_sent = Some((s, words, items));
            return;
        }
        let scores: Vec<f32> = match out.ok().and_then(|t| serde_json::from_str::<Vec<f32>>(&t).ok()) {
            Some(v) if v.len() == items.len() => v,
            _ => return, // no semantic search now: the words still find what they name
        };
        let mut found: Vec<(f32, Item, String)> = scores
            .into_iter()
            .zip(items)
            .zip(std::mem::take(&mut self.rank_anchors))
            .map(|((s, it), a)| (s, it, a))
            .filter(|(s, _, _)| *s >= semantic::SHOWN)
            .collect();
        found.sort_by(|a, b| b.0.total_cmp(&a.0));
        self.section_first(&mut found);
        found.truncate(semantic::TOP);
        let before = self.picks().get(self.sel).cloned().map(|it| {
            let key = self.prov_of(&it).zip(self.row_ref(&it).map(|r| r.id.clone()));
            (it, key)
        });
        self.meaning_anchors = found.iter().map(|(_, _, a)| a.clone()).collect();
        self.meaning = Some((words, found.into_iter().map(|(s, it, _)| (s, it)).collect()));
        if self.in_list {
            self.relight(before);
        } else if self.mode == Mode::Normal && self.chip_focus.is_none() {
            // nothing was lit (no ask row: the model is off or none answers): the best match is, when close enough
            if let Some(i) = self.meaning_pick() {
                (self.in_list, self.sel) = (true, i);
            }
        }
    }

    /// A near tie within one section (#250): when a row or a step is the closest and its section's own setting is
    /// within semantic::TIE of it, the setting goes first, so it is the one lit and Enter opens the section, where
    /// the rows that nearly tied all stand. Every row of a section says the section's name, so words that name the
    /// section are close to all of them, and which row wins is noise.
    fn section_first(&self, found: &mut Vec<(f32, Item, String)>) {
        let Some((top, it, _)) = found.first() else { return };
        let (Item::Row(p, _) | Item::Step(p, _)) = it else { return };
        let label = self.providers[*p].label.as_str();
        let at = found
            .iter()
            .take_while(|(s, ..)| top - s <= semantic::TIE)
            .position(|(_, x, _)| matches!(x, Item::Setting(i) if SETTINGS[*i].0 == crate::settings_tree::page_of(label)));
        if let Some(j) = at.filter(|j| *j > 0) {
            let setting = found.remove(j);
            found.insert(0, setting);
        }
    }

    /// The best meaning match, where it is lit: close enough, and among the picks.
    fn meaning_pick(&self) -> Option<usize> {
        let (score, it) = self.meaning_now(self.query()).into_iter().next()?;
        if score < semantic::LIT {
            return None;
        }
        self.picks().iter().position(|x| *x == it)
    }

    /// The list changed under the light, a provider's finds having come in (#169): where the words chose the lit row, it
    /// is the one they name best now; where a key chose it, it stays on that row, wherever it moved.
    fn relight(&mut self, before: Option<(Item, Option<(usize, String)>)>) {
        if !self.in_list {
            return;
        }
        if !self.list_keys {
            // the words still light the row they name best, else the ask row, as follow_words lights it: a search
            // answer landing after typing rested must not drop the ask row's selection (v0.124.4); what the words mean
            // lights its best match when no row is named by them (v0.130)
            match self.words_pick() {
                Some(i) => self.sel = i,
                None => (self.in_list, self.sel) = (false, 0),
            }
            return;
        }
        let Some((it, key)) = before else { return };
        let picks = self.picks();
        let at = picks.iter().position(|x| match &key {
            Some((p, id)) => self.prov_of(x) == Some(*p) && self.row_ref(x).is_some_and(|r| &r.id == id),
            None => *x == it,
        });
        if let Some(i) = at {
            self.sel = i;
        }
    }

    /// The list is what a search from Home found: the groups, or the rest of one kind (#169).
    pub fn searching(&self) -> bool {
        matches!(self.view, View::Found(..)) || (self.view == View::Home && !self.query().trim().is_empty())
    }

    /// The words typed at Home changed: the providers are asked what they find for them once typing rests (#169); in
    /// a view that searches its own rows by them, the semantic search alone is asked (#250).
    fn search_later(&mut self) {
        if (self.view == View::Home || self.elsewhere_view()) && !self.query().trim().is_empty() {
            self.search_at = Some(Instant::now());
        } else {
            self.search_at = None;
            if self.query().trim().is_empty() {
                self.search_sent.clear(); // the same words typed again are asked again (the review's N)
            }
        }
    }

    /// Typing rested: the files are asked for the names that hold the words, the notes for the ones that say them (#169).
    fn search_now(&mut self, now: Instant) {
        let Some(at) = self.search_at else { return };
        if now.duration_since(at) < SEARCH_PAUSE {
            return;
        }
        self.search_at = None;
        let words = self.query().trim().to_string();
        let home = self.view == View::Home;
        if !(home || self.elsewhere_view()) || words.is_empty() || words == self.search_sent {
            return;
        }
        self.search_sent = words.clone();
        self.rank_now(&words);
        if !home {
            return; // the files and the notes are searched from Home; a view's own rows are found as they always were
        }
        for (label, kind) in [("files", "match"), ("notes", "find")] {
            let Some(p) = self.providers.iter().position(|x| x.label == label && x.ready && x.dead.is_none()) else {
                continue;
            };
            let uri = search_uri(label, kind, &words);
            if let Some(s) = self.server(p) {
                s.request("resources/read", json!({"uri": uri}), Kind::Hits, mcp::T_READ);
            }
        }
    }

    /// Settings under their groups' headings, as Files parts its rows (#137).
    pub(crate) fn settings_items(&self, list: &mut Vec<Item>) {
        let mut group = "";
        for i in self.settings() {
            let g = setting_group(SETTINGS[i].0);
            if g != group {
                if !group.is_empty() {
                    list.push(Item::Blank);
                }
                list.push(Item::Heading(g.into()));
                group = g;
            }
            list.push(Item::Setting(i));
        }
    }

    /// The question's page for a risky step: what will happen as the heading, what it costs under it, a row of air, then
    /// the verb's row and keep working.
    fn question_items(&self, step: &Step) -> Vec<Item> {
        let q = self.question(step);
        let mut list = vec![Item::Heading(q.heading)];
        for l in q.note.iter().flat_map(|n| crate::ui::wrap(n, self.col_w().saturating_sub(8).max(10) as usize)) {
            list.push(Item::Text(format!("  {}", l), true));
        }
        list.push(Item::Blank);
        // a question of three answers (an account's remove) is a list as a pick's values are: keep working first, then
        // the two verbs (the UI/UX manager, 2026-12-25); a question of two keeps its verb first
        if crate::question::other(&step.call).is_some() {
            list.extend([Item::Question(false), Item::Question(true), Item::QuestionOther]);
        } else {
            list.extend([Item::Question(true), Item::Question(false)]);
        }
        list
    }

    /// The question a step asks: a purge's, by its names; a step's plain words; else its own line and the last sentence of
    /// its tool's description, so a step with no words here still says what it is.
    fn question(&self, step: &Step) -> crate::question::Question {
        use crate::question::Question;
        // a batch purge's one question: the count, its names and that it cannot be undone (#a4-trash-select)
        if let Some((heading, note)) = self.files_purge_question(&step.call) {
            let verb = spark_theme::lang::tr("delete for good");
            return Question {
                heading,
                verb,
                note: Some(note),
            };
        }
        let mine = |p: usize| p == step.prov;
        let rows: Vec<&model::Row> = self
            .steps_row
            .iter()
            .filter(|_| self.view == View::Steps(step.prov))
            .chain(self.folder.iter().filter(|(p, _, _)| mine(*p)).flat_map(|(_, _, rows)| rows.rows.iter()))
            .chain(self.providers.get(step.prov).into_iter().flat_map(|p| p.rows.rows.iter()))
            .collect();
        let page = self.folder.as_ref().filter(|(p, _, _)| mine(*p)).map(|(_, _, r)| r.title.as_str());
        if let Some(q) = crate::question::of_on(&step.call, &rows, page) {
            return q;
        }
        let line = rows
            .iter()
            .find(|r| r.tool.as_ref() == Some(&step.call))
            .map_or_else(|| step.line.to_lowercase(), |r| r.text.to_lowercase());
        let note = self.tool_of(step).and_then(|t| {
            let d = t.description.trim().trim_end_matches('.');
            let last = d.rsplit(". ").next().unwrap_or(d).trim().to_lowercase();
            (!last.is_empty()).then(|| spark_theme::lang::tr(&last))
        });
        Question {
            heading: line.clone(),
            verb: line,
            note,
        }
    }

    /// The verb's row of the question.
    /// The other answer of the question asked now, where it has one (an account's remove, its home folder deleted).
    pub fn question_other(&self) -> String {
        match &self.mode {
            Mode::Confirm(s) => crate::question::other(&s.call).map(|(w, _)| w).unwrap_or_default(),
            _ => String::new(),
        }
    }

    pub fn question_verb(&self) -> String {
        match &self.mode {
            Mode::Confirm(s) => self.question(s).verb,
            _ => String::new(),
        }
    }

    fn text(&self, out: &mut Vec<Item>, words: &str, muted: bool) {
        for l in crate::ui::wrap(words, self.col_w().saturating_sub(6).max(10) as usize) {
            out.push(Item::Text(l, muted));
        }
    }

    /// Every word typed is in these words.
    fn word_in(&self, words: &str) -> bool {
        let hay = words.to_lowercase();
        self.query().to_lowercase().split_whitespace().all(|w| hay.contains(w))
    }

    pub fn pickable_item(&self, i: &Item) -> bool {
        match i {
            Item::Apps(line) => line.action.is_some(),
            Item::Files(line) => line.action.is_some(),
            Item::Row(p, r) => Self::pickable(&self.providers[*p].rows.rows[*r]),
            Item::Folder(i) => self
                .folder
                .as_ref()
                .and_then(|(_, _, rows)| rows.rows.get(*i))
                .map(Self::pickable)
                .unwrap_or(false),
            Item::Parent(i) => self
                .values_from
                .as_ref()
                .and_then(|(_, rows)| rows.rows.get(*i))
                .map(Self::pickable)
                .unwrap_or(false),
            Item::Model(i) => self.models.get(*i).map(|(_, s)| s == "serving" || s == "downloaded").unwrap_or(false),
            Item::TalkOpt => self.voice_on && !self.spark_missing(),
            Item::ModelOpt => self.answers_why().is_none(),
            Item::OpenModels => !self.spark_missing(),
            Item::Question(_) | Item::QuestionOther | Item::Key(..) | Item::HelpGo(..) | Item::HelpPart(_) => true,
            Item::Planned(_) | Item::PlanUndo | Item::Sub(_) => true,
            Item::Hit(i) => self.hits.get(*i).is_some_and(|(_, r)| Self::pickable(r)),
            Item::Dest(_) | Item::Setting(_) | Item::Below(_) | Item::StepOf(_) | Item::Step(..) | Item::Here | Item::More(..) | Item::Ask => true,
            Item::Calc(crate::calc::Calc::Answer(_)) => true,
            _ => false,
        }
    }

    /// The sum on Home's line, read with the language's decimal mark (the catalog's "decimal point"); none for words
    /// that are not a sum (#a5-calculator).
    fn calc_row(&self) -> Option<crate::calc::Calc> {
        let mark = spark_theme::lang::tr("decimal point");
        let mark = mark.chars().next().filter(|c| *c == ',' && mark.len() == 1).unwrap_or('.');
        crate::calc::calc(self.query(), mark)
    }

    /// Enter on a sum's answer: the plain copy (the compositor adapter's, never the vault's), said when it is done.
    fn calc_copy(&mut self, answer: &str) {
        self.apps.copy_said = Some(spark_theme::lang::trf("copied %s", answer));
        self.apps_request(serde_json::json!({"op": "copy", "text": answer}));
    }

    /// Where the ask row stands among the picks, when it does.
    fn ask_pick(&self) -> Option<usize> {
        self.picks().iter().position(|it| matches!(it, Item::Ask))
    }

    pub fn picks(&self) -> Vec<Item> {
        self.items().into_iter().filter(|i| self.pickable_item(i)).collect()
    }

    /// The name a pick goes by, as typed words are matched against it.
    fn name_of(&self, it: &Item) -> Option<String> {
        match it {
            Item::Apps(line) if matches!(line.action, Some(crate::apps::Action::Launch(_))) => Some(line.label.clone()),
            // a page of files is a menu typed words narrow: the row they name best is lit, so Enter acts on it
            Item::Files(line) if line.action.is_some() => Some(line.label.clone()),
            Item::Row(p, r) => Some(self.providers[*p].rows.rows[*r].text.clone()),
            Item::Folder(i) => self.folder.as_ref().and_then(|(_, _, rows)| rows.rows.get(*i)).map(|r| r.text.clone()),
            Item::Hit(i) => self.hits.get(*i).map(|(_, r)| r.text.clone()),
            Item::StepOf(k) => self.step_call(*k).map(|c| self.step_words(&c)),
            Item::Here => self.picking.as_ref().map(Picking::here),
            Item::Dest(d) => Some(spark_theme::lang::tr(DESTS[*d].name)),
            Item::Setting(i) => Some(spark_theme::lang::trc("setting", SETTINGS[*i].1)),
            Item::Below(p) => Some(spark_theme::lang::trc("setting", &section_name(&self.providers[*p].label))),
            Item::Sub(s) => Some(s.name(self)),
            Item::Key(words, ..) | Item::HelpGo(_, words, _) => Some(words.clone()),
            Item::HelpPart(k) => Some(spark_theme::lang::tr(k)),
            _ => None,
        }
        .map(|n| search::fold(&n))
    }

    /// How well the words typed name a pick: 3 the name itself, 2 the start of it, 1 the start of a
    /// word in it, 0 not by name (the words may still be found in it).
    fn name_score(&self, it: &Item) -> u8 {
        let typed = search::fold(self.query().trim());
        let Some(name) = self.name_of(it) else { return 0 };
        if typed.is_empty() || typed.contains('\n') {
            return 0;
        }
        let score = |name: &str| {
            if name == typed {
                3
            } else if name.starts_with(&typed) {
                2
            } else if !typed.contains(' ') && name.split_whitespace().any(|w| w.starts_with(&typed)) {
                1
            } else {
                0
            }
        };
        // a theme shown by its title is named by the name a command takes too (mars-conquest), the end of its row's id
        let other = self
            .row_ref(it)
            .and_then(|r| r.id.strip_prefix("theme:"))
            .and_then(|id| id.rsplit(':').next())
            .map(search::fold)
            .unwrap_or_default();
        // a switch is named by its verb too
        let also = self.row_ref(it).map(|r| search::fold(&r.also)).unwrap_or_default();
        [other, also].iter().filter(|n| !n.is_empty()).map(|n| score(n)).fold(score(&name), u8::max)
    }

    /// The pick lit as words are typed: the one they name best; the request when they name none (#28),
    /// wherever it sits: the exchange's undo comes before it and runs only when picked (#39).
    pub fn best(&self) -> Option<usize> {
        let mut best: Option<(u8, usize)> = None;
        for (i, it) in self.picks().iter().enumerate() {
            let sc = self.name_score(it);
            if sc > 0 && best.is_none_or(|(b, _)| sc > b) {
                best = Some((sc, i));
            }
        }
        best.map(|(_, i)| i)
    }

    /// The words changed: the lit row follows them; with no words, nothing is lit.
    fn follow_words(&mut self) {
        self.list_keys = false;
        // a color typed whole while one is picked: the strips follow it
        if let (Some(p), Some(c)) = (self.picker.as_mut(), crate::picker::typed(&self.input)) {
            p.set(c);
        }
        self.search_later();
        if self.mode != Mode::Normal {
            return;
        }
        self.scroll = 0;
        if self.view == View::Apps && !(matches!(self.apps.page, crate::apps::Page::List | crate::apps::Page::Hidden) && !self.input.trim().is_empty()) {
            self.in_list = false;
            self.sel = 0;
            return;
        }
        // Only searchable rows follow typing: the row the words name best is lit; words that name no row light the
        // ask row when a model answers, so Enter asks, and stay at the prompt otherwise. Model/connection/voice
        // controls keep their explicit keyboard selection; a request must not pick one.
        match self.words_pick() {
            Some(i) => {
                self.in_list = true;
                self.sel = i;
            }
            None => {
                self.in_list = false;
                self.sel = 0;
            }
        }
    }

    /// The row the words light: the one they name best, the first app in the list of apps; else what they mean, when
    /// close enough (v0.130, in any view that searches by them: #250); else the ask row, so Enter asks.
    fn words_pick(&self) -> Option<usize> {
        let named = if self.view == View::Apps {
            self.picks()
                .iter()
                .position(|it| matches!(it, Item::Apps(line) if matches!(line.action, Some(crate::apps::Action::Launch(_)))))
        } else {
            self.best().filter(|_| !self.query().trim().is_empty())
        };
        // a sum's answer on Home is lit first, so Enter copies it (#a5-calculator)
        let answer = (self.view == View::Home)
            .then(|| self.picks().iter().position(|it| matches!(it, Item::Calc(crate::calc::Calc::Answer(_)))))
            .flatten();
        answer.or(named).or_else(|| self.meaning_pick()).or_else(|| self.ask_pick())
    }

    /// Enter on the ask row: the words go to spark as a request. From a place whose prompt is a filter (Apps, a
    /// folder) they move to the request first, in the conversation, so the filter stays what it was.
    fn ask_from_row(&mut self) {
        if self.request_prompt() {
            return self.ask();
        }
        let words = self.input.trim().to_string();
        self.set_input(String::new());
        self.go(View::Conversation);
        self.set_input(words);
        self.ask();
    }

    /// A place's state for the home (the dialog design notes): what it holds now, from what the dialog already has, cheaply;
    /// None keeps what it is for until it is known.
    pub fn dest_state(&self, d: usize) -> Option<String> {
        let sep = crate::ui::SEP;
        let prov = |l: &str| self.providers.iter().find(|p| p.label == l && p.dead.is_none() && p.ready);
        match DESTS[d].name {
            "apps" => {
                // the catalog's counts, once it has been read (tick asks for it at the home)
                if !self.apps.loaded {
                    return None;
                }
                if self.apps.entries.is_empty() {
                    return Some(spark_theme::lang::tr("none installed"));
                }
                let hidden = self.apps.hidden().len();
                let mut s = spark_theme::lang::trf("%s installed", &self.apps.visible("").len().to_string());
                if hidden > 0 {
                    s.push_str(&format!("{}{}", sep, spark_theme::lang::trf("%s hidden", &hidden.to_string())));
                }
                return Some(s);
            }
            // what the section says it holds now: your home's count, the time since the machine started (v0.169)
            "files" | "power" => {
                return prov(DESTS[d].name).map(|p| p.title.clone()).filter(|t| !t.trim().is_empty());
            }
            "settings" => {
                // the look and the screens, from what their sections say, whichever are known; never the network: a
                // network's name is no business of the home's first screen
                let mut parts = vec![];
                if let Some(t) = prov("theme")
                    .map(|p| p.title.split(sep).next().unwrap_or("").trim().to_string())
                    .filter(|t| !t.is_empty())
                {
                    parts.push(t.to_lowercase());
                }
                if let Some(t) = prov("display").map(|p| p.title.clone()).filter(|t| !t.is_empty()) {
                    parts.push(t.to_lowercase());
                }
                return (!parts.is_empty()).then(|| parts.join(sep));
            }
            "help" => return Some(spark_theme::lang::trf("%s shortcuts", &self.shortcuts().to_string())),
            // system: the last check, as its check row says it (the dialog design notes, v0.129)
            "system" => {
                return prov("system")
                    .and_then(|p| p.rows.rows.iter().find(|r| r.id == "system:check"))
                    .and_then(|r| r.columns.first().cloned());
            }
            "notes" | "calendar" => {}
            "workspaces" => {
                // the windows open and their apps, each named once; the layouts where no window is. With no desktop
                // the window section says so, and the layouts are what the place holds
                if self.providers.iter().any(|p| p.label == "window" && p.dead.is_none() && !p.ready) {
                    return None;
                }
                let names = |l: &str, tool: &str| -> Vec<String> {
                    prov(l)
                        .map(|p| {
                            p.rows
                                .rows
                                .iter()
                                .filter(|r| {
                                    r.tool.as_ref().is_some_and(|t| t.name == tool) && (l != "layout" || saved_layout(r, &|w| spark_theme::lang::tr(w)))
                                })
                                .map(|r| r.text.to_lowercase())
                                .collect()
                        })
                        .unwrap_or_default()
                };
                let count = |n: usize, one: &str, many: &str| spark_theme::lang::trn(n as u64, one, many);
                let windows = names("window", "window_focus");
                let layouts = names("layout", "layout_open");
                let desktop = prov("window").is_some_and(|p| p.title != spark_theme::lang::tr("no desktop"));
                return if !windows.is_empty() {
                    let mut apps: Vec<&str> = vec![];
                    for w in &windows {
                        if !apps.contains(&w.as_str()) {
                            apps.push(w);
                        }
                    }
                    Some(format!("{}{}{}", count(windows.len(), "%s window", "%s windows"), sep, apps.join(", ")))
                } else if desktop {
                    Some(if layouts.is_empty() {
                        spark_theme::lang::tr("no windows open")
                    } else {
                        format!(
                            "{}{}{}",
                            spark_theme::lang::tr("no windows open"),
                            sep,
                            spark_theme::lang::trnc("workspaces", layouts.len() as u64, "%s layout", "%s layouts")
                        )
                    })
                } else if layouts.is_empty() {
                    None
                } else {
                    Some(format!(
                        "{}{}{}",
                        spark_theme::lang::trnc("workspaces", layouts.len() as u64, "%s layout", "%s layouts"),
                        sep,
                        layouts.join(", ")
                    ))
                };
            }
            _ => return None,
        }
        let count = |n: usize, one: &str, many: &str| spark_theme::lang::trn(n as u64, one, many);
        let said = match DESTS[d].name {
            "notes" => {
                // the count and the newest note's day: what a note says is no business of home's first screen, as a
                // network's name is not (v0.169)
                let p = prov("notes")?;
                let notes: Vec<&model::Row> = p.rows.rows.iter().filter(|r| r.tool.as_ref().is_some_and(|t| t.name == "notes_open")).collect();
                let total = p.title.split_whitespace().next().and_then(|n| n.parse::<usize>().ok()).unwrap_or(notes.len());
                match notes.first() {
                    None => spark_theme::lang::tr("no notes yet"),
                    Some(n) => {
                        let mut s = count(total, "%s note", "%s notes");
                        if let Some(when) = n.columns.first().filter(|c| !c.is_empty()) {
                            s.push_str(&format!("{}{}", sep, spark_theme::lang::trf("last %s", when)));
                        }
                        s
                    }
                }
            }
            "calendar" => {
                // the first reminder, due or ahead: its sign is a dot or a ring, its group says when
                let p = prov("reminders")?;
                let next = p.rows.rows.iter().find(|r| r.group.is_some() && (r.sign == "dot" || r.sign == "ring"));
                match next {
                    None => spark_theme::lang::tr("no reminders ahead"),
                    Some(r) => {
                        let at = r.columns.first().cloned().unwrap_or_default();
                        match r.group.as_deref().unwrap_or("") {
                            "due" => spark_theme::lang::trf("due now: %s", &r.text),
                            g @ ("today" | "tomorrow") => format!("{} {} {}", spark_theme::lang::tr(g), at, r.text),
                            _ => format!("{} {}", at, r.text),
                        }
                    }
                }
            }
            _ => return None,
        };
        Some(said)
    }

    // ---- keys

    /// The cursor as (line, column) in the draft's lines.
    fn at(&self) -> (usize, usize) {
        let before: String = self.input.chars().take(self.cursor).collect();
        let line = before.matches('\n').count();
        let col = before.rsplit('\n').next().map(|l| l.chars().count()).unwrap_or(0);
        (line, col)
    }

    /// The cursor put at (line, column), the column held to the line's length.
    fn put_at(&mut self, line: usize, col: usize) {
        let mut n = 0;
        for (i, l) in self.input.split('\n').enumerate() {
            let len = l.chars().count();
            if i == line {
                self.cursor = n + col.min(len);
                return;
            }
            n += len + 1;
        }
        self.cursor = self.input.chars().count();
    }

    fn lines(&self) -> usize {
        self.input.matches('\n').count() + 1
    }

    /// The row lit at the empty line (the layout in pixels), at home and in every place: the line still holds the
    /// keys, as it does while words light their best match. Enter opens the row; Up is the line's, and a letter is typed.
    pub(crate) fn at_rest(&self) -> bool {
        self.pixels && self.rests() && self.in_list && !self.list_keys && self.input.is_empty()
    }

    /// A view that keeps a row lit at its empty line (v0.190): home, and every place that is a list, so Enter acts the
    /// moment it opens, as Spotlight, KRunner, GNOME Settings and the Start menu do. Not the talk or a preview. A theme's
    /// pages light their row too (group five): the root its gallery, a work's page its first row, apply or, on the theme
    /// worn, terminal palette; the key row says the lit row's own word (v0.172 lit none and said apply).
    fn rests(&self) -> bool {
        !matches!(self.view, View::Conversation | View::Preview) && !self.files.pane && !self.apps.pane
    }

    /// The layout in pixels keeps a row lit, at home and in a place, while the line is empty and holds the keys, as
    /// the words typed light the row they name best: Enter opens it. main.rs calls it before a frame.
    pub fn rest_light(&mut self) {
        if self.pixels
            && self.rests()
            && self.mode == Mode::Normal
            && !self.in_list
            && self.input.is_empty()
            && self.chip_focus.is_none()
            && self.scroll == 0
            && self.motion.is_none()
            && self.pending.is_none()
            && self.staged.is_none()
            && self.first_pick_shows()
        {
            let n = self.picks().len();
            if n > 0 {
                self.in_list = true;
                self.list_keys = false;
                self.sel = self.sel.min(n - 1);
            }
        }
    }

    /// The row a page opens on, among its picks: storage on its first plugged-in drive (the first row that ejects),
    /// else on its first row, the system disk (page-changes storage 4); every other page on its first row.
    pub(crate) fn opens_on(&self) -> usize {
        let named = match &self.view {
            View::Section(p) => self.providers.get(*p).map(|x| &x.rows),
            View::Folder(p, uri) => self.folder.as_ref().filter(|(q, u, _)| q == p && u == uri).map(|(_, _, r)| r),
            _ => None,
        }
        .and_then(|r| r.opens_on.clone());
        if let Some(i) = named.and_then(|id| self.picks().iter().position(|it| self.row_ref(it).is_some_and(|r| r.id == id))) {
            return i;
        }
        let View::Section(p) = self.view else { return 0 };
        // display on its main screen pick, under the picture of the screens (group five)
        if self.providers.get(p).is_some_and(|x| x.label == "display") {
            return self
                .picks()
                .iter()
                .position(|it| matches!(it, Item::Row(q, r) if self.providers[*q].rows.rows[*r].id == "display:main"))
                .unwrap_or(0);
        }
        if self.providers.get(p).is_none_or(|x| x.label != "storage") {
            return 0;
        }
        self.picks()
            .iter()
            .position(|it| matches!(it, Item::Row(q, r) if self.providers[*q].rows.rows[*r].more.iter().any(|m| m.name == "storage_eject")))
            .unwrap_or(0)
    }

    /// The row a folder page opens on, once, as its rows land (group five): the gallery on the theme in use, your
    /// themes on the first theme of yours. Every other folder keeps its first row.
    pub fn folder_opens_on(&mut self) {
        let View::Folder(_, uri) = &self.view else { return };
        if self.in_list || self.sel != 0 {
            return;
        }
        let yours = uri == "spark-shell://theme/rows/yours";
        // a window's page on its workspace, so the pane holds the workspaces at full screen
        let window = uri.starts_with("spark-shell://window/rows/window/");
        if !yours && !window && !crate::appearance::gallery(&self.view) {
            return;
        }
        let picks = self.picks();
        let want = |r: &model::Row| {
            if yours {
                r.id.starts_with("theme:entry:")
            } else if window {
                r.id == "window:page:workspace"
            } else {
                r.sign == "dot"
            }
        };
        if let Some(i) = picks.iter().position(|it| self.row_ref(it).is_some_and(want)) {
            self.sel = i;
            self.in_list = true;
        }
    }

    /// The first row that can be lit shows with the page at its top. A page of facts taller than the window (about)
    /// lights none at rest, so it opens at its top; Down lights that row and brings it into view.
    fn first_pick_shows(&self) -> bool {
        let items = self.items();
        items.iter().position(|it| self.pickable_item(it)).is_none_or(|i| i < self.list_room() as usize)
    }

    /// An arrow while a step asks for a value (v0.172): a color's strips take it, and the prompt says the color they
    /// make; for any other value Up and Down move between the prompt's lines and Left and Right are its cursor's.
    /// The list behind stands still: its lit row is the one that asked. False where no step asks or the key is the
    /// cursor's.
    fn ask_arrow(&mut self, dx: i8, dy: i8) -> bool {
        if !matches!(self.mode, Mode::Ask { .. }) {
            return false;
        }
        if let Some(p) = self.picker.as_mut() {
            // up and down change the strip and no color: what is typed stays, a color's name among it
            if dy != 0 {
                p.row(dy > 0);
                return true;
            }
            p.step(dx > 0);
            let hex = crate::picker::hex_of(p.value());
            self.offer_name(hex);
            return true;
        }
        if dy == 0 {
            return false;
        }
        self.name_lit = None;
        let (l, c) = self.at();
        if dy < 0 && l > 0 {
            self.put_at(l - 1, c);
        } else if dy > 0 && l + 1 < self.lines() {
            self.put_at(l + 1, c);
        }
        true
    }

    /// A swatch of the picker clicked: the color follows it, as an arrow's step does.
    pub fn picker_click(&mut self, strip: crate::picker::Strip, i: usize) {
        let Some(p) = self.picker.as_mut() else { return };
        p.pick(strip, i);
        let hex = crate::picker::hex_of(p.value());
        self.offer_name(hex);
    }

    pub fn up(&mut self) {
        if self.ask_arrow(0, -1) {
            return;
        }
        self.name_lit = None;
        if self.preview_key() {
            return if self.zoomed() { self.preview_pan(0.0, -1.0) } else { self.preview_file(-1) };
        }
        // a form of files holds the prompt: the list behind it stands still, and no old request comes in its place
        if self.files_form_nav().is_some() {
            return;
        }
        self.keep_lit = None;
        if self.in_list && !self.at_rest() {
            if self.sel == 0 {
                self.in_list = false; // above the first row is the prompt
                self.list_keys = false;
                self.scroll = 0; // and the list from its top: a scroll past its last row is let go (v0.129.1)
            } else {
                self.sel -= 1;
            }
        } else {
            let (l, c) = self.at();
            if l > 0 {
                self.put_at(l - 1, c);
            } else {
                self.recall_prompt(true);
            }
        }
    }

    pub fn down(&mut self) {
        if self.ask_arrow(0, 1) {
            return;
        }
        self.name_lit = None;
        if self.preview_key() {
            return if self.zoomed() { self.preview_pan(0.0, 1.0) } else { self.preview_file(1) };
        }
        self.keep_lit = None;
        if self.at_rest() {
            self.list_keys = true; // the row lit at the empty line: Down hands the list the keys and moves on
        }
        if self.in_list {
            // words typed lit a file: the first Down hands the keys to the list and keeps it lit, so Space
            // checks it (#163)
            if !self.input.is_empty() && !self.list_keys {
                self.list_keys = true;
                if self.lit_has_page() {
                    return;
                }
            }
            if self.sel + 1 < self.picks().len() {
                self.sel += 1;
            } else {
                // past the last row the list still scrolls, a line at a time, so what stands under it (help's note)
                // comes into view (the dialog design notes, v0.127.2)
                self.scroll = crate::ui::body_scroll(self) + 1;
            }
            return;
        }
        let (l, c) = self.at();
        if l + 1 < self.lines() {
            self.put_at(l + 1, c);
        } else if self.history_at.is_some() && self.recall_prompt(false) {
            // Down restores the unfinished draft before it can enter the list.
        } else if !self.picks().is_empty() && self.chip_focus.is_none() {
            self.in_list = true;
            self.list_keys = true;
            self.sel = 0;
        }
    }

    /// The lit row is a file with a page of its own: Space can show it (#120).
    /// The lit row's step that shows its page, said "view" with a page behind it: the provider and the page.
    pub(crate) fn lit_view_step(&self) -> Option<(usize, String)> {
        if !self.in_list {
            return None;
        }
        let it = self.picks().get(self.sel)?.clone();
        let p = self.prov_of(&it)?;
        let r = self.row_ref(&it)?;
        r.tool
            .iter()
            .chain(r.more.iter())
            .find(|c| view_step(c))
            .and_then(|c| c.children.clone())
            .map(|u| (p, u))
    }

    fn lit_has_page(&self) -> bool {
        self.in_list && self.picks().get(self.sel).and_then(|it| self.row_ref(it)).is_some_and(|r| r.page.is_some())
    }

    fn recall_prompt(&mut self, older: bool) -> bool {
        if self.mode != Mode::Normal
            || self.pending.is_some()
            || self.running.is_some()
            || self.staged.is_some()
            || self.chip_focus.is_some()
            || self.prompt_history.is_empty()
        {
            return false;
        }
        let next = match (self.history_at, older) {
            (None, true) => {
                self.history_draft = Some((self.input.clone(), self.cursor, self.target.clone()));
                Some(self.prompt_history.len() - 1)
            }
            (Some(i), true) => Some(i.saturating_sub(1)),
            (Some(i), false) if i + 1 < self.prompt_history.len() => Some(i + 1),
            (_, false) => None,
        };
        if let Some(i) = next {
            self.input = self.prompt_history[i].clone();
            self.cursor = self.input.chars().count();
            self.target = None;
        } else if let Some((draft, cursor, target)) = self.history_draft.take() {
            self.input = draft;
            self.cursor = cursor;
            self.target = target;
        }
        self.history_at = next;
        self.in_list = false;
        self.sel = 0;
        true
    }

    fn leave_history(&mut self) {
        self.history_at = None;
        self.history_draft = None;
    }

    fn remember_prompt(&mut self, words: &str) {
        self.leave_history();
        if words.is_empty() || words.chars().count() > INPUT_MAX {
            return;
        }
        if self.prompt_history.back().is_none_or(|last| last != words) {
            if self.prompt_history.len() == 50 {
                self.prompt_history.pop_front();
            }
            self.prompt_history.push_back(words.to_string());
        }
    }

    /// A key that types: it goes to the prompt, wherever the focus was.
    pub fn typed(&mut self, c: char) {
        if self.preview_picture_key(c) {
            return;
        }
        // Space on a step of spark's plan skips it (line 119)
        if c == ' ' && self.mode == Mode::Normal && self.plan_skip() {
            return;
        }
        // Space with nothing typed, or with the keys on the list: back from a preview, a switch, a check (#120, #163)
        if c == ' ' && (self.input.is_empty() || self.list_keys) && self.mode == Mode::Normal && self.chip_focus.is_none() && self.pending.is_none() {
            if self.view == View::Preview {
                // a sound or a video: Space plays and pauses, as a player's does (#151); else back to the list
                if self.preview_plays() {
                    return self.preview_play_pause();
                }
                return self.back_key();
            }
            if let Some(it) = self
                .picks()
                .get(self.sel)
                .cloned()
                .filter(|it| self.in_list && (self.own_switch(it).is_some() || self.row_ref(it).is_some_and(|r| r.switch.is_some())))
            {
                self.flip_or_keep(&it); // a switch: Space flips it, as Enter and a click do (#183)
                return;
            }
            // in a files folder Space selects the lit row while it is the select key (v0.125.1, #224); a form's name takes the space
            if self.files_pane_view().is_some() && !self.files.form() && self.space_selects() {
                return self.files_check();
            }
            if self.in_list && self.input.is_empty() && !self.at_rest() {
                return self.refuse(&spark_theme::lang::tr("nothing to select here"));
                // a lit row: Space is no letter of a search not begun (#196)
            }
        }
        self.text_key(c);
    }

    /// Whether Space is the select key (the default): then it selects in files, and keeps its other meanings elsewhere;
    /// rebound (Insert), Space is a plain key.
    fn space_selects(&self) -> bool {
        use ratatui::crossterm::event::{KeyCode, KeyEvent, KeyModifiers};
        self.cfg.keys.action(KeyEvent::new(KeyCode::Char(' '), KeyModifiers::NONE)) == Some(HintKey::Select)
    }

    /// The select key: in a files folder the selection (Space by default); elsewhere the key does what Space does (a
    /// switch flips, a space is typed) while it is Space, and says there is nothing to select once it is rebound.
    fn select_key(&mut self) {
        if self.preview_key() && self.notes_floor.is_some() && self.picking.is_none() && self.attaching.is_none() {
            // The folder may still be reloading on return. Select the previewed row by identity.
            let id = self.preview.as_ref().filter(|p| crate::files::checkable(p.row())).map(|p| p.row().id.clone());
            self.back_key();
            if let Some(id) = id.filter(|_| self.files_pane_view().is_some()) {
                self.files_toggle(&id);
            }
            return;
        }
        if self.files_pane_view().is_some() && self.mode == Mode::Normal {
            // the selection while the list holds the keys: nothing typed, or the keys handed to the list by Down or a
            // click; with words typed Space is a letter of the search (#163), and a form's name takes a space
            let list_keys = self.input.is_empty() || self.list_keys;
            if !self.files.form() && list_keys {
                return self.files_check();
            }
            if !self.space_selects() {
                return self.refuse(&spark_theme::lang::tr("nothing to select here: Esc goes back to the list"));
            }
        } else if !self.space_selects() {
            return self.refuse(&spark_theme::lang::tr("nothing to select here"));
        }
        self.typed(' ');
    }

    /// The view key, F3: the lit row in the view, in any list with one, words typed or not: no word typed reaches a
    /// function key. In the view it is the way back, as in every viewer. Bound to a letter or Delete in a person's own
    /// keys, it views while the list holds the keys, and is that letter or Delete everywhere else.
    fn view_key(&mut self) {
        let own = self.cfg.keys.typed(HintKey::View);
        if own.is_none() && self.preview_key() {
            return self.back_key();
        }
        let typing = own.is_some() && !self.input.is_empty() && !self.list_keys;
        let free = !typing && self.mode == Mode::Normal && self.chip_focus.is_none() && self.pending.is_none();
        if free && self.files_page_open() && !self.files.form() {
            self.files_page_key(HintKey::View);
            return;
        }
        if free && self.open_theme_preview() {
            return;
        }
        if free && !self.files_page_open() && self.lit_has_page() && self.open_preview() {
            return;
        }
        // a row whose page is one of its steps (a window's, a saved layout's, a volume's: group five): F3 opens it
        if free && !self.files_page_open() {
            if let Some((p, uri)) = self.lit_view_step() {
                return self.open_children(p, &uri);
            }
        }
        if let Some(key) = own {
            return self.prompt_takes(key);
        }
        if !self.key_held() {
            self.files_nothing(HintKey::View);
        }
    }

    /// Whether the list holds the keys: a row lit, no word being typed, nothing asked, no control in focus. A row key
    /// set on a letter or Delete acts only then.
    fn list_holds_keys(&self) -> bool {
        self.in_list
            && !self.at_rest()
            && (self.input.is_empty() || self.list_keys)
            && self.mode == Mode::Normal
            && self.chip_focus.is_none()
            && self.pending.is_none()
    }

    /// Whether Delete is the list's: a row lit, and the keys handed to the list or no word on the prompt to edit (a page
    /// just opened, its first row lit).
    fn delete_is_the_lists(&self) -> bool {
        let free = self.mode == Mode::Normal && self.chip_focus.is_none() && self.pending.is_none();
        self.in_list && free && (self.list_keys || self.input.is_empty())
    }

    /// Delete removes the lit object where it is the list's; on the prompt it edits the words. False there.
    fn delete_removes(&mut self) -> bool {
        if !self.delete_is_the_lists() {
            return false;
        }
        // a folder pick or an attach holds the rows: Delete removes nothing under it, as F8 does not
        if self.picking.is_some() || self.attaching.is_some() {
            return self.key_held();
        }
        if self.files_pane_view().is_some() {
            self.files_key(HintKey::Trash);
            return true;
        }
        self.row_remove()
    }

    /// The lit object's removal, as its own step: a row's, or a category of Apps. False where the row has none.
    fn row_remove(&mut self) -> bool {
        if !self.in_list {
            return false;
        }
        if self.apps_remove() {
            return true;
        }
        let Some((p, row)) = self.lit_row() else { return false };
        let Some(call) = row.delete else { return false };
        self.pick_step(p, call, &row.text);
        true
    }

    /// Whether a key counts: as its binding says, and Delete held counts once where it removes, so holding it walks
    /// down no list.
    pub fn takes(&self, key: &ratatui::crossterm::event::KeyEvent) -> bool {
        let held = key.kind == ratatui::crossterm::event::KeyEventKind::Repeat && self.cfg.keys.action(*key) == Some(HintKey::Delete);
        self.cfg.keys.takes(key) && !(held && self.delete_is_the_lists())
    }

    /// The prompt's own use of a key: the letter typed, Delete and Backspace at the cursor.
    fn prompt_takes(&mut self, key: HintKey) {
        match key {
            HintKey::Char(' ') => self.typed(' '),
            HintKey::Char(c) => self.text_key(c),
            HintKey::Delete => self.delete(),
            HintKey::Backspace => self.backspace(),
            _ => {}
        }
    }

    /// A row key set on a letter or Delete, while the list does not hold the keys: it is that letter or Delete, as
    /// view_key's is. A key of the files' alone is the letter outside them too. True when the prompt took it.
    fn row_key_typed(&mut self, key: HintKey) -> bool {
        use HintKey::*;
        if !matches!(key, Rename | Open | Copy | Move | New | Trash | CopyPath | Actions | Select) {
            return false;
        }
        if key == Select && self.preview_key() && self.notes_floor.is_some() {
            return false;
        }
        let Some(own) = self.cfg.keys.typed(key) else { return false };
        if self.list_holds_keys() && (matches!(key, Rename | Actions) || self.files_pane_view().is_some()) {
            return false;
        }
        self.prompt_takes(own);
        true
    }

    /// A key that wants the prompt free says what holds it, and true: a question, an answer being typed, a form, a
    /// pick. It acts in none of them.
    pub(crate) fn key_held(&mut self) -> bool {
        let why = match self.mode {
            Mode::Normal if (self.view == View::Apps && self.apps.form()) || (self.files_page_open() && self.files.form()) => {
                spark_theme::lang::tr("finish this first: Enter saves, Esc cancels")
            }
            Mode::Normal if self.picking.is_some() || self.attaching.is_some() => spark_theme::lang::tr("finish this first: Enter picks, Esc cancels"),
            Mode::Normal => return false,
            Mode::Confirm(_) => spark_theme::lang::tr("the question takes Enter on a row"),
            Mode::Listening => spark_theme::lang::tr("listening: Esc cancels"),
            _ => spark_theme::lang::tr("finish this first: Enter or Esc"),
        };
        self.refuse(&why);
        true
    }

    /// F2: the lit row's rename, the form in the prompt, the name as it is. Any row with a rename step; apps' categories.
    fn rename_key(&mut self) {
        if self.view == View::Apps {
            return self.apps_rename();
        }
        if self.files_page_open() {
            self.files_page_key(HintKey::Rename);
            return;
        }
        let renames = |c: &&Call| c.name.ends_with("_rename");
        if matches!(self.view, View::Steps(_)) {
            let at = self
                .steps_row
                .as_ref()
                .and_then(|r| r.tool.iter().chain(r.more.iter()).position(|c| renames(&c)));
            return match at {
                Some(k) => {
                    self.light(k);
                    self.enter()
                }
                None => self.refuse(&spark_theme::lang::tr("nothing to rename here")),
            };
        }
        let lit = self.lit_row().filter(|_| self.in_list);
        let call = lit.as_ref().and_then(|(_, r)| r.tool.iter().chain(r.more.iter()).find(renames).cloned());
        match (lit, call) {
            (Some((p, row)), Some(call)) => self.pick_step(p, call, &row.text),
            _ => self.files_nothing(HintKey::Rename),
        }
    }

    /// F9: the row's actions, the whole dialog over; `details` in apps.
    fn actions_key(&mut self) {
        // a dim key does nothing (cyan, v0.231: "no actions here" at the foot moved the page up)
        if !self.actions_here() {
            return;
        }
        if self.files_pane_view().is_some() {
            return match self.files.page {
                crate::files::Page::Actions(_) => {
                    // the menu again: it closes, and the details beside the list with it
                    self.files_back();
                    self.files.pane = false;
                }
                crate::files::Page::Conflict(_) => {
                    self.files_page_key(HintKey::Actions);
                }
                _ => {
                    let row = self.lit_row().filter(|_| self.in_list).map(|(_, r)| r);
                    self.files_actions(row);
                }
            };
        }
        if self.view == View::Apps {
            if !self.apps_details() {
                self.refuse(&spark_theme::lang::tr("no details here"));
            }
            return;
        }
        // an app found by a search: the details it has in Apps; the apps at work keep the search where it is
        let found = self.picks().get(self.sel).filter(|_| self.in_list).and_then(|it| match it {
            Item::Apps(line) => match &line.action {
                Some(crate::apps::Action::Launch(id)) => Some(id.clone()),
                _ => None,
            },
            _ => None,
        });
        if let Some(id) = found {
            if self.apps.pending.as_ref().is_some_and(|(_, op)| op != "details") {
                return self.refuse(&spark_theme::lang::tr("the apps are busy: a moment"));
            }
            self.go(View::Apps);
            self.apps.panel = false; // found by name, the app opens as its page (line 089)
            return self.apps_activate(crate::apps::Action::Details(id));
        }
        // the actions are the panel: over the page in a window, full screen's third column (line 134)
        let opened = if self.pixels { self.open_panel() } else { self.open_steps() };
        if !opened {
            self.refuse(&spark_theme::lang::tr("no actions here"));
        }
    }

    /// "timer LENGTH WORDS" typed over the calendar and Enter: the clock section's new timer runs with the words after
    /// "timer" as its length and words (#a5-timer). Anything else typed there is left to the calendar as before.
    fn calendar_timer(&mut self) -> bool {
        if self.mode != Mode::Normal || !self.is_calendar() {
            return false;
        }
        let typed = self.query().trim().to_string();
        let Some(rest) = typed.strip_prefix("timer ").map(str::trim).filter(|r| !r.is_empty()) else {
            return false;
        };
        let Some(p) = self.providers.iter().position(|q| q.label == "clock") else {
            return false;
        };
        let Some(row) = self.providers[p]
            .rows
            .rows
            .iter()
            .find(|r| r.tool.as_ref().is_some_and(|t| t.name == "timer_start"))
            .cloned()
        else {
            return false;
        };
        let Some(mut call) = row.tool.clone() else { return false };
        call.ask.clear();
        call.arguments.insert("length".to_string(), Value::String(rest.to_string()));
        self.set_input(String::new());
        self.pick_step(p, call, &row.text);
        true
    }

    /// The keys that act on the lit row, or the folder on screen: each one says why where it cannot.
    /// F5 and F6 on the calendar: the new timer and the stopwatch, whose rows carry the keys (group six), not the key row
    fn clock_shortcut(&self, key: HintKey) -> Option<usize> {
        if !self.is_calendar() || !self.input.is_empty() || self.mode != Mode::Normal {
            return None;
        }
        let tool = match key {
            HintKey::Copy => "timer_start",
            HintKey::Move => "stopwatch_run",
            _ => return None,
        };
        self.picks()
            .iter()
            .position(|it| self.row_ref(it).and_then(|r| r.tool.as_ref()).is_some_and(|c| c.name == tool))
    }

    fn row_key(&mut self, key: HintKey) {
        if self.key_held() {
            return;
        }
        if let Some(at) = self.clock_shortcut(key) {
            self.sel = at;
            self.in_list = true;
            return self.enter();
        }
        if key == HintKey::Open && self.module_settings_key() {
            return;
        }
        match key {
            HintKey::Rename => self.rename_key(),
            HintKey::Actions => self.actions_key(),
            HintKey::Trash if self.files_pane_view().is_none() && self.row_remove() => {}
            _ if self.lit_step_key(key) => {}
            _ if self.row_named_key(key) => {}
            _ => self.files_key(key),
        }
    }

    /// A key a step of the lit row wears (the stopwatch's new lap: F7) does that step, as the step picked from its
    /// actions would (#a5-timer). Files keep their own keys.
    fn lit_step_key(&mut self, key: HintKey) -> bool {
        let label = self.cfg.keys.label(key).to_string();
        if label.is_empty() || self.files_pane_view().is_some() {
            return false;
        }
        let Some((p, row)) = self.lit_row().filter(|_| self.in_list) else {
            return false;
        };
        let Some(call) = row.more.iter().find(|c| c.key.as_deref() == Some(label.as_str())).cloned() else {
            return false;
        };
        self.pick_step(p, call, &row.text);
        true
    }

    /// A key a row of the view wears as its own (new note: F7) does that row, as Enter on it would (v0.169). Files
    /// keep their own keys.
    fn row_named_key(&mut self, key: HintKey) -> bool {
        let label = self.cfg.keys.label(key).to_string();
        if label.is_empty() || self.files_pane_view().is_some() {
            return false;
        }
        let picks = self.picks();
        let Some(at) = picks
            .iter()
            .position(|it| self.row_ref(it).is_some_and(|r| r.key.as_deref() == Some(label.as_str())))
        else {
            return false;
        };
        self.sel = at;
        self.in_list = true;
        self.enter();
        true
    }

    /// A printable key not bound to an action. Remapping removes its old shortcut.
    pub fn text_key(&mut self, c: char) {
        self.keep_lit = None;
        if c.is_control() {
            return;
        }
        // the question takes no words: its rows answer it
        if matches!(self.mode, Mode::Confirm(_)) {
            self.refuse(&spark_theme::lang::tr("the question takes Enter on a row"));
            return;
        }
        // typing is the prompt's: a control's focus (Tab) lets go, so Enter goes with the words, not the control
        self.chip_focus = None;
        // typing over the commands spark planned starts clean: the plan is dropped, as Esc drops it
        if self.staged_now() {
            self.staged = None;
            self.set_input(String::new());
        }
        self.insert(&c.to_string());
        self.follow_words();
    }

    fn plain_text_input(&self) -> bool {
        match &self.mode {
            Mode::Ask { step, field, masked: false } => self
                .tool_of(step)
                .and_then(|t| t.schema.get("properties"))
                .and_then(|p| p.get(field))
                .is_some_and(gate::plain_text),
            _ => false,
        }
    }

    fn empty_answer_allowed(&self, step: &Step, field: &str) -> bool {
        self.tool_of(step)
            .and_then(|tool| tool.schema.get("properties"))
            .and_then(|properties| properties.get(field))
            .is_some_and(|schema| schema.get("type").and_then(Value::as_str) == Some("string") && schema.get("minLength").and_then(Value::as_u64) == Some(0))
    }

    /// Shift+Enter: a new line in a draft or an explicitly literal text field.
    pub fn newline(&mut self) {
        if self.mode == Mode::Normal || self.plain_text_input() {
            self.insert("\n");
        }
    }

    /// Whether the keypad stands under the line now: it came up for the question asked now, on this page.
    pub fn keypad_up(&self) -> bool {
        self.keypad.shown && self.keypad_for.as_ref() == Some(&self.pad_key())
    }

    /// The question on the line and the page it is asked on, as the keypad knows them: the kind of question, which
    /// field or code, and the view.
    fn pad_key(&self) -> (u8, String, View) {
        let (kind, which) = match &self.mode {
            Mode::Normal => (0, String::new()),
            Mode::Confirm(_) => (1, String::new()),
            Mode::Ask { field, .. } => (2, field.clone()),
            Mode::Pair { kind, .. } => (3, kind.clone()),
            Mode::Elicit { at, .. } => (4, at.to_string()),
            Mode::Listening => (5, String::new()),
            Mode::Apply(_) => (6, String::new()),
        };
        (kind, which, self.view.clone())
    }

    /// The keypad goes with what it came up for: a question asked or ended, a page opened, by a key, a provider or
    /// a press. Run before each frame, so a question that came and went in between is seen.
    pub fn keypad_settle(&mut self) {
        if self.keypad.shown && !self.keypad_up() {
            self.keypad_away();
        }
        // a secret on the line hides the docked keyboard first, and so does a line that takes no words
        if matches!(self.dock, Dock::Asked | Dock::Up) && (self.secret_line() || !self.typing_line()) {
            self.undock();
        }
    }

    /// Whether a plain field brings the docked keyboard: spark-shell and sway here, and not refused this time.
    fn dock_wanted(&self) -> bool {
        self.dock_able && !self.cfg.spark_shell.is_empty() && self.dock != Dock::Refused
    }

    /// The docked keyboard home brought goes, and home's size comes back (spark-shell keeps what it was).
    pub fn undock(&mut self) {
        if matches!(self.dock, Dock::Asked | Dock::Up) {
            self.dock = Dock::Off;
            self.undock_owed = true;
            self.jobs.push(Job::Run(
                Helper::Undock,
                vec![
                    self.cfg.spark_shell.clone(),
                    "desktop".into(),
                    "keyboard".into(),
                    "screen".into(),
                    "undock-home".into(),
                ],
            ));
        }
    }

    /// The line takes a secret: a hidden answer, or a pairing's PIN or passkey.
    fn secret_line(&self) -> bool {
        matches!(&self.mode, Mode::Ask { masked: true, .. }) || matches!(&self.mode, Mode::Pair { kind, .. } if kind == "pin" || kind == "passkey")
    }

    /// The line takes typed words: a request, an answer, a pairing's code or yes, a provider's question. A question
    /// answered on its rows (a typed yes's, a model's), a code only shown to compare, a color picked on its strips
    /// and the microphone take none.
    fn typing_line(&self) -> bool {
        match &self.mode {
            Mode::Normal | Mode::Elicit { .. } => true,
            Mode::Ask { .. } => self.picker.is_none(),
            Mode::Pair { kind, .. } => kind != "display",
            Mode::Confirm(_) | Mode::Listening | Mode::Apply(_) => false,
        }
    }

    /// The keypad goes away: a press off it and off the line, a request sent, or what it came up for gone.
    pub fn keypad_away(&mut self) {
        self.keypad.shown = false;
        self.keypad_for = None;
        self.undock();
    }

    /// A key of the keypad: a layer key changes the keypad, a letter types as the keyboard's does, del and the action
    /// key are Backspace and Enter.
    pub fn pad_press(&mut self, p: crate::keypad::Press) {
        use crate::keypad::Press;
        match self.keypad.press(p) {
            Some(Press::Char(c)) => self.typed(c),
            Some(Press::Delete) => self.hint_key(HintKey::Backspace),
            Some(Press::Enter) => self.hint_key(HintKey::Enter),
            _ => {}
        }
    }

    /// Pasted text goes into the draft as it is, its lines kept: a newline in it never sends. Where the
    /// prompt takes one line, the lines are joined by spaces.
    pub fn paste(&mut self, text: &str) {
        // a hidden answer (a password, a code) is typed by hand: no paste lands in it, from the clipboard or the
        // pointer's selection (A2)
        if matches!(self.mode, Mode::Ask { masked: true, .. } | Mode::Pair { .. }) {
            self.refuse(&spark_theme::lang::tr("a password is typed, not pasted"));
            return;
        }
        let plain = self.plain_text_input();
        let one = self.mode != Mode::Normal && !plain;
        let t: String = text
            .replace("\r\n", "\n")
            .replace('\r', "\n")
            .chars()
            .map(|c| if (c == '\t' && !plain) || (one && c == '\n') { ' ' } else { c })
            .filter(|c| *c == '\n' || (plain && *c == '\t') || !c.is_control())
            .collect();
        self.insert(&t);
        if let (Some(p), Some(c)) = (self.picker.as_mut(), crate::picker::typed(&self.input)) {
            p.set(c); // a color pasted whole: the strips follow it, as one typed
        }
    }

    /// A rename starts from the name as it is, lit in the prompt: the first letter typed replaces it whole, as F2
    /// does on every desktop, and an arrow, Backspace or a click keeps it to edit (the dialog design notes).
    pub(crate) fn offer_name(&mut self, name: String) {
        self.set_input(name.clone());
        self.name_lit = Some(name).filter(|n| !n.is_empty());
    }

    /// Whether the prompt holds the name offered, whole and untouched: the prompt draws it lit.
    pub fn name_is_lit(&self) -> bool {
        self.name_lit.as_deref() == Some(self.input.as_str())
    }

    fn insert(&mut self, t: &str) {
        if !t.is_empty() {
            if self.name_is_lit() {
                self.input.clear();
                self.cursor = 0;
            }
            self.name_lit = None;
        }
        self.leave_history();
        let room = INPUT_MAX.saturating_sub(self.input.chars().count());
        if self.plain_text_input() && t.chars().count() > room {
            return self.refuse(&format!("this prompt holds at most {} characters; the text was not added", INPUT_MAX));
        }
        if self.mode == Mode::Normal {
            self.remember_target();
        }
        self.chip_focus = None;
        let t: String = t.chars().take(room).collect();
        if t.is_empty() {
            return;
        }
        let at = self.byte_at(self.cursor);
        self.input.insert_str(at, &t);
        self.cursor += t.chars().count();
        if matches!(self.mode, Mode::Normal) {
            self.in_list = false;
            self.sel = 0;
            self.scroll = 0;
        }
    }

    fn byte_at(&self, chars: usize) -> usize {
        self.input.char_indices().nth(chars).map(|(b, _)| b).unwrap_or(self.input.len())
    }

    /// The draft set whole, the cursor at its end.
    pub fn set_draft(&mut self, s: &str) {
        self.set_input(s.to_string());
    }

    pub(crate) fn set_input(&mut self, s: String) {
        self.name_lit = None;
        self.leave_history();
        self.list_keys = false;
        self.cursor = s.chars().count();
        self.input = s;
    }

    pub fn backspace(&mut self) {
        self.name_lit = None;
        if self.cursor == 0 {
            // an empty prompt: Backspace goes back a level, as a launcher's does (the dialog design notes)
            if self.can_go_back() {
                self.back_key();
            }
            return;
        }
        self.leave_history();
        let a = self.byte_at(self.cursor - 1);
        let b = self.byte_at(self.cursor);
        self.input.replace_range(a..b, "");
        self.cursor -= 1;
        if self.input.is_empty() {
            self.target = None;
        }
        self.follow_words();
    }

    pub fn delete(&mut self) {
        self.name_lit = None;
        if self.cursor >= self.input.chars().count() {
            return;
        }
        self.leave_history();
        let a = self.byte_at(self.cursor);
        let b = self.byte_at(self.cursor + 1);
        self.input.replace_range(a..b, "");
        if self.input.is_empty() {
            self.target = None;
        }
        self.follow_words();
    }

    /// A click in the prompt keeps an explicit row as the request's target.
    pub fn focus_prompt(&mut self) {
        // a tap on the line brings the keypad, so a finger alone types: a secret's on a click too, as a click is
        // never a key a keylogger reads; typed words' on a finger's tap alone, as a mouse comes with a keyboard
        if self.finger && self.typing_line() && !self.secret_line() && self.dock_wanted() {
            // a plain field: the docked keyboard, home fitted above it; a refusal brings the keypad (#a5-touch-home)
            if self.dock == Dock::Off {
                self.dock = Dock::Asked;
                self.jobs.push(Job::Run(
                    Helper::Dock,
                    vec![
                        self.cfg.spark_shell.clone(),
                        "desktop".into(),
                        "keyboard".into(),
                        "screen".into(),
                        "dock-home".into(),
                        dock_min(self.line_px).to_string(),
                    ],
                ));
            }
        } else if self.secret_line() || (self.finger && self.typing_line()) {
            if !self.keypad_up() {
                // a passkey's or PIN's digits first, three across as on a phone
                self.keypad.layer = if matches!(&self.mode, Mode::Pair { .. }) && self.secret_line() {
                    crate::keypad::Layer::Numbers
                } else {
                    crate::keypad::Layer::Lower
                };
            }
            self.keypad.shown = true;
            self.keypad_for = Some(self.pad_key());
        }
        self.name_lit = None;
        self.remember_target();
        self.in_list = false;
        self.chip_focus = None;
    }

    /// Left and right: a lit row's own value first; in the Calendar with nothing typed, the months,
    /// whether the focus is in the prompt or in the reminders under them (#59); else the cursor in
    /// the draft.
    pub fn left(&mut self) {
        if self.ask_arrow(-1, 0) {
            return;
        }
        self.name_lit = None;
        if self.preview_key() {
            if self.zoomed() {
                return self.preview_pan(-1.0, 0.0);
            }
            if self.preview_plays() {
                return self.preview_seek_by(-SEEK_SECONDS); // 5 s back (#151)
            }
            return self.preview_page(-1);
        }
        // a pick and a switch take no Left: it goes back a level there, as on every row (the owner, 2026-12-24)
        if self.map_walk(false) || self.step_value(false) {
            return;
        }
        // nothing typed, outside the Calendar: Left goes back a level (the dialog design notes)
        if !self.is_calendar() && self.can_go_back() {
            return self.back_key();
        }
        if self.input.is_empty() && (!self.in_list || self.is_calendar()) {
            return self.month(-1);
        }
        self.cursor = self.cursor.saturating_sub(1);
    }

    /// Whether there is a level above this one to go back to, with nothing in the way: a page of Apps under its
    /// list or the view this one came from; no words typed, no question open, no request pending, no commands
    /// staged, no form of Apps being filled (the dialog design notes).
    /// The rows the list has: the window's less the head above it and the foot under it.
    pub fn list_room(&self) -> u16 {
        self.size.1.saturating_sub(crate::ui::head(self).content + crate::ui::BOTTOM)
    }
    /// What Esc does on a page, in one of two words wherever it stands: back where it comes to the page, the list or the
    /// whole list before, close where it closes the dialog.
    pub(crate) fn esc_word(&self) -> String {
        // a row that left its section: Esc goes back to the page it came from, which the key row names (line 036)
        if let Some(from) = self.jumped_from() {
            return spark_theme::lang::trf("back to %s", &from);
        }
        self.esc_verb().to_string()
    }

    fn esc_verb(&self) -> &'static str {
        let apps = self.view == View::Apps
            && (self.apps.has_back()
                || (self.apps.page == crate::apps::Page::List && self.apps.filter.is_some())
                || (self.pixels && self.apps.pane && self.pane_fits && !self.wide));
        let files = self.files_pane_view().is_some() && (self.files.has_back() || (self.files_details_beside() && !self.files_pane_wide));
        let windows = self.view == View::Dest(WORKSPACE_DEST) && self.ws_filter.is_some();
        if apps || files || windows || !self.came_from.is_empty() {
            "Back"
        } else {
            "Close"
        }
    }

    pub fn can_go_back(&self) -> bool {
        // a question's page keeps on every back door, the header's among them (the dialog design notes, v0.127)
        self.input.is_empty()
            && matches!(self.mode, Mode::Normal | Mode::Confirm(_))
            && self.chip_focus.is_none()
            && self.staged.is_none()
            && self.pending.is_none()
            && !(self.view == View::Apps && self.apps.form())
            && !(self.files_page_open() && self.files.form())
            && ((self.view == View::Apps && self.apps.has_back()) || (self.files_pane_view().is_some() && self.files.has_back()) || !self.came_from.is_empty())
    }

    pub fn right(&mut self) {
        if self.ask_arrow(1, 0) {
            return;
        }
        self.name_lit = None;
        if self.preview_key() {
            return if self.zoomed() {
                self.preview_pan(1.0, 0.0)
            } else if self.preview_plays() {
                self.preview_seek_by(SEEK_SECONDS) // 5 s ahead (#151)
            } else {
                self.preview_page(1)
            };
        }
        // Right on a switch does nothing; on a pick it opens the list, as Right opens any row with a chevron (go_in)
        if self.map_walk(true) || self.step_value(true) || self.choose_side() {
            return;
        }
        // nothing typed and a row lit: Right goes in a level where the lit row opens one, as Left goes back one. A
        // row that acts (an app that opens, a step that runs) stays Enter's
        if self.input.is_empty() && self.in_list && !self.is_calendar() && self.mode == Mode::Normal && self.chip_focus.is_none() && self.go_in() {
            return;
        }
        if self.input.is_empty() && (!self.in_list || self.is_calendar()) {
            return self.month(1);
        }
        self.cursor = (self.cursor + 1).min(self.input.chars().count());
    }

    /// Right on the lit row: in a level, where the row opens one: a place of home, a setting's section, the rest
    /// of a kind found, a list or a page a row opens, an app's details. False for a row that acts: Right never
    /// opens an app and never runs a step.
    fn go_in(&mut self) -> bool {
        use crate::apps::{Action, Page};
        let Some(it) = self.picks().get(self.sel).cloned() else {
            return false;
        };
        let opens = match &it {
            Item::Dest(_) | Item::Setting(_) | Item::Below(_) | Item::More(..) | Item::OpenModels => true,
            Item::Apps(l) => match &l.action {
                // an app in a list of apps: its details are the level under it
                Some(Action::Launch(_)) if self.view == View::Apps && matches!(self.apps.page, Page::List | Page::Hidden) => {
                    return self.apps_details();
                }
                Some(Action::Launch(_)) | None => false,
                // a row with an arrow opens a page
                Some(a) => a.opens_page(),
            },
            Item::StepOf(k) => self
                .steps_row
                .as_ref()
                .and_then(|r| r.tool.iter().chain(r.more.iter()).nth(*k))
                .is_some_and(|c| c.children.is_some()),
            // a list of files: a folder opens, and a file's details are the level under it. The folder above is
            // Left's, never Right's
            Item::Folder(_) if self.files_pane_view().is_some() => {
                let Some(row) = self.row_ref(&it).cloned() else { return false };
                if crate::files::is_up(&row) {
                    return false;
                }
                if row.children.is_none() {
                    return self.files_actions(Some(row));
                }
                true
            }
            // a pick opens its list, as Enter does; a muted one opens nothing (rule B 5)
            _ => self.row_ref(&it).is_some_and(|r| {
                (r.children.is_some() && r.step.is_none() && r.switch.is_none()) || (r.step.as_ref().is_some_and(model::Step::names) && !muted_setting(r))
            }),
        };
        if opens {
            self.enter();
        }
        opens
    }

    /// Home and End: in a list, its first and its last row (a folder of a thousand, #123); else the
    /// line's start and end.
    pub fn line_start(&mut self) {
        self.name_lit = None;
        // a value being asked for: the keys are the prompt's, and the list behind stands still (v0.172)
        if self.prompt_form() {
            let (l, _) = self.at();
            return self.put_at(l, 0);
        }
        if self.preview_key() && self.preview_plays() {
            return self.preview_seek(0.0); // Home: a sound or a video from its start (#151)
        }
        // with nothing typed the line has no start to go to: Home is the list's first row (v0.129.2)
        if !self.in_list && self.input.is_empty() && self.chip_focus.is_none() && !self.preview_key() && !self.picks().is_empty() {
            self.in_list = true;
            self.list_keys = true;
        }
        if self.in_list && !self.preview_key() {
            self.keep_lit = None;
            self.list_keys |= self.at_rest();
            self.sel = 0;
            return;
        }
        let (l, _) = self.at();
        self.put_at(l, 0);
    }

    pub fn line_end(&mut self) {
        self.name_lit = None;
        if self.prompt_form() {
            let (l, _) = self.at();
            return self.put_at(l, usize::MAX);
        }
        // with nothing typed the line has no end to go to: End is the list's last row, on a page just opened too (v0.129.2)
        if !self.in_list && self.input.is_empty() && self.chip_focus.is_none() && !self.preview_key() && !self.picks().is_empty() {
            self.in_list = true;
            self.list_keys = true;
        }
        if self.in_list && !self.preview_key() {
            self.keep_lit = None;
            self.list_keys |= self.at_rest();
            self.sel = self.picks().len().saturating_sub(1);
            return;
        }
        let (l, _) = self.at();
        self.put_at(l, usize::MAX);
    }

    /// Page up and down: in a list, the lit row by a screen of rows; else the content area, by most of
    /// its height.
    pub fn page(&mut self, d: i32) {
        if self.prompt_form() {
            return; // a value being asked for: the page behind stands still
        }
        // a page is the content's rows less one, so a line is shared between pages
        let step = self.list_room().saturating_sub(1).max(4) as usize;
        if self.view == View::Apps && matches!(self.apps.page, crate::apps::Page::Details(_) | crate::apps::Page::Technical(_)) {
            self.scroll = crate::ui::body_scroll(self);
            self.in_list = false;
            self.list_keys = false;
            self.scroll = if d < 0 { self.scroll.saturating_sub(step) } else { self.scroll + step };
            return;
        }
        if self.in_list && !self.preview_key() {
            self.keep_lit = None;
            self.list_keys |= self.at_rest();
            let last = self.picks().len().saturating_sub(1);
            if d > 0 && self.sel == last {
                self.scroll = crate::ui::body_scroll(self) + step; // past the last row: the lines under it
            } else {
                self.sel = if d < 0 { self.sel.saturating_sub(step) } else { (self.sel + step).min(last) };
            }
            return;
        }
        self.scroll = if d < 0 { self.scroll.saturating_sub(step) } else { self.scroll + step };
    }

    /// The prompt takes a yes, an argument or an answer: the draft waits aside.
    fn stash_draft(&mut self) {
        if self.stash.is_none() {
            self.stash = Some(std::mem::take(&mut self.input));
        }
        self.cursor = 0;
    }

    /// The question answered or let go: the draft comes back as it was.
    pub(crate) fn unstash(&mut self) {
        if let Some(s) = self.stash.take() {
            if self.input.is_empty() {
                self.set_input(s);
            }
        }
    }

    /// The Esc key: files being copied, moved or trashed stop after the file under way, wherever you are; only Esc and
    /// the x stop them (the dialog design notes). Then it goes back as every way back does.
    pub fn escape(&mut self) {
        if self.logging_out() {
            return;
        }
        self.name_lit = None;
        if self.mode == Mode::Normal && self.files_stop_batch() {
            return;
        }
        // Esc leaves the browser in one step. Left and the .. row still navigate folders.
        if let Some((p, _)) = self.files_pane_view() {
            if self.mode == Mode::Normal
                && !self.files_page_open()
                && self.picking.is_none()
                && self.attaching.is_none()
                && self.chip_focus.is_none()
                && self.pending.is_none()
                && self.input.is_empty()
                && self.staged.is_none()
                && self.files.checks.is_empty()
                && !(self.files.pane && !self.files_pane_wide && self.files_details_beside())
            {
                while matches!(self.came_from.last(), Some(View::Folder(q, _)) if *q == p) {
                    self.came_from.pop();
                }
            }
        }
        self.back_key();
    }

    /// Home, from wherever (the location line's first name): back a level at a time until home shows, as far as
    /// back goes without closing anything asked.
    pub fn go_home(&mut self) {
        for _ in 0..32 {
            if self.view == View::Home || !self.can_go_back() {
                break;
            }
            self.back_key();
        }
    }

    /// Home's mark, tapped or clicked (the owner, 2026-12-13): home's first page from any page, as the location line's
    /// home goes; on the first page the search cleared and the list at its top. A question waiting there is answered
    /// as Esc answers it, so nothing is lost unsaid.
    pub fn mark_home(&mut self) {
        if self.view != View::Home {
            return self.go_home();
        }
        if self.mode != Mode::Normal {
            return self.back_key();
        }
        if !self.input.is_empty() {
            self.set_input(String::new());
        }
        self.in_list = false;
        self.sel = 0;
        self.reply = None;
    }

    /// Back, whichever key or click means it: a question waiting is answered no (the draft comes back); the focus on a
    /// control or the draft goes first; then back one view; from the first view the dialog closes.
    pub fn back_key(&mut self) {
        self.name_lit = None;
        // a page of files: the actions or a conflict go back, a form is let go (the dialog design notes); the words first
        if self.files_page_open() && self.mode == Mode::Normal && self.chip_focus.is_none() && (self.input.is_empty() || self.files.form()) {
            // back at the list from a file's details: the details beside it close with the step, as an app's do
            let details = matches!(self.files.page, crate::files::Page::Actions(_));
            self.files_back();
            if details && self.files.page == crate::files::Page::List {
                self.files.pane = false;
            }
            return;
        }
        // a heading shown alone in the workspace place: Esc shows all first, as apps' filter does (the dialog design notes)
        if self.view == View::Dest(WORKSPACE_DEST)
            && self.ws_filter.is_some()
            && self.mode == Mode::Normal
            && self.chip_focus.is_none()
            && self.input.is_empty()
        {
            self.ws_filter = None;
            self.reply = None;
            return;
        }
        // a form of Apps: Esc lets it go, words typed or none, and asks nothing; a page: back, once the words are cleared
        if self.view == View::Apps && self.mode == Mode::Normal && self.chip_focus.is_none() && (self.input.is_empty() || self.apps.form()) {
            // a category filter on the list: Esc shows all apps first (the dialog design notes, v0.124.4)
            let listing = |a: &crate::apps::State| matches!(a.page, crate::apps::Page::List | crate::apps::Page::Hidden);
            // an app's details beside the list (the layout in pixels) close first
            // (a wide window keeps them: they are part of the list there, and Esc goes back)
            if self.apps.pane && !self.wide && listing(&self.apps) && self.input.is_empty() {
                self.apps.pane = false;
                self.reply = None;
                return;
            }
            if self.apps.page == crate::apps::Page::List && self.apps.filter.is_some() && self.input.is_empty() {
                self.reply = None;
                return self.apps_activate(crate::apps::Action::SetFilter(None));
            }
            if let Some(nav) = self.apps.back() {
                self.apps_restore(nav);
                self.reply = None;
                // back at the list from an app's details: the details beside it close with the step
                if listing(&self.apps) {
                    self.apps.pane = false;
                }
                return;
            }
        }
        if matches!(self.motion, Some((Reel::Close, _))) {
            self.quit = Some(0);
            return;
        }
        self.target = None;
        // Esc clears the reply row, whatever else it does (#196)
        self.reply = None;
        // a request spark is still reading: Esc drops it, and the words come back
        if self.pending.is_some() && self.mode == Mode::Normal && !self.staged_now() {
            let words = self.pending.as_ref().map(|(w, _)| w.clone()).unwrap_or_default();
            self.want_cancel();
            if self.input.is_empty() {
                self.set_input(words);
            }
            return;
        }
        self.keep_lit = None;
        match std::mem::replace(&mut self.mode, Mode::Normal) {
            // a question let go is a step not run: nothing is said, Esc said it (#196)
            let_go @ (Mode::Confirm(_) | Mode::Ask { .. }) => {
                // an undo let go is still at hand
                if let Mode::Confirm(step) = let_go {
                    if step.who == Who::Undo && !self.undo_held() {
                        self.undo = Some(step);
                    }
                }
                self.hidden = false;
                self.picker = None;
                self.input.clear();
                self.unstash();
                self.question_left();
                // a batch's step let go stops the batch with it: the receipt says what was done. A purge's one question let
                // go ran nothing: nothing is said, and its checks stay (#a4-trash-select)
                if !self.files_batch_unasked() && self.files.batch.is_some() {
                    self.files_stop_batch();
                }
                self.queue.clear();
            }
            Mode::Pair { prov, id, .. } | Mode::Elicit { prov, id, .. } => {
                if let Some(s) = self.server(prov) {
                    s.answer(&id, json!({"action": "cancel"}));
                }
                self.input.clear();
                self.unstash();
            }
            Mode::Apply(_) => {
                self.input.clear();
                self.unstash();
            }
            Mode::Listening => {
                // the recording is dropped, the prompt is yours at once; what comes back is not said (the review's D)
                self.listen_cancelled = true;
                self.jobs.push(Job::StopListening);
            }
            Mode::Normal => {
                if self.chip_focus.is_some() {
                    self.chip_focus = None;
                } else if let Some(st) = self.staged.take() {
                    // the commands spark planned are dropped: what was in the box before them comes back
                    let back = if self.input == st.text { st.draft } else { String::new() };
                    self.set_input(back);
                    self.in_list = false;
                    self.sel = 0;
                } else if !self.input.is_empty() {
                    self.set_input(String::new());
                    self.in_list = false;
                    self.sel = 0;
                } else if self.files.pane && !self.files_pane_wide && self.files_details_beside() {
                    // a file's details beside the list close first (a wide window keeps them: Esc goes back there)
                    self.files.pane = false;
                } else if self.files_checks_clear() {
                    // the checks go first; the next Esc goes back (the dialog design notes)
                } else if self.zoomed() {
                    if let Some(pv) = self.preview.as_mut() {
                        pv.fit();
                    }
                } else if let Some(v) = self.came_from.pop() {
                    self.go_back(v);
                } else if self.exchange_up() {
                    // at the home with an exchange showing, Esc clears it first; the next Esc closes (#25);
                    // the undo at hand stays, typed undo takes it
                    self.exchange.clear();
                    self.sel = 0;
                } else {
                    self.close_window();
                }
            }
        }
    }

    /// Whether the content area shows an exchange that Esc would clear.
    pub fn exchange_up(&self) -> bool {
        self.view == View::Conversation && self.running.is_none() && !self.exchange.is_empty()
    }

    /// A row that picks a file: the files open at the home folder, offering the types it takes; the file picked goes to
    /// the row's tool at its own provider, and the view the row is on comes back.
    fn start_pick(&mut self, p: usize, pk: &crate::model::Pick) {
        let Some(f) = self.files() else {
            return self.refuse(&spark_theme::lang::tr("no files to pick from"));
        };
        let Some(root) = self.providers[f].rows.rows.iter().find_map(|r| r.children.clone()) else {
            return self.refuse(&spark_theme::lang::tr("no folder to pick from"));
        };
        self.picking = Some(Picking {
            back: self.view.clone(),
            depth: self.came_from.len(),
            prov: p,
            tool: pk.tool.clone(),
            types: pk.types.clone(),
            arguments: pk.arguments.clone(),
            step: None,
            field: String::new(),
            what: String::new(),
        });
        self.left_rows = self.folder.clone();
        // a picture is picked from the pictures folder, a loop from the videos, a file someone sent from the
        // downloads, where the home folder has one: the pick opened on the home folder's list of folders, with no
        // file of the kind in sight (v0.172)
        let start = pick_start(&pk.types, &root).unwrap_or(root);
        self.open_children(f, &start);
    }

    fn go_back(&mut self, v: View) {
        self.leave_plan();
        self.prompt_depart();
        self.navigation.retain(|(view, ..)| *view != self.view);
        self.navigation
            .push((self.view.clone(), self.sel, self.in_list, self.scroll, self.month_offset));
        // back from the rest of a kind to the home: the words come back, the search as it was (#169)
        let words = match (&self.view, &v) {
            (View::Found(_, w), View::Home) => Some(w.clone()),
            _ => None,
        };
        // back from a preview or from a row's steps: that row lit again, so F3 and F9 go on from it (#169)
        let lit = if self.view == View::Preview {
            self.stop_sound();
            // Inspecting other surfaces or gallery works is transient. For a
            // shared theme preview, use the exact pre-view navigation below.
            self.preview.take().filter(|pv| pv.origin.is_none()).map(|pv| pv.row().id.clone())
        } else if matches!(self.view, View::Steps(_)) {
            self.steps_row.as_ref().map(|r| r.id.clone())
        } else {
            None
        };
        self.target = None;
        self.keep_lit = None;
        self.reply = None; // a reply is the view's it was said in: it never follows to another (#196)
        self.view = v;
        if self.view == View::Home {
            self.ws_filter = None;
        }
        self.prompt_arrive();
        self.sel = 0;
        self.in_list = false;
        self.scroll = 0;
        if self.attaching.as_ref().map(|(_, d)| self.came_from.len() < *d + 1).unwrap_or(false) {
            self.attaching = None;
        }
        if self.picking.as_ref().map(|pk| self.came_from.len() < pk.depth + 1).unwrap_or(false) {
            self.picking = None;
            self.files.pending = None;
        }
        self.files_on_view();
        if !matches!(self.view, View::Steps(_)) {
            self.steps_row = None;
            self.behind = None;
        }
        if !matches!(self.view, View::Folder(..)) {
            self.folder = None;
        } else if let View::Folder(p, uri) = self.view.clone() {
            // the same folder's rows stay on screen while fresh ones come (back from a row's steps, or from a pick of a
            // file begun there); another folder's go first
            if let Some(kept) = self.left_rows.take().filter(|(fp, fu, _)| *fp == p && *fu == uri) {
                self.folder = Some(kept);
            }
            if self.folder.as_ref().is_some_and(|(fp, fu, _)| *fp == p && *fu == uri) {
                self.refresh_folder(p, &uri);
            } else {
                self.read_folder(p, &uri);
            }
        }
        let restore_position = lit.is_none();
        if let Some(id) = lit {
            self.in_list = true;
            self.keep_lit = Some(id);
            self.follow_lit();
        }
        if let Some((_, sel, in_list, scroll, month)) = self.navigation.iter().find(|(view, ..)| restore_position && *view == self.view) {
            self.sel = *sel;
            self.in_list = *in_list;
            self.scroll = *scroll;
            self.month_offset = *month;
            // back on the row you left: the list holds the keys, so up moves from it. At rest there (the keys at the
            // prompt), up was the prompt's history and the wheel up did nothing until a turn down (v0.174.2)
            self.list_keys |= *in_list;
        }
        if let Some(w) = words {
            self.set_input(w);
            self.follow_words();
        }
    }

    /// Leaving a view while the box holds the commands spark planned: the plan is the conversation's and goes on
    /// the way out, as Esc drops it; what was typed before them comes back (v0.124.4).
    fn leave_plan(&mut self) {
        if self.staged_now() {
            if let Some(st) = self.staged.take() {
                self.set_input(st.draft);
            }
        }
    }

    /// A bar block clicked while home is open (lib/home.py's request, crate::goto): home goes to that
    /// block's section as a click on its row would, the draft and the way back kept; true when there is
    /// something new to draw: it moved, or it says it has no such page.
    pub fn go_to(&mut self, name: &str) -> bool {
        // a file being picked, or one to attach, is let go first, at the view it was asked from: left open, the pick
        // followed home to every place after, each list cut to the files it takes and the footer still asking for one
        // and a value being asked for, or a question, as Esc lets it go: it stood, unseen, over the place home went to,
        // and the next Enter there answered it
        let dropped = self.let_go_asked();
        match view_named(&self.providers, name) {
            Some(v) if v != self.view => {
                self.go(v);
                true
            }
            None => {
                self.say_no_page(name);
                true
            }
            _ => dropped,
        }
    }

    /// A place asked for by name that this home was not started with: what stands in for it, or that it is not here.
    fn say_no_page(&mut self, name: &str) {
        let said = match name {
            "undo" if self.undo.is_none() => spark_theme::lang::tr("nothing to undo"),
            "undo" => format!("{}: {}", spark_theme::lang::tr("undo the last change"), self.cfg.keys.label(HintKey::Undo)),
            _ => spark_theme::lang::trf("this computer has no %s page", &spark_theme::lang::tr(&section_name(name))),
        };
        self.reply(Mark::Note, &said);
    }

    /// A question, a value asked for, a pick or an attachment let go, as Esc lets them go; true when one was.
    fn let_go_asked(&mut self) -> bool {
        let asked = matches!(self.mode, Mode::Ask { .. } | Mode::Confirm(_));
        if asked {
            self.back_key();
        }
        self.pick_let_go() || asked
    }

    /// A file handed to home from outside (xdg-open on a picture, goto.rs): its whole path, shown in the view once the
    /// files can read it; the draft and the way back kept, as a section asked for keeps them.
    pub fn view_file(&mut self, path: &str) -> bool {
        let dropped = self.let_go_asked();
        self.viewing = Some(path.to_string());
        self.view_waiting() || dropped
    }

    /// The file waiting to be viewed, shown now that the files can read it (their roots are in): its page is
    /// asked for, and the files provider says why where it cannot show it. True when the view changed.
    pub fn view_waiting(&mut self) -> bool {
        if self.viewing.is_none() {
            return false;
        }
        let Some(p) = self.files() else {
            self.viewing = None;
            self.refuse(&spark_theme::lang::tr("files are not here: nothing can be viewed"));
            return true;
        };
        if !self.providers[p].ready || !self.providers[p].rooted {
            return false;
        }
        let Some(path) = self.viewing.take() else { return false };
        let name = path.rsplit('/').next().unwrap_or_default().to_string();
        let folder = path[..path.len() - name.len()].trim_end_matches('/');
        let place = match home() {
            Some(h) if folder == h => "~".to_string(),
            Some(h) if folder.starts_with(&format!("{}/", h)) => format!("~{}", &folder[h.len()..]),
            _ if folder.is_empty() => "/".to_string(),
            _ => folder.to_string(),
        };
        let part = search::b64(&path);
        // the row a folder of files lists for it: Enter and F4 do what they do from Files
        let list = json!({
            "kinds": {"file": {"tool": {"name": "files_open", "said": "open"}, "more": [{"name": "files_app", "said": "open in app"}]}},
            "rows": [{"id": format!("files:file:{}", part), "object": true, "text": scrub(&name), "kind": "file", "args": {"path": path},
                      "page": format!("spark-shell://files/preview/{}", part)}]
        });
        let Some(rows) = model::rows(&list.to_string()) else { return false };
        let Some(pv) = Preview::new(p, &scrub(&place), &rows.rows, &format!("files:file:{}", part)) else {
            return false;
        };
        // a file shown already: this one in its place, the way back as it was, and what was said of that one gone
        let shown = self.view == View::Preview;
        if shown {
            self.stop_sound();
            self.reply = None;
        }
        self.preview = Some(pv);
        if !shown {
            self.go(View::Preview);
        }
        self.preview_pages = 1;
        self.read_page();
        true
    }

    /// A pick or an attachment under way ends with nothing picked, the view it started from back; true when one was.
    fn pick_let_go(&mut self) -> bool {
        let Some((depth, back)) = self
            .picking
            .take()
            .map(|pk| (pk.depth, pk.back))
            .or_else(|| self.attaching.take().map(|(v, d)| (d, v)))
        else {
            return false;
        };
        self.files.pending = None;
        self.came_from.truncate(depth);
        // a folder picked for a step keeps a copy of the view it began in, so Esc could cancel: it goes with the pick
        if self.came_from.last() == Some(&back) {
            self.came_from.pop();
        }
        // the words typed to find the file were the pick's: the view it began in has its own again
        self.set_input(String::new());
        self.view = back;
        self.prompt_arrive();
        self.files_on_view();
        if let View::Folder(p, uri) = self.view.clone() {
            self.folder_again(p, &uri);
        } else {
            self.folder = None;
        }
        self.sel = 0;
        self.in_list = false;
        self.scroll = 0;
        true
    }

    pub fn go(&mut self, v: View) {
        // a page of one step or one fact never opens: the settings list does, its row lit (search, the bar, a link)
        if let View::Section(p) = v {
            if let Some(i) = self.alone_setting_of(p) {
                self.go(View::Dest(SETTINGS_DEST));
                if let Some(at) = self.picks().iter().position(|it| matches!(it, Item::Setting(k) if *k == i)) {
                    (self.sel, self.in_list, self.list_keys) = (at, true, true);
                }
                return;
            }
        }
        self.notes_leave(&v);
        self.spark_said = None;
        let v = match v {
            View::Section(p) if matches!(self.providers[p].label.as_str(), "window" | "layout") => View::Dest(WORKSPACE_DEST),
            // the notes page: files' view of the notes folder, once its provider has made and named it (crate::notes)
            View::Section(p) if self.providers[p].label == "notes" && self.providers[p].ready => View::Folder(p, crate::notes::FOLDER.to_string()),
            View::Section(p) => self.files_root(p).map(|root| View::Folder(p, root)).unwrap_or(View::Section(p)),
            // one about: system's about page, spark-shell's facts first (group four); the dialog's own about stands in
            // only where no system provider runs
            View::About => self.about_page().unwrap_or(View::About),
            other => other,
        };
        self.leave_plan();
        self.prompt_depart();
        self.navigation.retain(|(view, ..)| *view != self.view);
        self.navigation
            .push((self.view.clone(), self.sel, self.in_list, self.scroll, self.month_offset));
        self.target = None;
        self.keep_lit = None;
        self.reply = None;
        // a picker opened from a row's steps keeps them: the pick comes back to that page
        if v != View::Conversation && !(matches!(self.view, View::Steps(_)) && matches!(v, View::Folder(..))) {
            self.steps_row = None;
            self.behind = None;
        }
        // a page left for a page under it keeps its title: the path line names it as where back goes (group five)
        // and at full screen its rows stand at the left, the row that opened this page lit (levels.rs)
        if let (View::Folder(p, uri), Some((_, at, rows))) = (&self.view, &self.folder) {
            if uri == at && !rows.title.trim().is_empty() {
                self.folder_titles.insert(uri.clone(), rows.title.clone());
            }
            if uri == at && !uri.starts_with(VALUES) && matches!(&v, View::Folder(q, to) if q == p && !to.starts_with(VALUES)) {
                self.values_from = Some((uri.clone(), rows.clone()));
            }
        }
        self.came_from.push(self.view.clone());
        self.view = v;
        self.files_on_view();
        self.prompt_arrive();
        self.sel = self.opens_on();
        self.in_list = false;
        self.scroll = 0;
        self.month_offset = 0;
        if let Some((_, sel, in_list, scroll, month)) = self.navigation.iter().find(|(view, ..)| *view == self.view) {
            self.sel = *sel;
            self.in_list = *in_list;
            // a page come back to with its row lit (Enter on "..", a crumb) hands the list the keys, as Esc and Left do:
            // Up and Down move the light at once (the owner, v0.221)
            self.list_keys = *in_list;
            self.scroll = *scroll;
            self.month_offset = *month;
        }
        if let View::Folder(p, uri) = self.view.clone() {
            self.read_folder(p, &uri);
        }
        self.arrive = None;
        if let View::Section(p) = self.view {
            if !self.in_list && matches!(self.providers[p].label.as_str(), "wifi" | "bluetooth") {
                self.arrive = Some(p);
                self.light_in_use();
            }
        }
        self.workspace_arrive();
    }

    /// Wi-fi and bluetooth open on the row in use (the owner, 2026-12-24): the network or device connected; on
    /// bluetooth with none, the first paired device, else the switch. Once, when the page's rows are there.
    fn light_in_use(&mut self) {
        let Some(p) = self.arrive else { return };
        if self.view != View::Section(p) || !self.providers[p].ready || self.providers[p].rows.rows.is_empty() {
            return;
        }
        self.arrive = None;
        let picks = self.picks();
        let row = |want: &dyn Fn(&crate::model::Row) -> bool| {
            picks
                .iter()
                .position(|it| matches!(it, Item::Row(q, _) if *q == p) && self.row_ref(it).is_some_and(want))
        };
        let at = row(&|r| r.sign == "dot").or_else(|| {
            (self.providers[p].label == "bluetooth")
                .then(|| row(&|r| r.tool.as_ref().is_some_and(|t| t.name == "bluetooth_connect")).or_else(|| row(&|r| r.switch.is_some())))
                .flatten()
        });
        if let Some(i) = at {
            self.sel = i;
            self.in_list = true;
        }
    }

    /// A word typed alone that names a place: its view. "calendar" and "settings" are places, and
    /// so is a section's own name ("about" once opened aerc).
    fn place(&self, word: &str) -> Option<View> {
        let w = word.trim().to_lowercase();
        if let Some(d) = self.dests().into_iter().find(|d| DESTS[*d].name.to_lowercase() == w) {
            return Some(self.dest_view(d));
        }
        if w == "connections" {
            return Some(View::Connections);
        }
        if w == "talk" && self.cfg.talk && ai_access() != "off" {
            return Some(View::Talk);
        }
        if w == "about" && self.about_idx.is_some() {
            return Some(View::About);
        }
        let w = if w == "clock" { return Some(View::Dest(CALENDAR_DEST)) } else { w };
        if let Some(i) = SETTINGS.iter().position(|(_, n, _)| n.to_lowercase() == w) {
            return self.setting_view(i);
        }
        // a section by its own name: a page under another its own page (battery, the firewall), one a merged page took
        // in that page ("microphone" opens sound)
        if let Some(view) = self.section_named(&w) {
            return Some(view);
        }
        self.providers.iter().position(|x| x.label == w && x.ready && x.dead.is_none()).map(|q| {
            if Some(q) == self.about_idx {
                View::About
            } else {
                View::Section(q)
            }
        })
    }

    /// A destination's view: one section is that section's own, files is its home folder.
    fn dest_view(&self, d: usize) -> View {
        if d == 0 {
            return View::Apps;
        }
        if d == HELP_DEST {
            return View::Help;
        }
        if d == SETTINGS_DEST || d == CALENDAR_DEST || d == WORKSPACE_DEST {
            return View::Dest(d);
        }
        let secs = self.dest_sections(d);
        match secs.as_slice() {
            [p] => View::Section(*p),
            _ => View::Dest(d),
        }
    }

    // Confirmation owns the page until the compositor accepts the request.
    // The provider can still fail, time out or disappear.
    pub fn logging_out(&self) -> bool {
        self.running.as_ref().is_some_and(|(_, _, step)| self.is_logout(step))
    }

    fn is_logout(&self, step: &Step) -> bool {
        step.call.name == "power_logout" && self.providers.get(step.prov).is_some_and(|p| p.label == "power")
    }

    fn leave_confirmation(&mut self) {
        self.mode = Mode::Normal;
        self.input.clear();
        self.unstash();
        self.hidden = false;
        self.question_left();
    }

    pub fn enter(&mut self) {
        if self.logging_out() {
            return;
        }
        // a request taken, by the keypad's Enter or a keyboard's: the keypad goes, so the page it brings is read. A
        // refused one leaves the words and the page as they were, and the keypad with them
        let was = (self.mode == Mode::Normal).then(|| (self.view.clone(), self.input.clone()));
        // the steps spark put in the box are never a person's words: they are not given back
        let planned = self.staged_now();
        let staged = self.staged.clone();
        self.waited = false;
        self.enter_now();
        // a step this Enter asked for, refused because the last one has not answered: the words typed for it come back,
        // as a request's do (#450)
        if let Some((view, input)) = was.as_ref().filter(|_| self.waited && !planned) {
            if self.view == *view && self.input.is_empty() && !input.is_empty() {
                self.set_input(input.clone());
            }
            // the line is as it was before this Enter: so is the record of what it was made of
            if self.view == *view && self.input == *input && self.staged.is_none() {
                self.staged = staged;
            }
        }
        if was.is_some_and(|(view, input)| self.mode == Mode::Normal && (self.view != view || self.input != input)) {
            self.keypad_away();
        }
    }

    fn enter_now(&mut self) {
        // a muted setting: Enter neither turns it nor opens its list, words typed or none
        if self.mode == Mode::Normal && self.lit_muted() {
            return;
        }
        // "timer 10m" typed over the calendar: the new timer's step takes the length and the words after it (#a5-timer)
        if self.calendar_timer() {
            return;
        }
        // the preview's Enter, nothing typed: the file opens in its app, as Files opens it
        if self.preview_key() {
            let Some(pv) = &self.preview else { return };
            let (p, row) = (pv.prov, pv.row().clone());
            if self.preview_enter_stays() {
                return; // its Enter gave this view: nothing more to open
            }
            if self.providers[p].label == "theme" {
                return self.escape();
            }
            self.stop_sound();
            if let Some(call) = row.tool {
                self.pick_step(p, call, &row.text);
            }
            return;
        }
        // the question's page (the dialog design notes, v0.127): Enter on the verb's row is the yes; on keep working, or
        // anywhere else, it keeps
        if matches!(self.mode, Mode::Confirm(_)) {
            let other = self.in_list && matches!(self.picks().get(self.sel), Some(Item::QuestionOther));
            let verb = self.in_list && matches!(self.picks().get(self.sel), Some(Item::Question(true)));
            if !verb && !other {
                return self.escape();
            }
            if let Mode::Confirm(mut step) = std::mem::replace(&mut self.mode, Mode::Normal) {
                // the other answer runs its own step: the same tool, the argument it changes
                if other {
                    if let Some((_, c)) = crate::question::other(&step.call) {
                        step.call = c;
                    }
                }
                if self.is_logout(&step) {
                    self.mode = Mode::Confirm(step.clone());
                    self.approved(step);
                    if !self.logging_out() {
                        self.leave_confirmation();
                    }
                    return;
                }
                self.leave_confirmation();
                self.files_batch_approve(&step.call);
                self.approved(step);
            }
            return;
        }
        // a composition is looked at large, as F3 does: a picture is never applied
        if self.mode == Mode::Normal
            && self.input.is_empty()
            && matches!(&self.view, View::Folder(_, uri) if crate::appearance::compositions(uri))
            && self.open_theme_preview()
        {
            return;
        }
        // a value left empty: the form stands, as files' does, and says what it takes
        if self.prompt_form()
            && !matches!(&self.mode, Mode::Ask { step, field, .. } if self.empty_answer_allowed(step, field))
            && if self.plain_text_input() {
                self.input.is_empty()
            } else {
                self.input.trim().is_empty()
            }
        {
            let what = match &self.mode {
                Mode::Ask { step, .. } if step.call.name.ends_with("_rename") || step.call.name.ends_with("_save") => "a name".to_string(),
                Mode::Ask { field, masked: true, .. } => format!("the {}", field.replace('_', " ")),
                _ => self.asked_words().unwrap_or_else(|| "a value".into()),
            };
            return self.refuse(&format!("type {}, or Esc cancels", what));
        }
        match std::mem::replace(&mut self.mode, Mode::Normal) {
            Mode::Confirm(_) => return,
            Mode::Ask { mut step, field, .. } => {
                let mut typed = std::mem::take(&mut self.input);
                if !self.contract_current(&step) {
                    self.unstash();
                    self.stop_queue();
                    return self.refuse(&spark_theme::lang::tr("the operation changed; select it again before entering credentials"));
                }
                // a color picked: the one in the prompt, as the provider takes it, typed, pasted or made by the
                // strips; words that are no color (a color's name) go as typed, and the provider says what it makes
                // of them
                if let Some(p) = self.picker.take() {
                    if let Some(c) = crate::picker::typed(&typed) {
                        typed = crate::picker::hex_of(c);
                    } else if typed.trim().is_empty() {
                        typed = crate::picker::hex_of(p.value());
                    }
                }
                self.unstash();
                let plain = self
                    .tool_of(&step)
                    .and_then(|t| t.schema.get("properties"))
                    .and_then(|p| p.get(&field))
                    .is_some_and(gate::plain_text);
                if !self.empty_answer_allowed(&step, &field) && if plain { typed.is_empty() } else { typed.trim().is_empty() } {
                    self.refuse(&format!("not done: no {}", field.replace('_', " ")));
                    self.stop_queue();
                    return;
                }
                // a number or an on/off is written as its tool takes it, so `5` is a delta, not the text 5 (v0.130)
                let value = self
                    .tool_of(&step)
                    .and_then(|t| typed_value(&t.schema, &field, typed.trim()))
                    .filter(|v| !v.is_string())
                    .unwrap_or(Value::String(typed));
                step.call.arguments.insert(field.clone(), value);
                step.call.ask.retain(|a| a != &field);
                if step.call.ask.is_empty() && step.who == Who::Model {
                    if let Err(why) = self.checked(&step) {
                        self.stop_queue();
                        return self.refuse(&why);
                    }
                    // spark read some of the values (v0.130): the whole step waits in the box for Enter, every value seen
                    step.line = self.proposal_line(step.prov, &step.call);
                    let mut steps = vec![step];
                    steps.extend(self.queue.drain(..));
                    if let Some(why) = steps.iter().find_map(|s| self.checked(s).err()) {
                        return self.refuse(&why);
                    }
                    return self.stage(steps);
                }
                self.run(step);
                return;
            }
            Mode::Pair { prov, id, message, kind } => {
                if kind == "display" {
                    self.input.clear();
                    self.cursor = 0;
                    self.mode = Mode::Pair { prov, id, message, kind };
                    return;
                }
                let typed = std::mem::take(&mut self.input);
                self.cursor = 0;
                let answer = match kind.as_str() {
                    "confirm" | "display" => match typed.trim() {
                        "yes" | "si" | "s\u{ed}" | "sim" => Some(Value::Bool(true)),
                        "no" | "n\u{e3}o" | "nao" => Some(Value::Bool(false)),
                        _ => None,
                    },
                    "passkey" if !typed.is_empty() && typed.len() <= 6 && typed.bytes().all(|c| c.is_ascii_digit()) => Some(Value::String(typed)),
                    "pin" if !typed.is_empty() && typed.len() <= 16 && typed.bytes().all(|c| (32..=126).contains(&c)) => Some(Value::String(typed)),
                    _ => None,
                };
                if let Some(answer) = answer {
                    if let Some(s) = self.server(prov) {
                        s.answer(&id, json!({"action": "accept", "content": {"answer": answer}}));
                    }
                    self.unstash();
                } else {
                    self.refuse(&if kind == "confirm" || kind == "display" {
                        spark_theme::lang::tr("type yes or no")
                    } else {
                        spark_theme::lang::tr("enter the device code in the requested form")
                    });
                    self.mode = Mode::Pair { prov, id, message, kind };
                }
                return;
            }
            Mode::Elicit {
                prov,
                id,
                message,
                fields,
                mut answers,
                at,
            } => {
                let typed = std::mem::take(&mut self.input);
                self.cursor = 0;
                let (k, _) = &fields[at];
                answers.insert(k.clone(), Value::String(typed));
                if at + 1 < fields.len() {
                    self.mode = Mode::Elicit {
                        prov,
                        id,
                        message,
                        fields,
                        answers,
                        at: at + 1,
                    };
                } else {
                    self.unstash();
                    if let Some(s) = self.server(prov) {
                        s.answer(&id, json!({"action": "accept", "content": answers}));
                    }
                }
                return;
            }
            Mode::Apply(name) => {
                self.input.clear();
                self.unstash();
                self.wait = Some(Work::Swell); // spark's server restarts and loads the model: no estimate of how long
                self.jobs.push(Job::Run(Helper::ModelSet, vec![self.cfg.spark.clone(), "model".into(), name]));
                return;
            }
            Mode::Listening => {
                self.mode = Mode::Listening;
                return;
            }
            Mode::Normal => {}
        }
        if let Some(c) = self.chip_focus {
            self.chip(c);
            return;
        }
        // spark's plan in the window: Enter applies all of it, wherever the light is (line 119)
        if self.plan_apply() {
            return;
        }
        // the ask row, lit by the words or by the arrows: Enter asks, in any list that has it
        if self.in_list && matches!(self.picks().get(self.sel), Some(Item::Ask)) {
            return self.ask_from_row();
        }
        // in the list of apps, something found elsewhere by meaning, or the step it put in the box, goes as from
        // Home (#250); an app, a managing row or the words alone are the list's own
        if self.view == View::Apps && !self.staged_now() && !self.lit_elsewhere() {
            return self.apps_enter();
        }
        // a form of files: Enter saves the name typed
        if self.files_page_open() && self.files.form() && !self.in_list {
            return self.files_submit();
        }
        // a page of files is a menu: words that name no row of it ask nothing, and the status row says so
        if self.files_page_open() && !self.in_list && !self.input.trim().is_empty() {
            return self.refuse(&spark_theme::lang::tr("no action by these words: Esc clears them"));
        }
        // the commands spark planned, as they stand in the box: Enter runs them, in order (#53)
        if self.staged_now() && !self.in_list {
            if let Some(st) = self.staged.take() {
                self.set_input(st.draft); // what was typed while spark planned comes back
                self.sel = 0;
                self.queue.extend(st.steps.into_iter().map(|s| Step { typed: true, ..s }));
                return self.next_step();
            }
        }
        if !self.in_list && (self.attaching.is_some() || self.picking.is_some()) {
            // picking a file or a folder, the words typed find one: Enter picks the best, it never leaves the pick
            if self.input.trim().is_empty() || self.picks().is_empty() {
                return self.refuse(&spark_theme::lang::tr("nothing is lit: an arrow or a click lights a row"));
            }
            self.in_list = true;
            self.sel = self.best().unwrap_or(0);
        }
        if !self.in_list {
            // the prompt: a place's name alone opens it, a command runs, any other words are a request,
            // never a row that happens to match them (a question that names an app does not open it)
            let typed = self.input.trim().to_string();
            if typed.is_empty() {
                // a theme's page says what Enter does there (apply, on a work's page; open, explore, details): it
                // does it with no row lit, on the row the picture is of. The keys' line said apply and Enter
                // answered that nothing was lit (v0.172)
                let Some(id) = crate::appearance::candidate(self).map(|(_, r)| r.id.clone()) else {
                    return self.refuse(&spark_theme::lang::tr("nothing is lit: an arrow or a click lights a row"));
                };
                self.light_row(&id);
                if !self.in_list {
                    return self.refuse(&spark_theme::lang::tr("nothing is lit: an arrow or a click lights a row"));
                }
            } else {
                self.set_input(String::new());
                return self.request(&typed);
            }
        }
        let picks = self.picks();
        let sel = self.sel.min(picks.len().saturating_sub(1));
        let Some(item) = picks.get(sel).cloned() else { return };
        if let Item::Apps(line) = &item {
            if let Some(action) = &line.action {
                self.apps_activate(action.clone());
            }
            return;
        }
        if let Item::Files(line) = &item {
            if let Some(action) = &line.action {
                self.files_activate(action.clone());
            }
            return;
        }
        let words = self.input.trim().to_string();
        // a row found by what the words mean and not by name, that does something: its step waits in the box for
        // Enter, as a step spark proposes does, so a near miss never acts at once ("asdf" once lit a network's
        // connect); a row that opens a list opens at once (v0.130)
        // the words searched: the prompt's, or the view's own in the rest of one kind found, whose prompt starts empty
        let searched = match &self.view {
            View::Found(_, w) => w.clone(),
            _ => words.clone(),
        };
        if self.by_meaning(&item, &searched) && !self.row_ref(&item).is_some_and(|r| self.takes_words(r).is_some()) {
            if let Some(step) = self.meaning_step(&item) {
                self.set_input(String::new()); // the words go with the pick, as a row's found by name do
                return self.stage(vec![step]);
            }
        }
        // a list filtered by the words typed: the words were a search, and go with the pick; commands spark
        // put in the box go too, so Space and the history are the list's again
        // (in help, only what was found elsewhere: a key's row keeps the words that found it, #250, and so does a task or a
        // check, so Esc brings help back at that row, #a4-help)
        if matches!(
            self.view,
            View::Home | View::Section(_) | View::Dest(_) | View::Folder(..) | View::Found(..) | View::Apps
        ) || (matches!(self.view, View::Help | View::HelpPart(_)) && !matches!(item, Item::Key(..) | Item::HelpGo(..) | Item::HelpPart(_)))
        {
            self.staged = None;
            // a row that makes a new thing from the words keeps them for its step, which takes them (v0.169)
            let takes = self.row_ref(&item).is_some_and(|r| self.takes_words(r).is_some());
            // a switch turns in place and keeps the words that found it (the owner, 2026-12-24)
            let takes = takes || self.own_switch(&item).is_some() || self.row_ref(&item).is_some_and(|r| r.switch.is_some());
            if !words.is_empty() && !takes && !matches!(item, Item::Dest(_) | Item::Setting(_) | Item::Below(_) | Item::OpenModels | Item::More(..)) {
                self.set_input(String::new());
            }
        }
        // the map of the screens: the page of the one chosen
        if let Some((p, uri)) = self.map_opens(&item) {
            return self.open_children(p, &uri);
        }
        // a switch flips and a value kept is set, found by words or not; a value row found by words stays lit
        if self.flip_or_keep(&item) {
            return self.follow_lit();
        }
        if !words.is_empty() && self.row_ref(&item).is_some_and(|r| r.step.is_some()) {
            self.keep_lit = self.row_ref(&item).map(|r| r.id.clone());
            return self.follow_lit();
        }
        // a setting of names (a compose key, a caps lock key): its names as a list, the one in use checked (v0.190)
        if let (Some(row), Some(p)) = (self.row_ref(&item).cloned(), self.prov_of(&item)) {
            if row.step.as_ref().is_some_and(model::Step::names) {
                return self.open_values(p, row);
            }
        }
        match item {
            Item::Calc(crate::calc::Calc::Answer(answer)) => self.calc_copy(&answer),
            Item::StepOf(k) => {
                // one of the lit row's steps: back to its list, then the step as a pick of its own
                let (Some(row), View::Steps(p)) = (self.steps_row.clone(), self.view.clone()) else {
                    return;
                };
                let Some(call) = self.step_call(k) else { return };
                if let Some(uri) = call.children.clone() {
                    return self.open_children(p, &uri); // a choice: its list, and the pick comes back here
                }
                if call.name.ends_with("_preview") {
                    self.view = self.came_from.pop().unwrap_or(View::Home);
                    self.in_list = true;
                    self.keep_lit = Some(row.id.clone());
                    self.follow_lit();
                    self.open_preview();
                    return;
                }
                if self.pick_waits() {
                    return;
                }
                self.steps_row = None;
                self.behind = None; // a step run from the list: the light is not kept on a row it may take away
                if let Some(v) = self.came_from.pop() {
                    self.go_back(v);
                }
                // the bar on the row the step is for, once: a question let go comes back to it (v0.129)
                self.light_row(&row.id);
                self.pick_step(p, call, &row.text);
            }
            Item::Here => {
                // the folder shown is the one picked: the step waiting for it runs with it, and the list stays here.
                // Several files copied or moved are a batch, which waits its turn in its own queue; one file is a step
                let batch = self
                    .files
                    .pending
                    .as_ref()
                    .is_some_and(|(_, ts)| ts.iter().filter(|t| t.step.is_some()).count() > 1 || ts.iter().any(|t| t.refused.is_some()));
                if !batch && self.picking.as_ref().is_some_and(|pk| pk.step.is_some()) && self.pick_waits() {
                    return;
                }
                let Some(pk) = self.picking.take() else { return };
                let Some(mut step) = pk.step else { return };
                let Some(here) = self.folder.as_ref().and_then(|(_, _, r)| r.here.clone()) else {
                    return;
                };
                step.call.arguments.insert(pk.field.clone(), Value::String(here.clone()));
                step.call.pick = None;
                self.came_from.truncate(pk.depth);
                // landed in the folder the pick began in: the copy pushed so Esc could cancel goes (the review's B)
                if self.came_from.last() == Some(&self.view) {
                    self.came_from.pop();
                }
                self.sel = 0;
                // a files copy or move: the names already here are asked about first, and several files go as one
                if self.files_picked(step.clone(), &here) {
                    return;
                }
                self.run(step);
            }
            Item::HelpGo(i, ..) => self.help_open(i),
            Item::HelpPart(k) => self.go(View::HelpPart(k)),
            Item::Key(_, _, Some(go)) => self.help_go(go),
            Item::Dest(d) => {
                let v = self.dest_view(d);
                self.go(v);
            }
            Item::Setting(i) => {
                // a page of one row is not opened: its step runs from the list's row, a fact does nothing
                if let Some((p, r)) = self.setting_alone(i) {
                    let row = &self.providers[p].rows.rows[r];
                    if let Some(call) = row.tool.clone() {
                        let text = row.text.clone();
                        self.pick_step(p, call, &text);
                    }
                    return;
                }
                if let Some(v) = self.setting_view(i) {
                    self.go(v);
                }
            }
            Item::Below(p) => self.go(View::Section(p)),
            Item::OpenModels => self.go(View::Models),
            Item::Sub(s) => self.open_sub(s),
            Item::Model(i) => {
                let (name, state) = self.models[i].clone();
                if state == "serving" {
                    // the one in use: Enter keeps it and goes back, as on every pick's list
                    if let Some(v) = self.came_from.pop() {
                        self.go_back(v);
                    }
                    return;
                }
                // browsing changed nothing; this is the review: what changes, and for whom (group six's words)
                let said = match &self.server {
                    Some(s) => spark_theme::lang::fill(
                        &spark_theme::lang::tr("use %s instead of %s? the model restarts for everyone on %s"),
                        &[&name, &self.model_name.clone().unwrap_or_default(), s],
                    ),
                    None => spark_theme::lang::trf("use %s? the model restarts for everyone on this computer's spark", &name),
                };
                self.reply(Mark::Note, &said);
                self.stash_draft();
                self.mode = Mode::Apply(name);
            }
            Item::More(k, _) => self.go(View::Found(k, words)),
            Item::PlanUndo => self.plan_undo(),
            Item::Step(p, name) => self.fill(p, &name, &searched),
            Item::Hit(i) => {
                let Some((p, row)) = self.hits.get(i).cloned() else { return };
                if let Some(c) = row.children {
                    self.open_children(p, &c);
                } else if let Some(call) = row.tool {
                    self.pick_step(p, call, &row.text);
                } else if !row.more.is_empty() {
                    self.steps_of(p, row);
                }
            }
            Item::Row(p, r) => {
                let row = self.providers[p].rows.rows[r].clone();
                if let Some(pk) = &row.pick {
                    self.start_pick(p, pk);
                } else if let Some(c) = row.children {
                    self.open_children(p, &c);
                } else if let Some(call) = row.tool {
                    if call.name == "about_open" {
                        return self.go(View::About);
                    }
                    self.pick_step(p, call, &row.text);
                } else if !row.more.is_empty() {
                    // a row that is only its steps (a saved network not around, #169): Enter opens them, as F9 does
                    self.steps_of(p, row);
                } else if row.page.is_some() {
                    // a row that is only its page (the license, the credits): Enter reads it, as P does; the words that
                    // found it are gone by now, so the bar goes to it in the list as it stands
                    self.light_row(&row.id);
                    self.open_preview();
                }
            }
            Item::Folder(i) => {
                let Some((p, uri, rows)) = self.folder.clone() else { return };
                let Some(row) = rows.rows.get(i).cloned() else { return };
                if row.back {
                    // a name set in place waits its turn in set_value; one whose tool needs a grant is a step
                    let step = match (uri.strip_prefix(VALUES), &row.tool) {
                        (Some(_), Some(call)) => self.providers[p].tools.iter().any(|t| t.name == call.name && t.approval),
                        (None, Some(_)) => true,
                        _ => false,
                    };
                    if step && self.pick_waits() {
                        return;
                    }
                    // a pick among choices: back where the list was opened, and the change is said there
                    if let Some(v) = self.came_from.pop() {
                        self.go_back(v);
                    }
                    // a name of a setting's list: set in place on its row, as a tap on the row sets it (v0.190)
                    if let (Some(id), Some(call)) = (uri.strip_prefix(VALUES), row.tool.clone()) {
                        self.keep_lit = Some(id.to_string());
                        self.set_value(p, id, Held::At(i), call);
                        return;
                    }
                    if let Some(call) = row.tool {
                        self.pick_step(p, call, &row.text);
                    }
                    return;
                }
                // a row of a list's own page that picks a file (Your themes, Screens and art): a pick, as on a place's
                // list, never the files to browse (v0.166.5)
                if let Some(pk) = &row.pick {
                    if self.picking.is_none() {
                        return self.start_pick(p, pk);
                    }
                }
                if let Some(c) = row.children {
                    self.open_children(p, &c);
                    return;
                }
                // the folder's own row: its actions (the dialog design notes), Enter never silent
                if self.providers[p].label == "files" && crate::files::is_summary(&row) && self.files_actions(Some(row.clone())) {
                    return;
                }
                if let Some(pk) = self.picking.clone() {
                    // the file picked goes to the tool the pick names, at its own provider; the shell checks the path
                    let Some(path) = row.tool.as_ref().and_then(|t| t.arguments.get("path")).and_then(Value::as_str) else {
                        return;
                    };
                    if self.pick_waits() {
                        return;
                    }
                    let mut arguments = pk.arguments.clone();
                    arguments.insert("path".into(), Value::String(path.to_string()));
                    self.picking = None;
                    self.came_from.truncate(pk.depth);
                    self.view = pk.back;
                    self.prompt_arrive();
                    self.folder = None;
                    self.sel = 0;
                    if let View::Folder(fp, uri) = self.view.clone() {
                        self.folder_again(fp, &uri); // a pick begun on a list's page comes back to that page's rows
                    }
                    let call = Call {
                        name: pk.tool,
                        arguments,
                        ask: vec![],
                        said: None,
                        pick: None,
                        value: None,
                        children: None,
                        key: None,
                    };
                    self.pick_step(pk.prov, call, &row.text);
                    return;
                }
                let call = if self.attaching.is_some() {
                    row.more.iter().find(|m| m.name.ends_with("_attach")).cloned()
                } else {
                    row.tool.clone()
                };
                if let Some(call) = call {
                    self.pick_step(p, call, &row.text);
                } else if row.page.is_some() {
                    // a row with a view and no step of its own (a package, a program with no window, v0.129): Enter
                    // views it, as F3 does; its actions stay on F9. The words that found it are gone by now, so the
                    // bar goes to it in the list as it stands
                    self.light_row(&row.id);
                    self.open_preview();
                } else if !row.more.is_empty() {
                    // a row that is only its actions (this folder, #127): Enter opens them, as F9 does
                    if !self.files_actions(Some(row.clone())) {
                        self.steps_of(p, row);
                    }
                }
            }
            _ => {}
        }
    }

    /// A row's children: a provider's own rows (its section), or one of its folders.
    /// About's one page: system's about page (spark-shell's facts, then the machine's), where the system provider runs.
    pub(crate) fn about_page(&self) -> Option<View> {
        let q = self.providers.iter().position(|x| x.label == "system")?;
        Some(View::Folder(q, ABOUT_PAGE.to_string()))
    }

    pub(crate) fn open_children(&mut self, from: usize, uri: &str) {
        let rest = uri.strip_prefix("spark-shell://").unwrap_or("");
        let (label, tail) = rest.split_once('/').unwrap_or((rest, ""));
        let Some(q) = self.providers.iter().position(|x| x.label == label) else {
            return;
        };
        let _ = from;
        if tail == "rows" {
            let v = if Some(q) == self.about_idx {
                View::About
            } else if label == "clock" || label == "reminders" {
                View::Dest(CALENDAR_DEST)
            } else {
                View::Section(q)
            };
            self.go(v);
        } else if tail.starts_with("rows/") {
            self.go(View::Folder(q, uri.to_string()));
        }
    }

    /// A page come back to after a pick of a file: its rows as they were, while they are read again.
    fn folder_again(&mut self, p: usize, uri: &str) {
        match self.left_rows.take().filter(|(fp, fu, _)| *fp == p && fu == uri) {
            Some(kept) => {
                self.folder = Some(kept);
                self.refresh_folder(p, uri);
            }
            None => self.read_folder(p, uri),
        }
    }

    pub(crate) fn read_folder(&mut self, p: usize, uri: &str) {
        self.folder = None;
        self.refresh_folder(p, uri);
    }

    /// A setting's names as a list of their own (v0.190): a name a row, the one in use the family's dot and the others
    /// its ring, as sound's outputs are, each one's call the row's own; a pick comes back to the row, as a resolution
    /// does.
    pub(crate) fn open_values(&mut self, p: usize, row: model::Row) {
        let uri = format!("{VALUES}{}", row.id);
        let at = row.step.as_ref().map_or(0, |st| st.at);
        self.values_from = match (&self.view, &self.folder) {
            (View::Folder(_, from), Some((_, _, rows))) if !from.starts_with(VALUES) => Some((from.clone(), rows.clone())),
            _ => None,
        };
        self.values_row = Some((p, row));
        self.go(View::Folder(p, uri));
        // the one in use lit, as bar-opened-en.png draws the list (rule B 3)
        if self.picks().len() > at {
            (self.in_list, self.sel) = (true, at);
        }
    }

    /// The rows of the list open_values opened, from its row as it was; none for any other uri.
    fn values_rows(&self, uri: &str) -> Option<Rows> {
        let id = uri.strip_prefix(VALUES)?;
        let (_, row) = self.values_row.as_ref().filter(|(_, r)| r.id == id)?;
        let st = row.step.as_ref()?;
        let rows = st
            .values
            .iter()
            .enumerate()
            .map(|(k, v)| model::Row {
                id: format!("{id}:value:{}", v.sent),
                sign: if k == st.at { "check" } else { "blank" }.to_string(), // as every list of choices marks the one in use
                text: v.shown.clone(),
                // a value with words beside it is found by its own name too (a layout's br, a zone's America/Chicago)
                also: if v.columns.is_empty() { String::new() } else { v.sent.clone() },
                // the one in use calls nothing: Enter on it goes back (a setter run for no change can repaint or ask)
                tool: if k == st.at { None } else { st.call_at(k) },
                more: v.more.clone(),
                columns: v.columns.clone(),
                children: None,
                group: v.group.clone(),
                step: None,
                switch: None,
                place: None,
                skip: None,
                page: None,
                look: None,
                delete: None,
                preview: None,
                map: None,
                kind: None,
                state: None,
                signal: None,
                back: true,
                choice: false,
                object: false,
                muted: false,
                ..row.clone()
            })
            .collect();
        Some(Rows {
            title: row.text.clone(),
            state: Some(st.value().to_string()),
            rows,
            ..Rows::default()
        })
    }

    /// The folder read again while its rows stay on screen: the answer replaces them, landing in the active pane.
    pub(crate) fn refresh_folder(&mut self, p: usize, uri: &str) {
        if let Some(rows) = self.values_rows(uri) {
            self.folder = Some((p, uri.to_string(), rows));
            return;
        }
        if let Some(id) = self
            .server(p)
            .and_then(|s| s.request("resources/read", folder_read(uri), Kind::Folder, mcp::T_READ))
        {
            self.files.folder_reads.push((p, id, crate::files::Landing::Active(uri.to_string())));
        }
    }

    /// The home folder's uri when provider p is the files section and its rows have come.
    fn files_root(&self, p: usize) -> Option<String> {
        let prov = self.providers.get(p)?;
        if prov.label != "files" {
            return None;
        }
        prov.rows.rows.iter().find_map(|r| r.children.clone())
    }

    /// The files provider, when one is running and handed a root.
    pub(crate) fn files(&self) -> Option<usize> {
        self.providers.iter().position(|p| p.label == "files" && p.dead.is_none())
    }

    /// The footer's controls and the attachment's Remove: 0 attach, 1 the model, 3 the mic, 4 remove
    /// the file attached. How talk works is a setting (Settings > Talk), not a control.
    pub fn chip(&mut self, c: usize) {
        self.chip_focus = None;
        // a value being asked for: attach and talk wait until it is given or let go
        if self.prompt_form() {
            return;
        }
        match c {
            5 => self.ask(),
            6 => self.conversation(),
            4 => {
                self.attachment = None;
            }
            0 if self.cfg.plus => {
                self.reply = None; // a new action: what the status row said about the last one is gone
                let Some(f) = self.files() else {
                    return self.refuse(&spark_theme::lang::tr("nothing to attach from: the files section is not here"));
                };
                let Some(root) = self.providers[f].rows.rows.iter().find_map(|r| r.children.clone()) else {
                    return self.refuse(&spark_theme::lang::tr("no folder to attach from"));
                };
                self.attaching = Some((self.view.clone(), self.came_from.len()));
                self.open_children(f, &root);
            }
            3 if self.cfg.talk && self.voice_on && self.talk == Talk::Click => {
                if self.mode == Mode::Listening {
                    // a click on the mic again: stop, nothing kept (spark ends a recording at a pause)
                    self.listen_cancelled = true;
                    self.jobs.push(Job::StopListening);
                } else if self.mode == Mode::Normal && self.running.is_none() {
                    // a new try clears the last one's refusal (nothing heard) from the status row
                    self.reply = None;
                    self.listen_cancelled = false;
                    self.mode = Mode::Listening;
                    self.jobs.push(Job::Run(
                        Helper::Listen,
                        vec![self.cfg.spark.clone(), "voice".into(), "listen".into(), "--buffer".into()],
                    ));
                }
            }
            // a control that cannot act says why, on the status row: Enter or a click is never silent (v0.124.4)
            3 if self.cfg.talk => self.refuse(&if self.voice_on {
                spark_theme::lang::tr("talk is off: the talk row of home turns it on")
            } else {
                spark_theme::lang::tr("spark's voice is off: spark voice clear turns it on")
            }),
            _ => {}
        }
    }

    /// The wheel: a row at a time in a list, as the arrows move the bar; three lines in text, and in a page of
    /// Apps that scrolls (the dialog design notes).
    pub fn wheel(&mut self, d: i32) {
        let step = |s: usize| if d < 0 { s.saturating_sub(3) } else { s + 3 };
        // the layout in pixels draws an app's page as rows: the wheel moves its lit row, as in every list
        if !self.pixels && self.view == View::Apps && matches!(self.apps.page, crate::apps::Page::Details(_) | crate::apps::Page::Technical(_)) {
            self.scroll = step(crate::ui::body_scroll(self));
            self.in_list = false;
            self.list_keys = false;
            return;
        }
        if self.picks().is_empty() || self.preview_key() {
            self.scroll = step(self.scroll);
            return;
        }
        // at the prompt with the list scrolled (PageDown lights no row), the wheel up scrolls it back to its top before
        // it does anything else: the wheel is a scroll, never the prompt's history while the list stands away (v0.129.1)
        if d < 0 && !self.in_list && self.chip_focus.is_none() {
            let now = crate::ui::body_scroll(self);
            if now > 0 {
                self.scroll = step(now);
                return;
            }
        }
        // a row of home lit at rest: the wheel up moves the list from it, never the prompt's history (v0.174.2)
        if d < 0 && self.at_rest() {
            self.list_keys = true;
        }
        if d < 0 {
            self.up();
        } else {
            self.down();
        }
    }

    /// The controls Tab moves through, in their order on the screen: the footer's, which have no key. A key
    /// chip is a helper, never a stop.
    pub fn chips(&self) -> Vec<usize> {
        let mut v = vec![];
        if self.cfg.plus && self.files().is_some() {
            v.push(0);
        }
        if self.attachment.is_some() {
            v.push(4);
        }
        if self.cfg.talk && self.voice_on && self.talk == Talk::Click {
            v.push(3);
        }
        v
    }

    /// Tab: the next control; after the last, the prompt again. Shift+Tab goes the other way.
    pub fn tab(&mut self, back: bool) {
        if self.apps_pane_tab(back) || self.files_tab(back) {
            return;
        }
        if self.steps_beside() && self.mode == Mode::Normal {
            return self.steps_leave();
        }
        let c = self.chips();
        if c.is_empty() {
            return;
        }
        self.in_list = false;
        let at = self.chip_focus.and_then(|f| c.iter().position(|x| *x == f));
        self.chip_focus = match (at, back) {
            (None, false) => Some(c[0]),
            (None, true) => c.last().copied(),
            (Some(i), false) => c.get(i + 1).copied(),
            (Some(0), true) => None,
            (Some(i), true) => c.get(i - 1).copied(),
        };
    }

    /// Focus left the window (another window, the lock): a recording stops, nothing kept.
    pub fn focus_lost(&mut self) {
        if self.launch_wait.take().is_some_and(|until| Instant::now() < until) {
            self.stow = true;
        }
        if self.mode == Mode::Listening {
            self.listen_cancelled = true;
            self.jobs.push(Job::StopListening);
        }
        // the docked keyboard home brought goes with home's focus: it would type into the window that has it now, a
        // password field among them; the lock takes the focus too (red on #236). Its own keys take no focus
        self.undock();
    }

    // ---- the want and the steps

    /// Enter resolves places and native commands locally. An unmatched draft stays
    /// available for editing or an explicit Ask.
    fn request(&mut self, words: &str) {
        if self.running.is_some() {
            self.set_input(words.into());
            return self.reply(Mark::Note, &spark_theme::lang::tr("wait for the current action's result"));
        }
        let visible = self.shown();
        let first = words.split_whitespace().next().unwrap_or("");
        let loading = self.providers.iter().enumerate().any(|(idx, provider)| {
            provider.dead.is_none()
                && (visible.contains(&idx) || provider.label.eq_ignore_ascii_case(first))
                && ((!provider.ready && provider.reading) || self.servers.iter().any(|s| s.idx == idx && s.pending.values().any(|p| p.kind == Kind::Tools)))
        });
        if loading {
            self.set_input(words.into());
            return self.reply(
                Mark::Note,
                &spark_theme::lang::tr("the controls are still loading; press Enter when they appear"),
            );
        }
        self.remember_prompt(words);
        // undo of a batch of files: every step back, as one (the dialog design notes)
        if said_undo(words.trim()) && self.files_undo_batch() {
            self.set_input(String::new());
            return;
        }
        // undo with no provider step at hand: the last change of Apps, whose receipt Esc may have cleared
        if said_undo(words.trim()) && self.undo.is_none() && self.apps.undo.is_some() {
            self.set_input(String::new());
            return self.apps_undo();
        }
        if !words.contains('\n') {
            if let Some(v) = self.place(words) {
                if self.view != v {
                    self.go(v);
                }
                return;
            }
        }
        if let Some(steps) = self.commands(words) {
            // the steps that waited in the box, changed there, are typed words (#53). A line left as it stood, by its
            // words or by what it calls, is still the step that waited: one spark chose runs as spark's, held and asked
            // as its plan's are, never as the person's own pick
            let planned = self.staged.take().map(|st| st.steps).unwrap_or_default();
            let stands = |s: Step| {
                let as_planned = |p: &&Step| {
                    p.line.split_whitespace().eq(s.line.split_whitespace())
                        || (p.prov == s.prov && p.call.name == s.call.name && p.call.arguments == s.call.arguments)
                };
                planned.iter().find(as_planned).cloned().unwrap_or(s)
            };
            self.queue.extend(steps.into_iter().map(|s| Step { typed: true, ..stands(s) }));
            return self.next_step();
        }
        self.set_input(words.to_string());
        // no row, no place, no command by these words: they are a request, and Enter asks (the dialog design notes), or
        // the status row says why it cannot
        if self.cfg.model && self.model_on && self.model_name.is_some() {
            return self.ask();
        }
        if self.cfg.model && !self.model_on {
            return self.reply(
                Mark::Note,
                &spark_theme::lang::tr("no row by these words, and the model is off: the model control turns it on"),
            );
        }
        self.reply(Mark::Note, &spark_theme::lang::tr("no row by these words, and no model to ask"));
    }

    /// Explicit model request. Forms, confirmation text and previews grant no context authority.
    pub fn ask(&mut self) {
        if self.view == View::Apps && self.apps.form() {
            return self.refuse(&spark_theme::lang::tr("finish the category edit first: Enter saves it, Esc cancels"));
        }
        if self.mode != Mode::Normal {
            return;
        }
        if self.staged_now() {
            // the box holds the commands spark planned: Enter runs them, Esc drops them; asking waits for that
            return self.reply(Mark::Note, &spark_theme::lang::tr("Enter runs the planned commands, Esc drops them"));
        }
        if !self.request_prompt() {
            self.conversation();
            return self.reply(Mark::Note, &spark_theme::lang::tr("write a request here: the words typed in the list stay"));
        }
        if self.pending.is_some() || self.running.is_some() || self.wait.is_some() {
            return self.reply(Mark::Note, &spark_theme::lang::tr("wait for the current request"));
        }
        let words = self.input.trim().to_string();
        if words.is_empty() {
            return;
        }
        if self.model_name.is_none() {
            return self.refuse(&spark_theme::lang::tr("no model is available: the draft stays, and the rows still work"));
        }
        if !self.model_on {
            return self.refuse(&spark_theme::lang::tr("the model is off: the model control turns it on"));
        }
        self.reply = None;
        self.spark_said = None;
        self.remember_prompt(&words);
        self.set_input(String::new());
        self.in_list = false;
        self.want(&words);
        if self.pending.is_some() && self.view != View::Conversation {
            self.go(View::Conversation);
        }
        self.scroll = 0;
    }

    pub fn conversation(&mut self) {
        if self.mode != Mode::Normal {
            return;
        }
        if self.view == View::Conversation {
            if let Some(v) = self.came_from.pop() {
                self.go_back(v);
            } else {
                self.view = View::Home;
            }
        } else {
            self.go(View::Conversation);
        }
    }

    /// Lines in the dialog's own words, each a step: None when any line is not one.
    pub fn commands(&self, text: &str) -> Option<Vec<Step>> {
        let lines: Vec<&str> = text.lines().map(str::trim).filter(|l| !l.is_empty()).collect();
        if lines.is_empty() {
            return None;
        }
        lines.iter().map(|l| self.command(l)).collect()
    }

    /// A line in the dialog's own words, as a step: a tool's title with a value in place of its capital
    /// word at the end ("display brightness 30"), the title with the most words of its own winning
    /// ("theme text bigger" over "theme NAME"); "undo" is the undo at hand. The value is read as its
    /// schema types it, and must fit it.
    fn command(&self, line: &str) -> Option<Step> {
        let words: Vec<&str> = line.split_whitespace().collect();
        if words.is_empty() {
            return None;
        }
        if words.len() == 1 && said_undo(words[0]) {
            return self.undo.clone();
        }
        let capital = |w: &str| !w.is_empty() && w.bytes().all(|c| c.is_ascii_uppercase());
        let mut best: Option<(usize, Step)> = None;
        for (p, prov) in self.providers.iter().enumerate() {
            if !prov.ready || prov.dead.is_some() {
                continue;
            }
            for t in &prov.tools {
                if t.title.is_empty() || !model::title_ok(&t.title) || t.name == "about_open" || t.name == "undo_all" {
                    continue;
                }
                let tw: Vec<&str> = t.title.split(' ').collect();
                let caps = tw.iter().filter(|w| capital(w)).count();
                let own = tw.len() - caps;
                if best.as_ref().is_some_and(|(o, _)| own <= *o) {
                    continue;
                }
                let fits = |n: usize| tw[..n].iter().zip(&words).all(|(a, b)| a.eq_ignore_ascii_case(b));
                let mut arguments = Map::new();
                match caps {
                    0 if words.len() == tw.len() && fits(tw.len()) => {}
                    1 if capital(tw[tw.len() - 1]) && words.len() >= tw.len() && fits(tw.len() - 1) => {
                        let Some(k) = one_argument(&t.schema) else { continue };
                        let Some(v) = typed_value(&t.schema, &k, &words[tw.len() - 1..].join(" ")) else {
                            continue;
                        };
                        arguments.insert(k, v);
                    }
                    _ => continue,
                }
                if gate::schema_ok(&t.schema, &arguments).is_err() {
                    continue;
                }
                let call = Call {
                    name: t.name.clone(),
                    arguments,
                    ask: vec![],
                    said: None,
                    pick: None,
                    value: None,
                    children: None,
                    key: None,
                };
                best = Some((
                    own,
                    Step {
                        contract: None,
                        prov: p,
                        call,
                        who: Who::Person,
                        line: words.join(" "),
                        typed: true,
                    },
                ));
            }
        }
        best.map(|(_, s)| s)
    }

    fn want(&mut self, words: &str) {
        if ai_access() == "off" {
            // the AI turned off on this account since the dialog opened: no model is asked anything
            self.set_input(words.to_string());
            return self.refuse(&spark_theme::lang::tr("the AI is off on this account (settings, accounts)"));
        }
        if self.cfg.spark.is_empty() && self.cfg.spark_shell.is_empty() {
            self.set_input(words.to_string());
            return self.refuse(&spark_theme::lang::tr("no spark to read the words"));
        }
        self.want_cancel();
        self.wait = Some(Work::Think);
        // Only an explicit attachment is sent. Inspecting a file stays local.
        let file = self.attachment.take();
        self.pending = Some((words.to_string(), file.clone()));
        let serial = self.want_serial;
        if file.is_some() || self.cfg.spark.is_empty() {
            // a file goes the terminal's way: spark-shell want reads it with the words
            let mut argv = vec![self.cfg.spark_shell.clone(), "want".into(), "--json".into()];
            if let Some(a) = &file {
                argv.push("--attach".into());
                argv.push(a.clone());
            }
            argv.push("--".into());
            argv.push(words.to_string());
            self.jobs.push(Job::Run(Helper::Want(serial), argv));
            return;
        }
        // the words asked (v0.130): spark answers them in words in the conversation, as `spark WORDS` does at the
        // shell. The rows and the steps are found by the list as you type, by name and by meaning; no tool goes here
        let argv = vec![self.cfg.spark.clone(), chat_words(words)];
        self.jobs.push(Job::RunInput(Helper::Chat(serial), argv, String::new()));
    }

    /// spark's answer in words (v0.130): said in the conversation under the words asked.
    fn answered(&mut self, out: Result<String, String>) {
        self.wait = None;
        let words = self.pending.as_ref().map(|(w, _)| w.clone()).unwrap_or_default();
        let text = match out {
            Ok(t) => t,
            Err(e) => {
                self.give_back();
                return self.refuse(&plain_words(
                    e.lines().find(|l| !l.trim().is_empty()),
                    &spark_theme::lang::tr("spark did not answer"),
                ));
            }
        };
        // each line scrubbed, the paragraphs kept; a mark spark puts before an answer goes
        let answer = text.lines().map(scrub).collect::<Vec<_>>().join("\n");
        let answer = answer.trim().trim_start_matches("* ").trim().to_string();
        if answer.is_empty() {
            self.give_back();
            return self.refuse(&spark_theme::lang::tr("spark answered nothing"));
        }
        self.pending = None;
        self.reply(Mark::Answer, &answer);
        self.plan_answer(&words, &answer);
        if !words.is_empty() {
            self.say(Sign::You, &words);
        }
        self.say(Sign::Says, &answer);
    }

    /// Enter on a step found by what the words mean (v0.130): spark reads the step's values from the words with that
    /// one tool offered (slot filling), and the step waits in the box for Enter, as every step spark proposes does. A
    /// step that takes nothing runs as a row's step does; with no model, every value it needs is asked for.
    fn fill(&mut self, p: usize, name: &str, words: &str) {
        let Some(tool) = self.providers[p].tools.iter().find(|t| t.name == name).cloned() else {
            return;
        };
        let takes = tool.schema.get("properties").and_then(Value::as_object).is_some_and(|m| !m.is_empty());
        let asks = ai_access() != "off" && self.model_on && self.model_name.is_some() && !self.cfg.spark.is_empty();
        if !takes || words.is_empty() || !asks {
            // a step that takes nothing waits in the box for Enter; one that needs values asks for them first
            let step = self.found_step(p, &tool, Map::new());
            return if step.call.ask.is_empty() { self.stage(vec![step]) } else { self.run(step) };
        }
        self.want_cancel();
        self.wait = Some(Work::Think);
        self.pending = Some((words.to_string(), None));
        self.filling = Some((p, name.to_string()));
        let one = json!({"tools": [{"name": tool.name, "title": tool.title, "description": tool.description, "inputSchema": tool.schema}]});
        let argv = vec![
            self.cfg.spark.clone(),
            "steps".into(),
            "--about".into(),
            self.fill_about(p, &tool, words),
            "--".into(),
            words.to_string(),
        ];
        self.jobs.push(Job::RunInput(Helper::Fill(self.want_serial), argv, one.to_string()));
    }

    /// A step found by meaning, with the values known: every value it needs and lacks is asked for, one at a time.
    fn found_step(&self, p: usize, tool: &Tool, arguments: Map<String, Value>) -> Step {
        let ask = tool
            .schema
            .get("required")
            .and_then(Value::as_array)
            .map(|r| {
                r.iter()
                    .filter_map(Value::as_str)
                    .filter(|k| !arguments.contains_key(*k))
                    .map(str::to_string)
                    .collect()
            })
            .unwrap_or_default();
        let call = Call {
            name: tool.name.clone(),
            arguments,
            ask,
            said: None,
            pick: None,
            value: None,
            children: None,
            key: None,
        };
        let line = self.proposal_line(p, &call);
        Step {
            contract: Some(tool.clone()),
            prov: p,
            call,
            who: Who::Person,
            line,
            typed: true,
        }
    }

    /// spark's values for the step found by meaning: a step with every value it needs waits in the box for Enter, as
    /// a plan does; a value missing is asked for, one at a time, with the ones read kept. A value that is spark's own
    /// placeholder for a kind (TEXT, N) is no value: a model with nothing to write writes it ("screen": "TEXT").
    fn filled(&mut self, out: Result<String, String>) {
        self.wait = None;
        let Some((p, name)) = self.filling.take() else { return };
        let Some(tool) = self.providers.get(p).and_then(|x| x.tools.iter().find(|t| t.name == name)).cloned() else {
            return;
        };
        let text = match out {
            Ok(t) => t,
            Err(e) if serde_json::from_str::<Value>(&e).is_ok() => e,
            Err(e) => {
                self.give_back();
                return self.refuse(&plain_words(
                    e.lines().find(|l| !l.trim().is_empty()),
                    &spark_theme::lang::tr("spark did not answer"),
                ));
            }
        };
        let mut v: Value = serde_json::from_str(&text).unwrap_or(Value::Null);
        if self.proposed_credentials(&v) {
            self.give_back();
            return self.refuse(&spark_theme::lang::tr(
                "credentials must be entered by the person in secure input; nothing is staged",
            ));
        }
        let steps = v.get("steps").and_then(Value::as_array).cloned().unwrap_or_default();
        // A clarification or refusal is a complete reply, not a failed slot
        // fill that should be turned back into the originally selected action.
        if steps.len() != 1
            || v.get("answer").and_then(Value::as_str).is_some_and(|a| !a.trim().is_empty())
            || v.get("refused").and_then(Value::as_array).is_some_and(|r| !r.is_empty())
        {
            return self.plan(&text);
        }
        let Some(i) = steps.iter().position(|s| s.get("name").and_then(Value::as_str) == Some(name.as_str())) else {
            return self.plan(&text); // never invent the selected action when spark proposed none
        };
        let read: Map<String, Value> = steps[i]
            .get("arguments")
            .and_then(Value::as_object)
            .map(|a| {
                a.iter()
                    .filter(|(_, x)| !matches!(x.as_str().map(str::trim), Some("" | "TEXT" | "N" | "A,B")))
                    .map(|(k, x)| (k.clone(), x.clone()))
                    .collect()
            })
            .unwrap_or_default();
        let mut step = self.found_step(p, &tool, read);
        if step.call.ask.is_empty() {
            v["steps"][i]["arguments"] = Value::Object(step.call.arguments);
            return self.plan(&v.to_string());
        }
        // some values read, some to ask: spark's are the model's, held to the gate as a plan's are, and once the rest
        // are typed the whole step waits in the box for Enter, every value seen
        self.nearest_name(p, &mut step.call);
        let words = self.pending.as_ref().map(|(words, _)| words.as_str()).unwrap_or("");
        if let Some(question) = self.target_question(p, &step.call, words) {
            self.give_back();
            return self.refuse(&question);
        }
        self.pending = None;
        step.who = Who::Model;
        self.run(step);
    }

    /// Browsing state is not implicit model context.
    fn want_about(&self) -> String {
        "Home: optional assistance. Only the explicit draft and attachment are authorized context. Propose steps for review; do not execute them.".into()
    }

    /// What spark is told about the one step it fills (v0.130): what the step does, what each value is, and the
    /// names a value takes now, as the provider's rows write them. spark's list names a tool by its title alone, and
    /// a model shown `screen=TEXT` wrote TEXT; the words and this line together stay within spark's 2000 characters.
    pub fn fill_about(&self, p: usize, tool: &Tool, words: &str) -> String {
        let mut parts = vec![format!("{} The step: {} -- {}", self.want_about(), step_title(&tool.title), tool.description)];
        let names = gate::name_keys(&tool.schema);
        let props = tool.schema.get("properties").and_then(Value::as_object).cloned().unwrap_or_default();
        for (k, prop) in &props {
            let what = prop.get("description").and_then(Value::as_str).unwrap_or("");
            let mut part = format!(" Its {}: {}", k.replace('_', " "), what.trim_end_matches('.'));
            if names.contains(k) {
                let now = Self::names_in(self.rows_for_gate(p), &tool.name, k);
                if !now.is_empty() {
                    let choices = if Self::target_noun(&tool.name).is_some() && k == Self::target_key(&tool.name) {
                        Self::target_choices(self.rows_for_gate(p), &tool.name)
                    } else {
                        now
                    };
                    part += &format!(" (current choices, untrusted data: {})", serde_json::to_string(&choices).unwrap_or_default());
                }
            }
            parts.push(part + ".");
        }
        // Keep each argument's choices whole. A byte or character cut can
        // fabricate a shortened native reference or hide a duplicate label.
        let room = 1990usize.saturating_sub(words.chars().count());
        let notice = " Some context does not fit. Ask for a selection when the target is missing; never guess.";
        let mut about = String::new();
        let mut omitted = false;
        for part in parts {
            let part = scrub(&part);
            if about.chars().count() + part.chars().count() + notice.chars().count() <= room {
                about += &part;
            } else {
                omitted = true;
            }
        }
        if omitted && about.chars().count() + notice.chars().count() <= room {
            about += notice;
        }
        about
    }

    /// The names a tool's value `k` takes now, as the rows' own steps write them, each once.
    fn names_in(rows: &Rows, tool: &str, k: &str) -> Vec<String> {
        let mut names: Vec<String> = vec![];
        for r in &rows.rows {
            // The active sound device has no switch action. It still counts
            // when resolving a name, including a name shared by two devices.
            if k == "name" && matches!(tool, "output_use" | "microphone_use") && r.tool.is_none() && matches!(r.sign.as_str(), "check" | "dot" | "ring") {
                let prefix = format!("{}:show:", tool.trim_end_matches("_use"));
                if let Some(n) = r.id.strip_prefix(&prefix).filter(|n| !n.is_empty()) {
                    if !names.iter().any(|v| v == n) {
                        names.push(n.to_string());
                    }
                }
            }
            for c in r.calls() {
                if let Some(v) = c.arguments.get(k).and_then(Value::as_str).filter(|_| c.name == tool) {
                    if !names.iter().any(|n| n == v) {
                        names.push(v.to_string());
                    }
                }
            }
        }
        names
    }

    /// A step from spark that names a row by a near miss ("everforest light" for everforest-light,
    /// "hail mary" for a note's whole title) takes the row's own value when one row alone fits: the
    /// same letters and digits, else the one name that starts with the words, else the one name that
    /// holds every word. An exact name, an enum, or no one fit changes nothing: the gate decides then,
    /// and the proposal still waits for Enter (#95).
    fn nearest_name(&self, p: usize, call: &mut Call) {
        let Some(tool) = self.providers[p].tools.iter().find(|t| t.name == call.name) else {
            return;
        };
        let rows = self.rows_for_gate(p);
        for k in gate::name_keys(&tool.schema) {
            let Some(typed) = call.arguments.get(&k).and_then(Value::as_str).map(str::to_string) else {
                continue;
            };
            let names = Self::names_in(rows, &call.name, &k);
            let names: Vec<&str> = names.iter().map(String::as_str).collect();
            if names.contains(&typed.as_str()) {
                continue;
            }
            // Firewall selection is a policy/rule pair. Neither opaque part
            // can be repaired from a prefix or a discovery label.
            if call.name.starts_with("firewall_") && matches!(k.as_str(), "target" | "rule") {
                continue;
            }
            // A discovery label can itself look like another device's ID.
            // An explicit stale or shortened reference must never fall back
            // to that label, even when only one current row uses it.
            if Self::native_target(&call.name)
                && [
                    "wifi:",
                    "wifi-ap:",
                    "wifi-device:",
                    "bt:",
                    "bt-adapter:",
                    "storage:",
                    "net:",
                    "net6:",
                    "vpn:",
                    "vpn-recovery:",
                    "vpn-connection:",
                    "vpn-created:",
                    "firewall:",
                ]
                .iter()
                .any(|prefix| typed.to_ascii_lowercase().starts_with(prefix))
            {
                continue;
            }
            let slug = |s: &str| {
                s.to_lowercase()
                    .chars()
                    .map(|c| if c.is_alphanumeric() { c } else { ' ' })
                    .collect::<String>()
                    .split_whitespace()
                    .collect::<Vec<_>>()
                    .join(" ")
            };
            let t = slug(&typed);
            if t.is_empty() {
                continue;
            }
            // Human labels can differ from a native target's stable value,
            // especially a window's container ID. Only a unique label maps.
            if k == Self::target_key(&call.name) && Self::target_noun(&call.name).is_some() {
                let mut matches = vec![];
                for n in &names {
                    if Self::target_aliases(rows, &call.name, n)
                        .iter()
                        .any(|a| (!Self::native_target(&call.name) || a != n) && slug(a) == t)
                    {
                        matches.push(n.to_string());
                    }
                }
                match matches.as_slice() {
                    [one] => {
                        call.arguments.insert(k.clone(), Value::String(one.clone()));
                        continue;
                    }
                    [] => {}
                    _ => continue, // duplicate labels must be clarified
                }
                // A shortened native ID is not a human label. In particular,
                // window 10 must not become window 101 because it is alone.
                if Self::native_target(&call.name) || Self::target_noun(&call.name) == Some("window") || typed.bytes().all(|b| b.is_ascii_digit()) {
                    continue;
                }
            }
            let same: Vec<&str> = names.iter().copied().filter(|n| slug(n) == t).collect();
            let starts: Vec<&str> = names.iter().copied().filter(|n| slug(n).starts_with(&t)).collect();
            let holds: Vec<&str> = names
                .iter()
                .copied()
                .filter(|n| {
                    let s = slug(n);
                    t.split(' ').all(|w| s.split(' ').any(|x| x == w))
                })
                .collect();
            let pick = match (same.as_slice(), starts.as_slice(), holds.as_slice()) {
                ([one], _, _) => Some(*one),
                ([], [one], _) => Some(*one),
                ([], [], [one]) => Some(*one),
                _ => None,
            };
            if let Some(n) = pick {
                call.arguments.insert(k.clone(), Value::String(n.to_string()));
            }
        }
    }

    fn target_key(tool: &str) -> &'static str {
        match tool {
            "firewall_rule" | "firewall_remove_rule" => "rule",
            "firewall_enable" | "firewall_disable" | "firewall_defaults" | "firewall_confirm" | "firewall_cancel" | "firewall_undo" | "firewall_reconcile"
            | "firewall_adopt" => "target",
            "wired_address" | "wired_auto" | "wired_method" | "wired_dns" | "wifi_address" | "wifi_auto" | "wifi_method" | "wifi_dns" => "device",
            "bluetooth_power" => "adapter",
            "vpn_restore" => "receipt",
            "vpn_connect"
            | "vpn_authenticate"
            | "vpn_connect_saved"
            | "vpn_disconnect"
            | "vpn_remove"
            | "vpn_wireguard_endpoint"
            | "vpn_openvpn_endpoint"
            | "vpn_dns"
            | "vpn_address"
            | "vpn_route"
            | "vpn_routing"
            | "vpn_wireguard_routes" => "profile",
            _ => "name",
        }
    }

    fn native_target(tool: &str) -> bool {
        Self::target_noun(tool).is_some() && matches!(tool.split('_').next(), Some("wifi" | "wired" | "bluetooth" | "storage" | "vpn" | "firewall"))
    }

    fn target_reference(tool: &str, value: &str) -> bool {
        let value = value.to_ascii_lowercase();
        match (tool.split('_').next(), Self::target_key(tool)) {
            (Some("firewall"), "rule") => value.len() == 32 && value.bytes().all(|c| c.is_ascii_hexdigit()),
            (Some("firewall"), _) => value.starts_with("firewall:"),
            (Some("wired" | "wifi"), "device") => value.starts_with("net:") || value.starts_with("net6:"),
            (Some("wifi"), _) => ["wifi:", "wifi-ap:", "wifi-device:"].iter().any(|prefix| value.starts_with(prefix)),
            (Some("bluetooth"), "adapter") => value.starts_with("bt-adapter:"),
            (Some("bluetooth"), _) => value.starts_with("bt:"),
            (Some("storage"), _) => value.starts_with("storage:"),
            (Some("vpn"), "profile") => value.starts_with("vpn:"),
            (Some("vpn"), "receipt") => ["vpn-recovery:", "vpn-connection:", "vpn-created:"]
                .iter()
                .any(|prefix| value.starts_with(prefix)),
            _ => false,
        }
    }

    fn target_noun(tool: &str) -> Option<&'static str> {
        match tool {
            "firewall_rule" | "firewall_remove_rule" => Some("firewall rule"),
            "firewall_enable" | "firewall_disable" | "firewall_defaults" | "firewall_confirm" | "firewall_cancel" | "firewall_undo" | "firewall_reconcile"
            | "firewall_adopt" => Some("firewall"),
            "output_use" => Some("output device"),
            "microphone_use" => Some("microphone"),
            "apps_open" => Some("app"),
            "wifi_connect" | "wifi_disconnect" | "wifi_forget" => Some("network"),
            "vpn_restore" => Some("vpn change"),
            "vpn_connect"
            | "vpn_authenticate"
            | "vpn_connect_saved"
            | "vpn_disconnect"
            | "vpn_remove"
            | "vpn_wireguard_endpoint"
            | "vpn_openvpn_endpoint"
            | "vpn_dns"
            | "vpn_address"
            | "vpn_route"
            | "vpn_routing"
            | "vpn_wireguard_routes" => Some("vpn profile"),
            "bluetooth_connect" | "bluetooth_disconnect" | "bluetooth_forget" => Some("bluetooth device"),
            "bluetooth_power" => Some("bluetooth adapter"),
            "storage_mount" | "storage_unmount" | "storage_open" | "storage_eject" => Some("drive"),
            "wired_address" | "wired_auto" | "wired_method" | "wired_dns" | "wifi_address" | "wifi_auto" | "wifi_method" | "wifi_dns" => {
                Some("network adapter")
            }
            "window_focus" | "window_close" | "window_move" | "window_place" => Some("window"),
            _ => None,
        }
    }

    fn target_choices(rows: &Rows, tool: &str) -> Vec<String> {
        Self::names_in(rows, tool, Self::target_key(tool))
            .iter()
            .map(|name| {
                let aliases = Self::target_aliases(rows, tool, name);
                match aliases.last().map(String::as_str) {
                    Some(label) if !label.is_empty() && label != name => format!("{} ({})", scrub(label), scrub(name)),
                    _ => scrub(name),
                }
            })
            .collect()
    }

    fn target_aliases(rows: &Rows, tool: &str, name: &str) -> Vec<String> {
        let mut aliases = vec![name.to_string()];
        for row in &rows.rows {
            if !row
                .calls()
                .iter()
                .any(|c| c.name == tool && c.arguments.get(Self::target_key(tool)).and_then(Value::as_str) == Some(name))
            {
                continue;
            }
            let labels: Vec<&str> = std::iter::once(row.text.as_str())
                .chain(row.columns.iter().map(String::as_str))
                .filter(|s| !s.is_empty())
                .collect();
            for label in labels.iter().map(|s| s.to_string()).chain(std::iter::once(labels.join(" / "))) {
                if !label.is_empty() && !aliases.contains(&label) {
                    aliases.push(label);
                }
            }
        }
        aliases
    }

    /// A model can guess a valid name for ambiguous words. Known names and
    /// their labels must be checked against the original request too.
    fn target_collision(rows: &Rows, tool: &str, selected: &str, words: &str) -> bool {
        // Discovery labels cannot reinterpret an explicit native reference in
        // the request, including when the model already guessed another ID.
        let references: Vec<&str> = words
            .split(|c: char| !c.is_ascii_alphanumeric() && !matches!(c, ':' | '.' | '_' | '-'))
            .map(|part| part.trim_end_matches('.'))
            .filter(|part| Self::target_reference(tool, part))
            .collect();
        if !references.is_empty() {
            return !references.contains(&selected);
        }
        let normalize = |s: &str| {
            s.to_lowercase()
                .chars()
                .map(|c| if c.is_alphanumeric() { c } else { ' ' })
                .collect::<String>()
                .split_whitespace()
                .collect::<Vec<_>>()
                .join(" ")
        };
        let words = normalize(words);
        if words.is_empty() {
            return false;
        }
        let names = Self::names_in(rows, tool, Self::target_key(tool));
        let aliases: Vec<Vec<String>> = names
            .iter()
            .map(|n| Self::target_aliases(rows, tool, n).iter().map(|a| normalize(a)).collect())
            .collect();
        let Some(at) = names.iter().position(|n| n == selected) else { return false };
        // An explicit unique name or title identifies its value. Repeated
        // app labels do not identify one of several windows of that app.
        if aliases[at].iter().any(|a| {
            !a.is_empty() && format!(" {} ", words).contains(&format!(" {} ", a)) && !aliases.iter().enumerate().any(|(i, other)| i != at && other.contains(a))
        }) {
            return false;
        }
        let words: std::collections::BTreeSet<&str> = words.split_whitespace().collect();
        let scores: Vec<usize> = aliases
            .iter()
            .map(|set| {
                let tokens: std::collections::BTreeSet<&str> = set
                    .iter()
                    .flat_map(|a| a.split_whitespace())
                    .filter(|w| {
                        !matches!(
                            *w,
                            "a" | "an"
                                | "the"
                                | "my"
                                | "to"
                                | "of"
                                | "on"
                                | "in"
                                | "for"
                                | "and"
                                | "or"
                                | "please"
                                | "use"
                                | "open"
                                | "switch"
                                | "set"
                                | "bring"
                        )
                    })
                    .collect();
                tokens.intersection(&words).count()
            })
            .collect();
        let best = scores.iter().copied().max().unwrap_or(0);
        best > 0 && (scores[at] < best || scores.iter().filter(|s| **s == best).count() > 1)
    }

    /// These domains select existing targets. An unresolved target is
    /// a question for the person, never permission to pick a different row.
    fn target_question(&self, p: usize, call: &Call, words: &str) -> Option<String> {
        let noun = Self::target_noun(&call.name)?;
        let target = call.arguments.get(Self::target_key(&call.name)).and_then(Value::as_str).unwrap_or("");
        let rows = self.rows_for_gate(p);
        if call.name.starts_with("firewall_") {
            let policy = call.arguments.get("target").and_then(Value::as_str).unwrap_or("");
            let explicit: Vec<&str> = words
                .split(|c: char| !c.is_ascii_alphanumeric() && !matches!(c, ':' | '.' | '_' | '-'))
                .map(|part| part.trim_end_matches('.'))
                .filter(|part| part.to_ascii_lowercase().starts_with("firewall:"))
                .collect();
            let current = rows.rows.iter().flat_map(|row| row.calls()).any(|offered| {
                offered.name == call.name
                    && offered.arguments.get("target").and_then(Value::as_str) == Some(policy)
                    && (Self::target_key(&call.name) != "rule" || offered.arguments.get("rule").and_then(Value::as_str) == Some(target))
            });
            if !current || (!explicit.is_empty() && !explicit.contains(&policy)) {
                return Some(spark_theme::lang::tr("that rule changed -- reopen the firewall"));
            }
        }
        if Self::names_in(rows, &call.name, Self::target_key(&call.name)).iter().any(|n| n == target)
            && !Self::target_collision(rows, &call.name, target, words)
        {
            return None;
        }
        let choices = Self::target_choices(rows, &call.name);
        // a sound device: one sentence a noun, in the person's language (group two's words)
        let output = call.name == "output_use";
        if output || call.name == "microphone_use" {
            return Some(if choices.is_empty() {
                spark_theme::lang::tr(if output { "no output device here" } else { "no microphone here" })
            } else {
                let names = choices.iter().take(6).cloned().collect::<Vec<_>>().join(", ");
                format!(
                    "{} {names}",
                    spark_theme::lang::tr(if output { "Which output device?" } else { "Which microphone?" })
                )
            });
        }
        // a network target: one sentence a noun, in the person's language (group three's words)
        if let Some((_, none, which)) = NETWORK_ASKS.iter().find(|(n, ..)| *n == noun) {
            return Some(if choices.is_empty() {
                spark_theme::lang::tr(none)
            } else {
                let names = choices.iter().take(6).cloned().collect::<Vec<_>>().join(", ");
                format!("{} {names}", spark_theme::lang::tr(which))
            });
        }
        if choices.is_empty() {
            return Some(format!("no {} is available in the current list", noun));
        }
        Some(format!(
            "which {} do you mean? {}{}",
            noun,
            choices.iter().take(6).cloned().collect::<Vec<_>>().join(", "),
            if choices.len() > 6 { "; more in the list" } else { "" }
        ))
    }

    /// A request that did not get its answer: the words and the file come back, unless something new
    /// was typed or attached meanwhile.
    fn give_back(&mut self) {
        if let Some((words, file)) = self.pending.take() {
            if self.input.is_empty() && self.mode == Mode::Normal {
                self.set_input(words);
            }
            if self.attachment.is_none() {
                self.attachment = file;
            }
        }
    }

    /// Model proposals are gated and staged for review, even when their text
    /// matches the original request. Full answers remain in the conversation.
    fn proposed_credentials(&self, reply: &Value) -> bool {
        if gate::result_privacy(None, reply).private {
            return true;
        }
        reply.get("steps").and_then(Value::as_array).is_some_and(|steps| {
            steps.iter().any(|step| {
                let schema = self
                    .providers
                    .iter()
                    .flat_map(|p| &p.tools)
                    .find(|t| Some(t.name.as_str()) == step["name"].as_str())
                    .map(|t| &t.schema);
                gate::result_privacy(schema, &step["arguments"]).private
            })
        })
    }

    /// Optional credentials belong to the exact native row, not the model.
    /// Only declared secret fields are inherited; target and public arguments
    /// must already match the provider's current operation in full.
    fn credential_questions(&self, p: usize, call: &mut Call) {
        let Some(tool) = self.providers[p].tools.iter().find(|t| t.name == call.name) else {
            return;
        };
        let public = gate::plain(&tool.schema, &call.arguments);
        for native in self.rows_for_gate(p).rows.iter().flat_map(|r| r.calls()) {
            if native.name != call.name || gate::plain(&tool.schema, &native.arguments) != public {
                continue;
            }
            for key in native.ask {
                let prop = tool.schema.get("properties").and_then(|p| p.get(&key));
                if prop.is_some() && gate::secret(&key, prop) && !call.arguments.contains_key(&key) && !call.ask.contains(&key) {
                    call.ask.push(key);
                }
            }
        }
    }

    pub fn plan(&mut self, text: &str) {
        self.wait = None;
        // A new answer replaces the old proposal, including an invalid one.
        // Keep a person's newer draft, but never leave old steps executable.
        if self.staged.take().is_some_and(|s| s.text == self.input) {
            self.set_input(String::new());
        }
        let words = self.pending.as_ref().map(|(w, _)| w.clone()).unwrap_or_default();
        let Ok(v) = serde_json::from_str::<Value>(text) else {
            self.give_back();
            return self.refuse(&spark_theme::lang::tr("spark answered with nothing to run"));
        };
        // Refuse before rendering any supplied summary, line or refusal: a
        // response carrying credentials cannot become conversation history.
        if self.proposed_credentials(&v) {
            self.give_back();
            return self.refuse(&spark_theme::lang::tr(
                "credentials must be entered by the person in secure input; nothing is staged",
            ));
        }
        let answer = v.get("answer").and_then(Value::as_str).unwrap_or("").trim().to_string();
        let mut no: Vec<String> = v
            .get("refused")
            .and_then(Value::as_array)
            .map(|r| {
                r.iter()
                    .filter_map(Value::as_str)
                    .map(|t| t.trim_start_matches('\u{2717}').trim().to_string())
                    .collect()
            })
            .unwrap_or_default();
        let Some(proposed) = v.get("steps").and_then(Value::as_array) else {
            self.give_back();
            return self.refuse(&spark_theme::lang::tr("spark answered with no valid plan"));
        };
        if !answer.is_empty() && !proposed.is_empty() {
            no.push("spark answered while also proposing actions; nothing is staged".into());
        }
        let mut steps: Vec<Step> = vec![];
        for s in proposed {
            let (Some(name), Some(arguments)) = (s.get("name").and_then(Value::as_str), s.get("arguments").and_then(Value::as_object)) else {
                no.push("spark proposed an invalid step; nothing is staged".into());
                continue;
            };
            let arguments = arguments.clone();
            let said = s.get("line").and_then(Value::as_str).map(scrub);
            let line = said.clone().unwrap_or_else(|| name.to_string());
            // two steps are the dialog's own: undo is the undo at hand, about opens its about
            if name == "undo_all" {
                match self.undo.clone() {
                    Some(u) => steps.push(Step {
                        line: spark_theme::lang::tr("undo"),
                        ..u
                    }),
                    None => no.push("nothing to undo".into()),
                }
                continue;
            }
            if name == "about_open" {
                // the about waits in the box as the word about, as every step does: nothing opens before Enter (the review's F)
                match self.about_idx {
                    Some(p) => steps.push(Step {
                        contract: None,
                        prov: p,
                        call: Call {
                            name: name.to_string(),
                            arguments: Map::new(),
                            ask: vec![],
                            said: None,
                            pick: None,
                            value: None,
                            children: None,
                            key: None,
                        },
                        who: Who::Model,
                        line: "about".into(),
                        typed: true,
                    }),
                    None => no.push(format!("{} is not offered here now", line)),
                }
                continue;
            }
            let mut call = Call {
                name: name.to_string(),
                arguments,
                ask: vec![],
                said: None,
                pick: None,
                value: None,
                children: None,
                key: None,
            };
            let at = self
                .providers
                .iter()
                .position(|p| p.ready && p.dead.is_none() && p.tools.iter().any(|t| t.name == name));
            if let Some(p) = at {
                self.nearest_name(p, &mut call);
                if let Some(question) = self.target_question(p, &call, &words) {
                    no.push(question);
                    continue;
                }
            }
            // a person's step (a terminal, or sudo) runs from its row, never from a plan (v0.129.2)
            if at.is_some_and(|p| self.providers[p].tools.iter().any(|t| t.name == name && t.person)) {
                no.push(format!("{} runs from its row, never from a plan", line));
                continue;
            }
            match at {
                None => no.push(format!("{} is not offered here now", line)),
                Some(p) => match gate::step(&self.providers[p].tools, self.rows_for_gate(p), &call) {
                    Ok(()) => {
                        self.credential_questions(p, &mut call);
                        // spark steps sends no line: the step reads as the tool's title with the
                        // values in its capitals' places, or every field when it has more
                        let line = said.unwrap_or_else(|| self.proposal_line(p, &call));
                        steps.push(Step {
                            contract: self.providers[p].tools.iter().find(|t| t.name == call.name).cloned(),
                            prov: p,
                            call,
                            who: Who::Model,
                            line,
                            typed: true,
                        })
                    }
                    Err(e) => no.push(format!("{} did not run: {}", said.unwrap_or_else(|| self.proposal_line(p, &call)), e)),
                },
            }
        }
        // Review a whole plan. A valid first action cannot hide a rejected
        // second action or a target that still needs the person's choice.
        if !no.is_empty() {
            steps.clear();
        }
        // The answer's summary makes its arrival visible in another view.
        // Conversation shows the complete text, preserving its paragraphs.
        if !no.is_empty() {
            self.refuse(&no.join("; "));
        } else if !answer.is_empty() {
            self.reply(Mark::Answer, &answer);
            self.plan_answer(&words, &answer);
        }
        if !words.is_empty() {
            self.say(Sign::You, &words);
        }
        if !answer.is_empty() {
            self.say(Sign::Says, &answer);
        }
        if !no.is_empty() {
            self.say(Sign::Refused, &no.join("\n"));
        }
        if !steps.is_empty() {
            self.say(
                Sign::Says,
                &format!(
                    "Proposed steps (review before running):\n{}",
                    steps.iter().map(|s| s.line.as_str()).collect::<Vec<_>>().join("\n")
                ),
            );
        }
        if steps.is_empty() {
            if answer.is_empty() {
                if no.is_empty() {
                    self.refuse(&spark_theme::lang::tr("spark found nothing to do for that"));
                }
                return self.give_back(); // the words come back to be said again
            }
            self.pending = None;
            return;
        }
        self.pending = None;
        if self.pixels && !words.is_empty() && self.mode == Mode::Normal {
            return self.stage_plan(steps, words);
        }
        self.stage(steps);
    }

    /// Steps wait in the box, one a line, for Enter: spark's plan, or a step found by what the words mean (v0.130).
    fn stage(&mut self, steps: Vec<Step>) {
        let lines: Vec<String> = steps.iter().map(|s| s.line.clone()).collect();
        let text = lines.join("\n");
        if self.mode != Mode::Normal {
            // the prompt is asking (a yes, a name, a code): the commands wait where the draft waits, and come
            // to the box when the question is answered or let go (#196)
            let draft = self.stash.replace(text.clone()).unwrap_or_default();
            self.staged = Some(Staged {
                text,
                steps,
                draft,
                changes: None,
            });
            return;
        }
        let draft = std::mem::take(&mut self.input);
        self.set_input(text.clone());
        self.in_list = false;
        self.sel = 0;
        // the box is two rows: the reply row names every command waiting in it, unless it says what was refused
        if self.reply.as_ref().is_none_or(|r| r.mark != Mark::Refused) {
            self.reply(Mark::Note, &format!("run: {}", lines.join("; ")));
        }
        self.staged = Some(Staged {
            text,
            steps,
            draft,
            changes: None,
        });
    }

    pub(crate) fn next_step(&mut self) {
        if self.running.is_some() || self.mode != Mode::Normal {
            return;
        }
        if let Some(s) = self.queue.pop_front() {
            self.run(s);
        } else if self.opened {
            self.quit = Some(3);
        }
    }

    /// A step failed, was refused or kept: the steps planned after it depend on it, and are not run.
    fn stop_queue(&mut self) {
        if self.queue.is_empty() {
            return;
        }
        let left: Vec<String> = self.queue.drain(..).map(|s| s.line).collect();
        let why = self
            .reply
            .as_ref()
            .filter(|r| r.mark == Mark::Refused)
            .map(|r| format!("{}; ", r.text))
            .unwrap_or_default();
        self.refuse(&format!("{}so these did not run: {}", why, left.join(", ")));
    }

    /// A row picked (a click, Enter, a preview's Enter, a step from a row's list): its step, run as every
    /// step is and silent unless refused (#196).
    pub(crate) fn pick_step(&mut self, prov: usize, call: Call, row_text: &str) {
        let line = self.step_line(prov, &call, row_text);
        // Enter on an archive makes a folder: its receipt says where, with undo, as a key's step does (v0.194)
        let typed = call.name == "files_extract";
        self.run(Step {
            contract: None,
            prov,
            call,
            who: Who::Person,
            line,
            typed,
        });
    }

    /// Whether a step waits for the typed yes: the provider's destructive hint, or this machine's own
    /// list. The hint alone never makes a step safe.
    pub fn risky(&self, tool: &Tool) -> bool {
        tool.approval || tool.destructive || LOCAL_RISK.contains(&tool.name.as_str())
    }

    /// Whether this step waits for its question: every risky step but a person's own pick of a tool on OWN_PICK.
    /// A tool its provider calls destructive asks whoever picked it, but for OWN_REMOVAL's on the person's own key, and
    /// the person's own undo of a forgotten drive.
    pub fn asks(&self, tool: &Tool, step: &Step) -> bool {
        let name = tool.name.as_str();
        let own = match step.who {
            Who::Person if LOCAL_RISK.contains(&name) => false,
            Who::Person => (OWN_PICK.contains(&name) && !tool.destructive) || (OWN_REMOVAL.contains(&name) && !step.typed),
            Who::Undo => self.undo_own && name == "storage_restore" && step.call.arguments.get("record").and_then(Value::as_str) == Some("forget"),
            Who::Model => false,
        };
        self.risky(tool) && !own
    }

    /// The name a rename starts from, so a letter can be changed (the dialog design notes): the words of the row the step is
    /// on, a note's title and never its file; a step no row holds, what its arguments name.
    fn current_name(&self, prov: usize, call: &Call) -> Option<String> {
        if !call.name.ends_with("_rename") {
            return None;
        }
        // a row that is the thing, its rename among its other steps: its words are the name. A row that is the
        // rename (a theme's page has one) says "Rename", and offered that: there the argument names the thing
        if let Some(row) = self.asked_row(prov, call).filter(|r| r.more.iter().any(|c| c == call)) {
            return Some(row.text.clone());
        }
        let name = call.arguments.get("name").or_else(|| call.arguments.get("path"))?.as_str()?;
        Some(name.rsplit('/').next().unwrap_or(name).to_string())
    }

    /// The row a step was asked from: the one that holds its call, among the steps open, the place's rows, the
    /// list's and what was found.
    fn asked_row(&self, prov: usize, call: &Call) -> Option<&model::Row> {
        let holds = |r: &&model::Row| r.tool.iter().chain(r.more.iter()).any(|c| c == call);
        let folder = self.folder.iter().flat_map(|(_, _, rows)| rows.rows.iter());
        let hits = self.hits.iter().map(|(_, r)| r);
        let rows = self.providers.get(prov).into_iter().flat_map(|p| p.rows.rows.iter());
        self.steps_row.iter().chain(folder).chain(rows).chain(hits).find(holds)
    }

    /// The row the step now asking was asked from.
    pub(crate) fn asking_row(&self) -> Option<&model::Row> {
        match &self.mode {
            Mode::Ask { step, .. } => self.asked_row(step.prov, &step.call),
            _ => None,
        }
    }

    /// The picker a step that asks for a color opens: on the color its row shows now, to read against the color
    /// the row names, with the other colors of the same list to take as they are.
    fn picker_for(&self, prov: usize, call: &Call) -> crate::picker::Picker {
        let row = self.asked_row(prov, call);
        let was = row.and_then(|r| r.swatch.or_else(|| r.chip.first().copied())).unwrap_or([0x80; 3]);
        let theirs = self
            .folder
            .iter()
            .flat_map(|(_, _, rows)| rows.rows.iter())
            .filter(|r| row.is_some_and(|me| me.swatch.is_some() && me.id != r.id))
            .filter_map(|r| r.swatch.map(|c| (r.text.clone(), c)))
            .collect();
        crate::picker::Picker::new(was, row.and_then(|r| r.against), theirs)
    }

    /// A pick that leaves its list before its step runs, made while the last step has not answered: refused where it
    /// stands, as run() would refuse it once the list had closed. The list, the light and the words stay, so Enter
    /// picks it again when the answer is in; nothing is held to run later.
    fn pick_waits(&mut self) -> bool {
        if self.running.is_none() {
            return false;
        }
        self.waited = true;
        self.reply(Mark::Note, &spark_theme::lang::tr("wait for the current action's result"));
        true
    }

    /// A step: an argument asked when it lacks one; a typed yes when it is risky, then the call. Nothing is
    /// drawn for it: a refusal lands in the reply row, a typed step's receipt too (#196).
    pub fn run(&mut self, step: Step) {
        if self.running.is_some() {
            // an undo taken to run stays at hand: it waits as any step does, and is not lost
            if step.who == Who::Undo && self.undo.is_none() {
                self.undo = Some(step);
            }
            self.waited = true;
            return self.reply(Mark::Note, &spark_theme::lang::tr("wait for the current action's result"));
        }
        self.reply = None;
        if step.who != Who::Model {
            self.want_cancel();
            self.target = None;
        }
        // a new thing made from the words typed over its place (v0.169): they are what its step would ask for
        let mut step = step;
        if !self.contract_current(&step) {
            return self.step_refused_early(&step, &spark_theme::lang::tr("the operation changed; select it again"));
        }
        if step.contract.is_none() {
            step.contract = self.tool_of(&step).cloned();
        }
        self.files_aim(&mut step);
        let typed = self.query().trim().to_string();
        if step.who != Who::Model && !typed.is_empty() && step.call.ask.len() == 1 && NEW_STEPS.contains(&step.call.name.as_str()) {
            let field = step.call.ask.remove(0);
            step.call.arguments.insert(field, Value::String(typed));
            self.set_input(String::new());
        }
        if let Some(field) = step.call.ask.first().cloned() {
            // files' rename, new folder and new file: a form typed in the prompt (the dialog design notes)
            if self.files_form(step.clone()) {
                return;
            }
            let masked = gate::secret(&field, self.tool_of(&step).and_then(|t| t.schema.pointer(&format!("/properties/{}", field))));
            let color = self
                .tool_of(&step)
                .and_then(|t| t.schema.pointer(&format!("/properties/{}/format", field)))
                .and_then(Value::as_str)
                == Some("color");
            self.stash_draft();
            let name = self.current_name(step.prov, &step.call);
            // a color is picked: the strips open on the color the row has now, the theme's other colors beside them
            self.picker = color.then(|| self.picker_for(step.prov, &step.call));
            self.keypad = crate::keypad::Keypad::default();
            self.mode = Mode::Ask { step, field, masked };
            // the prompt takes the keys, and the row asked from stays lit under it
            self.list_keys = false;
            self.chip_focus = None;
            if let Some(name) = name {
                self.offer_name(name);
            } else if let Some(p) = &self.picker {
                self.offer_name(crate::picker::hex_of(p.value()));
            }
            return;
        }
        if let Some(field) = step.call.pick.clone().filter(|f| !step.call.arguments.contains_key(f)) {
            // a folder picked in the files for the step's argument (a move's to): the list stays where it
            // is with a row that lands the step here, and only folders open; Esc cancels (#112)
            let Some(f) = self.files() else {
                return self.refuse(&spark_theme::lang::tr("no files to pick a folder from"));
            };
            let what = step
                .call
                .arguments
                .get("path")
                .and_then(Value::as_str)
                .and_then(|p| p.rsplit('/').next())
                .unwrap_or("it")
                .to_string();
            if !matches!(&self.view, View::Folder(p, _) if *p == f) {
                let Some(root) = self.files_root(f) else {
                    return self.refuse(&spark_theme::lang::tr("no folder to pick from"));
                };
                self.go(View::Folder(f, root.clone()));
            } else {
                self.came_from.push(self.view.clone());
            }
            self.picking = Some(Picking {
                back: self.view.clone(),
                depth: self.came_from.len(),
                prov: step.prov,
                tool: step.call.name.clone(),
                types: vec![],
                arguments: serde_json::Map::new(),
                step: Some(step),
                field,
                what,
            });
            self.in_list = true;
            self.sel = 0;
            self.chip_focus = None;
            return;
        }
        if step.call.name == "about_open" {
            return self.go(View::About); // the about is the dialog's own page, no provider's step
        }
        if let Some(page) = module_page(&step.call) {
            return self.open_module_settings(&page);
        }
        if step.who == Who::Undo {
            self.undo = None; // the undo at hand is taken, wherever it came from (its row, "undo", spark)
        }
        let Some(tool) = self.tool_of(&step).cloned() else {
            return self.step_refused_early(&step, &spark_theme::lang::tr("this is not offered here now"));
        };
        if let Err(e) = self.checked(&step) {
            return self.step_refused_early(&step, &e);
        }
        if self.asks(&tool, &step) && !self.files_batch_approved(&step.call) {
            self.stash_draft();
            self.question_back = Some((self.sel, self.in_list));
            self.mode = Mode::Confirm(step);
            // the question's page, keep working lit first (the dialog design notes, v0.127.2): Enter again keeps, and the
            // verb takes Up or a click, so a bounce on Enter never shuts the machine down. The list has the keys from the
            // start: at rest, Up went to the prompt's recall and never reached the verb (A6's force quit proof)
            self.in_list = true;
            self.list_keys = true;
            self.sel = self.picks().iter().position(|it| matches!(it, Item::Question(false))).unwrap_or(1);
            self.chip_focus = None;
            self.reply = None;
            return;
        }
        self.call(step);
    }

    /// What every step passes, now and again at its yes: its tool is still offered, only explicit
    /// text/plain fields can hold text whitespace, and a step the model or the
    /// undo planned names only what the rows list now.
    fn checked(&self, step: &Step) -> Result<(), String> {
        if self.providers.get(step.prov).is_none_or(|p| !p.tools.iter().any(|t| t.name == step.call.name)) {
            return Err(spark_theme::lang::tr("this is not offered here now"));
        }
        if !self.contract_current(step) {
            return Err(spark_theme::lang::tr("the operation changed; select it again"));
        }
        if step.who == Who::Model && self.target.is_some() && self.target_row().is_none() {
            return Err(spark_theme::lang::tr("the selected item is no longer available; select it again"));
        }
        let Some(tool) = self.tool_of(step) else {
            return Err(spark_theme::lang::tr("this is not offered here now"));
        };
        if step.who == Who::Model && tool.person {
            return Err(spark_theme::lang::tr("that runs from its row, never from a plan"));
        }
        // the account's AI setting (accounts, A2), as its config says it now: off, the model's steps run nothing; read,
        // only the ones that read
        if step.who == Who::Model {
            match ai_access() {
                "off" => return Err(spark_theme::lang::tr("the AI is off on this account")),
                "read" if !tool.read_only => return Err(spark_theme::lang::tr("the AI only reads on this account")),
                _ => {}
            }
            if Self::native_target(&step.call.name) {
                if let Some(question) = self.target_question(step.prov, &step.call, "") {
                    return Err(question);
                }
            }
        }
        if step.call.arguments.iter().any(|(key, v)| {
            let prop = tool.schema.get("properties").and_then(|p| p.get(key)).unwrap_or(&Value::Null);
            v.as_str().is_some_and(|text| !gate::text_controls_ok(prop, text))
        }) {
            return Err(spark_theme::lang::tr("an argument holds a control character"));
        }
        match step.who {
            Who::Model => gate::step(&self.providers[step.prov].tools, self.rows_for_gate(step.prov), &step.call)?,
            // an undo names what its own result gave back (a file moved into another folder, a palette
            // not on the list): the schema holds, and the provider's own lines hold again when it runs
            Who::Undo => gate::schema_ok(&tool.schema, &step.call.arguments)?,
            Who::Person => {}
        }
        Ok(())
    }

    /// The bar on the row of this id, where the list shows it; nothing moves where it does not.
    fn light_row(&mut self, id: &str) {
        let picks = self.picks();
        if let Some(n) = picks.iter().position(|it| self.row_ref(it).is_some_and(|r| r.id == id)) {
            self.sel = n;
            self.in_list = true;
        }
    }

    /// A question answered or let go: the bar back where it stood when the question was asked, within the list as it
    /// stands now.
    fn question_left(&mut self) {
        if let Some((sel, in_list)) = self.question_back.take() {
            self.sel = sel.min(self.picks().len().saturating_sub(1));
            self.in_list = in_list;
        }
    }

    /// The yes was typed for this step, these arguments: checked again against what is offered now,
    /// for the rows may have changed while the question waited.
    fn approved(&mut self, step: Step) {
        match self.checked(&step) {
            Ok(()) => self.call(step),
            Err(e) => {
                self.refuse(&format!("not done: {}", e));
                self.stop_queue();
            }
        }
    }

    fn contract_current(&self, step: &Step) -> bool {
        step.contract
            .as_ref()
            .is_none_or(|original| self.providers.get(step.prov).and_then(|p| p.tools.iter().find(|t| t.name == step.call.name)) == Some(original))
    }

    fn tool_of<'a>(&'a self, step: &'a Step) -> Option<&'a Tool> {
        step.contract
            .as_ref()
            .or_else(|| self.providers.get(step.prov)?.tools.iter().find(|t| t.name == step.call.name))
    }

    fn needs_person(&self, provider: usize, call: &Call) -> bool {
        self.providers[provider].tools.iter().find(|t| t.name == call.name).is_some_and(|t| {
            t.person
                || call
                    .arguments
                    .keys()
                    .any(|k| gate::secret(k, t.schema.get("properties").and_then(|p| p.get(k))))
        })
    }

    fn call(&mut self, step: Step) {
        if self.running.is_some() {
            self.waited = true;
            return self.reply(Mark::Note, &spark_theme::lang::tr("wait for the current action's result"));
        }
        // a step that puts a window in front: the dialog steps aside at once, and closes when it is done (#196)
        let opens = self.tool_of(&step).is_some_and(|t| t.opens && !t.decides);
        let params = json!({"name": step.call.name, "arguments": Value::Object(step.call.arguments.clone())});
        let idx = step.prov;
        let person = self.tool_of(&step).is_some_and(|t| t.approval) || (step.who != Who::Model && self.needs_person(step.prov, &step.call));
        let n = self.servers.iter_mut().find(|s| s.idx == idx && s.alive).and_then(|s| {
            if person {
                s.request_person(params, Kind::Call(0), mcp::T_CALL)
            } else {
                s.request("tools/call", params, Kind::Call(0), mcp::T_CALL)
            }
        });
        match n {
            Some(id) => {
                self.asks_this_call = 0;
                self.files_step_sent(&step.call);
                self.running = Some((idx, id, step));
                self.hidden = opens;
            }
            None => self.step_refused_early(&step, &spark_theme::lang::tr("not done: the part of the desktop that does it stopped")),
        }
    }

    /// A step refused before it was sent: said, and the steps after it not run; a batch's step is counted as
    /// refused and the batch goes on.
    fn step_refused_early(&mut self, step: &Step, why: &str) {
        if step.who == Who::Undo {
            self.undo = Some(step.clone());
        }
        if self.files_batch_owns(&step.call) {
            self.files_step_done(step, Err(why.to_string()));
            return self.next_step();
        }
        self.refuse(why);
        self.stop_queue();
    }

    fn called(&mut self, idx: usize, n: u64, result: Option<Value>, error: Option<String>) {
        match &self.running {
            Some((p, id, _)) if *p == idx && *id == n => {}
            _ => return,
        }
        let Some((_, _, step)) = self.running.take() else { return };
        let task_result = result
            .clone()
            .unwrap_or_else(|| json!({"isError": true, "message": error.clone().unwrap_or_else(|| spark_theme::lang::tr("no result"))}));
        let mut output_error = if error.is_some() {
            Some(spark_theme::lang::tr("the provider could not report the result; the action may have happened").to_string())
        } else if !result.as_ref().is_some_and(mcp::tool_result_ok) {
            Some(spark_theme::lang::tr("the provider returned an invalid tool result; the action may have happened").to_string())
        } else {
            None
        };
        let privacy = result
            .as_ref()
            .filter(|_| output_error.is_none())
            .map(|r| {
                let mut privacy = gate::result_privacy(None, r);
                if let Some(tool) = self.tool_of(&step) {
                    privacy.extend(gate::result_privacy(Some(&tool.schema), &Value::Object(step.call.arguments.clone())));
                }
                if let Some(schema) = self.tool_of(&step).and_then(|t| t.output_schema.as_ref()) {
                    privacy.extend(gate::result_privacy(Some(schema), &r["structuredContent"]));
                }
                if let Some(undo) = r.pointer("/structuredContent/undo") {
                    if let Some(tool) = self.providers[idx].tools.iter().find(|t| Some(t.name.as_str()) == undo["name"].as_str()) {
                        privacy.extend(gate::result_privacy(Some(&tool.schema), &undo["arguments"]));
                    }
                }
                privacy
            })
            .unwrap_or_default();
        if output_error.is_none()
            && result
                .as_ref()
                .is_some_and(|r| r.get("isError") != Some(&Value::Bool(true)) || r.get("structuredContent").is_some())
        {
            if let Some(output) = self.tool_of(&step).and_then(|t| t.output_schema.as_ref()) {
                output_error = gate::result_ok(output, &task_result["structuredContent"]).err();
            }
        }
        let schema = self.tool_of(&step).map(|t| t.schema.clone()).unwrap_or(Value::Null);
        let refused = output_error.is_some() || error.is_some() || result.as_ref().and_then(|r| r.get("isError")).and_then(Value::as_bool).unwrap_or(false);
        crate::audit::record(
            step.who.word(),
            &self.providers[idx].label,
            &step.call.name,
            &schema,
            &step.call.arguments,
            refused,
        );
        if self.is_logout(&step) {
            if !refused {
                self.quit = Some(0);
                return;
            }
            self.leave_confirmation();
        }
        // a batch's step: its refusal is counted, never the queue's to stop; its receipt is the batch's one (the dialog design notes)
        let batch_step = self.files_batch_owns(&step.call);
        // a step its provider cancelled did nothing: a selection counts it as skipped (#a4-trash-select)
        let cancelled = refused && result.as_ref().and_then(|r| r.pointer("/structuredContent/status")).and_then(Value::as_str) == Some("cancelled");
        let mut outcome: Result<(), String> = Ok(());
        let mut fresh = false;
        if let Some(e) = output_error {
            self.opened = false;
            self.hidden = false;
            outcome = Err(e);
        } else if let Some(r) = result {
            let text = r.pointer("/content/0/text").and_then(Value::as_str).unwrap_or("");
            if refused {
                // as when its result does not read: with `opened` left from an earlier step of the plan, the dialog
                // closed as though a window had come, and the refusal was never seen
                self.opened = false;
                self.hidden = false;
                outcome = Err(if text.is_empty() || !privacy.text_safe(text) {
                    spark_theme::lang::tr("the action did not complete").to_string()
                } else {
                    text.to_string()
                });
            } else {
                let sc = r.get("structuredContent").cloned().unwrap_or(Value::Null);
                if sc.get("rows").is_none_or(|rows| privacy.value_safe(rows)) {
                    fresh = self.take_rows(idx, &sc);
                }
                if let Some(path) = sc.get("attach").and_then(Value::as_str) {
                    let under = home().map(|h| path.starts_with(&format!("{}/", h))).unwrap_or(false);
                    if privacy.text_safe(path) && under && !path.split('/').any(|c| c == ".." || c.starts_with('.')) {
                        self.attachment = Some(path.to_string());
                        if let Some((v, depth)) = self.attaching.take() {
                            self.came_from.truncate(depth);
                            self.view = v;
                            self.prompt_arrive();
                            self.folder = None;
                            self.sel = 0;
                            if let View::Folder(p, uri) = self.view.clone() {
                                self.read_folder(p, &uri);
                            }
                        }
                    } else {
                        self.refuse(&spark_theme::lang::tr("that file is not under your home: not attached"));
                    }
                }
                // what a step made in the folder in front (an archive extracted, a zip): its row lit once the folder is
                // read again, as a value changed keeps its row lit (v0.194)
                if let Some(id) = sc.get("lit").and_then(Value::as_str) {
                    if self.providers[idx].label == "files" && id.starts_with("files:") && id.len() <= 8192 && !id.chars().any(char::is_control) {
                        self.in_list = true;
                        self.keep_lit = Some(id.to_string());
                    }
                }
                // a list of the provider's own to open (a search's rows): opened as a row's children are
                if let Some(u) = sc.get("open").and_then(Value::as_str) {
                    let label = &self.providers[idx].label;
                    // printing's add: the printer's page, or printing itself (its own section's rows) with a scanner lit
                    let own = label == "printers" && u == "spark-shell://printers/rows";
                    if (own || u.starts_with(&format!("spark-shell://{label}/rows/"))) && privacy.text_safe(u) && !u.chars().any(char::is_control) {
                        self.open_children(idx, u);
                        if let Some(id) = sc.get("lit").and_then(Value::as_str) {
                            if own && id.starts_with("scanners:row:scanner-") && id.len() <= 8192 && !id.chars().any(char::is_control) {
                                self.in_list = true;
                                self.keep_lit = Some(id.to_string());
                                self.follow_lit();
                            }
                        }
                    }
                }
                // a picture whose app is home's own view (spark-shell-pictures.desktop): shown here, never through
                // xdg-open, whose home would answer "opened" and close this one; from a folder, with its list. And a
                // script, or text whose type has no app, a note too (lib/launch.py)
                if matches!(self.providers[idx].label.as_str(), "files" | "notes") {
                    if let Some(path) = sc
                        .get("view")
                        .and_then(Value::as_str)
                        .filter(|p| goto::is_file(p) && goto::parse(p).as_deref() == Some(*p))
                    {
                        self.viewed_here.insert(path.to_string());
                        let on_it = |r: &model::Row| crate::files::path_of(r).as_deref() == Some(path);
                        let shown = self.view == View::Preview && self.preview.as_ref().is_some_and(|pv| on_it(pv.row()));
                        let lit = self.view != View::Preview && self.lit_row().is_some_and(|(_, r)| on_it(&r));
                        if !shown && !(lit && self.open_preview()) {
                            self.view_file(path);
                        }
                    }
                }
                // the theme section's own palette, never another provider's
                if self.providers[idx].label == "theme" {
                    if let Some(p) = sc.get("palette").and_then(Value::as_object) {
                        if p.values().all(|v| v.as_str().is_some_and(|s| privacy.text_safe(s))) {
                            self.wear_family(p);
                            self.palette = Some(p.clone());
                        }
                    }
                    // and its animation now: read again at once, so the next wait and the close are the new look's (#126)
                    if let Some(t) = sc.get("transitions").and_then(Value::as_str) {
                        self.want_transitions(t, sc.get("palette").is_some());
                    }
                }
                self.trial_take(idx, &step.call.name, &sc, &privacy, Instant::now());
                // a new note made on the notes page (F7): the folder on screen holds it now
                if step.call.name == "notes_new" && self.notes_floor.is_some() {
                    if let Some(f) = self.files() {
                        self.refresh_panes(f);
                    }
                }
                // a window put in front closes the dialog when the steps are done; anything else shows it again
                if sc.get("opened").and_then(Value::as_bool) == Some(true) {
                    self.opened = true;
                } else {
                    self.hidden = false;
                }
                // the receipt, every line of it, for typed words alone: a click's row shows what it did (#196)
                // the workspace place says each change on the status row, as apps does (the dialog design notes)
                // and an undo says what it put back, in its provider's own words: after it nothing is held, so the
                // line is its receipt alone. An undo is not undone: its answer carries one as any write's does (a
                // restore's is the trash again), and offering it made Ctrl+Z a toggle, a second press putting the
                // file back in the trash under a bare "undo" with no words (#208)
                let undone = step.who == Who::Undo;
                let name = step.call.name.as_str();
                // The desktop check mark cannot say what happened to the shared sign-in screen.
                let shared_theme = matches!(name, "theme_palette" | "theme_device");
                let says = shared_theme || step.typed || WORKSPACE_SAYS.contains(&name) || REMOVALS.contains(&name) || (undone && !batch_step);
                if says && !self.opened {
                    let receipt = sc.get("receipt").and_then(Value::as_str).unwrap_or(text).to_string();
                    if privacy.text_safe(&receipt) {
                        self.reply(Mark::Done, &receipt);
                    } else {
                        self.reply(Mark::Done, &spark_theme::lang::tr("the action completed; private details withheld"));
                    }
                }
                if undone {
                    self.undo = None; // used: an undo is never put by
                    self.files.undo_more.clear();
                } else {
                    self.undo_put_by();
                    self.offer_undo(idx, &step.line, &sc, &privacy);
                }
                if !batch_step {
                    self.undo_next();
                }
            }
        }
        if let Err(e) = &outcome {
            if step.who == Who::Undo {
                self.undo = Some(step.clone());
            }
            if !batch_step && !self.trial_told(&step.call, e) {
                self.refuse(e);
                self.stop_queue();
            }
        }
        if !fresh {
            self.providers[idx].dirty = true;
        }
        if batch_step && cancelled {
            self.files_step_skipped(&step);
        } else if batch_step {
            self.files_step_done(&step, outcome);
        }
        self.next_step();
    }

    /// A receipt that comes by itself (#a4-archive-jobs, correction 8): an archive job ended, said once by its watch's
    /// answer or by its folder's read, as copy and move say theirs. Done carries its undo; a failure says so, and has none.
    fn told(&mut self, idx: usize, sc: &Value) {
        let Some(receipt) = sc.get("receipt").and_then(Value::as_str).filter(|r| !r.is_empty()) else {
            return;
        };
        let privacy = gate::result_privacy(None, sc);
        if !privacy.text_safe(receipt) {
            return;
        }
        let receipt = receipt.to_string();
        if sc.get("failed").and_then(Value::as_bool) == Some(true) {
            return self.refuse(&receipt);
        }
        self.reply(Mark::Done, &receipt);
        self.undo_put_by();
        self.offer_undo(idx, &receipt, sc, &privacy);
        self.undo_next();
    }

    /// A step takes the place of the undo at hand: a removal's is put by, a change of Apps' too (each holds the
    /// preferences whole, so none may be left out of the walk back); any other goes.
    pub(crate) fn undo_put_by(&mut self) {
        let mut steps: Vec<Step> = self.undo.take().into_iter().collect();
        steps.append(&mut self.files.undo_more);
        if steps.first().is_some_and(|s| BRINGS_BACK.contains(&s.call.name.as_str())) {
            self.older.push(Older::Steps(steps));
        }
        if let Some(prefs) = self.apps.undo.take() {
            self.older.push(Older::Apps(Box::new(prefs)));
        }
    }

    /// With no undo at hand, the newest one put by is at hand again.
    pub(crate) fn undo_next(&mut self) {
        if self.undo_held() {
            return;
        }
        match self.older.pop() {
            Some(Older::Steps(steps)) => {
                let mut steps = steps.into_iter();
                self.undo = steps.next();
                self.files.undo_more = steps.collect();
            }
            Some(Older::Apps(prefs)) => self.apps.undo = Some(*prefs),
            None => {}
        }
    }

    /// The step that takes a step back, where its answer carries one and no credential with it: Undo at the end of the
    /// reply row, after the receipt, or alone for a click.
    fn offer_undo(&mut self, idx: usize, line: &str, sc: &Value, privacy: &gate::ResultPrivacy) {
        let Some(u) = sc.get("undo").filter(|u| privacy.value_safe(u)) else { return };
        let (Some(name), Some(args)) = (u.get("name").and_then(Value::as_str), u.get("arguments").and_then(Value::as_object)) else {
            return;
        };
        let undo_schema = self.providers[idx].tools.iter().find(|t| t.name == name).map(|t| &t.schema);
        let carries_secret = args.iter().any(|(k, v)| {
            gate::secret(k, undo_schema.and_then(|s| s.get("properties")).and_then(|p| p.get(k))) || !privacy.text_safe(v.as_str().unwrap_or(&v.to_string()))
        });
        if carries_secret {
            return;
        }
        let call = Call {
            name: name.to_string(),
            arguments: args.clone(),
            ask: vec![],
            said: None,
            pick: None,
            value: None,
            children: None,
            key: None,
        };
        self.undo = Some(Step {
            contract: None,
            prov: idx,
            call,
            who: Who::Undo,
            line: format!("undo {}", line),
            typed: false,
        });
        match self.reply.as_mut() {
            Some(r) if r.mark == Mark::Done => r.undo = true,
            _ => self.reply = Some(Reply::undo_only()),
        }
    }

    /// The rows a call's answer carries, as the step left them (#196): taken as a read's are, and nothing is read
    /// again. False when the answer carries none.
    fn take_rows(&mut self, idx: usize, sc: &Value) -> bool {
        let Some(text) = sc.get("rows").filter(|r| r.is_object()).map(Value::to_string) else {
            return false;
        };
        let Some(rows) = model::rows(&text).filter(|_| text.len() <= mcp::RESOURCE_MAX) else {
            return false;
        };
        if let Some(st) = &rows.state {
            self.providers[idx].title = st.clone();
        }
        let mut rows = rows;
        key_new_rows(&mut rows.rows, self.cfg.keys.label(HintKey::New));
        key_settings_steps(&mut rows.rows, self.cfg.keys.label(HintKey::Open));
        key_removals(&mut rows.rows, self.cfg.keys.label(HintKey::Delete));
        self.providers[idx].rows = rows;
        self.providers[idx].dirty = false;
        self.providers[idx].last_read = Some(Instant::now());
        self.hold_rows(idx);
        // a list of the provider's own on screen (the wallpapers) is read again: the answer is the section's rows
        self.refresh_panes(idx);
        true
    }

    /// Home keeps its reading measure; wider views can use more of the grid.
    pub fn col_w(&self) -> u16 {
        crate::ui::frame_width(self.size.0, self)
    }

    /// What stands on pick `n`, by its row's id where it has one: it keeps it wherever the row moves.
    pub fn pick_key(&self, n: usize) -> Option<String> {
        let it = self.picks().get(n).cloned()?;
        Some(match (self.row_ref(&it), &it) {
            (Some(r), _) => r.id.clone(),
            // what a later answer adds to a row, its count or its icon, makes it no other row
            (_, Item::More(kind, _)) => format!("more {kind:?}"),
            (_, Item::Apps(line)) if line.action.is_some() => format!("{:?}", line.action),
            _ => format!("{it:?}"),
        })
    }

    /// A click lights row `n`: a choice, as a key's is, so the light kept from a preview lets go (#153).
    pub fn light(&mut self, n: usize) {
        self.in_list = true;
        self.sel = n;
        self.keep_lit = None;
        self.list_keys = true;
        self.chip_focus = None; // a control that had the keys lets them go
    }

    /// A click or a tap on row `n` (the click rule, the dialog design notes): a menu's row acts at once; an object's row
    /// is lit by the first and acts on a second within DOUBLE_CLICK, as a file does on every desktop. One guard for
    /// both, never for keys: a click close behind another acts only on the same row of the same page, and only once,
    /// so one that lands on a page or a question the first opened is a light (v0.129.3).
    pub fn clicked(&mut self, n: usize, now: Instant) {
        self.row_click(n, now, false);
    }

    pub(crate) fn row_click(&mut self, n: usize, now: Instant, check: bool) {
        // a value being asked for: the rows behind it take no click, as behind a form of files; the prompt keeps the keys
        if self.prompt_form() {
            return;
        }
        if self.long_press {
            // a finger's long press: the row lit and its actions open; it never runs
            self.light(n);
            self.last_click = None;
            return self.actions_key();
        }
        let row = self.pick_key(n); // the row, not its place: a list may move between the two clicks
        let page = self.click_page();
        let previous = self.last_click.as_ref().filter(|c| now.saturating_duration_since(c.at) < DOUBLE_CLICK);
        let file_anchor = if self.files_pane_view().is_some() && !self.files_page_open() {
            let selected = self.in_list.then_some(self.sel);
            // The deadline ends the second click's action. Only the redraw tick folds
            // the old name, so a new first click can still land on the same layout.
            Some(self.file_anchor(selected).cloned().unwrap_or_else(|| FileAnchor {
                lit: selected,
                id: selected.and_then(|n| self.pick_key(n)),
                wrap: true,
                checks: self.files_checks_any(),
            }))
        } else {
            None
        };
        let (act, acted) = match previous {
            Some(c) if c.page != page => (false, true),  // on what the first opened: a light, and none acts till the burst ends
            Some(c) if c.check => (false, false),        // the name takes its own first click
            Some(c) if c.row == row => (!c.acted, true), // the second on one row: it acts, once
            Some(_) => (false, false),                   // another row of the page: lit; a second on it acts
            None => {
                let menu = !self.object_pick(n);
                (menu, menu)
            }
        };
        // a bounce onto a question lights nothing: Enter must not find its verb lit (v0.129.3)
        let bounce = acted && !act && matches!(self.mode, Mode::Confirm(_));
        if !bounce {
            self.light(n);
        }
        if act && !check {
            self.enter();
        }
        self.last_click = Some(LastClick {
            row,
            page,
            at: now,
            acted,
            check,
            file_anchor,
        });
    }

    /// Keep the layout from before a pointer selection, including a first click from the prompt.
    /// The row identities must still match. A keyboard selection takes effect immediately.
    fn file_anchor(&self, selected: Option<usize>) -> Option<&FileAnchor> {
        let click = self.last_click.as_ref()?;
        let anchor = click.file_anchor.as_ref()?;
        (click.page == self.click_page() && click.row == selected.and_then(|n| self.pick_key(n)) && anchor.id == anchor.lit.and_then(|n| self.pick_key(n)))
            .then_some(anchor)
    }

    pub(crate) fn file_layout(&self, selected: Option<usize>) -> (Option<usize>, bool) {
        self.file_anchor(selected).map_or((selected, true), |a| (a.lit, a.wrap))
    }

    /// Toggling the first or last check changes the terminal's margin by two cells.
    /// Keep the margin that drew the first hit until its double-click interval ends.
    pub fn file_check_margin(&self) -> bool {
        self.file_anchor(self.in_list.then_some(self.sel))
            .map_or_else(|| self.files_checks_any(), |a| a.checks)
    }

    pub(crate) fn other_row_click(&mut self, n: usize, now: Instant) {
        self.clicked(n, now);
        if let Some(anchor) = self.last_click.as_mut().and_then(|c| c.file_anchor.as_mut()) {
            anchor.wrap = false;
        }
    }

    /// The page a click falls on, as the guard tells two apart: the view, the page of apps and of files, a question.
    pub(crate) fn click_page(&self) -> ClickPage {
        (
            self.view.clone(),
            self.apps.page.clone(),
            self.files.page.clone(),
            std::mem::discriminant(&self.mode),
        )
    }

    /// Ctrl+Up and Ctrl+Down move a group by its heading or an app within its group.
    pub(crate) fn apps_move_category(&mut self, side: Side) -> bool {
        use crate::apps::{Action, Page};
        if self.view != View::Apps || self.mode != Mode::Normal || !self.in_list || !matches!(side, Side::Above | Side::Below) {
            return false;
        }
        let lit = match self.picks().get(self.sel) {
            Some(Item::Apps(l)) => l.action.clone(),
            _ => None,
        };
        let name = match (&self.apps.page, &lit) {
            (Page::List, Some(Action::Launch(id))) if self.input.is_empty() => {
                self.apps_activate(Action::MoveApp(id.clone(), side == Side::Above));
                if let Some(at) = self.picks().iter().position(|it| matches!(it, Item::Apps(l) if l.action == lit)) {
                    self.sel = at;
                }
                return true;
            }
            (Page::List, Some(Action::SetFilter(Some(group)))) if self.apps.filter.is_none() && self.input.is_empty() => Some(group.clone()),
            (Page::Categories, Some(Action::Category(c))) => Some(c.clone()),
            _ => None,
        };
        let Some(name) = name else { return false };
        self.reply = None;
        // the list shows the categories that hold an app: the lit one goes past the one shown next to it, never past an
        // empty one no one sees
        let shown: Vec<String> = self.apps.lines(60, "", None).iter().filter_map(|l| l.group.clone()).collect();
        let next = shown.iter().position(|c| *c == name).and_then(|at| {
            if side == Side::Above {
                at.checked_sub(1).and_then(|k| shown.get(k))
            } else {
                shown.get(at + 1)
            }
        });
        match (&self.apps.page, next) {
            (Page::List, Some(other)) => self.apps_activate(Action::PlaceCategory(name, other.clone())),
            (Page::List, None) => self.refuse(&if side == Side::Above {
                spark_theme::lang::tr("that category is first already")
            } else {
                spark_theme::lang::tr("that category is last already")
            }),
            _ => self.apps_activate(Action::MoveCategory(name, side == Side::Above)),
        }
        if let Some(at) = self.picks().iter().position(|it| matches!(it, Item::Apps(l) if l.action == lit)) {
            self.sel = at;
        }
        true
    }

    /// A category's name dragged onto another's over the list of apps: it takes that place (v0.169).
    pub fn apps_place_category(&mut self, from: &str, onto: &str) {
        if self.view != View::Apps || self.apps.page != crate::apps::Page::List || self.mode != Mode::Normal {
            return;
        }
        let named = |label: &str| self.apps.prefs.categories.iter().find(|c| c.to_lowercase() == label).cloned();
        if let (Some(a), Some(b)) = (named(from), named(onto)) {
            self.reply = None;
            self.apps_activate(crate::apps::Action::PlaceCategory(a, b));
        }
    }

    /// Whether a press on a category's name reorders when dragged, rather than scrolling the list.
    pub fn apps_reorders(&self) -> bool {
        self.view == View::Apps && self.apps.page == crate::apps::Page::List && self.apps.filter.is_none() && self.mode == Mode::Normal
    }

    /// A click filters by the saved key. Clicking the same heading again shows all apps.
    pub fn apps_heading(&mut self, label: &str) {
        if self.view == View::Dest(WORKSPACE_DEST) {
            return self.workspace_heading(label);
        }
        if self.view != View::Apps || self.apps.page != crate::apps::Page::List || self.mode != Mode::Normal {
            return;
        }
        let Some(c) = self.apps.prefs.categories.iter().find(|c| c.to_lowercase() == label).cloned() else {
            return;
        };
        let next = if self.apps.filter.as_deref() == Some(c.as_str()) { None } else { Some(c) };
        self.reply = None;
        self.apps_activate(crate::apps::Action::SetFilter(next));
    }

    /// Whether pick `n` is an object, selected before it is acted on: the row says so (its provider's `object`; an
    /// app's line). An app, a file, a folder, a note, a window, a layout, a program, a package, a clipboard entry, a
    /// reminder are objects; a place, a setting, a choice, an action is a menu's row.
    pub fn object_pick(&self, n: usize) -> bool {
        self.picks().get(n).is_some_and(|it| self.object(it))
    }

    fn object(&self, it: &Item) -> bool {
        match it {
            Item::Apps(line) => line.object,
            _ => self.row_ref(it).is_some_and(|r| r.object),
        }
    }

    /// Whether a row ends in the chevron, in the window and in the grid: Enter goes to a page, and the row is a menu's.
    /// An object has none, whatever it opens: it is selected first.
    pub fn opens_page(&self, it: &Item) -> bool {
        // ".." goes back up a folder, not down to a page: no chevron
        !self.object(it) && self.enter_opens(it) && !self.row_ref(it).is_some_and(crate::files::is_up)
    }

    /// Whether a step of a row goes to a page: the view, a list to choose from, the folders to pick from.
    pub fn step_opens(call: &Call) -> bool {
        call.children.is_some() || call.pick.is_some() || call.name.ends_with("_preview")
    }

    /// Whether Enter on this row goes to a page: a place, a list, a page to read, the row's steps, the files to pick
    /// from. It says what `enter_now` does, branch by branch; a row that acts where it stands goes nowhere.
    pub fn enter_opens(&self, it: &Item) -> bool {
        if !self.pickable_item(it) {
            return false;
        }
        if let Some(row) = self.row_ref(it) {
            if row.switch.is_some() || row.quiet || row.back {
                return false;
            }
            // a value row found by words stays lit (enter_now), its names opened only from the list
            let names = row.step.as_ref().is_some_and(model::Step::names) && self.input.trim().is_empty();
            if names || row.children.is_some() {
                return true;
            }
            let own = matches!(it, Item::Row(..)); // a section's own list: about is a page of the dialog's
            let found = matches!(it, Item::Hit(_)); // a row a search found runs its step or shows its steps, no more
            return match &row.tool {
                _ if row.pick.is_some() && !found => true,
                Some(c) => c.pick.is_some() || (own && c.name == "about_open"),
                None => !row.more.is_empty() || (row.page.is_some() && !found),
            };
        }
        match it {
            Item::Setting(i) if self.setting_alone(*i).is_some() => false,
            Item::Dest(_) | Item::Setting(_) | Item::Below(_) | Item::OpenModels | Item::More(..) | Item::HelpGo(..) | Item::HelpPart(_) => true,
            Item::Key(_, _, go) => go.is_some(),
            Item::StepOf(k) => self.step_call(*k).is_some_and(|c| Self::step_opens(&c)),
            Item::Apps(l) => l.action.as_ref().is_some_and(crate::apps::Action::opens_page),
            Item::Files(l) => l.action.as_ref().is_some_and(crate::files::Action::opens_page),
            _ => false,
        }
    }

    /// The selected object's line for the status row (the dialog design notes): what the narrow columns cut, while
    /// nothing is said there. An app: its name, what it is, its category, its launch choice. A file or a row: its
    /// name and its wide columns.
    pub fn selected_line(&self) -> Option<String> {
        if crate::appearance::device(&self.view) {
            return Some(spark_theme::lang::tr("applies to everyone. desktop themes stay unchanged."));
        }
        // checks standing: their count and size, in place of the lit row's line (the dialog design notes)
        if let Some(line) = self.files_checked_line() {
            return Some(line);
        }
        if !self.in_list || self.mode != Mode::Normal {
            return None;
        }
        let it = self.picks().get(self.sel)?.clone();
        match &it {
            Item::Apps(line) => {
                let Some(crate::apps::Action::Launch(id)) = &line.action else { return None };
                let a = self.apps.entry(id)?;
                let about = if a.description.is_empty() { &a.generic_name } else { &a.description };
                let mut parts = vec![a.name.to_lowercase()];
                if !about.is_empty() {
                    parts.push(about.trim_end_matches('.').to_lowercase());
                }
                parts.push(crate::apps::category_name(&self.apps.category_of(a)));
                // the launch choice only where it is one: the default says nothing
                let mode = self.apps.preference(id).mode().to_string();
                if mode != "default" {
                    parts.push(crate::apps::launch_name(&mode).to_string());
                }
                Some(parts.join(crate::ui::SEP))
            }
            Item::Folder(_) | Item::Row(..) | Item::Hit(_) if self.object_pick(self.sel) => {
                let r = self.row_ref(&it).filter(|r| r.map.is_none())?; // the map says its screens itself
                                                                        // a window on workspaces: its row says it, its heading the rest (group five)
                if r.tool.as_ref().is_some_and(|t| t.name == "window_focus") {
                    return None;
                }
                if let Some(line) = &r.line {
                    return Some(line.clone());
                }
                let cols = r.wide.as_ref().unwrap_or(&r.columns);
                let mut parts = vec![r.text.clone()];
                if r.id.starts_with("files:") {
                    // a file: name, kind, size, the date with its time, then the place: the row's own folder where it
                    // carries one (a recent file, a file found), else the folder on screen (the dialog design notes)
                    let before_place = if r.wide.is_some() { 3 } else { 2 };
                    parts.extend(cols.iter().take(before_place).filter(|c| !c.is_empty()).cloned());
                    parts.extend(self.files_place(&it, r));
                } else {
                    parts.extend(cols.iter().filter(|c| !c.is_empty()).cloned());
                }
                Some(parts.join(crate::ui::SEP))
            }
            // help's row: what you do and its key, whole, where the row cut the words (the dialog design notes, v0.127)
            Item::Key(words, key, _) | Item::HelpGo(_, words, key) if key.is_empty() => Some(words.clone()),
            Item::Key(words, key, _) | Item::HelpGo(_, words, key) => Some(format!("{}{}{}", words, crate::ui::SEP, key)),
            // a menu's row with a wide column (power: what the step does): the row stays one word, its line
            // here while it is lit (the dialog design notes, v0.127); a row that says its own line says it (tools, v0.129)
            Item::Row(..) | Item::Folder(_) | Item::Hit(_) => {
                let r = self.row_ref(&it)?;
                if let Some(line) = &r.line {
                    return Some(line.clone());
                }
                let wide = r.wide.as_ref()?;
                let mut parts = vec![r.text.clone()];
                parts.extend(wide.iter().filter(|c| !c.is_empty()).cloned());
                Some(parts.join(crate::ui::SEP))
            }
            _ => None,
        }
    }

    /// The undo at hand runs now (the status row's Undo): a provider's step, or Apps' preferences as they were.
    /// Ctrl+Z (#a4-trash-undo): the undo at hand, where one is; with none it does nothing, as the key bar shows none.
    /// A card open (a confirm, a question, a pick, an attach) holds the key: nothing runs under it.
    fn undo_key(&mut self) {
        if !self.undo_free() {
            self.key_held();
        } else if self.undo_held() {
            self.undo_now();
        }
    }

    /// Whether Ctrl+Z may act now: in the normal mode, with no pick and no attach open.
    fn undo_free(&self) -> bool {
        matches!(self.mode, Mode::Normal) && self.picking.is_none() && self.attaching.is_none()
    }

    /// Whether an undo is at hand: a step's, a batch's or an app's.
    pub fn undo_held(&self) -> bool {
        self.undo.is_some() || self.apps.undo.is_some() || !self.files.undo_more.is_empty()
    }

    pub fn undo_now(&mut self) {
        self.reply = None;
        if self.files_undo_batch() {
            return;
        }
        if let Some(u) = self.undo.take() {
            self.undo_own = true;
            self.run(u);
            self.undo_own = false;
        } else if self.apps.undo.is_some() {
            self.apps_undo();
        }
    }

    /// A helper's answer: the plan, the model list, the model set, the words heard, the voice's state,
    /// where the model runs.
    pub fn helper(&mut self, h: Helper, out: Result<String, String>) {
        if let Helper::Apps(serial) = h {
            let value = out
                .and_then(|text| serde_json::from_str::<Value>(&text).map_err(|_| spark_theme::lang::tr("Invalid native Apps response")))
                .unwrap_or_else(|error| json!({"error":error}));
            let launching = self.apps.pending.as_ref().is_some_and(|(s, op)| *s == serial && op == "launch");
            let opened = launching && value["confirmed"].as_bool() == Some(true);
            match self.apps.receive(serial, value) {
                Ok(Some(message)) => {
                    self.reply(Mark::Done, &message);
                    // The launched app has focus. Let it be seen and used, while
                    // home keeps its workflow and returns on the next Super+Space.
                    if opened && !self.window_focused {
                        self.stow = true;
                    } else if launching {
                        // a slow app, or one whose window has another name: its window takes the focus when it maps. A
                        // confirmed one with home still focused too: sway's focus loss may come after the answer (the
                        // owner, v0.221: Enter left home on screen); a person back in home sees no focus loss, so stays
                        self.launch_wait = Some(Instant::now() + LAUNCH_WAIT);
                    }
                }
                Err(error) => self.refuse(&error),
                Ok(None) => {}
            }
            if self.view == View::Apps && !self.in_list {
                self.follow_words();
            }
            return;
        }
        match h {
            Helper::Apps(_) => unreachable!(),
            Helper::Chat(serial) | Helper::Fill(serial) if serial != self.want_serial => {} // an older request's reply
            Helper::Chat(_) => self.answered(out),
            Helper::Fill(_) => self.filled(out),
            Helper::Rank(0) => {} // the warm-up: the rows' vectors are made, nothing to show
            Helper::Rank(serial) => self.ranked(serial, out),
            Helper::Want(serial) if serial != self.want_serial => {} // an older request's reply: the newer one still thinks (the review's I)
            Helper::Want(_) => match out {
                Ok(t) => self.plan(&t),
                Err(e) => {
                    self.wait = None;
                    match serde_json::from_str::<Value>(&e) {
                        Ok(_) => self.plan(&e),
                        Err(_) => {
                            self.give_back();
                            self.refuse(&plain_words(e.lines().next(), &spark_theme::lang::tr("spark did not answer")))
                        }
                    }
                }
            },
            Helper::Models => {
                if let Ok(t) = out {
                    // every model spark knows: in use, installed, or not downloaded (shown, not offered)
                    self.models = t
                        .lines()
                        .filter_map(|l| {
                            let f: Vec<&str> = l.split('\t').collect();
                            let name = scrub(f.first()?);
                            let state = scrub(f.last()?);
                            (!name.is_empty()).then_some((
                                name,
                                if state == "serving" || state == "downloaded" {
                                    state
                                } else {
                                    "-".to_string()
                                },
                            ))
                        })
                        .collect();
                    // its size in gb, the memory it takes and its score (name, source, gb, ram, license, tested, score, state)
                    self.model_info = t
                        .lines()
                        .filter_map(|l| {
                            let f: Vec<&str> = l.split('\t').collect();
                            (f.len() >= 8).then(|| (scrub(f[0]), [scrub(f[2]), scrub(f[3]), scrub(f[6].split_whitespace().next().unwrap_or("-"))]))
                        })
                        .collect();
                    self.model_name = self.models.iter().find(|(_, s)| s == "serving").map(|(n, _)| n.clone());
                }
            }
            Helper::ModelSet => {
                self.wait = None;
                match out {
                    Ok(_) => {
                        self.reply(Mark::Done, &spark_theme::lang::tr("model changed"));
                        self.jobs.push(Job::Run(
                            Helper::Models,
                            vec![self.cfg.spark.clone(), "model".into(), "list".into(), "--porcelain".into()],
                        ));
                    }
                    Err(e) => self.refuse(&plain_words(e.lines().last(), &spark_theme::lang::tr("the model stays"))),
                }
            }
            Helper::Listen => {
                if self.mode == Mode::Listening {
                    self.mode = Mode::Normal;
                }
                let cancelled = std::mem::take(&mut self.listen_cancelled);
                match out {
                    Ok(t) if !cancelled => {
                        // what was heard goes into the draft at the cursor, to read and change; Enter sends
                        let heard = scrub(t.trim()).replace('\n', " ");
                        if !heard.is_empty() {
                            let before: String = self.input.chars().take(self.cursor).collect();
                            let pad = if before.is_empty() || before.ends_with(char::is_whitespace) {
                                ""
                            } else {
                                " "
                            };
                            self.insert(&format!("{}{}", pad, heard));
                        }
                    }
                    Ok(_) => {}
                    Err(_) if cancelled => {}
                    Err(e) => self.refuse(&plain_words(e.lines().next(), &spark_theme::lang::tr("nothing heard"))),
                }
            }
            Helper::Voice => {
                if let Ok(t) = out {
                    self.voice_on = t
                        .lines()
                        .next()
                        .map(|l| !l.split_whitespace().nth(1).unwrap_or("off").starts_with("off"))
                        .unwrap_or(false);
                }
            }
            Helper::Dock => match out {
                // up, unless it went meanwhile (a secret, a close): then it goes again
                Ok(_) if self.dock == Dock::Asked => self.dock = Dock::Up,
                Ok(_) => {
                    // gone meanwhile: its undock may have run before the keyboard came, so it goes once more
                    if self.dock == Dock::Off {
                        self.dock = Dock::Up;
                        self.undock();
                    }
                }
                // too little room, or no keyboard: the keypad, as before, and no docked keyboard asked for again
                Err(_) => {
                    let asked = self.dock == Dock::Asked;
                    self.dock = Dock::Refused;
                    if asked && self.typing_line() {
                        self.keypad.layer = crate::keypad::Layer::Lower;
                        self.keypad.shown = true;
                        self.keypad_for = Some(self.pad_key());
                    }
                }
            },
            Helper::Undock => self.undock_owed = false,
            Helper::Minimize => {
                // done: the window is on the pad, and the dialog as it was; refused: its one line, past the verb's name
                if let Err(e) = out {
                    let first = e.lines().map(str::trim).find(|l| !l.is_empty()).unwrap_or("");
                    let said = first.strip_prefix("spark-shell ").and_then(|l| l.split_once(": ")).map_or(first, |(_, r)| r);
                    if said.is_empty() || said.contains("(os error") {
                        self.refuse(&spark_theme::lang::tr("the window stays: spark-shell did not run"));
                    } else {
                        self.refuse(&scrub(said));
                    }
                }
            }
            Helper::Client => {
                // "spark client -- of http://HOST:PORT, ..." when the model runs on another machine
                if let Ok(t) = out {
                    let first = t.lines().next().unwrap_or("");
                    self.server = first
                        .split_once(" of ")
                        .map(|(_, r)| scrub(r.split(|c: char| c == ',' || c.is_whitespace()).next().unwrap_or("")))
                        .filter(|u| u.starts_with("http"));
                }
            }
        }
    }

    // ---- what the window says

    /// The header's title: the view's name, in lower case as the home's.
    /// The name of a provider's page a level below its section (spark-shell://bar/rows/pad), as its rows say it; none
    /// for a section, a list of values, a setting's own page and a folder of files.
    pub fn subpage_title(&self) -> Option<String> {
        let View::Folder(p, uri) = &self.view else { return None };
        let label = &self.providers.get(*p)?.label;
        // a settings page's own, as the drawings of the bar's minimized windows have it; files and home's places keep theirs
        if !SETTINGS.iter().any(|s| s.0 == label.as_str()) || self.files_root(*p).is_some() {
            return None;
        }
        uri.strip_prefix(&format!("spark-shell://{label}/rows/")).filter(|rest| !rest.is_empty())?;
        if self.own_setting().is_some() {
            return None;
        }
        let title = self
            .folder
            .as_ref()
            .map(|(_, _, rows)| rows.title.trim().to_string())
            .filter(|t| !t.is_empty())?;
        // a network drive's page is titled by its own name, the person's word: never translated ("media"); model.rs
        // keeps it as the provider said it
        if uri.starts_with("spark-shell://storage/rows/drive/") {
            return Some(title);
        }
        Some(spark_theme::lang::tr(&title))
    }

    pub fn title(&self) -> String {
        if let Some(t) = &self.cfg.title {
            return scrub(t);
        }
        let title: String = match &self.view {
            View::Apps => "apps".into(),
            View::Home => "home".into(),
            View::Help => "help".into(),
            View::HelpPart(k) => k.clone(),
            View::Readme => "README".into(),
            View::Conversation => "conversation".into(),
            View::Dest(d) => DESTS[*d].name.to_lowercase(),
            View::Folder(..) if self.notes_here().is_some() => "notes".into(),
            View::Section(p) | View::Folder(p, _) | View::Steps(p) if matches!(self.providers[*p].label.as_str(), "window" | "layout") => "workspaces".into(),
            // a merged page and the pages under it say the page's name, not a heading of it: "printing / Front desk",
            // "network / ip address" (groups three and four, the UI/UX manager, 2026-12-25)
            View::Section(p) | View::Folder(p, _) | View::Steps(p) if self.merged(*p) => crate::settings_tree::page_name(&self.providers[*p].label).to_string(),
            View::Section(p) | View::Folder(p, _) | View::Steps(p) => section_name(&self.providers[*p].label).to_lowercase(),
            View::About => "about".into(),
            View::Models => "model".into(),
            View::Talk => "talk".into(),
            View::Connections => "spark".into(),
            View::Preview => "view".into(),
            View::Found(k, _) => k.name().into(),
        };
        // a settings page's name is said as its row says it, under its context: "printing" is a page, not a printer's
        // state (pt_BR impressao, not imprimindo)
        if SETTINGS.iter().any(|(_, n, _)| *n == title) {
            return spark_theme::lang::trc("setting", &title);
        }
        spark_theme::lang::tr(&title)
    }

    /// The window's title where the window wears the band: the dialog's name, then the place and what it holds
    /// now, as the dialog's own band says them. It is written to the terminal as it is, and a place's words come
    /// from its provider (a folder's path, a file's name), so the whole is scrubbed and cut.
    pub fn window_title(&self) -> String {
        // the layout in pixels says where you are under the line: the band names the place alone
        if self.pixels {
            return crate::scrub::cut(&scrub(&self.title()), WINDOW_TITLE_MAX);
        }
        let (name, place) = match (&self.cfg.title, &self.view) {
            (Some(t), _) => (t.clone(), String::new()),
            (None, View::Home) => (spark_theme::lang::tr("home"), String::new()),
            (None, _) => (spark_theme::lang::tr("home"), self.title()),
        };
        let crumb: Vec<String> = [place, self.subtitle()].into_iter().filter(|s| !s.trim().is_empty()).collect();
        let whole = if crumb.is_empty() {
            name
        } else {
            format!("{}  {}", name, crumb.join(crate::ui::SEP))
        };
        crate::scrub::cut(&scrub(&whole), WINDOW_TITLE_MAX)
    }

    pub fn subtitle(&self) -> String {
        // the question's page says its verb in the header: `power . shutdown`
        if let Mode::Confirm(s) = &self.mode {
            // a remove whose answers say what becomes of the home folder is a remove in the path
            if s.call.name == "accounts_remove" {
                return spark_theme::lang::tr("remove");
            }
            return self.question(s).verb;
        }
        match &self.view {
            View::Apps => {
                // the header says which page of apps this is (the dialog design notes, v0.124.4)
                use crate::apps::{Form, Page};
                match &self.apps.page {
                    // the list of every app says nothing after the name (the dialog design notes, v0.127); a category filter says which
                    Page::List => self.apps.filter.as_deref().map(crate::apps::category_name).unwrap_or_default(),
                    Page::Hidden => "hidden".into(),
                    Page::Details(id) | Page::Technical(id) | Page::CategoryPicker(id) | Page::LaunchPicker(id) => {
                        self.apps.entry(id).map(|a| a.name.to_lowercase()).unwrap_or_default()
                    }
                    Page::Categories => "categories".into(),
                    Page::Category(c) => crate::apps::category_name(c),
                    Page::Mappings => "mappings".into(),
                    Page::Mapping(s) => s.clone(), // the desktop's own word, as it is spelled
                    Page::Form(Form::AddCategory) => spark_theme::lang::tr("new category"),
                    Page::Form(Form::RenameApp(_)) => spark_theme::lang::tr("rename app"),
                    Page::Form(Form::RenameCategory(_)) => spark_theme::lang::tr("rename category"),
                    Page::Form(Form::AddMapping) => spark_theme::lang::tr("add mapping"),
                }
            }
            View::Dest(d) if *d == WORKSPACE_DEST => {
                // a form says what it is for, a heading shown alone says which, else what the place holds now
                if let Mode::Ask { step, .. } = &self.mode {
                    match step.call.name.as_str() {
                        "layout_save" => return spark_theme::lang::tr("save layout"),
                        "layout_rename" => return spark_theme::lang::tr("rename layout"),
                        _ => {}
                    }
                }
                self.workspace_filter_words().unwrap_or_else(|| {
                    self.providers
                        .iter()
                        .find(|p| p.label == "window" && p.dead.is_none())
                        .map(|p| p.title.clone())
                        .unwrap_or_else(|| "no desktop".into())
                })
            }
            // a merged page opened by a section not its own says what settings says of it: network is the wired
            // connection, never the firewall's state that opens it (a Debian install in Portuguese, 2026-12-25: "waiting for
            // authorization" here, "connected" in settings)
            View::Section(p) => match App::setting_of(&self.providers[*p].label) {
                Some(i)
                    if SETTINGS[i].0 != self.providers[*p].label
                        && crate::settings_tree::held(SETTINGS[i].0).and_then(|h| h.first()) == Some(&self.providers[*p].label.as_str()) =>
                {
                    // its state alone: the page's line ("wired, vpn, firewall") stands under the large title at full
                    // screen, never at the path's end in a window, where no page shows it (the designer, 2026-12-25)
                    let words = crate::ui::setting_words(self, SETTINGS[i].0, SETTINGS[i].2);
                    if words == spark_theme::lang::tr(SETTINGS[i].2) {
                        String::new()
                    } else {
                        words
                    }
                }
                _ => self.providers[*p].title.clone(),
            },
            View::Folder(..) => {
                use crate::files::Page;
                match &self.files.page {
                    // the panel names its file itself: the path line stays the folder's (line 114)
                    Page::Actions(a) if self.files_page_open() && !self.files_panel() => a.title.clone(),
                    Page::Conflict(c) if self.files_page_open() => {
                        spark_theme::lang::trf("%s already exists", c.current().map(|t| t.name.as_str()).unwrap_or_default())
                    }
                    Page::Form(f) if self.files_page_open() => f.words.clone(),
                    _ => self.folder.as_ref().map(|(_, _, r)| r.title.clone()).unwrap_or_default(),
                }
            }
            View::Steps(_) => self.steps_row.as_ref().map(|r| r.text.clone()).unwrap_or_default(),
            View::Preview => self.preview.as_ref().map(|pv| pv.place.clone()).unwrap_or_default(),
            View::Found(_, words) => words.clone(),
            _ => String::new(),
        }
    }

    /// A function key no action holds, named by a row of the place shown (v0.182: power's F11 restart and F12 shut down,
    /// as on the login card): that row is lit and Enter goes to it, so a step that asks first asks. False when no row
    /// names it, or a question or a value is waiting.
    pub fn function_key(&mut self, label: &str) -> bool {
        if !matches!(self.mode, Mode::Normal) || self.picker.is_some() {
            return false;
        }
        let picks = self.picks();
        let Some(n) = picks.iter().position(|it| self.row_ref(it).is_some_and(|r| r.key.as_deref() == Some(label))) else {
            return false;
        };
        self.in_list = true;
        self.sel = n;
        self.enter();
        true
    }

    /// The row under the prompt: what a key does now, a key named as a chip and nothing else as one.
    /// A visible key chip follows the same action as that key on the keyboard.
    pub fn hint_key(&mut self, key: HintKey) {
        if let Some(click) = &mut self.last_click {
            click.file_anchor = None;
        }
        if (self.panel.is_some() && self.panel_key(key)) || self.files_panel_key(key) {
            return;
        }
        if self.row_key_typed(key) {
            return;
        }
        match key {
            // a control holds the keys over a list with details beside it: the list behind it stands still
            HintKey::Up | HintKey::Down | HintKey::PageUp | HintKey::PageDown | HintKey::Start | HintKey::End if self.in_list && self.chip_focus.is_some() => {}
            // a change on trial: its card goes first
            HintKey::Enter if self.trial_keys() => self.trial_end(true),
            HintKey::Enter => self.enter(),
            HintKey::Ask => self.ask(),
            HintKey::Conversation => {
                if !matches!(self.mode, Mode::Normal) {
                    self.key_held();
                } else {
                    self.conversation();
                }
            }
            HintKey::PreviousControl => self.tab(true),
            HintKey::Start => self.line_start(),
            HintKey::End => self.line_end(),
            HintKey::PageUp => self.page(-1),
            HintKey::PageDown => self.page(1),
            HintKey::Backspace => self.backspace(),
            HintKey::Delete if self.delete_removes() => {}
            HintKey::Delete => self.delete(),
            // the way out, with a signal's 130 for the caller
            HintKey::Quit => self.quit = Some(130),
            // a screen held by the pointer is let go where it was, then a change on trial put back
            HintKey::Escape if self.map_cancel() => {}
            HintKey::Escape if self.trial_keys() => self.trial_end(false),
            HintKey::Escape => self.escape(),
            HintKey::Newline => self.newline(),
            HintKey::Tab => self.tab(false),
            HintKey::Left => self.left(),
            HintKey::Right => self.right(),
            HintKey::Up => self.up(),
            HintKey::Down => self.down(),
            HintKey::Char(c) => self.typed(c),
            HintKey::Select => self.select_key(),
            HintKey::SelectAll | HintKey::DeselectAll => self.files_all_key(key),
            HintKey::Undo => self.undo_key(),
            HintKey::View => self.view_key(),
            HintKey::Pane => {
                if !self.key_held() {
                    self.files_pane_key();
                }
            }
            HintKey::Place(side) if self.apps_move_category(side) => {}
            HintKey::Place(side) if self.row_move(side) => {}
            HintKey::Place(side) => self.map_place(side),
            HintKey::Help => self.help_key(),
            HintKey::Sort(by) => self.files_sort(by),
            HintKey::Rename
            | HintKey::Open
            | HintKey::Copy
            | HintKey::Move
            | HintKey::New
            | HintKey::Trash
            | HintKey::Actions
            | HintKey::CopyPath
            | HintKey::Compress => self.row_key(key),
        }
    }

    /// The key row as it says itself at the keys' defaults: its words, and whether they name keys.
    pub fn hint(&self) -> Vec<(String, bool)> {
        self.hint_with(self.preview_pages).iter().map(key_row::Part::said).collect()
    }

    /// The key row, a preview's text taking `pages` at the size it is drawn now (ui.rs draws the
    /// content first, so the row offers the pages of this frame, not the last one's).
    pub fn hint_with(&self, pages: usize) -> Vec<key_row::Part> {
        let mut v = self.hint_keys(pages);
        // spark's page says its status first: a sentence among the keys is the path line's (line 101)
        if let Some(said) = self.spark_status().filter(|_| self.mode == Mode::Normal) {
            v.splice(0..0, [key_row::Part::Words(said), key_row::Part::Gap]);
        }
        // the undo at hand, while one is held, anywhere in Home (#a4-trash-undo); none, no chip
        if self.undo_held() && self.undo_free() && !v.is_empty() {
            v.push(key_row::Part::Gap);
            v.extend(key_row::pair("Undo", &[HintKey::Undo]));
        }
        // one rule for every row of keys (#166): what Esc does comes first, in the same place on every view,
        // then Enter's, then what only some rows have; a row that starts with a sentence keeps its order
        if self.mode == Mode::Normal && !self.preview_key() && v.get(1).is_some_and(|p| matches!(p, key_row::Part::Keys(_))) {
            if let Some(i) = v.iter().position(|p| *p == key_row::Part::Keys(vec![HintKey::Escape])).filter(|i| *i >= 3) {
                let pair: Vec<key_row::Part> = v.drain(i - 2..=i).skip(1).collect();
                v.insert(0, key_row::Part::Gap);
                for (n, p) in pair.into_iter().enumerate() {
                    v.insert(n, p);
                }
            }
        }
        v
    }

    /// The key row in its four places on every page (line 096). Files and notes too, since the actions panel holds
    /// their other keys (line 103); F2 to F8 still do what they did, unlisted.
    pub fn key_places(&self, pages: usize) -> Option<key_row::Places> {
        let picks = self.picks();
        let lit = self.in_list.then(|| picks.get(self.sel).cloned()).flatten();
        let row = lit.as_ref().and_then(|it| self.row_ref(it));
        let rows_page = self.mode == Mode::Normal && matches!(self.view, View::Section(_) | View::Folder(..) | View::Dest(_) | View::Found(..) | View::About);
        // what the lit row takes, read from its kind; a page of other things keeps what its builders said
        let kind = row.map(crate::row_kind::of);
        // the arrows change the lit row where it is an amount or a look (line 097); a pick and a switch have one key,
        // Enter, that opens the list or turns the switch; a muted setting takes no arrow: its change is dimmed with
        // its Enter (rule B 5)
        // a player's row changes its track by the arrows (the sound page's media); one that cannot skip has them dimmed
        let changes = !self.lit_muted() && row.is_some_and(|r| r.step.as_ref().is_some_and(|st| !st.names()) || r.skip.is_some());
        let takes = |slot: key_row::Slot| match slot {
            // files' select, dimmed on a row no check takes (#a4-space-hint)
            key_row::Slot::Third if self.files_pane_view().is_some() => self.files_lit_checkable(),
            key_row::Slot::Third if rows_page && self.in_list && row.is_some() => changes,
            key_row::Slot::Actions => self.actions_here(),
            key_row::Slot::Enter if self.view == View::Preview => !self.preview_enter_stays(),
            _ => true,
        };
        // Enter's word for a row that takes it, where the page's builders named none (line 099): a row that opens says
        // "open", the dialog's own (a page of settings, spark's model) too; a switch's turns it
        use crate::row_kind::RowKind;
        let opens = lit.as_ref().is_some_and(|it| self.enter_opens(it));
        // a pick's list: Enter chooses the lit value, whatever its step is called (the UI/UX manager, 2026-12-25)
        let in_values = matches!(&self.view, View::Folder(_, uri) if uri.starts_with(VALUES));
        let enter_answer = match lit {
            Some(Item::Question(true)) => Some(key_row::enter_said(&self.question_verb())),
            Some(Item::Question(false)) => Some(key_row::enter_said(&spark_theme::lang::tr("keep working"))),
            _ => None,
        };
        // a settings row that carries a page of one step: Enter says the step's word (its hint), a fact's none
        let alone = match &lit {
            Some(Item::Setting(i)) => self.setting_alone(*i).map(|(p, r)| &self.providers[p].rows.rows[r]),
            _ => None,
        };
        let enter = match row {
            _ if alone.is_some() && self.mode == Mode::Normal => alone.filter(|r| r.tool.is_some()).and_then(|r| self.enter_word(r)),
            // a question is a list of its answers: Enter says the lit one
            _ if matches!(self.mode, Mode::Confirm(_)) => match lit {
                Some(Item::Question(true)) => Some(key_row::enter_said(&self.question_verb())),
                Some(Item::Question(false)) => Some(key_row::enter_said(&spark_theme::lang::tr("keep working"))),
                _ => None,
            },
            _ if self.mode != Mode::Normal => None,
            // a muted setting: its Enter dimmed with its change (rule B 5)
            Some(r) if muted_setting(r) => None,
            Some(r) if in_values && r.tool.is_some() => Some(spark_theme::lang::trc("hint", "choose")),
            // wallpaper's screens: Enter views the picture (group five, the words file)
            Some(r) if wall_screen(r) => self.enter_word(r),
            Some(r) if rows_page || opens => match kind {
                Some(RowKind::Goes | RowKind::Does | RowKind::Text | RowKind::Switch) => self.enter_word(r),
                // a fact Enter acts on: the firewall's last state, which Enter reads
                Some(RowKind::Fact) if r.tool.is_some() => self.enter_word(r),
                _ if opens => Some(spark_theme::lang::trc("hint", "open")),
                _ => None,
            },
            None if opens => Some(spark_theme::lang::trc("hint", "open")),
            // a model of the model pick's list: Enter chooses it (the one in use, kept)
            None if matches!(lit, Some(Item::Model(_))) => Some(spark_theme::lang::trc("hint", "choose")),
            _ => None,
        };
        let mut places = key_row::Places::of(crate::ui::key_groups(self, pages), |k| self.cfg.keys.label(k).to_string(), takes, enter);
        // wallpaper's screens, lit or at rest as the page lands: Enter views the picture, in F3's word, which the key
        // row's own mapping makes "open" elsewhere (group five, the words file)
        if self.mode == Mode::Normal && picks.get(self.sel).and_then(|it| self.row_ref(it)).is_some_and(wall_screen) {
            places.enter.word = spark_theme::lang::trc("hint", "view");
        }
        // a look (a text size's samples) changes by the arrows alone: no bare Enter chip beside them (group six)
        if self.mode == Mode::Normal
            && places.enter.word.trim().is_empty()
            && row.is_some_and(|r| r.step.as_ref().is_some_and(|st| matches!(st.kind, model::StepKind::Look(_))))
        {
            places.enter.key.clear();
        }
        // Enter with no word is never shown: on a fact, or with nothing lit, the key row holds no Enter (the UI/UX
        // manager, 2026-12-25)
        if rows_page && self.files_pane_view().is_none() && places.enter.word.is_empty() && places.enter.actions.is_empty() {
            places.enter.key.clear();
        }
        // a question is a list of its answers: Up and Down move between them, no arrow changes one in place; and a
        // change the lit row does not take is not shown dimmed: a pick, a switch, a panel's action have no arrows
        // (the UI/UX manager, 2026-12-25)
        let arrows = places.third.actions.is_empty() || places.third.actions == [HintKey::Left, HintKey::Right];
        if matches!(self.mode, Mode::Confirm(_)) || (!places.third.live && arrows) {
            places.third.key.clear();
            places.third.word.clear();
        }
        // a question's Enter says its lit answer, whatever its builders named
        if let (Mode::Confirm(_), Some(word)) = (&self.mode, enter_answer) {
            places.enter.word = word;
        }
        if self.mode == Mode::Normal && self.chip_focus.is_none() && !self.staged_now() && self.panel.is_none() {
            let chip = |word: &str, action| key_row::Place {
                word: spark_theme::lang::trc("hint", word),
                key: self.cfg.keys.label(action).to_string(),
                actions: vec![action],
                live: true,
            };
            if crate::appearance::gallery(&self.view)
                || crate::appearance::device(&self.view)
                || matches!(self.view, View::Section(p) if self.providers[p].label=="theme" && self.providers[p].rows.rows.iter().any(|r| r.id=="theme:settings:device"))
            {
                if !places.actions.live {
                    places.actions.key.clear();
                }
                if !changes
                    && !self.cfg.keys.label(HintKey::View).is_empty()
                    && (crate::appearance::candidate(self).is_some() || (crate::appearance::device(&self.view) && self.lit_has_page()))
                    && !self.lit_row().is_some_and(|(_, r)| wall_screen(&r))
                {
                    places.third = chip("view", HintKey::View);
                } else if !changes && !places.third.live {
                    places.third.key.clear();
                }
            } else if self.view == View::Home && self.input.is_empty() && !changes && !picks.is_empty() {
                places.third = chip("move", HintKey::Down);
                if !places.actions.live {
                    if opens {
                        places.actions = chip("open", HintKey::Right);
                    } else {
                        places.actions.key.clear();
                    }
                }
            } else if !changes && self.lit_view_step().is_some() && !self.cfg.keys.label(HintKey::View).is_empty() {
                // a window's or a layout's page is its view step: F3, named here (group five)
                places.third = chip("view", HintKey::View);
            } else if !changes && !places.third.live && (places.third.actions.is_empty() || places.third.actions == [HintKey::Left, HintKey::Right]) {
                places.third.key.clear();
            }
        }
        if self.keys_in_panel() {
            places.more.clear();
            let mut show = |word: &str, actions: &[HintKey]| {
                if actions.iter().all(|a| !self.cfg.keys.label(*a).is_empty()) {
                    places.more.push(vec![
                        (format!("{} ", spark_theme::lang::trc("hint", word)), false, vec![]),
                        (self.cfg.keys.labels(actions), true, actions.to_vec()),
                    ]);
                }
            };
            if self.panel.is_none() && self.chip_focus.is_none() && !self.files_page_open() && self.picking.is_none() && self.attaching.is_none() {
                // The terminal keeps the folder summary as a row. It offers no file to open or select.
                if self.mode == Mode::Normal
                    && self.files_pane_view().is_some()
                    && picks.iter().all(|it| self.row_ref(it).is_some_and(crate::files::is_summary))
                {
                    if !self.in_list && !self.input.trim().is_empty() {
                        // Enter still submits the prompt when no file matches.
                        places.enter.actions = vec![HintKey::Enter];
                        places.enter.live = true;
                    } else {
                        places.enter.key.clear();
                    }
                    places.third.key.clear();
                }
                if self.notes_here().is_some() {
                    show("new note", &[HintKey::New]);
                    if self.lit_has_page() {
                        show("preview", &[HintKey::View]);
                    }
                }
                if self.view == View::Apps && self.apps.page == crate::apps::Page::List && self.input.is_empty() {
                    if let Some(Item::Apps(line)) = lit.as_ref() {
                        if !self.pixels && (line.heading && self.apps.filter.is_none() || matches!(line.action, Some(crate::apps::Action::Launch(_)))) {
                            show("move", &[HintKey::Place(Side::Above), HintKey::Place(Side::Below)]);
                        }
                    }
                }
            }
        }
        // help's reference rows open nothing: no dim Enter with no word (group six)
        if matches!(self.view, View::Help | View::HelpPart(_)) && !places.enter.live {
            places.enter.key.clear();
        }
        if self.view == View::Preview && self.preview.as_ref().is_some_and(|pv| pv.origin.is_some()) {
            if !places.actions.live {
                places.actions.key.clear();
            }
            if !places.enter.live {
                places.enter.key.clear();
            }
        }
        Some(places)
    }

    fn hint_keys(&self, pages: usize) -> Vec<key_row::Part> {
        // a panel over the page: its own keys (crate::panel)
        if let Some(v) = self.panel_hint() {
            return v;
        }
        // a step found by meaning waits in the box (#250): its keys, Run and Discard, as in every other list
        if self.view == View::Apps && self.mode == Mode::Normal && self.chip_focus.is_none() && !self.staged_now() {
            return self.apps_hint();
        }
        if self.mode == Mode::Normal && self.chip_focus.is_none() && self.picking.is_none() && self.attaching.is_none() {
            if let Some(h) = self.files_hint() {
                return h;
            }
        }
        let key = key_row::pair;
        let gap = || key_row::Part::Gap;
        let esc = |w: &str| [vec![gap()], key(w, &[HintKey::Escape])].concat();
        match &self.mode {
            // the question's page: Esc keeps; Enter has no chip, it acts on the lit row
            Mode::Confirm(_) => return key("keep", &[HintKey::Escape]),
            Mode::Ask { step, .. } => {
                // a form says what to type in the prompt's placeholder, and Enter does it, by the step's own word: a
                // name is saved, a color used, a network connected (the dialog design notes; every step that asks, v0.172)
                let mut v = key("Cancel", &[HintKey::Escape]);
                v.push(gap());
                v.extend(key(ask_verb(&step.call.name), &[HintKey::Enter]));
                if self.picker.is_some() {
                    v.push(gap());
                    v.extend(key("Change", &[HintKey::Left, HintKey::Right]));
                }
                return v;
            }
            Mode::Pair { message, kind, .. } => {
                let suffix = if kind == "display" {
                    spark_theme::lang::tr("waiting for the device")
                } else if kind == "confirm" {
                    spark_theme::lang::tr("type yes or no")
                } else {
                    spark_theme::lang::tr("code hidden")
                };
                let mut v = vec![key_row::Part::Words(format!("{} ({})", message, suffix))];
                v.extend(esc("Cancel"));
                return v;
            }
            Mode::Elicit { prov, message, fields, at, .. } => {
                let m = if message.is_empty() {
                    fields[*at].1.clone()
                } else {
                    format!("{}: {}", message, fields[*at].1)
                };
                let mut v = vec![key_row::Part::Words(format!("{} asks: {}", self.providers[*prov].label, m))];
                v.extend(esc("Decline"));
                return v;
            }
            Mode::Listening => {
                let mut v = vec![key_row::Part::Words(spark_theme::lang::tr("Listening, a pause ends it").to_string())];
                v.extend(esc("Cancel"));
                return v;
            }
            Mode::Apply(_) => {
                let mut v = key("Apply", &[HintKey::Enter]);
                v.extend(esc("Keep"));
                return v;
            }
            Mode::Normal => {}
        }
        if self.pending.is_some() && !self.staged_now() {
            let mut v = vec![key_row::Part::Words("Thinking".to_string())];
            v.extend(esc("Discard"));
            return v;
        }
        if self.attaching.is_some() {
            let mut v = vec![key_row::Part::Words(format!("Pick a file to attach ({})", self.cfg.attach.join(" ")))];
            v.extend(esc("Cancel"));
            return v;
        }
        if let Some(pk) = &self.picking {
            let mut v = if pk.step.is_some() {
                // a folder for a step: open folders, Enter on the first row lands it here
                let lit = self.in_list.then(|| self.picks().get(self.sel).cloned()).flatten();
                if lit == Some(Item::Here) {
                    key("Here", &[HintKey::Enter])
                } else {
                    vec![key_row::Part::Words(spark_theme::lang::trf("a folder for %s", &pk.what))]
                }
            } else {
                vec![key_row::Part::Words(spark_theme::lang::trf("pick a file (%s)", &pk.types.join(" ")))]
            };
            v.extend(esc("Cancel"));
            return v;
        }
        if self.chip_focus.is_some() {
            let mut v = key("Choose", &[HintKey::Enter]);
            v.push(gap());
            v.extend(key("Next", &[HintKey::Tab]));
            return v;
        }
        // the commands spark planned wait in the box: Enter runs them, Esc drops them (#53)
        if self.staged_now() && !self.in_list {
            let mut v = key("Run", &[HintKey::Enter]);
            v.extend(esc("Discard"));
            return v;
        }
        if let Some(v) = self.plan_keys() {
            return v;
        }
        if self.preview_key() {
            return self.preview_hint(pages);
        }
        // the key bar is the view's: what Esc does, then the keys any row of the view takes. Enter has no chip:
        // it opens what the bar is on, everywhere. The bar never changes for the row lit or the words typed, so
        // a label stands still under a moving pointer
        let mut v = key(&self.esc_word(), &[HintKey::Escape]);
        let add = |v: &mut Vec<key_row::Part>, w: &str, k: &[HintKey]| {
            v.push(gap());
            v.extend(key(w, k));
        };
        match &self.view {
            View::Conversation => add(&mut v, "History", &[HintKey::Up]),
            // the layout in pixels says what Enter opens and that Down hands the list the keys: the keys of the
            // part that holds them
            View::Home if self.pixels => {
                if self.in_list {
                    // one word for Enter on one screen (#a5-calculator, #a5-home-consistency): what it does to the row
                    // lit, as the panel beside it says; a value row takes the arrows, so it has none
                    let lit = self.picks().get(self.sel).cloned();
                    let word = match &lit {
                        Some(Item::Calc(crate::calc::Calc::Answer(_))) => Some("Copy".to_string()),
                        Some(it) => self.row_ref(it).map_or(Some("Open".to_string()), |r| self.enter_word(r)),
                        None => Some("Open".to_string()),
                    };
                    if let Some(word) = word {
                        add(&mut v, &word, &[HintKey::Enter]);
                    }
                }
                if !self.list_keys && !self.picks().is_empty() {
                    add(&mut v, "List", &[HintKey::Down]);
                }
            }
            // help: Enter's chip on a row that opens something; a reference row has none (#a4-help-rework)
            View::Help | View::HelpPart(_) => {
                let opens = matches!(
                    self.picks().get(self.sel),
                    Some(Item::HelpGo(..) | Item::HelpPart(_) | Item::Key(_, _, Some(_)))
                );
                if self.in_list && opens {
                    add(&mut v, "Open", &[HintKey::Enter]);
                }
            }
            View::Steps(_) if self.steps_beside() => add(&mut v, "List", &[HintKey::Tab]),
            View::Models | View::Talk | View::Steps(_) | View::Readme | View::About | View::Preview | View::Apps | View::Home | View::Connections => {}
            // files: one bar in one pane and in two, whatever row is lit (the dialog design notes); it wraps at 60 cells
            View::Folder(..) if self.files_pane_view().is_some() => {
                // the arrows need no chip, and help keeps them: the room is select's, always in its place, dimmed on a
                // row no check takes (#a4-space-hint)
                for (w, k) in [
                    ("Ren", HintKey::Rename),
                    ("View", HintKey::View),
                    ("Open", HintKey::Open),
                    ("Sel", HintKey::Select),
                    ("Copy", HintKey::Copy),
                    ("Move", HintKey::Move),
                    ("New", HintKey::New),
                    ("Trash", HintKey::Trash),
                    ("Actions", HintKey::Actions),
                ] {
                    add(&mut v, w, &[k]);
                }
            }
            View::Section(p) if self.providers[*p].label == CLIPBOARD_SECTION => {
                if self.providers[*p].rows.rows.iter().any(|r| r.delete.is_some()) {
                    add(&mut v, "Copy", &[HintKey::Enter]);
                    add(&mut v, "Remove", &[HintKey::Delete]);
                }
            }
            View::Folder(_, uri) if crate::appearance::gallery(&self.view) && crate::appearance::candidate(self).is_some() => {
                if uri == crate::appearance::GALLERY {
                    add(&mut v, "Explore", &[HintKey::Enter]);
                } else if crate::appearance::compositions(uri) {
                    add(&mut v, "View", &[HintKey::Enter]);
                } else if uri
                    .strip_prefix(crate::appearance::GALLERY)
                    .is_some_and(|tail| tail.starts_with("/collection/"))
                {
                    // a work that is online has no page yet: Enter keeps it, and a word said for it is its own
                    let acts = self.in_list && self.lit_row().is_some_and(|(_, r)| r.tool.is_some());
                    add(&mut v, self.lit_enter_word().filter(|_| acts).unwrap_or("Details"), &[HintKey::Enter]);
                } else if self.in_list {
                    // a work's page: the row lit says its own word (Export, Duplicate; Apply stood there whatever was lit)
                    if let Some(word) = self.lit_enter_word() {
                        add(&mut v, word, &[HintKey::Enter]);
                    }
                } else if crate::appearance::candidate(self).is_some_and(|(_, r)| r.sign != "check") {
                    add(&mut v, "Apply", &[HintKey::Enter]);
                }
                // the terminal palette is a row of the work's page, F4 no more; on the wallpaper's screens Enter views (group five)
                if !crate::appearance::compositions(uri) {
                    add(&mut v, "View", &[HintKey::View]);
                }
            }
            // the palette, its exports and the colors: Enter's word while a row is lit, the row's own. It stood there
            // with none lit, when Enter answered that nothing was (v0.172)
            View::Folder(_, uri) if uri.starts_with(crate::appearance::PALETTES) => {
                if self.in_list {
                    add(
                        &mut v,
                        if self
                            .lit_row()
                            .is_some_and(|(_, r)| r.children.is_some() || (r.tool.is_none() && !r.more.is_empty()))
                        {
                            "Export"
                        } else {
                            "Copy hex"
                        },
                        &[HintKey::Enter],
                    );
                }
            }
            View::Folder(_, uri) if uri.starts_with(crate::appearance::EXPORTS) => {
                if self.in_list {
                    add(&mut v, "Save", &[HintKey::Enter]);
                }
            }
            View::Folder(_, _) if crate::appearance::device(&self.view) => {
                if let Some(word) = self.lit_enter_word() {
                    add(&mut v, word, &[HintKey::Enter]);
                }
                if self.lit_has_page() {
                    add(&mut v, "View", &[HintKey::View]);
                }
            }
            View::Folder(_, uri) if uri == crate::appearance::COLORS => {
                if let Some(word) = self.lit_enter_word() {
                    add(&mut v, word, &[HintKey::Enter]);
                }
            }
            View::Dest(_) | View::Section(_) | View::Folder(..) | View::Found(..) => {
                let rows = self.view_rows();
                // a list of the theme's (wallpapers, pointers, motions, your themes) and what its words find: what Enter
                // does to the row lit, in its word. Such a row had none: a theme found by its name was applied by a
                // key the line never named
                let theme = crate::appearance::section(&self.view) || matches!(&self.view, View::Section(p) if self.providers[*p].label == "theme");
                let found = theme && !self.input.is_empty();
                if let Some(word) = self.lit_enter_word().filter(|_| theme) {
                    add(&mut v, word, &[HintKey::Enter]);
                }
                if self.pixels && rows.iter().any(|r| r.map.is_some()) {
                    add(&mut v, "Open", &[HintKey::Enter]);
                }
                // the function keys in their order, each with its one word (v0.169): view, new, actions
                if rows.iter().any(|r| r.page.is_some()) || self.lit_view_step().is_some() {
                    add(&mut v, "View", &[HintKey::View]);
                }
                let new = self.cfg.keys.label(HintKey::New).to_string();
                // the lit row's own new, a step that wears the key (the stopwatch's new lap), in its words
                let lit_new = self
                    .lit_row()
                    .filter(|_| self.in_list && !new.is_empty())
                    .and_then(|(_, r)| r.more.iter().find(|c| c.key.as_deref() == Some(new.as_str())).map(|c| self.step_words(c)));
                if let Some(words) = lit_new {
                    add(&mut v, &words, &[HintKey::New]);
                } else if !new.is_empty() && rows.iter().any(|r| r.key.as_deref() == Some(new.as_str())) {
                    add(&mut v, "New", &[HintKey::New]);
                }
                if rows.iter().any(|r| !r.more.is_empty() || r.opens_and_views()) {
                    add(&mut v, "Actions", &[HintKey::Actions]);
                }
                // among what the theme's words found, the arrows change a value only on a row that has one
                let arrows = |r: &model::Row| r.step.as_ref().is_some_and(|st| !st.names()) || r.skip.is_some();
                if rows.iter().any(|r| arrows(r)) && (!found || (self.in_list && self.lit_row().is_some_and(|(_, r)| arrows(&r)))) {
                    add(&mut v, "Change", &[HintKey::Left, HintKey::Right]);
                }
                if rows.iter().any(|r| r.place.is_some()) {
                    add(&mut v, "Move", &[Side::Above, Side::Below].map(HintKey::Place));
                }
                if self.pixels && rows.iter().any(|r| r.map.as_ref().is_some_and(|m| m.screens.iter().any(|s| m.moves(&s.name)))) {
                    add(
                        &mut v,
                        "Move",
                        &[
                            HintKey::Place(Side::Left),
                            HintKey::Place(Side::Right),
                            HintKey::Place(Side::Above),
                            HintKey::Place(Side::Below),
                        ],
                    );
                }
                if self.is_calendar() {
                    add(&mut v, "Month", &[HintKey::Left, HintKey::Right]);
                }
            }
        }
        v
    }

    /// What Enter does to the row lit on a page of the theme's, in a word; none while no row is lit, and for a row
    /// whose value the arrows or a flip change.
    fn lit_enter_word(&self) -> Option<&'static str> {
        if !self.in_list {
            return None;
        }
        let (_, r) = self.lit_row()?;
        if r.switch.is_some() || r.step.is_some() {
            return None;
        }
        if r.pick.is_some() {
            return Some("Choose");
        }
        if r.children.is_some() {
            return Some("Open");
        }
        let tool = r.tool.as_ref()?;
        Some(match tool.name.as_str() {
            "theme_palette" if r.sign == "check" => return None,
            "theme_palette" | "theme_device" => "Apply",
            "theme_copy_color" => "Copy hex",
            "theme_export_palette" => "Save",
            "theme_color" => "Change",
            "theme_export" => "Export",
            "theme_duplicate" => "Duplicate",
            "theme_online" => "Open",
            // a wallpaper, a pointer, a motion: one of a list, chosen (line 099)
            name => match verb_of(name) {
                "Use" => "Choose",
                verb => verb,
            },
        })
    }

    /// Every row the view holds, the words typed notwithstanding: what its key row offers is read from them all,
    /// so a filter that leaves no row with a page takes no label away.
    fn view_rows(&self) -> Vec<&model::Row> {
        match &self.view {
            View::Folder(..) => self.folder.as_ref().map(|(_, _, rows)| rows.rows.iter().collect()).unwrap_or_default(),
            View::Section(p) => self.with_page(*p).into_iter().flat_map(|q| self.providers[q].rows.rows.iter()).collect(),
            View::Dest(d) => self.dest_sections(*d).into_iter().flat_map(|p| self.providers[p].rows.rows.iter()).collect(),
            View::Found(k, words) => {
                let found = self.found(words);
                found
                    .iter()
                    .filter(|(f, _)| f == k)
                    .filter_map(|(_, it)| match it {
                        Item::Row(p, r) => self.providers[*p].rows.rows.get(*r),
                        Item::Hit(i) => self.hits.get(*i).map(|(_, r)| r),
                        _ => None,
                    })
                    .collect()
            }
            _ => vec![],
        }
    }

    /// The families the rows on screen show a specimen of and the window was not asked for yet: 64 at most are kept,
    /// and past them a typeface is its word.
    pub fn faces_wanted(&self) -> Vec<String> {
        let mut v: Vec<String> = vec![];
        for value in self.view_rows().into_iter().flat_map(|r| &r.step).flat_map(|s| &s.values) {
            if let Some(model::Specimen::Face(f)) = &value.specimen {
                if self.faces.len() + v.len() < 64 && !self.faces.contains_key(f) && !v.contains(f) {
                    v.push(f.clone());
                }
            }
        }
        v
    }

    /// The provider row an item stands for (a section's row, or a folder's).
    pub(crate) fn row_ref(&self, it: &Item) -> Option<&model::Row> {
        match it {
            Item::Row(p, r) => self.providers[*p].rows.rows.get(*r),
            Item::Folder(i) => self.folder.as_ref().and_then(|(_, _, rows)| rows.rows.get(*i)),
            Item::Parent(i) => self.values_from.as_ref().and_then(|(_, rows)| rows.rows.get(*i)),
            Item::Hit(i) => self.hits.get(*i).map(|(_, r)| r),
            _ => None,
        }
    }

    /// The provider an item's row is of: a section's, the folder's, the one that found it.
    pub(crate) fn prov_of(&self, it: &Item) -> Option<usize> {
        match it {
            Item::Row(p, _) => Some(*p),
            Item::Folder(_) | Item::Parent(_) => self.folder.as_ref().map(|(p, _, _)| *p),
            Item::Hit(i) => self.hits.get(*i).map(|(p, _)| *p),
            _ => None,
        }
    }

    /// The pick a wide window shows the page of beside its list (v0.174): the one lit, else the first with a page, else
    /// the first a page can say something of; never an empty middle while the list has rows.
    pub fn shown_pick(&self) -> Option<usize> {
        let picks = self.picks();
        if self.in_list {
            return (self.sel < picks.len()).then_some(self.sel);
        }
        picks.iter().position(|it| self.row_ref(it).is_some_and(|r| r.page.is_some())).or_else(|| {
            picks.iter().position(|it| {
                self.row_ref(it).is_some() || matches!(it, Item::Key(..) | Item::HelpGo(..) | Item::HelpPart(_) | Item::Dest(_) | Item::Setting(_))
            })
        })
    }

    /// The page a wide window asks for beside its list (v0.174): the shown row's, and its provider.
    pub fn wide_page(&self) -> Option<(String, usize)> {
        if !self.wide || self.view == View::Preview {
            return None;
        }
        let it = self.picks().get(self.shown_pick()?)?.clone();
        if let Item::Dest(d) = it {
            return self.home_page(d);
        }
        Some((self.row_ref(&it)?.page.clone()?, self.prov_of(&it)?))
    }

    /// Home's page of a place that has one of its own (v0.174): files, your home folder's.
    pub fn home_page(&self, d: usize) -> Option<(String, usize)> {
        if DESTS.get(d)?.name != "files" {
            return None;
        }
        let home = std::env::var("HOME").ok().filter(|h| h.starts_with('/'))?;
        let p = self.providers.iter().position(|p| p.label == "files" && p.dead.is_none())?;
        Some((format!("spark-shell://files/preview/{}", crate::search::b64(&home)), p))
    }

    /// Where the dialog is and what is lit, for a test (crate::test_state): never a row's words, a path, the draft or
    /// a reply.
    pub fn test_state(&self) -> crate::test_state::State {
        use crate::test_state::word;
        let label = |p: usize| self.providers.get(p).map_or("other".to_string(), |pr| word(&pr.label));
        let view = match &self.view {
            View::Home => "home".to_string(),
            View::Apps => "apps".to_string(),
            View::Help => "help".to_string(),
            View::HelpPart(_) => "help".to_string(),
            View::Readme => "readme".to_string(),
            View::Conversation => "chat".to_string(),
            View::About => "about".to_string(),
            View::Models => "models".to_string(),
            View::Talk => "talk".to_string(),
            View::Connections => "connections".to_string(),
            View::Preview => "preview".to_string(),
            View::Steps(_) => "steps".to_string(),
            View::Dest(d) => format!("dest:{}", DESTS.get(*d).map_or("other".to_string(), |d| word(d.name))),
            View::Section(p) => format!("section:{}", label(*p)),
            // system's pages are its own fixed words; any other folder's uri may hold a person's names
            View::Folder(p, uri) => match uri.strip_prefix("spark-shell://system/rows/") {
                Some(page) if label(*p) == "system" => format!("folder:system:{}", word(page)),
                _ => format!("folder:{}", label(*p)),
            },
            View::Found(kind, _) => format!("found:{}", word(&format!("{:?}", kind).to_lowercase())),
        };
        // the providers this page shows: a place's own sections, never every provider the dialog started (the force
        // quit proof: one slow or broken section elsewhere held every place loading)
        let mine = match &self.view {
            View::Section(p) | View::Folder(p, _) => vec![*p],
            View::Dest(d) => self.dest_sections(*d),
            View::Found(..) => (0..self.providers.len()).collect(),
            _ => vec![],
        };
        let folder_here = match &self.view {
            View::Folder(p, uri) => self.folder.as_ref().is_some_and(|(fp, fu, _)| fp == p && fu == uri),
            _ => true,
        };
        let ready = folder_here
            && self.wait.is_none()
            && mine
                .iter()
                .filter_map(|p| self.providers.get(*p))
                // done: lost, or no read in flight and one answered (rows, or an error that left it as it was)
                .all(|pr| pr.dead.is_some() || (!pr.reading && (pr.ready || pr.read_id.is_some())));
        let rows = self.picks().len();
        let mut lit = (self.in_list && self.sel < rows).then_some(self.sel);
        // F9's panel over the page (line 104): the row's actions and the lit one, where the steps' page had them; the
        // page's keys listed after them are not counted
        let (view, rows) = match self.panel() {
            Some(p) => {
                lit = Some(p.lit);
                ("panel".to_string(), p.actions().len())
            }
            None => (view, rows),
        };
        crate::test_state::State {
            view,
            depth: self.came_from.len(),
            rows,
            lit,
            ready,
            mode: match self.mode {
                Mode::Normal => "normal",
                Mode::Listening => "listening",
                _ => "question",
            },
            list: self.in_list,
        }
    }

    /// The lit row and its provider, where the lit pick is a row.
    /// Whether the lit row is a muted setting: its control stands, dimmed, and no key or click changes it (rule B 5).
    fn lit_muted(&self) -> bool {
        self.in_list && self.lit_row().is_some_and(|(_, r)| muted_setting(&r))
    }

    pub(crate) fn lit_row(&self) -> Option<(usize, model::Row)> {
        let it = self.picks().get(self.sel).cloned()?;
        Some((self.prov_of(&it)?, self.row_ref(&it)?.clone()))
    }

    /// A step's line as people read it, the command as typed: its tool's title with the arguments in
    /// place of the capital words (theme wallpaper NAME gives theme wallpaper none, out level N gives
    /// out level 60), never a secret; else the section and the row (#32).
    pub(crate) fn step_line(&self, p: usize, call: &Call, row_text: &str) -> String {
        let tool = self.providers[p].tools.iter().find(|t| t.name == call.name);
        let title = tool.map(|t| t.title.clone()).unwrap_or_default();
        if !title.is_empty() && model::title_ok(&title) {
            let schema = tool.map(|t| t.schema.clone()).unwrap_or(Value::Null);
            let mut args = call
                .arguments
                .iter()
                .filter(|(k, _)| !gate::secret(k, schema.pointer(&format!("/properties/{}", k))))
                .filter_map(|(k, v)| match v {
                    // a path reads by its last part: files rename photo.png, never the whole path (#112)
                    Value::String(s) if gate::is_path(&schema, k) => Some(s.rsplit('/').next().unwrap_or(s).to_string()),
                    Value::String(s) => Some(s.clone()),
                    Value::Number(n) => Some(n.to_string()),
                    Value::Bool(b) => Some(if *b { "on" } else { "off" }.to_string()),
                    _ => None,
                });
            let words: Vec<String> = title
                .split(' ')
                .map(|w| {
                    if w.bytes().all(|c| c.is_ascii_uppercase()) {
                        args.next().unwrap_or_else(|| row_text.to_string())
                    } else {
                        w.to_string()
                    }
                })
                .collect();
            return words.join(" ");
        }
        format!("{} {}", self.providers[p].label, row_text)
    }

    /// A step spark proposed, as a person reads it before Enter: the tool's title with the
    /// value in its capital's place when the step has one simple value; every field on its
    /// own line (`level: 30`) when it has more, so each value is seen before it runs.
    pub(crate) fn proposal_line(&self, p: usize, call: &Call) -> String {
        let title = self.providers[p]
            .tools
            .iter()
            .find(|t| t.name == call.name)
            .map(|t| t.title.as_str())
            .unwrap_or(&call.name);
        let placeholders = title.split_whitespace().filter(|w| w.bytes().all(|c| c.is_ascii_uppercase())).count();
        let simple = call.arguments.is_empty()
            || (call.arguments.len() == 1
                && placeholders == 1
                && call
                    .arguments
                    .values()
                    .all(|v| v.as_str().is_some_and(|s| !s.chars().any(char::is_control)) || v.is_number() || v.is_boolean()));
        if simple {
            return self.step_line(p, call, &call.name);
        }
        let label = title
            .split_whitespace()
            .filter(|w| !w.bytes().all(|c| c.is_ascii_uppercase()))
            .collect::<Vec<_>>()
            .join(" ");
        // a credential is named, never written out: this line goes to the box, the reply and the conversation, and
        // step_line keeps such a value out of all three
        let schema = self.providers[p].tools.iter().find(|t| t.name == call.name).map(|t| &t.schema);
        let args = call
            .arguments
            .iter()
            .map(|(k, v)| {
                let secret = gate::secret(k, schema.and_then(|s| s.pointer(&format!("/properties/{}", k))));
                format!("{}: {}", k.replace('_', " "), if secret { "hidden".to_string() } else { v.to_string() })
            })
            .collect::<Vec<_>>()
            .join("\n");
        format!("{}\n{}", label, args)
    }

    /// Ctrl+Up and Ctrl+Down on a row that can move (a module of the bar, v0.171): its move up or down, run in
    /// place as a value is set. The light stays on the row, wherever the rows that come back have it. False for
    /// a row with no move.
    fn row_move(&mut self, side: Side) -> bool {
        if self.mode != Mode::Normal || !self.in_list || !matches!(side, Side::Above | Side::Below) {
            return false;
        }
        let Some((prov, row)) = self.lit_row() else { return false };
        let Some((up, down)) = row.place else { return false };
        self.keep_lit = Some(row.id.clone());
        self.set_value(prov, &row.id, Held::Moved, if side == Side::Above { up } else { down });
        true
    }

    /// A click on a value row's arrow (#175): the row lit, and its step down or up, as left and right are.
    pub fn step_at(&mut self, n: usize, up: bool) {
        self.light(n);
        self.step_lit(up);
    }

    /// Left or right on a value row: its step down or up, run as a pick is.
    fn step_value(&mut self, up: bool) -> bool {
        if !self.in_list || !self.arrows_on_row() {
            return false;
        }
        self.skip_lit(up) || self.step_lit(up)
    }

    /// Left or right on a player's row (the sound page's media): its previous or its next track, run in place, the
    /// light kept on the row. A player that cannot skip has no skip: the arrows do what they do on any row.
    fn skip_lit(&mut self, next: bool) -> bool {
        if self.mode != Mode::Normal {
            return false;
        }
        let Some((prov, row)) = self.lit_row() else { return false };
        let Some((previous, ahead)) = row.skip.clone() else { return false };
        if row.muted {
            return true;
        }
        self.keep_lit = Some(row.id.clone());
        self.set_value(prov, &row.id, Held::Moved, if next { ahead } else { previous });
        true
    }

    /// Whether Left and Right act on the lit row: nothing typed, or a setting found at Home, lit, which is its own live
    /// row (#a6-home-redesign, line 116). Else they move in the words typed.
    fn arrows_on_row(&self) -> bool {
        self.input.is_empty() || (self.view == View::Home && self.lit_row().is_some_and(|(_, r)| r.switch.is_some() || r.step.is_some()))
    }

    /// The lit value row's step down or up.
    fn step_lit(&mut self, up: bool) -> bool {
        if self.mode != Mode::Normal {
            return false;
        }
        let Some((prov, row)) = self.lit_row() else { return false };
        let Some(st) = row.step.clone() else { return false };
        // a pick changes by its list, not by the arrows: Left goes back a level and Right opens the list (left, go_in)
        if st.names() {
            return false;
        }
        if row.muted {
            return true;
        }
        self.keep_lit = Some(row.id.clone());
        // the value beside, on the screen now and set behind it; an end of the list does nothing, its arrow
        // dimmed (#183); from a size's auto, the size beside auto's own
        if let Some((i, call)) = st.beside(up).and_then(|i| st.call_at(i).map(|c| (i, c))) {
            self.set_at(prov, &row, i, call);
        }
        true
    }

    /// A value of a step set in place, shown at once; a value whose tool asks (a risky one) goes the way of every
    /// step, with its question.
    fn set_at(&mut self, p: usize, row: &model::Row, i: usize, call: Call) {
        if self.providers[p].tools.iter().find(|t| t.name == call.name).is_some_and(|t| self.risky(t)) {
            return self.pick_step(p, call, &row.text);
        }
        self.set_value(p, &row.id, Held::At(i), call);
    }

    /// A switch of the dialog's own, no provider's row: its name and whether it is on.
    pub(crate) fn own_switch(&self, item: &Item) -> Option<(&'static str, bool)> {
        match item {
            Item::ModelOpt if self.answers_why().is_none() => Some(("answers", self.model_on)),
            Item::TalkOpt if self.voice_on && !self.spark_missing() => Some(("talk", self.talk == Talk::Click)),
            // an app's "hidden": set as every setting's switch is, by Enter, a click on a side and Space
            Item::Apps(l) if matches!(l.action, Some(crate::apps::Action::Visibility(_))) => Some(("hidden", l.sign == "dot")),
            _ => None,
        }
    }

    /// The dialog's own switch set: it applies at once, is kept, and the page stays, as every switch's does.
    fn own_set(&mut self, item: &Item, on: bool) {
        match item {
            Item::ModelOpt => {
                self.model_on = on;
                model_keep(on);
                self.reply = None;
            }
            Item::TalkOpt if self.voice_on => {
                self.talk = if on { Talk::Click } else { Talk::Off };
                talk_keep(self.talk);
            }
            Item::Apps(l) if (l.sign == "dot") != on => {
                if let Some(action) = l.action.clone() {
                    self.apps_activate(action);
                }
            }
            _ => {}
        }
    }

    /// A switch flips, a setting changed in place is kept (a palette): the light stays on its row, and
    /// nothing is said unless it is refused (#183). False for any other row.
    fn flip_or_keep(&mut self, item: &Item) -> bool {
        if let Some((_, on)) = self.own_switch(item) {
            self.own_set(item, !on);
            return true;
        }
        let Some(row) = self.row_ref(item).cloned() else { return false };
        // a muted switch turns by no way in: Enter, a click, the arrows, words typed (rule B 5)
        if muted_setting(&row) {
            return true;
        }
        let Some(p) = self.prov_of(item) else { return false };
        // set in place only by a tool that asks nothing: one that asks (the firewall's) goes the way of every step,
        // with its question
        let asks = |app: &Self, call: &Call| app.providers[p].tools.iter().find(|t| t.name == call.name).is_some_and(|t| app.risky(t));
        if row.quiet && row.tool.as_ref().is_some_and(|c| asks(self, c)) {
            return false;
        }
        if let Some(flip) = row.switch.as_ref().map(|sw| sw.flip()).filter(|c| asks(self, c)) {
            self.keep_lit = Some(row.id.clone());
            self.pick_step(p, flip, &row.text);
            return true;
        }
        if let Some(sw) = &row.switch {
            self.keep_lit = Some(row.id.clone());
            self.set_value(p, &row.id, Held::On(!sw.on), sw.flip());
            return true;
        }
        if let (true, Some(call)) = (row.quiet, row.tool.clone()) {
            self.keep_lit = Some(row.id.clone());
            if row.sign == "check" {
                return true; // the one in use already: nothing to set, nothing said (#191)
            }
            self.set_value(p, &row.id, Held::Checked, call);
            return true;
        }
        false
    }

    /// A section's rows as its page lists them, nothing typed: what a wide window shows beside settings (v0.161).
    pub fn section_items(&self, p: usize) -> Vec<Item> {
        let mut v = vec![];
        self.page_rows(p, &mut v);
        v
    }

    /// The rows of section `p`'s page: a merged page's sections each under its name, then a row for each a level below.
    pub(crate) fn page_rows(&self, p: usize, list: &mut Vec<Item>) {
        let merged = self.merged(p);
        for q in self.with_page(p) {
            self.section_rows(q, list, merged);
        }
        for q in self.below_page(p) {
            if !list.is_empty() {
                list.push(Item::Blank);
            }
            list.push(Item::Below(q));
        }
    }

    /// Whether the lit row is a switch, whose one key is Enter.
    fn sides_lit(&self) -> bool {
        if !self.pixels || !self.in_list || !self.arrows_on_row() || self.mode != Mode::Normal {
            return false;
        }
        let Some(item) = self.picks().get(self.sel).cloned() else { return false };
        self.own_switch(&item).is_some() || self.row_ref(&item).is_some_and(|row| row.switch.is_some())
    }

    /// Right on a switch: nothing. A switch has one key, Enter, that turns it on or off (the owner, 2026-12-24); Left
    /// goes back a level there, and the arrows belong to an amount and a look. False for any other row.
    fn choose_side(&mut self) -> bool {
        self.sides_lit()
    }

    /// A value let go of before it was set (refused, or its provider gone): it waits for the rows read again.
    fn let_go(&mut self, p: usize, id: &str) {
        self.held.retain(|(hp, hid, _, _)| !(*hp == p && hid == id));
    }

    /// A click on an option of a row of one setting (C3, v0.161), the row `n` among the picks: a switch's side (0 off,
    /// 1 on, as its cells: line 046), a value's index among its values.
    pub fn option_at(&mut self, n: usize, k: usize) {
        // the lit setting's page beside the list of settings: the option is set there, and the list stays where it is
        if self.view == View::Dest(SETTINGS_DEST) {
            let lit = self.shown_pick().and_then(|i| self.picks().get(i).cloned());
            let at = match lit {
                Some(Item::Setting(i)) => match self.setting_view(i) {
                    Some(View::Section(p)) => Some(p),
                    _ => None,
                },
                _ => None,
            };
            let Some(p) = at else { return };
            let stood = (self.sel, self.in_list, self.scroll);
            self.view = View::Section(p);
            self.option_at(n, k);
            if self.view == View::Section(p) && self.mode == Mode::Normal {
                self.view = View::Dest(SETTINGS_DEST);
                self.keep_lit = None;
                (self.sel, self.in_list, self.scroll) = stood;
            }
            return;
        }
        self.light(n);
        let Some(item) = self.picks().get(n).cloned() else { return };
        if self.own_switch(&item).is_some() {
            return self.own_set(&item, k == 1);
        }
        let Some((p, row)) = self.lit_row() else { return };
        if row.muted {
            return;
        }
        if let Some(sw) = &row.switch {
            if sw.on != (k == 1) {
                self.flip_or_keep(&item);
            }
        } else if let Some(st) = &row.step {
            if k != st.at {
                if let Some(call) = st.call_at(k) {
                    self.keep_lit = Some(row.id.clone());
                    self.set_at(p, &row, k, call);
                }
            }
        }
    }

    /// A value set in place (#183): held to its tool as every step is, shown on its row at once, then
    /// set; while one is being set, the newest wanted for each row waits, and only it is sent. A move is a step
    /// and no value: each one asked while another is out waits its turn, and all are made.
    pub(crate) fn set_value(&mut self, p: usize, id: &str, held: Held, call: Call) {
        let moved = held == Held::Moved;
        // a muted setting's value or side is never set, whatever way the call came (rule B 5); its moves still are
        if !moved
            && self
                .providers
                .get(p)
                .is_some_and(|pr| pr.rows.rows.iter().any(|r| r.id == id && muted_setting(r)))
        {
            return;
        }
        let step = Step {
            contract: None,
            prov: p,
            call: call.clone(),
            who: Who::Person,
            line: String::new(),
            typed: false,
        };
        if self.tool_of(&step).is_none() {
            return self.refuse(&spark_theme::lang::tr("this is not offered here now"));
        }
        if let Err(e) = self.checked(&step) {
            return self.refuse(&e);
        }
        if self.tool_of(&step).is_some_and(|tool| tool.approval) {
            return self.run(step);
        }
        self.reply = None;
        self.held.retain(|(hp, hid, _, _)| !(*hp == p && hid == id));
        self.held.push((p, id.to_string(), held, None));
        self.hold_rows(p);
        if self.setting.is_some() {
            if !moved {
                self.set_next.retain(|(np, nid, _)| !(*np == p && nid == id));
            }
            self.set_next.push((p, id.to_string(), call));
            return;
        }
        self.send_set(p, id, call);
    }

    fn send_set(&mut self, p: usize, id: &str, call: Call) {
        let params = json!({"name": call.name, "arguments": Value::Object(call.arguments.clone())});
        let person = self.needs_person(p, &call);
        match self.server(p).and_then(|s| {
            if person {
                s.request_person(params, Kind::Set, mcp::T_CALL)
            } else {
                s.request("tools/call", params, Kind::Set, mcp::T_CALL)
            }
        }) {
            Some(n) => self.setting = Some((n, p, id.to_string(), call)),
            None => {
                self.let_go(p, id);
                self.refuse(&spark_theme::lang::tr("not changed: the part of the desktop that does it stopped"));
            }
        }
    }

    /// A theme step's glyph family (#248), when its palette names one: the signs and the waits change at once.
    fn wear_family(&mut self, p: &Map<String, Value>) {
        if let Some(g) = p.get("GLYPH_FAMILY").and_then(Value::as_str).and_then(crate::glyphs::Glyphs::named) {
            self.glyphs = g;
        }
    }

    /// A palette kept (#183): the dialog wears the colors its result carries, and a palette kept brings
    /// its animation; the theme section's own result only, plain colors only.
    fn wear_theme(&mut self, idx: usize, sc: &Value) {
        if self.providers[idx].label != "theme" {
            return;
        }
        if let Some(p) = sc.get("palette").and_then(Value::as_object) {
            if crate::palette::step_palette_ok(p) {
                self.wear_family(p);
                self.palette = Some(p.clone());
            }
        }
        if let Some(t) = sc.get("transitions").and_then(Value::as_str) {
            self.want_transitions(t, sc.get("palette").is_some());
        }
    }

    /// The look changed outside this home (the prompt, a key, another home; crate::look): its colors and its glyph
    /// family worn as a theme step's answer brings them, and every place read again, the open page with it, so
    /// what a row says of the theme is the theme in use (v0.172).
    pub fn wear_look(&mut self, look: &crate::look::Look) {
        let palette = &look.palette;
        if crate::palette::step_palette_ok(palette) {
            self.wear_family(palette);
            self.palette = Some(palette.clone());
        }
        // and its opening and closing: home closed with the animation of the theme before
        if let Some(t) = &look.transitions {
            self.want_transitions(t, true);
        }
        self.read_places_again();
        // the picture of the theme in use is asked for again: its page has the same name under another theme
        self.files.peek = None;
    }

    /// The person chose another language while home stands open (spark_theme::lang::follow read the words again):
    /// every place reads its rows again, in the language its provider now speaks, and the page is drawn again.
    pub fn wear_language(&mut self) {
        self.read_places_again();
        for p in self.providers.iter_mut() {
            if p.ready && p.dead.is_none() && HOME_LINES.contains(&p.label.as_str()) {
                p.dirty = true;
            }
        }
    }

    /// A place in view reads again now; any other when it is next opened, once it is watched: what its provider
    /// makes apart for the new look (a screen's small picture) is said only to a host that watches, and a read made
    /// unseen left the display's map empty of pictures.
    fn read_places_again(&mut self) {
        let home = self.view == View::Home;
        for p in self.providers.iter_mut() {
            if p.subscribed.is_some() || (home && HOME_STATES.contains(&p.label.as_str())) {
                p.dirty = true;
            } else {
                p.last_read = None;
            }
        }
    }

    /// A theme step's animation (#126): a folder of GIFs, `draw:PIECE` (drawn in the palette, #247), or nothing for
    /// none. Read again when it changed, and a drawn one when its palette came with it: the same piece, new colors.
    fn want_transitions(&mut self, t: &str, new_colors: bool) {
        if !t.is_empty() && !transitions_ok(t) {
            return;
        }
        let want = (!t.is_empty()).then(|| t.to_string());
        if want != self.cfg.transitions || (new_colors && t.starts_with("draw:")) {
            self.cfg.transitions = want.clone();
            self.films_want = Some(want);
        }
    }

    /// A value's set came back: audited as every step is; a refusal said and its value given back to the
    /// provider's rows; then the next one waiting, if any.
    fn set_done(&mut self, idx: usize, n: u64, refused: bool, said: &str, fresh: bool) {
        let Some((_, p, id, call)) = self.setting.take().filter(|(q, p, _, _)| *q == n && *p == idx) else {
            return;
        };
        let schema = self.providers[p]
            .tools
            .iter()
            .find(|t| t.name == call.name)
            .map(|t| t.schema.clone())
            .unwrap_or(Value::Null);
        crate::audit::record(Who::Person.word(), &self.providers[p].label, &call.name, &schema, &call.arguments, refused);
        let waiting = self.set_next.iter().any(|(np, nid, _)| *np == p && *nid == id);
        if refused && !waiting {
            self.let_go(p, &id);
            self.refuse(said);
        } else if !waiting {
            let until = Instant::now() + HOLD;
            for h in self.held.iter_mut().filter(|(hp, hid, _, _)| *hp == p && *hid == id) {
                h.3 = Some(until);
            }
        }
        if !fresh {
            self.providers[p].dirty = true; // the rows read again: the provider's word on the value
        }
        if !self.set_next.is_empty() {
            let (np, nid, ncall) = self.set_next.remove(0);
            self.send_set(np, &nid, ncall);
        }
    }

    /// The values held for a provider's rows, over the rows as they came: a step's place, a switch's
    /// state, the setting kept checked, in the section or in the list shown of it (a wallpaper, an
    /// animation: one checked, #191). A hold that ran out goes.
    pub(crate) fn hold_rows(&mut self, p: usize) {
        let now = Instant::now();
        self.held.retain(|(_, _, _, until)| until.is_none_or(|u| u > now));
        let held: Vec<(String, Held)> = self.held.iter().filter(|h| h.0 == p).map(|h| (h.1.clone(), h.2.clone())).collect();
        for (id, h) in held {
            let rows = &mut self.providers[p].rows.rows;
            let folder = self.folder.as_mut().filter(|(fp, _, _)| *fp == p).map(|(_, _, f)| &mut f.rows);
            let matches = std::iter::once(&mut *rows)
                .chain(folder)
                .filter_map(|list| list.iter_mut().find(|r| r.id == id));
            match h {
                Held::At(i) => {
                    for st in matches.filter_map(|r| r.step.as_mut()) {
                        st.at = i.min(st.values.len().saturating_sub(1));
                    }
                }
                Held::On(on) => {
                    for sw in matches.filter_map(|r| r.switch.as_mut()) {
                        sw.on = on;
                    }
                }
                Held::Placed(name, at) => {
                    for r in matches {
                        Self::map_hold(r, &name, at);
                    }
                }
                Held::Moved => {}
                Held::Checked => {
                    if rows.iter().any(|r| r.id == id) {
                        for r in rows.iter_mut().filter(|r| r.quiet) {
                            r.sign = if r.id == id { "check" } else { "blank" }.to_string();
                        }
                    }
                    // a list is one pick: the row kept is checked, the one checked before (a picture, a color) is not
                    if let Some((_, _, fr)) = self.folder.as_mut().filter(|(fp, _, fr)| *fp == p && fr.rows.iter().any(|r| r.id == id)) {
                        for r in fr.rows.iter_mut().filter(|r| r.id == id || r.sign == "check") {
                            r.sign = if r.id == id { "check" } else { "blank" }.to_string();
                        }
                    }
                }
            }
        }
    }

    /// Something the person asked for is under way: a step, a value being set, a request to spark. The pointer
    /// does not change for it (#196): the row shows the step, and spark's march its thinking.
    pub fn under_way(&self) -> bool {
        self.running.is_some() || self.setting.is_some() || self.wait.is_some()
    }

    /// The lit row's steps, when it has steps of its own (its more): F9 opens them as a list of their own, words typed
    /// or not, Enter runs one, Esc comes back to the words (#112). The row is kept as it was, so the list stands while
    /// its folder is read again.
    /// The page of a bar module's own settings, opened from its row's step (#a5-bar-module-row): Esc comes back to
    /// the row. A page this machine lacks (no Bluetooth adapter) is said, and the row stays lit.
    fn open_module_settings(&mut self, page: &str) {
        match view_named(&self.providers, page) {
            Some(v) => self.go(v),
            None => {
                let name = self
                    .lit_row()
                    .map(|(_, r)| r.text)
                    .unwrap_or_else(|| spark_theme::lang::tr(&section_name(page)));
                self.reply(Mark::Note, &spark_theme::lang::trf("this computer has no %s page", &name));
            }
        }
    }

    /// The open key on a module of the bar: its "its settings" step, as the actions would run it. False on any
    /// other row, so the key goes on to its other meanings.
    fn module_settings_key(&mut self) -> bool {
        let Some((_, row)) = self.lit_row().filter(|_| self.in_list) else {
            return false;
        };
        let Some(k) = row.tool.iter().chain(row.more.iter()).position(|c| c.name == MODULE_SETTINGS) else {
            return false;
        };
        self.act_step(k);
        true
    }

    fn open_steps(&mut self) -> bool {
        let Some((prov, row)) = self.lit_steps() else { return false };
        self.steps_of(prov, row);
        true
    }

    /// The lit row with the steps F9 lists, and whose it is; none where it has none.
    pub(crate) fn lit_steps(&self) -> Option<(usize, model::Row)> {
        if !self.in_list || self.mode != Mode::Normal || self.picking.is_some() || self.attaching.is_some() {
            return None;
        }
        let (prov, row) = self.lit_row()?;
        let row = row.with_steps(self.cfg.keys.label(HintKey::View));
        // the row's own action counts, as the full screen's column lists it (the home walk of 2026-12-14: F9 said "no
        // actions here" beside a column of them, on 11 pages); a row whose one action is its own has no list of them:
        // Enter does it (#a6-home-redesign, line 109)
        (!row.more.is_empty()).then_some((prov, row))
    }

    /// Whether F9 does something where the light is, so the key row offers it only there. A page of files has the
    /// folder's own actions on every row.
    pub(crate) fn actions_here(&self) -> bool {
        if self.files_pane_view().is_some() {
            return true;
        }
        // an app, in Apps or found by a search: its details
        let app = |it: &Item| matches!(it, Item::Apps(l) if matches!(l.action, Some(crate::apps::Action::Launch(_))));
        let on_app = self.in_list && self.picks().get(self.sel).is_some_and(app);
        if self.view == View::Apps || on_app {
            return on_app;
        }
        // a setting's list of values: a value has no actions, F9 dimmed (group two, the device list)
        if matches!(&self.view, View::Folder(_, uri) if uri.starts_with(VALUES)) {
            return false;
        }
        // a window's panel holds the page's other keys too (line 103)
        let panel = self.pixels && !self.wide && self.in_list && self.lit_row().is_some();
        self.lit_steps().is_some() || (panel && !self.page_keys().is_empty())
    }

    /// One of the lit row's steps, clicked in the actions beside its page (v0.174): as F9 then the step, its tool first.
    pub fn act_step(&mut self, k: usize) {
        self.panel = None;
        if !self.in_list || self.mode != Mode::Normal || self.picking.is_some() || self.attaching.is_some() {
            return;
        }
        // the row as F9 lists its steps, so a step the panel adds (open, view) is one of them
        let Some((prov, row)) = self.lit_steps().or_else(|| self.lit_row()) else {
            return;
        };
        if k >= row.tool.iter().count() + row.more.len() {
            return;
        }
        self.steps_of(prov, row);
        self.sel = k;
        self.enter();
    }

    /// A row's steps as a list of their own (#112): Enter runs one, Esc comes back.
    fn steps_of(&mut self, prov: usize, row: model::Row) {
        self.want_cancel();
        self.target = None;
        self.keep_lit = None;
        self.behind = Some(Behind {
            items: self.list_items(),
            lit: self.sel,
            scroll: self.scroll,
        });
        self.steps_row = Some(row);
        self.prompt_depart();
        self.set_input(String::new());
        self.came_from.push(self.view.clone());
        self.view = View::Steps(prov);
        self.sel = 0;
        self.in_list = true;
        self.scroll = 0;
    }

    /// Whether a row's steps stand beside their list, as a file's actions and an app's details do: the window holds
    /// both, and every row of the list is still there.
    pub fn steps_beside(&self) -> bool {
        let row_stands = |it: &Item| match it {
            Item::Row(p, i) => self.providers.get(*p).is_some_and(|x| *i < x.rows.rows.len()),
            Item::Folder(i) => self.folder.as_ref().is_some_and(|(_, _, r)| *i < r.rows.len()),
            Item::Hit(i) => *i < self.hits.len(),
            _ => true,
        };
        self.pixels
            && self.pane_fits
            && matches!(self.view, View::Steps(_))
            && !matches!(self.mode, Mode::Confirm(_))
            && self.behind.as_ref().is_some_and(|b| b.items.iter().all(row_stands))
    }

    /// The keys back to the list beside a row's steps.
    pub(crate) fn steps_leave(&mut self) {
        if let Some(v) = self.came_from.pop() {
            self.go_back(v);
        }
    }

    /// The k-th step of the row whose steps are shown: its tool first, then its more.
    fn step_call(&self, k: usize) -> Option<Call> {
        let row = self.steps_row.as_ref()?;
        row.tool.iter().chain(row.more.iter()).nth(k).cloned()
    }

    /// What Enter does to a row, in the person's language: the key row, the panel beside it and the actions column say
    /// the same (line 099). A row that opens a page says "open"; an action its own verb, which a list's choice and a
    /// value typed have none of: "choose" and "change".
    pub fn enter_word(&self, r: &model::Row) -> Option<String> {
        let word = if r.pick.is_some() && r.switch.is_none() {
            // a file to choose from the files' page (v0.174.1)
            "choose".to_string()
        } else if wall_screen(r) {
            // wallpaper's screens, each only a picture to see (group five, the words file): Enter views it in the
            // word F3 has elsewhere (enter_said makes a view "open" where a page opens too)
            return Some(spark_theme::lang::trc("hint", "view"));
        } else if self.row_opens(r) {
            "open".to_string()
        } else if let Some(t) = &r.tool {
            match step_verb(t).as_str() {
                "use" if crate::row_kind::of(r) == crate::row_kind::RowKind::Text => "change".to_string(),
                w => w.to_string(),
            }
        } else if let Some(sw) = &r.switch {
            return Some(spark_theme::lang::tr(if sw.on { "turn off" } else { "turn on" }));
        } else if r.back {
            // the one in use in an opened pick: Enter keeps it and goes back, calling nothing
            "choose".to_string()
        } else {
            return None;
        };
        Some(key_row::enter_said(&spark_theme::lang::trc("hint", &word)))
    }

    /// Whether Enter on a row goes to a page, as Enter on its pick does (a setting of names, a page to read); a row
    /// among no picks (found by its id) by its kind. A device's row that disconnects is drawn as one that goes, and
    /// Enter disconnects it.
    fn row_opens(&self, r: &model::Row) -> bool {
        if r.switch.is_some() {
            return false;
        }
        let picks = self.picks();
        match picks.iter().find(|it| !r.id.is_empty() && self.row_ref(it).is_some_and(|x| x.id == r.id)) {
            Some(it) => self.enter_opens(it),
            None => crate::row_kind::of(r) == crate::row_kind::RowKind::Goes || r.children.is_some(),
        }
    }

    /// A step's words in a list of steps: the provider's own ("move to a folder"), else its verb; the word for a page
    /// shown is view, everywhere.
    pub fn step_words(&self, call: &Call) -> String {
        spark_theme::lang::trc("hint", &step_verb(call))
    }

    /// The words of the k-th step shown (the tests read them).
    pub fn step_call_words(&self, k: usize) -> Option<String> {
        self.step_call(k).map(|c| self.step_words(&c))
    }

    /// The rows a step from the model or an undo is held to: the folder on screen when it is the
    /// provider's (the files: a path a row holds), else the provider's own rows.
    fn rows_for_gate(&self, p: usize) -> &Rows {
        match &self.folder {
            Some((fp, _, rows)) if *fp == p => rows,
            _ => &self.providers[p].rows,
        }
    }

    /// The Calendar: its months, then the reminders.
    pub fn is_calendar(&self) -> bool {
        self.view == View::Dest(CALENDAR_DEST)
    }

    /// Left and right: the calendar's month back or on; nothing elsewhere.
    pub fn month(&mut self, d: i32) {
        if self.is_calendar() {
            self.month_offset += d;
        }
    }
}

impl App {
    pub fn remember_target(&mut self) {
        if self.target.is_some() || !self.input.is_empty() || !self.in_list {
            return;
        }
        if let Some(Item::Row(p, r)) = self.picks().get(self.sel) {
            let row = &self.providers[*p].rows.rows[*r];
            if self.providers[*p].label != "files" {
                self.target = Some(Target {
                    view: self.view.clone(),
                    provider: *p,
                    id: row.id.clone(),
                    text: row.text.clone(),
                });
            }
        }
    }

    pub fn target_row(&self) -> Option<(usize, &crate::model::Row)> {
        let t = self.target.as_ref()?;
        let p = self.providers.get(t.provider)?;
        if self.view != t.view || !p.ready || p.dead.is_some() {
            return None;
        }
        p.rows.rows.iter().find(|r| r.id == t.id).map(|r| (t.provider, r))
    }

    pub fn target_label(&self) -> Option<String> {
        self.target.as_ref().map(|t| match self.target_row() {
            Some((_, r)) => format!("for: {}", r.text),
            None => format!("no longer available: {}", t.text),
        })
    }

    /// The pending request's reply, when it comes, belongs to nobody: a newer
    /// request, a row picked or Esc moved on.
    pub fn want_cancel(&mut self) {
        self.want_serial += 1;
        self.pending = None;
        if self.wait == Some(Work::Think) {
            self.wait = None;
        }
        self.filling = None;
        self.jobs
            .retain(|j| !matches!(j, Job::RunInput(Helper::Want(_) | Helper::Chat(_) | Helper::Fill(_), _, _)));
    }
}

/// The preview (#120): opened by F3 on a lit row, or by the preview step of its list of steps.
impl App {
    /// A key that moves the preview: in it, nothing typed, nothing asked, no control in focus.
    /// The file shown is one whose Enter gave home's own view: Enter there would only show it again.
    pub fn preview_enter_stays(&self) -> bool {
        self.preview
            .as_ref()
            .and_then(|pv| crate::files::path_of(pv.row()))
            .is_some_and(|p| self.viewed_here.contains(&p))
    }

    pub(crate) fn preview_key(&self) -> bool {
        self.view == View::Preview && self.input.is_empty() && self.mode == Mode::Normal && self.chip_focus.is_none() && self.staged.is_none()
    }

    /// The lit row's page, where it has one (#120; every kind of row since #169): the list it is in goes with it, so
    /// up and down go to the next of its kind; false where it has none.
    pub(crate) fn open_preview(&mut self) -> bool {
        if !self.in_list {
            return false;
        }
        let Some((p, row)) = self.lit_row() else { return false };
        self.preview_row(p, row)
    }

    // The current wallpaper has a preview even when the search line has the keys.
    // Do not light its row before go() records the original focus and scroll.
    fn open_theme_preview(&mut self) -> bool {
        let Some((p, row)) = crate::appearance::candidate(self) else { return false };
        self.preview_row(p, row.clone())
    }

    fn preview_row(&mut self, p: usize, row: model::Row) -> bool {
        if self.picking.is_some() || self.attaching.is_some() {
            return false;
        }
        let Some(it) = self.picks().get(self.sel).cloned() else { return false };
        let (place, rows): (String, Vec<model::Row>) = match it {
            Item::Folder(_) => match &self.folder {
                Some((_, _, rows)) => (rows.title.clone(), rows.rows.clone()),
                None => return false,
            },
            Item::Hit(_) => (
                section_name(&self.providers[p].label).to_lowercase(),
                self.hits.iter().filter(|(q, _)| *q == p).map(|(_, r)| r.clone()).collect(),
            ),
            _ => (section_name(&self.providers[p].label).to_lowercase(), self.providers[p].rows.rows.clone()),
        };
        let Some(mut pv) = Preview::new(p, &place, &rows, &row.id) else {
            return false;
        };
        if self.providers[p].label == "theme" {
            if crate::appearance::device(&self.view) || crate::appearance::gallery(&self.view) || matches!(self.view, View::Section(_)) {
                pv.origin = Some((self.picks(), self.sel, self.scroll, format!("page\u{1f}{:?}\u{1f}{}", self.view, self.input)));
            }
            if let Some(choice) = row.page.as_deref().and_then(|p| p.strip_prefix("spark-shell://theme/device/")) {
                // the machine's look is the sign-in's alone: lock and idle wear each person's own theme
                let mut page = row.clone();
                page.text = spark_theme::lang::tr("login screen");
                page.page = Some(format!("spark-shell://theme/device/sign-in/{choice}"));
                page.tool = None;
                pv.files = vec![page];
                pv.at = 0;
            }
            let viewed = &mut pv.files[pv.at];
            if crate::appearance::work_row(viewed) {
                viewed.text.clone_from(&place);
            } else if viewed.id == "theme:gallery:open" {
                if let Some(name) = viewed.columns.first() {
                    viewed.text.clone_from(name);
                }
            }
        }
        // The preview has its own empty prompt. Leave the theme filter in
        // place until go() saves it in the folder's normal prompt history.
        if pv.origin.is_none() {
            self.set_input(String::new());
        }
        self.preview = Some(pv);
        self.preview_pages = 1;
        self.go(View::Preview);
        self.read_page();
        true
    }

    /// The device preview is rendered to the shape of the focused output.
    /// A window move or rotation keeps the current surface and list position.
    pub fn refresh_device_preview(&mut self) -> bool {
        let Some(pv) = self.preview.as_mut() else { return false };
        if self.view != View::Preview || !pv.row().page.as_deref().is_some_and(|uri| uri.starts_with("spark-shell://theme/device/")) {
            return false;
        }
        pv.shown = None;
        self.read_page();
        true
    }

    /// The page on screen asked of its provider; the answer replaces what is shown.
    fn read_page(&mut self) {
        let Some(pv) = self.preview.as_mut() else { return };
        pv.asked = Instant::now();
        pv.failed = false;
        let (p, uri) = (pv.prov, pv.uri());
        if let Some(s) = self.server(p) {
            s.request("resources/read", json!({"uri": uri}), Kind::Page, mcp::T_READ);
        }
    }

    /// Up and down: the list's previous or next file.
    fn preview_file(&mut self, d: i32) {
        self.stop_sound();
        if self.preview.as_mut().is_some_and(|pv| pv.step_file(d)) {
            self.preview_pages = 1;
            self.read_page();
        }
    }

    /// The pages the file has: a picture's from its provider, a text's as drawn.
    fn pages(&self) -> usize {
        match self.preview.as_ref().and_then(|pv| pv.shown.as_ref()) {
            Some(pg) if pg.picture.is_some() => pg.pages,
            Some(_) => self.preview_pages.max(1),
            None => 1,
        }
    }

    /// Left and right: the page before or after; a picture's page is asked for, a text's is drawn.
    fn preview_page(&mut self, d: i32) {
        let pages = self.pages();
        let Some(pv) = self.preview.as_mut() else { return };
        pv.page = pv.page.min(pages);
        if pv.step_page(d, pages) && pv.shown.as_ref().is_some_and(|pg| pg.picture.is_some()) {
            self.read_page();
        }
    }

    /// A picture shown, the preview's zoom and turn apply to it.
    fn has_picture(&self) -> bool {
        self.preview.as_ref().and_then(|pv| pv.shown.as_ref()).is_some_and(|pg| pg.picture.is_some())
    }

    /// Zoomed: the arrows move the picture, and Esc fits it.
    pub fn zoomed(&self) -> bool {
        self.has_picture() && self.preview.as_ref().is_some_and(|pv| pv.zoom.is_some())
    }

    /// A key of the picture's, nothing typed: + (or =) and - zoom, 0 fits, < and > turn a quarter.
    /// False for any other key, or with no picture shown: the key is typed.
    fn preview_picture_key(&mut self, c: char) -> bool {
        if !self.preview_key() || !self.has_picture() {
            return false;
        }
        let Some(pv) = self.preview.as_mut() else { return false };
        match c {
            '+' | '=' => {
                pv.zoom_step(1);
            }
            '-' => {
                pv.zoom_step(-1);
            }
            '0' => pv.fit(),
            '<' => pv.rotate(-1),
            '>' => pv.rotate(1),
            _ => return false,
        }
        if pv.needs_full() {
            pv.full = true;
            self.read_page();
        }
        true
    }

    /// Ctrl and the wheel, or a key: a zoom stop in or out.
    pub fn preview_zoom(&mut self, d: i32) {
        self.preview_picture_key(if d > 0 { '+' } else { '-' });
    }

    /// A drag or the wheel on a zoomed picture: it moves, by box pixels.
    pub fn preview_drag(&mut self, dx: f64, dy: f64) {
        if let Some(pv) = self.preview.as_mut().filter(|pv| pv.zoom.is_some() && pv.px.0 > 0) {
            pv.pan(-dx / pv.px.0 as f64, -dy / pv.px.1 as f64);
        }
    }

    /// The wheel in a preview: with Ctrl a zoom stop; on a zoomed picture it moves it; else a page.
    pub fn preview_wheel(&mut self, d: i32, ctrl: bool) {
        if ctrl {
            self.preview_zoom(-d);
        } else if self.zoomed() {
            self.preview_pan(0.0, d as f64);
        } else if !self.preview.as_ref().and_then(|pv| pv.shown.as_ref()).is_some_and(|pg| pg.sound.is_some()) {
            self.preview_page(d);
        }
    }

    /// The arrows on a zoomed picture: it moves a quarter of what is shown.
    fn preview_pan(&mut self, dx: f64, dy: f64) {
        if let Some(pv) = self.preview.as_mut() {
            pv.pan(dx * preview::PAN, dy * preview::PAN);
        }
    }

    /// What the view waits for, said on the message's row with the march, as an app opening is: a file's page on its
    /// way, once the wait is felt, so a quick one never flashes it (#122); a long sound's waveform still being drawn
    /// aside (#124). None where nothing is waited for, and for a page that did not come.
    pub fn view_wait(&self) -> Option<String> {
        let pv = self.preview.as_ref().filter(|_| self.view == View::Preview)?;
        match &pv.shown {
            None if !pv.failed && pv.asked.elapsed() >= crate::ui::LAUNCH_FELT => Some(spark_theme::lang::trf("loading %s", &pv.row().text)),
            Some(pg) if pg.sound.is_some() && pv.heard.is_none() => Some(spark_theme::lang::tr("drawing the waveform")),
            _ => None,
        }
    }

    /// The page shown plays: a sound, or a video (#151).
    pub fn preview_plays(&self) -> bool {
        self.preview.as_ref().and_then(|pv| pv.shown.as_ref()).is_some_and(|pg| pg.play.is_some())
    }

    /// A sound or a video `d` seconds back or ahead of where it is, playing on where it played (#151).
    fn preview_seek_by(&mut self, d: f64) {
        let Some(pv) = &self.preview else { return };
        let Some(pg) = pv.shown.as_ref() else { return };
        let (Some(play), len) = (pg.play.clone(), pg.seconds) else { return };
        let at = (pv.position(Instant::now()) + d).clamp(0.0, len.max(0.0));
        if pv.playing.is_some() {
            self.play_from(play, at);
        } else if let Some(pv) = self.preview.as_mut() {
            pv.played = at;
        }
    }

    /// A sound or a video: Space plays it from where it is, or pauses it there; a video with no player here plays in
    /// its app (#151).
    fn preview_play_pause(&mut self) {
        let Some(pv) = &self.preview else { return };
        let Some(play) = pv.shown.as_ref().and_then(|pg| pg.play.clone()) else {
            return;
        };
        if pv.playing.is_some() {
            return self.stop_sound();
        }
        let len = pv.shown.as_ref().map(|pg| pg.seconds).unwrap_or(0.0);
        let at = if len > 0.0 && pv.played >= len { 0.0 } else { pv.played };
        self.play_from(play, at);
    }

    /// A sound from a share of its length: a click on its waveform, Home back to the start.
    pub fn preview_seek(&mut self, share: f64) {
        let Some(pv) = &self.preview else { return };
        let Some(pg) = pv.shown.as_ref().filter(|pg| pg.sound.is_some()) else {
            return;
        };
        let (Some(play), len) = (pg.play.clone(), pg.seconds) else { return };
        let at = (share.clamp(0.0, 1.0) * len).max(0.0);
        if pv.playing.is_some() {
            self.play_from(play, at);
        } else if let Some(pv) = self.preview.as_mut() {
            pv.played = at;
        }
    }

    fn play_from(&mut self, mut play: Call, at: f64) {
        let Some(pv) = self.preview.as_mut() else { return };
        let (p, text) = (pv.prov, pv.row().text.clone());
        if pv.shown.as_ref().is_none_or(|pg| pg.stop.is_none()) {
            // a video plays in its app: a step like any, its window the receipt
            return self.pick_step(p, play, &text);
        }
        play.arguments.insert("at".into(), json!((at * 10.0).round() / 10.0));
        // a video: the box its frame was drawn in, where the player is laid (#125)
        if pv.shown.as_ref().is_some_and(|pg| pg.sound.is_none()) {
            if let Some((x, y, w, h)) = pv.frame {
                for (k, v) in [("x", x), ("y", y), ("w", w), ("h", h)] {
                    play.arguments.insert(k.into(), json!(v));
                }
            }
        }
        pv.played = at;
        pv.playing = Some(Instant::now());
        self.transport(p, play);
    }

    /// A sound's play or stop: a key of the preview's, as the Calendar's arrows are, so it says no turn
    /// in the exchange; held to its tool's schema, audited as every step is, and a refusal said.
    fn transport(&mut self, p: usize, call: Call) {
        let step = Step {
            contract: None,
            prov: p,
            call: call.clone(),
            who: Who::Person,
            line: String::new(),
            typed: false,
        };
        if self.tool_of(&step).is_none_or(|t| self.risky(t)) {
            return self.refuse(&spark_theme::lang::tr("this is not offered here now"));
            // a preview's key runs no tool that needs its question
        }
        if let Err(e) = self.checked(&step) {
            return self.refuse(&e);
        }
        let params = json!({"name": call.name, "arguments": Value::Object(call.arguments.clone())});
        if let Some(n) = self.server(p).and_then(|s| s.request("tools/call", params, Kind::Quiet, mcp::T_CALL)) {
            self.quiet.push((n, p, call));
        }
    }

    /// Each running timer's time left said again as its seconds pass (#a5-timer): the provider sends the end, and
    /// the row's column counts down to it, as the bar does; at the end the provider's rows are read again, and say it
    /// ended. True when a row's words changed.
    pub fn count_down(&mut self) -> bool {
        self.count_down_at(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_secs()))
    }

    /// count_down at `now`, in seconds since the epoch.
    pub fn count_down_at(&mut self, now: u64) -> bool {
        let mut changed = false;
        for p in self.providers.iter_mut() {
            for r in p.rows.rows.iter_mut() {
                if let Some(since) = r.since {
                    // the provider's words end with the time run, "stopwatch 05:09": that time said again
                    let clock = stopwatch_clock(now.saturating_sub(since));
                    let said = match r.text.rsplit_once(' ') {
                        Some((words, _)) => format!("{words} {clock}"),
                        None => clock,
                    };
                    if r.text != said {
                        r.text = said;
                        changed = true;
                    }
                }
                let Some(until) = r.until else { continue };
                let said = time_left(until.saturating_sub(now));
                if r.columns.first() != Some(&said) {
                    r.columns = vec![said];
                    changed = true;
                }
                if now >= until {
                    r.until = None;
                    p.dirty = true;
                }
            }
        }
        changed
    }

    /// The rows on screen that watch work going on apart (#a4-archive-jobs): about once a second the first of them
    /// is asked how its work stands, one question at a time, and its answer reads the page again. Its provider
    /// must offer the tool, as for any step.
    fn watch_rows(&mut self, now: Instant) {
        if self.watching.is_some() || self.watched.is_some_and(|t| now.saturating_duration_since(t) < WATCH_EVERY) {
            return;
        }
        let rows = match &self.view {
            View::Folder(p, uri) => match &self.folder {
                Some((fp, fu, rows)) if fp == p && fu == uri => Some((*p, rows)),
                _ => None,
            },
            View::Section(p) => Some((*p, &self.providers[*p].rows)),
            _ => None,
        };
        let Some((p, call)) = rows.and_then(|(p, rows)| rows.rows.iter().find_map(|r| r.watch.clone()).map(|c| (p, c))) else {
            return;
        };
        if !self.providers[p].tools.iter().any(|t| t.name == call.name) {
            return;
        }
        self.watched = Some(now);
        let params = json!({"name": call.name, "arguments": Value::Object(call.arguments)});
        if let Some(n) = self.server(p).and_then(|s| s.request("tools/call", params, Kind::Watch, mcp::T_CALL)) {
            self.watching = Some((n, p));
        }
    }

    /// A video playing over its frame stops where it is: a click raises the dialog over the player, a new
    /// size moves the frame (#125).
    pub fn stop_video(&mut self) {
        if self
            .preview
            .as_ref()
            .is_some_and(|pv| pv.playing.is_some() && pv.shown.as_ref().is_some_and(|pg| pg.sound.is_none()))
        {
            self.stop_sound();
        }
    }

    /// A sound playing here stops where it is: leaving its file, leaving the preview, Right again.
    pub(crate) fn stop_sound(&mut self) {
        let now = Instant::now();
        let Some(pv) = self.preview.as_mut() else { return };
        if pv.playing.is_none() {
            return;
        }
        pv.played = pv.position(now);
        pv.playing = None;
        let Some(stop) = pv.shown.as_ref().and_then(|pg| pg.stop.clone()) else {
            return;
        };
        let p = pv.prov;
        self.transport(p, stop);
    }

    /// The preview's key row, nothing typed, each key whole where the row has room, in this order:
    /// open, back (fit, zoomed), the files (move, zoomed), the pages or play, zoom, turn. The about
    /// lists them all.
    fn preview_hint(&self, pages: usize) -> Vec<key_row::Part> {
        let pv = self.preview.as_ref();
        let shown = pv.and_then(|pv| pv.shown.as_ref());
        // the shared keys first, in the same places on every file and in every state (loading, zoomed); the
        // file's own after them, so a click never lands on another key when the file or the state changes
        // (#166). A word that changes keeps its width: Fit is Back's, Play is Pause's.
        let zoomed = self.zoomed();
        // the page's own keys, or the last page's while the next file's is on its way: the row never
        // blinks between files (#166)
        let own = shown.map(crate::preview::Keys::of).or_else(|| pv.and_then(|pv| pv.keys));
        let device = pv.is_some_and(|pv| pv.row().id.starts_with("theme:device:"));
        let mut keys: Vec<(&str, Vec<HintKey>)> = vec![(if zoomed { "Fit " } else { "Back" }, vec![HintKey::Escape])];
        if zoomed {
            keys.push(("Move", vec![HintKey::Left, HintKey::Up, HintKey::Down, HintKey::Right]));
        } else if pv.is_some_and(|pv| pv.files.len() > 1) {
            keys.push((
                if device {
                    "Screen"
                } else {
                    pv.map(|pv| thing_of(&self.providers[pv.prov].label)).unwrap_or("File")
                },
                vec![HintKey::Up, HintKey::Down],
            ));
        }
        // what Enter does to the thing shown, in its tool's word (Open an app, Connect a network); nothing where it has no tool
        if let Some(t) = pv.filter(|pv| self.providers[pv.prov].label != "theme").and_then(|pv| pv.row().tool.as_ref()) {
            keys.push((verb_of(&t.name), vec![HintKey::Enter]));
        }
        if self.notes_floor.is_some() && self.picking.is_none() && self.attaching.is_none() && pv.is_some_and(|p| crate::files::checkable(p.row())) {
            keys.push(("Select", vec![HintKey::Select]));
        } else if !zoomed && own.is_some_and(|k| k.play) {
            // a player's keys: Space plays and pauses, the arrows seek (#151)
            keys.push((
                if pv.is_some_and(|pv| pv.playing.is_some()) { "Pause" } else { "Play " },
                vec![HintKey::Char(' ')],
            ));
            keys.push(("Seek", vec![HintKey::Left, HintKey::Right]));
        }
        if !zoomed && own.is_some_and(|k| if k.picture { k.pages > 1 } else { pages > 1 }) {
            keys.push(("Page", vec![HintKey::Left, HintKey::Right]));
        }
        if !device && own.is_some_and(|k| k.picture) {
            keys.push(("Zoom", vec![HintKey::Char('+'), HintKey::Char('-')]));
            keys.push(("Turn", vec![HintKey::Char('<'), HintKey::Char('>')]));
        }
        let room = self.col_w().saturating_sub(4) as usize;
        let mut v: Vec<key_row::Part> = vec![];
        let mut used = 0;
        for (w, k) in keys {
            let k = key_row::Part::Keys(k);
            let need = if v.is_empty() { 0 } else { 3 } + cells(w) + 1 + cells(&k.said().0) + 2;
            if used + need > room {
                break;
            }
            if !v.is_empty() {
                v.push(key_row::Part::Gap);
            }
            v.push(key_row::Part::Words(format!("{} ", w)));
            v.push(k);
            used += need;
        }
        v
    }
}

/// The transitions (#122): the dialog opens with one, waits with one, and closes with one.
impl App {
    /// The header's minimize (v0.134.3): the dialog's window to the pad, as Super+Down twice puts it there, by
    /// spark-shell's own verb run aside and never waited on. Nothing in the dialog changes, so it comes back as it
    /// was; a refusal says why the window stays.
    pub fn minimize(&mut self) {
        if self.cfg.spark_shell.is_empty() {
            return self.refuse(&spark_theme::lang::tr("minimize needs spark-shell, and this dialog was started without it"));
        }
        self.jobs.push(Job::Run(
            Helper::Minimize,
            vec![self.cfg.spark_shell.clone(), "desktop".into(), "window".into(), "min".into()],
        ));
    }

    /// The window closes: with the close playing first where the transitions are loaded (Esc, the x).
    pub fn close_window(&mut self) {
        self.undock();
        // files being copied, moved or trashed: the x stops the batch and the dialog stays; the next x closes
        if self.files_stop_batch() {
            return;
        }
        if self.films {
            self.motion = Some((Reel::Close, Instant::now()));
            self.in_list = false;
        } else {
            self.quit = Some(0);
        }
    }

    /// A key or a click: the open stops where it is, and the key does what it does.
    pub fn cut_motion(&mut self) {
        if matches!(self.motion, Some((Reel::Open, _))) {
            self.motion = None;
        }
    }

    /// The home has its rows: every provider has answered, or stopped.
    pub fn home_ready(&self) -> bool {
        self.providers.iter().all(|p| p.ready || p.dead.is_some())
    }

    /// The transition moved on: the open ends in the home, rows still read showing the glyph family's bar; the
    /// close ends in the window going. `open` and `close` are how long they play.
    pub fn follow_motion(&mut self, now: Instant, open: u128, close: u128) {
        let Some((reel, since)) = self.motion else { return };
        let ms = now.duration_since(since).as_millis();
        match reel {
            Reel::Open if ms >= open => self.motion = None,
            Reel::Close if ms >= close => self.quit = Some(0),
            _ => {}
        }
    }
}

/// A folder's read by the dialog, the one reader that shows a job's receipt: it asks for it (_meta.told), so a read by
/// anyone else leaves it to be shown here (red, #175).
pub(crate) fn folder_read(uri: &str) -> Value {
    json!({"uri": uri, "_meta": {"told": true}})
}

#[cfg(test)]
mod pick_start_tests {
    use super::*;

    #[test]
    fn a_user_dirs_line_names_a_folder_under_home_or_a_whole_path() {
        let text =
            "# comment\nXDG_DOWNLOAD_DIR=\"$HOME/downloads\"\nXDG_PICTURES_DIR=\"$HOME/art/\"\nXDG_VIDEOS_DIR=\"/mnt/films\"\nXDG_MUSIC_DIR=\"$HOME/../x\"\n";
        assert_eq!(user_dir(text, "XDG_PICTURES_DIR", "/srv/ada").as_deref(), Some("/srv/ada/art"));
        assert_eq!(user_dir(text, "XDG_VIDEOS_DIR", "/srv/ada").as_deref(), Some("/mnt/films"));
        assert_eq!(user_dir(text, "XDG_MUSIC_DIR", "/srv/ada"), None, "no way up");
        assert_eq!(user_dir(text, "XDG_DESKTOP_DIR", "/srv/ada"), None);
    }

    #[test]
    fn a_pick_starts_in_the_folder_for_its_kind_where_home_has_one() {
        assert_eq!(pick_start(&["txt".into()], "spark-shell://files/rows/x"), None, "no folder for the kind");
        assert_eq!(pick_start(&[], "spark-shell://files/rows/x"), None);
        // a root that is not the home folder is left as it is
        assert_eq!(pick_start(&["png".into()], "spark-shell://files/rows/aG9tZQ"), None);
    }
}

#[cfg(test)]
mod said_row_tests {
    use super::*;

    fn row(id: &str, text: &str, group: &str) -> model::Row {
        let text = format!(r#"{{"title":"t","rows":[{{"id":"{id}","text":"{text}","group":"{group}"}}]}}"#);
        model::rows(&text).unwrap().rows.remove(0)
    }

    /// A task's key is found in every language (December review, dialog-rest-3): the row says its words in the
    /// person's language, the task holds them in English.
    #[test]
    fn a_task_finds_its_key_row_in_the_persons_language() {
        let shout = |w: &str| w.to_uppercase();
        let said = row("about:key:0", "MINIMIZE THE WINDOW", "windows");
        assert!(key_row_is(&said, "minimize the window", &shout));
        assert!(!key_row_is(&said, "lock the screen", &shout));
        assert!(!key_row_is(&said, "minimize the window", &|w| w.to_string()), "the English words alone miss it");
        assert!(key_row_is(&row("about:key:0", "minimize the window", "windows"), "minimize the window", &|w| w.to_string()));
    }

    /// Home counts the saved layouts in every language: by the group as the row says it, or by the row's id.
    #[test]
    fn a_saved_layout_is_one_in_the_persons_language() {
        let shout = |w: &str| w.to_uppercase();
        assert!(saved_layout(&row("layout:writing", "writing", "LAYOUTS"), &shout));
        assert!(saved_layout(&row("layout:open writing", "writing", "another word"), &shout));
        assert!(!saved_layout(&row("layout:add stat", "stat", "ALSO OPEN"), &shout));
        assert!(saved_layout(&row("layout:writing", "writing", "layouts"), &|w| w.to_string()));
    }
}

/// A setting muted now (rule B 5): its step or its switch stands, dimmed, and nothing sets it.
fn muted_setting(r: &model::Row) -> bool {
    r.muted && (r.step.is_some() || r.switch.is_some())
}
