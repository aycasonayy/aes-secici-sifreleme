"""Şifreli görüntülere ait metadata kayıtlarını yönetir."""

import json
import os
import tempfile
from pathlib import Path

class MetadataError(ValueError):
    """Metadata okuma ve biçim hatalarını bildirir."""


REQUIRED_FIELDS = {"version", "kdf", "image_shape", "regions", "image_hmac"}
KDF_FIELDS = {"algorithm", "iterations", "salt", "key_check"}
REGION_FIELDS = {"id", "label", "box", "nonce", "tag"}
FORBIDDEN_FIELDS = {"password", "parola", "secret", "secret_key", "private_key", "aes_key", "enc_key", "mac_key"}
MAX_KDF_ITERATIONS = 2_000_000


def validate_kdf_iterations(iterations):
    """Dış girdinin PBKDF2 iş yükünü sınırlar; boolean değerleri kabul etmez."""
    if type(iterations) is not int or not 1 <= iterations <= MAX_KDF_ITERATIONS:
        raise MetadataError(
            f"PBKDF2 iterasyon sayısı 1 ile {MAX_KDF_ITERATIONS:,} arasında "
            "bir tam sayı olmalıdır (boolean kabul edilmez).")


def assert_no_secrets(data):
    """JSON içindeki gizli anahtar/parola isimli alanları reddeder."""
    if isinstance(data, dict):
        for name, value in data.items():
            if str(name).lower() in FORBIDDEN_FIELDS:
                raise MetadataError(f"Gizli bilgi alanı metadata'ya yazılamaz: {name}")
            assert_no_secrets(value)
    elif isinstance(data, (list, tuple)):
        for value in data:
            assert_no_secrets(value)


def _is_hex(value, byte_length):
    if not isinstance(value, str) or len(value) != 2 * byte_length:
        return False
    try:
        bytes.fromhex(value)
    except ValueError:
        return False
    return True


def validate_metadata(data):
    """Metadata biçimini denetler; kriptografik doğrulama yapmaz."""
    if not isinstance(data, dict):
        raise MetadataError("Metadata bir JSON nesnesi olmalıdır.")
    assert_no_secrets(data)

    if not REQUIRED_FIELDS.issubset(data):
        raise MetadataError(f"Eksik metadata alanları: {sorted(REQUIRED_FIELDS - data.keys())}")
    if type(data["version"]) is not int or data["version"] != 1:
        raise MetadataError("Desteklenmeyen metadata sürümü.")

    kdf = data["kdf"]
    if not isinstance(kdf, dict) or not KDF_FIELDS.issubset(kdf):
        raise MetadataError("Eksik veya geçersiz KDF bilgileri.")
    if kdf["algorithm"] != "PBKDF2-HMAC-SHA256":
        raise MetadataError("Desteklenmeyen KDF algoritması.")
    validate_kdf_iterations(kdf["iterations"])
    if not _is_hex(kdf["salt"], 16):
        raise MetadataError("Salt 16 baytlık hex metin olmalıdır.")
    if not _is_hex(kdf["key_check"], 32):
        raise MetadataError("Key check 32 baytlık hex metin olmalıdır.")

    shape = data["image_shape"]
    if (not isinstance(shape, list) or len(shape) not in (2, 3)
            or any(type(n) is not int or n < 1 for n in shape)):
        raise MetadataError("Geçersiz görüntü boyutu.")
    if len(shape) == 3 and shape[2] not in (1, 3, 4):
        raise MetadataError("Desteklenmeyen kanal sayısı.")
    height, width = shape[:2]

    regions = data["regions"]
    if not isinstance(regions, list):
        raise MetadataError("Bölgeler liste olmalıdır.")
    seen = set()
    for region in regions:
        if not isinstance(region, dict) or not REGION_FIELDS.issubset(region):
            raise MetadataError("Eksik bölge bilgileri.")
        if not isinstance(region["id"], (str, int)) or isinstance(region["id"], bool) or not str(region["id"]):
            raise MetadataError("Geçersiz bölge kimliği.")
        if str(region["id"]) in seen:
            raise MetadataError("Tekrarlanan bölge kimliği.")
        seen.add(str(region["id"]))
        if not isinstance(region["label"], str):
            raise MetadataError("Geçersiz bölge etiketi.")
        box = region["box"]
        if (not isinstance(box, list) or len(box) != 4
                or any(type(n) is not int for n in box)):
            raise MetadataError("Bölge koordinatları [x, y, w, h] olmalıdır.")
        x, y, w, h = box
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
            raise MetadataError("Bölge görüntü sınırlarının dışında.")
        if not _is_hex(region["nonce"], 12):
            raise MetadataError("Nonce 12 baytlık hex metin olmalıdır.")
        if not _is_hex(region["tag"], 16):
            raise MetadataError("GCM tag 16 baytlık hex metin olmalıdır.")

    if not _is_hex(data["image_hmac"], 32):
        raise MetadataError("Image HMAC 32 baytlık hex metin olmalıdır.")
    return True


def save_metadata(data, image_path):
    """Metadata'yı görüntünün yanında .meta.json dosyasına kaydeder."""
    validate_metadata(data)
    image_path = Path(image_path)
    target = image_path.with_suffix(".meta.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_name = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=target.parent,
                                         prefix=".metadata-", suffix=".tmp",
                                         delete=False) as handle:
            tmp_name = handle.name
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, target)
    finally:
        if tmp_name is not None and os.path.exists(tmp_name):
            os.unlink(tmp_name)
    return target


def load_metadata(image_path):
    """Görüntü yoluna karşılık gelen metadata dosyasını okur ve kontrol eder."""
    path = Path(image_path)
    target = path if path.name.endswith(".meta.json") else path.with_suffix(".meta.json")
    try:
        with target.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise MetadataError(f"Metadata okunamadı: {exc}") from exc
    validate_metadata(data)
    return data


def embed_metadata_in_png(png_path, metadata):
    """Doğrulanmış üst veriyi PNG metin bloğuna ekler."""
    write_png_metadata(png_path, png_path, metadata)


def write_png_metadata(source_png, target_png, metadata):
    """PNG metin bloğunu dosya yoluna veya bellek akışına yazar."""
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo

    validate_metadata(metadata)
    info = PngInfo()
    info.add_text("aes_selective_meta", json.dumps(metadata, ensure_ascii=False))
    with Image.open(source_png) as source:
        if source.format != "PNG":
            raise MetadataError("Metadata yalnızca PNG görüntüsüne gömülebilir.")
        source.load()
        image = source.copy()
    image.save(target_png, format="PNG", pnginfo=info)


def read_metadata_from_png(png_path):
    """PNG içindeki üst veriyi okuyup biçimini denetler."""
    from PIL import Image

    try:
        with Image.open(png_path) as image:
            payload = image.info.get("aes_selective_meta")
        if payload is None:
            raise MetadataError("PNG içinde gömülü metadata bulunamadı.")
        data = json.loads(payload)
    except (OSError, UnicodeError, ValueError, TypeError) as error:
        raise MetadataError(f"Gömülü metadata okunamadı: {error}") from error
    validate_metadata(data)
    return data
