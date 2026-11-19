# YuNet Modeli ve Kullanımı

Bu klasör, bağımsız yüz tespiti için gereken tek ONNX modelini içerir. Çalışma
sırasında ağ erişimi veya otomatik model indirmesi yapılmaz. Haar Cascade modeli
bu dosyayı kullanmaz; mevcut Haar kodu ve tarihsel sonuçları korunmuştur.

## Kaynak ve Lisans

- Resmî kaynak: [OpenCV Zoo — YuNet](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet).
- Model: `face_detection_yunet_2023mar.onnx`, tam duyarlıklı sürüm, 232.589 bayt.
- Sabit kaynak commit: `48b10fa505aeb51fbd127fc60a5c660040e823b7`.
- İndirme adresi ve kaynak lisans adresi: [yunet_source.json](yunet_source.json).
- Model lisansı: **MIT**, telif sahibi kaynak lisansa göre Shiqi Yu (2020).
  Kaynak lisansın tamamı değiştirilmeden [YUNET_LICENSE](YUNET_LICENSE) içinde
  korunmuştur. Modeli dağıtırken bu lisans bildirimi de korunmalıdır.
- SHA-256: `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`.

İndirme sırasında modelin boyutu ve SHA-256 değeri, aynı commit'teki resmî Git LFS
işaretçisiyle karşılaştırılmıştır. Runtime yükleyici de SHA-256 doğrular; bir LFS
işaretçisi, bozuk dosya veya farklı model sürümü sessizce kabul edilmez.

Resmî Zoo açıklamasına göre 2023mar modeli OpenCV 4.x DNN ile değişken giriş
boyutlarında kullanılabilir. Bu proje OpenCV 4.14.0.94 paketinde doğrulanmıştır.
OpenCV 5 için sunulan 2026may sürümüne veya nicemlenmiş modellere geçilmemiştir.
FaceDetectorYN giriş/çıktı biçimi ve bellekten yükleme API'si:
[OpenCV belgeleri](https://docs.opencv.org/4.x/df/d20/classcv_1_1FaceDetectorYN.html).

## Bağımsız API

```python
from src.yunet import detect_faces_yunet, YuNetDetector

regions = detect_faces_yunet(image)
# [{"label": "face", "bbox": [x, y, w, h]}, ...]

# Çok sayıda görüntüde modeli bir kez yükleyip tekrar kullanmak için:
detector = YuNetDetector(input_size=(640, 640), score_threshold=0.6)
regions = detector.detect(image)
```

Girdi, boş olmayan `uint8` gri, BGR, BGRA veya `(H, W, 1)` dizisi olmalıdır.
Geçersiz görüntü/parametre `ValueError`; okunamayan, eksik, hash'i değişmiş model
ve çıkarım hatası `FaceDetectionError` üretir. Bu hatalar yüz bulunamaması gibi
gösterilmez. Geçerli çalıştırmada yüz yoksa boş liste döner.

Model Türkçe Windows yollarını desteklemek için NumPy bayt tamponundan yüklenir.
Girdi değiştirilmez. Görüntü en-boy oranı korunarak ölçeklenir ve ortalanmış siyah
kenarlarla ağa hazırlanır. Giriş boyutları en az 32 ve 32'nin katı olmalıdır.
Yuvarlanan yeniden boyutlandırmanın gerçek yatay/dikey ölçekleri ve kenar
boşlukları tersine çevrilir. Sol/üst köşeler aşağı, sağ/alt köşeler yukarı
yuvarlanır; kutular özgün görüntüye kırpılır. Boş/geçersiz kutular atılır.

Varsayılan giriş `640×640`, skor eşiği `0.60`, NMS IoU eşiği `0.30`, NMS öncesi
üst aday sayısı `5000`, backend OpenCV ve hedef CPU'dur. Histogram eşitleme
uygulanmaz. Tekrar bastırması FaceDetectorYN tarafından skorlarla yapılır;
ardından tam sayı koordinatlarında birebir aynı kutular ayrıca elenir.
`YuNetDetector` örneği eşzamanlı iş parçacıklarında paylaşılmamalıdır.

## Karşılaştırmayı Tekrarlama

```powershell
.\run.ps1 -B experiments/evaluate_face_detection.py --method compare
.\run.ps1 -B experiments/evaluate_face_detection.py --method compare --visualize --markdown docs/yunet_comparison.md
.\run.ps1 -B experiments/evaluate_face_detection.py --method yunet --input-size 640 --score-threshold 0.6 --json
```

`--markdown` açıkça verilen rapor yolunu yazar; görüntüleri veya mevcut `output/`
dosyalarını yazmaz. `--visualize` işaretli görselleri geçici klasörlerde üretip
işlem sonunda temizler. `--method compare`, tek yöntem seçeneklerinden bağımsız
olarak önceden tanımlı 640/1280 ve 0,60/0,90 matrisini kullanır.

Karşılaştırmada 36 görüntünün tamamı, yalnızca 632 yüz etiketiyle, IoU ≥ 0,50 ve
aynı en fazla sayıda bire bir eşleştirme kuralıyla değerlendirilir. Plaka etiketleri
yüz sayısına katılmaz; yüz etiketi olmayan görüntülerdeki yüz önerileri FP sayılır.
Her yöntem/ayar için görüntü bazında TP, FP ve FN dahil sonuçlar:
[Karşılaştırma raporu](../docs/yunet_comparison.md).

640/0,60 varsayılanı ve alternatif matris, sonuçlar görülmeden belirlenmiştir.
1280'de büyütme küçük yüzleri ağın çalışma ölçeğine getirebilir; kaybolmuş görüntü
ayrıntısını geri üretmez ve daha çok işlem/bellek gerektirir. Bu veri setinde
gözlenen en iyi ayar, başka bir veri setinde doğrulanmış optimum değildir.
Skor 0,90'da precision %100 görünse de çok az yüz yakalanır; bu durum tam koruma
anlamına gelmez. Varsayılanda da 247, 1280/0,60'ta 200 yüz kaçırılmıştır.
Eşleşmeyen kutular, IoU yetersizliği nedeniyle gerçek bir yüz tespiti de olabilir.
Ortalama IoU yalnızca eşleşen çiftlere aittir; kaçırmaları temsil etmez.

## Testlerin Ayrımı ve Güvenlik

```powershell
.\run.ps1 -B -m unittest tests.test_yunet_logic -v
.\run.ps1 -B -m unittest tests.test_yunet_model -v
.\run.ps1 -B -m unittest discover -v
```

`test_yunet_logic` gerçek ONNX dosyası olmadan, kontrollü ağ çıktılarıyla yazılım
mantığını sınar. `test_yunet_model` gerçek model yükleme, checksum, Türkçe yol,
kanal çeşitleri ve özgün görüntü sınırlarını sınar; model eksikse sessizce atlanmaz.
Mevcut 59 test değiştirilmemiştir.

Çıktı biçiminin çekirdeğe uygun olması, otomatik şifreleme yapıldığı anlamına
gelmez. Bu modül AES çekirdeğini veya uygulama CLI'sini çağırmaz. Kullanıcının
tespitleri kontrol etmesi ve manuel bölge ekleyip çıkarması sonraki arayüz
aşamasına bırakılmıştır. Dedektör kaçırmaları nedeniyle öneriler tek başına tüm
hassas bölgelerin korunduğuna ilişkin güvence vermez.
