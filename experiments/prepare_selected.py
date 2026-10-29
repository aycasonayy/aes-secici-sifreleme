import os, json, yaml
from PIL import Image

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.console import setup_console

setup_console()

SELECTED_DIR = "images/selected"
# Ham veri setini taşıdıysanız ilki, taşımadıysanız ikincisi geçerli olur
RAW_CANDIDATES = ["images/raw_dataset", "images"]
RAW_DIR = next(p for p in RAW_CANDIDATES if os.path.exists(os.path.join(p, "data.yaml")))

with open(os.path.join(RAW_DIR, "data.yaml"), encoding="utf-8") as f:
    names = yaml.safe_load(f)["names"]
if isinstance(names, dict):
    names = [names[label_id] for label_id in sorted(names)]

def find_label_file(filename):
    root = os.path.splitext(filename)[0]
    for split in ["train", "valid", "test"]:
        path = os.path.join(RAW_DIR, split, "labels", root + ".txt")
        if os.path.exists(path):
            return path
    return None

images = sorted(d for d in os.listdir(SELECTED_DIR)
                    if d.lower().endswith((".jpg", ".jpeg", ".png"))
                    and not d.startswith("image_"))

labels, missing_labels = {}, []
for i, file in enumerate(images, 1):
    old_path = os.path.join(SELECTED_DIR, file)
    image = Image.open(old_path).convert("RGB")
    W, H = image.size
    new_name = f"image_{i:02d}.png"

    boxes = []
    label_file = find_label_file(file)
    if label_file:
        for row in open(label_file, encoding="utf-8"):
            p = row.split()
            if len(p) < 5:
                continue
            s = list(map(float, p[1:]))
            if len(s) == 4:
                cx, cy, w, h = s
                x, y, w, h = (cx - w/2)*W, (cy - h/2)*H, w*W, h*H
            else:
                xs, ys = s[0::2], s[1::2]
                x, y = min(xs)*W, min(ys)*H
                w, h = (max(xs)-min(xs))*W, (max(ys)-min(ys))*H
            boxes.append({"label": names[int(p[0])],
                            "bbox": [round(x), round(y), round(w), round(h)]})
    else:
        missing_labels.append(file)

    image.save(os.path.join(SELECTED_DIR, new_name))
    os.remove(old_path)                      # orijinal jpg'yi kaldır
    labels[new_name] = {"source_file": file, "size": [W, H], "boxes": boxes}
    print(f"✔ {new_name}  ({W}x{H})  {len(boxes)} bölge")

# selected/ içindeki .txt kopyaları artık gereksiz
for d in os.listdir(SELECTED_DIR):
    if d.endswith(".txt"):
        os.remove(os.path.join(SELECTED_DIR, d))

with open(os.path.join(SELECTED_DIR, "labels.json"), "w", encoding="utf-8") as f:
    json.dump(labels, f, ensure_ascii=False, indent=2)

print(f"\nToplam {len(labels)} görüntü hazırlandı.")
if missing_labels:
    print("⚠ Etiketi bulunamayanlar:", missing_labels)
