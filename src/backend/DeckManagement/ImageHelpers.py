"""
Author: Core447
Year: 2023

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
any later version.

This programm comes with ABSOLUTELY NO WARRANTY!

You should have received a copy of the GNU General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.

The functions:
create_full_deck_sized_image, create_wallpaper_image_array; crop_key_image_from_deck_sized_image
are based on the functions in the examples of: https://github.com/abcminiuser/python-elgato-streamdeck
Shoutout to Dean Camera alias abcminiuser for his amazing work!
"""
from PIL import Image, ImageOps
from StreamDeck.ImageHelpers import PILHelper

from gi.repository import GLib, GdkPixbuf

def create_full_deck_sized_image(deck, image_filename = None, image = None):
        key_rows, key_cols = deck.key_layout()
        key_width, key_height = deck.key_image_format()['size']
        spacing_x, spacing_y = (36, 36)

        # Compute total size of the full StreamDeck image, based on the number of
        # buttons along each axis. This doesn't take into account the spaces between
        # the buttons that are hidden by the bezel.
        key_width *= key_cols
        key_height *= key_rows

        # Compute the total number of extra non-visible pixels that are obscured by
        # the bezel of the StreamDeck.
        spacing_x *= key_cols - 1
        spacing_y *= key_rows - 1

        # Compute final full deck image size, based on the number of buttons and
        # obscured pixels.
        full_deck_image_size = (key_width + spacing_x, key_height + spacing_y)

        # Resize the image to suit the StreamDeck's full image size. We use the
        # helper function in Pillow's ImageOps module so that the image's aspect
        # ratio is preserved.
        if image_filename != None:
            with Image.open(image_filename) as image:
                image = image.copy().convert("RGBA")
        elif image != None:
            image = image.convert("RGBA")
        image = ImageOps.fit(image, full_deck_image_size, Image.Resampling.LANCZOS)
        return image
def create_wallpaper_image_array(deck, progress_dir = None, image = None):
        # Maybe use 2D array instead
        if progress_dir != None:
            image = create_full_deck_sized_image(deck, image_filename=progress_dir)
        elif image != None:
            image = create_full_deck_sized_image(deck, image=image)
            
        key_images = []
        for i in range(deck.key_count()):
            key_images.append(crop_key_image_from_deck_sized_image(deck, image, i)[1])
        return key_images

def crop_key_image_from_deck_sized_image(deck, image, key):
        key_rows, key_cols = deck.key_layout()
        key_width, key_height = deck.key_image_format()['size']
        spacing_x, spacing_y = (36, 36)

        # Determine which row and column the requested key is located on.
        row = key // key_cols
        col = key % key_cols

        # Compute the starting X and Y offsets into the full size image that the
        # requested key should display.
        start_x = col * (key_width + spacing_x)
        start_y = row * (key_height + spacing_y)

        # Compute the region of the larger deck image that is occupied by the given
        # key, and crop out that segment of the full image.
        region = (start_x, start_y, start_x + key_width, start_y + key_height)
        segment = image.crop(region)

        # Return the segment directly, converting to RGBA to preserve transparency
        key_image = segment.convert("RGBA")

        return PILHelper.to_native_format(deck, key_image), key_image

def snap_to_edges(start, length, area_length):
    """Closest position without empty space, an image that is smaller than the area stays between its edges."""
    gap = area_length - length
    return min(max(start, min(gap, 0)), max(gap, 0))

def get_framed_rect(image_size, area_size, zoom = 1.0, x = 0.5, y = 0.5, snap = True):
    """
    Where an image gets drawn on an area, eg. on the keys of a deck.

    Args:
        zoom (float): 1 is the smallest size that covers the whole area.
        x, y (float): The point of the image, from 0 to 1, that is in the center of the area.
        snap (bool): Correct positions that leave empty space on this area, see snap_to_edges.

    Returns:
        tuple[float]: left, top, width and height of the image.
    """
    area_width, area_height = area_size
    scale = max(area_width / image_size[0], area_height / image_size[1]) * zoom
    width, height = image_size[0] * scale, image_size[1] * scale
    left, top = area_width / 2 - x * width, area_height / 2 - y * height
    if snap:
        left, top = snap_to_edges(left, width, area_width), snap_to_edges(top, height, area_height)
    return left, top, width, height

def fit_framed(image, size, resample, zoom = 1.0, x = 0.5, y = 0.5, snap = True):
    """
    Like ImageOps.fit, but zoomed and moved as described in get_framed_rect.
    Parts of the area that the image does not reach are transparent.
    """
    if (zoom, x, y) == (1, 0.5, 0.5):
        return ImageOps.fit(image, size, resample)

    left, top, width, height = get_framed_rect(image.size, size, zoom, x, y, snap)
    scale = width / image.width

    # Only scale the visible part, the whole image could get huge at a high zoom
    start_x, start_y = max(0, round(left)), max(0, round(top))
    end_x, end_y = min(size[0], round(left + width)), min(size[1], round(top + height))

    result = Image.new("RGBA", size)
    if start_x < end_x and start_y < end_y:
        box = (max(0, (start_x - left) / scale), max(0, (start_y - top) / scale),
               min(image.width, (end_x - left) / scale), min(image.height, (end_y - top) / scale))
        result.paste(image.resize((end_x - start_x, end_y - start_y), resample, box=box), (start_x, start_y))
    return result

def shrink_image(image):
        image = image.resize((50, 50), Image.Resampling.LANCZOS)
        bg = Image.new("RGB", (72, 72), (0, 0, 0))
        if image.has_transparency_data:
            bg.paste(image, (11, 11), image)
        else:
            bg.paste(image, (11, 11))
        return bg

def is_transparent(img: Image.Image):
    """
    Determines if an image has transparency.

    Args:
        img (PIL.Image.Image): The image to check for transparency.

    Returns:
        bool: True if the image has transparency, False otherwise.
    """
    return img.has_transparency_data

    if img.info.get("transparency", None) is not None:
        return True
    if img.mode == "P":
        transparent = img.info.get("transparency", -1)
        for _, index in img.getcolors():
            if index == transparent:
                return True
    elif img.mode == "RGBA":
        extrema = img.getextrema()
        if extrema[3][0] < 255:
            return True

    return False

def image2pixbuf(img, force_transparency=False):
    """
    Converts an image to a GdkPixbuf.Pixbuf object.

    Args:
        img (PIL.Image.Image): The image to convert.

    Returns:
        GdkPixbuf.Pixbuf: The converted GdkPixbuf.Pixbuf object.
    """
    img = img.convert("RGBA")
    force_transparency = True

    data = img.tobytes()
    w, h = img.size
    data = GLib.Bytes.new(data)
    transparent = True if force_transparency else is_transparent(img)
    channels = 4 if transparent else 3

    try:
        pix = GdkPixbuf.Pixbuf.new_from_bytes(data, GdkPixbuf.Colorspace.RGB,
                transparent, 8, w, h, w * channels)
        # Clean up memory
        data = None
        w, h = None, None
        del data
        return pix
    except TypeError as e:
         # This usually happens if the image is a non RGB image
         return