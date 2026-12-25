//! The dialog's icons, each drawn in a box of 16: the bar's and the dialog's own, written by component/bar/icons.py
//! (ICONS and DIALOG) from its drawings, never by hand. The types are the session's, so a row's icon and a step's
//! sign are painted alike.

pub use spark_session::icons::{Ink, Seg, Shape, BOX};

/// Every drawing's name: an icon, or an icon and its form.
pub const NAMES: [&str; 95] = [
    "menu",
    "lan",
    "bt",
    "bt-idle",
    "bt-off",
    "wifi",
    "wifi-fair",
    "wifi-weak",
    "wifi-none",
    "wifi-off",
    "out",
    "out-muted",
    "mic",
    "mic-muted",
    "media",
    "media-paused",
    "light",
    "kb",
    "battery-full",
    "battery-half",
    "battery-low",
    "battery-charging",
    "plane",
    "flag",
    "flag-none",
    "quiet",
    "due",
    "calendar",
    "stopwatch",
    "check",
    "pulse",
    "key",
    "vpn",
    "vpn-off",
    "lock",
    "drive",
    "update",
    "pad",
    "more",
    "power",
    "display",
    "printer",
    "phones",
    "caps",
    "night",
    "cpu",
    "memory",
    "temp",
    "disk",
    "apps",
    "folder",
    "folder-open",
    "archive",
    "tiles",
    "note",
    "gear",
    "computer",
    "question",
    "info",
    "theme",
    "wallpaper",
    "statusbar",
    "wall",
    "mouse",
    "touchpad",
    "person",
    "voice",
    "plug",
    "space",
    "bag",
    "logout",
    "restart",
    "up",
    "trash",
    "link",
    "harddisk",
    "usb",
    "sdcard",
    "share",
    "server",
    "page",
    "text",
    "document",
    "pdf",
    "markdown",
    "code",
    "json",
    "slides",
    "spreadsheet",
    "picture",
    "scanner",
    "video",
    "music",
    "back",
    "opens",
];

/// A drawing by its name; none for a name the dialog does not know.
pub fn shapes(name: &str) -> Option<&'static [Shape]> {
    Some(match name {
        "menu" => MENU,
        "lan" => LAN,
        "bt" => BT,
        "bt-idle" => BT_IDLE,
        "bt-off" => BT_OFF,
        "wifi" => WIFI,
        "wifi-fair" => WIFI_FAIR,
        "wifi-weak" => WIFI_WEAK,
        "wifi-none" => WIFI_NONE,
        "wifi-off" => WIFI_OFF,
        "out" => OUT,
        "out-muted" => OUT_MUTED,
        "mic" => MIC,
        "mic-muted" => MIC_MUTED,
        "media" => MEDIA,
        "media-paused" => MEDIA_PAUSED,
        "light" => LIGHT,
        "kb" => KB,
        "battery-full" => BATTERY_FULL,
        "battery-half" => BATTERY_HALF,
        "battery-low" => BATTERY_LOW,
        "battery-charging" => BATTERY_CHARGING,
        "plane" => PLANE,
        "flag" => FLAG,
        "flag-none" => FLAG_NONE,
        "quiet" => QUIET,
        "due" => DUE,
        "calendar" => CALENDAR,
        "stopwatch" => STOPWATCH,
        "check" => CHECK,
        "pulse" => PULSE,
        "key" => KEY,
        "vpn" => VPN,
        "vpn-off" => VPN_OFF,
        "lock" => LOCK,
        "drive" => DRIVE,
        "update" => UPDATE,
        "pad" => PAD,
        "more" => MORE,
        "power" => POWER,
        "display" => DISPLAY,
        "printer" => PRINTER,
        "phones" => PHONES,
        "caps" => CAPS,
        "night" => NIGHT,
        "cpu" => CPU,
        "memory" => MEMORY,
        "temp" => TEMP,
        "disk" => DISK,
        "apps" => APPS,
        "folder" => FOLDER,
        "folder-open" => FOLDER_OPEN,
        "archive" => ARCHIVE,
        "tiles" => TILES,
        "note" => NOTE,
        "gear" => GEAR,
        "computer" => COMPUTER,
        "question" => QUESTION,
        "info" => INFO,
        "theme" => THEME,
        "wallpaper" => WALLPAPER,
        "statusbar" => STATUSBAR,
        "wall" => WALL,
        "mouse" => MOUSE,
        "touchpad" => TOUCHPAD,
        "person" => PERSON,
        "voice" => VOICE,
        "plug" => PLUG,
        "space" => SPACE,
        "bag" => BAG,
        "logout" => LOGOUT,
        "restart" => RESTART,
        "up" => UP,
        "trash" => TRASH,
        "link" => LINK,
        "harddisk" => HARDDISK,
        "usb" => USB,
        "sdcard" => SDCARD,
        "share" => SHARE,
        "server" => SERVER,
        "page" => PAGE,
        "text" => TEXT,
        "document" => DOCUMENT,
        "pdf" => PDF,
        "markdown" => MARKDOWN,
        "code" => CODE,
        "json" => JSON,
        "slides" => SLIDES,
        "spreadsheet" => SPREADSHEET,
        "picture" => PICTURE,
        "scanner" => SCANNER,
        "video" => VIDEO,
        "music" => MUSIC,
        "back" => BACK,
        "opens" => OPENS,
        _ => return None,
    })
}

#[rustfmt::skip]
const MENU: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.0, 1.0), Seg::L(14.0, 1.0), Seg::L(14.0, 3.0), Seg::L(2.0, 3.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.0, 7.0), Seg::L(14.0, 7.0), Seg::L(14.0, 9.0), Seg::L(2.0, 9.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.0, 13.0), Seg::L(14.0, 13.0), Seg::L(14.0, 15.0), Seg::L(2.0, 15.0), Seg::Z] },
];

#[rustfmt::skip]
const LAN: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(1.9, 5.6), Seg::L(4.5, 3.0), Seg::L(7.1, 5.6)] },
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(4.5, 3.6), Seg::L(4.5, 13.8)] },
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(8.9, 10.4), Seg::L(11.5, 13.0), Seg::L(14.1, 10.4)] },
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(11.5, 2.2), Seg::L(11.5, 12.4)] },
];

#[rustfmt::skip]
const BT: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.9, path: &[Seg::M(4.6, 4.8), Seg::L(11.4, 11.2), Seg::L(8.0, 14.6), Seg::L(8.0, 1.4), Seg::L(11.4, 4.8), Seg::L(4.6, 11.2)] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.7, 6.5), Seg::L(3.2, 8.0), Seg::L(1.7, 9.5), Seg::L(0.2, 8.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(14.3, 6.5), Seg::L(15.8, 8.0), Seg::L(14.3, 9.5), Seg::L(12.8, 8.0), Seg::Z] },
];

#[rustfmt::skip]
const BT_IDLE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.9, path: &[Seg::M(4.6, 4.8), Seg::L(11.4, 11.2), Seg::L(8.0, 14.6), Seg::L(8.0, 1.4), Seg::L(11.4, 4.8), Seg::L(4.6, 11.2)] },
];

#[rustfmt::skip]
const BT_OFF: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.1, path: &[Seg::M(4.6, 4.8), Seg::L(11.4, 11.2), Seg::L(8.0, 14.6), Seg::L(8.0, 1.4), Seg::L(11.4, 4.8), Seg::L(4.6, 11.2)] },
];

#[rustfmt::skip]
const WIFI: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(-0.627, 5.973), Seg::C(1.661, 3.685, 4.764, 2.399, 8.0, 2.399), Seg::C(11.236, 2.399, 14.339, 3.685, 16.627, 5.973), Seg::L(14.505, 8.095), Seg::C(10.912, 4.503, 5.088, 4.503, 1.495, 8.095), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.626, 9.226), Seg::C(5.594, 6.258, 10.406, 6.258, 13.374, 9.226), Seg::L(11.253, 11.347), Seg::C(10.39, 10.484, 9.22, 9.999, 8.0, 9.999), Seg::C(6.78, 9.999, 5.61, 10.484, 4.747, 11.347), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 14.6), Seg::L(5.737, 12.337), Seg::C(6.337, 11.737, 7.151, 11.399, 8.0, 11.399), Seg::C(8.849, 11.399, 9.663, 11.737, 10.263, 12.337), Seg::Z] },
];

#[rustfmt::skip]
const WIFI_FAIR: &[Shape] = &[
    Shape { ink: Ink::Faint, stroke: 0.0, path: &[Seg::M(-0.627, 5.973), Seg::C(1.661, 3.685, 4.764, 2.399, 8.0, 2.399), Seg::C(11.236, 2.399, 14.339, 3.685, 16.627, 5.973), Seg::L(14.505, 8.095), Seg::C(10.912, 4.503, 5.088, 4.503, 1.495, 8.095), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.626, 9.226), Seg::C(5.594, 6.258, 10.406, 6.258, 13.374, 9.226), Seg::L(11.253, 11.347), Seg::C(10.39, 10.484, 9.22, 9.999, 8.0, 9.999), Seg::C(6.78, 9.999, 5.61, 10.484, 4.747, 11.347), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 14.6), Seg::L(5.737, 12.337), Seg::C(6.337, 11.737, 7.151, 11.399, 8.0, 11.399), Seg::C(8.849, 11.399, 9.663, 11.737, 10.263, 12.337), Seg::Z] },
];

#[rustfmt::skip]
const WIFI_WEAK: &[Shape] = &[
    Shape { ink: Ink::Faint, stroke: 0.0, path: &[Seg::M(-0.627, 5.973), Seg::C(1.661, 3.685, 4.764, 2.399, 8.0, 2.399), Seg::C(11.236, 2.399, 14.339, 3.685, 16.627, 5.973), Seg::L(14.505, 8.095), Seg::C(10.912, 4.503, 5.088, 4.503, 1.495, 8.095), Seg::Z] },
    Shape { ink: Ink::Faint, stroke: 0.0, path: &[Seg::M(2.626, 9.226), Seg::C(5.594, 6.258, 10.406, 6.258, 13.374, 9.226), Seg::L(11.253, 11.347), Seg::C(10.39, 10.484, 9.22, 9.999, 8.0, 9.999), Seg::C(6.78, 9.999, 5.61, 10.484, 4.747, 11.347), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 14.6), Seg::L(5.737, 12.337), Seg::C(6.337, 11.737, 7.151, 11.399, 8.0, 11.399), Seg::C(8.849, 11.399, 9.663, 11.737, 10.263, 12.337), Seg::Z] },
];

#[rustfmt::skip]
const WIFI_NONE: &[Shape] = &[
    Shape { ink: Ink::Faint, stroke: 0.0, path: &[Seg::M(-0.627, 5.973), Seg::C(1.661, 3.685, 4.764, 2.399, 8.0, 2.399), Seg::C(11.236, 2.399, 14.339, 3.685, 16.627, 5.973), Seg::L(14.505, 8.095), Seg::C(10.912, 4.503, 5.088, 4.503, 1.495, 8.095), Seg::Z] },
    Shape { ink: Ink::Faint, stroke: 0.0, path: &[Seg::M(2.626, 9.226), Seg::C(5.594, 6.258, 10.406, 6.258, 13.374, 9.226), Seg::L(11.253, 11.347), Seg::C(10.39, 10.484, 9.22, 9.999, 8.0, 9.999), Seg::C(6.78, 9.999, 5.61, 10.484, 4.747, 11.347), Seg::Z] },
    Shape { ink: Ink::Faint, stroke: 0.0, path: &[Seg::M(8.0, 14.6), Seg::L(5.737, 12.337), Seg::C(6.337, 11.737, 7.151, 11.399, 8.0, 11.399), Seg::C(8.849, 11.399, 9.663, 11.737, 10.263, 12.337), Seg::Z] },
];

#[rustfmt::skip]
const WIFI_OFF: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.3, path: &[Seg::M(8.0, 14.2), Seg::L(0.08, 6.28), Seg::C(2.18, 4.179, 5.029, 2.999, 8.0, 2.999), Seg::C(10.971, 2.999, 13.82, 4.179, 15.92, 6.28), Seg::Z] },
];

#[rustfmt::skip]
const OUT: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.6, 5.6), Seg::L(4.8, 5.6), Seg::L(9.2, 2.0), Seg::L(9.2, 14.0), Seg::L(4.8, 10.4), Seg::L(1.6, 10.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(11.0, 3.4), Seg::L(15.6, 8.0), Seg::L(11.0, 12.6), Seg::L(11.0, 10.0), Seg::L(13.0, 8.0), Seg::L(11.0, 6.0), Seg::Z] },
];

#[rustfmt::skip]
const OUT_MUTED: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(2.4, 6.2), Seg::L(5.0, 6.2), Seg::L(8.6, 3.2), Seg::L(8.6, 12.8), Seg::L(5.0, 9.8), Seg::L(2.4, 9.8), Seg::Z] },
];

#[rustfmt::skip]
const MIC: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 0.8), Seg::L(8.0, 0.8), Seg::C(9.712, 0.8, 11.1, 2.188, 11.1, 3.9), Seg::L(11.1, 7.5), Seg::C(11.1, 9.212, 9.712, 10.6, 8.0, 10.6), Seg::L(8.0, 10.6), Seg::C(6.288, 10.6, 4.9, 9.212, 4.9, 7.5), Seg::L(4.9, 3.9), Seg::C(4.9, 2.188, 6.288, 0.8, 8.0, 0.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 1.8, path: &[Seg::M(2.4, 7.6), Seg::L(2.4, 8.6), Seg::C(2.4, 11.693, 4.907, 14.2, 8.0, 14.2), Seg::C(11.093, 14.2, 13.6, 11.693, 13.6, 8.6), Seg::L(13.6, 7.6)] },
    Shape { ink: Ink::On, stroke: 1.8, path: &[Seg::M(8.0, 14.2), Seg::L(8.0, 16.0)] },
];

#[rustfmt::skip]
const MIC_MUTED: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(8.0, 1.55), Seg::L(8.0, 1.55), Seg::C(9.298, 1.55, 10.35, 2.602, 10.35, 3.9), Seg::L(10.35, 7.5), Seg::C(10.35, 8.798, 9.298, 9.85, 8.0, 9.85), Seg::L(8.0, 9.85), Seg::C(6.702, 9.85, 5.65, 8.798, 5.65, 7.5), Seg::L(5.65, 3.9), Seg::C(5.65, 2.602, 6.702, 1.55, 8.0, 1.55), Seg::Z] },
    Shape { ink: Ink::On, stroke: 1.8, path: &[Seg::M(2.4, 7.6), Seg::L(2.4, 8.6), Seg::C(2.4, 11.693, 4.907, 14.2, 8.0, 14.2), Seg::C(11.093, 14.2, 13.6, 11.693, 13.6, 8.6), Seg::L(13.6, 7.6)] },
    Shape { ink: Ink::On, stroke: 1.8, path: &[Seg::M(8.0, 14.2), Seg::L(8.0, 16.0)] },
];

#[rustfmt::skip]
const MEDIA: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(3.4, 1.8), Seg::L(14.2, 8.0), Seg::L(3.4, 14.2), Seg::Z] },
];

#[rustfmt::skip]
const MEDIA_PAUSED: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(4.4, 3.4), Seg::L(12.4, 8.0), Seg::L(4.4, 12.6), Seg::Z] },
];

#[rustfmt::skip]
const LIGHT: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(5.1, 8.0), Seg::C(5.1, 6.398, 6.398, 5.1, 8.0, 5.1), Seg::C(9.602, 5.1, 10.9, 6.398, 10.9, 8.0), Seg::C(10.9, 9.602, 9.602, 10.9, 8.0, 10.9), Seg::C(6.398, 10.9, 5.1, 9.602, 5.1, 8.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 1.7, path: &[Seg::M(12.7, 8.0), Seg::L(15.2, 8.0)] },
    Shape { ink: Ink::On, stroke: 1.7, path: &[Seg::M(11.182, 11.182), Seg::L(12.667, 12.667)] },
    Shape { ink: Ink::On, stroke: 1.7, path: &[Seg::M(8.0, 12.7), Seg::L(8.0, 15.2)] },
    Shape { ink: Ink::On, stroke: 1.7, path: &[Seg::M(4.818, 11.182), Seg::L(3.333, 12.667)] },
    Shape { ink: Ink::On, stroke: 1.7, path: &[Seg::M(3.3, 8.0), Seg::L(0.8, 8.0)] },
    Shape { ink: Ink::On, stroke: 1.7, path: &[Seg::M(4.818, 4.818), Seg::L(3.333, 3.333)] },
    Shape { ink: Ink::On, stroke: 1.7, path: &[Seg::M(8.0, 3.3), Seg::L(8.0, 0.8)] },
    Shape { ink: Ink::On, stroke: 1.7, path: &[Seg::M(11.182, 4.818), Seg::L(12.667, 3.333)] },
];

#[rustfmt::skip]
const KB: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.8, 3.6), Seg::L(13.2, 3.6), Seg::C(14.194, 3.6, 15.0, 4.406, 15.0, 5.4), Seg::L(15.0, 10.6), Seg::C(15.0, 11.594, 14.194, 12.4, 13.2, 12.4), Seg::L(2.8, 12.4), Seg::C(1.806, 12.4, 1.0, 11.594, 1.0, 10.6), Seg::L(1.0, 5.4), Seg::C(1.0, 4.406, 1.806, 3.6, 2.8, 3.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.9, 5.4), Seg::L(4.5, 5.4), Seg::L(4.5, 7.0), Seg::L(2.9, 7.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(5.77, 5.4), Seg::L(7.37, 5.4), Seg::L(7.37, 7.0), Seg::L(5.77, 7.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.63, 5.4), Seg::L(10.23, 5.4), Seg::L(10.23, 7.0), Seg::L(8.63, 7.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(11.5, 5.4), Seg::L(13.1, 5.4), Seg::L(13.1, 7.0), Seg::L(11.5, 7.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.6, 8.8), Seg::L(11.4, 8.8), Seg::L(11.4, 10.4), Seg::L(4.6, 10.4), Seg::Z] },
];

#[rustfmt::skip]
const BATTERY_FULL: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(2.6, 4.6), Seg::L(11.8, 4.6), Seg::C(12.684, 4.6, 13.4, 5.316, 13.4, 6.2), Seg::L(13.4, 9.8), Seg::C(13.4, 10.684, 12.684, 11.4, 11.8, 11.4), Seg::L(2.6, 11.4), Seg::C(1.716, 11.4, 1.0, 10.684, 1.0, 9.8), Seg::L(1.0, 6.2), Seg::C(1.0, 5.316, 1.716, 4.6, 2.6, 4.6), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(14.0, 6.6), Seg::L(15.4, 6.6), Seg::L(15.4, 9.4), Seg::L(14.0, 9.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.7, 6.3), Seg::L(11.7, 6.3), Seg::L(11.7, 9.7), Seg::L(2.7, 9.7), Seg::Z] },
];

#[rustfmt::skip]
const BATTERY_HALF: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(2.6, 4.6), Seg::L(11.8, 4.6), Seg::C(12.684, 4.6, 13.4, 5.316, 13.4, 6.2), Seg::L(13.4, 9.8), Seg::C(13.4, 10.684, 12.684, 11.4, 11.8, 11.4), Seg::L(2.6, 11.4), Seg::C(1.716, 11.4, 1.0, 10.684, 1.0, 9.8), Seg::L(1.0, 6.2), Seg::C(1.0, 5.316, 1.716, 4.6, 2.6, 4.6), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(14.0, 6.6), Seg::L(15.4, 6.6), Seg::L(15.4, 9.4), Seg::L(14.0, 9.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.7, 6.3), Seg::L(7.2, 6.3), Seg::L(7.2, 9.7), Seg::L(2.7, 9.7), Seg::Z] },
];

#[rustfmt::skip]
const BATTERY_LOW: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(2.6, 4.6), Seg::L(11.8, 4.6), Seg::C(12.684, 4.6, 13.4, 5.316, 13.4, 6.2), Seg::L(13.4, 9.8), Seg::C(13.4, 10.684, 12.684, 11.4, 11.8, 11.4), Seg::L(2.6, 11.4), Seg::C(1.716, 11.4, 1.0, 10.684, 1.0, 9.8), Seg::L(1.0, 6.2), Seg::C(1.0, 5.316, 1.716, 4.6, 2.6, 4.6), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(14.0, 6.6), Seg::L(15.4, 6.6), Seg::L(15.4, 9.4), Seg::L(14.0, 9.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.7, 6.3), Seg::L(4.14, 6.3), Seg::L(4.14, 9.7), Seg::L(2.7, 9.7), Seg::Z] },
];

#[rustfmt::skip]
const BATTERY_CHARGING: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(2.6, 4.6), Seg::L(11.8, 4.6), Seg::C(12.684, 4.6, 13.4, 5.316, 13.4, 6.2), Seg::L(13.4, 9.8), Seg::C(13.4, 10.684, 12.684, 11.4, 11.8, 11.4), Seg::L(2.6, 11.4), Seg::C(1.716, 11.4, 1.0, 10.684, 1.0, 9.8), Seg::L(1.0, 6.2), Seg::C(1.0, 5.316, 1.716, 4.6, 2.6, 4.6), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(14.0, 6.6), Seg::L(15.4, 6.6), Seg::L(15.4, 9.4), Seg::L(14.0, 9.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.4, 5.6), Seg::L(5.2, 8.5), Seg::L(7.0, 8.5), Seg::L(6.0, 10.4), Seg::L(9.2, 7.5), Seg::L(7.4, 7.5), Seg::Z] },
];

#[rustfmt::skip]
const PLANE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 0.8), Seg::L(9.2, 2.6), Seg::L(9.2, 5.4), Seg::L(15.2, 9.6), Seg::L(15.2, 11.6), Seg::L(9.2, 9.2), Seg::L(9.2, 12.2), Seg::L(11.4, 14.0), Seg::L(11.4, 15.4), Seg::L(8.0, 14.4), Seg::L(4.6, 15.4), Seg::L(4.6, 14.0), Seg::L(6.8, 12.2), Seg::L(6.8, 9.2), Seg::L(0.8, 11.6), Seg::L(0.8, 9.6), Seg::L(6.8, 5.4), Seg::L(6.8, 2.6), Seg::Z] },
];

#[rustfmt::skip]
const FLAG: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.8, 1.4), Seg::L(4.6, 1.4), Seg::L(4.6, 14.6), Seg::L(2.8, 14.6), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(5.6, 2.4), Seg::L(14.2, 2.4), Seg::L(11.4, 5.8), Seg::L(14.2, 9.2), Seg::L(5.6, 9.2), Seg::Z] },
];

#[rustfmt::skip]
const FLAG_NONE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.8, 1.4), Seg::L(4.6, 1.4), Seg::L(4.6, 14.6), Seg::L(2.8, 14.6), Seg::Z] },
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(5.6, 2.4), Seg::L(14.2, 2.4), Seg::L(11.4, 5.8), Seg::L(14.2, 9.2), Seg::L(5.6, 9.2), Seg::Z] },
];

#[rustfmt::skip]
const QUIET: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 1.4), Seg::L(14.6, 8.0), Seg::L(8.0, 14.6), Seg::L(1.4, 8.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.7, 7.0), Seg::L(11.3, 7.0), Seg::L(11.3, 9.0), Seg::L(4.7, 9.0), Seg::Z] },
];

#[rustfmt::skip]
const DUE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.6, 1.4), Seg::L(13.4, 1.4), Seg::L(13.4, 3.2), Seg::L(2.6, 3.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.6, 12.8), Seg::L(13.4, 12.8), Seg::L(13.4, 14.6), Seg::L(2.6, 14.6), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(3.8, 4.0), Seg::L(12.2, 4.0), Seg::L(8.0, 7.7), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 8.3), Seg::L(12.2, 12.0), Seg::L(3.8, 12.0), Seg::Z] },
];

#[rustfmt::skip]
const CALENDAR: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.0, 0.8), Seg::L(5.8, 0.8), Seg::L(5.8, 3.4), Seg::L(4.0, 3.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(10.2, 0.8), Seg::L(12.0, 0.8), Seg::L(12.0, 3.4), Seg::L(10.2, 3.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(3.0, 2.6), Seg::L(13.0, 2.6), Seg::C(13.994, 2.6, 14.8, 3.406, 14.8, 4.4), Seg::L(14.8, 13.2), Seg::C(14.8, 14.194, 13.994, 15.0, 13.0, 15.0), Seg::L(3.0, 15.0), Seg::C(2.006, 15.0, 1.2, 14.194, 1.2, 13.2), Seg::L(1.2, 4.4), Seg::C(1.2, 3.406, 2.006, 2.6, 3.0, 2.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(1.2, 6.0), Seg::L(14.8, 6.0), Seg::L(14.8, 7.2), Seg::L(1.2, 7.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 9.2), Seg::L(9.9, 11.1), Seg::L(8.0, 13.0), Seg::L(6.1, 11.1), Seg::Z] },
];

#[rustfmt::skip]
const STOPWATCH: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(6.4, 0.6), Seg::L(9.6, 0.6), Seg::L(9.6, 2.2), Seg::L(6.4, 2.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.3, 2.0), Seg::L(8.7, 2.0), Seg::L(8.7, 3.4), Seg::L(7.3, 3.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(11.4, 3.2), Seg::L(12.5, 2.1), Seg::L(14.1, 3.7), Seg::L(13.0, 4.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.2, 9.7), Seg::C(2.2, 6.497, 4.797, 3.9, 8.0, 3.9), Seg::C(11.203, 3.9, 13.8, 6.497, 13.8, 9.7), Seg::C(13.8, 12.903, 11.203, 15.5, 8.0, 15.5), Seg::C(4.797, 15.5, 2.2, 12.903, 2.2, 9.7), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 1.5, path: &[Seg::M(8.0, 10.4), Seg::L(8.0, 5.8)] },
    Shape { ink: Ink::Off, stroke: 1.5, path: &[Seg::M(7.3, 9.7), Seg::L(10.6, 9.7)] },
];

#[rustfmt::skip]
const CHECK: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 2.6, path: &[Seg::M(2.2, 8.4), Seg::L(6.2, 12.4), Seg::L(13.8, 3.8)] },
];

#[rustfmt::skip]
const PULSE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.9, path: &[Seg::M(0.8, 8.6), Seg::L(4.0, 8.6), Seg::L(5.9, 3.4), Seg::L(8.6, 13.2), Seg::L(10.6, 6.4), Seg::L(11.8, 8.6), Seg::L(15.2, 8.6)] },
];

#[rustfmt::skip]
const KEY: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.8, 3.8), Seg::L(9.0, 8.0), Seg::L(4.8, 12.2), Seg::L(0.6, 8.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.8, 6.5), Seg::L(6.3, 8.0), Seg::L(4.8, 9.5), Seg::L(3.3, 8.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 7.1), Seg::L(15.2, 7.1), Seg::L(15.2, 8.9), Seg::L(8.0, 8.9), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(11.0, 8.9), Seg::L(12.6, 8.9), Seg::L(12.6, 11.5), Seg::L(11.0, 11.5), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(13.6, 8.9), Seg::L(15.2, 8.9), Seg::L(15.2, 10.7), Seg::L(13.6, 10.7), Seg::Z] },
];

#[rustfmt::skip]
const VPN: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 0.9), Seg::L(14.0, 3.1), Seg::L(14.0, 7.8), Seg::C(14.0, 11.5, 11.2, 14.2, 8.0, 15.4), Seg::C(4.8, 14.2, 2.0, 11.5, 2.0, 7.8), Seg::L(2.0, 3.1), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 5.6), Seg::L(10.0, 7.6), Seg::L(8.0, 9.6), Seg::L(6.0, 7.6), Seg::Z] },
];

#[rustfmt::skip]
const VPN_OFF: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(8.0, 1.9), Seg::L(13.2, 3.8), Seg::L(13.2, 7.8), Seg::C(13.2, 10.9, 10.8, 13.2, 8.0, 14.4), Seg::C(5.2, 13.2, 2.8, 10.9, 2.8, 7.8), Seg::L(2.8, 3.8), Seg::Z] },
];

#[rustfmt::skip]
const LOCK: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.8, path: &[Seg::M(5.0, 7.4), Seg::L(5.0, 5.0), Seg::C(5.0, 3.343, 6.343, 2.0, 8.0, 2.0), Seg::C(9.657, 2.0, 11.0, 3.343, 11.0, 5.0), Seg::L(11.0, 7.4)] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.6, 7.0), Seg::L(11.4, 7.0), Seg::C(12.284, 7.0, 13.0, 7.716, 13.0, 8.6), Seg::L(13.0, 12.8), Seg::C(13.0, 13.684, 12.284, 14.4, 11.4, 14.4), Seg::L(4.6, 14.4), Seg::C(3.716, 14.4, 3.0, 13.684, 3.0, 12.8), Seg::L(3.0, 8.6), Seg::C(3.0, 7.716, 3.716, 7.0, 4.6, 7.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 9.3), Seg::L(9.4, 10.7), Seg::L(8.0, 12.1), Seg::L(6.6, 10.7), Seg::Z] },
];

#[rustfmt::skip]
const DRIVE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 2.6), Seg::L(14.2, 9.0), Seg::L(1.8, 9.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.8, 11.0), Seg::L(14.2, 11.0), Seg::L(14.2, 13.4), Seg::L(1.8, 13.4), Seg::Z] },
];

#[rustfmt::skip]
const UPDATE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(8.0, 1.6), Seg::L(8.0, 9.0)] },
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(4.2, 5.8), Seg::L(8.0, 9.6), Seg::L(11.8, 5.8)] },
    Shape { ink: Ink::On, stroke: 1.8, path: &[Seg::M(2.0, 10.6), Seg::L(2.0, 13.8), Seg::L(14.0, 13.8), Seg::L(14.0, 10.6)] },
];

#[rustfmt::skip]
const PAD: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(3.2, 2.4), Seg::L(12.8, 2.4), Seg::C(13.794, 2.4, 14.6, 3.206, 14.6, 4.2), Seg::L(14.6, 11.8), Seg::C(14.6, 12.794, 13.794, 13.6, 12.8, 13.6), Seg::L(3.2, 13.6), Seg::C(2.206, 13.6, 1.4, 12.794, 1.4, 11.8), Seg::L(1.4, 4.2), Seg::C(1.4, 3.206, 2.206, 2.4, 3.2, 2.4), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.2, 9.4), Seg::L(11.8, 9.4), Seg::L(11.8, 11.2), Seg::L(4.2, 11.2), Seg::Z] },
];

#[rustfmt::skip]
const MORE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.8, 6.3), Seg::L(4.5, 8.0), Seg::L(2.8, 9.7), Seg::L(1.1, 8.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 6.3), Seg::L(9.7, 8.0), Seg::L(8.0, 9.7), Seg::L(6.3, 8.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(13.2, 6.3), Seg::L(14.9, 8.0), Seg::L(13.2, 9.7), Seg::L(11.5, 8.0), Seg::Z] },
];

#[rustfmt::skip]
const POWER: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(11.571, 4.43), Seg::C(13.522, 5.954, 14.29, 8.548, 13.484, 10.889), Seg::C(12.678, 13.229, 10.475, 14.8, 8.0, 14.8), Seg::C(5.525, 14.8, 3.322, 13.229, 2.516, 10.889), Seg::C(1.71, 8.548, 2.478, 5.954, 4.429, 4.43)] },
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(8.0, 1.0), Seg::L(8.0, 8.2)] },
];

#[rustfmt::skip]
const DISPLAY: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.6, 2.0), Seg::L(13.4, 2.0), Seg::C(14.284, 2.0, 15.0, 2.716, 15.0, 3.6), Seg::L(15.0, 10.0), Seg::C(15.0, 10.884, 14.284, 11.6, 13.4, 11.6), Seg::L(2.6, 11.6), Seg::C(1.716, 11.6, 1.0, 10.884, 1.0, 10.0), Seg::L(1.0, 3.6), Seg::C(1.0, 2.716, 1.716, 2.0, 2.6, 2.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.0, 11.6), Seg::L(9.0, 11.6), Seg::L(9.0, 13.4), Seg::L(7.0, 13.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.4, 13.2), Seg::L(11.6, 13.2), Seg::L(11.6, 14.8), Seg::L(4.4, 14.8), Seg::Z] },
];

#[rustfmt::skip]
const PRINTER: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.2, 1.4), Seg::L(11.8, 1.4), Seg::L(11.8, 4.8), Seg::L(4.2, 4.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.6, 5.8), Seg::L(13.4, 5.8), Seg::C(14.173, 5.8, 14.8, 6.427, 14.8, 7.2), Seg::L(14.8, 10.8), Seg::C(14.8, 11.573, 14.173, 12.2, 13.4, 12.2), Seg::L(2.6, 12.2), Seg::C(1.827, 12.2, 1.2, 11.573, 1.2, 10.8), Seg::L(1.2, 7.2), Seg::C(1.2, 6.427, 1.827, 5.8, 2.6, 5.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.2, 9.8), Seg::L(11.8, 9.8), Seg::L(11.8, 12.2), Seg::L(4.2, 12.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(5.2, 10.8), Seg::L(10.8, 10.8), Seg::L(10.8, 14.8), Seg::L(5.2, 14.8), Seg::Z] },
];

#[rustfmt::skip]
const PHONES: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.9, path: &[Seg::M(2.6, 10.4), Seg::L(2.6, 8.4), Seg::C(2.6, 5.418, 5.018, 3.0, 8.0, 3.0), Seg::C(10.982, 3.0, 13.4, 5.418, 13.4, 8.4), Seg::L(13.4, 10.4)] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.8, 9.0), Seg::L(3.4, 9.0), Seg::C(4.173, 9.0, 4.8, 9.627, 4.8, 10.4), Seg::L(4.8, 13.4), Seg::C(4.8, 14.173, 4.173, 14.8, 3.4, 14.8), Seg::L(2.8, 14.8), Seg::C(2.027, 14.8, 1.4, 14.173, 1.4, 13.4), Seg::L(1.4, 10.4), Seg::C(1.4, 9.627, 2.027, 9.0, 2.8, 9.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(12.6, 9.0), Seg::L(13.2, 9.0), Seg::C(13.973, 9.0, 14.6, 9.627, 14.6, 10.4), Seg::L(14.6, 13.4), Seg::C(14.6, 14.173, 13.973, 14.8, 13.2, 14.8), Seg::L(12.6, 14.8), Seg::C(11.827, 14.8, 11.2, 14.173, 11.2, 13.4), Seg::L(11.2, 10.4), Seg::C(11.2, 9.627, 11.827, 9.0, 12.6, 9.0), Seg::Z] },
];

#[rustfmt::skip]
const CAPS: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 1.2), Seg::L(14.2, 7.6), Seg::L(10.7, 7.6), Seg::L(10.7, 11.0), Seg::L(5.3, 11.0), Seg::L(5.3, 7.6), Seg::L(1.8, 7.6), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(5.3, 12.6), Seg::L(10.7, 12.6), Seg::L(10.7, 14.8), Seg::L(5.3, 14.8), Seg::Z] },
];

#[rustfmt::skip]
const NIGHT: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(9.6, 1.7), Seg::C(6.2, 0.828, 2.722, 2.812, 1.743, 6.183), Seg::C(0.764, 9.554, 2.638, 13.093, 5.976, 14.178), Seg::C(9.313, 15.263, 12.91, 13.502, 14.1, 10.2), Seg::C(12.072, 10.23, 10.198, 9.12, 9.249, 7.327), Seg::C(8.3, 5.534, 8.435, 3.361, 9.6, 1.7), Seg::Z] },
];

#[rustfmt::skip]
const CPU: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.8, 3.4), Seg::L(11.2, 3.4), Seg::C(11.973, 3.4, 12.6, 4.027, 12.6, 4.8), Seg::L(12.6, 11.2), Seg::C(12.6, 11.973, 11.973, 12.6, 11.2, 12.6), Seg::L(4.8, 12.6), Seg::C(4.027, 12.6, 3.4, 11.973, 3.4, 11.2), Seg::L(3.4, 4.8), Seg::C(3.4, 4.027, 4.027, 3.4, 4.8, 3.4), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(6.5, 5.9), Seg::L(9.5, 5.9), Seg::C(9.831, 5.9, 10.1, 6.169, 10.1, 6.5), Seg::L(10.1, 9.5), Seg::C(10.1, 9.831, 9.831, 10.1, 9.5, 10.1), Seg::L(6.5, 10.1), Seg::C(6.169, 10.1, 5.9, 9.831, 5.9, 9.5), Seg::L(5.9, 6.5), Seg::C(5.9, 6.169, 6.169, 5.9, 6.5, 5.9), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.9, 0.6), Seg::L(6.5, 0.6), Seg::L(6.5, 3.0), Seg::L(4.9, 3.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.9, 13.0), Seg::L(6.5, 13.0), Seg::L(6.5, 15.4), Seg::L(4.9, 15.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(0.6, 4.9), Seg::L(3.0, 4.9), Seg::L(3.0, 6.5), Seg::L(0.6, 6.5), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(13.0, 4.9), Seg::L(15.4, 4.9), Seg::L(15.4, 6.5), Seg::L(13.0, 6.5), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.2, 0.6), Seg::L(8.8, 0.6), Seg::L(8.8, 3.0), Seg::L(7.2, 3.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.2, 13.0), Seg::L(8.8, 13.0), Seg::L(8.8, 15.4), Seg::L(7.2, 15.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(0.6, 7.2), Seg::L(3.0, 7.2), Seg::L(3.0, 8.8), Seg::L(0.6, 8.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(13.0, 7.2), Seg::L(15.4, 7.2), Seg::L(15.4, 8.8), Seg::L(13.0, 8.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(9.5, 0.6), Seg::L(11.1, 0.6), Seg::L(11.1, 3.0), Seg::L(9.5, 3.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(9.5, 13.0), Seg::L(11.1, 13.0), Seg::L(11.1, 15.4), Seg::L(9.5, 15.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(0.6, 9.5), Seg::L(3.0, 9.5), Seg::L(3.0, 11.1), Seg::L(0.6, 11.1), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(13.0, 9.5), Seg::L(15.4, 9.5), Seg::L(15.4, 11.1), Seg::L(13.0, 11.1), Seg::Z] },
];

#[rustfmt::skip]
const MEMORY: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.0, 3.2), Seg::L(14.0, 3.2), Seg::C(14.663, 3.2, 15.2, 3.737, 15.2, 4.4), Seg::L(15.2, 10.0), Seg::C(15.2, 10.663, 14.663, 11.2, 14.0, 11.2), Seg::L(2.0, 11.2), Seg::C(1.337, 11.2, 0.8, 10.663, 0.8, 10.0), Seg::L(0.8, 4.4), Seg::C(0.8, 3.737, 1.337, 3.2, 2.0, 3.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.4, 5.4), Seg::L(5.6, 5.4), Seg::L(5.6, 8.8), Seg::L(2.4, 8.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(6.4, 5.4), Seg::L(9.6, 5.4), Seg::L(9.6, 8.8), Seg::L(6.4, 8.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(10.4, 5.4), Seg::L(13.6, 5.4), Seg::L(13.6, 8.8), Seg::L(10.4, 8.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(7.2, 9.2), Seg::L(8.8, 9.2), Seg::L(8.8, 11.2), Seg::L(7.2, 11.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.0, 12.4), Seg::L(3.8, 12.4), Seg::L(3.8, 14.8), Seg::L(2.0, 14.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.4, 12.4), Seg::L(6.2, 12.4), Seg::L(6.2, 14.8), Seg::L(4.4, 14.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(9.8, 12.4), Seg::L(11.6, 12.4), Seg::L(11.6, 14.8), Seg::L(9.8, 14.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(12.2, 12.4), Seg::L(14.0, 12.4), Seg::L(14.0, 14.8), Seg::L(12.2, 14.8), Seg::Z] },
];

#[rustfmt::skip]
const TEMP: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(6.0, 9.2), Seg::L(6.0, 3.2), Seg::C(6.0, 2.095, 6.895, 1.2, 8.0, 1.2), Seg::C(9.105, 1.2, 10.0, 2.095, 10.0, 3.2), Seg::L(10.0, 9.2)] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.6, 12.2), Seg::C(4.6, 10.322, 6.122, 8.8, 8.0, 8.8), Seg::C(9.878, 8.8, 11.4, 10.322, 11.4, 12.2), Seg::C(11.4, 14.078, 9.878, 15.6, 8.0, 15.6), Seg::C(6.122, 15.6, 4.6, 14.078, 4.6, 12.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.2, 4.6), Seg::L(8.8, 4.6), Seg::L(8.8, 11.0), Seg::L(7.2, 11.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(11.6, 4.4), Seg::L(14.0, 4.4)] },
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(11.6, 7.2), Seg::L(14.0, 7.2)] },
];

#[rustfmt::skip]
const DISK: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(3.4, 1.0), Seg::L(12.6, 1.0), Seg::C(13.594, 1.0, 14.4, 1.806, 14.4, 2.8), Seg::L(14.4, 13.2), Seg::C(14.4, 14.194, 13.594, 15.0, 12.6, 15.0), Seg::L(3.4, 15.0), Seg::C(2.406, 15.0, 1.6, 14.194, 1.6, 13.2), Seg::L(1.6, 2.8), Seg::C(1.6, 1.806, 2.406, 1.0, 3.4, 1.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(3.6, 7.0), Seg::C(3.6, 4.57, 5.57, 2.6, 8.0, 2.6), Seg::C(10.43, 2.6, 12.4, 4.57, 12.4, 7.0), Seg::C(12.4, 9.43, 10.43, 11.4, 8.0, 11.4), Seg::C(5.57, 11.4, 3.6, 9.43, 3.6, 7.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 5.6), Seg::L(9.4, 7.0), Seg::L(8.0, 8.4), Seg::L(6.6, 7.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 1.6, path: &[Seg::M(12.6, 13.0), Seg::L(9.2, 8.6)] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(3.4, 12.2), Seg::L(5.8, 12.2), Seg::L(5.8, 13.6), Seg::L(3.4, 13.6), Seg::Z] },
];

#[rustfmt::skip]
const APPS: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 0.6), Seg::L(11.0, 3.6), Seg::L(11.0, 11.4), Seg::L(5.0, 11.4), Seg::L(5.0, 3.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 4.7), Seg::L(9.5, 6.2), Seg::L(8.0, 7.7), Seg::L(6.5, 6.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.0, 7.6), Seg::L(4.0, 12.6), Seg::L(1.4, 15.2), Seg::L(1.4, 10.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(12.0, 7.6), Seg::L(12.0, 12.6), Seg::L(14.6, 15.2), Seg::L(14.6, 10.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(6.4, 12.6), Seg::L(9.6, 12.6), Seg::L(9.6, 15.2), Seg::L(6.4, 15.2), Seg::Z] },
];

#[rustfmt::skip]
const FOLDER: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 1.8), Seg::L(6.4, 1.8), Seg::L(8.4, 3.8), Seg::L(15.0, 3.8), Seg::L(15.0, 14.2), Seg::L(1.0, 14.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(1.0, 5.6), Seg::L(15.0, 5.6), Seg::L(15.0, 6.8), Seg::L(1.0, 6.8), Seg::Z] },
];

#[rustfmt::skip]
const FOLDER_OPEN: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 1.8), Seg::L(6.4, 1.8), Seg::L(8.4, 3.8), Seg::L(14.4, 3.8), Seg::L(14.4, 7.6), Seg::L(4.2, 7.6), Seg::L(1.0, 14.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 2.4, path: &[Seg::M(4.2, 7.6), Seg::L(15.6, 7.6), Seg::L(12.4, 14.2), Seg::L(1.0, 14.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.2, 7.6), Seg::L(15.6, 7.6), Seg::L(12.4, 14.2), Seg::L(1.0, 14.2), Seg::Z] },
];

#[rustfmt::skip]
const ARCHIVE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 1.8), Seg::L(6.4, 1.8), Seg::L(8.4, 3.8), Seg::L(15.0, 3.8), Seg::L(15.0, 14.2), Seg::L(1.0, 14.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(1.0, 5.6), Seg::L(15.0, 5.6), Seg::L(15.0, 6.8), Seg::L(1.0, 6.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(6.8, 4.4), Seg::L(8.0, 4.4), Seg::L(8.0, 5.6), Seg::L(6.8, 5.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 6.8), Seg::L(9.2, 6.8), Seg::L(9.2, 8.0), Seg::L(8.0, 8.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(6.8, 8.0), Seg::L(8.0, 8.0), Seg::L(8.0, 9.2), Seg::L(6.8, 9.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 9.2), Seg::L(9.2, 9.2), Seg::L(9.2, 10.4), Seg::L(8.0, 10.4), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(6.6, 10.4), Seg::L(9.4, 10.4), Seg::L(9.4, 13.2), Seg::L(6.6, 13.2), Seg::Z] },
];

#[rustfmt::skip]
const TILES: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 1.6), Seg::L(8.4, 1.6), Seg::L(8.4, 14.4), Seg::L(1.0, 14.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(9.8, 1.6), Seg::L(15.0, 1.6), Seg::L(15.0, 7.3), Seg::L(9.8, 7.3), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(9.8, 8.7), Seg::L(15.0, 8.7), Seg::L(15.0, 14.4), Seg::L(9.8, 14.4), Seg::Z] },
];

#[rustfmt::skip]
const NOTE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.6, 1.2), Seg::L(14.4, 1.2), Seg::L(14.4, 9.6), Seg::L(9.6, 9.6), Seg::L(9.6, 14.8), Seg::L(1.6, 14.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(11.0, 11.0), Seg::L(14.4, 11.0), Seg::L(11.0, 14.4), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.0, 4.2), Seg::L(12.0, 4.2), Seg::L(12.0, 5.6), Seg::L(4.0, 5.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.0, 7.2), Seg::L(12.0, 7.2), Seg::L(12.0, 8.6), Seg::L(4.0, 8.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.0, 10.2), Seg::L(7.8, 10.2), Seg::L(7.8, 11.6), Seg::L(4.0, 11.6), Seg::Z] },
];

#[rustfmt::skip]
const GEAR: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(13.262, 6.785), Seg::L(15.496, 6.746), Seg::L(15.496, 9.254), Seg::L(13.262, 9.215), Seg::L(12.579, 10.862), Seg::L(14.187, 12.413), Seg::L(12.413, 14.187), Seg::L(10.862, 12.579), Seg::L(9.215, 13.262), Seg::L(9.254, 15.496), Seg::L(6.746, 15.496), Seg::L(6.785, 13.262), Seg::L(5.138, 12.579), Seg::L(3.587, 14.187), Seg::L(1.813, 12.413), Seg::L(3.421, 10.862), Seg::L(2.738, 9.215), Seg::L(0.504, 9.254), Seg::L(0.504, 6.746), Seg::L(2.738, 6.785), Seg::L(3.421, 5.138), Seg::L(1.813, 3.587), Seg::L(3.587, 1.813), Seg::L(5.138, 3.421), Seg::L(6.785, 2.738), Seg::L(6.746, 0.504), Seg::L(9.254, 0.504), Seg::L(9.215, 2.738), Seg::L(10.862, 3.421), Seg::L(12.413, 1.813), Seg::L(14.187, 3.587), Seg::L(12.579, 5.138), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 5.4), Seg::L(10.6, 8.0), Seg::L(8.0, 10.6), Seg::L(5.4, 8.0), Seg::Z] },
];

#[rustfmt::skip]
const COMPUTER: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(3.4, 0.8), Seg::L(12.6, 0.8), Seg::L(12.6, 15.2), Seg::L(3.4, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(5.4, 3.0), Seg::L(10.6, 3.0), Seg::L(10.6, 4.3), Seg::L(5.4, 4.3), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(5.4, 5.5), Seg::L(10.6, 5.5), Seg::L(10.6, 6.8), Seg::L(5.4, 6.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 9.8), Seg::L(9.6, 11.4), Seg::L(8.0, 13.0), Seg::L(6.4, 11.4), Seg::Z] },
];

#[rustfmt::skip]
const QUESTION: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(3.2, 0.8), Seg::L(12.8, 0.8), Seg::L(15.2, 3.2), Seg::L(15.2, 12.8), Seg::L(12.8, 15.2), Seg::L(3.2, 15.2), Seg::L(0.8, 12.8), Seg::L(0.8, 3.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 1.8, path: &[Seg::M(5.0, 6.2), Seg::L(5.0, 3.6), Seg::L(11.0, 3.6), Seg::L(11.0, 6.6), Seg::L(8.0, 9.6), Seg::L(8.0, 10.8)] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 11.6), Seg::L(9.3, 12.9), Seg::L(8.0, 14.2), Seg::L(6.7, 12.9), Seg::Z] },
];

#[rustfmt::skip]
const INFO: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(3.2, 0.8), Seg::L(12.8, 0.8), Seg::L(15.2, 3.2), Seg::L(15.2, 12.8), Seg::L(12.8, 15.2), Seg::L(3.2, 15.2), Seg::L(0.8, 12.8), Seg::L(0.8, 3.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 3.1), Seg::L(9.4, 4.5), Seg::L(8.0, 5.9), Seg::L(6.6, 4.5), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(7.1, 6.9), Seg::L(8.9, 6.9), Seg::L(8.9, 12.8), Seg::L(7.1, 12.8), Seg::Z] },
];

#[rustfmt::skip]
const THEME: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.6, path: &[Seg::M(8.0, 1.6), Seg::L(14.4, 8.0), Seg::L(8.0, 14.4), Seg::L(1.6, 8.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 1.6), Seg::L(8.0, 14.4), Seg::L(1.6, 8.0), Seg::Z] },
];

#[rustfmt::skip]
const WALLPAPER: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.6, 2.0), Seg::L(13.4, 2.0), Seg::C(14.284, 2.0, 15.0, 2.716, 15.0, 3.6), Seg::L(15.0, 10.0), Seg::C(15.0, 10.884, 14.284, 11.6, 13.4, 11.6), Seg::L(2.6, 11.6), Seg::C(1.716, 11.6, 1.0, 10.884, 1.0, 10.0), Seg::L(1.0, 3.6), Seg::C(1.0, 2.716, 1.716, 2.0, 2.6, 2.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.0, 11.6), Seg::L(9.0, 11.6), Seg::L(9.0, 13.4), Seg::L(7.0, 13.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.4, 13.2), Seg::L(11.6, 13.2), Seg::L(11.6, 14.8), Seg::L(4.4, 14.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.6, 10.0), Seg::L(6.2, 5.4), Seg::L(8.8, 8.4), Seg::L(10.2, 7.0), Seg::L(13.4, 10.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(11.6, 3.4), Seg::L(12.8, 4.6), Seg::L(11.6, 5.8), Seg::L(10.4, 4.6), Seg::Z] },
];

#[rustfmt::skip]
const STATUSBAR: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.5, path: &[Seg::M(1.75, 2.75), Seg::L(14.25, 2.75), Seg::L(14.25, 13.25), Seg::L(1.75, 13.25), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 2.0), Seg::L(15.0, 2.0), Seg::L(15.0, 6.2), Seg::L(1.0, 6.2), Seg::Z] },
];

#[rustfmt::skip]
const WALL: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 1.6), Seg::L(15.0, 1.6), Seg::L(15.0, 14.4), Seg::L(1.0, 14.4), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(1.0, 5.13), Seg::L(15.0, 5.13), Seg::L(15.0, 6.23), Seg::L(1.0, 6.23), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(1.0, 9.76), Seg::L(15.0, 9.76), Seg::L(15.0, 10.86), Seg::L(1.0, 10.86), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(7.45, 1.6), Seg::L(8.55, 1.6), Seg::L(8.55, 5.13), Seg::L(7.45, 5.13), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(3.9, 6.23), Seg::L(5.0, 6.23), Seg::L(5.0, 9.76), Seg::L(3.9, 9.76), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(11.0, 6.23), Seg::L(12.1, 6.23), Seg::L(12.1, 9.76), Seg::L(11.0, 9.76), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(7.45, 10.86), Seg::L(8.55, 10.86), Seg::L(8.55, 14.39), Seg::L(7.45, 14.39), Seg::Z] },
];

#[rustfmt::skip]
const MOUSE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(6.6, 0.8), Seg::L(9.4, 0.8), Seg::L(12.4, 3.8), Seg::L(12.4, 12.2), Seg::L(9.4, 15.2), Seg::L(6.6, 15.2), Seg::L(3.6, 12.2), Seg::L(3.6, 3.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(7.45, 0.8), Seg::L(8.55, 0.8), Seg::L(8.55, 6.4), Seg::L(7.45, 6.4), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(3.6, 6.4), Seg::L(12.4, 6.4), Seg::L(12.4, 7.5), Seg::L(3.6, 7.5), Seg::Z] },
];

#[rustfmt::skip]
const TOUCHPAD: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 2.0), Seg::L(15.0, 2.0), Seg::L(15.0, 14.0), Seg::L(1.0, 14.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(1.0, 10.2), Seg::L(15.0, 10.2), Seg::L(15.0, 11.3), Seg::L(1.0, 11.3), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(7.45, 10.2), Seg::L(8.55, 10.2), Seg::L(8.55, 14.0), Seg::L(7.45, 14.0), Seg::Z] },
];

#[rustfmt::skip]
const PERSON: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.0, 0.6), Seg::L(11.8, 4.4), Seg::L(8.0, 8.2), Seg::L(4.2, 4.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.6, 15.2), Seg::L(4.4, 9.8), Seg::L(11.6, 9.8), Seg::L(14.4, 15.2), Seg::Z] },
];

#[rustfmt::skip]
const VOICE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.2, 5.8), Seg::L(3.0, 5.8), Seg::L(3.0, 10.2), Seg::L(1.2, 10.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.2, 3.2), Seg::L(6.0, 3.2), Seg::L(6.0, 12.8), Seg::L(4.2, 12.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.1, 1.2), Seg::L(8.9, 1.2), Seg::L(8.9, 14.8), Seg::L(7.1, 14.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(10.0, 4.0), Seg::L(11.8, 4.0), Seg::L(11.8, 12.0), Seg::L(10.0, 12.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(13.0, 6.0), Seg::L(14.8, 6.0), Seg::L(14.8, 10.0), Seg::L(13.0, 10.0), Seg::Z] },
];

#[rustfmt::skip]
const PLUG: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.6, 0.8), Seg::L(6.4, 0.8), Seg::L(6.4, 5.0), Seg::L(4.6, 5.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(9.6, 0.8), Seg::L(11.4, 0.8), Seg::L(11.4, 5.0), Seg::L(9.6, 5.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 4.6), Seg::L(13.6, 4.6), Seg::L(13.6, 8.4), Seg::L(10.0, 12.0), Seg::L(6.0, 12.0), Seg::L(2.4, 8.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.1, 11.6), Seg::L(8.9, 11.6), Seg::L(8.9, 15.2), Seg::L(7.1, 15.2), Seg::Z] },
];

#[rustfmt::skip]
const SPACE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.4, 2.0), Seg::L(7.4, 8.6), Seg::L(14.0, 8.6), Seg::L(7.4, 15.2), Seg::L(0.8, 8.6), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.8, 0.6), Seg::L(15.4, 7.2), Seg::L(8.8, 7.2), Seg::Z] },
];

#[rustfmt::skip]
const BAG: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.8, 5.0), Seg::L(14.2, 5.0), Seg::L(13.2, 15.2), Seg::L(2.8, 15.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 1.7, path: &[Seg::M(5.0, 5.4), Seg::L(5.0, 1.6), Seg::L(11.0, 1.6), Seg::L(11.0, 5.4)] },
];

#[rustfmt::skip]
const LOGOUT: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(7.0, 1.4), Seg::L(2.0, 1.4), Seg::L(2.0, 14.6), Seg::L(7.0, 14.6)] },
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(5.6, 8.0), Seg::L(10.6, 8.0)] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(10.0, 3.8), Seg::L(15.0, 8.0), Seg::L(10.0, 12.2), Seg::Z] },
];

#[rustfmt::skip]
const RESTART: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(13.728, 8.2), Seg::L(13.728, 10.973), Seg::L(10.373, 14.328), Seg::L(5.627, 14.328), Seg::L(2.272, 10.973), Seg::L(2.272, 6.227), Seg::L(5.627, 2.872), Seg::L(10.373, 2.872)] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(13.06, 5.559), Seg::L(12.211, 0.751), Seg::L(8.251, 4.71), Seg::Z] },
];

#[rustfmt::skip]
const UP: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(2.4, 14.2), Seg::L(9.6, 14.2), Seg::L(9.6, 6.0)] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(9.6, 1.0), Seg::L(14.2, 6.4), Seg::L(5.0, 6.4), Seg::Z] },
];

#[rustfmt::skip]
const TRASH: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(6.0, 0.8), Seg::L(10.0, 0.8), Seg::L(10.0, 2.4), Seg::L(6.0, 2.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.6, 2.4), Seg::L(14.4, 2.4), Seg::L(14.4, 4.2), Seg::L(1.6, 4.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.8, 5.4), Seg::L(13.2, 5.4), Seg::L(12.2, 15.2), Seg::L(3.8, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(6.1, 7.4), Seg::L(7.3, 7.4), Seg::L(7.3, 13.2), Seg::L(6.1, 13.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.7, 7.4), Seg::L(9.9, 7.4), Seg::L(9.9, 13.2), Seg::L(8.7, 13.2), Seg::Z] },
];

#[rustfmt::skip]
const LINK: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.8, path: &[Seg::M(6.6, 2.0), Seg::L(2.0, 2.0), Seg::L(2.0, 14.0), Seg::L(14.0, 14.0), Seg::L(14.0, 9.4)] },
    Shape { ink: Ink::On, stroke: 2.0, path: &[Seg::M(6.4, 9.6), Seg::L(12.0, 4.0)] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(8.4, 1.2), Seg::L(14.8, 1.2), Seg::L(14.8, 7.6), Seg::Z] },
];

#[rustfmt::skip]
const HARDDISK: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(0.8, 4.0), Seg::L(15.2, 4.0), Seg::L(15.2, 12.0), Seg::L(0.8, 12.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.6, 7.4), Seg::L(9.0, 7.4), Seg::L(9.0, 8.6), Seg::L(2.6, 8.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(12.2, 6.6), Seg::L(13.6, 8.0), Seg::L(12.2, 9.4), Seg::L(10.8, 8.0), Seg::Z] },
];

#[rustfmt::skip]
const USB: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(5.2, 0.8), Seg::L(10.8, 0.8), Seg::L(10.8, 5.6), Seg::L(5.2, 5.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(6.4, 2.2), Seg::L(7.6, 2.2), Seg::L(7.6, 3.6), Seg::L(6.4, 3.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.4, 2.2), Seg::L(9.6, 2.2), Seg::L(9.6, 3.6), Seg::L(8.4, 3.6), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(3.6, 6.4), Seg::L(12.4, 6.4), Seg::L(12.4, 15.2), Seg::L(3.6, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(8.0, 9.0), Seg::L(9.8, 10.8), Seg::L(8.0, 12.6), Seg::L(6.2, 10.8), Seg::Z] },
];

#[rustfmt::skip]
const SDCARD: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(6.2, 0.8), Seg::L(13.0, 0.8), Seg::L(13.0, 15.2), Seg::L(3.0, 15.2), Seg::L(3.0, 4.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(5.4, 2.6), Seg::L(6.8, 2.6), Seg::L(6.8, 6.2), Seg::L(5.4, 6.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(7.6, 2.6), Seg::L(9.0, 2.6), Seg::L(9.0, 6.2), Seg::L(7.6, 6.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(9.8, 2.6), Seg::L(11.2, 2.6), Seg::L(11.2, 6.2), Seg::L(9.8, 6.2), Seg::Z] },
];

#[rustfmt::skip]
const SHARE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(0.8, 1.2), Seg::L(15.2, 1.2), Seg::L(15.2, 8.8), Seg::L(0.8, 8.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.6, 4.4), Seg::L(9.0, 4.4), Seg::L(9.0, 5.6), Seg::L(2.6, 5.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(12.2, 3.6), Seg::L(13.6, 5.0), Seg::L(12.2, 6.4), Seg::L(10.8, 5.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.1, 8.8), Seg::L(8.9, 8.8), Seg::L(8.9, 12.8), Seg::L(7.1, 12.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(0.8, 12.8), Seg::L(15.2, 12.8), Seg::L(15.2, 14.6), Seg::L(0.8, 14.6), Seg::Z] },
];

#[rustfmt::skip]
const SERVER: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 1.4), Seg::L(15.0, 1.4), Seg::L(15.0, 7.2), Seg::L(1.0, 7.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.8, 3.7), Seg::L(8.4, 3.7), Seg::L(8.4, 4.9), Seg::L(2.8, 4.9), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(12.0, 3.0), Seg::L(13.3, 4.3), Seg::L(12.0, 5.6), Seg::L(10.7, 4.3), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 8.8), Seg::L(15.0, 8.8), Seg::L(15.0, 14.6), Seg::L(1.0, 14.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.8, 11.1), Seg::L(8.4, 11.1), Seg::L(8.4, 12.3), Seg::L(2.8, 12.3), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(12.0, 10.4), Seg::L(13.3, 11.7), Seg::L(12.0, 13.0), Seg::L(10.7, 11.7), Seg::Z] },
];

#[rustfmt::skip]
const PAGE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 0.8), Seg::L(9.6, 0.8), Seg::L(13.6, 4.8), Seg::L(13.6, 15.2), Seg::L(2.4, 15.2), Seg::Z] },
];

#[rustfmt::skip]
const TEXT: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 0.8), Seg::L(9.6, 0.8), Seg::L(13.6, 4.8), Seg::L(13.6, 15.2), Seg::L(2.4, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.6, 6.4), Seg::L(11.4, 6.4), Seg::L(11.4, 7.7), Seg::L(4.6, 7.7), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.6, 9.2), Seg::L(11.4, 9.2), Seg::L(11.4, 10.5), Seg::L(4.6, 10.5), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.6, 12.0), Seg::L(9.0, 12.0), Seg::L(9.0, 13.3), Seg::L(4.6, 13.3), Seg::Z] },
];

#[rustfmt::skip]
const DOCUMENT: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 0.8), Seg::L(9.6, 0.8), Seg::L(13.6, 4.8), Seg::L(13.6, 15.2), Seg::L(2.4, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.6, 5.6), Seg::L(9.2, 5.6), Seg::L(9.2, 8.0), Seg::L(4.6, 8.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.6, 9.4), Seg::L(11.4, 9.4), Seg::L(11.4, 10.7), Seg::L(4.6, 10.7), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.6, 12.0), Seg::L(11.4, 12.0), Seg::L(11.4, 13.3), Seg::L(4.6, 13.3), Seg::Z] },
];

#[rustfmt::skip]
const PDF: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 0.8), Seg::L(9.6, 0.8), Seg::L(13.6, 4.8), Seg::L(13.6, 15.2), Seg::L(2.4, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.6, 6.4), Seg::L(11.4, 6.4), Seg::L(11.4, 7.7), Seg::L(4.6, 7.7), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.4, 9.4), Seg::L(13.6, 9.4), Seg::L(13.6, 13.2), Seg::L(2.4, 13.2), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(4.6, 10.7), Seg::L(9.0, 10.7), Seg::L(9.0, 11.9), Seg::L(4.6, 11.9), Seg::Z] },
];

#[rustfmt::skip]
const MARKDOWN: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 0.8), Seg::L(9.6, 0.8), Seg::L(13.6, 4.8), Seg::L(13.6, 15.2), Seg::L(2.4, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 1.3, path: &[Seg::M(3.8, 13.0), Seg::L(3.8, 7.4), Seg::L(5.8, 9.6), Seg::L(7.8, 7.4), Seg::L(7.8, 13.0)] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(9.95, 7.4), Seg::L(11.25, 7.4), Seg::L(11.25, 10.6), Seg::L(9.95, 10.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(9.2, 10.4), Seg::L(12.0, 10.4), Seg::L(10.6, 12.8), Seg::Z] },
];

#[rustfmt::skip]
const CODE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 0.8), Seg::L(9.6, 0.8), Seg::L(13.6, 4.8), Seg::L(13.6, 15.2), Seg::L(2.4, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 1.4, path: &[Seg::M(6.6, 7.2), Seg::L(4.4, 9.4), Seg::L(6.6, 11.6)] },
    Shape { ink: Ink::Off, stroke: 1.4, path: &[Seg::M(9.4, 7.2), Seg::L(11.6, 9.4), Seg::L(9.4, 11.6)] },
];

#[rustfmt::skip]
const JSON: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 0.8), Seg::L(9.6, 0.8), Seg::L(13.6, 4.8), Seg::L(13.6, 15.2), Seg::L(2.4, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 1.2, path: &[Seg::M(6.6, 6.6), Seg::L(5.4, 6.6), Seg::L(5.4, 8.6), Seg::L(4.2, 9.8), Seg::L(5.4, 11.0), Seg::L(5.4, 13.0), Seg::L(6.6, 13.0)] },
    Shape { ink: Ink::Off, stroke: 1.2, path: &[Seg::M(9.4, 6.6), Seg::L(10.6, 6.6), Seg::L(10.6, 8.6), Seg::L(11.8, 9.8), Seg::L(10.6, 11.0), Seg::L(10.6, 13.0), Seg::L(9.4, 13.0)] },
];

#[rustfmt::skip]
const SLIDES: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 0.8), Seg::L(9.6, 0.8), Seg::L(13.6, 4.8), Seg::L(13.6, 15.2), Seg::L(2.4, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(4.4, 6.6), Seg::L(11.6, 6.6), Seg::L(11.6, 12.0), Seg::L(4.4, 12.0), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(5.8, 8.0), Seg::L(10.2, 8.0), Seg::L(10.2, 10.6), Seg::L(5.8, 10.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(7.4, 12.0), Seg::L(8.6, 12.0), Seg::L(8.6, 13.6), Seg::L(7.4, 13.6), Seg::Z] },
];

#[rustfmt::skip]
const SPREADSHEET: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(2.4, 0.8), Seg::L(9.6, 0.8), Seg::L(13.6, 4.8), Seg::L(13.6, 15.2), Seg::L(2.4, 15.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.4, 8.4), Seg::L(13.6, 8.4), Seg::L(13.6, 9.5), Seg::L(2.4, 9.5), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.4, 11.6), Seg::L(13.6, 11.6), Seg::L(13.6, 12.7), Seg::L(2.4, 12.7), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(7.45, 5.8), Seg::L(8.55, 5.8), Seg::L(8.55, 15.2), Seg::L(7.45, 15.2), Seg::Z] },
];

#[rustfmt::skip]
const PICTURE: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 2.0), Seg::L(15.0, 2.0), Seg::L(15.0, 14.0), Seg::L(1.0, 14.0), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.6, 12.4), Seg::L(6.4, 7.4), Seg::L(9.0, 10.4), Seg::L(10.6, 8.8), Seg::L(13.4, 12.4), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(11.0, 3.9), Seg::L(12.5, 5.4), Seg::L(11.0, 6.9), Seg::L(9.5, 5.4), Seg::Z] },
];

#[rustfmt::skip]
const SCANNER: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(0.8, 7.4), Seg::L(13.4, 1.0), Seg::L(14.6, 2.8), Seg::L(3.6, 7.4), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(0.8, 8.6), Seg::L(15.2, 8.6), Seg::L(15.2, 14.8), Seg::L(0.8, 14.8), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(2.6, 11.0), Seg::L(9.0, 11.0), Seg::L(9.0, 12.2), Seg::L(2.6, 12.2), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(12.2, 10.2), Seg::L(13.6, 11.6), Seg::L(12.2, 13.0), Seg::L(10.8, 11.6), Seg::Z] },
];

#[rustfmt::skip]
const VIDEO: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(1.0, 2.4), Seg::L(15.0, 2.4), Seg::L(15.0, 13.6), Seg::L(1.0, 13.6), Seg::Z] },
    Shape { ink: Ink::Off, stroke: 0.0, path: &[Seg::M(6.2, 5.2), Seg::L(11.2, 8.0), Seg::L(6.2, 10.8), Seg::Z] },
];

#[rustfmt::skip]
const MUSIC: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(5.2, 8.4), Seg::L(8.6, 11.8), Seg::L(5.2, 15.2), Seg::L(1.8, 11.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(7.2, 1.2), Seg::L(9.0, 1.2), Seg::L(9.0, 11.8), Seg::L(7.2, 11.8), Seg::Z] },
    Shape { ink: Ink::On, stroke: 0.0, path: &[Seg::M(9.0, 1.2), Seg::L(14.0, 3.6), Seg::L(14.0, 6.8), Seg::L(9.0, 4.4), Seg::Z] },
];

#[rustfmt::skip]
const BACK: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.8, path: &[Seg::M(11.0, 2.0), Seg::L(5.0, 8.0), Seg::L(11.0, 14.0)] },
];

#[rustfmt::skip]
const OPENS: &[Shape] = &[
    Shape { ink: Ink::On, stroke: 1.8, path: &[Seg::M(5.0, 2.0), Seg::L(11.0, 8.0), Seg::L(5.0, 14.0)] },
];

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_name_has_its_drawing() {
        for name in NAMES {
            let drawn = shapes(name).unwrap_or_else(|| panic!("{name} has no drawing"));
            assert!(!drawn.is_empty(), "{name} is empty");
            for s in drawn {
                assert!(matches!(s.path.first(), Some(Seg::M(..))), "{name}: a path begins with a move");
                assert!(s.stroke >= 0.0 && s.stroke < 4.0, "{name}: a stroke of {}", s.stroke);
                for seg in s.path {
                    let at = match *seg {
                        Seg::M(x, y) | Seg::L(x, y) | Seg::C(.., x, y) => (x, y),
                        Seg::Z => (0.0, 0.0),
                    };
                    let near = |v: f64| v > -1.0 && v < BOX + 1.0;
                    assert!(near(at.0) && near(at.1), "{name}: {at:?} is off the box");
                }
            }
        }
        assert_eq!(shapes("no such icon"), None);
        assert_eq!(shapes(""), None);
    }
}
