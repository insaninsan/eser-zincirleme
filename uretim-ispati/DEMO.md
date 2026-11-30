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
- [ ] İnternet gerekmez: imza kütüphanesi projede (`static/vendor/`), her şey bu bilgisayarda çalışır.
- [ ] Bilgisayar şarjlı; uyku modu ve bildirimler kapalı.

## 2. Demodan 15 dakika önce

1. [ ] Açık eski düğüm var mı: `lsof -nP -iTCP:5001 -sTCP:LISTEN` → çıktı boş olmalı. Doluysa o terminalde Ctrl+C.
2. [ ] **Terminal 1, düğüm (demo boyunca açık kalacak, dokunma):**
   ```
   .venv/bin/python node.py --port 5001 --data data/demo.json
   ```
   `Zincir dosyası: … (1 blok yüklendi)` görmelisin. (Temiz bir zincirle başlamak için ayrı dosya: `data/demo.json`.)
3. [ ] **Terminal 2, komutlar için.** Yedek kayıtları önceden yükle (doğrulama sayfasında hazır örnekler olsun):
   ```
   .venv/bin/python demo_scenarios.py --node http://127.0.0.1:5001
   ```
   ⚠️ Bunu yaparsan aynı düğümde 6. bölümdeki adım adım CLI demosunu **yapma**: aynı ev çizimini
   kullandıkları için "1 eser / 2 eser" yerine "3 eser / 4 eser" görünür (provada görüldü).
4. [ ] Tarayıcıda üç sekme aç (**`localhost` değil `127.0.0.1` yaz**):
   - http://127.0.0.1:5001/ (giriş)
   - http://127.0.0.1:5001/canvas (tuval)
   - http://127.0.0.1:5001/verify (doğrulama)
5. [ ] Tuvalde bir çizgi çekip sayfayı yenile (kütüphane yükleniyor mu, imza çalışıyor mu kontrolü; yenileyince yeni eser başlar).
6. [ ] İndirilenler klasörünü Finder'da aç (dosyayı sürüklemek için).

## 3. Demo akışı (yaklaşık 10 dakika)

| # | Ne yapılır | Ne söylenir |
|---|---|---|
| 1 | **Giriş sayfası** | "Bir görselin nasıl üretildiğinin değiştirilemez kaydı. Sistem insan mı yapay zekâ mı diye hüküm vermez; kanıtı gösterir." |
| 2 | **Tuvalde 2-3 dakika çiz.** Sağda "Adımlar" listesi dolsun. | "Her 20 vuruşta ya da 30 saniyede bir tuvalin parmak izi alınıyor, önceki adıma bağlanıp tarayıcıdaki anahtarla imzalanıyor ve zincire yazılıyor. Görüntünün kendisi hiçbir yere gitmiyor." |
| 3 | **"Bitir ve indir"** → `eser-xxxxxxxx.png` iner. | "Mühür son hâli sabitliyor; artık bu esere adım eklenemez. İndirilen dosya, parmak izi alınan dosyanın birebir aynısı." |
| 4 | **Doğrulama sayfasına dosyayı sürükle.** | "KAYIT BULUNDU: üretici, adım sayısı, süre ve zaman çizelgesi. Her adımda iki zaman var: üreticinin beyanı ve bloğun zincire girdiği an. Tuvalde ikisi örtüşüyor." |
| 5 | **Terminal 2:** `.venv/bin/python cli.py record ~/Downloads/eser-xxxxxxxx.png --key baskasi.key` | "Şimdi başka biri aynı dosyayı tek adımda kaydediyor." |
| 6 | **Aynı dosyayı doğrulama sayfasına tekrar sürükle.** | "İki kayıt var: üstte zincire önce giren, dakikalar süren, onlarca adımlı özgün üretim; altta tek adımlı, 0 saniyelik kopya. Kanıtların ağırlığı aynı değil." |
| 7 | *(isteğe bağlı)* `samples/senaryolar/3_sikistirilmis.jpg`'yi sürükle | "Tam kopya değilse görsel benzerlikle (pHash ve yapay sinir ağı) bulunuyor, ama 'tam kopya DEĞİL' diye ayrı gösteriliyor." |
| 8 | *(isteğe bağlı)* Terminal 2'de `demo_scenarios.py` çıktısındaki SENARYO 4'ü göster | "Geçmişe sahte adım ekleme denemeleri reddediliyor; zamanı değiştirilmiş daha uzun bir zincir bile kabul edilmiyor." |

> İpucu: `xxxxxxxx` kısmını tuvaldeki "Eser" kimliğinin ilk 8 karakteri olarak tuvalin altındaki "İndirilen dosya" yazısında görebilirsin. Terminalde `~/Downloads/eser-` yazıp Tab'a basmak da yeterli.

## 4. Muhtemel sorular (kısa cevaplar; ayrıntılar NOTLAR.md'de)

- **"Yapay zekâ bu tuvalde çizemez mi?"** Çizebilir; testlerde bir yapay zekâ çizdi. Sistem insanlığı değil, **öncelik, süreç ve bütünlüğü** kanıtlıyor. Geriye tarih atılamaz, başkasının kaydı sahiplenilemez. (NOTLAR: "Tehdit modeli ve sınırlar")
- **"Kopyacı görseli döndürür ya da kırparsa?"** 90° dönüş ve aynalama pHash ile, kırpma ve küçük açılar yapay sinir ağı (SSCD) ile bulunuyor; ölçüm tabloları NOTLAR'da. Sınır: aynı kompozisyondaki farklı çizimler SSCD'de karışabiliyor, bu yüzden "olabilir" diye gösteriliyor.
- **"Zaman damgasına neden güvenelim?"** Adım zamanı üreticinin beyanı; ama blok zamanı kaydın **en geç** ne zaman var olduğunu gösteriyor ve sonradan değiştirilemiyor.
- **"Neden blockchain, neden veritabanı değil?"** Kayıtlar imzalı ve zincirli; düğüm çalıştıran kimse geçmişi sessizce değiştiremez (senaryo 4d). Merkezi bir veritabanında bunu yöneticiye güvenerek kabul etmek gerekirdi.
- **"Görüntüler nerede saklanıyor?"** Hiçbir yerde. Zincirde sadece parmak izleri, imzalar ve zamanlar var.

## 5. Sorun olursa

| Belirti | Çözüm |
|---|---|
| `Address already in use` | Eski düğüm açık: `lsof -nP -iTCP:5001 -sTCP:LISTEN` ile PID'i bul, o terminalde Ctrl+C (ya da `kill <PID>`). |
| Düğüm açılmıyor: `zincir doğrulamadan geçmedi` / `zorluk … ile kaydedilmiş` | Başka dosyayla başlat: `--data data/demo2.json`. |
| Durum satırında "Adım kaydedilemedi … 5 sn sonra yeniden denenecek" | Düğüm erişilemiyor: Terminal 1 açık mı? Düğüm geri gelince adım kendiliğinden kaydedilir (provada 3 sn). |
| Tuvalde çizgi var ama hiç adım yok, "Kayıt" panelinde üretici "…" | Sayfanın betikleri yüklenemedi. Tarayıcıyı yenile (adres `127.0.0.1:5001/canvas` mı?); düzelmezse **yedek plana** geç. |
| Doğrulamada "KAYIT YOK" ama dosya tuvalden indi | Doğru düğüm mü (adres çubuğu 5001)? Dosya yeniden kaydedilmiş/düzenlenmiş olabilir (tam hash tek baytta bozulur). |
| Düğüm yanlışlıkla kapandı | Aynı komutla yeniden başlat: kayıtlar `data/demo.json`'dan geri yüklenir. |

## 6. Yedek plan: komut satırı demosu

**En kolayı** (kendi temiz düğümünü açar, açık düğüm gerekmez, ~5 sn):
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
