# Yapay Zekâ Kullanım Kaydı

Bu projede Claude Code'u (yapay zekâ kodlama asistanı) mentor ve yardımcı olarak kullandım. Bu dosyada onu nasıl
yönettiğimi yazıyorum: ondan ne istedim, kimin neyi yazdığı, çıktıları nasıl doğruladığım ve nerede yanıldığımız.

## Kurallarım

1. **Çekirdek kodu ben yazarım.** Kalman filtresi, koordinat dönüşümleri, veri ilişkilendirme, anormallik kuralları,
   enjeksiyon ve metrikler benim kodum. Claude bu kısımlarda açıklar, ipucu verir, test önerir ve inceler.
2. **Altyapıda hız kazanırım.** Docker, CI, harita arayüzü ve değerlendirme betikleri Claude'un işi, ama her satırın
   ne yaptığını sorup öğrenirim.
3. **Hiçbir çıktıya körü körüne güvenmem.** Her adımı bir komutla, bir testle ya da gerçek veriyle doğrularım. Koda
   bilerek hata koyup testlerin bunu yakalayıp yakalamadığına bakarım (mutation testing).
4. **Hataları saklamam.** Claude'un da benim de hatalarımız aşağıda yazıyor.

## Kim ne yazdı

Kurallara her zaman uyamadım. Takıldığım yerlerde Claude'dan kod istedim. Bunu da açıkça yazıyorum:

| Kısım | Yazan |
|---|---|
| Kalman filtresi, ENU dönüşümü, ilişkilendirme, iz yaşam döngüsü, dead reckoning | Ben. Claude matematiği anlattı. Düz Dünya formülünü Claude satır satır verdi |
| Anormallik kuralları, kapsama haritası, enjeksiyon, metrikler, Isolation Forest özellikleri ve dedektörü | Ben |
| Sentetik iz üretici (`sim/trajectory.py`), replay alarm zamanlaması (`known_at_s`, `session_alarms`) | Ben |
| OpenSky istemcisi, token önbelleği, kayıt ve replay (Aşama 1) | Kodun önemli bir kısmını Claude parça parça verdi. Ben yazıp kontrol sorularıyla anladım. 429 yönetimini tamamen Claude değiştirdi |
| Canlı modda var olan dosyalardaki değişiklikler (sunucu, kayıt, sayfa) | Claude. `Broadcaster`'ı ben yazdım |
| Alarm seviyesi kodu (`severity`) | Claude, benim isteğimle. Seviyelerin bir kısmını ben seçtim |
| Testler | Çoğunu Claude yazdı. Bazılarını ben yazdım. Hepsini mutasyonla kontrol ettik |
| Docker, CI, Leaflet arayüzü, değerlendirme betikleri, sentetik demo üreteci | Claude |
| ADR 0001-0004, mimari dokümanı, README, bu dosyanın derlenmiş hâli | Taslakları Claude yazdı. Ben okuyup sorularla savunabilir hâle getirdim |

## Claude'un yanıldığı yerler

| Hata | Nasıl yakalandı | Sonuç |
|---|---|---|
| Git ayarı için verdiği "örnek" e-posta gerçek bir kullanıcıya aitti | Commit'im GitHub'da tanımadığım birinin adına göründü | Commit'i yeniden yazdım, repoyu yeniden oluşturdum (aşağıdaki hikâye) |
| Belgede "boş olabilir" yazan alanı "boş olur" diye okudu | Gerçek veride konumların %18'i boş değil ama eskiydi | Yorum düzeltildi. Varsayımı gerçek veriyle sınamak gerekiyor |
| README taslağına tek sorgudan tahmin ettiği sayıları yazdı | Bütün kayıttan yeniden hesapladık (%18 değil %19.6) | README'ye sadece hesaplanmış sayılar giriyor |
| PowerShell 5.1'de çalışmayan `&&` zincirleri verdi | Komutların hiçbiri çalışmadı | Komutlar artık satır satır |
| Sinyal kaybı kodu boş irtifada çöküyordu | Kendi deneme kaydında bu durum hiç yoktu, incelemede çıktı | `pd.notna` ve bir test eklendi |
| Histerezis hatası için yazdığı ilk regresyon testleri hatayı yeniden üretmiyordu | Testler düzeltme olmadan da geçiyordu | Hatayı tetikleyen zamanlamalar arama yapılarak bulundu |
| Değerlendirme betiğinde dört deney hatası (kutudan çıkan uçak, yanlış başlangıç, kaydın sonuna taşan sessizlik, kural ve model için farklı enjeksiyonlar) | Kaçırmaları tek tek inceledik | Bunlar kuralın değil deneyin hatasıydı. Düzeltilince kaçırmaların hepsi kör karede çıktı |
| Isolation Forest'ın 900°'lik turu aykırı bulacağını varsaydı | 4 testi kırıldı | Bulgu oldu: model eğitim aralığının dışını ayırt edemiyor |
| docker-compose'daki canlı servis, kimlik dosyası yoksa boş bir `credentials.json` klasörü oluşturuyordu | Temiz bir klasörde denedim | Docker'ı sadece demo için kullanma kararı aldım |
| Haritada squawk'un görüneceğini söyledi, demoda da "veri: OpenSky" yazıyordu | Ekranda kontrol ettim | Veri kaynağı satırı moda göre değişiyor |
| Verdiği bir dosyayı lint'ten geçirmemişti (102 karakterlik satır) | `ruff check` | Artık önce Claude kendi tarafında `ruff` ve `pytest` çalıştırıyor |
| Bir kontrol sorusunun örneği yanlıştı (`axis=0` ile `axis=1` aynı sonucu veriyordu) | Cevabı hesaplayınca fark ettim | Testi farkı gösteren bir örnekle yazdık |

## Kayıt

| Tarih | Görev | Claude'dan ne istedim | Ne verdi | Nasıl doğruladım | Claude nerede yanıldı / ben ne değiştirdim |
|---|---|---|---|---|---|
| **Aşama 0-1** | | | | | |
| 2026-12-22 | Git, `.gitignore`, `pyproject.toml`, CI | Kurulum adımları ve gerekçeleri | Dosyalar ve satır satır açıklamalar | `git check-ignore`, yerelde ruff/pytest, Actions'ta yeşil | Örnek e-posta hatası (yukarıda). Ben `.venv/` yerine `..venv/`, `tests` yerine `test` yazmıştım |
| 2026-12-22 | OAuth2 ve kimlik bilgisi okuyucu | Akışın anlatımı | Uzun bir anlatım, sonra küçük denemeler | Token aldım, kredinin sorgu başına 3 azaldığını gördüm. Secret'ın `repr`'de görünmediğini test ettim | İlk anlatım çok uzundu, anlamadım. Küçük parçalara bölünce anladım |
| 2026-12-22 | `TokenProvider` ve `OpenSkyClient` | Kod ve testler, parça parça | Token önbelleği, 401'de bir kez tekrar, 429'da özel hata, ağ hatasında 1-2-4 sn backoff | Sahte sunucu ve sahte saatle internetsiz testler. Gerçek sunucuda 162 uçak | 429 kısmı bana karışık geldi, Claude yazdı. Benim hatam: 429 kontrolünü `elif` ile yazmıştım, 401'den sonra atlanıyordu. Bunu yakalayan bir test eklendi |
| 2026-12-22 | Veri modeli ve doğrulama | 17 alanlı listeyi birimli yapıya çevirmek | `StateVector`, `split_valid` | Alan sırası belgeyle, değerler birimle kontrol edildi (10 668 m = 35 000 ft) | "Boş olur" varsayımı (yukarıda) |
| 2026-12-22 | Kayıt ve replay | Saklama ve oynatma tasarımı | Parquet parça dosyaları, atomik yazma, hızlandırılmış replay | 1 dakikalık deneme, sonra 1 saatlik kayıt | Ham veriyi ayıklamadan kaydetme kararı benim |
| 2026-12-22 | Çift kayıt hatası | 1 saatlik kaydın kontrolü | Teşhis ve düzeltme | 360 sorguya karşı 341 farklı zaman | Sahte sunucumuz bu durumu taklit etmiyordu. Kayıt artık tekrarı atlıyor, 1080 kredi kurtarıldı |
| **Aşama 2** | | | | | |
| 2026-12-23 | Harita sunucusu ve sayfa | Bağımlılık gerekçesi, sunucuyu küçük parçalarla yazmak. Leaflet iskeleti Claude'un işiydi | `messages.py`, `server.py`, Leaflet sayfası | Gerçek kayıtla 10x replay. Bir XSS denemesi de yapıldı | Sunucuyu ben yazdım, `127.0.0.1` kararı benim. `replayEnded` bayrağının amacını yanlış açıkladım |
| 2026-12-23 | Canlı mod | Doğru yöntemi Claude'un seçmesi | Tek arka plan sorgusu, bütün sekmelere yayın | 3 sekme açıkken 5 dakikada yine 30 sorgu ve 90 kredi | Var olan dosyalardaki değişiklikleri Claude yaptı |
| **Aşama 3** | | | | | |
| 2026-12-23 | WGS84 → ENU | Koordinat sistemlerini sıfırdan öğrenmek | Küçük deneyler, formül, NGA formülleri | Bilinen noktalar. Düz formülün Edirne'de 47 km hata yaptığı ölçüldü | Claude'un bir test tahmini yanlıştı (0.5 m değil 2 m), oranla düzeltildi. Ben eğrilik ile basıklığı karıştırdım |
| 2026-12-23 | Sentetik iz üretici | Gerçek yolu bilinen uçuşlar | Düz, dönüşlü, gürültülü ölçüm | Geometri (yarıçap v/ω), 10 000 ölçümde gürültü istatistiği | Test 1 m'lik sistematik kaymayı yakalayamıyor. Bunu not ettik |
| 2026-12-23 | CV Kalman filtresi | Önce sezgi, sonra matrisler | 1 boyutlu deney, sonra F, H, Q, P, R | RMSE 69 → 39 m (%43). Dönüşte 1 364 m | Q'daki bir işaret hatasını ilk testler yakalamadı, ayrı bir türetme testi eklendi |
| 2026-12-23 | RMSE ve grafikler | Metrik bende, grafikler Claude'da | `position_rmse_m`, değerlendirme betiği | Betik tabloyu yeniden üretiyor. Renkler renk körlüğü testinden geçti | `axis` sorusu hatası (yukarıda) |
| 2026-12-23 | Gating + en yakın komşu | Ölçümü doğru uçağa bağlamak | Mahalanobis kapısı (9.21), açgözlü eşleştirme | 140 × 140 eşleştirme 229 ms | Açgözlü seçimin sınırını bulamadım. Claude anlattı, sınırı belgeleyen bir test yazdık (çözümü GNN) |
| 2026-12-23 | İz yaşam döngüsü ve gerçek kayıt | Takipçiyi gerçek veride ölçmek | Aday/onay/silme, dead reckoning | Uçak başına iz 2.94 → 1.67, saflık %99 | İlk denemede 339 uçak için 4 388 iz açıldı. Sebep konum zamanlarının farklı olmasıydı. Ayarlar sentetikte değil gerçek veride seçildi |
| **Aşama 4** | | | | | |
| 2026-12-25 | Squawk kuralı | Plan ve ilk kural | Geçiş anında tek olay | Gerçek uçağa 7700 eklendi | Boş gelen squawk'un ikinci bir alarm ürettiğini göremedim. Eksik veri "bilmiyorum" demek |
| 2026-12-25 | İrtifa kaybı kuralı | Yöntem ve eşik | 60 sn'de ≥ 1500 m **ve** dikey hız ≤ −15 m/s | Gerçek kayıtta 0 yanlış alarm, 89/89 dalış yakalandı | İlk sürüm 37 yanlış alarm verdi (barometrik sıçrama), ikinci sinyal ekledim |
| 2026-12-25 | Sinyal kaybı kuralı | Kopmaları ölçmek, kuralı yazmak | ≥ 120 sn, ≥ 3000 m, kenardan ≥ 50 km. Geri dönmeyen uçak da dahil | Gerçek kayıtta 95 olay. Çoğu kapsama boşluğu | Claude'un kodu boş irtifada çöküyordu. Geri dönmeyen uçak boşluğunu ben fark ettim |
| 2026-12-25 | Kapsama haritası | Kör bölgeleri öğrenmek | 0.5°'lik kareler, oradaki sessizlik düşük öncelik | İlk yarıdan öğrenilip ikinci yarıda ölçüldü | Ben precision ile recall'u ters söyledim. 30 dakikalık veri harita için az |
| 2026-12-25 | Tur atma kuralı | Dönüşü ölçmek, kuralı yazmak | 5 dk'da ≥ 360°, açı sarmalama | Gerçek kayıtta en büyük dönüş 302°, 0 yanlış alarm | 359° → 0° geçişi 102 kez oluyor. Düz çıkarma sahte tur üretirdi |
| 2026-12-25 | Metrikler ve enjeksiyon | Eşleşme kuralı, enjeksiyon yöntemleri | Uçak + tür + ±300 sn eşleşme. Sessizlik, squawk, dalış ve tur enjeksiyonu | Her fonksiyon mutasyonla test edildi | Bir `break` silinince hiçbir test kırılmadı, üç alarmlı bir test eklendi |
| 2026-12-25 | Değerlendirme ve histerezis | Değerlendirme betiği Claude'da | 6 seed, kural başına 50 enjeksiyon, saat başına yanlış alarm | Kaçırmalar tek tek incelendi | Değerlendirme kurallarımda gerçek bir hata buldu (tek dalışa 2-3 alarm), histerezisle 35 → 0. Claude'un deney hataları (yukarıda) |
| 2026-12-25 | Isolation Forest | scikit-learn onayı, özellikler ve eğitim verisi | Üç özellik, sadece gerçek trafikle eğitim | Eşit yanlış alarm yükünde kurallardan çok daha kötü | Squawk'u özellik yapmanın sızıntı olacağını söyleyemedim |
| **Aşama 5** | | | | | |
| 2026-12-25 | Veri lisansı ve sentetik demo | Docker için örnek kayıt | Şartları ben okudum. Claude sentetik bir üreteç yazdı, içinde benim enjeksiyon fonksiyonlarım kullanılıyor | Kurallarım 4/4 olayı buluyor, 0 yanlış alarm. Repodaki dosya üreteçle eşleşiyor | "Gerçek kimlik yazsak ne olur?" diye itiraz ettim. Cevap: veri sözleşmeyle alındı. Dokümanlardaki 3 kimlik anonimleştirildi (git geçmişinde duruyor) |
| 2026-12-25 | Docker ve CI | `SERBEST:` | `.dockerignore`, Dockerfile, compose, CI'da Docker testi | Image'de gizli dosya yok. Temiz klasörde çalışıyor | Canlı servis sorunu (yukarıda). Container'da sunucuya `--host` gerekiyordu |
| 2026-12-26 | Replay'de alarmlar | Haritada alarmları görmek | Alarmların bilindiği anda gönderilmesi | Sunucu testleri, mutasyonlar | İleri bakma sızıntısını iki yerde buldum: zaman (sinyal kaybı 120 sn sonra bilinir) ve mesaj metni |
| 2026-12-26 | Arayüz, alarm seviyeleri ve onay | Daha kullanışlı, savunmaya uygun bir arayüz | Panel, irtifa skalası, üç seviye (kokpit uyarı standardı), onay | Renkler doğrulayıcı betikle seçildi, headless tarayıcıda ekran görüntüsü alındı | Seviye kodunu Claude yazdı. Alarm başına "Onayla" düğmesini kalabalık buldum, tıklamak onaylasın dedim |
| 2026-12-26 | Mimari dokümanı ve ADR 0002-0004 | Taslakları Claude'dan istedim | İki diyagram, modül tabloları, üç ADR | Her sayı gerçek kayıttan yeniden ölçüldü | Takipçimin haritaya bağlı olmadığını bilmiyordum. Doküman bunu açık madde olarak yazıyor |
| 2026-12-26 | README ve dokümanların temizlenmesi | Açık repo için README, CLAUDE.md ve bu dosyanın derli toplu hâli | Yeni README (demo görüntüsü, 5 dakikada çalıştırma, atıf), kısaltılmış kayıt | Bağlantılar ve sayılar sonuç dosyalarıyla karşılaştırıldı | Kişisel çalışma notlarımı repo dışına taşıdım |

## Mülakatta anlatacağım örnek

**Soru:** "Yapay zekâ araçlarını kullanırken hatalarını nasıl yakalıyorsun?"

- **Durum:** Projenin ilk gününde Claude, Git e-posta ayarı için bana örnek bir adres verdi. Adres gerçek bir adrese
  benziyordu, ben de kopyaladım.
- **Sorun:** Kodu GitHub'a yükleyince commit'imin yanında **tanımadığım birinin adı** göründü. O örnek numara gerçekten
  başka bir kullanıcıya aitmiş.
- **Ne yaptım:** Git'in commit'i hangi e-postaya göre kişiye bağladığını öğrendim. Commit'i doğru e-postayla yeniden
  yazdım (`git commit --amend`, `git push --force-with-lease`). GitHub'ın katkıcı listesi önbellekten geldiği için
  repoyu silip temiz şekilde yeniden yükledim.
- **Öğrendiğim:** Yapay zekânın verdiği **örnek değerler** de bir çıktıdır ve kontrol edilmelidir. O günden beri her
  adımın sonucunu kendim doğruluyorum. Bu dosyayı tutmamın sebebi de bu.
