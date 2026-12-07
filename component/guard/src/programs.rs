//! The person's programs, and the one to stop. A program is a process by the name the kernel keeps for it
//! (/proc/PID/comm, fifteen bytes at most): reading it never waits on the process, as its command line can.
//! The desktop's own are never chosen: a name on the keep list, the guard, and the guard's ancestors, which
//! are the session the desktop runs in. Among the rest the kernel's own rank decides (/proc/PID/oom_score),
//! so a program's hints are honored, and of two at one rank the larger goes first.

use crate::memory::{parse_number, read_into};
use std::fmt::Write;
use std::path::{Path, PathBuf};

const NAME_MOST: usize = 15; // the kernel cuts a name here
const ANCESTORS_MOST: usize = 64; // no session is nested deeper
const FILE_MOST: usize = 4096; // a /proc file's start: stat, status, comm, statm and oom_score fit
const LIST_MOST: usize = 65536; // a cgroup.procs file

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

struct Stat {
    zombie: bool,
    parent: i32,
    born: u64,
}

/// The processes of one /proc, read through buffers made once.
pub struct Programs {
    path: String,
    root_len: usize,
    list: Option<PathBuf>,
    me: u32,
    own: i32,
    keep: Vec<Vec<u8>>,
    pids: Vec<i32>,
    ancestors: Vec<i32>,
    file: Vec<u8>,
    list_text: Vec<u8>,
}

impl Programs {
    /// `list`, when given, is a cgroup's cgroup.procs: only its processes are looked at. `me` is the person,
    /// `own` the guard's pid, `keep` the names never stopped.
    pub fn new(proc: &Path, list: Option<PathBuf>, me: u32, own: i32, keep: &[String]) -> Programs {
        let mut path = proc.to_string_lossy().into_owned();
        let root_len = path.len();
        path.reserve(64);
        Programs {
            path,
            root_len,
            list,
            me,
            own,
            keep: keep.iter().map(|name| name.as_bytes()[..name.len().min(NAME_MOST)].to_vec()).collect(),
            pids: Vec::with_capacity(4096),
            ancestors: Vec::with_capacity(ANCESTORS_MOST),
            file: vec![0; FILE_MOST],
            list_text: vec![0; LIST_MOST],
        }
    }

    /// The program to stop now: the person's, not the desktop's, not one of `spared`, the highest in rank.
    pub fn choose(&mut self, spared: &[Program]) -> Option<Program> {
        self.list_pids();
        self.list_ancestors();
        let mut best: Option<((u64, u64), Program)> = None;
        for i in 0..self.pids.len() {
            let Some((rank, program)) = self.candidate(self.pids[i]) else { continue };
            if spared.contains(&program) {
                continue;
            }
            if best.as_ref().is_none_or(|(top, _)| rank > *top) {
                best = Some((rank, program));
            }
        }
        best.map(|(_, program)| program)
    }

    /// The program still runs: the same process, and not one that ended and waits to be reaped.
    pub fn alive(&mut self, program: &Program) -> bool {
        self.stat(program.pid).is_some_and(|stat| stat.born == program.born && !stat.zombie)
    }

    fn candidate(&mut self, pid: i32) -> Option<((u64, u64), Program)> {
        if pid == self.own || self.ancestors.contains(&pid) || self.uid(pid)? != self.me {
            return None;
        }
        let program = self.program(pid)?;
        if self.keep.iter().any(|name| name == program.name()) {
            return None;
        }
        let resident = self.number(pid, "statm", 1)?;
        if resident == 0 {
            return None; // it holds no memory: stopping it frees none
        }
        Some(((self.number(pid, "oom_score", 0)?, resident), program))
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

    fn program(&mut self, pid: i32) -> Option<Program> {
        let born = self.stat(pid)?.born;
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

    fn uid(&mut self, pid: i32) -> Option<u32> {
        let text = self.read(pid, "status")?;
        let real = text.split(|&b| b == b'\n').find_map(|line| line.strip_prefix(b"Uid:"))?;
        u32::try_from(parse_number(real)?).ok()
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

    const ME: u32 = 1000;
    const GUARD: i32 = 50;

    /// A /proc of its own in the temporary folder, removed when the test ends.
    struct Proc(PathBuf);

    impl Proc {
        fn new(test: &str) -> Proc {
            let dir = std::env::temp_dir().join(format!("spark-guard-{}-{test}", std::process::id()));
            let _ = fs::remove_dir_all(&dir);
            fs::create_dir_all(&dir).unwrap();
            let proc = Proc(dir);
            proc.process(GUARD, "spark-guard", ME, 1, 0, 100);
            proc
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
        }

        fn programs(&self, keep: &[&str]) -> Programs {
            let keep: Vec<String> = keep.iter().map(|name| name.to_string()).collect();
            Programs::new(&self.0, None, ME, GUARD, &keep)
        }

        fn chosen(&self, keep: &[&str]) -> Option<String> {
            self.programs(keep)
                .choose(&[])
                .map(|program| String::from_utf8_lossy(program.name()).into_owned())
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
        assert_eq!(proc.chosen(&[]), Some("tab".into()));
    }

    #[test]
    fn at_one_rank_the_larger_goes_first() {
        let proc = Proc::new("larger");
        proc.process(100, "small", ME, 1, 666, 300);
        proc.process(101, "large", ME, 1, 666, 90000);
        assert_eq!(proc.chosen(&[]), Some("large".into()));
    }

    #[test]
    fn the_keep_list_is_absolute() {
        let proc = Proc::new("keep");
        proc.process(100, "sway", ME, 1, 999, 900000);
        proc.process(101, "foot", ME, 100, 998, 800000);
        proc.process(102, "editor", ME, 101, 1, 10);
        assert_eq!(proc.chosen(&["sway", "foot"]), Some("editor".into()));
    }

    #[test]
    fn a_kept_name_longer_than_the_kernel_keeps_is_still_kept() {
        let proc = Proc::new("long");
        proc.process(100, "dbus-run-sessio", ME, 1, 999, 900000);
        assert_eq!(proc.chosen(&["dbus-run-session"]), None);
    }

    #[test]
    fn another_user_is_skipped() {
        let proc = Proc::new("users");
        proc.process(100, "theirs", 1001, 1, 999, 900000);
        proc.process(101, "roots", 0, 1, 999, 900000);
        proc.process(102, "mine", ME, 1, 1, 10);
        assert_eq!(proc.chosen(&[]), Some("mine".into()));
    }

    #[test]
    fn the_guard_and_its_ancestors_are_the_session() {
        let proc = Proc::new("session");
        proc.process(10, "login-shell", ME, 1, 999, 900000);
        proc.process(20, "layout", ME, 10, 999, 900000);
        proc.process(GUARD, "spark-guard", ME, 20, 999, 900000);
        proc.process(100, "editor", ME, 10, 1, 10);
        assert_eq!(proc.chosen(&[]), Some("editor".into()));
    }

    #[test]
    fn one_that_holds_no_memory_is_skipped() {
        let proc = Proc::new("empty");
        proc.process(100, "ended", ME, 1, 999, 0);
        assert_eq!(proc.chosen(&[]), None);
    }

    #[test]
    fn one_stopped_already_is_not_chosen_again() {
        let proc = Proc::new("spared");
        proc.process(100, "stuck", ME, 1, 999, 900000);
        proc.process(101, "next", ME, 1, 1, 10);
        let mut programs = proc.programs(&[]);
        let stuck = programs.choose(&[]).unwrap();
        assert_eq!(programs.choose(&[stuck]).unwrap().name(), b"next");
    }

    #[test]
    fn with_nothing_of_the_person_left_none_is_chosen() {
        let proc = Proc::new("nothing");
        proc.process(100, "sway", ME, 1, 999, 900000);
        proc.process(101, "roots", 0, 1, 999, 900000);
        assert_eq!(proc.chosen(&["sway"]), None);
    }

    #[test]
    fn a_cgroup_list_names_the_only_ones_looked_at() {
        let proc = Proc::new("cgroup");
        proc.process(100, "outside", ME, 1, 999, 900000);
        proc.process(101, "inside", ME, 1, 1, 10);
        let list = proc.0.join("cgroup.procs");
        fs::write(&list, "101\n").unwrap();
        let mut programs = Programs::new(&proc.0, Some(list), ME, GUARD, &[]);
        assert_eq!(programs.choose(&[]).unwrap().name(), b"inside");
    }

    #[test]
    fn a_program_is_alive_until_it_ends_or_its_pid_is_another() {
        let proc = Proc::new("alive");
        proc.process(100, "editor", ME, 1, 1, 10);
        let mut programs = proc.programs(&[]);
        let editor = programs.choose(&[]).unwrap();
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
        assert_eq!(proc.chosen(&[]), None);
    }
}
