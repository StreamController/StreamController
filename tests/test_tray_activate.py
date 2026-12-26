"""
Regression guard for opening the window from the tray icon.

On Wayland the window only comes to the front if it is given the activation token the tray
host sends right before the click, otherwise it just asks for attention in the taskbar.

Run with:

    python3 -m unittest discover -s tests -t .
"""
import sys
import unittest
from unittest import mock

# globals parses sys.argv on import and would choke on the test runner's arguments
with mock.patch.object(sys, "argv", sys.argv[:1]):
    import globals as gl
from src.backend.trayicon import SNI_NODE_INFO, StatusNotifierItemService
from src.tray import TrayIcon


class TestTrayActivate(unittest.TestCase):
    def setUp(self):
        # Skip __init__, it needs a session bus
        self.tray = TrayIcon.__new__(TrayIcon)
        self.tray.main_win = mock.Mock()
        self.tray.sni_service = StatusNotifierItemService.__new__(StatusNotifierItemService)
        self.tray.sni_service.interface_info = SNI_NODE_INFO
        self.tray.sni_service.on_activate = self.tray.on_show

    def call(self, method, *args):
        invocation = mock.Mock()
        parameters = mock.Mock(unpack=lambda: args)
        self.tray.sni_service.on_method_call(None, None, None, None, method, parameters, invocation)
        invocation.return_value.assert_called_once_with(None)

    def test_click_opens_the_window_with_the_token_of_the_click(self):
        self.assertFalse(self.tray.sni_service.ItemIsMenu)
        self.call("ProvideXdgActivationToken", "kwin-1")
        self.call("Activate", 0, 0)
        self.assertEqual(self.tray.main_win.mock_calls,
                         [mock.call.set_startup_id("kwin-1"), mock.call.present()])

    def test_click_without_a_token(self):
        self.call("Activate", 0, 0)
        self.assertEqual(self.tray.main_win.mock_calls, [mock.call.present()])


if __name__ == "__main__":
    unittest.main()
