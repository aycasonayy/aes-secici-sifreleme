"""Yüz tespiti, kutu güvenliği ve etiketlerden bağımsız değerlendirme testleri."""

import json
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from experiments.evaluate_face_detection import evaluate_dataset, match_boxes
from src.crypto_core import decrypt_image, encrypt_image
from src.image_io import save_png
from src.roi import DETECTION_PARAMETERS, _load_face_cascade, box_iou, detect_faces

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class FaceDetectionTests(unittest.TestCase):
    def detect_with_boxes(self, image, boxes):
        classifier = Mock()
        classifier.detectMultiScale.return_value = boxes
        with patch("src.roi._load_face_cascade", return_value=classifier):
            result = detect_faces(image)
        return result, classifier

    def check_channels(self, shape, conversion=None):
        image = np.random.default_rng(4).integers(0, 256, shape, dtype=np.uint8)
        snapshot = image.copy()
        result, classifier = self.detect_with_boxes(image, np.array([[2, 3, 10, 12]], dtype=np.int32))
        self.assertEqual(result, [{"label": "face", "bbox": [2, 3, 10, 12]}])
        gray = cv2.cvtColor(image, conversion) if conversion is not None else image.reshape(32, 40)
        np.testing.assert_array_equal(classifier.detectMultiScale.call_args.args[0],
                                      cv2.equalizeHist(gray))
        self.assertEqual(classifier.detectMultiScale.call_args.kwargs, DETECTION_PARAMETERS)
        np.testing.assert_array_equal(image, snapshot)
        self.assertTrue(all(type(value) is int for value in result[0]["bbox"]))

    def test_grayscale(self):
        self.check_channels((32, 40))

    def test_single_channel_array(self):
        self.check_channels((32, 40, 1))

    def test_bgr(self):
        self.check_channels((32, 40, 3), cv2.COLOR_BGR2GRAY)

    def test_bgra(self):
        self.check_channels((32, 40, 4), cv2.COLOR_BGRA2GRAY)

    def test_invalid_images_rejected_before_detection(self):
        invalid = (None, [], np.zeros((8, 8), dtype=np.float32),
                   np.zeros((8, 8), dtype=np.uint16), np.zeros((8, 8), dtype=bool),
                   np.zeros((8,), dtype=np.uint8), np.zeros((8, 8, 2), dtype=np.uint8),
                   np.zeros((8, 8, 3, 1), dtype=np.uint8))
        with patch("src.roi._load_face_cascade") as loader:
            for image in invalid:
                with self.subTest(image_type=type(image), shape=getattr(image, "shape", None)):
                    with self.assertRaises(ValueError):
                        detect_faces(image)
            loader.assert_not_called()

    def test_empty_images_rejected(self):
        for shape in ((0, 8), (8, 0), (0, 0, 3), (8, 8, 0)):
            with self.subTest(shape=shape), self.assertRaises(ValueError):
                detect_faces(np.zeros(shape, dtype=np.uint8))

    def test_no_detections_returns_empty_list(self):
        result, _ = self.detect_with_boxes(np.zeros((32, 40, 3), dtype=np.uint8), ())
        self.assertEqual(result, [])

    def test_real_bundled_model_loads_and_blank_image_has_no_faces(self):
        self.assertFalse(_load_face_cascade().empty())
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            self.assertEqual(detect_faces(np.zeros((64, 64, 3), dtype=np.uint8)), [])

    def test_missing_model_warns_without_fabricating_faces(self):
        with patch("src.roi.Path.read_text", side_effect=FileNotFoundError("Model yok")):
            with self.assertWarnsRegex(RuntimeWarning, "Yüz tespiti çalıştırılamadı"):
                self.assertEqual(detect_faces(np.zeros((32, 40), dtype=np.uint8)), [])

    def test_invalid_model_warns_without_fabricating_faces(self):
        with patch("src.roi.cv2.CascadeClassifier") as classifier:
            classifier.return_value.read.return_value = False
            with self.assertWarns(RuntimeWarning):
                self.assertEqual(detect_faces(np.zeros((32, 40), dtype=np.uint8)), [])

    def test_detection_error_warns_without_fabricating_faces(self):
        classifier = Mock()
        classifier.detectMultiScale.side_effect = cv2.error("Tespit hatası")
        with patch("src.roi._load_face_cascade", return_value=classifier):
            with self.assertWarns(RuntimeWarning):
                self.assertEqual(detect_faces(np.zeros((32, 40), dtype=np.uint8)), [])

    def test_coordinates_are_clipped_and_invalid_boxes_filtered(self):
        boxes = [[-4, -3, 10, 10], [95, 75, 20, 20], [120, 0, 10, 10],
                 [-20, -20, 5, 5], [0, 0, 0, 10], [0, 0, -1, 10],
                 [1.5, 2, 3, 4], [True, 2, 3, 4], [1, 2, 3], None]
        result, _ = self.detect_with_boxes(np.zeros((80, 100), dtype=np.uint8), boxes)
        self.assertEqual([region["bbox"] for region in result], [[0, 0, 6, 7], [95, 75, 5, 5]])

    def test_duplicate_boxes_suppressed_and_distinct_faces_kept(self):
        boxes = [[11, 11, 20, 20], [10, 10, 20, 20], [10, 10, 20, 20], [50, 10, 20, 20]]
        result, _ = self.detect_with_boxes(np.zeros((80, 100), dtype=np.uint8), boxes)
        self.assertEqual([region["bbox"] for region in result], [[10, 10, 20, 20], [50, 10, 20, 20]])

    def test_regions_work_with_existing_encryption_core(self):
        image = np.random.default_rng(5).integers(0, 256, (32, 40, 3), dtype=np.uint8)
        regions, _ = self.detect_with_boxes(image, [[2, 3, 10, 12]])
        encrypted, metadata = encrypt_image(image, regions, "Test-Parola-123")
        restored, report = decrypt_image(encrypted, metadata, "Test-Parola-123")
        self.assertTrue(report["all_ok"])
        self.assertEqual(metadata["regions"][0]["box"], regions[0]["bbox"])
        np.testing.assert_array_equal(restored, image)


class FaceEvaluationTests(unittest.TestCase):
    def test_iou_known_values(self):
        self.assertEqual(box_iou([0, 0, 10, 10], [0, 0, 10, 10]), 1.0)
        self.assertEqual(box_iou([0, 0, 10, 10], [20, 20, 10, 10]), 0.0)
        self.assertAlmostEqual(box_iou([0, 0, 10, 10], [5, 0, 10, 10]), 1 / 3)

    def test_matching_is_one_to_one_and_respects_iou_threshold(self):
        matches = match_boxes([[0, 0, 10, 10]] * 2, [[0, 0, 10, 10], [30, 30, 10, 10]])
        self.assertEqual(len(matches), 1)
        self.assertEqual(match_boxes([[0, 0, 10, 10]], [[5, 0, 10, 10]], 0.5), [])
        self.assertEqual(len(match_boxes([[0, 0, 10, 10]], [[0, 0, 10, 10]], 1.0)), 1)

    def test_matching_maximizes_count_in_ambiguous_case(self):
        predictions = [[1, 0, 10, 10], [0, 0, 6, 10]]
        truths = [[0, 0, 10, 10], [4, 0, 10, 10]]
        matches = match_boxes(predictions, truths, 0.5)
        self.assertEqual(len(matches), 2)
        self.assertEqual(len({match["ground_truth_index"] for match in matches}), 2)
        self.assertEqual(len({match["prediction_index"] for match in matches}), 2)

    def test_invalid_matching_threshold_rejected(self):
        for threshold in (0, -0.1, 1.1, float("nan"), True):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                match_boxes([], [], threshold)

    def create_dataset(self, folder):
        labels = {
            "one.png": {"size": [24, 24], "boxes": [
                {"label": "face", "bbox": [1, 1, 8, 8]},
                {"label": "license-plate", "bbox": [12, 12, 8, 8]}]},
            "two.png": {"size": [24, 24], "boxes": [
                {"label": "license-plate", "bbox": [1, 1, 8, 8]}]},
        }
        for name in labels:
            save_png(np.zeros((24, 24, 3), dtype=np.uint8), folder / name)
        (folder / "labels.json").write_text(json.dumps(labels), encoding="utf-8")

    def test_only_faces_scored_but_false_positives_on_negative_images_count(self):
        with tempfile.TemporaryDirectory(prefix="aes-face-test-") as directory:
            folder = Path(directory)
            self.create_dataset(folder)
            before = {path.name: path.read_bytes() for path in folder.iterdir()}
            regions = [{"label": "face", "bbox": [1, 1, 8, 8]}]
            with patch("experiments.evaluate_face_detection.detect_faces", return_value=regions):
                report = evaluate_dataset(folder, visualization_dir=folder / "visuals")
            self.assertEqual((report["tp"], report["fp"], report["fn"]), (1, 1, 0))
            self.assertEqual(report["ground_truth_count"], 1)
            self.assertEqual(report["precision"], 0.5)
            self.assertEqual(report["recall"], 1.0)
            self.assertEqual(len(list((folder / "visuals").glob("*.png"))), 2)
            for name, data in before.items():
                self.assertEqual((folder / name).read_bytes(), data)

    def test_missing_faces_and_undefined_precision_are_reported(self):
        with tempfile.TemporaryDirectory(prefix="aes-face-test-") as directory:
            folder = Path(directory)
            self.create_dataset(folder)
            with patch("experiments.evaluate_face_detection.detect_faces", return_value=[]):
                report = evaluate_dataset(folder)
            self.assertEqual((report["tp"], report["fp"], report["fn"]), (0, 0, 1))
            self.assertIsNone(report["precision"])
            self.assertEqual(report["recall"], 0.0)

    def test_detector_error_fails_evaluation_instead_of_reporting_zero_detections(self):
        def fail_detection(image):
            warnings.warn("Model yüklenemedi", RuntimeWarning)
            return []

        with tempfile.TemporaryDirectory(prefix="aes-face-test-") as directory:
            folder = Path(directory)
            self.create_dataset(folder)
            with patch("experiments.evaluate_face_detection.detect_faces", side_effect=fail_detection):
                with self.assertRaises(RuntimeWarning):
                    evaluate_dataset(folder)

    def test_all_36_images_are_evaluated_with_real_model(self):
        report = evaluate_dataset(PROJECT_ROOT / "images/selected")
        self.assertEqual(report["image_count"], 36)
        self.assertEqual(report["ground_truth_count"], 632)
        self.assertEqual(report["tp"] + report["fn"], 632)
        self.assertEqual(report["tp"] + report["fp"], report["prediction_count"])
        for row in report["per_image"]:
            self.assertTrue(all(match["iou"] >= 0.5 for match in row["matches"]))
