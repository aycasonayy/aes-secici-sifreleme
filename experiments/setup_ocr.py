"""Sabit hash'li OCR modellerini ve isteğe bağlı yerel Windows motorunu hazırlar."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def download_verified(url, expected):
    request = urllib.request.Request(url, headers={"User-Agent": "aes-synthetic-ocr-setup"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError("İndirilen OCR dosyasının SHA-256 değeri beklenen sürümle uyuşmuyor.")
    return data


def setup_ocr(models_only=False, extractor=None):
    folder = PROJECT_ROOT / "models/ocr"
    source = json.loads((folder / "source.json").read_text(encoding="utf-8"))
    for language, metadata in source["models"].items():
        path = folder / "tessdata" / f"{language}.traineddata"
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == metadata["sha256"]:
            continue
        data = download_verified(metadata["url"], metadata["sha256"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if models_only or os.name != "nt":
        print("Dil modelleri doğrulandı. Tesseract 5 programını sisteminizde ayrıca kurun.")
        return
    executable = PROJECT_ROOT / source["runtime_executable"]
    if not executable.is_file() or hashlib.sha256(executable.read_bytes()).hexdigest() != source["runtime_executable_sha256"]:
        seven_zip = extractor or shutil.which("7z")
        if seven_zip is None:
            candidate = Path("C:/ProgramData/chocolatey/tools/7z.exe")
            seven_zip = str(candidate) if candidate.is_file() else None
        if seven_zip is None:
            raise RuntimeError("Arşivi açmak için 7z gerekiyor; alternatif olarak Tesseract 5'i ayrıca kurun.")
        data = download_verified(source["windows_archive_url"], source["windows_archive_sha256"])
        tools = PROJECT_ROOT / ".tools"
        tools.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="ocr-setup-", dir=tools) as directory:
            archive = Path(directory) / "tesseract.exe"
            archive.write_bytes(data)
            result = subprocess.run([seven_zip, "x", "-y", f"-o{executable.parent}", str(archive)],
                                    capture_output=True, timeout=120,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            if result.returncode != 0:
                raise RuntimeError("Tesseract arşivi açılamadı; kurulum programı çalıştırılmadı.")
    if hashlib.sha256(executable.read_bytes()).hexdigest() != source["runtime_executable_sha256"]:
        raise RuntimeError("Açılan Tesseract programının SHA-256 değeri uyuşmuyor.")
    result = subprocess.run([str(executable), "--version"], capture_output=True, timeout=15)
    if result.returncode != 0:
        raise RuntimeError("Tesseract sürüm kontrolü başarısız.")
    print("Tesseract motoru ve dil modelleri doğrulandı; Python paketleri değiştirilmedi.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models-only", action="store_true")
    parser.add_argument("--extractor", help="7z programının yolu.")
    args = parser.parse_args()
    setup_ocr(args.models_only, args.extractor)
