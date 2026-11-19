"""Yerel Tesseract OCR ve bağımsız hassas metin sınıflandırması."""

import csv
import hashlib
import io
import math
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from src.roi import box_iou

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OCR_MODEL_DIR = PROJECT_ROOT / "models/ocr/tessdata"
OCR_MODEL_HASHES = {
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    "tur": "7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7",
}
NUMBER_RUN = re.compile(r"(?<![\w+])\+?[0-9](?:[0-9 \t()./\-]*[0-9])?(?!\w)")
EMAIL_PATTERN = re.compile(
    r"(?<![\w.@+\-])([A-Za-z0-9.!#$%&'*+/=?^_`{|}~\-]+)\s*@\s*"
    r"([A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?"
    r"(?:\s*\.\s*[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?)+)(?![\w.@\-])")


class OCREngineError(RuntimeError):
    """Motor/model hatasını normal bir boş OCR sonucundan ayırır."""


@dataclass(frozen=True)
class OCRWord:
    # Yanlışlıkla nesne yazdırıldığında ham kişisel metin gösterilmez.
    text: str = field(repr=False)
    bbox: tuple
    line_id: tuple = (0, 0, 0, 0)
    confidence: float = 0.0


def _gray_image(image):
    if (not isinstance(image, np.ndarray) or image.dtype != np.uint8
            or image.ndim not in (2, 3) or any(size == 0 for size in image.shape)
            or (image.ndim == 3 and image.shape[2] not in (1, 3, 4))):
        raise ValueError("Görüntü boş olmayan uint8 gri, BGR veya BGRA dizisi olmalıdır.")
    if image.ndim == 2:
        return image
    if image.shape[2] == 1:
        return image[:, :, 0]
    return cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY if image.shape[2] == 4 else cv2.COLOR_BGR2GRAY)


def _digits(value):
    return re.sub(r"[^0-9]", "", value)


def is_valid_tc_id(value):
    """Yalnızca biçim ve iki kontrol basamağını denetler; kimlik/atama doğrulamaz."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9 \t()./\-]+", value):
        return False
    digits = _digits(value)
    if len(digits) != 11 or digits[0] == "0":
        return False
    numbers = list(map(int, digits))
    tenth = (7 * sum(numbers[:9:2]) - sum(numbers[1:8:2])) % 10
    return numbers[9] == tenth and numbers[10] == sum(numbers[:10]) % 10


def normalize_phone(value):
    """Yaygın Türkiye numara biçimlerini normalize eder; sahiplik/hat varlığı sorgulamaz."""
    if not isinstance(value, str) or not re.fullmatch(r"\+?[0-9 \t()./\-]+", value.strip()):
        return None
    value = value.strip()
    digits = _digits(value)
    if digits.startswith("0090") and len(digits) == 14:
        digits = digits[4:]
    elif digits.startswith("90") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11 and not value.startswith("+"):
        digits = digits[1:]
    elif value.startswith("+"):
        return None
    # Mobil, coğrafi sabit hat ve yaygın 800/850 hizmet numarası biçimleri.
    if not re.fullmatch(r"(?:[2-5][0-9]{2}|800|850)[0-9]{7}", digits):
        return None
    if digits[3:] == "0000000":
        return None
    return "+90" + digits


def _clip_box(box, width, height):
    if (not isinstance(box, (tuple, list)) or len(box) != 4
            or any(isinstance(n, bool) or not isinstance(n, (int, float, np.number))
                   or not math.isfinite(n) for n in box)):
        raise ValueError("OCR kutusu dört sonlu sayı içermelidir.")
    x, y, w, h = box
    if w <= 0 or h <= 0:
        return None
    left, top = max(0, min(width, math.floor(x))), max(0, min(height, math.floor(y)))
    right, bottom = max(0, min(width, math.ceil(x + w))), max(0, min(height, math.ceil(y + h)))
    return (left, top, right - left, bottom - top) if right > left and bottom > top else None


def _union_boxes(boxes):
    left, top = min(box[0] for box in boxes), min(box[1] for box in boxes)
    right = max(box[0] + box[2] for box in boxes)
    bottom = max(box[1] + box[3] for box in boxes)
    return [left, top, right - left, bottom - top]


def _word_segments(words, width, height):
    lines = {}
    for word in words:
        if not isinstance(word, OCRWord) or not isinstance(word.text, str):
            raise ValueError("OCR kelimeleri OCRWord biçiminde olmalıdır.")
        box = _clip_box(word.bbox, width, height)
        if box is not None and word.text.strip():
            lines.setdefault(tuple(word.line_id), []).append(OCRWord(word.text.strip(), box))
    for line in lines.values():
        unique = []
        for word in sorted(line, key=lambda item: (item.bbox[0], item.bbox[1])):
            if not any(word.text == old.text and box_iou(word.bbox, old.bbox) >= 0.8 for old in unique):
                unique.append(word)
        segment = []
        for word in unique:
            if segment:
                previous = segment[-1].bbox
                gap = word.bbox[0] - previous[0] - previous[2]
                if gap > max(24, 3 * max(previous[3], word.bbox[3])):
                    yield segment
                    segment = []
            segment.append(word)
        if segment:
            yield segment


def classify_sensitive_words(words, image_shape):
    """OCR motorundan bağımsız olarak metin parçalarını doğrular ve yalnızca bölgeleri döndürür."""
    if (not isinstance(image_shape, (tuple, list)) or len(image_shape) not in (2, 3)
            or any(type(size) is not int or size <= 0 for size in image_shape)):
        raise ValueError("Geçerli görüntü boyutları gereklidir.")
    height, width = image_shape[:2]
    regions = []
    for words_in_segment in _word_segments(words, width, height):
        parts, spans, offset = [], [], 0
        for word in words_in_segment:
            parts.append(word.text)
            spans.append((offset, offset + len(word.text), word.bbox))
            offset += len(word.text) + 1
        text = " ".join(parts)
        found = []
        for match in NUMBER_RUN.finditer(text):
            value = match.group()
            if is_valid_tc_id(value):
                found.append(("tc_id", *match.span()))
            elif normalize_phone(value) is not None:
                found.append(("phone", *match.span()))
        for match in EMAIL_PATTERN.finditer(text):
            local, domain = match.groups()
            domain = re.sub(r"\s+", "", domain)
            labels = domain.split(".")
            if (not local.startswith(".") and not local.endswith(".") and ".." not in local
                    and len(local) <= 64 and all(len(label) <= 63 for label in labels)
                    and re.fullmatch(r"[A-Za-z]{2,63}", labels[-1])):
                found.append(("email", *match.span()))
        for label, start, end in found:
            boxes = [box for left, right, box in spans if left < end and right > start]
            if boxes:
                regions.append({"label": label, "bbox": _union_boxes(boxes)})
    merged = []
    for region in regions:
        box = region["bbox"]
        # Aynı sınıftaki güçlü çakışmalar birleştirilerek kapsam daraltılmaz.
        while True:
            index = next((i for i, old in enumerate(merged) if old["label"] == region["label"]
                          and box_iou(old["bbox"], box) >= 0.8), None)
            if index is None:
                break
            box = _union_boxes([box, merged.pop(index)["bbox"]])
        merged.append({"label": region["label"], "bbox": box})
    return sorted(merged, key=lambda region: (region["bbox"][1], region["bbox"][0], region["label"]))


class TesseractOCR:
    """Türkçe/İngilizce Tesseract'ı PNG stdin ve TSV stdout ile yerel olarak çalıştırır."""

    def __init__(self, *, command=None, model_dir=OCR_MODEL_DIR, scale=2.0, timeout=30):
        if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(scale) or not 0.5 <= scale <= 4:
            raise ValueError("OCR ölçeği 0,5 ile 4 arasında olmalıdır.")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("OCR zaman aşımı pozitif bir sayı olmalıdır.")
        local = PROJECT_ROOT / ".tools/tesseract/tesseract.exe"
        selected = command or os.environ.get("AES_TESSERACT_CMD") or (str(local) if local.is_file() else shutil.which("tesseract"))
        if selected is None or not Path(selected).is_file():
            raise OCREngineError("Tesseract motoru bulunamadı. experiments/setup_ocr.py veya AES_TESSERACT_CMD kullanın.")
        self.command, self.model_dir = str(selected), Path(model_dir)
        self.scale, self.timeout = float(scale), float(timeout)
        self._verify_models()

    def _verify_models(self):
        for language, expected in OCR_MODEL_HASHES.items():
            try:
                digest = hashlib.sha256((self.model_dir / f"{language}.traineddata").read_bytes()).hexdigest()
            except OSError:
                raise OCREngineError("Türkçe/İngilizce OCR modeli okunamadı; OCR kurulumunu kontrol edin.") from None
            if digest != expected:
                raise OCREngineError("OCR modelinin SHA-256 değeri beklenen sürümle uyuşmuyor.")

    def _run(self, arguments, data=None):
        try:
            result = subprocess.run([self.command, *arguments], input=data, capture_output=True,
                                    timeout=self.timeout,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        except subprocess.TimeoutExpired:
            raise OCREngineError("OCR işlemi zaman aşımına uğradı.") from None
        except OSError:
            raise OCREngineError("Tesseract motoru çalıştırılamadı.") from None
        if result.returncode != 0:
            # Yerel motorun stderr'i kişisel metin içerebilir; kullanıcıya aktarılmaz.
            raise OCREngineError("Tesseract OCR işlemi başarısız; motor ve dil modellerini kontrol edin.")
        return result.stdout

    def version(self):
        text = self._run(["--version"]).decode("utf-8", errors="replace").splitlines()
        if not text or not text[0].lower().startswith("tesseract"):
            raise OCREngineError("Yapılandırılan program Tesseract sürümünü bildirmedi.")
        return text[0]

    def read_words(self, image):
        gray = _gray_image(image)
        height, width = gray.shape
        resized = cv2.resize(gray, (max(1, round(width * self.scale)), max(1, round(height * self.scale))))
        success, encoded = cv2.imencode(".png", resized)
        if not success:
            raise OCREngineError("OCR girdisi PNG olarak kodlanamadı.")
        payload = self._run(["stdin", "stdout", "--tessdata-dir", str(self.model_dir),
                             "-l", "tur+eng", "--oem", "1", "--psm", "6", "--dpi", "300",
                             "-c", "tessedit_create_tsv=1"], encoded.tobytes())
        try:
            reader = csv.DictReader(io.StringIO(payload.decode("utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE)
            required = {"level", "page_num", "block_num", "par_num", "line_num",
                        "left", "top", "width", "height", "conf", "text"}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError
            words = []
            for row in reader:
                if row["level"] != "5" or not row["text"].strip():
                    continue
                confidence = float(row["conf"])
                if not math.isfinite(confidence) or confidence < 0:
                    continue
                x, y, w, h = (int(row[name]) for name in ("left", "top", "width", "height"))
                box = _clip_box((x * width / resized.shape[1], y * height / resized.shape[0],
                                 w * width / resized.shape[1], h * height / resized.shape[0]), width, height)
                if box is not None:
                    line = tuple(int(row[name]) for name in ("page_num", "block_num", "par_num", "line_num"))
                    words.append(OCRWord(row["text"], box, line, confidence))
            return words
        except (ValueError, TypeError, KeyError, AttributeError, UnicodeError):
            raise OCREngineError("OCR motoru geçersiz TSV sonucu döndürdü.") from None


def detect_sensitive_text(image, *, engine=None):
    """Yalnızca tc_id/phone/email bölgelerini döndürür; ham metni loglamaz veya şifrelemez."""
    _gray_image(image)
    engine = TesseractOCR() if engine is None else engine
    return classify_sensitive_words(engine.read_words(image), image.shape)
