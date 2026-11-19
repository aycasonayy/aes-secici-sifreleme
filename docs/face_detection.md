# Hafta 4 — İlk Otomatik Yüz Tespiti

`src/roi.py` içindeki `detect_faces(image)` yalnızca görüntü piksellerini kullanır;
`labels.json` okumaz. `uint8` gri, BGR, BGRA ve `(H, W, 1)` dizilerini destekler.
Kaynak görüntüyü değiştirmeden aşağıdaki biçimde sonuç üretir:

```python
from src.roi import detect_faces

regions = detect_faces(image)
# [{"label": "face", "bbox": [x, y, w, h]}, ...]
```

Bu biçim mevcut `encrypt_image()` bölge girdisiyle uyumludur. Uygulamanın CLI'sine
veya arayüzüne entegrasyon yapılmamıştır. Geçersiz/boş görüntü `ValueError` üretir.
Yüz bulunamazsa boş liste döner. Model veya OpenCV tespit hatasında sahte kutu
üretilmez; boş listeyle birlikte `RuntimeWarning` verilir. Değerlendirme betiği bu
uyarıları hata olarak ele alır; çalışmayan modeli sıfır tespit gibi raporlamaz.

## Model ve Ortam

OpenCV paketinin `cv2.data.haarcascades` klasöründeki
`haarcascade_frontalface_default.xml` kullanılır. Model dosyası repository'ye
kopyalanmaz, çalışma sırasında indirme yapılmaz. XML Python ile okunup OpenCV'ye
bellekten yüklenir; Türkçe Windows dosya yolları desteklenir.

İnceleme ortamındaki OpenCV 5.0.0.93 paketinde `CascadeClassifier` ve XML modeli
bulunmadığından gereksinim `opencv-python>=4.12,<5` olarak sınırlandırılmıştır.
Doğrulama OpenCV 4.14.0.94 paketiyle (`cv2.__version__ == "4.14.0"`) yapılmıştır.
Paketin model dosyalarına ilişkin açıklaması:
[OpenCV-Python paket belgeleri](https://pypi.org/project/opencv-python/).

Gri tonlamaya dönüşüm ve histogram eşitlemenin ardından `scaleFactor=1.1`,
`minNeighbors=5`, `minSize=(24,24)` kullanılır. Kutular görüntüye kırpılır; boş ve
geçersiz kutular atılır. Büyük kutuya öncelik veren bastırma ile IoU > 0,50 olan
tekrarlar elenir. Parametreler bu veri setindeki sonucu yükseltmek için taranmadı.

## Tekrarlanabilir Değerlendirme

```powershell
.\run.ps1 -B experiments/evaluate_face_detection.py --visualize
.\run.ps1 -B experiments/evaluate_face_detection.py --json
```

İkinci komut tüm tespit kutularını, eşleşmeleri ve sonuçları standart çıktıya JSON
olarak yazar. İlk komut 36 işaretli görseli geçici dizinde üretip işlem sonunda
temizler; mevcut `output/`, görüntü ve etiket dosyalarını değiştirmez. Görsellerde
eşleşmiş gerçek kutular yeşil, kaçırılanlar kırmızı; eşleşmiş tespitler mavi,
eşleşmeyen tespitler sarıdır.

Yalnızca `label == "face"` etiketleri gerçek yüz olarak sayılır. 22 plaka etiketi
bu toplama dahil değildir. Yüz etiketi olmayan görüntüler değerlendirmede kalır;
bu görüntülerdeki yüz tespitleri yanlış pozitif sayılır. IoU ≥ 0,50 ile en fazla
sayıda bire bir eşleşme bulunur. Bir gerçek yüz birden fazla TP oluşturamaz.
Güven puanı veya AP hesaplanmaz. Precision ve recall tüm kutular üzerinden mikro
olarak hesaplanır; sıfır paydalı metrikler `tanımsız` olarak gösterilir.

| Ölçüm | Sonuç |
| --- | ---: |
| Görüntü | 36 |
| Gerçek yüz | 632 |
| Tespit | 42 |
| Doğru pozitif (TP) | 24 |
| Yanlış pozitif (FP) | 18 |
| Kaçırılan yüz (FN) | 608 |
| Precision: TP / (TP + FP) | %57,14 |
| Recall: TP / (TP + FN) | %3,80 |
| Yalnızca eşleşmiş çiftlerde ortalama IoU | 0,62519 |

FP, belirtilen eşikte gerçek etiketle eşleşmeyen tespittir; kutu uyumsuzluğu
nedeniyle gerçek bir yüz tespiti de bu sınıfa girebilir. Ortalama IoU yalnızca
eşleşen 24 çift içindir; kaçırılan 608 yüzü temsil etmez.

| Görüntü | Gerçek yüz | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: |
| image_01.png | 0 | 0 | 1 | 0 |
| image_02.png | 0 | 0 | 0 | 0 |
| image_03.png | 0 | 0 | 0 | 0 |
| image_04.png | 0 | 0 | 0 | 0 |
| image_05.png | 0 | 0 | 1 | 0 |
| image_06.png | 9 | 0 | 2 | 9 |
| image_07.png | 147 | 1 | 0 | 146 |
| image_08.png | 4 | 3 | 0 | 1 |
| image_09.png | 14 | 1 | 1 | 13 |
| image_10.png | 73 | 1 | 1 | 72 |
| image_11.png | 3 | 2 | 0 | 1 |
| image_12.png | 11 | 5 | 0 | 6 |
| image_13.png | 3 | 1 | 0 | 2 |
| image_14.png | 309 | 0 | 2 | 309 |
| image_15.png | 2 | 0 | 0 | 2 |
| image_16.png | 8 | 0 | 1 | 8 |
| image_17.png | 2 | 0 | 1 | 2 |
| image_18.png | 1 | 1 | 1 | 0 |
| image_19.png | 1 | 0 | 0 | 1 |
| image_20.png | 2 | 0 | 1 | 2 |
| image_21.png | 0 | 0 | 0 | 0 |
| image_22.png | 1 | 1 | 0 | 0 |
| image_23.png | 5 | 2 | 3 | 3 |
| image_24.png | 8 | 6 | 0 | 2 |
| image_25.png | 29 | 0 | 1 | 29 |
| image_26.png | 0 | 0 | 0 | 0 |
| image_27.png | 0 | 0 | 0 | 0 |
| image_28.png | 0 | 0 | 0 | 0 |
| image_29.png | 0 | 0 | 0 | 0 |
| image_30.png | 0 | 0 | 0 | 0 |
| image_31.png | 0 | 0 | 0 | 0 |
| image_32.png | 0 | 0 | 0 | 0 |
| image_33.png | 0 | 0 | 1 | 0 |
| image_34.png | 0 | 0 | 1 | 0 |
| image_35.png | 0 | 0 | 0 | 0 |
| image_36.png | 0 | 0 | 0 | 0 |

## Sınırlamalar

Bu ilk sürüm, bu veri setinde tek başına güvenilir gizleme sağlayamaz. 632 yüz
kutusunun 574'ünün en az bir kenarı 24 pikselden küçüktür; bu, seçilen minimum
pencereyle veri seti arasındaki ölçek uyumsuzluğunu gösterir. Önden yüz modeli,
küçük/uzak yüzler, profil, örtülme ve kalabalık görüntülerde sınırlıdır. Bu etkenler
tek tek ayrıştırılmadığından kaçırmaların tamamı yalnızca boyuta bağlanamaz.
Tekrar bastırma yakın yüzleri de birleştirebilir. Sonuçlar yalnızca mevcut 36
görüntüye aittir; genel doğruluk garantisi değildir. Sonraki aşamada manuel kontrol
ve daha güçlü bir dedektör ayrıca değerlendirilmelidir.
