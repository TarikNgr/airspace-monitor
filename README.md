# airspace-monitor

[![CI](https://github.com/TarikNgr/airspace-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/TarikNgr/airspace-monitor/actions/workflows/ci.yml)

Türkiye hava sahasını [OpenSky Network](https://opensky-network.org/) ADS-B verisiyle izleyen bir sistem:
veriyi toplar ve kaydeder, haritada gösterir, uçakları kendi yazdığım bir Kalman filtresiyle takip eder ve
anormal davranışları tespit eder.

Amaç, savunma sistemlerinde kullanılan takip ve izleme tekniklerini sıfırdan uygulamak ve her sonucu
**ölçerek** göstermek.

## Durum

| Aşama | Konu | Durum |
|---|---|---|
| 0 | Kurulum: paket yapısı, lint, test, CI | ✅ Bitti |
| 1 | Veri toplama, kayıt ve tekrar oynatma (replay) | ✅ Bitti |
| 2 | Canlı harita (FastAPI + WebSocket + Leaflet) | ⏳ Sırada |
| 3 | İz takibi: koordinat dönüşümü, Kalman filtresi, veri ilişkilendirme | |
| 4 | Anormallik tespiti: kurallar ve Isolation Forest | |
| 5 | Docker ile tek komutla çalıştırma, sonuçların yayını | |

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

## Nasıl çalışıyor

```mermaid
flowchart LR
    A[OpenSky API] -->|OAuth2 token| B[OpenSkyClient]
    B --> C[parse_state<br/>StateVector]
    C --> D[split_valid<br/>doğrulama]
    C --> E[(Parquet<br/>parça dosyaları)]
    E --> F[replay]
    F --> G[harita / takip<br/>Aşama 2-3]
```

Kod `src/airspace_monitor/ingest/` altında:

| Modül | Ne yapar |
|---|---|
| `auth.py` | OAuth2 client credentials ile token alır, önbellekte tutar, bitmeden 60 sn önce yeniler |
| `opensky.py` | `/states/all` sorgusu. 401'de token'ı yenileyip bir kez tekrar dener, 429'da (kredi bitti) özel bir hata verir, ağ hatası ve 5xx'te 1, 2, 4 sn bekleyerek tekrar dener |
| `models.py` | OpenSky'ın 17 elemanlı ham listesini adlı ve birimli bir yapıya (`StateVector`) çevirir |
| `validation.py` | Konumu boş, yerde ya da konumu eski ölçümleri ayıklar ve sebeplerini sayar |
| `storage.py` | Anlık görüntüleri Parquet parça dosyaları olarak yazar ve okur |
| `record.py` | Kayıt programı |
| `replay.py` | Kaydı gerçek zamanlı ya da hızlandırılmış oynatır |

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

## Dokümanlar

Gereksinimler ve ölçülebilir hedefler [`docs/requirements.md`](docs/requirements.md) dosyasında.

## Veri kaynağı

Uçak verisi [OpenSky Network](https://opensky-network.org/) tarafından araştırma ve ticari olmayan kullanım
için sağlanıyor.
