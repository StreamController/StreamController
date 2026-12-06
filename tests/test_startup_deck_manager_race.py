"""
Regression guard for the startup race between event threads and DeckManager.

main.py creates the WindowGrabber and the LockScreenManager in
create_global_objects(), but gl.deck_manager is only assigned later, in
load(). Their integration threads start right away, so a focus change or a
lock signal in that gap used to fail with:

    'NoneType' object has no attribute 'deck_controller'

Both handlers must tolerate gl.deck_manager being None. The lock handler must
also remember the state, or the unlock that follows is ignored and the decks
stay on the screensaver.

Run with:

    python3 -m unittest discover -s tests -t .
"""
import curses  # noqa: F401 - WindowGrabber imports it, and it loads only once per process
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent


def _module(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    return module


def _load(relative_path, stubs):
    """Load one source file with its imports replaced by stubs."""
    with mock.patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location(
            f"_race_test_{Path(relative_path).stem}", REPO_ROOT / relative_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class _Base(unittest.TestCase):
    def setUp(self):
        # log.catch would swallow the exception this test exists to catch.
        logger = mock.MagicMock()
        logger.catch = lambda func: func
        self.gl = _module(
            "globals",
            deck_manager=None,
            screen_locked=False,
            settings_manager=mock.MagicMock(**{"get_app_settings.return_value": {}}),
            page_manager=mock.MagicMock(**{"get_pages.return_value": []}),
        )
        self.stubs = {
            "globals": self.gl,
            "loguru": _module("loguru", logger=logger),
        }


class WindowGrabberRaceTest(_Base):
    def setUp(self):
        super().setUp()
        self.notify = mock.MagicMock()
        stubs = dict(self.stubs)
        stubs["src.api"] = _module("src.api", notify_foreground_window_changed=self.notify)
        stubs["src.backend.WindowGrabber.Window"] = _module("w", Window=object)
        stubs["src.backend.WindowGrabber.Integration"] = _module("i", Integration=object)
        for mod, cls in [("Hyprland", "Hyprland"), ("Gnome", "Gnome"), ("Sway", "Sway"),
                         ("X11", "X11"), ("KDE", "KDE"), ("Mangowm", "MangoWM")]:
            stubs[f"src.backend.WindowGrabber.Integrations.{mod}"] = _module(mod, **{cls: object})
        module = _load("src/backend/WindowGrabber/WindowGrabber.py", stubs)
        self.module_gl = module.gl
        # __init__ starts a desktop integration, which needs a real session.
        self.grabber = module.WindowGrabber.__new__(module.WindowGrabber)
        self.window = types.SimpleNamespace(title="Editor", wm_class="code")

    def test_focus_change_before_deck_manager_exists(self):
        self.grabber.on_active_window_changed(self.window)
        self.notify.assert_called_once_with("Editor", "code")

    def test_focus_change_with_deck_manager(self):
        self.module_gl.deck_manager = types.SimpleNamespace(deck_controller=[])
        self.grabber.on_active_window_changed(self.window)
        self.notify.assert_called_once_with("Editor", "code")


class LockScreenManagerRaceTest(_Base):
    def setUp(self):
        super().setUp()
        stubs = dict(self.stubs)
        detectors = "src.backend.LockScreenManager.Detectors"
        for mod, cls in [("Gnome", "GnomeLockScreenDetector"),
                         ("Cinnamon", "CinnamonLockScreenDetector"),
                         ("KDE", "KDELockScreenDetector"),
                         ("Hyprland", "HyprlandLockScreenDetector"),
                         ("Logind", "LogindLockScreenDetector")]:
            stubs[f"{detectors}.{mod}"] = _module(mod, **{cls: object})
        stubs["src.backend.LockScreenManager.LockScreenDetector"] = _module(
            "d", LockScreenDetector=object)
        module = _load("src/backend/LockScreenManager/LockScreenManager.py", stubs)
        self.module_gl = module.gl
        # __init__ starts the detector thread.
        self.manager = module.LockScreenManager.__new__(module.LockScreenManager)
        self.manager.locked = False

    def test_lock_before_deck_manager_exists(self):
        self.manager.lock(True)
        self.assertTrue(self.module_gl.screen_locked)
        self.assertTrue(self.manager.locked)

    def test_unlock_after_early_lock_reaches_the_decks(self):
        self.manager.lock(True)

        # load() now creates the decks; they start on the screensaver.
        controller = mock.MagicMock(allow_interaction=False)
        self.module_gl.deck_manager = types.SimpleNamespace(deck_controller=[controller])

        self.manager.lock(False)
        controller.screen_saver.hide.assert_called_once_with()
        self.assertTrue(controller.allow_interaction)
        self.assertFalse(self.manager.locked)


if __name__ == "__main__":
    unittest.main()
