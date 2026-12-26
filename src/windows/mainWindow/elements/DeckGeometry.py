"""
Knows how large the decks are, so that the main window can show them in their real size.

This part only does the math, DeckConfig puts the widgets in place.
"""
import math
from dataclasses import dataclass, field
from typing import NamedTuple, TYPE_CHECKING

from src.backend.DeckManagement.InputIdentifier import Input, InputIdentifier

if TYPE_CHECKING:
    from gi.repository import Gdk
    from StreamDeck.Devices.RotatedDeck import RotatedDeck


class Rect(NamedTuple):
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class DeckModel:
    """
    The parts of a deck in mm. Keys are measured by their display, not by their cap, and
    start at 0, 0. Everything else is centered below them, the offsets lead from the lower
    end of the last row to the middle of the part.
    """
    # The Original, the Mini and the XL all have these keys, only the number of them differs
    key_size: tuple[float, float] = (14.3, 14.3)
    key_pitch: tuple[float, float] = (19.3, 19.3)
    # Keys that break the pattern, None if there is no key at all
    odd_keys: dict[tuple[int, int], Rect | None] = field(default_factory=dict)

    # The touchscreen or the info bar. Together with the dials these defaults are for models
    # that are not listed below
    screen_size: tuple[float, float] = (108, 13.5)
    screen_offset: float = 18.7

    dial_pitch: float = 29.5
    dial_offset: float = 56.4


DIAL_SIZE = (14.5, 14.5)

# Only the Neo has touch keys, left and right of its info bar
TOUCH_KEY_SIZE = (14.7, 2.4)
TOUCH_KEY_PITCH = 57.9

MODELS = {
    "Stream Deck Neo": DeckModel(key_size=(14.7, 14.7), screen_size=(37.9, 8.9), screen_offset=9.2),
    "Stream Deck +": DeckModel(key_size=(16.2, 16.2), key_pitch=(29.5, 21.6)),
    "Stream Deck + XL": DeckModel(key_size=(15.1, 15.1), screen_size=(161.5, 13.5), screen_offset=20.2,
                                  dial_pitch=28.3, dial_offset=63.9),
    # Two halves with a wider gap between them and one dial at each end
    "Stream Deck Studio": DeckModel(key_size=(18.3, 14.2), key_pitch=(21.8, 17.75),
                                    odd_keys={(x, y): Rect(x * 21.8 + 3.6, y * 17.75, 18.3, 14.2)
                                              for x in range(8, 16) for y in range(2)},
                                    dial_pitch=410, dial_offset=-16),
    # It has no displays whose size could be matched
    "Stream Deck Pedal": DeckModel(key_size=(20, 20), key_pitch=(27, 27)),
    # The last column is a separate screen
    "Mirabox Stream Dock 293S": DeckModel(odd_keys={(5, y): Rect(95.6, y * 19.3 + 1.75, 10.8, 10.8) for y in range(3)}),
    # The last key is as wide as two
    "Ulanzi Stream Controller D200": DeckModel(key_size=(18.6, 18.6), key_pitch=(24.9, 24.9),
                                               odd_keys={(3, 2): Rect(74.7, 49.8, 43.5, 18.6), (4, 2): None}),
}


def get_density(monitor: "Gdk.Monitor | None") -> float:
    """
    Pixels per mm. These are the pixels that widgets are measured in, so this already
    includes the scale that is set for the monitor.
    """
    if monitor is not None:
        geometry = monitor.get_geometry()
        # The diagonal, because it does not matter for it whether the monitor is turned
        size = math.hypot(monitor.get_width_mm(), monitor.get_height_mm())
        density = math.hypot(geometry.width, geometry.height) / max(size, 1)
        if 1 <= density <= 10:
            return density

    # Some monitors, like projectors, do not know their size or report nonsense
    return 96 / 25.4


def get_input_rects(deck: "RotatedDeck", density: float) -> dict[InputIdentifier, Rect]:
    """
    Where the inputs of the deck are and how large they are, in pixels. Turned like the deck.
    """
    model = MODELS.get(str(deck.deck_type()).removeprefix("Fake "), DeckModel())
    rows, columns = deck.key_layout()
    logical_columns = columns
    if deck.get_rotation() % 180:
        rows, columns = columns, rows

    # First as if the deck was not turned
    rects: dict[InputIdentifier, Rect] = {}
    for index in range(rows * columns):
        y, x = divmod(index, columns)
        rect = model.odd_keys.get((x, y), Rect(x * model.key_pitch[0], y * model.key_pitch[1], *model.key_size))
        if rect is not None:
            logical_y, logical_x = divmod(deck.get_logical_index(index), logical_columns)
            rects[Input.Key(f"{logical_x}x{logical_y}")] = rect

    center = (min(rect.x for rect in rects.values()) + max(rect.x + rect.width for rect in rects.values())) / 2
    bottom = max(rect.y + rect.height for rect in rects.values())

    def below_keys(size: tuple[float, float], offset: float, index: int = 0, count: int = 1, pitch: float = 0) -> Rect:
        middle = center + (index - (count - 1) / 2) * pitch
        return Rect(middle - size[0] / 2, bottom + offset - size[1] / 2, *size)

    if deck.is_touch():
        rects[Input.Touchscreen("sd-plus")] = below_keys(model.screen_size, model.screen_offset)
    elif deck.screen_image_format().get("size", (0, 0)) != (0, 0):
        rects[Input.Screen("sd-neo")] = below_keys(model.screen_size, model.screen_offset)

    count = deck.touch_key_count()
    for i in range(count):
        rects[Input.TouchKey(str(i))] = below_keys(TOUCH_KEY_SIZE, model.screen_offset, i, count, TOUCH_KEY_PITCH)

    count = deck.dial_count()
    for i in range(count):
        identifier = Input.Dial(str(deck.get_logical_dial_index(i)))
        rects[identifier] = below_keys(DIAL_SIZE, model.dial_offset, i, count, model.dial_pitch)

    for _ in range(deck.get_rotation() // 90):
        # A quarter turn clockwise
        rects = {identifier: Rect(-rect.y - rect.height, rect.x, rect.height, rect.width)
                 for identifier, rect in rects.items()}

    left = min(rect.x for rect in rects.values())
    top = min(rect.y for rect in rects.values())
    return {identifier: Rect(round((rect.x - left) * density), round((rect.y - top) * density),
                             round(rect.width * density), round(rect.height * density))
            for identifier, rect in rects.items()}
