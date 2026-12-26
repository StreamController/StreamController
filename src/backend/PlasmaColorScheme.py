"""
This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
any later version.

This programm comes with ABSOLUTELY NO WARRANTY!

You should have received a copy of the GNU General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.
"""
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from loguru import logger as log


class PlasmaColorScheme:
    """
    Applies the color scheme of Plasma to the app.

    From the desktop libadwaita only takes the light/dark preference and the closest match out of
    its own accent colors. Plasma publishes the whole scheme through the settings portal, which
    also works inside the Flatpak. On other desktops the portal doesn't have these settings and the
    app keeps the Adwaita colors.
    """
    NAMESPACE = "org.kde.kdeglobals."

    # libadwaita color: (group, key) of the Plasma color scheme
    ACCENT_COLORS = {
        "accent_bg_color": ("Selection", "BackgroundNormal"),
        "accent_fg_color": ("Selection", "ForegroundNormal"),
    }
    # Only usable if the scheme is as dark as the app, which might be forced to dark
    SURFACE_COLORS = {
        "accent_color": ("Window", "DecorationFocus"),
        "window_bg_color": ("Window", "BackgroundNormal"),
        "window_fg_color": ("Window", "ForegroundNormal"),
        "dialog_fg_color": ("Window", "ForegroundNormal"),
        "popover_fg_color": ("Window", "ForegroundNormal"),
        "headerbar_bg_color": ("Header", "BackgroundNormal"),
        "headerbar_fg_color": ("Header", "ForegroundNormal"),
        "sidebar_bg_color": ("Header", "BackgroundNormal"),
        "sidebar_fg_color": ("Header", "ForegroundNormal"),
        "view_bg_color": ("View", "BackgroundNormal"),
        "view_fg_color": ("View", "ForegroundNormal"),
    }
    # Plasma schemes have no counterpart for these, so keep their distance to the other colors
    DERIVED_COLORS = """
@define-color dialog_bg_color mix(@window_bg_color, white, 0.1);
@define-color popover_bg_color mix(@window_bg_color, white, 0.1);
@define-color sidebar_backdrop_color mix(@sidebar_bg_color, @window_bg_color, 0.5);
"""

    def __init__(self, style_manager: Adw.StyleManager):
        self.style_manager = style_manager
        self.groups: dict[str, dict[str, str]] = {}
        self.portal: Gio.DBusProxy = None

        self.css_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.style_manager.connect("notify::dark", self.update)

        Gio.DBusProxy.new_for_bus(Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_LOAD_PROPERTIES, None,
                                  "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                                  "org.freedesktop.portal.Settings", None, self.on_portal_ready)

    def on_portal_ready(self, _source, result) -> None:
        try:
            self.portal = Gio.DBusProxy.new_for_bus_finish(result)
        except GLib.Error as e:
            log.warning(f"Could not connect to the settings portal: {e.message}")
            return
        self.portal.connect("g-signal", self.on_portal_signal)
        self.read()

    def on_portal_signal(self, _proxy, _sender, signal: str, parameters: GLib.Variant) -> None:
        if signal == "SettingChanged" and parameters.unpack()[0].startswith(self.NAMESPACE):
            self.read()

    def read(self) -> None:
        self.portal.call("ReadAll", GLib.Variant("(as)", ([self.NAMESPACE + "*"],)),
                         Gio.DBusCallFlags.NONE, -1, None, self.on_read)

    def on_read(self, portal: Gio.DBusProxy, result) -> None:
        try:
            settings = portal.call_finish(result).unpack()[0]
        except GLib.Error as e:
            log.warning(f"Could not read the color scheme from the settings portal: {e.message}")
            return
        prefix = self.NAMESPACE + "Colors:"
        self.groups = {name.removeprefix(prefix): colors for name, colors in settings.items() if name.startswith(prefix)}
        self.update()

    def get_color(self, group: str, key: str) -> Gdk.RGBA:
        """
        returns None if the scheme doesn't have this color
        """
        # Older schemes have no colors for the header, Plasma uses the ones of the window then
        value = self.groups.get(group, self.groups.get("Window", {})).get(key, "")
        color = Gdk.RGBA()
        # KConfig stores "r,g,b", "r,g,b,a" or "#rrggbb"
        if color.parse(value if value.startswith("#") else f"rgb({','.join(value.split(',')[:3])})"):
            return color

    def is_scheme_dark(self) -> bool:
        background = self.get_color("Window", "BackgroundNormal")
        foreground = self.get_color("Window", "ForegroundNormal")
        if None in (background, foreground):
            return None
        return sum((background.red, background.green, background.blue)) < sum((foreground.red, foreground.green, foreground.blue))

    def get_css(self) -> str:
        colors = dict(self.ACCENT_COLORS)
        css = ""
        if self.is_scheme_dark() == self.style_manager.get_dark():
            colors.update(self.SURFACE_COLORS)
            css = self.DERIVED_COLORS

        for name, (group, key) in colors.items():
            color = self.get_color(group, key)
            if color is not None:
                css += f"@define-color {name} {color.to_string()};\n"
        if css:
            # Unlike the other variables, libadwaita doesn't take this one from the color of the same name
            css += ":root { --accent-color: @accent_color; }\n"
        return css

    def update(self, *args) -> None:
        self.css_provider.load_from_string(self.get_css())
