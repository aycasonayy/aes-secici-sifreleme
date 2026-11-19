# Sentetik OCR ve Hassas Metin Değerlendirmesi

Motor: tesseract v5.5.3.20260724; görüntü: 12; hassas bölge: 24.
Gerçek OCR motoru kullanılmıştır; referans metin tespit fonksiyonuna verilmez.
Yalnızca yapay, hiçbir gerçek kayıttan alınmayan test belgeleri kullanılmıştır.
Sayıların bir kişiye atanmadığı garanti edilemez; kontrol basamağı kimlik/sahiplik doğrulamaz.
E-posta örnekleri ayrılmış example.invalid alanını kullanır; numaralar aranmaz/sorgulanmaz.
Koordinat eşleştirmesi sınıf bazında bire bir ve IoU ≥ 0,50'dir; IoU yalnızca TP çiftlerindedir.
Bu küçük sentetik küme gerçek kimlik belgelerine genellenemez; parametre taraması yapılmamıştır.

| Akış | TP | FP | FN | Precision | Recall | Ort. IoU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Gerçek OCR + sınıflandırma | 13 | 0 | 11 | %100.00 | %54.17 | 0.96050 |
| İdeal referans metni; OCR YOK | 24 | 0 | 0 | %100.00 | %100.00 | 0.99459 |

İdeal metin satırı bir OCR başarısı değildir; yalnızca sınıflandırma/koordinat mantığı kontrolüdür.
Sayfa metni CER: %3.69.
Hassas alan metni CER: %5.54.
Hassas alan metninin tam kurtarılma oranı: %45.83.
CER Levenshtein uzaklığı / referans karakter sayısıdır; sayfada boşluklar teke indirilir, harf büyüklüğü korunur.
Alan metni ölçümünde gerçek kutudaki OCR kelime merkezleri seçilir; sayılarda ayraçlar, e-postada boşluklar kaldırılır.
Ham OCR metni ve numaralar bu rapora yazılmaz. Ayrıntılı yöntem: [OCR belgesi](ocr.md).

| Sınıf (gerçek OCR) | TP | FP | FN |
| --- | ---: | ---: | ---: |
| tc_id | 8 | 0 | 0 |
| phone | 4 | 0 | 4 |
| email | 1 | 0 | 7 |

| Görüntü | Gerçek bölge | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: |
| synthetic_01.png | 3 | 1 | 0 | 2 |
| synthetic_02.png | 3 | 2 | 0 | 1 |
| synthetic_03.png | 3 | 1 | 0 | 2 |
| synthetic_04.png | 3 | 1 | 0 | 2 |
| synthetic_05.png | 3 | 3 | 0 | 0 |
| synthetic_06.png | 3 | 2 | 0 | 1 |
| synthetic_07.png | 3 | 1 | 0 | 2 |
| synthetic_08.png | 3 | 2 | 0 | 1 |
| synthetic_09.png | 0 | 0 | 0 | 0 |
| synthetic_10.png | 0 | 0 | 0 | 0 |
| synthetic_11.png | 0 | 0 | 0 | 0 |
| synthetic_12.png | 0 | 0 | 0 | 0 |
