# AES Tabanlı Seçici Görüntü Şifreleme ile Kişisel Veri Gizliliğinin Sağlanması

Bu üniversite dersi projesinde, görüntülerdeki yüz, plaka ve kişisel bilgi gibi hassas bölgelerin kullanıcı tarafından seçilmesi, AES-256-GCM ile şifrelenmesi, doğru parolayla geri çözülmesi ve bütünlüğünün doğrulanması hedeflenmektedir. Paroladan anahtar türetmek için PBKDF2 kullanılacaktır.

Proje şu anda yalnızca klasör yapısı ve şablon dosyalardan oluşmaktadır. Henüz herhangi bir işlev uygulanmamıştır.

## Klasör Yapısı

```text
aes-secici-sifreleme/
├── src/
│   ├── __init__.py
│   ├── crypto_core.py
│   ├── roi.py
│   ├── metadata.py
│   └── app.py
├── experiments/
│   ├── exp1_gcm_text.py
│   ├── exp2_kdf.py
│   ├── exp3_ecb_vs_gcm.py
│   ├── exp4_roi.py
│   ├── exp5_png_vs_jpeg.py
│   ├── prepare_selected.py
│   ├── visualize_labels.py
│   └── migrate_labels.py
├── images/
│   └── selected/
│       ├── image_01.png
│       ├── ...
│       └── labels.json
├── output/
│   ├── label_check/
│   └── .gitkeep
├── docs/
│   ├── notlar.md
│   ├── literatur.md
│   ├── tasarim.md
│   └── deney_sonuclari.md
├── requirements.txt
├── README.md
└── .gitignore
```

`src/` asıl kod, `experiments/` denemeler, `images/` test görüntüleri, `output/` şifreli ve çözülmüş çıktılar, `docs/` ise notlar ve rapor taslakları için ayrılmıştır.

## Kurulum

Komutları proje kök dizininde çalıştırın.

### Windows (PowerShell)

Sanal ortamı oluşturun ve etkinleştirin:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

Bağımlılıkları yükleyin:

```powershell
pip install -r requirements.txt
```

### macOS / Linux

Sanal ortamı oluşturun ve etkinleştirin:

```bash
python3 -m venv venv
source venv/bin/activate
```

Bağımlılıkları yükleyin:

```bash
pip install -r requirements.txt
```

Mevcut görüntü ve etiket adlarını yeni biçime geçirmek için proje kökünde önce `python experiments/migrate_labels.py` komutunu çalıştırın. Dönüşüm, `images/selected/etiketler.json` dosyasını `images/selected/labels.json` biçimine, `goruntu_XX.png` adlarını `image_XX.png` biçimine çevirir.
