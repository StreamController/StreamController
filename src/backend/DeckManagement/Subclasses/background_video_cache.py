import bz2
import hashlib
import os
import pickle
import sys
import threading
import time
from collections import OrderedDict
from PIL import Image
import cv2
from StreamDeck.ImageHelpers import PILHelper
import indexed_bzip2 as ibz2
from loguru import logger as log

import globals as gl
from src.backend.DeckManagement.ImageHelpers import fit_framed
from src.backend.Utils.AtomicSaveUtils import atomic_write

VID_CACHE = os.path.join(gl.DATA_PATH, "cache", "videos")
os.makedirs(VID_CACHE, exist_ok=True)
_VIDEO_HASH_CACHE: dict[tuple[str, int, int], str] = {}
_VIDEO_HASH_CACHE_LOCK = threading.Lock()

# Import typing
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from src.backend.DeckManagement.DeckController import DeckController

class BackgroundVideoCache:
    def __init__(self, video_path, deck_controller: "DeckController", framing: dict = None) -> None:
        self.deck_controller = deck_controller
        self.framing = framing or {} # Arguments for fit_framed
        self.lock = threading.Lock()

        self.video_path = video_path
        self.cache = OrderedDict()
        self.last_decoded_frame = None
        self.last_frame_index = -1

        if self._is_gif():
            self.gif = Image.open(video_path)
            self.n_frames = getattr(self.gif, "n_frames", 1)
        else:
            self.cap = cv2.VideoCapture(video_path)
            self.n_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))

        self.video_md5 = self.get_video_hash()

        self.key_layout = self.deck_controller.deck.key_layout()
        self.key_layout_str = f"{self.key_layout[0]}x{self.key_layout[1]}"
        self.key_count = self.deck_controller.deck.key_count()
        self.key_size = self.deck_controller.deck.key_image_format()['size']
        self.spacing = self.deck_controller.key_spacing

        self.cache_stored = False
        self._closed = False
        thread = threading.Thread(target=self.load_cache, name="load_video_cache")
        thread.daemon = True
        thread.start()

        if self.is_cache_complete():
            log.info("Cache is complete. Closing the video capture.")
            self.release()
        else:
            log.info("Cache is not complete. Continuing with video capture.")

        self.last_tiles: list[Image.Image] = []

        self.do_caching = gl.settings_manager.get_app_settings().get("performance", {}).get("cache-videos", True)

    def _is_gif(self) -> bool:
        return os.path.splitext(self.video_path)[1].lower() == ".gif"

    def get_tiles(self, n):
        if self._closed:
            return [self.deck_controller.generate_alpha_key() for _ in range(self.deck_controller.deck.key_count())]
        # Check if cache is available (video may have been closed)
        if not hasattr(self, 'cache') or self.cache is None:
            return [self.deck_controller.generate_alpha_key() for _ in range(self.deck_controller.deck.key_count())]

        n = min(n, self.n_frames - 1)
        tiles = None
        with self.lock:
            if self.is_cache_complete():
                if not self._is_gif():
                    self.cap.release()
                return self.cache.get(n, None)

            # Otherwise, continue with video capture
            # Check if the frame is already decoded
            if n in self.cache:
                return self.cache[n]

            # If the requested frame is before the last decoded one, reset the capture
            if n < self.last_frame_index:
                if not self._is_gif():
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, n)
                self.last_frame_index = n - 1

            # Decode frames until the nth frame
            while self.last_frame_index < n:
                if self._is_gif():
                    try:
                        self.gif.seek(self.last_frame_index + 1)
                    except EOFError:
                        break  # Reached the end of the GIF
                    pil_image = self.gif.convert("RGBA")
                else:
                    success, frame = self.cap.read()
                    if not success:
                        break  # Reached the end of the video
                    frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    pil_image = Image.fromarray(frame_rgb)
                self.last_frame_index += 1

                # Resize the image
                full_sized = self.create_full_deck_sized_image(pil_image)

                tiles: list[Image.Image] = []
                for key in range(self.key_count):
                    current_tiles = self.crop_key_image_from_deck_sized_image(full_sized, key)
                    tiles.append(current_tiles)

                if self.do_caching and self.cache is not None:
                    self.cache[self.last_frame_index] = tiles
                self.last_tiles = tiles
                

                full_sized.close()
                pil_image.close()


        # Return the last decoded frame if the nth frame is not available
        if len(self.last_tiles) > 0:
            tiles = self.last_tiles
        if tiles is None:
            tiles = [self.deck_controller.generate_alpha_key() for _ in range(self.deck_controller.deck.key_count())]
        
        if self.cache is not None:
            return self.cache.get(n, tiles)
        return tiles
    
    def create_full_deck_sized_image(self, frame: Image.Image) -> Image.Image:
        key_rows, key_cols = self.key_layout
        key_width, key_height = self.key_size
        spacing_x, spacing_y = self.spacing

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
        return fit_framed(frame, full_deck_image_size, Image.Resampling.HAMMING, **self.framing)
    
    def crop_key_image_from_deck_sized_image(self, image: Image.Image, key):
        # deck = self.deck_controller.deck
        key_rows, key_cols = self.key_layout
        key_width, key_height = self.key_size
        spacing_x, spacing_y = self.spacing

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

        # Create a new key-sized image, and paste in the cropped section of the
        # larger image.

        return segment

    def get_video_hash(self) -> str:
        try:
            stat = os.stat(self.video_path)
            cache_key = (self.video_path, int(stat.st_mtime_ns), int(stat.st_size))
        except Exception:
            cache_key = None

        if cache_key is not None:
            with _VIDEO_HASH_CACHE_LOCK:
                cached_hash = _VIDEO_HASH_CACHE.get(cache_key)
            if cached_hash is not None:
                return cached_hash

        sha1sum = hashlib.md5()
        with open(self.video_path, 'rb') as video:
            block = video.read(2**16)
            while len(block) != 0:
                sha1sum.update(block)
                block = video.read(2**16)
            digest = sha1sum.hexdigest()

        if cache_key is not None:
            with _VIDEO_HASH_CACHE_LOCK:
                _VIDEO_HASH_CACHE[cache_key] = digest
        return digest
        
    def get_cache_path(self) -> str:
        # The cached frames are already framed, so every framing needs its own file
        name = "_".join([self.video_md5, *(f"{key}{value}" for key, value in sorted(self.framing.items()))])
        return os.path.join(VID_CACHE, self.key_layout_str, f"{name}.cache")

    def save_cache_threaded(self):
        t = threading.Thread(target=self.save_cache, name="save_video_cache")
        t.start()
        
    @log.catch
    def save_cache(self):
        """
        Store cache using pickle
        """
        if self.cache_stored:
            return
        self.cache_stored = True
        
        start = time.time()
        cache_path = self.get_cache_path()
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)

        data = self.cache.copy()

        with atomic_write(cache_path, "wb") as raw_f:
            with bz2.open(raw_f, "wb") as f:
                pickle.dump(data, f)

        log.success(f"Saved cache in {time.time() - start:.2f} seconds")
        self.last_save = time.time()
        del data


    @log.catch
    def load_cache(self, key_index: int = None):
        if self._closed:
            return
        cache_path = self.get_cache_path()
        if not os.path.exists(cache_path):
            return
        
        # with open(os.path.join(VID_CACHE, "3x5", f"{self.video_md5}.pkl"), "rb") as f:
            # self.cache = pickle.load(f)
        
        # return
        _time = time.time()
        try:
            with ibz2.open(cache_path, parallelization=os.cpu_count()) as f:
                loaded_cache = pickle.load(f)
            with self.lock:
                if self._closed:
                    return
                self.cache = OrderedDict(sorted(loaded_cache.items(), key=lambda x: x[0]))
            del loaded_cache
            log.success(f"Loaded cache in {time.time() - _time:.2f} seconds")
        except Exception as e:
            os.remove(cache_path)
            log.error(f"Failed to load cache: {e}")
            return

    def is_cache_complete(self) -> bool:
        if not hasattr(self, 'cache') or self.cache is None:
            return False
        if self.n_frames != len(self.cache):
            return False
        
        for key in self.cache:
            if len(self.cache[key]) != self.key_count:
                return False

        return True

    def close(self) -> None:
        import gc
        self._closed = True
        with self.lock:
            if self._is_gif():
                if hasattr(self, "gif") and self.gif is not None:
                    self.gif.close()
            else:
                self.cap.release()

        if hasattr(self, 'cache') and self.cache is not None:
            for n in list(self.cache.keys()):
                for f in self.cache[n]:
                    if f is not None:
                        f.close()

            self.cache.clear()
        if hasattr(self, "last_tiles") and self.last_tiles is not None:
            for tile in self.last_tiles:
                if tile is not None:
                    tile.close()
            self.last_tiles = []
        self.cache = None
        gc.collect()
