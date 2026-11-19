"""Gerçek OCR motoru gerektirmeyen biçim, sınıflandırma ve adaptör testleri."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from experiments.synthetic_ocr_data import create_synthetic_dataset, synthetic_tc_number
from experiments.evaluate_sensitive_text import evaluate_synthetic_ocr, ocr_markdown, score_regions
from src.ocr import (OCREngineError, OCRWord, TesseractOCR, classify_sensitive_words,
                     detect_sensitive_text, is_valid_tc_id, normalize_phone)


def artificial_tc():
    # İlk dokuz basamak yapay bir dizidir; kontrol basamakları bağımsız olarak 4 ve 0'dır.
    return "".join(str(number) for number in range(8, -1, -1)) + "40"


def words_from_parts(parts, line=(1, 1, 1, 1), y=10):
    words, x = [], 10
    for part in parts:
        width = max(8, len(part) * 8)
        words.append(OCRWord(part, (x, y, width, 20), line))
        x += width + 4
    return words


class SensitiveTextLogicTests(unittest.TestCase):
    def test_artificial_tc_checksum_and_separated_formats(self):
        number = artificial_tc()
        self.assertTrue(is_valid_tc_id(number))
        for separator in (" ", ".", "-", "/"):
            with self.subTest(separator=separator):
                self.assertTrue(is_valid_tc_id(separator.join((number[:3], number[3:6], number[6:9], number[9:]))))

    def test_tc_rejects_bad_check_digits_and_invalid_formats(self):
        number = artificial_tc()
        invalid = (None, 123, True, "", number[:-1], number + "1", "0" + number[1:],
                   number[:-1] + "1", number[:9] + "50", number[:4] + "O" + number[5:],
                   "１２３４５６７８９０１", "+" + number)
        for value in invalid:
            with self.subTest(value_type=type(value)):
                self.assertFalse(is_valid_tc_id(value))

    def test_common_turkey_phone_formats(self):
        examples = ("+90 (555) 010 00 01", "0090 555 010 00 01", "0555 010 00 01",
                    "555.010.00.01", "0(555)010-00-01", "90 555 010 00 01", "0555/010/00/01")
        for text in examples:
            with self.subTest(format_length=len(text)):
                self.assertEqual(normalize_phone(text), "+905550100001")
        self.assertEqual(normalize_phone("0212 010 00 04"), "+902120100004")
        self.assertEqual(normalize_phone("+90 850 010 00 01"), "+908500100001")

    def test_invalid_phone_formats_and_ocr_letters_not_corrected(self):
        for text in (None, True, "", "+44 555 010 00 01", "15550100001", "055501000011",
                     "+5550100001", "0555 O10 00 01", "0555 000 00 00", "1234567890"):
            self.assertIsNone(normalize_phone(text))

    def test_tc_split_across_words_is_fully_covered(self):
        number = artificial_tc()
        words = words_from_parts([number[:3], number[3:6], number[6:9], number[9:]])
        result = classify_sensitive_words(words, (100, 1000))
        right = words[-1].bbox[0] + words[-1].bbox[2]
        self.assertEqual(result, [{"label": "tc_id", "bbox": [10, 10, right - 10, 20]}])

    def test_phone_and_email_split_across_words(self):
        phone = words_from_parts(["+90", "(555)", "010", "00", "01"])
        email = words_from_parts(["demo", "@", "example", ".", "invalid"], line=(1, 1, 1, 2), y=50)
        result = classify_sensitive_words(phone + email, (100, 1000))
        self.assertEqual([item["label"] for item in result], ["phone", "email"])
        for regions, words in ((result[0], phone), (result[1], email)):
            right = words[-1].bbox[0] + words[-1].bbox[2]
            self.assertEqual(regions["bbox"], [10, words[0].bbox[1], right - 10, 20])

    def test_multiple_types_on_same_line(self):
        words = words_from_parts(["TC:", artificial_tc(), "TEL:", "05550100001", "MAIL:", "demo@example.invalid"])
        result = classify_sensitive_words(words, (100, 1600))
        self.assertEqual([region["label"] for region in result], ["tc_id", "phone", "email"])
        self.assertTrue(all(set(region) == {"label", "bbox"} for region in result))

    def test_full_ocr_word_is_protected_when_it_contains_sensitive_substring(self):
        result = classify_sensitive_words([OCRWord("TC:" + artificial_tc(), (10, 10, 160, 20))], (100, 1000))
        self.assertEqual(result, [{"label": "tc_id", "bbox": [10, 10, 160, 20]}])

    def test_wrong_ocr_characters_can_cause_misses(self):
        number = artificial_tc()
        words = words_from_parts([number[:5] + "O" + number[6:]])
        self.assertEqual(classify_sensitive_words(words, (100, 1000)), [])
        words = words_from_parts(["+90", "555", "O10", "00", "01"])
        self.assertEqual(classify_sensitive_words(words, (100, 1000)), [])

    def test_long_numeric_run_is_not_scanned_as_valid_substrings(self):
        for text in (artificial_tc() + "2", artificial_tc() + " 2", "1 05550100001 3"):
            self.assertEqual(classify_sensitive_words(words_from_parts([text]), (100, 1000)), [])

    def test_email_validation_and_neutral_text_false_positives(self):
        neutral = ["SENTETIK URUN BELGESI", "Referans: 1234567890", "demo@@example.invalid",
                   ".demo@example.invalid", "demo..test@example.invalid", "demo@example.c", "demo(at)example.invalid"]
        for text in neutral:
            self.assertEqual(classify_sensitive_words([OCRWord(text, (1, 1, 500, 20))], (100, 1000)), [])
        self.assertEqual(classify_sensitive_words([OCRWord("demo@example.invalid", (1, 1, 300, 20))], (100, 1000))[0]["label"], "email")

    def test_different_lines_and_distant_fields_are_not_concatenated(self):
        number = artificial_tc()
        words = [OCRWord(number[:6], (10, 10, 50, 20), (1, 1, 1, 1)),
                 OCRWord(number[6:], (10, 50, 50, 20), (1, 1, 1, 2))]
        self.assertEqual(classify_sensitive_words(words, (100, 1000)), [])
        words = [OCRWord(number[:6], (10, 10, 50, 20)), OCRWord(number[6:], (800, 10, 50, 20))]
        self.assertEqual(classify_sensitive_words(words, (100, 1000)), [])

    def test_coordinates_clipped_and_empty_boxes_ignored(self):
        words = [OCRWord(artificial_tc(), (-10, -5, 120, 30)),
                 OCRWord("demo@example.invalid", (200, 200, 10, 10))]
        self.assertEqual(classify_sensitive_words(words, (20, 100)),
                         [{"label": "tc_id", "bbox": [0, 0, 100, 20]}])
        with self.assertRaises(ValueError):
            classify_sensitive_words([OCRWord("test", (float("nan"), 0, 10, 10))], (20, 100))

    def test_duplicate_ocr_words_and_regions_do_not_duplicate_output(self):
        first = OCRWord(artificial_tc(), (10, 10, 100, 20))
        same_line = OCRWord(artificial_tc(), (12, 10, 100, 20))
        self.assertEqual(len(classify_sensitive_words([first, same_line], (100, 1000))), 1)
        other_line = OCRWord(artificial_tc(), (12, 10, 100, 20), (1, 1, 1, 2))
        self.assertEqual(classify_sensitive_words([first, other_line], (100, 1000)),
                         [{"label": "tc_id", "bbox": [10, 10, 102, 20]}])

    def test_no_words_and_invalid_image_shape(self):
        self.assertEqual(classify_sensitive_words([], (100, 100)), [])
        with self.assertRaises(ValueError):
            classify_sensitive_words([], (0, 100))

    def test_invalid_images_rejected_before_loading_engine(self):
        invalid = (None, [], np.zeros((0, 10), dtype=np.uint8), np.zeros((10, 0, 3), dtype=np.uint8),
                   np.zeros((10, 10, 2), dtype=np.uint8), np.zeros((10, 10), dtype=np.float32))
        with patch("src.ocr.TesseractOCR") as engine:
            for image in invalid:
                with self.assertRaises(ValueError):
                    detect_sensitive_text(image)
            engine.assert_not_called()

    def test_common_output_format_and_no_raw_text_logging(self):
        engine = Mock()
        engine.read_words.return_value = [OCRWord(artificial_tc(), (10, 10, 100, 20))]
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = detect_sensitive_text(np.zeros((100, 200, 3), dtype=np.uint8), engine=engine)
        self.assertEqual(result, [{"label": "tc_id", "bbox": [10, 10, 100, 20]}])
        self.assertEqual(stdout.getvalue() + stderr.getvalue(), "")
        self.assertNotIn(artificial_tc(), repr(engine.read_words.return_value))


class TesseractAdapterMockTests(unittest.TestCase):
    """Yerel Tesseract programını çalıştırmadan TSV ve hata yönetimini doğrular."""

    def engine(self, **parameters):
        with patch.object(TesseractOCR, "_verify_models"):
            return TesseractOCR(command=sys.executable, **parameters)

    def tsv(self, text, x=20, y=30, width=100, height=20):
        header = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        return (header + f"5\t1\t1\t1\t1\t1\t{x}\t{y}\t{width}\t{height}\t90\t{text}\n").encode("utf-8")

    def test_grayscale_bgr_bgra_and_single_channel(self):
        engine = self.engine()
        payload = self.tsv(artificial_tc())
        for shape in ((50, 100), (50, 100, 1), (50, 100, 3), (50, 100, 4)):
            image = np.full(shape, 150, dtype=np.uint8)
            snapshot = image.copy()
            with self.subTest(shape=shape), patch.object(engine, "_run", return_value=payload) as run:
                words = engine.read_words(image)
                self.assertEqual(words[0].bbox, (10, 15, 50, 10))
                encoded = np.frombuffer(run.call_args.args[1], dtype=np.uint8)
                self.assertEqual(cv2.imdecode(encoded, cv2.IMREAD_UNCHANGED).shape, (100, 200))
                np.testing.assert_array_equal(image, snapshot)

    def test_tsv_coordinate_clipping(self):
        engine = self.engine()
        with patch.object(engine, "_run", return_value=self.tsv(artificial_tc(), -20, -10, 200, 100)):
            self.assertEqual(engine.read_words(np.zeros((50, 100), dtype=np.uint8))[0].bbox, (0, 0, 90, 45))

    def test_bad_tsv_is_clear_error_without_payload(self):
        engine = self.engine()
        with patch.object(engine, "_run", return_value=b"PRIVATE_SENTINEL"), self.assertRaises(OCREngineError) as error:
            engine.read_words(np.zeros((20, 20), dtype=np.uint8))
        self.assertNotIn("PRIVATE_SENTINEL", str(error.exception))

    def test_native_error_timeout_and_stderr_not_exposed(self):
        engine = self.engine()
        result = Mock(returncode=1, stdout=b"PRIVATE_SENTINEL", stderr=b"PRIVATE_SENTINEL")
        with patch("src.ocr.subprocess.run", return_value=result), self.assertRaises(OCREngineError) as error:
            engine._run(["stdin", "stdout"], b"PNG")
        self.assertNotIn("PRIVATE_SENTINEL", str(error.exception))
        with patch("src.ocr.subprocess.run", side_effect=subprocess.TimeoutExpired("tesseract", 1)):
            with self.assertRaisesRegex(OCREngineError, "zaman aşımı"):
                engine._run([])
        with patch("src.ocr.subprocess.run", side_effect=OSError):
            with self.assertRaisesRegex(OCREngineError, "çalıştırılamadı"):
                engine._run([])

    def test_missing_engine_and_missing_or_corrupt_models(self):
        with tempfile.TemporaryDirectory(prefix="aes-ocr-errors-") as folder:
            with self.assertRaisesRegex(OCREngineError, "motoru bulunamadı"):
                TesseractOCR(command=str(Path(folder) / "missing.exe"))
            with self.assertRaisesRegex(OCREngineError, "modeli okunamadı"):
                TesseractOCR(command=sys.executable, model_dir=folder)
            (Path(folder) / "eng.traineddata").write_bytes(b"bad-model")
            with self.assertRaisesRegex(OCREngineError, "SHA-256"):
                TesseractOCR(command=sys.executable, model_dir=folder)

    def test_invalid_parameters_rejected(self):
        for parameters in ({"scale": True}, {"scale": 0}, {"scale": 5}, {"scale": float("nan")},
                           {"timeout": 0}, {"timeout": True}):
            with self.assertRaises(ValueError):
                self.engine(**parameters)

    def test_empty_tsv_word_set_is_not_an_error(self):
        engine = self.engine()
        with patch.object(engine, "_run", return_value=self.tsv("")):
            self.assertEqual(engine.read_words(np.zeros((20, 20), dtype=np.uint8)), [])


class SyntheticEvaluationLogicTests(unittest.TestCase):
    def test_generated_data_and_labels_are_separate_and_artificial(self):
        with tempfile.TemporaryDirectory(prefix="aes-synthetic-check-") as folder:
            labels = create_synthetic_dataset(folder)
            self.assertEqual(len(labels), 12)
            self.assertEqual(sum(len(entry["entities"]) for entry in labels.values()), 24)
            stored = json.loads((Path(folder) / "labels.json").read_text(encoding="utf-8"))
            self.assertEqual(len(stored), 12)
            self.assertTrue(all(entry["synthetic"] for entry in labels.values()))
            self.assertEqual(len(list((Path(folder) / "images").glob("*.png"))), 12)
            self.assertTrue(all(is_valid_tc_id(synthetic_tc_number(41000 + index)) for index in range(1, 9)))
            for entry in labels.values():
                width, height = entry["size"]
                for region in entry["entities"]:
                    x, y, w, h = region["bbox"]
                    self.assertTrue(x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= width and y + h <= height)

    def test_matching_keeps_sensitive_classes_separate(self):
        result = score_regions([{"label": "tc_id", "bbox": [1, 1, 20, 20]}],
                               [{"label": "phone", "bbox": [1, 1, 20, 20]}])
        self.assertEqual(result["tc_id"], {"tp": 0, "fp": 1, "fn": 0})
        self.assertEqual(result["phone"], {"tp": 0, "fp": 0, "fn": 1})

    def test_mock_evaluation_cannot_be_reported_as_real_ocr(self):
        engine = Mock()
        engine.read_words.return_value = []
        engine.version.return_value = "MOCK"
        report = evaluate_synthetic_ocr(engine=engine)
        self.assertFalse(report["real_ocr"])
        text = ocr_markdown(report)
        self.assertIn("Mock/özel motor + sınıflandırma", text)
        self.assertNotIn("Gerçek OCR + sınıflandırma", text)
        self.assertEqual(report["actual"]["overall"]["fn"], 24)
