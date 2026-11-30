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
