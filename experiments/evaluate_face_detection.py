"""Yüz tespitini yalnızca gerçek yüz etiketleriyle, bire bir IoU eşleşmesiyle ölçer."""

import argparse
import json
import math
import sys
import tempfile
import warnings
from pathlib import Path

import cv2

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.console import setup_console
from src.image_io import load_image, save_png
from src.roi import (DETECTION_PARAMETERS, DUPLICATE_IOU_THRESHOLD, FACE_CASCADE_NAME,
                     box_iou, detect_faces)


def match_boxes(predictions, ground_truth, iou_threshold=0.5):
    """Eşik üzerindeki kutular için en çok sayıda bire bir eşleşmeyi bulur.

    Güven puanı olmayan dedektörde, açgözlü eşleştirmenin TP sayısını gereksiz
    azaltmaması için artırıcı yol kullanılır. Eşit seçeneklerde sıra sabittir.
    """
    if isinstance(iou_threshold, bool) or not math.isfinite(iou_threshold) or not 0 < iou_threshold <= 1:
        raise ValueError("IoU eşiği 0'dan büyük ve 1'e eşit veya küçük olmalıdır.")
    edges = []
    for prediction in predictions:
        candidates = [(box_iou(prediction, truth), index) for index, truth in enumerate(ground_truth)]
        edges.append([index for iou, index in sorted(candidates, key=lambda item: (-item[0], item[1]))
                      if iou >= iou_threshold])
    owners = {}

    def assign(prediction_index, visited):
        for truth_index in edges[prediction_index]:
            if truth_index in visited:
                continue
            visited.add(truth_index)
            if truth_index not in owners or assign(owners[truth_index], visited):
                owners[truth_index] = prediction_index
                return True
        return False

    for index in range(len(predictions)):
        assign(index, set())
    return [{"prediction_index": prediction_index, "ground_truth_index": truth_index,
             "iou": box_iou(predictions[prediction_index], ground_truth[truth_index])}
            for truth_index, prediction_index in sorted(owners.items())]


def _draw_evaluation(image, predictions, ground_truth, matches):
    """Kaçırılan yüzleri kırmızı, yanlış tespitleri sarı kutuyla gösterir."""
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


def evaluate_dataset(selected_dir, iou_threshold=0.5, visualization_dir=None):
    """Tüm görüntüleri değerlendirir; plaka etiketlerini yüz hesabına katmaz."""
    match_boxes([], [], iou_threshold)
    selected_dir = Path(selected_dir)
    labels = json.loads((selected_dir / "labels.json").read_text(encoding="utf-8"))
    if not isinstance(labels, dict) or not labels:
        raise ValueError("Etiket dosyası boş veya geçersiz.")
    rows = []
    all_ious = []
    for filename, entry in labels.items():
        image = load_image(selected_dir / filename, cv2.IMREAD_COLOR)
        height, width = image.shape[:2]
        if entry["size"] != [width, height]:
            raise ValueError(f"Görüntü ve etiket boyutları uyuşmuyor: {filename}")
        ground_truth = [record["bbox"] for record in entry["boxes"] if record["label"] == "face"]
        for box in ground_truth:
            if (not isinstance(box, list) or len(box) != 4
                    or any(type(n) is not int for n in box)):
                raise ValueError(f"Geçersiz yüz etiketi: {filename}")
            x, y, w, h = box
            if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
                raise ValueError(f"Sınır dışı yüz etiketi: {filename}")
        # Model hatasını sıfır tespit gibi raporlamaz; değerlendirme başarısız olur.
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            predictions = [region["bbox"] for region in detect_faces(image)]
        matches = match_boxes(predictions, ground_truth, iou_threshold)
        true_positives = len(matches)
        rows.append({"image": filename, "ground_truth_count": len(ground_truth),
                     "predictions": predictions, "matches": matches,
                     "tp": true_positives, "fp": len(predictions) - true_positives,
                     "fn": len(ground_truth) - true_positives})
        all_ious.extend(match["iou"] for match in matches)
        if visualization_dir is not None:
            annotated = _draw_evaluation(image, predictions, ground_truth, matches)
            save_png(annotated, Path(visualization_dir) / filename)
    tp = sum(row["tp"] for row in rows)
    fp = sum(row["fp"] for row in rows)
    fn = sum(row["fn"] for row in rows)
    return {"opencv_version": cv2.__version__, "model": FACE_CASCADE_NAME,
            "parameters": DETECTION_PARAMETERS, "equalize_histogram": True,
            "duplicate_iou_threshold": DUPLICATE_IOU_THRESHOLD,
            "matching": "maximum_cardinality_one_to_one", "iou_threshold": iou_threshold,
            "image_count": len(rows), "ground_truth_count": tp + fn,
            "prediction_count": tp + fp, "tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "mean_matched_iou": sum(all_ious) / len(all_ious) if all_ious else None,
            "per_image": rows}


def main(argv=None):
    setup_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selected-dir", type=Path, default=PROJECT_ROOT / "images/selected")
    parser.add_argument("--iou-threshold", type=float, default=0.5)
    parser.add_argument("--visualize", action="store_true", help="Görselleri geçici klasörde üretip temizle.")
    parser.add_argument("--json", action="store_true", help="Ayrıntılı sonucu JSON olarak standart çıktıya yaz.")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="aes-face-evaluation-") as folder:
        report = evaluate_dataset(args.selected_dir, args.iou_threshold,
                                  folder if args.visualize else None)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print("Görüntü          Gerçek yüz    TP    FP    FN")
            for row in report["per_image"]:
                print(f"{row['image']:<16} {row['ground_truth_count']:>9} "
                      f"{row['tp']:>5} {row['fp']:>5} {row['fn']:>5}")
            print(f"IoU eşiği: {report['iou_threshold']}; TP: {report['tp']}; "
                  f"FP: {report['fp']}; FN: {report['fn']}")
            for name in ("precision", "recall", "mean_matched_iou"):
                value = report[name]
                print(f"{name}: {value:.6f}" if value is not None else f"{name}: tanımsız")
        if args.visualize:
            print("Geçici değerlendirme görselleri üretildi ve işlem sonunda temizlenecek.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
