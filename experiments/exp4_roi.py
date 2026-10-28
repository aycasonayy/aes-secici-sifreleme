"""Manuel seçim veya hazır etiketlerle hassas görüntü bölgelerini gösterir."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def kutu_kirp(bbox, W, H):
    """[x, y, w, h] kutusunu sınırlara kırpar; boş kutunun boyutlarını sıfırlar."""
    if len(bbox) != 4:
        raise ValueError("Her kutu dört koordinat içermelidir: [x, y, w, h].")
    x, y, w, h = (int(deger) for deger in bbox)
    sol = max(0, min(W, x))
    ust = max(0, min(H, y))
    if w <= 0 or h <= 0:
        return [sol, ust, 0, 0]
    sag = max(0, min(W, x + w))
    alt = max(0, min(H, y + h))
    return [sol, ust, max(0, sag - sol), max(0, alt - ust)]


def kaydet(yol, goruntu):
    """Görüntüyü kaydeder ve yazma hatasını bildirir."""
    if not cv2.imwrite(str(yol), goruntu):
        raise OSError(f"Görüntü kaydedilemedi: {yol}")
    print(f"Kaydedildi: {yol}")


def main():
    ayristirici = argparse.ArgumentParser(description=__doc__)
    ayristirici.add_argument("--mod", choices=("manuel", "etiket"), default="manuel",
                            help="Bölge seçim yöntemi (varsayılan: manuel).")
    ayristirici.add_argument("--goruntu", default="images/secilen/goruntu_01.png",
                            help="İşlenecek görüntünün yolu.")
    args = ayristirici.parse_args()
    yol = Path(args.goruntu)
    goruntu = cv2.imread(str(yol)) if yol.is_file() else None
    if goruntu is None:
        raise ValueError(f"Görüntü bulunamadı veya okunamadı: {yol}")
    H, W = goruntu.shape[:2]
    cikti = Path("output")
    cikti.mkdir(parents=True, exist_ok=True)
    karartilmis = goruntu.copy()

    if args.mod == "manuel":
        print("Fareyle sürükleyerek bir dikdörtgen seçin.")
        print("Her seçimden sonra ENTER veya SPACE tuşuna basın.")
        print("Birden fazla bölge seçebilirsiniz; bitirmek için ESC tuşuna basın.")
        try:
            secimler = cv2.selectROIs("Manuel bolge secimi", goruntu,
                                     showCrosshair=True, fromCenter=False)
        finally:
            cv2.destroyAllWindows()
        kutular = [kutu_kirp(kutu, W, H) for kutu in secimler]
        kutular = [kutu for kutu in kutular if kutu[2] > 0 and kutu[3] > 0]
        print(f"Seçilen geçerli bölge sayısı: {len(kutular)}")
        for kutu in kutular:
            print(kutu)
            x, y, w, h = kutu
            karartilmis[y:y + h, x:x + w] = 0
        kaydet(cikti / "roi_manuel.png", karartilmis)
        return

    etiket_yolu = Path("images/secilen/etiketler.json")
    with etiket_yolu.open(encoding="utf-8-sig") as dosya:
        etiketler = json.load(dosya)
    if yol.name not in etiketler:
        raise ValueError(f"Etiket dosyasında bu görüntü bulunamadı: {yol.name}")
    kayitlar = etiketler[yol.name].get("kutular", [])
    cerceveli = goruntu.copy()
    # Renkler OpenCV'nin BGR kanal sırasına göredir; her sınıfa ayrı ton atanır.
    siniflar = sorted({kayit["sinif"] for kayit in kayitlar})
    renkler = {}
    for sira, sinif in enumerate(siniflar):
        hsv = np.array([[[round(sira * 179 / max(1, len(siniflar))), 230, 255]]],
                       dtype=np.uint8)
        renkler[sinif] = tuple(int(v) for v in cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)[0, 0])
    for kayit in kayitlar:
        x, y, w, h = kutu_kirp(kayit["bbox"], W, H)
        if w == 0 or h == 0:
            continue
        sinif = kayit["sinif"]
        print(f"{sinif}: {[x, y, w, h]}")
        cv2.rectangle(cerceveli, (x, y), (x + w - 1, y + h - 1), renkler[sinif], 2)
        cv2.putText(cerceveli, sinif, (x, max(15, y - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, renkler[sinif], 2, cv2.LINE_AA)
        karartilmis[y:y + h, x:x + w] = 0
    kaydet(cikti / "roi_etiket.png", np.hstack((cerceveli, karartilmis)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, cv2.error) as hata:
        raise SystemExit(f"Hata: {hata}") from None
