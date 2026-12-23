import AVFoundation
import SwiftUI
import UIKit
import WebKit

@main
struct MAIDECKApp: App {
    var body: some Scene { WindowGroup { DeckScreen() } }
}

private func localAddress(_ string: String) -> URL? {
    guard let parts = URLComponents(string: string.trimmingCharacters(in: .whitespacesAndNewlines)),
          parts.scheme == "http", let host = parts.host,
          let port = parts.port, (1...65535).contains(port),
          parts.user == nil, parts.password == nil, parts.query == nil,
          parts.path.isEmpty || parts.path == "/" else { return nil }
    let segments = host.split(separator: ".", omittingEmptySubsequences: false)
    guard segments.count == 4 else { return nil }
    let octets = segments.compactMap { part -> Int? in
        guard let value = Int(part), (0...255).contains(value), String(value) == String(part) else { return nil }
        return value
    }
    guard octets.count == 4,
          octets[0] == 10 || (octets[0] == 172 && (16...31).contains(octets[1])) ||
          (octets[0] == 192 && octets[1] == 168) else { return nil }
    if let fragment = parts.percentEncodedFragment,
       fragment.range(of: "^pair=[A-Za-z0-9_-]{32}$", options: .regularExpression) == nil { return nil }
    return parts.url
}

struct DeckScreen: View {
    @AppStorage("pcAddress") private var saved = ""
    @State private var address: URL?
    @State private var typed = ""
    @State private var error = ""
    @State private var scanning = false
    @State private var appeared = false

    var body: some View {
        VStack(spacing: 0) {
            if let address {
                DeckWebView(address: address) {
                    error = "Windows’a ulaşılamıyor. PC ve telefon aynı ağdayken yeniden bağlan."
                    self.address = nil
                }
                .id(address)
            } else {
                HStack {
                    Text("MAİ DECK").font(.title3.bold()).foregroundStyle(.orange)
                    Spacer()
                }.padding()
                VStack(alignment: .leading, spacing: 16) {
                    Text("Bilgisayarı bağla").font(.title2.bold())
                    Text(error.isEmpty
                         ? "Windows’ta MAİ DECK’i aç ve aynı ev ağındayken QR kodunu tara." : error)
                        .foregroundStyle(.secondary)
                    Button("QR kodu tara") { scanning = true }.buttonStyle(.borderedProminent)
                    TextField("192.168.1.10:8765", text: $typed)
                        .keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
                        .textFieldStyle(.roundedBorder)
                    Button("Adresle bağlan") {
                        let value = typed.trimmingCharacters(in: .whitespacesAndNewlines)
                        connect(value.hasPrefix("http://") ? value : "http://" + value)
                    }.buttonStyle(.bordered)
                    Spacer()
                }.padding(24)
            }
        }
        .preferredColorScheme(.dark)
        .tint(.orange)
        .background(Color(red: 19 / 255, green: 20 / 255, blue: 24 / 255).ignoresSafeArea())
        .onAppear {
            guard !appeared else { return }
            appeared = true
            if let known = localAddress(saved) { address = known }
        }
        .sheet(isPresented: $scanning) {
            CameraScanner { code in
                scanning = false
                if let code { connect(code) }
            }
        }
    }

    private func connect(_ code: String) {
        guard let link = localAddress(code) else {
            error = "Geçerli bir MAİ DECK QR kodu veya yerel PC adresi kullan."
            return
        }
        var root = URLComponents(url: link, resolvingAgainstBaseURL: false)
        root?.fragment = nil
        saved = root?.string ?? ""
        address = link
    }
}

struct DeckWebView: UIViewRepresentable {
    let address: URL
    let onError: () -> Void

    func makeCoordinator() -> Navigation { Navigation(address: address, onError: onError) }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.applicationNameForUserAgent = "MAIDeckNative/1.0"
        let web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = context.coordinator
        web.load(URLRequest(url: address))
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}

    final class Navigation: NSObject, WKNavigationDelegate {
        let address: URL
        let onError: () -> Void
        init(address: URL, onError: @escaping () -> Void) {
            self.address = address
            self.onError = onError
        }
        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            if action.targetFrame?.isMainFrame == false, let target = action.request.url,
               target.scheme == "https", target.host == "pulsoid.net", target.port == nil,
               target.user == nil, target.query == nil,
               target.path.range(of: #"^/widget/view/[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}$"#,
                                 options: .regularExpression) != nil {
                decisionHandler(.allow)
                return
            }
            guard let target = action.request.url, target.scheme == "http",
                  target.host == address.host, target.port == address.port else {
                decisionHandler(.cancel)
                return
            }
            decisionHandler(.allow)
        }
        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                     withError error: Error) {
            guard (error as NSError).code != NSURLErrorCancelled else { return }
            onError()
        }
    }
}

struct CameraScanner: UIViewControllerRepresentable {
    let completed: (String?) -> Void
    func makeUIViewController(context: Context) -> ScannerController { ScannerController(completed: completed) }
    func updateUIViewController(_ controller: ScannerController, context: Context) {}
}

final class ScannerController: UIViewController, AVCaptureMetadataOutputObjectsDelegate {
    private let completed: (String?) -> Void
    private let capture = AVCaptureSession()
    private let cameraQueue = DispatchQueue(label: "app.maideck.camera")
    private var preview: AVCaptureVideoPreviewLayer?
    private var finished = false

    init(completed: @escaping (String?) -> Void) {
        self.completed = completed
        super.init(nibName: nil, bundle: nil)
    }
    required init?(coder: NSCoder) { return nil }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black
        let exit = UIButton(type: .system)
        exit.setTitle("Kapat", for: .normal)
        exit.backgroundColor = .black
        exit.tintColor = .white
        exit.addAction(UIAction { [weak self] _ in self?.finish(nil) }, for: .touchUpInside)
        exit.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(exit)
        NSLayoutConstraint.activate([
            exit.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -20),
            exit.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 12),
            exit.widthAnchor.constraint(equalToConstant: 90),
            exit.heightAnchor.constraint(equalToConstant: 44)
        ])
        AVCaptureDevice.requestAccess(for: .video) { [weak self] allowed in
            DispatchQueue.main.async {
                guard let self, allowed else { self?.cameraUnavailable(); return }
                self.configureCamera()
            }
        }
    }

    private func configureCamera() {
        guard !finished, let device = AVCaptureDevice.default(for: .video),
              let input = try? AVCaptureDeviceInput(device: device), capture.canAddInput(input) else {
            cameraUnavailable()
            return
        }
        capture.addInput(input)
        let output = AVCaptureMetadataOutput()
        guard capture.canAddOutput(output) else { cameraUnavailable(); return }
        capture.addOutput(output)
        output.setMetadataObjectsDelegate(self, queue: .main)
        output.metadataObjectTypes = [.qr]
        let layer = AVCaptureVideoPreviewLayer(session: capture)
        layer.videoGravity = .resizeAspectFill
        view.layer.insertSublayer(layer, at: 0)
        preview = layer
        layer.frame = view.bounds
        cameraQueue.async { [capture] in capture.startRunning() }
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        preview?.frame = view.bounds
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        finished = true
        cameraQueue.async { [capture] in capture.stopRunning() }
    }

    func metadataOutput(_ output: AVCaptureMetadataOutput, didOutput objects: [AVMetadataObject],
                        from connection: AVCaptureConnection) {
        let code = objects.compactMap { ($0 as? AVMetadataMachineReadableCodeObject)?.stringValue }
            .first { localAddress($0)?.fragment != nil }
        if let code { finish(code) }
    }

    private func cameraUnavailable() {
        guard !finished else { return }
        let alert = UIAlertController(title: "Kamera açılamadı",
                                      message: "Bilgisayar adresiyle de bağlanabilirsin.", preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Tamam", style: .default) { [weak self] _ in self?.finish(nil) })
        present(alert, animated: true)
    }

    private func finish(_ code: String?) {
        guard !finished else { return }
        finished = true
        completed(code)
    }
}
