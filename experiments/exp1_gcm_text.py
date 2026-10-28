"""AES-256-GCM ile metin şifrelemeyi ve bütünlük doğrulamayı dener."""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def main():
    anahtar = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    metin = b"TC: 12345678901 - Ayse Yilmaz"
    aes = AESGCM(anahtar)
    sifreli = aes.encrypt(nonce, metin, None)
    print(f"Anahtar (hex): {anahtar.hex()}")
    print(f"Nonce (hex): {nonce.hex()}")
    print(f"Orijinal metin: {metin.decode('utf-8')} ({len(metin)} bayt)")
    print(f"Şifreli veri (hex, etiket dahil): {sifreli.hex()} ({len(sifreli)} bayt)")
    print(f"GCM etiketi (tag): {sifreli[-16:].hex()}")
    print(f"Çözülmüş metin: {aes.decrypt(nonce, sifreli, None).decode('utf-8')}")
    print("\n--- Bütünlük testleri ---")

    degistirilmis = bytearray(sifreli)
    degistirilmis[0] ^= 1
    try:
        aes.decrypt(nonce, bytes(degistirilmis), None)
    except InvalidTag:
        print("✔ Şifreli veride tek bit değişikliği tespit edildi")
    else:
        raise AssertionError("Şifreli veri değişikliği tespit edilemedi")

    farkli_anahtar = AESGCM.generate_key(bit_length=256)
    while farkli_anahtar == anahtar:
        farkli_anahtar = AESGCM.generate_key(bit_length=256)
    try:
        AESGCM(farkli_anahtar).decrypt(nonce, sifreli, None)
    except InvalidTag:
        print("✔ Yanlış anahtar tespit edildi")
    else:
        raise AssertionError("Yanlış anahtar tespit edilemedi")

    # Aynı anahtarla aynı nonce'un tekrar kullanılması yalnızca bu test içindir;
    # gerçek kodda asla yapılmamalıdır.
    aad_sifreli = aes.encrypt(nonce, metin, b'{"box":[120,80,200,200]}')
    try:
        aes.decrypt(nonce, aad_sifreli, b'{"box":[121,80,200,200]}')
    except InvalidTag:
        print("✔ AAD değişikliği tespit edildi")
    else:
        raise AssertionError("AAD değişikliği tespit edilemedi")


if __name__ == "__main__":
    main()
