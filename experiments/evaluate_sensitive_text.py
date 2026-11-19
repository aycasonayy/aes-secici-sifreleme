"""Yalnızca geçici sentetik belgelerde gerçek OCR ve hassas bölge doğruluğunu ölçer."""

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

import cv2

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from experiments.evaluate_face_detection import match_boxes
from experiments.synthetic_ocr_data import create_synthetic_dataset
from src.console import setup_console
from src.image_io import load_image, save_png
from src.ocr import OCREngineError, OCRWord, TesseractOCR, classify_sensitive_words

LABELS = ("tc_id", "phone", "email")


def edit_distance(first, second):
    previous = list(range(len(second) + 1))
    for i, left in enumerate(first, 1):
        current = [i]
        for j, right in enumerate(second, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (left != right)))
        previous = current
    return previous[-1]


def score_regions(predictions, references):
    result = {}
    all_ious = []
    label_ious = {}
    for label in LABELS:
        predicted = [region["bbox"] for region in predictions if region["label"] == label]
        expected = [region["bbox"] for region in references if region["label"] == label]
        matches = match_boxes(predicted, expected, 0.5)
        result[label] = {"tp": len(matches), "fp": len(predicted) - len(matches),
                         "fn": len(expected) - len(matches)}
        all_ious.extend(match["iou"] for match in matches)
        label_ious[label] = [match["iou"] for match in matches]
    result["ious"] = all_ious
    result["ious_by_label"] = label_ious
    return result


def _metrics(tp, fp, fn, ious):
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "mean_matched_iou": sum(ious) / len(ious) if ious else None}


def _aggregate(rows, key):
    per_label = {}
    all_ious = [value for row in rows for value in row[key]["ious"]]
    for label in LABELS:
        tp, fp, fn = (sum(row[key][label][name] for row in rows) for name in ("tp", "fp", "fn"))
        per_label[label] = _metrics(tp, fp, fn, [value for row in rows for value in row[key]["ious_by_label"][label]])
    tp, fp, fn = (sum(item[name] for item in per_label.values()) for name in ("tp", "fp", "fn"))
    return {"overall": _metrics(tp, fp, fn, all_ious), "per_label": per_label}


def _literal(text, label):
    return re.sub(r"[^0-9]", "", text) if label in ("tc_id", "phone") else re.sub(r"\s+", "", text).casefold()


def evaluate_synthetic_ocr(engine=None, visualization_dir=None, *,
                           dataset_factory=create_synthetic_dataset,
                           classifier=classify_sensitive_words):
    """Referans metin yalnızca ölçümde ve açıkça ayrılmış ideal-metin kontrolünde kullanılır."""
    engine = TesseractOCR() if engine is None else engine
    rows = []
    with tempfile.TemporaryDirectory(prefix="aes-synthetic-ocr-") as folder:
        folder = Path(folder)
        labels = dataset_factory(folder)
        for filename, reference in labels.items():
            image = load_image(folder / "images" / filename)
            words = engine.read_words(image)
            predictions = classifier(words, image.shape)
            ideal_words = [OCRWord(item["text"], tuple(item["bbox"]), tuple(item["line_id"]))
                           for item in reference["words"]]
            # Bu dal gerçek OCR değildir; sınıflandırmayı tanıma hatalarından ayırır.
            ideal_predictions = classifier(ideal_words, image.shape)
            expected_text = " ".join(reference["lines"])
            actual_text = " ".join(word.text for word in words)
            expected_text = re.sub(r"\s+", " ", expected_text).strip()
            actual_text = re.sub(r"\s+", " ", actual_text).strip()
            exact, entity_edits, entity_characters = 0, 0, 0
            for entity in reference["entities"]:
                x, y, width, height = entity["bbox"]
                # Referans kutudaki kelime merkezleriyle yalnızca OCR metin başarısı ölçülür.
                observed = " ".join(word.text for word in words
                                    if x <= word.bbox[0] + word.bbox[2] / 2 <= x + width
                                    and y <= word.bbox[1] + word.bbox[3] / 2 <= y + height)
                expected = _literal(entity["display_text"], entity["label"])
                observed = _literal(observed, entity["label"])
                exact += int(expected == observed)
                entity_edits += edit_distance(expected, observed)
                entity_characters += len(expected)
            rows.append({"image": filename, "reference_count": len(reference["entities"]),
                         "actual": score_regions(predictions, reference["entities"]),
                         "ideal_text_only": score_regions(ideal_predictions, reference["entities"]),
                         "page_edits": edit_distance(expected_text, actual_text), "page_characters": len(expected_text),
                         "entity_exact": exact, "entity_edits": entity_edits,
                         "entity_characters": entity_characters, "conditions": reference["conditions"]})
            if visualization_dir is not None:
                annotated = image.copy()
                for region in reference["entities"]:
                    x, y, w, h = region["bbox"]
                    cv2.rectangle(annotated, (x, y), (x + w - 1, y + h - 1), (0, 180, 0), 1)
                for region in predictions:
                    x, y, w, h = region["bbox"]
                    cv2.rectangle(annotated, (x, y), (x + w - 1, y + h - 1), (255, 0, 0), 2)
                save_png(annotated, Path(visualization_dir) / filename)
    page_characters = sum(row["page_characters"] for row in rows)
    entity_characters = sum(row["entity_characters"] for row in rows)
    count = sum(row["reference_count"] for row in rows)
    return {"engine": engine.version(), "real_ocr": isinstance(engine, TesseractOCR), "synthetic_only": True,
            "image_count": len(rows), "reference_count": count, "iou_threshold": 0.5,
            "actual": _aggregate(rows, "actual"), "ideal_text_only": _aggregate(rows, "ideal_text_only"),
            "page_character_error_rate": sum(row["page_edits"] for row in rows) / page_characters,
            "entity_character_error_rate": sum(row["entity_edits"] for row in rows) / entity_characters,
            "entity_exact_text_recall": sum(row["entity_exact"] for row in rows) / count,
            "per_image": rows}


def ocr_markdown(report):
    lines = ["# Sentetik OCR ve Hassas Metin Değerlendirmesi", "",
             f"Motor: {report['engine']}; görüntü: {report['image_count']}; hassas bölge: {report['reference_count']}.",
             ("Gerçek OCR motoru kullanılmıştır; referans metin tespit fonksiyonuna verilmez." if report["real_ocr"]
              else "Bu çalışma mock/özel motor kullanır; gerçek OCR başarısı olarak sunulamaz."),
             "Yalnızca yapay, hiçbir gerçek kayıttan alınmayan test belgeleri kullanılmıştır.",
             "Sayıların bir kişiye atanmadığı garanti edilemez; kontrol basamağı kimlik/sahiplik doğrulamaz.",
             "E-posta örnekleri ayrılmış example.invalid alanını kullanır; numaralar aranmaz/sorgulanmaz.",
             "Koordinat eşleştirmesi sınıf bazında bire bir ve IoU ≥ 0,50'dir; IoU yalnızca TP çiftlerindedir.",
             "Bu küçük sentetik küme gerçek belgelere genellenemez; önce/sonra ve ayar karşılaştırması compare_sensitive_text.py içindedir.", "",
             "| Akış | TP | FP | FN | Precision | Recall | Ort. IoU |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    actual_title = "Gerçek OCR + sınıflandırma" if report["real_ocr"] else "Mock/özel motor + sınıflandırma"
    for key, title in (("actual", actual_title), ("ideal_text_only", "İdeal referans metni; OCR YOK")):
        result = report[key]["overall"]
        precision = "tanımsız" if result["precision"] is None else f"%{result['precision'] * 100:.2f}"
        recall = "tanımsız" if result["recall"] is None else f"%{result['recall'] * 100:.2f}"
        iou = "tanımsız" if result["mean_matched_iou"] is None else f"{result['mean_matched_iou']:.5f}"
        lines.append(f"| {title} | {result['tp']} | {result['fp']} | {result['fn']} | {precision} | {recall} | {iou} |")
    lines.extend(["", "İdeal metin satırı bir OCR başarısı değildir; yalnızca sınıflandırma/koordinat mantığı kontrolüdür.",
                  f"Sayfa metni CER: %{report['page_character_error_rate'] * 100:.2f}.",
                  f"Hassas alan metni CER: %{report['entity_character_error_rate'] * 100:.2f}.",
                  f"Hassas alan metninin tam kurtarılma oranı: %{report['entity_exact_text_recall'] * 100:.2f}.",
                  "CER Levenshtein uzaklığı / referans karakter sayısıdır; sayfada boşluklar teke indirilir, harf büyüklüğü korunur.",
                  "Alan metni ölçümünde gerçek kutudaki OCR kelime merkezleri seçilir; sayılarda ayraçlar, e-postada boşluklar kaldırılır.",
                  "Ham OCR metni ve numaralar bu rapora yazılmaz. Ayrıntılı yöntem: [OCR belgesi](ocr.md).", "",
                  f"| Sınıf ({'gerçek OCR' if report['real_ocr'] else 'mock/özel motor'}) | TP | FP | FN |",
                  "| --- | ---: | ---: | ---: |"])
    for label, result in report["actual"]["per_label"].items():
        lines.append(f"| {label} | {result['tp']} | {result['fp']} | {result['fn']} |")
    lines.extend(["", "| Görüntü | Gerçek bölge | TP | FP | FN |", "| --- | ---: | ---: | ---: | ---: |"])
    for row in report["per_image"]:
        counts = [sum(row["actual"][label][key] for label in LABELS) for key in ("tp", "fp", "fn")]
        lines.append(f"| {row['image']} | {row['reference_count']} | {counts[0]} | {counts[1]} | {counts[2]} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    setup_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--visualize", action="store_true")
    parser.add_argument("--json", action="store_true", help="Metin içermeyen ölçümleri JSON olarak yaz.")
    args = parser.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory(prefix="aes-ocr-visuals-") as folder:
            report = evaluate_synthetic_ocr(visualization_dir=folder if args.visualize else None)
            text = ocr_markdown(report)
            if args.markdown:
                args.markdown.write_text(text, encoding="utf-8")
            print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else text)
    except OCREngineError as error:
        parser.exit(4, f"OCR değerlendirmesi başarısız: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
