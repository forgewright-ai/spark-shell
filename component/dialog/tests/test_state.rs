//! A test's view of the dialog (the force quit proof, #279): structure only, written only when a test asks, only in
//! the user's own runtime folder, never for root, and never what was typed, pasted, said or listed.
use serde_json::{json, Value};
use spark_dialog::app::{App, Config, Provider, View};
use spark_dialog::model;
use spark_dialog::test_state::{path_for, word, Hook, NAME, READS};
use std::os::unix::fs::{MetadataExt, PermissionsExt};

fn scratch(tag: &str) -> std::path::PathBuf {
    let d = std::env::temp_dir().join(format!("spark-test-state-{}-{}", tag, std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

fn euid() -> u32 {
    unsafe { libc::geteuid() }
}

fn system() -> App {
    let row = |name: &str| -> Value {
        json!({"id": format!("system:{name}"), "sign": "blank", "text": name, "tool": null, "more": [],
            "columns": ["a state"], "children": format!("spark-shell://system/rows/{name}"), "group": null,
            "line": format!("{name} \u{b7} its line")})
    };
    let rows = json!({"title": "system", "state": "", "short": [],
        "rows": [row("check"), row("updates"), row("space"), row("running"), row("software")]});
    let mut p = Provider::new("system");
    p.rows = model::rows(&rows.to_string()).unwrap();
    p.ready = true;
    let mut app = App::new(Config::default(), &[]);
    app.providers = vec![p];
    app.pixels = true;
    app.came_from = vec![View::Home];
    app.view = View::Section(0);
    app
}

#[test]
fn the_hook_is_off_unless_a_test_asks_and_never_for_root_or_outside_the_users_own_runtime_folder() {
    let d = scratch("where");
    let me = euid();
    assert_eq!(path_for(Some("1"), me, Some(&d)), Some(d.join(NAME)));
    assert_eq!(path_for(None, me, Some(&d)), None, "off by default");
    assert_eq!(path_for(Some("0"), me, Some(&d)), None);
    assert_eq!(path_for(Some("yes"), me, Some(&d)), None);
    assert_eq!(path_for(Some("1"), 0, Some(&d)), None, "never for root");
    assert_eq!(path_for(Some("1"), me, None), None, "no runtime folder: nothing, no fallback under HOME");
    assert_eq!(path_for(Some("1"), me, Some(std::path::Path::new("relative"))), None);
    assert_eq!(path_for(Some("1"), me + 1, Some(&d)), None, "a folder not the user's");
    let link = d.join("link");
    std::os::unix::fs::symlink(&d, &link).unwrap();
    assert_eq!(path_for(Some("1"), me, Some(&link)), None, "a link, not the folder");
    let file = d.join("file");
    std::fs::write(&file, "").unwrap();
    assert_eq!(path_for(Some("1"), me, Some(&file)), None, "a file, not a folder");
    let _ = std::fs::remove_dir_all(&d);
}

#[test]
fn the_file_is_the_users_alone_written_whole_and_a_link_at_its_name_is_replaced_not_followed() {
    let d = scratch("file");
    let file = d.join(NAME);
    let victim = d.join("victim");
    std::fs::write(&victim, "kept\n").unwrap();
    std::os::unix::fs::symlink(&victim, &file).unwrap();
    let mut hook = Hook::at(Some(file.clone()));
    let mut app = system();
    hook.write(&app.test_state());
    assert_eq!(std::fs::read_to_string(&victim).unwrap(), "kept\n", "the link's target is untouched");
    let meta = std::fs::symlink_metadata(&file).unwrap();
    assert!(meta.file_type().is_file(), "a file of its own in the link's place");
    assert_eq!(meta.permissions().mode() & 0o777, 0o600);
    assert_eq!(meta.uid(), euid());
    assert_eq!(
        std::fs::read_to_string(&file).unwrap(),
        "view=section:system\ndepth=1\nrows=5\nlit=none\nstate=ready\nmode=normal\nfocus=line\n"
    );
    // an unchanged state writes nothing
    std::fs::remove_file(&file).unwrap();
    hook.write(&app.test_state());
    assert!(!file.exists());
    app.in_list = true;
    hook.write(&app.test_state());
    assert!(std::fs::read_to_string(&file).unwrap().contains("lit=0\n"));
    let left: Vec<_> = std::fs::read_dir(&d).unwrap().filter_map(|e| e.ok()).map(|e| e.file_name()).collect();
    assert_eq!(left.len(), 2, "no temporary file left: {left:?}");
    let _ = std::fs::remove_dir_all(&d);
}

#[test]
fn the_read_record_is_added_to_beside_the_state_the_users_alone_and_never_through_a_link() {
    let d = scratch("reads");
    let reads = d.join(READS);
    Hook::at(None).append(&["1 sent calendar 3 0".into()]);
    assert!(!reads.exists(), "off: nothing written");
    let hook = Hook::at(Some(d.join(NAME)));
    hook.append(&["1 sent calendar 3 0".into()]);
    hook.append(&[]);
    hook.append(&["2 timeout calendar 3 10001".into(), "3 sent calendar 4 0".into()]);
    assert_eq!(
        std::fs::read_to_string(&reads).unwrap(),
        "1 sent calendar 3 0\n2 timeout calendar 3 10001\n3 sent calendar 4 0\n"
    );
    assert_eq!(std::fs::metadata(&reads).unwrap().permissions().mode() & 0o777, 0o600);
    std::fs::remove_file(&reads).unwrap();
    let victim = d.join("victim");
    std::fs::write(&victim, "kept\n").unwrap();
    std::os::unix::fs::symlink(&victim, &reads).unwrap();
    hook.append(&["4 sent calendar 5 0".into()]);
    assert_eq!(std::fs::read_to_string(&victim).unwrap(), "kept\n", "the link's target is untouched");
    let _ = std::fs::remove_dir_all(&d);
}

#[test]
fn typed_words_pasted_text_a_draft_and_a_reply_never_reach_the_file() {
    let mut app = system();
    for c in "runnSECRETTYPED".chars() {
        app.typed(c);
    }
    app.paste("CLIPBOARDSECRET hunter2");
    app.say(spark_dialog::app::Sign::Done, "REPLYSECRET");
    let text = app.test_state().text();
    for (k, planted) in ["SECRET", "hunter2", "runn", "TYPED", "a state", "its line"].iter().enumerate() {
        assert!(!text.contains(planted), "planted word {k} reached the file");
    }
    let keys: Vec<&str> = text.lines().map(|l| l.split('=').next().unwrap()).collect();
    assert_eq!(keys, ["view", "depth", "rows", "lit", "state", "mode", "focus"]);
    for line in text.lines() {
        let value = line.split_once('=').unwrap().1;
        assert!(
            value.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b"-_:".contains(&b)),
            "{line}"
        );
    }
}

#[test]
fn a_folders_path_never_shows_only_systems_own_page_names() {
    let mut app = system();
    app.view = View::Folder(0, "spark-shell://system/rows/running".into());
    assert_eq!(app.test_state().view, "folder:system:running");
    app.view = View::Folder(0, "spark-shell://system/rows/My Secret Page".into());
    assert_eq!(app.test_state().view, "folder:system:other");
    app.providers[0].label = "files".into();
    app.view = View::Folder(0, "spark-shell://system/rows/taxes".into());
    assert_eq!(app.test_state().view, "folder:files", "another place's folder says its place alone");
    assert_eq!(word("Running"), "other");
    assert_eq!(word("a b"), "other");
}

/// The force quit proof's steps (#279): on System, "running" typed lights its one row, and Enter goes in.
#[test]
fn running_typed_on_system_lights_its_row_and_enter_goes_in() {
    let mut app = system();
    for c in "running".chars() {
        app.typed(c);
    }
    let s = app.test_state();
    assert_eq!((s.view.as_str(), s.rows, s.lit, s.mode), ("section:system", 1, Some(0), "normal"));
    app.enter();
    let s = app.test_state();
    assert_eq!(s.view, "folder:system:running");
    assert_eq!(s.depth, 2);
    assert!(!s.ready, "its rows are not read yet");
}

/// The force quit proof (#279): workspaces stood loading on four distributions while its own two sections were read,
/// because a section of another place (accounts) never answered with rows. A place waits on its own sections alone.
#[test]
fn a_place_waits_on_its_own_sections_and_an_answered_error_is_not_loading() {
    let ready = |label: &str| {
        let mut p = Provider::new(label);
        p.ready = true;
        p.read_id = Some(1);
        p
    };
    let mut app = App::new(Config::default(), &[]);
    let mut broken = Provider::new("accounts");
    broken.read_id = Some(1); // its read answered an error: not ready, not reading
    let mut unread = Provider::new("scanners");
    unread.reading = true; // a slow read elsewhere
    app.providers = vec![ready("window"), ready("layout"), broken, unread];
    let d = spark_dialog::app::DESTS.iter().position(|d| d.name == "workspaces").unwrap();
    app.view = View::Dest(d);
    assert_eq!(app.test_state().view, "dest:workspaces");
    assert!(app.test_state().ready, "workspaces is ready while accounts and scanners are not");
    app.providers[1].reading = true;
    assert!(!app.test_state().ready, "loading while its own layout is read");
    app.providers[1].reading = false;
    app.view = View::Section(2);
    assert!(app.test_state().ready, "a read that answered an error is done, not loading forever");
    app.providers[2].read_id = None;
    assert!(!app.test_state().ready, "a section never read yet is loading");
}
