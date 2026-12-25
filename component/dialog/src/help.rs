//! Help's content, as data (#a4-help): the parts of the page in their order, the dialog's keys by the actions that
//! hold them (the label is the binding in use, looked up when drawn, never written here), the page each subject is
//! for, and the tasks and the checks that open a page. Group and words are English here, the catalog's keys; they
//! are translated where they are drawn, so a group is matched by its English name in every language.

use crate::app::HintKey;
use crate::display::screens::Side;
use crate::files::SortBy;

/// The parts of help, in the order the page shows them.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Part {
    /// The keys of the page help was opened from, under one line on what that page is for.
    Page,
    Keys,
    Voice,
    Pointer,
    Tasks,
    Trouble,
    Docs,
}

impl Part {
    /// The part's heading, the catalog's key.
    pub fn heading(self) -> &'static str {
        match self {
            Part::Page => "this page",
            Part::Keys => "keys",
            Part::Voice => "voice",
            Part::Pointer => "mouse and touch",
            Part::Tasks => "common tasks",
            Part::Trouble => "when something is wrong",
            Part::Docs => "documentation",
        }
    }
}

/// Where a row of help leads: a page of the dialog, help's own voice part, or the clone's README.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Go {
    /// Help's own voice part: voice has no page of its own (#a4-help-rework).
    Voice,
    Apps,
    Files,
    /// The windows and the screens: where a window is moved, and where a screenshot is taken.
    Windows,
    Calendar,
    /// A provider's section, by its label.
    Section(&'static str),
    /// What runs, and what it takes: the system's running list.
    Running,
    Readme,
}

/// A key of the dialog's: what you do, and the actions whose keys do it, drawn together.
pub struct Key {
    pub group: &'static str,
    pub words: &'static str,
    pub actions: Vec<HintKey>,
}

/// The key a task is done with, where it is one key (#a4-help-rework): the dialog's own action, a desktop key by its
/// words in the about provider's rows, or the key that talks.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Keyed {
    Dialog(HintKey),
    Desktop(&'static str),
    Voice,
}

/// A row that opens a page: its group among the tasks, its words, where it leads, and its key where it is one.
pub struct Open {
    pub part: Part,
    pub group: &'static str,
    pub words: &'static str,
    pub go: Go,
    pub key: Option<Keyed>,
}

/// The README of the installed clone, read by help itself under the install's folder: a fixed name, never one a
/// provider, the catalog or a config gives.
pub const README: &str = "README.md";

/// The dialog's own keys, by subject. A subject that names a page is that page's part when help opens from it.
pub fn keys() -> Vec<Key> {
    let k = |group, words, actions: &[HintKey]| Key {
        group,
        words,
        actions: actions.to_vec(),
    };
    let sort = [SortBy::Name, SortBy::Kind, SortBy::Date, SortBy::Size].map(HintKey::Sort);
    let up_down = [Side::Above, Side::Below].map(HintKey::Place);
    vec![
        k("general", "open the selected row", &[HintKey::Enter]),
        k("general", "go back or close", &[HintKey::Escape]),
        k("general", "ask spark", &[HintKey::Ask]),
        k("general", "new line in the prompt", &[HintKey::Newline]),
        k("general", "open or close the conversation", &[HintKey::Conversation]),
        k("general", "move between attach, model, talk", &[HintKey::Tab]),
        k("general", "view the selected row", &[HintKey::View]),
        k("general", "show actions", &[HintKey::Actions]),
        k("general", "rename the selected row", &[HintKey::Rename]),
        k("general", "remove the selected row", &[HintKey::Trash, HintKey::Delete]),
        k("general", "scroll by page", &[HintKey::PageUp, HintKey::PageDown]),
        k("general", "quit", &[HintKey::Quit]),
        k("general", "help for the page you are on", &[HintKey::Help]),
        k("files", "select a file for copy, move or trash", &[HintKey::Select]),
        k("files", "select all", &[HintKey::SelectAll]),
        k("files", "deselect all", &[HintKey::DeselectAll]),
        k("files", "open in its app", &[HintKey::Open]),
        k("files", "copy", &[HintKey::Copy]),
        k("files", "move", &[HintKey::Move]),
        k("files", "new folder", &[HintKey::New]),
        k("files", "move to trash", &[HintKey::Trash]),
        k("files", "copy path", &[HintKey::CopyPath]),
        k("files", "compress to a zip", &[HintKey::Compress]),
        k("files", "open or switch panes", &[HintKey::Pane]),
        k("files", "sort by name, kind, date, size", &sort),
        k("view", "zoom in, zoom out, fit", &[HintKey::Char('+'), HintKey::Char('-'), HintKey::Char('0')]),
        k("view", "previous page, next page", &[HintKey::Char('<'), HintKey::Char('>')]),
        k("notes", "new note", &[HintKey::New]),
        k("calendar", "new reminder", &[HintKey::New]),
        k("calendar", "the month before or after", &[HintKey::Left, HintKey::Right]),
        k("apps", "move the lit app's category up or down", &up_down),
        k("bar", "move the lit module or its group", &up_down),
        k("bar", "open the lit module's own settings", &[HintKey::Open]),
        k(
            "display",
            "move the lit screen beside another",
            &[Side::Left, Side::Right, Side::Above, Side::Below].map(HintKey::Place),
        ),
    ]
}

/// What a page with keys of its own is for: the line over its keys when help opens from it.
pub fn purpose(group: &str) -> Option<&'static str> {
    Some(match group {
        "files" => "your folders and files: open, copy, move and trash them",
        "view" => "one file, as large as the window",
        "notes" => "the notes you keep",
        "calendar" => "the month and your reminders",
        "apps" => "the apps on this computer, by category",
        "bar" => "the bar's modules and their order",
        "display" => "your screens: their size, scale and place",
        _ => return None,
    })
}

/// Voice, where it is set up: how to start and stop it and where the words go; the first two wear the key that talks.
pub fn voice() -> [(&'static str, bool); 3] {
    [
        ("hold the key and talk: the words go to the window in use", true),
        ("let the key go: the words stop", true),
        ("move to another window: nothing more is typed", false),
    ]
}

/// The pointer and touch: what each does, in words (no key: these are no bindings).
pub fn pointer() -> Vec<(&'static str, &'static str)> {
    vec![
        (
            "click",
            "open the row under it; a file, a window or a copied entry is lit first, and a second click opens it",
        ),
        ("right click", "show the actions of the row under it"),
        ("tap", "as a click"),
        ("scroll", "move through the list or the page"),
        ("drag", "move a window by its title, or a module of the bar"),
        ("touch keypad", "the keys on the screen when no keyboard is there"),
    ]
}

/// The tasks, the checks and the documentation, each a page Enter opens. The tasks come in the groups a person
/// thinks in, in the words GNOME, KDE, macOS and Windows use for them (#a4-help-rework, the founder's list).
pub fn opens() -> Vec<Open> {
    let task = |group, words, go| Open {
        part: Part::Tasks,
        group,
        words,
        go,
        key: None,
    };
    let keyed = |group, words, go, key| Open {
        part: Part::Tasks,
        group,
        words,
        go,
        key: Some(key),
    };
    let check = |words, go| Open {
        part: Part::Trouble,
        group: "",
        words,
        go,
        key: None,
    };
    let (apps, files, connect, look, sound, time, words, machine) = (
        "apps and windows",
        "files",
        "connect",
        "look",
        "sound and screen",
        "time and notes",
        "words",
        "the machine",
    );
    vec![
        task(apps, "open an app", Go::Apps),
        task(apps, "switch between windows", Go::Windows),
        task(apps, "move a window to another screen", Go::Windows),
        keyed(
            apps,
            "place a window at a half or a quarter",
            Go::Windows,
            Keyed::Desktop("place the window at a half, then a quarter, then minimize it"),
        ),
        keyed(
            apps,
            "send a window to the pad and bring it back",
            Go::Windows,
            Keyed::Desktop("minimize the window"),
        ),
        task(files, "copy or move a file", Go::Files),
        keyed(files, "select several files", Go::Files, Keyed::Dialog(HintKey::Select)),
        task(files, "extract or compress an archive", Go::Files),
        task(files, "bring a file back from the trash", Go::Files),
        task(files, "find a file by its name or by what it says", Go::Files),
        task(connect, "join a Wi-Fi network", Go::Section("wifi")),
        task(connect, "pair a Bluetooth device", Go::Section("bt")),
        task(connect, "connect a VPN", Go::Section("vpn")),
        task(connect, "open a network drive", Go::Section("storage")),
        task(connect, "add a printer", Go::Section("printers")),
        task(connect, "scan a page", Go::Section("scanners")),
        task(look, "change the theme", Go::Section("theme")),
        task(look, "change the wallpaper", Go::Section("theme")),
        task(look, "make text bigger or smaller", Go::Section("theme")),
        task(look, "arrange the bar", Go::Section("bar")),
        task(sound, "change the volume or pick the speakers", Go::Section("output")),
        task(sound, "pick the microphone", Go::Section("microphone")),
        task(sound, "set the brightness", Go::Section("display")),
        task(sound, "arrange a second screen", Go::Section("display")),
        keyed(sound, "take a screenshot", Go::Windows, Keyed::Desktop("capture the screen")),
        task(time, "set a reminder", Go::Calendar),
        task(time, "write a note", Go::Section("notes")),
        task(time, "see the calendar", Go::Calendar),
        keyed(words, "type with your voice", Go::Voice, Keyed::Voice),
        task(words, "find something you copied", Go::Section("clipboard")),
        keyed(
            words,
            "show the on-screen keyboard",
            Go::Section("keyboard"),
            Keyed::Desktop("put the keyboard on the bar"),
        ),
        keyed(machine, "lock the screen", Go::Section("power"), Keyed::Desktop("lock the screen")),
        task(machine, "log out or power off", Go::Section("power")),
        task(machine, "add an account", Go::Section("accounts")),
        task(machine, "save a password", Go::Section("passwords")),
        task(machine, "update spark-shell", Go::Section("system")),
        check("no sound: check the output and its level", Go::Section("output")),
        check("no network: check the wire or the Wi-Fi", Go::Section("lan")),
        check("a screen is wrong: check its size, scale and place", Go::Section("display")),
        check("the bar is missing: check that it is shown", Go::Section("bar")),
        check("voice does not hear: check the microphone and its level", Go::Section("microphone")),
        check("the desktop is slow: see what runs and what it takes", Go::Running),
        Open {
            part: Part::Docs,
            group: "",
            words: "read the README",
            go: Go::Readme,
            key: None,
        },
    ]
}

/// The page a key's subject belongs to, where it has one (#a4-help-rework): a key row of such a subject opens it; the
/// general keys, the prompt's, the view's and the desktop's own are reference.
pub fn subject_page(group: &str) -> Option<Go> {
    Some(match group {
        "files" => Go::Files,
        "notes" => Go::Section("notes"),
        "calendar" => Go::Calendar,
        "apps" => Go::Apps,
        "bar" => Go::Section("bar"),
        "display" => Go::Section("display"),
        "windows" | "workspaces" => Go::Windows,
        _ => return None,
    })
}

/// How many of the page's own keys "this page" shows before its row to all of them (#a4-help-rework).
pub const PAGE_KEYS: usize = 6;

/// The most of the README help reads: more is cut, and the view says so.
pub const README_MOST: usize = 1 << 20;

/// The README as help shows it (#a4-help): its first README_MOST bytes, invalid UTF-8 replaced, and every control
/// character dropped but the newline and the tab, so an escape sequence in it reaches no terminal: it is plain text.
pub fn readme_lines(bytes: &[u8]) -> Vec<String> {
    let text = String::from_utf8_lossy(&bytes[..bytes.len().min(README_MOST)]);
    let clean: String = text.chars().filter(|c| !c.is_control() || *c == '\n' || *c == '\t').collect();
    let mut lines: Vec<String> = clean.lines().map(|l| l.replace('\t', "    ")).collect();
    if bytes.len() > README_MOST {
        lines.push(String::new());
        lines.push(spark_theme::lang::tr("the README is longer: its first megabyte is shown"));
    }
    lines
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_readme_is_plain_text_whatever_it_holds() {
        let lines = readme_lines(b"# spark-shell\n\x1b[31mred\x1b[0m and \x1b]0;title\x07 a\tb\xff end\r\n");
        assert_eq!(
            lines,
            ["# spark-shell", "[31mred[0m and ]0;title a    b\u{fffd} end"],
            "no escape reaches the screen"
        );
        let long = vec![b'a'; README_MOST + 10];
        let lines = readme_lines(&long);
        assert_eq!(lines[0].len(), README_MOST);
        assert_eq!(lines.last().unwrap(), "the README is longer: its first megabyte is shown");
    }

    #[test]
    fn help_writes_no_key_label() {
        // every key help shows is the binding in use: no label is written in help's data
        let source = include_str!("help.rs");
        let data = &source[..source.find("#[cfg(test)]").unwrap()];
        for label in [
            "\"F1\"",
            "\"F2\"",
            "\"F8\"",
            "\"Esc\"",
            "\"Enter\"",
            "\"Ctrl+",
            "\"Alt+",
            "\"Space\"",
            "\"Tab\"",
        ] {
            assert!(!data.contains(label), "a key label written in help: {label}");
        }
    }

    #[test]
    fn every_task_and_check_leads_somewhere_and_the_readme_is_a_fixed_name() {
        let opens = opens();
        assert_eq!(opens.iter().filter(|o| o.part == Part::Tasks).count(), 36);
        assert!(
            opens.iter().filter(|o| o.part == Part::Tasks).all(|o| !o.group.is_empty()),
            "every task in a group"
        );
        assert_eq!(opens.iter().filter(|o| o.part == Part::Trouble).count(), 6);
        assert_eq!(opens.iter().filter(|o| o.go == Go::Readme).count(), 1);
        assert_eq!(README, "README.md");
    }
}
