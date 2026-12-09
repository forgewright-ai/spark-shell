//! The pad's own order (#a4-pad-arrange), pure: pinned apps first, in the order the person set, then the windows,
//! in the order the person moved them, else as they came. Pins are the person's setting (WINPAD_PINS); the order of
//! windows is the pad's and lives only while they do.

use crate::pad::Key as Arrow;

/// A cell's place in the order: a pinned app (its windows join its icon), or a window by its container id.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub enum Cell {
    App(String),
    Win(i64),
}

/// The cells in their order: `pins` (app ids, in order) first, each standing whether or not a window of it waits;
/// then each window of `wins` (id and app, oldest first) whose app is not pinned, those `moved` names in its order,
/// the rest after them as they came.
pub fn ordered(pins: &[String], wins: &[(i64, String)], moved: &[i64]) -> Vec<Cell> {
    let mut out: Vec<Cell> = pins.iter().map(|p| Cell::App(p.clone())).collect();
    let free: Vec<i64> = wins.iter().filter(|(_, app)| !pins.contains(app)).map(|(id, _)| *id).collect();
    out.extend(moved.iter().filter(|id| free.contains(id)).map(|id| Cell::Win(*id)));
    out.extend(free.iter().filter(|id| !moved.contains(id)).map(|id| Cell::Win(*id)));
    out
}

/// The windows of a pinned app, oldest first: what its icon holds.
pub fn held<'a>(app: &str, wins: &'a [(i64, String)]) -> Vec<i64> {
    wins.iter().filter(|(_, a)| a == app).map(|(id, _)| *id).collect()
}

/// How many of `cells` are pins: they stand first.
fn pinned(cells: &[Cell]) -> usize {
    cells.iter().take_while(|c| matches!(c, Cell::App(_))).count()
}

/// Where a cell let go at `to` lands: within its own part (a pin among the pins, a window among the windows), the
/// others making room. None, a drag let go outside the pad or ended with Esc, leaves the order as it was.
pub fn dropped(cells: &[Cell], from: usize, to: Option<usize>) -> Vec<Cell> {
    let Some(to) = to else { return cells.to_vec() };
    if from >= cells.len() {
        return cells.to_vec();
    }
    let pins = pinned(cells);
    let (lo, hi) = if from < pins { (0, pins.saturating_sub(1)) } else { (pins, cells.len() - 1) };
    let to = to.clamp(lo, hi);
    let mut out = cells.to_vec();
    let cell = out.remove(from);
    out.insert(to, cell);
    out
}

/// Shift with an arrow on the lit cell, in a grid of `cols` cells a row: left and right one along, up and down one
/// row; None at the edge of its own part, where it stays.
pub fn shifted(cells: &[Cell], lit: usize, arrow: Arrow, cols: usize) -> Option<usize> {
    let cols = cols.max(1);
    let pins = pinned(cells);
    let (lo, hi) = if lit < pins { (0, pins) } else { (pins, cells.len()) };
    let to = match arrow {
        Arrow::Left => lit.checked_sub(1)?,
        Arrow::Right => lit + 1,
        Arrow::Up => lit.checked_sub(cols)?,
        Arrow::Down => lit + cols,
        _ => return None,
    };
    (lo <= to && to < hi && to != lit).then_some(to)
}

/// The minimized windows in the order the person set (`moved`, window ids), the rest after them as they came.
pub fn in_order(mut wins: Vec<crate::pad::Win>, moved: &[i64]) -> Vec<crate::pad::Win> {
    wins.sort_by_key(|w| moved.iter().position(|id| *id == w.id).unwrap_or(usize::MAX)); // stable: the rest keep their order
    wins
}

/// The order of windows the cells now hold: what `ordered` takes as `moved`.
pub fn moved(cells: &[Cell]) -> Vec<i64> {
    cells
        .iter()
        .filter_map(|c| match c {
            Cell::Win(id) => Some(*id),
            Cell::App(_) => None,
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::pad::{Click, Gesture, Grab, Hit, DRAG_START};

    fn wins() -> Vec<(i64, String)> {
        vec![(11, "foot".into()), (12, "firefox".into()), (13, "foot".into()), (14, "mpv".into())]
    }

    #[test]
    fn pins_stand_first_in_their_order_with_or_without_a_window_and_the_rest_as_they_came() {
        let pins = vec!["org.gnome.Nautilus".to_string(), "firefox".to_string()];
        let cells = ordered(&pins, &wins(), &[]);
        assert_eq!(
            cells,
            [
                Cell::App("org.gnome.Nautilus".into()),
                Cell::App("firefox".into()),
                Cell::Win(11),
                Cell::Win(13),
                Cell::Win(14)
            ]
        );
        assert_eq!(held("firefox", &wins()), [12], "a pinned app's window joins its icon");
        assert!(held("org.gnome.Nautilus", &wins()).is_empty(), "a pin with no window waiting still stands");
    }

    #[test]
    fn a_move_sets_the_order_and_the_others_make_room() {
        let cells = ordered(&[], &wins(), &[]);
        let after = dropped(&cells, 3, Some(0));
        assert_eq!(after, [Cell::Win(14), Cell::Win(11), Cell::Win(12), Cell::Win(13)]);
        assert_eq!(ordered(&[], &wins(), &moved(&after)), after, "the order holds while the windows live");
        let one_gone: Vec<(i64, String)> = wins().into_iter().filter(|(id, _)| *id != 11).collect();
        assert_eq!(ordered(&[], &one_gone, &moved(&after)), [Cell::Win(14), Cell::Win(12), Cell::Win(13)]);
    }

    #[test]
    fn a_window_never_crosses_into_the_pins_nor_a_pin_out() {
        let pins = vec!["a".to_string(), "b".to_string()];
        let cells = ordered(&pins, &wins(), &[]);
        assert_eq!(
            dropped(&cells, 5, Some(0))[2],
            Cell::Win(14),
            "a window let go on a pin lands first among the windows"
        );
        assert_eq!(
            dropped(&cells, 0, Some(5))[1],
            Cell::App("a".into()),
            "a pin let go among the windows lands last of the pins"
        );
    }

    #[test]
    fn the_windows_keep_the_order_set_and_a_new_one_comes_last() {
        let win = |id: i64| crate::pad::Win {
            id,
            app: "foot".into(),
            title: String::new(),
        };
        let ids = |w: Vec<crate::pad::Win>| w.iter().map(|w| w.id).collect::<Vec<_>>();
        assert_eq!(ids(in_order(vec![win(1), win(2), win(3)], &[3, 1])), [3, 1, 2]);
        assert_eq!(ids(in_order(vec![win(1), win(2), win(3), win(4)], &[3, 1])), [3, 1, 2, 4], "a new window after");
        assert_eq!(ids(in_order(vec![win(1), win(2)], &[])), [1, 2], "no order set: as they came");
    }

    #[test]
    fn a_drag_let_go_outside_or_ended_with_esc_leaves_the_order_as_it_was() {
        let cells = ordered(&[], &wins(), &[]);
        assert_eq!(dropped(&cells, 2, None), cells);
    }

    #[test]
    fn a_short_move_on_an_icon_stays_a_click_and_a_long_one_moves_the_icon_not_the_pad() {
        let mut g = Gesture::press(Hit::Item(2), (100.0, 20.0));
        assert_eq!(g.moved((100.0 + DRAG_START - 1.0, 20.0)), None);
        assert_eq!(g.released(Hit::Item(2)), Click::Choose(2), "a short move: still a click, its window back");
        let mut g = Gesture::press(Hit::Item(2), (100.0, 20.0));
        assert_eq!(g.moved((100.0 + DRAG_START + 1.0, 20.0)), Some(Grab::Icon(2)));
        assert_eq!(g.released(Hit::Item(2)), Click::Nothing, "a drag brings no window back");
        let mut g = Gesture::press(Hit::Handle, (10.0, 10.0));
        assert_eq!(g.moved((40.0, 10.0)), Some(Grab::Move), "the pad's handle still moves the pad");
    }

    #[test]
    fn shift_with_each_arrow_moves_the_lit_cell_within_its_own_part() {
        let pins = vec!["a".to_string()];
        let cells = ordered(&pins, &wins(), &[]); // a | 11 12 13 14
        assert_eq!(shifted(&cells, 2, Arrow::Right, 5), Some(3));
        assert_eq!(shifted(&cells, 2, Arrow::Left, 5), Some(1));
        assert_eq!(shifted(&cells, 1, Arrow::Left, 5), None, "the first window does not go among the pins");
        assert_eq!(shifted(&cells, 4, Arrow::Right, 5), None, "the last stays");
        assert_eq!(shifted(&cells, 1, Arrow::Down, 2), Some(3), "down one row of two");
        assert_eq!(shifted(&cells, 3, Arrow::Up, 2), Some(1), "up one row");
        assert_eq!(shifted(&cells, 0, Arrow::Right, 5), None, "a lone pin stays among the pins");
    }
}
