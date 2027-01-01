package jp.kindlecapture;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertThrows;

import org.junit.Test;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public class PageLoopTest {
    private static final int W = 100;
    private static final int H = 200;

    /** ページ送り後 lag 回はアニメーション中の画面を返す本。時計は毎回変わる。 */
    private static class FakeBook implements PageLoop.Device<Integer> {
        final int pages;
        final int lag;
        final int ignoredTurn;
        final List<Integer> saved = new ArrayList<>();
        int page = 1;
        int moving;
        int turns;
        int clock;
        int stopAfter = Integer.MAX_VALUE;

        FakeBook(int pages, int lag, int ignoredTurn) {
            this.pages = pages;
            this.lag = lag;
            this.ignoredTurn = ignoredTurn;
        }

        @Override
        public PageLoop.Frame<Integer> grab() {
            byte[] g = new byte[W * H];
            Arrays.fill(g, (byte) 255);
            Arrays.fill(g, 0, W * 5, (byte) (clock += 50));
            Arrays.fill(g, W * (20 + page * 10), W * (25 + page * 10), (byte) 0);
            int image = page;
            if (moving > 0) {
                Arrays.fill(g, W * 20, W * (20 + moving * 8), (byte) 128);
                moving--;
                image = -1;
            }
            return new PageLoop.Frame<>(image, g, W, H);
        }

        @Override
        public void turnPage() {
            if (++turns != ignoredTurn && page < pages) {
                page++;
                moving = lag;
            }
        }

        @Override
        public void save(Integer image, int number) {
            saved.add(image);
        }

        @Override
        public boolean stopRequested() {
            return saved.size() >= stopAfter;
        }

        @Override
        public void sleep(long ms) {
        }
    }

    private static void check(FakeBook book, int max, PageLoop.Reason reason, Integer... pages)
            throws Exception {
        PageLoop.Result r = new PageLoop<>(book, max).run();
        assertEquals(reason, r.reason);
        assertEquals(Arrays.asList(pages), book.saved);
        assertEquals(pages.length, r.pages);
    }

    @Test
    public void savesEveryPageOnceAndStopsAtEnd() throws Exception {
        check(new FakeBook(5, 0, 0), 99, PageLoop.Reason.END, 1, 2, 3, 4, 5);
    }

    @Test
    public void waitsForAnimation() throws Exception {
        check(new FakeBook(5, 3, 0), 99, PageLoop.Reason.END, 1, 2, 3, 4, 5);
    }

    @Test
    public void retriesIgnoredSwipe() throws Exception {
        check(new FakeBook(5, 0, 2), 99, PageLoop.Reason.END, 1, 2, 3, 4, 5);
    }

    @Test
    public void stopsAtMaximum() throws Exception {
        check(new FakeBook(5, 0, 0), 3, PageLoop.Reason.MAX, 1, 2, 3);
    }

    @Test
    public void stopsOnRequest() throws Exception {
        FakeBook book = new FakeBook(5, 0, 0);
        book.stopAfter = 2;
        check(book, 99, PageLoop.Reason.STOPPED, 1, 2);
        assertEquals("停止後はページを送らない", 1, book.turns);
    }

    @Test
    public void blankScreenIsAnError() {
        FakeBook black = new FakeBook(5, 0, 0) {
            @Override
            public PageLoop.Frame<Integer> grab() {
                return new PageLoop.Frame<>(0, new byte[W * H], W, H);
            }
        };
        assertThrows(PageLoop.CaptureException.class, () -> new PageLoop<>(black, 9).run());
        assertEquals(0, black.saved.size());
    }
}
