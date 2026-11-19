"""Türkçe dosya yollarında özgün ve renkli kanal okumasını denetler."""

import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from src.image_io import load_image, save_png


class ImageIOTests(unittest.TestCase):
    def test_unicode_png_roundtrip_and_color_flags(self):
        with tempfile.TemporaryDirectory(prefix="aes-image-io-") as folder:
            path = Path(folder) / "Türkçe klasör" / "görüntü.png"
            for shape in ((8, 12), (8, 12, 3), (8, 12, 4)):
                with self.subTest(shape=shape):
                    image = np.random.default_rng(7).integers(0, 256, shape, dtype=np.uint8)
                    save_png(image, path)
                    np.testing.assert_array_equal(load_image(path), image)
                    expected = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8),
                                            cv2.IMREAD_COLOR)
                    np.testing.assert_array_equal(load_image(path, cv2.IMREAD_COLOR), expected)
