# Aşama 3 sonuçları: iz takibi

Bu belgedeki her sayı aşağıdaki iki betikten yeniden üretilebilir:

```powershell
python notebooks/evaluate_cv_kalman.py
python notebooks/evaluate_tracker_on_recording.py data/sessions/20261222T181800Z
```

## 1. Kalman filtresi, sentetik veri

Gerçek yolu bilinen sahte uçuşlar (`sim/trajectory.py`): 200 m/s, 10 sn'de bir ölçüm, ölçüm gürültüsü
σ = 50 m (her eksende), sabit tohum. Ölçüt, tahmin edilen konum ile gerçek konum arasındaki RMSE.

| `accel_std_mps2` (Q ayarı) | Düz uçuş RMSE | Dönüşlü uçuş RMSE |
|---|---|---|
| ham ölçüm | 69 m | 65 m |
| 0.05 | **39 m** | 1 364 m |
| 0.1 | 44 m | 743 m |
| 0.3 | 53 m | 252 m |
| 1.0 | 62 m | 76 m |
| 3.0 | 67 m | **62 m** |
| 10.0 | 69 m | 64 m |

- **Düz uçuşta hedef sağlandı:** RMSE 69 m'den 39 m'ye indi, %43 iyileşme (NFR-4: en az %30). Bu koşul bir
  testle (`test_filter_beats_raw_reports_by_30_percent_on_a_straight_flight`) sürekli kontrol ediliyor.
- **Dönüşte sabit hız modeli çöküyor.** 3°/s dönüşteki merkezcil ivme yaklaşık 10.5 m/s². Q küçükken filtre
  bunu gürültü sanıyor ve düz gitmeye devam ediyor, gerçek yolun 2 km dışına taşıyor.
- **İki durumu birden iyi yapan tek bir Q yok.** Bu, birden çok hareket modelini birlikte çalıştıran IMM'in
  (sabit hız + sabit dönüş) gerekçesi. Aşama 3'ün "ileri" maddesi olarak bırakıldı.

![Dönüşlü uçuşta gerçek yol, ham ölçümler ve iki Q ayarıyla Kalman çıktısı](img/cv_kalman_turn.png)

![Düz ve dönüşlü uçuş için konum RMSE'sinin Q ayarına göre değişimi](img/cv_kalman_q_sweep.png)

## 2. Takipçi, gerçek OpenSky kaydı

1 saatlik kayıt (`20261222T181800Z`, 341 anlık görüntü). Takipçi her anlık görüntüde tahmin, Mahalanobis
kapısı (9.21), açgözlü en yakın komşu, güncelleme, iz başlatma ve silme adımlarını çalıştırıyor. Uçakların
kimliğini (`icao24`) **görmüyor**; kimlik yalnızca sonradan puanlamak için kullanılıyor.

| | Konum zamanı düzeltilmeden | Dead reckoning ile |
|---|---|---|
| Uçak (icao24) | 326 | 328 |
| Onaylanmış iz (≥ 3 ölçüm) | 863 | 526 |
| Uçak başına iz (ideal 1) | 2.94 | **1.67** |
| İki uçağı karıştıran iz | 75 | **23** |
| İz saflığı | %99.2 | %99.1 |

- **Dead reckoning izlerin kopmasını yarıya indirdi.** OpenSky her uçağın konumunu farklı bir zamanda ölçüyor
  (0-15 sn önce). Takipçi ise bütün izleri tek bir ana ilerletiyor. Her konumu uçağın kendi hız ve yönüyle
  yaşı kadar ileri itmek, uçak başına iz sayısını 2.94'ten 1.67'ye, karışan izleri 75'ten 23'e indirdi.
- **İzler neredeyse hiç uçak karıştırmıyor** (%99 saflık). Hata, izin başka uçağa atlaması değil, kopması.
- **Ayarlar:** ölçüm gürültüsü 150 m, ivme 3 m/s². Dead reckoning konuma hız ve yön hatası da eklediği için
  50 m'den iyi sonuç verdi; gerçek uçaklar havaalanı yakınında dönüp tırmandığı için ivme 1 yerine 3.

## Açık noktalar

- **Kalan kopmalar (uçak başına 1.67 iz).** Muhtemel sebepler: uçağın kapsama alanından 60 sn'den uzun süre
  çıkıp geri girmesi, konumu 15 sn'den eski olduğu için bazı turlarda ölçümün elenmesi ve havaalanı
  yakınındaki manevralar. Bir sonraki adım, kopmaları sebeplerine göre saymak.
- **GNN.** Açgözlü en yakın komşu bir izi gereksiz yere eşleşmesiz bırakabiliyor (testi var:
  `test_greedy_choice_can_leave_a_track_unmatched`). Macar algoritmasıyla küresel eşleştirme sonraki iyileştirme.
- **IMM.** Dönüşte sabit hız modelinin sınırı yukarıdaki grafikte görülüyor.
