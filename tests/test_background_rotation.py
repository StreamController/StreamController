"""
Checks that the background follows the layout when a deck gets rotated.

Run with:

    python3 -m unittest discover -s tests -t .
"""
import sys
import unittest
from unittest import mock

# globals parses sys.argv on import and would choke on the test runner's arguments
with mock.patch.object(sys, "argv", sys.argv[:1]):
    import globals as gl
from src.backend.DeckManagement.DeckController import DeckController


class TestBackgroundRotation(unittest.TestCase):
    def setUp(self):
        self.controller = mock.Mock(inputs={})
        self.controller.get_deck_settings.return_value = {"background": {"enable": True, "media-path": "image.png"}}
        self.page = mock.Mock(dict={})

    def test_unchanged_background_is_only_loaded_again_after_a_rotation(self):
        set_from_path = self.controller.background.set_from_path

        DeckController.load_background(self.controller, self.page)
        DeckController.load_background(self.controller, self.page)
        self.assertEqual(set_from_path.call_count, 1)

        DeckController._apply_rotation(self.controller, 90)
        DeckController.load_background(self.controller, self.page)
        self.assertEqual(set_from_path.call_count, 2)

    def test_videos_for_the_old_layout_are_closed(self):
        background = self.controller.background
        video, standby_video = background.video, background.standby_video

        DeckController.close_image_ressources(self.controller)
        video.close.assert_called_once()
        standby_video.close.assert_called_once()
        self.assertIsNone(background.video)
        self.assertIsNone(background.standby_video)


if __name__ == "__main__":
    unittest.main()
