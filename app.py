from __future__ import annotations

import ctypes
import ctypes.util
from pathlib import Path
import sys

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk

from image_utils import ImageDocument, load_image_document
from views import ConverterView, CropperView, EnhancerView, ResizerView
from views.base import ToolViewBase

FONT_PATH = Path(__file__).resolve().parent / "fonts" / "BricolageGrotesque.ttf"

SIDEBAR_OPTIONS = (
    "Converter",
    "Enhancer",
    "Resizer",
    "Cropper",
)

CSS = """
window.luni-window,
window.luni-window:backdrop {
    background-color: #ffffff;
    background-image: none;
    color: #1f1f1f;
}

window.luni-window.csd {
    border-radius: 10px;
}

window.luni-window.maximized,
window.luni-window.tiled,
window.luni-window.fullscreen {
    border-radius: 0;
}

.luni-root {
    background-color: #ffffff;
    border-radius: 10px;
}

window.luni-window.maximized .luni-root,
window.luni-window.tiled .luni-root,
window.luni-window.fullscreen .luni-root {
    border-radius: 0;
}

.luni-sidebar {
    background-color: #f7f7f8;
    border-right: 1px solid #ebebee;
    min-width: 300px;
}

.luni-sidebar-title {
    font-family: "Bricolage Grotesque", sans-serif;
    font-size: 28px;
    font-weight: 700;
    letter-spacing: -0.5px;
    color: #141414;
    padding: 20px 20px 16px 20px;
}

.luni-sidebar-nav {
    padding: 4px 12px 12px 12px;
}

button.luni-nav-button {
    background: transparent;
    background-image: none;
    border: 1px solid transparent;
    box-shadow: none;
    border-radius: 8px;
    padding: 10px 14px;
    margin: 0;
    color: #3a3a3f;
    font-size: 14px;
    font-weight: 500;
    outline: none;
    transition: background-color 120ms ease;
}

button.luni-nav-button:hover {
    background-color: rgba(0, 0, 0, 0.05);
    color: #141414;
}

button.luni-nav-button:active {
    background-color: rgba(0, 0, 0, 0.09);
}

button.luni-nav-button:checked {
    background-color: #ffffff;
    border-color: #e6e6ea;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
    color: #141414;
    font-weight: 600;
}

button.luni-nav-button:focus-visible {
    outline: 2px solid rgba(20, 20, 20, 0.25);
    outline-offset: -2px;
}

.luni-main-pane,
.luni-titlebar,
.luni-content {
    background-color: #ffffff;
    background-image: none;
    border: none;
    box-shadow: none;
}

.luni-titlebar {
    min-height: 38px;
    padding: 0;
}

window.luni-window windowcontrols {
    padding: 0;
    margin: 0;
    border-spacing: 0;
}

window.luni-window windowcontrols button {
    background: transparent;
    background-image: none;
    border: none;
    box-shadow: none;
    color: #2e3436;
    border-radius: 0;
    min-width: 38px;
    min-height: 38px;
    padding: 0;
    margin: 0;
}

window.luni-window windowcontrols button:backdrop {
    background: transparent;
    color: rgba(46, 52, 54, 0.55);
}

window.luni-window windowcontrols button image {
    background: transparent;
    border: none;
    box-shadow: none;
    border-radius: 0;
    min-width: 16px;
    min-height: 16px;
    padding: 0;
    margin: 0;
}

window.luni-window windowcontrols button:hover {
    background-color: rgba(0, 0, 0, 0.08);
    color: #2e3436;
}

window.luni-window windowcontrols button:active {
    background-color: rgba(0, 0, 0, 0.16);
    color: #2e3436;
}

window.luni-window windowcontrols button.close:hover {
    background-color: #e81123;
    color: #ffffff;
}

window.luni-window windowcontrols button.close:active {
    background-color: #c50f1f;
    color: #ffffff;
}

/* Tool view layout */
.luni-tool-view {
    background-color: #ffffff;
    padding: 4px 24px 24px 24px;
}

.luni-view-header {
    padding-bottom: 16px;
}

.luni-view-title {
    font-family: "Bricolage Grotesque", sans-serif;
    font-size: 22px;
    font-weight: 700;
    color: #141414;
}

.luni-view-subtitle {
    font-size: 13px;
    color: #6b6b73;
}

.luni-file-pill {
    background-color: #f4f4f6;
    border: 1px solid #e7e7ec;
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 500;
    color: #3a3a40;
}

.luni-status-banner {
    border-radius: 8px;
    padding: 9px 14px;
    margin-bottom: 14px;
    font-size: 13px;
    font-weight: 500;
}

.luni-status-banner.success {
    background-color: #eef8f1;
    border: 1px solid #cde9d5;
    color: #175c2f;
}

.luni-status-banner.error {
    background-color: #fdf1f2;
    border: 1px solid #f5cfd3;
    color: #9e1c28;
}

/* Empty dropzone */
.luni-dropzone {
    background-color: #fafafa;
    border: 2px dashed #dcdce2;
    border-radius: 16px;
    padding: 44px 56px;
    min-width: 360px;
    transition: background-color 140ms ease, border-color 140ms ease;
}

.luni-dropzone.drop-hover {
    background-color: #f0f4ff;
    border-color: #4f7cff;
}

.luni-dropzone-icon {
    color: #8c8c96;
}

.luni-dropzone-title {
    font-size: 16px;
    font-weight: 600;
    color: #1c1c20;
}

.luni-dropzone-hint {
    font-size: 12px;
    color: #777780;
}

/* Active workspace */
.luni-canvas-frame {
    background-color: #f5f5f7;
    border: 1px solid #eaeaf0;
    border-radius: 12px;
    padding: 12px;
}

.luni-meta-bar {
    padding: 0 4px;
}

.luni-meta-text {
    font-size: 12px;
    color: #6b6b73;
}

.luni-meta-accent {
    font-size: 12px;
    font-weight: 600;
    color: #1c1c20;
}

.luni-inspector {
    background-color: #fafafa;
    border: 1px solid #ececf0;
    border-radius: 12px;
    padding: 16px;
}

.luni-field-label {
    font-size: 13px;
    font-weight: 600;
    color: #242428;
}

.luni-sub-label {
    font-size: 12px;
    font-weight: 500;
    color: #666670;
}

.luni-field-value {
    font-size: 12px;
    font-weight: 600;
    color: #55555f;
}

.luni-helper-note {
    font-size: 12px;
    color: #666670;
    background-color: #f1f1f4;
    border-radius: 8px;
    padding: 8px 10px;
}

.luni-divider {
    background-color: #e8e8ee;
    min-height: 1px;
    margin: 4px 0;
}

/* Buttons */
button.luni-primary-btn {
    background-color: #141414;
    background-image: none;
    color: #ffffff;
    border: 1px solid #141414;
    border-radius: 8px;
    box-shadow: none;
    padding: 9px 16px;
    font-size: 13px;
    font-weight: 600;
    outline: none;
    transition: background-color 120ms ease;
}

button.luni-primary-btn:hover {
    background-color: #2a2a2e;
    border-color: #2a2a2e;
}

button.luni-primary-btn:active {
    background-color: #000000;
}

button.luni-secondary-btn {
    background-color: #ffffff;
    background-image: none;
    color: #1c1c20;
    border: 1px solid #dcdce2;
    border-radius: 8px;
    box-shadow: none;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 500;
    outline: none;
    transition: background-color 120ms ease;
}

button.luni-secondary-btn:hover {
    background-color: #f3f3f6;
}

button.luni-secondary-btn:active {
    background-color: #e9e9ee;
}

button.luni-chip-btn {
    background-color: #ffffff;
    background-image: none;
    color: #34343a;
    border: 1px solid #e0e0e6;
    border-radius: 7px;
    box-shadow: none;
    padding: 6px 8px;
    font-size: 12px;
    font-weight: 500;
    outline: none;
    transition: background-color 120ms ease;
}

button.luni-chip-btn:hover {
    background-color: #f0f0f4;
    color: #141414;
}

button.luni-chip-btn:checked {
    background-color: #141414;
    border-color: #141414;
    color: #ffffff;
    font-weight: 600;
}
"""


def register_font(font_path: Path) -> None:
    if not font_path.is_file():
        return
    try:
        fc_lib = ctypes.util.find_library("fontconfig") or "libfontconfig.so.1"
        fontconfig = ctypes.CDLL(fc_lib)
        fontconfig.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        fontconfig.FcConfigAppFontAddFile.restype = ctypes.c_int
        fontconfig.FcConfigAppFontAddFile(None, str(font_path).encode("utf-8"))
    except OSError:
        pass


class LuniWindow(Gtk.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.set_title("Luni")
        self.set_default_size(1120, 700)
        self.add_css_class("luni-window")

        self._document: ImageDocument | None = None
        self._views: dict[str, ToolViewBase] = {}

        hidden_titlebar = Gtk.Box()
        hidden_titlebar.set_visible(False)
        self.set_titlebar(hidden_titlebar)

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        root.add_css_class("luni-root")
        root.set_overflow(Gtk.Overflow.HIDDEN)

        main_pane = self._build_main_pane()
        sidebar = self._build_sidebar()

        root.append(sidebar)
        root.append(main_pane)
        self.set_child(root)

    def _build_sidebar(self) -> Gtk.Box:
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        sidebar.add_css_class("luni-sidebar")
        sidebar.set_size_request(300, -1)
        sidebar.set_hexpand(False)
        sidebar.set_vexpand(True)

        header_handle = Gtk.WindowHandle()
        title_label = Gtk.Label(label="Luni")
        title_label.set_xalign(0.0)
        title_label.add_css_class("luni-sidebar-title")
        header_handle.set_child(title_label)
        sidebar.append(header_handle)

        nav_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        nav_box.add_css_class("luni-sidebar-nav")
        nav_box.set_vexpand(True)

        self.nav_buttons: dict[str, Gtk.ToggleButton] = {}
        first_button: Gtk.ToggleButton | None = None

        for option in SIDEBAR_OPTIONS:
            button = Gtk.ToggleButton()
            button.add_css_class("luni-nav-button")
            button.set_cursor_from_name("pointer")

            label = Gtk.Label(label=option)
            label.set_xalign(0.0)
            button.set_child(label)

            if first_button is None:
                first_button = button
                button.set_active(True)
            else:
                button.set_group(first_button)

            button.connect("toggled", self._on_nav_toggled, option)
            self.nav_buttons[option] = button
            nav_box.append(button)

        sidebar.append(nav_box)
        return sidebar

    def _build_main_pane(self) -> Gtk.Box:
        main_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        main_pane.add_css_class("luni-main-pane")
        main_pane.set_hexpand(True)
        main_pane.set_vexpand(True)

        titlebar_handle = Gtk.WindowHandle()
        titlebar_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        titlebar_box.add_css_class("luni-titlebar")
        titlebar_box.set_hexpand(True)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        titlebar_box.append(spacer)

        window_controls = Gtk.WindowControls(side=Gtk.PackType.END)
        window_controls.set_decoration_layout(":minimize,maximize,close")
        titlebar_box.append(window_controls)

        titlebar_handle.set_child(titlebar_box)
        main_pane.append(titlebar_handle)

        self._view_stack = Gtk.Stack()
        self._view_stack.add_css_class("luni-content")
        self._view_stack.set_hexpand(True)
        self._view_stack.set_vexpand(True)
        self._view_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._view_stack.set_transition_duration(120)

        view_classes: dict[str, type[ToolViewBase]] = {
            "Converter": ConverterView,
            "Enhancer": EnhancerView,
            "Resizer": ResizerView,
            "Cropper": CropperView,
        }
        for name, view_cls in view_classes.items():
            view = view_cls(
                on_load_path=self._load_image_path,
                on_apply_image=self._apply_working_image,
            )
            self._views[name] = view
            self._view_stack.add_named(view, name)

        self._view_stack.set_visible_child_name(SIDEBAR_OPTIONS[0])
        main_pane.append(self._view_stack)
        return main_pane

    def _active_view(self) -> ToolViewBase | None:
        name = self._view_stack.get_visible_child_name()
        return self._views.get(name) if name is not None else None

    def _on_nav_toggled(self, button: Gtk.ToggleButton, option: str) -> None:
        if button.get_active():
            self._view_stack.set_visible_child_name(option)

    def _load_image_path(self, path: Path) -> None:
        try:
            doc = load_image_document(path)
        except Exception as exc:
            active = self._active_view()
            if active is not None:
                active.show_status(str(exc), error=True)
            return

        self._document = doc
        for view in self._views.values():
            view.set_document(doc)

    def _apply_working_image(self, new_image, message: str) -> None:
        if self._document is None:
            return
        self._document = ImageDocument(
            path=self._document.path,
            image=new_image.copy(),
            original_format=self._document.original_format,
            file_size_bytes=self._document.file_size_bytes,
        )
        for view in self._views.values():
            view.set_document(self._document)
        active = self._active_view()
        if active is not None:
            active.show_status(message)


class LuniApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="com.luni.app")

    def do_startup(self):
        Gtk.Application.do_startup(self)

        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", False)

        css_provider = Gtk.CssProvider()
        if hasattr(css_provider, "load_from_string"):
            css_provider.load_from_string(CSS)
        else:
            css_provider.load_from_data(CSS.encode("utf-8"))

        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display,
                css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

    def do_activate(self):
        window = self.props.active_window
        if window is None:
            window = LuniWindow(application=self)
        window.present()


def main() -> int:
    register_font(FONT_PATH)
    app = LuniApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
