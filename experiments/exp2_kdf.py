"""PBKDF2 ile parola ve salt etkisini, ayrıca türetme sürelerini karşılaştırır."""

import os
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


def anahtar_turet(parola, salt, iterasyon=200_000):
    """UTF-8 paroladan PBKDF2-HMAC-SHA256 ile 32 bayt anahtar türetir."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterasyon
    )
    return kdf.derive(parola.encode("utf-8"))


def main():
    salt1 = os.urandom(16)
    salt2 = os.urandom(16)
    while salt2 == salt1:
        salt2 = os.urandom(16)
    anahtar = anahtar_turet("gizli123", salt1)
    print(f"Aynı parola + aynı salt → anahtarlar eşit mi: {anahtar == anahtar_turet('gizli123', salt1)}")
    print(f"Aynı parola + farklı salt → anahtarlar eşit mi: {anahtar == anahtar_turet('gizli123', salt2)}")
    print("\nAynı salt ile anahtarların ilk 32 hex karakteri:")
    print(f"gizli123: {anahtar.hex()[:32]}")
    print(f"gizli124: {anahtar_turet('gizli124', salt1).hex()[:32]}")
    print("\n--- İterasyon sayısı ve süre ---")
    print(f"{'İterasyon':>12} | {'Süre (ms)':>12}")
    print("-" * 27)
    for iterasyon in (1_000, 100_000, 200_000, 600_000):
        baslangic = time.perf_counter()
        anahtar_turet("gizli123", salt1, iterasyon)
        sure_ms = (time.perf_counter() - baslangic) * 1000
        print(f"{iterasyon:>12,d} | {sure_ms:>12.3f}")


if __name__ == "__main__":
    main()
