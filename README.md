# airspace-monitor

[![CI](https://github.com/TarikNgr/airspace-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/TarikNgr/airspace-monitor/actions/workflows/ci.yml)

Türkiye hava sahasını [OpenSky Network](https://opensky-network.org/) ADS-B verisiyle izleyen bir sistem:
veriyi toplar ve kaydeder, haritada gösterir, uçakları kendi yazdığım bir Kalman filtresiyle takip eder ve
anormal davranışları tespit eder.

Amaç, savunma sistemlerinde kullanılan takip ve izleme tekniklerini sıfırdan uygulamak ve her sonucu
**ölçerek** göstermek.

![Kaydedilmiş 1 saatlik oturumun 30 kat hızlı tekrar oynatılması: Marmara ve İç Anadolu üzerinde uçaklar, yönleri ve son 3 dakikalık izleri](docs/img/map-replay.gif)

*1 saatlik gerçek kaydın 30 kat hızlı oynatılması. Her ok bir uçak, ok yönü uçuş yönü, arkasındaki çizgi
son ~3 dakikalık izi.*

## Durum

| Aşama | Konu | Durum |
|---|---|---|
| 0 | Kurulum: paket yapısı, lint, test, CI | ✅ Bitti |
| 1 | Veri toplama, kayıt ve tekrar oynatma (replay) | ✅ Bitti |
| 2 | Canlı harita (FastAPI + WebSocket + Leaflet) | ✅ Bitti |
| 3 | İz takibi: koordinat dönüşümü, Kalman filtresi, veri ilişkilendirme | ✅ Bitti |
| 4 | Anormallik tespiti: kurallar ve Isolation Forest | ✅ Bitti |
| 5 | Docker ile tek komutla çalıştırma, sonuçların yayını | ⏳ Sırada |

## Aşama 1 sonuçları

22 Aralık 2026 akşamı Türkiye üzerinden alınan 1 saatlik kayıt:

| Ölçüm | Değer |
|---|---|
| Sorgu | 360 (10 saniyede bir) |
| Tekil anlık görüntü | 341 |
| Görülen farklı uçak | 356 |
| Bir anda görülen uçak | ortalama 142.5 (135'i havada) |
| Takibe uygun ölçüm | %75.2 (geri kalanı: konumu 15 sn'den eski %19.6, yerde %5.3) |
| Harcanan kredi | 1077 (sorgu başına 3, günlük kota 4000) |
| Disk | 1.6 MB (Parquet) |
| Test | 53, internete çıkmadan çalışıyor |

**Kayıttan çıkan iki bulgu:**

- **Çift kayıt hatası.** 360 sorgu atılmış ama kayıtta sadece 341 farklı zaman vardı. OpenSky verisini
  henüz güncellemediğinde aynı cevabı tekrar döndürüyor, bu yüzden 19 anda her uçak iki kez kaydedilmişti.
  Testler bunu yakalamamıştı, çünkü sahte sunucu her seferinde farklı zaman döndürüyordu. Kayıt programı artık
  tekrarı atlıyor, replay de eski kayıtlardaki çiftleri temizliyor.
- **Zaman farkı.** OpenSky'ın cevaptaki zamanı bizim sorgu zamanımızla aynı değil, aralar 1 ile 24 saniye
  arasında değişiyor. Bu yüzden takip algoritması her uçağın kendi konum zamanını kullanacak.

## Aşama 3 sonuçları

Kalman filtresi numpy ile sıfırdan yazıldı (hazır takip kütüphanesi yok). Ayrıntılar ve yeniden üretme
komutları: [`docs/results-phase3.md`](docs/results-phase3.md).

| Ölçüm | Sonuç |
|---|---|
| Sentetik düz uçuş, konum RMSE | ham ölçüm 69 m → Kalman **39 m** (%43 iyileşme, hedef ≥ %30) |
| Sentetik 3°/s dönüş, aynı ayar | **1 364 m**: sabit hız modeli dönüşte geride kalıyor |
| Gerçek 1 saatlik kayıt, uçak başına iz | 2.94 → **1.67** (konum zamanı dead reckoning ile düzeltilince) |
| Gerçek kayıt, iz saflığı | %99: bir iz neredeyse hiç iki uçağı karıştırmıyor |

![Düz ve dönüşlü uçuş için konum RMSE'sinin Q ayarına göre değişimi](docs/img/cv_kalman_q_sweep.png)

İki eğrinin aynı anda ham ölçümün altında kaldığı bir Q yok: tek bir sabit hız modeli hem düz uçuşu hem
dönüşü iyi takip edemiyor. Bu, birden çok modeli birlikte çalıştıran IMM'in gerekçesi.

## Aşama 4 sonuçları

Kayıtta gerçek bir acil durum olmadığı için değerlendirme **sentetik enjeksiyonla** yapıldı: gerçek trafiğin
içinde rastgele 50 uçağa bilinen bir anormallik eklenip kuralların onu bulup bulmadığı ölçüldü. Kapsama haritası
ve Isolation Forest kaydın ilk yarısından öğreniliyor, ölçüm ikinci yarıda yapılıyor. Ayrıntılar, altı tekrarın
aralıkları ve yanlış alarm analizi: [`docs/results-phase4.md`](docs/results-phase4.md).

| Kural | Recall | Gerçek trafikte yanlış alarm / saat | Hedef (P ≥ 0.70, R ≥ 0.90) |
|---|---|---|---|
| Acil squawk (7500/7600/7700) | 1.00 | 0 | ✅ |
| Ani irtifa kaybı (60 sn'de ≥ 1500 m, dikey hız onaylıyor) | 1.00 | 0 | ✅ |
| Tur atma / bekleme paterni (5 dk'da ≥ 360°) | 1.00 | 0 | ✅ |
| Uzun sinyal kaybı (≥ 2 dk, kapsama haritasıyla) | 0.84 | **52** | ❌ |

**Bulgular:**

- **Tek bir sinyale güvenen kural gerçek veride çöküyor.** İrtifa kuralının ilk sürümü 1 saatte 37 yanlış alarm
  verdi; hepsi barometrik irtifadaki tek raporluk sıçramalardı (2 453 → 571 → 2 164 m). Uçağın bildirdiği dikey
  hızın da onaylaması şartı eklenince 0'a indi.
- **Birim testleri geçiyordu, gerçek zamanlama kuralı bozdu.** OpenSky raporları 2-24 sn arayla geliyor. Bu
  yüzden tek bir dalış 2-3 alarm veriyordu, testler ise tam 10 sn aralıklı yapay veri kullanıyordu. Histerezisle
  düzeltildi (katı şartla başla, gevşek şartla devam et): 35 yanlış alarm → 0.
- **Sinyal kaybındaki yanlış alarmlar kapsama boşluğu.** OpenSky gönüllü alıcılarla çalışıyor ve Kuzey
  Anadolu'da alıcı az. Kör bölgeler veriden öğreniliyor ve oradaki sessizlik silinmiyor, düşük öncelikle
  kaydediliyor. Bedeli ölçüldü: kaçırılan sessizliklerin tamamı kör karelerde.
- **Isolation Forest kurallardan açıkça kötü.** Eşit yanlış alarm yükünde (model 60/saat, kurallar 52/saat)
  dalışların %18-30'unu, sessizliklerin %2-12'sini buluyor. Sebepleri ölçüldü: normal inişler ve veri hataları
  geniş bir "normal" oluşturuyor, ve model eğitim aralığının dışına bakamıyor (900°'lik tur, eğitimdeki en
  büyük 302°'lik dönüşle aynı skoru alıyor).

## Nasıl çalışıyor

```mermaid
flowchart LR
    A[OpenSky API] -->|OAuth2 token| B[OpenSkyClient]
    B --> C[parse_state<br/>StateVector]
    C --> D[split_valid<br/>doğrulama]
    C --> E[(Parquet<br/>parça dosyaları)]
    E --> F[replay]
    B -->|canlı mod| H[Broadcaster]
    F --> W[FastAPI sunucusu<br/>WebSocket /ws]
    H --> W
    W --> M[Leaflet harita<br/>tarayıcı sekmeleri]
```

Veri toplama kodu `src/airspace_monitor/ingest/` altında:

| Modül | Ne yapar |
|---|---|
| `auth.py` | OAuth2 client credentials ile token alır, önbellekte tutar, bitmeden 60 sn önce yeniler |
| `opensky.py` | `/states/all` sorgusu. 401'de token'ı yenileyip bir kez tekrar dener, 429'da (kredi bitti) özel bir hata verir, ağ hatası ve 5xx'te 1, 2, 4 sn bekleyerek tekrar dener |
| `models.py` | OpenSky'ın 17 elemanlı ham listesini adlı ve birimli bir yapıya (`StateVector`) çevirir |
| `validation.py` | Konumu boş, yerde ya da konumu eski ölçümleri ayıklar ve sebeplerini sayar |
| `storage.py` | Anlık görüntüleri Parquet parça dosyaları olarak yazar ve okur |
| `record.py` | Kayıt programı |
| `replay.py` | Kaydı gerçek zamanlı ya da hızlandırılmış oynatır |

Harita kodu `src/airspace_monitor/api/` ve `web/` altında:

| Modül | Ne yapar |
|---|---|
| `messages.py` | Bir anlık görüntüyü haritanın beklediği JSON mesajına çevirir |
| `server.py` | Sayfayı sunar, WebSocket üzerinden kaydı oynatır ya da canlı veriyi yayınlar |
| `broadcast.py` | Canlı modda tek bir OpenSky sorgusunun sonucunu açık olan bütün sekmelere gönderir |
| `web/index.html` | Leaflet haritası: yönüne göre dönen uçak okları, iz, bilgi kutusu, durum çubuğu |

Takip kodu `src/airspace_monitor/geo/`, `sim/` ve `tracking/` altında:

| Modül | Ne yapar |
|---|---|
| `geo/enu.py` | WGS84 → ECEF → yerel ENU (doğu/kuzey/yukarı, metre). Düz Dünya yaklaşımı da var, hatası ölçüldü |
| `sim/trajectory.py` | Gerçek yolu bilinen sahte uçuşlar: düz, sabit dönüşlü, Gauss gürültülü ölçümler |
| `tracking/kalman.py` | Sabit hızlı Kalman filtresi: predict, update, Mahalanobis uzaklığı |
| `tracking/association.py` | Kapı (gating) ve açgözlü en yakın komşu eşleştirme |
| `tracking/tracker.py` | İz yaşam döngüsü: aday iz, 3 ölçümde onay, 60 sn sessizlikte silme |
| `tracking/reports.py` | OpenSky anlık görüntüsünü takipçi ölçümlerine çevirir, konum zamanını düzeltir |
| `tracking/metrics.py` | Konum RMSE'si |

Anormallik kodu `src/airspace_monitor/anomaly/` altında:

| Modül | Ne yapar |
|---|---|
| `rules.py` | Dört kural: acil squawk, ani irtifa kaybı, sinyal kaybı, tur atma. Her olay için tek alarm |
| `coverage.py` | Kaydedilmiş sessizliklerden kör bölge haritası (0.5°'lik kareler) |
| `inject.py` | Gerçek bir uçuşa bilinen anormallik ekler: sessizlik, squawk, dalış, tur (yön ve konum birlikte) |
| `metrics.py` | Tespitleri enjeksiyonlarla eşleştirir (uçak, tür, ±300 sn); precision ve recall |
| `features.py` | Isolation Forest için 5 dakikalık pencerede irtifa kaybı, dönüş ve sessizlik |
| `detector.py` | Isolation Forest (scikit-learn): yalnızca gerçek trafikle eğitilir, aykırı raporları olaylara toplar |

## Kurulum

Gerekenler: Python 3.11+ ve ücretsiz bir [OpenSky hesabı](https://opensky-network.org/).

```powershell
git clone https://github.com/TarikNgr/airspace-monitor.git
cd airspace-monitor
python -m venv .venv
.venv\Scripts\Activate.ps1        # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
```

OpenSky hesabında bir API client oluştur ve kimlik dosyasını proje klasörüne `credentials.json` adıyla koy:

```json
{"clientId": "...", "clientSecret": "..."}
```

Bu dosya `.gitignore` içinde, repoya hiçbir zaman girmez.

## Kullanım

```powershell
# 60 dakika kayıt (yaklaşık 1080 kredi). Kayıtlar data/sessions/ altına yazılır.
python -m airspace_monitor.ingest.record --minutes 60

# Kaydı oynat: --speed 1 gerçek zamanlı, 60 = 60 kat hızlı, 0 = beklemeden
python -m airspace_monitor.ingest.replay data/sessions/<kayıt-klasörü> --speed 60

# Haritada tekrar oynat, sonra tarayıcıda http://127.0.0.1:8000 adresini aç
python -m airspace_monitor.api.server data/sessions/<kayıt-klasörü> --speed 10

# Haritada canlı izle (5 dakika ≈ 90 kredi). Canlı veri aynı anda diske de kaydedilir.
python -m airspace_monitor.api.server --live --minutes 5

# Kalman filtresini sentetik veride ölç, grafikleri docs/img/ altına yaz
python notebooks/evaluate_cv_kalman.py

# Takipçiyi gerçek bir kayıtta çalıştır ve puanla
python notebooks/evaluate_tracker_on_recording.py data/sessions/<kayıt-klasörü>

# Anormallik kurallarını ve Isolation Forest'ı enjeksiyonla ölç (yaklaşık 1.5 dakika)
python notebooks/evaluate_rules.py data/sessions/<kayıt-klasörü>

# Testler ve kod kalitesi
pytest
ruff check .
```

## Tasarım kararları

- **Ham veri kaydedilir, ayıklanmaz.** Kredi sınırlı ve geçmiş veri tekrar çekilemez. Ayıklama kuralları
  sonradan değişebilir, kayıt ise her zaman yeniden işlenebilir.
- **Kayıt parça parça yazılır.** Her 5 dakikada bir küçük bir Parquet dosyası oluşur. Dosya önce geçici adla
  yazılıp bitince adı değiştirilir (atomik yazma). Program çökerse en fazla son 5 dakika kaybolur, yarım
  dosya oluşmaz.
- **Testler internete çıkmaz ve beklemez.** HTTP istemcisi, saat ve bekleme fonksiyonu sınıflara dışarıdan
  verilir (dependency injection). Testlerde sahte sunucu (`httpx.MockTransport`) ve sahte saat kullanılır.
  Örneğin 30 dakikalık token süresi milisaniyede test edilir.
- **Birimler değişken adında.** `altitude_m`, `velocity_mps`, `latitude_deg`. OpenSky irtifayı metre olarak
  veriyor, havacılıkta ise genelde feet kullanılıyor. Birim adda yazınca karışıklık olmuyor.
- **Canlı modda sorguyu sunucu atar, tarayıcı değil.** Sunucudaki tek bir arka plan görevi OpenSky'ı 10 sn'de
  bir sorgular ve sonucu açık olan bütün sekmelere gönderir. Ölçtüm: 3 sekme açıkken 5 dakikada yine 30 sorgu
  ve 90 kredi harcandı. Her sekme kendi sorgusunu atsaydı kredi sekme sayısıyla katlanırdı.
- **Canlı ve replay aynı mesaj biçimini kullanır.** Harita verinin nereden geldiğini bilmez. Aşama 3'teki
  takip algoritması da tek bir noktaya eklenecek.
- **Takip yatayda tam ENU, dikeyde barometrik irtifa ile yapılır.** Düz Dünya yaklaşımı Türkiye'nin
  uçlarında 47 km yatay hata yapıyor; ENU'nun "yukarı" değeri ise Dünya'nın eğriliği yüzünden uzakta irtifa
  değil. Gerekçe ve ölçüm: [ADR 0001](docs/adr/0001-koordinat-sistemi.md).
- **Takipçi uçak kimliğini kullanmaz.** OpenSky `icao24` veriyor ama radar gibi kimliksiz sensörlerde de
  çalışabilmesi için takipçi yalnızca konuma bakıyor. Kimlik sadece takipçiyi puanlamak için kullanılıyor.
- **Bir alarm için iki bağımsız sinyal.** İrtifa kuralı hem irtifanın düşmesini hem de dikey hızın bunu
  onaylamasını istiyor. Tek bir sensörün hatası alarm üretemiyor.
- **Eksik veri "değişti" değil, "bilmiyorum" demek.** Boş gelen bir squawk, irtifası boş bir rapor ya da uzun
  bir boşluktaki yön değişikliği olay üretmiyor. Bu kural üç ayrı hatayı önledi, her biri bir testle korunuyor.
- **Kör bölgede alarm susturulmaz, önceliği düşürülür.** Gerçek bir transponder kapatma kayıtta kalır, operatör
  ekranı ise boş alarmla dolmaz.
- **Dedektörler eşit yanlış alarm yükünde karşılaştırılır.** Precision enjeksiyon sayısına bağlı olduğu için
  yanında gerçek trafikteki saat başına yanlış alarm da raporlanıyor.

## Dokümanlar

- Gereksinimler ve ölçülebilir hedefler: [`docs/requirements.md`](docs/requirements.md)
- Aşama 3 sonuçları: [`docs/results-phase3.md`](docs/results-phase3.md)
- Aşama 4 sonuçları: [`docs/results-phase4.md`](docs/results-phase4.md)
- Yapay zekâyı nasıl kullandığımın kaydı: [`docs/AI_WORKFLOW.md`](docs/AI_WORKFLOW.md)
- Mimari karar kayıtları: [`docs/adr/`](docs/adr/)

## Veri kaynağı

Uçak verisi [OpenSky Network](https://opensky-network.org/) tarafından araştırma ve ticari olmayan kullanım
için sağlanıyor.
