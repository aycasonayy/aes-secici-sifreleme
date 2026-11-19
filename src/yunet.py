"""OpenCV YuNet ile bağımsız yüz tespiti; şifreleme veya etiket okuma yapmaz."""

import hashlib
import math
from numbers import Real
from pathlib import Path

import cv2
import numpy as np

YUNET_MODEL_PATH = Path(__file__).resolve().parents[1] / "models/face_detection_yunet_2023mar.onnx"
YUNET_MODEL_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
YUNET_INPUT_SIZE = (640, 640)
YUNET_SCORE_THRESHOLD = 0.6
YUNET_NMS_THRESHOLD = 0.3
YUNET_TOP_K = 5000


class FaceDetectionError(RuntimeError):
    """Model veya çıkarım hatasını normal bir boş tespitten ayırır."""


def _as_bgr(image):
    if (not isinstance(image, np.ndarray) or image.dtype != np.uint8
            or image.ndim not in (2, 3) or any(size == 0 for size in image.shape)
            or (image.ndim == 3 and image.shape[2] not in (1, 3, 4))):
        raise ValueError("Görüntü boş olmayan uint8 gri, BGR veya BGRA dizisi olmalıdır.")
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.shape[2] == 1:
        return cv2.cvtColor(image[:, :, 0], cv2.COLOR_GRAY2BGR)
    if image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    return image


def _validate_parameters(input_size, score_threshold, nms_threshold):
    if (not isinstance(input_size, (tuple, list)) or len(input_size) != 2
            or any(type(size) is not int or size < 32 or size % 32 for size in input_size)):
        raise ValueError("YuNet giriş genişliği ve yüksekliği en az 32 ve 32'nin katı olmalıdır.")
    for name, value in (("Skor", score_threshold), ("NMS", nms_threshold)):
        if (isinstance(value, bool) or not isinstance(value, Real)
                or not math.isfinite(value) or not 0 < value <= 1):
            raise ValueError(f"{name} eşiği 0'dan büyük ve 1'e eşit veya küçük olmalıdır.")


def _load_yunet(model_path, input_size, score_threshold, nms_threshold):
    try:
        data = Path(model_path).read_bytes()
    except OSError as error:
        raise FaceDetectionError(f"YuNet modeli okunamadı: {model_path}. models/README.md dosyasına bakın.") from error
    if hashlib.sha256(data).hexdigest() != YUNET_MODEL_SHA256:
        raise FaceDetectionError("YuNet modelinin SHA-256 değeri beklenen resmî 2023mar modeliyle uyuşmuyor.")
    if not hasattr(cv2, "FaceDetectorYN"):
        raise FaceDetectionError("Bu OpenCV kurulumunda FaceDetectorYN bulunmuyor.")
    try:
        # ONNX'i bellekten yüklemek Türkçe Windows dosya yollarını destekler.
        return cv2.FaceDetectorYN.create(
            "onnx", np.frombuffer(data, dtype=np.uint8), np.empty(0, dtype=np.uint8),
            tuple(input_size), float(score_threshold), float(nms_threshold), YUNET_TOP_K,
            cv2.dnn.DNN_BACKEND_OPENCV, cv2.dnn.DNN_TARGET_CPU)
    except cv2.error as error:
        raise FaceDetectionError(f"YuNet modeli OpenCV tarafından yüklenemedi: {error}") from error


class YuNetDetector:
    """Modeli bir kez yükleyerek birden fazla görüntüde tekrar kullanır.

    Aynı örnek eşzamanlı iş parçacıklarında paylaşılmamalıdır. Çıktılar kullanıcı
    kontrolü için önerilerdir; kendiliğinden şifrelemeye aktarılmaz.
    """

    def __init__(self, *, model_path=YUNET_MODEL_PATH, input_size=YUNET_INPUT_SIZE,
                 score_threshold=YUNET_SCORE_THRESHOLD, nms_threshold=YUNET_NMS_THRESHOLD):
        _validate_parameters(input_size, score_threshold, nms_threshold)
        self.input_size = tuple(input_size)
        self.score_threshold = float(score_threshold)
        self.nms_threshold = float(nms_threshold)
        self._detector = _load_yunet(model_path, self.input_size, self.score_threshold, self.nms_threshold)

    def detect(self, image):
        """Gri/BGR/BGRA girdiden gerçek görüntü koordinatlarında bölgeler döndürür."""
        bgr = _as_bgr(image)
        height, width = bgr.shape[:2]
        target_width, target_height = self.input_size
        scale = min(target_width / width, target_height / height)
        resized_width = max(1, min(target_width, round(width * scale)))
        resized_height = max(1, min(target_height, round(height * scale)))
        left = (target_width - resized_width) // 2
        top = (target_height - resized_height) // 2
        interpolation = cv2.INTER_LINEAR if scale >= 1 else cv2.INTER_AREA
        resized = cv2.resize(bgr, (resized_width, resized_height), interpolation=interpolation)
        network_image = np.zeros((target_height, target_width, 3), dtype=np.uint8)
        network_image[top:top + resized_height, left:left + resized_width] = resized
        try:
            _, faces = self._detector.detect(network_image)
        except cv2.error as error:
            raise FaceDetectionError(f"YuNet yüz tespiti başarısız: {error}") from error
        if faces is None:
            return []
        faces = np.asarray(faces)
        if faces.ndim != 2 or faces.shape[1] != 15:
            raise FaceDetectionError("YuNet beklenmeyen biçimde tespit sonucu döndürdü.")
        candidates = []
        for face in faces:
            x, y, w, h, score = map(float, face[[0, 1, 2, 3, 14]])
            if (not all(math.isfinite(value) for value in (x, y, w, h, score))
                    or w <= 0 or h <= 0 or not self.score_threshold <= score <= 1):
                continue
            # Yuvarlanan yeniden boyutlandırmanın iki eksendeki gerçek ölçeği kullanılır.
            x1 = (x - left) * width / resized_width
            y1 = (y - top) * height / resized_height
            x2 = (x + w - left) * width / resized_width
            y2 = (y + h - top) * height / resized_height
            if not all(math.isfinite(value) for value in (x1, y1, x2, y2)):
                continue
            x1, y1 = max(0, min(width, math.floor(x1))), max(0, min(height, math.floor(y1)))
            x2, y2 = max(0, min(width, math.ceil(x2))), max(0, min(height, math.ceil(y2)))
            if x2 > x1 and y2 > y1:
                candidates.append((score, (x1, y1, x2 - x1, y2 - y1)))
        # IoU bastırması FaceDetectorYN içindedir; yalnızca aynı tam sayı kutuları elenir.
        seen = set()
        regions = []
        for score, box in sorted(candidates, key=lambda item: (-item[0], item[1])):
            if box not in seen:
                seen.add(box)
                regions.append({"label": "face", "bbox": list(box)})
        return regions


def detect_faces_yunet(image, *, model_path=YUNET_MODEL_PATH, input_size=YUNET_INPUT_SIZE,
                       score_threshold=YUNET_SCORE_THRESHOLD, nms_threshold=YUNET_NMS_THRESHOLD):
    """Tek görüntüde tespit yapar; eksik/bozuk modelde FaceDetectionError üretir."""
    _as_bgr(image)
    detector = YuNetDetector(model_path=model_path, input_size=input_size,
                             score_threshold=score_threshold, nms_threshold=nms_threshold)
    return detector.detect(image)
