"""Şifreleme çekirdeğinin beş deneyini çalıştırır ve PNG örneklerini kaydeder."""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.crypto_core import decrypt_image, encrypt_image
from src.console import setup_console

setup_console()


def status(success):
    """Test sonucunu Türkçe gösterir."""
    return "✔ GEÇTİ" if success else "✘ KALDI"


def check_pixels(original, encrypted, decrypted, metadata, reports):
    """Bölgeleri, dış pikselleri ve birebir geri dönüşü denetler."""
    mask = np.zeros(original.shape[:2], dtype=bool)
    changed = True
    for region in metadata["regions"]:
        x, y, w, h = region["box"]
        mask[y:y+h, x:x+w] = True
        changed = changed and not np.array_equal(
            original[y:y+h, x:x+w], encrypted[y:y+h, x:x+w])
    return (bool(metadata["regions"]) and changed,
            np.array_equal(original[~mask], encrypted[~mask]),
            np.array_equal(original, decrypted) and bool(reports)
            and all(report["success"] for report in reports))


def main():
    """Etiketli görüntülerle deneyleri yürütür ve genel sonucu döndürür."""
    parser = argparse.ArgumentParser(description="Seçici görüntü şifreleme çekirdeği testleri.")
    parser.add_argument("--password", default="Test-Parola-123", help="Deneylerde kullanılacak parola.")
    args = parser.parse_args()
    selected_dir = PROJECT_ROOT / "images" / "selected"
    try:
        labels = json.loads((selected_dir / "labels.json").read_text(encoding="utf-8"))
        if not isinstance(labels, dict) or not labels:
            raise ValueError("Etiket dosyası boş veya geçersiz.")
    except (OSError, ValueError) as error:
        print(f"✘ KALDI — Etiketler okunamadı: {error}")
        return 1

    nonces = []
    results = []
    durations = []
    first = None
    passed = 0
    print("TEST 1 — Toplu şifrele/çöz")
    print(f"{'Görüntü':<24} {'Bölge':>6} {'Şifre (ms)':>12} {'Çöz (ms)':>12} "
          f"{'Değişti':>9} {'Dışı aynı':>10} {'Birebir':>9}  Sonuç")
    for index, (filename, entry) in enumerate(labels.items()):
        try:
            image_bytes = np.fromfile(str(selected_dir / filename), dtype=np.uint8)
            image = cv2.imdecode(image_bytes, cv2.IMREAD_UNCHANGED)
            if image is None:
                raise ValueError("Görüntü okunamadı.")
            if entry["size"] != [image.shape[1], image.shape[0]]:
                raise ValueError("Etiket boyutu görüntüyle uyuşmuyor.")
            original = image.copy()
            start = perf_counter()
            encrypted, metadata = encrypt_image(image, entry["boxes"], args.password)
            encryption_ms = (perf_counter() - start) * 1000
            nonces.extend(region["nonce"] for region in metadata["regions"])
            encrypted_snapshot = encrypted.copy()
            start = perf_counter()
            decrypted, reports = decrypt_image(encrypted, metadata, args.password)
            decryption_ms = (perf_counter() - start) * 1000
            checks = check_pixels(original, encrypted, decrypted, metadata, reports)
            success = (all(checks) and np.array_equal(image, original)
                       and np.array_equal(encrypted, encrypted_snapshot))
            durations.append((encryption_ms, decryption_ms))
            passed += int(success)
            print(f"{filename:<24} {len(metadata['regions']):>6} {encryption_ms:>12.3f} "
                  f"{decryption_ms:>12.3f} {str(checks[0]):>9} {str(checks[1]):>10} "
                  f"{str(checks[2]):>9}  {status(success)}")
            if index == 0:
                first = (original, encrypted, decrypted, metadata, entry["boxes"], reports)
        except (OSError, ValueError, TypeError, KeyError, cv2.error) as error:
            print(f"{filename:<24} {'—':>6} {'—':>12} {'—':>12}  ✘ KALDI: {error}")
    results.append(passed == len(labels))
    print(f"{status(results[0])} — Başarılı: {passed}, başarısız: {len(labels) - passed}")
    if durations:
        averages = np.mean(durations, axis=0)
        print(f"Ortalama şifreleme: {averages[0]:.3f} ms; çözme: {averages[1]:.3f} ms")

    if first is None:
        for title in ("Yanlış parola", "Çakışan bölgeler", "Nonce benzersizliği", "Gri tonlamalı görüntü"):
            print(f"✘ KALDI — {title}: ilk görüntü hazırlanamadı.")
        print("Genel sonuç: ✘ KALDI")
        return 1

    original, encrypted, decrypted, metadata, boxes, reports = first
    wrong_password = (args.password[:-1] + ("X" if args.password[-1:] != "X" else "Y"))
    _, wrong_reports = decrypt_image(encrypted, metadata, wrong_password)
    results.append(bool(wrong_reports) and all(not report["success"] for report in wrong_reports))
    print(f"TEST 2 — Yanlış parola: {status(results[-1])}")

    height, width = original.shape[:2]
    if min(height, width) >= 8:
        overlap_boxes = [
            {"label": "outer", "bbox": [0, 0, 3 * width // 4, 3 * height // 4]},
            {"label": "overlap", "bbox": [width // 2, height // 2, width // 2, height // 2]},
            {"label": "inner", "bbox": [width // 8, height // 8, width // 4, height // 4]},
        ]
        overlap_encrypted, overlap_metadata = encrypt_image(original, overlap_boxes, args.password)
        nonces.extend(region["nonce"] for region in overlap_metadata["regions"])
        overlap_decrypted, overlap_reports = decrypt_image(overlap_encrypted, overlap_metadata, args.password)
        results.append(all(check_pixels(original, overlap_encrypted, overlap_decrypted,
                                        overlap_metadata, overlap_reports)))
    else:
        results.append(False)
    print(f"TEST 3 — Çakışan bölgeler: {status(results[-1])}")

    # Benzersizlik sonucu gri tonlama deneyi de tamamlandıktan sonra hesaplanır.
    if original.ndim == 2:
        gray = original.copy()
    else:
        conversion = cv2.COLOR_BGRA2GRAY if original.shape[2] == 4 else cv2.COLOR_BGR2GRAY
        gray = cv2.cvtColor(original, conversion)
    gray_encrypted, gray_metadata = encrypt_image(gray, boxes, args.password)
    nonces.extend(region["nonce"] for region in gray_metadata["regions"])
    gray_decrypted, gray_reports = decrypt_image(gray_encrypted, gray_metadata, args.password)
    results.append(bool(nonces) and len(nonces) == len(set(nonces)))
    print(f"TEST 4 — Nonce benzersizliği ({len(nonces)} nonce): {status(results[-1])}")
    results.append(all(check_pixels(gray, gray_encrypted, gray_decrypted, gray_metadata, gray_reports)))
    print(f"TEST 5 — Gri tonlamalı görüntü: {status(results[-1])}")

    saved = False
    try:
        if not reports or not all(report["success"] for report in reports):
            raise ValueError("Doğrulanamayan çözülmüş görüntü kaydedilmedi.")
        output_dir = PROJECT_ROOT / "output"
        output_dir.mkdir(parents=True, exist_ok=True)
        for name, image in (("original", original), ("encrypted", encrypted), ("decrypted", decrypted)):
            if not cv2.imwrite(str(output_dir / f"week2_{name}.png"), image):
                raise OSError("PNG dosyası kaydedilemedi.")
        (output_dir / "week2_metadata.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
        saved = True
        print("Örnek PNG dosyaları ve metadata output/ dizinine kaydedildi.")
    except (OSError, ValueError, cv2.error) as error:
        print(f"✘ KALDI — Örnek çıktılar: {error}")
    print(f"Genel özet: {sum(results)}/5 test geçti; {5 - sum(results)} test kaldı. "
          f"{status(all(results) and saved)}")
    return 0 if all(results) and saved else 1


if __name__ == "__main__":
    raise SystemExit(main())
