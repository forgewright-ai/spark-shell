// A locale with a region: pt_BR.UTF-8 reads lang/pt_BR.po when one is shipped, a region with none reads the bare
// language, and Brazilian Portuguese counts 0 as one. A process of its own, as the environment is the program's;
// the catalogs are a scratch folder's, never the repo's.
use spark_theme::lang::{code, code_ok, current, tr, trn};

#[test]
fn a_region_reads_its_own_catalog_first() {
    let dir = std::env::temp_dir().join(format!("spark-theme-region-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let head = "msgid \"\"\nmsgstr \"Plural-Forms: nplurals=2; plural=(n > 1);\\n\"\n\n";
    std::fs::write(
        dir.join("pt_BR.po"),
        format!("{head}msgid \"files\"\nmsgstr \"arquivos\"\n\nmsgid \"%s note\"\nmsgid_plural \"%s notes\"\nmsgstr[0] \"%s nota\"\nmsgstr[1] \"%s notas\"\n"),
    )
    .unwrap();
    std::env::set_var("SPARK_LANG_DIR", &dir);
    for k in ["SPARK_UI_LANG", "SPARK_LANG", "LC_ALL", "LC_MESSAGES", "LANGUAGE"] {
        std::env::remove_var(k);
    }

    // the codes a catalog can have: a language, or a language and its region
    for ok in ["es", "pt", "pt_BR"] {
        assert!(code_ok(ok), "{ok}");
    }
    for bad in ["", "e", "ES", "pt-BR", "pt_br", "PT_BR", "pt_BRA", "../x", "p/_BR"] {
        assert!(!code_ok(bad), "{bad}");
    }

    // a region with no catalog of its own is its language; a region with one is itself
    std::env::set_var("LANG", "es_MX.UTF-8");
    assert_eq!(code(), "es");
    std::env::set_var("LANG", "pt_PT.UTF-8");
    assert_eq!(code(), "pt");
    std::env::set_var("LANG", "pt_BR.UTF-8");
    assert_eq!(code(), "pt_BR");

    // its words, and its plural rule: 0 and 1 are one, 2 is many
    assert_eq!(tr("files"), "arquivos");
    assert_eq!(current(), "pt_BR");
    assert_eq!(trn(0, "%s note", "%s notes"), "0 nota");
    assert_eq!(trn(1, "%s note", "%s notes"), "1 nota");
    assert_eq!(trn(2, "%s note", "%s notes"), "2 notas");
    std::fs::remove_dir_all(&dir).unwrap();
}
