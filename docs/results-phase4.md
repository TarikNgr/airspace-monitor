# Aşama 4 sonuçları: anormallik tespiti

Bu belgedeki her sayı aşağıdaki betiklerden yeniden üretilebilir:

```powershell
python notebooks/evaluate_rules.py
python notebooks/evaluate_signal_loss.py
```

## 1. Yöntem

- **Veri:** 1 saatlik gerçek OpenSky kaydı (`20261222T181800Z`). Bu kayıtta gerçek bir acil durum yok, o yüzden
  değerlendirme **sentetik enjeksiyona** dayanıyor (`anomaly/inject.py`).
- **Öğrenme ve test ayrı:** kapsama haritası kaydın ilk 30 dakikasından öğreniliyor. Bütün ölçümler ikinci 30
  dakikada (259 uçak) yapılıyor. Aynı veriyle öğrenip test etmek, haritaya giren her kopmayı "bilinen" yapardı.
- **Enjeksiyon:** her kural için rastgele seçilen 50 uçağa, uçak başına bir anormallik ekleniyor. Uçaklar
  gerçek trafiğin içinde kalıyor:
  - acil squawk: 7700, seçilen andan kaydın sonuna kadar
  - dalış: düz seyirdeki (≥ 7000 m, dikey hız ±2 m/s) bir uçakta 2 dakika boyunca 30 m/s
  - sessizlik: kuralın kapsamındaki (≥ 3000 m, kutu kenarından ≥ 50 km) bir uçakta 3 dakika, **kör kareler
    dahil**
  - tur: kayıt bitene kadar görünen bir uçakta 3°/s'lik dönüş, yön ve konum birlikte
- **Eşleşme:** aynı uçak, aynı tür, ±300 sn (`anomaly/metrics.py`). Her enjeksiyon en fazla bir alarmla eşleşir.
  **Yalnızca yüksek öncelikli olaylar alarm sayılır.** Kör karede kalan bir sessizlik düşük öncelik alır ve
  kaçırılmış sayılır.
- **Yanlış alarm / saat:** enjeksiyon yapılmamış gerçek trafikte kuralın verdiği alarm sayısı. Precision
  enjeksiyon sayısına bağlı (aşağıya bakın), bu sayı ise yalnızca kurala ait.

## 2. Sonuç tablosu

Tohum 42; parantez içindeki aralıklar tohum 1-5 ile yapılan tekrarlardan.

| Kural | Recall | Gerçek trafikte yanlış alarm / saat | Precision | NFR-5 (P ≥ 0.70, R ≥ 0.90) |
|---|---|---|---|---|
| Acil squawk | 1.00 | 0 | 1.00 | ✅ |
| Ani irtifa kaybı (≥ 1500 m / 60 sn, dikey hız ≤ −15 m/s) | 1.00 | 0 | 1.00 | ✅ |
| Tur atma (5 dk'da ≥ 360°) | 1.00 (0.96-1.00) | 0 | 0.94 (0.91-0.98) | ✅ |
| Sinyal kaybı (≥ 120 sn, kapsama haritasıyla) | 0.82 (0.66-0.92) | **52** | 0.64 (0.60-0.69) | ❌ |

**Precision deneyin bir özelliği, kuralın değil.** Sinyal kaybında 50 enjeksiyonun 41'i bulunup gerçek trafik
23 yanlış alarm verince precision 41 / 64 = 0.64 oluyor. 10 enjeksiyonla aynı kural 0.28 çıkardı. Bu yüzden
kuralları karşılaştırırken "yanlış alarm / saat" sütununa bakılmalı.

## 3. Yanlış alarm ve kaçırma analizi

Kurallar yazılırken ve değerlendirilirken bulunan her yanlış alarm türü:

| Bulgu | Sebep | Ne yapıldı | Sonuç |
|---|---|---|---|
| İrtifa kuralının ilk sürümü gerçek trafikte 37 alarm verdi | Barometrik irtifada tek raporluk sıçramalar (2453 → 571 → 2164 m), dikey hız bu sırada normaldi (−6.5 m/s) | İkinci bağımsız sinyal: uçağın bildirdiği dikey hız da ≤ −15 m/s olmalı | 37 → 0 |
| Enjekte edilen dalışların %50'si 2-3 alarm verdi | OpenSky raporları 2-24 sn arayla geliyor. 60 sn'lik penceredeki en eski rapor ileri atlayınca kayıp bir rapor için eşiğin altına düşüyor ve dalış "bitip yeniden başlıyordu" | **Histerezis:** dalış başladıktan sonra, dikey hız onayladığı sürece devam ediyor | 35 yanlış alarm → 0 |
| Aynı sorun tur kuralında | 30 sn'den uzun bir boşluğun dönüşü sayılmıyor, pencere bir an için 360°'nin altına iniyor | Histerezis: tur, pencerede 180°'nin altına inene kadar bitmiyor | 5 → 3 |
| Turda kalan 1-5 yanlış alarm | Uçak kapsama boşluğunda **5-8 dakika görünmez oluyor**, geri geldiğinde hâlâ tur atıyor. Pencere boşalınca tur biter, yeniden başlayınca ikinci alarm çıkar | Bırakıldı: uzun bir temas kaybından sonra yeniden alarm vermek savunulabilir | ölçülmüş sınır |
| Sinyal kaybı: saatte 52 alarm | Hepsi kapsama boşlukları. OpenSky'ın gönüllü alıcıları Kuzey Anadolu'da (40°K bandı) az. Seyir irtifasındaki uçaklar orada her saat kayboluyor | Kapsama haritası (0.5°'lik kareler) alarmları yarıya indirdi; kör karelerdeki sessizlik düşük öncelikle kaydediliyor | ölçülmüş sınır |
| Sinyal kaybı: kaçırılan 4-17 sessizlik | Hepsi kör karelerde (tohum 42'de 9 kaçırmanın 9'u) | Bilerek: kör bölgede bir transponder kapatmayı görmemek haritanın bedeli | ölçülmüş sınır |

Değerlendirmenin kendi hataları da (kuralın değil) bulundu ve düzeltildi:
- Seçilen uçak dalış sırasında kutudan çıkınca dalış kaçırılmış görünüyordu. Artık uçak dalış boyunca görünür
  kalmalı.
- Sessizlik test yarısının ilk raporunda başlayınca ortada "son temas" kalmıyordu. Artık önceki rapor da kuralın
  kapsamında olmalı.

## 4. Kapsama haritası: kare boyutu

Harita ilk 30 dakikadan, alarmlar ikinci 30 dakikadan. Haritasız kural ikinci yarıda 49 alarm veriyor.

| Kare | Kalan alarm | Kör karelerdeki yüksek irtifa raporları (kaçırma riski) |
|---|---|---|
| 0.1° (11 km) | 39 | %2 |
| 0.25° (28 km) | 35 | %6 |
| **0.5° (55 km)** | **26** | **%15** |
| 1° (111 km) | 17 | %34 |
| 2° (222 km) | 3 | %71 |
| 3° (333 km) | 0 | %95 |

Küçük kare yanlış alarmları susturamıyor (precision düşer), büyük kare gerçek olayları da susturuyor (recall
düşer). İkisini birden sağlayan bir boyut yok. 0.5° alarmları yarıya indirip hava sahasının %85'ini görünür
tutuyor.

## 5. Sınırlar ve sonraki adım

- **Sinyal kaybı NFR-5'i sağlamıyor.** Sebep kural değil, veri: 30 dakikalık kayıttan öğrenilen harita az veriye
  dayanıyor ve "bir kez sessizlik = kör" kuralı kaba. Daha fazla kayıtla her karede geçen uçak sayısına göre bir
  sessizlik **oranı** hesaplanabilir.
- **Enjeksiyonlar idealize.** Dalış tam 30 m/s, tur tam 3°/s. Gerçek bir acil alçalma ya da bekleme paterni daha
  gürültülü olur. Recall bu yüzden bir üst sınır olarak okunmalı.
- **Tek bir saat.** Gece/gündüz ve hafta içi/sonu trafiği farklı. Bütün sayılar bu bir saatlik kayda ait.
- Sırada: aynı enjeksiyonlarla Isolation Forest (ML) ve kurallarla karşılaştırma.
