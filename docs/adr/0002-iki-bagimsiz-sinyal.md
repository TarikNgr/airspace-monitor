# ADR 0002: Ani irtifa kaybı için iki bağımsız sinyal

- **Tarih:** 2026-12-26 (karar Aşama 4'te, 2026-12-24'te alındı)
- **Durum:** Kabul edildi

## Bağlam

Ani irtifa kaybı kuralı, kabin basıncı kaybı gibi durumlarda yapılan **acil alçalmayı** yakalamak için var.
Acil alçalma dakikada yaklaşık 6000 ft, yani **30 m/s**. Normal trafik bundan çok daha yavaş alçalıyor:
1 saatlik kayıtta dikey hızı olan 48 574 rapor var, %99'u 12.7 m/s'den yavaş alçalıyor, en hızlısı 25.7 m/s.
Hiçbir rapor 30 m/s'ye ulaşmıyor.

Kuralın ilk sürümü tek bir sinyale bakıyordu: barometrik irtifa 60 saniye içinde 1500 m düştü mü? Gerçek
trafikte bu kural 1 saatte **37 yanlış alarm** verdi. Sebebi veri hatalarıydı. OpenSky'ın barometrik
irtifasında tek raporluk sıçramalar var, örneğin 2453 m → 571 m → 2164 m. Bu sırada uçağın bildirdiği dikey
hız normaldi (−6.5 m/s). Uçak gerçekte alçalmıyordu, sadece tek bir irtifa değeri bozuktu. Bazı uçaklarda bu
sıçrama tekrar ediyor: inen bir uçağın irtifası 1 196 m ile 10 363 m arasında gidip geliyor.

Yanlış alarm burada ucuz değil. Ekranda sürekli yanlış "UYARI" gören bir operatör alarma güvenmeyi bırakır
(alarm yorgunluğu). Gereksinim NFR-5 bu yüzden recall ≥ 0.90'ın yanında precision ≥ 0.70 da istiyor.

## Karar

Alarm ancak **iki ayrı sinyal birlikte** alçalma gösterirse verilir:

1. **İrtifa:** barometrik irtifa son 60 saniyede en az 1500 m düşmüş. Bu, bir dakika boyunca ortalama en az
   25 m/s demek.
2. **Dikey hız:** uçağın kendi bildirdiği dikey hız −15 m/s ya da daha hızlı.

İki sinyal farklı yollardan geliyor. İrtifa her raporda tek bir ölçüm. Dikey hız ise uçakta zaman içinde
hesaplanan ayrı bir değer. Bu yüzden tek bir bozuk irtifa raporu dikey hıza yansımıyor. Bir sinyalin tek
başına bozulması alarm vermeye yetmiyor, gerçek bir dalışta ise ikisi birlikte değişiyor.

Eşiklerin gerekçesi:

- 1500 m / 60 sn = ortalama ≥ 25 m/s. Normal trafiğin en hızlı raporu 25.7 m/s, ve bu tek bir anlık değer.
  Bir dakika boyunca bu hızı tutmak normal trafikte görülmüyor.
- −15 m/s, normal trafiğin %99'unun (12.7 m/s) üstünde, ama acil alçalmanın (30 m/s) yarısında. Asıl ayırt
  edici sinyal irtifa. Dikey hız sadece onaylıyor, bu yüzden eşiği bilerek gevşek tutuldu.
- Eksik veri bilinmiyor demek, değişiklik değil. Dikey hızı ya da irtifası boş olan rapor hesaba katılmıyor.

**Ek karar: histerezis.** OpenSky raporları 2-24 saniye arayla düzensiz geliyor. 60 saniyelik pencerenin
eşiği bir an için altına düşünce tek bir dalış 2-3 ayrı alarm veriyordu. Bu yüzden dalış başlamak için iki
şartı da istiyor, ama devam etmesi için dikey hızın −15 m/s'nin altında kalması yetiyor. Dalış başına tek
alarm çıkıyor.

## Alternatifler

**1. Sadece irtifa kaybı: reddedildi.** İlk sürüm buydu. Gerçek trafikte 1 saatte 37 yanlış alarm verdi,
hepsi barometrik sıçramalardan.

**2. Sadece dikey hız: reddedildi.** Tek bir anlık değere bakıyor. Kayıtta −15 m/s'yi geçen 197 rapor var,
31 farklı uçaktan. Eşiği 25 m/s'ye çıkarmak bunları azaltır, ama o zaman da tek bir bozuk rapor alarm için
yeter. İki sinyalin birbirini kontrol etmesinin sebebi tam olarak bu.

**3. İrtifayı yumuşatmak (ör. son 3 raporun medyanı): denenmedi.** Tek raporluk sıçramaları temizlerdi. Ama
tespiti birkaç rapor geciktirir, ve gidip gelen sıçramalarda (1 196 ↔ 10 363 m) medyanın kendisi de bozulur.
Elimizde zaten bağımsız ikinci bir sinyal olduğu için ona güvenildi.

**4. Isolation Forest (makine öğrenmesi): ölçüldü, kuraldan kötü.** Aynı yanlış alarm yükünde enjekte edilen
dalışlarda recall 0.18-0.30 (kural: 1.00). Model barometrik sıçramaları "normal" olarak öğreniyor, çünkü
eğitim verisinin içindeler. Bir de modelde "ve" mantığı yok: tek bir özellikteki aşırı değer, bir raporu
anormal saymaya yetiyor. Ayrıntılar `docs/results-phase4.md` §5'te.

## Sonuçlar

- **İyi:** Gerçek trafikte yanlış alarm 1 saatte **37'den 0'a** indi. Enjekte edilen 30 m/s dalışlarda
  recall 1.00, precision 1.00 (6 seed'de 0.98-1.00).
- **İyi:** Operatöre açıklanabilir. Alarm "60 saniyede 1500 m kaybetti" diyor, model skoru değil.
- **İyi:** Histerezisle her dalış tek alarm veriyor.
- **Bedel:** Dikey hızı göndermeyen bir uçağın gerçek dalışı yakalanmaz. Eksik veri alarm üretmiyor.
- **Bedel:** Daha yavaş ama tehlikeli alçalmalar (ör. 15-20 m/s) yakalanmaz. Kural acil alçalma için
  tasarlandı.
- **Bedel:** İki sinyal aynı arızalı sensörden geliyorsa (ör. bozuk bir statik basınç sistemi), ikisi
  birlikte yanılabilir. Bu durumda ancak üçüncü bir kaynak (GPS irtifası, radar) yardımcı olur.
- **Sınır:** Değerlendirmedeki dalışlar idealize: tam 30 m/s, tam 2 dakika. Gerçek bir acil alçalma daha
  düzensiz olur.
