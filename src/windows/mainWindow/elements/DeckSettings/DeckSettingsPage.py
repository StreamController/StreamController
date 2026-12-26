"""
Author: Core447
Year: 2023

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
any later version.

This programm comes with ABSOLUTELY NO WARRANTY!

You should have received a copy of the GNU General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.
"""
# Import gtk modules
import gi

from GtkHelper.GtkHelper import BackButton
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw

# Import Python modules 
from loguru import logger as log

# Import own modules
from src.windows.mainWindow.elements.DeckSettings.GeneralGroup import GeneralGroup
from src.windows.mainWindow.elements.DeckSettings.DeckGroup import DeckGroup
from src.windows.mainWindow.elements.DeckSettings.BackgroundGroup import BackgroundGroup
from src.windows.mainWindow.elements.DeckSettings.FakeDeckGroup import FakeDeckGroup

# Import globals
import globals as gl

class DeckSettingsPage(Gtk.Overlay):
    def __init__(self, deck_stack_child, deck_controller, **kwargs):
        super().__init__(hexpand=True, vexpand=True,
                         margin_start=50, margin_end=50,
                         margin_top=0, margin_bottom=50, **kwargs)
        self.deck_stack_child = deck_stack_child
        self.deck_controller = deck_controller
        self.deck_serial_number = deck_controller.deck.get_serial_number()
        self.build()
        self.add_sticky_actions_button()
        if self.deck_controller.active_page == None:
            # TODO: Fix: Error not showing up
            self.show_no_page_error()
            return

    def build(self):
        self.main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        self.set_child(self.main_box)

        ## Main area
        self.scrolled_window = Gtk.ScrolledWindow(hexpand=True, vexpand=True, margin_top=50)
        self.main_box.append(self.scrolled_window)

        self.clamp = Adw.Clamp()
        self.scrolled_window.set_child(self.clamp)

        # The margin lets the last settings scroll clear of the floating sticky actions button
        self.clamp_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, margin_bottom=80)
        self.clamp.set_child(self.clamp_box)
        
        self.general_group = GeneralGroup(self)
        self.clamp_box.append(self.general_group)

        self.settings_group = DeckGroup(self)
        self.clamp_box.append(self.settings_group)

        self.background_group = BackgroundGroup(self)
        self.clamp_box.append(self.background_group)

        self.fake_deck_group = FakeDeckGroup(self)
        # self.clamp_box.append(self.fake_deck_group)
        self.fake_deck_group.set_visible(False) # Not stable enough to be shown #FIXME

        ## Hide the fake deck group if own deck is not fake
        deck = self.deck_controller.deck
        fake = False
        if hasattr(deck, "is_fake"):
            fake = deck.is_fake

        self.fake_deck_group.set_visible(fake)

        self.serial_number_label = Gtk.Label(label=f"Serial: {self.deck_controller.serial_number()}", margin_top=20, css_classes=["dim-label"], selectable=False, sensitive=False)
        self.clamp_box.append(self.serial_number_label)

    def add_sticky_actions_button(self):
        """
        Floating pill button opening the sticky actions editor. Added outside of build()
        because that one runs again when the page gets rebuilt.
        """
        self.sticky_actions_button = Gtk.Button(css_classes=["suggested-action", "pill"],
                                                halign=Gtk.Align.END, valign=Gtk.Align.END,
                                                margin_end=20, margin_bottom=20,
                                                tooltip_text=gl.lm.get("deck.sticky-actions.button.tooltip"))
        self.sticky_actions_button.set_child(Adw.ButtonContent(icon_name="view-pin-symbolic",
                                                               label=gl.lm.get("deck.sticky-actions.button")))
        self.sticky_actions_button.connect("clicked", self.on_sticky_actions_button_click)
        self.add_overlay(self.sticky_actions_button)

    def on_sticky_actions_button_click(self, button):
        self.deck_stack_child.enter_sticky_mode()

    def on_open_page_settings_button_click(self, button):
        self.deck_stack_child.set_visible_child_name("page-settings")

    def show_no_page_error(self):
        self.clear()
        self.error_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.main_box.append(self.error_box)

        self.error_label = Gtk.Label(label="No page selected for this deck")
        self.error_box.append(self.error_label)

        # TODO: Do this automatically on page change
        self.retry_button = Gtk.Button(label="Retry")
        self.retry_button.connect("clicked", self.on_retry_button_click)
        self.error_box.append(self.retry_button)

    def on_retry_button_click(self, button):
        if self.deck_controller.active_page == None:
            return
        
        self.clear()
        self.build()

    def clear(self):
        while self.main_box.get_first_child() is not None:
            self.main_box.remove(self.main_box.get_first_child())