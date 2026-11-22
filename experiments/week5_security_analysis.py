"""Etiketli görüntüler üzerinde seçici şifreleme deneylerini yürütür."""

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from time import perf_counter

import matplotlib
import numpy as np
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from experiments.test_cli_integrity import run_cli_integrity_scenarios
from experiments.week3_tamper_test import run_tamper_scenarios
from src import analysis
from src.console import setup_console
from src.crypto_core import (KDF_ITERATIONS, NONCE_SIZE, SALT_SIZE, TAG_SIZE, clip_box,
                             decrypt_image, decrypt_region, derive_keys, encrypt_image, encrypt_region)
from src.image_io import ImageFormatError, decode_image, encode_png, load_image

PASSWORD = "Hafta5-Deney-Parolasi-A"
WRONG_PASSWORD = PASSWORD[:-1] + "B"
DIRECTIONS = {"horizontal": "Yatay", "vertical": "Dikey", "diagonal": "Çapraz"}
SIZES = (32, 64, 128, 256, 512, 1024)
DEFAULT_OUTPUT = PROJECT_ROOT / "output/week5"
CLI_NAMES = {
    "test_decrypt_intact_writes_original": "Sağlam görüntü çözülür",
    "test_decrypt_tampered_pixels_never_creates_output": "Bölge içi ve dışı piksel bozulması çıktı üretmez",
    "test_decrypt_wrong_password_never_creates_output": "Yanlış parola çıktı üretmez",
    "test_decrypt_tampered_metadata_never_creates_output": "Şemaya uygun ve eksik alanlı metadata değişikliği reddedilir",
    "test_verify_never_creates_output": "Doğrulama sağlam ve hatalı girdilerde çıktı üretmez",
    "test_verify_tampered_metadata_never_creates_output": "Doğrulama değiştirilmiş metadata'yı reddeder",
    "test_failed_commands_preserve_existing_output": "Hatalı çözme ve doğrulama mevcut çıktıyı korur",
    "test_verify_success_preserves_existing_output": "Başarılı doğrulama mevcut çıktıyı korur",
    "test_encrypt_still_writes_png_and_metadata": "Şifreleme PNG ve metadata yazar",
}


def _elapsed_ms(start):
    return (perf_counter() - start) * 1000


def _box_view(image, box):
    x, y, w, h = box
    return image[y:y + h, x:x + w]


def _ciphertext(key, nonce, region):
    # Yalnızca kontrollü deney: nonce tekrarını üretim API'sine eklemiyoruz.
    payload = AESGCM(key).encrypt(nonce, region.tobytes(), None)
    return np.frombuffer(payload[:-TAG_SIZE], dtype=np.uint8).reshape(region.shape)


def _difference(first, second):
    return {"npcr": analysis.npcr(first, second), "uaci": analysis.uaci(first, second)}


def nonce_reuse_xor(key, nonce, first, second):
    """Deneyde aynı nonce ile şifrelenen eş boyutlu dizilerin XOR eşitliğini sınar."""
    plain_xor = np.bitwise_xor(first, second)
    cipher_xor = np.bitwise_xor(_ciphertext(key, nonce, first), _ciphertext(key, nonce, second))
    return bool(np.array_equal(plain_xor, cipher_xor)), plain_xor, cipher_xor


def _region_metrics(plain, encrypted, keys, nonce_rng, correlation_rng, n_pairs):
    nonce = nonce_rng.bytes(NONCE_SIZE)
    fresh_nonce = nonce_rng.bytes(NONCE_SIZE)
    while fresh_nonce == nonce:
        fresh_nonce = nonce_rng.bytes(NONCE_SIZE)
    key, other_key = keys
    first = _ciphertext(key, nonce, plain)
    changed = np.ascontiguousarray(plain).copy()
    changed.flat[int(nonce_rng.integers(changed.size))] ^= np.uint8(1)
    same_nonce = _ciphertext(key, nonce, changed)
    fresh = _ciphertext(key, fresh_nonce, changed)
    xor_ok = np.array_equal(np.bitwise_xor(first, same_nonce), np.bitwise_xor(plain, changed))

    correlations = {}
    for direction in DIRECTIONS:
        # Aynı konumlardaki çiftleri iki görüntü için de örnekle.
        sample_seed = int(correlation_rng.integers(2**63, dtype=np.uint64))
        correlations[direction] = {
            "original": analysis.adjacent_correlation(plain, direction, n_pairs, np.random.default_rng(sample_seed)),
            "encrypted": analysis.adjacent_correlation(encrypted, direction, n_pairs, np.random.default_rng(sample_seed)),
        }
    count = plain.shape[0] * plain.shape[1]
    return {"pixel_count": count, "component_count": plain.size,
            "entropy_upper_bound": min(8.0, math.log2(count)),
            "entropy": {"original": analysis.shannon_entropy(plain), "encrypted": analysis.shannon_entropy(encrypted)},
            "chi_square": {"original": analysis.histogram_uniformity(plain),
                           "encrypted": analysis.histogram_uniformity(encrypted)},
            "correlation": correlations,
            "password_sensitivity": _difference(first, _ciphertext(other_key, nonce, plain)),
            "nonce_reuse": {**_difference(first, same_nonce), "expected_npcr": 100 / plain.size, "xor_equal": bool(xor_ok)},
            "fresh_nonce": _difference(first, fresh)}


def _run_image(image, selections, filename, keys, nonce_rng, correlation_rng, n_pairs, scratch):
    started = perf_counter()
    encrypted, metadata = encrypt_image(image, selections, PASSWORD)
    selective_encrypt_ms = _elapsed_ms(started)
    from_png, _ = decode_image(encode_png(encrypted), allowed_formats=("PNG",))
    started = perf_counter()
    restored, report = decrypt_image(from_png, metadata, PASSWORD)
    selective_decrypt_ms = _elapsed_ms(started)

    height, width = image.shape[:2]
    mask = np.zeros((height, width), dtype=bool)
    # Yalnızca tekrarlanabilir piksel istatistikleri için tohumlu bir deney kopyası.
    # Üretim gibi çakışan bölgeleri sırayla işler. GCM AAD'si piksel akışını değiştirmez.
    measured = image.copy()
    for selection in selections:
        target = _box_view(measured, selection["bbox"])
        target[:] = _ciphertext(keys[0], nonce_rng.bytes(NONCE_SIZE), target)
    regions = []
    for selection in selections:
        box = selection["bbox"]
        _box_view(mask, box)[:] = True
        plain, protected = _box_view(image, box), _box_view(measured, box)
        regions.append({"label": selection["label"], "bbox": box,
                        **_region_metrics(plain, protected, keys, nonce_rng, correlation_rng, n_pairs)})

    started = perf_counter()
    full_encrypted, full_metadata = encrypt_image(image, [{"label": "image", "bbox": [0, 0, width, height]}], PASSWORD)
    full_encrypt_ms = _elapsed_ms(started)
    started = perf_counter()
    full_restored, full_report = decrypt_image(full_encrypted, full_metadata, PASSWORD)
    full_decrypt_ms = _elapsed_ms(started)
    original_hash = hashlib.sha256(image.tobytes()).hexdigest()
    restored_hash = hashlib.sha256(restored.tobytes()).hexdigest()
    psnr = analysis.psnr(image, restored)
    week3 = run_tamper_scenarios(image, encrypted, metadata, PASSWORD, scratch, wrong=WRONG_PASSWORD)
    cli = run_cli_integrity_scenarios(image, encrypted, metadata, PASSWORD)
    return {"filename": filename, "regions": regions,
            "wrong_password_rejected": week3[1]["success"], "integrity": {"week3": week3, "cli": cli},
            "lossless": {"mse": analysis.mse(image, restored), "psnr_db": "Infinity" if math.isinf(psnr) else psnr,
                         "original_sha256": original_hash, "restored_sha256": restored_hash,
                         "sha256_equal": original_hash == restored_hash, "integrity_ok": report["all_ok"]},
            "performance": {"area_ratio": float(mask.mean()), "selective_encrypt_ms": selective_encrypt_ms,
                            "selective_decrypt_ms": selective_decrypt_ms, "full_encrypt_ms": full_encrypt_ms,
                            "full_decrypt_ms": full_decrypt_ms,
                            "full_round_trip_ok": full_report["all_ok"] and np.array_equal(full_restored, image)}}, measured


def _benchmark(rng, repeats):
    image = rng.integers(0, 256, (1024, 1024, 3), dtype=np.uint8)
    salt = SALT_SIZE * b"\x00"
    key, _ = derive_keys(PASSWORD, salt)
    key_samples = []
    for _ in range(repeats):
        start = perf_counter()
        # Sabit salt yalnızca ölçüm girdisidir; HKDF bu zamanlamaya katılmaz.
        PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt,
                   iterations=KDF_ITERATIONS).derive(PASSWORD.encode("utf-8"))
        key_samples.append(_elapsed_ms(start))
    rows = []
    for size in SIZES:
        samples = {"encrypt_ms": [], "decrypt_ms": []}
        box = [0, 0, size, size]
        for _ in range(repeats):
            work = image.copy()
            started = perf_counter()
            region = encrypt_region(work, box, key)
            samples["encrypt_ms"].append(_elapsed_ms(started))
            started = perf_counter()
            decrypt_region(work, region, key)
            samples["decrypt_ms"].append(_elapsed_ms(started))
        rows.append({"side": size, "pixels": size ** 2, "samples_ms": samples,
                     "encrypt_median_ms": median(samples["encrypt_ms"]),
                     "decrypt_median_ms": median(samples["decrypt_ms"])})
    return {"repeats": repeats, "kdf_samples_ms": key_samples, "kdf_median_ms": median(key_samples), "sizes": rows}


def _selections(image, entry, filename):
    height, width = image.shape[:2]
    if entry["size"] != [width, height]:
        raise ValueError(f"Görüntü ve etiket boyutları uyuşmuyor: {filename}")
    boxes = [{"label": item["label"], "bbox": clip_box(item["bbox"], width, height)} for item in entry["boxes"]]
    if not boxes or any(item["bbox"] is None for item in boxes):
        raise ValueError(f"Geçerli etiket kutusu eksik: {filename}")
    return boxes


def run_analysis(selected_dir, output, seed, *, limit=None, quick=False):
    """Her görüntüyü gerçek etiketleriyle ölçer ve şekilleri üretir."""
    labels = json.loads((selected_dir / "labels.json").read_text(encoding="utf-8"))
    names = sorted(labels)[:limit]
    if not names:
        raise ValueError("Ölçülecek görüntü bulunamadı.")
    nonce_rng, correlation_rng, benchmark_rng = (np.random.default_rng(child)
                                                 for child in np.random.SeedSequence(seed).spawn(3))
    salt = nonce_rng.bytes(SALT_SIZE)
    keys = tuple(derive_keys(password, salt)[0] for password in (PASSWORD, WRONG_PASSWORD))
    figure_dir = output / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    images, examples = [], []
    n_pairs = 512 if quick else 4096
    with tempfile.TemporaryDirectory(prefix="aes-hafta5-") as folder:
        for filename in names:
            image = load_image(selected_dir / filename)
            selections = _selections(image, labels[filename], filename)
            row, measured = _run_image(image, selections, filename, keys, nonce_rng, correlation_rng, n_pairs, Path(folder))
            images.append(row)
            if len(examples) < 3:
                box = selections[0]["bbox"]
                examples.append((filename, _box_view(image, box).copy(), _box_view(measured, box).copy()))
            print(f"Ölçüldü: {filename} ({len(selections)} bölge)", flush=True)
    benchmark = _benchmark(benchmark_rng, 1 if quick else 5)
    result = {"seed": seed, "quick": quick, "max_correlation_pairs": n_pairs,
              "kdf_iterations": KDF_ITERATIONS, "images": images, "benchmark": benchmark}
    result["xor_example_equal"] = make_figures(figure_dir, result, examples, keys, nonce_rng.bytes(NONCE_SIZE))
    return result


def _save_figure(figure, folder, name):
    figure.savefig(folder / name, dpi=180, bbox_inches="tight")
    plt.close(figure)


def _show_region(axis, title, image):
    if image.ndim == 2 or image.shape[2] == 1:
        axis.imshow(image.squeeze(axis=2) if image.ndim == 3 else image, cmap="gray", vmin=0, vmax=255)
    else:
        axis.imshow(image[:, :, :3][:, :, ::-1])
    axis.set_title(title)
    axis.axis("off")


def _integrity_totals(images):
    counts = defaultdict(lambda: [0, 0])
    for image in images:
        for suite, cases in image["integrity"].items():
            for case in cases:
                name = CLI_NAMES.get(case["name"], case["name"]) if suite == "cli" else case["name"]
                key = ("CLI" if suite == "cli" else "Hafta 3", name)
                counts[key][0] += case["success"]
                counts[key][1] += 1
    return counts


def _mean(values):
    valid = [value for value in values if value is not None]
    return mean(valid) if valid else None


def _statistical_figure(folder, images):
    regions = [region for image in images for region in image["regions"]]
    figure, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    axes[0, 0].scatter([row["pixel_count"] for row in regions],
                       [row["entropy"]["encrypted"]["mean"] for row in regions], s=7, alpha=0.5)
    counts = sorted({row["pixel_count"] for row in regions})
    axes[0, 0].plot(counts, [min(8, math.log2(count)) for count in counts], color="black", label="Üst sınır")
    axes[0, 0].axvline(4096, color="gray", linestyle="--", label="4.096 piksel")
    axes[0, 0].set(xscale="log", xlabel="Bölge alanı (piksel)", ylabel="Şifreli entropi (bit/piksel)")
    axes[0, 0].legend(fontsize=8)
    for index, channel in enumerate(("original", "encrypted")):
        values = [_mean(row["correlation"][direction][channel] for row in regions) for direction in DIRECTIONS]
        axes[0, 1].bar(np.arange(len(values)) + index * 0.35, [np.nan if value is None else value for value in values],
                       width=0.35, label=("Orijinal", "Şifreli")[index])
    axes[0, 1].set(xticks=np.arange(3) + 0.175, xticklabels=list(DIRECTIONS.values()), ylabel="Ortalama Pearson r")
    axes[0, 1].legend(fontsize=8)
    integrity = _integrity_totals(images)
    for index, suite in enumerate(("Hafta 3", "CLI")):
        rates = [100 * ok / total for (group, _), (ok, total) in integrity.items() if group == suite]
        axes[1, 0].scatter([index] * len(rates), rates, alpha=0.65)
    axes[1, 0].set(xticks=[0, 1], xticklabels=["Hafta 3", "CLI"], ylabel="Senaryo başarı oranı (%)", ylim=(-5, 105))
    axes[1, 1].plot(range(1, len(images) + 1), [image["lossless"]["mse"] for image in images], "o", markersize=3)
    axes[1, 1].set(xlabel="Görüntü sırası", ylabel="Ortalama karesel hata (MSE)")
    _save_figure(figure, folder, "istatistikler.png")


def make_figures(folder, result, examples, keys, nonce):
    """Histogram, anahtar, nonce, performans ve özet şekillerini kaydeder."""
    figure, axes = plt.subplots(len(examples), 2, figsize=(11, 2.7 * len(examples)),
                               squeeze=False, layout="constrained")
    for row, (name, original, encrypted) in zip(axes, examples):
        for axis, title, region in zip(row, ("Orijinal", "Şifreli"), (original, encrypted)):
            channels = region.reshape(-1, region.shape[2] if region.ndim == 3 else 1)
            colors = ("gray",) if channels.shape[1] == 1 else ("blue", "green", "red", "black")
            labels = ("Gri",) if channels.shape[1] == 1 else ("Mavi", "Yeşil", "Kırmızı", "Alfa")
            for values, color, label in zip(channels.T, colors, labels):
                axis.plot(np.bincount(values, minlength=256), color=color, linewidth=0.8, label=label)
            axis.set(title=f"{name} · {title}", xlabel="Piksel değeri", ylabel="Frekans", xlim=(0, 255))
            axis.legend(fontsize=7)
    _save_figure(figure, folder, "histogramlar.png")

    name, original, _ = examples[0]
    encrypted = _ciphertext(keys[0], nonce, original)
    # Yalnızca açıklama: 96 bit GCM nonce için ilk veri sayacı nonce || 2'dir.
    wrong_stream = Cipher(algorithms.AES(keys[1]), modes.CTR(nonce + (2).to_bytes(4, "big"))).decryptor()
    noise = np.frombuffer(wrong_stream.update(encrypted.tobytes()) + wrong_stream.finalize(), dtype=np.uint8)
    figure, axes = plt.subplots(1, 3, figsize=(10, 4), layout="constrained")
    for axis, title, region in zip(axes, ("Orijinal bölge", "Şifreli bölge", "Etiket denetlenmese yanlış anahtar"),
                                   (original, encrypted, noise.reshape(original.shape))):
        _show_region(axis, title, region)
    figure.suptitle(f"{name} · Anahtar hassasiyeti için açıklama örneği")
    _save_figure(figure, folder, "anahtar_hassasiyeti.png")

    # Karşılaştırma bölgesi aynı boyutta tutulur, böylece XOR konumları eşleşir.
    other = np.flip(original, axis=1).copy()
    if np.array_equal(other, original):
        other ^= np.uint8(255)
    xor_equal, plain_xor, cipher_xor = nonce_reuse_xor(keys[0], nonce, original, other)
    figure, axes = plt.subplots(1, 2, figsize=(8, 4), layout="constrained")
    _show_region(axes[0], "Düz metin bölgelerinin XOR'u", plain_xor)
    _show_region(axes[1], "Şifreli bölgelerin XOR'u", cipher_xor)
    figure.suptitle(f"Aynı anahtar ve nonce · XOR eşitliği: {'var' if xor_equal else 'yok'}")
    _save_figure(figure, folder, "nonce_tekrari_xor.png")

    figure, axis = plt.subplots(figsize=(8, 5), layout="constrained")
    sizes = result["benchmark"]["sizes"]
    for action, label in (("encrypt", "Şifreleme"), ("decrypt", "Çözme")):
        axis.plot([row["pixels"] for row in sizes], [row[f"{action}_median_ms"] for row in sizes], "o-", label=label)
    axis.set(xscale="log", yscale="log", xlabel="Bölge alanı (piksel)", ylabel="Medyan süre (ms, anahtar hazır)",
             title="Bölge alanına göre şifreleme ve çözme süresi")
    axis.legend()
    axis.grid(alpha=0.25)
    _save_figure(figure, folder, "performans.png")
    _statistical_figure(folder, result["images"])
    return xor_equal


def _format(value, digits=3):
    if value is None:
        return "—"
    if value == "Infinity":
        return "∞"
    return f"{value:.{digits}f}".replace(".", ",")


def _table(lines, headers, rows):
    lines.extend(["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"])
    lines.extend("| " + " | ".join(map(str, row)) + " |" for row in rows)
    lines.append("")


def _report(result, output, report_path):
    images = result["images"]
    regions = [region for image in images for region in image["regions"]]
    image_count = len(images)
    links = {name: Path(os.path.relpath(output / "figures" / filename, report_path.parent)).as_posix()
             for name, filename in (("stats", "istatistikler.png"), ("hist", "histogramlar.png"),
                                    ("key", "anahtar_hassasiyeti.png"), ("xor", "nonce_tekrari_xor.png"),
                                    ("perf", "performans.png"))}
    groups = {"Tüm bölgeler": regions, "En az 4.096 piksel": [row for row in regions if row["pixel_count"] >= 4096]}
    lines = ["# Hafta 5 · Güvenlik analizi", "",
             f"{image_count} görüntü, {len(regions)} etiketli bölge. Tohum {result['seed']}. "
             f"Çalıştırma türü: {'hızlı kontrol' if result['quick'] else 'standart'}.", "",
             "Bölgeler `labels.json` kutularından alındı. Piksel istatistikleri, bölge sırasını koruyan tohumlu bir AES-GCM deney kopyasından ölçüldü. "
             "Bütünlük, kayıpsızlık ve üretim süreleri ayrı akışta ölçüldü. Üretim salt ve nonce değerleri sistem rastgeleliğinden gelir.", "",
             "## 5.1 Entropi", "",
             "Her bölge için 256 değerli frekans dağılımından kanal entropileri hesaplandı ve ortalandı. "
             "Kanal başına N piksel varsa kuramsal üst sınır min(8, log₂N) bit/pikseldir. "
             "En az 4.096 piksellik alt grup, küçük örneklemlerdeki frekans tahmini yanlılığını azaltmak için ayrıca gösterildi.", ""]
    _table(lines, ("Küme", "Bölge", "Orijinal (bit/piksel)", "Şifreli (bit/piksel)", "Ort. üst sınır"),
           [(name, len(rows), *(_format(_mean(row["entropy"][part]["mean"] for row in rows))
                               for part in ("original", "encrypted")),
             _format(_mean(row["entropy_upper_bound"] for row in rows))) for name, rows in groups.items()])
    lines.extend([f"[Şekil 5.1 · Özet istatistikler]({links['stats']})", "",
                  "Şifreli entropi, kutu büyüklüğü ve örneklem üst sınırıyla birlikte yorumlanmalıdır. Bu ölçüm tek başına kriptografik güvenlik kanıtı değildir.", "",
                  "## 5.2 Komşu piksel korelasyonu", "",
                  f"Yatay, dikey ve sağ aşağı çapraz yönlerde bölge başına en fazla {result['max_correlation_pairs']} komşu çift "
                  "tekrarsız örneklendi. Aynı konumlar iki görüntüde kullanıldı. Tanımsız kanal değerleri ortalamadan çıkarıldı.", ""])
    correlation = []
    for direction, title in DIRECTIONS.items():
        pairs = [[row["correlation"][direction][part] for row in regions] for part in ("original", "encrypted")]
        correlation.append((title, *(_format(_mean(values)) for values in pairs),
                            *(sum(value is not None for value in values) for values in pairs)))
    _table(lines, ("Yön", "Orijinal r", "Şifreli r", "Orijinal geçerli bölge", "Şifreli geçerli bölge"), correlation)
    lines.extend([f"[Şekil 5.1 · Yönlere göre korelasyon]({links['stats']})", "",
                  "Orijinal için yaklaşık 0,9 yalnızca bir referanstır. Doku, bölge boyutu ve kanal içeriği sonucu etkiler. "
                  "Şifreli yön ortalamaları sıfırla karşılaştırılır. Küçük örneklemler belirgin saçılım gösterebilir.", "",
                  "## 5.3 Histogram", "",
                  "Her kanalda beklenen frekans N/256 alınarak Pearson ki-kare değeri hesaplandı. "
                  "Örnek şekil, seçilen ilk üç görüntünün ilk etiketli kutusunu özgün renk kanallarıyla gösterir. Hızlı çalıştırmada mevcut örnek sayısı kullanılır.", ""])
    _table(lines, ("Küme", "Bölge", "Orijinal ort. χ²", "Şifreli ort. χ²"),
           [(name, len(rows), *(_format(_mean(row["chi_square"][part]["mean"] for row in rows))
                               for part in ("original", "encrypted"))) for name, rows in groups.items()])
    lines.extend([f"[Şekil 5.2 · Kanal histogramları]({links['hist']})", "",
                  "Tekdüze dağılım için beklenen ki-kare yaklaşık 255’tir. N/256 küçük olduğunda tablo betimleyicidir ve anlamlılık testi olarak kullanılmaz.", "",
                  "## 5.4 Anahtar hassasiyeti", "",
                  "Üretim akışındaki çözme denemesinde parolanın son karakteri değiştirildi. Kontrollü bölge deneyinde aynı salt ve nonce, iki farklı paroladan türetilen iki anahtarla kullanıldı. "
                  "NPCR ve UACI, GCM etiketini dışarıda bırakarak piksel bileşenleri üzerinden hesaplandı.", ""])
    rejected = sum(image["wrong_password_rejected"] for image in images)
    key_npcr, key_uaci = (mean(row["password_sensitivity"][metric] for row in regions) for metric in ("npcr", "uaci"))
    _table(lines, ("Ölçüm", "Sonuç", "Referans"),
           [("Yanlış parola reddi", f"{rejected}/{image_count} (%{_format(100 * rejected / image_count, 2)})", "%100"),
            ("Ortalama NPCR", f"%{_format(key_npcr, 2)}", "%99,61"), ("Ortalama UACI", f"%{_format(key_uaci, 2)}", "%33,46")])
    lines.extend([f"[Şekil 5.3 · Yanlış anahtarın sayaç akışı]({links['key']})", "",
                  "Şekilde GCM veri sayaç başlangıcıyla AES-CTR kullanılarak yalnızca açıklama amacıyla gürültü üretildi. "
                  "Sistem parola veya etiket kontrolü başarısız olduğunda çözülmüş görüntü çıktısı vermez.", "",
                  "## 5.5 Nonce tekrarı", "",
                  "Bir pikselin tek bileşeninde bir bit değiştirildi. Aynı anahtarla önce aynı nonce, ardından farklı nonce kullanıldı. "
                  "Aynı nonce sayaç akışını tekrarladığı için şifreli metinlerin XOR’u düz metinlerin XOR’una eşittir. Yalnızca değişen bayt farklı çıkar.", ""])
    reuse_npcr, reuse_uaci = (mean(row["nonce_reuse"][metric] for row in regions) for metric in ("npcr", "uaci"))
    fresh_npcr, fresh_uaci = (mean(row["fresh_nonce"][metric] for row in regions) for metric in ("npcr", "uaci"))
    exact_nonce = sum(row["nonce_reuse"]["xor_equal"] and math.isclose(row["nonce_reuse"]["npcr"], row["nonce_reuse"]["expected_npcr"])
                      for row in regions)
    _table(lines, ("Koşul", "Ort. NPCR (%)", "Ort. UACI (%)", "Referans NPCR (%)"),
           [("Aynı nonce", _format(reuse_npcr, 6), _format(reuse_uaci, 6),
             _format(mean(row["nonce_reuse"]["expected_npcr"] for row in regions), 6)),
            ("Yeni nonce", _format(fresh_npcr, 2), _format(fresh_uaci, 2), "99,61")])
    lines.extend([f"[Şekil 5.4 · Nonce tekrarı ve XOR]({links['xor']})", "",
                  f"Tek bayt ve XOR denetimi {exact_nonce}/{len(regions)} bölgede sağlandı. Ayrı XOR şekli için eşitlik "
                  f"{'doğrulandı' if result['xor_example_equal'] else 'doğrulanmadı'}. Yeni nonce için UACI referansı %33,46’dır.", "",
                  "## 5.6 Bütünlük", "",
                  "Her görüntüde Hafta 3 senaryoları ve mevcut CLI bütünlük testleri kullanıldı. CLI’nin gerçek giriş noktası aynı süreçte çalıştırıldı. "
                  "Birden fazla alt durum içeren test, tüm alt durumlar başarılıysa başarılı sayıldı.", ""])
    integrity = _integrity_totals(images)
    _table(lines, ("Küme", "Senaryo", "Başarılı / toplam", "Başarı (%)"),
           [(suite, name, f"{ok}/{total}", _format(100 * ok / total, 2)) for (suite, name), (ok, total) in integrity.items()])
    lines.extend([f"[Şekil 5.1 · Bütünlük senaryoları]({links['stats']})", "",
                  "Bölge içi değişiklik GCM etiketiyle, bölge dışı değişiklik ise tüm görüntüyü kapsayan HMAC ile denetlenir. "
                  "Beklenen davranıştan sapmalar aşağıda ve ham JSON’da saklanır.", "",
                  "## 5.7 Kayıpsızlık", "",
                  "Şifreli görüntü PNG olarak belleğe kodlanıp tekrar okundu. Çözülmüş piksel dizisi özgün diziyle MSE, PSNR ve SHA-256 üzerinden karşılaştırıldı. "
                  "SHA-256 değerleri dosya kabı yerine piksel baytlarından hesaplandı.", ""])
    _table(lines, ("Görüntü", "MSE", "PSNR (dB)", "SHA-256 eşit"),
           [(image["filename"], _format(image["lossless"]["mse"], 6), _format(image["lossless"]["psnr_db"]),
             "Evet" if image["lossless"]["sha256_equal"] else "Hayır") for image in images])
    lossless = sum(image["lossless"]["sha256_equal"] and image["lossless"]["integrity_ok"]
                   and image["lossless"]["mse"] == 0 for image in images)
    lines.extend([f"[Şekil 5.1 · Görüntü başına karesel hata]({links['stats']})", "",
                  f"Piksel eşitliği ve bütünlük birlikte {lossless}/{image_count} görüntüde sağlandı. Sıfır MSE için PSNR sonsuzdur.", "",
                  "## 5.8 Performans", "",
                  f"1.024 × 1.024 piksellik sabit sentetik girdide her alan için {result['benchmark']['repeats']} tekrarın medyanı alındı. "
                  "Bölge sürelerinde anahtar hazırdır. PBKDF2-HMAC-SHA256 ayrı ölçüldü. Seçici ve tam görüntü süreleri anahtar türetme "
                  "ve bütünlük işlemlerini içerir, PNG kodlamasını ve disk işlemlerini hariç tutar. Alan hesabında örtüşen pikseller bir kez sayıldı.", ""])
    _table(lines, ("Alan / işlem", "Şifreleme (ms)", "Çözme (ms)", "Ayrı maliyet (ms)"),
           [(row["pixels"], _format(row["encrypt_median_ms"]), _format(row["decrypt_median_ms"]), "—")
            for row in result["benchmark"]["sizes"]] + [("PBKDF2", "—", "—", _format(result["benchmark"]["kdf_median_ms"]))])
    perf_keys = ("selective_encrypt_ms", "selective_decrypt_ms", "full_encrypt_ms", "full_decrypt_ms")
    performance = [image["performance"] for image in images]
    _table(lines, ("Görüntü", "Seçici alan (%)", "Seçici şifrele (ms)", "Seçici çöz (ms)", "Tam şifrele (ms)", "Tam çöz (ms)"),
           [(image["filename"], _format(100 * row["area_ratio"], 2), *(_format(row[key]) for key in perf_keys))
            for image, row in zip(images, performance)] +
           [("Medyan", _format(100 * median(row["area_ratio"] for row in performance), 2),
             *(_format(median(row[key] for row in performance)) for key in perf_keys))])
    lines.extend([f"[Şekil 5.5 · Bölge alanına göre süre]({links['perf']})", "",
                  "Tam şifrelemede alan oranı %100’dür. Çok sayıda küçük bölgenin ayrı doğrulanması ve sabit anahtar türetme maliyeti nedeniyle süre kazancı alan kazancıyla aynı oranda olmayabilir.", "",
                  "## Beklenen değerlerden sapmalar", ""])
    deviations = []
    if rejected != image_count:
        deviations.append(f"Tek karakteri farklı parola reddi {rejected}/{image_count} kaldı.")
    if exact_nonce != len(regions) or not result["xor_example_equal"]:
        deviations.append("Nonce tekrarı için tek bayt farkı veya XOR eşitliği tüm denemelerde sağlanmadı.")
    for title, npcr, uaci in (("Anahtar değişimi", key_npcr, key_uaci), ("Yeni nonce", fresh_npcr, fresh_uaci)):
        if abs(npcr - 99.609375) > 0.5 or abs(uaci - 33.463542) > 1:
            deviations.append(f"{title}: NPCR %{_format(npcr, 2)}, UACI %{_format(uaci, 2)}. Değerlerden en az biri referansa ayrılan betimleyici toleransı aştı.")
    for direction, (title, _, encrypted_r, _, _) in zip(DIRECTIONS, correlation):
        value = _mean(row["correlation"][direction]["encrypted"] for row in regions)
        if value is None or abs(value) > 0.1:
            deviations.append(f"{title} şifreli korelasyon, sıfır çevresindeki ±0,1 aralığında tanımlı bir ortalama vermedi: {encrypted_r}.")
    for (suite, name), (ok, total) in integrity.items():
        if ok != total:
            deviations.append(f"{suite} · {name}: {ok}/{total} başarılı.")
    if lossless != image_count or not all(row["full_round_trip_ok"] for row in performance):
        deviations.append(f"Kayıpsızlık veya bütünlük sonuçları tüm seçici ve tam denemelerde sağlanmadı. Seçici: {lossless}/{image_count}.")
    lines.extend([f"- {item}" for item in deviations] or ["Belirtilen denetimlerde sapma kaydedilmedi."])
    raw_link = Path(os.path.relpath(output / "results.json", report_path.parent)).as_posix()
    lines.extend(["", f"[Görüntü, bölge ve tekrar bazındaki ham ölçümler]({raw_link})", ""])
    return "\n".join(lines)


def main(argv=None):
    """Komut satırı girdilerini alır ve ölçüm çıktılarını yazar."""
    setup_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="Ölçülecek en fazla görüntü sayısı.")
    parser.add_argument("--seed", type=int, default=42, help="Kontrollü deney ve örnekleme tohumu.")
    parser.add_argument("--quick", action="store_true", help="İki görüntüye kadar ölç ve bir performans tekrarı yap.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT, help="Çıktı klasörü. Varsayılan: output/week5/.")
    args = parser.parse_args(argv)
    if (args.limit is not None and args.limit < 1) or args.seed < 0:
        parser.error("Görüntü sınırı pozitif, tohum ise sıfır veya pozitif olmalıdır.")
    limit = min(args.limit or 2, 2) if args.quick else args.limit
    output = args.out.resolve()
    report_path = (PROJECT_ROOT / "docs/guvenlik_analizi.md" if output == DEFAULT_OUTPUT.resolve() and limit is None
                   else output / "guvenlik_analizi.md")
    try:
        result = run_analysis(PROJECT_ROOT / "images/selected", output, args.seed, limit=limit, quick=args.quick)
        (output / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(_report(result, output, report_path), encoding="utf-8")
    except (ImageFormatError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"Ölçüm tamamlanamadı: {error}")
        return 1
    print(f"Ham sonuçlar: {output / 'results.json'}\nRapor: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
