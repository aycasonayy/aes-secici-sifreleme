"""PNG ve JPEG kaybını ve kaybın AES-GCM bütünlük doğrulamasına etkisini dener."""

import argparse
import json
import os
from pathlib import Path

import cv2
import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from exp4_roi import clip_box

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.console import setup_console
from src.image_io import load_image, save_png, ImageFormatError

setup_console()


def save_and_read(path, image, parameters=None):
    """Görüntüyü belirtilen biçimde kaydeder ve diskten tekrar okur."""
    if path.suffix.lower() == ".png":
        save_png(image, path)
    else:
        # JPEG kalite parametrelerini koruyarak Türkçe dosya yollarını destekler.
        success, encoded = cv2.imencode(path.suffix, image, parameters or [])
        if not success:
            raise OSError(f"Görüntü kaydedilemedi: {path}")
        encoded.tofile(str(path))
    return load_image(path, cv2.IMREAD_COLOR)


def select_region(path, W, H):
    """İlk etiket kutusunu; etiket yoksa merkezde en çok 100x100 bölge seçer."""
    label_path = Path("images/selected/labels.json")
    boxes = []
    if label_path.is_file():
        with label_path.open(encoding="utf-8-sig") as file:
            labels = json.load(file)
        boxes = labels.get(path.name, {}).get("boxes", [])
    if boxes:
        box = clip_box(boxes[0]["bbox"], W, H)
        if box[2] == 0 or box[3] == 0:
            raise ValueError("İlk etiket kutusu kırpıldıktan sonra boş kaldı.")
        return box
    print("Etiket kutusu bulunamadı; görüntünün merkezindeki bölge kullanılacak.")
    w, h = min(100, W), min(100, H)
    return clip_box([(W - w) // 2, (H - h) // 2, w, h], W, H)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="images/selected/image_01.png",
                            help="İşlenecek görüntünün yolu.")
    args = parser.parse_args()
    path = Path(args.image)
    image = load_image(path, cv2.IMREAD_COLOR)
    H, W = image.shape[:2]
    output_dir = Path("output")
    output_dir.mkdir(parents=True, exist_ok=True)

    print("--- BÖLÜM A — PNG ve JPEG kayıp karşılaştırması ---")
    print("Farklı değer sayısı, BGR kanallarındaki tekil değerler üzerinden hesaplanır.")
    print(f"{'Biçim':<12} | {'Farklı değer':>14} | {'Oran (%)':>10} | "
          f"{'En büyük fark':>14} | {'Boyut (KB)':>12}")
    print("-" * 76)
    formats = (
        ("PNG", "comparison.png", []),
        ("JPEG 95", "comparison_95.jpg", [cv2.IMWRITE_JPEG_QUALITY, 95]),
        ("JPEG 75", "comparison_75.jpg", [cv2.IMWRITE_JPEG_QUALITY, 75]),
    )
    for name, filename, parameters in formats:
        target = output_dir / filename
        loaded_image = save_and_read(target, image, parameters)
        # İşaretsiz baytlarda çıkarma taşmasını önlemek için türü genişlet.
        difference = np.abs(image.astype(np.int16) - loaded_image.astype(np.int16))
        different_count = np.count_nonzero(difference)
        ratio = 100 * different_count / image.size
        print(f"{name:<12} | {different_count:>14d} | {ratio:>10.4f} | "
              f"{int(difference.max()):>14d} | {target.stat().st_size / 1024:>12.2f}")

    print("\n--- BÖLÜM B — Şifreli bölge ve bütünlük doğrulaması ---")
    box = select_region(path, W, H)
    x, y, w, h = box
    print(f"Kullanılan bölge [x, y, w, h]: {box}")
    region = image[y:y + h, x:x + w].copy()
    key = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    aad = json.dumps({"box": box, "size": [W, H]},
                     sort_keys=True, separators=(",", ":")).encode("utf-8")
    aes = AESGCM(key)
    ciphertext = aes.encrypt(nonce, region.tobytes(), aad)
    encrypted_data, tag = ciphertext[:-16], ciphertext[-16:]
    encrypted_image = image.copy()
    encrypted_image[y:y + h, x:x + w] = np.frombuffer(
        encrypted_data, dtype=np.uint8
    ).reshape(region.shape)

    # Anahtar, nonce, AAD ve etiket bu deney boyunca yalnızca bellekte tutulur.
    # Kaydedilen PNG tek başına sonradan çözme için yeterli değildir.
    trials = (
        ("PNG", "encrypted_region.png", []),
        ("JPEG", "encrypted_region_95.jpg", [cv2.IMWRITE_JPEG_QUALITY, 95]),
    )
    for name, filename, parameters in trials:
        loaded_image = save_and_read(output_dir / filename, encrypted_image, parameters)
        loaded_region = loaded_image[y:y + h, x:x + w].tobytes()
        try:
            decrypted = aes.decrypt(nonce, loaded_region + tag, aad)
        except InvalidTag:
            print(f"✘ {name}: bütünlük doğrulaması başarısız (InvalidTag) – veri bozulmuş")
        else:
            identical = decrypted == region.tobytes()
            print(f"✔ {name}: bölge başarıyla çözüldü, orijinalle birebir aynı: {identical}")
    print(f"Şifreli PNG görüntüsü kaydedildi: {output_dir / 'encrypted_region.png'}")


if __name__ == "__main__":
    try:
        main()
    except (ImageFormatError, OSError, ValueError, KeyError, TypeError, cv2.error) as error:
        raise SystemExit(f"Hata: {error}") from None
