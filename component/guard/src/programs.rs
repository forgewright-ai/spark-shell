//! The person's programs, and the one to stop. A program is a process by the name the kernel keeps for it
//! (/proc/PID/comm, fifteen bytes at most): reading it never waits on the process, as its command line can.
//! The desktop's own are never chosen: a name on the keep list, the guard, and the guard's ancestors, which
//! are the session the desktop runs in. A name alone is not enough to be kept, as a process names itself:
//! the file it runs (/proc/PID/exe) is a kept one, by where it is and whose it is, and never by its name alone.
//! A kept script runs an interpreter, so it is kept only where an interpreter runs the script's own file. Among the rest the kernel's own rank decides (/proc/PID/oom_score), so a program's hints
//! are honored, and of two at one rank the larger goes first. Every user's processes are ranked: when the
//! first is not the person's, stopping theirs would free little and end much, and it is left to the kernel.

use crate::memory::{parse_number, read_into};
use std::fmt::Write;
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};

const NAME_MOST: usize = 15; // the kernel cuts a name here
const ANCESTORS_MOST: usize = 64; // no session is nested deeper
const FILE_MOST: usize = 4096; // a /proc file's start: stat, status, comm, statm and oom_score fit
const LIST_MOST: usize = 65536; // a cgroup.procs file
const ROOT: u32 = 0; // the system's files are root's
const OTHERS_WRITE: u32 = 0o022; // a file or folder its group or anyone may change
/// What a kept script runs: the shells spark-shell's `#!/bin/sh` may be, and python3 for the notifications server and the screen hold.
const INTERPRETERS: [&[u8]; 8] = [b"sh", b"dash", b"bash", b"ash", b"busybox", b"mksh", b"ksh", b"python3"];

/// One process the guard may stop: its pid, the tick it started at (with the pid, that process and no later
/// one) and its name.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Program {
    pub pid: i32,
    pub born: u64,
    name: [u8; NAME_MOST],
    name_len: usize,
}

impl Program {
    pub fn name(&self) -> &[u8] {
        &self.name[..self.name_len]
    }
}

/// What a look for a program to stop found.
#[derive(Debug, PartialEq, Eq)]
pub enum Choice {
    /// The person's program that ranks first of all.
    Stop(Program),
    /// Another user's process ranks first: the person's are left alone.
    Leave,
    /// Nothing of the person's is left to stop.
    Nothing,
}

struct Stat {
    zombie: bool,
    parent: i32,
    born: u64,
}

enum Whose {
    Person(Program),
    Other,
}

/// The processes of one /proc, read through buffers made once.
pub struct Programs {
    path: String,
    root_len: usize,
    list: Option<PathBuf>,
    me: u32,
    own: i32,
    keep: Vec<Vec<u8>>,
    files: Vec<PathBuf>,
    system: u32,
    scripts: Vec<(Vec<u8>, PathBuf)>,
    pids: Vec<i32>,
    ancestors: Vec<i32>,
    file: Vec<u8>,
    list_text: Vec<u8>,
}

impl Programs {
    /// `list`, when given, is a cgroup's cgroup.procs: only its processes are looked at. `me` is the person,
    /// `own` the guard's pid, `keep` the names never stopped, `scripts` the ones of them that are scripts, each
    /// NAME=FILE: the script's own file, which an interpreter has to run for the name to be kept. `places` are
    /// the person's own folders of programs (their PATH, and the guard's folder): a file of a kept name in one
    /// is a kept file, found once here.
    pub fn new(proc: &Path, list: Option<PathBuf>, me: u32, own: i32, keep: &[String], scripts: &[String], places: &[PathBuf]) -> Programs {
        let mut files: Vec<PathBuf> = Vec::new();
        for place in places.iter().filter(|place| place.is_absolute()) {
            for name in keep {
                match std::fs::canonicalize(place.join(name)) {
                    Ok(file) if !files.contains(&file) => files.push(file),
                    _ => {}
                }
            }
        }
        let cut = |name: &str| name.as_bytes()[..name.len().min(NAME_MOST)].to_vec();
        let scripts = scripts
            .iter()
            .filter_map(|script| script.split_once('='))
            .map(|(name, file)| (cut(name), std::fs::canonicalize(file).unwrap_or_else(|_| PathBuf::from(file))))
            .collect();
        let mut path = proc.to_string_lossy().into_owned();
        let root_len = path.len();
        path.reserve(64);
        Programs {
            path,
            root_len,
            list,
            me,
            own,
            keep: keep.iter().map(|name| cut(name)).collect(),
            files,
            system: ROOT,
            scripts,
            pids: Vec::with_capacity(4096),
            ancestors: Vec::with_capacity(ANCESTORS_MOST),
            file: vec![0; FILE_MOST],
            list_text: vec![0; LIST_MOST],
        }
    }

    /// The program to stop now: the one that ranks first of every user's, when it is the person's. The
    /// desktop's own and the `spared` are not ranked.
    pub fn choose(&mut self, spared: &[Program]) -> Choice {
        self.list_pids();
        self.list_ancestors();
        let mut first: Option<((u64, u64), Whose)> = None;
        let mut any_of_the_person = false;
        for i in 0..self.pids.len() {
            let Some((rank, whose)) = self.ranked(self.pids[i], spared) else { continue };
            any_of_the_person |= matches!(whose, Whose::Person(_));
            if first.as_ref().is_none_or(|(top, _)| rank > *top) {
                first = Some((rank, whose));
            }
        }
        match first {
            Some((_, Whose::Person(program))) => Choice::Stop(program),
            _ if any_of_the_person => Choice::Leave,
            _ => Choice::Nothing,
        }
    }

    /// The program still runs: the same process, and not one that ended and waits to be reaped.
    pub fn alive(&mut self, program: &Program) -> bool {
        self.stat(program.pid).is_some_and(|stat| stat.born == program.born && !stat.zombie)
    }

    /// A process's rank and whose it is; none for the desktop's own, one of `spared`, and one that holds no
    /// memory, as stopping it frees none.
    fn ranked(&mut self, pid: i32, spared: &[Program]) -> Option<((u64, u64), Whose)> {
        if pid == self.own || self.ancestors.contains(&pid) {
            return None;
        }
        let resident = self.number(pid, "statm", 1)?;
        if resident == 0 {
            return None;
        }
        let rank = (self.number(pid, "oom_score", 0)?, resident);
        if !self.is_the_persons(pid)? {
            return Some((rank, Whose::Other));
        }
        let born = self.stat(pid)?.born;
        let program = self.program(pid, born)?;
        if spared.contains(&program) || self.kept(pid, &program) {
            return None;
        }
        Some((rank, Whose::Person(program)))
    }

    /// A kept name, on a process proven to run a kept file, or on an interpreter that runs a kept script's own file.
    /// One whose file cannot be read (it gave up being looked into, as a keeper of secrets does) is kept by its
    /// name, unless the name is a script's: of the two mistakes, the guard makes the one that ends nothing of
    /// the desktop's.
    fn kept(&mut self, pid: i32, program: &Program) -> bool {
        let name = program.name();
        if !self.on_keep_list(name) {
            return false;
        }
        match self.scripts.iter().position(|(script, _)| script == name) {
            Some(script) => self.runs_the_script(pid, script),
            None => self.runs_a_kept_file(pid).unwrap_or(true),
        }
    }

    /// The process runs an interpreter (by /proc/PID/exe, the file the kernel ran, which a process cannot
    /// rename) and the interpreter's script is this script's own file, its path resolved from the process's
    /// own folder. The command line is read only here, for a kept script's name on an interpreter: a handful
    /// of processes, as reading a thrashing one's can wait.
    fn runs_the_script(&mut self, pid: i32, script: usize) -> bool {
        let Ok(file) = self.link(pid, "exe") else { return false };
        let Some(name) = file.file_name() else { return false };
        let name = name.as_encoded_bytes();
        let name = name.strip_suffix(b" (deleted)").unwrap_or(name);
        let interpreter = INTERPRETERS
            .iter()
            .any(|&known| name == known || (known == b"python3" && name.strip_prefix(known).is_some_and(|minor| minor.first() == Some(&b'.'))));
        if !interpreter {
            return false;
        }
        let Some(argument) = self.read(pid, "cmdline").and_then(script_argument).map(<[u8]>::to_vec) else {
            return false;
        };
        let argument = PathBuf::from(std::ffi::OsStr::from_bytes(&argument));
        let path = if argument.is_absolute() {
            argument
        } else {
            let Ok(folder) = self.link(pid, "cwd") else { return false };
            folder.join(argument)
        };
        std::fs::canonicalize(path).is_ok_and(|path| path == self.scripts[script].1)
    }

    /// Where a /proc/PID link leads.
    fn link(&mut self, pid: i32, file: &str) -> std::io::Result<PathBuf> {
        self.path.truncate(self.root_len);
        write!(self.path, "/{pid}/{file}").map_err(|_| std::io::ErrorKind::InvalidInput)?;
        std::fs::read_link(&self.path)
    }

    fn on_keep_list(&self, name: &[u8]) -> bool {
        self.keep.iter().any(|kept| kept == name)
    }

    /// None where the kernel does not let the person read which file the process runs. A kept file is one of
    /// the files found in the person's places, or a file of a kept name that only the system can have put
    /// there. The link's path is another process's word where that process has mounts of its own, so the file
    /// at the path has to be the file the process runs; one replaced by an update while it runs has no file at
    /// its path to compare, so its path is taken: a kept file's own, or the system's.
    fn runs_a_kept_file(&mut self, pid: i32) -> Option<bool> {
        let file = match self.link(pid, "exe") {
            Ok(file) => file,
            Err(error) if error.kind() == std::io::ErrorKind::PermissionDenied => return None,
            Err(_) => return Some(false),
        };
        let Ok(run) = std::fs::metadata(&self.path) else { return Some(false) }; // the file itself, through the link
        let replaced = file.as_os_str().as_bytes().strip_suffix(b" (deleted)");
        let file = replaced.map_or(file.as_path(), |path| Path::new(std::ffi::OsStr::from_bytes(path)));
        let same = std::fs::metadata(file).is_ok_and(|at_path| at_path.dev() == run.dev() && at_path.ino() == run.ino());
        if (same || replaced.is_some()) && self.files.iter().any(|kept| kept == file) {
            return Some(true);
        }
        let (Some(name), Some(folder)) = (file.file_name(), file.parent()) else {
            return Some(false);
        };
        let name = name.as_encoded_bytes();
        if !(same || replaced.is_some()) || !self.on_keep_list(&name[..name.len().min(NAME_MOST)]) {
            return Some(false);
        }
        let Ok(folder) = std::fs::metadata(folder) else { return Some(false) };
        let systems = |of: &std::fs::Metadata| of.uid() == self.system && of.mode() & OTHERS_WRITE == 0;
        Some(systems(&run) && folder.is_dir() && systems(&folder))
    }

    fn list_pids(&mut self) {
        self.pids.clear();
        match &self.list {
            Some(list) => {
                let text = read_into(list, &mut self.list_text).unwrap_or(&[]);
                self.pids.extend(text.split(|&b| b == b'\n').filter_map(parse_pid));
            }
            None => {
                let Ok(entries) = std::fs::read_dir(&self.path[..self.root_len]) else {
                    return;
                };
                self.pids
                    .extend(entries.flatten().filter_map(|entry| parse_pid(entry.file_name().as_encoded_bytes())));
            }
        }
    }

    fn list_ancestors(&mut self) {
        self.ancestors.clear();
        let mut pid = self.own;
        while self.ancestors.len() < ANCESTORS_MOST {
            match self.stat(pid) {
                Some(stat) if stat.parent > 1 => pid = stat.parent,
                _ => break,
            }
            self.ancestors.push(pid);
        }
    }

    fn program(&mut self, pid: i32, born: u64) -> Option<Program> {
        let comm = self.read(pid, "comm")?;
        let comm = comm.strip_suffix(b"\n").unwrap_or(comm);
        let name_len = comm.len().min(NAME_MOST);
        let mut name = [0; NAME_MOST];
        name[..name_len].copy_from_slice(&comm[..name_len]);
        Some(Program { pid, born, name, name_len })
    }

    fn stat(&mut self, pid: i32) -> Option<Stat> {
        let text = self.read(pid, "stat")?;
        let after_name = text.iter().rposition(|&b| b == b')')? + 2; // the name may hold anything, a ")" too
        let mut fields = text.get(after_name..)?.split(|&b| b == b' ');
        let zombie = fields.next()? == b"Z";
        let parent = i32::try_from(parse_number(fields.next()?)?).ok()?;
        let born = parse_number(fields.nth(17)?)?; // starttime, the 22nd field of the line
        Some(Stat { zombie, parent, born })
    }

    /// The process is the person's in full: its real, effective, saved and filesystem user are all theirs.
    /// One that runs as another user in any of the four is not.
    fn is_the_persons(&mut self, pid: i32) -> Option<bool> {
        let me = u64::from(self.me);
        let text = self.read(pid, "status")?;
        let users = text.split(|&b| b == b'\n').find_map(|line| line.strip_prefix(b"Uid:"))?;
        let mut users = users.split(u8::is_ascii_whitespace).filter(|user| !user.is_empty());
        let all_four = (0..4).all(|_| users.next().and_then(parse_number) == Some(me));
        Some(all_four && users.next().is_none())
    }

    /// The `index`th number of a one-line /proc file.
    fn number(&mut self, pid: i32, file: &str, index: usize) -> Option<u64> {
        parse_number(self.read(pid, file)?.split(|&b| b == b' ').nth(index)?)
    }

    fn read(&mut self, pid: i32, file: &str) -> Option<&[u8]> {
        self.path.truncate(self.root_len);
        write!(self.path, "/{pid}/{file}").ok()?;
        read_into(Path::new(&self.path), &mut self.file)
    }
}

/// An interpreter's script in its command line (NUL between words): the first word after its own name that is
/// no option, as in `sh FILE ...` and `python3 -I FILE ...`. None for `sh -c WORDS`, whose words are no file.
fn script_argument(cmdline: &[u8]) -> Option<&[u8]> {
    let mut words = cmdline.split(|&b| b == 0).skip(1);
    let word = words.find(|word| !word.starts_with(b"-") || *word == b"-c")?;
    (word != b"-c" && !word.is_empty()).then_some(word)
}

fn parse_pid(text: &[u8]) -> Option<i32> {
    if text.is_empty() || !text.iter().all(u8::is_ascii_digit) {
        return None;
    }
    i32::try_from(parse_number(text)?).ok()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::os::unix::fs::PermissionsExt;

    const ME: u32 = 1000;
    const GUARD: i32 = 50;

    /// A /proc of its own in the temporary folder, removed when the test ends.
    struct Proc(PathBuf);

    impl Proc {
        fn new(test: &str) -> Proc {
            let dir = std::env::temp_dir().join(format!("spark-guard-{}-{test}", std::process::id()));
            let _ = fs::remove_dir_all(&dir);
            fs::create_dir_all(&dir).unwrap();
            let dir = fs::canonicalize(dir).unwrap(); // as the kernel says a path, no link in it
            fs::create_dir_all(dir.join("install/own")).unwrap();
            for folder in ["system", "home"] {
                fs::create_dir_all(dir.join(folder)).unwrap();
                fs::set_permissions(dir.join(folder), fs::Permissions::from_mode(0o755)).unwrap();
            }
            fs::write(dir.join("install/own/notify.py"), "").unwrap();
            let proc = Proc(dir);
            proc.process(GUARD, "spark-guard", ME, 1, 0, 100);
            proc
        }

        /// The install's own script, the one `spark-notify` names.
        fn script(&self) -> PathBuf {
            self.0.join("install/own/notify.py")
        }

        /// A process's command line, its words apart, and the folder it runs in.
        fn command(&self, pid: i32, words: &[&str], folder: &Path) {
            let dir = self.0.join(pid.to_string());
            fs::write(dir.join("cmdline"), words.iter().map(|word| format!("{word}\0")).collect::<String>()).unwrap();
            let _ = fs::remove_file(dir.join("cwd"));
            std::os::unix::fs::symlink(folder, dir.join("cwd")).unwrap();
        }

        fn process(&self, pid: i32, name: &str, uid: u32, parent: i32, score: u64, resident: u64) {
            let dir = self.0.join(pid.to_string());
            fs::create_dir_all(&dir).unwrap();
            fs::write(dir.join("comm"), format!("{name}\n")).unwrap();
            fs::write(
                dir.join("stat"),
                format!("{pid} ({name}) S {parent} 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 {} 0 0\n", 1000 + pid),
            )
            .unwrap();
            fs::write(dir.join("status"), format!("Name:\t{name}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n")).unwrap();
            fs::write(dir.join("oom_score"), format!("{score}\n")).unwrap();
            fs::write(dir.join("statm"), format!("9000 {resident} 100 1 0 500 0\n")).unwrap();
            self.runs(pid, &self.file("system", name));
        }

        /// A program's file in one of this /proc's folders: `system` stands for /usr/bin, `home` is the person's.
        fn file(&self, folder: &str, name: &str) -> String {
            let file = self.0.join(folder).join(name);
            fs::write(&file, "").unwrap();
            fs::set_permissions(&file, fs::Permissions::from_mode(0o755)).unwrap();
            file.display().to_string()
        }

        /// The user these tests run as, who owns every file made here.
        fn owner(&self) -> u32 {
            fs::metadata(&self.0).unwrap().uid()
        }

        /// The file a process runs, where it is not one of its own name.
        fn runs(&self, pid: i32, file: &str) {
            let exe = self.0.join(pid.to_string()).join("exe");
            let _ = fs::remove_file(&exe);
            std::os::unix::fs::symlink(file, exe).unwrap();
        }

        /// A process's four users, where they are not all one.
        fn users(&self, pid: i32, name: &str, users: &str) {
            fs::write(self.0.join(pid.to_string()).join("status"), format!("Name:\t{name}\nUid:\t{users}\n")).unwrap();
        }

        fn programs(&self, keep: &[&str]) -> Programs {
            let keep: Vec<String> = keep.iter().map(|name| name.to_string()).collect();
            let scripts = [format!("spark-notify={}", self.script().display())];
            let mut programs = Programs::new(&self.0, None, ME, GUARD, &keep, &scripts, &[self.0.join("home")]);
            programs.system = self.owner(); // the files made here stand for the system's
            programs
        }

        /// The same where no file made here is the system's: each is the person's own.
        fn chosen_with_no_system_file(&self, keep: &[&str]) -> Result<String, Choice> {
            let mut programs = self.programs(keep);
            programs.system = self.owner().wrapping_add(1);
            match programs.choose(&[]) {
                Choice::Stop(program) => Ok(String::from_utf8_lossy(program.name()).into_owned()),
                other => Err(other),
            }
        }

        /// The name of the program to stop, or the choice that is none.
        fn chosen(&self, keep: &[&str]) -> Result<String, Choice> {
            match self.programs(keep).choose(&[]) {
                Choice::Stop(program) => Ok(String::from_utf8_lossy(program.name()).into_owned()),
                other => Err(other),
            }
        }
    }

    fn stop(name: &str) -> Result<String, Choice> {
        Ok(name.into())
    }

    fn the_one_to_stop(choice: Choice) -> Program {
        match choice {
            Choice::Stop(program) => program,
            other => panic!("no program to stop: {other:?}"),
        }
    }

    impl Drop for Proc {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn the_highest_rank_goes_first() {
        let proc = Proc::new("rank");
        proc.process(100, "editor", ME, 1, 670, 5000);
        proc.process(101, "tab", ME, 1, 900, 300);
        proc.process(102, "build", ME, 1, 700, 90000);
        assert_eq!(proc.chosen(&[]), stop("tab"));
    }

    #[test]
    fn at_one_rank_the_larger_goes_first() {
        let proc = Proc::new("larger");
        proc.process(100, "small", ME, 1, 666, 300);
        proc.process(101, "large", ME, 1, 666, 90000);
        assert_eq!(proc.chosen(&[]), stop("large"));
    }

    #[test]
    fn the_keep_list_is_absolute() {
        let proc = Proc::new("keep");
        proc.process(100, "sway", ME, 1, 999, 900000);
        proc.process(101, "foot", ME, 100, 998, 800000);
        proc.process(102, "editor", ME, 101, 1, 10);
        assert_eq!(proc.chosen(&["sway", "foot"]), stop("editor"));
    }

    #[test]
    fn a_kept_name_longer_than_the_kernel_keeps_is_still_kept() {
        let proc = Proc::new("long");
        proc.process(100, "dbus-run-sessio", ME, 1, 999, 900000);
        assert_eq!(proc.chosen(&["dbus-run-session"]), Err(Choice::Nothing));
    }

    #[test]
    fn another_users_is_never_the_one_to_stop() {
        let proc = Proc::new("users");
        proc.process(100, "theirs", 1001, 1, 500, 900000);
        proc.process(101, "roots", 0, 1, 400, 900000);
        proc.process(102, "mine", ME, 1, 600, 10);
        assert_eq!(proc.chosen(&[]), stop("mine"));
    }

    #[test]
    fn when_another_users_ranks_first_the_persons_are_left_alone() {
        let proc = Proc::new("leave");
        proc.process(100, "roots", 0, 1, 999, 900000);
        proc.process(101, "mine", ME, 1, 600, 5000);
        assert_eq!(proc.chosen(&[]), Err(Choice::Leave));
    }

    #[test]
    fn one_that_runs_as_another_user_in_any_of_the_four_is_not_the_persons() {
        let proc = Proc::new("four");
        for (pid, users) in [
            (100, "1000\t0\t0\t0"),
            (101, "1000\t1000\t0\t1000"),
            (102, "1000\t1000\t1000\t0"),
            (103, "1000\t1000\t1000"),
        ] {
            proc.process(pid, "elevated", ME, 1, 900, 900000);
            proc.users(pid, "elevated", users);
        }
        proc.process(104, "mine", ME, 1, 1, 10);
        assert_eq!(proc.chosen(&[]), Err(Choice::Leave));
    }

    #[test]
    fn a_kept_name_on_another_file_is_not_kept() {
        let proc = Proc::new("renamed");
        proc.process(100, "sway", ME, 1, 999, 900000);
        proc.runs(100, "/opt/hog/hog");
        assert_eq!(proc.chosen(&["sway"]), stop("sway"));
    }

    #[test]
    fn a_kept_script_is_kept_where_its_interpreter_runs_its_own_file() {
        let proc = Proc::new("script");
        proc.process(100, "spark-notify", ME, 1, 999, 900000);
        proc.runs(100, "/usr/bin/python3.13");
        proc.command(100, &["python3", "-I", &proc.script().display().to_string(), "state"], Path::new("/"));
        proc.process(101, "spark-notify", ME, 1, 998, 900000);
        proc.runs(101, "/usr/bin/dash");
        proc.command(101, &["/bin/sh", "own/notify.py"], &proc.0.join("install")); // by a path from its own folder
        assert_eq!(proc.chosen(&["spark-notify"]), Err(Choice::Nothing));
        assert_eq!(proc.chosen(&[]), stop("spark-notify"));
    }

    #[test]
    fn a_kept_script_name_on_a_program_that_is_no_interpreter_is_not_kept() {
        let proc = Proc::new("not-interpreter");
        proc.process(100, "spark-notify", ME, 1, 999, 900000);
        proc.runs(100, "/opt/hog/hog");
        proc.command(100, &["hog", &proc.script().display().to_string()], Path::new("/"));
        proc.process(101, "editor", ME, 1, 1, 10);
        assert_eq!(proc.chosen(&["spark-notify"]), stop("spark-notify"));
    }

    #[test]
    fn an_interpreter_that_runs_another_file_of_the_scripts_name_is_not_kept() {
        let proc = Proc::new("other-file");
        fs::create_dir_all(proc.0.join("tmp/x")).unwrap();
        fs::write(proc.0.join("tmp/x/notify.py"), "").unwrap();
        proc.process(100, "spark-notify", ME, 1, 999, 900000);
        proc.runs(100, "/usr/bin/python3");
        proc.command(100, &["python3", &proc.0.join("tmp/x/notify.py").display().to_string()], Path::new("/"));
        proc.process(101, "spark-notify", ME, 1, 998, 900000);
        proc.runs(101, "/bin/sh");
        proc.command(101, &["sh", "-c", &proc.script().display().to_string()], Path::new("/")); // words, no file
        proc.process(102, "spark-notify", ME, 1, 997, 900000);
        proc.runs(102, "/usr/bin/python3");
        proc.command(102, &["python3", "-I", "own/notify.py"], &proc.0.join("tmp/x")); // the name, from another folder
        let mut programs = proc.programs(&["spark-notify"]);
        let first = the_one_to_stop(programs.choose(&[]));
        let second = the_one_to_stop(programs.choose(&[first]));
        let third = the_one_to_stop(programs.choose(&[first, second]));
        assert_eq!([first.pid, second.pid, third.pid], [100, 101, 102]);
    }

    #[test]
    fn a_scripts_argument_is_its_first_word_that_is_no_option() {
        assert_eq!(script_argument(b"/bin/sh\0/opt/s/spark-shell\0bar\0status\0"), Some(&b"/opt/s/spark-shell"[..]));
        assert_eq!(script_argument(b"python3\0-I\0/opt/s/lib/n.py\0"), Some(&b"/opt/s/lib/n.py"[..]));
        assert_eq!(script_argument(b"sh\0-c\0/opt/s/spark-shell\0"), None);
        assert_eq!(script_argument(b"sh\0"), None);
    }

    #[test]
    fn a_kept_file_replaced_while_it_runs_is_still_kept() {
        let proc = Proc::new("deleted");
        proc.process(100, "sway", ME, 1, 999, 900000);
        proc.runs(100, &proc.file("system", "sway (deleted)"));
        proc.process(101, "pipewire-pulse", ME, 1, 998, 900000);
        proc.runs(101, &proc.file("system", "pipewire"));
        assert_eq!(proc.chosen(&["sway", "pipewire", "pipewire-pulse"]), Err(Choice::Nothing));
    }

    #[test]
    fn a_copy_named_as_a_kept_program_is_not_kept() {
        let proc = Proc::new("copy");
        fs::create_dir_all(proc.0.join("tmp")).unwrap();
        proc.process(100, "foot", ME, 1, 999, 900000);
        proc.runs(100, &proc.file("tmp", "foot")); // the person's own file, in no place of theirs
        proc.process(101, "editor", ME, 1, 1, 10);
        assert_eq!(proc.chosen_with_no_system_file(&["foot"]), stop("foot"));
        fs::set_permissions(proc.0.join("tmp"), fs::Permissions::from_mode(0o1777)).unwrap();
        assert_eq!(proc.chosen(&["foot"]), stop("foot")); // the system's file, in a folder anyone writes to
        proc.runs(100, &proc.file("tmp", "foot (deleted)"));
        assert_eq!(proc.chosen(&["foot"]), stop("foot")); // and said to be replaced
    }

    #[test]
    fn a_kept_program_in_a_place_of_the_persons_is_kept() {
        let proc = Proc::new("place");
        proc.process(100, "foot", ME, 1, 999, 900000);
        proc.runs(100, &proc.file("home", "foot")); // built by the person, on their PATH
        assert_eq!(proc.chosen_with_no_system_file(&["foot"]), Err(Choice::Nothing));
        proc.runs(100, &proc.file("home", "foot (deleted)")); // replaced by an update while it runs
        assert_eq!(proc.chosen_with_no_system_file(&["foot"]), Err(Choice::Nothing));
        proc.runs(100, &proc.file("home", "hog")); // another file of that place
        assert_eq!(proc.chosen_with_no_system_file(&["foot"]), stop("foot"));
        proc.runs(100, &proc.file("home", "hog (deleted)"));
        assert_eq!(proc.chosen_with_no_system_file(&["foot"]), stop("foot")); // and said to be replaced
    }

    #[test]
    fn the_guard_and_its_ancestors_are_the_session() {
        let proc = Proc::new("session");
        proc.process(10, "login-shell", ME, 1, 999, 900000);
        proc.process(20, "layout", ME, 10, 999, 900000);
        proc.process(GUARD, "spark-guard", ME, 20, 999, 900000);
        proc.process(100, "editor", ME, 10, 1, 10);
        assert_eq!(proc.chosen(&[]), stop("editor"));
    }

    #[test]
    fn one_that_holds_no_memory_is_skipped() {
        let proc = Proc::new("empty");
        proc.process(100, "ended", ME, 1, 999, 0);
        assert_eq!(proc.chosen(&[]), Err(Choice::Nothing));
    }

    #[test]
    fn one_stopped_already_is_not_chosen_again() {
        let proc = Proc::new("spared");
        proc.process(100, "stuck", ME, 1, 999, 900000);
        proc.process(101, "next", ME, 1, 1, 10);
        let mut programs = proc.programs(&[]);
        let stuck = the_one_to_stop(programs.choose(&[]));
        assert_eq!(the_one_to_stop(programs.choose(&[stuck])).name(), b"next");
    }

    #[test]
    fn with_nothing_of_the_person_left_none_is_chosen() {
        let proc = Proc::new("nothing");
        proc.process(100, "sway", ME, 1, 999, 900000);
        proc.process(101, "roots", 0, 1, 999, 900000);
        assert_eq!(proc.chosen(&["sway"]), Err(Choice::Nothing));
    }

    #[test]
    fn a_cgroup_list_names_the_only_ones_looked_at() {
        let proc = Proc::new("cgroup");
        proc.process(100, "outside", ME, 1, 999, 900000);
        proc.process(101, "inside", ME, 1, 1, 10);
        let list = proc.0.join("cgroup.procs");
        fs::write(&list, "101\n").unwrap();
        let mut programs = Programs::new(&proc.0, Some(list), ME, GUARD, &[], &[], &[]);
        assert_eq!(the_one_to_stop(programs.choose(&[])).name(), b"inside");
    }

    #[test]
    fn a_program_is_alive_until_it_ends_or_its_pid_is_another() {
        let proc = Proc::new("alive");
        proc.process(100, "editor", ME, 1, 1, 10);
        let mut programs = proc.programs(&[]);
        let editor = the_one_to_stop(programs.choose(&[]));
        assert!(programs.alive(&editor));
        fs::write(proc.0.join("100/stat"), "100 (editor) Z 1 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 1100 0 0\n").unwrap();
        assert!(!programs.alive(&editor));
        fs::write(proc.0.join("100/stat"), "100 (other) S 1 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 7777 0 0\n").unwrap();
        assert!(!programs.alive(&editor));
        fs::remove_dir_all(proc.0.join("100")).unwrap();
        assert!(!programs.alive(&editor));
    }

    #[test]
    fn a_name_with_a_parenthesis_does_not_hide_the_parent() {
        let proc = Proc::new("paren");
        proc.process(20, "a) S 1", ME, 1, 999, 900000);
        proc.process(GUARD, "spark-guard", ME, 20, 0, 100);
        assert_eq!(proc.chosen(&[]), Err(Choice::Nothing));
    }
}
