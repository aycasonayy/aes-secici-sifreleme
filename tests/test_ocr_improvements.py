"""OCR iyileştirmelerinin motor bağımsız regresyonları; yalnızca yapay metin."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from xml.sax.saxutils import escape

import numpy as np

from experiments.synthetic_ocr_holdout import create_holdout_dataset
from src.ocr import (BEST_MODEL_HASH, OCREngineError, OCRWord, TesseractOCR,
                     classify_sensitive_words, _replace_lines)
from tests.test_sensitive_text import artificial_tc, words_from_parts


def choices_hocr(text="demo@1@example.invalid", zero_support=12):
    groups = []
    for index, character in enumerate(text):
        alternatives = f'<span id="choice_{index}_0" title="x_confs 90">{escape(character)}</span>'
        if index == text.find("@"):
            alternatives += f'<span id="choice_{index}_1" title="x_confs {zero_support}">0</span>'
        groups.append(f'<span id="lstm_choices_{index}">{alternatives}</span>')
    return ('<html><span class="ocrx_word" title="bbox 10 20 410 60">'
            + escape(text) + ''.join(groups) + '</span></html>').encode()


class OCRImprovementLogicTests(unittest.TestCase):
    def test_line_replacement_preserves_reading_order_without_duplicate_words(self):
        first = OCRWord("baslik", (1, 1, 20, 10), (1,))
        middle = OCRWord("parca", (1, 20, 20, 10), (2,))
        last = OCRWord("son", (1, 40, 20, 10), (3,))
        repaired = OCRWord("onarilan", middle.bbox, middle.line_id)
        self.assertEqual(_replace_lines([first, middle, middle, last], {(2,): [repaired]}),
                         [first, repaired, last])

    def test_split_local_part_and_domain_keep_full_geometry(self):
        words = words_from_parts(["demo", "01", "@", "exam", "ple", ".", "invalid"])
        regions = classify_sensitive_words(words, (100, 1000))
        self.assertEqual(regions, [{"label": "email", "bbox": [10, 10, words[-1].bbox[0]+words[-1].bbox[2]-10, 20]}])

    def test_legacy_classifier_remains_reproducible(self):
        words = words_from_parts(["demo", "01", "@", "exam", "ple", ".", "invalid"])
        self.assertNotEqual(classify_sensitive_words(words, (100, 1000), repair=False),
                            classify_sensitive_words(words, (100, 1000)))

    def test_unicode_phone_punctuation_without_digit_substitution(self):
        words = words_from_parts(["＋90", "（555）", "012–00–01"])
        self.assertEqual(classify_sensitive_words(words, (100, 1000))[0]["label"], "phone")
        self.assertEqual(classify_sensitive_words(words_from_parts(["＋90", "555", "O12", "00", "01"]), (100, 1000)), [])

    def test_unicode_email_punctuation(self):
        regions = classify_sensitive_words(words_from_parts(["demo＠sample．invalid"]), (100, 1000))
        self.assertEqual(regions[0]["label"], "email")

    def test_multiple_at_signs_not_repaired_by_regex(self):
        for text in ("demo@1@example.invalid", "demo@@sample.invalid", "a@2@b@sample.invalid"):
            self.assertEqual(classify_sensitive_words(words_from_parts([text]), (100, 1000)), [])

    def test_no_missing_at_invention_or_general_letter_digit_replacement(self):
        for text in ("demo01sample.invalid", "demo(at)sample.invalid", "0555 O12 00 01"):
            self.assertEqual(classify_sensitive_words(words_from_parts([text]), (100, 1000)), [])

    def test_email_fragments_on_separate_lines_not_joined(self):
        words = words_from_parts(["demo"])
        words += words_from_parts(["@", "sample", ".", "invalid"], line=(1, 1, 1, 2), y=50)
        self.assertEqual(classify_sensitive_words(words, (100, 1000)), [])

    def test_far_email_fragments_not_joined(self):
        words = [OCRWord("demo", (10, 10, 40, 20)), OCRWord("@sample.invalid", (400, 10, 200, 20))]
        self.assertEqual(classify_sensitive_words(words, (100, 1000)), [])

    def test_validated_at_zero_choice_and_coordinate_scaling(self):
        words = TesseractOCR._hocr_email_words(choices_hocr(), (1, 1, 1, 1), 3, 4, .5, .5, (100, 250))
        self.assertEqual(words[0].text, "demo01@example.invalid")
        self.assertEqual(words[0].bbox, (8, 14, 200, 20))
        self.assertEqual(classify_sensitive_words(words, (100, 250))[0]["label"], "email")

    def test_unsupported_alternative_does_not_correct_real_multiple_at(self):
        for support in (0, 1, 8):
            self.assertEqual(TesseractOCR._hocr_email_words(choices_hocr(zero_support=support), (1,), 0, 0, 1, 1, (100, 1000)), [])

    def test_at_zero_recovery_requires_numeric_neighbor_and_two_separate_at(self):
        for text in ("demo@@sample.invalid", "demo@x@sample.invalid", "demo01@sample.invalid", "demo@1@x@sample.invalid"):
            self.assertEqual(TesseractOCR._hocr_email_words(choices_hocr(text), (1,), 0, 0, 1, 1, (100, 1000)), [])

    def test_malformed_hocr_has_sanitized_error(self):
        with self.assertRaises(OCREngineError) as error:
            TesseractOCR._hocr_email_words(b"<PRIVATE_SENTINEL>", (1,), 0, 0, 1, 1, (100, 1000))
        self.assertNotIn("PRIVATE_SENTINEL", str(error.exception))

    def test_hybrid_preserves_valid_tc_and_phone_when_retry_disagrees(self):
        with patch.object(TesseractOCR, "_verify_models"):
            engine = TesseractOCR(command=sys.executable)
        tc = OCRWord(artificial_tc(), (10, 10, 200, 20), (1,))
        phone = OCRWord("05550120001", (10, 50, 200, 20), (2,))
        email = OCRWord("demo@1@sample.invalid", (10, 90, 300, 20), (3,))
        alternate = Mock()
        alternate.read_words.return_value = [OCRWord("05559990001", tc.bbox, (4,)),
                                             OCRWord("05559990002", phone.bbox, (5,)),
                                             OCRWord("demo01@sample.invalid", email.bbox, (6,))]
        with patch("src.ocr.TesseractOCR", return_value=alternate):
            result = engine._refine_unresolved(np.zeros((150, 500), np.uint8), [tc, phone, email])
        self.assertIn(tc, result)
        self.assertIn(phone, result)
        self.assertNotIn(email, result)
        self.assertEqual([region["label"] for region in classify_sensitive_words(result, (150, 500))],
                         ["tc_id", "phone", "email"])

    def test_hybrid_does_not_retry_when_every_field_is_validated(self):
        with patch.object(TesseractOCR, "_verify_models"):
            engine = TesseractOCR(command=sys.executable)
        words = words_from_parts([artificial_tc()])
        with patch("src.ocr.TesseractOCR") as constructor:
            self.assertEqual(engine._refine_unresolved(np.zeros((100, 500), np.uint8), words), words)
            constructor.assert_not_called()

    def test_new_configuration_validation(self):
        for options in ({"psm": True}, {"psm": 2}, {"psm": "6"}, {"preprocess": "unknown"},
                        {"profile": "unknown"}, {"recover": 1}):
            with self.assertRaises(ValueError):
                TesseractOCR(**options)

    def test_best_model_source_hash_is_pinned(self):
        root = Path(__file__).resolve().parents[1]
        source = json.loads((root / "models/ocr/source.json").read_text(encoding="utf-8"))
        metadata = source["models"]["eng_best"]
        self.assertEqual(metadata["sha256"], BEST_MODEL_HASH)
        self.assertIn(metadata["commit"], metadata["url"])
        self.assertEqual(hashlib.sha256((root / "models/ocr/tessdata/eng_best.traineddata").read_bytes()).hexdigest(), BEST_MODEL_HASH)

    def test_holdout_and_validation_are_disjoint_and_bounded(self):
        with tempfile.TemporaryDirectory(prefix="aes-ocr-disjoint-") as directory:
            first = create_holdout_dataset(Path(directory) / "diagnostic")
            second = create_holdout_dataset(Path(directory) / "validation", validation=True)
            for labels in (first, second):
                self.assertEqual(len(labels), 16)
                self.assertEqual(sum(len(row['entities']) for row in labels.values()), 30)
                for row in labels.values():
                    for region in row['entities']:
                        x, y, w, h = region['bbox']
                        self.assertTrue(x >= 0 and y >= 0 and w > 0 and h > 0 and x+w <= row['size'][0] and y+h <= row['size'][1])
            values = lambda labels: {region['text'] for row in labels.values() for region in row['entities']}
            self.assertFalse(values(first) & values(second))
