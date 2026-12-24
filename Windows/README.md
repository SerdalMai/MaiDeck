# MAİ DECK

MAİ DECK, iPhone veya Android tarayıcısından Windows’u kontrol etmek için kullanılır. Bilgisayar ve telefon aynı güvendiğin yerel ağa bağlı olmalı. PC’nin Ethernet’le, telefonun aynı modemden Wi‑Fi ile bağlı olması yeterli.

## Kullanım

1. Windows’ta **MAİ DECK.exe** dosyasını aç.
2. Telefonun kamerasıyla Windows penceresindeki QR kodunu tara. Tarayıcı açılınca **PC bağlı** yazısını göreceksin.
3. Bir kısayola dokunarak Windows’ta aç. Bir tuşu değiştirmek için **Düzenle**’ye ve ardından tuşa dokun. Boş tuşlara doğrudan dokunabilirsin.
4. Telefon listesindeki uygulamalar Windows’un Başlat menüsünden gelir. Başka bir .lnk, .url veya .exe eklemek için Windows penceresinde **Uygulama ekle**’yi kullan.
5. **YouTube Music** tuşu Windows’un varsayılan tarayıcısında müziği açar. Bir şarkıyı başlattığında telefonun medya tuşları Windows’un etkin medya oturumuna komut gönderir. Birden fazla oynatıcı açıksa Windows etkin oturumu seçer.
6. **Düzenle**’de tuşu sürükleyerek yerini değiştir. Tuşa dokunup **Simge** bölümünden hazır simge veya fotoğraf seçebilirsin. Tuş, uygulaması ve simgesiyle birlikte taşınır.

## Yayın ve oyun paneli

- **PUBG’ye Hazırlan** Oyun profiline geçip PUBG’yi sağ oyun dock’undaki kısayolundan açar. Açık ses oturumlarında Spotify’ı en fazla %30’a indirir, Discord’u %75’e ayarlar. **Oyunu Bitir** kaydedilen ses düzeylerini geri yükler.
- **Yayına Hazırlan** Yayın profiline geçer, OBS açıksa bağlanır, kapalıysa açar ve **Yayın Başlıyor** sahnesine geçer. OBS’nin mikrofon ve kamera durumları panelde görünür. Yayın etkinse sahne korunur.
- **Açık pencereler** listesinden pencereleri sola, sağa veya Windows’ta algılanan bir sonraki monitöre taşı. **Yedek** menüsü tuş düzenlerini, özel simgeleri ve YASB alt dock sırasını Belgeler’deki **MAİ DECK Yedek.json** dosyasına kaydeder ve geri yükler. Geri yüklemeden önce mevcut düzen ayrıca kaydedilir.
- Üstten **Yayın** veya **Oyun** profilini seç. Tuş atamaları, sırası ve özel simgeler her profil için ayrı kaydedilir. İlk Oyun düzeni mevcut kısayolların bir kopyasından başlar.
- **Müzik ve Ses → Ses mikseri**, Windows’ta ses oturumu bulunan uygulamaların sesini ayrı ayarlar. Yeni bir uygulama ses çalmaya başlarsa **Yenile**’ye dokun.
- **Açık pencereler** listesindeki **Kapat** düğmesi seçili pencereye Windows’un normal kapatma isteğini gönderir. Uygulama kaydetme onayı isterse PC’deki pencere bunu gösterir.
- Bir **Kısayollar** tuşunun Windows’ta eşleşen açık penceresi varsa tuş yeşile döner. Köşedeki **×** tek pencereyi kapatır veya birden fazla açık pencere varsa seçim sunar. Web adresleri tarayıcı sekmesiyle birlikte açılır ve tarayıcı penceresi kapatma düğmesi göstermez.
- Tablet ana paneli kullanılabilir ekran yüksekliğine göre küçülür. Oyun arama, düzenleme ve pencere listeleri ayrı panellerde açılır.
- OBS bağlandığında etkin koleksiyondaki tüm sahneler kendi adlarıyla görünür. Panel açıkken liste 5 saniyede bir güncellenir. Vurgulanan sahne program çıkışıdır. Bir sahneye dokunmak doğrudan program çıkışını değiştirir. Yayını kapatmak için **Yayını durdur** tuşunu kullan.
- **Mikrofon** ve **Kamera**, OBS’de mikrofonu susturur veya canlı sahnedeki kamera görüntüsünü gizler. **OBS kaydı** kayıt başlatır veya durdurur. **Kesit kaydet** için OBS’de Tekrar Arabelleği açık olmalı.
- OBS açık olmalı. WebSocket’te kimlik doğrulama ve parola etkin kalmalı. MAİ DECK Windows üzerinden yerel OBS’ye erişir.
- **Spotify** ve **YouTube Music** Windows’ta açılır. Medya düğmeleri etkin Windows oynatıcısını kontrol eder.
- **Oyunlar**, YASB oyun dock’undan gelir. **Tümü** ile listede arama yap. **Ekran görüntüsü** ve **Xbox Game Bar** Windows kısayollarını kullanır.
- **PC Donanımı** kullanımı ve belleği gösterir. Game Garaj Kontrol Merkezi’nde **Ana Sayfa** açıkken işlemci ve ekran kartı sıcaklıkları, iki fanın devri ve seçili performans modu buradan okunur. Kontrol Merkezi simge durumuna küçültülebilir. NVIDIA kullanımı, sıcaklığı ve güç verileri sürücüden de alınabilir. Kontrol Merkezi verisi yoksa Libre Hardware Monitor veya Open Hardware Monitor WMI sensörleri de desteklenir.
- **PC Donanımı** bölümündeki **Ofis**, **Dengeli** ve **Turbo** tuşları, Game Garaj’ın açık **Ana Sayfa** ekranından performans profilini değiştirir. Seçili tuş, Kontrol Merkezi değişikliği uyguladıktan sonra güncellenir.
- **YouTube** için Windows’taki MAİ DECK veri klasörüne kanal kimliğini içeren **youtube-channel.txt** ekle. OBS yayın gönderirken panel, kanalın herkese açık yayın sayfasından canlı durumu ve YouTube yayınlarsa anlık izleyici sayısını gösterir. Otomatik canlı yayın için OBS’deki YouTube çıkışı, YouTube Studio’da seçili otomatik başlayan yayının anahtarını kullanmalı.
- **Kick** izleyici sayıları, Social Stream Ninja’nın yerel canlı istatistik aktarımından gelir. Uygulamada **Ayarlar → Export/import → Canlı istatistiklerin anlık görüntüsünü dosyaya kaydet** seçeneğiyle dosyayı Windows’taki MAİ DECK veri klasöründe **stream-stats.json** adıyla kaydet. YouTube kanal dosyası bulunmadığında panel mevcut YouTube istatistik aktarımını kullanır.

QR bir kez kullanılabilir ve beş dakika geçerlidir. Yeni bir telefon bağlamak için **Yeni QR**’a bas. **Telefonların bağlantısını kes** tüm eşleşmeleri kapatır. Tuş atamaları bir sonraki açılış için %LOCALAPPDATA%\MAİ DECK\layout.json dosyasına kaydedilir.

PC’de başlangıca eklenen MAİ DECK, Windows oturumu açılınca arka planda çalışır. Pencereyi kapattığında tablet bağlantısı çalışmaya devam eder. Pencereyi tekrar açmak için alt dock’taki **M** simgesini veya Başlat menüsündeki **MAİ DECK** kısayolunu kullan. Uygulamayı tamamen kapatmak için Windows bildirim alanındaki **M** simgesine sağ tıkla ve **MAİ DECK’ten çık**’ı seç.

## Android uygulamasını kurma

**MAİ DECK.apk** ve **MAİ DECK.exe** aynı klasördeyken Windows penceresinde **Android APK indir**’e bas. Telefonda bu indirme QR’ını tara ve açılan APK’yı kur. Telefon kurulum için tarayıcıya veya dosya yöneticisine izin istiyorsa, Android’in gösterdiği adımı kullan.

İlk eşleşme için Windows’ta **Yeni QR**’a bas. Android’de MAİ DECK’i aç ve QR’ı tara. Bağlanınca QR çubuğu gizlenir. Android’in geri hareketiyle bağlantı ekranına dönebilirsin. Android 1.3 ve üzeri, açıkken Windows’un hazır olmasını bekler. Bilgisayarın yerel adresi değişirse aynı ağda bilgisayarı arar ve kayıtlı eşleşmesini doğrulayıp panele döner. Uygulamayı güncellerken yeni APK’yı mevcut uygulamanın üzerine kurarak eşleşmeyi koruyabilirsin. Ağın yerel cihaz keşfine izin vermesi gerekir. APK Android 7.0 ve üzeriyle çalışır.

Android 1.4 ve üzeri aynı ağdaki Windows MAİ DECK’ten uygulama içi güncelleme alabilir. Tablet bağlıyken üstteki **↑** düğmesine dokun. Yeni sürüm varsa **Güncelle**’yi seç ve Android’in kurulum ekranını onayla. Android ilk seferde MAİ DECK’e kurulum izni vermeni isteyebilir. Mevcut eşleşme ve Windows’ta kayıtlı tuş düzeni korunur.

Yeni sürümü yayımlamak için Android manifestindeki sürüm kodunu artırıp APK’yı mevcut anahtarla imzala. Derleme sürüm bilgilerini APK’ya ekler. Windows’ta **MAİ DECK.exe** dosyasının yanındaki **MAİ DECK.apk** dosyasını yeni imzalı APK ile değiştir.

## iPhone projesi

Kaynak paketinin **iOS** klasöründe Xcode projesi ve QR tarayıcısı var. Bir Mac’te projeyi açıp **Signing & Capabilities** bölümünde Apple ekibini seç. Kendi iPhone’una Xcode üzerinden kurabilir veya Apple’ın dağıtım sürecinden geçerek TestFlight’a gönderebilirsin. Xcode ve Apple imzası, iPhone’a kurulabilir paket için gereklidir.

## Tarayıcıdan kullanım

- **iPhone** — Safari’de **Paylaş → Ana Ekrana Ekle**. Görünüyorsa **Web Uygulaması Olarak Aç** seçeneğini etkin bırak.
- **Android** — Chrome’da **⋮ → Ana ekrana ekle** veya **Yükle ve kısayol oluştur → Kısayol oluştur**. Kısayol Chrome’da açılabilir.

Ana ekrana eklemeden önce QR’la bağlan. Simge ilk açılışta tekrar bağlantı isterse Windows penceresinde **Yeni QR**’a bas ve altında yazan kodu simgeden açılan panele gir. Eşleşme 90 gün geçerlidir ve Windows uygulamasını kapatıp açınca korunur. Uygulamayı kullanırken Windows tarafı açık olmalı ve PC aynı yerel adresten erişilebilir olmalı.

Panel yerel ağdan HTTP ile açılır. Ev ağını kullan ve bilgisayardaki portu internete yönlendirme.

## Kaynaktan çalıştırma

Windows’ta Python 3.12 kullan.

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe main.py

Windows derlemesine sensör okuyucusunu eklemek için aynı klasörde PowerShell’de çalıştır.

    $framework = "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319"
    & "$framework\csc.exe" /nologo /platform:x64 /target:exe /out:SensorReader.exe /reference:"$framework\WPF\UIAutomationClient.dll" /reference:"$framework\WPF\UIAutomationTypes.dll" /reference:"$framework\WPF\WindowsBase.dll" SensorReader.cs

    .\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
    .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --name "MAİ DECK" --icon "web/desktop.ico" --exclude-module PIL --hidden-import winrt.windows.foundation --hidden-import winrt.windows.foundation.collections --collect-submodules bleak.backends.winrt --add-data "web;web" --add-binary "SensorReader.exe;." main.py

QR kodları [Python qrcode](https://pypi.org/project/qrcode/8.2/) paketiyle cihazda üretilir.

