# Bitirme Projesi: Üretim İspatı

## Proje özeti
Bir görselin "bunu ben yaptım" iddiasını, eserin oluşum sürecini blockchain'e kaydederek
doğrulanabilir bir kanıta dönüştüren sistem. Eser oluşurken belli aralıklarla anlık hâlinin
parmak izi (SHA-256) alınır, bir önceki adıma bağlanır, üreticinin anahtarıyla imzalanır ve
zincire yazılır. Doğrulayan kişi bir dosya yükler ve eserin üretim zaman çizelgesini görür.

Sistem "insan mı, yapay zekâ mı" diye hüküm vermez; kanıtı (adım sayısı, süre, sıra) gösterir.
Proje önerisi hoca tarafından kabul edildi. Hoca en kısa sürede somut, çalışan bir şey görmek istiyor.

## Temel: ara projedeki mini blockchain
Bu proje, daha önce sıfırdan yazdığım mini blockchain'in üzerine kurulur:
blok, zincir doğrulama, Proof of Work, cüzdan (anahtar çifti), imzalı işlemler, çok düğümlü ağ ve
en uzun zincir kuralı hazır. **Bu katmanları yeniden yazma; mevcut kodu oku, anla ve genişlet.**
Ara projenin dilini ve yapısını kullan. Başlamadan önce mevcut kodu incele ve bana kısa bir özet ver:
hangi dosya ne yapıyor, işlem yapısı nasıl, yeni işlem türlerini nereye ekleyeceğiz.

## Çalışma kuralları (Claude Code için)
- Her adımda ne yaptığını ve neden yaptığını kısaca açıkla; sessizce kod yazıp bitirme.
- Küçük adımlarla ilerle. Bir aşama bitince dur, çalıştır, test et, bana göster; sonra devam et.
- Öncelik **çalışan demo**. Cila, optimizasyon, ekstra özellik yok. Emin değilsen en basit çalışan çözümü seç.
- Her aşamanın testlerini yaz ve çalıştır. Çalışmayan şeyi "tamam" diye bildirme.
- Türkçe konuş. Kod ve commit mesajları İngilizce, yorum satırları Türkçe olabilir.
- Zincirde dosyanın kendisi tutulmaz; yalnızca parmak izi, imza ve zaman damgası.

## Veri modeli
İki yeni işlem türü, ara projedeki imzalı işlem yapısının bir türü olarak eklenecek:

**step** (eserin bir ara hâli):
`type, work_id, step_no, prev_step_hash, snapshot_hash, tool, timestamp, creator_pubkey, signature`

**seal** (bitmiş eser):
`type, work_id, final_hash, perceptual_hash (şimdilik boş), step_count, first_step_at, last_step_hash, creator_pubkey, signature`

Kurallar:
- `prev_step_hash` bir önceki adımın hash'i olmalı; ilk adımda boş. Zincire uymayan adım reddedilir.
- Bir eserin tüm adımları aynı `creator_pubkey` ile imzalanmalı.
- Mühürlenmiş bir esere yeni adım eklenemez.
- Adım sıklığı: her 30 saniyede ya da her 20 vuruşta bir (her vuruş kaydedilmez).

## Aşamalar

### Aşama 1: Kayıt çekirdeği (bu hafta, öncelikli)
- `step` ve `seal` işlemleri: oluşturma, imzalama, doğrulama, zincire ekleme.
- Bir eserin adımlarını zincirden toplayan fonksiyon (work_id ile).
- **Bitti:** Testler geçiyor: geçerli adımlar kabul ediliyor; yanlış `prev_step_hash`, başka anahtarla imza ve mühürden sonra adım reddediliyor.

### Aşama 2: Komut satırından doğrulama (bu hafta)
- `record <klasör>`: bir klasördeki ara görüntüleri sırayla adım olarak kaydeder, sonuncusunu mühürler.
- `verify <dosya>`: dosyanın SHA-256'sını zincirde arar; bulursa üretici, mühür zamanı, adım sayısı, süre ve adımların zaman çizelgesini yazdırır; bulamazsa "kayıt yok" der.
- **Bitti:** Bir klasörle kaydedilen eser `verify` ile bulunuyor; bir pikseli değiştirilmiş dosya bulunmuyor.

### Aşama 3: Basit web tuvali ve doğrulama sayfası (bu hafta)
- Tarayıcıda basit çizim tuvali (HTML canvas, fırça ve renk yeterli).
- Her 30 saniyede ya da 20 vuruşta bir tuvalin PNG'si alınır, hash'i imzalanıp API'ye gönderilir. "Bitir" butonu mühürler ve PNG'yi indirir.
- Doğrulama sayfası: dosya yükle, sonucu ve zaman çizelgesini göster.
- **Bitti:** Tuvalde çizilip indirilen dosya doğrulama sayfasında adımlarıyla bulunuyor.

### Aşama 4: Algısal hash (kaba sürüm)
- Mühürde bitmiş eserin algısal hash'ini (pHash) de kaydet (hazır bir kütüphane kullanılabilir, ör. `imagehash`).
- Doğrulama: önce tam hash; bulunamazsa algısal hash ile en yakın kaydı ara, benzerlik eşiğinin üstündeyse "algısal eşleşme" olarak göster.
- **Bitti:** JPEG olarak sıkıştırılıp yeniden boyutlandırılmış kopya doğrulamada bulunuyor.

### Aşama 5: Demo senaryoları (kaba sürüm)
- Elle çizilen eser (çok adım), tek adımda yüklenen görsel, sıkıştırılmış kopya, geçmişe sahte adım ekleme denemesi.
- **Bitti:** Dört senaryo da beklenen sonucu veriyor.

### Sonraki haftalar (şimdi yapma)
- Kodu parça parça anlamak, sağlamlaştırmak, testleri genişletmek.
- Arayüzü iyileştirmek, rapor ve sunum.

## Strateji
Bu hafta bütün sistem **kaba hatlarıyla** uçtan uca çalışır hâle gelecek; mükemmel olması gerekmiyor.
Sonraki haftalarda her parçayı anlayıp geliştireceğim. Bu yüzden her aşamanın sonunda o aşamada
eklenen dosyaları ve ana fonksiyonları 5-6 maddeyle özetle ve `NOTLAR.md`'ye yaz; sonra dönüp
anlamak için bu notları kullanacağım.

## Demo hedefi (çarşamba görüşmesi)
Hocanın önünde: tuvalde birkaç dakika çiz → bitir → indirilen dosyayı doğrulama sayfasına yükle →
zaman çizelgesi görünsün. Aynı görselin tek adımda kaydedilmiş hâlini de göster.
Web tuvali yetişmezse yedek plan: Aşama 2'deki komut satırı demosu.

## İlk görev
Ara projedeki kodu incele ve bana özet ver. Sonra Aşama 1'e geç: `step` ve `seal` işlemlerini ekle,
testlerini yaz ve çalıştır. Bitince dur ve bana göster.
