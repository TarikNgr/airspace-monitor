# Mimari

airspace-monitor iki ayrı yoldan oluşur:

1. **Akış yolu:** veriyi toplar, saklar, tekrar oynatır ve haritada gösterir. Kurallar burada çalışır, alarmlar haritaya düşer.
2. **Değerlendirme yolu:** `notebooks/` altındaki betikler. Takipçiyi (Kalman) ve anormallik yöntemlerini kayıtlı ve sentetik veri üzerinde **ölçer**. Sonuçlar `docs/results-phase3.md` ve `docs/results-phase4.md` dosyalarındadır.

Bu ayrım bilinçlidir. Bir algoritma önce değerlendirme yolunda ölçülür, ölçülmüş olanlar akışa bağlanır. Bugün akışa bağlı tek algoritma kurallardır (Aşama 4). Takipçi ve Isolation Forest ölçüldü, ama haritaya bağlı değil (bkz. [Bağlı olmayanlar](#bağlı-olmayanlar)).

## 1. Akış yolu

```mermaid
flowchart LR
    subgraph SRC["Kaynak"]
        OS["OpenSky REST API<br/>/states/all<br/>(kredi harcar)"]
        SIM["sim/demo.py<br/>sentetik demo<br/>(sabit seed)"]
    end

    subgraph ING["ingest/"]
        CL["opensky.py + auth.py<br/>OAuth2, 429, backoff"]
        RC["record.py<br/>10 sn'de bir sorgu"]
        VA["validation.py<br/>reddedilenleri sayar, loglar"]
        ST[("storage.py<br/>Parquet parça dosyaları")]
    end

    subgraph PRES["api/ + web/"]
        RP["replay.py<br/>anlık görüntüler"]
        AL["alarms.py<br/>kurallar, bilinme anına göre"]
        SV["server.py<br/>FastAPI, WebSocket /ws"]
        BR["broadcast.py<br/>bütün sekmelere"]
        MAP["web/index.html<br/>Leaflet harita + alarm paneli"]
    end

    OS --> CL --> RC
    RC -. sayım .-> VA
    RC -->|ham veri| ST
    SIM --> ST
    ST --> RP --> SV
    ST --> AL --> SV
    RC -->|canlı mod| BR --> SV
    SV --> MAP
```

| Adım | Modül | Ne yapar | Neden böyle |
|---|---|---|---|
| Kaynak | `ingest/opensky.py`, `auth.py` | Türkiye kutusunu sorgular. Token süresi dolmadan yenilenir, 401 gelirse bir kez tekrar denenir. 429 kredinin bittiğini gösterir. Ağ hatası ve 5xx'te 1, 2, 4 sn bekleyerek tekrar dener | Kredi sınırlı: her istek sayılır, kalan kredi loglanır |
| Kaynak | `sim/demo.py` | 40 sahte uçaklık 15 dakikalık bir kayıt üretir. 4 uçağa Aşama 4 enjeksiyonları uygulanır | OpenSky şartları (3 iii) kayıtların paylaşılmasını yasaklıyor. Bu yüzden repo ve Docker sentetik veriyle gelir |
| Kayıt | `ingest/record.py` | 10 saniyede bir sorgu yapar. OpenSky aynı anlık görüntüyü iki kez döndürürse ikincisini atlar | Saatte yaklaşık 1100 kredi harcar, günlük sınır 4000 |
| Doğrulama | `ingest/validation.py` | Konumu boş, yerde olan ya da konumu eski ölçümleri ayırır ve **sayar** | **Diske ham veri yazılır.** Filtre kuralı değişse bile eski kayıt kullanılmaya devam eder |
| Saklama | `ingest/storage.py` | Parquet parça dosyaları, her biri 5 dakikalık. Dosya önce geçici adla yazılır, tamamlanınca asıl adını alır (atomik yazma) | Program yarıda kesilirse yarım dosya kalmaz. Sütun tipleri sabit |
| Oynatma | `ingest/replay.py` | Kaydı zaman sırasıyla anlık görüntülere böler, çiftleri temizler | Geliştirme ve testler kredi harcamadan, aynı veriyle yapılır |
| Alarm | `api/alarms.py` | Kuralları her uçağın geçmişinde çalıştırır. Alarmları **bilinme anına** göre sıralar: sinyal kaybı ancak 120 sn sessizlikten sonra bilinir | Replay, canlı bir sistemin bilemeyeceği hiçbir şeyi önceden göstermez (ileri bakma sızıntısı yok) |
| Sunucu | `api/server.py` | Her tarayıcıya önce anlık görüntüyü, sonra o ana kadar bilinen alarmları gönderir | Alarm gönderildiğinde uçak haritada zaten görünüyor |
| Canlı | `api/broadcast.py` | Tek bir OpenSky sorgusunun sonucunu bütün sekmelere dağıtır | Sekme sayısı kadar sorgu yapılmaz, kredi bir kez harcanır |
| Harita | `web/index.html` | Uçaklar irtifaya göre renklenir. Alarm listesine tıklayınca harita o uçağa gider. Susan uçak son görülen konumunda gösterilir | Alarm hiçbir yerde sadece renkle gösterilmez, her zaman metni de var |

**Canlı ve replay aynı mesaj biçimini kullanır** (`api/messages.py`). Harita verinin nereden geldiğini bilmez.

## 2. Değerlendirme yolu

```mermaid
flowchart LR
    subgraph DATA["Veri"]
        TR["sim/trajectory.py<br/>bilinen gerçek iz + gürültü"]
        REC[("data/sessions/<br/>gerçek kayıt")]
    end

    subgraph TRK["tracking/ (Aşama 3)"]
        RE["reports.py<br/>dead reckoning, WGS84 → ENU"]
        KF["kalman.py<br/>sabit hız (CV), numpy"]
        AS["association.py<br/>gating + en yakın komşu"]
        TK["tracker.py<br/>iz başlatma, onay, silme"]
        TM["metrics.py<br/>RMSE"]
    end

    subgraph ANO["anomaly/ (Aşama 4)"]
        INJ["inject.py<br/>bilinen anormallik ekler"]
        RU["rules.py + coverage.py<br/>4 kural, kör kareler"]
        IF["features.py + detector.py<br/>Isolation Forest"]
        AM["metrics.py<br/>precision / recall"]
    end

    TR --> KF --> TM
    REC --> RE --> TK
    AS --> TK
    KF --> TK
    REC --> INJ
    INJ --> RU --> AM
    INJ --> IF --> AM
```

| Betik | Ne ölçer | Sonuç |
|---|---|---|
| `notebooks/evaluate_cv_kalman.py` | Sentetik izde Kalman'ın konum hatasını, ham ölçümle karşılaştırır | `docs/results-phase3.md` |
| `notebooks/evaluate_tracker_on_recording.py` | Gerçek kayıtta iz sayısını, kopmaları ve iz sürelerini ölçer | `docs/results-phase3.md` |
| `notebooks/evaluate_rules.py` | Kayda bilinen anormallikler ekler, kuralları ve Isolation Forest'ı eşit yanlış alarm yükünde karşılaştırır | `docs/results-phase4.md` |
| `notebooks/evaluate_signal_loss.py` | Kayıt ikiye bölünür: ilk yarıdan kör kareler öğrenilir, ikinci yarıda test edilir | `docs/results-phase4.md` |

**Neden önce ölçüyoruz:** Ölçülmemiş bir algoritmayı haritaya bağlarsak, ekranda gördüğümüzün doğru olup olmadığını bilemeyiz. Takipçi için gerçek iz (ground truth), kurallar için enjekte edilen olay (cevap anahtarı) bilinen veride ölçüm yapıldı.

## Bağlı olmayanlar

Bunlar bilinçli açık maddelerdir. Sebepleri aşağıda:

| Ne | Durum | Neden henüz yok |
|---|---|---|
| Kalman takipçisi haritada | Ölçüldü (Aşama 3), akışa bağlı değil | Harita ham konumu gösteriyor. Takipçinin çıktısını (iz kimliği, tahmini konum, belirsizlik) gösterecek bir mesaj biçimi ve arayüz henüz yok |
| Isolation Forest haritada | Ölçüldü, kurallardan çok daha kötü çıktı (Aşama 4) | Eşit yanlış alarm yükünde recall'u düşük. Operatöre göstermeye değmez |
| Canlı modda alarmlar | Yok | Kurallar bütün geçmişe bakıyor. Canlıda gelecek henüz yok, kuralların her yeni raporda adım adım çalışması gerekir |
| Replay'de kapsama haritası | Yok, bütün sinyal kayıpları "yüksek öncelikli" | Kör kareleri öğrenmek için ayrı bir kayıt gerekir. Aynı kayıttan öğrenmek sızıntı olur |
| GNN, IMM | Yok (Aşama 3 ileri maddeleri) | Açgözlü en yakın komşunun sınırını gösteren bir test var. Dönüşler için CT/IMM modeli yazılmadı |

## Dağıtım

- `docker compose up`: Docker sadece demo kaydını oynatır. İmajda kimlik bilgisi yoktur, port sadece `127.0.0.1`'e açılır.
- Canlı mod Python ile çalışır (`python -m airspace_monitor.api.server --live`), çünkü OpenSky hesabı ve `credentials.json` gerekir.
- CI her push'ta iki işi çalıştırır: lint ve testler, sonra Docker imajı derlenip `/health` kontrol edilir.

## İlgili kararlar

- [ADR 0001: Koordinat sistemi](adr/0001-koordinat-sistemi.md)
- [ADR 0002: Ani irtifa kaybı için iki bağımsız sinyal](adr/0002-iki-bagimsiz-sinyal.md)
- [ADR 0003: Kapsama boşluklarında susturmak yerine önceliği düşürmek](adr/0003-kor-kareleri-susturma.md)
- [ADR 0004: Gerçek kayıt yerine sentetik demo verisi](adr/0004-sentetik-demo-verisi.md)
