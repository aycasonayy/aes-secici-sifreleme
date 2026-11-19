"""Ayar seçimi için kullanılmayan, ayrı tohum/font/yerleşimli sentetik kontrol kümesi."""

import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from experiments.synthetic_ocr_data import synthetic_tc_number


def create_holdout_dataset(folder, *, validation=False):
    """10 pozitif, 6 negatif belgeyi yalnızca verilen geçici klasöre yazar."""
    folder = Path(folder)
    images = folder / "images"
    images.mkdir(parents=True, exist_ok=True)
    labels = {}
    for index in range(16):
        size = ((1100, 620) if index % 2 else (1600, 820)) if validation else ((1000, 580) if index % 2 else (1500, 760))
        font_size = (20, 28, 36)[index % 3] if validation else (22, 30, 40)[index % 3]
        fonts = (("C:/Windows/Fonts/georgia.ttf", "C:/Windows/Fonts/verdana.ttf") if validation else
                 ("C:/Windows/Fonts/tahoma.ttf", "C:/Windows/Fonts/times.ttf"))
        try:
            font = ImageFont.truetype(fonts[index % 2], font_size)
        except OSError:
            font = ImageFont.truetype("DejaVuSerif.ttf", font_size)
        image = Image.new("RGB", size, (242, 246, 249))
        draw = ImageDraw.Draw(image)
        words, entities, lines = [], [], []

        def line(text, x, y, line_id, label=None):
            lines.append(text)
            boxes = []
            for token in text.split():
                left, top, right, bottom = draw.textbbox((x, y), token, font=font)
                draw.text((x, y), token, font=font, fill=(25, 30, 35))
                box = [math.floor(left), math.floor(top), math.ceil(right) - math.floor(left),
                       math.ceil(bottom) - math.floor(top)]
                words.append({"text": token, "bbox": box, "line_id": [1, 1, 1, line_id]})
                boxes.append(box)
                x += draw.textlength(token + " ", font=font)
            if label:
                x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
                right, bottom = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
                entities.append({"label": label, "bbox": [x0, y0, right-x0, bottom-y0],
                                 "text": text, "display_text": text})

        line("SENTETIK KONTROL / GERCEK BELGE DEGIL", 25, 15, 1)
        if index < 10:
            phone = f"5550{13 if validation else 12}{index:04d}"
            displays = (f"0{phone}", f"+90 {phone[:3]} {phone[3:6]} {phone[6:]}",
                        f"({phone[:3]}) {phone[3:6]}-{phone[6:]}")
            # Etiket ile değer farklı satırdadır; eski kümenin yerleşimi kopyalanmaz.
            line("Kimlik", 40, 90, 2)
            value_x = 220 if validation else 70
            line(synthetic_tc_number((102000 if validation else 92000) + index), value_x, 135, 3, "tc_id")
            line("Telefon", 40, 215, 4)
            line(displays[index % 3], value_x, 260, 5, "phone")
            line("E-posta", 40, 340, 6)
            email = f"test.user{index+(40 if validation else 20)}@sample.invalid"
            if index % 3 == 1:
                email = email.replace("@", " @ ").replace(".invalid", " . invalid")
            line(email, value_x, 385, 7, "email")
        else:
            invalid = synthetic_tc_number((103000 if validation else 93000) + index)
            negatives = ["URUN KODU 123456789012345", "demo@@sample.invalid",
                         "demo..user@sample.invalid", "user(at)sample.invalid",
                         invalid[:-1] + str((int(invalid[-1])+1) % 10),
                         "Notlar: toplantimiz yarin"]
            line(negatives[index-10], 50, 150, 2)
        filename = f"{'validation' if validation else 'holdout'}_{index+1:02d}.png"
        image.save(images / filename)
        labels[filename] = {"synthetic": True, "size": list(size), "words": words,
                            "entities": entities, "lines": lines,
                            "conditions": {"font": font.getname(), "font_size": font_size,
                                           "layout": "etiket ve deger ayri satir", "holdout": True,
                                           "validation": validation}}
    (folder / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
    return labels
