<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Govee Ultimate kararları

Dayanak: GOVEE_PLUS_TASARIM.md, bölümler 4 ve 14, ve proje sahibinin
başlangıç kararları.

- **D-01 · Tek hub.** Home Assistant kurulumu başına tek config entry
  kullanılır. Cihaz seçenekleri ayrı yönetilir. Farklı taşıma yollarında
  keşfedilen aynı fiziksel ışık tek Home Assistant cihazıdır.
- **D-02 · Kimlik.** Görünen ad Govee Ultimate, domain `govee_ultimate`.
  Paket yolu `custom_components/govee_ultimate/`. Action ve WebSocket
  adları bu domain’i kullanır.
- **D-03 · Pano.** `home_control.json` ve `menu.js` Govee Ultimate paketinde
  yaşar. Yalnızca belgelenmiş Home Control eklenti API’si v1 kullanılır.
  API eksikleri tasarım kararı olarak proje sahibine sunulur.
- **D-04 · Bulut.** Resmî Platform API isteğe bağlıdır. İlk sürüm tek
  hesabın DIY sahnelerini destekler. Yerel kontrol API anahtarı olmadan
  çalışır. Anahtar Home Assistant ayarlarında girilir.
- **D-05 · Belgelenmemiş arayüzler.** İlk sürümde AWS IoT ve uygulama oturumu
  kapsam dışıdır. Hesap istemeyen sahne uç noktası, veri kaynağı ve dağıtım
  koşulları doğrulanınca çevrimdışı katalog üretiminde kullanılabilir.
  Taşıma sözleşmesi ileride onaylı ve isteğe bağlı bir sağlayıcı eklenmesine
  izin verir. Bu karar bir AWS IoT uygulamasını onaylamaz.
- **D-06 · Göç.** `replaces` listesi `govee`, `govee_lights`,
  `govee_light_local` ve `govee_h60a6_local` domain’lerini kapsar.
  Cihaz eşleşmeleri doğrulanır. Mevcut entity ID’lerini devralmak ve
  markasız adlandırma düzenini korumak göç kabulünün parçasıdır.
  0.3.1 ile göç action’ları kaldırıldı. Entity ID’leri
  [kılavuzdaki](manual/migration.md) adımlarla elle taşınır.
- **D-07 · Bluetooth.** Home Assistant Bluetooth katmanı kullanılır.
  Donanım doğrulaması mevcut USB adaptörünün menzilindeki ışıklarda
  yapılır. Şu anda proxy kurulumu planlanmıyor. Proxy doğrulaması bekler.
- **D-08 · Canlı testler.** Bir ışığı değiştiren test veya canlı Home
  Assistant yeniden başlatması için kapsam ve zaman önceden bildirilir.
  İşlemi proje sahibi o kapsamı onayladıktan sonra asistan yürütür.
- **D-09 · Depo.** `berkkayhan34-sys/Govee-Ultimate` herkese açıktır.
  Kurulum, Marketplace (HACS) üzerinden özel depo ekleyerek doğrulanır.

- **D-10 · Test süresi.** Proje sahibi 24 saatlik gözlem koşulunu
  kaldırdı ve Faz 5'e kadar test başına en çok üç dakika istedi.
  Geri kalan kabul ölçütleri için kısa test sonucu veya açık durum
  kaydı gerekir. Erişilemeyen donanımın doğrulaması beklerken sonraki
  fazların bağımsız yazılım çalışması ilerleyebilir.

- **D-11 · Şerit gökkuşağı.** H612F'in "Rainbow" efekti, ışığın kendi
  sahnesi yerine LAN `razer` akışıyla oynar: 10 karışmayan renk bloğu,
  saniyede 25 resim, renk tekerleği şeridin başından sonuna 5 saniyede
  bir tur akar. Proje sahibi 2026-12-17'de şeritte izleyerek bunu seçti
  ve daha fazla ayar denemesini bıraktı. Işığın kendi Rainbow sahnesi
  bu modelin listesinden çıkar. Akış başka bir komut gelince, ışık
  kapandığını bildirince veya entegrasyon kapanınca biter ve ışığı
  önceki görünümüne bırakır. Başka modeller izlenmeden akış almaz.

- **D-12 · H60A6 bağlantısı.** Govee Ultimate, H60A6'ya Home Assistant
  Bluetooth katmanı ve `govee-ble-local` ile kendisi bağlanır ve bağlantıyı
  açık tutar. H60A6 Local entegrasyonuna gerek kalmaz. Işık aynı anda tek
  bağlantı kabul ettiği için iki entegrasyon birlikte kullanılmaz.

- **D-13 · Efektlerin yeri.** Efektler ve Govee sahneleri Home Control'de her
  ışığın kendi penceresinde gösterilir. Ayarlarda ayrı bir efekt sayfası
  yoktur. Her efekt bir kez listelenir, renkleri efektin üzerinde seçilir.

- **D-14 · Şerit sahneleri.** H612F yalnızca 2026-12-18'de şeritte izlenip
  sorunsuz bulunan 11 Govee sahnesini sunar. Kare atlayan diğer 67 sahne
  kullanılmaz.

- **D-15 · Fade.** Proje sahibi 2026-12-19'da şerit için tüm şeridi tek renkte
  gösterip sonraki renge yumuşak geçen Fade efektini seçti. Efekt, D-11'deki
  LAN akışıyla oynar.

- **D-16 · Halka boyama.** Seçilen renk ışığa hemen uygulanır, ayrı bir Uygula
  düğmesi yoktur. Boyamadan sonra seçim temizlenir ve geri alma sunulur.

- **D-17 · Şerit bölümleri (deneme).** Proje sahibi 2026-12-28'de otomatik
  sahnelerde H612F'in Hue şeridi gibi birden çok sabit renk göstermesini istedi:
  "Its a trial. we may rollback on this". Şerit beş bölümlüdür, renkleri kendisi
  tutar, akış yoktur. Bölüm ışıkları varsayılan olarak kapalı gelir. Biri
  kapatılınca şerit yeniden tek renkli olur.

## Faz girdileri

- Faz 1: Govee’nin çevrimiçi LAN kılavuzu temel protokol için birincil
  kaynaktır. Paketleri kılavuz, doğrulanmış kaynak kod veya cihaz
  yakalamasıyla destekle ve `docs/protocol.md` dosyasına kaydet.
- Faz 2: Hangi cihazların Bluetooth menzilinde olduğu donanım çalışmasında
  belirlenir.
- Faz 5: Proje sahibi ön koşul testleri açıkken eklenti çalışmasını başlatmayı onayladı. Eklenti, Home Control eklenti API’si v1 ile çalışır. Güncel ekran kararları D-13 ve D-16’dadır.
