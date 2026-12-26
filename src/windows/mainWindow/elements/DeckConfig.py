"""
Author: Core447
Year: 2024

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
any later version.

This programm comes with ABSOLUTELY NO WARRANTY!

You should have received a copy of the GNU General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.
"""
# Import gtk modules
import threading
import gi

from src.backend.DeckManagement.InputIdentifier import Input


gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, Gdk

# Import own modules
from src.windows.mainWindow.elements.KeyGrid import KeyGrid
from src.windows.mainWindow.DeckPlus.ScreenBar import ScreenBar
from src.windows.mainWindow.DeckPlus.DialBox import DialBox
from src.windows.mainWindow.DeckNeo.ScreenRow import ScreenRow as NeoScreenRow
from src.windows.mainWindow.elements.DeckGeometry import get_density, get_input_rects

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from src.windows.mainWindow.elements.PageSettingsPage import PageSettingsPage

class DeckConfig(Gtk.Fixed):
    """
    A preview of the deck: everything has the size and the place it has on the real one
    """
    def __init__(self, page_settings_page: "PageSettingsPage"):
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.page_settings_page = page_settings_page

        self.active_widget = None
        self.screenbar = None
        self.screen_row = None
        self.monitor = None
        self.build()

        self.connect("realize", self.on_realize)
        self.connect("unrealize", self.on_unrealize)
        self.connect("notify::scale-factor", self.place_inputs)

    def build(self):
        # Add key grid
        self.grid = KeyGrid(self.page_settings_page.deck_controller, self.page_settings_page)
        self.put(self.grid, 0, 0)

        if self.page_settings_page.deck_controller.deck.is_touch():
            self.screenbar = ScreenBar(self.page_settings_page, Input.Touchscreen("sd-plus"))
            self.put(self.screenbar, 0, 0)
        elif self.page_settings_page.deck_controller.has_screen():
            self.screen_row = NeoScreenRow(self.page_settings_page)
            self.screenbar = self.screen_row.screenbar
            self.put(self.screen_row, 0, 0)

        self.dial_box = DialBox(self.page_settings_page.deck_controller, self.page_settings_page)
        self.put(self.dial_box, 0, 0)

        self.place_inputs()

        self.update_sticky_markers()

    def get_input_widgets(self) -> list[Gtk.Widget]:
        """All widgets standing for one input of the deck - each of them holds an identifier"""
        widgets: list[Gtk.Widget] = []

        for column in self.grid.buttons:
            widgets.extend(button for button in column if button is not None)

        if self.screenbar is not None:
            widgets.append(self.screenbar)

        if self.screen_row is not None:
            widgets.extend(self.screen_row.touch_keys)

        widgets.extend(self.dial_box.dials)

        return widgets

    def update_sticky_markers(self) -> None:
        """
        Dims the inputs that this screen is not about: the ones that are not sticky while the
        sticky actions editor is open, and the sticky ones everywhere else. They stay
        selectable - the sidebar explains why they can not be configured here. Opacity
        instead of a css class because the input widgets replace their whole class list when
        they get selected.
        """
        deck_controller = self.page_settings_page.deck_controller
        editing = deck_controller.is_sticky_editing()

        for widget in self.get_input_widgets():
            sticky = deck_controller.is_input_sticky(widget.identifier)

            # In the editor the sticky inputs are the point, on a normal page the others are
            widget.set_opacity(1 if sticky == editing else 0.35)

    def get_screen_child(self) -> Gtk.Widget:
        """The child holding the screen - on the Neo it also holds the touch keys next to it"""
        if self.screen_row is not None:
            return self.screen_row
        return self.screenbar

    def rebuild_for_rotation(self):
        """Re-create the parts, their number of rows and columns depends on the rotation."""
        # Whatever was selected is about to be destroyed
        self.active_widget = None

        for child in [self.grid, self.get_screen_child(), self.dial_box]:
            if child is not None:
                self.remove(child)

        self.screenbar = None
        self.screen_row = None
        self.build()

    def place_inputs(self, *args) -> None:
        """Give every input the size and the place it has on the real deck"""
        rects = get_input_rects(self.page_settings_page.deck_controller.deck, get_density(self.monitor))

        inputs: dict[Gtk.Fixed, list[Gtk.Widget]] = {}
        for widget in self.get_input_widgets():
            parent = widget.get_parent()
            if widget.identifier in rects:
                rect = rects[widget.identifier]
                widget.set_display_size(rect.width, rect.height)
                inputs.setdefault(parent, []).append(widget)
            elif parent is not None:
                # The deck has no key in this place
                parent.remove(widget)

        for parent, widgets in inputs.items():
            left = top = 0
            if parent is not self:
                left = min(rects[widget.identifier].x for widget in widgets)
                top = min(rects[widget.identifier].y for widget in widgets)
                self.move(parent, left, top)
            for widget in widgets:
                # This also moves the frame around the display, but that is the same for all of them
                parent.move(widget, rects[widget.identifier].x - left, rects[widget.identifier].y - top)

    def on_realize(self, widget) -> None:
        self.surface = self.get_native().get_surface()
        self.surface_handlers = [self.surface.connect("enter-monitor", self.update_monitor),
                                 self.surface.connect("leave-monitor", self.update_monitor)]
        self.update_monitor()

    def on_unrealize(self, widget) -> None:
        for handler in self.surface_handlers:
            self.surface.disconnect(handler)
        self.set_monitor(None)

    def update_monitor(self, *args) -> None:
        """Follow the window to another monitor, a mm can have a different number of pixels there"""
        display = self.get_display()
        # Not on any monitor before it is shown for the first time
        self.set_monitor(display.get_monitor_at_surface(self.surface) or display.get_monitors().get_item(0))
        self.place_inputs()

    def set_monitor(self, monitor: Gdk.Monitor | None) -> None:
        if self.monitor is not None:
            self.monitor.disconnect(self.monitor_handler)
        self.monitor = monitor
        if monitor is not None:
            # Changes with the resolution and the scale
            self.monitor_handler = monitor.connect("notify::geometry", self.place_inputs)
