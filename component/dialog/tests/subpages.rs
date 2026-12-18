// The pages no row of home leads to are found by the line (#a6-home-redesign, line 125): a search for each lists
// it under pages, and Enter opens it where it lives.
mod common;
use common::*;
use spark_dialog::app::{Found, Item, View};
use spark_dialog::subpages::Sub;

#[test]
fn a_search_finds_each_page_no_row_leads_to() {
    let rows = page_fixtures().into_iter().find(|(l, _)| l == "clock").unwrap().1;
    let a = page_app("clock", &rows, 600.0, 834.0);
    for (words, sub) in [
        ("category mappings", Sub::Mappings),
        ("export palette", Sub::Export),
        ("theme parts", Sub::Parts),
        ("clock sync", Sub::Sync),
        ("clipboard", Sub::Clipboard),
    ] {
        assert!(
            a.found(words).contains(&(Found::Pages, Item::Sub(sub.clone()))),
            "{words}: {:?}",
            a.found(words)
        );
    }
}

#[test]
fn the_clocks_sync_opens_the_clocks_settings() {
    let rows = page_fixtures().into_iter().find(|(l, _)| l == "clock").unwrap().1;
    let mut a = page_app("clock", &rows, 600.0, 834.0);
    a.view = View::Home;
    for c in "clock sync".chars() {
        a.typed(c);
    }
    let at = a.picks().iter().position(|it| *it == Item::Sub(Sub::Sync)).expect("the result");
    a.in_list = true;
    a.sel = at;
    a.enter();
    assert!(
        matches!(&a.view, View::Folder(0, uri) if uri == "spark-shell://clock/rows/settings"),
        "{:?}",
        a.view
    );
    // its rows come, and sync is the lit one
    let rows = serde_json::json!({"title": "time", "rows": [
        {"id": "clock:row:zone", "text": "time zone", "children": "spark-shell://clock/rows/zones"},
        {"id": "clock:row:sync", "text": "sync with the network", "children": "spark-shell://clock/rows/sync"}
    ]});
    let rows = spark_dialog::model::rows(&rows.to_string()).unwrap();
    a.folder = Some((0, "spark-shell://clock/rows/settings".into(), rows));
    a.incoming(spark_dialog::mcp::Incoming::Msg(0, serde_json::json!({"method": "notifications/progress"})));
    assert!(a.in_list && a.picks().get(a.sel) == Some(&Item::Folder(1)), "sync is lit: {:?}", a.picks());
}
