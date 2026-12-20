//! Drawing with cairo and pango: opened at run time by their sonames, so the binary needs no -devel
//! package and runs on each family's own. Only the functions used are typed, each under its name in
//! cairo.h, pango-font.h, pango-layout.h and pangocairo.h. The bar's text is plain: no markup is read.

use crate::bar;
use crate::icons::{self, Ink, Seg};
use libloading::Library;
use std::ffi::{c_char, c_int, c_void, CString};

#[repr(C)]
pub struct CairoSurface {
    _opaque: [u8; 0],
}
#[repr(C)]
pub struct Cairo {
    _opaque: [u8; 0],
}
#[repr(C)]
struct FontDesc {
    _opaque: [u8; 0],
}
#[repr(C)]
struct PangoLayout {
    _opaque: [u8; 0],
}

const CAIRO_FORMAT_ARGB32: c_int = 0;
const CAIRO_OPERATOR_CLEAR: c_int = 0;
const CAIRO_OPERATOR_SOURCE: c_int = 1;
const CAIRO_OPERATOR_OVER: c_int = 2;
const CAIRO_ANTIALIAS_GRAY: c_int = 2;
const CAIRO_LINE_CAP_BUTT: c_int = 0;
const CAIRO_LINE_JOIN_MITER: c_int = 0;
/// How strong an icon's faint ink is: near the dim tone on the ground.
const FAINT: f64 = 0.4;
const PANGO_SCALE: c_int = 1024;
const PANGO_WEIGHT_BOLD: c_int = 700;
/// The pad's count beside the text, as winpad draws it: a quarter larger.
pub const BADGE: f64 = 1.25;
/// A key's small legends on the on-screen keyboard, its shifted symbol and its fn job: the text's face at 70%.
pub const LEGEND: f64 = 0.7;

/// A layout's box in pixels, as pango gives its ink and its logical extents.
#[repr(C)]
#[derive(Default)]
struct PangoRect {
    x: c_int,
    y: c_int,
    width: c_int,
    height: c_int,
}

/// The functions of libcairo.so.2, libpango-1.0.so.0, libpangocairo-1.0.so.0 and libgobject-2.0.so.0.
pub struct Lib {
    _libs: Vec<Library>,
    image_surface_create: unsafe extern "C" fn(c_int, c_int, c_int) -> *mut CairoSurface,
    image_surface_create_for_data: unsafe extern "C" fn(*mut u8, c_int, c_int, c_int, c_int) -> *mut CairoSurface,
    surface_status: unsafe extern "C" fn(*mut CairoSurface) -> c_int,
    surface_destroy: unsafe extern "C" fn(*mut CairoSurface),
    surface_flush: unsafe extern "C" fn(*mut CairoSurface),
    create: unsafe extern "C" fn(*mut CairoSurface) -> *mut Cairo,
    destroy: unsafe extern "C" fn(*mut Cairo),
    scale: unsafe extern "C" fn(*mut Cairo, f64, f64),
    save: unsafe extern "C" fn(*mut Cairo),
    restore: unsafe extern "C" fn(*mut Cairo),
    translate: unsafe extern "C" fn(*mut Cairo, f64, f64),
    set_operator: unsafe extern "C" fn(*mut Cairo, c_int),
    paint: unsafe extern "C" fn(*mut Cairo),
    set_source_rgba: unsafe extern "C" fn(*mut Cairo, f64, f64, f64, f64),
    rectangle: unsafe extern "C" fn(*mut Cairo, f64, f64, f64, f64),
    fill: unsafe extern "C" fn(*mut Cairo),
    arc: unsafe extern "C" fn(*mut Cairo, f64, f64, f64, f64, f64),
    clip: unsafe extern "C" fn(*mut Cairo),
    move_to: unsafe extern "C" fn(*mut Cairo, f64, f64),
    line_to: unsafe extern "C" fn(*mut Cairo, f64, f64),
    curve_to: unsafe extern "C" fn(*mut Cairo, f64, f64, f64, f64, f64, f64),
    close_path: unsafe extern "C" fn(*mut Cairo),
    new_path: unsafe extern "C" fn(*mut Cairo),
    stroke: unsafe extern "C" fn(*mut Cairo),
    set_line_width: unsafe extern "C" fn(*mut Cairo, f64),
    set_line_cap: unsafe extern "C" fn(*mut Cairo, c_int),
    set_line_join: unsafe extern "C" fn(*mut Cairo, c_int),
    set_miter_limit: unsafe extern "C" fn(*mut Cairo, f64),
    push_group: unsafe extern "C" fn(*mut Cairo),
    pop_group_to_source: unsafe extern "C" fn(*mut Cairo),
    font_options_create: unsafe extern "C" fn() -> *mut c_void,
    font_options_set_antialias: unsafe extern "C" fn(*mut c_void, c_int),
    font_options_destroy: unsafe extern "C" fn(*mut c_void),
    font_description_from_string: unsafe extern "C" fn(*const c_char) -> *mut FontDesc,
    font_description_free: unsafe extern "C" fn(*mut FontDesc),
    font_description_get_size: unsafe extern "C" fn(*mut FontDesc) -> c_int,
    font_description_get_size_is_absolute: unsafe extern "C" fn(*mut FontDesc) -> c_int,
    font_description_set_weight: unsafe extern "C" fn(*mut FontDesc, c_int),
    font_description_set_absolute_size: unsafe extern "C" fn(*mut FontDesc, f64),
    layout_set_font_description: unsafe extern "C" fn(*mut PangoLayout, *mut FontDesc),
    layout_set_text: unsafe extern "C" fn(*mut PangoLayout, *const c_char, c_int),
    layout_get_size: unsafe extern "C" fn(*mut PangoLayout, *mut c_int, *mut c_int),
    layout_get_pixel_extents: unsafe extern "C" fn(*mut PangoLayout, *mut PangoRect, *mut PangoRect),
    layout_get_context: unsafe extern "C" fn(*mut PangoLayout) -> *mut c_void,
    layout_context_changed: unsafe extern "C" fn(*mut PangoLayout),
    cairo_create_layout: unsafe extern "C" fn(*mut Cairo) -> *mut PangoLayout,
    cairo_show_layout: unsafe extern "C" fn(*mut Cairo, *mut PangoLayout),
    cairo_context_set_font_options: unsafe extern "C" fn(*mut c_void, *const c_void),
    object_unref: unsafe extern "C" fn(*mut c_void),
}

fn open(soname: &str, what: &str) -> Result<Library, String> {
    unsafe { Library::new(soname) }.map_err(|_| format!("{soname} is missing ({what})"))
}

/// A function of an open library, by its name.
fn get<T: Copy>(lib: &Library, soname: &str, name: &str) -> Result<T, String> {
    unsafe { lib.get::<T>(name.as_bytes()) }
        .map(|s| *s)
        .map_err(|_| format!("{soname} has no {name}"))
}

macro_rules! sym {
    ($lib:expr, $soname:expr, $name:literal) => {
        get(&$lib, $soname, $name)?
    };
}

impl Lib {
    /// Opens the four; the error names the first one missing.
    pub fn open() -> Result<Lib, String> {
        let cairo = open("libcairo.so.2", "cairo, which draws the bar")?;
        let pango = open("libpango-1.0.so.0", "pango, which sets the bar's text")?;
        let pc = open("libpangocairo-1.0.so.0", "pango's cairo half")?;
        let gobject = open("libgobject-2.0.so.0", "GLib's objects")?;
        let (c, p, q, g) = ("libcairo.so.2", "libpango-1.0.so.0", "libpangocairo-1.0.so.0", "libgobject-2.0.so.0");
        let lib = Lib {
            image_surface_create: sym!(cairo, c, "cairo_image_surface_create"),
            image_surface_create_for_data: sym!(cairo, c, "cairo_image_surface_create_for_data"),
            surface_status: sym!(cairo, c, "cairo_surface_status"),
            surface_destroy: sym!(cairo, c, "cairo_surface_destroy"),
            surface_flush: sym!(cairo, c, "cairo_surface_flush"),
            create: sym!(cairo, c, "cairo_create"),
            destroy: sym!(cairo, c, "cairo_destroy"),
            scale: sym!(cairo, c, "cairo_scale"),
            save: sym!(cairo, c, "cairo_save"),
            restore: sym!(cairo, c, "cairo_restore"),
            translate: sym!(cairo, c, "cairo_translate"),
            set_operator: sym!(cairo, c, "cairo_set_operator"),
            paint: sym!(cairo, c, "cairo_paint"),
            set_source_rgba: sym!(cairo, c, "cairo_set_source_rgba"),
            rectangle: sym!(cairo, c, "cairo_rectangle"),
            fill: sym!(cairo, c, "cairo_fill"),
            arc: sym!(cairo, c, "cairo_arc"),
            clip: sym!(cairo, c, "cairo_clip"),
            move_to: sym!(cairo, c, "cairo_move_to"),
            line_to: sym!(cairo, c, "cairo_line_to"),
            curve_to: sym!(cairo, c, "cairo_curve_to"),
            close_path: sym!(cairo, c, "cairo_close_path"),
            new_path: sym!(cairo, c, "cairo_new_path"),
            stroke: sym!(cairo, c, "cairo_stroke"),
            set_line_width: sym!(cairo, c, "cairo_set_line_width"),
            set_line_cap: sym!(cairo, c, "cairo_set_line_cap"),
            set_line_join: sym!(cairo, c, "cairo_set_line_join"),
            set_miter_limit: sym!(cairo, c, "cairo_set_miter_limit"),
            push_group: sym!(cairo, c, "cairo_push_group"),
            pop_group_to_source: sym!(cairo, c, "cairo_pop_group_to_source"),
            font_options_create: sym!(cairo, c, "cairo_font_options_create"),
            font_options_set_antialias: sym!(cairo, c, "cairo_font_options_set_antialias"),
            font_options_destroy: sym!(cairo, c, "cairo_font_options_destroy"),
            font_description_from_string: sym!(pango, p, "pango_font_description_from_string"),
            font_description_free: sym!(pango, p, "pango_font_description_free"),
            font_description_get_size: sym!(pango, p, "pango_font_description_get_size"),
            font_description_get_size_is_absolute: sym!(pango, p, "pango_font_description_get_size_is_absolute"),
            font_description_set_weight: sym!(pango, p, "pango_font_description_set_weight"),
            font_description_set_absolute_size: sym!(pango, p, "pango_font_description_set_absolute_size"),
            layout_set_font_description: sym!(pango, p, "pango_layout_set_font_description"),
            layout_set_text: sym!(pango, p, "pango_layout_set_text"),
            layout_get_size: sym!(pango, p, "pango_layout_get_size"),
            layout_get_pixel_extents: sym!(pango, p, "pango_layout_get_pixel_extents"),
            layout_get_context: sym!(pango, p, "pango_layout_get_context"),
            layout_context_changed: sym!(pango, p, "pango_layout_context_changed"),
            cairo_create_layout: sym!(pc, q, "pango_cairo_create_layout"),
            cairo_show_layout: sym!(pc, q, "pango_cairo_show_layout"),
            cairo_context_set_font_options: sym!(pc, q, "pango_cairo_context_set_font_options"),
            object_unref: sym!(gobject, g, "g_object_unref"),
            _libs: vec![],
        };
        Ok(Lib {
            _libs: vec![cairo, pango, pc, gobject],
            ..lib
        })
    }

    /// A layout on `cr` in the bar's font, or its bold, with a plain text on it. Its edges are gray
    /// whatever the system asks of its fonts: the ground may be seen through, and the screen's subpixel
    /// order is not known here. The caller unrefs it.
    unsafe fn layout(&self, cr: *mut Cairo, font: &Font, s: &str, bold: bool) -> *mut PangoLayout {
        self.layout_in(cr, if bold { font.bold } else { font.desc }, s)
    }

    /// A layout as `layout` makes one, in any of the font's descriptions.
    unsafe fn layout_in(&self, cr: *mut Cairo, desc: *mut FontDesc, s: &str) -> *mut PangoLayout {
        let t = CString::new(s.replace('\0', "")).unwrap_or_default();
        let l = (self.cairo_create_layout)(cr);
        let gray = (self.font_options_create)();
        (self.font_options_set_antialias)(gray, CAIRO_ANTIALIAS_GRAY);
        (self.cairo_context_set_font_options)((self.layout_get_context)(l), gray);
        (self.font_options_destroy)(gray);
        (self.layout_context_changed)(l);
        (self.layout_set_font_description)(l, desc);
        (self.layout_set_text)(l, t.as_ptr(), -1);
        l
    }

    /// A layout's width and height in logical pixels, to the part of a pixel pango has them.
    unsafe fn size(&self, l: *mut PangoLayout) -> (f64, f64) {
        let (mut w, mut h) = (0, 0);
        (self.layout_get_size)(l, &mut w, &mut h);
        (w as f64 / PANGO_SCALE as f64, h as f64 / PANGO_SCALE as f64)
    }
}

/// An RGB color, 0 to 1 a channel.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Rgb(pub f64, pub f64, pub f64);

impl Rgb {
    /// rrggbb (or #rrggbb); None for anything else.
    pub fn hex(s: &str) -> Option<Rgb> {
        bar::hex(s).map(Rgb::of)
    }

    /// A color of the look.
    pub fn of([r, g, b]: bar::Color) -> Rgb {
        Rgb(r as f64 / 255.0, g as f64 / 255.0, b as f64 / 255.0)
    }

    /// This color a part of the way to another, 0 to 1, a channel at a time.
    pub fn toward(self, to: Rgb, part: f64) -> Rgb {
        let mix = |a: f64, b: f64| a + (b - a) * part.clamp(0.0, 1.0);
        Rgb(mix(self.0, to.0), mix(self.1, to.1), mix(self.2, to.2))
    }
}

/// The bar's font, as spark-shell names it (BAR_FONT), and its bold: the time's and the plate's.
pub struct Font {
    desc: *mut FontDesc,
    bold: *mut FontDesc,
    /// The pad's count's: the text's face a quarter larger.
    badge: *mut FontDesc,
    /// A key's small legends: the text's face at `LEGEND`.
    legend: *mut FontDesc,
    /// The text's size in pixels.
    pub px: f64,
}

impl Font {
    pub fn new(lib: &Lib, spec: &str) -> Font {
        let spec = CString::new(spec.replace('\0', "")).unwrap_or_default();
        unsafe {
            let desc = (lib.font_description_from_string)(spec.as_ptr());
            let size = (lib.font_description_get_size)(desc) as f64 / PANGO_SCALE as f64;
            let px = if size <= 0.0 {
                16.0
            } else if (lib.font_description_get_size_is_absolute)(desc) != 0 {
                size
            } else {
                size * 96.0 / 72.0
            };
            let bold = (lib.font_description_from_string)(spec.as_ptr());
            (lib.font_description_set_weight)(bold, PANGO_WEIGHT_BOLD);
            let badge = (lib.font_description_from_string)(spec.as_ptr());
            (lib.font_description_set_absolute_size)(badge, (px * BADGE).round() * PANGO_SCALE as f64);
            let legend = (lib.font_description_from_string)(spec.as_ptr());
            (lib.font_description_set_absolute_size)(legend, (px * LEGEND).round() * PANGO_SCALE as f64);
            Font { desc, bold, badge, legend, px }
        }
    }

    pub fn free(&self, lib: &Lib) {
        unsafe {
            (lib.font_description_free)(self.desc);
            (lib.font_description_free)(self.bold);
            (lib.font_description_free)(self.badge);
            (lib.font_description_free)(self.legend);
        }
    }
}

/// The widths of texts in the bar's font, measured on a surface of its own that is never shown.
pub struct Ruler {
    surface: *mut CairoSurface,
    cr: *mut Cairo,
}

impl Ruler {
    pub fn new(lib: &Lib) -> Ruler {
        unsafe {
            let surface = (lib.image_surface_create)(CAIRO_FORMAT_ARGB32, 8, 8);
            Ruler {
                surface,
                cr: (lib.create)(surface),
            }
        }
    }

    /// The width a plain text takes in logical pixels.
    pub fn width(&self, lib: &Lib, font: &Font, s: &str) -> f64 {
        unsafe {
            let l = lib.layout(self.cr, font, s, false);
            let (tw, _) = lib.size(l);
            (lib.object_unref)(l as *mut c_void);
            tw
        }
    }

    pub fn free(&self, lib: &Lib) {
        unsafe {
            (lib.destroy)(self.cr);
            (lib.surface_destroy)(self.surface);
        }
    }
}

/// A canvas in shared memory (ARGB, as wl_shm's Argb8888), drawn in logical pixels at a scale.
pub struct Canvas<'a> {
    lib: &'a Lib,
    font: &'a Font,
    surface: *mut CairoSurface,
    cr: *mut Cairo,
    scale: f64,
}

impl<'a> Canvas<'a> {
    /// `data` is `w` by `h` device pixels, `stride` bytes a row; drawing is in logical pixels at `scale`.
    pub fn new(lib: &'a Lib, font: &'a Font, data: &'a mut [u8], w: i32, h: i32, stride: i32, scale: f64) -> Option<Canvas<'a>> {
        if data.len() < (stride * h) as usize {
            return None;
        }
        unsafe {
            let surface = (lib.image_surface_create_for_data)(data.as_mut_ptr(), CAIRO_FORMAT_ARGB32, w, h, stride);
            if surface.is_null() || (lib.surface_status)(surface) != 0 {
                return None;
            }
            let cr = (lib.create)(surface);
            (lib.scale)(cr, scale, scale);
            // nothing under the bar: the canvas starts clear
            (lib.set_operator)(cr, CAIRO_OPERATOR_SOURCE);
            (lib.set_source_rgba)(cr, 0.0, 0.0, 0.0, 0.0);
            (lib.paint)(cr);
            (lib.set_operator)(cr, CAIRO_OPERATOR_OVER);
            Some(Canvas { lib, font, surface, cr, scale })
        }
    }

    pub fn fill(&self, x: f64, y: f64, w: f64, h: f64, c: Rgb, alpha: f64) {
        unsafe {
            (self.lib.set_source_rgba)(self.cr, c.0, c.1, c.2, alpha);
            (self.lib.rectangle)(self.cr, x, y, w, h);
            (self.lib.fill)(self.cr);
        }
    }

    /// A logical place on the nearest device pixel: text set there is as sharp as the scale lets it be.
    fn snap(&self, v: f64) -> f64 {
        (v * self.scale).round() / self.scale
    }

    /// A glyph, or a few, in the middle of a box `w` wide and `h` tall at x, y, plain or bold. `fit`: drawn
    /// as wide as the box and cut at it, so the family's pair joins from cell to cell whatever the font's
    /// own advance is at this scale, and a run of it ends where its last cell does. `shift`: moved down by
    /// that part of the box's height (up when negative) and cut at the box: a digit on its way.
    #[allow(clippy::too_many_arguments)]
    pub fn glyph(&self, x: f64, y: f64, w: f64, h: f64, s: &str, c: Rgb, bold: bool, fit: bool, shift: f64) {
        unsafe {
            let l = self.lib.layout(self.cr, self.font, s, bold);
            let (tw, th) = self.lib.size(l);
            let ty = self.snap(y + (h - th) / 2.0) + shift * h;
            (self.lib.save)(self.cr);
            if fit || shift != 0.0 {
                (self.lib.rectangle)(self.cr, x, y, w, h);
                (self.lib.clip)(self.cr);
            }
            (self.lib.set_source_rgba)(self.cr, c.0, c.1, c.2, 1.0);
            if fit && tw > 0.0 && (tw - w).abs() > 0.01 {
                (self.lib.translate)(self.cr, x, ty);
                (self.lib.scale)(self.cr, w / tw, 1.0);
                (self.lib.move_to)(self.cr, 0.0, 0.0);
            } else {
                (self.lib.move_to)(self.cr, self.snap(x + (w - tw) / 2.0), ty);
            }
            (self.lib.cairo_show_layout)(self.cr, l);
            (self.lib.restore)(self.cr);
            (self.lib.object_unref)(l as *mut c_void);
        }
    }

    /// A line of plain text at the left of a box `w` wide and `h` tall at x, y, in the middle of its height and
    /// cut at the box, as solid as `alpha`: a notification's line.
    #[allow(clippy::too_many_arguments)]
    pub fn text(&self, x: f64, y: f64, w: f64, h: f64, s: &str, c: Rgb, bold: bool, alpha: f64) {
        unsafe {
            let l = self.lib.layout(self.cr, self.font, s, bold);
            let (_, th) = self.lib.size(l);
            (self.lib.save)(self.cr);
            (self.lib.rectangle)(self.cr, x, y, w, h);
            (self.lib.clip)(self.cr);
            (self.lib.set_source_rgba)(self.cr, c.0, c.1, c.2, alpha);
            (self.lib.move_to)(self.cr, self.snap(x), self.snap(y + (h - th) / 2.0));
            (self.lib.cairo_show_layout)(self.cr, l);
            (self.lib.restore)(self.cr);
            (self.lib.object_unref)(l as *mut c_void);
        }
    }

    /// A key's small legend at the left or the right of a box `w` wide and `h` tall at x, y, in the middle of
    /// its height: the on-screen keyboard's shifted symbol and fn job.
    #[allow(clippy::too_many_arguments)]
    pub fn legend(&self, x: f64, y: f64, w: f64, h: f64, s: &str, c: Rgb, right: bool) {
        unsafe {
            let l = self.lib.layout_in(self.cr, self.font.legend, s);
            let (tw, th) = self.lib.size(l);
            (self.lib.save)(self.cr);
            (self.lib.set_source_rgba)(self.cr, c.0, c.1, c.2, 1.0);
            let lx = if right { x + w - tw } else { x };
            (self.lib.move_to)(self.cr, self.snap(lx), self.snap(y + (h - th) / 2.0));
            (self.lib.cairo_show_layout)(self.cr, l);
            (self.lib.restore)(self.cr);
            (self.lib.object_unref)(l as *mut c_void);
        }
    }

    /// An icon's drawing in a square of `side` at x, y, in one color. It is drawn apart and then laid on
    /// the bar, so a shape with no ink cuts a hole in the icon and the ground or the chip shows through.
    pub fn icon(&self, shapes: &[icons::Shape], x: f64, y: f64, side: f64, c: Rgb) {
        let cr = self.cr;
        unsafe {
            (self.lib.push_group)(cr);
            (self.lib.translate)(cr, x, y);
            (self.lib.scale)(cr, side / icons::BOX, side / icons::BOX);
            (self.lib.set_line_cap)(cr, CAIRO_LINE_CAP_BUTT);
            (self.lib.set_line_join)(cr, CAIRO_LINE_JOIN_MITER);
            (self.lib.set_miter_limit)(cr, icons::MITER);
            for shape in shapes {
                (self.lib.new_path)(cr);
                for seg in shape.path {
                    match *seg {
                        Seg::M(x, y) => (self.lib.move_to)(cr, x, y),
                        Seg::L(x, y) => (self.lib.line_to)(cr, x, y),
                        Seg::C(x1, y1, x2, y2, x, y) => (self.lib.curve_to)(cr, x1, y1, x2, y2, x, y),
                        Seg::Z => (self.lib.close_path)(cr),
                    }
                }
                let (operator, alpha) = match shape.ink {
                    Ink::On => (CAIRO_OPERATOR_OVER, 1.0),
                    Ink::Faint => (CAIRO_OPERATOR_OVER, FAINT),
                    Ink::Off => (CAIRO_OPERATOR_CLEAR, 1.0),
                };
                (self.lib.set_operator)(cr, operator);
                (self.lib.set_source_rgba)(cr, c.0, c.1, c.2, alpha);
                if shape.stroke > 0.0 {
                    (self.lib.set_line_width)(cr, shape.stroke);
                    (self.lib.stroke)(cr);
                } else {
                    (self.lib.fill)(cr);
                }
            }
            (self.lib.pop_group_to_source)(cr);
            (self.lib.paint)(cr);
        }
    }

    /// Home's menu in a square of `side` at x, y: the icon set's three bars with every edge on a whole device
    /// pixel, so no bar is blurred at a size or a scale where the set's own 16 box does not land on one.
    pub fn menu(&self, x: f64, y: f64, side: f64, c: Rgb) {
        let px = |v: f64| (v * self.scale).round();
        let (x0, y0, whole) = (px(x), px(y), px(side) as i32);
        let Some((inset, thick, tops)) = crate::bar::menu_bars(whole) else {
            if let Some(shapes) = icons::shapes("menu") {
                self.icon(shapes, x, y, side, c);
            }
            return;
        };
        for top in tops {
            let at = |v: i32| v as f64 / self.scale;
            self.fill(
                (x0 + inset as f64) / self.scale,
                (y0 + top as f64) / self.scale,
                at(whole - 2 * inset),
                at(thick),
                c,
                1.0,
            );
        }
    }

    /// The pad's count of one over the top right of a box `w` wide at x, y, as winpad marks a group: a filled
    /// circled 1 in `c` at the badge's size, centered 2 px in from the box's right and 2 px below its top, and
    /// kept a pixel inside the bar. The digit is cut out of its disc, so a disc of the ground lies under it and
    /// nothing behind shows through.
    pub fn badge(&self, x: f64, y: f64, w: f64, ground: Rgb, c: Rgb) {
        unsafe {
            let l = self.lib.layout_in(self.cr, self.font.badge, "\u{2776}");
            let (mut ink, mut logical) = (PangoRect::default(), PangoRect::default());
            (self.lib.layout_get_pixel_extents)(l, &mut ink, &mut logical);
            let r = ink.width.max(ink.height) as f64 / 2.0;
            let (cx, cy) = (x + w - 2.0, (y + 2.0).max(r + 1.0));
            (self.lib.set_source_rgba)(self.cr, ground.0, ground.1, ground.2, 1.0);
            (self.lib.arc)(self.cr, cx, cy, r, 0.0, std::f64::consts::TAU);
            (self.lib.fill)(self.cr);
            (self.lib.set_source_rgba)(self.cr, c.0, c.1, c.2, 1.0);
            let tx = cx - ink.x as f64 - ink.width as f64 / 2.0;
            let ty = cy - ink.y as f64 - ink.height as f64 / 2.0;
            (self.lib.move_to)(self.cr, tx.round(), ty.round());
            (self.lib.cairo_show_layout)(self.cr, l);
            (self.lib.object_unref)(l as *mut c_void);
        }
    }
}

impl Drop for Canvas<'_> {
    fn drop(&mut self) {
        unsafe {
            (self.lib.surface_flush)(self.surface);
            (self.lib.destroy)(self.cr);
            (self.lib.surface_destroy)(self.surface);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn colors() {
        assert_eq!(Rgb::hex("ff0080"), Some(Rgb(1.0, 0.0, 128.0 / 255.0)));
        assert_eq!(Rgb::hex("#000000"), Some(Rgb(0.0, 0.0, 0.0)));
        assert_eq!(Rgb::hex("fff"), None);
        assert_eq!(Rgb::hex("gg0000"), None);
        // a part of the way from one to another
        let (dim, text) = (Rgb(0.25, 0.5, 1.0), Rgb(0.75, 0.0, 1.0));
        assert_eq!(dim.toward(text, 0.5), Rgb(0.5, 0.25, 1.0));
        assert_eq!((dim.toward(text, 0.0), dim.toward(text, 1.0), dim.toward(text, 7.0)), (dim, text, text));
    }
}
