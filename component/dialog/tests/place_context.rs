//! The bar's place and a module's value say one English word, hidden, that a language says two ways: the place agrees
//! with the bar, the module with itself. The place's step names its own key, place, which no argument takes: each of its
//! values calls its own tool, and the key is only the context its words are said in. A catalog of its own, read once,
//! so this test stands alone in its process.
use serde_json::json;
use spark_dialog::model;

fn spanish() {
    static ONCE: std::sync::Once = std::sync::Once::new();
    ONCE.call_once(|| {
        let dir = std::env::temp_dir().join(format!("place-context-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(
            dir.join("es.po"),
            "msgid \"\"\nmsgstr \"\"\n\"Content-Type: text/plain; charset=UTF-8\\n\"\n\n\
             msgid \"hidden\"\nmsgstr \"oculto\"\n\n\
             msgctxt \"place\"\nmsgid \"hidden\"\nmsgstr \"oculta\"\n\n\
             msgctxt \"place\"\nmsgid \"top\"\nmsgstr \"arriba\"\n",
        )
        .unwrap();
        std::env::set_var("SPARK_LANG_DIR", &dir);
        std::env::set_var("SPARK_LANG", "es");
        std::env::remove_var("SPARK_UI_LANG");
    });
}

#[test]
fn the_bars_place_says_its_values_under_its_own_key_and_calls_their_tools() {
    spanish();
    let place = |to: &str| json!({"name": format!("bar_{to}"), "arguments": {}});
    let page = json!({"title": "bar", "rows": [
        {"id": "bar:row:place", "sign": "blank", "text": "place", "tool": null, "group": "place", "row_kind": "choice",
         "step": {"values": [{"shown": "top", "sent": "top", "tool": place("top")}, {"shown": "hidden", "sent": "off", "tool": place("off")}],
                  "at": 0, "key": "place", "kind": "pick"}},
        {"id": "bar:row:module-cpu", "sign": "blank", "text": "cpu", "tool": null, "group": "vitals", "row_kind": "choice",
         "step": {"values": [{"shown": "hidden", "sent": "hidden"}, {"shown": "number", "sent": "number"}], "at": 0,
                  "set": {"name": "bar_module", "arguments": {"name": "cpu"}}, "key": "to", "words": ["back", "next"], "kind": "pick"}}
    ]});
    let rows = model::rows(&page.to_string()).unwrap().rows;
    let st = rows[0].step.as_ref().expect("the place keeps its step with a key and no set");
    let shown: Vec<&str> = st.values.iter().map(|v| v.shown.as_str()).collect();
    assert_eq!(shown, ["arriba", "oculta"], "the place's words in its own context");
    assert_eq!(st.call_at(1).map(|c| c.name), Some("bar_off".to_string()), "a place calls its own tool");
    assert!(st.call_at(1).unwrap().arguments.is_empty(), "the key adds no argument");
    let m = rows[1].step.as_ref().expect("the module's step");
    assert_eq!(
        m.values[0].shown, "oculto",
        "a module's hidden, as the catalog says it with no context of the place"
    );
    let call = m.call_at(1).unwrap();
    assert_eq!(
        (call.name.as_str(), call.arguments.get("to").and_then(|v| v.as_str())),
        ("bar_module", Some("number")),
        "number sends number"
    );
}
