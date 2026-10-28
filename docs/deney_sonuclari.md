# Ön Deney Sonuçları

Bu belge, seçici görüntü şifreleme tasarımını destekleyen beş ön deneyin sonuçlarını özetlemektedir. Ölçümler kullanılan görüntüye, yazılım ortamına ve donanıma bağlıdır; farklı sistemler için genel performans garantisi olarak yorumlanmamalıdır.

## Deney 1 — AES-GCM ve Bütünlük

AES-256-GCM ile 29 baytlık düz metin şifrelenmiş ve 45 baytlık çıktı elde edilmiştir. Çıktı, 29 baytlık şifreli içerik ile 16 baytlık doğrulama etiketinden oluşmaktadır. Dolayısıyla etiket hariç veri uzunluğu değişmemiştir.

| Deneme | Gözlenen sonuç |
| --- | --- |
| Doğru anahtarla çözme | Özgün metin geri elde edildi. |
| Şifreli veride tek bit değişikliği | `InvalidTag` ile tespit edildi. |
| Yanlış anahtarla çözme | `InvalidTag` ile tespit edildi. |
| AAD değişikliği | `InvalidTag` ile tespit edildi. |

Üç olumsuz denemenin üçünde de bütünlük doğrulaması başarısız olmuştur. Sonuçlar, denenen koşullarda hem şifreli içerik hem de AAD üzerindeki değişikliklerin tespit edildiğini göstermektedir. `InvalidTag`, hatanın yanlış anahtardan mı yoksa değiştirilmiş veriden mi kaynaklandığını tek başına belirtmez.

## Deney 2 — PBKDF2

PBKDF2-HMAC-SHA256 kullanılarak parola, salt ve iterasyon sayısının anahtar türetme üzerindeki etkisi incelenmiştir.

| Karşılaştırma | Anahtarlar eşit mi? | Yorum |
| --- | --- | --- |
| Aynı parola ve aynı salt | `True` | Aynı parametrelerle aynı anahtar yeniden üretildi. |
| Aynı parola ve farklı salt | `False` | Salt değişikliği farklı anahtar üretti. |
| Aynı salt ile `gizli123` ve `gizli124` | `False` | Küçük parola değişikliği belirgin biçimde farklı anahtarlar üretti. |

`gizli123` ve `gizli124` parolalarının farklı anahtarlar üretmesi çığ etkisiyle uyumlu bir gözlemdir. Tek bir örnek, anahtar bitlerindeki değişimin istatistiksel olarak ölçüldüğü kapsamlı bir çığ etkisi testi değildir.

| İterasyon | Süre |
| --- | --- |
| 1.000 | 0,163 ms |
| 100.000 | 13,959 ms |
| 200.000 | 26,348 ms |
| 600.000 | 90,663 ms |

İterasyon sayısı arttıkça anahtar türetme süresi artmıştır. 600.000 iterasyonda ölçülen yaklaşık 90 ms gecikme, deney ortamında etkileşimli kullanım için düşük kabul edilmiştir. Aynı işlem maliyeti saldırganın parola tahminlerine de uygulandığından daha yüksek iterasyon sayısı kaba kuvvet maliyetini artırmaktadır. Bu değerler ön ölçümlerdir; tekrarlı ölçüm ve değişkenlik analizi yapılmamıştır.

## Deney 3 — ECB ve GCM

Homojen renkli şekiller ve KVKK yazısı içeren yapay görüntü ile gerçek bir görüntü üzerinde ECB ve GCM çıktıları görsel olarak karşılaştırılmıştır.

| Yöntem | Görsel gözlem |
| --- | --- |
| AES-ECB | Yapay görüntüde şekillerin sınırları ve yazı seçilebildi. |
| AES-GCM | Denenen görüntülerde çıktı gürültü görünümündeydi; özgün şekiller seçilemedi. |

ECB'nin zayıflığı, tekrar eden bayt bloklarının bulunduğu homojen bölgelerde daha belirgindir. Aynı blokların aynı şifreli blokları üretmesi, içerik tamamen okunamasa bile yapısal bilgi sızdırır. Gerçek görüntüdeki doku ve renk çeşitliliği bu etkiyi daha az görünür kılabilir; bu durum ECB'yi güvenli hâle getirmez. GCM'nin gürültü görünümü ise tek başına kriptografik güvenlik kanıtı olarak değerlendirilmemelidir.

Karşılaştırma figürü: [output/ecb_vs_gcm.png](../output/ecb_vs_gcm.png).

## Deney 4 — Bölge Seçimi

Manuel ve etiket tabanlı bölge seçimi başarıyla çalışmıştır. Manuel yöntemde `cv2.selectROIs` ile birden fazla dikdörtgen seçilmiş; etiket tabanlı yöntemde JSON dosyasındaki `[x, y, w, h]` kutuları kullanılmıştır. Kutulara görüntü sınırlarına kırpma uygulanmış ve genişliği veya yüksekliği sıfır olan bölgeler işleme alınmamıştır.

| Yöntem | Uygulama | Sonuç |
| --- | --- | --- |
| Manuel seçim | Fareyle çoklu dikdörtgen seçimi ve bölgelerin karartılması | Başarılı |
| Etiket tabanlı seçim | Sınıflara göre çerçeveleme ve karartılmış görüntü oluşturma | Başarılı |

Bu deney, bölge koordinatlarının görüntü üzerinde kullanılabildiğini göstermektedir. Hazır etiketlerin kullanılması, otomatik tespit algoritmasının geliştirildiği veya doğruluğunun ölçüldüğü anlamına gelmez.

## Deney 5 — PNG ve JPEG

### Görüntü Değerlerinde Kayıp Karşılaştırması

Görüntü PNG ve iki JPEG kalite ayarıyla kaydedilmiş, dosyalar yeniden okunarak özgün görüntüyle karşılaştırılmıştır. PNG kayıpsız sonuç vermiştir. JPEG kayıtlarında piksel kanal değerlerinde değişiklik gözlenmiştir.

| Biçim | Farklı piksel kanal değeri sayısı | Toplam değer sayısına oranı (%) | Maksimum mutlak fark | Dosya boyutu (KB) |
| --- | --- | --- | --- | --- |
| PNG | [doldurulacak] | [doldurulacak] | [doldurulacak] | [doldurulacak] |
| JPEG, kalite 95 | [doldurulacak] | [doldurulacak] | [doldurulacak] | [doldurulacak] |
| JPEG, kalite 75 | [doldurulacak] | [doldurulacak] | [doldurulacak] | [doldurulacak] |

Sayım, her BGR kanal değerini ayrı bir değer olarak ele almaktadır; üç kanallı görüntüde toplam değer sayısı `H × W × 3` olarak hesaplanır. Farklı değer oranı doğrudan algısal kalite ölçüsü değildir. Kaynağın önceki sıkıştırma geçmişi sonuçları etkileyebileceğinden kalite ayarı ile bu oran arasında her örnekte aynı sıralama beklenmemelidir.

### Şifreli Bölgenin Kayıt Sonrası Çözülmesi

Seçilen bölge AES-256-GCM ile şifrelenmiş, etiket hariç şifreli baytlar piksellerin yerine yerleştirilmiştir. Bölge koordinatları ve görüntü boyutu AAD olarak kullanılmıştır. Aynı anahtar, nonce, AAD ve bellekte saklanan etiketle yeniden okunan bölgenin çözülmesi denenmiştir.

| Kayıt biçimi | Çözme sonucu | Yorum |
| --- | --- | --- |
| PNG | Başarılı; orijinalle birebir aynı: `True` | Şifreli bölgenin baytları korunmuştur. |
| JPEG, kalite 95 | `InvalidTag` | Kayıplı sıkıştırmanın değiştirdiği verinin bütünlüğü doğrulanamamıştır. |

Bu sonuç, şifreli görüntünün kayıpsız PNG olarak saklanması kararını desteklemektedir. JPEG sonrasında alınan hata AES'in bozulması değildir; GCM'nin değiştirilen şifreli veriyi reddetmesidir. Şifreli PNG tek başına bağımsız bir çözme paketi değildir; kalıcı kullanımda nonce, etiket ve diğer gerekli parametreler eşleşen metadata dosyasında korunmalıdır.
