"""
Tests for the size and the place of the inputs in the deck preview.

The preview shows every deck in its real size, so these check the distances on the
decks themselves, in mm. A density of 100 pixels per mm keeps rounding out of it.

Run with:

    python3 -m unittest discover -s tests -t .
"""
import itertools
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

from StreamDeck.Devices.RotatedDeck import RotatedDeck

with mock.patch.object(sys, "argv", sys.argv[:1]): # globals parses the arguments
    from src.backend.DeckManagement.InputIdentifier import Input
    from src.backend.DeckManagement.Subclasses.FakeDeck import FakeDeck, get_supported_deck_types
    from src.windows.mainWindow.elements.DeckGeometry import MODELS, Rect, get_density, get_input_rects


class Deck(FakeDeck):
    def load_key_layout(self) -> list[int]:
        # Without the settings of the user
        return [self.emulated_class.KEY_ROWS, self.emulated_class.KEY_COLS]


def get_rects(name: str, rotation: int = 0) -> dict:
    deck = RotatedDeck(Deck(deck_type=name))
    deck.set_rotation(rotation)
    # Back to mm
    return {identifier: Rect(*(value / 100 for value in rect)) for identifier, rect in get_input_rects(deck, 100).items()}


def make_monitor(width: int, height: int, width_mm: int, height_mm: int) -> SimpleNamespace:
    return SimpleNamespace(get_geometry=lambda: SimpleNamespace(width=width, height=height),
                           get_width_mm=lambda: width_mm, get_height_mm=lambda: height_mm)


class TestInputRects(unittest.TestCase):
    def test_keys_have_the_real_size_and_distance(self):
        rects = get_rects("Stream Deck Original")
        self.assertEqual(len(rects), 15)
        self.assertEqual(rects[Input.Key("0x0")], (0, 0, 14.3, 14.3))
        self.assertEqual(rects[Input.Key("1x0")], (19.3, 0, 14.3, 14.3))
        self.assertEqual(rects[Input.Key("4x2")], (77.2, 38.6, 14.3, 14.3))

    def test_all_listed_models_exist(self):
        # A mistyped name would silently get the size of the common keys
        self.assertLessEqual(MODELS.keys(), set(get_supported_deck_types()))

    def test_simulated_deck_looks_like_the_real_one(self):
        deck = Deck(deck_type="Stream Deck +")
        simulated = get_input_rects(RotatedDeck(deck), 100)
        deck._deck_type = "Stream Deck +"
        self.assertEqual(get_input_rects(RotatedDeck(deck), 100), simulated)
        deck._deck_type = "Some new deck"
        self.assertNotEqual(get_input_rects(RotatedDeck(deck), 100), simulated)

    def test_every_input_has_a_place(self):
        for name in get_supported_deck_types():
            with self.subTest(name):
                deck = Deck(deck_type=name)
                has_screen = deck.is_touch() or deck.screen_image_format()["size"] != (0, 0)
                # One key of the Ulanzi is as wide as two
                n_keys = deck.key_count() - (name == "Ulanzi Stream Controller D200")
                self.assertEqual(len(get_rects(name)), n_keys + deck.dial_count() + deck.touch_key_count() + has_screen)

    def test_nothing_overlaps(self):
        for name, rotation in itertools.product(get_supported_deck_types(), (0, 90, 180, 270)):
            with self.subTest(name, rotation=rotation):
                for (a, first), (b, second) in itertools.combinations(get_rects(name, rotation).items(), 2):
                    self.assertTrue(first.x + first.width <= second.x or second.x + second.width <= first.x
                                    or first.y + first.height <= second.y or second.y + second.height <= first.y,
                                    f"{a} and {b}")

    def test_everything_is_centered_below_the_keys(self):
        rects = get_rects("Stream Deck +")
        # The strip is a little longer than the keys next to it
        self.assertAlmostEqual(rects[Input.Key("0x0")].x, 1.65, places=1)
        self.assertEqual(rects[Input.Touchscreen("sd-plus")].x, 0)
        # Every dial is below its column of keys
        for column in range(4):
            key, dial = rects[Input.Key(f"{column}x1")], rects[Input.Dial(str(column))]
            self.assertAlmostEqual(key.x + key.width / 2, dial.x + dial.width / 2, places=1)

    def test_dials_of_the_studio_are_beside_the_keys(self):
        rects = get_rects("Stream Deck Studio")
        self.assertLess(rects[Input.Dial("0")].x, rects[Input.Key("0x0")].x)
        self.assertGreater(rects[Input.Dial("1")].x, rects[Input.Key("15x0")].x)

    def test_wide_key_of_the_ulanzi(self):
        rects = get_rects("Ulanzi Stream Controller D200")
        self.assertNotIn(Input.Key("4x2"), rects)
        wide, above = rects[Input.Key("3x2")], rects[Input.Key("4x1")]
        self.assertAlmostEqual(wide.x + wide.width, above.x + above.width, places=1)


class TestRotation(unittest.TestCase):
    def test_a_quarter_turn_swaps_width_and_height(self):
        for name in get_supported_deck_types():
            with self.subTest(name):
                upright, turned = get_rects(name).values(), get_rects(name, 90).values()
                self.assertAlmostEqual(max(r.x + r.width for r in upright), max(r.y + r.height for r in turned), places=1)
                self.assertAlmostEqual(max(r.y + r.height for r in upright), max(r.x + r.width for r in turned), places=1)

    def test_strip_and_dials_turn_with_the_deck(self):
        # Clockwise: what was below the keys is left of them
        for rotation, axis, before in ((90, "x", True), (180, "y", True), (270, "x", False)):
            with self.subTest(rotation=rotation):
                rects = get_rects("Stream Deck +", rotation)
                key, strip, dial = (getattr(rects[i], axis) for i in
                                    (Input.Key("0x0"), Input.Touchscreen("sd-plus"), Input.Dial("0")))
                self.assertEqual((dial < strip < key), before)
                self.assertEqual((dial > strip > key), not before)

    def test_keys_are_numbered_from_the_top_left(self):
        for name, rotation in itertools.product(("Stream Deck Original", "Stream Deck XL", "Stream Deck +"), (90, 180, 270)):
            with self.subTest(name, rotation=rotation):
                rects = get_rects(name, rotation)
                self.assertLess(rects[Input.Key("0x0")].x, rects[Input.Key("1x0")].x)
                self.assertLess(rects[Input.Key("0x0")].y, rects[Input.Key("0x1")].y)


class TestDensity(unittest.TestCase):
    def test_scale_does_not_change_the_real_size(self):
        # 27" with 3840x2160: the scale makes the pixels larger, so fewer of them fit on a mm
        for scale in (1, 1.25, 1.5, 2):
            with self.subTest(scale=scale):
                density = get_density(make_monitor(round(3840 / scale), round(2160 / scale), 597, 336))
                self.assertAlmostEqual(density * scale, 6.43, places=2)

    def test_turned_monitor(self):
        # The size in mm does not always turn with it
        self.assertAlmostEqual(get_density(make_monitor(1080, 1920, 509, 286)),
                               get_density(make_monitor(1920, 1080, 509, 286)))

    def test_monitor_without_a_usable_size(self):
        for size in ((0, 0), (-1, -1), (16, 9), (16000, 9000)):
            with self.subTest(size):
                self.assertAlmostEqual(get_density(make_monitor(1920, 1080, *size)), 96 / 25.4)
        self.assertAlmostEqual(get_density(None), 96 / 25.4)


if __name__ == "__main__":
    unittest.main()
