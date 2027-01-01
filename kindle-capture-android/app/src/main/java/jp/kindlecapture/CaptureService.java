package jp.kindlecapture;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.hardware.HardwareBuffer;
import android.os.Handler;
import android.os.Looper;
import android.view.Display;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/** Kindle の上に操作パネルを出し、撮影とページ送りを行うユーザー補助サービス。 */
public class CaptureService extends AccessibilityService {
    static final String KINDLE = "com.amazon.kindle";
    private static final int SCREENSHOT_RETRIES = 5;

    /** 同じプロセスの MainActivity からパネルを出すための参照。メインスレッドでのみ触る。 */
    static CaptureService instance;

    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService callbacks = Executors.newSingleThreadExecutor();
    private WindowManager windows;
    private View panel;
    private View keepScreenOn;
    private volatile boolean running;
    private volatile boolean stop;

    @Override
    protected void onServiceConnected() {
        windows = getSystemService(WindowManager.class);
        instance = this;
    }

    @Override
    public void onDestroy() {
        stop = true;
        instance = null;
        hidePanel();
        releaseScreen();
        callbacks.shutdown();
        super.onDestroy();
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        // 前面アプリの確認は、ページを送る直前に requireKindle() で行う
    }

    @Override
    public void onInterrupt() {
        stop = true;
    }

    /** 撮影中は画面に何も出せないため、音量キーを停止ボタンとして使う。 */
    @Override
    protected boolean onKeyEvent(KeyEvent event) {
        int code = event.getKeyCode();
        if (running && (code == KeyEvent.KEYCODE_VOLUME_DOWN || code == KeyEvent.KEYCODE_VOLUME_UP)) {
            stop = true;
            return true;
        }
        return false;
    }

    // --- 操作パネル(すべてメインスレッド) ---------------------------------

    void showPanel(String message) {
        if (running) {
            return;
        }
        hidePanel();
        int pad = Math.round(12 * getResources().getDisplayMetrics().density);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(pad, pad, pad, pad);
        box.setBackgroundColor(0xE6202020);
        TextView text = new TextView(this);
        text.setText(message);
        text.setTextColor(Color.WHITE);
        box.addView(text);
        LinearLayout buttons = new LinearLayout(this);
        Button start = new Button(this);
        start.setText("開始");
        start.setOnClickListener(v -> start());
        Button close = new Button(this);
        close.setText("閉じる");
        close.setOnClickListener(v -> hidePanel());
        buttons.addView(start);
        buttons.addView(close);
        box.addView(buttons);

        WindowManager.LayoutParams p = overlay(WindowManager.LayoutParams.WRAP_CONTENT, 0);
        p.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
        p.y = pad * 6;
        windows.addView(box, p);
        panel = box;
    }

    private void hidePanel() {
        if (panel != null) {
            windows.removeView(panel);
            panel = null;
        }
    }

    private void holdScreen() {
        keepScreenOn = new View(this);
        WindowManager.LayoutParams p = overlay(1, WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
                | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE);
        p.gravity = Gravity.TOP | Gravity.START;
        windows.addView(keepScreenOn, p);
    }

    private void releaseScreen() {
        if (keepScreenOn != null) {
            windows.removeView(keepScreenOn);
            keepScreenOn = null;
        }
    }

    private static WindowManager.LayoutParams overlay(int size, int flags) {
        return new WindowManager.LayoutParams(size, size,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | flags, PixelFormat.TRANSLUCENT);
    }

    // --- 撮影 -------------------------------------------------------------

    private void start() {
        if (running) {
            return;
        }
        hidePanel();
        holdScreen();
        stop = false;
        running = true;
        Settings settings = Settings.load(this);
        new Thread(() -> {
            String message = capture(settings);
            main.post(() -> {
                running = false;
                if (instance == this) {
                    releaseScreen();
                    showPanel(message);
                }
            });
        }, "capture").start();
    }

    /** 撮影を最後まで行い、パネルに出す結果の文を返す。 */
    private String capture(Settings settings) {
        String name = new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.ROOT).format(new Date());
        Storage storage = new Storage(getContentResolver(), name);
        int[] saved = {0};
        String message;
        try {
            Thread.sleep(1000); // パネルが消えるのを待つ
            requireKindle();
            PageLoop.Result r = new PageLoop<>(new KindleDevice(settings, storage, saved),
                    settings.maxPages).run();
            message = switch (r.reason) {
                case END -> "最後のページまで撮影しました";
                case MAX -> "最大ページ数に達しました";
                case STOPPED -> "停止しました";
            };
        } catch (PageLoop.CaptureException e) {
            message = e.getMessage();
        } catch (Exception e) {
            message = "エラーで停止しました: " + e;
        }
        if (saved[0] == 0) {
            return message;
        }
        message += "(" + saved[0] + " ページ)\n画像: Pictures/KindleCapture/" + name;
        if (settings.pdf) {
            try {
                storage.savePdf();
                message += "\nPDF: Documents/KindleCapture/" + name + ".pdf";
            } catch (Exception e) {
                message += "\nPDF は作成できませんでした: " + e.getMessage();
            }
        }
        return message;
    }

    /** 前面が Kindle でなければ止める。他のアプリを撮影・操作しないための確認。 */
    private void requireKindle() throws Exception {
        for (int i = 0; i < 5; i++) {
            AccessibilityNodeInfo root = getRootInActiveWindow();
            if (root != null) {
                if (KINDLE.contentEquals(String.valueOf(root.getPackageName()))) {
                    return;
                }
                break;
            }
            Thread.sleep(300); // 画面の切り替わり中は一時的に null になる
        }
        throw new PageLoop.CaptureException("Kindle の本が前面にないため停止しました");
    }

    private final class KindleDevice implements PageLoop.Device<Bitmap> {
        private final Settings settings;
        private final Storage storage;
        private final int[] saved;

        KindleDevice(Settings settings, Storage storage, int[] saved) {
            this.settings = settings;
            this.storage = storage;
            this.saved = saved;
        }

        @Override
        public PageLoop.Frame<Bitmap> grab() throws Exception {
            requireKindle();
            Bitmap b = screenshot();
            int w = b.getWidth();
            int h = b.getHeight();
            byte[] gray = new byte[w * h];
            int[] row = new int[w];
            for (int y = 0; y < h; y++) {
                b.getPixels(row, 0, w, 0, y, w, 1);
                for (int x = 0; x < w; x++) {
                    int c = row[x];
                    gray[y * w + x] = (byte) ((Color.red(c) * 3 + Color.green(c) * 6
                            + Color.blue(c)) / 10);
                }
            }
            return new PageLoop.Frame<>(b, gray, w, h);
        }

        @Override
        public void turnPage() throws Exception {
            requireKindle();
            Rect r = windows.getCurrentWindowMetrics().getBounds();
            // 端から始めると「戻る」操作になるため、内側だけでスワイプする
            float left = r.width() * 0.2f;
            float right = r.width() * 0.8f;
            float y = r.height() * 0.5f;
            Path path = new Path();
            path.moveTo(settings.rightToLeft ? left : right, y);
            path.lineTo(settings.rightToLeft ? right : left, y);
            GestureDescription swipe = new GestureDescription.Builder()
                    .addStroke(new GestureDescription.StrokeDescription(path, 0, 200)).build();
            CompletableFuture<Void> done = new CompletableFuture<>();
            boolean sent = dispatchGesture(swipe, new GestureResultCallback() {
                @Override
                public void onCompleted(GestureDescription g) {
                    done.complete(null);
                }

                @Override
                public void onCancelled(GestureDescription g) {
                    done.complete(null); // めくれていなければ PageLoop が送り直す
                }
            }, main);
            if (!sent) {
                throw new PageLoop.CaptureException("ページ送りの操作を送れませんでした");
            }
            done.get(5, TimeUnit.SECONDS);
        }

        @Override
        public void save(Bitmap image, int page) throws Exception {
            storage.savePage(image, page);
            saved[0] = page;
        }

        @Override
        public boolean stopRequested() {
            return stop;
        }

        @Override
        public void sleep(long ms) throws InterruptedException {
            Thread.sleep(ms);
        }
    }

    private Bitmap screenshot() throws Exception {
        for (int i = 0; ; i++) {
            CompletableFuture<Object> result = new CompletableFuture<>();
            takeScreenshot(Display.DEFAULT_DISPLAY, callbacks, new TakeScreenshotCallback() {
                @Override
                public void onSuccess(ScreenshotResult shot) {
                    try (HardwareBuffer buffer = shot.getHardwareBuffer()) {
                        Bitmap hw = Bitmap.wrapHardwareBuffer(buffer, shot.getColorSpace());
                        result.complete(hw.copy(Bitmap.Config.ARGB_8888, false));
                    } catch (RuntimeException | OutOfMemoryError e) {
                        result.completeExceptionally(e);
                    }
                }

                @Override
                public void onFailure(int errorCode) {
                    result.complete(errorCode);
                }
            });
            Object value = result.get(10, TimeUnit.SECONDS);
            if (value instanceof Bitmap) {
                return (Bitmap) value;
            }
            int code = (Integer) value;
            if (code == ERROR_TAKE_SCREENSHOT_SECURE_WINDOW) {
                throw new PageLoop.CaptureException("この画面は撮影が禁止されているため、撮影できません");
            }
            // 撮影間隔が短すぎると拒否される(Android 11 では 1 秒必要)
            if (code != ERROR_TAKE_SCREENSHOT_INTERVAL_TIME_SHORT || i >= SCREENSHOT_RETRIES) {
                throw new PageLoop.CaptureException("撮影に失敗しました(コード " + code + ")");
            }
            Thread.sleep(400);
        }
    }
}
