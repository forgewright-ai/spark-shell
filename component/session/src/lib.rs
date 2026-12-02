//! The session of spark-shell: who signs in and how. One card for the login
//! screen and the lock (card.rs), their states (login.rs, lock.rs), the
//! talk with PAM that leads them (auth.rs, greetd.rs, pam.rs), and the
//! secrets typed into them (secret.rs). The windows they are drawn in are
//! spark-dialog's; the keyboard is spark-keyboard's.

pub mod auth;
pub mod card;
pub mod greetd;
pub mod icons;
pub mod lock;
pub mod login;
#[cfg(target_os = "linux")]
pub mod pam;
pub mod secret;

pub use spark_keyboard as keyboard;
