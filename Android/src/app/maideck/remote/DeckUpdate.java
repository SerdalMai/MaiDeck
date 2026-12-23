package app.maideck.remote;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.webkit.CookieManager;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HashSet;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.Consumer;

final class DeckUpdate {
    static final int INSTALL_PERMISSION = 13;
    private static final int MAX_APK = 32 * 1024 * 1024;
    private static final int SIGNING = Build.VERSION.SDK_INT >= 28
            ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
    private static final String TITLE = "MAİ DECK Güncellemeleri";

    private final Activity activity;
    private final PackageInfo installed;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private boolean busy;
    private boolean closed;
    private Runnable afterPermission;
    private AlertDialog progress;

    DeckUpdate(Activity activity) {
        this.activity = activity;
        try {
            installed = activity.getPackageManager().getPackageInfo(activity.getPackageName(), SIGNING);
        } catch (PackageManager.NameNotFoundException missing) {
            throw new IllegalStateException("MAİ DECK package metadata is missing", missing);
        }
    }

    long versionCode() { return versionCode(installed); }

    void open(String origin) {
        if (busy || afterPermission != null) return;
        String token = PcDiscovery.sessionCookie(origin);
        if (token == null) {
            message("Güncellemeleri denetlemek için önce bilgisayara bağlan.");
            return;
        }
        run("Yeni sürüm aranıyor…", () -> readRelease(origin, token), release -> {
            if (release == null || release.code <= versionCode()) {
                message("Kurulu sürüm " + installed.versionName + ". Şu anda yeni sürüm yok.");
            } else {
                new AlertDialog.Builder(activity).setTitle("MAİ DECK " + release.name)
                        .setMessage("Yeni sürüm hazır. Eşleşmen ve tuş düzenin korunacak.")
                        .setNegativeButton("Şimdi değil", null)
                        .setPositiveButton("Güncelle", (dialog, which) ->
                                requestInstall(() -> download(origin, release)))
                        .show();
            }
        });
    }

    private void requestInstall(Runnable next) {
        if (canInstall()) {
            next.run();
            return;
        }
        new AlertDialog.Builder(activity).setTitle("Kurulum izni")
                .setMessage("Android, MAİ DECK’in kendi güncellemesini kurabilmesi için bu kaynağa bir kez izin ister.")
                .setNegativeButton("Vazgeç", null)
                .setPositiveButton("Ayarları aç", (dialog, which) -> {
                    try {
                        afterPermission = next;
                        Uri app = Uri.parse("package:" + activity.getPackageName());
                        activity.startActivityForResult(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, app),
                                INSTALL_PERMISSION);
                    } catch (ActivityNotFoundException | SecurityException unavailable) {
                        afterPermission = null;
                        message("Android kurulum izni ekranını açamadı.");
                    }
                }).show();
    }

    void permissionReturned() {
        Runnable next = afterPermission;
        afterPermission = null;
        if (next == null) return;
        if (canInstall()) next.run();
        else message("Kurulum izni verilmedi. MAİ DECK kullanıma hazır.");
    }

    private boolean canInstall() {
        return Build.VERSION.SDK_INT < 26 || activity.getPackageManager().canRequestPackageInstalls();
    }

    private void download(String origin, Release release) {
        run("Güncelleme hazırlanıyor…", () -> fetchApk(origin, release), file -> {
            CookieManager.getInstance().flush();
            Uri shared = UpdateArchiveProvider.share(activity, file);
            Intent install = new Intent(Intent.ACTION_VIEW).setDataAndType(shared, UpdateArchiveProvider.APK_TYPE)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            install.setClipData(ClipData.newRawUri("MAİ DECK", shared));
            try {
                activity.startActivity(install);
            } catch (ActivityNotFoundException | SecurityException unavailable) {
                file.delete();
                message("Android kurulum ekranını açamadı.");
            }
        });
    }

    private <T> void run(String label, Work<T> work, Consumer<T> success) {
        if (busy || closed) return;
        busy = true;
        progress = new AlertDialog.Builder(activity).setTitle(TITLE).setMessage(label)
                .setCancelable(false).show();
        worker.execute(() -> {
            T result = null;
            String error = null;
            try {
                result = work.run();
            } catch (IOException | JSONException | GeneralSecurityException | SecurityException unavailable) {
                error = unavailable instanceof UpdateException ? unavailable.getMessage()
                        : "Güncelleme alınamadı. Bilgisayarla bağlantını kontrol edip yeniden dene.";
            } finally {
                T value = result;
                String detail = error;
                activity.runOnUiThread(() -> {
                    busy = false;
                    if (closed) return;
                    progress.dismiss();
                    progress = null;
                    if (detail != null) message(detail);
                    else success.accept(value);
                });
            }
        });
    }

    private void message(String text) {
        new AlertDialog.Builder(activity).setTitle(TITLE).setMessage(text)
                .setPositiveButton("Tamam", null).show();
    }

    private static Release readRelease(String origin, String token) throws IOException, JSONException {
        if (PcDiscovery.prove(origin, token) == null) {
            throw new UpdateException("Kayıtlı bilgisayara ulaşılamadı. Bağlanınca yeniden dene.");
        }
        HttpURLConnection connection = open(origin, "/api/android-update");
        connection.setRequestProperty("Cookie", "mai_deck=" + token);
        try {
            if (connection.getResponseCode() == 404) {
                throw new UpdateException("Güncellemeler için bilgisayardaki MAİ DECK’i güncelle.");
            }
            try (InputStream input = connection.getInputStream()) {
                ByteArrayOutputStream payload = new ByteArrayOutputStream();
                transfer(input, payload, 4096, null);
                JSONObject data = new JSONObject(new String(payload.toByteArray(), StandardCharsets.UTF_8));
                if (data.isNull("release")) return null;
                return new Release(data.getJSONObject("release"));
            }
        } finally {
            connection.disconnect();
        }
    }

    private File fetchApk(String origin, Release release) throws IOException, GeneralSecurityException {
        File file = UpdateArchiveProvider.newArchive(activity);
        File folder = file.getParentFile();
        if (!folder.isDirectory() && !folder.mkdirs()) throw new IOException("Update cache is unavailable");
        File[] cached = folder.listFiles((dir, name) -> name.endsWith(".apk"));
        if (cached != null) {
            long cutoff = System.currentTimeMillis() - 24L * 60 * 60 * 1000;
            for (File old : cached) if (old.lastModified() < cutoff) old.delete();
        }
        boolean verified = false;
        HttpURLConnection connection = open(origin, "/android.apk");
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            int length;
            try (InputStream input = connection.getInputStream(); FileOutputStream output = new FileOutputStream(file)) {
                length = transfer(input, output, release.size, digest);
            }
            PackageInfo archive = activity.getPackageManager().getPackageArchiveInfo(file.getPath(), SIGNING);
            if (length != release.size || !MessageDigest.isEqual(release.digest, digest.digest())
                    || !isUpdate(archive, release)) {
                throw new UpdateException("Paket doğrulanamadı. Güncellemeyi yeniden denetle.");
            }
            verified = true;
            return file;
        } finally {
            connection.disconnect();
            if (!verified) file.delete();
        }
    }

    private boolean isUpdate(PackageInfo archive, Release release) {
        if (archive == null || !installed.packageName.equals(archive.packageName)
                || versionCode(archive) != release.code || release.code <= versionCode()
                || !release.name.equals(archive.versionName)) return false;
        Signature[] saved = signers(installed), received = signers(archive);
        return saved != null && received != null && saved.length > 0
                && new HashSet<>(Arrays.asList(saved)).equals(new HashSet<>(Arrays.asList(received)));
    }

    private static Signature[] signers(PackageInfo info) {
        if (Build.VERSION.SDK_INT < 28) return info.signatures;
        return info.signingInfo == null ? null : info.signingInfo.getApkContentsSigners();
    }

    private static long versionCode(PackageInfo info) {
        return Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
    }

    private static HttpURLConnection open(String origin, String path) throws IOException {
        if (MainActivity.address(origin) == null) throw new IOException("No local Windows address");
        HttpURLConnection connection = (HttpURLConnection) new URL(origin + path).openConnection(Proxy.NO_PROXY);
        connection.setInstanceFollowRedirects(false);
        connection.setConnectTimeout(4500);
        connection.setReadTimeout(5000);
        return connection;
    }

    private static int transfer(InputStream input, java.io.OutputStream output, int limit, MessageDigest digest)
            throws IOException {
        byte[] buffer = new byte[8192];
        int total = 0;
        long deadline = android.os.SystemClock.elapsedRealtime() + 60000;
        for (int count; (count = input.read(buffer)) != -1;) {
            total += count;
            if (total > limit || Thread.currentThread().isInterrupted()
                    || android.os.SystemClock.elapsedRealtime() > deadline) throw new IOException("Update transfer stopped");
            output.write(buffer, 0, count);
            if (digest != null) digest.update(buffer, 0, count);
        }
        return total;
    }

    void close() {
        closed = true;
        if (progress != null) progress.dismiss();
        worker.shutdownNow();
    }

    private interface Work<T> {
        T run() throws IOException, JSONException, GeneralSecurityException;
    }

    private static final class UpdateException extends IOException {
        UpdateException(String message) { super(message); }
    }

    private static final class Release {
        final long code;
        final String name;
        final int size;
        final byte[] digest;

        Release(JSONObject data) throws JSONException, IOException {
            code = data.getLong("version_code");
            name = data.getString("version_name");
            size = data.getInt("size");
            String hash = data.getString("sha256");
            if (code <= 0 || code > 2_100_000_000L || !name.matches("[0-9A-Za-z._-]{1,40}")
                    || size <= 0 || size > MAX_APK || !hash.matches("[a-f0-9]{64}")) {
                throw new UpdateException("Güncelleme bilgileri geçersiz.");
            }
            digest = new byte[32];
            for (int i = 0; i < digest.length; i++) {
                digest[i] = (byte) Integer.parseInt(hash.substring(i * 2, i * 2 + 2), 16);
            }
        }
    }
}
