package app.maideck.remote;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

public final class MainActivity extends Activity {
    private static final int CAMERA_PERMISSION = 10, SCAN = 11, PHOTO = 12;
    private static final int BACKGROUND = Color.rgb(19, 20, 24), ACCENT = Color.rgb(255, 177, 92);
    private FrameLayout content;
    private LinearLayout toolbar;
    private WebView web;
    private LinearLayout waitingPanel;
    private TextView waitingText;
    private String connectionUrl;
    private String origin;
    private PcDiscovery discovery;
    private DeckUpdate updates;
    private boolean foreground;
    private boolean waiting;
    private boolean loading;
    private boolean searching;
    private boolean verified;
    private int retryDelay = 2000;
    private final Handler connectionHandler = new Handler(Looper.getMainLooper());
    private final Runnable retry = this::loadConnection;
    private final Runnable timeout = () -> connectionFailed(web);
    private ValueCallback<Uri[]> photoResult;

    @Override public void onCreate(Bundle savedState) {
        super.onCreate(savedState);
        discovery = new PcDiscovery(this);
        updates = new DeckUpdate(this);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BACKGROUND);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets edges = insets.getInsets(WindowInsets.Type.systemBars() |
                        WindowInsets.Type.displayCutout());
                view.setPadding(edges.left, edges.top, edges.right, edges.bottom);
            }
            return insets;
        });
        toolbar = new LinearLayout(this);
        toolbar.setGravity(Gravity.CENTER_VERTICAL);
        toolbar.setPadding(dp(16), dp(3), dp(12), dp(3));
        TextView name = text("MAİ DECK", 20, ACCENT);
        toolbar.addView(name, new LinearLayout.LayoutParams(0, dp(50), 1));
        Button qr = new Button(this);
        qr.setText("QR Tara");
        qr.setOnClickListener(view -> scan());
        toolbar.addView(qr);
        root.addView(toolbar);
        content = new FrameLayout(this);
        root.addView(content, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
        root.requestApplyInsets();
        String remembered = getPreferences(MODE_PRIVATE).getString("origin", "");
        if (address(remembered) != null) connect(remembered);
        else showSetup("");
    }

    private TextView text(String value, int size, int color) {
        TextView label = new TextView(this);
        label.setText(value);
        label.setTextColor(color);
        label.setTextSize(size);
        label.setGravity(Gravity.CENTER_VERTICAL);
        return label;
    }

    private void showSetup(String detail) {
        releaseWeb();
        toolbar.setVisibility(View.VISIBLE);
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(24), dp(28), dp(24), dp(20));
        panel.addView(text("Bilgisayarı bağla", 26, Color.WHITE));
        TextView instruction = text(detail.isEmpty()
                ? "Windows’ta MAİ DECK’i aç ve aynı ev ağındayken QR kodunu tara." : detail, 15, 0xffb5b7bf);
        instruction.setPadding(0, dp(8), 0, dp(14));
        panel.addView(instruction);
        Button scanner = new Button(this);
        scanner.setText("QR kodu tara");
        scanner.setOnClickListener(view -> scan());
        panel.addView(scanner);
        EditText input = new EditText(this);
        input.setSingleLine();
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint("192.168.1.10:8765");
        input.setContentDescription("Bilgisayar adresi");
        panel.addView(input);
        Button connect = new Button(this);
        connect.setText("Adresle bağlan");
        connect.setOnClickListener(view -> {
            String value = input.getText().toString().trim();
            connect(value.startsWith("http://") ? value : "http://" + value);
        });
        panel.addView(connect);
        content.addView(panel);
    }

    static Uri address(String value) {
        Uri uri = Uri.parse(value.trim());
        String host = uri.getHost();
        String route = uri.getEncodedPath();
        String fragment = uri.getEncodedFragment();
        if (!"http".equals(uri.getScheme()) || host == null || uri.getPort() < 1 || uri.getPort() > 65535
                || uri.getEncodedUserInfo() != null || uri.getEncodedQuery() != null
                || (route != null && !route.isEmpty() && !route.equals("/"))
                || (fragment != null && !fragment.matches("pair=[A-Za-z0-9_-]{32}"))) return null;
        if (!host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")) return null;
        String[] octets = host.split("\\.");
        for (String octet : octets) {
            if (Integer.parseInt(octet) > 255 || (octet.length() > 1 && octet.startsWith("0"))) return null;
        }
        int first = Integer.parseInt(octets[0]), second = Integer.parseInt(octets[1]);
        return first == 10 || (first == 172 && second >= 16 && second <= 31)
                || (first == 192 && second == 168) ? uri : null;
    }

    private void connect(String value) {
        connect(value, false);
    }

    private void connect(String value, boolean verifiedAddress) {
        Uri uri = address(value);
        if (uri == null) {
            Toast.makeText(this, "Geçerli bir MAİ DECK QR kodu veya yerel PC adresi kullan.", Toast.LENGTH_LONG).show();
            return;
        }
        releaseWeb();
        toolbar.setVisibility(View.GONE);
        origin = "http://" + uri.getHost() + ":" + uri.getPort();
        verified = verifiedAddress;
        connectionUrl = origin + "/" + (uri.getEncodedFragment() == null ? "" : "#" + uri.getEncodedFragment());
        getPreferences(MODE_PRIVATE).edit().putString("origin", origin).apply();
        web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(true);
        settings.setUserAgentString(settings.getUserAgentString()
                + " MAIDeckNative/1.5 MAIDeckDiscovery/1 MAIDeckVersion/" + updates.versionCode());
        CookieManager.getInstance().setAcceptCookie(true);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri destination = request.getUrl();
                if (!request.isForMainFrame() && isPulsoidWidget(destination)) return false;
                if ("maideck://reconnect".equals(destination.toString())) {
                    if (request.isForMainFrame() && view == web && !waiting) view.post(() -> {
                        if (view == web && !waiting) connect(origin);
                    });
                    return true;
                }
                if ("maideck://updates".equals(destination.toString())) {
                    if (request.isForMainFrame() && foreground && view == web
                            && view.getUrl() != null && view.getUrl().startsWith(origin + "/")) {
                        updates.open(origin);
                    }
                    return true;
                }
                return !"http".equals(destination.getScheme())
                        || !uri.getHost().equals(destination.getHost()) || uri.getPort() != destination.getPort();
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) connectionFailed(view);
            }
            @Override public void onPageCommitVisible(WebView view, String url) {
                // The paired page can remove its one-time QR fragment before its first paint.
                if (view != web || !loading || !url.split("#", 2)[0].equals(origin + "/")) return;
                loading = waiting = false;
                retryDelay = 2000;
                connectionHandler.removeCallbacks(timeout);
                waitingPanel.setVisibility(View.GONE);
            }
            @Override public void onPageFinished(WebView view, String url) {
                if (view == web) CookieManager.getInstance().flush();
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams options) {
                if (photoResult != null) photoResult.onReceiveValue(null);
                photoResult = callback;
                Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                pick.setType("image/*");
                pick.addCategory(Intent.CATEGORY_OPENABLE);
                try {
                    startActivityForResult(pick, PHOTO);
                } catch (android.content.ActivityNotFoundException e) {
                    photoResult = null;
                    callback.onReceiveValue(null);
                }
                return true;
            }
        });
        web.setBackgroundColor(BACKGROUND);
        content.addView(web, new FrameLayout.LayoutParams(-1, -1));
        showWaitingPanel();
        waiting = true;
        retryDelay = 2000;
        loadConnection();
    }

    private static boolean isPulsoidWidget(Uri uri) {
        String path = uri.getEncodedPath();
        return "https".equals(uri.getScheme()) && "pulsoid.net".equals(uri.getEncodedAuthority())
                && uri.getEncodedQuery() == null && path != null
                && path.matches("/widget/view/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}");
    }

    private void showWaitingPanel() {
        waitingPanel = new LinearLayout(this);
        waitingPanel.setOrientation(LinearLayout.VERTICAL);
        waitingPanel.setGravity(Gravity.CENTER);
        waitingPanel.setPadding(dp(24), dp(24), dp(24), dp(24));
        waitingPanel.setBackgroundColor(BACKGROUND);
        waitingPanel.addView(text("Bilgisayara bağlanılıyor", 24, Color.WHITE));
        waitingText = text("Kayıtlı bağlantı açılıyor…", 15, 0xffb5b7bf);
        waitingText.setGravity(Gravity.CENTER);
        waitingText.setPadding(0, dp(8), 0, dp(14));
        waitingPanel.addView(waitingText);
        Button settings = new Button(this);
        settings.setText("Bağlantı ayarları");
        settings.setOnClickListener(view -> showSetup(""));
        waitingPanel.addView(settings);
        content.addView(waitingPanel, new FrameLayout.LayoutParams(-1, -1));
    }

    private void loadConnection() {
        if (!foreground || !waiting || loading || searching || web == null) return;
        String token = Uri.parse(connectionUrl).getFragment() == null && !verified
                ? PcDiscovery.sessionCookie(origin) : null;
        if (token == null) {
            loadWeb();
            return;
        }
        searching = true;
        WebView expected = web;
        discovery.find(origin, token, result -> {
            if (web != expected || !foreground) return;
            if (result == null) {
                searching = false;
                waitForPc();
            } else if (origin.equals(result.origin)) {
                searching = false;
                loadWeb();
            } else {
                String cookie = "mai_deck=" + token + "; Path=/; Max-Age=" + result.maxAge
                        + "; HttpOnly; SameSite=Strict";
                CookieManager.getInstance().setCookie(result.origin + "/", cookie, saved -> {
                    if (web != expected || !foreground) return;
                    searching = false;
                    if (saved) {
                        CookieManager.getInstance().flush();
                        connect(result.origin, true);
                    } else {
                        waitForPc();
                    }
                });
            }
        });
    }

    private void loadWeb() {
        verified = false;
        loading = true;
        connectionHandler.postDelayed(timeout, 8000);
        web.loadUrl(connectionUrl);
    }

    private void connectionFailed(WebView view) {
        if (web == null || web != view || !loading) return;
        loading = false;
        connectionHandler.removeCallbacks(timeout);
        web.stopLoading();
        waitForPc();
    }

    private void waitForPc() {
        waitingText.setText("PC yerel ağda aranıyor. Bulununca panel otomatik açılacak.");
        if (foreground) {
            connectionHandler.postDelayed(retry, retryDelay);
            retryDelay = Math.min(retryDelay * 2, 15000);
        }
    }

    private void scan() {
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] { Manifest.permission.CAMERA }, CAMERA_PERMISSION);
        } else {
            startActivityForResult(new Intent(this, ScannerActivity.class), SCAN);
        }
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] grants) {
        super.onRequestPermissionsResult(request, permissions, grants);
        if (request == CAMERA_PERMISSION && grants.length > 0 && grants[0] == PackageManager.PERMISSION_GRANTED) scan();
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == DeckUpdate.INSTALL_PERMISSION) updates.permissionReturned();
        if (request == SCAN && result == RESULT_OK && data != null) {
            String scanned = data.getStringExtra("pair");
            if (scanned != null) connect(scanned);
        }
        if (request == PHOTO && photoResult != null) {
            Uri chosen = result == RESULT_OK && data != null ? data.getData() : null;
            photoResult.onReceiveValue(chosen == null ? null : new Uri[] { chosen });
            photoResult = null;
        }
    }

    private void releaseWeb() {
        discovery.cancel();
        connectionHandler.removeCallbacks(retry);
        connectionHandler.removeCallbacks(timeout);
        loading = searching = waiting = false;
        CookieManager.getInstance().flush();
        content.removeAllViews();
        if (web != null) {
            web.stopLoading();
            web.destroy();
            web = null;
        }
        waitingPanel = null;
        waitingText = null;
    }

    @Override protected void onStart() {
        super.onStart();
        foreground = true;
        if (waiting) loadConnection();
        else if (web != null) web.evaluateJavascript("window.dispatchEvent(new Event('online'))", null);
    }

    @Override protected void onStop() {
        foreground = false;
        discovery.cancel();
        searching = false;
        connectionHandler.removeCallbacks(retry);
        connectionHandler.removeCallbacks(timeout);
        if (loading) {
            loading = false;
            web.stopLoading();
        }
        CookieManager.getInstance().flush();
        super.onStop();
    }

    @Override public void onBackPressed() {
        if (web != null) showSetup("");
        else super.onBackPressed();
    }

    @Override protected void onDestroy() {
        if (photoResult != null) photoResult.onReceiveValue(null);
        releaseWeb();
        discovery.close();
        updates.close();
        super.onDestroy();
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
}
