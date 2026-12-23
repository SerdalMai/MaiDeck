package app.maideck.remote;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.hardware.Camera;
import android.net.Uri;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import com.google.zxing.BinaryBitmap;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.ReaderException;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.io.IOException;
import java.util.Arrays;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

public final class ScannerActivity extends Activity implements SurfaceHolder.Callback {
    private Camera camera;
    private SurfaceHolder surface;
    private boolean running;
    private boolean surfaceReady;
    private long lastFrame;
    private final QRCodeReader reader = new QRCodeReader();
    private final AtomicBoolean reading = new AtomicBoolean();
    private final ExecutorService decoder = Executors.newSingleThreadExecutor();

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setBackgroundColor(0xff131418);
        TextView hint = new TextView(this);
        hint.setText("MAİ DECK QR kodunu kameraya göster");
        hint.setTextColor(Color.WHITE);
        hint.setTextSize(16);
        hint.setGravity(Gravity.CENTER);
        layout.addView(hint, new LinearLayout.LayoutParams(-1, 64));
        SurfaceView preview = new SurfaceView(this);
        layout.addView(preview, new LinearLayout.LayoutParams(-1, 0, 1));
        surface = preview.getHolder();
        surface.addCallback(this);
        setContentView(layout);
    }

    @Override protected void onResume() {
        super.onResume();
        running = true;
        if (surfaceReady) openCamera();
    }

    @Override protected void onPause() {
        running = false;
        closeCamera();
        super.onPause();
    }

    @Override protected void onDestroy() {
        decoder.shutdownNow();
        super.onDestroy();
    }

    @Override public void surfaceCreated(SurfaceHolder holder) {
        surfaceReady = true;
        if (running) openCamera();
    }

    @Override public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {}

    @Override public void surfaceDestroyed(SurfaceHolder holder) {
        surfaceReady = false;
        closeCamera();
    }

    private void openCamera() {
        if (camera != null) return;
        try {
            int cameraId = 0;
            Camera.CameraInfo info = new Camera.CameraInfo();
            int count = Camera.getNumberOfCameras();
            for (int index = 0; index < count; index++) {
                Camera.getCameraInfo(index, info);
                if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) {
                    cameraId = index;
                    break;
                }
            }
            Camera.getCameraInfo(cameraId, info);
            camera = Camera.open(cameraId);
            camera.setDisplayOrientation(info.facing == Camera.CameraInfo.CAMERA_FACING_BACK
                    ? info.orientation : (360 - info.orientation) % 360);
            Camera.Parameters parameters = camera.getParameters();
            if (parameters.getSupportedFocusModes() != null &&
                    parameters.getSupportedFocusModes().contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE)) {
                parameters.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
                camera.setParameters(parameters);
            }
            Camera.Size size = camera.getParameters().getPreviewSize();
            camera.setPreviewDisplay(surface);
            camera.setPreviewCallback((data, device) -> enqueue(data, size.width, size.height));
            camera.startPreview();
        } catch (IOException | RuntimeException error) {
            closeCamera();
            Toast.makeText(this, "Kamera açılamadı. Bilgisayar adresiyle bağlanabilirsin.", Toast.LENGTH_LONG).show();
            finish();
        }
    }

    private void enqueue(byte[] frame, int width, int height) {
        long now = SystemClock.elapsedRealtime();
        if (!running || frame == null || frame.length < width * height
                || now - lastFrame < 140 || !reading.compareAndSet(false, true)) return;
        lastFrame = now;
        byte[] luminance = Arrays.copyOf(frame, width * height);
        decoder.execute(() -> {
            try {
                PlanarYUVLuminanceSource source = new PlanarYUVLuminanceSource(luminance, width, height,
                        0, 0, width, height, false);
                String found = reader.decode(new BinaryBitmap(new HybridBinarizer(source))).getText();
                Uri uri = MainActivity.address(found);
                if (uri != null && uri.getFragment() != null) {
                    runOnUiThread(() -> {
                        if (!running) return;
                        running = false;
                        setResult(RESULT_OK, new Intent().putExtra("pair", found));
                        finish();
                    });
                }
            } catch (ReaderException ignored) {
                // Most preview frames do not contain a QR code.
            } finally {
                reader.reset();
                reading.set(false);
            }
        });
    }

    private void closeCamera() {
        if (camera == null) return;
        camera.setPreviewCallback(null);
        camera.stopPreview();
        camera.release();
        camera = null;
    }
}
