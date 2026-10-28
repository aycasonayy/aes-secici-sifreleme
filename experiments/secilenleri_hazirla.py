import os, json, yaml
from PIL import Image

SECILEN = "images/secilen"
# Ham veri setini taşıdıysanız ilki, taşımadıysanız ikincisi geçerli olur
HAM_ADAYLAR = ["images/ham_veriseti", "images"]
HAM = next(p for p in HAM_ADAYLAR if os.path.exists(os.path.join(p, "data.yaml")))

with open(os.path.join(HAM, "data.yaml"), encoding="utf-8") as f:
    names = yaml.safe_load(f)["names"]
if isinstance(names, dict):
    names = [names[k] for k in sorted(names)]

def etiket_bul(dosya_adi):
    kok = os.path.splitext(dosya_adi)[0]
    for bolum in ["train", "valid", "test"]:
        yol = os.path.join(HAM, bolum, "labels", kok + ".txt")
        if os.path.exists(yol):
            return yol
    return None

goruntuler = sorted(d for d in os.listdir(SECILEN)
                    if d.lower().endswith((".jpg", ".jpeg", ".png"))
                    and not d.startswith("goruntu_"))

etiketler, bulunamayan = {}, []
for i, dosya in enumerate(goruntuler, 1):
    eski_yol = os.path.join(SECILEN, dosya)
    img = Image.open(eski_yol).convert("RGB")
    W, H = img.size
    yeni_ad = f"goruntu_{i:02d}.png"

    kutular = []
    lbl = etiket_bul(dosya)
    if lbl:
        for satir in open(lbl, encoding="utf-8"):
            p = satir.split()
            if len(p) < 5:
                continue
            s = list(map(float, p[1:]))
            if len(s) == 4:
                cx, cy, w, h = s
                x, y, w, h = (cx - w/2)*W, (cy - h/2)*H, w*W, h*H
            else:
                xs, ys = s[0::2], s[1::2]
                x, y = min(xs)*W, min(ys)*H
                w, h = (max(xs)-min(xs))*W, (max(ys)-min(ys))*H
            kutular.append({"sinif": names[int(p[0])],
                            "bbox": [round(x), round(y), round(w), round(h)]})
    else:
        bulunamayan.append(dosya)

    img.save(os.path.join(SECILEN, yeni_ad))
    os.remove(eski_yol)                      # orijinal jpg'yi kaldır
    etiketler[yeni_ad] = {"orijinal": dosya, "boyut": [W, H], "kutular": kutular}
    print(f"✔ {yeni_ad}  ({W}x{H})  {len(kutular)} bölge")

# secilen/ içindeki .txt kopyaları artık gereksiz
for d in os.listdir(SECILEN):
    if d.endswith(".txt"):
        os.remove(os.path.join(SECILEN, d))

with open(os.path.join(SECILEN, "etiketler.json"), "w", encoding="utf-8") as f:
    json.dump(etiketler, f, ensure_ascii=False, indent=2)

print(f"\nToplam {len(etiketler)} görüntü hazırlandı.")
if bulunamayan:
    print("⚠ Etiketi bulunamayanlar:", bulunamayan)