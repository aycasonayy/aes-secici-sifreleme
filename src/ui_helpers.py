"""Görüntü tıklamalarını ve kutu geometrisini arayüzden bağımsız işler."""

import math
from numbers import Real

from src.crypto_core import clip_box


def click_event_id(event):
    """Bileşen olayının zaman damgasını ve koordinatlarını karşılaştırmaya hazırlar."""
    if not event or "x" not in event or "y" not in event:
        return None
    return tuple(event.get(key) for key in ("unix_time", "x", "y", "width", "height"))


def is_new_click(event, previous_id):
    """Önceki çalıştırmadan kalan bileşen değerini yok sayar."""
    event_id = click_event_id(event)
    return event_id is not None and event_id != previous_id


def scale_click(event, width, height):
    """Gösterim koordinatlarını orijinal görüntünün piksel ölçeğine çevirir."""
    x, y, display_width, display_height = (event.get(key) for key in ("x", "y", "width", "height"))
    if any(isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value)
           for value in (x, y, display_width, display_height)) or display_width <= 0 or display_height <= 0:
        raise ValueError("Tıklamanın gösterim boyutları veya koordinatları geçersiz.")
    return math.floor(x * width / display_width), math.floor(y * height / display_height)


def box_from_corners(first, second, width, height, min_size=4):
    """İki köşeden kutu üretir, kırpar ve küçük kutular için None döndürür."""
    left, right = sorted((first[0], second[0]))
    top, bottom = sorted((first[1], second[1]))
    box = clip_box([left, top, right - left, bottom - top], width, height)
    return box if box is not None and min(box[2:]) >= min_size else None
