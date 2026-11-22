"""Yüz, plaka ve hassas metin önerilerini tek biçimde toplar."""

import math
import warnings
from dataclasses import dataclass, field
from numbers import Real
from threading import Lock
from time import perf_counter

from src.crypto_core import clip_box
from src.ocr import OCREngineError, TesseractOCR, detect_sensitive_text
from src.plates import PlateDetectionError, PlateDetector
from src.roi import box_iou, detect_faces
from src.yunet import FaceDetectionError, YuNetDetector

DETECTION_TYPES = ("face", "plate", "text")
DEFAULT_PADDING = 0.2
_detectors = {}
_detector_locks = {source: Lock() for source in ("yunet", "yolox", "ocr")}


@dataclass
class DetectionResult:
    """Önerileri, Türkçe uyarıları ve kaynak başına süreleri (ms) taşır."""

    regions: list[dict]
    warnings: list[str]
    timings_ms: dict[str, float]
    total_ms: float
    raw_regions: list[dict] = field(default_factory=list)
    model_load_ms: dict[str, float] = field(default_factory=dict)


def _run_cached(cache, source, profile, factory, detect, loads):
    # OpenCV dedektörleri eşzamanlı kullanım için güvenli değildir.
    with _detector_locks[source]:
        key = (source, profile)
        if key not in cache:
            start = perf_counter()
            try:
                cache[key] = factory()
            finally:
                loads[source] = (perf_counter() - start) * 1000
        start = perf_counter()
        found = detect(cache[key])
        return found, (perf_counter() - start) * 1000


def _padded_box(box, width, height, padding):
    x, y, w, h = box
    if w <= 0 or h <= 0:
        return None
    pad_x = math.ceil(min(width, w * padding))
    pad_y = math.ceil(min(height, h * padding))
    return clip_box([x - pad_x, y - pad_y, w + 2 * pad_x, h + 2 * pad_y], width, height)


def _merge_regions(regions):
    """Aynı sınıfta örtüşen kutuları kapsayan tek bir dikdörtgen oluşturur."""
    merged = []
    for region in regions:
        index = 0
        while index < len(merged):
            other = merged[index]
            if region["label"] != other["label"] or box_iou(region["bbox"], other["bbox"]) <= 0.3:
                index += 1
                continue
            x, y, w, h = region["bbox"]
            ox, oy, ow, oh = other["bbox"]
            left, top = min(x, ox), min(y, oy)
            region["bbox"] = [left, top, max(x + w, ox + ow) - left, max(y + h, oy + oh) - top]
            scores = [score for score in (region["score"], other["score"]) if score is not None]
            region["score"] = max(scores, default=None)
            if region["pii_type"] != other["pii_type"]:
                region["pii_type"] = None
            merged.pop(index)
            # Genişleyen kutu daha önce bakılan bir kutuyla da örtüşebilir.
            index = 0
        merged.append(region)
    return merged


def _validate_padding(padding):
    if (isinstance(padding, bool) or not isinstance(padding, Real)
            or not math.isfinite(padding) or padding < 0):
        raise ValueError("Dolgu oranı sonlu ve sıfır veya daha büyük olmalıdır.")


def prepare_regions(raw_regions, image_shape, padding):
    """Ham kutuların kopyasını genişletir, kırpar ve birleştirir."""
    _validate_padding(padding)
    height, width = image_shape[:2]
    regions = []
    for region in raw_regions:
        box = _padded_box(region["bbox"], width, height, padding)
        if box is not None:
            regions.append({**region, "bbox": box})
    return _merge_regions(regions)


def detect_sensitive_regions_detailed(image, enable=DETECTION_TYPES, face_method="yunet",
                                      padding=0.1, ocr_profile=None, *, detector_cache=None) -> DetectionResult:
    """Ham kutuları, önerileri, uyarıları ve ayrı yükleme/çıkarım sürelerini döndürür."""
    start = perf_counter()
    cache = _detectors if detector_cache is None else detector_cache
    enabled = set(enable)
    if enabled.difference(DETECTION_TYPES):
        raise ValueError("Tespit türleri face, plate veya text olmalıdır.")
    if face_method not in ("yunet", "haar"):
        raise ValueError("Yüz tespit yöntemi yunet veya haar olmalıdır.")
    _validate_padding(padding)
    if ocr_profile not in (None, "fast", "best", "hybrid"):
        raise ValueError("OCR profili fast, best veya hybrid olmalıdır.")
    profile = ocr_profile or "hybrid"
    detectors = (
        ("face", face_method, YuNetDetector if face_method == "yunet" else None,
         lambda detector: detector.detect(image) if detector is not None else detect_faces(image),
         "Yüz tespit modelini veya OpenCV kurulumunu kontrol edin."),
        ("plate", "yolox", PlateDetector, lambda detector: detector.detect(image),
         "Plaka modelini ve OpenCV kurulumunu kontrol edin."),
        ("text", "ocr", lambda: TesseractOCR(profile=profile),
         lambda engine: detect_sensitive_text(image, engine=engine),
         "Tesseract motorunu ve dil modellerini kontrol edin."),
    )
    raw_regions, notices, timings, loads = [], [], {}, {}
    for label, source, factory, detect, advice in detectors:
        if label not in enabled:
            continue
        detector_start = perf_counter()
        try:
            if factory is None:
                with warnings.catch_warnings():
                    # Haar model hatasını boş liste ve RuntimeWarning ile bildirir.
                    warnings.simplefilter("error", RuntimeWarning)
                    found = detect(None)
                timings[source] = (perf_counter() - detector_start) * 1000
            else:
                found, timings[source] = _run_cached(cache, source, profile if source == "ocr" else None,
                                                     factory, detect, loads)
        except (FaceDetectionError, PlateDetectionError, OCREngineError, OSError, RuntimeWarning):
            timings[source] = 0.0
            notices.append(f"{source} tespiti atlandı. {advice}")
            continue
        for record in found:
            score = record.get("score")
            pii_type = record["label"] if label == "text" else None
            raw_regions.append({"label": label, "bbox": list(record["bbox"]),
                            "score": float(score) if score is not None else None,
                            "source": source,
                            "pii_type": pii_type if pii_type in ("tc_id", "phone", "email") else None})

    regions = prepare_regions(raw_regions, image.shape, padding)
    return DetectionResult(regions, notices, timings, (perf_counter() - start) * 1000, raw_regions, loads)


def detect_sensitive_regions(image, enable=DETECTION_TYPES, face_method="yunet",
                             padding=0.1, ocr_profile=None) -> list[dict]:
    """Yalnızca bölge listesini döndürür; ayrıntılar için ayrıntılı çağrıyı kullanın."""
    return detect_sensitive_regions_detailed(image, enable, face_method, padding, ocr_profile).regions


def to_encryption_boxes(regions) -> list[dict]:
    """Şifreleme çekirdeği için etiket ve koordinatların bir kopyasını çıkarır."""
    return [{"label": region["label"], "bbox": list(region["bbox"])} for region in regions]
