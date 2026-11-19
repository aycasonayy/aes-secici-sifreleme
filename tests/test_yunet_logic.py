"""ONNX dosyası gerektirmeden YuNet yazılım akışını ve koordinat dönüşümünü sınar."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from experiments.evaluate_face_detection import (compare_detectors, comparison_markdown,
                                                  evaluate_dataset, main)
from src.image_io import save_png
from src.yunet import (FaceDetectionError, YUNET_MODEL_SHA256, YuNetDetector,
                       _load_yunet, detect_faces_yunet)


def face(x, y, width, height, score=0.9):
    return [x, y, width, height, *([0.0] * 10), score]


class YuNetLogicTests(unittest.TestCase):
    def make_detector(self, faces, **parameters):
        backend = Mock()
        backend.detect.return_value = (1, None if faces is None else np.array(faces, dtype=np.float32))
        with patch("src.yunet._load_yunet", return_value=backend):
            detector = YuNetDetector(**parameters)
        return detector, backend

    def test_invalid_images_rejected_before_model_loading(self):
        invalid = (None, [], np.zeros((8, 8), dtype=np.float32),
                   np.zeros((8, 8, 2), dtype=np.uint8), np.zeros((0, 8), dtype=np.uint8),
                   np.zeros((8, 0, 3), dtype=np.uint8), np.zeros((8,), dtype=np.uint8))
        with patch("src.yunet._load_yunet") as loader:
            for image in invalid:
                with self.subTest(shape=getattr(image, "shape", None)), self.assertRaises(ValueError):
                    detect_faces_yunet(image)
            loader.assert_not_called()

    def test_grayscale_bgr_bgra_and_single_channel_without_mutation(self):
        for channels in (None, 1, 3, 4):
            shape = (32, 64) if channels is None else (32, 64, channels)
            image = np.full(shape, 80, dtype=np.uint8)
            snapshot = image.copy()
            detector, backend = self.make_detector(None, input_size=(64, 64))
            with self.subTest(channels=channels):
                self.assertEqual(detector.detect(image), [])
                network_image = backend.detect.call_args.args[0]
                self.assertEqual(network_image.shape, (64, 64, 3))
                self.assertTrue(np.all(network_image[16:48] == 80))
                self.assertTrue(np.all(network_image[:16] == 0))
                self.assertTrue(np.all(network_image[48:] == 0))
                np.testing.assert_array_equal(image, snapshot)

    def test_single_image_function_uses_same_detector(self):
        backend = Mock()
        backend.detect.return_value = (1, np.array([face(1, 2, 4, 5)], dtype=np.float32))
        with patch("src.yunet._load_yunet", return_value=backend):
            result = detect_faces_yunet(np.zeros((64, 64, 3), dtype=np.uint8), input_size=(64, 64))
        self.assertEqual(result, [{"label": "face", "bbox": [1, 2, 4, 5]}])

    def test_upscale_and_letterbox_coordinates(self):
        detector, _ = self.make_detector([face(64, 192, 160, 96)])
        result = detector.detect(np.zeros((100, 200, 3), dtype=np.uint8))
        self.assertEqual(result, [{"label": "face", "bbox": [20, 10, 50, 30]}])

    def test_downscale_coordinates(self):
        detector, _ = self.make_detector([face(16, 24, 16, 8)], input_size=(64, 64))
        result = detector.detect(np.zeros((200, 400, 3), dtype=np.uint8))
        self.assertEqual(result, [{"label": "face", "bbox": [100, 50, 100, 50]}])

    def test_rectangular_input_and_resize_rounding(self):
        detector, _ = self.make_detector([face(32, 64, 64, 32)], input_size=(320, 192))
        result = detector.detect(np.zeros((33, 101, 3), dtype=np.uint8))
        self.assertEqual(result, [{"label": "face", "bbox": [10, 6, 21, 11]}])

    def test_boxes_clipped_and_invalid_or_low_score_rows_filtered(self):
        rows = [face(-5, -3, 20, 20), face(60, 60, 20, 20), face(80, 80, 5, 5),
                face(0, 0, -1, 3), face(0, 0, 3, 0), face(float("nan"), 0, 3, 3),
                face(0, 0, float("inf"), 3), face(0, 0, 3, 3, 0.1),
                face(0, 0, 3, 3, float("nan"))]
        detector, _ = self.make_detector(rows, input_size=(64, 64))
        result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))
        self.assertEqual([region["bbox"] for region in result], [[0, 0, 15, 17], [60, 60, 4, 4]])

    def test_float_boxes_round_outward_and_exact_duplicates_removed(self):
        detector, _ = self.make_detector([face(1.2, 2.2, 5.1, 6.1)] * 2, input_size=(64, 64))
        result = detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))
        self.assertEqual(result, [{"label": "face", "bbox": [1, 2, 6, 7]}])

    def test_zero_faces_returns_empty_list(self):
        detector, _ = self.make_detector(None)
        self.assertEqual(detector.detect(np.zeros((32, 32), dtype=np.uint8)), [])
        detector, _ = self.make_detector(np.empty((0, 15)))
        self.assertEqual(detector.detect(np.zeros((32, 32), dtype=np.uint8)), [])

    def test_invalid_output_shape_is_an_error(self):
        detector, _ = self.make_detector([[1, 2, 3, 4, 0.9]])
        with self.assertRaisesRegex(FaceDetectionError, "beklenmeyen biçimde"):
            detector.detect(np.zeros((32, 32), dtype=np.uint8))

    def test_opencv_detection_error_is_not_a_successful_empty_result(self):
        detector, backend = self.make_detector(None)
        backend.detect.side_effect = cv2.error("Çıkarım başarısız")
        with self.assertRaisesRegex(FaceDetectionError, "yüz tespiti başarısız"):
            detector.detect(np.zeros((32, 32), dtype=np.uint8))

    def test_invalid_configuration_rejected_before_model_loading(self):
        cases = [{"input_size": size} for size in ((0, 32), (33, 64), (True, 64), (64,), 640)]
        cases += [{name: value} for name in ("score_threshold", "nms_threshold")
                  for value in (0, -1, 1.1, True, "0.6", float("nan"))]
        with patch("src.yunet._load_yunet") as loader:
            for parameters in cases:
                with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                    YuNetDetector(**parameters)
            loader.assert_not_called()

    def test_missing_model_has_clear_error(self):
        with tempfile.TemporaryDirectory(prefix="aes-yunet-missing-") as folder:
            with self.assertRaisesRegex(FaceDetectionError, "YuNet modeli okunamadı"):
                YuNetDetector(model_path=Path(folder) / "missing.onnx")

    def test_corrupt_model_or_lfs_pointer_rejected_before_opencv(self):
        with tempfile.TemporaryDirectory(prefix="aes-yunet-corrupt-") as folder:
            path = Path(folder) / "invalid.onnx"
            path.write_bytes(b"version https://git-lfs.github.com/spec/v1\n")
            with patch("src.yunet.cv2.FaceDetectorYN.create") as create:
                with self.assertRaisesRegex(FaceDetectionError, "SHA-256"):
                    YuNetDetector(model_path=path)
                create.assert_not_called()

    def test_loader_uses_memory_buffer_and_cpu_parameters(self):
        with patch("src.yunet.Path.read_bytes", return_value=b"model-stub"), \
                patch("src.yunet.hashlib.sha256") as digest, \
                patch("src.yunet.cv2.FaceDetectorYN.create") as create:
            digest.return_value.hexdigest.return_value = YUNET_MODEL_SHA256
            _load_yunet("unused.onnx", (640, 640), 0.6, 0.3)
        arguments = create.call_args.args
        self.assertEqual(arguments[0], "onnx")
        self.assertEqual(arguments[1].tobytes(), b"model-stub")
        self.assertEqual(arguments[2].size, 0)
        self.assertEqual(arguments[3:7], ((640, 640), 0.6, 0.3, 5000))
        self.assertEqual(arguments[7:], (cv2.dnn.DNN_BACKEND_OPENCV, cv2.dnn.DNN_TARGET_CPU))


class YuNetEvaluationLogicTests(unittest.TestCase):
    def test_yunet_evaluation_counts_faces_and_false_positives_without_haar(self):
        with tempfile.TemporaryDirectory(prefix="aes-yunet-eval-") as directory:
            folder = Path(directory)
            labels = {"image.png": {"size": [64, 32], "boxes": [
                {"label": "face", "bbox": [1, 1, 10, 10]},
                {"label": "license-plate", "bbox": [20, 1, 10, 10]}]}}
            (folder / "labels.json").write_text(json.dumps(labels), encoding="utf-8")
            save_png(np.zeros((32, 64, 3), dtype=np.uint8), folder / "image.png")
            with patch("experiments.evaluate_face_detection.YuNetDetector") as factory, \
                    patch("experiments.evaluate_face_detection.detect_faces") as haar:
                factory.return_value.detect.return_value = [
                    {"label": "face", "bbox": [1, 1, 10, 10]},
                    {"label": "face", "bbox": [20, 1, 10, 10]}]
                report = evaluate_dataset(folder, method="yunet")
                haar.assert_not_called()
                factory.return_value.detect.assert_called_once()
            self.assertEqual((report["tp"], report["fp"], report["fn"]), (1, 1, 0))
            self.assertEqual(report["parameters"]["input_size"], [640, 640])
            self.assertFalse(report["equalize_histogram"])
            self.assertEqual(report["method"], "yunet")

    def test_comparison_keeps_haar_and_all_four_predeclared_configurations(self):
        with patch("experiments.evaluate_face_detection.evaluate_dataset", return_value={}) as evaluate:
            self.assertEqual(len(compare_detectors("unused")), 5)
        self.assertNotIn("method", evaluate.call_args_list[0].kwargs)
        configurations = [(call.kwargs["input_size"], call.kwargs["score_threshold"])
                          for call in evaluate.call_args_list[1:]]
        self.assertEqual(configurations, [((640, 640), 0.6), ((640, 640), 0.9),
                                          ((1280, 1280), 0.6), ((1280, 1280), 0.9)])

    def test_markdown_and_comparison_command_write_only_requested_temporary_file(self):
        report = {"method": "haar", "parameters": {}, "iou_threshold": 0.75,
                  "image_count": 1, "ground_truth_count": 1, "opencv_version": "test",
                  "tp": 1, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0,
                  "mean_matched_iou": 0.9, "per_image": []}
        table = comparison_markdown([report])
        self.assertIn("IoU ≥ 0.75", table)
        self.assertIn("%100.00", table)
        with tempfile.TemporaryDirectory(prefix="aes-yunet-markdown-") as folder:
            path = Path(folder) / "comparison.md"
            with patch("experiments.evaluate_face_detection.compare_detectors", return_value=[report]), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--method", "compare", "--markdown", str(path)]), 0)
            self.assertEqual(path.read_text(encoding="utf-8"), table)
