"""Yeni OCR akışının mock kullanılmayan, gerçek motorlu regresyonları."""

import unittest

from experiments.compare_sensitive_text import LEGACY_CLASSIFIER, legacy_engine
from experiments.evaluate_sensitive_text import evaluate_synthetic_ocr
from src.ocr import TesseractOCR


class OCRImprovementIntegrationTests(unittest.TestCase):
    def test_original_set_phone_email_recall_improves_without_new_false_positives(self):
        before = evaluate_synthetic_ocr(legacy_engine(), classifier=LEGACY_CLASSIFIER)
        after = evaluate_synthetic_ocr(TesseractOCR())
        self.assertTrue(before["real_ocr"] and after["real_ocr"])
        self.assertEqual(before["actual"]["overall"]["tp"], 13)
        for label in ("phone", "email"):
            self.assertGreater(after["actual"]["per_label"][label]["tp"], before["actual"]["per_label"][label]["tp"])
        self.assertEqual(after["actual"]["overall"]["fp"], 0)
        self.assertEqual(after["actual"]["per_label"]["tc_id"]["tp"], 8)
        self.assertGreaterEqual(after["actual"]["overall"]["mean_matched_iou"], 0.5)


if __name__ == "__main__":
    unittest.main()
