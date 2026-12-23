//! spark-guard [--proc DIR] [--cgroup DIR] [--script NAME=FILE]... NAME...
//!
//! Watches memory and, under the floor, stops one of the person's programs at a time until memory is back
//! above it: SIGTERM, then SIGKILL when memory is still under the floor two seconds later or falls under
//! half of it. NAME... is the keep list, never stopped; --script NAME=FILE says a kept name is a script, kept
//! only where an interpreter runs FILE itself. A line on stdout says each stop, `stopped NAME`, once
//! the program is gone: one that lives on, memory having come back by itself, is not said. `nothing` says
//! memory is under the floor with nothing of the person's left to stop. When the process that
//! holds the most is another user's, the person's are left alone and nothing is said: that one is the
//! kernel's to end. --cgroup watches a cgroup's own limit and processes in place of the machine's; --proc
//! reads another /proc.
//!
//! The watch starts no process. A look for a program asks the allocator only for what reading a folder and
//! links take, and one look runs at the start, so little has to grow when memory is short.

use spark_guard::memory::{Reading, Source};
use spark_guard::programs::{Choice, Program, Programs};
use std::path::{Path, PathBuf};
use std::process::exit;
use std::thread::sleep;
use std::time::Duration;

const TICK: Duration = Duration::from_millis(100); // between looks while a program is ending
const GRACE_TICKS: u32 = 20; // two seconds for a program to end by itself, and two more to be gone once killed
const REST_MOST_MS: u64 = 1000; // the longest sleep, with memory free
const REST_LEAST_MS: u64 = 100; // the shortest, near the floor
const FILL_KB_PER_MS: u64 = 6 * 1024 * 1024 / 1000; // memory fills at 6 GiB a second at the very most
const SPARED_MOST: usize = 32; // programs stopped in one shortage and not gone yet

struct Args {
    proc: PathBuf,
    cgroup: Option<PathBuf>,
    keep: Vec<String>,
    scripts: Vec<String>,
}

struct Guard {
    memory: Source,
    programs: Programs,
    reading: [u8; 4096],
    spared: Vec<Program>,
    said_nothing: bool,
    open: fn(i32) -> libc::c_int,
}

fn main() {
    let args = parse_args(std::env::args().skip(1)).unwrap_or_else(|| usage());
    let mut guard = Guard::new(&args);
    if guard.read().is_none() {
        eprintln!("spark-guard: no available memory to read (MemAvailable, or the cgroup's memory.max)");
        exit(1);
    }
    guard.programs.choose(&[]); // the first look: its buffers are made now
    lock_memory();
    loop {
        guard.watch();
    }
}

fn parse_args(mut words: impl Iterator<Item = String>) -> Option<Args> {
    let mut args = Args {
        proc: PathBuf::from("/proc"),
        cgroup: None,
        keep: Vec::new(),
        scripts: Vec::new(),
    };
    while let Some(word) = words.next() {
        match word.as_str() {
            "--version" => {
                println!("spark-guard {}", env!("CARGO_PKG_VERSION"));
                exit(0);
            }
            "--proc" => args.proc = PathBuf::from(words.next()?),
            "--cgroup" => args.cgroup = Some(PathBuf::from(words.next()?)),
            "--script" => args.scripts.push(words.next().filter(|script| script.contains('='))?),
            flag if flag.starts_with('-') => return None,
            _ => args.keep.push(word),
        }
    }
    Some(args)
}

fn usage() -> ! {
    eprintln!("usage: spark-guard [--proc DIR] [--cgroup DIR] [--script NAME=FILE]... NAME...");
    exit(2);
}

/// The person's own folders of programs: their PATH, and the folder the guard is in, where the desktop's other
/// programs are.
fn places() -> Vec<PathBuf> {
    let mut places: Vec<PathBuf> = std::env::var_os("PATH").map(|path| std::env::split_paths(&path).collect()).unwrap_or_default();
    places.extend(std::env::current_exe().ok().and_then(|guard| guard.parent().map(Path::to_path_buf)));
    places
}

impl Guard {
    fn new(args: &Args) -> Guard {
        let me = unsafe { libc::getuid() };
        let own = i32::try_from(std::process::id()).unwrap_or(0);
        let (memory, list) = match &args.cgroup {
            Some(dir) => (Source::cgroup(dir), Some(dir.join("cgroup.procs"))),
            None => (Source::machine(&args.proc), None),
        };
        Guard {
            memory,
            programs: Programs::new(Path::new(&args.proc), list, me, own, &args.keep, &args.scripts, &places()),
            reading: [0; 4096],
            spared: Vec::with_capacity(SPARED_MOST),
            said_nothing: false,
            open: open_process,
        }
    }

    fn read(&mut self) -> Option<Reading> {
        self.memory.read(&mut self.reading)
    }

    /// One step of the watch: a sleep with memory above the floor, a program stopped under it.
    fn watch(&mut self) {
        let now = self.read();
        if !now.is_some_and(|now| now.under_floor()) {
            self.spared.clear();
            self.said_nothing = false;
            sleep(rest(now));
            return;
        }
        match self.programs.choose(&self.spared) {
            Choice::Stop(program) => self.stop(program),
            Choice::Leave => sleep(Duration::from_millis(REST_MOST_MS)),
            Choice::Nothing => self.say_nothing_is_left(),
        }
    }

    fn stop(&mut self, program: Program) {
        if self.spared.len() < SPARED_MOST {
            self.spared.push(program);
        }
        let Some(held) = Held::hold(program.pid, self.open) else {
            say_not_held(&program);
            sleep(TICK); // it may be met again at once, where the spared are full: never without a rest
            return;
        };
        if !self.programs.alive(&program) {
            return; // it ended since the look, and its pid may be another's now: what is held is not signaled
        }
        held.signal(libc::SIGTERM);
        if self.kill_is_owed(&program) {
            held.signal(libc::SIGKILL);
            self.wait_until_gone(&program);
        }
        if !self.programs.alive(&program) {
            say_stopped(&program);
            self.said_nothing = false;
        }
    }

    /// The two seconds a program has to end by itself. True when a kill is owed: memory under half the floor
    /// at any look, or the program alive at their end with memory under the floor still. One that lives while
    /// memory came back by itself is owed none.
    fn kill_is_owed(&mut self, program: &Program) -> bool {
        let mut under_floor = true;
        for _ in 0..GRACE_TICKS {
            sleep(TICK);
            if !self.programs.alive(program) {
                return false;
            }
            if let Some(now) = self.read() {
                if now.under_half_floor() {
                    return true;
                }
                under_floor = now.under_floor();
            }
        }
        under_floor
    }

    fn wait_until_gone(&mut self, program: &Program) {
        for _ in 0..GRACE_TICKS {
            sleep(TICK);
            if !self.programs.alive(program) {
                return;
            }
        }
    }

    fn say_nothing_is_left(&mut self) {
        if !self.said_nothing {
            say(b"nothing\n");
            self.said_nothing = true;
        }
        sleep(Duration::from_millis(REST_MOST_MS));
    }
}

/// How long to sleep: the time memory would take to fall to the floor at its fastest, within the two bounds.
fn rest(now: Option<Reading>) -> Duration {
    let ms = now.map_or(REST_MOST_MS, |now| now.headroom() / FILL_KB_PER_MS);
    Duration::from_millis(ms.clamp(REST_LEAST_MS, REST_MOST_MS))
}

/// A program held by a descriptor of its process (pidfd), so a signal reaches that process and never a
/// later one that took its pid. Held before the program is seen alive once more: what is held then is the
/// program chosen. Only what is held is signaled: a pid alone may be another's by now.
struct Held {
    process: libc::c_int,
}

impl Held {
    /// None where `open` gives no descriptor, whatever the reason: that process is then not signaled.
    fn hold(pid: i32, open: impl Fn(i32) -> libc::c_int) -> Option<Held> {
        let process = open(pid);
        (process >= 0).then_some(Held { process })
    }

    fn signal(&self, signal: libc::c_int) {
        signal_process(self.process, signal);
    }
}

impl Drop for Held {
    fn drop(&mut self) {
        unsafe { libc::close(self.process) };
    }
}

#[cfg(target_os = "linux")]
fn open_process(pid: i32) -> libc::c_int {
    let process = unsafe { libc::syscall(libc::SYS_pidfd_open, pid, 0) };
    libc::c_int::try_from(process).unwrap_or(-1)
}

#[cfg(target_os = "linux")]
fn signal_process(process: libc::c_int, signal: libc::c_int) {
    unsafe { libc::syscall(libc::SYS_pidfd_send_signal, process, signal, std::ptr::null::<libc::siginfo_t>(), 0) };
}

#[cfg(not(target_os = "linux"))]
fn open_process(_pid: i32) -> libc::c_int {
    -1
}

#[cfg(not(target_os = "linux"))]
fn signal_process(_process: libc::c_int, _signal: libc::c_int) {}

/// A line on stderr for a program that could not be held, and so was left alone.
fn say_not_held(program: &Program) {
    eprintln!(
        "spark-guard: {} (pid {}) could not be held ({}): it is not signaled",
        String::from_utf8_lossy(program.name()),
        program.pid,
        std::io::Error::last_os_error()
    );
}

/// `stopped NAME`, the name with nothing in it that could end or bend the line.
fn say_stopped(program: &Program) {
    let mut line = [0u8; 32];
    let mut len = 0;
    for &byte in b"stopped ".iter().chain(program.name()) {
        line[len] = if byte.is_ascii_graphic() || byte == b' ' || byte >= 0x80 {
            byte
        } else {
            b'?'
        };
        len += 1;
    }
    line[len] = b'\n';
    say(&line[..=len]);
}

/// A line to stdout in one write, with no buffer of the library's. Nobody reads it any more: the guard ends,
/// for a stop nobody is told of is not the guard's to make.
fn say(line: &[u8]) {
    let written = unsafe { libc::write(1, line.as_ptr().cast(), line.len()) };
    if written < 0 {
        exit(0);
    }
}

/// The guard's own memory kept in. Where the limit does not allow the whole (1 MB on some systems, and the
/// guard maps a little more), what it runs and reads from its file, the code first: with no swap that is
/// what the kernel can take from it under pressure, to read from the disk again at the worst time. Every
/// range is tried, and where some stay out the guard says how much is in, once, and runs all the same.
fn lock_memory() {
    #[cfg(target_os = "linux")]
    if unsafe { libc::mlockall(libc::MCL_CURRENT) } != 0 {
        let whole = std::io::Error::last_os_error();
        let maps = std::fs::read_to_string("/proc/self/maps").unwrap_or_default();
        let (locked, all) = lock_each(&file_ranges(&maps), |start, len| unsafe { libc::mlock(start as *const libc::c_void, len) } == 0);
        if locked < all || all == 0 {
            eprintln!(
                "spark-guard: {} kB of the {} kB it runs and reads from its file are locked in, the code first ({whole}): under pressure it may be slow to act",
                locked / 1024,
                all / 1024
            );
        }
    }
}

/// What a process runs and reads from files, by its /proc/PID/maps: (start, length), the code (r-x) before
/// what is only read (r--). What it writes is its own and no file's, and so is the heap, the stack and the
/// kernel's pages.
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
fn file_ranges(maps: &str) -> Vec<(usize, usize)> {
    let of = |kind: &'static str| {
        maps.lines().filter_map(move |line| {
            let mut words = line.split_ascii_whitespace();
            let (range, perms, file) = (words.next()?, words.next()?, words.nth(3)?);
            let (start, end) = range.split_once('-')?;
            let (start, end) = (usize::from_str_radix(start, 16).ok()?, usize::from_str_radix(end, 16).ok()?);
            (perms.starts_with(kind) && file.starts_with('/')).then_some((start, end.checked_sub(start)?))
        })
    };
    of("r-x").chain(of("r--")).collect()
}

/// Every range given to `lock`, one that fails not ending the rest: -> the bytes locked and the bytes in all.
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
fn lock_each(ranges: &[(usize, usize)], lock: impl Fn(usize, usize) -> bool) -> (usize, usize) {
    ranges.iter().fold((0, 0), |(locked, all), &(start, len)| {
        (locked + if lock(start, len) { len } else { 0 }, all + len)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::process::{Child, Command};

    #[test]
    fn what_it_runs_and_reads_from_a_file_the_code_first() {
        let maps = "\
00400000-00441000 r--p 00000000 fd:01 123 /opt/spark-shell/spark-guard
00441000-0050f000 r-xp 00041000 fd:01 123 /opt/spark-shell/spark-guard
0050f000-00515000 r--p 0010e000 fd:01 123 /opt/spark-shell/spark-guard
00515000-00519000 rw-p 00114000 fd:01 123 /opt/spark-shell/spark-guard
01c2a000-01c4c000 rw-p 00000000 00:00 0 [heap]
7ffd1c9d0000-7ffd1c9d2000 r--p 00000000 00:00 0 [vvar]
7ffd1c9d2000-7ffd1c9d4000 r-xp 00000000 00:00 0 [vdso]
7ffd1c9d4000-7ffd1c9d5000 r-xp 00000000 00:00 0
";
        assert_eq!(file_ranges(maps), [(0x441000, 0xce000), (0x400000, 0x41000), (0x50f000, 0x6000)]);
        assert!(file_ranges("not a map\n\n").is_empty());
    }

    #[test]
    fn a_range_that_cannot_be_locked_does_not_end_the_rest() {
        let ranges = [(0x1000, 800), (0x2000, 300), (0x3000, 20)];
        let tried = std::cell::RefCell::new(Vec::new());
        let lock = |start: usize, len: usize| {
            tried.borrow_mut().push(start);
            len != 300 // the one in the middle is past the limit
        };
        assert_eq!(lock_each(&ranges, lock), (820, 1120));
        assert_eq!(*tried.borrow(), [0x1000, 0x2000, 0x3000], "each is tried, in its order");
        assert_eq!(lock_each(&[], |_, _| true), (0, 0));
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn a_running_program_has_code_to_lock() {
        let maps = std::fs::read_to_string("/proc/self/maps").unwrap();
        assert!(!file_ranges(&maps).is_empty());
    }

    fn a_process() -> Child {
        Command::new("sleep").arg("30").spawn().unwrap()
    }

    /// A /proc of its own with memory under the floor and `count` programs of the person's.
    fn a_shortage(test: &str, count: i32) -> PathBuf {
        let proc = std::env::temp_dir().join(format!("spark-guard-main-{test}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&proc);
        std::fs::create_dir_all(&proc).unwrap();
        std::fs::write(proc.join("meminfo"), "MemTotal:       1000000 kB\nMemAvailable:     30000 kB\n").unwrap();
        let me = unsafe { libc::getuid() };
        for pid in 100..100 + count {
            let dir = proc.join(pid.to_string());
            std::fs::create_dir_all(&dir).unwrap();
            std::fs::write(dir.join("comm"), "hog\n").unwrap();
            std::fs::write(dir.join("stat"), format!("{pid} (hog) S 1 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 {pid} 0 0\n")).unwrap();
            std::fs::write(dir.join("status"), format!("Name:\thog\nUid:\t{me}\t{me}\t{me}\t{me}\n")).unwrap();
            std::fs::write(dir.join("oom_score"), "900\n").unwrap();
            std::fs::write(dir.join("statm"), "9000 5000 100 1 0 500 0\n").unwrap();
        }
        proc
    }

    #[test]
    fn a_program_that_cannot_be_held_costs_a_rest_even_with_the_spared_full() {
        let proc = a_shortage("rest", SPARED_MOST as i32 + 1);
        let mut guard = Guard::new(&Args {
            proc: proc.clone(),
            cgroup: None,
            keep: Vec::new(),
            scripts: Vec::new(),
        });
        guard.open = |_| -1;
        while guard.spared.len() < SPARED_MOST {
            let Choice::Stop(program) = guard.programs.choose(&guard.spared) else {
                panic!("a program to spare")
            };
            guard.spared.push(program);
        }
        for _ in 0..2 {
            let before = std::time::Instant::now();
            guard.watch(); // the one program left: not held, not spared, met again at the next look
            assert!(before.elapsed() >= TICK, "the look rests a tick");
            assert_eq!(guard.spared.len(), SPARED_MOST);
        }
        std::fs::remove_dir_all(proc).unwrap();
    }

    #[test]
    fn a_process_that_cannot_be_held_is_not_signaled() {
        let mut process = a_process();
        let held = Held::hold(process.id() as i32, |_| -1);
        assert!(held.is_none(), "no descriptor, nothing to signal by");
        assert!(process.try_wait().unwrap().is_none(), "it runs on");
        process.kill().unwrap();
        process.wait().unwrap();
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn a_held_process_takes_the_signal() {
        use std::os::unix::process::ExitStatusExt;
        let mut process = a_process();
        let held = Held::hold(process.id() as i32, open_process).unwrap();
        held.signal(libc::SIGKILL);
        assert_eq!(process.wait().unwrap().signal(), Some(libc::SIGKILL));
    }
}
