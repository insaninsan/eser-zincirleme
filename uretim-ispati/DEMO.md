# Demo kontrol listesi (çarşamba)

Hedef (CLAUDE.md): tuvalde birkaç dakika çiz → bitir → indirilen dosyayı doğrulama sayfasına yükle →
zaman çizelgesi görünsün. Aynı görselin tek adımda kaydedilmiş hâlini de göster.
Yedek plan: komut satırı demosu.

Bütün komutlar `uretim-ispati` klasöründe çalışır:
```
cd "/Users/earth/Desktop/Dersler/Bitirme Projesi/uretim-ispati"
```

---

## 1. Bir gün önce

- [ ] Testler geçiyor mu: `.venv/bin/pytest -q` → hepsi `passed`
- [ ] SSCD modeli yerinde mi: `ls -l models/` → `sscd_disc_mixup.torchscript.pt` (98.791.638 bayt)
- [ ] Yedek senaryolar çalışıyor mu: `.venv/bin/python demo_scenarios.py` → `ÖZET: S1=✓ S2=✓ S3=✓ S4=✓`
- [ ] İnternet: tuval, imza ve doğrulama internetsiz çalışır (imza kütüphanesi `static/vendor/` altında).
  **Bağımsız zaman** (DigiCert makbuzu) için internet gerekir; dışarı sadece blok hash'i gider.
  İnternet yoksa kayıt yine yapılır, sadece "Bağımsız zaman: YOK" görünür; bağlantı gelince makbuz kendiliğinden alınır.
  Kontrol: `curl -s -o /dev/null -w '%{http_code}\n' http://timestamp.digicert.com` → bir sayı yazmalı (000 ise bağlantı yok).
- [ ] Bilgisayar şarjlı; uyku modu ve bildirimler kapalı.

## 2. Demodan 15 dakika önce

1. [ ] Açık eski düğüm var mı: `lsof -nP -iTCP:5001 -sTCP:LISTEN` → çıktı boş olmalı. Doluysa o terminalde Ctrl+C.
2. [ ] **Terminal 1, düğüm (demo boyunca açık kalacak, dokunma):**
   ```
   .venv/bin/python node.py --port 5001 --data data/demo.json
   ```
   `Zincir dosyası: … (1 blok yüklendi)` ve `Dış zaman damgası: http://timestamp.digicert.com (…)` görmelisin.
   (Temiz bir zincirle başlamak için ayrı dosya: `data/demo.json`.)
3. [ ] **Terminal 2, komutlar için.** Yedek kayıtları önceden yükle (doğrulama sayfasında hazır örnekler olsun):
   ```
   .venv/bin/python demo_scenarios.py --node http://127.0.0.1:5001
   ```
   ⚠️ Bunu yaparsan aynı düğümde 6. bölümdeki adım adım CLI demosunu **yapma**: aynı ev çizimini
   kullandıkları için "1 eser / 2 eser" yerine "3 eser / 4 eser" görünür (provada görüldü).
4. [ ] Tarayıcıda **kontrol merkezini** aç: http://127.0.0.1:5001/ (**`localhost` değil `127.0.0.1` yaz**).
   Her şey üst menüden: Kaydet (Tuval · Dosyalardan · Krita) · Doğrula · Zincir · Deneyler.
   Sağ üstte yeşil nokta ve "N makbuz" görünmeli (düğüm açık, DigiCert'e ulaşılıyor). Krita kartında dört ✓ olmalı.
   İstersen Tuval ve Doğrula'yı ayrı sekmelerde de aç.
5. [ ] Tuvalde bir çizgi çekip sayfayı yenile (kütüphane yükleniyor mu, imza çalışıyor mu kontrolü; yenileyince yeni eser başlar).
6. [ ] İndirilenler klasörünü Finder'da aç (dosyayı sürüklemek için).

## 3. Demo akışı (yaklaşık 10 dakika)

| # | Ne yapılır | Ne söylenir |
|---|---|---|
| 1 | **Kontrol merkezi** (`/`) | "Bir görselin nasıl üretildiğinin değiştirilemez kaydı. Sistem insan mı yapay zekâ mı diye hüküm vermez; kanıtı gösterir. Bütün yollar burada: tarayıcıda çizim, başka programlardan dosya, Krita; doğrulama; zincir; deneyler. Her kartın altında komut satırı karşılığı da var." |
| 2 | **Tuvalde 2-3 dakika çiz.** Sağda "Adımlar" listesi dolsun. | "Her 20 vuruşta ya da 30 saniyede bir tuvalin parmak izi alınıyor, önceki adıma bağlanıp tarayıcıdaki anahtarla imzalanıyor ve zincire yazılıyor. Görüntünün kendisi hiçbir yere gitmiyor." |
| 3 | **"Bitir ve indir"** → `eser-xxxxxxxx.png` iner. Ardından **"Süreç paketini indir (.zip)"** → `surec-xxxxxxxx.zip`. | "Mühür son hâli sabitliyor; artık bu esere adım eklenemez. Ara görüntüler zincire girmedi, sadece parmak izleri girdi; görüntülerin kendisi bu pakette, bende kalıyor." |
| 4 | **Doğrulama sayfasına dosyayı sürükle.** | "KAYIT BULUNDU: üretici, adım sayısı, süre ve zaman çizelgesi. İlk iki zaman (üreticinin beyanı, bloğun zincire girişi) bu sistemin kendi koyduğu zamanlar; onlara tek başına güvenilmez. Üçüncüsü **bağımsız zaman**: her bloğun hash'i DigiCert'e gönderildi, DigiCert 'bu kayıt en geç şu anda vardı' diye imzaladı. Bunu düğüme güvenmeden komut satırında da doğrulayabiliyoruz. Kayıt biçimi **canlı**: her adım çizim sırasında ayrı bir bloğa girdi." |
| 4b | **Süreç paketini (`surec-xxxxxxxx.zip`) doğrulama sayfasına sürükle, "Oynat"a bas.** | "Eserin oluşumu adım adım oynuyor. Her adımın görüntüsü imzalı kayıtla karşılaştırıldı: hepsi ✓. 'Kanıt: düğümsüz doğrulandı' satırına bakın: paketin içinde blokların kendisi ve DigiCert makbuzları var. Bu tarayıcı hiçbir düğüme sormadan imzaları, blokları ve makbuzu DigiCert'in kök sertifikasına kadar doğruladı. Düğüm kapansa ya da kaydı silse bile bu paket kanıt olarak kalır." |
| 4c | *(isteğe bağlı, etkileyici)* **Terminal 2:** `.venv/bin/python cli.py --node http://127.0.0.1:1 verify-package ~/Downloads/surec-xxxxxxxx.zip` | "Düğüm adresi olarak hiçbir şeyin dinlemediği bir adres verdim; doğrulama yine geçiyor: 'DÜĞÜMSÜZ doğrulandı'. Kanıt artık sistemin bir sunucusuna bağlı değil, eserin yanında taşınıyor." |
| 5 | **Terminal 2:** `.venv/bin/python cli.py record ~/Downloads/eser-xxxxxxxx.png --key baskasi.key` | "Şimdi başka biri aynı dosyayı tek adımda kaydediyor." |
| 6 | **Aynı dosyayı doğrulama sayfasına tekrar sürükle.** | "İki kayıt var: üstte zincire önce giren, dakikalar süren, onlarca adımlı özgün üretim; altta tek adımlı, 0 saniyelik kopya (kayıt biçimi: **tek adım**). Kanıtların ağırlığı aynı değil." |
| 6b | *(isteğe bağlı)* `samples/senaryolar/1_surec.zip`'yi sürükle | "Komut satırıyla kaydedilmiş 6 adımlı ev çizimi: süreç paketi her iki yoldan da aynı biçimde." |
| 7 | *(isteğe bağlı)* `samples/senaryolar/3_sikistirilmis.jpg`'yi sürükle | "Tam kopya değilse görsel benzerlikle (pHash ve yapay sinir ağı) bulunuyor, ama 'tam kopya DEĞİL' diye ayrı gösteriliyor." |
| 8 | *(isteğe bağlı)* Terminal 2'de `demo_scenarios.py` çıktısındaki SENARYO 4'ü göster | "Geçmişe sahte adım ekleme denemeleri reddediliyor; zamanı değiştirilmiş daha uzun bir zincir bile kabul edilmiyor." |

> İpucu: `xxxxxxxx` kısmını tuvaldeki "Eser" kimliğinin ilk 8 karakteri olarak tuvalin altındaki "İndirilen dosya" yazısında görebilirsin. Terminalde `~/Downloads/eser-` yazıp Tab'a basmak da yeterli.

### İsteğe bağlı: Krita eklentisi (Krita kuruluysa)

1. Bu bilgisayarda hazır: Krita 5.3.5 kurulu, eklenti kurulu ve etkin (1 Aralık'ta gerçek Krita'da denendi: 5 adım, "canlı", paket 5/5 ✓). Eklenti kodu değişirse yeniden kur: `sh krita_eklenti/kur.sh` ve Krita'yı yeniden başlat. Panel: **Ayarlar > Paneller > Üretim İspatı**. Paneldeki **Düğüm** alanı demo düğümünü göstermeli (`http://127.0.0.1:5001`).
2. Yeni belge → **Kaydı başlat** → çiz. Her 30 saniyede bir, görüntü değiştiyse adım alınır; **Şimdi adım al** ile elle de alınabilir.
3. **Bitir ve PNG kaydet…** → **Süreç paketini kaydet…** → iki dosyayı doğrulama sayfasına sürükle. Araç sütununda `krita`, kayıt biçimi **canlı**.
4. Söylenecek: "Sistem sadece bizim tuvalimize bağlı değil: sanatçının kullandığı gerçek bir çizim programında da aynı kayıt tutuluyor. Krita'nın Kaydet/Dışa aktar'ı yerine panelden kaydetmek gerekiyor, çünkü doğrulanan dosya hash'i alınan dosyanın kendisi."

## 4. Muhtemel sorular (kısa cevaplar; ayrıntılar NOTLAR.md'de)

- **"Yapay zekâ bu tuvalde çizemez mi?"** Çizebilir; testlerde bir yapay zekâ çizdi. Sistem insanlığı değil, **öncelik, süreç ve bütünlüğü** kanıtlıyor. Geriye tarih atılamaz, başkasının kaydı sahiplenilemez. (NOTLAR: "Tehdit modeli ve sınırlar")
- **"Kopyacı görseli döndürür ya da kırparsa?"** 113 gerçek müze eseriyle ölçtük (NOTLAR: "Değerlendirme"): 15 türde kopyanın **%98'i** bulunuyor (90° dönüş ve aynalama pHash ile, kırpma ve küçük açılar yapay sinir ağı SSCD ile). Zayıf noktalar %20 kırpma (%81) ve -8° döndürme (%93). 12.640 farklı eser çiftinde, aynı seri ve üsluptakiler dahil, **hiç yanlış eşleşme yok**. Sadece SSCD ile bulunan sonuç yine de "olabilir" diye gösteriliyor: düz renkli yapay şablonlarda karışma görülmüştü.
- **"Zaman damgasına neden güvenelim?"** Adım zamanına ve blok zamanına **güvenmemelisiniz**: biri üreticinin beyanı, diğerini düğüm koyuyor. Tek düğümde operatör blokları geriye tarihleyip yeniden kazabiliyor (0,11 sn'de denendi). Bu yüzden her blok hash'i **DigiCert'in RFC 3161 zaman damgası otoritesine** gönderiliyor. Gelen imzalı makbuz "bu kayıt **en geç** şu anda vardı" diyor ve herkes OpenSSL ile doğrulayabiliyor. Geriye tarihlenmiş bir zincirde eski makbuzlar yeni hash'lere uymuyor, yeni makbuz ise bugünün tarihini taşıyor. Güvenilen tek taraf DigiCert, o da sadece zaman için. Sınırlar: "en erken" zamanı kanıtlamıyor, silmeyi tek başına engellemiyor. (NOTLAR: "Dış zaman damgası")
- **"DigiCert'e ne gidiyor?"** Sadece blok hash'i (32 bayt). Görüntü, anahtar ya da eser bilgisi gitmiyor; DigiCert neyi damgaladığını bilmiyor.
- **"Neden blockchain, neden veritabanı değil?"** Dürüst cevap üç parça (ayrıntı: NOTLAR, "Neden blockchain?"):
  1. Güvencenin çoğu **imzalardan ve hash zincirinden** geliyor: kayıt içeriği değiştirilemez, başkasının eserine devam edilemez. Bunu imzalı bir veritabanı da yapabilirdi.
  2. **Tek düğümde PoW ek güvence vermiyor;** operatör geçmişi yeniden yazabilir. Konsensüsün anlamı, **birbirinden bağımsız kurumlar** (üniversiteler, galeriler, yarışma jürileri) düğüm çalıştırdığında ortaya çıkıyor: o zaman tek bir operatör geçmişi değiştiremiyor.
  3. Zaman ve öncelik için doğru araç **dış zaman damgası** (RFC 3161 / Bitcoin'e çapalama); bu eklendi (DigiCert). Bu prototip blockchain yığınını baştan yazarak öğrenmek için kuruldu; üretimde kendi PoW'umuz yerine yetkili düğümler (PoA) ya da genel bir zincire çapalama seçilirdi.
- **"Biri hazır bir görsele (ör. yapay zekâ çıktısı) sahte süreç uydurursa?"** Ölçtük (NOTLAR: "Değerlendirme"): 20 adımlık sahte süreç 0,3 saniyede üretiliyor ve sistem kabul ediyor; sistem hüküm vermiyor. Ama adımlar toplu gönderilirse doğrulamada **"Kayıt biçimi: toplu … süre yalnızca beyan"** görünüyor. "Canlı" görünmesi için sahtecinin beyan ettiği süre kadar gerçek zaman harcaması gerekiyor: maliyet insan emeğinden zamana dönüşüyor, sıfırlanmıyor (bir betik bunu yine de yapabilir). Süreç paketi açılırsa "maske ile açma" gibi kaba sahtecilik gözle de fark ediliyor.
- **"Zincirde neden para yok?"** Ara projedeki coin, transfer ve mesaj kaldırıldı: zincir sadece eser kayıtlarını (adım ve mühür) tutuyor. Blok, PoW, imza ve çok düğümlü ağ katmanı duruyor; madenci ödülü yok.
- **"Gerçek sanatçılar sizin tuvalinizde çizmez."** Doğru; bu yüzden bir Krita eklentisi var (yukarıda). Aynı kayıtları tutuyor, aynı doğrulamadan geçiyor. Procreate ve Photoshop gibi kapalı programlar için aynı fikir, eklenti arayüzleri izin verdiği ölçüde uygulanabilir.
- **"Düğüm kapanırsa ya da operatör kaydı silerse?"** Kanıt kaybolmuyor: süreç paketinin içindeki `kanit.json` blokların kendisini ve RFC 3161 makbuzlarını taşıyor. Paket hiçbir düğüme sormadan, tarayıcıda ya da komut satırında doğrulanıyor. Bunu denedik: zinciri sildik, paket yine doğrulandı (NOTLAR: "Taşınabilir kanıt paketi").
- **"Görüntüler nerede saklanıyor?"** Hiçbir yerde. Zincirde sadece parmak izleri, imzalar ve zamanlar var.

## 5. Sorun olursa

| Belirti | Çözüm |
|---|---|
| `Address already in use` | Eski düğüm açık: `lsof -nP -iTCP:5001 -sTCP:LISTEN` ile PID'i bul, o terminalde Ctrl+C (ya da `kill <PID>`). |
| Düğüm açılmıyor: `zincir doğrulamadan geçmedi` / `zorluk … ile kaydedilmiş` | Başka dosyayla başlat: `--data data/demo2.json`. |
| Durum satırında "Adım kaydedilemedi … 5 sn sonra yeniden denenecek" | Düğüm erişilemiyor: Terminal 1 açık mı? Düğüm geri gelince adım kendiliğinden kaydedilir (provada 3 sn). |
| Tuvalde çizgi var ama hiç adım yok, "Kayıt" panelinde üretici "…" | Sayfanın betikleri yüklenemedi. Tarayıcıyı yenile (adres `127.0.0.1:5001/canvas` mı?); düzelmezse **yedek plana** geç. |
| Doğrulamada "KAYIT YOK" ama dosya tuvalden indi | Doğru düğüm mü (adres çubuğu 5001)? Dosya yeniden kaydedilmiş/düzenlenmiş olabilir (tam hash tek baytta bozulur). |
| Doğrulamada "Bağımsız zaman: YOK" | Makbuz henüz alınmadı ya da internet yok (Terminal 1'de "UYARI: dış zaman damgası alınamadı"). Düğüm 30 sn'de bir yeniden dener; bağlantı gelince birkaç saniye bekleyip doğrulamayı tekrarla. Demo bunsuz da yürür: "internet olmadığı için bağımsız zaman yok, gelince otomatik alınır" de. |
| Düğüm yanlışlıkla kapandı | Aynı komutla yeniden başlat: kayıtlar `data/demo.json`'dan geri yüklenir. |

## 6. Yedek plan: komut satırı demosu

**Panelden:** Kontrol merkezi > **Deneyler** > "Dört demo senaryosu" > **Çalıştır** (~10 sn; demo zincirine dokunmaz). Aynı sayfada üç düğümlü ağ ve sahtecilik deneyi de var.

**Terminalden en kolayı** (kendi temiz düğümünü açar, açık düğüm gerekmez, ~5 sn):
```
.venv/bin/python demo_scenarios.py
```
Dört senaryoyu çıktısıyla gösterir: çok adımlı eser, tek adımlı kopya, sıkıştırılmış kopya, geçmişe sahte adım.

**Adım adım** (temiz bir düğümde: Terminal 1'deki düğümü Ctrl+C ile kapatıp
`.venv/bin/python node.py --port 5001 --data data/yedek.json` ile aç), Terminal 2'de:
```
.venv/bin/python make_sample.py
.venv/bin/python cli.py record samples/cizim
.venv/bin/python cli.py verify samples/cizim/adim_06.png      # KAYIT BULUNDU: 6 adım, zaman çizelgesi
.venv/bin/python cli.py record samples/cizim/adim_06.png --key baskasi.key
.venv/bin/python cli.py verify samples/cizim/adim_06.png      # iki eser: 6 adımlı özgün + tek adımlı kopya
.venv/bin/python cli.py verify samples/cizim_1piksel.png      # tam kopya değil → algısal eşleşme
```

## 7. Demodan sonra

- Terminal 1'de Ctrl+C. Kayıtlar `data/demo.json`'da kalır.
