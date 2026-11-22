"""Metrikleri, nonce tekrarını ve hızlı rapor akışını denetler."""

import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from experiments.week5_security_analysis import nonce_reuse_xor
from src import analysis

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class AnalysisTests(unittest.TestCase):
    def test_entropy_and_histogram_known_distributions(self):
        constant = np.zeros((16, 16), dtype=np.uint8)
        uniform = np.arange(256, dtype=np.uint8).reshape(16, 16)
        self.assertEqual(analysis.shannon_entropy(constant)["mean"], 0)
        self.assertEqual(analysis.shannon_entropy(uniform)["mean"], 8)
        self.assertEqual(analysis.histogram_uniformity(uniform)["mean"], 0)
        color = np.stack((constant, uniform, uniform), axis=-1)
        self.assertEqual(analysis.shannon_entropy(color)["channels"], [0, 8, 8])

    def test_adjacent_correlation_in_all_directions(self):
        region = np.arange(36, dtype=np.uint8).reshape(6, 6)
        for direction in ("horizontal", "vertical", "diagonal"):
            with self.subTest(direction=direction):
                self.assertAlmostEqual(analysis.adjacent_correlation(region, direction, 10, np.random.default_rng(42)), 1)
        self.assertIsNone(analysis.adjacent_correlation(np.zeros_like(region), "horizontal", 10, np.random.default_rng(42)))

    def test_mse_psnr_npcr_and_uaci(self):
        forward = np.arange(256, dtype=np.uint8)
        reverse = forward[::-1]
        self.assertEqual(analysis.mse(forward, forward), 0)
        self.assertEqual(analysis.psnr(forward, forward), math.inf)
        self.assertEqual(analysis.npcr(forward, forward), 0)
        self.assertEqual(analysis.npcr(forward, reverse), 100)
        self.assertAlmostEqual(analysis.uaci(forward, reverse), 100 * 128 / 255)

    def test_invalid_inputs_are_rejected(self):
        valid = np.zeros((3, 3), dtype=np.uint8)
        with self.assertRaises(ValueError):
            analysis.shannon_entropy(valid.astype(float))
        with self.assertRaises(ValueError):
            analysis.histogram_uniformity(np.array([], dtype=np.uint8))
        with self.assertRaises(ValueError):
            analysis.npcr(valid, valid[0])
        with self.assertRaises(ValueError):
            analysis.adjacent_correlation(valid, "horizontal", 0, np.random.default_rng(42))

    def test_nonce_reuse_preserves_plaintext_xor(self):
        original = np.arange(16, dtype=np.uint8).reshape(4, 4)
        edited = original.copy()
        edited[1, 2] ^= np.uint8(1)
        equal, plain_xor, cipher_xor = nonce_reuse_xor(bytes(32), bytes(12), original, edited)
        self.assertTrue(equal)
        np.testing.assert_array_equal(plain_xor, cipher_xor)
        self.assertEqual(np.count_nonzero(cipher_xor), 1)

    def test_quick_analysis_writes_json_report_and_figures(self):
        with tempfile.TemporaryDirectory(prefix="aes-hafta5-test-") as folder:
            output = Path(folder) / "Türkçe rapor"
            environment = {**os.environ, "PYTHONUTF8": "1", "MPLCONFIGDIR": str(Path(folder) / "mpl")}
            result = subprocess.run(
                [sys.executable, "-B", "experiments/week5_security_analysis.py", "--quick", "--limit", "2", "--out", str(output)],
                cwd=PROJECT_ROOT, env=environment, capture_output=True, encoding="utf-8", timeout=180)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads((output / "results.json").read_text(encoding="utf-8"))
            self.assertEqual(len(report["images"]), 2)
            self.assertEqual(report["benchmark"]["repeats"], 1)
            self.assertTrue(report["xor_example_equal"])
            for image in report["images"]:
                self.assertTrue(image["lossless"]["sha256_equal"])
                self.assertEqual(image["lossless"]["psnr_db"], "Infinity")
                self.assertTrue(image["wrong_password_rejected"])
                self.assertEqual(len(image["integrity"]["week3"]), 10)
                self.assertTrue(all(case["success"] for cases in image["integrity"].values() for case in cases))
            markdown = (output / "guvenlik_analizi.md").read_text(encoding="utf-8")
            self.assertIn("Şekil 5.5", markdown)
            for name in ("istatistikler", "histogramlar", "anahtar_hassasiyeti", "nonce_tekrari_xor", "performans"):
                self.assertGreater((output / "figures" / f"{name}.png").stat().st_size, 0)
