"""CLI ve arayüzün paylaştığı bellek içi şifreleme işlemleri."""

import json
from io import BytesIO
from time import perf_counter

from src.crypto_core import WrongPasswordError, decrypt_image, encrypt_image
from src.image_io import decode_image, encode_png
from src.metadata import MetadataError, read_metadata_from_png, write_png_metadata


def password_warnings(password) -> list[str]:
    """Parola için bağlayıcı olmayan uyarıları döndürür."""
    return ["Uyarı: parola 8 karakterden kısa."] if len(password) < 8 else []


def encrypt_regions(image, regions, password):
    """Seçilen bölgeleri şifreler ve geçerli bölge gerektirir."""
    encrypted, metadata = encrypt_image(image, regions, password)
    if not metadata["regions"]:
        raise ValueError("Görüntü içinde geçerli bölge bulunamadı.")
    return encrypted, metadata


def decrypt_regions(image, metadata, password):
    """Görüntüyü ve ortak raporu döndürür, bütünlük hatasında görüntüyü eler."""
    decrypted, report = decrypt_image(image, metadata, password)
    return (decrypted if report["all_ok"] else None), report


def encrypt_to_bytes(image, regions, password, embed_metadata=False):
    """Şifreli PNG, varsa ayrı JSON ve işlem özetini bellekte üretir."""
    start = perf_counter()
    # PNG kod çözücü tek kanallı görüntüyü iki boyutlu döndürür.
    if image.ndim == 3 and image.shape[2] == 1:
        image = image[:, :, 0]
    encrypted, metadata = encrypt_regions(image, regions, password)
    png_bytes = encode_png(encrypted)
    metadata_bytes = None
    if embed_metadata:
        target = BytesIO()
        write_png_metadata(BytesIO(png_bytes), target, metadata)
        png_bytes = target.getvalue()
    else:
        metadata_bytes = (json.dumps(metadata, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return png_bytes, metadata_bytes, {"region_count": len(metadata["regions"]),
                                       "elapsed_ms": (perf_counter() - start) * 1000}


def decrypt_from_bytes(png_bytes, metadata_bytes, password):
    """Yalnızca bütünlüğü doğrulanmış görüntüyü ve ortak raporu döndürür."""
    image, _ = decode_image(png_bytes, allowed_formats=("PNG",))
    if metadata_bytes is None:
        metadata = read_metadata_from_png(BytesIO(png_bytes))
    else:
        try:
            metadata = json.loads(metadata_bytes.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as error:
            raise MetadataError("Metadata JSON dosyası okunamadı.") from error
    try:
        return decrypt_regions(image, metadata, password)
    except WrongPasswordError:
        return None, {"password_ok": False, "image_integrity_ok": None, "regions": [], "all_ok": False}


def verify_from_bytes(png_bytes, metadata_bytes, password):
    """Çözme çıktısını saklamadan ortak doğrulama raporunu döndürür."""
    _, report = decrypt_from_bytes(png_bytes, metadata_bytes, password)
    return report
