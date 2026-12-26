"""
Checks which colors of a Plasma color scheme end up in the app.

Run with:

    python3 -m unittest discover -s tests -t .
"""
import unittest
from unittest import mock

from src.backend.PlasmaColorScheme import PlasmaColorScheme

BREEZE_DARK = {
    "Window": {"BackgroundNormal": "32,35,38", "ForegroundNormal": "252,252,252", "DecorationFocus": "61,174,233"},
    "View": {"BackgroundNormal": "20,22,24", "ForegroundNormal": "252,252,252"},
    "Header": {"BackgroundNormal": "41,44,48", "ForegroundNormal": "252,252,252"},
    "Selection": {"BackgroundNormal": "61,174,233", "ForegroundNormal": "252,252,252"},
}
BREEZE_LIGHT = {
    **BREEZE_DARK,
    "Window": {"BackgroundNormal": "239,240,241", "ForegroundNormal": "35,38,41", "DecorationFocus": "61,174,233"},
}


class TestPlasmaColorScheme(unittest.TestCase):
    def get_css(self, groups: dict, app_is_dark: bool = True) -> str:
        # Skip __init__, it needs a display and a session bus
        scheme = PlasmaColorScheme.__new__(PlasmaColorScheme)
        scheme.groups = groups
        scheme.style_manager = mock.Mock(get_dark=lambda: app_is_dark)
        return scheme.get_css()

    def test_uses_the_scheme(self):
        css = self.get_css(BREEZE_DARK)
        self.assertIn("@define-color window_bg_color rgb(32,35,38);", css)
        self.assertIn("@define-color headerbar_bg_color rgb(41,44,48);", css)
        self.assertIn("@define-color accent_bg_color rgb(61,174,233);", css)

    def test_light_scheme_does_not_leak_into_the_dark_app(self):
        css = self.get_css(BREEZE_LIGHT)
        self.assertNotIn("window_bg_color", css)
        self.assertIn("@define-color accent_bg_color rgb(61,174,233);", css)
        self.assertIn("@define-color window_bg_color rgb(239,240,241);", self.get_css(BREEZE_LIGHT, app_is_dark=False))

    def test_scheme_without_header_colors(self):
        css = self.get_css({name: colors for name, colors in BREEZE_DARK.items() if name != "Header"})
        self.assertIn("@define-color headerbar_bg_color rgb(32,35,38);", css)

    def test_other_desktops_keep_the_adwaita_colors(self):
        self.assertEqual(self.get_css({}), "")


if __name__ == "__main__":
    unittest.main()
