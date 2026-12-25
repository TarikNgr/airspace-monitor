# ADR 0003: Kapsama boşluklarında sinyal kaybı alarmını susturmak yerine önceliğini düşürmek

- **Tarih:** 2026-12-26 (karar Aşama 4'te, 2026-12-24'te alındı)
- **Durum:** Kabul edildi

## Bağlam

Sinyal kaybı kuralı, havadaki bir uçağın transponderinin susmasını yakalamak için var: en az 3000 m'de,
kutunun kenarından en az 50 km içeride, en az 120 saniye rapor gelmemesi. Transponderin kapatılması güvenlik
açısından en önemli olaylardan biri.

Sorun şu: OpenSky gönüllülerin kurduğu alıcılardan besleniyor, ve bazı bölgelerde alıcı az. Kuzey Anadolu
(40° K bandı) bunlardan biri. Seyir irtifasındaki uçaklar orada her saat birkaç dakikalığına kayboluyor.
Kural bu sessizliklerin hepsini alarm sayıyor. 1 saatlik kaydın ikinci yarısında haritasız kural **49 alarm**
verdi, ve bunların neredeyse hepsi uçağın değil alıcıların eksikliğinden kaynaklanıyordu.

Burada iki hata birbirine karşı duruyor:

- **Yanlış alarm:** Saatte onlarca yanlış "sinyal kaybı" gören bir operatör, bu alarma bakmayı bırakır.
- **Kaçırma:** Bir uçak transponderini tam da kör bir bölgede kapatırsa ve o alarm susturulmuşsa, olay hiç
  görülmez. Savunma açısından bu daha kötü bir hata.

## Karar

1. **Kapsama haritası:** Hava sahası 0.5°'lik karelere (yaklaşık 55 km) bölünür. Kayıtta havadaki uçakların
   sustuğu kareler **kör kare** olarak öğrenilir (`anomaly/coverage.py`).
2. **Susturma yok, öncelik düşürme var:** Kör karede başlayan bir sessizlik silinmez, `priority="low"` ile
   kaydedilir. Haritada **BİLGİ** seviyesinde (turkuaz, daire) ve "kapsama boşluğunda" notuyla görünür.
   Normal karedeki sessizlik **DİKKAT** seviyesinde kalır.
3. **Harita ayrı veriden öğrenilir:** Kör kareler kaydın ilk 30 dakikasından öğrenilir, alarmlar ikinci 30
   dakikada test edilir. Aynı veriden öğrenmek, test edilen sessizlikleri haritaya önceden yazmak olurdu
   (sızıntı).

Kare boyutu ölçülerek seçildi. Harita ilk yarıdan öğrenildi, alarmlar ikinci yarıda sayıldı:

| Kare | Kalan yüksek öncelikli alarm | Kör karelerdeki yüksek irtifa raporları (kaçırma riski) |
|---|---|---|
| 0.1° (11 km) | 39 | %2 |
| 0.25° (28 km) | 35 | %6 |
| **0.5° (55 km)** | **26** | **%15** |
| 1° (111 km) | 17 | %34 |
| 2° (222 km) | 3 | %71 |

0.5°, operatöre giden alarmları yarıya indirip (49 → 26) hava sahasının %85'ini görünür tutuyor.

## Alternatifler

**1. Harita yok, her sessizlik alarm: reddedildi.** 30 dakikada 49 alarm. Hemen hepsi alıcı eksikliği.
Operatör kuralı kısa sürede görmezden gelir.

**2. Kör karelerdeki alarmları tamamen silmek: reddedildi.** Yanlış alarm aynı oranda azalırdı. Ama kör
bölgede transponder kapatan bir uçak **hiçbir iz bırakmazdı**. Düşük öncelik aynı ekran sakinliğini
sağlıyor, olayı da kayıtta tutuyor. Operatör vakti olduğunda bakabilir, olaydan sonra da geriye dönüp
incelenebilir.

**3. Büyük kare (2°): reddedildi.** Alarmları 3'e indiriyor, ama yüksek irtifa trafiğinin %71'ini kör sayıyor.
Neredeyse kuralı kapatmakla aynı şey.

**4. Oran tabanlı harita (her karede "sessizlik / trafik" oranı): ertelendi.** Bir kareyi tek bir sessizlik
yüzünden değil, oradaki trafiğe göre sık susuyorsa kör saymak daha adil olur. Ama güvenilir bir oran için
saatlerce kayıt gerekiyor. Her saat yaklaşık 1100 OpenSky kredisi demek, günlük sınır da 4000. Açık madde.

## Sonuçlar

- **İyi:** Operatöre giden sinyal kaybı alarmı yarıya indi (49 → 26).
- **İyi:** Hiçbir sessizlik kaybolmuyor. Kör karedeki olay da kayıtta ve haritada, sadece daha sakin bir
  seviyede.
- **Bedel:** Kural hâlâ NFR-5'i sağlamıyor. Enjeksiyonlu değerlendirmede recall 0.84 (6 seed'de 0.72-0.84),
  precision 0.69 (0.60-0.69), gerçek trafikte saatte 52 yanlış alarm. Değerlendirme sadece yüksek öncelikli
  alarmları "tespit" sayıyor, ve kaçırılan sessizliklerin **hepsi** kör karelerde. Bu, haritanın bilerek
  ödenen bedeli.
- **Bedel:** Harita tek bir saatten öğrenildi. Alıcılar açılıp kapandıkça kör kareler değişir. Harita
  güncellenmezse eski boşluklar susturulmaya, yeni boşluklar yanlış alarm vermeye devam eder.
- **Sınır:** Replay'de kapsama haritası kullanılmıyor (bütün sessizlikler DİKKAT seviyesinde). Demo kaydı
  sentetik ve ondan ayrı öğrenilecek bir kayıt yok. Aynı kayıttan öğrenmek sızıntı olurdu.
