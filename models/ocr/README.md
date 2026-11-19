# Tesseract Motoru ve Türkçe/İngilizce Modeller

## Kaynak, Sürüm ve Lisans

- Motor: **Tesseract v5.5.3.20260724**, Apache-2.0.
- Windows arşivi: [resmî Tesseract 5.5.3 yayını](https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.3).
  [UB Mannheim belgesi](https://github.com/UB-Mannheim/tesseract/wiki) aynı dağıtıma yönlendirir.
- Dağıtım SHA-256'sı GitHub yayın asset'inin `digest` kaydıyla doğrulanmıştır:
  `bee9e3434bd94fd65387d9be28cd467a41f61b1275383b55b0f59a1331270ae4`.
- Kurulum programı çalıştırılmadı; arşiv 7z ile yalnızca proje içindeki `.tools/tesseract`
  klasörüne açıldı. PATH, kayıt defteri veya sistem kurulum ayarı değiştirilmedi.
  Yerel motor ve beraberindeki DLL/lisans dosyaları `.gitignore` ile dışlanmıştır.
- Dil modelleri: [resmî tessdata_fast 4.1.0](https://github.com/tesseract-ocr/tessdata_fast/tree/65727574dfcd264acbb0c3e07860e4e9e9b22185),
  commit `65727574dfcd264acbb0c3e07860e4e9e9b22185`.
- `eng.traineddata`: 4.113.088 bayt,
  SHA-256 `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2`.
- `tur.traineddata`: 4.550.554 bayt,
  SHA-256 `7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7`.

Modellerin Apache-2.0 lisans metni aynı kaynak commit'ten alınarak
[LICENSE](LICENSE) içinde korunmuştur. İndirme URL'leri, motor sürümü, açılan
programın SHA-256'sı ve model hash'leri [source.json](source.json) içindedir.
Model indirmeleri sabit commit URL'lerinden yapılmıştır; kayıtlı SHA-256'lar
sonraki indirmelerde ve runtime model yüklemesinde kontrol edilir. Modeller için
ayrı upstream SHA-256 manifest'i kullanıldığı iddia edilmez; ilk kayıt resmî
HTTPS kaynağından alınan dosyaların hash'idir.

## Kurulum

```powershell
# Windows: PATH'te 7z veya Chocolatey'nin 7z aracı gerekir.
.\run.ps1 -B experiments/setup_ocr.py
# Yalnızca model dosyaları:
.\run.ps1 -B experiments/setup_ocr.py --models-only
```

Betik mevcut doğru dosyaları tekrar indirmez; Windows'ta indirilen arşivi açar,
kurulum EXE'sini çalıştırmaz. Yeni bir Python bağımlılığı kurmaz. Yerel motor
repo ile dağıtılmadığı için yeni bir checkout'ta kurulum adımı gereklidir.

Alternatif olarak sisteme Tesseract 5 kurup tam program yolunu
`AES_TESSERACT_CMD` ortam değişkenine verin veya
`TesseractOCR(command="tam/program/yolu", model_dir=...)` kullanın. Sistemin
PATH'inde bulunan `tesseract` da seçilebilir. Linux/macOS için motor sistem
yöneticisiyle ayrıca kurulmalı; modeller `--models-only` ile hazırlanabilir.
Motor kurulumu için [resmî belgeler](https://tesseract-ocr.github.io/tessdoc/Installation.html).

Tesseract ayrı bir programdır; Python 3.14 ile native extension ABI eşleşmesi
gerekmez. Adaptör Python stdlib `subprocess`/`csv` ve projedeki mevcut
OpenCV/NumPy'yi kullanır. `pytesseract`, EasyOCR, Torch ve Paddle bağımlılığı yoktur.
EasyOCR/Paddle karşılaştırması ve ayrıntılı API: [OCR belgesi](../../docs/ocr.md).

Görüntü PNG olarak stdin'e iletilir; OCR TSV sonucu bellekte işlenir. Kalıcı OCR
metin dosyası üretilmez. Bu modeller yalnızca metin/kelime kutusu çıkarır;
T.C./telefon/e-posta sınıflandırması `src/ocr.py` içindeki bağımsız kodla yapılır.
Eksik/bozuk model ve motor hatası boş sonuç olarak gizlenmez.

## OCR İyileştirmesi: Ek Best Modeli

Resmî [tessdata_best 4.1.0](https://github.com/tesseract-ocr/tessdata_best/tree/e2aad9b983032bb1beff9133104a67cdbb87ca4d)
İngilizce modeli, `eng_best.traineddata` adıyla mevcut fast modellerinin yanına eklendi.
Fast modelleri değiştirilmedi. Commit: `e2aad9b983032bb1beff9133104a67cdbb87ca4d`.
Boyut: 15.400.601 bayt; SHA-256:
`8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba`.
Lisans Apache-2.0; aynı dizindeki Apache-2.0 lisans metni geçerlidir.
İlk hash resmî HTTPS kaynağından alınan dosyadan kaydedildi; bağımsız upstream
hash manifest'i olduğu iddia edilmez. Sabit URL, commit ve hash `source.json`
içindedir; mevcut kurulum betiği ek modeli de doğrulayarak hazırlar.

Varsayılan hibrit akış fast tur+eng ilk geçişini korur; best İngilizce modeli yalnızca
çözülemeyen telefon/e-posta satırlarında seçici ikinci okuma için kullanılır.
İki dilde metin desteği ilk geçişte sürer; ikinci geçiş ASCII telefon/e-posta
biçimlerini hedefler. Hata boş listeyle gizlenmez ve runtime sırasında model indirilmez.
