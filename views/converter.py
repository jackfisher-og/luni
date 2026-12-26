from __future__ import annotations

from pathlib import Path
import threading
from typing import Callable

import gi

gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk

from image_utils import (
    ImageDocument,
    OUTPUT_FORMATS,
    OutputFormatSpec,
    encode_image_bytes,
    format_bytes,
    has_transparency,
    pil_to_texture,
    save_image,
)
from views.base import ToolViewBase, make_image_picture


class ConverterView(ToolViewBase):
    """Convert images between PNG, JPEG, WEBP, BMP, TIFF, GIF, and ICO."""

    def __init__(
        self,
        on_load_path: Callable[[Path], None],
        on_apply_image: Callable[[object, str], None],
    ):
        super().__init__(
            title="Converter",
            subtitle="Convert images between formats with quality and transparency controls",
            on_load_path=on_load_path,
            on_apply_image=on_apply_image,
        )

        self._estimate_seq = 0
        self._estimate_timer_id: int | None = None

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

        self._source_meta = Gtk.Label()
        self._source_meta.set_xalign(0.0)
        self._source_meta.set_hexpand(True)
        self._source_meta.add_css_class("luni-meta-text")
        meta_bar.append(self._source_meta)

        self._estimate_label = Gtk.Label()
        self._estimate_label.set_xalign(1.0)
        self._estimate_label.add_css_class("luni-meta-accent")
        meta_bar.append(self._estimate_label)

        preview_col.append(meta_bar)
        self._workspace_box.append(preview_col)

        # Right inspector panel
        inspector = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        inspector.add_css_class("luni-inspector")
        inspector.set_size_request(270, -1)
        inspector.set_hexpand(False)
        inspector.set_vexpand(True)

        # Output format selector
        fmt_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        fmt_lbl = Gtk.Label(label="Output Format")
        fmt_lbl.set_xalign(0.0)
        fmt_lbl.add_css_class("luni-field-label")
        fmt_group.append(fmt_lbl)

        self._format_dropdown = Gtk.DropDown.new_from_strings([f.label for f in OUTPUT_FORMATS])
        self._format_dropdown.add_css_class("luni-dropdown")
        self._format_dropdown.connect("notify::selected", self._on_settings_changed)
        fmt_group.append(self._format_dropdown)
        inspector.append(fmt_group)

        # Quality slider (JPEG / WEBP)
        self._quality_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        q_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        q_lbl = Gtk.Label(label="Quality")
        q_lbl.set_xalign(0.0)
        q_lbl.set_hexpand(True)
        q_lbl.add_css_class("luni-field-label")
        self._quality_val_lbl = Gtk.Label(label="90%")
        self._quality_val_lbl.add_css_class("luni-field-value")
        q_header.append(q_lbl)
        q_header.append(self._quality_val_lbl)
        self._quality_group.append(q_header)

        self._quality_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1)
        self._quality_scale.set_value(90)
        self._quality_scale.set_draw_value(False)
        self._quality_scale.connect("value-changed", self._on_quality_changed)
        self._quality_group.append(self._quality_scale)
        inspector.append(self._quality_group)

        # Lossless switch (WEBP)
        self._lossless_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lossless_lbl = Gtk.Label(label="Lossless Compression")
        lossless_lbl.set_xalign(0.0)
        lossless_lbl.set_hexpand(True)
        lossless_lbl.add_css_class("luni-field-label")
        self._lossless_switch = Gtk.Switch()
        self._lossless_switch.set_valign(Gtk.Align.CENTER)
        self._lossless_switch.connect("notify::active", self._on_settings_changed)
        self._lossless_row.append(lossless_lbl)
        self._lossless_row.append(self._lossless_switch)
        inspector.append(self._lossless_row)

        # Matte background (for flattening alpha into JPEG / BMP)
        self._matte_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        matte_lbl = Gtk.Label(label="Transparency Background")
        matte_lbl.set_xalign(0.0)
        matte_lbl.add_css_class("luni-field-label")
        self._matte_group.append(matte_lbl)

        self._matte_dropdown = Gtk.DropDown.new_from_strings(["White (#FFFFFF)", "Black (#000000)"])
        self._matte_dropdown.add_css_class("luni-dropdown")
        self._matte_dropdown.connect("notify::selected", self._on_settings_changed)
        self._matte_group.append(self._matte_dropdown)
        inspector.append(self._matte_group)

        # ICO info note
        self._ico_note = Gtk.Label(
            label="ICO images are automatically scaled to fit within 256×256 px."
        )
        self._ico_note.set_xalign(0.0)
        self._ico_note.set_wrap(True)
        self._ico_note.add_css_class("luni-helper-note")
        inspector.append(self._ico_note)

        spacer = Gtk.Box()
        spacer.set_vexpand(True)
        inspector.append(spacer)

        save_btn = Gtk.Button(label="Convert & Save…")
        save_btn.add_css_class("luni-primary-btn")
        save_btn.set_cursor_from_name("pointer")
        save_btn.connect("clicked", self._on_save_clicked)
        inspector.append(save_btn)

        self._workspace_box.append(inspector)
        self._sync_control_visibility()

    def _current_format(self) -> OutputFormatSpec:
        idx = self._format_dropdown.get_selected()
        if 0 <= idx < len(OUTPUT_FORMATS):
            return OUTPUT_FORMATS[idx]
        return OUTPUT_FORMATS[0]

    def _current_matte_rgb(self) -> tuple[int, int, int]:
        return (0, 0, 0) if self._matte_dropdown.get_selected() == 1 else (255, 255, 255)

    def _sync_control_visibility(self) -> None:
        fmt = self._current_format()
        lossless = self._lossless_switch.get_active() and fmt.supports_lossless

        self._quality_group.set_visible(fmt.supports_quality)
        self._quality_scale.set_sensitive(not lossless)
        self._lossless_row.set_visible(fmt.supports_lossless)

        show_matte = (
            not fmt.supports_alpha
            and self._document is not None
            and has_transparency(self._document.image)
        )
        self._matte_group.set_visible(show_matte)

        show_ico = (
            fmt.pil_format == "ICO"
            and self._document is not None
            and max(self._document.width, self._document.height) > 256
        )
        self._ico_note.set_visible(show_ico)

    def on_document_changed(self, doc: ImageDocument | None) -> None:
        if doc is None:
            self._picture.set_paintable(None)
            self._source_meta.set_text("")
            self._estimate_label.set_text("")
            return

        self._picture.set_paintable(pil_to_texture(doc.image, max_dimension=1600))
        self._source_meta.set_text(
            f"Source: {doc.original_format} · {doc.image.mode} · {format_bytes(doc.file_size_bytes)}"
        )

        # Pick a sensible default target format (different from source if possible)
        src_fmt = doc.original_format.upper()
        default_idx = 1 if src_fmt == "PNG" else 0
        self._format_dropdown.set_selected(default_idx)
        self._sync_control_visibility()
        self._schedule_size_estimate()

    def _on_quality_changed(self, scale: Gtk.Scale) -> None:
        val = int(round(scale.get_value()))
        self._quality_val_lbl.set_text(f"{val}%")
        self._schedule_size_estimate()

    def _on_settings_changed(self, *_args) -> None:
        self._sync_control_visibility()
        self._schedule_size_estimate()

    def _schedule_size_estimate(self) -> None:
        if self._document is None:
            return
        if self._estimate_timer_id is not None:
            GLib.source_remove(self._estimate_timer_id)
        self._estimate_label.set_text("Estimating…")
        self._estimate_timer_id = GLib.timeout_add(140, self._run_size_estimate)

    def _run_size_estimate(self) -> bool:
        self._estimate_timer_id = None
        if self._document is None:
            return False

        self._estimate_seq += 1
        seq = self._estimate_seq
        img = self._document.image
        fmt = self._current_format()
        quality = int(round(self._quality_scale.get_value()))
        lossless = self._lossless_switch.get_active()
        matte = self._current_matte_rgb()

        def worker() -> None:
            try:
                raw = encode_image_bytes(
                    img,
                    fmt=fmt,
                    quality=quality,
                    lossless=lossless,
                    matte_rgb=matte,
                )
                text = f"Estimated {fmt.label}: {format_bytes(len(raw))}"
            except Exception:
                text = f"Target: {fmt.label}"
            GLib.idle_add(self._apply_estimate_result, seq, text)

        threading.Thread(target=worker, daemon=True).start()
        return False

    def _apply_estimate_result(self, seq: int, text: str) -> bool:
        if seq == self._estimate_seq:
            self._estimate_label.set_text(text)
        return False

    def _on_save_clicked(self, *_args) -> None:
        if self._document is None:
            return
        fmt = self._current_format()
        suggested = f"{self._document.path.stem}{fmt.extension}"

        def on_dest(dest: Path) -> None:
            if self._document is None:
                return
            if dest.suffix.lower() != fmt.extension:
                dest = dest.with_suffix(fmt.extension)
            try:
                written = save_image(
                    self._document.image,
                    dest,
                    fmt=fmt,
                    quality=int(round(self._quality_scale.get_value())),
                    lossless=self._lossless_switch.get_active(),
                    matte_rgb=self._current_matte_rgb(),
                )
                self.show_status(f"Saved {dest.name} ({format_bytes(written)})")
            except Exception as exc:
                self.show_status(f"Failed to convert image: {exc}", error=True)

        self.prompt_save_image("Convert & Save Image", suggested, on_dest, fmt=fmt)
