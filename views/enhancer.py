from __future__ import annotations

from pathlib import Path
from typing import Callable

import gi

gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk

from image_utils import (
    ImageDocument,
    enhance_image,
    format_bytes,
    pil_to_texture,
    save_image,
)
from views.base import ToolViewBase, make_image_picture

try:
    from PIL import Image as PILImage
except ImportError:
    PILImage = None  # type: ignore[assignment]


class EnhancerView(ToolViewBase):
    """Adjust brightness, contrast, saturation, sharpness, auto-contrast, and grayscale."""

    def __init__(
        self,
        on_load_path: Callable[[Path], None],
        on_apply_image: Callable[[object, str], None],
    ):
        super().__init__(
            title="Enhancer",
            subtitle="Fine-tune tone, color, and sharpness with live preview",
            on_load_path=on_load_path,
            on_apply_image=on_apply_image,
        )

        self._preview_base = None
        self._preview_timer_id: int | None = None
        self._updating_controls = False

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

        bottom_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        bottom_bar.add_css_class("luni-meta-bar")

        self._preview_status = Gtk.Label(label="Live preview")
        self._preview_status.set_xalign(0.0)
        self._preview_status.set_hexpand(True)
        self._preview_status.add_css_class("luni-meta-text")
        bottom_bar.append(self._preview_status)

        self._compare_btn = Gtk.ToggleButton(label="Show Original")
        self._compare_btn.add_css_class("luni-chip-btn")
        self._compare_btn.set_cursor_from_name("pointer")
        self._compare_btn.connect("toggled", self._on_compare_toggled)
        bottom_bar.append(self._compare_btn)

        preview_col.append(bottom_bar)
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

        self._brightness_scale, self._brightness_lbl = self._add_slider(
            controls_box, "Brightness", 0.2, 2.0, 1.0, 0.02
        )
        self._contrast_scale, self._contrast_lbl = self._add_slider(
            controls_box, "Contrast", 0.2, 2.0, 1.0, 0.02
        )
        self._saturation_scale, self._saturation_lbl = self._add_slider(
            controls_box, "Saturation", 0.0, 2.0, 1.0, 0.02
        )
        self._sharpness_scale, self._sharpness_lbl = self._add_slider(
            controls_box, "Sharpness", 0.0, 3.0, 1.0, 0.05
        )

        divider = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        divider.add_css_class("luni-divider")
        controls_box.append(divider)

        self._autocontrast_switch = self._add_switch(controls_box, "Auto-Contrast")
        self._grayscale_switch = self._add_switch(controls_box, "Grayscale")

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

        save_btn = Gtk.Button(label="Save Enhanced…")
        save_btn.add_css_class("luni-primary-btn")
        save_btn.set_cursor_from_name("pointer")
        save_btn.connect("clicked", self._on_save_clicked)
        inspector.append(save_btn)

        self._workspace_box.append(inspector)

    def _add_slider(
        self,
        parent: Gtk.Box,
        label_text: str,
        min_val: float,
        max_val: float,
        default_val: float,
        step: float,
    ) -> tuple[Gtk.Scale, Gtk.Label]:
        group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)

        lbl = Gtk.Label(label=label_text)
        lbl.set_xalign(0.0)
        lbl.set_hexpand(True)
        lbl.add_css_class("luni-field-label")

        val_lbl = Gtk.Label(label=f"{int(round(default_val * 100))}%")
        val_lbl.add_css_class("luni-field-value")

        header.append(lbl)
        header.append(val_lbl)
        group.append(header)

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, min_val, max_val, step)
        scale.set_value(default_val)
        scale.set_draw_value(False)
        scale.connect("value-changed", self._on_slider_changed, val_lbl)
        group.append(scale)

        parent.append(group)
        return scale, val_lbl

    def _add_switch(self, parent: Gtk.Box, label_text: str) -> Gtk.Switch:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = Gtk.Label(label=label_text)
        lbl.set_xalign(0.0)
        lbl.set_hexpand(True)
        lbl.add_css_class("luni-field-label")

        switch = Gtk.Switch()
        switch.set_valign(Gtk.Align.CENTER)
        switch.connect("notify::active", self._on_control_changed)
        row.append(lbl)
        row.append(switch)
        parent.append(row)
        return switch

    def _params(self) -> dict[str, object]:
        return {
            "brightness": round(self._brightness_scale.get_value(), 3),
            "contrast": round(self._contrast_scale.get_value(), 3),
            "saturation": round(self._saturation_scale.get_value(), 3),
            "sharpness": round(self._sharpness_scale.get_value(), 3),
            "auto_contrast": self._autocontrast_switch.get_active(),
            "grayscale": self._grayscale_switch.get_active(),
        }

    def _reset_controls(self) -> None:
        self._updating_controls = True
        self._brightness_scale.set_value(1.0)
        self._contrast_scale.set_value(1.0)
        self._saturation_scale.set_value(1.0)
        self._sharpness_scale.set_value(1.0)
        self._brightness_lbl.set_text("100%")
        self._contrast_lbl.set_text("100%")
        self._saturation_lbl.set_text("100%")
        self._sharpness_lbl.set_text("100%")
        self._autocontrast_switch.set_active(False)
        self._grayscale_switch.set_active(False)
        self._compare_btn.set_active(False)
        self._updating_controls = False
        self._update_preview_now()

    def on_document_changed(self, doc: ImageDocument | None) -> None:
        if doc is None:
            self._preview_base = None
            self._picture.set_paintable(None)
            return

        base = doc.image.copy()
        if max(base.width, base.height) > 1200 and PILImage is not None:
            base.thumbnail((1200, 1200), PILImage.Resampling.LANCZOS)
        self._preview_base = base
        self._reset_controls()

    def _on_slider_changed(self, scale: Gtk.Scale, val_lbl: Gtk.Label) -> None:
        val_lbl.set_text(f"{int(round(scale.get_value() * 100))}%")
        if not self._updating_controls:
            self._schedule_preview_update()

    def _on_control_changed(self, *_args) -> None:
        if not self._updating_controls:
            self._schedule_preview_update()

    def _on_compare_toggled(self, *_args) -> None:
        if not self._updating_controls:
            self._update_preview_now()

    def _schedule_preview_update(self) -> None:
        if self._preview_timer_id is not None:
            GLib.source_remove(self._preview_timer_id)
        self._preview_timer_id = GLib.timeout_add(30, self._on_preview_timeout)

    def _on_preview_timeout(self) -> bool:
        self._preview_timer_id = None
        self._update_preview_now()
        return False

    def _update_preview_now(self) -> None:
        if self._preview_base is None:
            return
        if self._compare_btn.get_active():
            self._picture.set_paintable(pil_to_texture(self._preview_base))
            self._preview_status.set_text("Showing original image")
            return

        enhanced = enhance_image(self._preview_base, **self._params())
        self._picture.set_paintable(pil_to_texture(enhanced))
        self._preview_status.set_text("Showing enhanced preview")

    def _on_apply_clicked(self, *_args) -> None:
        if self._document is None:
            return
        result = enhance_image(self._document.image, **self._params())
        self._on_apply_image(result, "Applied enhancements to working image")

    def _on_save_clicked(self, *_args) -> None:
        if self._document is None:
            return
        suffix = self._document.path.suffix or ".png"
        suggested = f"{self._document.path.stem}_enhanced{suffix}"

        def on_dest(dest: Path) -> None:
            if self._document is None:
                return
            try:
                result = enhance_image(self._document.image, **self._params())
                written = save_image(result, dest)
                self.show_status(f"Saved {dest.name} ({format_bytes(written)})")
            except Exception as exc:
                self.show_status(f"Failed to save enhanced image: {exc}", error=True)

        self.prompt_save_image("Save Enhanced Image", suggested, on_dest)
