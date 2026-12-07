// A language chosen while a program stands open: the words follow at its next tick (spark_theme::lang::follow). A
// process of its own, as the environment is the program's: the runtime folder is a scratch one, never the session's.
use spark_theme::lang::{current, follow, num, tr};
use std::path::Path;
use std::time::{Duration, SystemTime};

fn choose(file: &Path, code: &str, at: SystemTime) {
    std::fs::write(file, format!("{code}\n")).unwrap();
    std::fs::File::options().write(true).open(file).unwrap().set_modified(at).unwrap();
}

#[test]
fn the_words_follow_a_language_chosen_while_open() {
    let run = std::env::temp_dir().join(format!("spark-theme-follow-{}", std::process::id()));
    std::fs::create_dir_all(&run).unwrap();
    std::env::set_var("SPARK_LANG_DIR", Path::new(env!("CARGO_MANIFEST_DIR")).join("../../lang"));
    std::env::set_var("XDG_RUNTIME_DIR", &run);
    for k in ["SPARK_UI_LANG", "SPARK_LANG", "LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"] {
        std::env::remove_var(k);
    }
    let file = run.join("spark-shell.lang");
    let t = SystemTime::now();

    // the file as it stands at the start is the language the program started in, not a choice made since
    choose(&file, "es", t);
    assert!(!follow());
    assert_eq!(tr("decimal point"), "decimal point");
    assert_eq!(current(), "en");

    // Spanish chosen: the words read again, once
    choose(&file, "es", t + Duration::from_secs(1));
    assert!(follow());
    assert_eq!(tr("decimal point"), ",");
    assert_eq!(num("1.5 GB"), "1,5 GB");
    assert_eq!(current(), "es");
    assert!(!follow());

    // English chosen again
    choose(&file, "en", t + Duration::from_secs(2));
    assert!(follow());
    assert_eq!(tr("decimal point"), "decimal point");
    assert_eq!(current(), "en");

    // SPARK_LANG, a process's own word, wins over a choice
    std::env::set_var("SPARK_LANG", "en");
    choose(&file, "es", t + Duration::from_secs(3));
    assert!(!follow());
    assert_eq!(current(), "en");

    // a file that is not spark-shell's is not read
    std::env::remove_var("SPARK_LANG");
    std::fs::write(&file, "es ".repeat(20)).unwrap();
    std::fs::File::options()
        .write(true)
        .open(&file)
        .unwrap()
        .set_modified(t + Duration::from_secs(4))
        .unwrap();
    assert!(!follow());
    assert_eq!(current(), "en");

    std::fs::remove_dir_all(&run).unwrap();
}
