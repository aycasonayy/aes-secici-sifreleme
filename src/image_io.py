"""Türkçe dosya yollarına uyumlu görüntü okuma ve PNG yazma işlemleri."""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image


class ImageFormatError(Exception):
    """Görüntü okuma, yazma veya biçim hatasını bildirir."""


def load_image(path, flags=cv2.IMREAD_UNCHANGED) -> np.ndarray:
    """Görüntüyü varsayılan olarak özgün, istenirse belirtilen kanal düzeniyle okur."""
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
        image = cv2.imdecode(data, flags)
    except (OSError, ValueError, cv2.error) as error:
        raise ImageFormatError(f"Görüntü okunamadı: {path}") from error
    if image is None:
        raise ImageFormatError(f"Görüntü okunamadı: {path}")
    return image


def load_encrypted_image(path) -> np.ndarray:
    """Uzantı yerine dosyanın gerçek PNG biçimini denetler."""
    try:
        with Image.open(path) as image:
            image_format = image.format
    except (OSError, ValueError) as error:
        raise ImageFormatError(f"Şifreli görüntü okunamadı: {path}") from error
    if image_format != "PNG":
        raise ImageFormatError("Şifreli görüntü kayıplı bir formata (ör. JPEG) dönüştürülmüş; şifreli bölgeler geri çözülemez.")
    return load_image(path)


def save_png(image, path):
    """Görüntüyü kayıpsız PNG olarak kaydeder ve gerçek yolu döndürür."""
    path = Path(path)
    if path.suffix != ".png":
        path = path.with_suffix(".png")
        print(f"Bilgi: çıktı uzantısı .png olarak düzeltildi: {path}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        success, encoded = cv2.imencode(".png", image)
        if not success:
            raise ImageFormatError("Görüntü PNG olarak kodlanamadı.")
        encoded.tofile(str(path))
    except (OSError, ValueError, cv2.error) as error:
        raise ImageFormatError(f"PNG kaydedilemedi: {path}") from error
    return path
