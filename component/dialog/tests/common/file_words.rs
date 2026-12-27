use crate::common;
use spark_dialog::app::{App, HintKey, Item};
use spark_dialog::files::{Batch, Conflicts, Page, Transfer, Verb};
use spark_dialog::grid::{Buffer, Rect};
use spark_dialog::{model, ui};

fn terminal(app: &App) -> String {
    let (w, h) = app.size;
    let mut buf = Buffer::empty(Rect::new(0, 0, w, h));
    ui::draw(app, &common::nord(), "12:00", &mut buf);
    (0..h).flat_map(|y| (0..w).map(move |x| (x, y))).map(|cell| buf[cell].symbol()).collect()
}

pub fn metadata(back: &str, kind: &str, day: &str, heading: &str, placeholder: &str) {
    let mut app = common::files_sheet_app(920.0, 640.0);
    app.pixels = false;
    app.size = (110, 40);
    let rows = &mut app.folder.as_mut().unwrap().2;
    let r = &mut rows.rows[0];
    r.text = "today".into();
    let line = app.selected_line().unwrap();
    assert!(line.contains(&format!("today \u{b7} {kind} \u{b7} 1 KB \u{b7} {day} 20:44")), "{line}");
    assert!(terminal(&app).contains(back));
    app.hint_key(HintKey::New);
    assert_eq!(app.subtitle(), heading);
    assert_eq!(app.files_placeholder().as_deref(), Some(placeholder));
}

pub fn picker(one: &str, many: &str, hint: &str, conflict: &str, replace: &str) {
    let mut app = common::files_sheet_app(920.0, 640.0);
    app.pixels = false;
    app.size = (110, 40);
    let rows = r#"{"title":"~","here":"/data","kinds":{"file":{"tool":{"name":"files_open"},"more":[{"name":"files_copy","pick":"to"},{"name":"files_move","pick":"to"}]}},"rows":[
        {"id":"files:file:1","object":true,"kind":"file","args":{"path":"/data/copy %s here"},"text":"copy %s here"},
        {"id":"files:file:2","object":true,"kind":"file","args":{"path":"/data/trash"},"text":"trash"},
        {"id":"files:dir:d","object":true,"children":"spark-shell://files/rows/ZA","text":"place"}
    ]}"#;
    app.folder.as_mut().unwrap().2 = model::rows(rows).unwrap();
    app.hint_key(HintKey::Move);
    let screen = terminal(&app);
    assert!(screen.contains(one), "{screen}");
    app.sel = 1;
    assert!(app.hint().iter().any(|(s, _)| s.contains(hint)), "{:?}", app.hint());
    app.escape();
    app.sel = 0;
    app.in_list = true;
    app.typed(' ');
    app.typed(' ');
    app.hint_key(HintKey::Copy);
    let screen = terminal(&app);
    assert!(screen.contains(many), "{screen}");
    app.escape();
    app.files.page = Page::Conflict(Box::new(Conflicts {
        verb: Verb::Copy,
        dest_title: "place".into(),
        at: 0,
        items: vec![Transfer {
            step: None,
            name: "copy %s here".into(),
            conflict: true,
            answer: None,
            refused: None,
        }],
    }));
    assert_eq!(app.subtitle(), conflict);
    assert!(app.items().iter().any(|it| matches!(it, Item::Files(l) if l.label == replace)));
}

pub fn receipts(march: &str, partial: &str, complete: [&str; 6]) {
    let mut b = Batch::new(Verb::Trash, None, vec![], 1);
    b.total = 3;
    b.current = Some("copy %s".into());
    assert_eq!(b.march(), march);
    b.done = vec![("a".into(), Ok(())), ("b".into(), Err("files: b %s".into()))];
    b.stopped = 1;
    assert_eq!(b.receipt(), partial);
    b.stopped = 0;
    b.skipped = 0;
    b.total = 2;
    b.done[1].1 = Ok(());
    let verbs = [Verb::Copy, Verb::Move, Verb::Trash, Verb::Restore, Verb::Purge, Verb::PutBack];
    for (verb, want) in verbs.into_iter().zip(complete) {
        b.verb = verb;
        b.dest_title = Some("~/copy %s".into());
        assert_eq!(b.receipt(), want);
    }
}

pub fn mixed(copy: &str, moved: &str) {
    use spark_dialog::app::{Step, Who};
    use spark_dialog::reply::{Mark, Reply};
    let mut app = common::files_sheet_app(920.0, 640.0);
    app.pixels = false;
    app.size = (60, 40);
    app.undo = Some(Step {
        contract: None,
        prov: 0,
        call: app.folder.as_ref().unwrap().2.rows[0]
            .more
            .iter()
            .find(|c| c.name == "files_trash")
            .unwrap()
            .clone(),
        who: Who::Undo,
        line: String::new(),
        typed: false,
    });
    for (verb, want) in [(Verb::Copy, copy), (Verb::Move, moved)] {
        let mut b = Batch::new(verb, Some("~/my-long-destination".into()), vec![], 1);
        b.total = 2;
        b.done = vec![("a".into(), Ok(())), ("c".into(), Err("files: c.txt".into()))];
        app.reply = Some(Reply {
            mark: Mark::Done,
            text: b.receipt(),
            undo: true,
        });
        let screen = terminal(&app);
        let y = ui::status_y(app.size.1) as usize;
        let row: String = screen.chars().skip(y * 60).take(60).collect();
        assert!(row.contains(want) && row.contains("Ctrl+Z"), "{row}");
    }
}
