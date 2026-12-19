//! A test's view of the dialog (the force quit proof, #279): where it is and what is lit, never what it says.
//! Off unless SPARK_SHELL_TEST_STATE=1, which only a test sets; never for root. When on, each change is written to
//! $XDG_RUNTIME_DIR/spark-dialog.test-state, 0600, by a new file renamed over the old. Nothing is written when that
//! folder is unset, not a real folder or not the user's own.
//!
//! The file, one key=value a line, in this order:
//!   view=home | apps | help | readme | chat | about | models | talk | connections | preview | steps | panel
//!        | dest:NAME (a home place: apps, files, workspaces, notes, calendar, settings, system, help, ...)
//!        | section:LABEL | folder:LABEL, plus :PAGE for system's own pages (running, software, ...)
//!        | found:KIND (places, apps, files, notes, ...)
//!   depth=N        the views behind this one (Esc goes back through them)
//!   rows=N         the rows that can be lit (the row's actions while F9's panel is open)
//!   lit=N | none   the lit row's index, as the window lights it
//!   state=ready | loading
//!   mode=normal | question | listening
//!   focus=list | line
//! Never a row's words, a folder's path, the line's words, a draft, a reply or the clipboard.
use std::fs::OpenOptions;
use std::io::Write;
use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
use std::path::{Path, PathBuf};

/// The variable a test sets.
pub const VAR: &str = "SPARK_SHELL_TEST_STATE";
/// The file's name in the runtime folder.
pub const NAME: &str = "spark-dialog.test-state";
/// The read record's name beside it (#378): a line a section read sent, answered or timed out, as
/// `MS WHAT LABEL ID SINCE` (wall-clock ms, sent | answered | answered-late | timeout | timeout-old | updated, the
/// section's label, the request's id, ms since its last read was sent).
pub const READS: &str = "spark-dialog.test-reads";

/// What a test reads: structure only.
#[derive(Clone, Debug, PartialEq)]
pub struct State {
    pub view: String,
    pub depth: usize,
    pub rows: usize,
    pub lit: Option<usize>,
    pub ready: bool,
    pub mode: &'static str,
    pub list: bool,
}

impl State {
    pub fn text(&self) -> String {
        format!(
            "view={}\ndepth={}\nrows={}\nlit={}\nstate={}\nmode={}\nfocus={}\n",
            self.view,
            self.depth,
            self.rows,
            self.lit.map_or("none".to_string(), |n| n.to_string()),
            if self.ready { "ready" } else { "loading" },
            self.mode,
            if self.list { "list" } else { "line" },
        )
    }
}

/// A name the file may carry: a short word of lowercase letters, digits, - and _; anything else is "other".
pub fn word(s: &str) -> String {
    if !s.is_empty() && s.len() <= 32 && s.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-' || b == b'_') {
        s.to_string()
    } else {
        "other".to_string()
    }
}

/// Where the file goes, when the hook is on: the runtime folder, when it is a real folder of this user's.
pub fn path_for(on: Option<&str>, euid: u32, runtime: Option<&Path>) -> Option<PathBuf> {
    if on != Some("1") || euid == 0 {
        return None;
    }
    let dir = runtime.filter(|d| d.is_absolute())?;
    let meta = std::fs::symlink_metadata(dir).ok()?;
    (meta.is_dir() && meta.uid() == euid).then(|| dir.join(NAME))
}

/// The writer: its file, and the last text written, so an unchanged state writes nothing.
pub struct Hook {
    file: Option<PathBuf>,
    last: String,
}

impl Hook {
    /// From this process's environment, read once at the start.
    pub fn from_env() -> Hook {
        let on = std::env::var(VAR).ok();
        let runtime = std::env::var_os("XDG_RUNTIME_DIR").map(PathBuf::from);
        Hook {
            file: path_for(on.as_deref(), unsafe { libc::geteuid() }, runtime.as_deref()),
            last: String::new(),
        }
    }

    pub fn at(file: Option<PathBuf>) -> Hook {
        Hook { file, last: String::new() }
    }

    pub fn on(&self) -> bool {
        self.file.is_some()
    }

    /// LINES added to the read record beside the state file (#378), made 0600 and never through a link.
    pub fn append(&self, lines: &[String]) {
        let Some(file) = &self.file else { return };
        if lines.is_empty() {
            return;
        }
        let opened = OpenOptions::new()
            .append(true)
            .create(true)
            .mode(0o600)
            .custom_flags(libc::O_NOFOLLOW)
            .open(file.with_file_name(READS));
        if let Ok(mut f) = opened {
            let _ = f.write_all((lines.join("\n") + "\n").as_bytes());
        }
    }

    /// The state written, when it changed.
    pub fn write(&mut self, state: &State) {
        let Some(file) = &self.file else { return };
        let text = state.text();
        if text == self.last {
            return;
        }
        if put(file, &text).is_ok() {
            self.last = text;
        }
    }
}

/// TEXT at FILE: a new file beside it (0600, never through a link), renamed over it.
fn put(file: &Path, text: &str) -> std::io::Result<()> {
    let tmp = file.with_extension(format!("tmp{}", std::process::id()));
    let _ = std::fs::remove_file(&tmp);
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .custom_flags(libc::O_NOFOLLOW)
        .open(&tmp)?;
    f.write_all(text.as_bytes())?;
    drop(f);
    std::fs::rename(&tmp, file).inspect_err(|_| {
        let _ = std::fs::remove_file(&tmp);
    })
}
