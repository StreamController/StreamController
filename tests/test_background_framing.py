"""
Checks how backgrounds are zoomed and moved behind the keys.

Run with:

    python3 -m unittest discover -s tests -t .
"""
import sys
import unittest
from unittest import mock

from PIL import Image, ImageChops, ImageDraw, ImageOps

# globals parses sys.argv on import and would choke on the test runner's arguments
with mock.patch.object(sys, "argv", sys.argv[:1]):
    import globals as gl
from src.backend.DeckManagement import DeckController as deck_controller_module
from src.backend.DeckManagement.ImageHelpers import fit_framed, get_framed_rect
from src.backend.DeckManagement.Subclasses.background_video_cache import BackgroundVideoCache
from src.windows.BackgroundFraming.BackgroundFraming import DeckPreview

DECK_SIZE = (504, 288)
LANCZOS = Image.Resampling.LANCZOS


def create_image(size: tuple[int, int], mode: str = "RGBA") -> Image.Image:
    """Smooth gradient, so that a shift by a part of a pixel changes the colors only slightly."""
    red = Image.linear_gradient("L").resize(size)
    green = Image.linear_gradient("L").rotate(90).resize(size)
    return Image.merge("RGB", (red, green, Image.new("L", size, 90))).convert(mode)


class TestFitFramed(unittest.TestCase):
    def test_nothing_changes_without_framing(self):
        for size in [(1920, 1080), (600, 1200), (72, 72), (504, 288)]:
            for mode in ["RGB", "RGBA"]:
                image = create_image(size, mode)
                result = fit_framed(image, DECK_SIZE, LANCZOS)
                expected = ImageOps.fit(image, DECK_SIZE, LANCZOS)
                self.assertEqual((result.mode, result.tobytes()), (expected.mode, expected.tobytes()))

    def test_framing_starts_where_the_automatic_fit_is(self):
        # Slightly off the default to get past the shortcut for it
        for size in [(1920, 1080), (600, 1200), (300, 300)]:
            image = create_image(size)
            difference = ImageChops.difference(fit_framed(image, DECK_SIZE, LANCZOS, zoom=1.000001), ImageOps.fit(image, DECK_SIZE, LANCZOS))
            self.assertLessEqual(max(high for low, high in difference.getextrema()), 2)

    def test_chosen_point_is_in_the_center(self):
        image = Image.new("RGB", (1000, 1000), "black")
        ImageDraw.Draw(image).rectangle((240, 740, 259, 759), fill="white")
        for zoom in [1, 2.5, 8]:
            result = fit_framed(image, DECK_SIZE, LANCZOS, zoom=zoom, x=0.25, y=0.75, snap=False).convert("L")
            left, top, right, bottom = result.point(lambda value: 255 if value > 127 else 0).getbbox()
            self.assertAlmostEqual((left + right) / 2, DECK_SIZE[0] / 2, delta=1)
            self.assertAlmostEqual((top + bottom) / 2, DECK_SIZE[1] / 2, delta=1)

    def test_rest_is_transparent_when_the_image_is_smaller(self):
        # As wide as the deck, so there is a gap above and below
        result = fit_framed(create_image((1000, 250), "RGB"), DECK_SIZE, LANCZOS, zoom=126 / 288)
        self.assertEqual(result.getchannel("A").getbbox(), (0, 81, 504, 207))

    def test_image_next_to_the_deck(self):
        result = fit_framed(create_image((500, 500)), DECK_SIZE, LANCZOS, x=-3, snap=False)
        self.assertEqual(result.size, DECK_SIZE)
        self.assertIsNone(result.getchannel("A").getbbox())

    def test_rect_covers_the_area_by_default(self):
        self.assertEqual(get_framed_rect((1000, 1000), (500, 250)), (0, -125, 500, 500))


class TestSnapping(unittest.TestCase):
    def get_left(self, **framing) -> float:
        return get_framed_rect((1000, 250), (500, 250), **framing)[0]

    def test_no_empty_space(self):
        self.assertEqual(self.get_left(x=0), 0)
        self.assertEqual(self.get_left(x=0.4), -150)
        self.assertEqual(self.get_left(x=1), -500)

    def test_smaller_image_stays_between_the_edges(self):
        self.assertEqual(self.get_left(zoom=0.2, x=-1), 300)
        self.assertEqual(self.get_left(zoom=0.2, x=0.25), 200)
        self.assertEqual(self.get_left(zoom=0.2, x=2), 0)

    def test_every_layout_is_covered(self):
        # The same page can be shown on another deck, and decks can be rotated
        for size in [(504, 288), (288, 504), (1020, 492), (300, 180)]:
            result = fit_framed(create_image((1920, 1080)), size, LANCZOS, zoom=1.2, x=0.1, y=0.9)
            self.assertEqual(result.getchannel("A").getextrema(), (255, 255))

    def test_free_position(self):
        self.assertEqual(self.get_left(x=0, snap=False), 250)

    def test_a_part_stays_visible_in_the_editor(self):
        def limit(start: float) -> float:
            return DeckPreview.limit(mock.Mock(snap=False), start, 800, 500)

        self.assertEqual(limit(80), 80)
        self.assertEqual(limit(9999), 375)
        self.assertEqual(limit(-9999), -675)


class TestBackgroundVideo(unittest.TestCase):
    def test_every_framing_has_its_own_cache(self):
        def get_cache_path(framing: dict) -> str:
            video = mock.Mock(video_md5="abc", key_layout_str="3x5", framing=framing)
            return BackgroundVideoCache.get_cache_path(video)

        self.assertTrue(get_cache_path({}).endswith("/3x5/abc.cache"))
        self.assertNotEqual(get_cache_path({"zoom": 2, "x": 0.5, "y": 0.5}), get_cache_path({"zoom": 2, "x": 0.4, "y": 0.5}))

    def test_changed_framing_restarts_the_video(self):
        controller = mock.Mock()
        controller.deck.key_count.return_value = 0
        background = deck_controller_module.Background(controller)

        def create_video(controller, path, loop, fps, framing):
            return mock.Mock(video_path=path, framing=framing, get_next_tiles=list)

        with mock.patch.object(deck_controller_module, "is_video", return_value=True), \
                mock.patch.object(deck_controller_module, "BackgroundVideo", side_effect=create_video):
            background.set_from_path("video.mp4")
            first = background.video
            background.set_from_path("video.mp4")
            self.assertIs(background.video, first)

            background.set_from_path("video.mp4", framing={"zoom": 2, "x": 0.5, "y": 0.5})
            self.assertIsNot(background.video, first)
            self.assertEqual(background.video.framing["zoom"], 2)


if __name__ == "__main__":
    unittest.main()
