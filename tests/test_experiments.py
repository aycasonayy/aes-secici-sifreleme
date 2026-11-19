"""Veri kullanan deneyleri Türkçe yollardaki geçici proje kopyalarında çalıştırır."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.image_io import load_image

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="aes-experiments-")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "Türkçe görüntü deneyleri"
        self.folder.mkdir()
        for name in ("src", "experiments", "images"):
            shutil.copytree(PROJECT_ROOT / name, self.folder / name,
                            ignore=shutil.ignore_patterns("__pycache__"))

    def run_experiment(self, script, *arguments):
        environment = os.environ.copy()
        environment["PYTHONUTF8"] = "1"
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["MPLCONFIGDIR"] = str(self.folder / "matplotlib-cache")
        result = subprocess.run(
            [sys.executable, "-B", str(self.folder / "experiments" / script), *arguments],
            cwd=self.folder, env=environment, capture_output=True,
            encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_week2_all_images_and_five_groups(self):
        output = self.run_experiment("week2_test.py")
        self.assertIn("Başarılı: 36, başarısız: 0", output)
        self.assertIn("5/5 test geçti; 0 test kaldı", output)
        for name in ("original", "encrypted", "decrypted"):
            self.assertTrue((self.folder / "output" / f"week2_{name}.png").is_file())
        self.assertTrue((self.folder / "output/week2_metadata.json").is_file())
        original = load_image(self.folder / "output/week2_original.png")
        decrypted = load_image(self.folder / "output/week2_decrypted.png")
        self.assertEqual(original.shape, decrypted.shape)
        self.assertEqual(original.tobytes(), decrypted.tobytes())

    def test_week3_ten_tamper_scenarios(self):
        output = self.run_experiment("week3_tamper_test.py")
        self.assertIn("10/10 senaryo beklenen şekilde tespit edildi", output)

    def test_ecb_gcm_figure(self):
        self.run_experiment("exp3_ecb_vs_gcm.py")
        image = load_image(self.folder / "output/ecb_vs_gcm.png")
        self.assertGreater(image.size, 0)

    def test_other_image_experiments(self):
        # Mutlak Türkçe girdi yollarını ve Türkçe çalışma klasörünü birlikte sınar.
        image_path = str(self.folder / "images/selected/image_01.png")
        self.run_experiment("exp4_roi.py", "--mode", "labels", "--image", image_path)
        self.assertTrue((self.folder / "output/roi_labels.png").is_file())
        output = self.run_experiment("exp5_png_vs_jpeg.py", "--image", image_path)
        self.assertIn("PNG: bölge başarıyla çözüldü, orijinalle birebir aynı: True", output)
        self.assertIn("JPEG: bütünlük doğrulaması başarısız (InvalidTag)", output)
        self.run_experiment("visualize_labels.py")
        self.assertEqual(len(list((self.folder / "output/label_check").glob("*.png"))), 36)
