"""CLI bütünlük ve çıktı güvenliğini geçici dosyalarla sınar.

Proje kökünden: python -B -m unittest experiments.test_cli_integrity -v
"""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.crypto_core import encrypt_image
from src.image_io import load_image, save_png
from src.metadata import save_metadata


class CliIntegrityTests(unittest.TestCase):
    """Gerçek CLI sürecinin çıkış kodunu ve disk üzerindeki etkisini denetler."""

    @classmethod
    def setUpClass(cls):
        cls.password = "Test-Parola-123"
        cls.original = np.random.default_rng(42).integers(
            0, 256, size=(24, 32, 3), dtype=np.uint8)
        cls.encrypted, cls.metadata = encrypt_image(
            cls.original, [{"label": "face", "bbox": [4, 4, 12, 10]}], cls.password)

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="aes-cli-test-")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.image_path = self.folder / "encrypted.png"
        self.output_dir = self.folder / "decrypted"
        self.output_path = self.output_dir / "encrypted_dec.png"
        save_png(self.encrypted, self.image_path)
        self.metadata_path = save_metadata(self.metadata, self.image_path)

    def run_cli(self, command="decrypt", password=None):
        """Tüm olası çıktıları teste özel geçici klasöre yönlendirir."""
        return subprocess.run(
            [sys.executable, "-B", "-m", "src.cli", command,
             "--image", str(self.image_path), "--out-dir", str(self.output_dir),
             "--password", self.password if password is None else password],
            cwd=PROJECT_ROOT, capture_output=True, encoding="utf-8", timeout=30)

    def assert_exit(self, result, expected):
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def tamper_image(self, inside=True):
        image = self.encrypted.copy()
        y, x = (4, 4) if inside else (0, 0)
        image[y, x] ^= np.uint8(1)
        save_png(image, self.image_path)

    def tamper_metadata(self, malformed=False):
        data = copy.deepcopy(self.metadata)
        if malformed:
            del data["kdf"]
        else:
            # Şeması geçerli değişiklik de HMAC tarafından reddedilmelidir.
            data["regions"][0]["label"] = "changed"
        self.metadata_path.write_text(json.dumps(data), encoding="utf-8")

    def test_decrypt_intact_writes_original(self):
        self.assert_exit(self.run_cli(), 0)
        self.assertTrue(self.output_path.is_file())
        np.testing.assert_array_equal(load_image(self.output_path), self.original)

    def test_decrypt_tampered_pixels_never_creates_output(self):
        for inside in (True, False):
            with self.subTest(inside=inside):
                self.tamper_image(inside)
                result = self.run_cli()
                self.assert_exit(result, 3)
                self.assertIn("Bütünlük doğrulaması başarısız", result.stdout)
                self.assertFalse(self.output_dir.exists())

    def test_decrypt_wrong_password_never_creates_output(self):
        self.assert_exit(self.run_cli(password="wrong-password"), 2)
        self.assertFalse(self.output_dir.exists())

    def test_decrypt_tampered_metadata_never_creates_output(self):
        for malformed, expected in ((False, 3), (True, 4)):
            with self.subTest(malformed=malformed):
                self.tamper_metadata(malformed)
                self.assert_exit(self.run_cli(), expected)
                self.assertFalse(self.output_dir.exists())

    def test_verify_never_creates_output(self):
        self.assert_exit(self.run_cli("verify"), 0)
        self.assertFalse(self.output_dir.exists())
        self.assert_exit(self.run_cli("verify", password="wrong-password"), 2)
        self.assertFalse(self.output_dir.exists())
        self.tamper_image()
        self.assert_exit(self.run_cli("verify"), 3)
        self.assertFalse(self.output_dir.exists())
        self.tamper_metadata(malformed=True)
        self.assert_exit(self.run_cli("verify"), 4)
        self.assertFalse(self.output_dir.exists())

    def test_verify_tampered_metadata_never_creates_output(self):
        self.tamper_metadata()
        self.assert_exit(self.run_cli("verify"), 3)
        self.assertFalse(self.output_dir.exists())

    def test_failed_commands_preserve_existing_output(self):
        # Aynı adlı geçerli bir PNG'nin baytları ve yazılma zamanı korunmalıdır.
        save_png(self.original, self.output_path)
        original_bytes = self.output_path.read_bytes()
        original_mtime = self.output_path.stat().st_mtime_ns
        for command in ("decrypt", "verify"):
            for failure, expected in (("pixels", 3), ("password", 2),
                                      ("metadata", 3), ("malformed", 4)):
                with self.subTest(command=command, failure=failure):
                    save_png(self.encrypted, self.image_path)
                    save_metadata(self.metadata, self.image_path)
                    password = None
                    if failure == "pixels":
                        self.tamper_image()
                    elif failure == "password":
                        password = "wrong-password"
                    else:
                        self.tamper_metadata(malformed=failure == "malformed")
                    self.assert_exit(self.run_cli(command, password), expected)
                    self.assertEqual(self.output_path.read_bytes(), original_bytes)
                    self.assertEqual(self.output_path.stat().st_mtime_ns, original_mtime)

    def test_verify_success_preserves_existing_output(self):
        save_png(self.original, self.output_path)
        original_bytes = self.output_path.read_bytes()
        original_mtime = self.output_path.stat().st_mtime_ns
        self.assert_exit(self.run_cli("verify"), 0)
        self.assertEqual(self.output_path.read_bytes(), original_bytes)
        self.assertEqual(self.output_path.stat().st_mtime_ns, original_mtime)

    def test_encrypt_still_writes_png_and_metadata(self):
        original_path = save_png(self.original, self.folder / "original.png")
        encrypted_dir = self.folder / "encrypted-output"
        result = subprocess.run(
            [sys.executable, "-B", "-m", "src.cli", "encrypt",
             "--image", str(original_path), "--boxes", "4,4,12,10",
             "--out-dir", str(encrypted_dir), "--password", self.password],
            cwd=PROJECT_ROOT, capture_output=True, encoding="utf-8", timeout=30)
        self.assert_exit(result, 0)
        self.assertTrue((encrypted_dir / "original_enc.png").is_file())
        self.assertTrue((encrypted_dir / "original_enc.meta.json").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
