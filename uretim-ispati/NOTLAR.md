# Notlar

## Aşama 1: Temel zincir

- **Kavram:** Bloğun hash'i, içeriğinin SHA-256 "parmak izi". İçerikteki en küçük değişiklik hash'i tamamen değiştiriyor. Her blok bir öncekinin hash'ini taşıdığı için bloklar birbirine kilitleniyor; ortadaki bir bloğu değiştirmek, ondan sonraki bütün bağları koparıyor.
- **Doğrulama iki soruya bakıyor:** (1) Saklanan hash, içerikten yeniden hesaplanan hash'e eşit mi? (2) `previous_hash`, gerçekten bir önceki bloğun hash'i mi? Saldırgan hash'i de yeniden hesaplasa bile (2) yakalıyor. Şu an tek engel bu, sonraki blokları da yeniden yazmak çok ucuz. PoW (Aşama 2) bunu pahalı hale getirecek.
- **Tasarım kararı:** Hash'lenen veri `json.dumps(..., sort_keys=True)` ile metne çevriliyor. Böylece aynı veri her zaman aynı metni ve aynı hash'i veriyor. `hash` alanının kendisi hash'e dahil değil, yoksa döngüsel bir bağımlılık olurdu.
- **Tasarım kararı:** Genesis bloğu sabit (timestamp=0, previous_hash="000…"). Böylece Aşama 4'te farklı düğümler aynı başlangıç noktasını paylaşabilecek.
- **Gerçek dünyada farkı:** Bitcoin bütün bloğu değil, 80 baytlık bir **blok başlığını** iki kez SHA-256'dan geçiriyor. İşlemler başlığa tek tek değil, bir **Merkle kökü** olarak giriyor. Genesis bloğu Bitcoin'de de koda gömülü sabit bir blok.

## Aşama 2: Proof of Work

- **Kavram:** PoW = "hash'i şu kadar sıfırla başlayan bir nonce bul". Hash tahmin edilemediği için tek yol deneme-yanılma; ama sonucu doğrulamak tek bir hash hesabı. Bu asimetri (bulması zor, kontrolü kolay) tüm fikrin özü.
- **Ölçüm:** Her ek hex sıfır, beklenen deneme sayısını ~16 katına çıkarıyor (bende zorluk 4 ≈ 0.1 sn, zorluk 5 ≈ 3.8 sn). Az sayıda denemede sonuçlar çok dağınık çünkü madencilik şans oyunu, sadece ortalaması tahmin edilebilir.
- **Ne kazandık:** Bir bloğu değiştiren saldırgan o bloğu VE sonraki tüm blokları yeniden kazmak zorunda. PoW değiştirmeyi imkânsız değil **pahalı** yapıyor (`test_rewriting_whole_tail_makes_chain_valid_again`). Asıl koruma Aşama 4'teki en uzun zincir kuralıyla gelecek: dürüst ağ saldırgandan hızlı blok üretiyorsa saldırgan yetişemez.
- **Tasarım kararı:** Blok kabul kuralları tek bir yerde (`_is_valid_next_block`), hem `add_block` hem `is_valid` onu kullanıyor. `add_block` artık hazır blok alıyor ve kendisi kontrol ediyor, çünkü Aşama 4'te bloklar başka düğümlerden gelecek ve onlara güvenemeyiz. Kazma işi ayrı `miner.py`'da.
- **Gerçek dünyada farkı:** Bitcoin'de zorluk "baştaki sıfır sayısı" değil, sayısal bir **hedef** (target): hash < target. Böylece zorluk 16'lık sıçramalarla değil ince ayarla değişiyor. Zorluk her 2016 blokta bir, ortalama blok süresi ~10 dk kalacak şekilde **otomatik ayarlanıyor**. Ethereum 2022'den beri PoW'u bırakıp Proof of Stake'e geçti.

## Aşama 3: Cüzdan ve imzalı işlemler

- **Kavram:** Özel anahtar imzalar, açık anahtar doğrular. İmzalanan şey işlemin hash'i (`tx_id`). Miktar ya da alıcı tek bir bayt değişse imza tutmaz. Adres, açık anahtarın hash'i. Doğrularken iki şeye bakılıyor: "bu açık anahtar gönderen adrese mi ait?" ve "imza bu anahtarla mı atılmış?". İkisinden biri eksik olsa başkası adına imza atılabilirdi (`test_cannot_spend_from_someone_elses_address_with_own_key`).
- **Kavram:** Coin'in tek kaynağı **coinbase**, yani her bloğun ilk, imzasız işlemi. Geçerliliği imzadan değil kurallardan geliyor: blokta ilk sırada, tek ve tam ödül miktarında olmalı. Bakiye hiçbir yerde saklanmıyor, zincir baştan taranıp işlemler sırayla uygulanarak hesaplanıyor.
- **Çifte harcama üç yerde yakalanıyor:** (1) Bekleme listesinde, bekleyen giden işlemler bakiyeden düşülüyor. (2) Blok içinde, işlemler sırayla uygulanıyor ve bakiye eksiye düşerse blok reddediliyor. (3) Aynı imzalı işlem tekrar yayınlanırsa (replay), `tx_id` zincirde görüldüğü için reddediliyor. İşleme zaman damgası eklemem, aynı kişiye aynı miktarı iki kez göndermenin meşru olarak mümkün kalmasını sağlıyor (farklı `tx_id`).
- **Tasarım kararı:** Kurallar bekleme listesinde (`add_transaction`) ve blokta (`add_block`, `is_valid`) **ayrı ayrı** kontrol ediliyor. Kötü niyetli bir madenci bekleme listesini atlayıp bloğa istediğini koyabilir; zincir buna da güvenmemeli. Ayrıca miktar pozitif tam sayı olmalı, yoksa "−100 gönder" = "100 çal" olurdu.
- **Gerçek dünyada farkı:** Bitcoin bakiye değil **UTXO** (harcanmamış çıktı) modeli kullanıyor. Her coin parçası bir kez harcanıp tüketiliyor, çifte harcama "bu çıktı zaten harcanmış mı?" sorusuna dönüşüyor. Ethereum benimki gibi hesap modelli ama replay'i zaman damgası yerine her hesabın artan **nonce**'uyla engelliyor. Adres de daha karmaşık türetiliyor (Bitcoin: SHA-256 + RIPEMD-160 + Base58Check). Ayrıca gerçek zincirler bakiyeyi her seferinde baştan taramıyor, durumu (UTXO kümesi / state) bellekte tutuyor. Coinbase'e işlem ücretleri de ekleniyor ve ödül zamanla yarıya iniyor (halving).

## Aşama 4: Ağ ve konsensüs

- **Kavram:** Merkezi bir sunucu yok. Her düğüm zincirin kendi kopyasını tutuyor ve peer'larından gelen her şeyi **kendisi doğruluyor**: PoW, bağlantılar, imzalar, bakiyeler. Konsensüs kuralı: "geçerli zincirler arasında en uzununu benimse". Uzunluk eşitse kendi zincirimiz kalıyor. İki düğüm aynı anda kazarsa çatal oluşuyor; biri daha uzun hale gelince diğeri ona geçiyor ve kısa kalan daldaki bloklar **yetim** kalıyor (`test_fork_resolved_by_longest_chain`: Bob'un ödülü yok oldu).
- **Aşama 2'nin cevabı:** Bütün kuyruğu yeniden kazan saldırgan geçerli bir zincir üretebiliyordu, ama ağ onu ancak **daha uzunsa** kabul eder. Dürüst çoğunluk daha hızlı blok ürettiği sürece saldırgan yetişemez. Kurcalanmış ya da PoW'u eksik "uzun" zincirler ise doğrudan reddediliyor (`test_honest_node_rejects_longer_tampered_chain_from_peer`).
- **Tasarım kararları:** Yayılma basit tutuldu. Blok kazan düğüm peer'larına sadece "resolve yap" diyor, peer'lar zinciri kendileri çekiyor. İşlemler bilinmiyorsa yayılıyor; zaten bilinen işlem reddedildiği için sonsuz döngü oluşmuyor. Özel anahtar düğüme hiç gitmiyor, istemci imzalıyor. Ağ çağrıları kilit dışında yapılıyor (karşılıklı kilitlenme olmasın) ve cevap vermeyen peer'lar sessizce atlanıyor.
- **Bilinçli sadeleştirmeler:** Her senkronizasyonda zincirin **tamamı** indirilip baştan doğrulanıyor. Yetim kalan bloklardaki işlemler bekleme listesine geri konmuyor, kaybolabiliyor. Peer'lar elle ekleniyor.
- **Gerçek dünyada farkı:** Bitcoin "en uzun" değil **en çok toplam işe** sahip zinciri seçiyor (zorluk değiştiği için uzunluk yanıltabilir). Düğümler HTTP değil kendi P2P protokolleriyle konuşuyor. Önce sadece blok başlıklarını indirip sonra eksik blokları istiyorlar, bütün zinciri her seferinde çekmiyorlar. Peer'lar DNS seed'leri ve peer paylaşımıyla otomatik bulunuyor. Çatallar yüzünden bir işlem genelde ~6 blok derinliğe gömülünce "kesin" sayılıyor. Ethereum (PoS) ise bloklara açıkça "kesinleşti" (finality) damgası vuruyor.

## Ek: Web arayüzü

- **Cüzdan tarayıcıda, düğüm sadece imzalı işlemi görüyor.** Gerçek cüzdanlar da böyle (MetaMask, donanım cüzdanları): düğüm/RPC sunucusu özel anahtarı hiç görmez.
- **Ders: imza "aynı baytlar" üzerinde olmalı.** JS'te imzalanan `tx_id`'nin Python'unkiyle birebir aynı olması için JSON metnini Python'un `json.dumps(sort_keys=True)` biçiminde (", " ve ": " ayraçlarıyla) üretmek gerekti. Tek bir boşluk farkı bile imzayı geçersiz kılardı. Gerçek zincirler bu yüzden JSON yerine kesin tanımlı ikili biçimler kullanıyor (Bitcoin'in işlem serileştirmesi, Ethereum'un RLP'si).

## Ek: Mesaj alanı

- **Mesaj imzanın içinde.** `message` alanı `tx_id`'ye dahil, yani yoldaki bir düğüm mesajı değiştirirse imza tutmaz (`test_tampered_message_breaks_signature`). İmzaya dahil edilmeseydi mesaj alanı "kimin yazdığı belli olmayan" bir not olurdu.
- **Kurallar:** En fazla 256 karakter, çünkü her düğüm onu sonsuza kadar saklıyor. Miktar 0 olabilir ama o zaman mesaj zorunlu ("sadece mesaj"). Mesaj **herkese açık ve silinemez**. Gizli bir şey gerekiyorsa zincire sadece hash'i ya da şifreli hali yazılmalı.
- **Ders (ikinci kez): imza aynı baytlar üzerinde olmalı.** Python `json.dumps` "ş" harfini `ş` yazıyor (`ensure_ascii`), JS `JSON.stringify` ise "ş" diye bırakıyor. Kaçış yapılmasa Türkçe mesajlı her işlemin `tx_id`'si iki tarafta farklı çıkar ve imza reddedilirdi (ölçtüm: `09fff1…` / `64931d…`).
- **Açık bıraktığım nokta: spam.** 0 coin'lik mesaj bakiye gerektirmediği için boş bir cüzdan bile sınırsız mesaj atabilir. Gerçek zincirler bunu **işlem ücretiyle** çözüyor: her bayt para ediyor (Bitcoin'de sat/vbyte, Ethereum'da calldata gas'ı). Bitcoin'deki karşılığı `OP_RETURN` (~80 bayt).

---

# Bitirme projesi: Üretim İspatı

## Aşama 1: Kayıt çekirdeği (step / seal)

**Eklenen ve değişen dosyalar, ana fonksiyonlar:**
- **`proof.py` (yeni):** `Step` ve `Seal` sınıfları, ortak iskelet `_SignedRecord`. Her kayıt `tx_id` (imza hariç alanların sıralı JSON'unun SHA-256'sı) üretiyor, `sign(wallet)` ile imzalanıyor, `is_valid()` ile **durumsuz** kontrolden geçiyor: alan biçimleri + imza. İmza `creator_pubkey` ile doğrulanıyor; `type` alanı da imzanın içinde.
- **`proof.tx_from_dict(d)`:** Bloktaki bir sözlüğe `type` alanına göre doğru sınıfı seçiyor (`step`, `seal`, ya da `type` yoksa eski para transferi). Blok/ağ katmanı değişmedi, çünkü kayıtlar zaten sözlük olarak taşınıyor.
- **`blockchain.py` → `ChainState`:** Zincirin durumu tek nesnede: bakiyeler, görülmüş işlem id'leri ve **eserler** (`work_id → üretici, adım sayısı, son adımın tx_id'si, ilk adım zamanı, son zaman, mühürlü mü`).
- **`blockchain.py` → `_apply_step` / `_apply_seal`:** Zincire bağlı kurallar:
  - Yeni eser 1. adımla başlar.
  - `step_no` sıradaki numara olmalı.
  - `prev_step_hash`, son adımın `tx_id`'sine eşit olmalı.
  - Eserin bütün kayıtlarında üretici aynı olmalı.
  - Zaman geriye gidemez.
  - Mühürden sonra adım eklenemez, eser ikinci kez mühürlenemez.
  - Mühürdeki `step_count`, `last_step_hash`, `first_step_at` zincirdeki kayıtlarla tutmalı.
- **`blockchain.py` → `_apply_tx`:** Tek giriş noktası; türüne göre transfer, step veya seal kuralını çağırıyor. `add_block`, `is_valid`, `replace_chain` ve `add_transaction` hep buradan geçtiği için, kötü niyetli bir madencinin bloğu ve ağdan gelen zincirler de aynı kurallara takılıyor. `add_transaction` bekleyen işlemleri zincirin durumunun üstüne sırayla uyguluyor; bu sayede bloğa girmemiş 2. adımın arkasına 3. adım eklenebiliyor.
- **`blockchain.py` → `get_work(work_id)`:** Eserin **kazılmış** adımlarını (sırayla) ve mührünü topluyor. Bekleme listesindekiler sayılmıyor.
- **`tests/test_proof.py` (yeni, 31 test):** Her red kuralı hem bekleme listesi yolundan hem de doğrudan blok yolundan deneniyor. Kuralları tek tek kapatıp testlerin kırıldığı kontrol edildi.

**Kararlar:**
- `prev_step_hash` = önceki adım **kaydının** `tx_id`'si (görüntünün hash'i değil). Geçmişteki bir adımın zamanı veya aracı değiştirilirse sonraki bağ kopuyor, tıpkı blokların `previous_hash`'i gibi.
- `seal`'e CLAUDE.md'deki alanlara ek olarak `timestamp` eklendi (mühür zamanı; `verify` toplam süreyi bundan hesaplayacak).
- `work_id` istemcinin ürettiği kısa bir metin (UUID). Çakışma zararsız, çünkü başkasının eserine "aynı üretici" kuralı yüzünden devam edilemiyor.
- Zaman damgaları **üreticinin beyanı**. Zincir sadece sıranın geriye gitmediğini kontrol ediyor, gerçek zamanı kanıtlamıyor. Kaydın en geç ne zaman var olduğunu bloğun zamanı gösteriyor. Raporda tartışılacak bir nokta. **(Düzeltme: blok zamanını da düğüm koyuyor; tek düğümde bu da kanıt değil. Bkz. "Düzeltme: zaman iddiası".)**
- `final_hash`'in son adımın `snapshot_hash`'ine eşit olması **zorunlu tutulmadı** (indirilen PNG son ara görüntüden farklı olabilir).
- Ücret yok: step ve seal bakiye gerektirmiyor. Demo için yeterli, gerçek bir ağda spam'e açık.

**Yan bulgu:** Hiç bakiyesi olmamış bir adres 0 coin'lik mesaj gönderdiğinde, işlem bekleme listesine kabul ediliyor ama blok kazılırken `KeyError` veriyordu (ara projede de var). `uretim-ispati`'de düzeltildi, `test_message_from_empty_wallet_can_be_mined` eklendi.

**Henüz yapılmadı:** Düğüm (`node.py`) ve web arayüzü step/seal kayıtlarını henüz kabul etmiyor. `/transactions` uç noktası hâlâ `Transaction.from_dict` kullanıyor. Aşama 3'te `tx_from_dict`'e geçirilecek.

## Aşama 2: Komut satırından doğrulama (record / verify)

**Eklenen ve değişen dosyalar, ana fonksiyonlar:**
- **`cli.py` (yeni):** Çalışan bir düğüme HTTP ile bağlanan istemci.
  - `record_folder()`: Klasördeki görüntüleri isim sırasıyla okuyor (`list_images`). `build_records()` her dosyanın SHA-256'sından imzalı bir `Step` üretiyor (zaman = dosyanın `mtime`'ı) ve sonuncusunu `Seal` ile mühürlüyor. Kayıtlar `POST /transactions` ile gönderiliyor, sonra `POST /mine` ile bloğa giriyor. **İmza istemcide atılıyor**; düğüm özel anahtarı hiç görmüyor.
  - `verify_file()`: `fetch_verified_chain()` zinciri indirip `replace_chain` ile **kendisi doğruluyor** (düğüme güvenmiyor). Sonra `find_by_hash` ve `get_work` ile eşleşen eserleri topluyor.
  - `format_report()`: Üretici adresi, durum, adım sayısı, ilk adım ve mühür zamanı, süre, ve her adımın zamanı, hash'i ve bloğuyla zaman çizelgesi.
- **`blockchain.py` → `find_by_hash(hash)`:** Hash'in geçtiği **bütün** eserleri zincire giriş sırasıyla döndürüyor; rolü bitmiş eser (`final`) ya da ara adım (`step`). `get_work` artık her kaydın girdiği bloğu da veriyor.
- **`wallet.py`:** `Wallet(private_key_hex)`, `save`, `load`, `load_or_create`. Üretici anahtarı `creator.key` dosyasında (izin 600, `.gitignore`'da `*.key`). Aynı anahtar = aynı üretici.
- **`node.py`:** `/transactions` artık `tx_from_dict` kullanıyor, step ve seal kayıtlarını da kabul ediyor.
- **`make_sample.py` (yeni):** Adım adım çizilen bir ev resmi (`samples/cizim/adim_01..06.png`, ~40 sn arayla `mtime`) ve tek pikseli değiştirilmiş kopya (`samples/cizim_1piksel.png`).
- **`tests/test_cli.py` (yeni, 13 test):** Gerçek HTTP düğümüne karşı. `RunningNode` artık ortak `tests/helpers.py` dosyasında.

**Demo komutları:**
```
python node.py --port 5001          # ayrı terminalde
python make_sample.py
python cli.py record samples/cizim
python cli.py verify samples/cizim/adim_06.png   # bulunur: 6 adım, zaman çizelgesi
python cli.py verify samples/cizim_1piksel.png   # KAYIT YOK
```

**Kararlar ve sınırlar:**
- Adım zamanı = dosyanın değiştirilme zamanı, yani **üreticinin beyanı**. Dosyaları kopyalamak bu zamanı değiştirir (demoda tek adımlı kopyanın zamanı kopyalama anı oldu). Zaman isim sırasıyla geriye gidiyorsa `record` hiçbir şey göndermeden duruyor.
- Mühür zamanı = son dosyanın zamanı, `final_hash` = son dosyanın hash'i.
- Aynı görsel birden fazla eserde geçebilir; `verify` hepsini **zincire giriş sırasıyla** listeliyor. Kimin önce kaydettiğini blok sırası gösteriyor.
- Tam hash bir bayt değişikliğinde bile eşleşmiyor (1 piksel → KAYIT YOK). Yeniden sıkıştırılmış kopyaları bulmak Aşama 4'ün (algısal hash) işi.
- Zincir hâlâ sadece düğümün belleğinde: düğüm kapanınca kayıtlar gider. Demo boyunca düğümü açık tut.

## Aşama 3: Web tuvali ve doğrulama sayfası

**Eklenen ve değişen dosyalar, ana fonksiyonlar:**
- **`static/proof.js` (yeni, iki sayfanın ortak modülü):**
  - `pythonJson()`: Python'un `json.dumps(sort_keys=True)` çıktısıyla bayt bayt aynı JSON.
  - `sha256Hex()`.
  - `loadOrCreateWallet()`: Üretici anahtarı tarayıcının yerel deposunda.
  - `signRecord(wallet, type, fields)`: `proof._SignedRecord` ile aynı yük ve `tx_id`; imzalanan şey `sha256(tx_id)`.
- **`static/canvas.html` (`/canvas`):** Fırça ve renk seçilebilen bir HTML canvas.
  - `takeStep()`: Tuvalin PNG'sini alıyor, hash'liyor, `step` kaydını imzalıyor, `POST /transactions` ile gönderiyor ve hemen `POST /mine` çağırıyor (her adım kendi bloğunda).
  - Adım kuralı: 20 vuruşta bir, ya da son adımdan beri vuruş varsa 30 saniyede bir.
  - Adımlar bir kuyrukta sırayla işleniyor (`requestStep`), çünkü aynı anda iki adım `prev_step_hash` zincirini bozardı. Görüntü çekildikten sonraki vuruşlar bir sonraki adıma sayılıyor.
  - "Bitir ve indir": Değişiklik varsa son hâli adım yapıyor, `seal` imzalıyor ve kazdırıyor, sonra **hash'i alınan PNG'nin aynısını** (`lastBlob`) indiriyor.
- **`static/verify.html` (`/verify`):** Dosya seçme veya sürükle-bırak. Hash tarayıcıda hesaplanıyor, düğüme sadece hash soruluyor (`GET /lookup/<hash>`), dosya hiçbir yere gönderilmiyor. Sonuçta özet ve zaman çizelgesi var; her adımda beyan edilen zaman ile zincire giriş (blok) zamanı yan yana.
- **`node.py`:** `/canvas` ve `/verify` sayfaları, `GET /lookup/<hash>` (eşleşen eserler, adımlar, mühür ve her kaydın bloğu). Sadece kazılmış kayıtlar aranıyor.
- **`tests/test_web.py` (yeni, 7 test):** Sayfalar sunuluyor mu, `/lookup` yapısı doğru mu, bilinmeyen hash ve bekleyen kayıtlar sonuçta çıkıyor mu.

**Tarayıcıda uçtan uca denendi:**
- 21 vuruş → 20.'de 1. adım (blok #1). 30 saniye sonra 2. adım kendiliğinden alındı (blok #2).
- "Bitir" → son adım (blok #3) + mühür (blok #4).
- İndirilen PNG'nin hash'i mühürdeki `final_hash` ile aynı. Doğrulama sayfası 3 adımı ve 53 saniyelik süreyi gösterdi. Tek biti değiştirilmiş kopya → KAYIT YOK.

**Kararlar ve sınırlar:**
- **Her adımdan sonra blok kazılıyor.** ~~Blok zamanı, beyan edilen zamanı bağımsız olarak destekliyor; adımların zamanı geriye dönük uydurulamıyor.~~ **(Düzeltme: yanlış. Blok zamanını da aynı düğüm koyuyor ve zincir doğrulaması zamanları hiç kontrol etmiyor. Bkz. "Düzeltme: zaman iddiası".)** Bedeli: Zorluk 4'te adım başına yaklaşık 0,1-1 sn.
- **Doğrulama sayfası düğüme güveniyor**, CLI'daki `verify` ise zinciri indirip kendisi doğruluyor. Demo için yeterli; raporda belirtilmeli.
- **Anahtar tarayıcının yerel deposunda düz metin** duruyor. Aynı tarayıcı aynı üretici demek; başka tarayıcıda yeni bir üretici oluşur.
- **Sayfa kapanırsa** eser mühürsüz kalıyor (adımlar zincirde, `verify` "MÜHÜRLENMEMİŞ" gösteriyor). Geri alma ya da temizleme yok.
- **Gizlilik:** Görüntü hiçbir yere gönderilmiyor, ama hash'ler herkese açık.

## Aşama 4: Algısal hash (pHash)

**Eklenen ve değişen dosyalar, ana fonksiyonlar:**
- **`perceptual.py` (yeni):**
  - `phash_hex(bytes)`: `imagehash.phash` ile 64 bitlik parmak izi (16 hex karakter).
  - `hamming(a, b)`: Farklı bit sayısı.
  - `similarity(d)`: `1 - d/64`.
  - `MAX_DISTANCE = 10`: Eşleşme eşiği.
- **`blockchain.py` → `find_by_phash(phash)`:** Mühürlerdeki `perceptual_hash`'lerle mesafeyi ölçüyor; eşik altındakileri en yakından uzağa sıralıyor (eşitlikte zincire giriş sırası).
- **`cli.py`:** `record` mühüre son dosyanın pHash'ini yazıyor. `verify` önce tam hash'le arıyor; bulamazsa pHash ile arıyor ve sonucu "ALGISAL EŞLEŞME … tam kopya DEĞİL" diye ayrı gösteriyor. Rapora "Zincire giriş" (ilk kaydın blok zamanı) satırı da eklendi.
- **`node.py`:** `POST /phash` (görüntüyü alıp pHash döndürüyor, saklamıyor) ve `GET /lookup_phash/<phash>`. Ortak `work_json()` yardımcısı eklendi.
- **Web:** Tuval "Bitir"de pHash'i `/phash` uç noktasından alıp mühüre yazıyor. Doğrulama sayfası tam eşleşme yoksa dosyayı `/phash`'e gönderiyor ve algısal sonucu sarı renkte gösteriyor.
- **`proof.Seal`:** `perceptual_hash` boş ya da hex olmalı.
- **Testler:** `tests/test_perceptual.py` (14 test). Aşama 2'deki "1 piksel" testi güncellendi: Tam eşleşme yok, algısal eşleşme var (mesafe 0).

**Ölçümler (örnek ev çizimi):**
- JPEG + yeniden boyutlandırma: mesafe 0-2.
- Alakasız görsel: mesafe >10.
- **Güneşi eksik 5. adım: mesafe 4.** pHash küçük eklemeleri ayırt edemiyor. Bu yüzden algısal eşleşme "bu dosya" değil, "**buna çok benzeyen** kayıtlı bir eser var" demek. Kanıt değeri tam eşleşmeden zayıf; arayüz bunu açıkça yazıyor.

**Kararlar:**
- pHash'i her yerde **aynı Python kodu** (`imagehash`) hesaplıyor. Tarayıcıda yeniden yazmak, küçültme algoritması farkları yüzünden bitleri kaydırabilirdi. Bedeli: Web'de algısal karşılaştırma için görüntü düğüme gidiyor (saklanmıyor). "Dosya tarayıcıdan çıkmaz" artık sadece tam eşleşme için doğru; sayfa metni buna göre düzeltildi.
- pHash **imzalı mührün içinde**: Sonradan değiştirilemez.

## Aşama 5: Demo senaryoları

**`demo_scenarios.py`** (kendi düğümünü zorluk 4'te başlatıyor; `--node URL` ile çalışan bir düğümü kullanabiliyor; dosyalar `samples/senaryolar/` altında):

| # | Senaryo | Beklenen ve alınan sonuç |
|---|---|---|
| 1 | Elle çizilen eser (6 adım) | Tam eşleşme; 6 adım, 3 dk 22 sn, zaman çizelgesi |
| 2 | Aynı görsel başkası tarafından tek adımda | İki eser: üstte zincire önce giren 6 adımlı özgün (blok #1), altta 1 adım / 0 sn kopya (blok #2) |
| 3 | JPEG'e dönüştürülüp %50 küçültülmüş kopya | Tam eşleşme yok; algısal eşleşme özgün eseri buluyor (aynı görseli kaydeden kopyacı da listede, ama daha sonra) |
| 4 | Geçmişe sahte adım | a) Başkası özgün esere adım ekleyemiyor, b) sahibi bile araya geriye tarihli adım sokamıyor, c) mühürden sonra adım eklenemiyor, d) zamanı değiştirilip yeniden kazılmış **daha uzun** zincir dürüst düğüm tarafından reddediliyor (imza tutmuyor) |

- **`tests/test_scenarios.py`:** Dört senaryoyu çalıştırıp hepsinin geçtiğini kontrol ediyor. Ayrıca 4d için **kontrol testi** var: Kurcalanmamış ama daha uzun zincir kabul ediliyor. Yani red, uzunluktan değil bozuk imzadan kaynaklanıyor.

**Raporda tartışılacak noktalar:**
- **Kimin önce kaydettiğini blok sırası gösteriyor**, beyan edilen zaman değil. Senaryo 1'de `record` adımların zamanını dosya zamanından aldı (20:56-20:59), ama hepsi zincire 21:01'de girdi. Bu fark görünür. Tuvalde her adım kendi bloğuna girdiği için iki zaman örtüşüyor. **(Düzeltme: örtüşme bir tutarlılık işaretidir, kanıt değil; iki zamanı da aynı sistem koyuyor. Blok sırası da düğüm operatörüne güvene bağlı.)**
- **Sistemin sınırı:** Eserin sahibi, bütün ağdan daha hızlı blok kazabilirse (%51 saldırısı) kendi geçmişini yeniden imzalayıp yazabilir. 4d'yi kurtaran şey, sahte düğümün üreticinin anahtarına sahip olmaması.
- **Tek adımlı kayıt geçersiz değil**, sadece kanıtı zayıf. Sistem hüküm vermiyor, adım sayısını ve süreyi gösteriyor.

## Tehdit modeli ve sınırlar: "Yapay zekâ bu sistemi kullanamaz mı?"

**Kullanabilir.** Testlerde tuvale Claude (bir yapay zekâ) tarayıcı otomasyonuyla çizdi: fareyi sürükleyerek 21 vuruş yaptı. Sistem bunları sıradan `canvas` adımları olarak kaydetti; 30 saniye kuralı çalıştı, mühür atıldı. Doğrulama sayfası o eseri bir insanın çizdiğinden ayırt edemez. CLAUDE.md'deki "sistem insan mı, yapay zekâ mı diye hüküm vermez; kanıtı gösterir" cümlesi bu sınırı tarif ediyor.

**Sistemin kanıtladıkları:**
- **Öncelik:** Bu görsel (ya da çok benzeri) en geç şu blokta, şu anahtarın elindeydi. ~~Geriye tarihlenemez (senaryo 4).~~ **(Düzeltme: senaryo 4, anahtarı olmayan bir saldırganın değişikliğini yakalıyor. Düğüm operatörü ise blokları geriye tarihleyebilir ve eser silebilir. Dış zaman damgası olmadan öncelik iddiası operatöre güvene dayanır.)**
- **Süreç:** Bu anahtar eseri şu sırayla, şu aralıklarla, şu ara hâllerden geçirerek üretti. Kaydın içeriği (imzalı alanlar) sonradan değiştirilemez; ama kaydın zincirden silinmesi ya da zamanının kaydırılması tek düğümde engellenmiyor.
- **Bütünlük:** Kayıtlar imzalı; araya adım eklenemez, başkası esere devam edemez.

**Kanıtlamadığı:** Tuvalin başında bir insanın mı, bir programın mı oturduğu.

**Kandırma yolları:**
1. **Tuvali otomasyonla kullanmak.** İnsan hızında ve ritminde çizilirse kayıt da insanınkine benzer.
2. **Sahte süreç üretmek.** Önce bitmiş görsel üretilir, sonra ondan geriye doğru ara hâller türetilir (örneğin görsel parça parça açığa çıkarılır).
3. **`record` ile klasör kaydetmek.** Ara görüntüler hazırlanır; dosya zamanları zaten üreticinin beyanı.

Sistem bunların hepsini **pahalılaştırıyor** (gerçek zamanlı, dakikalar süren, tutarlı ara adımlar gerekiyor), ama hiçbirini imkânsız kılmıyor.

**Açığı daraltma yolları (ileri çalışma):**
- **Süreç analizi:** Ara adımların doğal gelişim gösterip göstermediğine bakmak ("maske altından açılma" gibi tipik sahte desenleri yakalamak). Vuruş verisini (hız, basınç, duraksama) kaydetmek. Sınırı: Yapay zekâ insan çizim dinamiklerini de taklit edebilir; bu bir silahlanma yarışı.
- **Güvenilir donanım:** İmza anahtarını tarayıcı yerine çizim tabletinin ya da uygulamanın güvenli donanımına koymak. Bu, kaydın gerçekten o cihaz ve uygulamadan geldiğini kanıtlar, ama cihazı bir robotun kullanmadığını kanıtlamaz. Sektör standardı **C2PA (Content Credentials)**; bazı fotoğraf makineleri çektikleri fotoğrafı donanımda imzalıyor.
- **Kimlik bağlama:** Üretici anahtarını doğrulanmış bir kimliğe (e-Devlet, üniversite hesabı) bağlamak. İnsanlığı kanıtlamaz, ama **hesap verebilirlik** sağlar: Yalan beyan eden kişi bellidir.
- **Sinyalleri birleştirmek:** Adım sayısı, süre, gelişim deseni ve cihaz imzasından tek bir "kanıt gücü" düzeyi üretmek. Kesin "insan yaptı" damgası vermeden.

**Sunumda iddianın çerçevesi:**
- **Yanlış iddia:** "Sistem eseri bir insanın yaptığını kanıtlar." Kolayca çürütülür.
- **Doğru iddia:** "Sistem, bir görselin **kim tarafından, ne zamandan beri ve hangi süreçten geçerek** üretildiğine dair imzalı ve kurcalanması fark edilen bir kayıt tutar. Yapay zekâ bu kaydı taklit etmeye çalışabilir, ama başkasının kaydını sahiplenemez; geriye dönük uyduramaması ise kayıtların **dış zaman damgasıyla** çapalanmasını gerektirir. Bu da kanıt yükünü değiştirir: Tek adımda yüklenmiş bir görselle dakikalar süren, onlarca adımlı bir üretim kaydı aynı ağırlıkta değildir."
- Bu sınırı raporda **kendin dile getirmek**, sorunun bir zayıflık olarak değil, problemi doğru anladığının göstergesi olarak görülmesini sağlar.

## Algısal hash ve pHash: kavram notu

**Algısal hash** genel kavramın adı: görünüşü benzeyen görüntülere benzer parmak izi veren yöntemler ailesi. **pHash** bu ailenin belirli bir algoritması. Projede algısal hash olarak pHash kullanılıyor (`imagehash.phash`).

| Algoritma | Neye bakıyor | Özelliği |
|---|---|---|
| aHash (ortalama) | Her piksel ortalama parlaklıktan açık mı? | En basit, en kırılgan |
| dHash (fark) | Her piksel sağ komşusundan açık mı? | Hızlı, yeniden boyutlandırmaya dayanıklı |
| **pHash (algısal)** | Düşük frekanslı yapı (DCT) | JPEG ve küçültmeye en dayanıklılardan |
| wHash (dalgacık) | Dalgacık dönüşümü | pHash'e benzer, farklı matematik |

**pHash'in adımları:**
1. Gri tonlamaya çevir (renk atılır).
2. 32x32 piksele küçült (ince ayrıntı atılır).
3. DCT uygula (JPEG'in de kullandığı dönüşüm; görüntüyü kaba şekillerden ince ayrıntılara kadar frekanslara ayırır).
4. Sol üstteki 8x8 bloğu, yani en düşük frekansları tut.
5. Bu 64 değerin medyanını bul; büyükse 1, değilse 0 → 64 bit = 16 hex karakter (örneğin `e6b119cecc3172c6`).

JPEG ve küçültme çoğunlukla ince ayrıntıyı bozar; pHash ince ayrıntıyı zaten atıp sadece kaba yapıya baktığı için bu değişikliklerden etkilenmez. Aynı sebeple küçük bir ekleme (güneşi eksik 5. adım: 4 bit fark) da yakın çıkar.

**Koddaki adlar:** `perceptual.py` ve mühürdeki `perceptual_hash` alanı **genel kavramın** adını taşıyor; `phash_hex()` **belirli algoritmayı** çağırıyor. Böylece ileride başka bir algoritmaya geçilirse alan adı değişmek zorunda kalmıyor.

**Ölçüm: hangi değişikliğe dayanıklı?** (örnek ev çizimi, eşik ≤ 10 bit)

| Değişiklik | Mesafe | Sonuç |
|---|---|---|
| JPEG, %50 boyut, kalite 50 | 0 | eşleşir |
| Gri tonlama | 0 | eşleşir (renk yok sayılıyor) |
| Kenarlardan %5 kırpma | 8 | eşleşir (eşiğe yakın) |
| 5 derece döndürme | 12 | **kaçar** |
| Kenarlardan %20 kırpma | 28 | **kaçar** |
| Yatay ayna | 32 | **kaçar** |
| Sağdan %30 kırpma | 32 | **kaçar** |
| 90 derece döndürme | 40 | **kaçar** |

**Sınırlar (rapor için):**
- **Kırpma, döndürme ve aynalama pHash'i kolayca atlatıyor.** 5 derecelik döndürme bile yetiyor. Kopyalayan kişi görseli hafifçe döndürürse algısal eşleşme kaçar.
- **Renk yok sayılıyor:** Yeniden renklendirilmiş bir kopya, aslıyla aynı eser gibi eşleşir.
- **Küçük eklemeler ayırt edilemiyor:** Bir esere küçük bir öğe eklenmiş sürümü aslıyla eşleşir.
- **Eşik bir uzlaşma:** Eşiği yükseltmek daha çok kopyayı yakalar, ama alakasız görsellerin yanlışlıkla eşleşme riskini artırır.

**Gerçek dünyada:** Meta'nın **PDQ**'su ve Microsoft'un **PhotoDNA**'sı, platformların yasadışı içeriğin yeniden yüklenmiş kopyalarını bulmak için kullandığı algısal hash'ler. Aynı fikre dayanıyorlar, ama kırpma ve döndürmeye daha dayanıklı olacak şekilde tasarlanmışlar. Tersine görsel arama (Google Lens, TinEye) ise öğrenilmiş görsel özelliklerle (yapay sinir ağları) çalışıyor. Bunlar daha güçlü, ama sonuçları açıklamak ve doğrulamak daha zor.

## İyileştirme, 1. tur: 8 yönlü algısal arama

**Ne değişti:**
- **`perceptual.phash_variants(data)` (yeni):** Sorgulanan görüntünün 8 yönünü (4 dönüş × ayna) hash'liyor; her biri için kopyaya ne yapıldığını anlatan bir açıklama döndürüyor (örneğin "90° döndürülmüş", "270° döndürülmüş ve aynalanmış").
- **`blockchain.find_by_phash`:** Artık bir varyant listesi de kabul ediyor. Her mühür için en yakın varyantı ve açıklamasını (`transform`) döndürüyor. Eşit mesafede dönüşümsüz hâl tercih ediliyor.
- **CLI `verify` ve düğümün yeni `POST /lookup_similar` uç noktası** 8 yönü kullanıyor. Doğrulama sayfası `/phash` + `/lookup_phash` yerine bu uç noktayı çağırıyor ve dönüşümü "kopya 90° döndürülmüş" diye gösteriyor.
- **Veri modeli değişmedi:** Mühür aynı, mevcut kayıtlar geçerli. Değişiklik sadece doğrulama tarafında.
- **`bench_perceptual.py` (yeni):** Ölçüm tablosunu ve yanlış eşleşme kontrolünü yeniden üretiyor.
- **Testler:** `tests/test_perceptual.py` dosyasına 11 test eklendi (toplam 147).

**Ölçüm** (`python bench_perceptual.py`, eşik ≤ 10):

| Kopya | Tek yön | 8 yön | Sonuç |
|---|---|---|---|
| JPEG, %50 boyut | 0 | 0 | eşleşir |
| Gri tonlama | 0 | 0 | eşleşir |
| Kenarlardan %5 kırpma | 8 | 8 | eşleşir |
| 3° döndürme | 10 | 10 | eşleşir (eşikte) |
| **90° / 180° döndürme, yatay / dikey ayna, ayna + 90° + JPEG** | **32-40** | **0** | **eşleşir (yeni)** |
| 5° döndürme | 12 | 12 | kaçar |
| -8° döndürme | 18 | 18 | kaçar |
| Kenarlardan %20 kırpma | 28 | 28 | kaçar |
| Sağdan %30 kırpma | 32 | 22 | kaçar |

**Yanlış eşleşme:** 35 alakasız görselden (rastgele şekiller, farklı bir resim, ev çiziminin erken adımları) hiçbiri eşleşmedi; en yakını 16.

**Neden küçük açıları bu turda eklemedim:** Deneyde sorgu görüntüsünü ±2°…±10° geri döndürmek pek işe yaramadı (5°: 12 → 10). Sebebi: Döndürülmüş kopyanın köşeleri zaten boş; geri döndürünce yeni boş köşeler oluşuyor ve pHash bu köşeleri de hesaba katıyor.

## İyileştirme, 2. tur için deney (henüz uygulanmadı)

**Fikir:** Mühüre görüntünün **orta kırpımlarının** (%80 ve %60) pHash'leri de yazılsın. Doğrulamada sorgu görüntüsü 8 yön × küçük açılarla (±10°) döndürülür ve aynı orta bölgeler karşılaştırılır. Köşeler hesaba hiç girmez.

**Deney sonucu** (scratchpad betiğiyle):

| Kopya | Şimdi | Orta kırpımlarla |
|---|---|---|
| 3° / 5° / -8° döndürme | 10 / 12 / 18 | 2 / 2 / 0 |
| 5° döndürme + JPEG | 12 | 2 |
| Kenarlardan %10 / %20 kırpma | – / 28 | 0 / 0 |
| Ayna + %10 kırpma | – | 0 |
| Sağdan %30 kırpma | 32 | 16 (yine kaçar) |

Alakasız görsellerden yine hiçbiri eşleşmedi, ama en yakını 12'ye indi; güvenlik payı daralıyor. Bu yüzden eşiğin 8'e indirilmesi önerilir; kopyalar zaten 0-6 arasında.

**Maliyeti:**
- **Veri modeli değişiyor:** Mühüre bir alan eklenecek (örneğin `crop_hashes`). Canvas'ın imzaladığı JSON da değişecek.
- **Doğrulama yavaşlıyor:** 8 yön × 11 açı × 3 kırpım ≈ 264 pHash. Ölçülen: 240x180 görüntüde yaklaşık 15 ms, 800x560 tuval görüntüsünde yaklaşık 70 ms (sadece 88 varyant için); 264 varyant için birkaç yüz ms.
- **Çözemediği:** Tek taraftan (asimetrik) kırpma.

**Aynı turda eklenebilecek:** Rengin yok sayılması sorunu için mühüre bir renk hash'i (`imagehash.colorhash`). Yeniden renklendirilmiş bir kopya o zaman "benzer ama renkleri farklı" diye işaretlenebilir.

## İyileştirme: yapay sinir ağı tabanlı benzerlik (SSCD)

**Model seçimi:** Meta'nın **SSCD**'si (Self-Supervised Copy Detection, `sscd_disc_mixup`, ResNet-50 tabanlı, 99 MB). CLIP gibi genel amaçlı modeller **anlamsal** benzerliği ölçer ve iki farklı ev çizimini "benzer" bulur; kopya tespiti için yanlış araç. SSCD ise "aynı görselin değiştirilmiş kopyası mı?" sorusu için eğitilmiş. Kurulum: `torch==2.15.0` (139 MB) ve `models/sscd_disc_mixup.torchscript.pt` (git'e girmez).

**Eklenen ve değişen dosyalar, ana fonksiyonlar:**
- **`embedding.py` (yeni):**
  - `embed(data)`: Görüntüyü 512 boyutlu birim vektöre çeviriyor (kısa kenar 288 piksel, ImageNet normalizasyonu).
  - `embed_variants`: 8 yön (SSCD küçük açılara ve kırpmaya dayanıklı, 90°'lik dönüşlere değil).
  - `encode` / `decode`: Zincirde saklama için 512 × int8 → base64, 684 karakter; sıkıştırma kaybı kosinüste < 0,001.
  - `cosine`, `MIN_SIMILARITY = 0.65`, `available()` (model yoksa sistem pHash'e düşer).
- **`proof.Seal`:** Yeni isteğe bağlı alan `embedding` (varsayılanı boş, ama **imzaya her zaman dahil**). Bu bir **veri modeli değişikliği**: CLAUDE.md'deki seal alanlarına eklendi.
- **`blockchain.py`:**
  - `find_by_embedding(vectors)`: Mühürlerdeki gömmelerle kosinüs.
  - `find_similar(phashes, vectors)`: pHash ve SSCD sonuçlarını birleştiriyor; önce pHash eşleşmeleri (daha güçlü kanıt), sonra sadece SSCD ile bulunanlar. Her sonuçta `methods` alanı var.
- **`cli.py`:** `record` mühüre gömmeyi yazıyor; `verify` ikisini birlikte kullanıyor. `describe_similarity()` hangi yöntemle eşleştiğini yazıyor. Sadece SSCD ile eşleşenler "değiştirilmiş bir kopya OLABİLİR (zayıf kanıt)" etiketi alıyor.
- **`node.py`:**
  - `POST /fingerprint`: Tuvalin mührü için pHash ve gömme.
  - `/lookup_similar`: SSCD'yi de kullanıyor; model hesabı kilit dışında yapılıyor.
- **Web:** Tuval mühre `embedding` alanını yazıyor (boş olsa bile; yoksa JS ile Python'un `tx_id`'leri farklı çıkar). Doğrulama sayfası yöntemleri gösteriyor.
- **`make_sample.make_sketch()`:** Tuval benzeri serbest çizim üretiyor. **`tests/test_embedding.py`:** 11 test (model yoksa atlanıyor). Toplam: 158 test.

**Ölçüm ve kalibrasyon, adım adım:**
1. **İlk ölçüm kötüydü:** Küçük (240x180) ev çiziminde JPEG kopyası bile kaçtı (0,46). Başka ev çizimlerinin 12'si de eşleşti (0,94).
2. **Sebep 1, görüntü boyutu:** Aynı çizim 4 kat büyütülünce JPEG kopyası 0,94'e çıktı. Tuval görüntüleri 800x560 olduğu için gerçek kullanımda sorun değil.
3. **Sebep 2, alan uyumsuzluğu:** SSCD fotoğraflarla eğitildi; düz renkli, **aynı şablondan** çizilmiş görselleri ayırt edemiyor. Ortalama vektörü çıkarma (merkezleme) denendi, işe yaramadı.
4. **Asıl kullanım alanında** (tuval benzeri serbest çizimler) iyi çalışıyor. 40 çizim, 320 kopya, 1.560 farklı çift ile kalibrasyon:

| Eşik | Yakalanan kopya | Yanlış eşleşme |
|---|---|---|
| 0,55 | %98,8 | %2,44 |
| 0,60 | %98,1 | %0,13 |
| **0,65** | **%96,6** | **%0** |
| 0,70 | %91,6 | %0 |

**Sonuç, tuval çizimi, pHash + SSCD birlikte** (`python bench_perceptual.py`):
- 13 kopya türünün 13'ü yakalanıyor. pHash'in kaçırdığı **%5, %20 ve sağdan %30 kırpmayı SSCD buluyor** (0,71-0,93). Tarayıcıda: sağdan kırpılmış tuval kopyası, 0,95.
- 20 farklı tuval çiziminden hiçbiri eşleşmedi (SSCD en yüksek 0,52).

**Sınırlar (rapor için):**
- **Aynı kompozisyon:** Aynı şablondaki 12 farklı ev çiziminin 12'si SSCD'de eşleşiyor (pHash'te hiçbiri). Bu yüzden sadece SSCD ile bulunan sonuçlar kanıt değil, "olabilir" diye gösteriliyor. *(Sonradan: 113 gerçek eserle ölçüldü; aynı seri ve üsluptaki eserlerde bile yanlış eşleşme çıkmadı. Bkz. "Değerlendirme". Bu karışma, düz renkli yapay şablonlara özgü görünüyor.)*
- **Küçük görüntüler:** 240x180 gibi küçük görüntülerde (ve onların küçültülmüş kopyalarında) SSCD güvenilmez; pHash bu durumları zaten yakalıyor.
- **Ağırlık:** PyTorch ve model yaklaşık 240 MB indirme. Doğrulama 8 yön × model çağrısı (tuval boyutunda yaklaşık 0,5-1 sn). Test süresi 9 sn'den 23 sn'ye çıktı.
- **Açıklanabilirlik:** pHash'in neden eşleştiğini adım adım anlatabiliriz; SSCD'nin 512 sayısını anlatamayız. Kalibrasyon tablosu bu yüzden önemli.
- **İş parçacığı tuzağı (düzeltildi):** `torch.set_grad_enabled(False)` iş parçacığına özel; düğüm her isteği ayrı bir iş parçacığında işlediği için 500 hatası veriyordu. Artık her model çağrısında `torch.no_grad()` kullanılıyor.

## Arayüz: giriş sayfası ve touchpad modu

- **Adresler:** `/` artık Üretim İspatı giriş sayfası (`static/home.html`): tuvale ve doğrulamaya bağlantılar, "nasıl çalışır" bölümü, zincirdeki blok, mühürlü eser ve adım sayıları. Ara projeden kalan teknik ekran (cüzdan, kazma, peer, ham zincir) `/dugum` adresine taşındı (`static/dugum.html`, eski `index.html`). Bütün sayfaların üst kısmı birbirine bağlı.
- **Touchpad modu (tuval):** Dizüstünde düğmeyi basılı tutup kaydırmak zor olduğu için: **bir tıklama kalemi indirir**, imleç hareketi çizer, **tekrar tıklama kaldırır**. İmleç tuvalden çıkınca ya da Esc'e basılınca da kalkar; böylece araç çubuğuna giderken çizgi çekilmez. Kalem inikken tuvalin etrafında mavi çerçeve ve altta "Kalem inik" yazısı görünür. Tercih tarayıcıda hatırlanır. Bir iniş-kalkış bir vuruş sayılır; 20 vuruş ve 30 saniye kuralı iki modda da aynı.
- **Tarayıcıda denendi:** Düğmesiz çizim, tıklayarak kaldırma, tuvalden çıkınca kalkma, Esc, fare modunun bozulmadığı ve tercihin yenilemede korunduğu kontrol edildi.

## Sağlamlaştırma: zincirin diskte saklanması

**Sorun:** Zincir sadece bellekteydi. Düğüm kapanınca (Ctrl+C, port çakışması, yeniden başlatma) bütün kayıtlar gidiyordu; bu oturumda birkaç kez yaşandı. Demo için en büyük riskti.

**Eklenen ve değişen dosyalar:**
- **`storage.py` (yeni):**
  - `save_chain(path, bc)`: Zinciri JSON olarak **atomik** yazar: önce geçici dosya, `fsync`, sonra `os.replace`. Yazma yarıda kesilirse eski dosya bozulmadan kalır.
  - `load_chain(path, difficulty)`: Dosya yoksa yeni zincir döner. Varsa yükleyip **baştan doğrular** (PoW, bağlar, imzalar, eser kuralları). Geçersizse ya da zorluk uyuşmuyorsa `ChainFileError` verir.
- **`node.py`:** `create_app(difficulty, data_file=None)`. Zincir değiştiğinde (yalnızca `/mine` ve `/resolve`) `persist()` dosyaya yazar. Komut satırı seçenekleri:
  - Varsayılan dosya: `data/zincir_<port>.json` (her port ayrı; `.gitignore`'da).
  - `--data DOSYA` ile başka bir dosya, `--memory` ile eski davranış (sadece bellek).
  - Açılışta "N blok yüklendi" yazar; geçersiz dosyada **açılmayı reddeder**.
- **Testler ve `demo_scenarios.py`** dosya kullanmaz (bellekte çalışır). `tests/test_storage.py`: 13 test (toplam 171).

**Kararlar:**
- **Geçersiz dosyada sessizce boş zincirle başlamak yerine reddetmek:** Aksi hâlde kayıtlar fark edilmeden kaybolurdu. Kullanıcı dosyayı inceler ya da yedekleyip kaldırır.
- **Yüklerken baştan doğrulama:** Diskteki dosya da ağdan gelen zincir gibi güvenilmez kaynak sayılıyor. Elle değiştirilmiş bir adım zamanı imzayı bozduğu için yakalanıyor (gerçek düğümle denendi).
- **Bekleyen işlemler saklanmıyor:** Tuval her adımdan hemen sonra blok kazdığı için pratikte kalmıyor.

**Gerçek dünyada:** Bitcoin Core blokları `blk*.dat` dosyalarında, hızlı erişim için durumu (UTXO kümesi) ayrı bir veritabanında (LevelDB) tutar. Açılışta bütün zinciri baştan doğrulamak yerine kontrol noktaları kullanır. Bizim zincir küçük olduğu için baştan doğrulamak birkaç milisaniye sürüyor.

## Demo hazırlığı (DEMO.md) ve provada bulunanlar

- **`DEMO.md` (yeni):** Bir gün önce ve demodan 15 dk önce yapılacaklar, 8 adımlı demo akışı (her adımda ne söyleneceği), muhtemel sorular, sorun-çözüm tablosu, yedek plan.
- **Prova** (gerçek düğümle, adım adım ölçülerek): Bitir 1,7 sn, doğrulama 0,1 sn, algısal eşleşme 0,4 sn, yedek senaryolar 3 sn.
- **Bulunan hata: tuval tek bir ağ hatasından sonra adım kaydetmeyi bırakıyordu.** Adımlar bir söz (Promise) kuyruğunda sırayla işleniyor. Bir adım başarısız olunca kuyruk "reddedilmiş" kalıyor ve sonraki `.then(takeStep)` çağrıları hiç çalışmıyordu. Önce kanıtlandı (düğüm geri geldikten sonra 40 vuruş, 0 adım), sonra düzeltildi: hata kuyrukta yakalanıyor ve 5 sn sonra yeniden deneniyor (düğüm geri geldikten 3 sn sonra adım kendiliğinden kaydedildi). Ders: Testler hep "düğüm açık" durumunu deniyordu; arıza durumunu sadece prova ortaya çıkardı.
- **İnternet bağımlılığı kaldırıldı:** İmza kütüphanesi (`@noble/secp256k1` 2.1.0, 24 KB, MIT, bağımlılıksız) CDN yerine `static/vendor/` altında. Tarayıcıda dış adrese hiç istek gitmediği doğrulandı; `test_pages_work_offline_no_external_scripts` bunu koruyor.
- **Demo kolaylığı:** `record` tek bir dosyayı da kabul ediyor (indirilen dosya doğrudan tek adımlık eser olarak kaydedilebiliyor).
- **Kafa karıştıran durum:** `demo_scenarios.py` ile `make_sample.py` aynı ev çizimini kullanıyor. Aynı düğümde ikisi birden çalışırsa `verify` beklenenden fazla eser gösteriyor; DEMO.md'de uyarı var.

## Düzeltme: zaman iddiası (SWOT analizinden sonra)

Önceki notlarda ve DEMO.md'de "blok zamanı kaydın en geç ne zaman var olduğunu kanıtlar, geriye tarihlenemez" yazdım. **Bu, mevcut kurulumda yanlış.** Deneyle gösterildi:
- İki eserli bir zincir aldım. **Düğüm operatörü gözüyle** rakibin eserini içeren bloğu sildim, kalan blokların zamanını **1 yıl geriye** çektim ve hepsini yeniden kazdım (zorluk 4).
- Sonuç: Yeni zincir `is_valid() == True`, rakibin eseri yok, blok tarihi bir yıl önce. Süre: **0,11 saniye**.

**Neden:**
1. Blok zamanını kazan düğüm kendisi koyuyor. `_is_valid_next_block` zamanları hiç kontrol etmiyor (ne artış, ne gerçek saate yakınlık).
2. Zorluk 4'te PoW, bir saldırganı değil sadece bir demoyu yavaşlatacak kadar.
3. Tek düğüm var; "en uzun zincir" kuralının koruması, bağımsız ve dürüst bir çoğunluk olmadan işlemiyor.

**Hâlâ geçerli olanlar:** İmzalı kayıtların **içeriği** değiştirilemez. Başkasının eserine devam edilemez, araya adım sokulamaz, anahtarı olmayan biri geçmişi yeniden yazamaz (senaryo 4a-d).

**Geçerli olmayanlar:** Zaman ve öncelik iddiası. Operatör (ya da kendi düğümünü çalıştıran eser sahibi) blokları geriye tarihleyebilir, eser silebilir, sıralamayı değiştirebilir.

**Çözüm:** Blok hash'lerinin **bağımsız bir zaman kaynağına** çapalanması: RFC 3161 zaman damgası otoritesi ya da OpenTimestamps ile Bitcoin. Bloklar birbirine bağlı olduğu için bir bloğu çapalamak, ondan önceki bütün blokları da çapalar. → **Uygulandı:** bkz. "İyileştirme: dış zaman damgası (RFC 3161, DigiCert)".

**Ders:** "Blockchain" kelimesi, sistemin neyi kanıtladığı konusunda insanı kolayca fazla iyimser yapıyor. Her iddia, kimin neyi kontrol ettiği sorusuyla test edilmeli.

## Neden blockchain? (jüri sorusuna hazırlık)

**Kısa cevap:** Bu projede güvencenin çoğu imzalardan ve hash zincirinden geliyor, PoW'dan değil. PoW ve en uzun zincir kuralı, ancak **birbirinden bağımsız** birden fazla kurum düğüm çalıştırdığında anlam kazanıyor. Zaman ve öncelik için doğru araç ise dış zaman damgası (artık uygulandı, DigiCert).

**Hangi güvence hangi parçadan geliyor:**

| Güvence | Nereden geliyor | Tek düğümde var mı? |
|---|---|---|
| Kaydın içeriği değiştirilemez | Üreticinin imzası | ✓ |
| Araya adım sokulamaz, sıra bozulamaz | `prev_step_hash` bağı + imza | ✓ |
| Başkası esere devam edemez | Aynı üretici kuralı + imza | ✓ |
| Kayıt zincirden **silinemez** | Bağımsız çoğunluğun konsensüsü | ✗ (operatör silebilir) |
| Kayıt **geriye tarihlenemez** | Dış zaman damgası ya da bağımsız konsensüs | ✗ (0,11 sn'de yapıldı) → ✓ dış zaman damgasıyla yakalanıyor |
| Kim önce kaydetti | Yukarıdaki ikisi | ✗ |

**Seçeneklerin karşılaştırması:**

| Tasarım | Kime güvenmek gerekir | Silme / geriye tarihleme | Maliyet ve karmaşıklık |
|---|---|---|---|
| Merkezi veritabanı | Yöneticiye, her şey için | Fark edilmeden yapılabilir | En düşük |
| İmzalı, hash bağlı kayıt defteri (bizim tek düğüm hâlimiz) | Operatöre, zaman ve silme için | Yapılabilir, ama içerik değiştirilemez | Düşük |
| + Dış zaman damgası (RFC 3161 / OpenTimestamps) | Zaman damgası otoritesine ya da Bitcoin'e, sadece zaman için | Geriye tarihleme yakalanır; silme yakalanmaz (kanıt sahibi elindeki makbuzu gösterebilir) | Düşük; **uygulandı** (DigiCert) |
| Şeffaflık günlüğü (Certificate Transparency gibi Merkle günlükleri) | Hiç kimseye tek başına: izleyiciler tutarsızlığı yakalar | İkisi de yakalanır | Orta |
| Çok kurumlu blockchain (yetkili düğümler, PoA) | Kurumların çoğunluğuna | Çoğunluk anlaşmadıkça yapılamaz | Orta-yüksek |
| Kendi PoW'umuz, çok düğüm | Hesaplama gücünün çoğunluğuna | Küçük ağda ucuz bir saldırgan yapabilir | Yüksek, zayıf güvence |

**Bu projenin konumu:** Prototip, blockchain yığınını baştan yazarak öğrenmek için kuruldu (ara proje). Değerli kısmı, eser kayıtlarının **veri modeli**: imzalı, birbirine bağlı adımlar ve mühür. Bu model, yukarıdaki tasarımlardan herhangi birinin üzerine taşınabilir. Gerçek bir kullanım için önerilen yol: **imzalı kayıtlar + dış zaman damgası**, ileride ise birkaç bağımsız kurumun çalıştırdığı **yetkili düğümler** ya da bir **şeffaflık günlüğü**. Kendi PoW'umuz değil.

## İyileştirme: süreç paketi ve oynatıcı (commit-reveal)

**Sorun (SWOT W2):** Zincirde sadece hash'ler vardı, tuval ara PNG'leri atıyordu. Doğrulayan "6 adım" görüyor ama adımların neye benzediğini göremiyordu; eser sahibi bile sürecini sonradan gösteremiyordu.

**Çözüm:** Önce taahhüt, sonra ifşa (commit-reveal). Zincire yine sadece parmak izleri giriyor (taahhüt). Ara görüntüler üreticide bir **süreç paketinde** kalıyor. Üretici istediğinde paketi gösteriyor (ifşa) ve herkes her görüntünün parmak izini zincirdeki adımla karşılaştırabiliyor. Gizlilik korunuyor, süreç denetlenebilir hale geliyor.

**Eklenen ve değişen dosyalar:**
- **`package.py` (yeni):**
  - `build_package`: Sıkıştırmasız (STORED) zip yazar: `manifest.json` + `adimlar/adim_001.png`… Sabit tarih kullanıyor, aynı içerik aynı baytları veriyor.
  - `read_package`: Yalnızca sıkıştırmasız girdiler; sayı ve boyut sınırlı.
  - `check_package(manifest, files, work)`: Karşılaştırma **zincirdeki** `snapshot_hash` ile yapılıyor. Manifest sadece hangi dosyanın hangi adım olduğunu söylüyor; ona güvenilmiyor.
- **`static/zip.js` (yeni):** Tarayıcıda aynı biçimi yazar ve okur (CRC32 dahil). Dış kütüphane yok.
- **`cli.py`:** `record … --package surec.zip`, ve `verify-package surec.zip` (çıkış kodu: tutarsa 0, tutmazsa 2). `demo_scenarios.py` ayrıca `samples/senaryolar/1_surec.zip` üretiyor.
- **`node.py`:** `GET /work/<work_id>`: Eserin zincirdeki adımları ve mührü.
- **`static/canvas.html`:** Her adımın PNG'si bellekte tutuluyor. "Bitir"den sonra **"Süreç paketini indir (.zip)"** düğmesi çıkıyor. Paket indirilmeden sayfa kapatılırsa tarayıcı uyarıyor; ara görüntüler sadece sayfada.
- **`static/verify.html`:** Zip yüklenirse süreç doğrulanıyor. **Oynatıcı:** görüntü, önceki/oynat/sonraki düğmeleri, kaydırma çubuğu, adım başına ✓/✗ düğmeleri, zaman ve blok bilgisi. Paket tarayıcıdan çıkmıyor.
- **`tests/test_package.py` (yeni, 14 test):**
  - Gerçek paket doğrulanıyor.
  - Değiştirilmiş görüntü, sıralaması değiştirilmiş görüntüler ve eksik adım yakalanıyor.
  - **Yalan söyleyen manifest işe yaramıyor.**
  - Sıkıştırılmış ya da bozuk zip reddediliyor.
  - CLI ve düğüm uç noktası test ediliyor.

**Doğrulama (tarayıcıda ve Node.js ile):**
- Python paketi tarayıcıda 6/6 ✓. 3. adımın görüntüsü değiştirilmiş sahte paket "5/6, 3. adım ✗".
- Tuvalde çizilip indirilen paket 3/3 ✓, 0,1 sn. Oynatıcı adımları gezdi.
- `zip.js` ile Python `zipfile` arasında iki yönlü uyum, CRC kontrolü ve Türkçe dosya adlarıyla doğrulandı.
- **Test yöntemi dersi:** Base64 metni elle sayfaya taşırken 216 karakter kayboldu ve okuyucu "bozuk zip" dedi. Hata okuyucuda değil test verisindeydi. Dosyaları düğüm üzerinden ya da Node.js ile taşımak güvenilir çıktı.

**Sınırlar:**
- Paket **üreticinin elinde**. Kaybederse süreç gösterilemez (zincirdeki kayıt yine geçerli). Sayfa kapatma uyarısı bu yüzden var.
- Paket sahte bir süreci de içerebilir. Paket, zincire girmiş olanı **gösterir**; görüntülerin insan eliyle çizildiğini kanıtlamaz (tehdit modeli aynı). Ama artık süreç **gözle incelenebilir**: "maske altından açılma" gibi doğal olmayan desenler fark edilebilir.
- CLI ile kaydedilen eserlerde paket, klasördeki dosyalardan üretiliyor; tuvaldeki kadar anlık değil.

## İyileştirme: dış zaman damgası (RFC 3161, DigiCert)

**Sorun:** "Düzeltme: zaman iddiası" bölümündeki açık. Blok zamanını düğüm koyuyor; operatör blokları geriye tarihleyip 0,11 sn'de yeniden kazabiliyor.

**Çözüm:** Her yeni zincir ucunun hash'i DigiCert'in ücretsiz RFC 3161 zaman damgası otoritesine (`http://timestamp.digicert.com`) gönderiliyor. Otorite "bu özet en geç şu anda vardı" diye imzalı bir **makbuz** döndürüyor. Bloklar `previous_hash` ile bağlı olduğu için bir bloğun makbuzu, ondan önceki bütün kayıtları da kapsıyor. **Dışarı giden tek şey 32 baytlık blok hash'i;** görüntü, anahtar ya da eser bilgisi gitmiyor.

**Eklenen ve değişen dosyalar:**
- **`timestamping.py` (yeni):**
  - `request_token`: OpenSSL ile istek oluşturur, HTTP ile gönderir.
  - `verify_token`: `openssl ts -verify` ile imzayı, özeti ve sertifika zincirini (certifi'deki kök sertifikalara kadar) doğrular. Otorite adı makbuzun TSA alanından, alan boşsa imzalayan sertifikadan okunur (DigiCert bu alanı boş bırakıyor).
  - `anchor_bounds`: Her blok için onu kapsayan **en erken** makbuzu bulur (zincirin sonundan başına doğru tarar).
- **`node.py`:**
  - Arka plan işçisi her `/mine` ve `/resolve` sonrasında zincir ucunu çapalar. İnternet yoksa bir kez uyarır, 30 sn'de bir yeniden dener; kayıt işi durmaz.
  - `GET /anchors`: ham makbuzları döndürür. Eser cevaplarında her adımın bloğuna `anchor` eklenir (en geç zaman, otorite).
  - Seçenekler: `--tsa <adres>`, `--no-timestamp`.
- **`storage.py`:** Makbuzlar zincir dosyasında (`anchors`) saklanır. Açılışta **yeniden doğrulanır**; dosyaya elle yazılmış sahte makbuz sayılmaz.
- **`cli.py`:**
  - `verify` makbuzları `/anchors`'tan alır ve **düğüme güvenmeden kendisi doğrular**. Çıktı: "Bağımsız zaman (RFC 3161, …): ✓ doğrulandı", "İlk adım en geç …", "Mühür en geç …".
  - Beyan edilen zaman bağımsız zamandan 2 dk'dan fazla sonraysa "⚠ tutarsız beyan" uyarısı verir.
- **`static/verify.html`:** "Bağımsız zaman" satırı ve tabloda "Bağımsız zaman (en geç)" sütunu eklendi. Makbuz yoksa "YOK: zaman ve sıra düğüm operatörüne güvene bağlı" yazar.
- **`tests/test_timestamping.py` (17 test):**
  - Testlerden gerçek DigiCert'e istek gitmiyor. `LocalTSA` (tests/helpers.py), OpenSSL ile kendi kök sertifikasını ve zaman damgası sertifikasını üreten yerel, sahte bir otorite.
  - Başka özet, güvenilmeyen otorite ve kurcalanmış makbuz reddediliyor.
  - Kesinti sonrası yeniden deneme ve diske kalıcılık test ediliyor.
  - Düğümün uydurduğu makbuzu CLI saymıyor.
  - **Geriye tarihleme yakalanıyor** (`test_backdating_is_exposed_by_anchor`).

**Saldırı yeniden denendi:** Operatör blokları geriye tarihleyip yeniden kazınca blok hash'leri değişiyor. Eski makbuzlar yeni hash'lere uymuyor; yeni makbuz alınırsa da zamanı "bugün" oluyor. Yani geriye tarih ya kanıtsız kalıyor ya da kanıt onu yalanlıyor.

**Gerçek DigiCert denemesi (1 Aralık 2026, test düğümü 5011):**
- 6 adımlı örnek eser blok #1'e girdi. Makbuz 1 sn içinde geldi ve DigiCert Trusted Root G4 köküne kadar doğrulandı. İmzacı: "DigiCert SHA256 RSA4096 Timestamp Responder 2026 1".
- Düğüm yeniden açılınca makbuz diskten yeniden doğrulanıp yüklendi. CLI ve doğrulama sayfası "en geç 02:07:40" gösterdi.
- Aynı makbuz başka bir özetle doğrulanmak istenince OpenSSL "message imprint mismatch" ile reddetti.
- **Bulunan sorun:** DigiCert makbuzunda TSA ad alanı boş ("unspecified"). Ad, imzalayan sertifikadan okunacak şekilde düzeltildi ve teste bağlandı (`test_authority_name_from_signer_certificate`).

**Ne kanıtlıyor, ne kanıtlamıyor:**
- **Kanıtlıyor:** Kayıt makbuzdaki anda **en geç** vardı. Geriye tarihleme yakalanıyor.
- **Kanıtlamıyor:** **En erken** zamanı. Kayıt daha önce de var olmuş olabilir; adım zamanları hâlâ beyan.
- **Silme:** Operatör bir bloğu silerse makbuzunu da siler. Bunu yakalamak için makbuzun (ve bloğun) üreticide de saklanması gerekir; bu sonraki bir adım olabilir.
- **Güven:** DigiCert'e, sadece zaman için. Tek otoriteye bağımlılık var; ileride ikinci bir otorite ya da OpenTimestamps (Bitcoin) eklenebilir.
- **Gecikme:** Makbuz blok kazıldıktan sonra alınıyor. İnternet yoksa, makbuz alınana kadar o bloklar "YOK" görünüyor.

## Sadeleştirme: zincir artık sadece bir kayıt defteri (SWOT W4)

**Sorun:** Ara projeden kalan coin, bakiye, madenci ödülü, para transferi ve mesaj alanı Üretim İspatı'nın problemiyle ilgisizdi. Kodu anlamayı zorlaştırıyor ve "neden bir kripto para var?" sorusunu davet ediyordu.

**Ne kaldırıldı:**
- `transaction.py` (transfer, coinbase, ödül, mesaj) ve testleri (`test_transactions.py`, `test_messages.py`, 35 test).
- `blockchain.py`: bakiye durumu, coinbase kuralları, `get_balance`. Ayrıca tekrar gönderme (replay) izleme kümesi: artık gerekmiyor, çünkü tekrar gelen bir adımın numarası tutmuyor, tekrar gelen mühür de zaten mühürlü esere çarpıyor (`test_replayed_step_rejected` hâlâ geçiyor).
- `node.py`: `/balance` uç noktası. `/mine` artık ödül adresi istemiyor.
- `static/dugum.html` (334 → 195 satır): cüzdan, bakiye, para gönderme ve mesaj formu. Bloklarda artık adım ve mühür kayıtları ve (varsa) dış zaman damgası görünüyor.

**Ne kaldı (ara projenin özü, dokunulmadı):** blok ve hash bağı, PoW, cüzdan (anahtar çifti), imzalı kayıtlar, çok düğümlü ağ, en uzun zincir kuralı. Çekirdek ve testlerde toplam 659 satır silindi, 79 satır eklendi.

**Kararlar:**
- **Boş blok geçerli.** Bekleyen kayıt yoksa `/mine` boş blok kazar. Ağ ve konsensüs katmanı (ve testleri) böylece değişmedi.
- **İsimler korundu:** `add_transaction`, `pending_transactions`, `/transactions`. Bloktaki her kayıt hâlâ bir "işlem"; isimleri değiştirmek ağ katmanına ve JS'e dokunmayı gerektirirdi, kazanç yoktu.
- **Dosya biçimi 2'ye çıktı.** Eski (coin'li) zincir dosyası "kurcalanmış" diye değil, "eski biçim" diye anlaşılır bir hatayla reddediliyor (`test_old_coin_format_refused_with_clear_message`).
- **`demo.py`** (3 düğümlü ağ demosu) silinmedi, kayıtlarla çalışacak şekilde dönüştürüldü: kayıtlar düğümler arasında yayılıyor, mühürden sonra adım reddediliyor, geride kalan düğüm zinciri yakalıyor. Düğümleri bellekte ve dış zaman damgası almadan başlatıyor (diske ve DigiCert'e bir şey gitmiyor).
- Bir test anlam değiştirdi: `test_rewriting_whole_tail_makes_chain_valid_again` eskiden imzasız coinbase alanını değiştiriyordu. Zincirde imzasız kayıt alanı kalmadığı için artık **blok zamanını 1 yıl geriye çekip** kuyruğu yeniden kazıyor: zincir kurallarıyla yakalanmıyor, dış zaman damgasıyla yakalanıyor. "Düzeltme: zaman iddiası" bölümündeki dersin test hâli.

## Değerlendirme: gerçek eserlerle eşik ölçümü ve sahtecilik maliyeti (SWOT W5, W11)

### 1) Algısal eşikler gerçek eserlerde tutuyor mu?

**Veri (`eval_data.py`):** Cleveland Museum of Art Open Access'ten 113 CC0 eser. Gruplar: Rembrandt, Goya (Caprichos serisi), Piranesi, Dürer, Hiroshige, Monet, Winslow Homer ve Degas, ayrıca farklı sanatçılardan 24 çizim. Aynı sanatçı ve aynı seri grupları bilerek seçildi: en zor yanlış eşleşme adayları bunlar. 512 px'e küçültülüp `samples/gercek/` altında (git dışı). İndirme 45 MB sürdü; önceden 25 MB tahmin etmiştim, görseller iki örnekten büyük çıktı.

**Yöntem (`eval_perceptual.py`, ~13 dk):** Doğrulamanın yaptığının aynısı: sorgu 8 yönde denenir, kayıttaki SSCD gömmesi int8. İki şey ölçüldü:
- Her eserin 15 türde kopyası bulunuyor mu (1.695 kopya)?
- Her eser diğer 112 esere karşı sorgulanınca yanlış eşleşme çıkıyor mu (12.656 çift)?

Ham sonuç `samples/gercek/olcum.json`; `--analiz` tabloları yeniden üretir.

**Kopyalar (mevcut eşiklerle: pHash ≤ 10 ya da SSCD ≥ 0,65): %97,9 bulundu (1.660/1.695).**

| Kopya türü | pHash | SSCD | İkisi birlikte |
|---|---|---|---|
| JPEG %50 boyut kalite 50, ekran görüntüsü, gri, parlaklık, filigran | %100 | %97-100 | **%100** |
| 90°/180° döndürme, ayna, ayna+90°+JPEG | %100 | %97-100 | **%100** |
| Kenarlardan %5 kırpma | %48 | %100 | **%100** |
| Sağdan %30 kırpma | %0 | %100 | **%100** |
| 3° döndürme | %73 | %100 | **%100** |
| Kırpma %10 + JPEG + ayna | %1 | %96 | **%96** |
| -8° döndürme | %10 | %93 | **%93** |
| Kenarlardan %20 kırpma | %0 | %81 | **%81** |

**Yanlış eşleşme: gerçekte 0.**
- İlk tabloda SSCD'de 8 yanlış eşleşme göründü. Hepsi Hiroshige'nin iki triptiğindeydi: müze envanter numaraları `1924.967` ile `1924.967.a/c`, `1930.183` ile `1930.183.b/c`.
- Görüntülere bakınca anlaşıldı: bunlar triptiğin **tamamı** ile **tek bir paneli**. Yani aynı eserin üçte birlik kırpılmış parçası. SSCD doğru bulmuş, etiket yanlıştı.
- Bu çiftler çıkarılınca kalan **12.640 gerçekten farklı eser çiftinde** sonuçlar:
  - **pHash 0** yanlış eşleşme; en yakın çift 12 bit (eşik 10, Rembrandt'ın iki otoportre gravürü).
  - **SSCD 0** yanlış eşleşme; en yüksek benzerlik 0,57 (eşik 0,65, Goya Caprichos 12 ve 32 numaralı levhalar: aynı seri, aynı üslup).
- Aynı triptiğin farklı panelleri (sol ve sağ, içerik farklı) 0,23-0,41'de kaldı: doğru biçimde eşleşmedi.

**Eşik taraması** (kopyaların bulunma oranı / farklı eserlerin yanlış eşleşme oranı, triptik çiftleri dahil):
- pHash ≤ 8: %66/%0 · **≤ 10: %69/%0** · ≤ 12: %72/%0,03 · ≤ 16: %78/%0,75
- SSCD ≥ 0,60: %99/%0,08 · **≥ 0,65: %98/%0,06** · ≥ 0,75: %87/%0,02 · ≥ 0,80: %78/%0

**Sonuç:**
- Eşikler değiştirilmedi. pHash'te 10 ile en yakın farklı çift (12) arasında sadece 2 bit pay var: yükseltilmemeli.
- SSCD 0,60'a indirilirse bulma oranı %99'a çıkar, ama en benzer farklı çiftle (0,57) aradaki pay 0,03'e düşer. 113 eserle bu kadar ince ayar savunulamaz.
- Yapay ev şablonlarındaki karışma gerçek eserlerde görülmedi. Zayıf noktalar **%20 kırpma** (%81) ve **-8° döndürme** (%93).
- Sınır: 113 eser küçük bir örnek. Çizgi film, logo ya da düz renkli dijital illüstrasyon bu veride yok; yapay ev şablonları bu türe daha yakındı.

### 2) Sahtecilik maliyeti: hazır bir görsele sahte süreç uydurmak

**Yöntem (`eval_forgery.py`, ~2 dk, bellekte geçici düğüm):**
- Hazır görsel olarak bir Degas çizimi alındı (bir yapay zekâ çıktısının yerine).
- Üç sahte süreç üreticisiyle 20 adım üretildi:
  - **Maske ile açma:** görsel karo karo açılıyor.
  - **Kabadan inceye:** pikselli hâlden net hâle.
  - **Sahte fırça:** açgözlü dikdörtgen darbelerle yaklaşıp son adımda asıl görsele sıçrıyor.
- Her süreç iki biçimde gönderildi:
  - **Toplu:** 1 saatlik süreç beyan edildi, bütün adımlar tek seferde gönderildi.
  - **Damla damla:** her adım üretildiği anda kendi bloğunda kazıldı, tuval gibi.

| Üretici | Üretim süresi | Toplu gönderim | Damla damla gönderim |
|---|---|---|---|
| Maske ile açma | 0,00 sn | ✓ kabul, **"toplu … 1 sa süre yalnızca beyan"** | ✓ kabul, **"canlı"** |
| Kabadan inceye | 0,00 sn | ✓ kabul, "toplu" | ✓ kabul, "canlı" |
| Sahte fırça | 0,21 sn | ✓ kabul, "toplu" | ✓ kabul, "canlı" |

**Bulgular:**
- **Sahte süreç üretmek bedava, sistem kabul ediyor.** Beklenen sonuç: sistem hüküm vermiyor.
- **Toplu gönderim iz bırakıyor.** Bütün adımlar tek bloğa düşüyor. Bu bulgu üzerine doğrulamaya **"Kayıt biçimi"** satırı eklendi (aşağıda).
- **Damla damla gönderim, tuvaldeki gerçek çizimden zaman bilgisiyle ayırt edilemiyor.** Bedeli yalnızca gerçek zaman: 1 saatlik "canlı" görünen süreç 1 saat bekleme ister. İnsan emeği sıfır ve bir betik bunu aynı anda çok sayıda eser için yapabilir. Yani sistem sahteciliği **engellemiyor**; maliyeti insan emeğinden saat zamanına çeviriyor ve toplu sahteciliği görünür kılıyor.
- **Süreç paketinde görülebilecek izler** (tanımlayıcı, karar kuralı değil):

| Süreç | Son adımda değişen pikseller | Tek seferde son hâline ulaşan pikseller |
|---|---|---|
| Maske ile açma | %6 | **%100** |
| Kabadan inceye | %2 | %24 |
| Sahte fırça | **%20** (son adımda "sıçrama") | %44 |
| Örnek ev çizimi (yapay, insan değil) | %2 | %75 |

"Maske ile açma" gibi kaba sahtecilik paket açılınca belli oluyor (her piksel bir kez ve doğrudan son değeriyle). Ama sahte fırça yapay ev çiziminden bile "daha boyanmış" görünüyor. **Gerçek insan çizimi verisi olmadan** bu izlerden bir kural çıkarılamaz; çıkarılırsa da sahteci kurala göre üretir. Sistemin "hüküm vermez, kanıtı gösterir" duruşu bu deneyle desteklendi.

### 3) Deneyden çıkan özellik: "Kayıt biçimi" satırı

- **`recording.py` (yeni):** `recording_mode` adımların zincire giriş zamanlarının yayılımını beyan edilen süreyle karşılaştırır. Dört sonuç var:
  - **tek adım:** süreç kaydı yok.
  - **toplu:** bütün adımlar tek blokta; süre yalnızca beyan.
  - **canlı:** zincire giriş yayılımı beyanın en az %80'i.
  - **kısmen canlı:** arada kalanlar.
- Bütün adımlarda dış zaman damgası varsa **bağımsız zaman** kullanılır, yoksa düğüm saati. Böylece blok saatlerini uyduran bir operatör de yakalanır: blok zamanları yayılmış ama makbuzların hepsi aynı ana aitse sonuç "toplu" çıkar.
- Düğüm her eser cevabına `recording` alanını ekliyor. Doğrulama sayfası ve CLI (`Kayıt biçimi:` satırı) aynı metni gösteriyor; CLI kendi doğruladığı makbuzlarla hesaplıyor.
- **`tests/test_recording.py` (7 test):**
  - Her biçim için birim testler.
  - Operatörün blok saatini uydurması.
  - CLI ile klasör kaydı "toplu", adım adım kayıt "canlı" çıkıyor.
- Sınır: **"canlı" insan demek değil.** Doğrulama sayfasında etiketin üzerine gelince bu not görünüyor.

## Krita eklentisi (SWOT W6: "gerçek sanatçılar bizim tuvalimizde çizmez")

**Amaç:** Süreci sadece bizim web tuvalimizde değil, sanatçıların kullandığı gerçek bir araçta kaydetmek. Krita açık kaynaklı ve Python eklenti arayüzü var. Eklenti, tuvalin yaptığının aynısını Krita'da yapıyor: belgenin ara hâllerinin parmak izini alıp imzalıyor, düğüme gönderiyor, her adımı kendi bloğunda kazdırıyor; "Bitir"de mühürlüyor ve süreç paketini veriyor.

**Dosyalar (`krita_eklenti/`):**
- **`uretim_ispati/kayit.py`:** Çekirdek. Krita'ya ve Qt'ye bağlı değil.
  - `signed_record`: `proof._SignedRecord` ile aynı imza.
  - `build_package`: `package.build_package` ile bayt bayt aynı paket.
  - `Recorder`: adım (değişiklik yoksa adım yok), mühür (algısal hash düğümün `/fingerprint`'inden), paket.
  - Ağ için sadece standart kütüphane (`urllib`).
- **`uretim_ispati/kontrol.py`:** Denetleyici. Ağ, imza ve kazma tek bir arka plan işçisinde sırayla yapılıyor: Krita donmuyor, adımlar sıra dışı gitmiyor. Bir adım sürerken gelen tık atlanıyor. Bitmiş PNG ve paket dosyalarını da işçi yazıyor.
- **`uretim_ispati/docker.py`:** Krita paneli. Düğüm adresi, eser, adım sayısı, son blok, durum; düğmeler: "Kaydı başlat", "Şimdi adım al", "Bitir ve PNG kaydet…", "Süreç paketini kaydet…". 30 sn'lik zamanlayıcı. Belgenin birleşik görüntüsünü (`projection`) GUI iş parçacığında alıyor, PNG'ye çevirmeyi işçiye bırakıyor. Krita 5 (PyQt5) ve Krita 6 (PyQt6) için iki yönlü içe aktarma.
- **`uretim_ispati/vendor/`:** `ecdsa` 0.19.2 ve `six` 1.17.0 (MIT, saf Python, lisans dosyalarıyla). Krita'nın kendi Python'unda ecdsa yok. İndirilmedi: projenin `.venv`'inden kopyalandı (testleri hariç, 328 KB).
- **`uretim_ispati.desktop`, `manual.html`:** Krita'nın eklentiyi tanıması ve eklenti yöneticisindeki kısa kılavuz.
- **`kur.sh`:** Eklentiyi Krita'nın eklenti klasörüne kopyalar (macOS: `~/Library/Application Support/krita/pykrita`, Linux: `~/.local/share/krita/pykrita`).

**Kararlar:**
- **Üç katman** (çekirdek, denetleyici, panel): Krita olmadan test edilebilen kısım olabildiğince büyük, Krita'ya bağlı kısım olabildiğince ince.
- **Adım sıklığı:** Krita'nın Python arayüzü fırça vuruşlarını bildirmiyor. Bu yüzden "her 20 vuruşta" yerine "her 30 saniyede, görüntü değiştiyse" adım alınıyor; ayrıca "Şimdi adım al" düğmesi var.
- **Doğrulanacak dosya:** "Bitir" hash'i alınan PNG baytlarının aynısını kaydediyor. Krita'nın kendi "Dışa aktar"ı bayt bayt farklı bir PNG üretebilir; o dosya tam eşleşmede değil, ancak algısal eşleşmede bulunur.
- **Anahtar:** `~/.uretim-ispati/uretici.key` (izin 600). `wallet.py` ile aynı biçimde, yani CLI de aynı anahtarı kullanabilir.
- **Kayıt biçimi:** Her adım ayrı blokta kazıldığı için doğrulamada "canlı" görünüyor (`test_controller_flow`).

**Testler (`tests/test_krita.py`, 11 test):**
- **Biçim uyumu:** Eklentinin imzaladığı kayıtlar projenin doğrulayıcısından geçiyor; anahtar dosyası `wallet.py` ile uyumlu; paket `package.py` ile bayt bayt aynı.
- **Çıplak Python:** `-I -S` ile site-packages kapalıyken, yani Krita'nın Python'u gibi, eklentinin kendi `ecdsa` kopyası kullanılıyor ve imza geçerli.
- **Uçtan uca (gerçek düğüm):** adımlar, değişiklik algılama, mühür, CLI `verify` ve `verify-package`, düğüm kesintisinden sonra aynı adım numarasıyla devam.
- **Denetleyici:** akış, meşgulken tık atlama, hata durumu.
- **Panel duman testi:** Sahte `krita` ve `PyQt5` modülleriyle düğme → denetleyici → dosya bağlantıları ve belge kapanınca durma. Bu test Qt'nin kendisini DENEMEZ.
- **Kurulum betiği:** Geçici bir HOME'a kurulum; kurulan kopya çıplak Python'da içe aktarılabiliyor.

**Gerçek Krita'da deneme (1 Aralık 2026, Krita 5.3.5, macOS):**
- Kurulum: `krita-5.3.5-signed.dmg` resmî KDE sunucusundan indirildi (392 MB). SHA-256 yayımlanan değerle tuttu; Apple imzası geçerli, uygulama onaylı (notarized). Eklenti `kur.sh` ile kuruldu ve `~/Library/Preferences/kritarc` içine `[python] enable_uretim_ispati=true` yazılarak etkinleştirildi; eklenti yöneticisinde işaretlemek gerekmedi.
- Krita eklentiyi tanıdı: Türkçe arayüzde **Ayarlar > Paneller > Üretim İspatı**.
- A4 belgede (2480x3508) kayıt başlatıldı, bir ev çizildi. **5 adım** düğüme gitti. 2. adımı 30 sn'lik zamanlayıcı kendisi aldı, diğerleri "Şimdi adım al" ile alındı. "Bitir ve PNG kaydet…" mühürledi ve `eser-fa71592c.png` dosyasını yazdı (107 KB).
- CLI `verify`: KAYIT BULUNDU, 5 adım, araç `krita`, **kayıt biçimi canlı** (DigiCert'in bağımsız zamanına göre zincire giriş 45 sn, beyan 48 sn), DigiCert makbuzları doğrulandı.
- `verify-package` ve doğrulama sayfası: **5/5 adım ✓**; oynatıcı Krita'daki süreci adım adım gösterdi.
- Böylece Krita'nın kendi Python'unda şunların hepsi çalıştı: `projection()` ile görüntü alma, QImage'ı arka planda PNG'ye çevirme, eklentiyle gelen `ecdsa` ile imza, `urllib` ile düğüm bağlantısı.
- **Bulunan ve düzeltilen sorun:** Panel alanı kısa olunca içerik sıkışıyordu ve "Düğüm" satırı başlığın altında kırpılıyordu. İçerik bir kaydırma alanına (`QScrollArea`) alındı. Krita yeniden başlatılınca satırlar düzgün görüldü.
- Notlar: macOS'un kaydetme penceresi ayrı bir sistem servisi olduğu için otomatik denemede "Save"e kullanıcı bastı. Ekran kontrolüyle tuvalde sadece düz çizgiler çizilebildi; kısa çizgiler nokta olarak çıktı. Bunlar deneme yöntemine ait, eklentiye değil.

**Sınırlar (dürüstçe):**
- Deneme tek bir bilgisayarda ve Krita 5.3.5 (PyQt5) ile yapıldı. Krita 6 (PyQt6) için yazılan yol denenmedi.
- Büyük tuvallerde `projection()` 30 sn'de bir GUI iş parçacığında bellek kopyası yapıyor (4000x3000 için ~48 MB); fark edilir bir takılma olursa küçültülmüş anlık görüntü alınabilir.
- Krita'nın kendi geri alma (undo) geçmişi ya da katmanları kaydedilmiyor; sadece birleşik görüntü kaydediliyor (tuvaldeki gibi).

## İyileştirme: taşınabilir kanıt paketi (güncel SWOT, 2. öneri)

**Sorun:** Kanıt düğümde yaşıyordu.
- Düğüm kapanır ya da operatör bir bloğu silerse, üreticinin elinde görüntüler kalır ama imzalı kayıtlar ve zaman damgası makbuzları gider.
- Doğrulama sayfası, CLI'ın aksine, düğümün söylediğine güveniyordu.
- Krita testinden sonra test zinciri silinince `eser-fa71592c.png` doğrulanamaz hâle geldi; bu sorunun küçük bir örneğiydi.

**Çözüm:** Süreç paketinin içine `kanit.json`. Paket hiçbir düğüme sormadan doğrulanır. İçinde:
- Eserin kayıtlarını içeren blokların **tam metni**. Blok hash'i bu metnin SHA-256'sı, metin değişirse hash tutmaz.
- Her bloktan, zaman damgası almış ilk sonraki bloğa kadar aradaki bloklar. `previous_hash` bağı sayesinde sonraki bloğun makbuzu öncekileri de kapsar.
- O blokların **RFC 3161 makbuzları**.

Güven artık düğümde değil; iki yerde:
- **İmzalar:** üreticinin anahtarı.
- **Makbuzlar:** zaman damgası otoritesi ve kök sertifika.

**Eklenen ve değişen dosyalar:**
- **`kanit.py` (yeni):**
  - `build_proof`: düğüm tarafı, kanıtı oluşturur.
  - `verify_proof`: düğümsüz doğrulama. Blok metinlerinin hash'ini ve PoW'u yeniden hesaplar, imzaları denetler. Sıra kuralları için zincirin **kendi** fonksiyonlarını kullanır (`Blockchain._apply_step/_apply_seal`), yani kurallar iki yerde ayrı yazılmadı. Makbuzları `openssl ts -verify` ile kök sertifikalara (certifi) kadar doğrular.
- **`block.py`:** `content_json()`, hash'i alınan metnin kendisi; kanıt bu metni olduğu gibi taşır.
- **`node.py`:** `GET /proof/<work_id>`. `complete=False` dönerse bazı kayıtların makbuzu henüz gelmemiştir.
- **Paketi üretenler:**
  - **Tuval:** "Süreç paketini indir", makbuz gelmediyse 20 sn'ye kadar bekler; durum satırında kanıtın tam olup olmadığı yazar.
  - **CLI:** `record --package` aynı şekilde bekler. Yeni `update-package` komutu, makbuz sonradan gelirse paketin kanıtını yeniler.
  - **Krita:** "Süreç paketini kaydet…" aynı şekilde bekler.
  - Hepsinde, kanıtsız eski paketler eskisi gibi düğümden doğrulanıyor.
- **`cli.py verify-package`:** `kanit.json` varsa **düğümsüz** doğrular: "Kanıt: DÜĞÜMSÜZ doğrulandı (paketin içinden): N blok (hash ve PoW), kayıt imzaları ve sıra kuralları, K RFC 3161 makbuzu kök sertifikaya kadar", ayrıca bağımsız zaman ve kayıt biçimi.
- **`static/kanit.js` (yeni):** Aynı doğrulama **tarayıcıda**:
  - **Python'la aynı metin:** Sayıları metin olarak saklayan küçük bir JSON okuyucusu var (`1700000040.0` ile `1700000040` farklı yazılır); Python'un `json.dumps(sort_keys=True)` çıktısı birebir yeniden üretilir, kayıt kimlikleri tutar.
  - **İmzalar:** secp256k1, eklentiyle gelen noble kütüphanesiyle. Python'un `ecdsa`'sı düşük-S'ye zorlamadığı için `lowS: false`.
  - **RFC 3161, WebCrypto ile:** Makbuzun CMS imzası; imzalı özniteliklerdeki özetin zaman damgası bilgisine (TSTInfo) uyması; makbuzun bu bloğun hash'i için olması; imzalayan sertifikanın "zaman damgası" kullanımı (EKU) ve geçerlilik süresi; sertifika zincirinin **sabitlenmiş kök anahtara** (DigiCert Trusted Root G4, certifi'den) kadar RSA imzaları ve ara sertifikaların "CA" olması.
- **`static/verify.html`:** Paket `kanit.json` içeriyorsa düğüme sormuyor. "Kanıt: ✓ düğümsüz doğrulandı (bu tarayıcıda, paketin içinden)" satırı var; kanıtsız pakette "eser bu düğümün zincirinden doğrulandı (düğüme güvenilir)" yazıyor.
- **Krita (`kayit.py`, `kontrol.py`):** `fetch_proof` ve kanıtlı paket. Paket yine `package.py` ile bayt bayt aynı.

**Testler (22 yeni, toplam 214):**
- **`tests/test_kanit.py` (13 test):**
  - Düğüm kapalıyken doğrulama.
  - Canlı kayıtta her bloğun makbuzu.
  - Sonraki makbuzun önceki bloğu kapsaması.
  - **Asıl senaryo:** paket CLI ile kaydediliyor; operatör eseri içeren bloğu siliyor (düğüm "KAYIT YOK" diyor); sonra düğüm tamamen kapanıyor. `verify-package` yine **3/3, DÜĞÜMSÜZ doğrulandı** diyor.
  - `update-package`, kanıtsız paketin hâlâ düğümden doğrulanması.
  - Kurcalama: blok metni değiştirilmiş; değiştirilip PoW'u yeniden yapılmış (imza yakalıyor); adım bloğu çıkarılmış; makbuz bozulmuş; güvenilmeyen otorite; yanlış biçim.
  - Krita Recorder'ın kanıtlı paketi.
- **`tests/test_kanit_js.py` (9 test), `tests/kanit_node.mjs`:** `kanit.js` **Node.js'te** çalıştırılıyor. Bu, projenin ilk otomatik JS testi (SWOT W9).
  - Python ile aynı sonuç: makbuz zamanları, kayıt biçimi metni, üretici adresi.
  - Python JSON metninin birebir yeniden üretilmesi (Türkçe ve emoji, kontrol karakterleri, `1e-05`, `1700000040.0`).
  - Aynı kurcalamaların reddi.
  - **Gerçek bir DigiCert makbuzu** (`tests/fixtures/digicert_kanit.json`): Python certifi ile, tarayıcı kodu sabitlenmiş G4 köküyle doğruluyor. Başka bir köke güvenen doğrulayıcı reddediyor.

**Tarayıcıda uçtan uca deneme (gerçek DigiCert, test düğümü 5011):**
- Tuvalde çizildi, mühürlendi, paket indirildi: `kanit.json` içinde 2 blok ve 2 makbuz; durum satırı "taşınabilir kanıtla: düğüm olmadan doğrulanır".
- Sonra düğüm kapatıldı, **zinciri silindi** ve boş zincirle yeniden açıldı (uzunluk 1).
- Paket doğrulama sayfasına yüklendi: **"SÜREÇ DOĞRULANDI … kanıttaki imzalı kayıtla birebir aynı"** ve "✓ düğümsüz doğrulandı … 2 RFC 3161 makbuzu (DigiCert Trusted Root G4 köküne kadar)". Düğümün zincirinde eserin hiçbir kaydı yokken.

**Ne değişti, ne değişmedi:**
- **Kapanan açıklar:** Operatörün bloğu silmesi artık kanıtı yok etmiyor; makbuzu elinde tutan üretici var olduğunu kanıtlayabiliyor. Doğrulama sayfası düğüme güvenmek zorunda değil. Kanıt e-postayla gönderilebilir, yıllar sonra bile çevrimdışı doğrulanabilir (DigiCert'in kök sertifikası geçerli kaldıkça).
- **Blockchain'in rolü:** Kanıt artık zincirin kendisine bağlı değil. Zincir; kayıtları bloklarda toplayan, makbuzu blok başına alan (her kayda ayrı makbuz gerekmez) ve çok düğümlü çoğaltma sağlayan bir **toplama ve yayma katmanı**. Jüriye söylenecek dürüst cevap bu.
- **Sınırlar:**
  - Tarayıcı sertifika iptal (CRL/OCSP) denetimi yapmıyor; sadece RSA imzalı makbuzları ve tek bir sabitlenmiş kökü (DigiCert G4) tanıyor. Başka bir otoritenin makbuzu tarayıcıda "köke ulaşmıyor" der; CLI tüm certifi kökleriyle doğrular.
  - Makbuz zamanı saniye çözünürlüklü. 1 saniyeden kısa aralıklı adımlarda kayıt biçimi yanıltıcı olabilir; gerçek çizimde adımlar saniyeler ile dakikalar arası olduğundan sorun değil, ama bir testte görüldü.
  - Kanıt "**en geç** şu anda vardı" der; "en erken" zamanı hâlâ kanıtlamaz.

## Tek sistem: kontrol merkezi (web paneli)

**Sorun:** Sistem altı ayrı girişe ve arka planda dağınık betiklere bölünmüştü:
- Tarayıcı sayfaları: tuval, doğrulama, düğüm ekranı.
- Krita eklentisi.
- Terminal: `cli.py` komutları, `demo.py`, `demo_scenarios.py`, `eval_*.py`, `kur.sh`.

Neyin nerede olduğunu ve hangi parçanın neyi yaptığını görmek zordu.

**Karar:**
- **Tek web paneli.** Bütün girişler aynı uygulamada, aynı üst menüyle. Terminal zorunlu değil, ama her işin komut satırı karşılığı panelde yazıyor (sistemi öğrenirken eşleştirmek için).
- **Dosyalar yerinde kaldı:** Kod klasörlere taşınmadı; NOTLAR'daki dosya yolları geçerli.
- **Panel yeni iş mantığı içermiyor:** Komut satırındaki betikleri aynen çalıştırıyor ya da aynı uç noktaları kullanıyor.

**Eklenen ve değişen dosyalar:**
- **`static/nav.js` (yeni):** Her sayfada aynı üst menü: Kontrol Merkezi · Kaydet (Tuval · Dosyalardan · Krita) · Doğrula · Zincir · Deneyler. Bulunulan sayfa vurgulanıyor. Sağ üstte canlı düğüm durumu: blok, eser ve makbuz sayısı; düğüme ulaşılamazsa kırmızı nokta.
- **`static/home.html` → kontrol merkezi:**
  - Canlı durum: blok, eser, mühürlü, adım, bekleyen kayıt, DigiCert makbuzu, son makbuz zamanı, zincir dosyası.
  - Tek satırlık sistem haritası.
  - Kaydet / Doğrula / Zincir / Deneyler kartları, her birinin altında komut satırı karşılığı.
  - Krita kartı: Krita kurulu mu, eklenti kurulu, güncel ve etkin mi; "Eklentiyi kur / güncelle" düğmesi (`kur.sh`'i çalıştırır).
- **`static/kaydet.html` (yeni, `/kaydet`):** `cli.py record`'un web karşılığı:
  - Seçilen ara görüntüler isim sırasıyla (CLI ile aynı sıralama) adım olur; adım zamanı dosyanın değiştirilme zamanı.
  - Zaman sırası tutmazsa CLI'daki uyarının aynısı gösteriliyor.
  - İmza tarayıcıda, **tuvalle aynı üretici anahtarıyla**. Web araçları artık tek üretici kimliği altında (SWOT W3'e küçük bir adım).
  - Kayıt biçimi "toplu". Süreç paketi kanıtla indiriliyor.
- **`static/deneyler.html` (yeni, `/deneyler`):** Demo senaryoları, üç düğümlü ağ, sahtecilik deneyi ve algısal ölçüm sonuçları. "Çalıştır" düğmesi betiği düğümde arka planda çalıştırır; çıktı canlı akar. Hepsi kendi geçici düğümünü kullanır ya da kayıtlı sonucu okur, **demo zincirine dokunmaz** (denendi: 25 blok → 25 blok).
- **`static/paket.js` (yeni):** Süreç paketini kurma, kanıtı bekleyerek alma ve indirme; tuval, "Dosyalardan" ve doğrulama sayfası ortak kullanıyor. Tuvaldeki kopya kaldırıldı.
- **`static/verify.html`:** "Kanıtı düğümden ekle / yenile ve paketi indir" düğmesi. `cli.py update-package`'ın web karşılığı. Kanıtsız ya da makbuzu eksik pakette görünür; yeni paketi indirir ve hemen düğümsüz doğrular.
- **`static/dugum.html`:** Ortak menü. Kendi durum bilgileri (adres, zincir uzunluğu, zorluk, peer) menünün altında bir durum çubuğuna taşındı.
- **`panel.py` (yeni):**
  - `JOBS`: panelden çalıştırılabilen **sabit** iş listesi. Başka komut çalıştırılmıyor.
  - `JobRunner`: her iş için tek süreç; çıktıyı biriktirir; 15 dakika zaman sınırı.
  - `krita_status`, `install_krita_plugin`.
- **`node.py`:**
  - `/api/durum`, `/api/krita` (GET), `/api/krita/kur` (POST), `/api/is` ve `/api/is/<ad>` (GET/POST), sayfalar `/kaydet` ve `/deneyler`.
  - Betik çalıştıran ve dosya yazan uç noktalar `local_only`: sadece düğümün çalıştığı bilgisayardan gelen istekler (127.0.0.1). Okuma uç noktaları serbest.
- **`demo.py`:** Sabit 5001-5003 yerine boş portlar ve A/B/C adları. Çalışan demo düğümüyle (5001) artık çakışmıyor; panelden de çalışıyor.

**Testler (`tests/test_panel.py`, 15 test; toplam 229):**
- Her sayfada ortak menü; menüde bütün girişler.
- Kontrol merkezinde bütün komut satırı karşılıkları.
- Durum sayıları.
- Krita durumunun dört aşaması (geçici klasörlerle; gerçek Krita klasörüne dokunulmuyor).
- İş çalıştırıcı: çıktı, hata kodu, bilinmeyen iş 404.
- Başka bir bilgisayardan gelen "çalıştır" ve "kur" isteğinin 403 alması.

**Tarayıcıda denendi:**
- Kontrol merkezi canlı durumu gösterdi; Krita kartında dört ✓.
- Deneyler sayfasından dört iş çalıştı: ağ (A, B, C aynı zincirde), algısal tablolar, senaryolar S1-S4 ✓, sahtecilik deneyi (100 sn).
- "Dosyalardan kaydet": 6 görsel ters sırada verildi, isim sırasına dizildi, mühürlendi. CLI aynı eseri "toplu, araç: dosya" olarak buldu.
- Kanıtsız paket doğrulama sayfasında "düğüme güvenilir" diye göründü. "Kanıtı ekle" ile yenilendi ve "düğümsüz doğrulandı (DigiCert Trusted Root G4)" oldu.
- Sayfalarda konsol hatası yok.

**Sınırlar:**
- Panel düğümün çalıştığı bilgisayarda kullanılmak için. Uzaktan erişimde "çalıştır" ve "kur" kapalı.
- Algısal ölçümün kendisi (~13 dk ve veri indirme) panelden değil komut satırından yapılıyor; panel sadece kayıtlı sonucu gösteriyor.
