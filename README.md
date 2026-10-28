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
│   └── exp5_png_vs_jpeg.py
├── images/
│   └── .gitkeep
├── output/
│   └── .gitkeep
├── docs/
│   ├── notlar.md
│   ├── literatur.md
│   └── tasarim.md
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
