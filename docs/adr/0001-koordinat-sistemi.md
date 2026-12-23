# ADR 0001: Takip için koordinat sistemi

- **Tarih:** 2026-12-23
- **Durum:** Kabul edildi

## Bağlam

Kalman filtresi uçağın yerini fizikle tahmin eder: yeni konum = eski konum + hız × süre. Hız m/s cinsinden
olduğu için konumun da metre cinsinden olması gerekir. OpenSky ise konumu enlem/boylam (WGS84, derece)
olarak verir ve bir derecenin kaç metre olduğu Dünya'nın şeklinden dolayı yere göre değişir: 1 derece boylam
ekvatorda 111 km, Ankara'da 85 km, kutupta 0 km. Bu yüzden takipten önce konumu metreye çevirmemiz gerekiyor.

## Karar

- **Yatay konum:** `geo.enu.to_enu()` ile tam WGS84 → ECEF → ENU dönüşümü. Kalman filtresi doğu ve kuzey
  koordinatlarında, metre cinsinden çalışacak. Başlangıç noktası Türkiye'nin ortası (39° K, 35.5° D).
- **Dikey konum:** ENU'nun "yukarı" değeri kullanılmayacak. Onun yerine OpenSky'ın verdiği barometrik irtifa
  (`baro_altitude_m`) doğrudan kullanılacak. Yatay ve dikey takip ayrı yapılacak.

## Alternatifler

**1. Düz Dünya yaklaşımı (`to_enu_flat`): reddedildi.** Dünya'yı küre, haritayı düz kabul eder. Başlangıç
noktasının yakınında iyi çalışıyor ama uzaklaştıkça yatay hata hızla büyüyor: Ankara'da 4 km, Edirne'de
**47 km**. Kalman filtresi 47 km yanlış yerde görünen bir uçağı takip edemez.

**2. Dikey için ENU "yukarı" değeri: reddedildi.** Dünya eğri olduğu için ENU'nun düz "kağıdı" uzaklaştıkça
yerden ayrılıyor. 10 km'de uçan bir uçak Ankara'da 5 084 m, Edirne'de −42 081 m yüksekte görünüyor. Doğudan
batıya düz uçan bir uçak önce yükseliyor sonra dalıyormuş gibi görünür. Kalman bunu sahte bir dikey hız
olarak algılar, Aşama 4'teki "ani irtifa kaybı" kuralı da yanlış alarm verirdi.

Ölçüm: başlangıç noktası Türkiye'nin ortası (39° K, 35.5° D), uçaklar 10 km irtifada.

| Uçak nerede | Merkezden uzaklık | Düz formülün yatay hatası | ENU "yukarı" (gerçek irtifa 10 000 m) |
|---|---|---|---|
| Kırşehir civarı | 116 km | 866 m | 8 940 m |
| Ankara | 251 km | 4 km | 5 084 m |
| İstanbul | 600 km | 25 km | −18 185 m |
| Edirne | 814 km | 47 km | −42 081 m |
| Hakkari | 737 km | 36 km | −32 657 m |

## Sonuçlar

- **İyi:** Yatay konum bütün Türkiye'de doğru. Formül standart (WGS84) ve testlerle bilinen noktalarda
  doğrulandı.
- **İyi:** Dikeyde sahte hız yok. Barometrik irtifa uçağın kendi ölçtüğü değer ve hava trafik kontrolünün
  kullandığı irtifa ile aynı.
- **Bedel:** Tam formül düz formülden biraz daha pahalı (her nokta için birkaç trigonometrik işlem). Saniyede
  ~150 uçak için bu önemsiz.
- **Bedel:** Yatay ve dikey ayrı takip edildiği için ileride 3 boyutlu bir model istenirse bu karar yeniden
  değerlendirilmeli.
