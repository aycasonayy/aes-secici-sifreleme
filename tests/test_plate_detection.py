"""Plaka tespitinin modelden bağımsız mantığı ve gerçek ONNX entegrasyonu."""

import hashlib
import io
import json
import math
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from experiments.evaluate_plate_detection import evaluate_plates, main
from src.image_io import load_image, save_png
from src.plates import (PLATE_MODEL_PATH, PLATE_MODEL_SHA256, PlateDetectionError,
                        PlateDetector, _load_plate_model, _yolox_grid, detect_plates)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def output_with_boxes(boxes):
    """Kontrollü YOLOX çıktısı üretir; gerçek görüntü değerlendirmesinde kullanılmaz."""
    output = np.zeros((1, 8400, 6), dtype=np.float32)
    for index, (x, y, width, height), objectness, class_score in boxes:
        if index < 6400:
            stride, offset, cells = 8, index, 80
        elif index < 8000:
            stride, offset, cells = 16, index - 6400, 40
        else:
            stride, offset, cells = 32, index - 8000, 20
        output[0, index] = [(x + width / 2) / stride - offset % cells,
                            (y + height / 2) / stride - offset // cells,
                            math.log(width / stride), math.log(height / stride),
                            objectness, class_score]
    return output


class PlateDetectionLogicTests(unittest.TestCase):
    def make_detector(self, output=None, **parameters):
        network = Mock()
        network.forward.return_value = np.zeros((1, 8400, 6), dtype=np.float32) if output is None else output
        with patch("src.plates._load_plate_model", return_value=network):
            detector = PlateDetector(**parameters)
        return detector, network

    def test_invalid_and_empty_images_rejected_before_model_loading(self):
        invalid = (None, [], np.zeros((8, 8), dtype=np.float32), np.zeros((8, 8), dtype=bool),
                   np.zeros((8, 8), dtype=np.uint16), np.zeros((8,), dtype=np.uint8),
                   np.zeros((8, 8, 2), dtype=np.uint8), np.zeros((0, 8), dtype=np.uint8),
                   np.zeros((8, 0, 3), dtype=np.uint8), np.zeros((8, 8, 0), dtype=np.uint8))
        with patch("src.plates._load_plate_model") as loader:
            for image in invalid:
                with self.subTest(shape=getattr(image, "shape", None)), self.assertRaises(ValueError):
                    detect_plates(image)
            loader.assert_not_called()

    def test_color_channels_padding_and_raw_float_input_without_mutation(self):
        for channels in (None, 1, 3, 4):
            shape = (32, 64) if channels is None else (32, 64, channels)
            image = np.full(shape, 80, dtype=np.uint8)
            if channels in (3, 4):
                image[:, :, :3] = [10, 20, 30]
            snapshot = image.copy()
            detector, network = self.make_detector()
            with self.subTest(channels=channels):
                self.assertEqual(detector.detect(image), [])
                blob = network.setInput.call_args.args[0]
                self.assertEqual(blob.shape, (1, 3, 640, 640))
                self.assertEqual(blob.dtype, np.float32)
                expected = [10, 20, 30] if channels in (3, 4) else [80, 80, 80]
                np.testing.assert_array_equal(blob[0, :, 0, 0], expected)
                self.assertTrue(np.all(blob[:, :, 320:] == 114))
                np.testing.assert_array_equal(image, snapshot)

    def test_grid_order_and_stride_boundaries(self):
        grid, strides = _yolox_grid()
        for index, expected_grid, expected_stride in (
                (0, [0, 0], 8), (79, [79, 0], 8), (80, [0, 1], 8),
                (6399, [79, 79], 8), (6400, [0, 0], 16),
                (7999, [39, 39], 16), (8000, [0, 0], 32), (8399, [19, 19], 32)):
            with self.subTest(index=index):
                np.testing.assert_array_equal(grid[index], expected_grid)
                self.assertEqual(strides[index], expected_stride)

    def test_upscale_coordinates_without_centered_padding(self):
        output = output_with_boxes([(8000, (64, 32, 32, 32), 0.9, 1.0)])
        detector, _ = self.make_detector(output)
        self.assertEqual(detector.detect(np.zeros((100, 200, 3), dtype=np.uint8)),
                         [{"label": "plate", "bbox": [20, 10, 10, 10]}])

    def test_downscale_coordinates(self):
        output = output_with_boxes([(8000, (64, 32, 32, 32), 0.9, 1.0)])
        detector, _ = self.make_detector(output)
        self.assertEqual(detector.detect(np.zeros((640, 1280, 3), dtype=np.uint8)),
                         [{"label": "plate", "bbox": [128, 64, 64, 64]}])

    def test_coordinate_clipping_and_fully_outside_boxes(self):
        output = output_with_boxes([(8000, (-16, -16, 32, 32), 0.9, 1.0),
                                    (8001, (624, 624, 32, 32), 0.8, 1.0),
                                    (8002, (800, 800, 32, 32), 0.7, 1.0)])
        detector, _ = self.make_detector(output)
        self.assertEqual([region["bbox"] for region in detector.detect(np.zeros((64, 64), dtype=np.uint8))],
                         [[0, 0, 2, 2], [62, 62, 2, 2]])

    def test_nms_prefers_higher_score_and_keeps_distinct_boxes(self):
        output = output_with_boxes([(8000, (64, 64, 32, 32), 0.95, 1.0),
                                    (8001, (66, 64, 32, 32), 0.7, 1.0),
                                    (8002, (160, 64, 32, 32), 0.8, 1.0)])
        detector, _ = self.make_detector(output)
        self.assertEqual(detector.detect(np.zeros((640, 640, 3), dtype=np.uint8)),
                         [{"label": "plate", "bbox": [64, 64, 32, 32]},
                          {"label": "plate", "bbox": [160, 64, 32, 32]}])

    def test_objectness_times_class_score_controls_filter(self):
        output = output_with_boxes([(8000, (64, 64, 32, 32), 0.5, 0.5),
                                    (8001, (160, 64, 32, 32), 0.8, 0.5)])
        detector, _ = self.make_detector(output)
        self.assertEqual(detector.detect(np.zeros((640, 640), dtype=np.uint8)),
                         [{"label": "plate", "bbox": [160, 64, 32, 32]}])

    def test_nan_infinity_invalid_probabilities_and_overflow_filtered(self):
        output = output_with_boxes([(8000, (64, 64, 32, 32), 0.9, 1.0)])
        for index in range(1, 5):
            output[0, index] = output[0, 8000]
        output[0, 1, 0] = float("nan")
        output[0, 2, 2] = float("inf")
        output[0, 3, 4] = 2.0
        output[0, 4, 2] = 1000
        detector, _ = self.make_detector(output)
        regions = detector.detect(np.zeros((640, 640), dtype=np.uint8))
        self.assertEqual(regions, [{"label": "plate", "bbox": [64, 64, 32, 32]}])

    def test_single_image_api_returns_common_plate_format(self):
        output = output_with_boxes([(8000, (64, 64, 32, 32), 0.9, 1.0)])
        network = Mock()
        network.forward.return_value = output
        with patch("src.plates._load_plate_model", return_value=network):
            self.assertEqual(detect_plates(np.zeros((640, 640, 3), dtype=np.uint8)),
                             [{"label": "plate", "bbox": [64, 64, 32, 32]}])

    def test_no_plate_returns_empty_list(self):
        detector, _ = self.make_detector()
        self.assertEqual(detector.detect(np.zeros((64, 96), dtype=np.uint8)), [])

    def test_invalid_output_shape_and_inference_error_are_not_empty_success(self):
        detector, network = self.make_detector(np.zeros((1, 10, 6), dtype=np.float32))
        with self.assertRaisesRegex(PlateDetectionError, "8400"):
            detector.detect(np.zeros((32, 32), dtype=np.uint8))
        network.forward.side_effect = cv2.error("Çıkarım hatası")
        with self.assertRaisesRegex(PlateDetectionError, "Plaka tespiti başarısız"):
            detector.detect(np.zeros((32, 32), dtype=np.uint8))

    def test_invalid_thresholds_rejected_before_loading(self):
        with patch("src.plates._load_plate_model") as loader:
            for name in ("score_threshold", "nms_threshold"):
                for value in (0, -1, 1.1, True, "0.3", float("nan")):
                    with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                        PlateDetector(**{name: value})
            loader.assert_not_called()

    def test_missing_and_corrupt_models_have_clear_errors(self):
        with tempfile.TemporaryDirectory(prefix="aes-plate-errors-") as directory:
            path = Path(directory) / "model.onnx"
            with self.assertRaisesRegex(PlateDetectionError, "Plaka modeli okunamadı"):
                PlateDetector(model_path=path)
            path.write_bytes(b"version https://git-lfs.github.com/spec/v1\n")
            with patch("src.plates.cv2.dnn.readNetFromONNX") as reader:
                with self.assertRaisesRegex(PlateDetectionError, "boyutu veya SHA-256"):
                    PlateDetector(model_path=path)
                reader.assert_not_called()

    def test_memory_loader_sets_opencv_cpu_and_reports_load_error(self):
        with patch("src.plates.Path.read_bytes", return_value=b"stub"), \
                patch("src.plates.PLATE_MODEL_SIZE", 4), \
                patch("src.plates.hashlib.sha256") as digest, \
                patch("src.plates.cv2.dnn.readNetFromONNX") as reader:
            digest.return_value.hexdigest.return_value = PLATE_MODEL_SHA256
            reader.return_value.empty.return_value = False
            network = _load_plate_model("unused.onnx")
            self.assertEqual(reader.call_args.args[0].tobytes(), b"stub")
            network.setPreferableBackend.assert_called_once_with(cv2.dnn.DNN_BACKEND_OPENCV)
            network.setPreferableTarget.assert_called_once_with(cv2.dnn.DNN_TARGET_CPU)
            reader.side_effect = cv2.error("Model hatası")
            with self.assertRaisesRegex(PlateDetectionError, "yüklenemedi"):
                _load_plate_model("unused.onnx")


class PlateEvaluationTests(unittest.TestCase):
    def create_dataset(self, folder):
        labels = {"one.png": {"size": [64, 32], "boxes": [
            {"label": "license-plate", "bbox": [1, 1, 10, 8]},
            {"label": "face", "bbox": [30, 1, 8, 8]}]},
            "two.png": {"size": [64, 32], "boxes": [
                {"label": "face", "bbox": [1, 1, 10, 8]}]}}
        (folder / "labels.json").write_text(json.dumps(labels), encoding="utf-8")
        for name in labels:
            save_png(np.zeros((32, 64, 3), dtype=np.uint8), folder / name)

    def test_only_plate_labels_scored_and_negative_image_false_positive_counted(self):
        with tempfile.TemporaryDirectory(prefix="aes-plate-eval-") as directory:
            folder = Path(directory)
            self.create_dataset(folder)
            before = {path.name: path.read_bytes() for path in folder.iterdir()}
            with patch("experiments.evaluate_plate_detection.PlateDetector") as factory:
                factory.return_value.detect.return_value = [{"label": "plate", "bbox": [1, 1, 10, 8]}]
                report = evaluate_plates(folder, visualization_dir=folder / "visuals")
            self.assertEqual(report["image_count"], 2)
            self.assertEqual(report["ground_truth_count"], 1)
            self.assertEqual((report["tp"], report["fp"], report["fn"]), (1, 1, 0))
            self.assertEqual((report["precision"], report["recall"]), (0.5, 1.0))
            self.assertEqual(len(list((folder / "visuals").glob("*.png"))), 2)
            for name, data in before.items():
                self.assertEqual((folder / name).read_bytes(), data)

    def test_missed_plates_and_undefined_precision_reported(self):
        with tempfile.TemporaryDirectory(prefix="aes-plate-eval-") as directory:
            folder = Path(directory)
            self.create_dataset(folder)
            with patch("experiments.evaluate_plate_detection.PlateDetector") as factory:
                factory.return_value.detect.return_value = []
                report = evaluate_plates(folder)
            self.assertEqual((report["tp"], report["fp"], report["fn"]), (0, 0, 1))
            self.assertIsNone(report["precision"])
            self.assertEqual(report["recall"], 0)

    def test_model_error_stops_evaluation_instead_of_fabricating_metrics(self):
        with tempfile.TemporaryDirectory(prefix="aes-plate-eval-") as directory:
            folder = Path(directory)
            self.create_dataset(folder)
            with patch("experiments.evaluate_plate_detection.PlateDetector") as factory:
                factory.return_value.detect.side_effect = PlateDetectionError("Model çalışmıyor")
                with self.assertRaises(PlateDetectionError):
                    evaluate_plates(folder)

    def test_markdown_command_writes_only_temporary_report(self):
        with tempfile.TemporaryDirectory(prefix="aes-plate-eval-") as directory:
            folder = Path(directory)
            self.create_dataset(folder)
            path = folder / "report.md"
            with patch("experiments.evaluate_plate_detection.PlateDetector") as factory:
                factory.return_value.detect.return_value = []
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(main(["--selected-dir", str(folder), "--markdown", str(path)]), 0)
            text = path.read_text(encoding="utf-8")
            self.assertIn("genellenebilir doğruluk garantisi değildir", text)
            self.assertIn("tanımsız", text)

    def test_missing_model_command_exits_with_clear_error(self):
        with tempfile.TemporaryDirectory(prefix="aes-plate-eval-") as directory:
            folder = Path(directory)
            self.create_dataset(folder)
            stderr = io.StringIO()
            with redirect_stderr(stderr), self.assertRaises(SystemExit) as result:
                main(["--selected-dir", str(folder), "--model", str(folder / "missing.onnx")])
            self.assertEqual(result.exception.code, 4)
            self.assertIn("Plaka modeli okunamadı", stderr.getvalue())


class PlateModelTests(unittest.TestCase):
    """Bu sınıf gerçek ONNX modelini gerektirir; eksikse sessizce atlanmaz."""

    def test_model_hash_and_blank_image(self):
        self.assertEqual(hashlib.sha256(PLATE_MODEL_PATH.read_bytes()).hexdigest(), PLATE_MODEL_SHA256)
        self.assertEqual(PlateDetector().detect(np.zeros((64, 96, 3), dtype=np.uint8)), [])

    def test_real_image_and_unicode_model_path_in_all_color_formats(self):
        image = load_image(PROJECT_ROOT / "images/selected/image_01.png")
        images = (image, cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), cv2.cvtColor(image, cv2.COLOR_BGR2BGRA))
        with tempfile.TemporaryDirectory(prefix="aes-plate-model-") as directory:
            path = Path(directory) / "Türkçe model" / "plaka.onnx"
            path.parent.mkdir()
            shutil.copy2(PLATE_MODEL_PATH, path)
            detector = PlateDetector(model_path=path)
            for original in images:
                with self.subTest(shape=original.shape):
                    snapshot = original.copy()
                    regions = detector.detect(original)
                    self.assertGreater(len(regions), 0)
                    for region in regions:
                        self.assertEqual(region["label"], "plate")
                        x, y, width, height = region["bbox"]
                        self.assertTrue(all(type(value) is int for value in region["bbox"]))
                        self.assertGreater(width, 0)
                        self.assertGreater(height, 0)
                        self.assertGreaterEqual(x, 0)
                        self.assertGreaterEqual(y, 0)
                        self.assertLessEqual(x + width, original.shape[1])
                        self.assertLessEqual(y + height, original.shape[0])
                    np.testing.assert_array_equal(original, snapshot)

    def test_real_model_evaluates_all_36_images_and_22_plates(self):
        report = evaluate_plates(PROJECT_ROOT / "images/selected")
        self.assertEqual(report["image_count"], 36)
        self.assertEqual(report["ground_truth_count"], 22)
        self.assertEqual(report["tp"] + report["fn"], 22)
        self.assertEqual(report["tp"] + report["fp"], report["prediction_count"])
        self.assertTrue(all(match["iou"] >= 0.5 for row in report["per_image"] for match in row["matches"]))
