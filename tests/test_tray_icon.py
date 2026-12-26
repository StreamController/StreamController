"""
Regression guard for the blank tray icon on Plasma.

Plasma doesn't notice icon theme directories that are created after it started, so
IconName alone isn't enough - the item has to carry its own pixmaps as a fallback.

Run with:

    python3 -m unittest discover -s tests -t .
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

from gi.repository import GLib
from PIL import Image

# globals parses sys.argv on import and would choke on the test runner's arguments
with mock.patch.object(sys, "argv", sys.argv[:1]):
    import globals as gl
from src.backend.trayicon import SNI_NODE_INFO
from src.tray import TrayIcon

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestTrayIconPixmaps(unittest.TestCase):
    def setUp(self):
        # Normally set by main.py
        patcher = mock.patch.object(gl, "MAIN_PATH", str(REPO_ROOT), create=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Skip __init__, it needs a session bus
        self.pixmaps = TrayIcon.get_icon_pixmaps(TrayIcon.__new__(TrayIcon))

    def test_matches_the_dbus_signature(self):
        signature = SNI_NODE_INFO.lookup_property("IconPixmap").signature
        self.assertEqual(GLib.Variant(signature, self.pixmaps).n_children(), len(TrayIcon.PixmapSizes))

    def test_pixels_are_argb(self):
        path = f"{gl.MAIN_PATH}/Assets/icons/hicolor/512x512/apps/{TrayIcon.IconName}.png"
        for width, height, data in self.pixmaps:
            self.assertEqual(len(data), width * height * 4)
            with Image.open(path) as image:
                image = image.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
            r, g, b, a = image.getpixel((width // 2, height // 2))
            offset = (height // 2 * width + width // 2) * 4
            self.assertEqual(tuple(data[offset:offset + 4]), (a, r, g, b))


if __name__ == "__main__":
    unittest.main()
