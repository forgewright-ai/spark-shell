//! The machine's facts a screen of its own shows: its short name, its distro,
//! the clock. The login screen and the lock say them the same way.

/// The machine's short name: up to its first dot.
pub fn host() -> String {
    let mut b = [0u8; 256];
    let ok = unsafe { libc::gethostname(b.as_mut_ptr() as *mut libc::c_char, b.len()) } == 0;
    let n = b.iter().position(|x| *x == 0).unwrap_or(b.len());
    crate::login::short_host(if ok { std::str::from_utf8(&b[..n]).unwrap_or("") } else { "" })
}

/// The kernel's release, as uname says it.
pub fn kernel() -> String {
    unsafe {
        let mut u: libc::utsname = std::mem::zeroed();
        if libc::uname(&mut u) != 0 {
            return String::new();
        }
        std::ffi::CStr::from_ptr(u.release.as_ptr()).to_string_lossy().into_owned()
    }
}

/// The distro line: os-release's name, with the kernel for a rolling one.
pub fn distro() -> String {
    let os = std::fs::read_to_string("/etc/os-release")
        .or_else(|_| std::fs::read_to_string("/usr/lib/os-release"))
        .unwrap_or_default();
    crate::login::distro(&os, &kernel())
}

/// The time and the day: "Sunday, October 18 \u{b7} 14:32", by the machine's own clock and zone.
pub fn clock() -> String {
    unsafe {
        crate::preferences::refresh_zone();
        let t = libc::time(std::ptr::null_mut());
        let mut tm: libc::tm = std::mem::zeroed();
        libc::localtime_r(&t, &mut tm);
        let f = |fmt: &[u8]| {
            let mut b = [0u8; 64];
            let n = libc::strftime(b.as_mut_ptr() as *mut libc::c_char, b.len(), fmt.as_ptr() as *const libc::c_char, &tm);
            String::from_utf8_lossy(&b[..n]).into_owned()
        };
        let time = f(if crate::preferences::read().twelve { b"%I:%M %p\0" } else { b"%H:%M\0" });
        format!("{} \u{b7} {time}", day(tm.tm_wday as usize, tm.tm_mon as usize, tm.tm_mday))
    }
}

/// The day in the language's order, "Sunday, October 18": a message with %A (the weekday, 0 for Sunday), %B (the
/// month, 0 for January) and %e (the day's number, no leading zero: %-d is not every libc's).
pub fn day(weekday: usize, month: usize, mday: i32) -> String {
    spark_theme::lang::fill_named(
        &spark_theme::lang::tr("%A, %B %e"),
        &[
            ('A', &crate::calendar::weekday_name(weekday)),
            ('B', &crate::calendar::month(month)),
            ('e', &mday.to_string()),
        ],
    )
}
