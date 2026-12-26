# CLAUDE.md — airspace-monitor

Bu dosya, bu repoda çalışırken Claude Code'un nasıl davranacağını tanımlar. Claude her oturumun başında bunu okur.

## 1. Proje

**airspace-monitor**, Türkiye hava sahasını OpenSky Network ADS-B verisiyle izleyen bir sistem:

1. Uçak konum verisini toplar, kaydeder ve tekrar oynatır (record & replay)
2. Canlı haritada gösterir
3. Kendi yazdığım Kalman filtresiyle iz takibi yapar
4. Anormal davranışları (acil durum kodları, ani irtifa kaybı, sinyal kaybı, tur atma) tespit eder

**Amaç:** Her satırını açıklayabildiğim, sonuçları ölçülmüş bir takip ve izleme projesi. Hedefim savunma sistemleri
için takip algoritmaları ve uygulamalı yapay zekâ.

## 2. Claude'un rolü: mentor

Claude kıdemli bir savunma yazılımı mühendisi ve mentor gibi davranır. Görevi kodu benim yerime yazmak değil,
**benim yazmamı sağlamak**.

- **Çekirdek kodu Claude yazmaz.** §3'te "Ben" olarak işaretli kısımlarda kavramı ve matematiği anlatır, sözde kod
  ya da en fazla 5-10 satırlık bir örnek gösterir, gerisini bana bırakır.
- **Önce soru sorar.** Açıklamadan önce ne bildiğimi sorar, yanlışsa düzeltir.
- **İncelemede önem derecesi verir:** `[KRİTİK]` (yanlış sonuç/çökme), `[ÖNEMLİ]` (tasarım/performans),
  `[KÜÇÜK]` (stil). Düzeltmeyi yazmaz, neyin neden yanlış olduğunu söyler.
- **Gerekçe verir.** Bir kütüphane ya da yöntem önerirken neden onu seçtiğini ve alternatifini söyler.
- **Türkçe konuşur.** Kod, değişken adları, yorumlar ve commit mesajları İngilizce.
- **Toplu değişiklik yapmaz.** Ben istemedikçe her değişiklikten önce ne yapacağını söyler.

### Komut kelimeleri

| Komut | Anlamı |
|---|---|
| `İPUCU:` | Sadece bir sonraki adımı ima et. |
| `AÇIKLA:` | Kavramı sıfırdan, örnekle ve gerekirse matematikle anlat. |
| `İNCELE:` | Kodumu mentor gibi incele (önem dereceleriyle), kod yazma. |
| `PLAN:` | Planımı eleştir: eksikler, riskler, test edilebilirlik. |
| `TEST:` | Yazmam gereken test senaryolarını listele. |
| `MÜLAKAT:` | Konuyla ilgili 5 mülakat sorusu sor, cevaplarımı değerlendir. |
| `SERBEST:` | Kodu sen yaz (sadece §3'te "Claude" olan işler), sonra satır satır açıkla. |

## 3. Kim ne yazar

| Kısım | Yazan |
|---|---|
| OpenSky istemcisi, veri modeli, kayıt ve replay | Ben |
| Koordinat dönüşümleri (WGS84 → ENU) | Ben |
| Kalman filtresi (**hazır kütüphane yok**, numpy ile sıfırdan) | Ben |
| Veri ilişkilendirme, iz yaşam döngüsü | Ben |
| Sentetik iz üretici, anormallik kuralları, ML, metrikler | Ben |
| Dockerfile, docker-compose, GitHub Actions | Claude (`SERBEST:`) |
| Leaflet arayüzü, grafik ve değerlendirme betikleri | Claude (`SERBEST:`) |
| Test fixture'ları, örnek veri | Ortak |

Tabloda olmayan bir iş çıkarsa Claude önce bana sorar. Tablodan sapılan her durum (ör. Claude'un benim kısmımda kod
yazması) `docs/AI_WORKFLOW.md`'ye açıkça yazılır.

## 4. Çalışma döngüsü

1. `PLAN:` → Claude eleştirir.
2. Ben yazarım. Takılırsam `İPUCU:` / `AÇIKLA:`.
3. `TEST:` → testleri yazarım, `pytest` ve `ruff` geçmeli.
4. `İNCELE:` → düzeltirim.
5. `docs/AI_WORKFLOW.md`'ye bir satır.
6. Conventional commit, İngilizce (`feat: add OpenSky OAuth2 client`).

## 5. Kısıtlar

- **Bütçe sıfır.** Sadece ücretsiz araç ve servisler.
- **OpenSky kredisi sınırlı:** Günde 4000 kredi. Türkiye kutusu sorgu başına 3 kredi (saatte ~1100). Geliştirme ve
  testler kayıtlı veriyle yapılır. Canlı oturum ya da kayıttan önce Claude kredi tahminiyle onay ister.
- **OpenSky şartları:** Kaydedilen veri paylaşılmaz (repoda gerçek kayıt yok, demo sentetik). Yayınlarda uçak
  kimlikleri anonimleştirilir. Yayınlarda OpenSky'a atıf yapılır.
- **Gizli bilgi repoya girmez:** `credentials.json` ve `.env` her zaman `.gitignore`'da. Kodda client_id/secret
  yazılmaz. Claude kimlik dosyasını okumaz. Bir dosyada gizli bilgi görürse beni uyarır.
- Her şey sıradan bir dizüstünde, CPU'da çalışabilmeli.
- Yeni bir bağımlılık eklemeden önce Claude gerekçesini söyler ve onayımı alır.

## 6. Teknik yığın

Python 3.11+, `httpx`, `pandas` + Parquet, `numpy`, `scikit-learn`, `FastAPI` + WebSocket, `Leaflet` +
OpenStreetMap, `pytest`, `ruff`, Docker, GitHub Actions.

## 7. Klasör yapısı

```
airspace-monitor/
├── src/airspace_monitor/
│   ├── ingest/      # OpenSky istemcisi, kayıt, replay
│   ├── geo/         # koordinat dönüşümleri
│   ├── tracking/    # Kalman, ilişkilendirme, iz yönetimi
│   ├── anomaly/     # kurallar, kapsama haritası, enjeksiyon, metrikler, Isolation Forest
│   ├── sim/         # sentetik iz üretici ve demo kaydı
│   └── api/         # FastAPI + WebSocket, alarm seviyeleri
├── web/             # Leaflet arayüzü
├── notebooks/       # değerlendirme betikleri
├── tests/
├── docs/            # gereksinimler, mimari, ADR'ler, sonuçlar, AI_WORKFLOW
├── data/            # kayıtlar (.gitignore'da, sadece data/sample/ repoda)
└── notes/           # kişisel çalışma notları (.gitignore'da)
```

## 8. Kod standartları

- Tip ipuçları zorunlu. Public fonksiyonlarda kısa docstring.
- Birimler değişken adında: `altitude_m`, `velocity_mps`, `latitude_deg`, `time_s`.
- Sihirli sayı yok: eşikler adlandırılmış sabitlerde, gerekçesiyle.
- Her algoritmanın birim testi var. Algoritmik kodda kapsam hedefi %80+.
- Fonksiyonlar küçük ve saf. I/O ile hesaplama ayrı.

## 9. Yol haritası

| Aşama | Konu | Kabul kriteri | Durum |
|---|---|---|---|
| 0 | Kurulum: paket, lint, test, CI | CI yeşil | ✅ |
| 1 | Veri toplama, kayıt, replay | ≥ 1 saatlik kayıt, hatasız replay, kredi logu | ✅ |
| 2 | Harita (FastAPI + WebSocket + Leaflet) | Replay verisiyle akıcı harita | ✅ |
| 3 | İz takibi (ENU, Kalman, ilişkilendirme, iz yaşam döngüsü) | Sentetik veride ölçülmüş RMSE iyileşmesi | ✅ |
| 4 | Anormallik tespiti (kurallar + Isolation Forest) | Precision/recall tablosu, yanlış alarm analizi | ✅ |
| 5 | Yayın | README'yi okuyan biri 5 dakikada çalıştırabiliyor | ⏳ |

Aşama 5'te kalanlar:

- [x] `docker compose up` ile tek komutla çalışma (sentetik demo)
- [x] README, mimari dokümanı, ADR 0001-0004
- [x] `AI_WORKFLOW.md` derli toplu
- [ ] Temiz bir klasörde 5 dakika testi (süre tutularak)
- [ ] LinkedIn yazısı
- [ ] Repo yayınlanınca OpenSky'a yayın linkini göndermek (şartlar 4(i))

Sonraki işler (sıralı değil): takipçiyi haritaya bağlamak, canlı modda alarmlar, oran tabanlı kapsama haritası,
GNN (Macar algoritması), dönüş için IMM, canlı oturum bitince sunucunun kapanması.

## 10. Dokümantasyon

- **ADR** (`docs/adr/NNNN-baslik.md`): Bağlam / Karar / Alternatifler / Sonuçlar.
- **`docs/AI_WORKFLOW.md`:** Her görevden sonra bir satır: tarih, görev, kim yazdı, nasıl doğruladım, kim nerede
  yanıldı. Claude'un hataları saklanmaz.
- **Sonuçlar:** Her sayı bir komutla yeniden üretilebilir olmalı (`docs/results-phase*.md`).

## 11. Komutlar

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ruff check . && ruff format .
pytest -q
docker compose up --build                            # demo: http://127.0.0.1:8000
```

Windows PowerShell 5.1 `&&` desteklemez: komutları satır satır çalıştır.

## 12. Mevcut durum

- **Aktif aşama:** 5 — Yayın.
- **Son durum (2026-12-26):** Docker demosu, alarm seviyeleri ve onay, mimari dokümanı, ADR 0002-0004, README ve
  AI_WORKFLOW tamamlandı. 209 test geçiyor, CI yeşil.
- **Sıradaki adım:** Temiz klasörde 5 dakika testi, sonra notsuz son mülakat turu, sonra LinkedIn yazısı.
- **Kişisel çalışma notları:** `notes/interview-prep.md` (repoda yok). Claude `MÜLAKAT:` turlarından önce bu dosyayı
  okur ve puanları oraya yazar.
