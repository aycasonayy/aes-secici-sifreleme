"""Eski/yeni OCR'yi üç ayrı geçici sentetik kümede, metin loglamadan karşılaştırır."""

import argparse
import sys
import tempfile
from functools import partial
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from experiments.evaluate_sensitive_text import evaluate_synthetic_ocr, _literal
from experiments.synthetic_ocr_data import create_synthetic_dataset
from experiments.synthetic_ocr_holdout import create_holdout_dataset
from src.console import setup_console
from src.image_io import load_image
from src.ocr import TesseractOCR, classify_sensitive_words
from src.roi import box_iou

LEGACY_CLASSIFIER = partial(classify_sensitive_words, repair=False)


def legacy_engine(**options):
    return TesseractOCR(profile="fast", recover=False, **options)


def diagnose_original_failures():
    """Sadece sentetik referanslarla birincil hata türünü belirler; ham metin döndürmez."""
    engine = legacy_engine()
    failures = []
    with tempfile.TemporaryDirectory(prefix="aes-ocr-diagnosis-") as folder:
        labels = create_synthetic_dataset(folder)
        for filename, reference in labels.items():
            image = load_image(Path(folder) / "images" / filename)
            words = engine.read_words(image)
            predictions = LEGACY_CLASSIFIER(words, image.shape)
            for entity in reference["entities"]:
                overlaps = [box_iou(region["bbox"], entity["bbox"]) for region in predictions
                            if region["label"] == entity["label"]]
                if overlaps and max(overlaps) >= 0.5:
                    continue
                x, y, w, h = entity["bbox"]
                selected = [word for word in words if x <= word.bbox[0]+word.bbox[2]/2 <= x+w
                            and y <= word.bbox[1]+word.bbox[3]/2 <= y+h]
                observed = " ".join(word.text for word in selected)
                exact = _literal(observed, entity["label"]) == _literal(entity["display_text"], entity["label"])
                if not exact:
                    category = "OCR tanıma"
                elif overlaps and max(overlaps) > 0:
                    category = "Koordinat/IoU"
                elif any(region["label"] == entity["label"] for region in LEGACY_CLASSIFIER(selected, image.shape)):
                    category = "Kelime/satır birleştirme"
                else:
                    category = "Regex/biçim doğrulama"
                detail = ("Fazladan @" if observed.count("@") > 1 else
                          "Eksik @" if entity["label"] == "email" and "@" not in observed else
                          "Rakam/işaret tanıma hatası")
                failures.append({"image": filename, "label": entity["label"], "category": category,
                                 "detail": detail, "split_words": len(selected) > 1})
    return failures


def compare_profiles(include_candidates=False):
    """Üretim ayarları sabittir; son doğrulama kümesine göre seçenek seçilmez."""
    reports = {}
    for name, factory in (("İlk 12 (geliştirme)", create_synthetic_dataset),
                          ("Ayrı 16 (tanısal kontrol)", create_holdout_dataset),
                          ("Son 16 (doğrulama)", partial(create_holdout_dataset, validation=True))):
        before = evaluate_synthetic_ocr(legacy_engine(), dataset_factory=factory, classifier=LEGACY_CLASSIFIER)
        after = evaluate_synthetic_ocr(TesseractOCR(), dataset_factory=factory)
        reports[name] = {"before": before, "after": after}
    candidates = {}
    if include_candidates:
        for title, engine in (("Fast PSM 3", legacy_engine(psm=3)),
                              ("Fast PSM 11", legacy_engine(psm=11)),
                              ("Fast PSM 6 + Otsu", legacy_engine(preprocess="otsu")),
                              ("Fast PSM 6 + adaptif", legacy_engine(preprocess="adaptive")),
                              ("Best tüm sayfa; onarım yok", TesseractOCR(profile="best", recover=False)),
                              ("Best tüm sayfa; karakter seçenekleri", TesseractOCR(profile="best"))):
            candidates[title] = evaluate_synthetic_ocr(engine, classifier=LEGACY_CLASSIFIER)
        # Olumsuz sonuç da korunur; bu küme artık kör kontrol değildir.
        candidates["Tanısal kontrol: Best tüm sayfa"] = evaluate_synthetic_ocr(
            TesseractOCR(profile="best"), dataset_factory=create_holdout_dataset)
    return {"reports": reports, "failures": diagnose_original_failures(), "candidates": candidates}


def _row(title, result):
    precision = "—" if result["precision"] is None else f"%{100*result['precision']:.2f}"
    recall = "—" if result["recall"] is None else f"%{100*result['recall']:.2f}"
    iou = "—" if result["mean_matched_iou"] is None else f"{result['mean_matched_iou']:.5f}"
    return f"| {title} | {result['tp']} | {result['fp']} | {result['fn']} | {precision} | {recall} | {iou} |"


def comparison_markdown(comparison):
    lines = ["# OCR İyileştirmesi: Önce / Sonra", "",
             "Tesseract v5.5.3.20260724; bütün ölçümler gerçek yerel motorla yapılmıştır, mock kullanılmaz.",
             "Eski rapor değiştirilmeden [ocr_results_baseline.md](ocr_results_baseline.md) içinde korunmuştur.",
             "Eski akış: fast tur+eng, PSM 6, gri, 2×, eski sınıflandırma; yeni akış: aynı ilk geçiş + seçici best yeniden okuma.",
             "Kaynak/model hash'leri ve kurulum: [OCR modelleri](../models/ocr/README.md).", "",
             "## Ölçüm düzeni", "",
             "İlk 12 görüntü/24 alan geliştirme kümesidir. Ayrı 16 görüntü/30 alan Tahoma/Times, farklı boyut ve yerleşim kullanır.",
             "İkinci kümede tüm sayfayı best ile okumanın regresyonu görüldüğü için bu küme tanısaldır; kör test değildir.",
             "Bu bulgudan sonra ilk geçişte doğrulanan alanları koruma kararı alındı.",
             "Son 16 görüntü/30 alan farklı tohumlar, Georgia/Verdana, boyutlar ve kaydırılmış alanlarla üretildi; üretim ayarları bundan sonra değiştirilmedi.",
             "İlk son-küme ölçümünden sonra yalnızca yeniden okunan satırların metin sırasını koruma düzeltmesi yapıldı; bölge sonuçları değişmedi.",
             "Her kümede negatif belgeler vardır; bunlardaki yanlış pozitifler de sayılır. Aynı font bulunmazsa DejaVu yedeği kullanılır.",
             "Sınıf bazında bire bir IoU ≥ 0,50; ortalama IoU yalnızca eşleşen TP çiftlerindedir.",
             "Yalnızca yapay test belgeleri kullanılır; numaraların atanmadığı garanti edilmez ve hiçbir sahiplik sorgusu yapılmaz.",
             "Ham OCR/kişisel değerler rapora yazılmaz. Görüntüler ve ayrı etiket dosyaları geçici klasörlerde temizlenir.", "",
             "| Küme / akış | TP | FP | FN | Precision | Recall | Ort. IoU |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, pair in comparison["reports"].items():
        for key, title in (("before", "Önce"), ("after", "Sonra")):
            lines.append(_row(f"{name} / {title}", pair[key]["actual"]["overall"]))
    lines.extend(["", "## Sınıf bazında gerçek OCR", "",
                  "| Küme / akış / sınıf | TP | FP | FN | Precision | Recall | Ort. IoU |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for name, pair in comparison["reports"].items():
        for key, title in (("before", "Önce"), ("after", "Sonra")):
            for label, result in pair[key]["actual"]["per_label"].items():
                lines.append(_row(f"{name} / {title} / {label}", result))
    lines.extend(["", "## İlk 11 kaçırmanın analizi", "",
                  "Birincil neden referans metin ile gerçek OCR metni karşılaştırılarak atanır.",
                  "Kelime bölünmesi ek gözlemdir; tek başına birleştirme hatası sayılmaz.", "",
                  "| Görüntü | Alan | Birincil neden | Gözlem | Birden çok OCR kelimesi |",
                  "| --- | --- | --- | --- | --- |"])
    for item in comparison["failures"]:
        lines.append(f"| {item['image']} | {item['label']} | {item['category']} | {item['detail']} | {'Evet' if item['split_words'] else 'Hayır'} |")
    for category in ("OCR tanıma", "Kelime/satır birleştirme", "Regex/biçim doğrulama", "Koordinat/IoU"):
        lines.append(f"\n{category}: {sum(item['category'] == category for item in comparison['failures'])} birincil kaçırma.")
    if comparison["candidates"]:
        lines.extend(["", "## PSM / ön işleme / model denemeleri", "",
                      "Aksi belirtilmedikçe yalnızca ilk geliştirme kümesi ve eski sınıflandırma kullanılır.",
                      "PSM 7/13 satır kırpma denemesi de 13 TP, 0 FP, 11 FN verdi; tek başına çözüm olarak seçilmedi.", "",
                      "| Deneme | TP | FP | FN | Precision | Recall | Ort. IoU |",
                      "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
        for name, report in comparison["candidates"].items():
            lines.append(_row(name, report["actual"]["overall"]))
    lines.extend(["", "## Tanıma ve sınıflandırmayı ayırma", "",
                  "CER burada seçilmiş OCR metni içindir; yeni akışın native karakter-seçeneği kurtarması da bu metne dahildir.",
                  "Onarımsız Best denemesi, model etkisini karakter-seçeneği kurtarmasından ayırır. Bölge doğruluğu, metnin tam doğruluğu değildir.", "",
                  "| Küme / akış | Sayfa CER | Alan CER | Tam alan metni | İdeal metin TP/FP/FN (OCR YOK) |",
                  "| --- | ---: | ---: | ---: | --- |"])
    for name, pair in comparison["reports"].items():
        for key, title in (("before", "Önce"), ("after", "Sonra")):
            r = pair[key]
            ideal = r['ideal_text_only']['overall']
            lines.append(f"| {name} / {title} | %{100*r['page_character_error_rate']:.2f} | %{100*r['entity_character_error_rate']:.2f} | %{100*r['entity_exact_text_recall']:.2f} | {ideal['tp']}/{ideal['fp']}/{ideal['fn']} |")
    lines.extend(["", "## Kalan kaçırmalar", "", "| Küme | Görüntü | Alan | FN |", "| --- | --- | --- | ---: |"])
    for name, pair in comparison["reports"].items():
        for row in pair["after"]["per_image"]:
            for label in ("tc_id", "phone", "email"):
                if row["actual"][label]["fn"]:
                    lines.append(f"| {name} | {row['image']} | {label} | {row['actual'][label]['fn']} |")
    lines.extend(["", "## Sınırlamalar", "",
                  "Küçük, sentetik ve negatif örneği az olan kümeler gerçek belgelere genellenemez; sıfır FP garantisi yoktur.",
                  "Best modeli yaklaşık 15,4 MB ekler; ikinci tam sayfa geçişi ve en fazla dört satır yeniden okuması gecikmeyi artırır.",
                  "@/0 kurtarması sezgiseldir: iki ayrı @, yerel bölümde rakam komşuluğu ve motorun ≥%10 göreli 0 desteği gerekir; kesin karakter doğruluğu kanıtı değildir.",
                  "Eksik @ üretilmez; O/0, I/1 veya kimlik rakamları genel olarak düzeltilmez. Kimlik kontrol basamakları gevşetilmez.",
                  "Farklı satırlar ve uzak alanlar birleştirilmez. Çok yakın ayrı e-posta parçaları yanlış birleşebilir.",
                  "İlk geçişte biçimce geçerli ama yanlış tanınmış alan korunabilir. Kullanıcı onayı ve manuel düzeltme hâlâ gereklidir.",
                  "AES, metadata, CLI, yüz ve plaka modülleri değişmez; sonuçlar şifrelemeye otomatik aktarılmaz.", "",
                  "Tekrar: `.\\run.ps1 -B experiments/compare_sensitive_text.py --candidates --markdown docs/ocr_results.md`", ""])
    return "\n".join(lines)


def main():
    setup_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", action="store_true")
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args()
    report = comparison_markdown(compare_profiles(args.candidates))
    if args.markdown:
        args.markdown.write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
