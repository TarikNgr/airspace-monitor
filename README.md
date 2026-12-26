# airspace-monitor

[![CI](https://github.com/TarikNgr/airspace-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/TarikNgr/airspace-monitor/actions/workflows/ci.yml)

Türkiye hava sahasını ADS-B verisiyle izleyen bir sistem. Uçak verisini [OpenSky Network](https://opensky-network.org/)'ten
toplayıp kaydediyor ve haritada gösteriyor. Uçakları numpy ile sıfırdan yazdığım bir Kalman filtresiyle takip ediyor.
Acil durum kodu, ani irtifa kaybı, sinyal kaybı ve tur atma gibi anormallikleri tespit edip seviyesine göre alarm veriyor.

Bu projeyi savunma sistemlerindeki takip ve izleme tekniklerini kendim uygulamak için yaptım. Her yöntemi **ölçtüm**.
İşe yarayanı da yaramayanı da sayılarıyla aşağıda yazdım.

![Sentetik demo: Türkiye haritasında 40 uçak, sol panelde seviyelerine göre sıralanmış 4 alarm](docs/img/map-demo.png)

*Sentetik demo kaydı. Uçaklar irtifaya göre mavinin tonlarıyla çiziliyor. Alarmlar üç seviyede gösteriliyor:
UYARI (kırmızı üçgen), DİKKAT (amber eşkenar dörtgen) ve BİLGİ (turkuaz daire). Alarma tıklayınca harita o uçağa
gidiyor ve alarm onaylanıyor.*

## 5 dakikada çalıştır

Gereken tek şey [Docker](https://www.docker.com/products/docker-desktop/). Hesap ya da kimlik bilgisi gerekmez.

```bash
git clone https://github.com/TarikNgr/airspace-monitor.git
cd airspace-monitor
docker compose up --build
```

Sonra tarayıcıda <http://127.0.0.1:8000> adresini aç. Demo, 15 dakikalık sentetik bir kaydı 5 kat hızlı oynatıyor
(yaklaşık 3 dakika sürer). Kaydın 5. dakikasından sonra, yani açtıktan yaklaşık 1 dakika sonra, dört alarm sırayla
gelir. Durdurmak için `Ctrl+C`, sonra
`docker compose down` çalıştır.

Docker kullanmadan çalıştırmak için Python 3.11+ gerekiyor:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m airspace_monitor.api.server data/sample/demo --speed 5
```

> **Demo neden sentetik?** OpenSky'ın kullanım şartları kaydedilen verinin başkalarıyla paylaşılmasını yasaklıyor.
> Bu yüzden repoya gerçek kayıt koymadım. Onun yerine sahte kimlikli (`sim001`...) 40 uçaklık bir kayıt üreten bir
> program yazdım ([ADR 0004](docs/adr/0004-sentetik-demo-verisi.md)). Bu demo kuralları kusursuz gösteriyor.
> Gerçek trafikteki performans aşağıdaki tablolarda.

## Nasıl çalışıyor

```mermaid
flowchart LR
    OS[OpenSky API] --> REC[Kayit programi]
    DEMO[Sentetik demo] --> PQ
    REC --> PQ[(Parquet parca dosyalari)]
    PQ --> RP[Replay]
    PQ --> RULES[Anormallik kurallari]
    RP --> WS[FastAPI WebSocket]
    RULES -->|alarm, bilindigi anda| WS
    WS --> MAP[Leaflet harita]
    PQ -.-> EVAL[Degerlendirme betikleri: Kalman, takipci, kurallar, Isolation Forest]
```

Sistemin iki yolu var. **Akış yolu** kaydı ya da canlı veriyi haritaya taşıyor. **Değerlendirme yolu** takip ve
tespit yöntemlerini kayıtlı veride ölçüyor. Modüllerin tek tek açıklaması ve henüz birbirine bağlanmamış parçalar
[`docs/architecture.md`](docs/architecture.md) dosyasında.

| Paket | İçerik |
|---|---|
| `ingest/` | OpenSky istemcisi: OAuth2, kredi takibi, 429 ve ağ hataları. Parquet'e kayıt ve replay |
| `geo/` | WGS84 → ECEF → yerel ENU dönüşümü |
| `tracking/` | Sabit hızlı Kalman filtresi, Mahalanobis kapısı ve en yakın komşu eşleştirme, iz yaşam döngüsü |
| `anomaly/` | Dört kural, kapsama haritası, anormallik enjeksiyonu, precision/recall, Isolation Forest |
| `sim/` | Gerçek yolu bilinen sentetik uçuşlar ve demo kaydı |
| `api/` + `web/` | FastAPI + WebSocket sunucusu, alarm seviyeleri ve Leaflet arayüzü |

## Sonuçlar

Ölçümleri 22 Aralık 2026 akşamı Türkiye üzerinden aldığım 1 saatlik gerçek kayıtla ve sentetik verilerle yaptım.
Kayıtta 360 sorgu, 356 farklı uçak, 1077 kredi ve 1.6 MB veri var.

### Takip ([ayrıntılar](docs/results-phase3.md))

| Ölçüm | Sonuç |
|---|---|
| Sentetik düz uçuş, konum RMSE | ham ölçüm 69 m → Kalman **39 m** (%43 iyileşme, hedefim ≥ %30) |
| Sentetik 3°/s dönüş, aynı ayar | **1 364 m**: sabit hız modeli dönüşte geride kalıyor |
| Gerçek kayıt, uçak başına iz sayısı | 2.94 → **1.67** (konumlar zaman farkına göre düzeltilince) |
| Gerçek kayıt, iz saflığı | %99 |

![Düz ve dönüşlü uçuş için konum RMSE'sinin Q ayarına göre değişimi](docs/img/cv_kalman_q_sweep.png)

Hem düz uçuşu hem dönüşü ham ölçümden iyi takip eden tek bir Q değeri yok. Bu, birden çok modeli birlikte çalıştıran
IMM'e geçmenin gerekçesi.

### Anormallik tespiti ([ayrıntılar](docs/results-phase4.md))

Kayıtta gerçek bir acil durum olmadığı için gerçek trafiğe bilinen anormallikler ekledim (enjeksiyon). Sonra
kuralların bunları bulup bulmadığını ölçtüm. Hedefim precision ≥ 0.70, recall ≥ 0.90 idi. Sonuçlar 6 farklı seed ile
tekrarlandı.

| Yöntem | Recall | Gerçek trafikte yanlış alarm / saat | Hedef |
|---|---|---|---|
| Acil squawk (7500/7600/7700) | 1.00 | 0 | ✅ |
| Ani irtifa kaybı (60 sn'de ≥ 1500 m **ve** dikey hız ≤ −15 m/s) | 1.00 | 0 | ✅ |
| Tur atma (5 dk'da ≥ 360°) | 0.98-1.00 | 0 | ✅ |
| Uzun sinyal kaybı (≥ 2 dk, kapsama haritasıyla) | 0.72-0.84 | **52** | ❌ |
| Isolation Forest (aynı yanlış alarm yükünde) | dalış 0.18-0.30, sessizlik 0.02-0.12 | 60 | ❌ |

**Bulgular:**

- **Tek sinyale güvenen kural gerçek veride çöktü.** İrtifa kuralının ilk sürümü 1 saatte 37 yanlış alarm verdi.
  Hepsi barometrik irtifadaki tek raporluk sıçramalardı (2 453 → 571 → 2 164 m). Dikey hızın da onaylaması şartı
  eklenince 0'a indi ([ADR 0002](docs/adr/0002-iki-bagimsiz-sinyal.md)).
- **Birim testleri geçiyordu, gerçek zamanlama kuralı bozdu.** OpenSky raporları 2-24 sn arayla geliyor, testlerim
  ise tam 10 sn aralık kullanıyordu. Bu yüzden tek bir dalış 2-3 alarm veriyordu. Histerezisle (katı şartla başla,
  gevşek şartla devam et) yanlış alarm 35'ten 0'a indi.
- **Sinyal kaybındaki yanlış alarmların sebebi kapsama boşlukları.** OpenSky gönüllü alıcılarla çalışıyor ve Kuzey
  Anadolu'da alıcı az. Kör bölgeleri veriden öğrendim. Oradaki sessizliği silmiyorum, düşük öncelikle gösteriyorum
  ([ADR 0003](docs/adr/0003-kor-kareleri-susturma.md)). Bedeli ölçtüm: kaçırılan sessizliklerin hepsi kör karelerde.
- **Isolation Forest kurallardan açıkça kötü.** Normal inişler geniş bir "normal" alanı oluşturuyor. Ayrıca model
  eğitim aralığının dışını ayırt edemiyor: 900°'lik bir tur, eğitimdeki en büyük 302°'lik dönüşle aynı skoru alıyor.

## Tasarım kararları

- **Ham veri kaydediliyor, ayıklanmıyor.** Kredi sınırlı ve geçmiş veri tekrar çekilemiyor. Doğrulama sadece
  sayıyor. Filtre değişirse eski kayıt yeniden işlenebiliyor.
- **Testler internete çıkmıyor ve beklemiyor.** HTTP istemcisi, saat ve bekleme fonksiyonu dışarıdan veriliyor.
  30 dakikalık token süresi milisaniyede test ediliyor.
- **Takip yatayda tam ENU, dikeyde barometrik irtifa ile yapılıyor.** Düz Dünya yaklaşımı Türkiye'nin uçlarında 47 km
  hata yapıyor ([ADR 0001](docs/adr/0001-koordinat-sistemi.md)).
- **Takipçi uçak kimliğini kullanmıyor.** Radar gibi kimliksiz sensörlerde de çalışabilmesi için sadece konuma
  bakıyor. Kimlik sadece takipçiyi puanlamak için kullanılıyor.
- **Eksik veri "değişti" değil, "bilmiyorum" anlamına geliyor.** Boş gelen bir squawk ya da boşluktaki yön
  değişikliği olay üretmiyor.
- **Değerlendirmede sızıntı yok.** Kapsama haritası ve Isolation Forest kaydın ilk yarısından öğreniliyor, ölçüm
  ikinci yarıda yapılıyor. Replay'de bir alarm ancak gerçek bir sistemin onu bilebileceği anda gönderiliyor. Örneğin
  sinyal kaybı ancak 120 sn sessizlikten sonra biliniyor.
- **Alarm rengi türe göre değil ciddiyete göre seçiliyor.** Kokpit uyarı sistemlerindeki gibi üç seviye var.
  Kırmızı sadece hemen müdahale gerektiren durumlara ayrılmış. Renk hiçbir yerde tek başına kullanılmıyor, her
  seviyenin şekli ve etiketi de var.

## Bilinen sınırlar

- Kalman takipçisi ve Isolation Forest henüz haritaya bağlı değil, sadece değerlendirme betiklerinde çalışıyor.
- Canlı modda alarm yok. Kuralların yeni rapor geldikçe adım adım çalışması gerekiyor.
- Sinyal kaybı kuralı hedefi tutturmuyor. Daha fazla kayıtla oran tabanlı bir kapsama haritası gerekiyor.
- Veri ilişkilendirme açgözlü en yakın komşu kullanıyor. GNN (Macar algoritması) ve dönüş için IMM yok.

## Neler öğrendim

- **Gerçek veri, sahte verinin aklıma getirmediği hataları buluyor.** OpenSky'ın aynı cevabı iki kez döndürmesi,
  raporların düzensiz aralıkları ve barometrik sıçramalar testlerimde yoktu. Hepsini gerçek kayıtta sayarak buldum.
- **Bir testin neyi yakalamadığını bilmek de önemli.** Koda bilerek hata koyup testlerin kırılıp kırılmadığına baktım
  (mutation testing). Birkaç kez test geçti ama hatayı yakalamamıştı, o testleri yeniden yazdım.
- **Yanlış alarm, kaçırılan alarm kadar önemli.** Saatte 50 yanlış alarm veren bir sistemi operatör kapatır. Yöntemleri
  bu yüzden eşit yanlış alarm yükünde karşılaştırdım.
- **Basit, açıklanabilir bir kural, karmaşık bir modelden iyi olabilir.** Burada da öyle çıktı ve bunu ölçerek
  gösterebiliyorum.
- **Veri sözleşmesi bir mühendislik kısıtı.** OpenSky şartlarını okuduktan sonra demoyu baştan sentetik yaptım.

## Kendi verinle çalıştır

Canlı mod ve kayıt için ücretsiz bir [OpenSky hesabı](https://opensky-network.org/) gerekiyor. Hesapta bir API client
oluştur ve kimlik dosyasını proje klasörüne `credentials.json` adıyla koy (bu dosya `.gitignore`'da):

```json
{"clientId": "...", "clientSecret": "..."}
```

Türkiye kutusu sorgu başına 3 kredi harcıyor. Günlük kota 4000 kredi.

```bash
# 60 dakika kayıt (~1080 kredi), data/sessions/ altına yazılır
python -m airspace_monitor.ingest.record --minutes 60

# Kaydı haritada oynat (10 kat hızlı)
python -m airspace_monitor.api.server data/sessions/<kayıt-klasörü> --speed 10

# Canlı izle (5 dakika ≈ 90 kredi)
python -m airspace_monitor.api.server --live --minutes 5

# Ölçümleri yeniden üret
python notebooks/evaluate_cv_kalman.py
python notebooks/evaluate_tracker_on_recording.py data/sessions/<kayıt-klasörü>
python notebooks/evaluate_rules.py data/sessions/<kayıt-klasörü>

# Testler ve lint
pytest
ruff check .
```

## Dokümanlar

- [Gereksinimler ve ölçülebilir hedefler](docs/requirements.md)
- [Mimari](docs/architecture.md)
- [Mimari karar kayıtları (ADR)](docs/adr/)
- Sonuçlar: [takip](docs/results-phase3.md), [anormallik tespiti](docs/results-phase4.md)
- [Yapay zekâyı nasıl kullandım](docs/AI_WORKFLOW.md): Bu projede Claude Code'u mentor ve yardımcı olarak kullandım.
  Hangi kısmı kimin yazdığını ve Claude'un nerede yanıldığını orada açıkça yazdım.

## Veri kaynağı ve atıf

Gerçek trafik ölçümleri [OpenSky Network](https://opensky-network.org/) verisiyle, araştırma ve ticari olmayan
kullanım şartlarına uygun olarak yapıldı. Kaydedilen veri repoda yok. Dokümanlarda uçak kimlikleri anonimleştirildi.

> Matthias Schäfer, Martin Strohmeier, Vincent Lenders, Ivan Martinovic and Matthias Wilhelm.
> "Bringing Up OpenSky: A Large-scale ADS-B Sensor Network for Research".
> In *Proceedings of the 13th IEEE/ACM International Symposium on Information Processing in Sensor Networks (IPSN)*,
> pages 83-94, April 2014.
