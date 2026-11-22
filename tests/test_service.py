"""Bellek içi şifreleme servisini ve CLI uyumluluğunu denetler."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from src import cli, service
from src.detection import DEFAULT_PADDING
from src.image_io import ImageFormatError, decode_image, encode_png, load_image, save_png
from src.metadata import MetadataError


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.image = np.random.default_rng(9).integers(0, 256, (20, 24, 3), dtype=np.uint8)
        self.regions = [{"label": "face", "bbox": [2, 3, 10, 9]},
                        {"label": "plate", "bbox": [4, 5, 10, 6]}]
        self.password = "Test-Parola-123"

    def test_round_trip_with_sidecar_and_embedded_metadata(self):
        for embedded, image in ((False, self.image), (True, self.image), (True, self.image[:, :, 0])):
            with self.subTest(embedded=embedded, shape=image.shape):
                png, metadata, summary = service.encrypt_to_bytes(image, self.regions, self.password, embedded)
                self.assertEqual(metadata is None, embedded)
                self.assertEqual(summary["region_count"], 2)
                restored, report = service.decrypt_from_bytes(png, metadata, self.password)
                np.testing.assert_array_equal(restored, image)
                self.assertTrue(report["all_ok"])
                self.assertEqual(service.verify_from_bytes(png, metadata, self.password), report)

    def test_wrong_password_does_not_return_an_image(self):
        png, metadata, _ = service.encrypt_to_bytes(self.image, self.regions, self.password)
        image, report = service.decrypt_from_bytes(png, metadata, "Başka parola")
        self.assertIsNone(image)
        self.assertFalse(report["password_ok"])
        self.assertIsNone(report["image_integrity_ok"])

    def test_jpeg_is_rejected_before_metadata_lookup(self):
        jpeg = io.BytesIO()
        Image.fromarray(self.image).save(jpeg, format="JPEG")
        with self.assertRaisesRegex(ImageFormatError, "JPEG'e dönüştürülen"):
            service.decrypt_from_bytes(jpeg.getvalue(), None, self.password)

    def test_tampered_pixels_or_metadata_do_not_return_an_image(self):
        png, metadata, _ = service.encrypt_to_bytes(self.image, self.regions, self.password)
        tampered, _ = decode_image(png)
        tampered[3, 2, 0] ^= np.uint8(1)
        changed_metadata = json.loads(metadata)
        changed_metadata["regions"][0]["label"] = "text"
        cases = ((encode_png(tampered), metadata), (png, json.dumps(changed_metadata).encode("utf-8")))
        for data, metadata_bytes in cases:
            with self.subTest(metadata_changed=metadata_bytes != metadata):
                image, report = service.decrypt_from_bytes(data, metadata_bytes, self.password)
                self.assertIsNone(image)
                self.assertTrue(report["password_ok"])
                self.assertFalse(report["image_integrity_ok"])
                self.assertFalse(report["all_ok"])
        for metadata_bytes in (None, b"{"):
            with self.subTest(metadata_bytes=metadata_bytes), self.assertRaises(MetadataError):
                service.decrypt_from_bytes(png, metadata_bytes, self.password)

    def test_cli_password_warning_and_padding_default(self):
        args = cli.build_parser().parse_args(["encrypt", "--image", "örnek.png"])
        self.assertEqual(DEFAULT_PADDING, 0.2)
        self.assertEqual(args.padding, DEFAULT_PADDING)
        for password in ("kısa", self.password):
            with (self.subTest(password_length=len(password)),
                  patch.object(cli.getpass, "getpass", side_effect=[password, password]),
                  redirect_stdout(io.StringIO()) as output):
                self.assertEqual(cli.read_password(args), password)
                self.assertEqual(output.getvalue().splitlines(), service.password_warnings(password))

    def test_cli_and_memory_service_read_each_others_outputs(self):
        with tempfile.TemporaryDirectory(prefix="aes-servis-") as folder:
            output = Path(folder)
            source = save_png(self.image, output / "görüntü.png")
            with patch.object(cli, "setup_console"), redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["encrypt", "--image", str(source), "--boxes", "2,3,10,9",
                                           "--out-dir", folder, "--password", self.password, "--embed"]), 0)
                encrypted = output / "görüntü_enc.png"
                self.assertTrue(encrypted.with_suffix(".meta.json").is_file())
                restored, report = service.decrypt_from_bytes(encrypted.read_bytes(), None, self.password)
                self.assertTrue(report["all_ok"])
                np.testing.assert_array_equal(restored, self.image)

                png, metadata, _ = service.encrypt_to_bytes(self.image, self.regions, self.password)
                encrypted.write_bytes(png)
                encrypted.with_suffix(".meta.json").write_bytes(metadata)
                self.assertEqual(cli.main(["verify", "--image", str(encrypted), "--password", self.password]), 0)
                self.assertEqual(cli.main(["decrypt", "--image", str(encrypted), "--out-dir", folder,
                                           "--password", self.password]), 0)
                np.testing.assert_array_equal(load_image(output / "görüntü_enc_dec.png"), self.image)
