"""ECB ve GCM şifrelemesinin görüntüler üzerindeki görsel etkilerini karşılaştırır."""

# ECB yalnızca zayıflığını göstermek amacıyla kullanılır; projede kullanılmayacaktır.
import os
from pathlib import Path

import cv2
import matplotlib

# Görseli pencere açmadan kaydet; Tcl/Tk kurulumu gerektirmez.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.console import setup_console
from src.image_io import load_image, ImageFormatError

setup_console()


key = os.urandom(32)


def ecb_encrypt(image):
    """ECB çıktısını görselleştirmek için girişle aynı boyutta dizi döndürür."""
    data = image.tobytes()
    padded_data = data + b"\x00" * ((-len(data)) % 16)
    encryptor = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    ciphertext = encryptor.update(padded_data) + encryptor.finalize()
    return np.frombuffer(ciphertext[:len(data)], dtype=np.uint8).reshape(image.shape)


def gcm_encrypt(image):
    """Yeni nonce ile GCM çıktısının etiket dışındaki bölümünü görselleştirir."""
    ciphertext = AESGCM(key).encrypt(os.urandom(12), image.tobytes(), None)
    # Etiketi atılan bu görsel, şifre çözme için saklanacak bir çıktı değildir.
    return np.frombuffer(ciphertext[:-16], dtype=np.uint8).reshape(image.shape)


def main():
    root = Path(__file__).resolve().parent.parent
    input_path = root / "images" / "selected" / "image_01.png"
    if not input_path.is_file():
        raise SystemExit(f"Hata: Gerçek görüntü bulunamadı: {input_path}")
    try:
        real_image = load_image(input_path, cv2.IMREAD_COLOR)
    except ImageFormatError as error:
        raise SystemExit(f"Hata: {error}") from error

    test = np.full((400, 400, 3), 255, dtype=np.uint8)
    cv2.circle(test, (110, 110), 70, (70, 70, 220), thickness=-1)
    cv2.rectangle(test, (220, 50), (365, 190), (40, 150, 245), thickness=-1)
    cv2.putText(test, "KVKK", (35, 320), cv2.FONT_HERSHEY_SIMPLEX,
                2.4, (0, 0, 0), 8, cv2.LINE_AA)

    figure, axes = plt.subplots(2, 3, figsize=(12, 8))
    for row, (name, image) in enumerate((("Test görüntüsü", test), ("Gerçek görüntü", real_image))):
        images = (image, ecb_encrypt(image), gcm_encrypt(image))
        for column, (title, image) in enumerate(zip(("Orijinal", "AES-ECB", "AES-GCM"), images)):
            axis = axes[row, column]
            axis.imshow(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
            axis.set_title(f"{name} — {title}")
            axis.axis("off")
    figure.tight_layout()
    output_dir = root / "output" / "ecb_vs_gcm.png"
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_dir, dpi=150)
    print(f"Karşılaştırma figürü kaydedildi: {output_dir}")
    plt.close(figure)


if __name__ == "__main__":
    main()
