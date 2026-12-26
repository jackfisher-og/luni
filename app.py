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

APP_DIR = Path(__file__).resolve().parent
FONT_PATH = APP_DIR / "fonts" / "BricolageGrotesque.ttf"
VERSION_PATH = APP_DIR / "VERSION"


def load_app_version() -> str:
    try:
        version = VERSION_PATH.read_text(encoding="utf-8").strip()
        if version:
            return version
    except OSError:
        pass
    return "1.0.0"


APP_VERSION = load_app_version()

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
    color: #252236;
}

window.luni-window.csd {
    border-radius: 14px;
}

window.luni-window.maximized,
window.luni-window.tiled,
window.luni-window.fullscreen {
    border-radius: 0;
}

.luni-root {
    background-color: #ffffff;
    border-radius: 14px;
}

window.luni-window.maximized .luni-root,
window.luni-window.tiled .luni-root,
window.luni-window.fullscreen .luni-root {
    border-radius: 0;
}

/* Sidebar */
.luni-sidebar {
    background-color: #faf9fc;
    border-right: 1px solid #edeaf4;
    min-width: 300px;
}

.luni-sidebar-title {
    font-family: "Bricolage Grotesque", sans-serif;
    font-size: 28px;
    font-weight: 700;
    letter-spacing: -0.5px;
    color: #1e1b2e;
    padding: 22px 22px 16px 22px;
}

.luni-sidebar-nav {
    padding: 4px 14px 14px 14px;
}

.luni-sidebar-version {
    font-size: 11px;
    font-weight: 500;
    color: #9893a8;
    padding: 12px 22px 18px 22px;
}

button.luni-nav-button {
    background: transparent;
    background-image: none;
    border: 1px solid transparent;
    box-shadow: none;
    border-radius: 12px;
    padding: 11px 16px;
    margin: 0;
    color: #4b4660;
    font-size: 14px;
    font-weight: 500;
    outline: none;
    transition: background-color 140ms ease, border-color 140ms ease, box-shadow 140ms ease, color 140ms ease;
}

button.luni-nav-button:hover {
    background-color: rgba(111, 104, 216, 0.06);
    color: #1e1b2e;
}

button.luni-nav-button:active {
    background-color: rgba(111, 104, 216, 0.11);
}

button.luni-nav-button:checked {
    background-color: #eef0ff;
    border-color: #d9ddff;
    box-shadow: 0 2px 8px rgba(88, 99, 214, 0.10);
    color: #373d8c;
    font-weight: 600;
}

button.luni-nav-converter:checked {
    background-color: #eef0ff;
    border-color: #d9ddff;
    box-shadow: 0 2px 8px rgba(88, 99, 214, 0.10);
    color: #373d8c;
}

button.luni-nav-enhancer:checked {
    background-color: #fff0f4;
    border-color: #ffd6e2;
    box-shadow: 0 2px 8px rgba(214, 88, 128, 0.10);
    color: #8c2f4f;
}

button.luni-nav-resizer:checked {
    background-color: #edf9f3;
    border-color: #c9eedb;
    box-shadow: 0 2px 8px rgba(45, 168, 114, 0.10);
    color: #1f6b4b;
}

button.luni-nav-cropper:checked {
    background-color: #fff7e8;
    border-color: #fae2b6;
    box-shadow: 0 2px 8px rgba(217, 152, 46, 0.10);
    color: #855612;
}

button.luni-nav-button:focus-visible {
    outline: 2px solid rgba(111, 104, 216, 0.35);
    outline-offset: -2px;
}

/* Title bar & main area (shared #ffffff background, square controls) */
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
    color: #3b374d;
    border-radius: 0;
    min-width: 38px;
    min-height: 38px;
    padding: 0;
    margin: 0;
}

window.luni-window windowcontrols button:backdrop {
    background: transparent;
    color: rgba(59, 55, 77, 0.45);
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
    background-color: rgba(111, 104, 216, 0.08);
    color: #252236;
}

window.luni-window windowcontrols button:active {
    background-color: rgba(111, 104, 216, 0.15);
    color: #252236;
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
    padding: 6px 26px 26px 26px;
}

.luni-view-header {
    padding-bottom: 18px;
}

.luni-view-title {
    font-family: "Bricolage Grotesque", sans-serif;
    font-size: 23px;
    font-weight: 700;
    letter-spacing: -0.3px;
    color: #1e1b2e;
}

.luni-view-subtitle {
    font-size: 13px;
    color: #7c7791;
}

.luni-file-pill {
    background-color: #f4f2fc;
    border: 1px solid #e4dff7;
    border-radius: 999px;
    box-shadow: 0 1px 4px rgba(88, 78, 168, 0.06);
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 500;
    color: #49426b;
}

.luni-status-banner {
    border-radius: 12px;
    box-shadow: 0 2px 10px rgba(30, 27, 46, 0.05);
    padding: 10px 16px;
    margin-bottom: 16px;
    font-size: 13px;
    font-weight: 500;
}

.luni-status-banner.success {
    background-color: #edf9f2;
    border: 1px solid #c6ebd6;
    color: #1c613e;
}

.luni-status-banner.error {
    background-color: #fff0f2;
    border: 1px solid #f8cdd5;
    color: #982538;
}

/* Empty dropzone */
.luni-dropzone {
    background-color: #fcfbff;
    border: 2px dashed #dbd5f0;
    border-radius: 20px;
    box-shadow: 0 8px 28px rgba(72, 62, 128, 0.06);
    padding: 46px 60px;
    min-width: 380px;
    transition: background-color 150ms ease, border-color 150ms ease, box-shadow 150ms ease;
}

.luni-dropzone.drop-hover {
    background-color: #f2f4ff;
    border-color: #9aa7ff;
    box-shadow: 0 10px 30px rgba(96, 108, 224, 0.14);
}

.luni-dropzone-badge {
    background-color: #f0edff;
    border: 1px solid #e1dbff;
    border-radius: 999px;
    box-shadow: 0 4px 12px rgba(111, 104, 216, 0.10);
    padding: 16px;
    margin-bottom: 4px;
}

.luni-dropzone-icon {
    color: #6b63c9;
}

.luni-dropzone-title {
    font-size: 16px;
    font-weight: 600;
    color: #252236;
}

.luni-dropzone-hint {
    font-size: 12px;
    color: #827d96;
}

/* Active workspace */
.luni-canvas-frame {
    background-color: #f8f8fc;
    border: 1px solid #eceaf4;
    border-radius: 16px;
    box-shadow: 0 3px 14px rgba(30, 27, 46, 0.04);
    padding: 14px;
}

.luni-meta-bar {
    padding: 2px 4px;
}

.luni-meta-text {
    font-size: 12px;
    color: #7c7791;
}

.luni-meta-accent {
    background-color: #f4f2fc;
    border: 1px solid #e6e1f7;
    border-radius: 999px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 600;
    color: #443d70;
}

.luni-inspector {
    background-color: #fcfcfe;
    border: 1px solid #ebe8f4;
    border-radius: 16px;
    box-shadow: 0 4px 18px rgba(30, 27, 46, 0.05);
    padding: 18px;
}

.luni-field-label {
    font-size: 13px;
    font-weight: 600;
    color: #2d2942;
}

.luni-sub-label {
    font-size: 12px;
    font-weight: 500;
    color: #746f88;
}

.luni-field-value {
    background-color: #f3f1fb;
    border: 1px solid #e6e2f6;
    border-radius: 999px;
    padding: 2px 9px;
    font-size: 11px;
    font-weight: 600;
    color: #4f4880;
}

.luni-helper-note {
    font-size: 12px;
    color: #7a5c1d;
    background-color: #fff9eb;
    border: 1px solid #f5e5bd;
    border-radius: 10px;
    padding: 9px 11px;
}

.luni-divider {
    background-color: #ece9f5;
    min-height: 1px;
    margin: 4px 0;
}

/* Soft pastel form controls */
.luni-inspector scale trough {
    background-color: #eae6f5;
    border: none;
    border-radius: 999px;
    min-height: 6px;
}

.luni-inspector scale highlight {
    background-color: #8d86e8;
    border: none;
    border-radius: 999px;
}

.luni-inspector scale slider {
    background-color: #ffffff;
    background-image: none;
    border: 2px solid #7d75df;
    border-radius: 999px;
    min-width: 16px;
    min-height: 16px;
    box-shadow: 0 2px 6px rgba(86, 77, 176, 0.22);
}

.luni-inspector scale slider:hover {
    border-color: #655cd4;
    box-shadow: 0 2px 8px rgba(86, 77, 176, 0.32);
}

.luni-inspector switch {
    background-color: #e5e1f2;
    border: 1px solid #d8d3ea;
    border-radius: 999px;
    min-width: 42px;
    min-height: 24px;
    box-shadow: none;
}

.luni-inspector switch:checked {
    background-color: #8d86e8;
    border-color: #7b73df;
}

.luni-inspector switch slider {
    background-color: #ffffff;
    background-image: none;
    border: none;
    border-radius: 999px;
    min-width: 18px;
    min-height: 18px;
    margin: 2px;
    box-shadow: 0 1px 4px rgba(30, 27, 46, 0.16);
}

.luni-inspector spinbutton {
    background-color: #ffffff;
    border: 1px solid #e4e0f0;
    border-radius: 10px;
    box-shadow: 0 1px 3px rgba(30, 27, 46, 0.04);
    color: #252236;
}

.luni-inspector spinbutton:focus-within {
    border-color: #a9a1f0;
    box-shadow: 0 0 0 3px rgba(141, 134, 232, 0.18);
}

.luni-inspector dropdown > button {
    background-color: #ffffff;
    background-image: none;
    border: 1px solid #e4e0f0;
    border-radius: 10px;
    box-shadow: 0 1px 4px rgba(30, 27, 46, 0.04);
    color: #252236;
    padding: 7px 12px;
}

.luni-inspector dropdown > button:hover {
    background-color: #f8f6fd;
    border-color: #d4ceec;
}

/* Buttons */
button.luni-primary-btn {
    background-color: #6f68d8;
    background-image: none;
    color: #ffffff;
    border: 1px solid #635bcc;
    border-radius: 11px;
    box-shadow: 0 3px 10px rgba(111, 104, 216, 0.24);
    padding: 10px 18px;
    font-size: 13px;
    font-weight: 600;
    outline: none;
    transition: background-color 140ms ease, box-shadow 140ms ease;
}

button.luni-primary-btn:hover {
    background-color: #6159cc;
    border-color: #554dc0;
    box-shadow: 0 4px 14px rgba(111, 104, 216, 0.30);
}

button.luni-primary-btn:active {
    background-color: #534bbf;
    box-shadow: 0 1px 4px rgba(111, 104, 216, 0.22);
}

button.luni-secondary-btn {
    background-color: #ffffff;
    background-image: none;
    color: #312d47;
    border: 1px solid #e3dfef;
    border-radius: 11px;
    box-shadow: 0 1px 4px rgba(30, 27, 46, 0.05);
    padding: 8px 15px;
    font-size: 13px;
    font-weight: 500;
    outline: none;
    transition: background-color 140ms ease, border-color 140ms ease, box-shadow 140ms ease;
}

button.luni-secondary-btn:hover {
    background-color: #f7f5fc;
    border-color: #d4ceeb;
    box-shadow: 0 2px 6px rgba(88, 78, 168, 0.08);
}

button.luni-secondary-btn:active {
    background-color: #efecf9;
}

button.luni-chip-btn {
    background-color: #ffffff;
    background-image: none;
    color: #46415c;
    border: 1px solid #e5e1f1;
    border-radius: 10px;
    box-shadow: 0 1px 3px rgba(30, 27, 46, 0.04);
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 500;
    outline: none;
    transition: background-color 140ms ease, border-color 140ms ease, color 140ms ease;
}

button.luni-chip-btn:hover {
    background-color: #f5f3fc;
    border-color: #d5cfec;
    color: #252236;
}

button.luni-chip-btn:checked {
    background-color: #ece8ff;
    border-color: #c8bfff;
    box-shadow: 0 2px 6px rgba(111, 104, 216, 0.14);
    color: #3a3180;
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
            button.add_css_class(f"luni-nav-{option.lower()}")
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

        version_label = Gtk.Label(label=f"Software version {APP_VERSION}")
        version_label.set_xalign(0.0)
        version_label.add_css_class("luni-sidebar-version")
        sidebar.append(version_label)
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
