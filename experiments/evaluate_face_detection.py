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
from src.yunet import (YUNET_MODEL_PATH, YUNET_MODEL_SHA256, YUNET_INPUT_SIZE,
                       YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD, YUNET_TOP_K,
                       FaceDetectionError, YuNetDetector)

# Sonuçlara bakılarak en iyi ayarı seçmek yerine önceden belirlenen küçük karşılaştırma.
YUNET_COMPARISON_CONFIGURATIONS = (((640, 640), 0.6), ((640, 640), 0.9),
                                  ((1280, 1280), 0.6), ((1280, 1280), 0.9))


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


def evaluate_dataset(selected_dir, iou_threshold=0.5, visualization_dir=None, *,
                     method="haar", input_size=YUNET_INPUT_SIZE,
                     score_threshold=YUNET_SCORE_THRESHOLD, nms_threshold=YUNET_NMS_THRESHOLD,
                     model_path=YUNET_MODEL_PATH):
    """Tüm görüntüleri değerlendirir; plaka etiketlerini yüz hesabına katmaz."""
    match_boxes([], [], iou_threshold)
    selected_dir = Path(selected_dir)
    labels = json.loads((selected_dir / "labels.json").read_text(encoding="utf-8"))
    if not isinstance(labels, dict) or not labels:
        raise ValueError("Etiket dosyası boş veya geçersiz.")
    if method == "haar":
        detect = detect_faces
        model_name = FACE_CASCADE_NAME
        parameters = DETECTION_PARAMETERS
    elif method == "yunet":
        detector = YuNetDetector(model_path=model_path, input_size=input_size,
                                 score_threshold=score_threshold, nms_threshold=nms_threshold)
        detect = detector.detect
        model_name = Path(model_path).name
        parameters = {"input_size": list(input_size), "score_threshold": score_threshold,
                      "nms_threshold": nms_threshold, "top_k": YUNET_TOP_K,
                      "backend": "OpenCV", "target": "CPU", "model_sha256": YUNET_MODEL_SHA256}
    else:
        raise ValueError("Tespit yöntemi haar veya yunet olmalıdır.")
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
            predictions = [region["bbox"] for region in detect(image)]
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
    return {"method": method, "opencv_version": cv2.__version__, "model": model_name,
            "parameters": parameters, "equalize_histogram": method == "haar",
            "duplicate_iou_threshold": DUPLICATE_IOU_THRESHOLD if method == "haar" else None,
            "matching": "maximum_cardinality_one_to_one", "iou_threshold": iou_threshold,
            "image_count": len(rows), "ground_truth_count": tp + fn,
            "prediction_count": tp + fp, "tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "mean_matched_iou": sum(all_ious) / len(all_ious) if all_ious else None,
            "per_image": rows}


def compare_detectors(selected_dir, iou_threshold=0.5, visualization_dir=None, *, model_path=YUNET_MODEL_PATH):
    """Haar ve önceden belirlenen dört YuNet ayarını aynı kurallarla değerlendirir."""
    folder = Path(visualization_dir) if visualization_dir is not None else None
    reports = [evaluate_dataset(selected_dir, iou_threshold, folder / "haar" if folder else None)]
    for input_size, score_threshold in YUNET_COMPARISON_CONFIGURATIONS:
        name = f"yunet_{input_size[0]}_{score_threshold}"
        reports.append(evaluate_dataset(
            selected_dir, iou_threshold, folder / name if folder else None, method="yunet",
            input_size=input_size, score_threshold=score_threshold, model_path=model_path))
    return reports


def comparison_markdown(reports):
    """Özet ve görüntü bazında sonuçları ayrı bir Markdown tabloya dönüştürür."""
    lines = ["# Haar ve YuNet Karşılaştırması", "",
             f"IoU ≥ {reports[0]['iou_threshold']:.2f}, en fazla sayıda bire bir eşleşme; yalnızca yüz etiketleri.",
             f"Görüntü: {reports[0]['image_count']}; gerçek yüz: {reports[0]['ground_truth_count']}; "
             f"OpenCV: {reports[0]['opencv_version']}.",
             "Ort. IoU yalnızca eşleşmiş çiftler üzerinden hesaplanır.", "",
             "640/1280 giriş boyutu ve 0,60/0,90 skor eşikleri sonuçlara bakılmadan önce belirlenmiştir.",
             "Varsayılan YuNet ayarı 640×640 ve 0,60'tır; 1280 sonuçları keşif amaçlıdır.",
             "Bu veri setinden en iyi ayarı seçmek bağımsız doğrulama sayılmaz; ayrı doğrulama kümesi yoktur.",
             "Otomatik şifreleme yapılmaz; kullanıcı kontrolü ve manuel düzeltme arayüzü bu aşamada yoktur.",
             "Model kaynağı, sabit commit ve MIT lisansı: [models/README.md](../models/README.md).", "",
             "| Yöntem | Giriş | Skor eşiği | TP | FP | FN | Precision | Recall | Ort. IoU |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for report in reports:
        parameters = report["parameters"]
        size = "özgün" if report["method"] == "haar" else "×".join(map(str, parameters["input_size"]))
        score = "—" if report["method"] == "haar" else str(parameters["score_threshold"])
        precision = "tanımsız" if report["precision"] is None else f"%{report['precision'] * 100:.2f}"
        recall = "tanımsız" if report["recall"] is None else f"%{report['recall'] * 100:.2f}"
        iou = "tanımsız" if report["mean_matched_iou"] is None else f"{report['mean_matched_iou']:.5f}"
        lines.append(f"| {report['method']} | {size} | {score} | {report['tp']} | {report['fp']} "
                     f"| {report['fn']} | {precision} | {recall} | {iou} |")
    for report in reports:
        lines.extend(["", f"## {report['method']} — {json.dumps(report['parameters'], ensure_ascii=False)}", "",
                      "| Görüntü | Gerçek yüz | TP | FP | FN |", "| --- | ---: | ---: | ---: | ---: |"])
        lines.extend(f"| {row['image']} | {row['ground_truth_count']} | {row['tp']} | {row['fp']} | {row['fn']} |"
                     for row in report["per_image"])
    return "\n".join(lines) + "\n"


def main(argv=None):
    setup_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selected-dir", type=Path, default=PROJECT_ROOT / "images/selected")
    parser.add_argument("--iou-threshold", type=float, default=0.5)
    parser.add_argument("--visualize", action="store_true", help="Görselleri geçici klasörde üretip temizle.")
    parser.add_argument("--json", action="store_true", help="Ayrıntılı sonucu JSON olarak standart çıktıya yaz.")
    parser.add_argument("--method", choices=("haar", "yunet", "compare"), default="haar")
    parser.add_argument("--input-size", type=int, default=YUNET_INPUT_SIZE[0])
    parser.add_argument("--score-threshold", type=float, default=YUNET_SCORE_THRESHOLD)
    parser.add_argument("--model", type=Path, default=YUNET_MODEL_PATH)
    parser.add_argument("--markdown", type=Path, help="Karşılaştırma tablosunu belirtilen Markdown dosyasına yaz.")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="aes-face-evaluation-") as folder:
        visualization_dir = folder if args.visualize else None
        if args.method == "compare":
            reports = compare_detectors(args.selected_dir, args.iou_threshold, visualization_dir,
                                         model_path=args.model)
            table = comparison_markdown(reports)
            if args.markdown:
                args.markdown.write_text(table, encoding="utf-8")
            print(json.dumps(reports, ensure_ascii=False, indent=2) if args.json else table)
            return 0
        if args.markdown:
            parser.error("--markdown yalnızca --method compare ile kullanılabilir.")
        report = evaluate_dataset(args.selected_dir, args.iou_threshold, visualization_dir,
                                  method=args.method, input_size=(args.input_size, args.input_size),
                                  score_threshold=args.score_threshold, model_path=args.model)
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
    try:
        raise SystemExit(main())
    except FaceDetectionError as error:
        raise SystemExit(f"Yüz tespiti hatası: {error}") from error
