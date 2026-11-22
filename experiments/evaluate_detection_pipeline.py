"""Birleşik yüz ve plaka tespitini farklı kenar paylarıyla ölçer."""

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from experiments.evaluate_face_detection import match_boxes
from src.console import setup_console
from src.crypto_core import clip_box
from src.detection import detect_sensitive_regions_detailed, prepare_regions
from src.image_io import ImageFormatError, load_image

PADDINGS = (0, 0.1, 0.2, 0.3)
LABELS = {"face": "face", "plate": "license-plate"}
IOU_THRESHOLD = 0.5


def box_coverage(truth, predictions):
    """Gerçek kutu içinde en az bir tespitin kapladığı alan oranını hesaplar."""
    x, y, width, height = truth
    intersections = []
    for px, py, pw, ph in predictions:
        left, top = max(x, px), max(y, py)
        right, bottom = min(x + width, px + pw), min(y + height, py + ph)
        if left < right and top < bottom:
            intersections.append((left, top, right, bottom))

    return _union_area(intersections) / (width * height)


def _union_area(rectangles):
    # Her dikey şeritte y aralıklarını birleştirerek ortak alanı bir kez say.
    edges = sorted({edge for left, _, right, _ in rectangles for edge in (left, right)})
    area = 0
    for start, end in zip(edges, edges[1:]):
        intervals = sorted((top, bottom) for left, top, right, bottom in rectangles if left <= start and end <= right)
        upper = float("-inf")
        for top, bottom in intervals:
            area += (end - start) * max(0, bottom - max(top, upper))
            upper = max(upper, bottom)
    return area


def _covered_area(predictions):
    return _union_area([(x, y, x + w, y + h) for x, y, w, h in predictions])


def coverage_metrics(fractions, encrypted_area, reference_area):
    """Kutu başına kapsama oranlarını ve şifrelenen alan maliyetini özetler."""
    detected = [fraction for fraction in fractions if fraction > 0]
    total = sum(fractions)
    return {"mean_coverage": total / len(fractions) if fractions else None,
            "mean_coverage_detected": total / len(detected) if detected else None,
            "fully_covered_ratio": sum(value >= 0.9 for value in fractions) / len(fractions) if fractions else None,
            "covered_area_overhead": encrypted_area / reference_area if reference_area else None}


def evaluate_pipeline(selected_dir):
    """Görüntü başına bir çıkarım yapar ve aynı ham kutulardan dört ayarı ölçer."""
    selected_dir = Path(selected_dir)
    labels = json.loads((selected_dir / "labels.json").read_text(encoding="utf-8"))
    if not isinstance(labels, dict) or not labels:
        raise ValueError("Etiket dosyası boş veya geçersiz.")
    classes = (*LABELS, "all")
    raw = {label: dict(tp=0, fp=0, fn=0, iou_sum=0.0) for label in LABELS}
    coverage = {padding: {label: [] for label in classes} for padding in PADDINGS}
    encrypted_areas = {padding: dict.fromkeys(classes, 0) for padding in PADDINGS}
    reference_areas = dict.fromkeys(classes, 0)
    inference_ms, model_load_ms = {}, {}

    for filename, entry in labels.items():
        image = load_image(selected_dir / filename)
        height, width = image.shape[:2]
        if entry["size"] != [width, height]:
            raise ValueError(f"Görüntü ve etiket boyutları uyuşmuyor: {filename}")
        references = {label: [record["bbox"] for record in entry["boxes"] if record["label"] == original]
                      for label, original in LABELS.items()}
        if any(clip_box(box, width, height) != box for boxes in references.values() for box in boxes):
            raise ValueError(f"Geçersiz veya sınır dışı etiket kutusu: {filename}")

        result = detect_sensitive_regions_detailed(image, enable=LABELS, padding=0)
        if result.warnings:
            raise ValueError(f"{filename}: {' '.join(result.warnings)} Ölçüm tamamlanamadı.")
        model_load_ms.update(result.model_load_ms)
        for source, elapsed in result.timings_ms.items():
            inference_ms[source] = inference_ms.get(source, 0.0) + elapsed

        for label, truths in references.items():
            predictions = [region["bbox"] for region in result.raw_regions if region["label"] == label]
            matches = match_boxes(predictions, truths, IOU_THRESHOLD)
            metrics = raw[label]
            metrics["tp"] += len(matches)
            metrics["fp"] += len(predictions) - len(matches)
            metrics["fn"] += len(truths) - len(matches)
            metrics["iou_sum"] += sum(match["iou"] for match in matches)
            area = sum(w * h for _, _, w, h in truths)
            reference_areas[label] += area
            reference_areas["all"] += area

        for padding in PADDINGS:
            regions = result.regions if padding == 0 else prepare_regions(result.raw_regions, image.shape, padding)
            all_predictions = [region["bbox"] for region in regions]
            encrypted_areas[padding]["all"] += _covered_area(all_predictions)
            for label, truths in references.items():
                predictions = [region["bbox"] for region in regions if region["label"] == label]
                encrypted_areas[padding][label] += _covered_area(predictions)
                coverage[padding][label].extend(box_coverage(truth, predictions) for truth in truths)
                coverage[padding]["all"].extend(box_coverage(truth, all_predictions) for truth in truths)

    for metrics in raw.values():
        tp, fp, fn = (metrics[key] for key in ("tp", "fp", "fn"))
        iou_sum = metrics.pop("iou_sum")
        metrics["precision"] = tp / (tp + fp) if tp + fp else None
        metrics["recall"] = tp / (tp + fn) if tp + fn else None
        metrics["mean_matched_iou"] = iou_sum / tp if tp else None
    rows = [{"padding": padding, "classes": {
        label: coverage_metrics(coverage[padding][label], encrypted_areas[padding][label], reference_areas[label])
        for label in classes}} for padding in PADDINGS]
    recommendation = _recommend_padding(rows)
    return {"image_count": len(labels), "iou_threshold": IOU_THRESHOLD, "face_method": "yunet",
            "raw_detection": raw, "results": rows, "recommended_padding": recommendation,
            "model_load_ms": model_load_ms,
            "mean_inference_ms": {source: elapsed / len(labels) for source, elapsed in inference_ms.items()}}


def _recommend_padding(rows):
    scores = [(row["padding"], row["classes"]["all"]) for row in rows]
    if scores[0][1]["fully_covered_ratio"] is None:
        return None
    best = max(metrics["fully_covered_ratio"] for _, metrics in scores)
    return min((metrics["covered_area_overhead"], padding) for padding, metrics in scores
               if metrics["fully_covered_ratio"] >= best - 0.01)[1]


def report_markdown(report):
    """Konsol ve Markdown dosyası için aynı tabloları oluşturur."""
    def percent(value):
        return "—" if value is None else f"%{value * 100:.2f}"

    lines = ["# Birleşik Tespit Akışı Sonuçları", "",
             f"Görüntü sayısı: {report['image_count']}. Bire bir IoU eşleştirme eşiği: {report['iou_threshold']:.2f}.",
             "Kenar payı hassas alanın daha büyük bölümünü kaplarken kutuların birleşim alanını büyüterek IoU değerini düşürebilir. Bu nedenle eşleşme metrikleri ve ortalama IoU, kenar payı ve birleştirme öncesindeki ham kutulardan bir kez hesaplanır. Kenar payının etkisi ayrı kapsama tablosunda gösterilir.", "",
             "Gizlilik açısından recall ve kapsama, hassas alanları açıkta bırakmamak için precision’dan daha önemlidir.", "",
             "| Sınıf | TP | FP | FN | Precision | Recall | Ort. IoU |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for label, metrics in report["raw_detection"].items():
        lines.append(f"| {label} | {metrics['tp']} | {metrics['fp']} | {metrics['fn']} | "
                     f"{percent(metrics['precision'])} | {percent(metrics['recall'])} | {percent(metrics['mean_matched_iou'])} |")
    lines.extend(["", "Sınıf satırları aynı sınıftaki kutuları kullanır. Toplam satırı iki sınıfın tespit birleşimini kullanır. "
                  "Alan oranı, şifrelenen benzersiz piksel alanının gerçek kutuların alan toplamına bölümüdür.", "",
                  "| Kenar payı | Sınıf | Ort. kapsama | Örtüşenlerde ort. kapsama | En az %90 kapsanan | Alan oranı |",
                  "| ---: | --- | ---: | ---: | ---: | ---: |"])
    for row in report["results"]:
        for label, metrics in row["classes"].items():
            name = "toplam" if label == "all" else label
            lines.append(f"| {row['padding']:.1f} | {name} | {percent(metrics['mean_coverage'])} | "
                         f"{percent(metrics['mean_coverage_detected'])} | {percent(metrics['fully_covered_ratio'])} | "
                         f"{percent(metrics['covered_area_overhead'])} |")
    recommended = report["recommended_padding"]
    lines.extend(["", f"Önerilen varsayılan kenar payı **{percent(recommended)}**. "
                  "Toplamda en iyi %90 kapsama oranının bir yüzde puanı içinde kalan ayarlar arasından en düşük alan maliyeti seçilir. "
                  "Alan maliyeti eşitse daha küçük kenar payı seçilir.", "",
                  "| Süre | Toplam (ms) | YuNet (ms) | YOLOX (ms) |",
                  "| --- | ---: | ---: | ---: |"])
    for title, key in (("Model yükleme (bir kez)", "model_load_ms"),
                       ("Çıkarım (görüntü başına)", "mean_inference_ms")):
        times = report[key]
        lines.append(f"| {title} | {sum(times.values()):.2f} | {times.get('yunet', 0):.2f} | {times.get('yolox', 0):.2f} |")
    return "\n".join(lines) + "\n"


def main():
    """Ölçümü tamamlar ve JSON ile Markdown raporlarını yazar."""
    setup_console()
    try:
        report = evaluate_pipeline(PROJECT_ROOT / "images/selected")
        markdown = report_markdown(report)
        json_path = PROJECT_ROOT / "output/detection_pipeline_eval.json"
        markdown_path = PROJECT_ROOT / "docs/detection_pipeline_results.md"
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        markdown_path.write_text(markdown, encoding="utf-8")
    except (ImageFormatError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"Ölçüm hatası: {error}")
        return 1
    print(markdown, end="")
    print(f"JSON: {json_path}\nMarkdown: {markdown_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
