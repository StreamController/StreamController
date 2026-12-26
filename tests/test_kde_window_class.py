"""
Regression guard for automatic page switching on KDE with short window classes, like mpv,
vlc or obs, which used to be ignored.

Run with:

    python3 -m unittest discover -s tests -t .
"""
import sys
import unittest
from unittest import mock

# globals parses sys.argv on import and would choke on the test runner's arguments
with mock.patch.object(sys, "argv", sys.argv[:1]):
    import globals as gl
from src.backend.WindowGrabber.Integrations.KDE import KDE


class TestKDEWindowClass(unittest.TestCase):
    def get_class(self, kdotool_output: bytes):
        # Skip __init__, it needs KWin
        kde = KDE.__new__(KDE)
        kde._run_command = lambda command: mock.Mock(communicate=lambda: (kdotool_output, None))
        return kde.get_class("{some-window-id}")

    def test_short_class(self):
        self.assertEqual(self.get_class(b"mpv\n"), "mpv")

    def test_no_class(self):
        self.assertIsNone(self.get_class(b"\n"))


if __name__ == "__main__":
    unittest.main()
