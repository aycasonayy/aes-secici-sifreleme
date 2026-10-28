import json, os, cv2

SECILEN = "images/secilen"
etiketler = json.load(open(os.path.join(SECILEN, "etiketler.json"), encoding="utf-8"))
os.makedirs("output/etiket_kontrol", exist_ok=True)

for ad, bilgi in etiketler.items():
    img = cv2.imread(os.path.join(SECILEN, ad))
    for k in bilgi["kutular"]:
        x, y, w, h = k["bbox"]
        cv2.rectangle(img, (x, y), (x + w, y + h), (0, 255, 0), 2)
        cv2.putText(img, k["sinif"], (x, max(y - 5, 15)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    cv2.imwrite(f"output/etiket_kontrol/{ad}", img)
print("Kontrol görselleri output/etiket_kontrol/ klasöründe.")