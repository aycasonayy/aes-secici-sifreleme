"""PowerShell çalıştırıcısını geçici sanal ortamlarla doğrular."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
import venv
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which("powershell")


@unittest.skipUnless(os.name == "nt" and POWERSHELL, "Windows ve PowerShell gerekiyor.")
class PowerShellRunnerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="aes-runner-")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "Türkçe çalıştırıcı"
        self.folder.mkdir()
        shutil.copy2(PROJECT_ROOT / "run.ps1", self.folder / "run.ps1")
        self.probe = self.folder / "probe.py"
        self.probe.write_text(
            "import json, os, sys\n"
            "print(json.dumps({'prefix': sys.prefix, 'args': sys.argv[1:], "
            "'unbuffered': os.environ.get('PYTHONUNBUFFERED')}, ensure_ascii=False))\n"
            "sys.exit(int(sys.argv[-1]))\n", encoding="utf-8")

    def create_environment(self, name):
        # Paket kurulumu veya ağ erişimi olmadan gerçek bir Python sanal ortamı kurar.
        venv.EnvBuilder(with_pip=False).create(self.folder / name)

    def run_runner(self, exit_code=0, log=False):
        arguments = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass",
                     "-File", str(self.folder / "run.ps1"), "-B", str(self.probe),
                     "Türkçe değer", str(exit_code)]
        if log:
            arguments.append("-Log")
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run(arguments, cwd=self.folder, env=environment,
                              capture_output=True, encoding="utf-8", timeout=30)

    def test_dotvenv_has_priority(self):
        self.create_environment(".venv")
        self.create_environment("venv")
        result = self.run_runner()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(Path(payload["prefix"]).resolve(), (self.folder / ".venv").resolve())
        self.assertEqual(payload["args"], ["Türkçe değer", "0"])

    def test_venv_fallback(self):
        self.create_environment("venv")
        result = self.run_runner()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(Path(payload["prefix"]).resolve(), (self.folder / "venv").resolve())

    def test_log_and_exit_code_are_preserved(self):
        self.create_environment(".venv")
        result = self.run_runner(exit_code=7, log=True)
        self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
        logs = list((self.folder / "output/logs").glob("*.log"))
        self.assertEqual(len(logs), 1)
        payload = json.loads(logs[0].read_text(encoding="utf-8"))
        self.assertEqual(payload["args"], ["Türkçe değer", "7"])
        self.assertEqual(json.loads(result.stdout), payload)

    def test_missing_environment_returns_error(self):
        result = self.run_runner()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertFalse((self.folder / "output").exists())

    def test_unbuffered_is_enabled_for_python_and_previous_value_is_restored(self):
        self.create_environment(".venv")
        for previous, log in ((None, False), ("önceki", True)):
            with self.subTest(previous=previous, log=log):
                environment = os.environ.copy()
                environment.pop("PYTHONUNBUFFERED", None)
                if previous is not None:
                    environment["PYTHONUNBUFFERED"] = previous
                command = (
                    "$previous = $env:PYTHONUNBUFFERED; "
                    "& .\\run.ps1 -B .\\probe.py 7 " + ("-Log" if log else "") + "; "
                    "$code = $LASTEXITCODE; "
                    "if ($env:PYTHONUNBUFFERED -cne $previous) { exit 99 }; exit $code"
                )
                result = subprocess.run(
                    [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                    cwd=self.folder, env=environment, capture_output=True, encoding="utf-8", timeout=30,
                )
                self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
                self.assertEqual(json.loads(result.stdout)["unbuffered"], "1")
