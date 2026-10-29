"""Görüntü bölgelerini AES-256-GCM ile korur."""

import json
import os
from numbers import Integral

import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

FORMAT_VERSION = 1
KDF_ITERATIONS = 600_000
SALT_SIZE = 16
NONCE_SIZE = 12
TAG_SIZE = 16


def derive_key(password: str, salt: bytes, iterations: int = KDF_ITERATIONS) -> bytes:
    """Paroladan 32 baytlık anahtar türetir."""
    if not isinstance(password, str):
        raise ValueError("Parola metin olmalıdır.")
    if not isinstance(salt, bytes) or len(salt) != SALT_SIZE:
        raise ValueError("Salt 16 bayt olmalıdır.")
    if type(iterations) is not int or iterations <= 0:
        raise ValueError("İterasyon sayısı pozitif bir tam sayı olmalıdır.")
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt,
                      iterations=iterations).derive(password.encode("utf-8"))


def clip_box(bbox, width, height) -> list | None:
    """Kutuyu sınırlara kırpar; boş kalan kutuları eler."""
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        raise ValueError("Kutu dört tam sayı içermelidir.")
    if any(isinstance(value, bool) or not isinstance(value, Integral) for value in bbox):
        raise ValueError("Kutu koordinatları tam sayı olmalıdır.")
    x, y, w, h = map(int, bbox)
    if w <= 0 or h <= 0:
        return None
    left, top = max(0, x), max(0, y)
    right, bottom = min(width, x + w), min(height, y + h)
    if right <= left or bottom <= top:
        return None
    return [left, top, right - left, bottom - top]


def _build_aad(box, shape) -> bytes:
    """Koordinat, boyut ve sürümü deterministik biçimde kodlar."""
    return json.dumps({"v": FORMAT_VERSION, "box": box, "shape": list(shape)},
                      sort_keys=True, separators=(",", ":")).encode("utf-8")


def _validate_image(image):
    """Desteklenen görüntü türünü denetler."""
    if (not isinstance(image, np.ndarray) or image.dtype != np.uint8
            or image.ndim not in (2, 3) or any(size <= 0 for size in image.shape)):
        raise ValueError("Görüntü boş olmayan iki veya üç boyutlu uint8 dizisi olmalıdır.")


def _validate_box(box, image):
    """Çözmede koordinatları sessizce kırpmadan doğrular."""
    clipped = clip_box(box, image.shape[1], image.shape[0])
    if clipped is None or clipped != list(box):
        raise ValueError("Bölge koordinatları görüntü sınırları içinde olmalıdır.")
    return clipped


def _decode_hex(value, size):
    """Hex alanının biçimini ve bayt uzunluğunu doğrular."""
    if not isinstance(value, str) or len(value) != size * 2:
        raise ValueError("Hex alanının uzunluğu geçersiz.")
    try:
        decoded = bytes.fromhex(value)
    except ValueError as error:
        raise ValueError("Hex alanının biçimi geçersiz.") from error
    if len(decoded) != size:
        raise ValueError("Hex alanının uzunluğu geçersiz.")
    return decoded


def encrypt_region(image, box, key) -> dict:
    """Bölgeyi yerinde şifreler, nonce ve etiketi döndürür."""
    _validate_image(image)
    box = _validate_box(box, image)
    if len(key) != 32:
        raise ValueError("AES-256 anahtarı 32 bayt olmalıdır.")
    x, y, w, h = box
    region = image[y:y+h, x:x+w].copy()
    nonce = os.urandom(NONCE_SIZE)
    encrypted = AESGCM(key).encrypt(nonce, region.tobytes(), _build_aad(box, image.shape))
    ciphertext, tag = encrypted[:-TAG_SIZE], encrypted[-TAG_SIZE:]
    image[y:y+h, x:x+w] = np.frombuffer(ciphertext, dtype=np.uint8).reshape(region.shape)
    return {"box": box, "nonce": nonce.hex(), "tag": tag.hex()}


def decrypt_region(image, region, key) -> None:
    """Bölgeyi doğrulayıp yerinde çözer; doğrulama hatasını iletir."""
    _validate_image(image)
    box = _validate_box(region["box"], image)
    if len(key) != 32:
        raise ValueError("AES-256 anahtarı 32 bayt olmalıdır.")
    nonce = _decode_hex(region["nonce"], NONCE_SIZE)
    tag = _decode_hex(region["tag"], TAG_SIZE)
    x, y, w, h = box
    ciphertext = image[y:y+h, x:x+w].copy()
    plaintext = AESGCM(key).decrypt(nonce, ciphertext.tobytes() + tag,
                                    _build_aad(box, image.shape))
    image[y:y+h, x:x+w] = np.frombuffer(plaintext, dtype=np.uint8).reshape(ciphertext.shape)


def encrypt_image(image, boxes, password) -> tuple[np.ndarray, dict]:
    """Kopya üzerindeki bölgeleri listedeki sırayla şifreler."""
    _validate_image(image)
    encrypted_image = image.copy()
    salt = os.urandom(SALT_SIZE)
    key = derive_key(password, salt)
    # Parola ve türetilen anahtar metadata içinde asla saklanmaz.
    metadata = {
        "version": FORMAT_VERSION,
        "kdf": {"algorithm": "PBKDF2-HMAC-SHA256", "iterations": KDF_ITERATIONS,
                "salt": salt.hex()},
        "image_shape": list(image.shape), "regions": [],
    }
    nonces = set()
    for selection in boxes:
        box = clip_box(selection["bbox"], image.shape[1], image.shape[0])
        if box is None:
            continue
        x, y, w, h = box
        previous = encrypted_image[y:y+h, x:x+w].copy()
        region = encrypt_region(encrypted_image, box, key)
        # Aynı görüntüde çok düşük olasılıklı nonce çakışmasını da engeller.
        while region["nonce"] in nonces:
            encrypted_image[y:y+h, x:x+w] = previous
            region = encrypt_region(encrypted_image, box, key)
        nonces.add(region["nonce"])
        metadata["regions"].append({"id": len(metadata["regions"]),
                                     "label": selection["label"], **region})
    return encrypted_image, metadata


def decrypt_image(encrypted_image, metadata, password) -> tuple[np.ndarray, list[dict]]:
    """Kopyayı çözer ve bölge başına doğrulama raporu döndürür."""
    _validate_image(encrypted_image)
    if metadata.get("image_shape") != list(encrypted_image.shape):
        raise ValueError("Metadata görüntü boyutu ile gerçek görüntü boyutu uyuşmuyor.")
    if type(metadata.get("version")) is not int or metadata["version"] != FORMAT_VERSION:
        raise ValueError("Metadata format sürümü desteklenmiyor.")
    kdf = metadata.get("kdf")
    if not isinstance(kdf, dict) or kdf.get("algorithm") != "PBKDF2-HMAC-SHA256":
        raise ValueError("Anahtar türetme algoritması desteklenmiyor.")
    regions = metadata.get("regions")
    if not isinstance(regions, list):
        raise ValueError("Metadata bölgeleri bir liste olmalıdır.")
    key = derive_key(password, _decode_hex(kdf.get("salt"), SALT_SIZE), kdf.get("iterations"))
    decrypted_image = encrypted_image.copy()
    reports = []
    # Son katman önce çözülür; çakışan ve iç içe bölgeler böyle doğru geri döner.
    for region in reversed(regions):
        report = {"id": region.get("id") if isinstance(region, dict) else None,
                  "label": region.get("label") if isinstance(region, dict) else None,
                  "success": False, "message": ""}
        try:
            if (not isinstance(region, dict) or type(region.get("id")) is not int
                    or not isinstance(region.get("label"), str)):
                raise ValueError("Bölge kimliği veya etiketi geçersiz.")
            decrypt_region(decrypted_image, region, key)
            report.update(success=True, message="Bölge doğrulandı ve çözüldü.")
        except InvalidTag:
            report["message"] = "Doğrulama başarısız: parola yanlış veya bölge/metadata değiştirilmiş."
        except (ValueError, TypeError, KeyError):
            report["message"] = "Bölge metadata alanları eksik veya geçersiz."
        reports.append(report)
    return decrypted_image, reports
