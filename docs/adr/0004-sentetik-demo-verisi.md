# ADR 0004: Repoda ve Docker'da gerçek kayıt yerine sentetik demo verisi

- **Tarih:** 2026-12-26
- **Durum:** Kabul edildi

## Bağlam

Aşama 5'in kabul kriteri: hiç bilmeyen biri README'yi okuyup projeyi **5 dakikada** çalıştırabilmeli. Repoyu
yeni klonlayan birinin elinde ne kayıt olur ne de OpenSky hesabı. `docker compose up` dediğinde haritada bir
şey görmesi için repoda bir kayıt bulunması gerekiyor.

İlk fikir, gerçek 1 saatlik kaydın 15 dakikasını (yaklaşık 400 KB) repoya koymaktı. Önce OpenSky'ın kullanım
şartları okundu. Şartlar sayfası otomatik isteklere 403 döndürdüğü için tarayıcıda elle okundu. Üç madde
doğrudan bu kararı ilgilendiriyor:

- **3(iii):** "You will not distribute, disclose, transfer or otherwise make available the data set(s) to any
  person other than those employed by your institute…" Public bir repoya konan kayıt bunu çiğner.
- **3(i):** Her yayında uçak kimlikleri (aircraft identifiers) anonimleştirilmeli.
- **4(i):** Veriyi kullanan her yayın, web sayfaları dahil, OpenSky makalesine (Schäfer vd., IPSN 2014) atıf
  yapmalı ve yayının linki OpenSky'a gönderilmeli.

Not: icao24 kimliği zaten her uçağın açık radyo yayınında var. Ama elimizdeki veri ADS-B yayınının kendisi
değil, sözleşmeyle alınmış OpenSky veri seti. Risk düşük görünse de sözleşmeye uyulur.

## Karar

1. **Repoda ve Docker image'inde gerçek OpenSky verisi yok.** Bunun yerine `sim/demo.py` sentetik bir kayıt
   üretiyor:
   - Türkiye üzerinde 15 dakika, 40 uçak.
   - 36 uçak normal trafik (seviyede, tırmanan, alçalan).
   - 4 uçağa Aşama 4'ün enjeksiyonları uygulanmış: 7700, dalış, tur, sessizlik.
   - Sabit seed (2026) ve sabit başlangıç saati.
   - Kaydedicinin şemasıyla aynı Parquet parçaları: `data/sample/demo/`, 3 dosya, 110 KB.
2. **Kimlikler gerçek bir uçağa ait olamaz.** `sim001`, `sim002`… Gerçek bir icao24 altı onaltılık basamaktan
   oluşur, `s` onaltılık bir basamak değil. Bunu bir test kontrol ediyor.
3. **Repodaki dosyalar ile üreteç aynı kalmak zorunda.** Bir test, repodaki Parquet dosyalarını
   `demo_session()` çıktısıyla karşılaştırıyor. Üreteç değişip dosyalar yeniden üretilmezse CI kırılır.
4. **Docker sadece demo içindir.** İmajda kimlik bilgisi yok. Canlı mod Python ile çalışır, çünkü OpenSky
   hesabı gerekiyor. `.dockerignore` gerçek kayıtları (`data/*`) derleme bağlamına hiç almıyor.
5. **Dokümanlardaki gerçek kimlikler anonimleştirildi.** Aşama 4 sonuçlarındaki iki icao24 "uçak A / uçak B"
   oldu. Haritada veri kaynağı satırı moda göre değişiyor: demoda "sentetik demo (gerçek uçak değil)",
   gerçek kayıtta OpenSky'a atıf.

## Alternatifler

**1. Gerçek kaydın 15 dakikasını repoya koymak: reddedildi.** Şartlar 3(iii) ile doğrudan çelişiyor.

**2. Gerçek kaydı anonimleştirip koymak: reddedildi.** 3(i) yayınlarda anonimleştirme istiyor, ama 3(iii) veri
setinin kendisini paylaşmayı yasaklıyor. Kimlikleri değiştirmek veriyi OpenSky'ın veri seti olmaktan
çıkarmıyor.

**3. Repoda veri olmasın, kullanıcı kendi OpenSky hesabıyla kaydetsin: reddedildi.** Şartlara uyuyor, ama
hesap açmak, kimlik bilgisi almak ve kayıt yapmak 5 dakikada bitmez. Kabul kriterini karşılamıyor. Bu yol
README'de canlı mod için yine anlatılıyor.

**4. OpenSky'dan yazılı izin istemek: ertelendi.** Şartlar istisnaya izin veriyor ("written authorization").
Ama cevap belirsiz ve zaman alır. Demo buna bağlı kalmamalı.

**5. Demo kaydını container açılırken üretmek: reddedildi.** Repoya dosya koymaya gerek kalmazdı. Ama o zaman
kullanıcının gördüğü veri hiçbir yerde durmaz ve incelenemez. Dosyalar repoda, ve test onların üreteçle aynı
olduğunu garanti ediyor.

## Sonuçlar

- **İyi:** Lisans sorunu yok. Kimse demoyu çalıştırmak için OpenSky hesabına ihtiyaç duymuyor.
- **İyi:** Demo her seferinde aynı. Kurallar 4 olayın 4'ünü buluyor, 36 temiz uçakta 0 yanlış alarm veriyor.
  Bu bir testle kilitli.
- **İyi:** Alarmlar demoda garanti görünüyor. Gerçek bir 15 dakikada acil squawk büyük ihtimalle olmazdı:
  1 saatlik gerçek kayıtta hiç yok.
- **Bedel:** Demo gerçekçi değil. Uçaklar düz çizgide uçuyor, raporlar tam 10 saniyede bir geliyor, kapsama
  boşluğu ve barometrik sıçrama yok. Kurallar demoda kusursuz görünüyor. **Gerçek performans demoda değil,
  `docs/results-phase4.md`'de**: örneğin sinyal kaybı gerçek trafikte saatte 52 yanlış alarm veriyor.
- **Bedel:** Demoyu izleyen biri bunun gerçek trafik olduğunu sanabilir. Bu yüzden haritada ve README'de
  "sentetik" diye açıkça yazıyor.
- **Yükümlülük:** Gerçek veriyle yapılan her yayında (README sonuçları, sunum, LinkedIn) OpenSky atfı (4 i)
  bulunmalı ve yayının linki OpenSky'a gönderilmeli. Şartlara göre savunma firmalarının OpenSky'ı kullanması
  yazılı lisans gerektiriyor (madde 1): bu proje kişisel ve eğitim amaçlı.
