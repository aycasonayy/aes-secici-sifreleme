"""Streamlit arayüzünü gerçek tespit modelleri olmadan denetler."""

import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import numpy as np
from streamlit.testing.v1 import AppTest

from src.detection import DetectionResult
from src.image_io import encode_png

APP = Path(__file__).resolve().parents[1] / "src/app.py"


class AppTests(unittest.TestCase):
    def test_app_opens_with_both_tabs(self):
        with patch("src.detection.detect_sensitive_regions_detailed") as detect:
            app = AppTest.from_file(str(APP)).run()
        self.assertFalse(app.exception)
        self.assertEqual([tab.label for tab in app.tabs], ["Şifrele", "Çöz / Doğrula"])
        detect.assert_not_called()

    def test_mismatched_password_disables_encryption_with_valid_region(self):
        upload = BytesIO(encode_png(np.zeros((16, 20, 3), dtype=np.uint8)))
        upload.name = "örnek.png"
        result = DetectionResult([{"label": "face", "bbox": [1, 2, 8, 9], "source": "yunet"}], [], {}, 1.0)

        def file_uploader(*args, key, **kwargs):
            return upload if key == "original_upload" else None

        with (patch("streamlit.file_uploader", side_effect=file_uploader),
              patch("src.detection.detect_sensitive_regions_detailed", return_value=result) as detect):
            app = AppTest.from_file(str(APP)).run()
            self.assertFalse(app.exception)
            next(button for button in app.button if button.label == "Tespit et").click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.button(key="encrypt_action").proto.disabled)
            app.text_input(key="encrypt_password").set_value("Deneme-123")
            app.text_input(key="encrypt_repeat").set_value("Başka-123").run()
        detect.assert_called_once()
        self.assertFalse(app.exception)
        self.assertTrue(app.button(key="encrypt_action").proto.disabled)
        self.assertIn("Parolalar eşleşmiyor.", [warning.value for warning in app.warning])
