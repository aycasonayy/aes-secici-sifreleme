"""Birleşik tespiti ve CLI akışını model çalıştırmadan denetler."""

import io
import unittest
import warnings
from contextlib import redirect_stdout
from unittest.mock import patch

import numpy as np

from experiments.evaluate_detection_pipeline import _covered_area, box_coverage, coverage_metrics
from src import cli, detection


class DetectionTests(unittest.TestCase):
    def setUp(self):
        self.image = np.zeros((40, 50, 3), dtype=np.uint8)
        cache = patch.object(detection, "_detectors", {})
        cache.start()
        self.addCleanup(cache.stop)

    def test_output_padding_and_clipping(self):
        with patch.object(detection, "YuNetDetector") as detector:
            detector.return_value.detect.return_value = [{"label": "face", "bbox": [0, 30, 20, 10]}]
            result = detection.detect_sensitive_regions(self.image, enable=("face",))
        self.assertIsInstance(result, list)
        self.assertEqual(result, [{"label": "face", "bbox": [0, 29, 22, 11],
                                   "score": None, "source": "yunet", "pii_type": None}])

    def test_merge_only_overlapping_regions_in_same_class(self):
        first = {"label": "face", "bbox": [2, 2, 10, 10], "score": 0.7}
        second = {"label": "face", "bbox": [6, 2, 10, 10], "score": 0.8}
        distant = {"label": "face", "bbox": [30, 2, 10, 10]}
        plate = {"label": "plate", "bbox": first["bbox"]}
        with (patch.object(detection, "YuNetDetector") as face,
              patch.object(detection, "PlateDetector") as plates):
            face.return_value.detect.return_value = [first, second, distant]
            plates.return_value.detect.return_value = [plate]
            result = detection.detect_sensitive_regions_detailed(self.image, enable=("face", "plate"), padding=0)
        self.assertEqual([r["bbox"] for r in result.raw_regions], [r["bbox"] for r in (first, second, distant, plate)])
        regions = result.regions
        self.assertEqual([r["bbox"] for r in regions], [[2, 2, 14, 10], [30, 2, 10, 10], [2, 2, 10, 10]])
        self.assertEqual(regions[0]["score"], 0.8)
        self.assertEqual(regions[2]["label"], "plate")

    def test_unavailable_detectors_warn_and_other_detector_continues(self):
        plate = {"label": "plate", "bbox": [2, 2, 10, 10]}
        with (patch.object(detection, "YuNetDetector", side_effect=detection.FaceDetectionError()),
              patch.object(detection, "PlateDetector") as plates,
              patch.object(detection, "TesseractOCR", side_effect=detection.OCREngineError("ham metin"))):
            plates.return_value.detect.return_value = [plate]
            result = detection.detect_sensitive_regions_detailed(self.image)
        self.assertEqual([r["label"] for r in result.regions], ["plate"])
        self.assertEqual(len(result.warnings), 2)
        self.assertIn("Tesseract", result.warnings[1])
        self.assertNotIn("ham metin", repr(result))
        self.assertEqual(set(result.timings_ms), {"yunet", "yolox", "ocr"})
        self.assertGreaterEqual(result.total_ms, sum(result.timings_ms.values()))

    def test_haar_runtime_warning_is_reported(self):
        def unavailable(image):
            warnings.warn("Model bulunamadı.", RuntimeWarning)
            return []

        with patch.object(detection, "detect_faces", side_effect=unavailable):
            result = detection.detect_sensitive_regions_detailed(self.image, enable=("face",), face_method="haar")
        self.assertEqual(result.regions, [])
        self.assertIn("haar", result.warnings[0])

    def test_ocr_metadata_is_filtered_and_boxes_are_copied(self):
        raw = {"label": "email", "bbox": [3, 5, 20, 10], "text": "raw@example.invalid"}
        with (patch.object(detection, "TesseractOCR") as engine,
              patch.object(detection, "detect_sensitive_text", return_value=[raw]) as detect):
            result = detection.detect_sensitive_regions(self.image, enable=("text",), padding=0, ocr_profile="fast")
        engine.assert_called_once_with(profile="fast")
        detect.assert_called_once_with(self.image, engine=engine.return_value)
        self.assertEqual(result, [{"label": "text", "bbox": [3, 5, 20, 10], "score": None,
                                   "source": "ocr", "pii_type": "email"}])
        boxes = detection.to_encryption_boxes(result)
        self.assertEqual(boxes, [{"label": "text", "bbox": [3, 5, 20, 10]}])
        boxes[0]["bbox"][0] = 0
        self.assertEqual(result[0]["bbox"][0], 3)

    def test_coverage_counts_overlapping_pixels_once(self):
        truth = [0, 0, 10, 10]
        self.assertEqual(box_coverage(truth, []), 0)
        self.assertEqual(box_coverage(truth, [[-2, 0, 8, 10], [4, 0, 8, 5]]), 0.8)

    def test_coverage_metrics_include_misses_and_count_the_ninety_percent_threshold(self):
        predictions = [[0, 0, 9, 10], [8, 0, 1, 10], [20, 0, 5, 10]]
        truths = [[0, 0, 10, 10], [20, 0, 10, 10], [40, 0, 10, 10]]
        fractions = [box_coverage(truth, predictions) for truth in truths]
        self.assertEqual(fractions, [0.9, 0.5, 0])
        metrics = coverage_metrics(fractions, _covered_area(predictions), 300)
        self.assertAlmostEqual(metrics["mean_coverage"], 1.4 / 3)
        self.assertAlmostEqual(metrics["mean_coverage_detected"], 0.7)
        self.assertEqual(metrics["fully_covered_ratio"], 1 / 3)
        self.assertEqual(metrics["covered_area_overhead"], 140 / 300)
        self.assertIsNone(coverage_metrics([0], 0, 100)["mean_coverage_detected"])

    def test_models_load_once_and_ocr_cache_is_keyed_by_profile(self):
        with (patch.object(detection, "YuNetDetector") as face,
              patch.object(detection, "PlateDetector") as plates,
              patch.object(detection, "TesseractOCR") as ocr,
              patch.object(detection, "detect_sensitive_text", return_value=[]) as text):
            first = detection.detect_sensitive_regions_detailed(self.image)
            second = detection.detect_sensitive_regions_detailed(self.image, ocr_profile="hybrid")
            detection.detect_sensitive_regions_detailed(self.image, enable=("text",), ocr_profile="fast")
        face.assert_called_once_with()
        plates.assert_called_once_with()
        self.assertEqual(face.return_value.detect.call_count, 2)
        self.assertEqual(plates.return_value.detect.call_count, 2)
        self.assertEqual([call.kwargs for call in ocr.call_args_list], [{"profile": "hybrid"}, {"profile": "fast"}])
        self.assertEqual(text.call_count, 3)
        self.assertEqual(set(first.model_load_ms), {"yunet", "yolox", "ocr"})
        self.assertEqual(second.model_load_ms, {})
        self.assertEqual(set(second.timings_ms), {"yunet", "yolox", "ocr"})


class DetectionCLITests(unittest.TestCase):
    def setUp(self):
        self.image = np.zeros((40, 50, 3), dtype=np.uint8)
        self.region = {"label": "face", "bbox": [1, 2, 8, 9], "score": None, "source": "yunet", "pii_type": None}

    def test_auto_options_combine_detected_and_explicit_boxes(self):
        argv = ["encrypt", "--image", "görüntü.png", "--auto", "--auto-types", "face,plate",
                "--padding", "0.2", "--boxes", "20,20,5,6", "--password", "Test-Parola-123"]
        result = detection.DetectionResult([self.region], ["Örnek tespit uyarısı."], {}, 0)
        with (patch.object(cli, "setup_console"), patch.object(cli, "load_image", return_value=self.image),
              patch.object(cli, "detect_sensitive_regions_detailed", return_value=result) as detect,
              patch.object(cli, "encrypt_image", return_value=(self.image, {"regions": [{}]})) as encrypt,
              patch.object(cli, "save_png"), patch.object(cli, "save_metadata"),
              redirect_stdout(io.StringIO()) as output):
            self.assertEqual(cli.main(argv), 0)
        detect.assert_called_once_with(self.image, enable=("face", "plate"), padding=0.2)
        encrypt.assert_called_once_with(self.image, [{"label": "face", "bbox": [1, 2, 8, 9]},
                                                    {"label": "region", "bbox": [20, 20, 5, 6]}], "Test-Parola-123")
        self.assertIn("yunet", output.getvalue())
        self.assertIn("Örnek tespit uyarısı.", output.getvalue())

    def test_empty_or_unapproved_selection_never_encrypts(self):
        argv = ["encrypt", "--image", "görüntü.png", "--auto"]
        cases = (([], [], "iptal"), ([self.region], ["--review"], "iptal"),
                 ([self.region], ["--review"], EOFError()))
        for regions, options, answer in cases:
            input_options = {"side_effect": answer} if isinstance(answer, EOFError) else {"return_value": answer}
            with (self.subTest(options=options), patch.object(cli, "setup_console"),
                  patch.object(cli, "load_image", return_value=self.image),
                  patch.object(cli, "detect_sensitive_regions_detailed",
                               return_value=detection.DetectionResult(regions, [], {}, 0)),
                  patch.object(cli, "_show_regions"), patch("builtins.input", **input_options),
                  patch.object(cli, "read_password") as password, patch.object(cli, "encrypt_image") as encrypt,
                  redirect_stdout(io.StringIO())):
                self.assertEqual(cli.main(argv + options), 4)
                password.assert_not_called()
                encrypt.assert_not_called()

    def test_review_removes_and_adds_boxes_before_confirmation(self):
        added = {"label": "region", "bbox": [12, 13, 5, 6]}
        with (patch.object(cli, "_show_regions"), patch.object(cli, "_select_boxes", return_value=[added]),
              patch("builtins.input", side_effect=["1", "ekle", "onay"]), redirect_stdout(io.StringIO())):
            result = cli._review_regions(self.image, [self.region])
        self.assertEqual(detection.to_encryption_boxes(result), [added])

    def test_blank_review_input_shows_help_then_eof_cancels(self):
        with (patch.object(cli, "_show_regions") as preview,
              patch("builtins.input", side_effect=["  ", EOFError()]), redirect_stdout(io.StringIO()) as output):
            self.assertEqual(cli._review_regions(self.image, [self.region]), [])
        preview.assert_called_once()
        self.assertIn("1 3 → kutu çıkar, ekle → fareyle ekle, onay → şifrele, iptal → çık", output.getvalue())
        self.assertIn("İptal edildi.", output.getvalue())
        self.assertNotIn("Uyarı", output.getvalue())

    def test_decrypt_missing_image_reports_encrypt_instruction(self):
        filename = "bulunmayan/görüntü_enc.png"
        with (patch.object(cli, "setup_console"), patch.object(cli.Path, "exists", return_value=False),
              patch.object(cli, "load_encrypted_image") as load, redirect_stdout(io.StringIO()) as output):
            self.assertEqual(cli.main(["decrypt", "--image", filename]), 4)
        load.assert_not_called()
        self.assertIn(f"Dosya bulunamadı: {filename}. Önce encrypt ile şifreleyin.", output.getvalue())
