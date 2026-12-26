from __future__ import annotations

from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from image_utils import (
    ImageDocument,
    OutputFormatSpec,
    PIL_AVAILABLE,
    SUPPORTED_EXTENSIONS,
    SUPPORTED_MIME_TYPES,
    format_bytes,
)


def make_image_picture() -> Gtk.Picture:
    picture = Gtk.Picture()
    picture.set_hexpand(True)
    picture.set_vexpand(True)
    picture.set_can_shrink(True)
    if hasattr(picture, "set_content_fit"):
        picture.set_content_fit(Gtk.ContentFit.CONTAIN)
    else:
        picture.set_keep_aspect_ratio(True)
    return picture


def build_image_file_filter(
    name: str = "Image files",
    mime_types: tuple[str, ...] = SUPPORTED_MIME_TYPES,
    extensions: tuple[str, ...] = SUPPORTED_EXTENSIONS,
) -> Gtk.FileFilter:
    file_filter = Gtk.FileFilter()
    file_filter.set_name(name)
    for mime in mime_types:
        file_filter.add_mime_type(mime)
    for ext in extensions:
        file_filter.add_pattern(f"*{ext.lower()}")
        file_filter.add_pattern(f"*{ext.upper()}")
    return file_filter


class ToolViewBase(Gtk.Box):
    """Shared layout and image-only file handling for Luni tool views."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        on_load_path: Callable[[Path], None],
        on_apply_image: Callable[[object, str], None],
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.add_css_class("luni-tool-view")
        self.set_hexpand(True)
        self.set_vexpand(True)

        self._on_load_path = on_load_path
        self._on_apply_image = on_apply_image
        self._document: ImageDocument | None = None
        self._status_timeout_id: int | None = None
        self._active_chooser: Gtk.FileChooserNative | None = None

        # Top header bar inside the view
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        header.add_css_class("luni-view-header")

        title_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_col.set_hexpand(True)
        title_label = Gtk.Label(label=title)
        title_label.set_xalign(0.0)
        title_label.add_css_class("luni-view-title")
        subtitle_label = Gtk.Label(label=subtitle)
        subtitle_label.set_xalign(0.0)
        subtitle_label.add_css_class("luni-view-subtitle")
        title_col.append(title_label)
        title_col.append(subtitle_label)
        header.append(title_col)

        header_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header_actions.set_valign(Gtk.Align.CENTER)

        self._file_pill = Gtk.Label()
        self._file_pill.add_css_class("luni-file-pill")
        self._file_pill.set_visible(False)
        header_actions.append(self._file_pill)

        self._open_btn = Gtk.Button(label="Open Image")
        self._open_btn.add_css_class("luni-secondary-btn")
        self._open_btn.set_cursor_from_name("pointer")
        self._open_btn.connect("clicked", lambda *_: self.prompt_open_image())
        header_actions.append(self._open_btn)

        header.append(header_actions)
        self.append(header)

        # Inline status / feedback banner
        self._status_label = Gtk.Label()
        self._status_label.set_xalign(0.0)
        self._status_label.set_wrap(True)
        self._status_label.add_css_class("luni-status-banner")
        self._status_label.set_visible(False)
        self.append(self._status_label)

        # Body stack: empty dropzone vs active workspace
        self._body_stack = Gtk.Stack()
        self._body_stack.set_hexpand(True)
        self._body_stack.set_vexpand(True)
        self._body_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._body_stack.set_transition_duration(120)

        self._empty_box = self._build_empty_state()
        self._workspace_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
        self._workspace_box.add_css_class("luni-workspace")
        self._workspace_box.set_hexpand(True)
        self._workspace_box.set_vexpand(True)

        self._body_stack.add_named(self._empty_box, "empty")
        self._body_stack.add_named(self._workspace_box, "workspace")
        self._body_stack.set_visible_child_name("empty")
        self.append(self._body_stack)

        self._setup_drop_target(self)

        if not PIL_AVAILABLE:
            self.show_status(
                "Pillow is not installed. Run `pip install Pillow` (or install `python3-pillow`) to enable image processing.",
                error=True,
                auto_hide_ms=0,
            )

    def _build_empty_state(self) -> Gtk.Box:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.set_hexpand(True)
        outer.set_vexpand(True)
        outer.set_valign(Gtk.Align.CENTER)
        outer.set_halign(Gtk.Align.CENTER)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("luni-dropzone")
        card.set_halign(Gtk.Align.CENTER)
        card.set_valign(Gtk.Align.CENTER)

        icon_badge = Gtk.Box()
        icon_badge.add_css_class("luni-dropzone-badge")
        icon_badge.set_halign(Gtk.Align.CENTER)
        icon = Gtk.Image.new_from_icon_name("image-x-generic-symbolic")
        icon.set_pixel_size(34)
        icon.add_css_class("luni-dropzone-icon")
        icon_badge.append(icon)
        card.append(icon_badge)

        heading = Gtk.Label(label="Drop an image file here")
        heading.add_css_class("luni-dropzone-title")
        card.append(heading)

        hint = Gtk.Label(label="PNG, JPEG, WEBP, BMP, TIFF, GIF, ICO, AVIF")
        hint.add_css_class("luni-dropzone-hint")
        card.append(hint)

        open_btn = Gtk.Button(label="Choose Image…")
        open_btn.add_css_class("luni-primary-btn")
        open_btn.set_halign(Gtk.Align.CENTER)
        open_btn.set_margin_top(6)
        open_btn.set_cursor_from_name("pointer")
        open_btn.connect("clicked", lambda *_: self.prompt_open_image())
        card.append(open_btn)

        outer.append(card)
        self._dropzone_card = card
        return outer

    def _setup_drop_target(self, widget: Gtk.Widget) -> None:
        if hasattr(Gdk, "FileList"):
            drop_target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
            drop_target.set_gtypes([Gdk.FileList, Gio.File])
        else:
            drop_target = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        drop_target.connect("enter", self._on_drop_enter)
        drop_target.connect("leave", self._on_drop_leave)
        drop_target.connect("drop", self._on_drop)
        widget.add_controller(drop_target)

    def _on_drop_enter(self, _target, _x: float, _y: float) -> Gdk.DragAction:
        self._dropzone_card.add_css_class("drop-hover")
        return Gdk.DragAction.COPY

    def _on_drop_leave(self, _target) -> None:
        self._dropzone_card.remove_css_class("drop-hover")

    def _on_drop(self, _target, value, _x: float, _y: float) -> bool:
        self._dropzone_card.remove_css_class("drop-hover")
        gfile: Gio.File | None = None
        if hasattr(Gdk, "FileList") and isinstance(value, Gdk.FileList):
            files = value.get_files()
            gfile = files[0] if files else None
        elif isinstance(value, Gio.File):
            gfile = value

        if gfile is None:
            return False

        raw_path = gfile.get_path()
        if not raw_path:
            self.show_status("Only local image files can be opened.", error=True)
            return False

        self._on_load_path(Path(raw_path))
        return True

    def set_document(self, doc: ImageDocument | None) -> None:
        self._document = doc
        if doc is None:
            self._file_pill.set_visible(False)
            self._body_stack.set_visible_child_name("empty")
        else:
            self._file_pill.set_text(
                f"{doc.name}  ·  {doc.width}×{doc.height}  ·  {doc.original_format}  ·  {format_bytes(doc.file_size_bytes)}"
            )
            self._file_pill.set_visible(True)
            self._body_stack.set_visible_child_name("workspace")
        self.on_document_changed(doc)

    def on_document_changed(self, doc: ImageDocument | None) -> None:
        """Override in subclasses to populate preview and controls."""

    def show_status(
        self,
        message: str,
        *,
        error: bool = False,
        auto_hide_ms: int = 4500,
    ) -> None:
        if self._status_timeout_id is not None:
            GLib.source_remove(self._status_timeout_id)
            self._status_timeout_id = None

        self._status_label.remove_css_class("error")
        self._status_label.remove_css_class("success")
        self._status_label.add_css_class("error" if error else "success")
        self._status_label.set_text(message)
        self._status_label.set_visible(True)

        if auto_hide_ms > 0:
            self._status_timeout_id = GLib.timeout_add(auto_hide_ms, self._hide_status)

    def _hide_status(self) -> bool:
        self._status_label.set_visible(False)
        self._status_timeout_id = None
        return False

    def _parent_window(self) -> Gtk.Window | None:
        root = self.get_root()
        return root if isinstance(root, Gtk.Window) else None

    def prompt_open_image(self) -> None:
        parent = self._parent_window()
        img_filter = build_image_file_filter()

        if hasattr(Gtk, "FileDialog"):
            dialog = Gtk.FileDialog()
            dialog.set_title("Open Image")
            filters = Gio.ListStore.new(Gtk.FileFilter)
            filters.append(img_filter)
            dialog.set_filters(filters)
            dialog.set_default_filter(img_filter)
            if self._document is not None:
                dialog.set_initial_folder(Gio.File.new_for_path(str(self._document.path.parent)))

            def on_done(dlg: Gtk.FileDialog, result) -> None:
                try:
                    gfile = dlg.open_finish(result)
                except GLib.Error:
                    return
                if gfile is not None and gfile.get_path():
                    self._on_load_path(Path(gfile.get_path()))

            dialog.open(parent, None, on_done)
            return

        chooser = Gtk.FileChooserNative.new(
            "Open Image",
            parent,
            Gtk.FileChooserAction.OPEN,
            "Open",
            "Cancel",
        )
        chooser.add_filter(img_filter)
        self._active_chooser = chooser

        def on_response(dlg: Gtk.FileChooserNative, response_id: int) -> None:
            if response_id == Gtk.ResponseType.ACCEPT:
                gfile = dlg.get_file()
                if gfile is not None and gfile.get_path():
                    self._on_load_path(Path(gfile.get_path()))
            dlg.destroy()
            self._active_chooser = None

        chooser.connect("response", on_response)
        chooser.show()

    def prompt_save_image(
        self,
        title: str,
        suggested_name: str,
        on_selected: Callable[[Path], None],
        fmt: OutputFormatSpec | None = None,
    ) -> None:
        parent = self._parent_window()
        if fmt is not None:
            file_filter = build_image_file_filter(
                name=f"{fmt.label} Image (*{fmt.extension})",
                mime_types=(fmt.mime_type,),
                extensions=(fmt.extension,),
            )
        else:
            file_filter = build_image_file_filter()

        if hasattr(Gtk, "FileDialog"):
            dialog = Gtk.FileDialog()
            dialog.set_title(title)
            dialog.set_initial_name(suggested_name)
            filters = Gio.ListStore.new(Gtk.FileFilter)
            filters.append(file_filter)
            dialog.set_filters(filters)
            dialog.set_default_filter(file_filter)
            if self._document is not None:
                dialog.set_initial_folder(Gio.File.new_for_path(str(self._document.path.parent)))

            def on_done(dlg: Gtk.FileDialog, result) -> None:
                try:
                    gfile = dlg.save_finish(result)
                except GLib.Error:
                    return
                if gfile is not None and gfile.get_path():
                    on_selected(Path(gfile.get_path()))

            dialog.save(parent, None, on_done)
            return

        chooser = Gtk.FileChooserNative.new(
            title,
            parent,
            Gtk.FileChooserAction.SAVE,
            "Save",
            "Cancel",
        )
        chooser.set_current_name(suggested_name)
        chooser.add_filter(file_filter)
        self._active_chooser = chooser

        def on_response(dlg: Gtk.FileChooserNative, response_id: int) -> None:
            if response_id == Gtk.ResponseType.ACCEPT:
                gfile = dlg.get_file()
                if gfile is not None and gfile.get_path():
                    on_selected(Path(gfile.get_path()))
            dlg.destroy()
            self._active_chooser = None

        chooser.connect("response", on_response)
        chooser.show()
