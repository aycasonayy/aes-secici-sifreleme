"""ONNX YOLOX-S ile bağımsız plaka tespiti; etiket veya şifreleme akışı kullanmaz."""

import hashlib
import math
from numbers import Real
from pathlib import Path

import cv2
import numpy as np

from src.roi import box_iou

PLATE_MODEL_PATH = Path(__file__).resolve().parents[1] / "models/plate/yolox_plates_s.onnx"
PLATE_MODEL_SHA256 = "f9302f8c9a951861cf5e1266951d3962ce299b6636e73fa32032ffe38fe90ee7"
PLATE_MODEL_SIZE = 35_753_707
PLATE_INPUT_SIZE = (640, 640)
PLATE_SCORE_THRESHOLD = 0.3
PLATE_NMS_THRESHOLD = 0.45


class PlateDetectionError(RuntimeError):
    """Model/çıkarım hatasını normal bir boş tespitten ayırır."""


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


def _load_plate_model(model_path):
    try:
        data = Path(model_path).read_bytes()
    except OSError as error:
        raise PlateDetectionError(
            f"Plaka modeli okunamadı: {model_path}. models/plate/README.md dosyasına bakın.") from error
    if len(data) != PLATE_MODEL_SIZE or hashlib.sha256(data).hexdigest() != PLATE_MODEL_SHA256:
        raise PlateDetectionError("Plaka modelinin boyutu veya SHA-256 değeri beklenen ONNX modeliyle uyuşmuyor.")
    try:
        # Python bayt okuması Türkçe Windows yollarını destekler; pickle yüklenmez.
        network = cv2.dnn.readNetFromONNX(np.frombuffer(data, dtype=np.uint8))
        if network.empty():
            raise PlateDetectionError("Plaka modeli boş bir OpenCV ağı oluşturdu.")
        network.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        network.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        return network
    except cv2.error as error:
        raise PlateDetectionError(f"Plaka ONNX modeli yüklenemedi: {error}") from error


def _yolox_grid():
    """640 girişte 8/16/32 adımlı YOLOX başlığının 8400 hücresini oluşturur."""
    grids, strides = [], []
    for stride in (8, 16, 32):
        x, y = np.meshgrid(np.arange(640 // stride), np.arange(640 // stride))
        grid = np.stack((x, y), axis=-1).reshape(-1, 2)
        grids.append(grid)
        strides.append(np.full(len(grid), stride))
    return np.concatenate(grids), np.concatenate(strides)


class PlateDetector:
    """Sabit sürümlü modeli bir kez yükler; önerileri otomatik şifrelemez.

    Aynı örnek eşzamanlı iş parçacıklarında paylaşılmamalıdır. OCR yapılmaz.
    """

    def __init__(self, *, model_path=PLATE_MODEL_PATH, score_threshold=PLATE_SCORE_THRESHOLD,
                 nms_threshold=PLATE_NMS_THRESHOLD):
        for name, value in (("Skor", score_threshold), ("NMS", nms_threshold)):
            if (isinstance(value, bool) or not isinstance(value, Real)
                    or not math.isfinite(value) or not 0 < value <= 1):
                raise ValueError(f"{name} eşiği 0'dan büyük ve 1'e eşit veya küçük olmalıdır.")
        self.score_threshold = float(score_threshold)
        self.nms_threshold = float(nms_threshold)
        self._network = _load_plate_model(model_path)
        self._grid, self._strides = _yolox_grid()

    def detect(self, image):
        """Gri/BGR/BGRA girdiden özgün görüntü koordinatlarında plaka önerileri üretir."""
        bgr = _as_bgr(image)
        height, width = bgr.shape[:2]
        scale = min(640 / width, 640 / height)
        resized_width = max(1, min(640, int(width * scale)))
        resized_height = max(1, min(640, int(height * scale)))
        # YOLOX ön işlemesi: BGR, 0..255 float32, sol üst yerleşim ve 114 dolgu.
        resized = cv2.resize(bgr, (resized_width, resized_height), interpolation=cv2.INTER_LINEAR)
        padded = np.full((640, 640, 3), 114, dtype=np.uint8)
        padded[:resized_height, :resized_width] = resized
        blob = np.ascontiguousarray(padded.transpose(2, 0, 1)[None], dtype=np.float32)
        try:
            self._network.setInput(blob)
            output = np.asarray(self._network.forward())
        except cv2.error as error:
            raise PlateDetectionError(f"Plaka tespiti başarısız: {error}") from error
        if output.shape != (1, 8400, 6):
            raise PlateDetectionError("Plaka modeli beklenen (1, 8400, 6) YOLOX çıktısını üretmedi.")
        raw = output[0].astype(np.float64)
        probabilities = raw[:, 4:6]
        valid = (np.isfinite(raw).all(axis=1) & (probabilities >= 0).all(axis=1)
                 & (probabilities <= 1).all(axis=1))
        scores = np.prod(probabilities, axis=1)
        indices = np.flatnonzero(valid & (scores >= self.score_threshold))
        if not len(indices):
            return []
        centers = (raw[indices, :2] + self._grid[indices]) * self._strides[indices, None]
        with np.errstate(over="ignore", invalid="ignore"):
            sizes = np.exp(raw[indices, 2:4]) * self._strides[indices, None]
        candidates = []
        for index, center, size in zip(indices, centers, sizes):
            x1 = (center[0] - size[0] / 2) * width / resized_width
            y1 = (center[1] - size[1] / 2) * height / resized_height
            x2 = (center[0] + size[0] / 2) * width / resized_width
            y2 = (center[1] + size[1] / 2) * height / resized_height
            if not all(math.isfinite(value) for value in (x1, y1, x2, y2)):
                continue
            x1, y1 = float(np.clip(x1, 0, width)), float(np.clip(y1, 0, height))
            x2, y2 = float(np.clip(x2, 0, width)), float(np.clip(y2, 0, height))
            if x2 > x1 and y2 > y1:
                candidates.append((float(scores[index]), [x1, y1, x2 - x1, y2 - y1]))
        # Yüksek skora öncelik veren NMS; kutular önce gerçek görüntüye kırpılır.
        kept = []
        for score, box in sorted(candidates, key=lambda item: (-item[0], *item[1])):
            if all(box_iou(box, previous) <= self.nms_threshold for previous in kept):
                kept.append(box)
        regions, seen = [], set()
        for x, y, w, h in kept:
            left, top = math.floor(x), math.floor(y)
            right, bottom = min(width, math.ceil(x + w)), min(height, math.ceil(y + h))
            box = (left, top, right - left, bottom - top)
            if box not in seen:
                seen.add(box)
                regions.append({"label": "plate", "bbox": list(box)})
        return regions


def detect_plates(image, *, model_path=PLATE_MODEL_PATH, score_threshold=PLATE_SCORE_THRESHOLD,
                  nms_threshold=PLATE_NMS_THRESHOLD):
    """Tek görüntüde çalışır; plaka yoksa [], model/çıkarım hatasında açık hata üretir."""
    _as_bgr(image)
    return PlateDetector(model_path=model_path, score_threshold=score_threshold,
                         nms_threshold=nms_threshold).detect(image)
