# Hafta 4 — OCR ile Hassas Metin Bölgeleri

Bu çalışma bağımsız bölge önerisi üretir. Haar, YuNet, plaka tespiti, AES çekirdeği,
metadata ve uygulama CLI'si değiştirilmemiştir. Otomatik şifreleme yapılmaz;
tespitleri kullanıcıya sunma ve manuel ekleme/çıkarma sonraki Streamlit aşamasındadır.
Repository'de ayrı bir haftalık plan dosyası bulunmadığından konuşmadaki Hafta 4
kapsamı ve mevcut tasarım taslağı esas alınmıştır.

## Motor Seçimi ve Uyumluluk

Doğrulanan ortam Python 3.14.5 ve Windows'tur. EasyOCR 1.7.2 için yalnızca binary
paketlerle yapılan pip dry-run çözümlemesi başarılı oldu; torch 2.15.0 cp314 ve
diğer bağımlılıklar bulundu. Bu sonuç EasyOCR runtime'ının çalıştırıldığı anlamına
gelmez. Standart kurulum ayrıca `opencv-python-headless` 5.1.0.95 getiriyordu.
Mevcut `opencv-python` ile aynı `cv2` namespace'ini paylaşması, yüz ve manuel seçim
akışlarını koruma şartıyla uyuşmadığından bu ortama kurulmadı.
OpenCV dağıtımlarının birlikte kurulmaması yönündeki bilgi:
[OpenCV-Python paket belgeleri](https://pypi.org/project/opencv-python/).

PaddlePaddle 3.3.1 için inceleme tarihinde PyPI'de cp314 Windows wheel'i bulunmadı;
bu ortamda PaddleOCR kurulumu yapılmadı. Bu, başka Python sürümleri veya gelecekteki
sürümler için genel bir uyumsuzluk iddiası değildir.

Seçilen motor **Tesseract v5.5.3.20260724**'tür. Ayrı bir yerel program olarak
standart `subprocess` ile kullanılır; Python ABI'sine bağlı C uzantısı veya yeni
Python paketi gerektirmez. Mevcut OpenCV/NumPy/Pillow/kriptografik paketler
değiştirilmemiştir. Python bağımlılıkları ve haricî motor gereksinimi
`requirements.txt` içinde açıklanmıştır. `pytesseract`, PyTorch ve Paddle kurulmadı.

Motor ve modellerin lisansı, kaynakları, sabit sürüm ve SHA-256 bilgileri:
[models/ocr/README.md](../models/ocr/README.md).

İyileştirme sürümü resmî `tessdata_best` 4.1.0 İngilizce modelini
`eng_best.traineddata` adıyla ekler (Apache-2.0; yaklaşık 15,4 MB).
Fast modelleri ve Python bağımlılıkları değiştirilmez.

## API ve Bölge Biçimi

```python
from src.ocr import TesseractOCR, detect_sensitive_text

engine = TesseractOCR()
regions = detect_sensitive_text(image, engine=engine)
# [{"label": "tc_id", "bbox": [x, y, w, h]}, ...]
```

`uint8` gri, BGR, BGRA ve `(H, W, 1)` desteklenir. Kaynak görüntü değiştirilmez.
Geçersiz/boş girdi `ValueError`, motor/model/yükleme/TSV hatası `OCREngineError`
üretir. Başarılı OCR'de metin veya hassas içerik yoksa boş liste döner. Hata,
başarılı bir boş sonuç gibi gösterilmez. Model otomatik indirilmez.

Görüntü griye çevrilip varsayılan 2× ölçeklenir; motor `tur+eng`, LSTM (`--oem 1`),
tek blok sayfa çözümlemesi (`--psm 6`) ve 300 DPI bildirimiyle çalıştırılır. PNG
baytları stdin'e, TSV stdout'a gider. Algılanan kelime kutuları gerçek yeniden
boyutlandırma oranlarıyla özgün görüntüye çevrilir ve sınırlarına kırpılır.
Ölçek 0,5–4 aralığında; varsayılan zaman aşımı 30 saniyedir. Ayarlar sentetik
sonuçları için PSM 3/6/11 ve eşikleme karşılaştırılmıştır; varsayılan PSM 6
ve gri ön işleme korunmuştur.

Varsayılan `profile="hybrid"`, fast tur+eng ilk geçişinde doğrulanan alanları korur.
Yalnızca çözülemeyen telefon/e-posta adayı satırlar için best İngilizce modelinin
ikinci tam sayfa okumasından öneri alır; kimlik rakamlarını bu yolla değiştirmez.
`psm`, `preprocess` (gray/otsu/adaptive), `profile` (fast/best/hybrid) ve `recover`
seçenekleri deneyleri tekrar üretmek içindir. `profile="fast", recover=False` ve
sınıflandırıcıda `repair=False` eski akışı tekrarlar.

`classify_sensitive_words(words, image_shape)` saf sınıflandırma katmanıdır.
Tesseract satır kimliklerini kullanır; aynı satırdaki yakın kelimeleri ve bunların
karakter aralıklarını eşler. Uzak alanlar veya farklı satırlar birleştirilmez.
Bir eşleşmenin geçtiği bütün OCR kelimelerinin kutuları birleştirilir; kelimenin
yalnızca tahminî karakter bölümünü keserek kapsam daraltılmaz. Aynı metne ait
yinelenen OCR kutuları elenir; aynı sınıftaki IoU ≥ 0,80 çakışmalar kapsamı
daraltmadan birleştirilir.

## Biçim Doğrulaması

- `tc_id`: Ayraçlar çıkarıldıktan sonra 11 ASCII rakam ve sıfır olmayan ilk
  basamak gerekir. İlk dokuz basamak için onuncu basamak
  `(7 × tek konumların toplamı − çift konumların toplamı) mod 10`; on birinci
  basamak ilk on basamağın toplamı mod 10 olmalıdır. Bu bir kimlik, vatandaşlık,
  kayıt veya numaranın gerçekten atanmış olması doğrulaması değildir.
- `phone`: Ulusal 10 hane, baştaki `0`, `+90`, `90` ve `0090` biçimleri;
  boşluk, parantez, nokta, tire ve eğik çizgi desteklenir. Biçim denetimi 2–4 ile
  başlayan sabit hat, 5 ile başlayan mobil ve 800/850 hizmet biçimlerini kapsar.
  Tam tahsis listesi, operatör, sahiplik veya aktif hat sorgulanmaz. Kısa servis
  numaraları, dahili numaralar ve yabancı ülke numaraları desteklenmez.
- `email`: ASCII yerel bölüm, alan adı, en az iki harfli son uzantı ve yaygın
  noktalama kuralları denetlenir. `@` ve alan adı noktaları çevresinde OCR'nin
  ayırdığı boşluklar birleştirilir. Unicode e-posta/IDN desteği veya DNS sorgusu yoktur.

Uzun sayısal dizilerde kayan pencereyle rastgele 10/11 hanelik alt parçalar aranmaz.
`O/0`, `I/1` gibi OCR karakterleri genel olarak değiştirilmez. Kontrol basamağının veya
OCR'nin tek rakam hatası, gerçek bir hassas bilginin kaçırılmasına yol açabilir.
Yanlış pozitiflerin az olması, eksiksiz koruma anlamına gelmez.

İki ayrı @ içeren e-posta adayında yalnızca ilk @, yerel bölümde rakam komşuluğu
ve Tesseract karakter seçeneklerinde en iyi karaktere göre en az %10 göreli 0
desteği varsa 0 olarak yeniden değerlendirilir. Bu eşik bir olasılık veya doğruluk
garantisi değildir. Gerçek ikinci @ korunur; eksik @ üretilmez. PSM 7 ile en fazla
dört aday satır yeniden okunur. Her alt işlem için zaman aşımı geçerlidir;
ikinci sayfa ve satır geçişleri toplam gecikmeyi artırır.

Çok yakın e-posta parçaları geometrik boşluk sınırıyla birleştirilir; karakter
indeksleri özgün kelime kutularına taşınır. Seçilmiş Unicode noktalama işaretleri
normalize edilir. Telefon harfleri ve kimlik kontrol basamakları değiştirilmez.

## Sentetik Veri ve Ölçüm

`experiments/synthetic_ocr_data.py`, yalnızca çağıranın geçici klasörüne 12 görüntü
ve ayrı `labels.json` yazar. Sekiz pozitif belgede birer T.C./telefon/e-posta, dört
negatif belgede nötr veya bozuk biçimler vardır. Boş görüntü, küçük yazı, Arial ve
Consolas/DejaVu, hafif bulanıklık ve 2° dönüş içerir. Döndürülen görüntünün gerçek
koordinat etiketleri de aynı dönüşümle güncellenir. Yazı tipi dosyaları dağıtılmaz.

Belgeler açıkça sentetik olarak işaretlenir. İsim/fotoğraf/numaralar gerçek
kayıtlardan alınmamıştır; hiçbir gerçek kişinin kimlik kartını veya iletişim
kaydını temsil etmez. Numara dizileri programla üretilir. Kontrol basamağını geçen
yapay bir dizinin tesadüfen bir kişiye atanmış olmadığını garanti etmek mümkün
değildir; hiçbir kayıt servisine sorgu yapılmaz, numaralar aranmaz. E-postalar
ayrılmış `.invalid` alanını kullanır. Üretilen dosyalar işlem sonunda temizlenir.

```powershell
.\run.ps1 -B experiments/evaluate_sensitive_text.py --visualize
.\run.ps1 -B experiments/compare_sensitive_text.py --candidates --markdown docs/ocr_results.md
.\run.ps1 -B -m unittest tests.test_sensitive_text -v
.\run.ps1 -B -m unittest tests.test_ocr_integration -v
.\run.ps1 -B -m unittest discover -v
```

[Sonuç raporu](ocr_results.md), sınıf bazında bire bir IoU ≥ 0,50 eşleştirme yapar.
Gerçek OCR + sınıflandırma ve ideal referans metniyle sınıflandırma ayrı tutulur.
İdeal metin dalı OCR başarısı olarak sunulmaz ve üretim API'sine referans verilmez.
Testlerde enjekte edilmiş mock/özel motor varsa rapor da bunu açıkça belirtir.

OCR metni için ayrıca Levenshtein karakter hata oranı (CER) hesaplanır. Sayfa
metninde yalnızca boşluklar teke indirilir, harf büyüklüğü korunur. Hassas alan
metni ölçümünde gerçek kutunun içindeki OCR kelime merkezleri seçilir; sayılarda
ayraçlar, e-postada boşluklar kaldırılır. Bu alan metni ölçümü de referans kullanan
bir değerlendirmedir; gerçek tespit fonksiyonunun girdisi değildir.

İlk sürümün gerçek OCR zinciri 24 bölgeden 13'ünü buldu: TP=13, FP=0, FN=11; precision %100,
recall %54,17, TP çiftlerinde ortalama IoU 0,96050. T.C. 8/8, telefon 4/8, e-posta
1/8 bulundu. Sayfa CER %3,69; hassas alan CER %5,54; alan metninin tam kurtarılması
%45,83. İdeal metin kontrolü 24/24 olsa da bu sonuç gerçek OCR hatalarını ortadan
kaldırmaz. Yüksek precision'ın yanında düşük telefon/e-posta recall'ı gizlenmez.

Tarihsel rapor `ocr_results_baseline.md` içinde aynen korunmuştur. Üç kümenin
önce/sonra sonuçları, ilk 11 kaçırmanın analizi ve olumsuz model denemesi
`ocr_results.md` içindedir. Ayrı 16 görüntülük ilk kontrol kümesi model regresyonunu
gösterdiğinden tanısal olarak kullanılmıştır; kör test değildir. Ardından sabitlenen
akış için farklı tohum/font/boyut/konumla son 16 görüntülük doğrulama kümesi
oluşturulmuştur. Kaydedilen font bilgisiyle ölçümler aynı ortamda tekrarlanabilir;
başka font/motor sürümünde sonuçlar değişebilir.

Ek mantık/mock testleri `tests/test_ocr_improvements.py`, gerçek motorlu iyileşme
testi `tests/test_ocr_improvements_integration.py` içindedir. Önceki testlerin
içeriği değiştirilmemiştir. Yeni kümeler `experiments/synthetic_ocr_holdout.py`
ile yalnızca geçici dizinlerde üretilir.

## Gizlilik ve Sınırlamalar

Üretim API'si yalnızca `label`/`bbox` döndürür; kişisel değeri sonuç nesnesine
eklemez. Ham OCR ve motor stderr'i loglanmaz, hata metinlerine eklenmez.
`OCRWord` metni nesne repr'ında gizlidir; geliştiricinin ham `.text` alanını ayrıca
loglaması engellenemez. Motorun çalışması ağa veri göndermez. Ölçüm raporunda
numaralar veya OCR metni bulunmaz.

İlk sürüm temiz, yatay ve tek blok belgeler içindir. Çok sütunlu sayfalar, satır
sonunda bölünen değerler, büyük boşluklar, el yazısı, düşük çözünürlük, kamera
gölgeleri ve ciddi eğiklikler kaçırmalara yol açabilir. Telefon biçimine benzeyen
başka sayılar yanlış pozitif olabilir. Sentetik örneklem ve negatif kontrol sayısı
küçüktür; sonuçlar gerçek kimlik kartları için doğruluk garantisi değildir.
Çalışma yalnızca bölge önerir; kullanıcı onayı ve manuel düzeltme gereklidir.
