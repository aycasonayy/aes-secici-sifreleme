# Tasarım Taslağı

## Algoritma

Seçilen bölgeler AES-256-GCM ile şifrelenecektir. GCM, ek doğrulanmış veri destekli kimlik doğrulamalı şifreleme (AEAD) sağlayarak bölge verisinin gizliliğini ve bütünlüğünü aynı işlemde korur. AES işlemleri için `cryptography` kütüphanesi kullanılacak, özel bir AES uygulaması geliştirilmeyecektir.

GCM'nin şifreleme bileşeni CTR tabanlıdır ve dolgulama gerektirmez. **Doğrulama etiketi hariç şifreli veri uzunluğu, düz metin uzunluğuyla aynıdır.** Böylece şifreli baytlar, bölgenin boyutu değiştirilmeden piksel değerlerinin yerine yazılabilir. `AESGCM.encrypt` çıktısının son 16 baytındaki etiket ayrılarak JSON dosyasında saklanacaktır.

ECB, aynı düz metin bloklarını aynı şifreli bloklara dönüştürerek görüntü desenlerini açığa çıkardığı için reddedilmiştir. Bu durum [ECB–GCM karşılaştırma figüründe](../output/ecb_vs_gcm.png) gözlenmiştir. CBC ise genel durumda dolgulama gerektirmesi ve tek başına bütünlük doğrulaması sağlamaması nedeniyle tercih edilmemiştir.

## Anahtar Türetme

Paroladan anahtar üretmek için PBKDF2-HMAC-SHA256 kullanılacaktır. Her şifreleme işlemi için 16 baytlık rastgele salt üretilecek, 600.000 iterasyon uygulanacak ve 32 baytlık (256 bit) anahtar türetilecektir. Salt gizli değildir; aynı parolanın farklı salt değerleriyle farklı anahtarlar üretmesini sağlar ve metadata içinde saklanır.

PBKDF2 ile türetilen 32 baytlık `master_key`, HKDF-SHA256 ile `salt=None` ve `info=b"aes-selective:v1:enc+mac"` kullanılarak 64 bayta genişletilir; ilk 32 bayt `enc_key`, son 32 bayt `mac_key` olarak ayrılır. PBKDF2-SHA256 doğrudan 64 bayt üretirse her 32 baytlık blok için tüm iterasyonları yeniden çalıştırır; saldırgan ise önceki tasarımda yalnızca ilk bloktan elde ettiği şifreleme anahtarı ve GCM etiketiyle parola tahminini sınayabilir. PBKDF2 + HKDF yapısı bu ek türetme maliyetini önlerken şifreleme ve HMAC için ayrı anahtarlar sağlar; metadata içindeki `kdf.algorithm` değeri `PBKDF2-HMAC-SHA256` olarak korunur. Bu değişiklik anahtarları değiştirdiğinden önceki türetme yöntemiyle şifrelenen dosyalar yeni uygulamayla çözülemez.

Metadata'daki `kdf.iterations`, anahtar türetme başlamadan önce **1–2.000.000**
aralığında tam sayı olarak doğrulanır; boolean, metin ve ondalıklı değerler
reddedilir. Üst sınır `src/metadata.py` içindeki `MAX_KDF_ITERATIONS` sabitidir;
metadata doğrulaması ve doğrudan `derive_keys()` çağrısı aynı kontrolü kullanır.
Bu yerel iş yükü sınırı, tek bir metadata girdisinin PBKDF2 maliyetini varsayılanın
yaklaşık 3,33 katıyla sınırlar; sabit süre garantisi veya istek hız sınırı değildir.
Yeni şifrelemelerde **600.000** iterasyon korunur. Daha düşük pozitif değerler,
mevcut dosyaları gereksiz yere reddetmemek için kabul edilir; yeni şifreleme ayarı
olarak önerilmez. Geçersiz değerlerde `decrypt` ve `verify`, çıktı yazmadan `4`
döndürür. Format sürümü **1** olarak kalır; mevcut PBKDF2+HKDF biçimindeki
600.000 iterasyonlu dosyalar etkilenmez. Bu kontrol, HKDF öncesindeki eski
dosyalara destek veya metadata dönüşümü eklemez.

600.000 iterasyon, [OWASP parola saklama rehberinin PBKDF2-HMAC-SHA256 için belirttiği iş yüküyle](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#pbkdf2) uyumludur. Bu rehberin bağlamı parola saklamadır; projede PBKDF2 parametresi için referans alınmıştır.

Ön deneyde bu ayarla anahtar türetme 90,663 ms, yaklaşık 90 ms sürmüştür. Ölçülen ortamda bu gecikme kısa bir kullanıcı işlemi için düşük kabul edilmiştir. İş yükü, saldırganın her parola tahmininde de tekrarlandığından kaba kuvvet denemelerini düşük iterasyon sayılarına göre ciddi ölçüde yavaşlatır. Süre donanıma bağlıdır; zayıf bir parola yalnızca iterasyon artırılarak güvenli hâle getirilemez. Anahtar görüntü başına bir kez türetilecek ve bölgeler için farklı nonce değerleriyle kullanılacaktır.

## Nonce

Her bölge için `os.urandom(12)` ile ayrı, 12 baytlık (96 bit) rastgele nonce üretilecektir. Nonce gizli değildir ve ilgili bölgenin metadata kaydında tutulacaktır. Aynı anahtar altında nonce tekrarının GCM güvenliğini bozması nedeniyle nonce değerleri yeniden kullanılmayacak; aynı işlemde üretilen değerlerin tekrar etmediği kontrol edilecektir.

Görüntünün yeniden şifrelenmesi sırasında yeni salt ve yeni bölge nonce değerleri üretilecektir. Rastgele nonce üretimi çakışma olasılığını çok düşük tutar; sınırsız sayıda işlem için matematiksel benzersizlik garantisi vermez.

## AAD

Her bölge için ek doğrulanmış veri (AAD), bölge koordinatlarını `[x, y, w, h]`, görüntü boyutunu `[H, W, C]` ve format sürümünü içerecektir. Burada `x, y` sol üst köşeyi, `w, h` genişlik ve yüksekliği; `H, W, C` ise görüntünün yüksekliğini, genişliğini ve kanal sayısını ifade eder.

AAD şifrelenmez ancak doğrulama etiketine bağlanır. Böylece koordinatların, görüntü boyutunun veya sürümün değiştirilmesi doğrulama sırasında tespit edilir. AAD, bu alanların JSON olarak UTF-8 kodlanmasıyla oluşturulacak; alan sırası ve boşluk kullanımı sabitlenecektir. Çözme sırasında aynı bayt dizisinin yeniden oluşturulması zorunludur. Metadata'daki boyut ile okunan görüntünün gerçek boyutu ayrıca karşılaştırılacaktır. Sınıf adı bu AAD kapsamına dahil olmadığından kriptografik olarak doğrulanmış kabul edilmez.

## Metadata Formatı

Şifreli görüntüyle aynı temel ada sahip ayrı bir JSON dosyası kullanılacaktır. Örneğin `image_01.png` için metadata dosyası `image_01.json` olacaktır. Bu ayrım, piksel verisinin PNG içinde kayıpsız saklanmasını ve çözme parametrelerinin açık bir yapıda taşınmasını sağlar.

Aşağıdaki örnekte hex değerler yalnızca biçimi göstermek amacıyla verilmiştir; gerçek kullanımda rastgele üretilmeli ve şifreleme sonucundan alınmalıdır.

```json
{
  "version": 1,
  "kdf": {
    "algorithm": "PBKDF2-HMAC-SHA256",
    "iterations": 600000,
    "salt": "9d5b70a182c64f3e8a19d2f407bc56e3"
  },
  "image_shape": [480, 640, 3],
  "regions": [
    {
      "id": 1,
      "sinif": "face",
      "box": [120, 80, 200, 200],
      "nonce": "a8c3f102d45e6790b12c3d4e",
      "tag": "c4f761902ab83d5e6f1098a7b2c3d4e5"
    }
  ]
}
```

`salt`, `nonce` ve `tag` alanları sırasıyla 16, 12 ve 16 baytlık değerlerin hex gösterimleridir. **Anahtar ve parola metadata içinde ASLA saklanmayacaktır.** Çözme anahtarı, kullanıcının verdiği parola ve kayıtlı KDF parametrelerinden yeniden türetilecektir. Metadata şeması, desteklenen sürüm, alan türleri, bayt uzunlukları ve kutu sınırları işlemden önce doğrulanacaktır.

## Çıktı Formatı

Şifreli görüntü yalnızca kayıpsız PNG biçiminde kaydedilecektir. PNG, şifreli baytların yerleştirildiği piksel değerlerini değiştirmeden saklamaya uygundur. JPEG sıkıştırması bu değerleri değiştirerek ilgili bölgeyi özgün etiketle çözülemez hâle getirebilir. Deney 5'te PNG'den alınan bölge başarıyla çözülmüş, JPEG'den alınan bölgede `InvalidTag` hatası oluşmuştur.

PNG dosyasına yeniden boyutlandırma, renk dönüşümü veya başka bir piksel işlemi uygulanması da şifreli veriyi bozabilir. PNG ve eşleşen JSON dosyası birlikte korunmalıdır.

## Hata Senaryoları

| Senaryo | Tespit Yöntemi | Kullanıcıya Gösterilecek Mesaj |
| --- | --- | --- |
| Yanlış parola | Türetilen anahtarla GCM doğrulamasında `InvalidTag` | Parola yanlış olabilir veya şifreli veri ya da metadata değiştirilmiş olabilir. Bütünlük doğrulanamadı. |
| Şifreli bölgede piksel değişikliği | GCM doğrulamasında `InvalidTag` | Parola yanlış olabilir veya şifreli veri ya da metadata değiştirilmiş olabilir. Bütünlük doğrulanamadı. |
| Metadata'da koordinat değişikliği | Sınır ve şema denetimi; geçerli sınırlar içindeki değişiklikte AAD üzerinden `InvalidTag` | Bölge koordinatları geçersiz veya bütünlük doğrulanamadı. |
| Tag değişikliği | Etiket uzunluk ve biçim denetimi; GCM doğrulamasında `InvalidTag` | Doğrulama etiketi geçersiz veya bütünlük doğrulanamadı. |
| Görüntünün JPEG'e dönüştürülmesi | Gerçek dosya biçimi denetimi; işlenirse GCM doğrulamasında `InvalidTag` oluşabilir | Kayıplı görüntü biçimi desteklenmiyor. Özgün şifreli PNG dosyasını kullanın. |
| Metadata dosyasının eksik olması | Eşleşen JSON dosyasının varlık denetimi | Metadata dosyası bulunamadı. Görüntüyle eşleşen JSON dosyasını sağlayın. |
| Görüntü dışına taşan seçim | Şifrelemeden önce kutunun görüntü sınırlarına kırpılması ve boş bölge denetimi | Seçim görüntü sınırlarına kırpıldı. Boş kalan bölge işleme alınmadı. |

Yanlış parola ile şifreli verinin veya geçerli biçimdeki etiketin bozulması GCM tarafından nedenlerine göre ayırt edilemez; her ikisi de `InvalidTag` üretir. Bu nedenle hata mesajı kesin olarak yanlış parola ya da veri bozulması teşhisi koymamalıdır. Çözme sırasında metadata koordinatları sessizce kırpılmayacak; geçersiz koordinatlar reddedilecektir. Doğrulama başarısız olduğunda çözülmüş çıktı başarılı sonuç olarak sunulmayacaktır.

## Mimari Diyagram

```mermaid
flowchart TD
    subgraph S[Şifreleme akışı]
        S1[Görüntü yükle] --> S2[Bölge seç: manuel veya otomatik]
        S2 --> S3[Parola al]
        S3 --> S4[Rastgele salt ile anahtar türet]
        S4 --> S5[Her bölge için ayrı nonce ve AAD ile GCM şifrele]
        S5 --> S6[Şifreli baytlarla pikselleri değiştir]
        S6 --> S7[PNG ve JSON kaydet]
    end
    subgraph C[Çözme akışı]
        C1[PNG, JSON ve parola al] --> C2[Biçim ve metadata denetimi]
        C2 --> C3[Kayıtlı salt ve parametrelerle anahtar türet]
        C3 --> C4[Her bölge için AAD oluştur, doğrula ve çöz]
        C4 --> C5{Tüm bölgeler doğrulandı mı?}
        C5 -->|Evet| C6[Başarılı: özgün pikselleri geri yerleştir]
        C5 -->|Hayır| C7[Başarısız: hata bildir]
    end
```

## Birleşik tespit akışı

Yüz önerileri varsayılan olarak YuNet, isteğe bağlı olarak Haar ile üretilir. Plaka
için YOLOX-S, hassas metin için Tesseract ve biçim doğrulaması kullanılır. OCR
çıktısı yalnızca kutu ve veri türü taşır, okunan T.C. kimlik numarası, telefon veya
e-posta değeri kaydedilmez. Kullanılamayan dedektörler uyarıyla atlanır.

CLI ve arayüz, otomatik kutuların dört kenarına varsayılan olarak kutu boyutunun %20’si kadar
pay eklenir. Bu pay, tespit sınırının hemen dışında kalan hassas pikselleri kapsamak
içindir. Kutular görüntü sınırına kırpılır ve aynı sınıfta IoU değeri 0,30’u aşan
kutular birleştirilir. Farklı kişisel bilgi türleri birleşirse tek bir alt tür
yazılmaz.

Otomatik tespit bölge önerir ve son karar kullanıcıdadır. Ölçülen recall, örnek
veri setinde varsayılan YuNet için [%60,92](yunet_comparison.md) ve plaka için
[%68,18](plate_detection_results.md) olduğundan bazı bölgeler açıkta kalabilir.
CLI’de `encrypt --auto --review` kutuları numaralı gösterir. Kullanıcı kutu
numarasıyla çıkarabilir, `ekle` ile fareyle yeni kutu çizebilir ve `onay` vererek
şifrelemeyi başlatabilir. `--auto` tek başına önerileri doğrudan şifrelemeye aktarır.

## Arayüz

Şifreleme sekmesinde kullanıcı görüntüyü yükler, otomatik tespiti başlatır ve
önerileri koordinat tablosunda düzenler. Düzenlenmiş seçim önizlemede gösterilir.
Parola ve tekrarı eşleşince kullanıcı şifrelemeyi başlatabilir. Çözme ve doğrulama
sekmesi şifreli PNG’yi ve gerekiyorsa ayrı metadata JSON’u alır. Çözülmüş görüntü
yalnızca parola, görüntü bütünlüğü ve tüm bölge kontrolleri başarılıysa sunulur.

Arayüz, işleme ve indirme dosyalarını bellekte üretir. Parolalar maskeli alanlarda
yalnızca işlem için tutulur, günlüğe veya dosyaya yazılmaz ve işlemden sonra alanlar
temizlenir. Ortak önbellek yalnızca dedektör nesnelerini tutar.

[Ölçüm raporu](detection_pipeline_results.md) %30 kenar payını öneriyor. CLI ve
arayüz için %20 seçildi. %20’den %30’a geçişte en az %90 kapsanan kutuların oranı
%62,23’ten %64,53’e çıkarken şifrelenen alan yaklaşık 2,5 kattan 2,9 kata yükseliyor.
Bu noktada ek alanın getirisi azalıyor. Kalan açığın önemli bölümü hiç bulunamayan
kutulardan kaynaklandığı için kenar payını artırmak tek başına yeterli değil.

## Tehdit Modeli ve Sınırlamalar

Saldırganın şifreli PNG ve JSON dosyalarını okuyabildiği, kopyalayabildiği ve değiştirebildiği; parola ve türetilen anahtara erişemediği varsayılmaktadır. Amaç, seçilen bölgelerin içeriğini gizlemek ve bu bölgeler ile AAD kapsamındaki alanlarda yapılan değişiklikleri tespit etmektir.

- **Bölge konum ve boyutlarının açıkta kalması:** Koordinatlar, boyutlar ve sınıf adları metadata içinde açıktır. Görselde bir yüzün bulunduğu ve nerede yer aldığı bilgisi sızabilir.
- **Zayıf parola riski:** Dosyalara erişen saldırgan çevrimdışı parola tahminleri yapabilir. PBKDF2 bu denemeleri yavaşlatır; düşük entropili parolaların riskini ortadan kaldırmaz.
- **JPEG ve kayıplı platform uyumsuzluğu:** JPEG dönüşümü veya görüntüleri yeniden sıkıştıran platformlar şifreli piksel değerlerini bozabilir. Dosyalar kayıpsız biçimde aktarılmalıdır.
- **Anahtar paylaşımı problemi:** Simetrik tasarım, yetkili taraflar arasında güvenli parola veya anahtar paylaşımı gerektirir. İleride kimlik doğrulaması içeren ECDH tabanlı anahtar anlaşması ya da RSA tabanlı anahtar taşıma yaklaşımı değerlendirilebilir.
- **Şifrelenmemiş alanların bütünlüğünün korunmaması:** Bölge dışındaki pikseller GCM doğrulamasının kapsamında değildir. İleride tüm görüntü ve ilgili metadata için ayrı bir anahtarla HMAC eklenebilir.
