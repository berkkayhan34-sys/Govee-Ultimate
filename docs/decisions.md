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

## Faz girdileri

- Faz 1: Govee’nin çevrimiçi LAN kılavuzu temel protokol için birincil
  kaynaktır. Paketleri kılavuz, doğrulanmış kaynak kod veya cihaz
  yakalamasıyla destekle ve `docs/protocol.md` dosyasına kaydet.
- Faz 2: Hangi cihazların Bluetooth menzilinde olduğu donanım çalışmasında
  belirlenir.
- Faz 5: Proje sahibi ön koşul testleri açıkken eklenti çalışmasını başlatmayı onayladı. Eklenti bağlantısı ve işlevsel cihaz/sahne listesi Home Control v1 ile ilerler. Govee Home ekranlarına göre görsel kabul ve ayrıntılı düzenleyiciler referans görüntüleri bekler.
