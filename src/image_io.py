"""Türkçe dosya yollarına uyumlu görüntü okuma ve PNG yazma işlemleri."""

from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


class ImageFormatError(Exception):
    """Görüntü okuma, yazma veya biçim hatasını bildirir."""


def decode_image(data, *, allowed_formats=None):
    """Bellekteki görüntüyü özgün kanal düzeniyle okur ve biçimini döndürür."""
    try:
        with Image.open(BytesIO(data)) as source:
            image_format = source.format
        if allowed_formats is not None and image_format not in allowed_formats:
            if allowed_formats == ("PNG",):
                raise ImageFormatError("Şifreli görüntü PNG olmalıdır. JPEG'e dönüştürülen şifreli bölgeler geri çözülemez.")
            raise ImageFormatError("Yalnızca PNG veya JPEG görüntü yükleyin.")
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    except (OSError, ValueError, cv2.error, Image.DecompressionBombError) as error:
        raise ImageFormatError("Görüntü okunamadı.") from error
    if image is None:
        raise ImageFormatError("Görüntü okunamadı.")
    return image, image_format


def encode_png(image) -> bytes:
    """Görüntüyü kayıpsız PNG olarak belleğe kodlar."""
    try:
        success, encoded = cv2.imencode(".png", image)
    except cv2.error as error:
        raise ImageFormatError("Görüntü PNG olarak kodlanamadı.") from error
    if not success:
        raise ImageFormatError("Görüntü PNG olarak kodlanamadı.")
    return encoded.tobytes()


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
