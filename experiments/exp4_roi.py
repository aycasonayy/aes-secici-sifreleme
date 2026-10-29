"""Manuel seçim veya hazır etiketlerle hassas görüntü bölgelerini gösterir."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.console import setup_console

setup_console()


def clip_box(bbox, W, H):
    """[x, y, w, h] kutusunu sınırlara kırpar; boş kutunun boyutlarını sıfırlar."""
    if len(bbox) != 4:
        raise ValueError("Her kutu dört koordinat içermelidir: [x, y, w, h].")
    x, y, w, h = (int(value) for value in bbox)
    left = max(0, min(W, x))
    top = max(0, min(H, y))
    if w <= 0 or h <= 0:
        return [left, top, 0, 0]
    right = max(0, min(W, x + w))
    bottom = max(0, min(H, y + h))
    return [left, top, max(0, right - left), max(0, bottom - top)]


def save_image(path, image):
    """Görüntüyü kaydeder ve yazma hatasını bildirir."""
    if not cv2.imwrite(str(path), image):
        raise OSError(f"Görüntü kaydedilemedi: {path}")
    print(f"Kaydedildi: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("manual", "labels"), default="manual",
                            help="Bölge seçim yöntemi (varsayılan: manuel).")
    parser.add_argument("--image", default="images/selected/image_01.png",
                            help="İşlenecek görüntünün yolu.")
    args = parser.parse_args()
    path = Path(args.image)
    image = cv2.imread(str(path)) if path.is_file() else None
    if image is None:
        raise ValueError(f"Görüntü bulunamadı veya okunamadı: {path}")
    H, W = image.shape[:2]
    output_dir = Path("output")
    output_dir.mkdir(parents=True, exist_ok=True)
    masked_image = image.copy()

    if args.mode == "manual":
        print("Fareyle sürükleyerek bir dikdörtgen seçin.")
        print("Her seçimden sonra ENTER veya SPACE tuşuna basın.")
        print("Birden fazla bölge seçebilirsiniz; bitirmek için ESC tuşuna basın.")
        try:
            selections = cv2.selectROIs("Manuel bolge secimi", image,
                                     showCrosshair=True, fromCenter=False)
        finally:
            cv2.destroyAllWindows()
        boxes = [clip_box(box, W, H) for box in selections]
        boxes = [box for box in boxes if box[2] > 0 and box[3] > 0]
        print(f"Seçilen geçerli bölge sayısı: {len(boxes)}")
        for box in boxes:
            print(box)
            x, y, w, h = box
            masked_image[y:y + h, x:x + w] = 0
        save_image(output_dir / "roi_manual.png", masked_image)
        return

    label_path = Path("images/selected/labels.json")
    with label_path.open(encoding="utf-8-sig") as file:
        labels = json.load(file)
    if path.name not in labels:
        raise ValueError(f"Etiket dosyasında bu görüntü bulunamadı: {path.name}")
    records = labels[path.name].get("boxes", [])
    outlined_image = image.copy()
    # Renkler OpenCV'nin BGR kanal sırasına göredir; her sınıfa ayrı ton atanır.
    classes = sorted({record["label"] for record in records})
    colors = {}
    for index, label in enumerate(classes):
        hsv = np.array([[[round(index * 179 / max(1, len(classes))), 230, 255]]],
                       dtype=np.uint8)
        colors[label] = tuple(int(v) for v in cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)[0, 0])
    for record in records:
        x, y, w, h = clip_box(record["bbox"], W, H)
        if w == 0 or h == 0:
            continue
        label = record["label"]
        print(f"{label}: {[x, y, w, h]}")
        cv2.rectangle(outlined_image, (x, y), (x + w - 1, y + h - 1), colors[label], 2)
        cv2.putText(outlined_image, label, (x, max(15, y - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, colors[label], 2, cv2.LINE_AA)
        masked_image[y:y + h, x:x + w] = 0
    save_image(output_dir / "roi_labels.png", np.hstack((outlined_image, masked_image)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, cv2.error) as error:
        raise SystemExit(f"Hata: {error}") from None
