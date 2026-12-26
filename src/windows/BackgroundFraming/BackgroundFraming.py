"""
Author: Core447
Year: 2026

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
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, Gdk, GLib, Graphene, Gsk

# Import Python modules
from math import log2
from PIL import Image

# Import globals
import globals as gl

# Import own modules
from src.backend.DeckManagement.HelperMethods import is_video
from src.backend.DeckManagement.ImageHelpers import get_framed_rect, snap_to_edges

# Import typing
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from src.backend.DeckManagement.DeckController import DeckController


class DeckPreview(Gtk.Widget):
    """
    Shows an image behind the outlines of the keys, dragging moves it.

    Everything is drawn in pixels of the deck and with the geometry that is used for
    the deck, so the keys show here what they are going to show on the device.
    """
    PADDING = 40 # Around the deck, to see what gets cut off
    MAX_TEXTURE_SIZE = 2048

    def __init__(self, media_path: str, deck_controller: "DeckController", framing: dict):
        super().__init__(hexpand=True, vexpand=True, width_request=400, height_request=250, overflow=Gtk.Overflow.HIDDEN)
        self.set_cursor_from_name("grab")

        self.show_keys = True
        self.pointer = (0, 0)

        # Despite its name generate_thumbnail returns a frame in full size
        image = gl.media_manager.generate_thumbnail(media_path) if is_video(media_path) else Image.open(media_path)
        self.image_size = image.size
        image = image.convert("RGBA")
        image.thumbnail((self.MAX_TEXTURE_SIZE, self.MAX_TEXTURE_SIZE))
        self.texture = Gdk.MemoryTexture.new(image.width, image.height, Gdk.MemoryFormat.R8G8B8A8,
                                             GLib.Bytes.new(image.tobytes()), image.width * 4)

        self.build_deck(deck_controller)

        # Zoom values of the fit buttons, see get_framed_rect
        scale_x, scale_y = self.deck_size[0] / self.image_size[0], self.deck_size[1] / self.image_size[1]
        self.fit_width = scale_x / max(scale_x, scale_y)
        self.fit_height = scale_y / max(scale_x, scale_y)
        self.original_size = 1 / max(scale_x, scale_y)

        self.x, self.y = framing.get("x", 0.5), framing.get("y", 0.5)
        self.snap = framing.get("snap", True)
        zoom = framing.get("zoom", 1.0)

        # Logarithmic, so that every part of the slider changes the size equally
        zooms = [zoom, self.fit_width, self.fit_height, self.original_size]
        self.zoom_adjustment = Gtk.Adjustment(lower=log2(min(zooms) / 2), upper=log2(max(4, *zooms)), step_increment=0.1, page_increment=0.5)
        self.zoom_adjustment.set_value(log2(zoom))
        self.zoom_adjustment.connect("value-changed", self.apply_limits)

        self.connect_controllers()

    def build_deck(self, deck_controller: "DeckController"):
        rows, cols = deck_controller.deck.key_layout()
        key_width, key_height = deck_controller.get_key_image_size()
        spacing_x, spacing_y = deck_controller.key_spacing

        self.deck_size = (cols * (key_width + spacing_x) - spacing_x, rows * (key_height + spacing_y) - spacing_y)
        self.deck_outline = self.create_outline(0, 0, *self.deck_size, radius=0)
        self.key_outlines = [
            self.create_outline(col * (key_width + spacing_x), row * (key_height + spacing_y), key_width, key_height, radius=key_width / 8)
            for row in range(rows) for col in range(cols)
        ]

    def create_outline(self, x: float, y: float, width: float, height: float, radius: float) -> Gsk.RoundedRect:
        outline = Gsk.RoundedRect()
        outline.init_from_rect(Graphene.Rect().init(x, y, width, height), radius)
        return outline

    def connect_controllers(self):
        self.drag_controller = Gtk.GestureDrag()
        self.drag_controller.connect("drag-begin", self.on_drag_begin)
        self.drag_controller.connect("drag-update", self.on_drag_update)
        self.drag_controller.connect("drag-end", self.on_drag_end)
        self.add_controller(self.drag_controller)

        self.motion_controller = Gtk.EventControllerMotion()
        self.motion_controller.connect("motion", self.on_motion)
        self.add_controller(self.motion_controller)

        self.scroll_controller = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL | Gtk.EventControllerScrollFlags.DISCRETE)
        self.scroll_controller.connect("scroll", self.on_scroll)
        self.add_controller(self.scroll_controller)

    def get_framing(self) -> dict:
        return {"zoom": round(self.get_zoom(), 4), "x": round(self.x, 4), "y": round(self.y, 4), "snap": self.snap}

    def get_zoom(self) -> float:
        return 2 ** self.zoom_adjustment.get_value()

    def get_image_rect(self) -> tuple[float, float, float, float]:
        return get_framed_rect(self.image_size, self.deck_size, self.get_zoom(), self.x, self.y, self.snap)

    def get_view(self) -> tuple[float, float, float]:
        """Scale and position of the deck in this widget."""
        width, height = self.get_width(), self.get_height()
        scale = min((width - 2 * self.PADDING) / self.deck_size[0], (height - 2 * self.PADDING) / self.deck_size[1])
        return scale, (width - self.deck_size[0] * scale) / 2, (height - self.deck_size[1] * scale) / 2

    def center(self, zoom: float) -> None:
        self.zoom_adjustment.set_value(log2(zoom))
        self.x = self.y = 0.5
        self.queue_draw()

    def move_to(self, left: float, top: float) -> None:
        _, _, width, height = self.get_image_rect()
        self.x = (self.deck_size[0] / 2 - self.limit(left, width, self.deck_size[0])) / width
        self.y = (self.deck_size[1] / 2 - self.limit(top, height, self.deck_size[1])) / height
        self.queue_draw()

    def apply_limits(self, *args) -> None:
        self.move_to(*self.get_image_rect()[:2])

    def limit(self, start: float, length: float, deck_length: float) -> float:
        if self.snap:
            return snap_to_edges(start, length, deck_length)

        # Keep a part of the image on the deck
        overlap = min(length, deck_length) / 4
        return min(max(start, overlap - length), deck_length - overlap)

    def on_drag_begin(self, gesture, x, y):
        self.set_cursor_from_name("grabbing")
        self.drag_origin = self.get_image_rect()[:2]

    def on_drag_update(self, gesture, offset_x, offset_y):
        scale = self.get_view()[0]
        self.move_to(self.drag_origin[0] + offset_x / scale, self.drag_origin[1] + offset_y / scale)

    def on_drag_end(self, gesture, offset_x, offset_y):
        self.set_cursor_from_name("grab")

    def on_motion(self, controller, x, y):
        self.pointer = (x, y)

    def on_scroll(self, controller, dx, dy):
        """Zoom, the part of the image below the pointer stays there."""
        scale, deck_x, deck_y = self.get_view()
        pointer_x, pointer_y = (self.pointer[0] - deck_x) / scale, (self.pointer[1] - deck_y) / scale
        left, top, old_width, _ = self.get_image_rect()

        self.zoom_adjustment.set_value(self.zoom_adjustment.get_value() - dy * self.zoom_adjustment.get_step_increment())

        factor = self.get_image_rect()[2] / old_width
        self.move_to(pointer_x - (pointer_x - left) * factor, pointer_y - (pointer_y - top) * factor)
        return Gdk.EVENT_STOP

    def do_snapshot(self, snapshot):
        scale, deck_x, deck_y = self.get_view()
        snapshot.append_color(Gdk.RGBA(0.12, 0.12, 0.13, 1), Graphene.Rect().init(0, 0, self.get_width(), self.get_height()))

        snapshot.translate(Graphene.Point().init(deck_x, deck_y))
        snapshot.scale(scale, scale)
        image_rect = Graphene.Rect().init(*self.get_image_rect())

        snapshot.push_opacity(0.3)
        snapshot.append_scaled_texture(self.texture, Gsk.ScalingFilter.TRILINEAR, image_rect)
        snapshot.pop()

        for outline in self.key_outlines if self.show_keys else [self.deck_outline]:
            snapshot.push_rounded_clip(outline)
            # Keys stay black where the image doesn't reach them
            snapshot.append_color(Gdk.RGBA(0, 0, 0, 1), outline.bounds)
            snapshot.append_scaled_texture(self.texture, Gsk.ScalingFilter.TRILINEAR, image_rect)
            snapshot.pop()
            self.append_border(snapshot, outline, 0.6, 1 / scale)
        self.append_border(snapshot, self.deck_outline, 0.4, 1 / scale)

    def append_border(self, snapshot, outline: Gsk.RoundedRect, opacity: float, width: float) -> None:
        snapshot.append_border(outline, [width] * 4, [Gdk.RGBA(1, 1, 1, opacity)] * 4)


class BackgroundFraming(Adw.Window):
    """Zoom and move a background behind the keys, on_apply gets the arguments for fit_framed."""

    def __init__(self, parent: Gtk.Window, media_path: str, deck_controller: "DeckController", framing: dict, on_apply: callable):
        super().__init__(title=gl.lm.get("background-framing.title"), transient_for=parent, modal=True,
                         default_width=900, default_height=650)
        self.on_apply = on_apply
        self.preview = DeckPreview(media_path, deck_controller, framing)

        self.build()

    def build(self):
        self.header_bar = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        self.cancel_button = Gtk.Button(label=gl.lm.get("background-framing.cancel"), action_name="window.close")
        self.header_bar.pack_start(self.cancel_button)
        self.apply_button = Gtk.Button(label=gl.lm.get("background-framing.apply"), css_classes=["suggested-action"])
        self.apply_button.connect("clicked", self.on_apply_clicked)
        self.header_bar.pack_end(self.apply_button)

        self.toolbar = Gtk.Box(spacing=6, margin_start=12, margin_end=12, margin_top=6, margin_bottom=12)

        self.snap_check = Gtk.CheckButton(label=gl.lm.get("background-framing.snap"), active=self.preview.snap, hexpand=True)
        self.snap_check.connect("toggled", self.on_snap_toggled)
        self.toolbar.append(self.snap_check)

        self.keys_button = Gtk.ToggleButton(icon_name="view-grid-symbolic", active=True,
                                            tooltip_text=gl.lm.get("background-framing.show-keys"))
        self.keys_button.connect("toggled", self.on_keys_toggled)
        self.toolbar.append(self.keys_button)

        self.zoom_scale = Gtk.Scale(adjustment=self.preview.zoom_adjustment, width_request=200,
                                    tooltip_text=gl.lm.get("background-framing.zoom"))
        self.toolbar.append(self.zoom_scale)

        self.add_zoom_button(Gtk.Button(icon_name="background-fit-width-symbolic"), "background-framing.fit-width", self.preview.fit_width)
        self.add_zoom_button(Gtk.Button(icon_name="background-fit-height-symbolic"), "background-framing.fit-height", self.preview.fit_height)
        self.add_zoom_button(Gtk.Button(label="1:1"), "background-framing.original-size", self.preview.original_size)

        self.toolbar_view = Adw.ToolbarView(content=self.preview)
        self.toolbar_view.add_top_bar(self.header_bar)
        self.toolbar_view.add_top_bar(self.toolbar)
        self.set_content(self.toolbar_view)

        self.shortcut_controller = Gtk.ShortcutController()
        self.shortcut_controller.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"), Gtk.NamedAction.new("window.close")))
        self.add_controller(self.shortcut_controller)

    def add_zoom_button(self, button: Gtk.Button, tooltip_key: str, zoom: float):
        button.set_tooltip_text(gl.lm.get(tooltip_key))
        button.connect("clicked", lambda *args: self.preview.center(zoom))
        self.toolbar.append(button)

    def on_snap_toggled(self, button):
        self.preview.snap = button.get_active()
        self.preview.apply_limits()

    def on_keys_toggled(self, button):
        self.preview.show_keys = button.get_active()
        self.preview.queue_draw()

    def on_apply_clicked(self, button):
        self.on_apply(self.preview.get_framing())
        self.close()
