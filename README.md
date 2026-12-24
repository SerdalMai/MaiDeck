# MaiDeck

Telefonunu veya tabletini Windows bilgisayarının yayın kumandasına dönüştür. Aynı yerel ağda QR kodunu tara, tarayıcından OBS sahnelerini değiştir, müziği yönet veya kendi uygulamalarını aç.

**[Windows x64 paketini indir](https://github.com/SerdalMai/MaiDeck/releases/latest/download/MaiDeck-Windows.zip)** · [Kurulum rehberi (PDF)](https://github.com/SerdalMai/MaiDeck/releases/latest/download/MaiDeck-Kurulum.pdf) · [Tüm sürümler](https://github.com/SerdalMai/MaiDeck/releases)

## İlk bağlantı

1. Windows x64 bilgisayarda ZIP dosyasını tamamen ayıkla ve **MAİ DECK.exe** dosyasını aç.
2. Telefonunu veya tabletini bilgisayarla aynı güvenilir yerel ağa bağla. Bilgisayar modeme kabloyla bağlı olabilir.
3. Bilgisayardaki QR kodunu cihazının kamerasıyla tara. Sayfayı tarayıcıda açıp **PC bağlı** yazısını kontrol et. Android uygulaması isteğe bağlıdır. iPhone ve iPad için tarayıcıyı kullanabilirsin.
4. **Düzenle** ile bir tuşa uygulama ata, simgesini değiştir ve sürükleyerek taşı. Listede olmayan bir programı bilgisayarda **Uygulama ekle** ile seç. Oyun ve Yayın profillerini ayrı düzenleyebilirsin.

## Uyumluluk

Masaüstü uygulaması Windows x64 içindir. OBS kontrolleri için OBS WebSocket gerekir. Etkin koleksiyondaki sahneler kendi adlarıyla otomatik görünür. Oyun listesi YASB GameDock verisini kullanır. Kendi oyununu normal kısayol olarak da ekleyebilirsin. Donanım sensörleri ve Game Garaj özellikleri her bilgisayarda mevcut olmayabilir. Ayrıntılar için [Windows kılavuzuna](Windows/README.md) bak.

## Erişimi koru

Panel yerel ağda HTTP kullanır. QR kodunu, PIN'i veya eşleştirme adresini paylaşma. Bağlantı noktasını internete açma. QR tek kullanımlıktır, beş dakika sonra geçerliliği biter. **Telefonların bağlantısını kes** ile tüm cihazların erişimini iptal edebilirsin.

## Kaynak kodu

- [Windows](Windows/) — Python 3.12, Tkinter ve mobil tarayıcı arayüzü. [Derleme adımları](Windows/README.md#kaynaktan-çalıştırma).
- [Android](Android/) — Java istemcisi ve build.ps1. Kendi imzalama anahtarını depo dışında tut.
- [iOS](iOS/) — Swift ve Xcode projesi. Yerel kurulum için Apple imzası gerekir.

[MIT](LICENSE) © 2026 MAIIZM TV. Üçüncü taraf bileşenleri kendi lisanslarını korur. [ZXing lisansı](Android/assets/zxing-license.txt).
