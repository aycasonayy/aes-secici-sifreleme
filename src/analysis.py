"""Sekiz bitlik görüntü ve bölge dizileri için saf analiz metrikleri."""

import math
from numbers import Integral

import numpy as np


def _pixels(array):
    if (not isinstance(array, np.ndarray) or array.dtype != np.uint8 or not array.size
            or array.ndim not in (1, 2, 3) or (array.ndim == 3 and not array.shape[2])):
        raise ValueError("Girdi boş olmayan bir, iki veya üç boyutlu uint8 dizisi olmalıdır.")
    return array


def _channels(array):
    array = _pixels(array)
    return array.reshape(-1, array.shape[2] if array.ndim == 3 else 1)


def _pair(first, second):
    first, second = _pixels(first), _pixels(second)
    if first.shape != second.shape:
        raise ValueError("Karşılaştırılan dizilerin boyutları eşit olmalıdır.")
    return first, second


def _histograms(pixels):
    return [np.bincount(channel, minlength=256) for channel in _channels(pixels).T]


def shannon_entropy(pixels):
    """Kanal başına ve ortalama Shannon entropisini bit/piksel olarak döndürür."""
    values = []
    for counts in _histograms(pixels):
        frequencies = counts[counts > 0] / counts.sum()
        values.append(float(-np.sum(frequencies * np.log2(frequencies))))
    return {"channels": values, "mean": float(np.mean(values))}


def histogram_uniformity(pixels):
    """256 eşit beklenen frekansa göre kanal başına ve ortalama ki-kareyi döndürür."""
    values = []
    for counts in _histograms(pixels):
        expected = counts.sum() / 256
        values.append(float(np.sum((counts - expected) ** 2 / expected)))
    return {"channels": values, "mean": float(np.mean(values))}


def adjacent_correlation(region, direction, n_pairs, rng):
    """Tekrarsız örneklenen komşularda tanımlı kanal Pearson değerlerini ortalar."""
    region = _pixels(region)
    offsets = {"horizontal": (0, 1), "vertical": (1, 0), "diagonal": (1, 1)}
    if region.ndim < 2 or not isinstance(direction, str) or direction not in offsets:
        raise ValueError("İki boyutlu bir bölge ve yatay, dikey veya çapraz yön gereklidir.")
    if (isinstance(n_pairs, bool) or not isinstance(n_pairs, Integral) or n_pairs <= 0
            or not isinstance(rng, np.random.Generator)):
        raise ValueError("Pozitif çift sayısı ve NumPy rastgelelik üreteci gereklidir.")
    dy, dx = offsets[direction]
    height, width = region.shape[:2]
    height, width = height - dy, width - dx
    count = height * width
    if count < 2:
        return None
    indices = rng.choice(count, size=min(count, n_pairs), replace=False)
    y, x = np.divmod(indices, width)
    first = region[y, x].reshape(len(indices), -1).astype(np.float64)
    second = region[y + dy, x + dx].reshape(len(indices), -1).astype(np.float64)
    first -= first.mean(axis=0)
    second -= second.mean(axis=0)
    norm = np.linalg.norm(first, axis=0) * np.linalg.norm(second, axis=0)
    valid = norm > 0
    if not np.any(valid):
        return None
    values = (first * second).sum(axis=0)[valid] / norm[valid]
    return float(np.mean(np.clip(values, -1, 1)))


def mse(first, second):
    """Piksel bileşenleri üzerinden ortalama karesel hatayı döndürür."""
    first, second = _pair(first, second)
    difference = first.astype(np.float64) - second
    return float(np.mean(difference ** 2))


def psnr(first, second):
    """Sekiz bitlik diziler için PSNR'ı dB olarak döndürür."""
    error = mse(first, second)
    return math.inf if error == 0 else 10 * math.log10(255 ** 2 / error)


def npcr(first, second):
    """Farklı piksel bileşenlerinin yüzdesini döndürür."""
    first, second = _pair(first, second)
    return 100 * float(np.mean(first != second))


def uaci(first, second):
    """Mutlak bileşen farkının 255'e göre ortalama yüzdesini döndürür."""
    first, second = _pair(first, second)
    difference = first.astype(np.int16) - second
    return 100 * float(np.mean(np.abs(difference))) / 255
