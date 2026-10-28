"""ECB ve GCM şifrelemesinin görüntüler üzerindeki görsel etkilerini karşılaştırır."""

# ECB yalnızca zayıflığını göstermek amacıyla kullanılır; projede kullanılmayacaktır.
import os
from pathlib import Path

import cv2
import matplotlib.pyplot as plt
import numpy as np
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


key = os.urandom(32)


def ecb_sifrele(img):
    """ECB çıktısını görselleştirmek için girişle aynı boyutta dizi döndürür."""
    veri = img.tobytes()
    dolgulu = veri + b"\x00" * ((-len(veri)) % 16)
    sifreleyici = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    sifreli = sifreleyici.update(dolgulu) + sifreleyici.finalize()
    return np.frombuffer(sifreli[:len(veri)], dtype=np.uint8).reshape(img.shape)


def gcm_sifrele(img):
    """Yeni nonce ile GCM çıktısının etiket dışındaki bölümünü görselleştirir."""
    sifreli = AESGCM(key).encrypt(os.urandom(12), img.tobytes(), None)
    # Etiketi atılan bu görsel, şifre çözme için saklanacak bir çıktı değildir.
    return np.frombuffer(sifreli[:-16], dtype=np.uint8).reshape(img.shape)


def main():
    kok = Path(__file__).resolve().parent.parent
    girdi = kok / "images" / "secilen" / "goruntu_01.png"
    if not girdi.is_file():
        raise SystemExit(f"Hata: Gerçek görüntü bulunamadı: {girdi}")
    gercek = cv2.imread(str(girdi))
    if gercek is None:
        raise SystemExit(f"Hata: Görüntü okunamadı: {girdi}")

    test = np.full((400, 400, 3), 255, dtype=np.uint8)
    cv2.circle(test, (110, 110), 70, (70, 70, 220), thickness=-1)
    cv2.rectangle(test, (220, 50), (365, 190), (40, 150, 245), thickness=-1)
    cv2.putText(test, "KVKK", (35, 320), cv2.FONT_HERSHEY_SIMPLEX,
                2.4, (0, 0, 0), 8, cv2.LINE_AA)

    figur, eksenler = plt.subplots(2, 3, figsize=(12, 8))
    for satir, (ad, img) in enumerate((("Test görüntüsü", test), ("Gerçek görüntü", gercek))):
        goruntuler = (img, ecb_sifrele(img), gcm_sifrele(img))
        for sutun, (baslik, goruntu) in enumerate(zip(("Orijinal", "AES-ECB", "AES-GCM"), goruntuler)):
            eksen = eksenler[satir, sutun]
            eksen.imshow(cv2.cvtColor(goruntu, cv2.COLOR_BGR2RGB))
            eksen.set_title(f"{ad} — {baslik}")
            eksen.axis("off")
    figur.tight_layout()
    cikti = kok / "output" / "ecb_vs_gcm.png"
    cikti.parent.mkdir(parents=True, exist_ok=True)
    figur.savefig(cikti, dpi=150)
    print(f"Karşılaştırma figürü kaydedildi: {cikti}")
    plt.show()
    plt.close(figur)


if __name__ == "__main__":
    main()
