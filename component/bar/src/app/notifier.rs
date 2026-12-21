use std::{
    io::{Read, Write},
    os::{fd::AsRawFd, unix::net::UnixStream},
    sync::{mpsc, Arc},
};

#[derive(Clone, Debug)]
pub(super) struct Image {
    pub w: usize,
    pub h: usize,
    pub data: Vec<u8>,
}
#[derive(Clone, Debug)]
pub(super) struct Item {
    pub id: String,
    pub title: String,
    pub icon: Option<Arc<Image>>,
    pub menu: Option<String>,
    pub only: bool,
    address: String,
    path: CString,
    passive: bool,
    variant: usize,
    sources: u8,
}
#[derive(Clone, Debug)]
pub(super) enum Action {
    Click(String, u32, i32, i32),
    Menu(String, i32),
    Reload(String, i32),
    Event(String, i32),
}
#[derive(Clone, Debug)]
pub(super) struct Choice {
    pub label: String,
    pub id: i32,
    pub branch: bool,
}
pub(super) enum Update {
    Items(Vec<Item>),
    Choices(String, i32, Vec<Choice>),
    Revised(String),
}
type Out = calloop::channel::Sender<Update>;

pub(super) struct Link {
    send: mpsc::SyncSender<Action>,
    wake: UnixStream,
}
impl Link {
    pub fn send(&mut self, action: Action) -> bool {
        self.send.try_send(action).is_ok() && self.wake.write(&[1]).is_ok()
    }
}
pub(super) fn connect(out: Out) -> Option<Link> {
    let (wake, worker) = UnixStream::pair().ok()?;
    wake.set_nonblocking(true).ok()?;
    let (send, rx) = mpsc::sync_channel(32);
    std::thread::Builder::new()
        .name("notifier".into())
        .spawn(move || {
            if let Err(e) = run(worker, rx, out, false) {
                eprintln!("tray: {e}");
            }
        })
        .ok()?;
    Some(Link { send, wake })
}

use std::ffi::{c_char, c_void, CStr, CString};
use std::ptr::{null, null_mut};
type P = *mut c_void;
type S = *const c_char;
macro_rules! load {
    ($lib:ident, $($name:ident: $ty:ty),+ $(,)?) => {$(
        let $name = *$lib.get::<$ty>(stringify!($name).as_bytes())?;
    )+}
}
// Serialize Home lookups. A slow theme scan or decoder must never hold
// the bus dispatch thread. A disappearing owner cancels its own child.
struct Artwork {
    child: std::process::Child,
    socket: UnixStream,
    bytes: Vec<u8>,
}
impl Drop for Artwork {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
impl Artwork {
    fn start(name: &str, theme_dir: &str) -> Option<Self> {
        if name.is_empty() || name.len() > 128 || !name.bytes().all(|b| b.is_ascii_alphanumeric() || b"-_.".contains(&b)) {
            return None;
        }
        let shell = std::path::PathBuf::from(std::env::var_os("SPARK_SHELL")?);
        let (socket, output) = UnixStream::pair().ok()?;
        socket.set_nonblocking(true).ok()?;
        let child = std::process::Command::new("python3")
            .arg("-I")
            .arg(shell.parent()?.join("lib/apps.py"))
            .arg("--tray-icon")
            .arg(name)
            .arg(theme_dir)
            .stdout(std::os::fd::OwnedFd::from(output))
            .spawn()
            .ok()?;
        Some(Self {
            child,
            socket,
            bytes: Vec::new(),
        })
    }
    fn pending(&mut self) -> bool {
        const LIMIT: usize = 3 + 128 * 128 * 4;
        let room = LIMIT - self.bytes.len();
        (&self.socket)
            .take(room as u64)
            .read_to_end(&mut self.bytes)
            .is_err_and(|e| e.kind() == std::io::ErrorKind::WouldBlock)
    }
    fn image(bytes: &[u8]) -> Option<Arc<Image>> {
        let ([w, h], pixels) = bytes.split_first_chunk::<2>()?;
        let (w, h) = (*w as usize, *h as usize);
        if !(1..=128).contains(&w) || !(1..=128).contains(&h) || pixels.len() != w * h * 4 {
            return None;
        }
        Some(Arc::new(Image { w, h, data: pixels.to_vec() }))
    }
}
use std::{
    cell::Cell,
    time::{Duration, Instant},
};

type RefMessage = unsafe extern "C" fn(P) -> P;
type Handler = unsafe extern "C" fn(P, P, P) -> i32;

// A non-floating sd-bus slot owns the callback registration. The dispatcher
// and its callbacks only run on the worker. The Box keeps userdata stable
// across growth and removal of the queue, until slot_unref cancels delivery.
struct Reply {
    message: Cell<P>,
    retain: RefMessage,
}
// Floating action slots expire with the method timeout or connection.
// A client can run a nested event loop in ContextMenu until it closes.
unsafe extern "C" fn delivered(_: P, _: P, _: P) -> i32 {
    1
}
unsafe extern "C" fn arrived(m: P, data: P, _: P) -> i32 {
    let reply = unsafe { &*data.cast::<Reply>() };
    reply.message.set(unsafe { (reply.retain)(m) });
    1
}
struct Call {
    slot: P,
    reply: Box<Reply>,
    cancel: RefMessage,
    release: RefMessage,
}
impl Drop for Call {
    fn drop(&mut self) {
        unsafe {
            (self.cancel)(self.slot);
            (self.release)(self.reply.message.get());
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Property {
    Status,
    Title,
    Menu,
    Only,
    Theme,
    Attention,
    AttentionPixmap,
    Name,
    Pixmap,
}
impl Property {
    fn key(self) -> &'static CStr {
        use Property::*;
        match self {
            Status => c"Status",
            Title => c"Title",
            Menu => c"Menu",
            Only => c"ItemIsMenu",
            Theme => c"IconThemePath",
            Attention => c"AttentionIconName",
            AttentionPixmap => c"AttentionIconPixmap",
            Name => c"IconName",
            Pixmap => c"IconPixmap",
        }
    }
}

struct ReadItem {
    next: Item,
    key: Property,
    theme: String,
    attention: bool,
    attempts: usize,
    due: Instant,
    call: Option<Call>,
    art: Option<Artwork>,
    again: bool,
}
impl ReadItem {
    fn new(item: &Item) -> Self {
        Self {
            next: item.clone(),
            key: Property::Status,
            theme: String::new(),
            attention: false,
            attempts: 0,
            due: Instant::now(),
            call: None,
            art: None,
            again: false,
        }
    }
    fn allowance(&self) -> Duration {
        // A slow client may need longer than the first attempt every time.
        Duration::from_millis(500 << self.attempts.min(3))
    }
    fn retry(&mut self, now: Instant) -> bool {
        let Some(delay) = [250, 750, 1500, 3000].get(self.attempts) else {
            return false;
        };
        self.attempts += 1;
        self.due = now + Duration::from_millis(*delay);
        true
    }
}
// Keep one registration per unique owner and path. A refresh builds a
// private snapshot, never a half-filled target in the public layout.
fn request(reads: &mut Vec<ReadItem>, it: &Item) {
    if let Some(current) = reads.iter_mut().find(|r| r.next.id == it.id) {
        current.again = true;
    } else {
        reads.push(ReadItem::new(it));
    }
}
pub fn available() -> bool {
    let Ok((_wake, worker)) = UnixStream::pair() else { return false };
    let (_send, rx) = mpsc::sync_channel(1);
    let (out, _recv) = calloop::channel::channel();
    run(worker, rx, out, true).is_ok()
}

fn run(mut wake: UnixStream, rx: mpsc::Receiver<Action>, out: Out, check: bool) -> Result<(), Box<dyn std::error::Error>> {
    // SAFETY: all objects stay on this thread. Library outlives the
    // connection, which outlives every slot. Variadic types follow each
    // wire signature (including promoted bool and the array count).
    struct Bus(P, RefMessage);
    impl Drop for Bus {
        fn drop(&mut self) {
            unsafe {
                (self.1)(self.0);
            }
        }
    }
    unsafe {
        let lib = libloading::Library::new("libsystemd.so.0")?;
        load!(lib,
            sd_bus_object_path_is_valid:unsafe extern "C" fn(S)->i32,
            sd_bus_open_user:unsafe extern "C" fn(*mut P)->i32,
            sd_bus_request_name:unsafe extern "C" fn(P,S,u64)->i32,
            sd_bus_get_fd:unsafe extern "C" fn(P)->i32,
            sd_bus_set_method_call_timeout:unsafe extern "C" fn(P,u64)->i32,
            sd_bus_process:unsafe extern "C" fn(P,*mut P)->i32,
            sd_bus_add_match:unsafe extern "C" fn(P,*mut P,S,P,P)->i32,
            sd_bus_message_get_path:unsafe extern "C" fn(P)->S,
            sd_bus_message_get_sender:unsafe extern "C" fn(P)->S,
            sd_bus_message_is_method_call:unsafe extern "C" fn(P,S,S)->i32,
            sd_bus_message_is_signal:unsafe extern "C" fn(P,S,S)->i32,
            sd_bus_message_read:unsafe extern "C" fn(P,S,...)->i32,
            sd_bus_message_unref:unsafe extern "C" fn(P)->P,
            sd_bus_flush_close_unref:unsafe extern "C" fn(P)->P,
            sd_bus_reply_method_return:unsafe extern "C" fn(P,S,...)->i32,
            sd_bus_get_property:unsafe extern "C" fn(P,S,S,S,S,P,*mut P,S)->i32,
            sd_bus_message_new_method_return:unsafe extern "C" fn(P,*mut P)->i32,
            sd_bus_message_open_container:unsafe extern "C" fn(P,c_char,S)->i32,
            sd_bus_message_close_container:unsafe extern "C" fn(P)->i32,
            sd_bus_message_append_strv:unsafe extern "C" fn(P,*const S)->i32,
            sd_bus_send:unsafe extern "C" fn(P,P,*mut u64)->i32,
            sd_bus_emit_signal:unsafe extern "C" fn(P,S,S,S,S,...)->i32,
            sd_bus_message_read_array:unsafe extern "C" fn(P,c_char,*mut P,*mut usize)->i32,
            sd_bus_message_enter_container:unsafe extern "C" fn(P,c_char,S)->i32,
            sd_bus_message_exit_container:unsafe extern "C" fn(P)->i32,
            sd_bus_message_skip:unsafe extern "C" fn(P,S)->i32,
            sd_bus_call_method_async:unsafe extern "C" fn(P,*mut P,S,S,S,S,Handler,P,S,...)->i32,
            sd_bus_get_events:unsafe extern "C" fn(P)->i32,
            sd_bus_slot_unref:RefMessage,
            sd_bus_message_ref:RefMessage,
            sd_bus_message_get_errno:unsafe extern "C" fn(P)->i32,
            sd_bus_call_method:unsafe extern "C" fn(P,S,S,S,S,P,*mut P,S,...)->i32);
        let mut bus = null_mut();
        let opened = sd_bus_open_user(&mut bus);
        if opened < 0 {
            return Err(std::io::Error::from_raw_os_error(-opened).into());
        }
        let _connection = Bus(bus, sd_bus_flush_close_unref);
        if check {
            return Ok(());
        }
        let require = |result: i32| {
            if result < 0 {
                Err(std::io::Error::from_raw_os_error(-result))
            } else {
                Ok(())
            }
        };
        require(sd_bus_set_method_call_timeout(bus, 500000))?;

        let watchers = [c"org.kde.StatusNotifierWatcher", c"org.freedesktop.StatusNotifierWatcher"];
        let interfaces = [c"org.kde.StatusNotifierItem", c"org.freedesktop.StatusNotifierItem"];
        let menu_iface = c"com.canonical.dbusmenu".as_ptr();
        let parse_menu = |m: P| -> Option<Vec<Choice>> {
            let enter = |k: u8, t: &CStr| sd_bus_message_enter_container(m, k as c_char, t.as_ptr()) > 0;
            let exit = || sd_bus_message_exit_container(m) > 0;
            if sd_bus_message_skip(m, c"u".as_ptr()) <= 0 || !enter(b'r', c"ia{sv}av") || sd_bus_message_skip(m, c"ia{sv}".as_ptr()) <= 0 || !enter(b'a', c"v")
            {
                return None;
            }
            let mut rows = Vec::new();
            for _ in 0..256 {
                if !enter(b'v', c"(ia{sv}av)") {
                    break;
                }
                let mut id = 0i32;
                if !enter(b'r', c"ia{sv}av") || sd_bus_message_read(m, c"i".as_ptr(), &mut id) <= 0 || !enter(b'a', c"{sv}") {
                    return None;
                }
                let (mut label, mut enabled, mut branch) = (String::new(), true, false);
                for _ in 0..16 {
                    if !enter(b'e', c"sv") {
                        break;
                    }
                    let mut key: S = null();
                    if sd_bus_message_read(m, c"s".as_ptr(), &mut key) <= 0 {
                        return None;
                    }
                    match CStr::from_ptr(key).to_bytes() {
                        k @ (b"label" | b"children-display") => {
                            let mut value: S = null();
                            if sd_bus_message_read(m, c"v".as_ptr(), c"s".as_ptr(), &mut value) <= 0 {
                                return None;
                            }
                            let value = CStr::from_ptr(value);
                            if k == b"label" {
                                label = value.to_str().ok()?.chars().filter(|c| !c.is_control() && *c != '_').take(96).collect();
                            } else {
                                branch = value == c"submenu";
                            }
                        }
                        b"visible" | b"enabled" => {
                            let mut value = 0i32;
                            if sd_bus_message_read(m, c"v".as_ptr(), c"b".as_ptr(), &mut value) <= 0 {
                                return None;
                            }
                            enabled &= value != 0;
                        }
                        _ => {
                            if sd_bus_message_skip(m, c"v".as_ptr()) <= 0 {
                                return None;
                            }
                        }
                    }
                    if !exit() {
                        return None;
                    }
                }
                if !exit() || sd_bus_message_skip(m, c"av".as_ptr()) <= 0 || !exit() || !exit() {
                    return None;
                }
                if enabled && !label.is_empty() {
                    rows.push(Choice { label, id, branch });
                }
            }
            Some(rows)
        };
        let dbus = c"org.freedesktop.DBus".as_ptr();
        let changed = c"NameOwnerChanged".as_ptr();
        for signal in [
            c"type='signal',sender='org.freedesktop.DBus',interface='org.freedesktop.DBus',member='NameOwnerChanged'",
            c"type='signal',interface='com.canonical.dbusmenu'",
            c"type='signal',interface='org.kde.StatusNotifierItem'",
            c"type='signal',interface='org.freedesktop.StatusNotifierItem'",
            c"type='signal',sender='org.kde.StatusNotifierWatcher',interface='org.kde.StatusNotifierWatcher'",
            c"type='signal',sender='org.freedesktop.StatusNotifierWatcher',interface='org.freedesktop.StatusNotifierWatcher'",
        ] {
            require(sd_bus_add_match(bus, null_mut(), signal.as_ptr(), null_mut(), null_mut()))?;
        }

        let mut owned = watchers.map(|w| sd_bus_request_name(bus, w.as_ptr(), 0) > 0);
        let mut sync = owned.map(|o| !o);
        let mut serial = 0;
        let mut items = Vec::<Item>::new();
        let mut reads = Vec::<ReadItem>::new();
        let mut register = |address: String, path: CString, variant: usize, items: &mut Vec<Item>, reads: &mut Vec<ReadItem>| {
            if let Some(it) = items.iter_mut().find(|it| it.address == address && it.path == path) {
                it.sources |= 1 << variant;
                if !reads.iter().any(|r| r.next.id == it.id) {
                    request(reads, it);
                }
                return;
            }
            serial += 1;
            let item = Item {
                id: format!("tray-{serial}"),
                title: String::new(),
                icon: None,
                menu: None,
                only: false,
                address,
                path,
                passive: true,
                variant,
                sources: 1 << variant,
            };
            request(reads, &item);
            items.push(item);
        };
        let picture = |v: P| {
            let mut image = None;
            let mut best = usize::MAX;
            if sd_bus_message_enter_container(v, b'v' as c_char, c"a(iiay)".as_ptr()) <= 0 {
                return None;
            }
            if sd_bus_message_enter_container(v, b'a' as c_char, c"(iiay)".as_ptr()) <= 0 {
                return None;
            }
            for _ in 0..32 {
                if sd_bus_message_enter_container(v, b'r' as c_char, c"iiay".as_ptr()) <= 0 {
                    break;
                }
                let (mut w, mut h, mut data, mut len) = (0i32, 0i32, null_mut(), 0usize);
                if sd_bus_message_read(v, c"ii".as_ptr(), &mut w, &mut h) <= 0 || sd_bus_message_read_array(v, b'y' as c_char, &mut data, &mut len) <= 0 {
                    break;
                }
                if (1..=2048).contains(&w) && (1..=2048).contains(&h) && len == (w * h * 4) as usize && !data.is_null() {
                    let (w, h) = (w as usize, h as usize);
                    let score = w.abs_diff(32) + h.abs_diff(32);
                    if score < best {
                        best = score;
                        let source = std::slice::from_raw_parts(data.cast::<u8>(), len);
                        let (dw, dh) = (w.min(128), h.min(128));
                        let mut pixels = Vec::with_capacity(dw * dh * 4);
                        for y in 0..dh {
                            for x in 0..dw {
                                let start = 4 * ((y * h / dh) * w + x * w / dw);
                                pixels.extend_from_slice(&source[start..start + 4]);
                            }
                        }
                        image = Some(Arc::new(Image { w: dw, h: dh, data: pixels }));
                    }
                }
                if sd_bus_message_exit_container(v) <= 0 {
                    break;
                }
            }

            image
        };
        let schedule = |it: &Item, key: Property, allowance: Duration| -> Option<Call> {
            let service = CString::new(it.address.as_str()).ok()?;
            let mut call = Call {
                slot: null_mut(),
                reply: Box::new(Reply {
                    message: Cell::new(null_mut()),
                    retain: sd_bus_message_ref,
                }),
                cancel: sd_bus_slot_unref,
                release: sd_bus_message_unref,
            };
            let data = std::ptr::from_ref(call.reply.as_ref()).cast_mut().cast();
            // sd-bus snapshots its default timeout at submission. Only this
            // thread uses the connection. Restore the synchronous call bound.
            sd_bus_set_method_call_timeout(bus, allowance.as_micros() as u64);
            let ok = sd_bus_call_method_async(
                bus,
                &mut call.slot,
                service.as_ptr(),
                it.path.as_ptr(),
                c"org.freedesktop.DBus.Properties".as_ptr(),
                c"Get".as_ptr(),
                arrived,
                data,
                c"ss".as_ptr(),
                interfaces[it.variant].as_ptr(),
                key.key().as_ptr(),
            );
            sd_bus_set_method_call_timeout(bus, 500000);
            (ok >= 0).then_some(call)
        };
        let advance = |read: &mut ReadItem, m: P| -> Option<Property> {
            use Property::*;
            let string = |t: &CStr| {
                let mut val: S = null();
                if sd_bus_message_read(m, c"v".as_ptr(), t.as_ptr(), &mut val) <= 0 {
                    return String::new();
                }
                CStr::from_ptr(val)
                    .to_string_lossy()
                    .chars()
                    .filter(|c| !c.is_control())
                    .take(128)
                    .collect::<String>()
            };
            let it = &mut read.next;
            Some(match read.key {
                Status => {
                    let status = string(c"s");
                    if status.is_empty() {
                        return Some(Status);
                    }
                    it.passive = status == "Passive";
                    read.attention = status == "NeedsAttention";
                    if it.passive {
                        return None;
                    }
                    Title
                }
                Title => {
                    it.title = string(c"s");
                    Menu
                }
                Menu => {
                    let path = string(c"o");
                    it.menu = (!matches!(path.as_str(), "" | "/" | "/NO_DBUSMENU")).then_some(path);
                    Only
                }
                Only => {
                    let mut b = 0i32;
                    it.only = sd_bus_message_read(m, c"v".as_ptr(), c"b".as_ptr(), &mut b) > 0 && b != 0;
                    Theme
                }
                Theme => {
                    read.theme = string(c"s");
                    if read.attention {
                        Attention
                    } else {
                        Name
                    }
                }
                Attention | Name => {
                    read.art = Artwork::start(&string(c"s"), &read.theme);
                    if read.key == Attention {
                        AttentionPixmap
                    } else {
                        Pixmap
                    }
                }
                AttentionPixmap | Pixmap => {
                    it.icon = picture(m);
                    if it.icon.is_some() || read.key == Pixmap {
                        return None;
                    }
                    Name
                }
            })
        };
        let resolve = |name: &str| -> Option<String> {
            let service = CString::new(name).ok()?;
            let mut ans = null_mut();
            if sd_bus_call_method(
                bus,
                dbus,
                c"/org/freedesktop/DBus".as_ptr(),
                dbus,
                c"GetNameOwner".as_ptr(),
                null_mut(),
                &mut ans,
                c"s".as_ptr(),
                service.as_ptr(),
            ) < 0
            {
                return None;
            }
            let mut owner: S = null();
            let id = (sd_bus_message_read(ans, c"s".as_ptr(), &mut owner) > 0).then(|| CStr::from_ptr(owner).to_string_lossy().into_owned());
            sd_bus_message_unref(ans);
            id
        };
        let publish = |items: &[Item]| {
            let _ = out.send(Update::Items(items.iter().filter(|i| !i.passive).cloned().collect()));
        };
        let host = CString::new(format!("org.kde.StatusNotifierHost-{}-1", std::process::id()))?;
        require(sd_bus_request_name(bus, host.as_ptr(), 0))?;
        let root = c"/StatusNotifierWatcher".as_ptr();
        // A joining host must see the same identifiers in the snapshot
        // and both membership signals. Unique names cannot be reassigned.
        let service = |it: &Item, i: usize| {
            let path = if i == 0 && it.path.as_c_str() == c"/StatusNotifierItem" {
                ""
            } else {
                it.path.to_str().unwrap_or_default()
            };
            CString::new(format!("{}{path}", it.address)).expect("D-Bus identifiers contain no NUL")
        };
        let membership = |it: &Item, i: usize, member: &CStr| {
            sd_bus_emit_signal(bus, root, watchers[i].as_ptr(), member.as_ptr(), c"s".as_ptr(), service(it, i).as_ptr());
        };
        let snapshot = |m: P, i: usize, items: &[Item]| {
            let names = items
                .iter()
                .filter(|it| it.sources & (1 << i) != 0)
                .map(|it| service(it, i))
                .collect::<Vec<_>>();
            let array = names.iter().map(|name| name.as_ptr()).chain(std::iter::once(null())).collect::<Vec<_>>();
            let mut reply = null_mut();
            if sd_bus_message_new_method_return(m, &mut reply) >= 0 {
                if sd_bus_message_open_container(reply, b'v' as c_char, c"as".as_ptr()) >= 0
                    && sd_bus_message_append_strv(reply, array.as_ptr()) >= 0
                    && sd_bus_message_close_container(reply) >= 0
                {
                    sd_bus_send(bus, reply, null_mut());
                }
                sd_bus_message_unref(reply);
            }
        };
        let mut peer_hosts = Vec::<(usize, String)>::new();
        let mut xml = String::from("<node>");
        for w in watchers {
            xml.push_str(&format!(
                r#"<interface name="{}"><method name="RegisterStatusNotifierItem"><arg direction="in" type="s"/></method><method name="RegisterStatusNotifierHost"><arg direction="in" type="s"/></method><property name="RegisteredStatusNotifierItems" type="as" access="read"/><property name="IsStatusNotifierHostRegistered" type="b" access="read"/><property name="ProtocolVersion" type="i" access="read"/><signal name="StatusNotifierItemRegistered"><arg type="s"/></signal><signal name="StatusNotifierItemUnregistered"><arg type="s"/></signal><signal name="StatusNotifierHostRegistered"/><signal name="StatusNotifierHostUnregistered"/></interface>"#,
                w.to_str()?
            ));
        }
        let xml = CString::new(xml + "</node>")?;
        // Drain a bounded batch of bus notifications before refreshing any
        // artwork. Coalesce by live item, giving input priority between loads.

        let mut batch = 0;
        let mut joined = [false; 2];
        loop {
            for (i, watcher) in watchers.iter().enumerate() {
                if owned[i] || !std::mem::take(&mut sync[i]) {
                    continue;
                }
                let w = watcher.as_ptr();
                if !joined[i] {
                    joined[i] = sd_bus_call_method(
                        bus,
                        w,
                        root,
                        w,
                        c"RegisterStatusNotifierHost".as_ptr(),
                        null_mut(),
                        null_mut(),
                        c"s".as_ptr(),
                        host.as_ptr(),
                    ) >= 0;
                }
                let mut msg = null_mut();
                if sd_bus_get_property(bus, w, root, w, c"RegisteredStatusNotifierItems".as_ptr(), null_mut(), &mut msg, c"as".as_ptr()) >= 0 {
                    if sd_bus_message_enter_container(msg, b'a' as c_char, c"s".as_ptr()) > 0 {
                        for it in &mut items {
                            it.sources &= !(1 << i);
                        }
                        let mut service: S = null();
                        // Bound individual paths and concurrent calls, never the number of apps.
                        while sd_bus_message_read(msg, c"s".as_ptr(), &mut service) > 0 {
                            let Ok(text) = CStr::from_ptr(service).to_str() else {
                                continue;
                            };
                            let (name, path) = text.split_once('/').unwrap_or((text, "StatusNotifierItem"));
                            if text.len() > 1024 {
                                continue;
                            }
                            if let Some(addr) = resolve(name) {
                                let object = CString::new(format!("/{path}"))?;
                                if sd_bus_object_path_is_valid(object.as_ptr()) <= 0 {
                                    continue;
                                }
                                if let Some(it) = items.iter_mut().find(|it| it.address == addr && it.path == object) {
                                    it.sources |= 1 << i;
                                } else {
                                    register(addr, object, i, &mut items, &mut reads);
                                }
                            }
                        }
                        items.retain(|it| it.sources != 0);
                        publish(&items);
                    }
                    sd_bus_message_unref(msg);
                }
            }
            let mut m = null_mut();
            let r = sd_bus_process(bus, &mut m);
            if r < 0 {
                break;
            }
            if !m.is_null() {
                if sd_bus_message_get_sender(m).is_null() || sd_bus_message_get_path(m).is_null() {
                    sd_bus_message_unref(m);
                    continue;
                }
                let call = |iface: &CStr, method: &CStr| sd_bus_message_is_method_call(m, iface.as_ptr(), method.as_ptr()) > 0;
                let signal = |iface: &CStr, method: &CStr| sd_bus_message_is_signal(m, iface.as_ptr(), method.as_ptr()) > 0;
                if call(c"org.freedesktop.DBus.Introspectable", c"Introspect") {
                    sd_bus_reply_method_return(m, c"s".as_ptr(), xml.as_ptr());
                } else if call(c"org.freedesktop.DBus.Properties", c"Get") {
                    let (mut ns, mut key): (S, S) = (null(), null());
                    if sd_bus_message_read(m, c"ss".as_ptr(), &mut ns, &mut key) > 0 && watchers.contains(&CStr::from_ptr(ns)) {
                        if CStr::from_ptr(key) == c"RegisteredStatusNotifierItems" {
                            if let Some(i) = watchers.iter().position(|w| *w == CStr::from_ptr(ns)) {
                                snapshot(m, i, &items);
                            }
                        } else if CStr::from_ptr(key) == c"IsStatusNotifierHostRegistered" {
                            sd_bus_reply_method_return(m, c"v".as_ptr(), c"b".as_ptr(), 1i32);
                        } else if CStr::from_ptr(key) == c"ProtocolVersion" {
                            sd_bus_reply_method_return(m, c"v".as_ptr(), c"i".as_ptr(), 0i32);
                        }
                    }
                } else if let Some(i) = watchers
                    .iter()
                    .enumerate()
                    .position(|(i, w)| owned[i] && call(w, c"RegisterStatusNotifierHost"))
                {
                    let mut name: S = null();
                    if sd_bus_message_read(m, c"s".as_ptr(), &mut name) > 0 {
                        let sender = CStr::from_ptr(sd_bus_message_get_sender(m)).to_str()?.to_owned();
                        sd_bus_reply_method_return(m, c"".as_ptr());
                        if !peer_hosts.iter().any(|(index, id)| *index == i && id == &sender) {
                            peer_hosts.push((i, sender));
                            sd_bus_emit_signal(bus, root, watchers[i].as_ptr(), c"StatusNotifierHostRegistered".as_ptr(), c"".as_ptr());
                        }
                    }
                } else if let Some(i) = watchers
                    .iter()
                    .enumerate()
                    .position(|(i, w)| owned[i] && call(w, c"RegisterStatusNotifierItem"))
                {
                    let mut reg: S = null();
                    if sd_bus_message_read(m, c"s".as_ptr(), &mut reg) > 0 && CStr::from_ptr(reg).to_bytes().len() <= 1024 {
                        let sender = CStr::from_ptr(sd_bus_message_get_sender(m)).to_str()?.to_owned();
                        let req = CStr::from_ptr(reg);
                        let path = if req.to_bytes().starts_with(b"/") {
                            req.to_owned()
                        } else {
                            c"/StatusNotifierItem".to_owned()
                        };
                        sd_bus_reply_method_return(m, c"".as_ptr());
                        if sd_bus_object_path_is_valid(path.as_ptr()) <= 0 {
                            sd_bus_message_unref(m);
                            continue;
                        }
                        let previous = items.iter().position(|it| it.address == sender && it.path == path);
                        let fresh = previous.is_none_or(|at| items[at].sources & (1 << i) == 0);
                        register(sender, path, i, &mut items, &mut reads);
                        if fresh {
                            membership(&items[previous.unwrap_or(items.len() - 1)], i, c"StatusNotifierItemRegistered");
                        }
                    }
                } else if let Some(i) = watchers
                    .iter()
                    .position(|w| signal(w, c"StatusNotifierItemRegistered") || signal(w, c"StatusNotifierItemUnregistered"))
                {
                    sync[i] = true;
                } else if signal(c"com.canonical.dbusmenu", c"LayoutUpdated") || signal(c"com.canonical.dbusmenu", c"ItemsPropertiesUpdated") {
                    let sender = CStr::from_ptr(sd_bus_message_get_sender(m)).to_bytes();
                    let path = CStr::from_ptr(sd_bus_message_get_path(m)).to_str()?;
                    for it in items.iter().filter(|it| it.address.as_bytes() == sender && it.menu.as_deref() == Some(path)) {
                        let _ = out.send(Update::Revised(it.id.clone()));
                    }
                } else if let Some(i) = interfaces
                    .iter()
                    .position(|iface| [c"NewIcon", c"NewStatus", c"NewAttentionIcon", c"NewTitle"].iter().any(|k| signal(iface, k)))
                {
                    let sender = CStr::from_ptr(sd_bus_message_get_sender(m)).to_str()?.to_owned();
                    let path = CStr::from_ptr(sd_bus_message_get_path(m)).to_owned();
                    if let Some(it) = items.iter().find(|it| it.address == sender && it.path == path && it.sources & (1 << i) != 0) {
                        request(&mut reads, it);
                    }
                } else if sd_bus_message_is_signal(m, dbus, changed) > 0 && CStr::from_ptr(sd_bus_message_get_sender(m)).to_bytes() == b"org.freedesktop.DBus" {
                    let (mut name, mut old, mut new): (S, S, S) = (null(), null(), null());
                    if sd_bus_message_read(m, c"sss".as_ptr(), &mut name, &mut old, &mut new) > 0 && !name.is_null() && !new.is_null() {
                        // Both strings borrow the live message. An empty new owner means the name was released.
                        let name = CStr::from_ptr(name);
                        let released = CStr::from_ptr(new).is_empty();
                        if let Some(i) = watchers.iter().position(|w| *w == name) {
                            if !owned[i] {
                                owned[i] = released && sd_bus_request_name(bus, name.as_ptr(), 0) > 0;
                                joined[i] = false;
                                sync[i] = !owned[i];
                            }
                        }
                        if released {
                            peer_hosts.retain(|(i, sender)| {
                                if sender.as_bytes() != name.to_bytes() {
                                    return true;
                                }
                                sd_bus_emit_signal(bus, root, watchers[*i].as_ptr(), c"StatusNotifierHostUnregistered".as_ptr(), c"".as_ptr());
                                false
                            });
                            for it in items.iter().filter(|it| it.address.as_bytes() == name.to_bytes()) {
                                for (i, ours) in owned.iter().enumerate() {
                                    if *ours && it.sources & (1 << i) != 0 {
                                        membership(it, i, c"StatusNotifierItemUnregistered");
                                    }
                                }
                            }
                            let n = items.len();
                            items.retain(|it| it.address.as_bytes() != name.to_bytes());
                            if n != items.len() {
                                publish(&items);
                            }
                        }
                    }
                }
                sd_bus_message_unref(m);
            }
            batch += 1;
            if r > 0 && batch < 64 {
                continue;
            }
            batch = 0;
            // Only live registrations may publish. Removing a read drops
            // its slot, even if the owner disappeared with a reply in flight.
            let mut changed = false;
            reads.retain(|read| items.iter().any(|item| item.id == read.next.id));
            let mut queued = false;
            let mut busy = reads.iter().any(|r| r.art.is_some());
            let mut deferred = false;
            let mut in_flight = reads.iter().filter(|r| r.call.is_some()).count();
            let mut deadline = None::<Instant>;
            reads.retain_mut(|read| {
                let Some(item) = items.iter_mut().find(|it| it.id == read.next.id) else {
                    return false;
                };
                if read.art.is_some() || read.call.is_some() {
                    let artwork = read.art.is_some();
                    let next = if let Some(art) = read.art.as_mut() {
                        if art.pending() && Instant::now() < read.due {
                            deadline = Some(deadline.map_or(read.due, |d| d.min(read.due)));
                            return true;
                        }
                        read.next.icon = Artwork::image(&art.bytes);
                        read.art = None;
                        busy = false;
                        read.next.icon.is_none().then_some(read.key)
                    } else {
                        let call = read.call.as_ref().unwrap();
                        let m = call.reply.message.get();
                        if m.is_null() && Instant::now() < read.due {
                            deadline = Some(deadline.map_or(read.due, |d| d.min(read.due)));
                            return true;
                        }
                        if busy && matches!(read.key, Property::Name | Property::Attention) {
                            deferred = true;
                            return true;
                        }
                        let transient = m.is_null() || matches!(sd_bus_message_get_errno(m), libc::ETIMEDOUT | libc::EHOSTUNREACH | libc::EAGAIN);
                        let next = if transient { Some(read.key) } else { advance(read, m) };
                        read.call = None;
                        in_flight -= 1;
                        next
                    };
                    if read.art.is_some() {
                        busy = true;
                        read.key = next.unwrap();
                        read.due = Instant::now() + Duration::from_secs(2);
                    } else if !artwork && next == Some(read.key) {
                        if !read.retry(Instant::now()) {
                            return false;
                        }
                    } else if let Some(key) = next {
                        read.key = key;
                        read.due = Instant::now();
                    } else {
                        read.next.sources = item.sources;
                        *item = read.next.clone();
                        changed = true;
                        if !read.again {
                            return false;
                        }
                        *read = ReadItem::new(item);
                    }
                }
                if read.due <= Instant::now() {
                    if in_flight >= 16 {
                        queued = true;
                        return true;
                    }
                    read.call = schedule(item, read.key, read.allowance());
                    if read.call.is_some() {
                        in_flight += 1;
                        read.due = Instant::now() + read.allowance() + Duration::from_millis(50);
                    } else if !read.retry(Instant::now()) {
                        return false;
                    }
                }
                deadline = Some(deadline.map_or(read.due, |d| d.min(read.due)));
                true
            });
            if changed {
                publish(&items);
            }
            let mut fds = [
                libc::pollfd {
                    fd: sd_bus_get_fd(bus),
                    events: sd_bus_get_events(bus) as i16,
                    revents: 0,
                },
                libc::pollfd {
                    fd: wake.as_raw_fd(),
                    events: libc::POLLIN,
                    revents: 0,
                },
                libc::pollfd {
                    fd: reads.iter().find_map(|r| r.art.as_ref()).map_or(-1, |a| a.socket.as_raw_fd()),
                    events: libc::POLLIN,
                    revents: 0,
                },
            ];
            let timeout = if (deferred && !busy) || r > 0 || (queued && in_flight < 16) {
                0
            } else {
                deadline.map_or(-1, |d| d.saturating_duration_since(Instant::now()).as_millis() as i32 + 1)
            };
            if libc::poll(fds.as_mut_ptr(), 3, timeout) < 0 || fds[1].revents == 0 {
                continue;
            }
            {
                let mut bytes = [0; 32];
                let n = wake.read(&mut bytes)?;
                if n == 0 {
                    break;
                }
                for _ in 0..n {
                    let Ok(action) = rx.try_recv() else { continue };
                    let key = match &action {
                        Action::Click(k, ..) | Action::Menu(k, _) | Action::Reload(k, _) | Action::Event(k, _) => k,
                    };
                    let Some(it) = items.iter().find(|i| i.id == *key) else {
                        continue;
                    };
                    let addr = CString::new(it.address.as_str())?;
                    let dest = addr.as_ptr();
                    let path = it.path.as_ptr();
                    let iface = interfaces[it.variant].as_ptr();
                    let menu = it.menu.as_ref().map(|s| CString::new(s.as_str())).transpose()?;
                    let opening = matches!(action, Action::Menu(..));
                    match action {
                        Action::Click(_, btn, x, y) => {
                            let method = match btn {
                                1 => c"Activate",
                                2 => c"SecondaryActivate",
                                3 => c"ContextMenu",
                                4 | 5 => c"Scroll",
                                _ => continue,
                            };
                            if btn >= 4 {
                                sd_bus_call_method_async(
                                    bus,
                                    null_mut(),
                                    dest,
                                    path,
                                    iface,
                                    method.as_ptr(),
                                    delivered,
                                    null_mut(),
                                    c"is".as_ptr(),
                                    if btn == 4 { 120i32 } else { -120i32 },
                                    c"vertical".as_ptr(),
                                );
                            } else {
                                sd_bus_call_method_async(bus, null_mut(), dest, path, iface, method.as_ptr(), delivered, null_mut(), c"ii".as_ptr(), x, y);
                            }
                        }
                        Action::Menu(id, node) | Action::Reload(id, node) => {
                            let mut rows = vec![];
                            if let Some(p) = menu {
                                if opening {
                                    sd_bus_call_method(
                                        bus,
                                        dest,
                                        p.as_ptr(),
                                        menu_iface,
                                        c"AboutToShow".as_ptr(),
                                        null_mut(),
                                        null_mut(),
                                        c"i".as_ptr(),
                                        node,
                                    );
                                }
                                let mut msg = null_mut();
                                let r = sd_bus_call_method(
                                    bus,
                                    dest,
                                    p.as_ptr(),
                                    menu_iface,
                                    c"GetLayout".as_ptr(),
                                    null_mut(),
                                    &mut msg,
                                    c"iias".as_ptr(),
                                    node,
                                    1i32,
                                    4u32,
                                    c"label".as_ptr(),
                                    c"visible".as_ptr(),
                                    c"enabled".as_ptr(),
                                    c"children-display".as_ptr(),
                                );
                                if r >= 0 {
                                    rows = parse_menu(msg).unwrap_or_default();
                                    sd_bus_message_unref(msg);
                                }
                            }
                            let _ = out.send(Update::Choices(id, node, rows));
                        }
                        Action::Event(_, id) => {
                            if let Some(p) = menu {
                                sd_bus_call_method_async(
                                    bus,
                                    null_mut(),
                                    dest,
                                    p.as_ptr(),
                                    menu_iface,
                                    c"Event".as_ptr(),
                                    delivered,
                                    null_mut(),
                                    c"isvu".as_ptr(),
                                    id,
                                    c"clicked".as_ptr(),
                                    c"i".as_ptr(),
                                    0i32,
                                    0u32,
                                );
                            }
                        }
                    }
                }
            }
        }
        drop(reads);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn artwork_requires_one_complete_bounded_frame() {
        let frame = [1, 1, 255, 10, 20, 30];
        assert_eq!(Artwork::image(&frame).unwrap().data, frame[2..]);
        for broken in [&frame[..5], &[0, 1], &[1, 0], &[1, 1, 0, 0, 0, 0, 1], &[129, 1, 0, 0]] {
            assert!(Artwork::image(broken).is_none());
        }
    }

    fn sample(owner: &str) -> Item {
        Item {
            id: format!("{owner}/StatusNotifierItem"),
            title: "Live".into(),
            icon: None,
            menu: None,
            only: false,
            address: owner.into(),
            path: CString::new("/StatusNotifierItem").unwrap(),
            passive: false,
            variant: 0,
            sources: 1,
        }
    }

    #[test]
    fn refresh_is_private_and_coalesced_per_owner() {
        let one = sample(":1.7");
        let mut reads = Vec::new();
        request(&mut reads, &one);
        reads[0].next.title.clear();
        for _ in 0..32 {
            request(&mut reads, &one);
        }
        request(&mut reads, &sample(":1.8"));
        assert_eq!(one.title, "Live");
        assert_eq!(reads.len(), 2);
        assert!(reads[0].again);
        assert!(!reads[1].again);
    }

    #[test]
    fn retries_stop_and_do_not_delay_another_registration() {
        let mut read = ReadItem::new(&sample(":1.7"));
        let mut now = Instant::now();
        for (ms, deadline) in [(250, 500), (750, 1000), (1500, 2000), (3000, 4000)] {
            assert_eq!(read.allowance(), Duration::from_millis(deadline));
            assert!(read.retry(now));
            now += Duration::from_millis(ms);
            assert_eq!(read.due, now);
        }
        assert!(!read.retry(now));
        assert!(ReadItem::new(&sample(":1.8")).due < now);
    }
}
