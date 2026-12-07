//! spark-guard [--proc DIR] [--cgroup DIR] NAME...
//!
//! Watches memory and, under the floor, stops one of the person's programs at a time until memory is back
//! above it: SIGTERM, then SIGKILL when memory is still under the floor two seconds later or falls under
//! half of it. NAME... is the keep list, never stopped. A line on stdout says each stop, `stopped NAME`, and
//! `nothing` says memory is under the floor with nothing of the person's left to stop. --cgroup watches a
//! cgroup's own limit and processes in place of the machine's; --proc reads another /proc.
//!
//! The watch allocates nothing and starts no process. A look for a program asks the allocator only for what
//! reading a folder takes, and one look runs at the start, so nothing has to grow when memory is short.

use spark_guard::memory::{Reading, Source};
use spark_guard::programs::{Program, Programs};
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
}

struct Guard {
    memory: Source,
    programs: Programs,
    reading: [u8; 4096],
    spared: Vec<Program>,
    said_nothing: bool,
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
    };
    while let Some(word) = words.next() {
        match word.as_str() {
            "--version" => {
                println!("spark-guard {}", env!("CARGO_PKG_VERSION"));
                exit(0);
            }
            "--proc" => args.proc = PathBuf::from(words.next()?),
            "--cgroup" => args.cgroup = Some(PathBuf::from(words.next()?)),
            flag if flag.starts_with('-') => return None,
            _ => args.keep.push(word),
        }
    }
    Some(args)
}

fn usage() -> ! {
    eprintln!("usage: spark-guard [--proc DIR] [--cgroup DIR] NAME...");
    exit(2);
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
            programs: Programs::new(Path::new(&args.proc), list, me, own, &args.keep),
            reading: [0; 4096],
            spared: Vec::with_capacity(SPARED_MOST),
            said_nothing: false,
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
            Some(program) => self.stop(program),
            None => self.say_nothing_is_left(),
        }
    }

    fn stop(&mut self, program: Program) {
        say_stopped(&program);
        self.said_nothing = false;
        if self.spared.len() < SPARED_MOST {
            self.spared.push(program);
        }
        signal(&program, libc::SIGTERM);
        if self.ended_in_grace(&program) {
            return;
        }
        if self.programs.alive(&program) {
            signal(&program, libc::SIGKILL);
        }
        self.wait_until_gone(&program);
    }

    /// True when the wait is over with no kill owed: the program ended, or memory is back above the floor.
    /// False after two seconds under the floor, or at once under half of it.
    fn ended_in_grace(&mut self, program: &Program) -> bool {
        for _ in 0..GRACE_TICKS {
            sleep(TICK);
            if !self.programs.alive(program) {
                return true;
            }
            match self.read() {
                Some(now) if !now.under_floor() => return true,
                Some(now) if now.under_half_floor() => return false,
                _ => {}
            }
        }
        false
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

fn signal(program: &Program, signal: libc::c_int) {
    unsafe { libc::kill(program.pid, signal) };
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

/// The guard's own memory kept in, where the limit allows; where it does not, the guard runs all the same.
fn lock_memory() {
    #[cfg(target_os = "linux")]
    unsafe {
        libc::mlockall(libc::MCL_CURRENT);
    }
}
