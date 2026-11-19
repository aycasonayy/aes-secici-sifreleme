"""Gerçek ONNX modeli ve OpenCV FaceDetectorYN gerektiren entegrasyon testleri.

Bu testler model eksikse sessizce atlanmaz; eksik kurulum açıkça başarısız olur.
Modelden bağımsız kontroller tests/test_yunet_logic.py içindedir.
"""

import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from src.image_io import load_image
from src.yunet import YUNET_MODEL_PATH, YUNET_MODEL_SHA256, YuNetDetector, detect_faces_yunet

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class YuNetModelTests(unittest.TestCase):
    def assert_regions_in_bounds(self, regions, image):
        self.assertIsInstance(regions, list)
        for region in regions:
            self.assertEqual(region["label"], "face")
            x, y, width, height = region["bbox"]
            self.assertTrue(all(type(value) is int for value in region["bbox"]))
            self.assertGreater(width, 0)
            self.assertGreater(height, 0)
            self.assertGreaterEqual(x, 0)
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(x + width, image.shape[1])
            self.assertLessEqual(y + height, image.shape[0])

    def test_official_model_checksum_and_blank_inference(self):
        self.assertEqual(hashlib.sha256(YUNET_MODEL_PATH.read_bytes()).hexdigest(), YUNET_MODEL_SHA256)
        self.assertEqual(YuNetDetector().detect(np.zeros((64, 96, 3), dtype=np.uint8)), [])

    def test_unicode_model_path_and_real_gray_bgr_bgra_images(self):
        original = load_image(PROJECT_ROOT / "images/selected/image_08.png")
        images = (original, cv2.cvtColor(original, cv2.COLOR_BGR2GRAY),
                  cv2.cvtColor(original, cv2.COLOR_BGR2BGRA))
        with tempfile.TemporaryDirectory(prefix="aes-yunet-real-") as folder:
            model_path = Path(folder) / "Türkçe model" / "yüz.onnx"
            model_path.parent.mkdir()
            shutil.copy2(YUNET_MODEL_PATH, model_path)
            for image in images:
                with self.subTest(shape=image.shape):
                    snapshot = image.copy()
                    regions = detect_faces_yunet(image, model_path=model_path)
                    self.assertGreater(len(regions), 0)
                    self.assert_regions_in_bounds(regions, image)
                    np.testing.assert_array_equal(image, snapshot)

    def test_large_network_input_returns_original_coordinates(self):
        image = load_image(PROJECT_ROOT / "images/selected/image_08.png")
        for size in ((640, 640), (1280, 1280)):
            with self.subTest(size=size):
                regions = detect_faces_yunet(image, input_size=size)
                self.assertGreater(len(regions), 0)
                self.assert_regions_in_bounds(regions, image)
