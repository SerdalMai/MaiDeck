package app.maideck.remote;

import android.content.Context;
import android.net.Uri;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.os.Handler;
import android.os.Looper;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.ArrayDeque;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.Consumer;

final class PcDiscovery {
    private static final String SERVICE = "_maideck._tcp";
    private static final long MAX_AGE = 90L * 24 * 60 * 60;
    private final NsdManager manager;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService network = Executors.newSingleThreadExecutor();
    private Search active;

    PcDiscovery(Context context) {
        manager = (NsdManager) context.getSystemService(Context.NSD_SERVICE);
    }

    static String sessionCookie(String origin) {
        String raw = android.webkit.CookieManager.getInstance().getCookie(origin);
        if (raw != null) {
            for (String item : raw.split(";")) {
                String cookie = item.trim();
                if (cookie.matches("mai_deck=[A-Za-z0-9_-]{43}")) return cookie.substring(9);
            }
        }
        return null;
    }

    void find(String preferred, String token, Consumer<Result> callback) {
        cancel();
        active = new Search(preferred, token, callback);
        active.start();
    }

    void cancel() {
        if (active != null) active.finish(null, false);
    }

    void close() {
        cancel();
        network.shutdownNow();
    }

    static final class Result {
        final String origin;
        final long maxAge;

        Result(String origin, long maxAge) {
            this.origin = origin;
            this.maxAge = maxAge;
        }
    }

    private final class Search implements NsdManager.DiscoveryListener {
        private final String preferred;
        private final String token;
        private final int port;
        private final Consumer<Result> callback;
        private final Set<String> seenServices = new HashSet<>();
        private final Set<String> checkedOrigins = new HashSet<>();
        private final ArrayDeque<NsdServiceInfo> unresolved = new ArrayDeque<>();
        private final Runnable timedOut = () -> finish(null, true);
        private volatile boolean cancelled;
        private boolean browsing;
        private boolean resolving;

        Search(String preferred, String token, Consumer<Result> callback) {
            this.preferred = preferred;
            this.token = token;
            this.port = Uri.parse(preferred).getPort();
            this.callback = callback;
        }

        void start() {
            main.postDelayed(timedOut, 8500);
            verify(preferred, true);
        }

        private void verify(String origin, boolean preferredAddress) {
            if (!checkedOrigins.add(origin)) return;
            network.execute(() -> {
                if (cancelled) return;
                Result result = prove(origin, token);
                main.post(() -> {
                    if (cancelled) return;
                    if (result != null) finish(result, true);
                    else if (preferredAddress) browse();
                });
            });
        }

        private void browse() {
            if (manager == null) {
                finish(null, true);
                return;
            }
            try {
                manager.discoverServices(SERVICE, NsdManager.PROTOCOL_DNS_SD, this);
                browsing = true;
            } catch (IllegalArgumentException | IllegalStateException | SecurityException unavailable) {
                finish(null, true);
            }
        }

        @Override public void onServiceFound(NsdServiceInfo service) {
            main.post(() -> {
                if (cancelled || service.getServiceName() == null || seenServices.size() >= 12
                        || !seenServices.add(service.getServiceName())) return;
                unresolved.add(service);
                resolveNext();
            });
        }

        private void resolveNext() {
            if (cancelled || resolving || unresolved.isEmpty()) return;
            resolving = true;
            try {
                manager.resolveService(unresolved.removeFirst(), new NsdManager.ResolveListener() {
                    @Override public void onResolveFailed(NsdServiceInfo service, int error) {
                        main.post(() -> resolved(null));
                    }
                    @Override public void onServiceResolved(NsdServiceInfo service) {
                        main.post(() -> resolved(service));
                    }
                });
            } catch (IllegalArgumentException | IllegalStateException | SecurityException unavailable) {
                resolving = false;
            }
        }

        private void resolved(NsdServiceInfo service) {
            if (cancelled) return;
            resolving = false;
            InetAddress host = service == null ? null : service.getHost();
            if (host != null && service.getPort() == port) {
                String origin = "http://" + host.getHostAddress() + ":" + port;
                if (MainActivity.address(origin) != null) verify(origin, false);
            }
            resolveNext();
        }

        void finish(Result result, boolean report) {
            if (cancelled) return;
            cancelled = true;
            active = null;
            main.removeCallbacks(timedOut);
            if (browsing) {
                try {
                    manager.stopServiceDiscovery(this);
                } catch (IllegalArgumentException | IllegalStateException ignored) {
                }
            }
            if (report) callback.accept(result);
        }

        @Override public void onDiscoveryStarted(String type) {}
        @Override public void onDiscoveryStopped(String type) {}
        @Override public void onServiceLost(NsdServiceInfo service) {}
        @Override public void onStartDiscoveryFailed(String type, int error) {
            main.post(() -> finish(null, true));
        }
        @Override public void onStopDiscoveryFailed(String type, int error) {}
    }

    static Result prove(String origin, String token) {
        HttpURLConnection socket = null;
        try {
            URL url = new URL(origin + "/api/discovery");
            String authority = url.getAuthority();
            String nonce = PcProof.nonce();
            JSONObject probe = new JSONObject();
            probe.put("nonce", nonce);
            probe.put("lookup", PcProof.sign(token, "lookup", authority, nonce, ""));
            byte[] body = probe.toString().getBytes(StandardCharsets.US_ASCII);
            socket = (HttpURLConnection) url.openConnection(Proxy.NO_PROXY);
            socket.setInstanceFollowRedirects(false);
            socket.setConnectTimeout(1200);
            socket.setReadTimeout(1200);
            socket.setRequestMethod("POST");
            socket.setRequestProperty("Origin", origin);
            socket.setRequestProperty("Content-Type", "application/json");
            socket.setDoOutput(true);
            socket.setFixedLengthStreamingMode(body.length);
            try (OutputStream output = socket.getOutputStream()) { output.write(body); }
            if (socket.getResponseCode() != 200) return null;
            try (InputStream stream = socket.getInputStream()) {
                ByteArrayOutputStream payload = new ByteArrayOutputStream();
                byte[] chunk = new byte[512];
                for (int count; (count = stream.read(chunk)) != -1;) {
                    if (payload.size() + count > 512) return null;
                    payload.write(chunk, 0, count);
                }
                JSONObject reply = new JSONObject(new String(payload.toByteArray(), StandardCharsets.US_ASCII));
                long maxAge = reply.getLong("max_age");
                String expected = PcProof.sign(token, "host", authority, nonce, "\n" + maxAge);
                if (maxAge > 0 && maxAge <= MAX_AGE && PcProof.matches(expected, reply.getString("proof"))) {
                    return new Result(origin, maxAge);
                }
            }
        } catch (IOException | JSONException | GeneralSecurityException unavailable) {
            // A service announcement alone never authorizes a new address.
        } finally {
            if (socket != null) socket.disconnect();
        }
        return null;
    }
}
