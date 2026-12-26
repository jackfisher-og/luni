from __future__ import annotations

from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from image_utils import (
    ImageDocument,
    crop_image,
    format_bytes,
    pil_to_texture,
    save_image,
)
from views.base import ToolViewBase, make_image_picture


ASPECT_PRESETS: tuple[tuple[str, float | None], ...] = (
    ("Free", None),
    ("1:1", 1.0),
    ("4:3", 4.0 / 3.0),
    ("3:2", 3.0 / 2.0),
    ("16:9", 16.0 / 9.0),
    ("9:16", 9.0 / 16.0),
)

MIN_CROP_PX = 8.0


class CropCanvas(Gtk.Overlay):
    """Interactive image canvas with draggable crop rectangle, handles, and thirds grid."""

    def __init__(self, on_crop_changed: Callable[[int, int, int, int], None]):
        super().__init__()
        self.set_hexpand(True)
        self.set_vexpand(True)

        self._on_crop_changed = on_crop_changed
        self._src_w = 0
        self._src_h = 0
        self._crop_x = 0.0
        self._crop_y = 0.0
        self._crop_w = 0.0
        self._crop_h = 0.0
        self._aspect_ratio: float | None = None

        self._drag_mode: str | None = None
        self._drag_start_x = 0.0
        self._drag_start_y = 0.0
        self._drag_orig_crop = (0.0, 0.0, 0.0, 0.0)
        self._drag_anchor_img = (0.0, 0.0)

        self._picture = make_image_picture()
        self._picture.set_halign(Gtk.Align.FILL)
        self._picture.set_valign(Gtk.Align.FILL)
        self.set_child(self._picture)

        self._drawing = Gtk.DrawingArea()
        self._drawing.set_hexpand(True)
        self._drawing.set_vexpand(True)
        self._drawing.set_halign(Gtk.Align.FILL)
        self._drawing.set_valign(Gtk.Align.FILL)
        self._drawing.set_draw_func(self._on_draw)
        self.add_overlay(self._drawing)

        drag = Gtk.GestureDrag.new()
        drag.set_button(1)
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self._drawing.add_controller(drag)

        motion = Gtk.EventControllerMotion.new()
        motion.connect("motion", self._on_motion)
        self._drawing.add_controller(motion)

    def set_image(self, doc: ImageDocument | None) -> None:
        if doc is None:
            self._src_w = 0
            self._src_h = 0
            self._picture.set_paintable(None)
            self._drawing.queue_draw()
            return

        self._src_w = doc.width
        self._src_h = doc.height
        self._picture.set_paintable(pil_to_texture(doc.image, max_dimension=1600))
        self.reset_crop(notify=True)

    def set_aspect_ratio(self, ratio: float | None) -> None:
        self._aspect_ratio = ratio
        if self._src_w <= 0 or self._src_h <= 0:
            return
        if ratio is not None:
            self._fit_crop_to_aspect(ratio)
            self._emit_change()
            self._drawing.queue_draw()

    def reset_crop(self, *, notify: bool = True) -> None:
        if self._src_w <= 0 or self._src_h <= 0:
            return
        self._crop_x = 0.0
        self._crop_y = 0.0
        self._crop_w = float(self._src_w)
        self._crop_h = float(self._src_h)
        if self._aspect_ratio is not None:
            self._fit_crop_to_aspect(self._aspect_ratio)
        if notify:
            self._emit_change()
        self._drawing.queue_draw()

    def set_crop_rect(self, x: int, y: int, w: int, h: int, *, notify: bool = False) -> None:
        if self._src_w <= 0 or self._src_h <= 0:
            return
        cw = max(1.0, min(float(w), float(self._src_w)))
        ch = max(1.0, min(float(h), float(self._src_h)))
        cx = max(0.0, min(float(x), float(self._src_w) - cw))
        cy = max(0.0, min(float(y), float(self._src_h) - ch))
        self._crop_x, self._crop_y, self._crop_w, self._crop_h = cx, cy, cw, ch
        if notify:
            self._emit_change()
        self._drawing.queue_draw()

    def get_crop_rect(self) -> tuple[int, int, int, int]:
        if self._src_w <= 0 or self._src_h <= 0:
            return (0, 0, 0, 0)
        x = max(0, min(int(round(self._crop_x)), self._src_w - 1))
        y = max(0, min(int(round(self._crop_y)), self._src_h - 1))
        w = max(1, min(int(round(self._crop_w)), self._src_w - x))
        h = max(1, min(int(round(self._crop_h)), self._src_h - y))
        return (x, y, w, h)

    def _fit_crop_to_aspect(self, ratio: float) -> None:
        cx = self._crop_x + self._crop_w / 2.0
        cy = self._crop_y + self._crop_h / 2.0

        new_w = self._crop_w
        new_h = new_w / ratio
        if new_h > self._crop_h:
            new_h = self._crop_h
            new_w = new_h * ratio

        if new_w > self._src_w:
            new_w = float(self._src_w)
            new_h = new_w / ratio
        if new_h > self._src_h:
            new_h = float(self._src_h)
            new_w = new_h * ratio

        new_w = max(1.0, min(new_w, float(self._src_w)))
        new_h = max(1.0, min(new_h, float(self._src_h)))
        x = max(0.0, min(cx - new_w / 2.0, float(self._src_w) - new_w))
        y = max(0.0, min(cy - new_h / 2.0, float(self._src_h) - new_h))
        self._crop_x, self._crop_y, self._crop_w, self._crop_h = x, y, new_w, new_h

    def _emit_change(self) -> None:
        self._on_crop_changed(*self.get_crop_rect())

    def _image_display_rect(self, alloc_w: float, alloc_h: float) -> tuple[float, float, float, float, float]:
        if self._src_w <= 0 or self._src_h <= 0 or alloc_w <= 0 or alloc_h <= 0:
            return (0.0, 0.0, 0.0, 0.0, 1.0)
        scale = min(alloc_w / self._src_w, alloc_h / self._src_h)
        dw = self._src_w * scale
        dh = self._src_h * scale
        ox = (alloc_w - dw) / 2.0
        oy = (alloc_h - dh) / 2.0
        return (ox, oy, dw, dh, scale)

    def _crop_widget_rect(self, alloc_w: float, alloc_h: float) -> tuple[float, float, float, float]:
        ox, oy, _dw, _dh, scale = self._image_display_rect(alloc_w, alloc_h)
        return (
            ox + self._crop_x * scale,
            oy + self._crop_y * scale,
            self._crop_w * scale,
            self._crop_h * scale,
        )

    def _hit_test(self, wx: float, wy: float) -> str:
        alloc_w = self._drawing.get_width()
        alloc_h = self._drawing.get_height()
        cx, cy, cw, ch = self._crop_widget_rect(alloc_w, alloc_h)
        right = cx + cw
        bottom = cy + ch
        corner_r = 12.0
        edge_r = 8.0

        corners = (
            ("nw", cx, cy),
            ("ne", right, cy),
            ("sw", cx, bottom),
            ("se", right, bottom),
        )
        for name, px, py in corners:
            if abs(wx - px) <= corner_r and abs(wy - py) <= corner_r:
                return name

        if cx <= wx <= right:
            if abs(wy - cy) <= edge_r:
                return "n"
            if abs(wy - bottom) <= edge_r:
                return "s"
        if cy <= wy <= bottom:
            if abs(wx - cx) <= edge_r:
                return "w"
            if abs(wx - right) <= edge_r:
                return "e"

        if cx <= wx <= right and cy <= wy <= bottom:
            return "move"
        return "new"

    def _cursor_for_mode(self, mode: str) -> str:
        return {
            "nw": "nwse-resize",
            "se": "nwse-resize",
            "ne": "nesw-resize",
            "sw": "nesw-resize",
            "n": "ns-resize",
            "s": "ns-resize",
            "w": "ew-resize",
            "e": "ew-resize",
            "move": "move",
        }.get(mode, "crosshair")

    def _on_motion(self, _ctrl, x: float, y: float) -> None:
        if self._src_w <= 0 or self._drag_mode is not None:
            return
        mode = self._hit_test(x, y)
        self._drawing.set_cursor_from_name(self._cursor_for_mode(mode))

    def _on_drag_begin(self, _gesture, start_x: float, start_y: float) -> None:
        if self._src_w <= 0 or self._src_h <= 0:
            return
        self._drag_mode = self._hit_test(start_x, start_y)
        self._drag_start_x = start_x
        self._drag_start_y = start_y
        self._drag_orig_crop = (self._crop_x, self._crop_y, self._crop_w, self._crop_h)

        ox, oy, _dw, _dh, scale = self._image_display_rect(
            self._drawing.get_width(), self._drawing.get_height()
        )
        ix = max(0.0, min((start_x - ox) / scale, float(self._src_w)))
        iy = max(0.0, min((start_y - oy) / scale, float(self._src_h)))
        self._drag_anchor_img = (ix, iy)

    def _on_drag_update(self, _gesture, offset_x: float, offset_y: float) -> None:
        if self._drag_mode is None or self._src_w <= 0 or self._src_h <= 0:
            return

        alloc_w = self._drawing.get_width()
        alloc_h = self._drawing.get_height()
        ox, oy, _dw, _dh, scale = self._image_display_rect(alloc_w, alloc_h)
        if scale <= 0:
            return

        dx = offset_x / scale
        dy = offset_y / scale
        orig_x, orig_y, orig_w, orig_h = self._drag_orig_crop
        mode = self._drag_mode
        min_sz = min(MIN_CROP_PX, float(self._src_w), float(self._src_h))

        if mode == "move":
            nx = max(0.0, min(orig_x + dx, float(self._src_w) - orig_w))
            ny = max(0.0, min(orig_y + dy, float(self._src_h) - orig_h))
            self._crop_x, self._crop_y = nx, ny
        elif mode == "new":
            ax, ay = self._drag_anchor_img
            cur_x = max(0.0, min((self._drag_start_x + offset_x - ox) / scale, float(self._src_w)))
            cur_y = max(0.0, min((self._drag_start_y + offset_y - oy) / scale, float(self._src_h)))
            rx = cur_x - ax
            ry = cur_y - ay
            sx = 1.0 if rx >= 0 else -1.0
            sy = 1.0 if ry >= 0 else -1.0
            w = max(min_sz, abs(rx))
            h = max(min_sz, abs(ry))

            if self._aspect_ratio is not None:
                if w / self._aspect_ratio <= h:
                    h = w / self._aspect_ratio
                else:
                    w = h * self._aspect_ratio

            max_w = (float(self._src_w) - ax) if sx > 0 else ax
            max_h = (float(self._src_h) - ay) if sy > 0 else ay
            if self._aspect_ratio is not None:
                if w > max_w:
                    w = max(min_sz, max_w)
                    h = w / self._aspect_ratio
                if h > max_h:
                    h = max(min_sz, max_h)
                    w = h * self._aspect_ratio
            else:
                w = min(w, max(min_sz, max_w))
                h = min(h, max(min_sz, max_h))

            x = ax if sx > 0 else max(0.0, ax - w)
            y = ay if sy > 0 else max(0.0, ay - h)
            x = max(0.0, min(x, float(self._src_w) - w))
            y = max(0.0, min(y, float(self._src_h) - h))
            self._crop_x, self._crop_y, self._crop_w, self._crop_h = x, y, w, h
        else:
            left = orig_x
            top = orig_y
            right = orig_x + orig_w
            bottom = orig_y + orig_h

            if "w" in mode:
                left = max(0.0, min(orig_x + dx, right - min_sz))
            if "e" in mode:
                right = min(float(self._src_w), max(orig_x + orig_w + dx, left + min_sz))
            if "n" in mode:
                top = max(0.0, min(orig_y + dy, bottom - min_sz))
            if "s" in mode:
                bottom = min(float(self._src_h), max(orig_y + orig_h + dy, top + min_sz))

            w = right - left
            h = bottom - top

            if self._aspect_ratio is not None:
                ratio = self._aspect_ratio
                if mode in ("n", "s"):
                    w = h * ratio
                    cx = orig_x + orig_w / 2.0
                    left = max(0.0, min(cx - w / 2.0, float(self._src_w) - w))
                    if w > self._src_w:
                        w = float(self._src_w)
                        h = w / ratio
                        left = 0.0
                        top = (bottom - h) if mode == "n" else top
                elif mode in ("w", "e"):
                    h = w / ratio
                    cy = orig_y + orig_h / 2.0
                    top = max(0.0, min(cy - h / 2.0, float(self._src_h) - h))
                    if h > self._src_h:
                        h = float(self._src_h)
                        w = h * ratio
                        top = 0.0
                        left = (right - w) if mode == "w" else left
                else:
                    # Corner drag: preserve opposite corner anchor
                    anchor_x = right if "w" in mode else left
                    anchor_y = bottom if "n" in mode else top
                    if w / ratio > h:
                        w = h * ratio
                    else:
                        h = w / ratio

                    max_w = anchor_x if "w" in mode else (float(self._src_w) - anchor_x)
                    max_h = anchor_y if "n" in mode else (float(self._src_h) - anchor_y)
                    if w > max_w:
                        w = max_w
                        h = w / ratio
                    if h > max_h:
                        h = max_h
                        w = h * ratio

                    left = (anchor_x - w) if "w" in mode else anchor_x
                    top = (anchor_y - h) if "n" in mode else anchor_y

            w = max(1.0, min(w, float(self._src_w)))
            h = max(1.0, min(h, float(self._src_h)))
            left = max(0.0, min(left, float(self._src_w) - w))
            top = max(0.0, min(top, float(self._src_h) - h))
            self._crop_x, self._crop_y, self._crop_w, self._crop_h = left, top, w, h

        self._emit_change()
        self._drawing.queue_draw()

    def _on_drag_end(self, _gesture, _offset_x: float, _offset_y: float) -> None:
        self._drag_mode = None

    def _on_draw(self, _area, cr, width: int, height: int) -> None:
        if self._src_w <= 0 or self._src_h <= 0:
            return

        ox, oy, dw, dh, scale = self._image_display_rect(width, height)
        cx = ox + self._crop_x * scale
        cy = oy + self._crop_y * scale
        cw = self._crop_w * scale
        ch = self._crop_h * scale

        # Semi-transparent dim mask outside crop region (within image bounds)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.52)
        if cy > oy:
            cr.rectangle(ox, oy, dw, cy - oy)
        if cy + ch < oy + dh:
            cr.rectangle(ox, cy + ch, dw, (oy + dh) - (cy + ch))
        if cx > ox:
            cr.rectangle(ox, cy, cx - ox, ch)
        if cx + cw < ox + dw:
            cr.rectangle(cx + cw, cy, (ox + dw) - (cx + cw), ch)
        cr.fill()

        # Rule-of-thirds interior lines
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.45)
        cr.set_line_width(1.0)
        for frac in (1.0 / 3.0, 2.0 / 3.0):
            vx = cx + cw * frac
            hy = cy + ch * frac
            cr.move_to(vx, cy)
            cr.line_to(vx, cy + ch)
            cr.move_to(cx, hy)
            cr.line_to(cx + cw, hy)
        cr.stroke()

        # Outer crop border (dark halo + crisp white line)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.45)
        cr.set_line_width(3.0)
        cr.rectangle(cx, cy, cw, ch)
        cr.stroke()

        cr.set_source_rgba(1.0, 1.0, 1.0, 0.98)
        cr.set_line_width(1.5)
        cr.rectangle(cx, cy, cw, ch)
        cr.stroke()

        # 8 square drag handles
        handle_sz = 8.0
        half = handle_sz / 2.0
        points = (
            (cx, cy),
            (cx + cw / 2.0, cy),
            (cx + cw, cy),
            (cx, cy + ch / 2.0),
            (cx + cw, cy + ch / 2.0),
            (cx, cy + ch),
            (cx + cw / 2.0, cy + ch),
            (cx + cw, cy + ch),
        )
        for px, py in points:
            cr.set_source_rgba(1.0, 1.0, 1.0, 1.0)
            cr.rectangle(px - half, py - half, handle_sz, handle_sz)
            cr.fill_preserve()
            cr.set_source_rgba(0.1, 0.1, 0.1, 0.85)
            cr.set_line_width(1.0)
            cr.stroke()


class CropperView(ToolViewBase):
    """Interactive image cropper with aspect presets and pixel coordinates."""

    def __init__(
        self,
        on_load_path: Callable[[Path], None],
        on_apply_image: Callable[[object, str], None],
    ):
        super().__init__(
            title="Cropper",
            subtitle="Drag directly on the image or enter exact pixel coordinates",
            on_load_path=on_load_path,
            on_apply_image=on_apply_image,
        )

        self._updating_controls = False

        # Left interactive crop canvas
        preview_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        preview_col.set_hexpand(True)
        preview_col.set_vexpand(True)

        canvas_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        canvas_frame.add_css_class("luni-canvas-frame")
        canvas_frame.set_hexpand(True)
        canvas_frame.set_vexpand(True)

        self._canvas = CropCanvas(on_crop_changed=self._on_canvas_crop_changed)
        canvas_frame.append(self._canvas)
        preview_col.append(canvas_frame)

        meta_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        meta_bar.add_css_class("luni-meta-bar")

        hint_lbl = Gtk.Label(label="Drag handles to resize · Drag inside to move · Drag outside for new selection")
        hint_lbl.set_xalign(0.0)
        hint_lbl.set_hexpand(True)
        hint_lbl.add_css_class("luni-meta-text")
        meta_bar.append(hint_lbl)

        self._crop_size_lbl = Gtk.Label()
        self._crop_size_lbl.set_xalign(1.0)
        self._crop_size_lbl.add_css_class("luni-meta-accent")
        meta_bar.append(self._crop_size_lbl)

        preview_col.append(meta_bar)
        self._workspace_box.append(preview_col)

        # Right inspector panel
        inspector = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        inspector.add_css_class("luni-inspector")
        inspector.set_size_request(270, -1)
        inspector.set_hexpand(False)
        inspector.set_vexpand(True)

        # Aspect ratio presets
        aspect_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        aspect_lbl = Gtk.Label(label="Aspect Ratio")
        aspect_lbl.set_xalign(0.0)
        aspect_lbl.add_css_class("luni-field-label")
        aspect_group.append(aspect_lbl)

        aspect_grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        aspect_grid.set_column_homogeneous(True)
        self._aspect_buttons: list[Gtk.ToggleButton] = []
        first_btn: Gtk.ToggleButton | None = None
        for idx, (label, ratio) in enumerate(ASPECT_PRESETS):
            btn = Gtk.ToggleButton(label=label)
            btn.add_css_class("luni-chip-btn")
            btn.set_cursor_from_name("pointer")
            if first_btn is None:
                first_btn = btn
                btn.set_active(True)
            else:
                btn.set_group(first_btn)
            btn.connect("toggled", self._on_aspect_toggled, ratio)
            aspect_grid.attach(btn, idx % 3, idx // 3, 1, 1)
            self._aspect_buttons.append(btn)
        aspect_group.append(aspect_grid)
        inspector.append(aspect_group)

        # Exact pixel coordinates
        coords_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        coords_lbl = Gtk.Label(label="Selection (px)")
        coords_lbl.set_xalign(0.0)
        coords_lbl.add_css_class("luni-field-label")
        coords_group.append(coords_lbl)

        grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        grid.set_column_homogeneous(True)

        self._x_spin = self._make_spin(0, 0, 16384)
        self._y_spin = self._make_spin(0, 0, 16384)
        self._w_spin = self._make_spin(1, 1, 16384)
        self._h_spin = self._make_spin(1, 1, 16384)

        fields = (
            ("X", self._x_spin, 0, 0),
            ("Y", self._y_spin, 1, 0),
            ("Width", self._w_spin, 0, 2),
            ("Height", self._h_spin, 1, 2),
        )
        for text, spin, col, row in fields:
            lbl = Gtk.Label(label=text)
            lbl.set_xalign(0.0)
            lbl.add_css_class("luni-sub-label")
            grid.attach(lbl, col, row, 1, 1)
            grid.attach(spin, col, row + 1, 1, 1)
            spin.connect("value-changed", self._on_spin_changed)

        coords_group.append(grid)
        inspector.append(coords_group)

        spacer = Gtk.Box()
        spacer.set_vexpand(True)
        inspector.append(spacer)

        # Action buttons
        secondary_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        reset_btn = Gtk.Button(label="Reset")
        reset_btn.add_css_class("luni-secondary-btn")
        reset_btn.set_hexpand(True)
        reset_btn.set_cursor_from_name("pointer")
        reset_btn.connect("clicked", self._on_reset_clicked)
        secondary_row.append(reset_btn)

        apply_btn = Gtk.Button(label="Apply")
        apply_btn.add_css_class("luni-secondary-btn")
        apply_btn.set_hexpand(True)
        apply_btn.set_cursor_from_name("pointer")
        apply_btn.connect("clicked", self._on_apply_clicked)
        secondary_row.append(apply_btn)
        inspector.append(secondary_row)

        save_btn = Gtk.Button(label="Save Cropped…")
        save_btn.add_css_class("luni-primary-btn")
        save_btn.set_cursor_from_name("pointer")
        save_btn.connect("clicked", self._on_save_clicked)
        inspector.append(save_btn)

        self._workspace_box.append(inspector)

    def _make_spin(self, value: int, lower: int, upper: int) -> Gtk.SpinButton:
        spin = Gtk.SpinButton(
            adjustment=Gtk.Adjustment(
                value=value,
                lower=lower,
                upper=upper,
                step_increment=1,
                page_increment=20,
            ),
            climb_rate=1.0,
            digits=0,
        )
        spin.set_numeric(True)
        return spin

    def on_document_changed(self, doc: ImageDocument | None) -> None:
        self._updating_controls = True
        if self._aspect_buttons:
            self._aspect_buttons[0].set_active(True)
        self._canvas.set_aspect_ratio(None)
        if doc is not None:
            self._x_spin.get_adjustment().set_upper(max(0, doc.width - 1))
            self._y_spin.get_adjustment().set_upper(max(0, doc.height - 1))
            self._w_spin.get_adjustment().set_upper(max(1, doc.width))
            self._h_spin.get_adjustment().set_upper(max(1, doc.height))
        else:
            self._crop_size_lbl.set_text("")
        self._updating_controls = False
        self._canvas.set_image(doc)

    def _on_aspect_toggled(self, button: Gtk.ToggleButton, ratio: float | None) -> None:
        if not button.get_active() or self._updating_controls:
            return
        self._canvas.set_aspect_ratio(ratio)

    def _on_canvas_crop_changed(self, x: int, y: int, w: int, h: int) -> None:
        self._updating_controls = True
        self._x_spin.set_value(x)
        self._y_spin.set_value(y)
        self._w_spin.set_value(w)
        self._h_spin.set_value(h)
        self._crop_size_lbl.set_text(f"Crop: {w} × {h} px")
        self._updating_controls = False

    def _on_spin_changed(self, *_args) -> None:
        if self._updating_controls or self._document is None:
            return
        x = self._x_spin.get_value_as_int()
        y = self._y_spin.get_value_as_int()
        w = self._w_spin.get_value_as_int()
        h = self._h_spin.get_value_as_int()
        self._canvas.set_crop_rect(x, y, w, h, notify=False)
        cx, cy, cw, ch = self._canvas.get_crop_rect()
        self._crop_size_lbl.set_text(f"Crop: {cw} × {ch} px")

    def _on_reset_clicked(self, *_args) -> None:
        self._updating_controls = True
        if self._aspect_buttons:
            self._aspect_buttons[0].set_active(True)
        self._canvas.set_aspect_ratio(None)
        self._updating_controls = False
        self._canvas.reset_crop(notify=True)

    def _on_apply_clicked(self, *_args) -> None:
        if self._document is None:
            return
        x, y, w, h = self._canvas.get_crop_rect()
        result = crop_image(self._document.image, x, y, w, h)
        self._on_apply_image(result, f"Cropped working image to {w}×{h} px")

    def _on_save_clicked(self, *_args) -> None:
        if self._document is None:
            return
        x, y, w, h = self._canvas.get_crop_rect()
        suffix = self._document.path.suffix or ".png"
        suggested = f"{self._document.path.stem}_cropped{suffix}"

        def on_dest(dest: Path) -> None:
            if self._document is None:
                return
            try:
                result = crop_image(self._document.image, x, y, w, h)
                written = save_image(result, dest)
                self.show_status(f"Saved {dest.name} ({w}×{h}, {format_bytes(written)})")
            except Exception as exc:
                self.show_status(f"Failed to save cropped image: {exc}", error=True)

        self.prompt_save_image("Save Cropped Image", suggested, on_dest)
