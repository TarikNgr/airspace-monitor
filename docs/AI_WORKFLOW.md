# Yapay Zekâ Kullanım Kaydı

Bu projede Claude Code'u (yapay zekâ kodlama asistanı) kullanıyorum. Bu dosya, onu **nasıl yönettiğimin** kaydıdır:
ondan ne istedim, ne verdi, verdiğini nasıl kontrol ettim ve nerede yanıldı.

## Kurallarım

1. **Çekirdek kodu ben yazarım.** Kalman filtresi, koordinat dönüşümleri, veri ilişkilendirme, anomali tespiti ve
   metrikler benim kodumdur. Claude bu kısımlarda sadece açıklar, ipucu verir ve kodumu inceler.
2. **Kurulum işlerinde hız kazanırım.** `.gitignore`, `pyproject.toml`, CI gibi standart dosyaları Claude'dan
   gerekçeleriyle birlikte alırım, ama her satırın ne işe yaradığını öğrenip kendim yazarım.
3. **Hiçbir çıktıya körü körüne güvenmem.** Her adımı bir komutla, bir testle ya da GitHub'da gözümle doğrularım.
4. **Claude'un hatalarını saklamam.** Aşağıdaki tabloda açıkça yazar.

## Kayıt

| Tarih | Görev | Claude'dan ne istedim | Ne verdi | Nasıl doğruladım | Claude nerede yanıldı / ben ne değiştirdim |
|---|---|---|---|---|---|
| 2026-12-22 | Git kurulumu ve ilk push | Adım adım git ayarları ve GitHub'a yükleme | Komutlar ve açıklamaları | Commit'in GitHub'da kimin adına göründüğüne baktım | **Claude yanıldı:** Örnek e-posta olarak gerçek görünen bir adres (`123456789+...`) verdi. Ben kopyaladım ve commit'im başka bir GitHub kullanıcısının adına göründü. Commit'i doğru e-postayla yeniden yazdım ve repoyu yeniden oluşturdum. |
| 2026-12-22 | `.gitignore` | Hangi dosyaların repoya girmemesi gerektiği | Dosya içeriği ve her satırın gerekçesi | `git status` ve `git check-ignore` ile gizli dosyaların gerçekten dışarıda kaldığını kontrol ettim | Ben `.venv/` yerine `..venv/` yazmıştım. Claude incelemede yakaladı. |
| 2026-12-22 | `pyproject.toml` ve ilk test | Proje ayar dosyası ve çalıştığını kanıtlayan basit bir test | Ayar dosyası ve "smoke test" | Kendi bilgisayarımda kurdum, ruff ve pytest çalıştırdım | Test klasörüne `tests` yerine `test` adını vermiştim. pytest'in verdiği uyarıdan fark edip düzelttim. |
| 2026-12-22 | GitHub Actions (CI) | Her push'ta otomatik test | Workflow dosyası | GitHub Actions'da yeşil sonucu gördüm | Claude'un belge aracı çalışmadı. Kullandığımız sürümleri doğrudan GitHub'daki sürüm etiketlerinden kontrol ettik. |
| 2026-12-22 | OAuth2'yi anlamak ve ilk API çağrısı | OAuth2 client credentials akışını açıklaması | Önce uzun bir teorik anlatım, sonra adım adım PowerShell ve Python denemesi | Token'ı aldım (1800 sn), 183 uçak çektim, kredinin sorgu başına tam 3 azaldığını gördüm | **Claude'un ilk anlatımı işe yaramadı:** Çok uzundu, hiçbir şey anlamadım. Ona söyledim, konuyu küçük parçalara böldü. Her parçayı kendim çalıştırıp sonucu görünce anladım. Bilerek `json=` gönderip 400 hatasını kendim gördüm. |
| 2026-12-22 | Kimlik bilgisi okuyucu (`load_credentials`) ve testleri | Tasarım kararları ve takıldığım yerde kodun tamamı | `ClientCredentials` dataclass'ı, 4 test (pytest `tmp_path` ve `pytest.raises` ile) | `pytest -v` ile 5 test geçti. Secret'ın `repr` içinde görünmediğini bir testle kanıtladım. | Fonksiyonun içini ilk denemede boş bıraktım, ipucuyla yazdım. Claude dosyayı okurken `encoding="utf-8"` eksikliğini yakaladı, çünkü Türkçe Windows ile Linux dosyayı farklı okuyabilir. Secret'ı loglardan saklamak için `field(repr=False)` kullanmayı öğrendim. |
| 2026-12-22 | `TokenProvider` (token önbelleği ve yenileme) ve testleri | Tasarım kararları ve kodun tamamı | Sınıf (60 sn güvenlik payı, `invalidate()`) ve 6 test (sahte sunucu `MockTransport`, sahte saat `FakeClock`) | 30 dakikalık davranışı internetsiz, milisaniyede test ettim. Gerçek sunucuda token'ın yeniden kullanıldığını da gördüm. Toplam 11 test geçiyor. | Claude testleri bana vermeden önce kendi tarafında çalıştırıp doğruladı. İki kontrol sorusunu yanlış cevapladım: `time.monotonic` neden parantezsiz yazılır ve saat neden istekten **önce** okunur. Doğrusunu öğrendim: fonksiyonun kendisini vermek ve "fail-safe", yani emin değilsen güvenli tarafta hata yap. |
| 2026-12-22 | `OpenSkyClient` (uçak verisi, 401 ve 429 yönetimi) | Parça parça kod ve testler | `/states/all` çağrısı ve kredi logu, 401'de bir kez tekrar deneme, 429'da bekleme süresini taşıyan özel hata. Toplam 21 test. | Gerçek sunucuda 162 uçak çektim ve kredi logunu gördüm. Testler sahte sunucuyla internetsiz çalışıyor. | **Parça C'de (429) kod bana çok karıştı ve değişikliği Claude'a yaptırdım.** Claude 429 kuralını önce OpenSky belgesinden doğruladı, kodu bana vermeden önce kendi tarafında test etti. Öğrendiğim: 429'da token yenilemek işe yaramaz (bunu bir test kanıtlıyor). Kredi saatler sonra yenilendiği için program beklemiyor, ne yapılacağına çağıran kod karar veriyor. |
| 2026-12-22 | `OpenSkyClient` düzeltme ve ağ hatası yönetimi | Kodumu kontrol edip düzeltmesi, sonra ağ hatalarında tekrar deneme | `elif` hatasının düzeltmesi ve bunu yakalayan bir test. Ağ hatası ve 5xx'te 1, 2, 4 sn bekleyerek 3 tekrar deneme. 4 yeni test, toplam 26. | Claude yeni testi kasıtlı olarak bozuk `elif` versiyonuna karşı da çalıştırdı, test orada kırıldı. Yani test gerçekten hatayı yakalıyor. Bekleme fonksiyonu dışarıdan verildiği için testler hiç beklemiyor. | **Ben bir hata yaptım:** 429 kontrolünü `elif` ile yazdım. 401'den sonra 429 gelirse bu kontrol atlanıyordu. Ayrıca VS Code'da kaydedilmemiş dosyamı kaydedince Claude'un değişiklikleri silindi. Öğrendiğim: Claude bir dosyayı değiştirince önce editördeki eski halini kaydetmeyeceğim. |
| 2026-12-22 | Veri modeli (`StateVector`) ve veri doğrulama | OpenSky'ın 17 elemanlı ham listesini adlı ve birimli bir yapıya çevirmek, kullanılamaz ölçümleri ayıklamak | `parse_state()`, `reject_reason()`, `split_valid()` ve 10 test | Alan sırasını OpenSky belgesinden doğruladık. Gerçek sorguda 151 uçaktan 114'ü geçerli çıktı (28'inin konumu eski, 9'u yerde). Değerlerin gerçekçi olduğunu da kontrol ettim: 10668 m = 35.000 ft, 278 m/s ≈ 542 knot. | **Claude yanıldı:** Kod yorumuna "OpenSky 15 sn'den eski konumu zaten boş gönderir" yazdı. Gerçek veri bunu çürüttü, uçakların %18'inin konumu boş değildi ama eskiydi. Belgede "boş olabilir" yazıyordu, Claude bunu "boş olur" diye okumuş. Yorum düzeltildi. Öğrendiğim: Belgeyi okumak yetmez, varsayımı gerçek veriyle sınamak gerekir. |
| 2026-12-22 | Kayıt (Parquet) ve replay aracı | Kaydı nasıl saklayacağımız ve tekrar oynatacağımız. Kod ve testler. | `storage.py` (parça dosyaları, atomik yazma), `record.py` (10 sn'de bir sorgu, 5 dakikada bir parça), `replay.py` (gerçek zamanlı ya da hızlandırılmış). 15 yeni test, toplam 51. | Önce 1 dakikalık deneme kaydı aldım: sorgular tam 10 sn arayla atıldı, her sorgu 3 kredi harcadı, dosya 41 KB çıktı. Replay bu kaydı hatasız oynattı. Sonra 1 saatlik asıl kaydı başlattım. | Claude her dosyayı bana vermeden önce geçici bir klasörde ve gerçek veriyle denedi. Benim yaptığım tasarım kararları: ham veriyi ayıklamadan kaydetmek (kredi geri gelmez, ayıklama kuralı sonra değişebilir) ve tek büyük dosya yerine parça dosyaları (program çökerse en fazla 5 dakika kaybolur). **Gerçek veriden öğrendiğim:** OpenSky'ın cevaptaki zamanı bizim sorgu zamanımızla aynı değil, 2 ile 18 sn arasında değişiyor. Takip algoritması her uçağın kendi konum zamanını kullanmalı. |
| 2026-12-22 | 1 saatlik kaydın kontrolü: çift kayıt hatası | Kaydı kontrol edip Aşama 1'i kapatmak | Kayıt istatistikleri, hatanın teşhisi ve düzeltmesi (2 yeni test, toplam 53) | 360 sorgu atmıştık ama kayıtta sadece 341 farklı zaman vardı. Saydık: 19 anda her uçak iki kez kaydedilmişti, replay o anlarda ~140 yerine ~270 uçak gösteriyordu. | **Testlerimiz bunu yakalamadı**, çünkü sahte sunucumuz her seferinde farklı zaman döndürüyordu. Gerçek OpenSky ise veriyi güncellemediğinde aynı cevabı tekrar veriyor. Kayıt programı artık tekrarı atlıyor, replay de eski kayıttaki çiftleri temizliyor. Böylece 1080 krediyi yeniden harcamadan kaydı kurtardım. Öğrendiğim: Sahte sunucu sadece benim aklıma gelen durumları taklit eder. Gerçek veriyi mutlaka sayılarla kontrol etmek gerekir. |
| 2026-12-22 | HTTP kütüphanesi seçimi | `requests` mi `httpx` mi? | Karşılaştırma tablosu, önerisi `httpx` | Gerekçeyi kendim değerlendirdim, onaylayınca eklendi | Kararı ben verdim. `httpx`'i timeout'u varsayılan olarak açık olduğu ve internetsiz test aracı içerdiği için seçtim. |

## Mülakatta anlatacağım örnek

**Soru:** "Yapay zekâ araçlarını kullanırken hatalarını nasıl yakalıyorsun?"

**Cevabım (kısa hikâye):**

- **Durum:** Projenin ilk gününde Claude bana Git e-posta ayarı için örnek bir adres verdi. Adres gerçek bir adrese
  benziyordu, ben de kopyaladım.
- **Sorun:** Kodu GitHub'a yükleyince commit'imin yanında **tanımadığım birinin adı** göründü. O örnek numara gerçekten
  başka bir kullanıcıya aitmiş.
- **Ne yaptım:** Git'in commit'i hangi e-postaya göre kişiye bağladığını öğrendim. Commit'i doğru e-postayla yeniden
  yazdım (`git commit --amend`) ve zorla gönderdim (`git push --force-with-lease`). GitHub'ın katkıcı listesi
  önbellekten geldiği için repoyu silip temiz şekilde yeniden yükledim.
- **Öğrendiğim:** Yapay zekânın verdiği **örnek değerler** de bir çıktıdır ve kontrol edilmelidir. O günden beri
  her adımın sonucunu kendi gözümle doğruluyorum. Bu dosyayı tutmamın sebebi de bu.
