# AES Tabanlı Seçici Görüntü Şifreleme

## Proje

Bu proje, görüntülerde seçilen hassas bölgeleri AES-256-GCM ile şifreler ve görüntünün geri kalanını görünür bırakır. Yüz, plaka ve hassas metin tespiti, kullanıcının inceleyip düzenleyebileceği bölge önerileri üretir. Çözme sırasında GCM etiketleri bölgeleri, HMAC ise tüm görüntüyü ve metadata'yı doğrular.

## Özellikler

- Yüz tespiti için varsayılan YuNet ve karşılaştırma için Haar Cascade, plaka tespiti için YOLOX-S.
- T.C. kimlik numarası, telefon ve e-posta bölgeleri için yerel Tesseract OCR ve biçim doğrulaması.
- Şifrelemeden önce otomatik önerileri inceleme, çıkarma ve elle bölge ekleme.
- Kayıpsız PNG çıktı ve ayrı `.meta.json` dosyası veya PNG'ye gömülü metadata. Bütünlük doğrulaması başarısızsa çözülmüş çıktı üretilmez.
- Şifreleme, çözme ve doğrulama için komut satırı arayüzü (CLI) ve Streamlit arayüzü.

## Kurulum (Windows / PowerShell)

Python **3.12 veya üstü** ile proje kökünde bir sanal ortam oluşturun ve bağımlılıkları yükleyin.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

PowerShell script çalıştırmayı engellerse aşağıdaki komutu çalıştırıp etkinleştirme adımını tekrar deneyin.

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

`run.ps1`, etkinleştirme gerektirmeden önce `.venv`, sonra `venv` içindeki Python'u kullanır. `-Log` seçeneği çıktıyı ayrıca `output/logs/` altında UTF-8 olarak kaydeder.

### Tesseract

Hassas metin tespiti ve gerçek OCR entegrasyon testleri için Tesseract 5 gerekir. Windows'ta iki kurulum yolu vardır. [OCR kurulumu ve model ayrıntıları](models/ocr/README.md)

1. **Proje içi motor.** `7z` erişilebilirken kurulum betiğini çalıştırın. Betik arşivi `.tools/tesseract/` altına açar ve dil modellerini doğrular.

   ```powershell
   .\run.ps1 -B experiments/setup_ocr.py
   ```

2. **Sistem kurulumu.** Tesseract 5'i Windows'a kurun, `tesseract.exe` dosyasının tam yolunu geçerli PowerShell oturumuna tanımlayın ve dil modellerini hazırlayın.

   ```powershell
   $env:AES_TESSERACT_CMD = 'C:\Program Files\Tesseract-OCR\tesseract.exe'
   .\run.ps1 -B experiments/setup_ocr.py --models-only
   ```

## Kullanım

### Arayüz

```powershell
.\run.ps1 -m streamlit run src/app.py
```

**Şifrele** sekmesinde görüntüyü yükleyin ve tespit önerilerini inceleyin. Önizlemede karşılıklı iki köşeye tıklayarak yeni kutu ekleyebilir veya gelişmiş koordinat tablosunu kullanabilirsiniz. Parolayı girip şifreli PNG'yi ve gerekiyorsa ayrı metadata dosyasını indirin. **Çöz / Doğrula** sekmesinde şifreli PNG'yi, gerekiyorsa metadata JSON dosyasını ve aynı parolayı kullanın.

### Komut satırı

```powershell
.\run.ps1 -m src.cli encrypt --image images/selected/image_01.png --auto --review
.\run.ps1 -m src.cli decrypt --image output/encrypted/image_01_enc.png
.\run.ps1 -m src.cli verify --image output/encrypted/image_01_enc.png
```

`--review` önizlemesinden terminale dönün. Kutu numaralarını yazarak bölgeleri çıkarabilir, `ekle` ile fareyle yeni bölge seçebilir ve `onay` ile devam edebilirsiniz. `decrypt` başarılıysa çözülmüş PNG'yi `output/decrypted/` altına yazar. `verify` bütünlük kontrolünü dosya yazmadan yapar. CLI, ayrı metadata dosyasını şifreli PNG'nin yanında arar. Farklı bir konum için `--metadata` kullanın. `encrypt --embed`, ayrı dosyaya ek olarak metadata'yı PNG'ye de gömer.

| CLI çıkış kodu | Anlamı |
| --- | --- |
| `0` | İşlem başarılı. |
| `2` | Parola yanlış. |
| `3` | Görüntü veya bölge bütünlüğü doğrulanamadı. |
| `4` | Girdi, dosya biçimi veya metadata hatası. Geçerli bölge bulunmaması ve incelemenin iptali de bu kodu döndürür. |

## Testler

```powershell
.\run.ps1 -B -m unittest discover -v -Log
```

Tam keşif komutu, Tesseract gerektiren `tests.test_ocr_integration` ve `tests.test_ocr_improvements_integration` modüllerini de çalıştırır. Bu iki modülü tek başına çalıştırmak için aşağıdaki komutu kullanın.

```powershell
.\run.ps1 -B -m unittest -v tests.test_ocr_integration tests.test_ocr_improvements_integration -Log
```

## Proje yapısı

- `src/` — Şifreleme çekirdeği, metadata, görüntü işlemleri, dedektörler, CLI ve Streamlit arayüzü.
- `experiments/` — Ön deneyler, tespit değerlendirmeleri ve Hafta 5 güvenlik analizi.
- `tests/` — Birim, model ve entegrasyon testleri.
- `docs/` — Tasarım, deney sonuçları ve güvenlik raporları.
- `models/` — Tespit ve OCR model dosyaları, kaynak bilgileri ve lisanslar.
- `images/selected/` — Deneylerde kullanılan görüntüler ve `labels.json` etiketleri.

## Sonuçlar

- Yüz tespitinin yakalama oranı (recall) **%60,92**. [Birleşik tespit raporu](docs/detection_pipeline_results.md)
- Plaka tespitinin yakalama oranı **%68,18**. [Birleşik tespit raporu](docs/detection_pipeline_results.md)
- Şifrele–çöz döngüsünde **36/36 görüntüde** piksel SHA-256 değerleri eşleşti. [Güvenlik analizi](docs/guvenlik_analizi.md)
- Seçici şifrelemede görüntü alanının medyan **%3,14**'ü şifrelendi. [Güvenlik analizi](docs/guvenlik_analizi.md)

## Veri seti
`images/selected/` klasöründeki 36 test görüntüsü, Google **Open Images** veri setinden türetilmiş bir Roboflow Universe alt kümesinden (YOLO formatı, yüz ve plaka etiketli) seçilmiştir.
- **Asıl kaynak:** Open Images Dataset – https://storage.googleapis.com/openimages/web/index.html
- **Lisans:** Etiketler CC BY 4.0 (Google LLC); görüntüler Open Images tarafından CC BY 2.0 olarak listelenmiştir.
- **Görüntü kimlikleri:** `labels.json` içindeki `source_file` alanının ilk 16 karakteri (ör. `00493f6c61b373d3`) Open Images görüntü kimliğidir.
**Yapılan değişiklikler:** 36 görüntü seçildi, PNG formatına dönüştürüldü ve YOLO etiketleri piksel koordinatlı `labels.json` biçimine çevrildi. Ham veri seti repoda bulunmaz.
OCR testlerindeki belgeler `experiments/synthetic_ocr_data.py` ile üretilen yapay görüntülerdir; gerçek kişisel veri içermez.

## Modeller ve lisanslar

| Model | Lisans | Depodaki belgeler |
| --- | --- | --- |
| YuNet | MIT | [Model bilgileri](models/README.md), [lisans](models/YUNET_LICENSE) |
| YOLOX-S plaka modeli | Apache-2.0 | [Model bilgileri](models/plate/README.md), [lisans](models/plate/LICENSE), [atıflar](models/plate/NOTICE) |
| Tesseract ve dil modelleri | Apache-2.0 | [Motor ve model bilgileri](models/ocr/README.md), [dil modellerinin lisans metni](models/ocr/LICENSE) |

## Ekip

[ekip üyeleri buraya]
