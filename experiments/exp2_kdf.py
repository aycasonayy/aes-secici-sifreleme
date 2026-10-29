"""PBKDF2 ile parola ve salt etkisini, ayrıca türetme sürelerini karşılaştırır."""

import os
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.console import setup_console

setup_console()


def derive_key(password, salt, iterations=200_000):
    """UTF-8 paroladan PBKDF2-HMAC-SHA256 ile 32 bayt anahtar türetir."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterations
    )
    return kdf.derive(password.encode("utf-8"))


def main():
    salt1 = os.urandom(16)
    salt2 = os.urandom(16)
    while salt2 == salt1:
        salt2 = os.urandom(16)
    key = derive_key("gizli123", salt1)
    print(f"Aynı parola + aynı salt → anahtarlar eşit mi: {key == derive_key('gizli123', salt1)}")
    print(f"Aynı parola + farklı salt → anahtarlar eşit mi: {key == derive_key('gizli123', salt2)}")
    print("\nAynı salt ile anahtarların ilk 32 hex karakteri:")
    print(f"gizli123: {key.hex()[:32]}")
    print(f"gizli124: {derive_key('gizli124', salt1).hex()[:32]}")
    print("\n--- İterasyon sayısı ve süre ---")
    print(f"{'İterasyon':>12} | {'Süre (ms)':>12}")
    print("-" * 27)
    for iterations in (1_000, 100_000, 200_000, 600_000):
        start_time = time.perf_counter()
        derive_key("gizli123", salt1, iterations)
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        print(f"{iterations:>12,d} | {elapsed_ms:>12.3f}")


if __name__ == "__main__":
    main()
