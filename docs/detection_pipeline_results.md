# Birleşik Tespit Akışı Sonuçları

Görüntü sayısı: 36. Bire bir IoU eşleştirme eşiği: 0.50.
Kenar payı hassas alanın daha büyük bölümünü kaplarken kutuların birleşim alanını büyüterek IoU değerini düşürebilir. Bu nedenle eşleşme metrikleri ve ortalama IoU, kenar payı ve birleştirme öncesindeki ham kutulardan bir kez hesaplanır. Kenar payının etkisi ayrı kapsama tablosunda gösterilir.

Gizlilik açısından recall ve kapsama, hassas alanları açıkta bırakmamak için precision’dan daha önemlidir.

| Sınıf | TP | FP | FN | Precision | Recall | Ort. IoU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| face | 385 | 27 | 247 | %93.45 | %60.92 | %69.33 |
| plate | 15 | 2 | 7 | %88.24 | %68.18 | %83.62 |

Sınıf satırları aynı sınıftaki kutuları kullanır. Toplam satırı iki sınıfın tespit birleşimini kullanır. Alan oranı, şifrelenen benzersiz piksel alanının gerçek kutuların alan toplamına bölümüdür.

| Kenar payı | Sınıf | Ort. kapsama | Örtüşenlerde ort. kapsama | En az %90 kapsanan | Alan oranı |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.0 | face | %55.53 | %82.58 | %23.42 | %86.87 |
| 0.0 | plate | %63.17 | %92.65 | %54.55 | %643.10 |
| 0.0 | toplam | %55.87 | %83.04 | %24.92 | %159.21 |
| 0.1 | face | %63.56 | %93.21 | %57.28 | %127.26 |
| 0.1 | plate | %67.40 | %98.85 | %63.64 | %752.16 |
| 0.1 | toplam | %63.70 | %93.41 | %57.49 | %206.62 |
| 0.2 | face | %65.59 | %95.30 | %62.03 | %169.29 |
| 0.2 | plate | %67.90 | %99.59 | %68.18 | %820.14 |
| 0.2 | toplam | %65.67 | %95.44 | %62.23 | %249.41 |
| 0.3 | face | %66.62 | %95.69 | %64.40 | %211.38 |
| 0.3 | plate | %68.18 | %100.00 | %68.18 | %874.31 |
| 0.3 | toplam | %66.68 | %95.84 | %64.53 | %289.85 |

Önerilen varsayılan kenar payı **%30.00**. Toplamda en iyi %90 kapsama oranının bir yüzde puanı içinde kalan ayarlar arasından en düşük alan maliyeti seçilir. Alan maliyeti eşitse daha küçük kenar payı seçilir.

| Süre | Toplam (ms) | YuNet (ms) | YOLOX (ms) |
| --- | ---: | ---: | ---: |
| Model yükleme (bir kez) | 100.56 | 10.62 | 89.94 |
| Çıkarım (görüntü başına) | 177.39 | 19.78 | 157.61 |
