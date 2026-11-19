"""Haar Cascade ile bağımsız yüz tespiti; etiket dosyası kullanmaz."""

import warnings
from numbers import Integral
from pathlib import Path

import cv2
import numpy as np

FACE_CASCADE_NAME = "haarcascade_frontalface_default.xml"
DETECTION_PARAMETERS = {"scaleFactor": 1.1, "minNeighbors": 5, "minSize": (24, 24)}
DUPLICATE_IOU_THRESHOLD = 0.5


def _load_face_cascade():
    """Paket modelini bellekten okuyarak Türkçe Windows yollarını destekler."""
    if not hasattr(cv2, "CascadeClassifier"):
        raise RuntimeError("Haar yüz tespiti için CascadeClassifier içeren OpenCV 4 gerekiyor.")
    path = Path(cv2.data.haarcascades) / FACE_CASCADE_NAME
    xml = path.read_text(encoding="utf-8")
    storage = cv2.FileStorage(xml, cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
    try:
        classifier = cv2.CascadeClassifier()
        if not classifier.read(storage.getFirstTopLevelNode()) or classifier.empty():
            raise RuntimeError("Haar yüz tespit modeli yüklenemedi.")
    finally:
        storage.release()
    return classifier


def box_iou(first, second):
    """[x, y, w, h] biçimindeki kutuların kesişim/birleşim oranını hesaplar."""
    ax, ay, aw, ah = first
    bx, by, bw, bh = second
    width = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    height = max(0, min(ay + ah, by + bh) - max(ay, by))
    intersection = width * height
    union = aw * ah + bw * bh - intersection
    return intersection / union if union > 0 else 0.0


def _filter_boxes(boxes, width, height):
    """Geçersiz kutuları eler, taşanları kırpar ve güçlü tekrarları bastırır."""
    candidates = []
    for box in boxes:
        try:
            values = list(box)
        except TypeError:
            continue
        if len(values) != 4 or any(isinstance(n, bool) or not isinstance(n, Integral)
                                   for n in values):
            continue
        x, y, w, h = map(int, values)
        if w <= 0 or h <= 0:
            continue
        left, top = max(0, x), max(0, y)
        right, bottom = min(width, x + w), min(height, y + h)
        if right > left and bottom > top:
            candidates.append([left, top, right - left, bottom - top])
    # Güven puanı bulunmadığından büyük kutuya öncelik verilir; sıralama sabittir.
    candidates.sort(key=lambda box: (-box[2] * box[3], *box))
    kept = []
    for box in candidates:
        if all(box_iou(box, previous) <= DUPLICATE_IOU_THRESHOLD for previous in kept):
            kept.append(box)
    return sorted(kept)


def detect_faces(image):
    """Yüzleri ``{'label': 'face', 'bbox': [x, y, w, h]}`` listesi olarak döndürür.

    Çıktı doğrudan encrypt_image() bölge girdisine uygundur. Girdi değiştirilmez.
    Boş/geçersiz görüntü ValueError üretir. Yüz yoksa [] döner; model/tespit
    hatasında da [] döner ve bunun normal boş sonuçtan ayrılması için uyarı verir.
    uint8 gri, BGR, BGRA ve tek kanallı üç boyutlu diziler desteklenir.
    """
    if (not isinstance(image, np.ndarray) or image.dtype != np.uint8
            or image.ndim not in (2, 3) or any(size == 0 for size in image.shape)
            or (image.ndim == 3 and image.shape[2] not in (1, 3, 4))):
        raise ValueError("Görüntü boş olmayan uint8 gri, BGR veya BGRA dizisi olmalıdır.")
    try:
        if image.ndim == 2:
            gray = image
        elif image.shape[2] == 1:
            gray = image[:, :, 0]
        else:
            conversion = cv2.COLOR_BGRA2GRAY if image.shape[2] == 4 else cv2.COLOR_BGR2GRAY
            gray = cv2.cvtColor(image, conversion)
        gray = cv2.equalizeHist(gray)
        classifier = _load_face_cascade()
        boxes = classifier.detectMultiScale(gray, **DETECTION_PARAMETERS)
    except (OSError, RuntimeError, cv2.error) as error:
        warnings.warn(f"Yüz tespiti çalıştırılamadı: {error}", RuntimeWarning, stacklevel=2)
        return []
    return [{"label": "face", "bbox": box}
            for box in _filter_boxes(boxes, image.shape[1], image.shape[0])]
