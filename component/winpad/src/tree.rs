//! sway's tree, read: the small steps the buttons and the order share.

use crate::pad::Rect;
use serde_json::Value;

pub(crate) fn num(v: &Value) -> i32 {
    v.as_i64().unwrap_or(0) as i32
}

pub(crate) fn rect_of(v: &Value) -> Rect {
    Rect::new(num(&v["x"]), num(&v["y"]), num(&v["width"]), num(&v["height"]))
}

pub(crate) fn kids(n: &Value) -> impl Iterator<Item = &Value> {
    n["nodes"]
        .as_array()
        .into_iter()
        .flatten()
        .chain(n["floating_nodes"].as_array().into_iter().flatten())
}

/// The pixels a floating window's box may pass its area by: a client's own rounding.
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
const SLACK: i32 = 2;

/// The floating container window `id` stands in, when its box (its rect and the title band above it) is wider or
/// taller than its workspace's area, the screen less the bar and the gaps: a window that asked for the size it had
/// on another screen, or that sway moved to a smaller one. None for one that fits, tiles, waits on the pad, fills
/// the screen, or is one of the desktop's own (home, a preview, the idle screen), which place themselves; and for a
/// floating container of several windows, which a split or tabs key made where the window stood.
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
pub(crate) fn misfit(tree: &Value, id: i64) -> Option<i64> {
    fn own(n: &Value) -> bool {
        ["spark-dialog", "spark-preview", "spark-idle"].contains(&n["app_id"].as_str().unwrap_or(""))
    }
    fn workspaces<'a>(n: &'a Value, out: &mut Vec<&'a Value>) {
        if n["type"] == "workspace" {
            out.push(n);
            return;
        }
        for k in n["nodes"].as_array().into_iter().flatten() {
            workspaces(k, out);
        }
    }
    let mut all = vec![];
    workspaces(tree, &mut all);
    let ws = all.into_iter().filter(|w| w["name"] != "__i3_scratch");
    let (ws, f) = ws
        .flat_map(|w| w["floating_nodes"].as_array().into_iter().flatten().map(move |f| (w, f)))
        .find(|(_, f)| f["id"].as_i64() == Some(id))?;
    let (area, r, d) = (rect_of(&ws["rect"]), rect_of(&f["rect"]), rect_of(&f["deco_rect"]));
    let fits = r.w <= area.w + SLACK && r.h + d.h <= area.h + SLACK;
    let lone = kids(f).next().is_none();
    (lone && !fits && num(&f["fullscreen_mode"]) == 0 && !own(f)).then_some(id)
}

/// Home's windows in sight (app id spark-dialog), each its box on the desktop: its rect and the title band above it.
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
pub(crate) fn homes(tree: &Value) -> Vec<Rect> {
    fn walk(n: &Value, out: &mut Vec<Rect>) {
        if n["app_id"] == "spark-dialog" && n["visible"] == true {
            let (r, d) = (rect_of(&n["rect"]), rect_of(&n["deco_rect"]));
            out.push(Rect::new(r.x, r.y - d.h, r.w, r.h + d.h));
        }
        for k in kids(n) {
            walk(k, out);
        }
    }
    let mut out = vec![];
    walk(tree, &mut out);
    out
}

/// Each screen by its name and its rectangle on the desktop.
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
pub(crate) fn screens(tree: &Value) -> Vec<(String, Rect)> {
    tree["nodes"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|o| o["type"] == "output" && o["name"] != "__i3")
        .map(|o| (o["name"].as_str().unwrap_or("").to_string(), rect_of(&o["rect"])))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn homes_in_sight_are_their_rect_and_title_band() {
        let mut t = a_tree(900, 600, "spark-dialog");
        assert_eq!(homes(&t), vec![]); // not said in sight
        t["nodes"][2]["nodes"][0]["floating_nodes"][0]["visible"] = true.into();
        assert_eq!(homes(&t), vec![Rect::new(1300, 42, 900, 628)]);
        let foot = a_tree(900, 600, "foot");
        assert_eq!(homes(&foot), vec![]);
        let names: Vec<String> = screens(&t).into_iter().map(|s| s.0).collect();
        assert_eq!(names, ["DP-3", "HDMI-A-1"]);
        assert_eq!(screens(&t)[1].1, Rect::new(1200, 0, 1920, 1080));
    }

    /// A screen of 1920 by 1080 on the right of a turned one, its workspace's area below a bar of 26 and inside the gaps,
    /// a tiled window, and a floating one of that box, `app` its app.
    fn a_tree(w: i64, h: i64, app: &str) -> Value {
        serde_json::json!({"type": "root", "nodes": [
            {"type": "output", "name": "__i3", "nodes": [{"type": "workspace", "name": "__i3_scratch", "rect": {"x": 0, "y": 0, "width": 0, "height": 0},
                "floating_nodes": [{"type": "floating_con", "id": 70, "rect": {"x": 0, "y": 0, "width": 1100, "height": 1800}, "nodes": []}]}]},
            {"type": "output", "name": "DP-3", "rect": {"x": 0, "y": 0, "width": 1200, "height": 1920}, "nodes": [{"type": "workspace", "name": "2",
                "rect": {"x": 16, "y": 42, "width": 1168, "height": 1862}, "nodes": [], "floating_nodes": []}]},
            {"type": "output", "name": "HDMI-A-1", "rect": {"x": 1200, "y": 0, "width": 1920, "height": 1080}, "nodes": [{"type": "workspace", "name": "1",
                "rect": {"x": 1216, "y": 42, "width": 1888, "height": 1022},
                "nodes": [{"type": "con", "id": 5, "app_id": "foot", "rect": {"x": 1216, "y": 70, "width": 1888, "height": 994}, "nodes": []}],
                "floating_nodes": [{"type": "floating_con", "id": 9, "app_id": app, "fullscreen_mode": 0,
                    "rect": {"x": 1300, "y": 70, "width": w, "height": h}, "deco_rect": {"x": 0, "y": 0, "width": w, "height": 28}, "nodes": []}]}]}]})
    }

    #[test]
    fn a_floating_window_taller_or_wider_than_its_area_does_not_fit() {
        // the size it had on the turned screen, 1350 tall: more than the 1022 of this one's area
        assert_eq!(misfit(&a_tree(1100, 1350, "firefox"), 9), Some(9));
        assert_eq!(misfit(&a_tree(1950, 600, "firefox"), 9), Some(9));
        // its box is its rect and its band: 994 and 28 is the area's 1022, and a pixel or two over is a client's rounding
        assert_eq!(misfit(&a_tree(1888, 994, "firefox"), 9), None);
        assert_eq!(misfit(&a_tree(1890, 996, "firefox"), 9), None);
        assert_eq!(misfit(&a_tree(800, 600, "firefox"), 9), None);
        // a tiled window, one on the pad, and the desktop's own are none of its business
        assert_eq!(misfit(&a_tree(1100, 1350, "firefox"), 5), None);
        assert_eq!(misfit(&a_tree(1100, 1350, "firefox"), 70), None);
        assert_eq!(misfit(&a_tree(1100, 1350, "spark-dialog"), 9), None);
        let mut full = a_tree(1100, 1350, "firefox");
        full["nodes"][2]["nodes"][0]["floating_nodes"][0]["fullscreen_mode"] = 1.into();
        assert_eq!(misfit(&full, 9), None);
        // a floating container of windows, a split or tabs key's on a window that floated, and the windows in it, are
        // left as they are
        let mut group = a_tree(1100, 1350, "");
        group["nodes"][2]["nodes"][0]["floating_nodes"][0]["nodes"] = serde_json::json!([{"type": "con", "id": 12, "app_id": "mpv", "nodes": []}]);
        assert_eq!((misfit(&group, 9), misfit(&group, 12)), (None, None));
    }
}
