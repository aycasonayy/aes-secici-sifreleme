import json, os, cv2

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.console import setup_console
from src.image_io import load_image, save_png

setup_console()

SELECTED_DIR = "images/selected"
labels = json.load(open(os.path.join(SELECTED_DIR, "labels.json"), encoding="utf-8"))
os.makedirs("output/label_check", exist_ok=True)

for name, info in labels.items():
    image = load_image(os.path.join(SELECTED_DIR, name), cv2.IMREAD_COLOR)
    for box_record in info["boxes"]:
        x, y, w, h = box_record["bbox"]
        cv2.rectangle(image, (x, y), (x + w, y + h), (0, 255, 0), 2)
        cv2.putText(image, box_record["label"], (x, max(y - 5, 15)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    save_png(image, f"output/label_check/{name}")
print("Kontrol görselleri output/label_check/ klasöründe.")
