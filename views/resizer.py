from __future__ import annotations

from pathlib import Path
from typing import Callable

import gi

gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk

from image_utils import (
    ImageDocument,
    RESAMPLE_OPTIONS,
    format_bytes,
    pil_to_texture,
    resize_image,
    save_image,
)
from views.base import ToolViewBase, make_image_picture


class ResizerView(ToolViewBase):
    """Resize images by pixels, percentage, or presets with aspect ratio lock."""

    def __init__(
        self,
        on_load_path: Callable[[Path], None],
        on_apply_image: Callable[[object, str], None],
    ):
        super().__init__(
            title="Resizer",
            subtitle="Scale images by exact pixels or percentage with quality resampling",
            on_load_path=on_load_path,
            on_apply_image=on_apply_image,
        )

        self._updating = False
        self._preview_timer_id: int | None = None

        # Left preview column
        preview_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        preview_col.set_hexpand(True)
        preview_col.set_vexpand(True)

        preview_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        preview_frame.add_css_class("luni-canvas-frame")
        preview_frame.set_hexpand(True)
        preview_frame.set_vexpand(True)

        self._picture = make_image_picture()
        preview_frame.append(self._picture)
        preview_col.append(preview_frame)

        meta_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        meta_bar.add_css_class("luni-meta-bar")

        self._orig_dims_lbl = Gtk.Label()
        self._orig_dims_lbl.set_xalign(0.0)
        self._orig_dims_lbl.set_hexpand(True)
        self._orig_dims_lbl.add_css_class("luni-meta-text")
        meta_bar.append(self._orig_dims_lbl)

        self._new_dims_lbl = Gtk.Label()
        self._new_dims_lbl.set_xalign(1.0)
        self._new_dims_lbl.add_css_class("luni-meta-accent")
        meta_bar.append(self._new_dims_lbl)

        preview_col.append(meta_bar)
        self._workspace_box.append(preview_col)

        # Right inspector panel
        inspector = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        inspector.add_css_class("luni-inspector")
        inspector.set_size_request(270, -1)
        inspector.set_hexpand(False)
        inspector.set_vexpand(True)

        controls_scroll = Gtk.ScrolledWindow()
        controls_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        controls_scroll.set_vexpand(True)

        controls_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        controls_box.set_margin_end(4)

        # Width & Height inputs
        dims_grid = Gtk.Grid(column_spacing=10, row_spacing=6)
        dims_grid.set_column_homogeneous(True)

        w_lbl = Gtk.Label(label="Width (px)")
        w_lbl.set_xalign(0.0)
        w_lbl.add_css_class("luni-field-label")
        h_lbl = Gtk.Label(label="Height (px)")
        h_lbl.set_xalign(0.0)
        h_lbl.add_css_class("luni-field-label")
        dims_grid.attach(w_lbl, 0, 0, 1, 1)
        dims_grid.attach(h_lbl, 1, 0, 1, 1)

        self._width_spin = Gtk.SpinButton(
            adjustment=Gtk.Adjustment(value=800, lower=1, upper=16384, step_increment=1, page_increment=50),
            climb_rate=1.0,
            digits=0,
        )
        self._width_spin.set_numeric(True)
        self._width_spin.connect("value-changed", self._on_width_changed)

        self._height_spin = Gtk.SpinButton(
            adjustment=Gtk.Adjustment(value=600, lower=1, upper=16384, step_increment=1, page_increment=50),
            climb_rate=1.0,
            digits=0,
        )
        self._height_spin.set_numeric(True)
        self._height_spin.connect("value-changed", self._on_height_changed)

        dims_grid.attach(self._width_spin, 0, 1, 1, 1)
        dims_grid.attach(self._height_spin, 1, 1, 1, 1)
        controls_box.append(dims_grid)

        # Aspect ratio lock
        lock_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lock_lbl = Gtk.Label(label="Lock Aspect Ratio")
        lock_lbl.set_xalign(0.0)
        lock_lbl.set_hexpand(True)
        lock_lbl.add_css_class("luni-field-label")
        self._lock_switch = Gtk.Switch()
        self._lock_switch.set_active(True)
        self._lock_switch.set_valign(Gtk.Align.CENTER)
        self._lock_switch.connect("notify::active", self._on_lock_toggled)
        lock_row.append(lock_lbl)
        lock_row.append(self._lock_switch)
        controls_box.append(lock_row)

        # Scale percentage slider
        pct_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        pct_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        pct_lbl = Gtk.Label(label="Scale")
        pct_lbl.set_xalign(0.0)
        pct_lbl.set_hexpand(True)
        pct_lbl.add_css_class("luni-field-label")
        self._pct_val_lbl = Gtk.Label(label="100%")
        self._pct_val_lbl.add_css_class("luni-field-value")
        pct_header.append(pct_lbl)
        pct_header.append(self._pct_val_lbl)
        pct_group.append(pct_header)

        self._pct_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 10, 400, 1)
        self._pct_scale.set_value(100)
        self._pct_scale.set_draw_value(False)
        self._pct_scale.connect("value-changed", self._on_pct_changed)
        pct_group.append(self._pct_scale)
        controls_box.append(pct_group)

        # Quick presets
        presets_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        presets_lbl = Gtk.Label(label="Quick Presets")
        presets_lbl.set_xalign(0.0)
        presets_lbl.add_css_class("luni-field-label")
        presets_group.append(presets_lbl)

        preset_grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        preset_grid.set_column_homogeneous(True)
        presets = (
            ("25%", ("pct", 25)),
            ("50%", ("pct", 50)),
            ("75%", ("pct", 75)),
            ("200%", ("pct", 200)),
            ("1920 px W", ("width", 1920)),
            ("1280 px W", ("width", 1280)),
        )
        for idx, (label, spec) in enumerate(presets):
            btn = Gtk.Button(label=label)
            btn.add_css_class("luni-chip-btn")
            btn.set_cursor_from_name("pointer")
            btn.connect("clicked", self._on_preset_clicked, spec)
            preset_grid.attach(btn, idx % 2, idx // 2, 1, 1)
        presets_group.append(preset_grid)
        controls_box.append(presets_group)

        # Resampling filter
        resample_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        resample_lbl = Gtk.Label(label="Resampling Filter")
        resample_lbl.set_xalign(0.0)
        resample_lbl.add_css_class("luni-field-label")
        resample_group.append(resample_lbl)

        self._resample_dropdown = Gtk.DropDown.new_from_strings([label for label, _ in RESAMPLE_OPTIONS])
        self._resample_dropdown.add_css_class("luni-dropdown")
        self._resample_dropdown.connect("notify::selected", lambda *_: self._schedule_preview())
        resample_group.append(self._resample_dropdown)
        controls_box.append(resample_group)

        controls_scroll.set_child(controls_box)
        inspector.append(controls_scroll)

        # Action buttons
        secondary_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        reset_btn = Gtk.Button(label="Reset")
        reset_btn.add_css_class("luni-secondary-btn")
        reset_btn.set_hexpand(True)
        reset_btn.set_cursor_from_name("pointer")
        reset_btn.connect("clicked", lambda *_: self._reset_controls())
        secondary_row.append(reset_btn)

        apply_btn = Gtk.Button(label="Apply")
        apply_btn.add_css_class("luni-secondary-btn")
        apply_btn.set_hexpand(True)
        apply_btn.set_cursor_from_name("pointer")
        apply_btn.connect("clicked", self._on_apply_clicked)
        secondary_row.append(apply_btn)
        inspector.append(secondary_row)

        save_btn = Gtk.Button(label="Save Resized…")
        save_btn.add_css_class("luni-primary-btn")
        save_btn.set_cursor_from_name("pointer")
        save_btn.connect("clicked", self._on_save_clicked)
        inspector.append(save_btn)

        self._workspace_box.append(inspector)

    def _current_resample(self) -> str:
        idx = self._resample_dropdown.get_selected()
        if 0 <= idx < len(RESAMPLE_OPTIONS):
            return RESAMPLE_OPTIONS[idx][1]
        return "LANCZOS"

    def _reset_controls(self) -> None:
        if self._document is None:
            return
        self._updating = True
        self._width_spin.set_value(self._document.width)
        self._height_spin.set_value(self._document.height)
        self._pct_scale.set_value(100)
        self._pct_val_lbl.set_text("100%")
        self._lock_switch.set_active(True)
        self._resample_dropdown.set_selected(0)
        self._updating = False
        self._update_dimension_labels()
        self._update_preview_now()

    def on_document_changed(self, doc: ImageDocument | None) -> None:
        if doc is None:
            self._picture.set_paintable(None)
            self._orig_dims_lbl.set_text("")
            self._new_dims_lbl.set_text("")
            return

        self._orig_dims_lbl.set_text(f"Original: {doc.width} × {doc.height} px")
        self._reset_controls()

    def _on_width_changed(self, spin: Gtk.SpinButton) -> None:
        if self._updating or self._document is None:
            return
        self._updating = True
        new_w = max(1, spin.get_value_as_int())
        if self._lock_switch.get_active():
            ratio = self._document.height / self._document.width
            new_h = max(1, int(round(new_w * ratio)))
            self._height_spin.set_value(new_h)
        pct = round((new_w / self._document.width) * 100)
        self._pct_scale.set_value(max(10, min(400, pct)))
        self._pct_val_lbl.set_text(f"{pct}%")
        self._updating = False
        self._update_dimension_labels()
        self._schedule_preview()

    def _on_height_changed(self, spin: Gtk.SpinButton) -> None:
        if self._updating or self._document is None:
            return
        self._updating = True
        new_h = max(1, spin.get_value_as_int())
        if self._lock_switch.get_active():
            ratio = self._document.width / self._document.height
            new_w = max(1, int(round(new_h * ratio)))
            self._width_spin.set_value(new_w)
        pct = round((new_h / self._document.height) * 100)
        self._pct_scale.set_value(max(10, min(400, pct)))
        self._pct_val_lbl.set_text(f"{pct}%")
        self._updating = False
        self._update_dimension_labels()
        self._schedule_preview()

    def _on_lock_toggled(self, *_args) -> None:
        if self._updating or self._document is None:
            return
        if self._lock_switch.get_active():
            self._updating = True
            new_w = max(1, self._width_spin.get_value_as_int())
            ratio = self._document.height / self._document.width
            self._height_spin.set_value(max(1, int(round(new_w * ratio))))
            self._updating = False
            self._update_dimension_labels()
            self._schedule_preview()

    def _on_pct_changed(self, scale: Gtk.Scale) -> None:
        if self._updating or self._document is None:
            return
        self._updating = True
        pct = int(round(scale.get_value()))
        self._pct_val_lbl.set_text(f"{pct}%")
        new_w = max(1, int(round(self._document.width * pct / 100.0)))
        new_h = max(1, int(round(self._document.height * pct / 100.0)))
        self._width_spin.set_value(new_w)
        self._height_spin.set_value(new_h)
        self._updating = False
        self._update_dimension_labels()
        self._schedule_preview()

    def _on_preset_clicked(self, _btn: Gtk.Button, spec: tuple[str, int]) -> None:
        if self._document is None:
            return
        kind, value = spec
        self._updating = True
        if kind == "pct":
            new_w = max(1, int(round(self._document.width * value / 100.0)))
            new_h = max(1, int(round(self._document.height * value / 100.0)))
            pct = value
        else:
            new_w = value
            ratio = self._document.height / self._document.width
            new_h = max(1, int(round(new_w * ratio)))
            pct = round((new_w / self._document.width) * 100)

        self._width_spin.set_value(new_w)
        self._height_spin.set_value(new_h)
        self._pct_scale.set_value(max(10, min(400, pct)))
        self._pct_val_lbl.set_text(f"{pct}%")
        self._updating = False
        self._update_dimension_labels()
        self._schedule_preview()

    def _update_dimension_labels(self) -> None:
        if self._document is None:
            return
        w = self._width_spin.get_value_as_int()
        h = self._height_spin.get_value_as_int()
        pct = round((w / self._document.width) * 100)
        self._new_dims_lbl.set_text(f"Output: {w} × {h} px ({pct}%)")

    def _schedule_preview(self) -> None:
        if self._preview_timer_id is not None:
            GLib.source_remove(self._preview_timer_id)
        self._preview_timer_id = GLib.timeout_add(50, self._on_preview_timeout)

    def _on_preview_timeout(self) -> bool:
        self._preview_timer_id = None
        self._update_preview_now()
        return False

    def _update_preview_now(self) -> None:
        if self._document is None:
            return
        w = max(1, self._width_spin.get_value_as_int())
        h = max(1, self._height_spin.get_value_as_int())

        # Cap preview dimensions for snappy display while preserving target aspect ratio
        max_side = 1400
        if max(w, h) > max_side:
            scale = max_side / max(w, h)
            pw = max(1, int(round(w * scale)))
            ph = max(1, int(round(h * scale)))
        else:
            pw, ph = w, h

        preview = resize_image(self._document.image, pw, ph, self._current_resample())
        self._picture.set_paintable(pil_to_texture(preview))

    def _on_apply_clicked(self, *_args) -> None:
        if self._document is None:
            return
        w = self._width_spin.get_value_as_int()
        h = self._height_spin.get_value_as_int()
        result = resize_image(self._document.image, w, h, self._current_resample())
        self._on_apply_image(result, f"Resized working image to {w}×{h} px")

    def _on_save_clicked(self, *_args) -> None:
        if self._document is None:
            return
        w = self._width_spin.get_value_as_int()
        h = self._height_spin.get_value_as_int()
        suffix = self._document.path.suffix or ".png"
        suggested = f"{self._document.path.stem}_{w}x{h}{suffix}"

        def on_dest(dest: Path) -> None:
            if self._document is None:
                return
            try:
                result = resize_image(self._document.image, w, h, self._current_resample())
                written = save_image(result, dest)
                self.show_status(f"Saved {dest.name} ({w}×{h}, {format_bytes(written)})")
            except Exception as exc:
                self.show_status(f"Failed to save resized image: {exc}", error=True)

        self.prompt_save_image("Save Resized Image", suggested, on_dest)
