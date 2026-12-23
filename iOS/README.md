# MAİ DECK’i Windows üzerinden iPhone’a kurma

Bu klasör iPhone projesini ve onu GitHub’ın macOS ortamında derleyen iş akışını içerir.

1. GitHub’da boş bir **Private** depo oluştur. Bu klasördeki dosyaları dizin yapısını koruyarak deponun ana dalına gönder. **.github/workflows/ios-ipa.yml** doğrudan depo kökünden erişilebilir olmalı.
2. Depoda **Actions → MAİ DECK iPhone paketi → Run workflow** seç. Derleme tamamlanınca çalıştırmadaki **Artifacts → MAI-DECK-iPhone** paketini indir ve içinden **MAI-DECK-unsigned.ipa** dosyasını çıkar. Bu aşamada Apple hesabı gerekmiyor. GitHub hesabındaki macOS derleme kotası geçerli.
3. Windows’a [Sideloadly](https://sideloadly.io/) kur. iPhone’u USB ile bağla, kilidini aç ve bilgisayara güven. Sideloadly’de IPA’yı ve iPhone’u seç. Apple hesabını ve gerekirse doğrulama kodunu kendi cihazında gir. [Windows sürücüleri ve resmi Sideloadly adımları](https://sideloadly.io/faq).
4. iPhone isterse **Ayarlar → Gizlilik ve Güvenlik → Geliştirici Modu**’nu etkinleştir. Ücretsiz Apple hesabıyla kurulum imzası 7 gün geçerli. [Apple Geliştirici Modu](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device) · [Ücretsiz imzalama süresi](https://developer.apple.com/help/account/basics/about-your-developer-account).
5. iPhone’da **MAİ DECK**’i aç. Windows uygulamasında **Yeni QR**’a bas ve iPhone’daki **QR Tara** düğmesini kullan. Kamera ile yerel ağ iznini ver ve aynı ev ağında kal.

Apple Developer Program üyeliğin varsa aynı kaynak Apple imzasıyla **TestFlight** üzerinden dağıtılabilir. Bu arşivdeki iş akışı kişisel kurulum için imzasız IPA üretir.
