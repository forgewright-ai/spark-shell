//! The Rust reader says test/lang_fixture/xx.po as test/lang_fixture/expected.tsv says, the table the shell, jq and
//! Python readers answer too (test/lang_test.py): context, the three plural rules, arguments as they are, a missing
//! message itself.
use spark_theme::lang::{fill, plural_index, tr, trc, trn};

fn rows() -> Vec<Vec<String>> {
    let dir = concat!(env!("CARGO_MANIFEST_DIR"), "/../../test/lang_fixture");
    let text = std::fs::read_to_string(format!("{dir}/expected.tsv")).unwrap();
    let unescape = |f: &str| {
        let (mut out, mut it) = (String::new(), f.chars());
        while let Some(c) = it.next() {
            if c != '\\' {
                out.push(c);
                continue;
            }
            match it.next() {
                Some('t') => out.push('\t'),
                Some('n') => out.push('\n'),
                Some('r') => out.push('\r'),
                Some('e') => out.push('\x1b'),
                Some(d) => out.push(d),
                None => {}
            }
        }
        out
    };
    text.split('\n')
        .filter(|l| !l.is_empty() && !l.starts_with('#'))
        .map(|l| l.split('\t').map(unescape).collect())
        .collect()
}

#[test]
fn the_rust_reader_says_the_fixture_as_the_table_does() {
    // the only test in this binary: the catalog is chosen once, by the environment
    std::env::set_var("SPARK_UI_LANG", "xx");
    std::env::set_var("SPARK_LANG_DIR", concat!(env!("CARGO_MANIFEST_DIR"), "/../../test/lang_fixture"));
    let rows = rows();
    let numbers: Vec<u64> = rows.iter().find(|r| r[0] == "numbers").unwrap()[1..]
        .iter()
        .map(|n| n.parse().unwrap())
        .collect();
    let mut seen = 0;
    for r in &rows {
        match r[0].as_str() {
            "get" => {
                assert_eq!(tr(&r[1]), r[2], "get {:?}", r[1]);
                if let Some((ctx, msg)) = r[1].split_once('|') {
                    assert_eq!(trc(ctx, msg), r[2], "trc {:?}", r[1]);
                }
            }
            "fill" => {
                let args: Vec<&str> = r[3..].iter().map(String::as_str).collect();
                assert_eq!(fill(&tr(&r[1]), &args), r[2], "fill {:?} {:?}", r[1], args);
            }
            "count" => assert_eq!(trn(r[1].parse().unwrap(), &r[2], &r[3]), r[4], "count {:?}", r),
            "plural" => {
                let got: Vec<String> = numbers
                    .iter()
                    .map(|n| plural_index(&r[1], *n).map_or("none".into(), |i| i.to_string()))
                    .collect();
                assert_eq!(got, r[2..], "plural {:?}", r[1]);
            }
            "refused-rule" => assert_eq!(plural_index(&r[1], 2), None, "refused {:?}", r[1]),
            _ => continue,
        }
        seen += 1;
    }
    assert!(seen > 100, "{seen} rows");
}
