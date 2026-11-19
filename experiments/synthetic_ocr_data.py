"""Gerçek kayıtlardan alınmayan, deterministik ve geçici OCR test belgeleri üretir."""

import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont


def synthetic_tc_number(seed):
    """Yapay ilk dokuz basamağa iki kontrol basamağı ekler; atama sorgulamaz."""
    generator = random.Random(seed)
    numbers = [9] + [generator.randrange(10) for _ in range(8)]
    numbers.append((7 * sum(numbers[::2]) - sum(numbers[1::2])) % 10)
    numbers.append(sum(numbers) % 10)
    return "".join(map(str, numbers))


def _font(size, proportional=False):
    candidates = (["C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf"] if proportional else
                  ["C:/Windows/Fonts/consola.ttf", "DejaVuSansMono.ttf"])
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    raise RuntimeError("Sentetik OCR testleri için Arial/Consolas veya DejaVu yazı tipi gerekiyor.")


def _union(boxes):
    x, y = min(box[0] for box in boxes), min(box[1] for box in boxes)
    right, bottom = max(box[0] + box[2] for box in boxes), max(box[1] + box[3] for box in boxes)
    return [x, y, right - x, bottom - y]


def _rotate_box(box, angle, size):
    x, y, w, h = box
    cx, cy = size[0] / 2, size[1] / 2
    sine, cosine = math.sin(math.radians(angle)), math.cos(math.radians(angle))
    points = [(cx + cosine * (px - cx) + sine * (py - cy),
               cy - sine * (px - cx) + cosine * (py - cy))
              for px, py in ((x, y), (x + w, y), (x, y + h), (x + w, y + h))]
    left, top = max(0, math.floor(min(p[0] for p in points))), max(0, math.floor(min(p[1] for p in points)))
    right = min(size[0], math.ceil(max(p[0] for p in points)))
    bottom = min(size[1], math.ceil(max(p[1] for p in points)))
    return [left, top, right - left, bottom - top]


def create_synthetic_dataset(folder):
    """12 görüntüyü ve ayrı labels.json dosyasını çağıranın geçici klasörüne yazar."""
    folder = Path(folder)
    images = folder / "images"
    images.mkdir(parents=True, exist_ok=True)
    labels = {}
    for index in range(1, 13):
        image = Image.new("RGB", (1200, 480), "white")
        draw = ImageDraw.Draw(image)
        words, entities, lines = [], [], []
        font = _font(24 if index == 6 else 36, proportional=index == 5)
        header_font = _font(22)

        def draw_line(text, y, line_id, sensitive_label=None, value=None, selected_font=None):
            current_font = selected_font or font
            x, boxes = 30.0, []
            lines.append(text)
            for token_index, token in enumerate(text.split()):
                left, top, right, bottom = draw.textbbox((x, y), token, font=current_font)
                draw.text((x, y), token, font=current_font, fill="black")
                box = [math.floor(left), math.floor(top), math.ceil(right) - math.floor(left),
                       math.ceil(bottom) - math.floor(top)]
                words.append({"text": token, "bbox": box, "line_id": [1, 1, 1, line_id]})
                if token_index > 0:
                    boxes.append(box)
                x += draw.textlength(token + " ", font=current_font)
            if sensitive_label:
                entities.append({"label": sensitive_label, "bbox": _union(boxes), "text": value,
                                 "display_text": text.split(":", 1)[1].strip()})

        if index <= 8:
            tc = synthetic_tc_number(41000 + index)
            phone = f"55501000{index:02d}"
            email = f"demo{index:02d}@example.invalid"
            tc_display = tc
            phone_display = f"+90 ({phone[:3]}) {phone[3:6]} {phone[6:8]} {phone[8:]}"
            email_display = email
            if index == 2:
                tc_display = " ".join((tc[:3], tc[3:6], tc[6:9], tc[9:]))
                email_display = f"demo{index:02d} @ example . invalid"
            elif index == 3:
                tc_display = ".".join((tc[:3], tc[3:6], tc[6:9], tc[9:]))
                phone_display = "0 " + phone[:3] + " " + phone[3:6] + " " + phone[6:8] + " " + phone[8:]
            elif index == 4:
                tc_display = "-".join((tc[:3], tc[3:6], tc[6:9], tc[9:]))
                phone = "2120100004"
                phone_display = "0090 212 010 00 04"
            draw_line("SENTETIK TEST - GERCEK KIMLIK BELGESI DEGIL", 20, 1, selected_font=header_font)
            draw_line("TC: " + tc_display, 110, 2, "tc_id", tc)
            draw_line("TEL: " + phone_display, 210, 3, "phone", "+90" + phone)
            draw_line("EPOSTA: " + email_display, 310, 4, "email", email)
        elif index != 10:
            tc = synthetic_tc_number(51000 + index)
            invalid_tc = tc[:-1] + str((int(tc[-1]) + 1) % 10)
            draw_line("SENTETIK NEGATIF KONTROL", 20, 1, selected_font=header_font)
            draw_line("REFERANS: 123456789012", 110, 2)
            draw_line("KONTROL: " + invalid_tc, 210, 3)
            draw_line("METIN: demo@@example.invalid", 310, 4)
        if index == 7:
            image = image.filter(ImageFilter.GaussianBlur(0.8))
        if index == 8:
            image = image.rotate(2, resample=Image.Resampling.BICUBIC, fillcolor="white")
            for item in [*words, *entities]:
                item["bbox"] = _rotate_box(item["bbox"], 2, image.size)
        filename = f"synthetic_{index:02d}.png"
        image.save(images / filename)
        labels[filename] = {"synthetic": True, "size": list(image.size), "entities": entities,
                            "words": words, "lines": lines,
                            "conditions": {"font": font.getname(), "font_size": font.size,
                                           "blur": 0.8 if index == 7 else 0,
                                           "rotation_degrees": 2 if index == 8 else 0}}
    (folder / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
    return labels
