# Üretim İspatı — Notlar

Konuya göre düzenlendi; her bölüm sistemin **bugünkü** hâlini anlatır. Nasıl bu hâle gelindiği
"Kararlar ve dersler" bölümünde ve git geçmişinde (`git log`). Eski, zaman sırasıyla yazılmış uzun
sürüm: `git show c01c7d7:uretim-ispati/NOTLAR.md`. Demo akışı ve jüri soruları: `DEMO.md`.

---

## 1. Bir bakışta

Bir görsel üretilirken belli aralıklarla anlık hâlinin parmak izi (SHA-256) alınır, bir önceki adıma
bağlanır, üreticinin anahtarıyla imzalanır ve zincire yazılır. Zincirin blokları bağımsız bir zaman
damgası otoritesine (DigiCert, RFC 3161) çapalanır. Doğrulayan bir dosya ya da süreç paketi yükler ve
eserin üretim zaman çizelgesini görür.

| Sistem kanıtlar | Sistem kanıtlamaz |
|---|---|
| Bu kayıtlar şu anahtarla imzalandı; içerikleri sonradan değişmedi | Tuvalin başında bir insanın mı, bir programın mı oturduğunu |
| Adımlar bu sırayla, birbirine bağlı; araya adım sokulamaz, başkası esere devam edemez | Kaydın **en erken** ne zaman var olduğunu |
| Kayıt **en geç** DigiCert makbuzundaki anda vardı | Adım zamanlarını (onlar üreticinin beyanı) |
| Adımlar üretim sırasında mı (canlı), sonradan toplu mu kaydedildi | Üreticinin gerçek kimliğini |

**Doğru iddia:** "Sistem, bir görselin kim tarafından, ne zamandan beri ve hangi süreçten geçerek
üretildiğine dair imzalı, zamanı dışarıdan kanıtlanmış ve kurcalanması fark edilen bir kayıt tutar.
İnsan mı yapay zekâ mı diye hüküm vermez; kanıtı gösterir."

---

## 2. Sistemin haritası

```
 KAYDET                          ZİNCİR                         ZAMAN
 Tuval (web) ─┐                 ┌──────────────────────┐        ┌──────────────────┐
 Dosyalardan ─┼─ imzalı adım ──▶│ Düğüm: blok + PoW    │─ blok ▶│ DigiCert RFC 3161 │
 Krita        │   ve mühür      │ (diskte, doğrulanmış)│  hash'i│ imzalı makbuz     │
 CLI record ──┘                 └──────────┬───────────┘        └────────┬─────────┘
                                           │ /proof: bloklar + makbuzlar  │
                                           ▼                              │
 ÜRETİCİDE: süreç paketi (.zip) = ara görüntüler + kanit.json ◀───────────┘
                                           │
 DOĞRULA: tarayıcı (/verify) ya da CLI ◀───┘  (kanıtlı pakette hiçbir düğüme sorulmaz)
```

**Tek web paneli:** `python node.py` → http://127.0.0.1:5001/ (kontrol merkezi). Her sayfada aynı menü:
Kontrol Merkezi · Kaydet (Tuval · Dosyalardan · Krita) · Doğrula · Zincir · Deneyler. Her kartın
altında o işin komut satırı karşılığı yazar.

---

## 3. Veri modeli ve kurallar

Zincirde sadece iki kayıt türü var (ara projedeki coin, transfer ve mesaj kaldırıldı):

- **step** (eserin ara hâli): `work_id, step_no, prev_step_hash, snapshot_hash, tool, timestamp, creator_pubkey, signature`
- **seal** (bitmiş eser): `work_id, final_hash, perceptual_hash, embedding, step_count, first_step_at, last_step_hash, timestamp, creator_pubkey, signature`

**Kimlik ve imza:**
- `tx_id` = imza hariç bütün alanların (`type` dahil) `json.dumps(sort_keys=True)` metninin SHA-256'sı.
- İmza = secp256k1 ECDSA, imzalanan özet `sha256(tx_id)`.
- `type` imzanın içinde: bir step'in imzası seal olarak kullanılamaz.
- `prev_step_hash` = önceki **kaydın** `tx_id`'si (görüntünün hash'i değil). Geçmiş bir adımın zamanı ya da aracı değişirse sonraki bağ kopar.

**Zincir kuralları** (`blockchain._apply_step` / `_apply_seal`; blok, ağdan gelen zincir, diskten yüklenen
dosya, bekleme listesi ve taşınabilir kanıt hep bu iki fonksiyondan geçer):
1. Yeni eser 1. adımla başlar; `step_no` sıradaki numara olmalı.
2. `prev_step_hash` son adımın `tx_id`'sine eşit olmalı.
3. Eserin bütün kayıtlarında üretici aynı olmalı (başkası devam edemez).
4. Zaman geriye gidemez.
5. Mühürden sonra adım eklenemez; eser ikinci kez mühürlenemez.
6. Mühürdeki `step_count`, `last_step_hash`, `first_step_at` zincirdeki kayıtlarla tutmalı.
7. Tekrar gönderilen kayıt (replay) bu kurallara zaten çarpar; ayrıca izlenmez.

**Blok:** `index, timestamp, transactions, previous_hash, nonce`; hash = `content_json()` metninin
SHA-256'sı. Madenci ödülü yok; bekleyen kayıt yoksa boş blok kazılabilir. Zorluk varsayılanı 4.

**Bilinçli kararlar:** `final_hash` son adımla aynı olmak zorunda değil. `work_id` istemcinin ürettiği
UUID; çakışma zararsız (başkası devam edemez). Ücret yok (gerçek ağda spam'e açık).

---

## 4. Dosya haritası

Kod: ~6.000 satır (testler hariç). Testler: 18 dosyada 229 test.

**Zincir çekirdeği** (ara projeden; coin çıkarıldı, gerisi korundu)

| Dosya | Ne yapar | Ana parçalar |
|---|---|---|
| `block.py` | Blok ve hash'i | `content_json()`, `compute_hash()` |
| `miner.py` | İş ispatı | `proof_of_work()`, `mine_block()` |
| `wallet.py` | Anahtar çifti, adres | `Wallet`, `address_from_public_key()`, `load_or_create()` |
| `proof.py` | Kayıt türleri | `Step`, `Seal`, `_SignedRecord` (tx_id, imza, alan kontrolü), `tx_from_dict()` |
| `blockchain.py` | Kurallar ve sorgular | `_apply_step/_apply_seal`, `add_block`, `is_valid`, `replace_chain` (en uzun geçerli zincir), `add_transaction`, `get_work`, `find_by_hash`, `find_similar` |
| `storage.py` | Diske yazma | `save_chain` (atomik), `load_chain` (baştan doğrular), `load_anchors`; dosya biçimi 2 |

**Zaman, kanıt ve paket**

| Dosya | Ne yapar | Ana parçalar |
|---|---|---|
| `timestamping.py` | RFC 3161 | `request_token`, `verify_token` (OpenSSL + certifi), `timestamp_block`, `anchor_bounds` (her blok için onu kapsayan en erken makbuz) |
| `kanit.py` | Taşınabilir kanıt | `build_proof` (düğüm), `verify_proof` (düğümsüz) |
| `recording.py` | Kayıt biçimi | `recording_mode` (tek adım / toplu / kısmen canlı / canlı), `recording_for_work` |
| `package.py` | Süreç paketi (zip) | `build_package`, `read_package`, `check_package` |

**Benzerlik:** `perceptual.py` (pHash, 8 yön, `MAX_DISTANCE = 10`), `embedding.py` (SSCD gömmesi, 512 × int8,
`MIN_SIMILARITY = 0.65`; model `models/` altında, git dışı).

**Düğüm ve panel:**
- `node.py`: Flask düğümü.
  - Seçenekler: `--port --difficulty --data --memory --tsa --no-timestamp`.
  - Arka plan işçisi her yeni zincir ucunu DigiCert'e çapalar.
  - Uç noktalar:
    - Sayfalar: `/ /canvas /kaydet /verify /dugum /deneyler`.
    - Kayıt ve kazma: `/transactions /transactions/pending /mine`.
    - Ağ: `/chain /peers /resolve`.
    - Sorgu: `/lookup/<hash> /lookup_similar /work/<id> /proof/<id> /anchors`.
    - Benzerlik: `/fingerprint /phash /lookup_phash/<phash>`.
    - Panel: `/api/durum /api/krita /api/krita/kur /api/is /api/is/<ad>`.
- `panel.py`: kontrol merkezinin arka ucu. `JOBS` (panelden çalıştırılabilen **sabit** betik listesi), `JobRunner`, `krita_status`, `install_krita_plugin`. Betik çalıştıran ve dosya yazan uç noktalar sadece 127.0.0.1'den.

**Komut satırı (`cli.py`):** `record <klasör|dosya> [--package surec.zip] [--key] [--tool]`, `verify <dosya>`,
`verify-package <zip>` (kanıtlıysa düğümsüz), `update-package <zip>`; `--node`, `--tsa-ca`. CLI zinciri ve
makbuzları indirip **kendisi** doğrular.

**Web (`static/`):**
- **Sayfalar:**
  - `home.html`: kontrol merkezi.
  - `canvas.html`: tuval; 20 vuruşta ya da 30 sn'de bir adım; touchpad modu var.
  - `kaydet.html`: dosyalardan kaydetme; `record`'un web karşılığı.
  - `verify.html`: doğrulama, oynatıcı, kanıt yenileme.
  - `dugum.html`: bloklar, makbuzlar, kazma, ağ.
  - `deneyler.html`: deneyleri çalıştırma.
- **Ortak modüller:**
  - `nav.js`: menü.
  - `proof.js`: Python'la birebir JSON, imza, cüzdan.
  - `paket.js`: paket kurma, kanıt alma.
  - `zip.js`: sıkıştırmasız zip.
  - `kanit.js`: tarayıcıda düğümsüz doğrulama, RFC 3161 dahil.
  - `vendor/`: noble-secp256k1; internet gerekmez.

**Krita (`krita_eklenti/`):**
- `uretim_ispati/kayit.py`: imza, düğüm, paket; Krita ve Qt'den bağımsız.
- `kontrol.py`: tek arka plan işçisi.
- `docker.py`: ince Krita paneli.
- `vendor/`: ecdsa ve six, Krita'nın Python'unda yok.
- `kur.sh`: kurulum.

**Betikler:** `demo_scenarios.py` (4 senaryo), `demo.py` (3 düğümlü ağ, boş portlarda), `make_sample.py`
(örnek ev çizimi), `eval_data.py` + `eval_perceptual.py` (gerçek eserlerle ölçüm), `eval_forgery.py`
(sahtecilik deneyi), `bench_perceptual.py`, `bench_difficulty.py`.

**Testler:** kurallar (`test_proof` 34), algısal (25), zaman damgası (17), panel (15), saklama (14),
paket (14), CLI (14), kanıt (13), ağ (11), Krita (11), SSCD (11), tarayıcı doğrulayıcısı Node.js ile
(`test_kanit_js` 9), web (8), PoW (8), konsensüs (8), blok (8), kayıt biçimi (7), senaryolar (2).
Testler gerçek DigiCert'e gitmez: `tests/helpers.py`'deki `LocalTSA` kendi kök sertifikasıyla sahte bir
otorite kurar; gerçek bir DigiCert makbuzu `tests/fixtures/` altında.

---

## 5. Güven modeli

**Üç zaman var, sadece biri kanıt:**

| Zaman | Kim koyar | Değeri |
|---|---|---|
| Adım zamanı (`timestamp`) | Üretici | Beyan |
| Blok zamanı | Düğüm | Tek düğümde operatöre güven: geriye tarihlenip yeniden kazılabilir (0,11 sn'de denendi) |
| **Bağımsız zaman** (makbuz) | DigiCert | Kanıt: kayıt **en geç** bu anda vardı |

**Dış zaman damgası:**
- Her yeni zincir ucunun hash'i `http://timestamp.digicert.com`'a gider. Dışarı giden tek şey bu 32 baytlık hash.
- Bloklar `previous_hash` ile bağlı olduğu için bir makbuz, önceki bütün blokları da kapsar.
- Geriye tarihlenmiş bir zincirde eski makbuzlar yeni hash'lere uymaz; yeni makbuz da "bugün" der.
- İnternet yoksa kayıt sürer, makbuz bağlantı gelince alınır (düğüm 30 sn'de bir dener).

**Taşınabilir kanıt (`kanit.json`, süreç paketinin içinde):**
- **İçerik:** Eserin bloklarının tam metni, onları ilk makbuzlu bloğa bağlayan bloklar ve makbuzlar.
- **Doğrulama:** Hiçbir düğüme sormadan blok hash'leri ve PoW yeniden hesaplanır, imzalar ve kurallar denetlenir, makbuz kök sertifikaya kadar doğrulanır.
  - CLI: OpenSSL ve certifi kökleriyle.
  - Tarayıcı: WebCrypto ile, sabitlenmiş DigiCert Trusted Root G4 anahtarına kadar.
- **Sonuç:** Düğüm kapansa ya da operatör bloğu silse de kanıt ayakta (denendi: zincir silindi, paket yine doğrulandı).

**Hangi güvence nereden geliyor:**

| Güvence | Kaynağı |
|---|---|
| Kaydın içeriği değişmedi | Üreticinin imzası |
| Sıra bozulmadı, araya adım sokulmadı, başkası devam etmedi | `prev_step_hash` bağı + aynı üretici kuralı + imza |
| Kayıt en geç şu anda vardı (geriye tarihlenemez) | DigiCert makbuzu |
| Silinse de kanıtlanabilir | Taşınabilir kanıt (üreticinin elindeki paket) |
| Görüntüler gerçekten bu adımlar | Paketteki görüntülerin hash'i = imzalı kayıttaki `snapshot_hash` |
| Kimin önce kaydettiği | Makbuz zamanları (en geç) |

**Neden blockchain? (dürüst cevap)**
1. Güvencenin çoğu **imzalardan ve hash zincirinden** geliyor; bunu imzalı bir kayıt defteri de yapardı.
2. **Tek düğümde PoW ek güvence vermiyor.** Konsensüsün anlamı, birbirinden bağımsız kurumlar (üniversiteler, galeriler, jüriler) düğüm çalıştırdığında ortaya çıkar.
3. Zaman için doğru araç **dış zaman damgası**; taşınabilir kanıtla birlikte kanıt artık zincirin kendisine bağlı değil. Zincir; kayıtları bloklarda toplayan, makbuzu blok başına alan (her kayda ayrı makbuz gerekmez) ve çok düğüme yayan bir **toplama ve yayma katmanı**.
4. Prototip blockchain yığınını baştan yazarak öğrenmek için kuruldu. Gerçek kullanımda önerilen: imzalı kayıtlar + dış zaman damgası, ileride yetkili düğümler (PoA) ya da bir şeffaflık günlüğü (Certificate Transparency gibi). Kendi PoW'umuz değil.

---

## 6. Görsel benzerlik (algısal eşleşme)

Tam hash tek bir baytta bozulur. Sıkıştırılmış, kırpılmış ya da döndürülmüş kopyaları bulmak için mühürde
iki iz daha var; ikisi de imzalı, sonradan değiştirilemez:

- **pHash** (`perceptual.py`, `imagehash`): Gri ton → 32×32 → DCT → en düşük frekanslı 8×8 → medyana göre 64 bit. JPEG, küçültme ve renk değişikliğine dayanıklı; kırpma ve küçük açılara değil. Sorgu 8 yönde (4 dönüş × ayna) denenir: 90° dönüş ve aynalamayı yakalar. Eşik: ≤ 10 bit.
- **SSCD** (`embedding.py`): Meta'nın kopya tespiti için eğitilmiş yapay sinir ağı (ResNet-50, 99 MB). Kırpma ve küçük açıları yakalar. Seçilme nedeni: CLIP gibi genel modeller "anlamca benzer"i bulur, kopyayı değil. Eşik: kosinüs ≥ 0,65. Model yoksa sistem pHash'e düşer.
- **Gösterim:** Algısal eşleşme "bu dosya" değil, "buna çok benzeyen kayıtlı bir eser" demektir. Sadece SSCD ile bulunan sonuç "olabilir (zayıf kanıt)" diye etiketlenir.
- **Gizlilik:** pHash ve SSCD her yerde aynı Python koduyla hesaplanır. Bu yüzden algısal arama için görüntü düğüme gider (saklanmaz); tam eşleşmede dosya tarayıcıdan çıkmaz.

**Gerçek eserlerle ölçüm** (`eval_perceptual.py`, Cleveland Museum of Art, 113 CC0 eser; aynı sanatçı ve
aynı seriden gruplar bilerek seçildi):
- **Kopyalar:** 15 türde 1.695 kopyanın **%97,9'u** bulundu. JPEG, ekran görüntüsü, gri, parlaklık, filigran, 90°/180°, ayna: %100. Zayıf noktalar: %20 kırpma (%81), -8° döndürme (%93).
- **Yanlış eşleşme:** 12.640 gerçekten farklı eser çiftinde **0**. En yakın pHash 12 bit (eşik 10); en yüksek SSCD 0,57 (eşik 0,65; Goya'nın aynı serisinden iki levha).
- **Etiket hatası:** İlk tabloda görünen 8 "yanlış eşleşme", Hiroshige triptiklerinin tamamı ile kendi panelleriydi; yani kopyanın parçası. SSCD doğru bulmuştu, etiket yanlıştı.
- **Karar:** Eşikler değiştirilmedi. pHash'te 2 bit pay var; SSCD'yi 0,60'a indirmek payı 0,03'e düşürür, 113 eserle savunulamaz.
- **Önceki ölçümler:** Yapay ev şablonlarında SSCD'nin aynı şablondaki farklı çizimleri karıştırması, gerçek eserlerde görülmedi.

---

## 7. Deneyler

**Demo senaryoları** (`demo_scenarios.py`, panelde Deneyler sayfası; S1-S4 ✓):

| # | Senaryo | Sonuç |
|---|---|---|
| 1 | Elle çizilen eser (6 adım) | Tam eşleşme, zaman çizelgesi |
| 2 | Aynı görsel başkasınca tek adımda | İki eser: önce giren 6 adımlı özgün, sonra 1 adımlık kopya |
| 3 | JPEG'e çevrilmiş, %50 küçültülmüş kopya | Algısal eşleşme özgünü buluyor |
| 4 | Geçmişe sahte adım | Başkası adım ekleyemiyor; sahibi araya geriye tarihli adım sokamıyor; mühürden sonra adım yok; zamanı değiştirilip yeniden kazılmış daha uzun zincir imza tutmadığı için reddediliyor (kontrol testi: kurcalanmamış uzun zincir kabul ediliyor) |

**Sahtecilik maliyeti** (`eval_forgery.py`):
- **Deney:** Hazır bir görsele üç yöntemle 20 adımlık sahte süreç uyduruldu: maske ile açma, kabadan inceye, sahte fırça.
- **Bedava ve kabul ediliyor:** Sahte süreç üretmek ≤ 0,21 sn; sistem hepsini kabul ediyor (hüküm vermez).
- **Toplu gönderim iz bırakıyor:** Bütün adımlar tek bloğa düşüyor → doğrulamada "**kayıt biçimi: toplu … süre yalnızca beyan**".
- **Damla damla gönderim "canlı" görünüyor:** Her adım üretildiği anda gönderilirse tuvalden zaman bilgisiyle ayırt edilemiyor. Bedeli yalnızca gerçek zaman (1 saatlik canlı görünüm = 1 saat bekleme); insan emeği sıfır.
- **Paketteki izler:** "Maske ile açma" paket açılınca belli oluyor (piksellerin %100'ü tek seferde son hâline ulaşıyor). Sahte fırça (%44) yapay ev çiziminden (%75) bile "daha boyanmış" görünüyor. İnsan çizimi verisi olmadan bu izlerden kural çıkarılamaz. "Hüküm vermez" duruşu deneyle desteklendi.

**Kayıt biçimi** (`recording.py`):
- Adımların zincire giriş zamanlarının yayılımı, beyan edilen süreyle karşılaştırılır:
  - **tek adım**: süreç kaydı yok.
  - **toplu**: tek blok.
  - **canlı**: zincire giriş yayılımı beyanın ≥ %80'i.
  - **kısmen canlı**: arada kalanlar.
- Bütün adımlarda makbuz varsa bağımsız zaman, yoksa düğüm saati kullanılır.
- "Canlı" insan demek değil.

**Gerçek araçlarla denendi:**
- **Tuval:** Uçtan uca. Paket kanıtla indirildi; zincir silindikten sonra doğrulandı.
- **Krita 5.3.5:** 5 adım (biri 30 sn zamanlayıcıdan), canlı (DigiCert'e göre 45 sn / beyan 48 sn), paket 5/5.
- **Dosyalardan kaydet:** 6 görsel, toplu; CLI aynı eseri buldu.

---

## 8. Bilinen sınırlar

**Kanıt ve zaman:**
- Sadece "en geç" zaman kanıtlanır; "en erken" ve adım zamanları beyandır.
- Tek zaman otoritesine (DigiCert) bağımlı. İkinci bir otorite ya da OpenTimestamps (Bitcoin) eklenebilir.
- Makbuz zamanı saniye çözünürlüklü. 1 sn'den kısa aralıklı adımlarda kayıt biçimi yanıltabilir.
- Süreç paketi üreticinin elinde: kaybederse ara görüntüler gösterilemez (zincirdeki kayıt yine geçerli). Tuval paket indirilmeden kapatılırsa uyarır.

**Sahtecilik:**
- Sistem bir betiğin "canlı" kayıt yapmasını engellemez. Sadece pahalılaştırır ve toplu sahteciliği görünür kılar.

**Kimlik:**
- Üretici bir anahtar; bir insana bağlı değil. Üç ayrı anahtar yeri var:
  - tarayıcı (tuval ve dosyalardan, ortak; localStorage'da düz metin),
  - CLI `creator.key`,
  - Krita `~/.uretim-ispati/uretici.key`.
- CLI ve Krita aynı dosya biçimini kullanır: `--key ~/.uretim-ispati/uretici.key` ile birleştirilebilir. Yedekleme yok.

**Benzerlik:**
- 113 eser küçük bir örnek. Düz renkli dijital illüstrasyon ve logo verisi yok.
- %20 kırpma ve -8° döndürme zayıf noktalar.
- Denenip uygulanmayan fikir: mühüre orta kırpımların (%80, %60) pHash'lerini de yazmak. Küçük açıları ve kenar kırpmayı yakalıyordu, ama veri modelini değiştirdiği ve yanlış eşleşme payını daralttığı için bekletildi.

**Krita:**
- Python arayüzü fırça vuruşlarını bildirmiyor; adım 30 sn'de bir, görüntü değiştiyse alınıyor.
- Doğrulamada bulunması için dosya panelden kaydedilmeli; Krita'nın kendi "Dışa aktar"ı bayt bayt farklı olabilir.
- Krita 6 (PyQt6) yolu denenmedi.
- Eklenti güncellenince Krita yeniden başlatılmalı.

**Tarayıcı doğrulayıcısı:**
- Sertifika iptal (CRL/OCSP) denetimi yok.
- Sadece RSA imzalı makbuzlar ve tek sabitlenmiş kök (DigiCert G4). CLI bütün certifi köklerini tanır.

**Ölçek ve güvenlik:**
- Her kayıt eklemede zincir baştan taranıyor (karesel maliyet).
- Uç noktalarda hız sınırı yok; 20 MB yüklemeler kabul ediliyor; ücret olmadığı için spam'e açık.
- Tuval, panel ve doğrulama sayfası için otomatik tarayıcı testi yok; sadece `kanit.js` Node.js ile test ediliyor.
- Bekleyen (kazılmamış) kayıtlar diske yazılmaz. Tuval, Krita ve CLI hemen kazdığı için pratikte kalmaz.

**İleri çalışma fikirleri:**
- İkinci bir zaman otoritesi ya da OpenTimestamps (Bitcoin'e çapalama).
- Kimliği bağlamak: tek anahtar ve yedekleme; e-imza (5070 sayılı Kanun) ya da kurum hesabıyla bağlama. İnsanlığı kanıtlamaz, hesap verebilirlik sağlar.
- C2PA (Content Credentials) manifestosu dışa aktarmak: endüstri standardıyla konuşmak.
- Daha çok araç: GIMP eklentisi (Krita çekirdeği yeniden kullanılır), Photoshop (UXP), herhangi bir programın kayıt klasörünü izleyen "canlı" kayıt.
- Gerçek kullanıcılarla küçük bir çalışma: insan çizim süreçleri olmadan sahtecilik izleri yorumlanamıyor.

---

## 9. Kararlar ve dersler

- **Zaman iddiası düzeltildi.** Başta "blok zamanı kaydın en geç ne zaman var olduğunu kanıtlar" yazmıştım. Düğüm operatörü gözüyle denendi: bir eseri silip blokları 1 yıl geriye tarihleyerek yeniden kazmak 0,11 sn sürdü ve zincir geçerli kaldı. Çözüm dış zaman damgası oldu. Ders: "Blockchain" kelimesi insanı fazla iyimser yapıyor; her iddia "kim neyi kontrol ediyor?" sorusuyla test edilmeli.
- **İmza aynı baytlar üzerinde olmalı.** JS'in imzaladığı metin Python'unkiyle birebir aynı olmalı:
  - Ayraçlar `", "` ve `": "` olmalı.
  - ASCII dışı karakterler `\uXXXX` olarak yazılmalı.
  - Tarayıcı doğrulayıcısında sayılar ilk yazıldıkları metinle korunmalı (`1700000040.0` ≠ `1700000040`).
  - Python `ecdsa` düşük-S'ye zorlamadığı için tarayıcıda `lowS: false`.
- **Kurallar tek yerde.** Bekleme listesi, blok, ağdan gelen zincir, diskten yükleme ve taşınabilir kanıt aynı `_apply_step/_apply_seal`'dan geçer; kurallar iki kez yazılmadı.
- **Diskteki dosya da güvenilmez kaynak.** Açılışta baştan doğrulanır; geçersizse düğüm açılmayı reddeder (sessizce boş zincirle başlamaz). Makbuzlar da yüklenirken yeniden doğrulanır.
- **Prova hata buldu.** Tuvalin Promise kuyruğu tek bir ağ hatasından sonra "reddedilmiş" kalıp bütün sonraki adımları durduruyordu. Testler hep "düğüm açık" durumunu denediği için yakalanmamıştı.
- **Kontrol testleri.** Her "reddediliyor" testinin yanında aynı yolun geçerli kayıtla **kabul edildiği** bir kontrol testi var. Red sebebinin gerçekten kural olduğu böyle gösteriliyor (örneğin 4d: uzun zincir değil, bozuk imza reddediliyor).
- **Ölçümde etiket hatası.** Hiroshige triptiklerindeki "yanlış eşleşmeler" görüntülere bakınca kopya çıktı. Sonuçlar verinin kendisine bakılmadan yorumlanmamalı.
- **Gerçek servis farklı davranır.** DigiCert makbuzunda otorite adı alanı boş; ad imzalayan sertifikadan okunuyor. Yerel sahte otorite bunu göstermemişti.
- **İş parçacığı tuzağı.** `torch.set_grad_enabled(False)` iş parçacığına özel; düğüm her isteği ayrı iş parçacığında işlediği için SSCD 500 hatası veriyordu. Her model çağrısında `torch.no_grad()` kullanılıyor.
- **Sadeleştirme.** Coin, bakiye, ödül, transfer ve mesaj kaldırıldı; çekirdek ve testlerde 659 satır silindi. İsimler (`add_transaction`, `/transactions`) korundu. Eski zincir dosyaları "eski biçim" diye anlaşılır hatayla reddediliyor.
- **Krita'da canlı deneme.** Panel yerleşimi sıkışıyordu (`QScrollArea` ile düzeltildi). Açık Krita eski eklenti kodunu çalıştırmaya devam eder; güncellemeden sonra yeniden başlatılmalı.
- **Tek panel, yeni mantık yok.** Kontrol merkezi komut satırı betiklerini aynen çalıştırır; dosyalar yerinde kaldı.

---

## 10. Çalıştırma

```
cd uretim-ispati
.venv/bin/python node.py --port 5001          # düğüm (zincir: data/zincir_5001.json)
# tarayıcı: http://127.0.0.1:5001/  (her şey buradan)
.venv/bin/pytest -q                           # 229 test
.venv/bin/python cli.py record samples/cizim --package surec.zip
.venv/bin/python cli.py verify samples/cizim/adim_06.png
.venv/bin/python cli.py --node http://127.0.0.1:1 verify-package surec.zip   # düğümsüz
sh krita_eklenti/kur.sh                       # Krita eklentisi (ya da panelden)
```

İnternetsiz demo: `--no-timestamp` (bağımsız zaman "YOK" görünür). Demo kontrol listesi: `DEMO.md`.

---

## 11. Blockchain temelleri (ara projeden)

- **Hash zinciri:** Blok hash'i içeriğin SHA-256'sı; her blok bir öncekinin hash'ini taşır. Ortadaki bir bloğu değiştirmek sonraki bütün bağları koparır. Hash'lenen metin `sort_keys=True` ile üretilir ki aynı veri hep aynı hash'i versin. Genesis sabit (timestamp 0), böylece bütün düğümler aynı başlangıcı paylaşır.
- **İş ispatı (PoW):**
  - Hash'i belirli sayıda sıfırla başlayan bir nonce bulmak deneme-yanılma ister, doğrulamak tek hash. Bu asimetri işin özü.
  - Her ek hex sıfır işi ~16 katına çıkarır (zorluk 4 ≈ 0,1 sn, 5 ≈ 3,8 sn).
  - PoW değiştirmeyi imkânsız değil **pahalı** yapar: değiştiren, sonraki bütün blokları da yeniden kazmalı.
- **İmza ve adres:** Özel anahtar imzalar, açık anahtar doğrular. Adres açık anahtarın hash'i (ilk 40 hex). Özel anahtar hiçbir zaman düğüme gitmez; istemci imzalar.
- **Ağ ve konsensüs:**
  - Her düğüm gelen her şeyi kendisi doğrular. Kural: geçerli zincirler arasında en uzunu; eşitlikte kendi zincirimiz.
  - Çatalda kısa daldaki bloklar yetim kalır.
  - Bütün kuyruğu yeniden kazan saldırgan ancak dürüst çoğunluktan hızlıysa kazanır; küçük ağda bu ucuz. Bu yüzden tek düğümde zaman için dış zaman damgası gerekti.
- **Gerçek dünyadan farklar:**
  - Bitcoin bütün bloğu değil 80 baytlık başlığı hash'ler; işlemler Merkle köküyle girer.
  - Zorluk bir hedef sayıyla ince ayarlanır ve otomatik ayarlanır.
  - "En uzun" değil "en çok toplam iş" zinciri seçilir.
  - Düğümler kendi P2P protokolüyle konuşur ve sadece eksik blokları ister.
  - Ethereum 2022'den beri PoW yerine Proof of Stake kullanıyor.
