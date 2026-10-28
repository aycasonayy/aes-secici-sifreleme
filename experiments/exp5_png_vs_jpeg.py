"""PNG ve JPEG kaybını ve kaybın AES-GCM bütünlük doğrulamasına etkisini dener."""

import argparse
import json
import os
from pathlib import Path

import cv2
import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from exp4_roi import kutu_kirp


def kaydet_oku(yol, goruntu, parametreler=None):
    """Görüntüyü belirtilen biçimde kaydeder ve diskten tekrar okur."""
    if not cv2.imwrite(str(yol), goruntu, parametreler or []):
        raise OSError(f"Görüntü kaydedilemedi: {yol}")
    okunan = cv2.imread(str(yol))
    if okunan is None:
        raise OSError(f"Kaydedilen görüntü okunamadı: {yol}")
    return okunan


def bolge_sec(yol, W, H):
    """İlk etiket kutusunu; etiket yoksa merkezde en çok 100x100 bölge seçer."""
    etiket_yolu = Path("images/secilen/etiketler.json")
    kutular = []
    if etiket_yolu.is_file():
        with etiket_yolu.open(encoding="utf-8-sig") as dosya:
            etiketler = json.load(dosya)
        kutular = etiketler.get(yol.name, {}).get("kutular", [])
    if kutular:
        kutu = kutu_kirp(kutular[0]["bbox"], W, H)
        if kutu[2] == 0 or kutu[3] == 0:
            raise ValueError("İlk etiket kutusu kırpıldıktan sonra boş kaldı.")
        return kutu
    print("Etiket kutusu bulunamadı; görüntünün merkezindeki bölge kullanılacak.")
    w, h = min(100, W), min(100, H)
    return kutu_kirp([(W - w) // 2, (H - h) // 2, w, h], W, H)


def main():
    ayristirici = argparse.ArgumentParser(description=__doc__)
    ayristirici.add_argument("--goruntu", default="images/secilen/goruntu_01.png",
                            help="İşlenecek görüntünün yolu.")
    args = ayristirici.parse_args()
    yol = Path(args.goruntu)
    goruntu = cv2.imread(str(yol)) if yol.is_file() else None
    if goruntu is None:
        raise ValueError(f"Görüntü bulunamadı veya okunamadı: {yol}")
    H, W = goruntu.shape[:2]
    cikti = Path("output")
    cikti.mkdir(parents=True, exist_ok=True)

    print("--- BÖLÜM A — PNG ve JPEG kayıp karşılaştırması ---")
    print("Farklı değer sayısı, BGR kanallarındaki tekil değerler üzerinden hesaplanır.")
    print(f"{'Biçim':<12} | {'Farklı değer':>14} | {'Oran (%)':>10} | "
          f"{'En büyük fark':>14} | {'Boyut (KB)':>12}")
    print("-" * 76)
    bicimler = (
        ("PNG", "karsilastirma.png", []),
        ("JPEG 95", "karsilastirma_95.jpg", [cv2.IMWRITE_JPEG_QUALITY, 95]),
        ("JPEG 75", "karsilastirma_75.jpg", [cv2.IMWRITE_JPEG_QUALITY, 75]),
    )
    for ad, dosya_adi, parametreler in bicimler:
        hedef = cikti / dosya_adi
        okunan = kaydet_oku(hedef, goruntu, parametreler)
        # İşaretsiz baytlarda çıkarma taşmasını önlemek için türü genişlet.
        fark = np.abs(goruntu.astype(np.int16) - okunan.astype(np.int16))
        farkli = np.count_nonzero(fark)
        oran = 100 * farkli / goruntu.size
        print(f"{ad:<12} | {farkli:>14d} | {oran:>10.4f} | "
              f"{int(fark.max()):>14d} | {hedef.stat().st_size / 1024:>12.2f}")

    print("\n--- BÖLÜM B — Şifreli bölge ve bütünlük doğrulaması ---")
    kutu = bolge_sec(yol, W, H)
    x, y, w, h = kutu
    print(f"Kullanılan bölge [x, y, w, h]: {kutu}")
    bolge = goruntu[y:y + h, x:x + w].copy()
    anahtar = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    aad = json.dumps({"kutu": kutu, "boyut": [W, H]},
                     sort_keys=True, separators=(",", ":")).encode("utf-8")
    aes = AESGCM(anahtar)
    sifreli = aes.encrypt(nonce, bolge.tobytes(), aad)
    sifreli_veri, tag = sifreli[:-16], sifreli[-16:]
    sifreli_goruntu = goruntu.copy()
    sifreli_goruntu[y:y + h, x:x + w] = np.frombuffer(
        sifreli_veri, dtype=np.uint8
    ).reshape(bolge.shape)

    # Anahtar, nonce, AAD ve etiket bu deney boyunca yalnızca bellekte tutulur.
    # Kaydedilen PNG tek başına sonradan çözme için yeterli değildir.
    denemeler = (
        ("PNG", "sifreli_bolge.png", []),
        ("JPEG", "sifreli_bolge_95.jpg", [cv2.IMWRITE_JPEG_QUALITY, 95]),
    )
    for ad, dosya_adi, parametreler in denemeler:
        okunan = kaydet_oku(cikti / dosya_adi, sifreli_goruntu, parametreler)
        okunan_bolge = okunan[y:y + h, x:x + w].tobytes()
        try:
            cozulmus = aes.decrypt(nonce, okunan_bolge + tag, aad)
        except InvalidTag:
            print(f"✘ {ad}: bütünlük doğrulaması başarısız (InvalidTag) – veri bozulmuş")
        else:
            ayni = cozulmus == bolge.tobytes()
            print(f"✔ {ad}: bölge başarıyla çözüldü, orijinalle birebir aynı: {ayni}")
    print(f"Şifreli PNG görüntüsü kaydedildi: {cikti / 'sifreli_bolge.png'}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, cv2.error) as hata:
        raise SystemExit(f"Hata: {hata}") from None
