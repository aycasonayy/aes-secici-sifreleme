# Otomatik Plaka Tespiti — Model ve Kullanım

## Seçilen Model

`yolox_plates_s.onnx`, yayıncısı Autolane olan tek sınıflı YOLOX-S plaka
dedektörüdür. Model kartı ABD plakaları üzerinde eğitildiğini ve Apache-2.0
lisansını belirtir. Model yeni bir bağımlılık gerektirmeden mevcut OpenCV 4.14.0
DNN CPU backend'iyle yüklenmiş ve çalıştırılmıştır. OCR, yüz tespiti veya
şifreleme yapmaz.

- Kaynak: [Autolane/yolox-s-alpr](https://huggingface.co/autolane/yolox-s-alpr/tree/72332940134a1afd244576e09f84dc8fe94414a2).
- Sabit sürüm: `72332940134a1afd244576e09f84dc8fe94414a2` commit'i.
- Boyut: **35.753.707 bayt**.
- SHA-256: `f9302f8c9a951861cf5e1266951d3962ce299b6636e73fa32032ffe38fe90ee7`.
- Lisans dayanağı: yayıncının sabit sürümdeki model kartı ve lisans metadata'sı.
  Model kartının değişmemiş kopyası [MODEL_CARD.md](MODEL_CARD.md) içindedir.
- Kaynak URL'leri ve doğrulama bilgileri: [source.json](source.json).
- Apache-2.0 lisans metni, YOLOX 0.3.0 upstream kaynağından alınarak
  [LICENSE](LICENSE) içinde korunmuştur. Atıflar [NOTICE](NOTICE) içindedir.

İndirme sırasında dosya boyutu ve SHA-256, Hugging Face API'sindeki aynı commit'e
ait LFS kaydıyla karşılaştırılmıştır. Runtime yükleyici de her model yüklemesinde
aynı boyut ve hash'i kontrol eder. Başka bir model sürümü sessizce kabul edilmez.

İlk araştırılan Open-LPR YOLOX-tiny adayının `detector-2026.10.1` sürümünde
manifest bulunmasına rağmen ağırlık URL'si HTTP 404 döndü. Bu aday yüklenmedi,
sonuçlarına ilişkin performans iddiası üretilmedi. OpenCV'nin paketle gelen
`haarcascade_russian_plate_number.xml` modeli de incelendi; Rus tipi plakalara
özgü yaklaşımı ve 60×20 temel penceresi nedeniyle bu ilk sürümde varsayılan
seçilmedi. Bu alternatif için ölçülmemiş başarı oranı verilmemektedir.

## Güvenli Yükleme ve API

```python
from src.plates import detect_plates, PlateDetector

regions = detect_plates(image)
# [{"label": "plate", "bbox": [x, y, w, h]}, ...]

# Birden fazla görüntüde model bir kez yüklenebilir:
detector = PlateDetector()
regions = detector.detect(image)
```

Girdi boş olmayan `uint8` gri, BGR, BGRA veya `(H, W, 1)` dizisi olmalıdır.
Girdi değiştirilmez. Geçersiz görüntü/parametre `ValueError`, eksik/bozuk model
veya çıkarım hatası `PlateDetectionError` üretir. Yalnızca başarılı çıkarımda
plaka yoksa boş liste döner. Deney komutu beklenen hataları Türkçe mesaj ve
`4` çıkış koduyla bildirir.

Yalnızca hash'i doğrulanmış ONNX baytları `cv2.dnn.readNetFromONNX()` ile bellekten
yüklenir. Böylece Türkçe Windows dosya yolları desteklenir. Pickle, `.pt`, `.pth`,
`torch.load`, dış Python model kodu veya otomatik runtime indirmesi kullanılmaz.
Model kartındaki PyTorch eğitim örneği bu projede çalıştırılmamıştır. Ağ erişimi
çıkarımın bir parçası değildir. Aynı dedektör örneği eşzamanlı iş parçacıklarında
paylaşılmamalıdır.

## Ön İşleme ve Kutular

Sabit model girdisi `1×3×640×640`, BGR `float32`, değer aralığı **0–255**'tir.
Görüntü en-boy oranı korunarak yeniden boyutlandırılır, **sol üste** yerleştirilir
ve kalan alan 114 ile doldurulur. RGB dönüşümü, 255'e bölme veya histogram
eşitleme yapılmaz. Bu düzen YuNet'in ortalanmış/siyah dolgulu ön işlemesinden
farklıdır ve dedektörler birbirine karıştırılmamıştır.

Modelin ham çıktısı `1×8400×6` biçimindedir. 8/16/32 adımlı YOLOX grid'iyle
merkez ve genişlik/yükseklik çözülür; tek sınıf skoru nesne olasılığı ile sınıf
olasılığının çarpımıdır. Ön/son işleme tanımı için incelenen birincil kaynaklar:
[YOLOX 0.3.0 ön işleme](https://github.com/Megvii-BaseDetection/YOLOX/blob/0.3.0/yolox/data/data_augment.py),
[ONNX çıkarım örneği](https://github.com/Megvii-BaseDetection/YOLOX/blob/0.3.0/demo/ONNXRuntime/onnx_inference.py).

Varsayılan skor **0,30**, NMS IoU eşiği **0,45** olarak değerlendirmeden önce
seçilmiştir; 22 etiket üzerinde parametre taraması yapılmamıştır. Gerçek yeniden
boyutlandırma ölçekleri tersine çevrilir. Kutular özgün görüntüye kırpılır;
NaN/sonsuz/boş veya geçersiz olasılıklı adaylar atılır. Skora göre NMS ile
tekrarlar bastırılır. Dışa yuvarlanan tam sayı kutuları `[x, y, w, h]` biçiminde
üretilir.

## Değerlendirme ve Testler

```powershell
.\run.ps1 -B experiments/evaluate_plate_detection.py --visualize
.\run.ps1 -B experiments/evaluate_plate_detection.py --markdown docs/plate_detection_results.md
.\run.ps1 -B experiments/evaluate_plate_detection.py --json
.\run.ps1 -B -m unittest tests.test_plate_detection.PlateDetectionLogicTests tests.test_plate_detection.PlateEvaluationTests -v
.\run.ps1 -B -m unittest tests.test_plate_detection.PlateModelTests -v
.\run.ps1 -B -m unittest discover -v
```

`--markdown` yalnızca açıkça belirtilen rapor yolunu yazar. İşaretli görseller
geçici dizinlerde üretilip temizlenir; mevcut `output/` dosyaları değiştirilmez.
Tespit modülü `labels.json` okumaz; yalnızca değerlendirme betiği gerçek etiketleri
karşılaştırma amacıyla okur.

Veri setindeki `license-plate` etiketi değerlendirmede API'nin `plate` sınıfıyla
eşleştirilir. 632 yüz etiketi plaka toplamına katılmaz. Plakasız görüntüler
değerlendirmede kalır ve tespitler FP sayılır. Yüz deneyindeki aynı en fazla
sayıda bire bir eşleştirme fonksiyonu, IoU ≥ 0,50 ile yeniden kullanılır.
Güven puanlı AP yerine sabit eşikte mikro precision ve recall hesaplanır.

[Ayrı sonuç raporu](../../docs/plate_detection_results.md): 36 görüntüde 22 gerçek
plaka, 17 tespit, **TP=15, FP=2, FN=7**, precision **%88,24**, recall **%68,18**,
yalnızca eşleşen çiftlerde ortalama IoU **0,83615**. `image_18.png` ve
`image_23.png` üzerindeki yanlış pozitifler dahil tüm görüntü sonuçları rapordadır.
Kaçırılanlar veya yanlış tespitler gizlenmez.

`tests/test_plate_detection.py` içindeki mantık/değerlendirme sınıfları kontrollü
ağ çıktıları ve geçici dosyalarla çalışır. `PlateModelTests` gerçek ONNX dosyasını
gerektirir; eksik modelde sessizce atlanmaz. Testler renk kanalları, ön işleme,
grid adımları, ölçek dönüşümü, sınır kırpma, yakın tekrar kutularının NMS ile
bastırılması, model hataları ve 36 görüntünün tamamını kapsar.

## Sınırlamalar ve Kullanıcı Kontrolü

22 plaka küçük bir örneklemdir; bu sonuçlar Türkiye plakaları veya başka veri
setleri için genellenemez. Yayıncı ABD plakaları üzerinde eğitim bildirmektedir.
Eğitim koduna verilen model kartı bağlantısı inceleme sırasında erişilebilir
değildi; eğitim tam olarak yeniden üretilememiştir. Modelin eğitim verisiyle
projedeki seçilmiş görüntülerin kesişmediği doğrulanamamıştır. Kaynak ve lisans
bildiriminin doğrulanması, eğitim verisinin bağımsız denetimi anlamına gelmez.

Uzak/küçük, kısmen kapalı, eğik, farklı ülke veya iki satırlı plakalar kaçırılabilir.
Eşleşmeyen tespitlerin bir kısmı gerçek nesneyle kutu uyumsuzluğu da olabilir.
Ortalama IoU, kaçırılan 7 plakayı temsil etmez. Plaka metni okunmaz.

Öneriler otomatik olarak şifrelenmez. AES, metadata ve uygulama CLI'sine
entegrasyon yapılmamıştır. Gelecekte Streamlit, `face` ve `plate` bölgelerini aynı
`label`/`bbox` biçimiyle sunabilir; kullanıcı onayı ile manuel ekleme/çıkarma
sağlanmalıdır. Bu sürüm tek başına tüm hassas bölgelerin korunduğunu garanti etmez.
