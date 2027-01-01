package jp.kindlecapture;

/** 撮影 → ページ送り → 変化待ち を繰り返す本体。Android の API には依存しない。 */
final class PageLoop<T> {

    /** 撮影した 1 画面。gray は比較用の輝度(幅 × 高さ)。 */
    static final class Frame<T> {
        final T image;
        final byte[] gray;
        final int width;
        final int height;

        Frame(T image, byte[] gray, int width, int height) {
            this.image = image;
            this.gray = gray;
            this.width = width;
            this.height = height;
        }
    }

    interface Device<T> {
        Frame<T> grab() throws Exception;

        void turnPage() throws Exception;

        void save(T image, int page) throws Exception;

        boolean stopRequested();

        void sleep(long ms) throws InterruptedException;
    }

    enum Reason { END, MAX, STOPPED }

    static final class Result {
        final int pages;
        final Reason reason;

        Result(int pages, Reason reason) {
            this.pages = pages;
            this.reason = reason;
        }
    }

    /** そのままユーザーに見せるエラー。 */
    static final class CaptureException extends Exception {
        CaptureException(String message) {
            super(message);
        }
    }

    static final long SETTLE_MS = 500;
    static final int CHECKS_PER_TURN = 8;
    static final int TURN_ATTEMPTS = 2;
    /** 上下の端には時計や電池が出るため、比較からは除く。 */
    private static final double IGNORED_EDGE = 0.06;

    private final Device<T> device;
    private final int maxPages;

    PageLoop(Device<T> device, int maxPages) {
        this.device = device;
        this.maxPages = maxPages;
    }

    Result run() throws Exception {
        Frame<T> current = device.grab();
        if (isBlank(current)) {
            throw new CaptureException(
                    "画面が単色で、本の内容が写っていません。撮影が禁止されている画面は撮影できません。");
        }
        int pages = 0;
        while (true) {
            if (device.stopRequested()) {
                return new Result(pages, Reason.STOPPED);
            }
            device.save(current.image, ++pages);
            if (pages >= maxPages) {
                return new Result(pages, Reason.MAX);
            }
            Frame<T> next = null;
            for (int i = 0; i < TURN_ATTEMPTS && next == null; i++) {
                if (device.stopRequested()) {
                    return new Result(pages, Reason.STOPPED);
                }
                device.turnPage();
                next = waitForChange(current);
            }
            if (device.stopRequested()) {
                return new Result(pages, Reason.STOPPED);
            }
            if (next == null) {
                return new Result(pages, Reason.END);
            }
            current = next;
        }
    }

    /** before と異なり、かつ動きが止まった画面を返す。変わらなければ null。 */
    private Frame<T> waitForChange(Frame<T> before) throws Exception {
        Frame<T> last = before;
        for (int i = 0; i < CHECKS_PER_TURN; i++) {
            device.sleep(SETTLE_MS);
            if (device.stopRequested()) {
                return null;
            }
            Frame<T> now = device.grab();
            if (!same(now, before) && same(now, last)) {
                return now;
            }
            last = now;
        }
        return same(last, before) ? null : last;
    }

    static boolean same(Frame<?> a, Frame<?> b) {
        if (a.width != b.width || a.height != b.height) {
            return false;
        }
        int edge = (int) (a.height * IGNORED_EDGE);
        int changed = 0;
        for (int i = edge * a.width; i < (a.height - edge) * a.width; i++) {
            if (Math.abs((a.gray[i] & 0xff) - (b.gray[i] & 0xff)) >= 24 && ++changed > 10) {
                return false;
            }
        }
        return true;
    }

    static boolean isBlank(Frame<?> f) {
        int edge = (int) (f.height * IGNORED_EDGE);
        int min = 255;
        int max = 0;
        for (int i = edge * f.width; i < (f.height - edge) * f.width; i++) {
            int v = f.gray[i] & 0xff;
            min = Math.min(min, v);
            max = Math.max(max, v);
        }
        return max - min <= 2;
    }
}
