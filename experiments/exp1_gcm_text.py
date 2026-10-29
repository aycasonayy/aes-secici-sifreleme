"""AES-256-GCM ile metin şifrelemeyi ve bütünlük doğrulamayı dener."""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.console import setup_console

setup_console()


def main():
    key = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    text = b"TC: 12345678901 - Ayse Yilmaz"
    aes = AESGCM(key)
    ciphertext = aes.encrypt(nonce, text, None)
    print(f"Anahtar (hex): {key.hex()}")
    print(f"Nonce (hex): {nonce.hex()}")
    print(f"Orijinal metin: {text.decode('utf-8')} ({len(text)} bayt)")
    print(f"Şifreli veri (hex, etiket dahil): {ciphertext.hex()} ({len(ciphertext)} bayt)")
    print(f"GCM etiketi (tag): {ciphertext[-16:].hex()}")
    print(f"Çözülmüş metin: {aes.decrypt(nonce, ciphertext, None).decode('utf-8')}")
    print("\n--- Bütünlük testleri ---")

    tampered = bytearray(ciphertext)
    tampered[0] ^= 1
    try:
        aes.decrypt(nonce, bytes(tampered), None)
    except InvalidTag:
        print("✔ Şifreli veride tek bit değişikliği tespit edildi")
    else:
        raise AssertionError("Şifreli veri değişikliği tespit edilemedi")

    different_key = AESGCM.generate_key(bit_length=256)
    while different_key == key:
        different_key = AESGCM.generate_key(bit_length=256)
    try:
        AESGCM(different_key).decrypt(nonce, ciphertext, None)
    except InvalidTag:
        print("✔ Yanlış anahtar tespit edildi")
    else:
        raise AssertionError("Yanlış anahtar tespit edilemedi")

    # Aynı anahtarla aynı nonce'un tekrar kullanılması yalnızca bu test içindir;
    # gerçek kodda asla yapılmamalıdır.
    aad_ciphertext = aes.encrypt(nonce, text, b'{"box":[120,80,200,200]}')
    try:
        aes.decrypt(nonce, aad_ciphertext, b'{"box":[121,80,200,200]}')
    except InvalidTag:
        print("✔ AAD değişikliği tespit edildi")
    else:
        raise AssertionError("AAD değişikliği tespit edilemedi")


if __name__ == "__main__":
    main()
