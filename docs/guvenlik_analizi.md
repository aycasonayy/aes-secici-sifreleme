# Hafta 5 · Güvenlik analizi

36 görüntü, 654 etiketli bölge. Tohum 42. Çalıştırma türü: standart.

Bölgeler `labels.json` kutularından alındı. Piksel istatistikleri, bölge sırasını koruyan tohumlu bir AES-GCM deney kopyasından ölçüldü. Bütünlük, kayıpsızlık ve üretim süreleri ayrı akışta ölçüldü. Üretim salt ve nonce değerleri sistem rastgeleliğinden gelir.

## 5.1 Entropi

Her bölge için 256 değerli frekans dağılımından kanal entropileri hesaplandı ve ortalandı. Kanal başına N piksel varsa kuramsal üst sınır min(8, log₂N) bit/pikseldir. En az 4.096 piksellik alt grup, küçük örneklemlerdeki frekans tahmini yanlılığını azaltmak için ayrıca gösterildi.

| Küme | Bölge | Orijinal (bit/piksel) | Şifreli (bit/piksel) | Ort. üst sınır |
| --- | --- | --- | --- | --- |
| Tüm bölgeler | 654 | 6,252 | 6,827 | 7,302 |
| En az 4.096 piksel | 34 | 7,084 | 7,977 | 8,000 |

[Şekil 5.1 · Özet istatistikler](../output/week5/figures/istatistikler.png)

Şifreli entropi, kutu büyüklüğü ve örneklem üst sınırıyla birlikte yorumlanmalıdır. Bu ölçüm tek başına kriptografik güvenlik kanıtı değildir.

## 5.2 Komşu piksel korelasyonu

Yatay, dikey ve sağ aşağı çapraz yönlerde bölge başına en fazla 4096 komşu çift tekrarsız örneklendi. Aynı konumlar iki görüntüde kullanıldı. Tanımsız kanal değerleri ortalamadan çıkarıldı.

| Yön | Orijinal r | Şifreli r | Orijinal geçerli bölge | Şifreli geçerli bölge |
| --- | --- | --- | --- | --- |
| Yatay | 0,785 | -0,004 | 654 | 654 |
| Dikey | 0,894 | -0,006 | 654 | 654 |
| Çapraz | 0,694 | -0,006 | 654 | 654 |

[Şekil 5.1 · Yönlere göre korelasyon](../output/week5/figures/istatistikler.png)

Orijinal için yaklaşık 0,9 yalnızca bir referanstır. Doku, bölge boyutu ve kanal içeriği sonucu etkiler. Şifreli yön ortalamaları sıfırla karşılaştırılır. Küçük örneklemler belirgin saçılım gösterebilir.

## 5.3 Histogram

Her kanalda beklenen frekans N/256 alınarak Pearson ki-kare değeri hesaplandı. Örnek şekil, seçilen ilk üç görüntünün ilk etiketli kutusunu özgün renk kanallarıyla gösterir. Hızlı çalıştırmada mevcut örnek sayısı kullanılır.

| Küme | Bölge | Orijinal ort. χ² | Şifreli ort. χ² |
| --- | --- | --- | --- |
| Tüm bölgeler | 654 | 3045,360 | 255,028 |
| En az 4.096 piksel | 34 | 41251,221 | 253,720 |

[Şekil 5.2 · Kanal histogramları](../output/week5/figures/histogramlar.png)

Tekdüze dağılım için beklenen ki-kare yaklaşık 255’tir. N/256 küçük olduğunda tablo betimleyicidir ve anlamlılık testi olarak kullanılmaz.

## 5.4 Anahtar hassasiyeti

Üretim akışındaki çözme denemesinde parolanın son karakteri değiştirildi. Kontrollü bölge deneyinde aynı salt ve nonce, iki farklı paroladan türetilen iki anahtarla kullanıldı. NPCR ve UACI, GCM etiketini dışarıda bırakarak piksel bileşenleri üzerinden hesaplandı.

| Ölçüm | Sonuç | Referans |
| --- | --- | --- |
| Yanlış parola reddi | 36/36 (%100,00) | %100 |
| Ortalama NPCR | %99,59 | %99,61 |
| Ortalama UACI | %33,47 | %33,46 |

[Şekil 5.3 · Yanlış anahtarın sayaç akışı](../output/week5/figures/anahtar_hassasiyeti.png)

Şekilde GCM veri sayaç başlangıcıyla AES-CTR kullanılarak yalnızca açıklama amacıyla gürültü üretildi. Sistem parola veya etiket kontrolü başarısız olduğunda çözülmüş görüntü çıktısı vermez.

## 5.5 Nonce tekrarı

Bir pikselin tek bileşeninde bir bit değiştirildi. Aynı anahtarla önce aynı nonce, ardından farklı nonce kullanıldı. Aynı nonce sayaç akışını tekrarladığı için şifreli metinlerin XOR’u düz metinlerin XOR’una eşittir. Yalnızca değişen bayt farklı çıkar.

| Koşul | Ort. NPCR (%) | Ort. UACI (%) | Referans NPCR (%) |
| --- | --- | --- | --- |
| Aynı nonce | 0,285595 | 0,001120 | 0,285595 |
| Yeni nonce | 99,61 | 33,44 | 99,61 |

[Şekil 5.4 · Nonce tekrarı ve XOR](../output/week5/figures/nonce_tekrari_xor.png)

Tek bayt ve XOR denetimi 654/654 bölgede sağlandı. Ayrı XOR şekli için eşitlik doğrulandı. Yeni nonce için UACI referansı %33,46’dır.

## 5.6 Bütünlük

Her görüntüde Hafta 3 senaryoları ve mevcut CLI bütünlük testleri kullanıldı. CLI’nin gerçek giriş noktası aynı süreçte çalıştırıldı. Birden fazla alt durum içeren test, tüm alt durumlar başarılıysa başarılı sayıldı.

| Küme | Senaryo | Başarılı / toplam | Başarı (%) |
| --- | --- | --- | --- |
| Hafta 3 | 1. Değişiklik yok | 36/36 | 100,00 |
| Hafta 3 | 2. Yanlış parola | 36/36 | 100,00 |
| Hafta 3 | 3. Bölge içinde piksel | 36/36 | 100,00 |
| Hafta 3 | 4. Bölge dışında piksel | 36/36 | 100,00 |
| Hafta 3 | 5. Koordinat kaydırma | 36/36 | 100,00 |
| Hafta 3 | 6. GCM tag değiştirme | 36/36 | 100,00 |
| Hafta 3 | 7. Bölge silme | 36/36 | 100,00 |
| Hafta 3 | 8. JPEG dönüşümü | 36/36 | 100,00 |
| Hafta 3 | 9. Metadata yok | 36/36 | 100,00 |
| Hafta 3 | 10. Gizli parola alanı | 36/36 | 100,00 |
| CLI | Sağlam görüntü çözülür | 36/36 | 100,00 |
| CLI | Şemaya uygun ve eksik alanlı metadata değişikliği reddedilir | 36/36 | 100,00 |
| CLI | Bölge içi ve dışı piksel bozulması çıktı üretmez | 36/36 | 100,00 |
| CLI | Yanlış parola çıktı üretmez | 36/36 | 100,00 |
| CLI | Şifreleme PNG ve metadata yazar | 36/36 | 100,00 |
| CLI | Hatalı çözme ve doğrulama mevcut çıktıyı korur | 36/36 | 100,00 |
| CLI | Doğrulama sağlam ve hatalı girdilerde çıktı üretmez | 36/36 | 100,00 |
| CLI | Başarılı doğrulama mevcut çıktıyı korur | 36/36 | 100,00 |
| CLI | Doğrulama değiştirilmiş metadata'yı reddeder | 36/36 | 100,00 |

[Şekil 5.1 · Bütünlük senaryoları](../output/week5/figures/istatistikler.png)

Bölge içi değişiklik GCM etiketiyle, bölge dışı değişiklik ise tüm görüntüyü kapsayan HMAC ile denetlenir. Beklenen davranıştan sapmalar aşağıda ve ham JSON’da saklanır.

## 5.7 Kayıpsızlık

Şifreli görüntü PNG olarak belleğe kodlanıp tekrar okundu. Çözülmüş piksel dizisi özgün diziyle MSE, PSNR ve SHA-256 üzerinden karşılaştırıldı. SHA-256 değerleri dosya kabı yerine piksel baytlarından hesaplandı.

| Görüntü | MSE | PSNR (dB) | SHA-256 eşit |
| --- | --- | --- | --- |
| image_01.png | 0,000000 | ∞ | Evet |
| image_02.png | 0,000000 | ∞ | Evet |
| image_03.png | 0,000000 | ∞ | Evet |
| image_04.png | 0,000000 | ∞ | Evet |
| image_05.png | 0,000000 | ∞ | Evet |
| image_06.png | 0,000000 | ∞ | Evet |
| image_07.png | 0,000000 | ∞ | Evet |
| image_08.png | 0,000000 | ∞ | Evet |
| image_09.png | 0,000000 | ∞ | Evet |
| image_10.png | 0,000000 | ∞ | Evet |
| image_11.png | 0,000000 | ∞ | Evet |
| image_12.png | 0,000000 | ∞ | Evet |
| image_13.png | 0,000000 | ∞ | Evet |
| image_14.png | 0,000000 | ∞ | Evet |
| image_15.png | 0,000000 | ∞ | Evet |
| image_16.png | 0,000000 | ∞ | Evet |
| image_17.png | 0,000000 | ∞ | Evet |
| image_18.png | 0,000000 | ∞ | Evet |
| image_19.png | 0,000000 | ∞ | Evet |
| image_20.png | 0,000000 | ∞ | Evet |
| image_21.png | 0,000000 | ∞ | Evet |
| image_22.png | 0,000000 | ∞ | Evet |
| image_23.png | 0,000000 | ∞ | Evet |
| image_24.png | 0,000000 | ∞ | Evet |
| image_25.png | 0,000000 | ∞ | Evet |
| image_26.png | 0,000000 | ∞ | Evet |
| image_27.png | 0,000000 | ∞ | Evet |
| image_28.png | 0,000000 | ∞ | Evet |
| image_29.png | 0,000000 | ∞ | Evet |
| image_30.png | 0,000000 | ∞ | Evet |
| image_31.png | 0,000000 | ∞ | Evet |
| image_32.png | 0,000000 | ∞ | Evet |
| image_33.png | 0,000000 | ∞ | Evet |
| image_34.png | 0,000000 | ∞ | Evet |
| image_35.png | 0,000000 | ∞ | Evet |
| image_36.png | 0,000000 | ∞ | Evet |

[Şekil 5.1 · Görüntü başına karesel hata](../output/week5/figures/istatistikler.png)

Piksel eşitliği ve bütünlük birlikte 36/36 görüntüde sağlandı. Sıfır MSE için PSNR sonsuzdur.

## 5.8 Performans

1.024 × 1.024 piksellik sabit sentetik girdide her alan için 5 tekrarın medyanı alındı. Bölge sürelerinde anahtar hazırdır. PBKDF2-HMAC-SHA256 ayrı ölçüldü. Seçici ve tam görüntü süreleri anahtar türetme ve bütünlük işlemlerini içerir, PNG kodlamasını ve disk işlemlerini hariç tutar. Alan hesabında örtüşen pikseller bir kez sayıldı.

| Alan / işlem | Şifreleme (ms) | Çözme (ms) | Ayrı maliyet (ms) |
| --- | --- | --- | --- |
| 1024 | 0,035 | 0,016 | — |
| 4096 | 0,033 | 0,018 | — |
| 16384 | 0,064 | 0,028 | — |
| 65536 | 0,103 | 0,065 | — |
| 262144 | 0,909 | 1,089 | — |
| 1048576 | 3,424 | 3,369 | — |
| PBKDF2 | — | — | 134,087 |

| Görüntü | Seçici alan (%) | Seçici şifrele (ms) | Seçici çöz (ms) | Tam şifrele (ms) | Tam çöz (ms) |
| --- | --- | --- | --- | --- | --- |
| image_01.png | 2,43 | 75,268 | 73,767 | 78,966 | 77,458 |
| image_02.png | 0,63 | 90,994 | 150,248 | 106,181 | 88,935 |
| image_03.png | 0,90 | 138,116 | 82,258 | 140,201 | 70,164 |
| image_04.png | 0,46 | 88,040 | 75,862 | 82,974 | 104,683 |
| image_05.png | 0,83 | 83,777 | 99,348 | 141,854 | 171,794 |
| image_06.png | 8,13 | 137,039 | 157,291 | 301,786 | 273,366 |
| image_07.png | 3,30 | 84,044 | 83,969 | 89,495 | 153,624 |
| image_08.png | 7,48 | 88,407 | 176,181 | 194,214 | 183,604 |
| image_09.png | 3,55 | 167,506 | 179,229 | 199,972 | 178,490 |
| image_10.png | 3,44 | 133,800 | 185,248 | 184,141 | 155,376 |
| image_11.png | 9,90 | 119,583 | 120,279 | 174,064 | 144,224 |
| image_12.png | 4,86 | 133,242 | 85,958 | 88,475 | 100,011 |
| image_13.png | 1,90 | 141,952 | 124,407 | 117,933 | 153,503 |
| image_14.png | 19,42 | 110,385 | 150,281 | 104,741 | 173,580 |
| image_15.png | 6,62 | 87,560 | 74,851 | 138,678 | 117,830 |
| image_16.png | 1,74 | 97,088 | 68,706 | 114,664 | 143,540 |
| image_17.png | 26,70 | 113,002 | 190,801 | 164,331 | 129,811 |
| image_18.png | 7,82 | 153,804 | 185,200 | 172,104 | 151,546 |
| image_19.png | 14,72 | 112,423 | 173,504 | 144,320 | 108,676 |
| image_20.png | 4,18 | 140,250 | 100,709 | 179,632 | 133,699 |
| image_21.png | 0,58 | 182,057 | 110,892 | 118,097 | 78,397 |
| image_22.png | 54,23 | 172,308 | 108,542 | 116,587 | 162,868 |
| image_23.png | 4,32 | 148,984 | 129,129 | 128,531 | 143,863 |
| image_24.png | 2,97 | 170,941 | 124,540 | 187,605 | 193,288 |
| image_25.png | 3,71 | 91,405 | 176,826 | 182,668 | 185,687 |
| image_26.png | 0,97 | 72,322 | 183,018 | 137,382 | 131,138 |
| image_27.png | 1,16 | 129,399 | 142,296 | 120,406 | 141,865 |
| image_28.png | 0,90 | 174,212 | 160,174 | 128,972 | 106,805 |
| image_29.png | 2,82 | 103,146 | 176,082 | 150,791 | 206,244 |
| image_30.png | 1,78 | 129,087 | 168,116 | 185,929 | 185,284 |
| image_31.png | 1,18 | 188,212 | 152,305 | 127,685 | 124,497 |
| image_32.png | 1,87 | 137,132 | 166,670 | 204,090 | 182,054 |
| image_33.png | 2,82 | 125,798 | 167,706 | 133,135 | 109,656 |
| image_34.png | 0,79 | 78,714 | 112,778 | 199,404 | 192,779 |
| image_35.png | 3,49 | 112,300 | 107,806 | 149,241 | 135,777 |
| image_36.png | 7,34 | 76,073 | 68,831 | 130,975 | 175,097 |
| Medyan | 3,14 | 122,690 | 135,712 | 139,439 | 144,044 |

[Şekil 5.5 · Bölge alanına göre süre](../output/week5/figures/performans.png)

Tam şifrelemede alan oranı %100’dür. Çok sayıda küçük bölgenin ayrı doğrulanması ve sabit anahtar türetme maliyeti nedeniyle süre kazancı alan kazancıyla aynı oranda olmayabilir.

## Beklenen değerlerden sapmalar

Belirtilen denetimlerde sapma kaydedilmedi.

[Görüntü, bölge ve tekrar bazındaki ham ölçümler](../output/week5/results.json)
