"""Gerçek Tesseract motoru ve tur/eng modelleri gerektiren sentetik testler.

Motor yoksa bu testler sessizce atlanmaz. Mantık/mock testleri ayrı dosyadadır.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import cv2
import numpy as np

from experiments.evaluate_sensitive_text import evaluate_synthetic_ocr
from experiments.synthetic_ocr_data import create_synthetic_dataset, synthetic_tc_number
from src.image_io import load_image
from src.ocr import TesseractOCR, detect_sensitive_text, is_valid_tc_id
from src.roi import box_iou


class RealOCRIntegrationTests(unittest.TestCase):
    def test_real_engine_and_blank_image(self):
        engine = TesseractOCR()
        self.assertTrue(engine.version().lower().startswith("tesseract"))
        self.assertEqual(detect_sensitive_text(np.full((120, 300), 255, dtype=np.uint8), engine=engine), [])

    def test_real_ocr_all_color_formats_and_tc_geometry_without_logging(self):
        with tempfile.TemporaryDirectory(prefix="aes-real-ocr-") as folder:
            labels = create_synthetic_dataset(folder)
            image = load_image(Path(folder) / "images/synthetic_01.png")
            reference = next(region["bbox"] for region in labels["synthetic_01.png"]["entities"] if region["label"] == "tc_id")
            engine = TesseractOCR()
            for array in (image, cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)):
                with self.subTest(shape=array.shape):
                    snapshot = array.copy()
                    stdout, stderr = io.StringIO(), io.StringIO()
                    with redirect_stdout(stdout), redirect_stderr(stderr):
                        regions = detect_sensitive_text(array, engine=engine)
                    self.assertTrue(any(region["label"] == "tc_id" and box_iou(region["bbox"], reference) >= 0.5 for region in regions))
                    self.assertTrue(all(set(region) == {"label", "bbox"} for region in regions))
                    self.assertEqual(stdout.getvalue() + stderr.getvalue(), "")
                    np.testing.assert_array_equal(array, snapshot)

    def test_full_synthetic_evaluation_separates_real_ocr_and_ideal_text(self):
        report = evaluate_synthetic_ocr()
        self.assertTrue(report["real_ocr"])
        self.assertEqual((report["image_count"], report["reference_count"]), (12, 24))
        result = report["actual"]["overall"]
        self.assertEqual(result["tp"] + result["fn"], 24)
        self.assertGreater(result["tp"], 0)
        ideal = report["ideal_text_only"]["overall"]
        self.assertEqual((ideal["tp"], ideal["fp"], ideal["fn"]), (24, 0, 0))
        # Ölçüm çıktısında ham OCR ve referans numaraları bulunmamalıdır.
        serialized = json.dumps(report)
        self.assertNotIn(synthetic_tc_number(41001), serialized)
        self.assertNotIn("@example.invalid", serialized)
        self.assertFalse(any("words" in row or "entities" in row for row in report["per_image"]))
