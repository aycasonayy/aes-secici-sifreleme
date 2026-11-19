# Haar ve YuNet Karşılaştırması

IoU ≥ 0.50, en fazla sayıda bire bir eşleşme; yalnızca yüz etiketleri.
Görüntü: 36; gerçek yüz: 632; OpenCV: 4.14.0.
Ort. IoU yalnızca eşleşmiş çiftler üzerinden hesaplanır.

640/1280 giriş boyutu ve 0,60/0,90 skor eşikleri sonuçlara bakılmadan önce belirlenmiştir.
Varsayılan YuNet ayarı 640×640 ve 0,60'tır; 1280 sonuçları keşif amaçlıdır.
Bu veri setinden en iyi ayarı seçmek bağımsız doğrulama sayılmaz; ayrı doğrulama kümesi yoktur.
Otomatik şifreleme yapılmaz; kullanıcı kontrolü ve manuel düzeltme arayüzü bu aşamada yoktur.
Model kaynağı, sabit commit ve MIT lisansı: [models/README.md](../models/README.md).

| Yöntem | Giriş | Skor eşiği | TP | FP | FN | Precision | Recall | Ort. IoU |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| haar | özgün | — | 24 | 18 | 608 | %57.14 | %3.80 | 0.62519 |
| yunet | 640×640 | 0.6 | 385 | 27 | 247 | %93.45 | %60.92 | 0.69331 |
| yunet | 640×640 | 0.9 | 27 | 0 | 605 | %100.00 | %4.27 | 0.76787 |
| yunet | 1280×1280 | 0.6 | 432 | 28 | 200 | %93.91 | %68.35 | 0.71032 |
| yunet | 1280×1280 | 0.9 | 35 | 0 | 597 | %100.00 | %5.54 | 0.78530 |

## haar — {"scaleFactor": 1.1, "minNeighbors": 5, "minSize": [24, 24]}

| Görüntü | Gerçek yüz | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: |
| image_01.png | 0 | 0 | 1 | 0 |
| image_02.png | 0 | 0 | 0 | 0 |
| image_03.png | 0 | 0 | 0 | 0 |
| image_04.png | 0 | 0 | 0 | 0 |
| image_05.png | 0 | 0 | 1 | 0 |
| image_06.png | 9 | 0 | 2 | 9 |
| image_07.png | 147 | 1 | 0 | 146 |
| image_08.png | 4 | 3 | 0 | 1 |
| image_09.png | 14 | 1 | 1 | 13 |
| image_10.png | 73 | 1 | 1 | 72 |
| image_11.png | 3 | 2 | 0 | 1 |
| image_12.png | 11 | 5 | 0 | 6 |
| image_13.png | 3 | 1 | 0 | 2 |
| image_14.png | 309 | 0 | 2 | 309 |
| image_15.png | 2 | 0 | 0 | 2 |
| image_16.png | 8 | 0 | 1 | 8 |
| image_17.png | 2 | 0 | 1 | 2 |
| image_18.png | 1 | 1 | 1 | 0 |
| image_19.png | 1 | 0 | 0 | 1 |
| image_20.png | 2 | 0 | 1 | 2 |
| image_21.png | 0 | 0 | 0 | 0 |
| image_22.png | 1 | 1 | 0 | 0 |
| image_23.png | 5 | 2 | 3 | 3 |
| image_24.png | 8 | 6 | 0 | 2 |
| image_25.png | 29 | 0 | 1 | 29 |
| image_26.png | 0 | 0 | 0 | 0 |
| image_27.png | 0 | 0 | 0 | 0 |
| image_28.png | 0 | 0 | 0 | 0 |
| image_29.png | 0 | 0 | 0 | 0 |
| image_30.png | 0 | 0 | 0 | 0 |
| image_31.png | 0 | 0 | 0 | 0 |
| image_32.png | 0 | 0 | 0 | 0 |
| image_33.png | 0 | 0 | 1 | 0 |
| image_34.png | 0 | 0 | 1 | 0 |
| image_35.png | 0 | 0 | 0 | 0 |
| image_36.png | 0 | 0 | 0 | 0 |

## yunet — {"input_size": [640, 640], "score_threshold": 0.6, "nms_threshold": 0.3, "top_k": 5000, "backend": "OpenCV", "target": "CPU", "model_sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"}

| Görüntü | Gerçek yüz | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: |
| image_01.png | 0 | 0 | 0 | 0 |
| image_02.png | 0 | 0 | 1 | 0 |
| image_03.png | 0 | 0 | 0 | 0 |
| image_04.png | 0 | 0 | 1 | 0 |
| image_05.png | 0 | 0 | 0 | 0 |
| image_06.png | 9 | 6 | 0 | 3 |
| image_07.png | 147 | 19 | 9 | 128 |
| image_08.png | 4 | 4 | 0 | 0 |
| image_09.png | 14 | 11 | 0 | 3 |
| image_10.png | 73 | 25 | 3 | 48 |
| image_11.png | 3 | 3 | 0 | 0 |
| image_12.png | 11 | 10 | 0 | 1 |
| image_13.png | 3 | 2 | 2 | 1 |
| image_14.png | 309 | 257 | 10 | 52 |
| image_15.png | 2 | 2 | 0 | 0 |
| image_16.png | 8 | 5 | 0 | 3 |
| image_17.png | 2 | 2 | 0 | 0 |
| image_18.png | 1 | 1 | 0 | 0 |
| image_19.png | 1 | 1 | 0 | 0 |
| image_20.png | 2 | 2 | 0 | 0 |
| image_21.png | 0 | 0 | 0 | 0 |
| image_22.png | 1 | 1 | 0 | 0 |
| image_23.png | 5 | 5 | 0 | 0 |
| image_24.png | 8 | 8 | 0 | 0 |
| image_25.png | 29 | 21 | 0 | 8 |
| image_26.png | 0 | 0 | 0 | 0 |
| image_27.png | 0 | 0 | 0 | 0 |
| image_28.png | 0 | 0 | 0 | 0 |
| image_29.png | 0 | 0 | 0 | 0 |
| image_30.png | 0 | 0 | 0 | 0 |
| image_31.png | 0 | 0 | 0 | 0 |
| image_32.png | 0 | 0 | 0 | 0 |
| image_33.png | 0 | 0 | 0 | 0 |
| image_34.png | 0 | 0 | 0 | 0 |
| image_35.png | 0 | 0 | 1 | 0 |
| image_36.png | 0 | 0 | 0 | 0 |

## yunet — {"input_size": [640, 640], "score_threshold": 0.9, "nms_threshold": 0.3, "top_k": 5000, "backend": "OpenCV", "target": "CPU", "model_sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"}

| Görüntü | Gerçek yüz | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: |
| image_01.png | 0 | 0 | 0 | 0 |
| image_02.png | 0 | 0 | 0 | 0 |
| image_03.png | 0 | 0 | 0 | 0 |
| image_04.png | 0 | 0 | 0 | 0 |
| image_05.png | 0 | 0 | 0 | 0 |
| image_06.png | 9 | 3 | 0 | 6 |
| image_07.png | 147 | 0 | 0 | 147 |
| image_08.png | 4 | 4 | 0 | 0 |
| image_09.png | 14 | 0 | 0 | 14 |
| image_10.png | 73 | 0 | 0 | 73 |
| image_11.png | 3 | 1 | 0 | 2 |
| image_12.png | 11 | 3 | 0 | 8 |
| image_13.png | 3 | 0 | 0 | 3 |
| image_14.png | 309 | 0 | 0 | 309 |
| image_15.png | 2 | 1 | 0 | 1 |
| image_16.png | 8 | 0 | 0 | 8 |
| image_17.png | 2 | 2 | 0 | 0 |
| image_18.png | 1 | 1 | 0 | 0 |
| image_19.png | 1 | 1 | 0 | 0 |
| image_20.png | 2 | 0 | 0 | 2 |
| image_21.png | 0 | 0 | 0 | 0 |
| image_22.png | 1 | 1 | 0 | 0 |
| image_23.png | 5 | 3 | 0 | 2 |
| image_24.png | 8 | 7 | 0 | 1 |
| image_25.png | 29 | 0 | 0 | 29 |
| image_26.png | 0 | 0 | 0 | 0 |
| image_27.png | 0 | 0 | 0 | 0 |
| image_28.png | 0 | 0 | 0 | 0 |
| image_29.png | 0 | 0 | 0 | 0 |
| image_30.png | 0 | 0 | 0 | 0 |
| image_31.png | 0 | 0 | 0 | 0 |
| image_32.png | 0 | 0 | 0 | 0 |
| image_33.png | 0 | 0 | 0 | 0 |
| image_34.png | 0 | 0 | 0 | 0 |
| image_35.png | 0 | 0 | 0 | 0 |
| image_36.png | 0 | 0 | 0 | 0 |

## yunet — {"input_size": [1280, 1280], "score_threshold": 0.6, "nms_threshold": 0.3, "top_k": 5000, "backend": "OpenCV", "target": "CPU", "model_sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"}

| Görüntü | Gerçek yüz | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: |
| image_01.png | 0 | 0 | 0 | 0 |
| image_02.png | 0 | 0 | 1 | 0 |
| image_03.png | 0 | 0 | 0 | 0 |
| image_04.png | 0 | 0 | 0 | 0 |
| image_05.png | 0 | 0 | 0 | 0 |
| image_06.png | 9 | 6 | 0 | 3 |
| image_07.png | 147 | 25 | 7 | 122 |
| image_08.png | 4 | 4 | 0 | 0 |
| image_09.png | 14 | 11 | 0 | 3 |
| image_10.png | 73 | 40 | 3 | 33 |
| image_11.png | 3 | 3 | 0 | 0 |
| image_12.png | 11 | 11 | 0 | 0 |
| image_13.png | 3 | 2 | 0 | 1 |
| image_14.png | 309 | 281 | 13 | 28 |
| image_15.png | 2 | 2 | 0 | 0 |
| image_16.png | 8 | 7 | 0 | 1 |
| image_17.png | 2 | 2 | 0 | 0 |
| image_18.png | 1 | 1 | 0 | 0 |
| image_19.png | 1 | 1 | 0 | 0 |
| image_20.png | 2 | 2 | 0 | 0 |
| image_21.png | 0 | 0 | 0 | 0 |
| image_22.png | 1 | 0 | 2 | 1 |
| image_23.png | 5 | 5 | 0 | 0 |
| image_24.png | 8 | 8 | 0 | 0 |
| image_25.png | 29 | 21 | 1 | 8 |
| image_26.png | 0 | 0 | 0 | 0 |
| image_27.png | 0 | 0 | 0 | 0 |
| image_28.png | 0 | 0 | 0 | 0 |
| image_29.png | 0 | 0 | 0 | 0 |
| image_30.png | 0 | 0 | 0 | 0 |
| image_31.png | 0 | 0 | 0 | 0 |
| image_32.png | 0 | 0 | 0 | 0 |
| image_33.png | 0 | 0 | 0 | 0 |
| image_34.png | 0 | 0 | 0 | 0 |
| image_35.png | 0 | 0 | 1 | 0 |
| image_36.png | 0 | 0 | 0 | 0 |

## yunet — {"input_size": [1280, 1280], "score_threshold": 0.9, "nms_threshold": 0.3, "top_k": 5000, "backend": "OpenCV", "target": "CPU", "model_sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"}

| Görüntü | Gerçek yüz | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: |
| image_01.png | 0 | 0 | 0 | 0 |
| image_02.png | 0 | 0 | 0 | 0 |
| image_03.png | 0 | 0 | 0 | 0 |
| image_04.png | 0 | 0 | 0 | 0 |
| image_05.png | 0 | 0 | 0 | 0 |
| image_06.png | 9 | 0 | 0 | 9 |
| image_07.png | 147 | 1 | 0 | 146 |
| image_08.png | 4 | 3 | 0 | 1 |
| image_09.png | 14 | 2 | 0 | 12 |
| image_10.png | 73 | 0 | 0 | 73 |
| image_11.png | 3 | 3 | 0 | 0 |
| image_12.png | 11 | 5 | 0 | 6 |
| image_13.png | 3 | 0 | 0 | 3 |
| image_14.png | 309 | 5 | 0 | 304 |
| image_15.png | 2 | 1 | 0 | 1 |
| image_16.png | 8 | 1 | 0 | 7 |
| image_17.png | 2 | 0 | 0 | 2 |
| image_18.png | 1 | 1 | 0 | 0 |
| image_19.png | 1 | 0 | 0 | 1 |
| image_20.png | 2 | 1 | 0 | 1 |
| image_21.png | 0 | 0 | 0 | 0 |
| image_22.png | 1 | 0 | 0 | 1 |
| image_23.png | 5 | 3 | 0 | 2 |
| image_24.png | 8 | 6 | 0 | 2 |
| image_25.png | 29 | 3 | 0 | 26 |
| image_26.png | 0 | 0 | 0 | 0 |
| image_27.png | 0 | 0 | 0 | 0 |
| image_28.png | 0 | 0 | 0 | 0 |
| image_29.png | 0 | 0 | 0 | 0 |
| image_30.png | 0 | 0 | 0 | 0 |
| image_31.png | 0 | 0 | 0 | 0 |
| image_32.png | 0 | 0 | 0 | 0 |
| image_33.png | 0 | 0 | 0 | 0 |
| image_34.png | 0 | 0 | 0 | 0 |
| image_35.png | 0 | 0 | 0 | 0 |
| image_36.png | 0 | 0 | 0 | 0 |
