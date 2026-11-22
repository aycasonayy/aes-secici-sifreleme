"""Üst veri ve görüntü bozulmalarının on ayrı senaryosunu denetler."""

import copy
import json
from pathlib import Path
import sys

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.console import setup_console
from src.crypto_core import encrypt_image, decrypt_image, WrongPasswordError
from src.image_io import load_image, load_encrypted_image, ImageFormatError
from src.metadata import save_metadata, load_metadata, MetadataError


def main():
    """Tek şifrelemeden bağımsız kopyalar üretir ve gerçek sonuçları sayar."""
    setup_console()
    output_dir = PROJECT_ROOT / "output" / "week3_tamper"
    output_dir.mkdir(parents=True, exist_ok=True)
    password = "Test-Parola-123"
    try:
        image_path = PROJECT_ROOT / "images" / "selected" / "image_01.png"
        labels = json.loads((image_path.parent / "labels.json").read_text(encoding="utf-8"))
        original = load_image(image_path)
        encrypted, metadata = encrypt_image(original, labels[image_path.name]["boxes"], password)
        if not metadata["regions"]:
            raise ValueError("Deney için en az bir şifreli bölge gereklidir.")
    except (OSError, ValueError, KeyError, ImageFormatError) as error:
        print(f"Deney hazırlanamadı: {error}")
        return 1

    results = run_tamper_scenarios(original, encrypted, metadata, password, output_dir)
    print("Senaryo | Beklenen | Sonuç | ✔/✘")
    for row in results:
        print(f"{row['name']} | {row['expected']} | {row['detail']} | {'✔' if row['success'] else '✘'}")
    print(f"{sum(row['success'] for row in results)}/10 senaryo beklenen şekilde tespit edildi")
    return 0 if all(row["success"] for row in results) else 1


def run_tamper_scenarios(original, encrypted, metadata, password, output_dir, *, wrong=None):
    """Aynı bozulma senaryolarını verilen görüntüye uygular ve sonuçları döndürür."""
    results = []

    def run_case(name, expected, action):
        """Bir senaryo başarısız olsa da kalanlarını çalıştırır."""
        try:
            success, detail = action(encrypted.copy(), copy.deepcopy(metadata))
        except Exception as error:
            success, detail = False, f"{type(error).__name__}: {error}"
        results.append({"name": name, "expected": expected, "detail": detail, "success": bool(success)})

    def intact(image, data):
        restored, report = decrypt_image(image, data, password)
        success = report["all_ok"] and np.array_equal(restored, original)
        return success, f"Tüm kontroller: {report['all_ok']}"

    def wrong_password(image, data):
        try:
            decrypt_image(image, data, password + "-wrong" if wrong is None else wrong)
        except WrongPasswordError:
            return True, "WrongPasswordError"
        return False, "Yanlış parola reddedilmedi"

    def inside_pixel(image, data):
        region = data["regions"][0]
        x, y, _, _ = region["box"]
        image[y, x] ^= np.uint8(1)
        _, report = decrypt_image(image, data, password)
        failed = any(item["id"] == region["id"] and not item["success"]
                     for item in report["regions"])
        return not report["image_integrity_ok"] and failed, f"Bölge hatası: {failed}"

    def outside_pixel(image, data):
        mask = np.zeros(image.shape[:2], dtype=bool)
        for region in data["regions"]:
            x, y, w, h = region["box"]
            mask[y:y+h, x:x+w] = True
        points = np.argwhere(~mask)
        if not len(points):
            raise ValueError("Bölgelerin dışında piksel bulunamadı.")
        y, x = points[0]
        image[y, x] ^= np.uint8(1)
        _, report = decrypt_image(image, data, password)
        regions_ok = all(item["success"] for item in report["regions"])
        return (not report["image_integrity_ok"] and regions_ok,
                f"Bütünlük: {report['image_integrity_ok']}, bölgeler sağlam: {regions_ok}")

    def changed_region(image, data, field):
        region = data["regions"][0]
        if field == "box":
            x, y, w, h = region["box"]
            if x + w < image.shape[1]:
                region["box"][0] += 1
            elif x > 0:
                region["box"][0] -= 1
            elif y + h < image.shape[0]:
                region["box"][1] += 1
            elif y > 0:
                region["box"][1] -= 1
            else:
                raise ValueError("Bölge sınırlar içinde kaydırılamıyor.")
        else:
            tag = bytearray.fromhex(region["tag"])
            tag[0] ^= 1
            region["tag"] = tag.hex()
        _, report = decrypt_image(image, data, password)
        failed = any(item["id"] == region["id"] and not item["success"]
                     for item in report["regions"])
        return not report["image_integrity_ok"] and failed, f"Bölge hatası: {failed}"

    def removed_region(image, data):
        data["regions"].pop(0)
        _, report = decrypt_image(image, data, password)
        return not report["image_integrity_ok"], f"Bütünlük: {report['image_integrity_ok']}"

    def jpeg_conversion(image, data):
        path = output_dir / "encrypted_quality95.jpg"
        success, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 95])
        if not success:
            raise ValueError("JPEG kodlanamadı.")
        encoded.tofile(str(path))
        try:
            load_encrypted_image(path)
        except ImageFormatError:
            return True, "ImageFormatError"
        return False, "JPEG reddedilmedi"

    def missing_metadata(image, data):
        # Her çalıştırmada boş ve benzersiz bir klasör kullanılır.
        import tempfile

        with tempfile.TemporaryDirectory(dir=output_dir) as folder:
            try:
                load_metadata(Path(folder) / "missing.png")
            except MetadataError:
                return True, "MetadataError"
        return False, "Eksik metadata reddedilmedi"

    def secret_metadata(image, data):
        data["password"] = password
        try:
            save_metadata(data, output_dir / "forbidden.png")
        except MetadataError:
            return True, "MetadataError"
        return False, "Gizli alan reddedilmedi"

    run_case("1. Değişiklik yok", "Her şey sağlam", intact)
    run_case("2. Yanlış parola", "WrongPasswordError", wrong_password)
    run_case("3. Bölge içinde piksel", "HMAC ve bölge başarısız", inside_pixel)
    run_case("4. Bölge dışında piksel", "HMAC başarısız, bölgeler sağlam", outside_pixel)
    run_case("5. Koordinat kaydırma", "HMAC ve bölge başarısız",
             lambda image, data: changed_region(image, data, "box"))
    run_case("6. GCM tag değiştirme", "HMAC ve bölge başarısız",
             lambda image, data: changed_region(image, data, "tag"))
    run_case("7. Bölge silme", "HMAC başarısız", removed_region)
    run_case("8. JPEG dönüşümü", "ImageFormatError", jpeg_conversion)
    run_case("9. Metadata yok", "MetadataError", missing_metadata)
    run_case("10. Gizli parola alanı", "MetadataError", secret_metadata)
    return results


if __name__ == "__main__":
    raise SystemExit(main())
