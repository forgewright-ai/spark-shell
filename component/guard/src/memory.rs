//! The memory the guard watches. The machine's comes from /proc/meminfo; a cgroup's from its memory.max
//! and memory.current, so a proof can run the guard against a limit of its own. Sizes are in kB.

use std::fs::File;
use std::io::Read;
use std::path::{Path, PathBuf};

const FLOOR_PARTS: u64 = 20; // the floor is one part in twenty of all memory: 5%
const SWAP_PARTS: u64 = 10; // swap counts as used up under one part in ten free: 10%

/// One look at memory.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Reading {
    pub total: u64,
    pub available: u64,
    pub swap_total: u64,
    pub swap_free: u64,
}

impl Reading {
    /// The available memory under which the guard acts.
    pub fn floor(&self) -> u64 {
        self.total / FLOOR_PARTS
    }

    /// Available memory is under the floor and swap is used up: a program has to stop.
    pub fn under_floor(&self) -> bool {
        self.available < self.floor() && self.swap_used_up()
    }

    /// Available memory is under half the floor: no time is left to wait for a program to end by itself.
    pub fn under_half_floor(&self) -> bool {
        self.available < self.floor() / 2
    }

    /// How far available memory is above the floor.
    pub fn headroom(&self) -> u64 {
        self.available.saturating_sub(self.floor())
    }

    fn swap_used_up(&self) -> bool {
        self.swap_total == 0 || self.swap_free * SWAP_PARTS < self.swap_total
    }
}

/// Where the readings come from.
pub enum Source {
    Machine { meminfo: PathBuf },
    Cgroup { max: PathBuf, current: PathBuf },
}

impl Source {
    pub fn machine(proc: &Path) -> Source {
        Source::Machine { meminfo: proc.join("meminfo") }
    }

    /// A cgroup's own limit. Its swap is not read: a proof gives its cgroup none.
    pub fn cgroup(dir: &Path) -> Source {
        Source::Cgroup {
            max: dir.join("memory.max"),
            current: dir.join("memory.current"),
        }
    }

    /// A reading taken now, through `buf`; None where the source does not say how much is available.
    pub fn read(&self, buf: &mut [u8]) -> Option<Reading> {
        match self {
            Source::Machine { meminfo } => parse_meminfo(read_into(meminfo, buf)?),
            Source::Cgroup { max, current } => {
                let max = parse_number(read_into(max, buf)?)?;
                let current = parse_number(read_into(current, buf)?)?;
                Some(Reading {
                    total: max / 1024,
                    available: max.saturating_sub(current) / 1024,
                    swap_total: 0,
                    swap_free: 0,
                })
            }
        }
    }
}

/// The start of a file read into `buf`, with no allocation.
pub fn read_into<'a>(path: &Path, buf: &'a mut [u8]) -> Option<&'a [u8]> {
    let mut file = File::open(path).ok()?;
    let mut len = 0;
    while len < buf.len() {
        match file.read(&mut buf[len..]) {
            Ok(0) => break,
            Ok(n) => len += n,
            Err(_) => return None,
        }
    }
    Some(&buf[..len])
}

/// The number a text starts with, after any blanks; None when it starts with none (a cgroup's "max").
pub fn parse_number(text: &[u8]) -> Option<u64> {
    let digits = text.iter().skip_while(|b| b.is_ascii_whitespace()).take_while(|b| b.is_ascii_digit());
    let mut number: Option<u64> = None;
    for digit in digits {
        number = Some(number.unwrap_or(0).checked_mul(10)?.checked_add(u64::from(digit - b'0'))?);
    }
    number
}

fn parse_meminfo(text: &[u8]) -> Option<Reading> {
    Some(Reading {
        total: meminfo_field(text, b"MemTotal:")?,
        available: meminfo_field(text, b"MemAvailable:")?,
        swap_total: meminfo_field(text, b"SwapTotal:").unwrap_or(0),
        swap_free: meminfo_field(text, b"SwapFree:").unwrap_or(0),
    })
}

fn meminfo_field(text: &[u8], key: &[u8]) -> Option<u64> {
    text.split(|&b| b == b'\n').find_map(|line| line.strip_prefix(key)).and_then(parse_number)
}

#[cfg(test)]
mod tests {
    use super::*;

    const MEMINFO: &[u8] =
        b"MemTotal:       16000000 kB\nMemFree:          100000 kB\nMemAvailable:     700000 kB\nSwapTotal:             0 kB\nSwapFree:              0 kB\n";

    fn reading(available: u64, swap_total: u64, swap_free: u64) -> Reading {
        Reading {
            total: 16_000_000,
            available,
            swap_total,
            swap_free,
        }
    }

    #[test]
    fn meminfo_gives_the_four_sizes() {
        assert_eq!(parse_meminfo(MEMINFO), Some(reading(700_000, 0, 0)));
    }

    #[test]
    fn meminfo_without_memavailable_gives_no_reading() {
        assert_eq!(parse_meminfo(b"MemTotal: 16000000 kB\nMemFree: 100000 kB\n"), None);
    }

    #[test]
    fn the_floor_is_five_percent_of_all_memory() {
        assert_eq!(reading(0, 0, 0).floor(), 800_000);
    }

    #[test]
    fn under_the_floor_with_no_swap_a_program_has_to_stop() {
        assert!(reading(799_999, 0, 0).under_floor());
        assert!(!reading(800_000, 0, 0).under_floor());
    }

    #[test]
    fn swap_with_a_tenth_free_holds_the_guard_back() {
        assert!(!reading(1, 8_000_000, 800_000).under_floor());
        assert!(reading(1, 8_000_000, 799_999).under_floor());
    }

    #[test]
    fn under_half_the_floor_there_is_no_time_to_wait() {
        assert!(reading(399_999, 0, 0).under_half_floor());
        assert!(!reading(400_000, 0, 0).under_half_floor());
    }

    #[test]
    fn a_number_is_read_past_blanks_and_max_is_none() {
        assert_eq!(parse_number(b"  268435456\n"), Some(268_435_456));
        assert_eq!(parse_number(b"max\n"), None);
    }
}
