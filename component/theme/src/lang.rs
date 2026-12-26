//! The person's words: lang/CODE.po, English the key (a message with no entry says itself), read again when the
//! person chooses another language while the program stands open ([`follow`]).
//!
//! The language comes from SPARK_UI_LANG (what spark-shell chose and exported), then SPARK_LANG, then the first of
//! LC_ALL, LC_MESSAGES, LANGUAGE and LANG. The catalog is found in SPARK_LANG_DIR. No system locale needs to exist
//! and no gettext tool is used: the reader takes the subset spark-shell writes (msgid, msgid_plural, msgstr,
//! msgstr[N], msgctxt (the key CONTEXT|MESSAGE, which [`trc`] asks), continued quoted lines, the escapes \\ \" \n \t).

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, PoisonError, RwLock};
use std::time::SystemTime;

/// One language's messages: the singular key to its forms, and the plural rule.
#[derive(Debug, Default)]
pub struct Catalog {
    forms: HashMap<String, Vec<String>>,
    /// The plural rule's own words (the right side of plural=), for [`Catalog::index`].
    rule: String,
}

fn unquote(s: &str) -> String {
    let s = s.trim();
    let s = s.strip_prefix('"').unwrap_or(s);
    let s = s.strip_suffix('"').unwrap_or(s);
    let mut out = String::new();
    let mut it = s.chars();
    while let Some(c) = it.next() {
        if c != '\\' {
            out.push(c);
            continue;
        }
        match it.next() {
            Some('n') => out.push('\n'),
            Some('t') => out.push('\t'),
            Some(d) => out.push(d),
            None => {}
        }
    }
    out
}

impl Catalog {
    /// Read a .po text.
    pub fn parse(text: &str) -> Catalog {
        let mut cat = Catalog::default();
        let (mut id, mut started, mut plural) = (String::new(), false, false);
        let mut ctx: Option<String> = None; // a msgctxt: the key is CONTEXT|MESSAGE, as trc asks
        let mut strs: Vec<String> = Vec::new();
        let mut cur = ' '; // i: msgid, s: msgstr
        let mut idx = 0usize;
        let flush = |cat: &mut Catalog, ctx: &mut Option<String>, id: &mut String, started: &mut bool, plural: &mut bool, strs: &mut Vec<String>| {
            let header = id.is_empty() && ctx.is_none();
            if let Some(c) = ctx.take().filter(|_| *started) {
                *id = format!("{c}|{id}");
            }
            if *started {
                if header {
                    if let Some(h) = strs.first() {
                        for l in h.lines() {
                            if let Some(r) = l.strip_prefix("Plural-Forms:") {
                                if let Some(p) = r.split("plural=").nth(1) {
                                    cat.rule = p.split(';').next().unwrap_or("").trim().to_string();
                                }
                            }
                        }
                    }
                } else if !strs.is_empty() && strs.iter().all(|s| !s.is_empty()) && (*plural || strs.len() == 1) {
                    cat.forms.insert(std::mem::take(id), std::mem::take(strs));
                }
            }
            id.clear();
            strs.clear();
            *started = false;
            *plural = false;
        };
        for line in text.lines() {
            let l = line.trim_end();
            if l.starts_with('#') {
                continue;
            }
            if l.trim().is_empty() {
                flush(&mut cat, &mut ctx, &mut id, &mut started, &mut plural, &mut strs);
            } else if l.starts_with("msgid_plural ") {
                plural = true;
                cur = 'p';
            } else if let Some(r) = l.strip_prefix("msgctxt ") {
                flush(&mut cat, &mut ctx, &mut id, &mut started, &mut plural, &mut strs);
                ctx = Some(unquote(r));
                cur = 'c';
            } else if let Some(r) = l.strip_prefix("msgid ") {
                if ctx.is_none() {
                    flush(&mut cat, &mut ctx, &mut id, &mut started, &mut plural, &mut strs);
                }
                started = true;
                cur = 'i';
                id = unquote(r);
            } else if l.starts_with("msgstr[") {
                if let Some(close) = l.find("] ") {
                    idx = l[7..close].parse().unwrap_or(0);
                    if strs.len() <= idx {
                        strs.resize(idx + 1, String::new());
                    }
                    strs[idx] = unquote(&l[close + 2..]);
                    cur = 's';
                }
            } else if let Some(r) = l.strip_prefix("msgstr ") {
                idx = 0;
                strs = vec![unquote(r)];
                cur = 's';
            } else if l.starts_with('"') {
                let v = unquote(l);
                match cur {
                    'c' => {
                        if let Some(c) = ctx.as_mut() {
                            c.push_str(&v);
                        }
                    }
                    'i' => id.push_str(&v),
                    's' => {
                        if let Some(s) = strs.get_mut(idx) {
                            s.push_str(&v);
                        }
                    }
                    _ => {}
                }
            }
        }
        flush(&mut cat, &mut ctx, &mut id, &mut started, &mut plural, &mut strs);
        cat
    }

    /// The form a count takes, by the catalog's rule (a catalog with another rule is never read: [`load`]).
    pub fn index(&self, n: u64) -> usize {
        plural_index(&self.rule, n).unwrap_or(usize::from(n != 1))
    }

    pub fn get(&self, msg: &str) -> Option<&str> {
        self.forms.get(msg).and_then(|f| f.first()).map(String::as_str)
    }

    pub fn get_n(&self, one: &str, n: u64) -> Option<&str> {
        let f = self.forms.get(one)?;
        f.get(self.index(n)).or_else(|| f.last()).map(String::as_str)
    }
}

/// The language code in use: SPARK_UI_LANG, SPARK_LANG, then the locale's first word that names one. A locale with a
/// region (pt_BR.UTF-8) names the region's catalog when one is shipped, else the bare language (es_MX is es).
pub fn code() -> String {
    for k in ["SPARK_UI_LANG", "SPARK_LANG"] {
        if let Ok(v) = std::env::var(k) {
            if !v.is_empty() {
                return v;
            }
        }
    }
    for k in ["LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"] {
        if let Ok(v) = std::env::var(k) {
            for w in v.split(':') {
                let w = w.split(['.', '@']).next().unwrap_or("");
                if code_ok(w) && w.len() == 5 && shipped(w) {
                    return w.to_string();
                }
                let w = w.split('_').next().unwrap_or("");
                if !w.is_empty() && w != "C" && w != "POSIX" {
                    return w.to_string();
                }
            }
        }
    }
    "en".into()
}

/// A code spark-shell can name a catalog by: a language (es) or a language and its region (pt_BR).
pub fn code_ok(code: &str) -> bool {
    let b = code.as_bytes();
    match b.len() {
        2 => b.iter().all(u8::is_ascii_lowercase),
        5 => b[..2].iter().all(u8::is_ascii_lowercase) && b[2] == b'_' && b[3..].iter().all(u8::is_ascii_uppercase),
        _ => false,
    }
}

fn shipped(code: &str) -> bool {
    std::env::var("SPARK_LANG_DIR").is_ok_and(|d| Path::new(&d).join(format!("{code}.po")).is_file())
}

/// The plural rules a catalog may name, the same three in every reader (po2sh.awk, spark_lang.py): the rule's words
/// without spaces or tabs and without one pair of parentheses around them; no rule is n != 1. The form for N, or None
/// for any other rule, which leaves the catalog unread so the words stay English.
pub fn plural_index(rule: &str, n: u64) -> Option<usize> {
    let flat: String = rule.chars().filter(|c| *c != ' ' && *c != '\t').collect();
    let flat = flat.strip_prefix('(').and_then(|f| f.strip_suffix(')')).unwrap_or(&flat);
    match flat {
        "" | "n!=1" => Some(usize::from(n != 1)),
        "n>1" => Some(usize::from(n > 1)),
        "0" => Some(0),
        _ => None,
    }
}

fn load(code: &str) -> Option<Catalog> {
    if code == "en" || !code_ok(code) {
        return None;
    }
    let dir = std::env::var("SPARK_LANG_DIR").ok()?;
    let text = std::fs::read_to_string(Path::new(&dir).join(format!("{code}.po"))).ok()?;
    Some(Catalog::parse(&text)).filter(|c| plural_index(&c.rule, 0).is_some())
}

/// The words in use: the language's code and its catalog, none in English or where no catalog is read.
struct Words {
    code: String,
    catalog: Option<Arc<Catalog>>,
}

fn open(code: &str) -> Words {
    Words {
        code: code.to_string(),
        catalog: load(code).map(Arc::new),
    }
}

/// Read at the first word asked for, and again when the person chooses another language ([`follow`]).
static WORDS: RwLock<Option<Words>> = RwLock::new(None);

fn catalog() -> Option<Arc<Catalog>> {
    if let Some(w) = WORDS.read().unwrap_or_else(PoisonError::into_inner).as_ref() {
        return w.catalog.clone();
    }
    WORDS
        .write()
        .unwrap_or_else(PoisonError::into_inner)
        .get_or_insert_with(|| open(&code()))
        .catalog
        .clone()
}

/// The language in use: "en" when no catalog is read.
pub fn current() -> String {
    let _ = catalog();
    match WORDS.read().unwrap_or_else(PoisonError::into_inner).as_ref() {
        Some(w) if w.catalog.is_some() => w.code.clone(),
        _ => "en".into(),
    }
}

/// The file spark-shell writes the code to when the person chooses a language: the session's runtime folder, else
/// spark-shell's state folder, as spark-shell picks it (beside the dialog's look file).
pub fn chosen_path() -> Option<PathBuf> {
    std::env::var_os("XDG_RUNTIME_DIR")
        .filter(|d| !d.is_empty())
        .map(PathBuf::from)
        .or_else(|| {
            std::env::var_os("XDG_STATE_HOME")
                .filter(|d| !d.is_empty())
                .map(PathBuf::from)
                .or_else(|| std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".local/state")))
                .map(|s| s.join("spark-shell"))
        })
        .map(|d| d.join("spark-shell.lang"))
}

/// The chosen file's time when last looked at: None before the first look, which takes the file as it stands as
/// the language the program started in.
static SEEN: Mutex<Option<Option<SystemTime>>> = Mutex::new(None);

/// For a program that stays open while the person chooses a language (the dialog, the bar, the pad), called on
/// each tick: true when a language was chosen since the last call and the words were read again, so the program
/// draws again. A stat a call; the file is read only when its time changed. SPARK_LANG, a process's own word, wins.
pub fn follow() -> bool {
    chosen_path().is_some_and(|f| follow_file(&f))
}

fn follow_file(file: &Path) -> bool {
    let meta = std::fs::metadata(file).ok();
    {
        let mut seen = SEEN.lock().unwrap_or_else(PoisonError::into_inner);
        let made = meta.as_ref().and_then(|m| m.modified().ok());
        let first = seen.is_none();
        if *seen == Some(made) {
            return false;
        }
        *seen = Some(made);
        if first {
            return false;
        }
    }
    // a code and a line end: a file any longer is not spark-shell's
    let Some(text) = meta.filter(|m| m.is_file() && m.len() <= 16).and_then(|_| std::fs::read_to_string(file).ok()) else {
        return false;
    };
    let chosen = text.split_whitespace().next().unwrap_or("").to_string();
    let want = std::env::var("SPARK_LANG").ok().filter(|v| !v.is_empty()).unwrap_or(chosen);
    if want.is_empty() {
        return false;
    }
    let mut words = WORDS.write().unwrap_or_else(PoisonError::into_inner);
    if words.as_ref().is_some_and(|w| w.code == want) {
        return false;
    }
    *words = Some(open(&want));
    true
}

/// A message in the person's language, or itself.
pub fn tr(msg: &str) -> String {
    catalog().and_then(|c| c.get(msg).map(str::to_string)).unwrap_or_else(|| msg.to_string())
}

/// Whether `text` is already in the person's language: a word the catalog gives for some message. A heading said once
/// (a row's group, translated with its row) is never said again: es "network" is "red", and "red" again is "rojo".
pub fn is_said(text: &str) -> bool {
    catalog().is_some_and(|c| c.forms.values().any(|f| f.iter().any(|s| s == text)))
}

/// A message said under a context: the catalog may hold "context|message" where one English word needs two words in
/// another language (the group network and the wired connection's row); without it, the plain message.
pub fn trc(ctx: &str, msg: &str) -> String {
    let key = format!("{ctx}|{msg}");
    match catalog().and_then(|c| c.get(&key).map(str::to_string)) {
        Some(s) => s,
        None => tr(msg),
    }
}

/// A counted message: `one` has %s for the count (as the sh side writes it), `many` is the English plural.
pub fn trn(n: u64, one: &str, many: &str) -> String {
    let form = match catalog().and_then(|c| c.get_n(one, n).map(str::to_string)) {
        Some(f) => f,
        None if n == 1 => one.to_string(),
        None => many.to_string(),
    };
    fill(&form, &[&n.to_string()])
}

/// A counted message under a context ("workspaces" for saved layouts, apart from the keyboard's): the catalog's
/// "context|one" when it holds one, else the plain count.
pub fn trnc(ctx: &str, n: u64, one: &str, many: &str) -> String {
    match catalog().and_then(|c| c.get_n(&format!("{ctx}|{one}"), n).map(str::to_string)) {
        Some(form) => fill(&form, &[&n.to_string()]),
        None => trn(n, one, many),
    }
}

/// A number as the person writes it: the point between two digits is the language's decimal mark (the catalog's "decimal
/// point"), the one place every size and measure goes through.
pub fn num(text: &str) -> String {
    let mark = tr("decimal point");
    if mark == "." || mark == "decimal point" {
        // English has no catalog: the key comes back as it is
        return text.to_string();
    }
    let c: Vec<char> = text.chars().collect();
    let mut out = String::with_capacity(text.len());
    for (i, ch) in c.iter().enumerate() {
        let between = *ch == '.' && i > 0 && c[i - 1].is_ascii_digit() && c.get(i + 1).is_some_and(char::is_ascii_digit);
        if between {
            out.push_str(&mark);
        } else {
            out.push(*ch);
        }
    }
    out
}

/// A message with one %s filled.
pub fn trf(msg: &str, arg: &str) -> String {
    fill(&tr(msg), &[arg])
}

/// A format filled as printf fills it, in one pass: each %s and %d takes the next of `args` as it is, %% is one %, and
/// an argument is never read again, so one that holds %s or %d comes out as it is. A placeholder past the last argument
/// stays. The same contract as jq's fill (src/printers.sh) and the shell's printf (test/lang_fixture).
pub fn fill(fmt: &str, args: &[&str]) -> String {
    let mut out = String::with_capacity(fmt.len() + args.iter().map(|a| a.len()).sum::<usize>());
    let (mut chars, mut next) = (fmt.chars(), args.iter());
    while let Some(c) = chars.next() {
        let mut ahead = chars.clone();
        match (c, ahead.next()) {
            ('%', Some('%')) => out.push('%'),
            ('%', Some(d @ ('s' | 'd'))) => match next.next() {
                Some(a) => out.push_str(a),
                None => {
                    out.push('%');
                    out.push(d);
                }
            },
            _ => {
                out.push(c);
                continue;
            }
        }
        chars = ahead;
    }
    out
}

/// A format with named directives (%A, %B, ...) filled in one pass: each `(letter, value)` stands where %letter does, and
/// a value is never read again. A directive not named stays as it is.
pub fn fill_named(fmt: &str, args: &[(char, &str)]) -> String {
    let mut out = String::with_capacity(fmt.len());
    let mut chars = fmt.chars();
    while let Some(c) = chars.next() {
        if c == '%' {
            let mut ahead = chars.clone();
            if let Some(v) = ahead.next().and_then(|d| args.iter().find(|(k, _)| *k == d)).map(|(_, v)| *v) {
                out.push_str(v);
                chars = ahead;
                continue;
            }
        }
        out.push(c);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    const PO: &str = "msgid \"\"\nmsgstr \"\"\n\"Plural-Forms: nplurals=2; plural=(n != 1);\\n\"\n\nmsgid \"no notes yet\"\nmsgstr \"a\u{fa}n no\"\n\nmsgid \"%s note\"\nmsgid_plural \"%s notes\"\nmsgstr[0] \"%s nota\"\nmsgstr[1] \"%s notas\"\n\nmsgid \"say \\\"hi\\\"\"\nmsgstr \"di \\\"hola\\\"\"\n";

    #[test]
    fn the_reader_takes_singulars_plurals_and_escapes() {
        let c = Catalog::parse(PO);
        assert_eq!(c.get("say \"hi\""), Some("di \"hola\""));
        assert_eq!(c.get_n("%s note", 1), Some("%s nota"));
        assert_eq!(c.get_n("%s note", 0), Some("%s notas"));
        assert_eq!(c.get_n("%s note", 5), Some("%s notas"));
        assert_eq!(c.get("missing"), None);
    }

    #[test]
    fn arguments_are_filled_in_one_pass() {
        let odd = ["cafe %s", "100%", "%d", "back\\", "it's \"q\"", "two\nlines", "%s%s", "%A %B"];
        for a in odd {
            for b in odd {
                assert_eq!(fill("%s joined %s", &[a, b]), format!("{a} joined {b}"));
                assert_eq!(fill_named("%A, %B %e", &[('A', a), ('B', b), ('e', "7")]), format!("{a}, {b} 7"));
            }
            assert_eq!(trf("no such message: %s", a), format!("no such message: {a}"));
        }
        assert_eq!(fill("%s and %s", &["one"]), "one and %s");
        assert_eq!(fill("%d of %d, 100%% %s", &["3", "7", "%%"]), "3 of 7, 100% %%");
        assert_eq!(fill("no placeholder", &["x"]), "no placeholder");
        assert_eq!(fill_named("%Y %d%%", &[('Y', "2026")]), "2026 %d%%");
    }

    #[test]
    fn the_plural_rules_are_the_three_every_reader_knows() {
        let numbers = [0, 1, 2, 5, 21, 101];
        for (rule, want) in [
            ("n != 1", [1, 0, 1, 1, 1, 1]),
            ("(n > 1)", [0, 0, 1, 1, 1, 1]),
            ("0", [0, 0, 0, 0, 0, 0]),
            ("", [1, 0, 1, 1, 1, 1]),
        ] {
            let got: Vec<Option<usize>> = numbers.iter().map(|n| plural_index(rule, *n)).collect();
            assert_eq!(got, want.iter().map(|w| Some(*w)).collect::<Vec<_>>(), "{rule}");
        }
        for rule in ["n%10==1", "((n!=1))", "(n!=1", "n != 1 $(id -u)", "1"] {
            assert_eq!(plural_index(rule, 2), None, "{rule}");
        }
    }

    #[test]
    fn a_context_keys_its_message() {
        let c = Catalog::parse("msgid \"empty\"\nmsgstr \"vac\u{ed}o\"\n\nmsgctxt \"hint\"\nmsgid \"empty\"\nmsgstr \"vaciar\"\n\nmsgid \"x\"\nmsgstr \"y\"\n");
        assert_eq!(c.get("empty"), Some("vac\u{ed}o"));
        assert_eq!(c.get("hint|empty"), Some("vaciar"));
        assert_eq!(c.get("x"), Some("y"));
    }

    #[test]
    fn english_says_itself() {
        assert_eq!(tr("no such message in any catalog"), "no such message in any catalog");
        assert_eq!(trn(1, "%s file", "%s files"), "1 file");
        assert_eq!(trn(3, "%s file", "%s files"), "3 files");
    }
}
