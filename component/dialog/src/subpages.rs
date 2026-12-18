//! The pages no row of home leads to, found by the line (#a6-home-redesign, line 125): category mappings, export
//! palette, a theme's parts, an app's technical details, the clock's sync and the clipboard. Each is a page result,
//! with what it is for; Enter opens it where it lives.
use crate::app::{App, Item, View};

/// A page found by the line alone.
#[derive(Clone, Debug, PartialEq)]
pub enum Sub {
    Mappings,
    Export,
    Parts,
    /// An app's technical details, by the app's id: its name and "technical" typed.
    Technical(String),
    Sync,
    Clipboard,
}

/// Each page's name and what it is for, as search reads them.
const NAMED: [(Sub, &str, &str); 5] = [
    (Sub::Mappings, "category mappings", "apps categories map"),
    (Sub::Export, "export palette", "theme colors terminal"),
    (Sub::Parts, "theme parts", "what the theme includes"),
    (Sub::Sync, "clock sync", "time network ntp"),
    (Sub::Clipboard, "clipboard", "copied history paste"),
];

/// The clock's sync row among its settings (src/rows.sh).
const SYNC_ROW: &str = "clock:row:sync";

impl Sub {
    /// The page's name, as the result row says it.
    pub fn name(&self, app: &App) -> String {
        match self {
            Sub::Technical(id) => {
                let name = app.apps.entry(id).map_or(id.clone(), |e| e.name.to_lowercase());
                format!("{name} {}", spark_theme::lang::tr("technical details"))
            }
            other => NAMED
                .iter()
                .find(|(s, ..)| s == other)
                .map_or(String::new(), |(_, n, _)| spark_theme::lang::tr(n)),
        }
    }
}

impl App {
    /// The pages no row leads to that the words name, with how well: by name, else a little by what they are for.
    pub(crate) fn subpages_found(&self, words: &[String]) -> Vec<(u32, String, Item)> {
        let mut out = vec![];
        for (sub, name, purpose) in NAMED.iter() {
            let named = crate::search::score(words, &spark_theme::lang::tr(name))
                .or_else(|| crate::search::score(words, name))
                .or_else(|| crate::search::score(words, purpose).map(|_| crate::search::NEAR));
            if let Some(sc) = named {
                out.push((sc, name.to_string(), Item::Sub(sub.clone())));
            }
        }
        // an app's technical details: its name and "technical", in either order
        let technical = spark_theme::lang::tr("technical");
        if words.iter().any(|w| "technical".starts_with(w.as_str()) || technical.starts_with(w.as_str())) && words.len() > 1 {
            let rest: Vec<String> = words
                .iter()
                .filter(|w| !"technical".starts_with(w.as_str()) && !technical.starts_with(w.as_str()))
                .cloned()
                .collect();
            for a in self.apps.entries.iter().filter(|a| !self.apps.preference(&a.id).hidden) {
                if let Some(sc) = crate::search::score(&rest, &a.name) {
                    out.push((sc, a.name.clone(), Item::Sub(Sub::Technical(a.id.clone()))));
                }
            }
        }
        out
    }

    /// Enter on a page found by the line: the page, where it lives.
    pub(crate) fn open_sub(&mut self, sub: Sub) {
        let section = |app: &App, label: &str| app.providers.iter().position(|p| p.label == label && p.dead.is_none());
        match sub {
            Sub::Mappings => {
                self.go(View::Apps);
                self.apps_activate(crate::apps::Action::Mappings);
            }
            Sub::Technical(id) => {
                self.go(View::Apps);
                self.apps_activate(crate::apps::Action::Technical(id));
            }
            // the clock's settings with sync lit once its rows come
            Sub::Sync => {
                if let Some(p) = section(self, "clock") {
                    self.open_children(p, "spark-shell://clock/rows/settings");
                    self.in_list = true;
                    self.keep_lit = Some(SYNC_ROW.to_string());
                }
            }
            // the theme in use is not said in its section's rows: its page, where both are a row away
            Sub::Export | Sub::Parts => {
                if let Some(p) = section(self, "theme") {
                    self.go(View::Section(p));
                }
            }
            Sub::Clipboard => {
                if let Some(p) = section(self, "clipboard") {
                    self.go(View::Section(p));
                }
            }
        }
    }
}
