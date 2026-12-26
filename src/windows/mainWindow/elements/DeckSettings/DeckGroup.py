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
import os
import gi

from GtkHelper.GtkHelper import better_disconnect, let_user_select_folder
from GtkHelper.MediaSourceControls import DEFAULT_INTERVAL, SOURCE_FILE, SOURCE_FOLDER, PlainMediaSourceControls
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib

# Import Python modules
import cv2
import threading
from loguru import logger as log
from math import floor
from time import sleep

# Import globals
import globals as gl

# Import own modules
from src.backend.DeckManagement.ImageHelpers import image2pixbuf, is_transparent

class DeckGroup(Adw.PreferencesGroup):
    def __init__(self, settings_page):
        super().__init__(title=gl.lm.get("deck.deck-group.title"), description=gl.lm.get("deck.deck-group.description"))
        self.deck_serial_number = settings_page.deck_serial_number

        self.brightness = Brightness(settings_page, self.deck_serial_number)
        self.screensaver = Screensaver(settings_page, self.deck_serial_number)
        self.rotation = Rotation(settings_page, self.deck_serial_number)

        self.add(self.brightness)
        self.add(self.screensaver)
        self.add(self.rotation)


class Rotation(Adw.PreferencesRow):
    def __init__(self, settings_page: "PageSettings", deck_serial_number, **kwargs):
        super().__init__()
        self.settings_page = settings_page
        self.deck_serial_number = deck_serial_number
        self.build()

        self.load_default()
        self.connect("map", self.load_default)

    def build(self):
        self.main_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, hexpand=True,
                                margin_start=15, margin_end=15, margin_top=15, margin_bottom=15)
        self.set_child(self.main_box)

        self.rotation_label = Gtk.Label(label=gl.lm.get("deck.deck-group.rotation"), hexpand=True, xalign=0)
        self.main_box.append(self.rotation_label)

        self.toggle_group = Adw.ToggleGroup()
        self.main_box.append(self.toggle_group)

        self.toggle_0 = Adw.Toggle(label="0°", name="0")
        self.toggle_group.add(self.toggle_0)

        self.toggle_90 = Adw.Toggle(label="90°", name="90")
        self.toggle_group.add(self.toggle_90)

        self.toggle_180 = Adw.Toggle(label="180°", name="180")
        self.toggle_group.add(self.toggle_180)

        self.toggle_270 = Adw.Toggle(label="270°", name="270")
        self.toggle_group.add(self.toggle_270)


        self.toggle_group.connect("notify::active", self.on_value_changed)

    def on_value_changed(self, _, __):
        GLib.idle_add(self.on_value_changed_idle)

    def on_value_changed_idle(self):
        rot = int(self.toggle_group.get_active_name())

        deck_settings = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        deck_settings["rotation"] = rot
        gl.settings_manager.save_deck_settings(self.deck_serial_number, deck_settings)

        self.settings_page.deck_controller.set_rotation(rot)

    def load_default(self, *args):
        # better_disconnect takes the handler, not the signal name - passing the name
        # silently did nothing, so this stacked up another connection on every map
        better_disconnect(self.toggle_group, self.on_value_changed)

        rot = gl.settings_manager.get_deck_settings(self.deck_serial_number).get("rotation", 0)
        self.toggle_group.set_active_name(str(rot))

        self.toggle_group.connect("notify::active", self.on_value_changed)


class Brightness(Adw.PreferencesRow):
    def __init__(self, settings_page: "PageSettings", deck_serial_number, **kwargs):
        super().__init__()
        self.settings_page = settings_page
        self.deck_serial_number = deck_serial_number
        self.build()

        """
        To save performance and memory, we only load the thumbnail when the user sees the row
        """
        self.on_map_tasks: list = []
        self.connect("map", self.on_map)

        self.load_default()
        self.scale.connect("value-changed", self.on_value_changed)

    def on_map(self, widget):
        for f in self.on_map_tasks:
            f()
        self.on_map_tasks.clear()

    def build(self):
        self.main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True,
                                margin_start=15, margin_end=15, margin_top=15, margin_bottom=15)
        self.set_child(self.main_box)

        self.label = Gtk.Label(label=gl.lm.get("deck.deck-group.brightness"), hexpand=True, xalign=0)
        self.main_box.append(self.label)

        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, min=0, max=100, step=1)
        self.scale.set_draw_value(True)
        self.main_box.append(self.scale)

    def on_value_changed(self, scale):
        GLib.idle_add(self.on_value_changed_idle, scale)

    def on_value_changed_idle(self, scale):
        value = round(scale.get_value())

        # Update and save brightness in deck settings
        settings_manager = gl.settings_manager
        deck_settings = settings_manager.get_deck_settings(self.deck_serial_number)
        deck_settings.setdefault("brightness", {})["value"] = value
        settings_manager.save_deck_settings(self.deck_serial_number, deck_settings)

        # Check if brightness is overwritten by the current page
        page_dict = self.settings_page.deck_controller.active_page.dict
        overwrite = page_dict.get("settings", {}).get("brightness", {}).get("overwrite", False)

        # Apply brightness if not overwritten
        if not overwrite:
            self.settings_page.deck_controller.set_brightness(value)

    def load_default(self):
        if not self.get_mapped():
            self.on_map_tasks.clear()
            self.on_map_tasks.append(lambda: self.load_default())
            return
        
        original_values = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        
        # Set defaut values 
        original_values.setdefault("brightness", {})
        brightness = original_values["brightness"].setdefault("value", 50)

        # Save if changed
        if original_values != gl.settings_manager.get_deck_settings(self.deck_serial_number):
            gl.settings_manager.save_deck_settings(self.deck_serial_number, original_values)

        # Update ui
        self.scale.set_value(brightness)


class Screensaver(Adw.PreferencesRow):
    def __init__(self, settings_page: "PageSettings", deck_serial_number, **kwargs):
        super().__init__()
        self.settings_page = settings_page
        self.deck_serial_number = deck_serial_number
        self.build()

        """
        To save performance and memory, we only load the thumbnail when the user sees the row
        """
        self.on_map_tasks: list = []
        self.connect("map", self.on_map)

        self.load_defaults()

    def on_map(self, widget):
        for f in self.on_map_tasks:
            f()
        self.on_map_tasks.clear()
    
    def build(self):
        self.main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True,
                                margin_start=15, margin_end=15, margin_top=15, margin_bottom=15)
        self.set_child(self.main_box)

        self.enable_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, hexpand=True)
        self.main_box.append(self.enable_box)

        self.enable_label = Gtk.Label(label=gl.lm.get("deck.deck-group.enable-screensaver"), hexpand=True, xalign=0)
        self.enable_box.append(self.enable_label)

        self.enable_switch = Gtk.Switch()
        self.enable_box.append(self.enable_switch)

        self.config_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, visible=False)
        self.main_box.append(self.config_box)

        self.config_box.append(Gtk.Separator(hexpand=True, margin_top=10, margin_bottom=10))

        self.time_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, hexpand=True)
        self.config_box.append(self.time_box)

        self.time_label = Gtk.Label(label=gl.lm.get("screensaver-delay"), hexpand=True, xalign=0)
        self.time_box.append(self.time_label)

        self.time_spinner = Gtk.SpinButton.new_with_range(1, 24*60, 1)
        self.time_box.append(self.time_spinner)

        self.media_source = PlainMediaSourceControls()
        self.media_source.source_widget.set_margin_top(15)
        self.config_box.append(self.media_source.source_widget)

        self.media_selector_label = Gtk.Label(label=gl.lm.get("deck.deck-group.media-to-show"), hexpand=True, xalign=0)
        self.config_box.append(self.media_selector_label)

        self.media_selector_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.CENTER, margin_bottom=15)
        self.config_box.append(self.media_selector_box)

        self.media_selector_button = Gtk.Button(label=gl.lm.get("deck.deck-group.media-select-label"), css_classes=["page-settings-media-selector"])
        self.media_selector_box.append(self.media_selector_button)

        self.media_selector_box.append(self.media_source.folder_label)

        self.config_box.append(self.media_source.interval_widget)

        self.progress_bar = Gtk.ProgressBar(hexpand=True, margin_top=10, text=gl.lm.get("background.processing"), fraction=0, show_text=True, visible=False)
        self.config_box.append(self.progress_bar)

        self.media_selector_image = Gtk.Image() # Will be bound to the button by self.set_thumbnail()

        self.loop_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, hexpand=True, margin_bottom=15)
        self.config_box.append(self.loop_box)

        self.loop_label = Gtk.Label(label=gl.lm.get("deck.deck-group.media-loop"), hexpand=True, xalign=0)
        self.loop_box.append(self.loop_label)

        self.loop_switch = Gtk.Switch()
        self.loop_box.append(self.loop_switch)

        self.fps_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, hexpand=True)
        self.config_box.append(self.fps_box)

        self.fps_label = Gtk.Label(label=gl.lm.get("deck.deck-group.media-fps"), hexpand=True, xalign=0)
        self.fps_box.append(self.fps_label)

        self.fps_spinner = Gtk.SpinButton.new_with_range(1, 30, 1)
        self.fps_box.append(self.fps_spinner)

        self.brightness_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        self.config_box.append(self.brightness_box)

        self.brightness_label = Gtk.Label(label=gl.lm.get("deck.deck-group.brightness"), hexpand=True, xalign=0)
        self.brightness_box.append(self.brightness_label)

        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, min=0, max=100, step=1)
        self.brightness_box.append(self.scale)

        self.connect_signals()

    def connect_signals(self) -> None:
        self.enable_switch.connect("state-set", self.on_toggle_enable)
        self.time_spinner.connect("value-changed", self.on_change_time)
        self.media_source.connect_signals(self.on_change_source, self.on_change_interval)
        self.media_selector_button.connect("clicked", self.on_choose_image)
        self.loop_switch.connect("state-set", self.on_toggle_loop)
        self.fps_spinner.connect("value-changed", self.on_change_fps)
        self.scale.connect("value-changed", self.on_change_brightness)

    def disconnect_signals(self) -> None:
        self.enable_switch.disconnect_by_func(self.on_toggle_enable)
        self.time_spinner.disconnect_by_func(self.on_change_time)
        self.media_source.disconnect_signals(self.on_change_source, self.on_change_interval)
        self.media_selector_button.disconnect_by_func(self.on_choose_image)
        self.loop_switch.disconnect_by_func(self.on_toggle_loop)
        self.fps_spinner.disconnect_by_func(self.on_change_fps)
        self.scale.disconnect_by_func(self.on_change_brightness)

    def load_defaults(self):
        self.disconnect_signals()
        original_values = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        
        # Set defaut values 
        original_values.setdefault("screensaver", {})
        enable = original_values["screensaver"].setdefault("enable", False)
        original_values["screensaver"].setdefault("media-path", None)
        loop = original_values["screensaver"].setdefault("loop", False)
        fps = original_values["screensaver"].setdefault("fps", 30)
        time = original_values["screensaver"].setdefault("time-delay", 5)
        brightness = original_values["screensaver"].setdefault("brightness", 30)
        source = original_values["screensaver"].setdefault("source", SOURCE_FILE)
        original_values["screensaver"].setdefault("folder-path", "")
        interval = original_values["screensaver"].setdefault("rotation-interval", DEFAULT_INTERVAL)

        # Save if changed
        if original_values != gl.settings_manager.get_deck_settings(self.deck_serial_number):
            gl.settings_manager.save_deck_settings(self.deck_serial_number, original_values)

        # Update ui
        self.enable_switch.set_active(enable)
        self.config_box.set_visible(enable)
        self.time_spinner.set_value(time)
        self.loop_switch.set_active(loop)
        self.fps_spinner.set_value(fps)
        self.scale.set_value(brightness)
        self.media_source.set_interval(interval)
        self.media_source.set_source(source)
        self.update_source_ui()

        self.connect_signals()

    def get_source(self) -> str:
        return self.media_source.get_source()

    def update_source_ui(self):
        """Show the widgets belonging to the selected source and preview it."""
        settings = gl.settings_manager.get_deck_settings(self.deck_serial_number).get("screensaver", {})

        self.set_thumbnail(self.media_source.update_for(
            source=self.get_source(),
            folder_path=settings.get("folder-path", ""),
            media_path=settings.get("media-path", None),
        ))

    def on_change_source(self, *args):
        config = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        config.setdefault("screensaver", {})
        config["screensaver"]["source"] = self.get_source()
        # Save
        gl.settings_manager.save_deck_settings(self.deck_serial_number, config)

        self.update_source_ui()
        self.reload_screensaver()

    def on_change_interval(self, *args):
        config = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        config.setdefault("screensaver", {})
        config["screensaver"]["rotation-interval"] = self.media_source.get_interval()
        # Save
        gl.settings_manager.save_deck_settings(self.deck_serial_number, config)

        self.reload_screensaver()

    def update_folder(self, folder_path):
        config = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        config.setdefault("screensaver", {})
        config["screensaver"]["folder-path"] = folder_path
        # Save
        gl.settings_manager.save_deck_settings(self.deck_serial_number, config)

        self.update_source_ui()
        self.reload_screensaver()

    def reload_screensaver(self):
        deck_controller = self.settings_page.deck_controller
        deck_controller.load_screensaver(deck_controller.active_page)

    def on_toggle_enable(self, toggle_switch, state):
        config = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        config.setdefault("screensaver", {})
        config["screensaver"]["enable"] = state
        # Save
        gl.settings_manager.save_deck_settings(self.deck_serial_number, config)
        # Update enable if not overwritten by the active page
        active_page = self.settings_page.deck_controller.active_page
        active_page.dict.setdefault("screensaver", {})
        if not active_page.dict.get("screensaver", {}).get("overwrite", False):
            self.settings_page.deck_controller.screen_saver.set_enable(state)

        self.config_box.set_visible(state)

    def on_toggle_loop(self, toggle_switch, state):
        config = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        config.setdefault("screensaver", {})
        config["screensaver"]["loop"] = state
        # Save
        gl.settings_manager.save_deck_settings(self.deck_serial_number, config)

        # Update loop if not overwritten by the active page
        active_page = self.settings_page.deck_controller.active_page
        if not active_page.dict["screensaver"]["overwrite"]:
            self.settings_page.deck_controller.screen_saver.set_loop(state)

    def on_change_fps(self, spinner):
        config = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        config.setdefault("screensaver", {})
        config["screensaver"]["fps"] = spinner.get_value_as_int()
        # Save
        gl.settings_manager.save_deck_settings(self.deck_serial_number, config)
        # Update fps if not overwritten by the active page
        active_page = self.settings_page.deck_controller.active_page
        if not active_page.dict["screensaver"]["overwrite"]:
            self.settings_page.deck_controller.screen_saver.set_fps(spinner.get_value_as_int())

    def on_change_time(self, spinner):
        config = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        config.setdefault("screensaver", {})
        config["screensaver"]["time-delay"] = round(spinner.get_value_as_int())
        # Save
        gl.settings_manager.save_deck_settings(self.deck_serial_number, config)
        # Update time if not overwritten by the active page
        active_page = self.settings_page.deck_controller.active_page
        if not active_page.dict["screensaver"]["overwrite"]:
            self.settings_page.deck_controller.screen_saver.set_time(round(spinner.get_value_as_int()))

    def on_change_brightness(self, scale):
        config = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        config.setdefault("screensaver", {})
        config["screensaver"]["brightness"] = scale.get_value()
        # Save
        gl.settings_manager.save_deck_settings(self.deck_serial_number, config)
        # Update brightness if not overwritten by the active page
        active_page = self.settings_page.deck_controller.active_page
        active_page.dict.setdefault("screensaver", {})
        if not active_page.dict["screensaver"]["overwrite"]:
            self.settings_page.deck_controller.screen_saver.set_brightness(scale.get_value())

    def set_thumbnail(self, file_path):
        if file_path in [None, ""] or not os.path.isfile(file_path):
            self.media_selector_button.set_label(gl.lm.get("deck.deck-group.media-select-label"))
            return
        image = gl.media_manager.get_thumbnail(file_path)
        pixbuf = image2pixbuf(image)
        self.media_selector_image.pixbuf = None
        del self.media_selector_image.pixbuf
        self.media_selector_image.set_from_pixbuf(pixbuf)
        self.media_selector_button.set_child(self.media_selector_image)

    def on_choose_image(self, button):
        settings = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        settings.setdefault("screensaver", {})

        if self.get_source() == SOURCE_FOLDER:
            let_user_select_folder(callback=self.update_folder, initial_folder=settings["screensaver"].setdefault("folder-path", ""), parent=self.get_root())
            return

        media_path = settings["screensaver"].get("media-path", None)

        gl.app.let_user_select_asset(default_path=media_path, callback_func=self.update_image)

    def update_image(self, image_path):
        self.set_thumbnail(image_path)
        settings = gl.settings_manager.get_deck_settings(self.deck_serial_number)
        settings.setdefault("screensaver", {})
        settings["screensaver"]["media-path"] = image_path
        gl.settings_manager.save_deck_settings(self.deck_serial_number, settings)

        deck_controller = self.settings_page.deck_controller
        deck_controller.load_screensaver(deck_controller.active_page)