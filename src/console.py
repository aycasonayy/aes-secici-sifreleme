"""Terminal ve yönlendirilmiş çıktılar için UTF-8 ayarlarını sağlar."""

import sys


def setup_console():
    """Destekleyen çıktı akışlarını güvenle ve tekrar çağrılabilir biçimde ayarlar."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")
