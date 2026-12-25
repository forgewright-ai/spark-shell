//! What spark says, drawn with the set's rows (#a6-home-redesign, lines 119 to 123). A plan: each step as the row it
//! changes, as it will be, with what it was at its end; Enter applies all, Space skips the lit step, Esc cancels.
//! After it, the rows stay live with their page at their end, and one undo sets what was. An answer: its sentence,
//! then what you can do. Spark never draws a layout of its own: these are the list's own rows.
use crate::app::{App, Found, HintKey, Item, Provider, Step, View, Who};
use crate::key_row::{self, Part};
use crate::model::{Call, Row};
use crate::reply::Mark;
use serde_json::Value;

/// A step of a plan that changes a row: the row as it will be, the value it has now, and the call that puts it back.
#[derive(Clone, Debug, PartialEq)]
pub struct Change {
    pub prov: usize,
    pub will: Row,
    pub was: String,
    pub back: Call,
}

/// What spark's page shows after its words: a plan applied, or an answer.
#[derive(Clone, Debug, PartialEq)]
pub enum Said {
    /// The rows a plan changed, and how many of its steps were actions, which have no way back.
    Done(Vec<Change>, usize),
    /// The answer's words, and what the words asked find.
    Answer(String, Vec<Item>),
}

/// The row a step changes among its provider's rows: a switch it turns, a value it sets, words it writes. None for an
/// action, which has no way back (line 121).
pub fn change(providers: &[Provider], step: &Step) -> Option<Change> {
    let rows = &providers.get(step.prov)?.rows.rows;
    rows.iter().find_map(|r| of_row(r, &step.call)).map(|(will, was, back)| Change {
        prov: step.prov,
        will,
        was,
        back,
    })
}

fn of_row(r: &Row, call: &Call) -> Option<(Row, String, Call)> {
    if let Some(sw) = &r.switch {
        let on = if same(&sw.turn_on, call) {
            true
        } else if same(&sw.turn_off, call) {
            false
        } else {
            return None;
        };
        let mut will = r.clone();
        will.switch.as_mut()?.on = on;
        let back = if sw.on { sw.turn_on.clone() } else { sw.turn_off.clone() };
        return Some((will, spark_theme::lang::tr(if sw.on { "on" } else { "off" }), back));
    }
    if let Some(st) = &r.step {
        let mut set = st.set.clone()?;
        set.arguments.remove(&st.key);
        if !same(&set, call) {
            return None;
        }
        let sent = call.arguments.get(&st.key).map(said)?;
        let at = st.values.iter().position(|v| v.sent == sent)?;
        let mut will = r.clone();
        will.step.as_mut()?.at = at;
        return Some((will, st.value().to_string(), st.call_at(st.at)?));
    }
    // words a row holds, set by its own tool: the one argument the row's call leaves open
    let tool = r
        .tool
        .as_ref()
        .filter(|t| crate::row_kind::of(r) == crate::row_kind::RowKind::Text && same(t, call))?;
    let key = call.arguments.keys().find(|k| !tool.arguments.contains_key(*k))?;
    // the undo sets the value the provider gave as its tool takes it; a column is words for a person, never sent back,
    // so a row without one has no way back
    let raw = r.value.clone()?;
    let was = r.columns.first().cloned().unwrap_or_else(|| raw.clone());
    let mut will = r.clone();
    let new = call.arguments.get(key).map(said).unwrap_or_default();
    match will.columns.first_mut() {
        Some(c) => *c = new,
        None => will.columns.push(new),
    }
    let mut back = tool.clone();
    back.arguments.insert(key.clone(), Value::String(raw));
    Some((will, was, back))
}

/// A call the row's own: its name, and each argument the row sets with the same value.
fn same(row: &Call, call: &Call) -> bool {
    row.name == call.name && row.arguments.iter().all(|(k, v)| call.arguments.get(k) == Some(v))
}

/// A value as a step's list holds it: a number as its digits.
fn said(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        other => other.to_string(),
    }
}

impl App {
    /// The list of spark's page while it shows a plan, what a plan changed, or an answer: in the window, on spark's
    /// page, with nothing typed over it. None otherwise: the exchange as it was.
    pub(crate) fn spark_items(&self) -> Option<Vec<Item>> {
        if !self.pixels || self.view != View::Conversation {
            return None;
        }
        if let Some(changes) = self.staged.as_ref().filter(|_| self.staged_now()).and_then(|s| s.changes.as_ref()) {
            let mut list = vec![Item::Heading("spark would change".into())];
            list.extend((0..changes.len()).map(Item::Planned));
            list.push(Item::Blank);
            list.push(Item::Note(spark_theme::lang::tr("nothing changes until you press Enter")));
            return Some(list);
        }
        if !self.input.is_empty() || self.pending.is_some() {
            return None;
        }
        match self.spark_said.as_ref()? {
            Said::Done(changes, _) => {
                let mut list = vec![Item::Heading("changed".into())];
                for c in changes {
                    if let Some(i) = self.providers.get(c.prov).and_then(|p| p.rows.rows.iter().position(|r| r.id == c.will.id)) {
                        list.push(Item::Row(c.prov, i));
                    }
                }
                if !changes.is_empty() {
                    list.push(Item::Blank);
                    list.push(Item::PlanUndo);
                }
                Some(list)
            }
            Said::Answer(answer, found) => {
                let mut list: Vec<Item> = answer
                    .lines()
                    .filter(|l| !l.trim().is_empty())
                    .map(|l| Item::Text(l.to_string(), false))
                    .collect();
                if !found.is_empty() {
                    list.push(Item::Blank);
                    list.push(Item::Heading("you can".into()));
                    list.extend(found.iter().cloned());
                }
                Some(list)
            }
        }
    }

    /// The row a step of the plan waiting draws: the row it changes, as it will be.
    pub(crate) fn planned_row(&self, it: &Item) -> Option<&Row> {
        let Item::Planned(k) = it else { return None };
        self.planned(*k)?.as_ref().map(|c| &c.will)
    }

    /// A step of the plan waiting: its change, none for an action. None when there is no such step.
    pub(crate) fn planned(&self, k: usize) -> Option<&Option<Change>> {
        self.staged.as_ref()?.changes.as_ref()?.get(k)
    }

    /// The words at a plan's row's end: what it was, an action's "no way back"; after it, the page it lives on.
    pub fn plan_aside(&self, it: &Item) -> Option<String> {
        match it {
            Item::Planned(k) => Some(match self.planned(*k)? {
                Some(c) => spark_theme::lang::trf("was %s", &c.was),
                None => spark_theme::lang::tr("no way back"),
            }),
            Item::Row(p, i) if self.view == View::Conversation && self.spark_items().is_some() => {
                let id = &self.providers.get(*p)?.rows.rows.get(*i)?.id;
                matches!(&self.spark_said, Some(Said::Done(cs, _)) if cs.iter().any(|c| c.prov == *p && &c.will.id == id))
                    .then(|| crate::app::section_name(&self.providers[*p].label).to_lowercase())
            }
            _ => None,
        }
    }

    /// The step a plan's row stands for, in words: what it does where it changes no row.
    pub fn planned_line(&self, k: usize) -> Option<String> {
        self.staged.as_ref()?.steps.get(k).map(|s| s.line.clone())
    }

    /// What undo after a plan says it does.
    pub fn plan_undo_words(&self) -> String {
        match &self.spark_said {
            Some(Said::Done(cs, _)) if cs.len() == 1 => spark_theme::lang::tr("puts it back"),
            Some(Said::Done(cs, _)) => spark_theme::lang::trf("puts all %s back", &cs.len().to_string()),
            _ => String::new(),
        }
    }

    /// Space on a step of the plan waiting: the step is skipped. The last one skipped drops the plan, as Esc does.
    pub(crate) fn plan_skip(&mut self) -> bool {
        let Some(Item::Planned(k)) = self.picks().get(self.sel).cloned().filter(|_| self.in_list) else {
            return false;
        };
        let Some(st) = self.staged.as_mut() else { return false };
        st.steps.remove(k);
        if let Some(cs) = st.changes.as_mut() {
            cs.remove(k);
        }
        if st.steps.is_empty() {
            let draft = self.staged.take().map(|s| s.draft).unwrap_or_default();
            self.set_input(draft);
            self.in_list = false;
            self.sel = 0;
            return true;
        }
        self.sel = self.sel.min(st.steps.len() - 1);
        true
    }

    /// spark's plan in the window: the words stay in the box and the steps wait on spark's page as the rows they
    /// change. Enter applies them, as it runs the commands in the box in the terminal (#53).
    pub(crate) fn stage_plan(&mut self, steps: Vec<Step>, words: String) {
        let changes = steps.iter().map(|s| change(&self.providers, s)).collect();
        let draft = std::mem::take(&mut self.input);
        self.set_input(words.clone());
        self.staged = Some(crate::app::Staged {
            text: words,
            steps,
            draft,
            changes: Some(changes),
        });
        self.in_list = true;
        self.sel = 0;
        // the plan's status is the path line's; a refusal of one of its steps stays said
        if self.reply.as_ref().is_none_or(|r| r.mark != Mark::Refused) {
            self.reply = None;
        }
    }

    /// Whether a plan waits with one of its steps lit.
    fn plan_lit(&self) -> bool {
        self.staged_now() && self.in_list && matches!(self.picks().get(self.sel), Some(Item::Planned(_)))
    }

    /// The keys of a plan waiting: cancel, apply, and skip one in the third place (lines 100 and 119). None elsewhere.
    pub(crate) fn plan_keys(&self) -> Option<Vec<Part>> {
        if !self.plan_lit() {
            return None;
        }
        let mut v = vec![];
        for (words, key) in [("cancel", HintKey::Escape), ("apply", HintKey::Enter), ("skip one", HintKey::Char(' '))] {
            v.push(Part::Gap);
            v.extend(key_row::pair(words, &[key]));
        }
        Some(v.split_off(1))
    }

    /// The path line's status over spark's page (line 101): a plan waiting says how many changes and that nothing
    /// changed yet (line 119); an answer, where its facts come from (line 122). None elsewhere.
    pub(crate) fn spark_status(&self) -> Option<String> {
        if self.plan_lit() {
            let n = self.staged.as_ref().map_or(0, |s| s.steps.len());
            return Some(if n == 1 {
                spark_theme::lang::tr("1 change \u{b7} nothing done yet")
            } else {
                spark_theme::lang::trf("%s changes \u{b7} nothing done yet", &n.to_string())
            });
        }
        (self.view == View::Conversation && matches!(self.spark_said, Some(Said::Answer(..)))).then(|| spark_theme::lang::tr("from what spark says"))
    }

    /// Enter on a plan waiting: every step runs, in order; the rows it changes stay on spark's page, live (line 120).
    pub(crate) fn plan_apply(&mut self) -> bool {
        let lit_plan = self.in_list && matches!(self.picks().get(self.sel), Some(Item::Planned(_)));
        if !self.staged_now() || !(lit_plan || !self.in_list) {
            return false;
        }
        let Some(st) = self.staged.take() else { return false };
        if let Some(cs) = st.changes {
            let actions = cs.iter().filter(|c| c.is_none()).count();
            self.spark_said = Some(Said::Done(cs.into_iter().flatten().collect(), actions));
        }
        self.set_input(st.draft);
        self.sel = 0;
        self.in_list = true;
        self.queue.extend(st.steps.into_iter().map(|s| Step { typed: true, ..s }));
        self.next_step();
        true
    }

    /// Undo after a plan: each row it changed is set to what it was. An action has no way back and is not undone.
    pub fn plan_undo(&mut self) {
        let Some(Said::Done(cs, _)) = self.spark_said.take() else { return };
        self.queue.extend(cs.into_iter().map(|c| Step {
            contract: self.providers.get(c.prov).and_then(|p| p.tools.iter().find(|t| t.name == c.back.name).cloned()),
            prov: c.prov,
            line: spark_theme::lang::tr("undo"),
            call: c.back,
            who: Who::Undo,
            typed: false,
        }));
        self.in_list = false;
        self.sel = 0;
        self.next_step();
    }

    /// Spark's answer on its page: the words, then the best few things the words asked find, as a search does.
    pub(crate) fn plan_answer(&mut self, words: &str, answer: &str) {
        if !self.pixels {
            return;
        }
        let found: Vec<Item> = self
            .found(words)
            .into_iter()
            .filter(|(k, _)| matches!(k, Found::Settings | Found::Pages | Found::Do))
            .map(|(_, it)| it)
            .take(3)
            .collect();
        self.spark_said = Some(Said::Answer(answer.to_string(), found));
        self.in_list = true;
        self.sel = 0;
    }
}
