from PIL import Image, ImageDraw

import pytest

from capture import CaptureError, Settings, make_pdf, run


class FakeKindle:
    """キーを受けてから lag 回の撮影の間、めくりアニメーションを返す本。"""

    def __init__(self, pages, lag=0, ignore_presses=()):
        self.pages, self.lag, self.ignore = pages, lag, ignore_presses
        self.pos = self.wait = self.presses = 0

    def press(self, key):
        self.presses += 1
        if self.presses not in self.ignore and self.pos < self.pages - 1:
            self.pos += 1
            self.wait = self.lag

    def grab(self):
        img = Image.new("RGB", (200, 200), "white")
        d = ImageDraw.Draw(img)
        d.rectangle((10, 10 + self.pos * 15, 60, 20 + self.pos * 15), fill="black")
        if self.wait:
            d.rectangle((0, 0, self.wait * 30, 200), fill="gray")
            self.wait -= 1
        return img

    def page(self, n):
        self.pos, self.wait = n, 0
        return self.grab()


def go(book, tmp_path, **kw):
    settings = kw.pop("settings", Settings())
    return run(book.grab, book.press, tmp_path, settings, sleep=lambda s: None, **kw)


@pytest.mark.parametrize("book", [
    FakeKindle(6), FakeKindle(6, lag=4), FakeKindle(6, ignore_presses=(3,))])
def test_every_page_once_and_stops_at_end(book, tmp_path):
    files, reason = go(book, tmp_path)
    assert reason == "end"
    assert len(files) == 6
    for i, f in enumerate(files):
        assert Image.open(f).tobytes() == book.page(i).tobytes()


def test_max_pages(tmp_path):
    files, reason = go(FakeKindle(9), tmp_path, settings=Settings(max_pages=3))
    assert (len(files), reason) == (3, "max")


def test_manual_stop(tmp_path):
    seen = []
    files, reason = go(FakeKindle(9), tmp_path, on_page=seen.append,
                       should_stop=lambda: len(seen) >= 2)
    assert (len(files), reason) == (2, "stopped")


def test_blank_screen_is_an_error(tmp_path):
    with pytest.raises(CaptureError):
        run(lambda: Image.new("RGB", (50, 50)), lambda k: None, tmp_path, Settings())


def test_pdf_has_all_pages(tmp_path):
    files, _ = go(FakeKindle(4), tmp_path)
    make_pdf(files, tmp_path / "b.pdf")
    assert b"/Count 4" in (tmp_path / "b.pdf").read_bytes()
