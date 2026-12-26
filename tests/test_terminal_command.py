"""
Checks that plugin backends can be opened in the terminals of different desktops.

Run with:

    python3 -m unittest discover -s tests -t .
"""
import sys
import unittest
from unittest import mock

# globals parses sys.argv on import and would choke on the test runner's arguments
with mock.patch.object(sys, "argv", sys.argv[:1]):
    import globals as gl
from src.backend.DeckManagement import HelperMethods


class TestTerminalCommand(unittest.TestCase):
    def get_command(self, installed: list[str], in_flatpak: bool = False) -> str:
        def which(command: str, **kwargs) -> int:
            return 0 if command.split()[-1] in installed else 1

        with mock.patch.object(HelperMethods, "is_flatpak", return_value=in_flatpak), \
                mock.patch.object(HelperMethods.subprocess, "call", side_effect=which):
            return HelperMethods.get_terminal_command("python3 backend.py")

    def test_uses_an_installed_terminal(self):
        self.assertEqual(self.get_command(["konsole"]), "konsole -e bash -c 'python3 backend.py; exec bash'")
        self.assertEqual(self.get_command(["gnome-terminal"]), "gnome-terminal -- bash -c 'python3 backend.py; exec bash'")

    def test_prefers_the_terminal_chosen_by_the_user(self):
        self.assertTrue(self.get_command(["gnome-terminal", "xdg-terminal-exec"]).startswith("xdg-terminal-exec bash"))

    def test_flatpak_opens_the_terminal_on_the_host(self):
        self.assertEqual(
            self.get_command(["konsole"], in_flatpak=True),
            "flatpak-spawn --host konsole -e flatpak run --command=bash $FLATPAK_ID -c 'python3 backend.py; exec bash'"
        )


if __name__ == "__main__":
    unittest.main()
