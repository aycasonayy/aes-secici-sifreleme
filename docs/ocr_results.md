# OCR İyileştirmesi: Önce / Sonra

Tesseract v5.5.3.20260724; bütün ölçümler gerçek yerel motorla yapılmıştır, mock kullanılmaz.
Eski rapor değiştirilmeden [ocr_results_baseline.md](ocr_results_baseline.md) içinde korunmuştur.
Eski akış: fast tur+eng, PSM 6, gri, 2×, eski sınıflandırma; yeni akış: aynı ilk geçiş + seçici best yeniden okuma.
Kaynak/model hash'leri ve kurulum: [OCR modelleri](../models/ocr/README.md).

## Ölçüm düzeni

İlk 12 görüntü/24 alan geliştirme kümesidir. Ayrı 16 görüntü/30 alan Tahoma/Times, farklı boyut ve yerleşim kullanır.
İkinci kümede tüm sayfayı best ile okumanın regresyonu görüldüğü için bu küme tanısaldır; kör test değildir.
Bu bulgudan sonra ilk geçişte doğrulanan alanları koruma kararı alındı.
Son 16 görüntü/30 alan farklı tohumlar, Georgia/Verdana, boyutlar ve kaydırılmış alanlarla üretildi; üretim ayarları bundan sonra değiştirilmedi.
İlk son-küme ölçümünden sonra yalnızca yeniden okunan satırların metin sırasını koruma düzeltmesi yapıldı; bölge sonuçları değişmedi.
Her kümede negatif belgeler vardır; bunlardaki yanlış pozitifler de sayılır. Aynı font bulunmazsa DejaVu yedeği kullanılır.
Sınıf bazında bire bir IoU ≥ 0,50; ortalama IoU yalnızca eşleşen TP çiftlerindedir.
Yalnızca yapay test belgeleri kullanılır; numaraların atanmadığı garanti edilmez ve hiçbir sahiplik sorgusu yapılmaz.
Ham OCR/kişisel değerler rapora yazılmaz. Görüntüler ve ayrı etiket dosyaları geçici klasörlerde temizlenir.

| Küme / akış | TP | FP | FN | Precision | Recall | Ort. IoU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| İlk 12 (geliştirme) / Önce | 13 | 0 | 11 | %100.00 | %54.17 | 0.96050 |
| İlk 12 (geliştirme) / Sonra | 22 | 0 | 2 | %100.00 | %91.67 | 0.96660 |
| Ayrı 16 (tanısal kontrol) / Önce | 26 | 0 | 4 | %100.00 | %86.67 | 0.97534 |
| Ayrı 16 (tanısal kontrol) / Sonra | 26 | 0 | 4 | %100.00 | %86.67 | 0.97534 |
| Son 16 (doğrulama) / Önce | 25 | 0 | 5 | %100.00 | %83.33 | 0.98903 |
| Son 16 (doğrulama) / Sonra | 25 | 0 | 5 | %100.00 | %83.33 | 0.98903 |

## Sınıf bazında gerçek OCR

| Küme / akış / sınıf | TP | FP | FN | Precision | Recall | Ort. IoU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| İlk 12 (geliştirme) / Önce / tc_id | 8 | 0 | 0 | %100.00 | %100.00 | 0.96018 |
| İlk 12 (geliştirme) / Önce / phone | 4 | 0 | 4 | %100.00 | %50.00 | 0.95368 |
| İlk 12 (geliştirme) / Önce / email | 1 | 0 | 7 | %100.00 | %12.50 | 0.99038 |
| İlk 12 (geliştirme) / Sonra / tc_id | 8 | 0 | 0 | %100.00 | %100.00 | 0.96018 |
| İlk 12 (geliştirme) / Sonra / phone | 7 | 0 | 1 | %100.00 | %87.50 | 0.97048 |
| İlk 12 (geliştirme) / Sonra / email | 7 | 0 | 1 | %100.00 | %87.50 | 0.97004 |
| Ayrı 16 (tanısal kontrol) / Önce / tc_id | 10 | 0 | 0 | %100.00 | %100.00 | 0.98936 |
| Ayrı 16 (tanısal kontrol) / Önce / phone | 10 | 0 | 0 | %100.00 | %100.00 | 0.98931 |
| Ayrı 16 (tanısal kontrol) / Önce / email | 6 | 0 | 4 | %100.00 | %60.00 | 0.92870 |
| Ayrı 16 (tanısal kontrol) / Sonra / tc_id | 10 | 0 | 0 | %100.00 | %100.00 | 0.98936 |
| Ayrı 16 (tanısal kontrol) / Sonra / phone | 10 | 0 | 0 | %100.00 | %100.00 | 0.98931 |
| Ayrı 16 (tanısal kontrol) / Sonra / email | 6 | 0 | 4 | %100.00 | %60.00 | 0.92870 |
| Son 16 (doğrulama) / Önce / tc_id | 10 | 0 | 0 | %100.00 | %100.00 | 0.98924 |
| Son 16 (doğrulama) / Önce / phone | 10 | 0 | 0 | %100.00 | %100.00 | 0.98538 |
| Son 16 (doğrulama) / Önce / email | 5 | 0 | 5 | %100.00 | %50.00 | 0.99590 |
| Son 16 (doğrulama) / Sonra / tc_id | 10 | 0 | 0 | %100.00 | %100.00 | 0.98924 |
| Son 16 (doğrulama) / Sonra / phone | 10 | 0 | 0 | %100.00 | %100.00 | 0.98538 |
| Son 16 (doğrulama) / Sonra / email | 5 | 0 | 5 | %100.00 | %50.00 | 0.99590 |

## İlk 11 kaçırmanın analizi

Birincil neden referans metin ile gerçek OCR metni karşılaştırılarak atanır.
Kelime bölünmesi ek gözlemdir; tek başına birleştirme hatası sayılmaz.

| Görüntü | Alan | Birincil neden | Gözlem | Birden çok OCR kelimesi |
| --- | --- | --- | --- | --- |
| synthetic_01.png | phone | OCR tanıma | Rakam/işaret tanıma hatası | Evet |
| synthetic_01.png | email | OCR tanıma | Fazladan @ | Hayır |
| synthetic_02.png | email | OCR tanıma | Fazladan @ | Evet |
| synthetic_03.png | phone | OCR tanıma | Rakam/işaret tanıma hatası | Evet |
| synthetic_03.png | email | OCR tanıma | Fazladan @ | Hayır |
| synthetic_04.png | phone | OCR tanıma | Rakam/işaret tanıma hatası | Evet |
| synthetic_04.png | email | OCR tanıma | Fazladan @ | Hayır |
| synthetic_06.png | email | OCR tanıma | Fazladan @ | Hayır |
| synthetic_07.png | phone | OCR tanıma | Rakam/işaret tanıma hatası | Evet |
| synthetic_07.png | email | OCR tanıma | Fazladan @ | Hayır |
| synthetic_08.png | email | OCR tanıma | Eksik @ | Hayır |

OCR tanıma: 11 birincil kaçırma.

Kelime/satır birleştirme: 0 birincil kaçırma.

Regex/biçim doğrulama: 0 birincil kaçırma.

Koordinat/IoU: 0 birincil kaçırma.

## PSM / ön işleme / model denemeleri

Aksi belirtilmedikçe yalnızca ilk geliştirme kümesi ve eski sınıflandırma kullanılır.
PSM 7/13 satır kırpma denemesi de 13 TP, 0 FP, 11 FN verdi; tek başına çözüm olarak seçilmedi.

| Deneme | TP | FP | FN | Precision | Recall | Ort. IoU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fast PSM 3 | 12 | 0 | 12 | %100.00 | %50.00 | 0.95787 |
| Fast PSM 11 | 12 | 0 | 12 | %100.00 | %50.00 | 0.95787 |
| Fast PSM 6 + Otsu | 11 | 0 | 13 | %100.00 | %45.83 | 0.95478 |
| Fast PSM 6 + adaptif | 15 | 0 | 9 | %100.00 | %62.50 | 0.93677 |
| Best tüm sayfa; onarım yok | 16 | 0 | 8 | %100.00 | %66.67 | 0.96658 |
| Best tüm sayfa; karakter seçenekleri | 22 | 0 | 2 | %100.00 | %91.67 | 0.96660 |
| Tanısal kontrol: Best tüm sayfa | 27 | 1 | 3 | %96.43 | %90.00 | 0.99131 |

## Tanıma ve sınıflandırmayı ayırma

CER burada seçilmiş OCR metni içindir; yeni akışın native karakter-seçeneği kurtarması da bu metne dahildir.
Onarımsız Best denemesi, model etkisini karakter-seçeneği kurtarmasından ayırır. Bölge doğruluğu, metnin tam doğruluğu değildir.

| Küme / akış | Sayfa CER | Alan CER | Tam alan metni | İdeal metin TP/FP/FN (OCR YOK) |
| --- | ---: | ---: | ---: | --- |
| İlk 12 (geliştirme) / Önce | %3.69 | %5.54 | %45.83 | 24/0/0 |
| İlk 12 (geliştirme) / Sonra | %2.63 | %1.94 | %83.33 | 24/0/0 |
| Ayrı 16 (tanısal kontrol) / Önce | %2.33 | %1.25 | %86.67 | 30/0/0 |
| Ayrı 16 (tanısal kontrol) / Sonra | %2.33 | %1.25 | %86.67 | 30/0/0 |
| Son 16 (doğrulama) / Önce | %1.86 | %1.46 | %83.33 | 30/0/0 |
| Son 16 (doğrulama) / Sonra | %1.86 | %1.46 | %83.33 | 30/0/0 |

## Kalan kaçırmalar

| Küme | Görüntü | Alan | FN |
| --- | --- | --- | ---: |
| İlk 12 (geliştirme) | synthetic_01.png | email | 1 |
| İlk 12 (geliştirme) | synthetic_03.png | phone | 1 |
| Ayrı 16 (tanısal kontrol) | holdout_02.png | email | 1 |
| Ayrı 16 (tanısal kontrol) | holdout_03.png | email | 1 |
| Ayrı 16 (tanısal kontrol) | holdout_05.png | email | 1 |
| Ayrı 16 (tanısal kontrol) | holdout_08.png | email | 1 |
| Son 16 (doğrulama) | validation_02.png | email | 1 |
| Son 16 (doğrulama) | validation_04.png | email | 1 |
| Son 16 (doğrulama) | validation_05.png | email | 1 |
| Son 16 (doğrulama) | validation_08.png | email | 1 |
| Son 16 (doğrulama) | validation_10.png | email | 1 |

## Sınırlamalar

Küçük, sentetik ve negatif örneği az olan kümeler gerçek belgelere genellenemez; sıfır FP garantisi yoktur.
Best modeli yaklaşık 15,4 MB ekler; ikinci tam sayfa geçişi ve en fazla dört satır yeniden okuması gecikmeyi artırır.
@/0 kurtarması sezgiseldir: iki ayrı @, yerel bölümde rakam komşuluğu ve motorun ≥%10 göreli 0 desteği gerekir; kesin karakter doğruluğu kanıtı değildir.
Eksik @ üretilmez; O/0, I/1 veya kimlik rakamları genel olarak düzeltilmez. Kimlik kontrol basamakları gevşetilmez.
Farklı satırlar ve uzak alanlar birleştirilmez. Çok yakın ayrı e-posta parçaları yanlış birleşebilir.
İlk geçişte biçimce geçerli ama yanlış tanınmış alan korunabilir. Kullanıcı onayı ve manuel düzeltme hâlâ gereklidir.
AES, metadata, CLI, yüz ve plaka modülleri değişmez; sonuçlar şifrelemeye otomatik aktarılmaz.

Tekrar: `.\run.ps1 -B experiments/compare_sensitive_text.py --candidates --markdown docs/ocr_results.md`
