"""Plaka tespitini yalnızca license-plate etiketleriyle değerlendirir."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

import cv2

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from experiments.evaluate_face_detection import match_boxes
from src.console import setup_console
from src.image_io import ImageFormatError, load_image, save_png
from src.plates import (PLATE_INPUT_SIZE, PLATE_MODEL_PATH, PLATE_MODEL_SHA256,
                        PLATE_NMS_THRESHOLD, PLATE_SCORE_THRESHOLD, PlateDetectionError, PlateDetector)


def _draw_evaluation(image, predictions, ground_truth, matches):
    image = image.copy()
    matched_truth = {match["ground_truth_index"] for match in matches}
    matched_predictions = {match["prediction_index"] for match in matches}
    for index, (x, y, w, h) in enumerate(ground_truth):
        color = (0, 180, 0) if index in matched_truth else (0, 0, 255)
        cv2.rectangle(image, (x, y), (x + w - 1, y + h - 1), color, 1)
    for index, (x, y, w, h) in enumerate(predictions):
        color = (255, 0, 0) if index in matched_predictions else (0, 255, 255)
        cv2.rectangle(image, (x, y), (x + w - 1, y + h - 1), color, 2)
    return image


def evaluate_plates(selected_dir, iou_threshold=0.5, visualization_dir=None, *,
                    model_path=PLATE_MODEL_PATH, score_threshold=PLATE_SCORE_THRESHOLD,
                    nms_threshold=PLATE_NMS_THRESHOLD):
    """Negatif görüntüleri de sayar; gerçek etiketler tespit fonksiyonuna verilmez."""
    match_boxes([], [], iou_threshold)
    selected_dir = Path(selected_dir)
    labels = json.loads((selected_dir / "labels.json").read_text(encoding="utf-8"))
    if not isinstance(labels, dict) or not labels:
        raise ValueError("Etiket dosyası boş veya geçersiz.")
    detector = PlateDetector(model_path=model_path, score_threshold=score_threshold,
                             nms_threshold=nms_threshold)
    rows, all_ious = [], []
    for filename, entry in labels.items():
        image = load_image(selected_dir / filename, cv2.IMREAD_COLOR)
        height, width = image.shape[:2]
        if entry["size"] != [width, height]:
            raise ValueError(f"Görüntü ve etiket boyutları uyuşmuyor: {filename}")
        # Veri setinin license-plate adı, ortak API'nin plate sınıfıyla eşleştirilir.
        ground_truth = [record["bbox"] for record in entry["boxes"] if record["label"] == "license-plate"]
        for box in ground_truth:
            if not isinstance(box, list) or len(box) != 4 or any(type(n) is not int for n in box):
                raise ValueError(f"Geçersiz plaka etiketi: {filename}")
            x, y, w, h = box
            if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
                raise ValueError(f"Sınır dışı plaka etiketi: {filename}")
        regions = detector.detect(image)
        if any(region["label"] != "plate" for region in regions):
            raise ValueError("Plaka dedektörü beklenmeyen bir sınıf döndürdü.")
        predictions = [region["bbox"] for region in regions]
        matches = match_boxes(predictions, ground_truth, iou_threshold)
        tp = len(matches)
        rows.append({"image": filename, "ground_truth_count": len(ground_truth),
                     "predictions": predictions, "matches": matches,
                     "tp": tp, "fp": len(predictions) - tp, "fn": len(ground_truth) - tp})
        all_ious.extend(match["iou"] for match in matches)
        if visualization_dir is not None:
            save_png(_draw_evaluation(image, predictions, ground_truth, matches),
                     Path(visualization_dir) / filename)
    tp, fp, fn = (sum(row[key] for row in rows) for key in ("tp", "fp", "fn"))
    return {"model": PLATE_MODEL_PATH.name, "model_sha256": PLATE_MODEL_SHA256,
            "opencv_version": cv2.__version__, "input_size": list(PLATE_INPUT_SIZE),
            "score_threshold": score_threshold, "nms_threshold": nms_threshold,
            "iou_threshold": iou_threshold, "matching": "maximum_cardinality_one_to_one",
            "image_count": len(rows), "ground_truth_count": tp + fn, "prediction_count": tp + fp,
            "tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "mean_matched_iou": sum(all_ious) / len(all_ious) if all_ious else None,
            "per_image": rows}


def plate_markdown(report):
    """Özet metrikleri ve tüm görüntülerin sonuçlarını Markdown olarak üretir."""
    def metric(name, percent=False):
        value = report[name]
        if value is None:
            return "tanımsız"
        return f"%{value * 100:.2f}" if percent else f"{value:.5f}"

    lines = ["# Otomatik Plaka Tespiti Sonuçları", "",
             f"Model: `{report['model']}`; OpenCV: {report['opencv_version']}.",
             f"Giriş: {report['input_size']}; skor eşiği: {report['score_threshold']}; "
             f"NMS eşiği: {report['nms_threshold']}; IoU eşleştirme eşiği: {report['iou_threshold']}.",
             f"SHA-256: `{report['model_sha256']}`.", "",
             "Yalnızca license-plate etiketleri sayılır; yüz etiketleri hariçtir. Eşleştirme bire birdir.",
             "Negatif görüntülerdeki tespitler FP sayılır. Ortalama IoU yalnızca eşleşen çiftler içindir.",
             "Varsayılan eşikler değerlendirme öncesinde sabitlenmiştir; bu betik etiketlerle ayar taraması yapmaz.",
             f"{report['image_count']} görüntü ve {report['ground_truth_count']} plaka küçük bir örneklemdir; "
             "sonuçlar genellenebilir doğruluk garantisi değildir.",
             "Modelin eğitim verisiyle bu örneklemin kesişmediği doğrulanamamıştır.",
             "Tespitler otomatik şifrelenmez; kullanıcı kontrolü ve manuel düzeltme gerekir.",
             "Kaynak, lisans ve yöntem: [model belgesi](../models/plate/README.md).", "",
             "| Görüntü | Gerçek plaka | Tespit | TP | FP | FN | Precision | Recall | Ort. IoU |",
             "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
             f"| {report['image_count']} | {report['ground_truth_count']} | {report['prediction_count']} "
             f"| {report['tp']} | {report['fp']} | {report['fn']} | {metric('precision', True)} "
             f"| {metric('recall', True)} | {metric('mean_matched_iou')} |", "",
             "| Görüntü | Gerçek plaka | TP | FP | FN |", "| --- | ---: | ---: | ---: | ---: |"]
    lines.extend(f"| {row['image']} | {row['ground_truth_count']} | {row['tp']} | {row['fp']} | {row['fn']} |"
                 for row in report["per_image"])
    return "\n".join(lines) + "\n"


def main(argv=None):
    setup_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selected-dir", type=Path, default=PROJECT_ROOT / "images/selected")
    parser.add_argument("--model", type=Path, default=PLATE_MODEL_PATH)
    parser.add_argument("--score-threshold", type=float, default=PLATE_SCORE_THRESHOLD)
    parser.add_argument("--nms-threshold", type=float, default=PLATE_NMS_THRESHOLD)
    parser.add_argument("--visualize", action="store_true", help="Görselleri geçici dizinde üret ve temizle.")
    parser.add_argument("--markdown", type=Path, help="Raporu açıkça belirtilen Markdown yoluna yaz.")
    parser.add_argument("--json", action="store_true", help="Ayrıntılı sonucu standart çıktıya JSON olarak yaz.")
    args = parser.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory(prefix="aes-plate-evaluation-") as folder:
            report = evaluate_plates(args.selected_dir, visualization_dir=folder if args.visualize else None,
                                      model_path=args.model, score_threshold=args.score_threshold,
                                      nms_threshold=args.nms_threshold)
            table = plate_markdown(report)
            if args.markdown:
                args.markdown.write_text(table, encoding="utf-8")
            print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else table)
    except (PlateDetectionError, ImageFormatError, OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(4, f"Plaka değerlendirmesi başarısız: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
