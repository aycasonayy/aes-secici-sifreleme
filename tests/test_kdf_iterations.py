"""PBKDF2 iş yükü sınırını ve geçersiz girdilerde erken reddetmeyi denetler."""

import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from src import cli, crypto_core
from src.image_io import load_image, save_png
from src.metadata import MAX_KDF_ITERATIONS, MetadataError, save_metadata, validate_metadata

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INVALID_ITERATIONS = (MAX_KDF_ITERATIONS + 1, 10**12, 0, -1,
                      True, False, "600000", 600000.0, None)


class KdfIterationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = "Test-Parola-123"
        cls.original = np.random.default_rng(12).integers(0, 256, (12, 16, 3), dtype=np.uint8)
        cls.encrypted, cls.metadata = crypto_core.encrypt_image(
            cls.original, [{"label": "face", "bbox": [2, 2, 5, 5]}], cls.password)

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="aes-kdf-")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.image_path = save_png(self.encrypted, self.folder / "encrypted.png")
        self.metadata_path = self.image_path.with_suffix(".meta.json")
        self.output_dir = self.folder / "decrypted"

    def metadata_with_iterations(self, iterations):
        metadata = copy.deepcopy(self.metadata)
        metadata["kdf"]["iterations"] = iterations
        return metadata

    def cli_arguments(self, command):
        return [command, "--image", str(self.image_path), "--password", self.password,
                "--out-dir", str(self.output_dir)]

    def test_metadata_accepts_default_upper_and_legacy_positive_values(self):
        for iterations in (1, 600_000, MAX_KDF_ITERATIONS):
            with self.subTest(iterations=iterations):
                self.assertTrue(validate_metadata(self.metadata_with_iterations(iterations)))

    def test_metadata_rejects_invalid_iterations(self):
        for iterations in INVALID_ITERATIONS:
            with self.subTest(iterations=iterations):
                with self.assertRaisesRegex(MetadataError, "PBKDF2 iterasyon sayısı"):
                    validate_metadata(self.metadata_with_iterations(iterations))

    def test_direct_derivation_rejects_before_pbkdf2(self):
        with patch("src.crypto_core.PBKDF2HMAC") as pbkdf2:
            for iterations in INVALID_ITERATIONS:
                with self.subTest(iterations=iterations):
                    with self.assertRaises(MetadataError):
                        crypto_core.derive_keys(self.password, b"s" * 16, iterations)
                    pbkdf2.assert_not_called()

    def test_decrypt_rejects_before_key_derivation(self):
        with patch("src.crypto_core.derive_keys") as derive_keys, \
                patch("src.crypto_core.PBKDF2HMAC") as pbkdf2:
            for iterations in INVALID_ITERATIONS:
                with self.subTest(iterations=iterations):
                    with self.assertRaises(MetadataError):
                        crypto_core.decrypt_image(
                            self.encrypted, self.metadata_with_iterations(iterations), self.password)
                    derive_keys.assert_not_called()
                    pbkdf2.assert_not_called()

    def test_upper_limit_reaches_real_pbkdf2_unchanged(self):
        with patch("src.crypto_core.PBKDF2HMAC", wraps=crypto_core.PBKDF2HMAC) as pbkdf2:
            encryption_key, mac_key = crypto_core.derive_keys(
                self.password, b"s" * 16, MAX_KDF_ITERATIONS)
        pbkdf2.assert_called_once()
        self.assertEqual(pbkdf2.call_args.kwargs["iterations"], MAX_KDF_ITERATIONS)
        self.assertEqual(len(encryption_key), 32)
        self.assertEqual(len(mac_key), 32)
        self.assertNotEqual(encryption_key, mac_key)

    def test_default_encryption_and_decryption_still_work(self):
        self.assertEqual(crypto_core.KDF_ITERATIONS, 600_000)
        self.assertEqual(self.metadata["kdf"]["iterations"], 600_000)
        self.assertEqual(self.metadata["version"], 1)
        restored, report = crypto_core.decrypt_image(self.encrypted, self.metadata, self.password)
        self.assertTrue(report["all_ok"])
        np.testing.assert_array_equal(restored, self.original)

    def test_cli_rejects_sidecar_and_embedded_metadata_before_pbkdf2(self):
        for embedded in (False, True):
            for iterations in INVALID_ITERATIONS:
                metadata = self.metadata_with_iterations(iterations)
                if embedded:
                    # Saldırgan girdisini doğrulayan yazıcıyı kullanmadan PNG'ye yerleştirir.
                    info = PngInfo()
                    info.add_text("aes_selective_meta", json.dumps(metadata))
                    with Image.open(self.image_path) as source:
                        image = source.copy()
                    image.save(self.image_path, pnginfo=info)
                    self.metadata_path.unlink(missing_ok=True)
                else:
                    self.metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
                for command in ("decrypt", "verify"):
                    with self.subTest(embedded=embedded, iterations=iterations, command=command):
                        output = io.StringIO()
                        with patch("src.crypto_core.PBKDF2HMAC") as pbkdf2, \
                                patch("src.crypto_core.derive_keys") as derive_keys, \
                                redirect_stdout(output):
                            result = cli.main(self.cli_arguments(command))
                        self.assertEqual(result, 4, output.getvalue())
                        self.assertIn("PBKDF2 iterasyon sayısı", output.getvalue())
                        pbkdf2.assert_not_called()
                        derive_keys.assert_not_called()
                        self.assertFalse(self.output_dir.exists())

    def test_cli_process_exit_code_for_excessive_iterations(self):
        metadata = self.metadata_with_iterations(10**12)
        self.metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        for command in ("decrypt", "verify"):
            with self.subTest(command=command):
                result = subprocess.run(
                    [sys.executable, "-B", "-m", "src.cli", *self.cli_arguments(command)],
                    cwd=PROJECT_ROOT, capture_output=True, encoding="utf-8", timeout=30)
                self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
                self.assertIn("PBKDF2 iterasyon sayısı", result.stdout)
                self.assertFalse(self.output_dir.exists())

    def test_cli_valid_metadata_decrypts_and_verifies(self):
        save_metadata(self.metadata, self.image_path)
        for command in ("verify", "decrypt"):
            with self.subTest(command=command), redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(self.cli_arguments(command)), 0)
                if command == "verify":
                    self.assertFalse(self.output_dir.exists())
        restored = load_image(self.output_dir / "encrypted_dec.png")
        np.testing.assert_array_equal(restored, self.original)
