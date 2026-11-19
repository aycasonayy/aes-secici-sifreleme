# Otomatik Plaka Tespiti Sonuçları

Model: `yolox_plates_s.onnx`; OpenCV: 4.14.0.
Giriş: [640, 640]; skor eşiği: 0.3; NMS eşiği: 0.45; IoU eşleştirme eşiği: 0.5.
SHA-256: `f9302f8c9a951861cf5e1266951d3962ce299b6636e73fa32032ffe38fe90ee7`.

Yalnızca license-plate etiketleri sayılır; yüz etiketleri hariçtir. Eşleştirme bire birdir.
Negatif görüntülerdeki tespitler FP sayılır. Ortalama IoU yalnızca eşleşen çiftler içindir.
Varsayılan eşikler değerlendirme öncesinde sabitlenmiştir; bu betik etiketlerle ayar taraması yapmaz.
36 görüntü ve 22 plaka küçük bir örneklemdir; sonuçlar genellenebilir doğruluk garantisi değildir.
Modelin eğitim verisiyle bu örneklemin kesişmediği doğrulanamamıştır.
Tespitler otomatik şifrelenmez; kullanıcı kontrolü ve manuel düzeltme gerekir.
Kaynak, lisans ve yöntem: [model belgesi](../models/plate/README.md).

| Görüntü | Gerçek plaka | Tespit | TP | FP | FN | Precision | Recall | Ort. IoU |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 36 | 22 | 17 | 15 | 2 | 7 | %88.24 | %68.18 | 0.83615 |

| Görüntü | Gerçek plaka | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: |
| image_01.png | 1 | 1 | 0 | 0 |
| image_02.png | 1 | 1 | 0 | 0 |
| image_03.png | 2 | 1 | 0 | 1 |
| image_04.png | 3 | 1 | 0 | 2 |
| image_05.png | 1 | 1 | 0 | 0 |
| image_06.png | 0 | 0 | 0 | 0 |
| image_07.png | 0 | 0 | 0 | 0 |
| image_08.png | 0 | 0 | 0 | 0 |
| image_09.png | 0 | 0 | 0 | 0 |
| image_10.png | 0 | 0 | 0 | 0 |
| image_11.png | 0 | 0 | 0 | 0 |
| image_12.png | 0 | 0 | 0 | 0 |
| image_13.png | 0 | 0 | 0 | 0 |
| image_14.png | 0 | 0 | 0 | 0 |
| image_15.png | 0 | 0 | 0 | 0 |
| image_16.png | 0 | 0 | 0 | 0 |
| image_17.png | 0 | 0 | 0 | 0 |
| image_18.png | 0 | 0 | 1 | 0 |
| image_19.png | 0 | 0 | 0 | 0 |
| image_20.png | 0 | 0 | 0 | 0 |
| image_21.png | 1 | 1 | 0 | 0 |
| image_22.png | 0 | 0 | 0 | 0 |
| image_23.png | 0 | 0 | 1 | 0 |
| image_24.png | 0 | 0 | 0 | 0 |
| image_25.png | 0 | 0 | 0 | 0 |
| image_26.png | 1 | 1 | 0 | 0 |
| image_27.png | 1 | 1 | 0 | 0 |
| image_28.png | 1 | 1 | 0 | 0 |
| image_29.png | 1 | 1 | 0 | 0 |
| image_30.png | 1 | 1 | 0 | 0 |
| image_31.png | 1 | 0 | 0 | 1 |
| image_32.png | 1 | 0 | 0 | 1 |
| image_33.png | 1 | 1 | 0 | 0 |
| image_34.png | 2 | 1 | 0 | 1 |
| image_35.png | 2 | 1 | 0 | 1 |
| image_36.png | 1 | 1 | 0 | 0 |
