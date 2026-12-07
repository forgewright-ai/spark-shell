//! spark-guard: the memory guard of a spark-shell desktop. When available memory falls under the floor it
//! stops one of the person's programs, never the desktop's, and says so in one line on stdout. Two pure,
//! tested models: memory (how much is left, and the floor) and programs (which one to stop). The loop that
//! joins them, and the signals, are main's.

pub mod memory;
pub mod programs;
