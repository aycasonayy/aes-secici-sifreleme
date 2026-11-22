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

## Çalıştırma

Windows PowerShell'de proje kökünden `run.ps1` kullanın. Çalıştırıcı önce proje içindeki
`.venv\Scripts\python.exe`, bulunamazsa `venv\Scripts\python.exe` dosyasını kullanır.
Türkçe karakterler ile ✔/✘ işaretleri
için konsol girişini, çıktısını ve Python'u UTF-8 olarak ayarlar. Python'un çıkış
kodunu geri döndürür; sanal ortamı ayrıca etkinleştirmeniz gerekmez.

```powershell
.\run.ps1 experiments/week2_test.py --password "Test-Parola-123"
.\run.ps1 experiments/week2_test.py --password "Test-Parola-123" -Log
.\run.ps1 experiments/week2_test.py | Select-String "image_35", "TEST 2"
```

`-Log`, çıktıyı ekranda gösterirken `output/logs/<script_adı>_<YYYYMMDD_HHMMSS>.log`
dosyasına UTF-8 olarak da kaydeder; klasör yoksa oluşturulur. Bu seçenek
çalıştırıcıya aittir, diğer argümanlar Python'a olduğu gibi iletilir.

PowerShell “running scripts is disabled” hatası verirse şu komutu çalıştırın:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## Arayüz

Bağımlılıklar kurulduktan sonra PowerShell’de proje kökünden açın.

```powershell
.\run.ps1 -m streamlit run src/app.py
```

Görüntü yükleyip hassas bölgeleri tespit edin veya koordinatla ekleyin. Elle kutu
eklemek için önizlemede kutunun karşılıklı iki köşesine tıklayın. Şifrelemeden
önce düzenlenebilir tablodaki seçimi ve önizlemeyi kontrol edin. İkinci sekmede
şifreli PNG ve gerekiyorsa ayrı metadata JSON dosyasıyla doğrulama veya çözme yapın.

## Kurulum

Otomatik testleri proje kökünden tek komutla çalıştırabilirsiniz:

```powershell
python -m unittest discover -v
# Projedeki sanal ortamı kullanmak için:
.\run.ps1 -B -m unittest discover -v
```

Testler metadata, CLI bütünlüğü ve bozulma kontrollerinin yanında Hafta 2 ve
görüntü deneylerini de çalıştırır. Veri kullanan deneyler geçici proje kopyalarında
yürütülür; mevcut `output/` dosyaları değiştirilmez. PowerShell çalıştırıcı testleri
Windows ve PowerShell gerektirir; diğer sistemlerde atlanır.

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
