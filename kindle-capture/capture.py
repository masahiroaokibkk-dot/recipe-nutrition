"""撮影 → ページ送り → 変化待ち を繰り返す本体。GUI には依存しない。"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image, ImageChops


class CaptureError(Exception):
    """ユーザーにそのまま表示できるエラー。"""


@dataclass
class Settings:
    key: str = "left"  # ページ送りのキー
    max_pages: int = 500
    settle: float = 0.3  # 画面が止まったとみなす確認間隔(秒)
    timeout: float = 4.0  # 1 回のキー送信でページが変わるのを待つ上限(秒)
    key_attempts: int = 2  # この回数送っても変わらなければ最終ページとみなす


def same_image(a: Image.Image, b: Image.Image) -> bool:
    """ごく僅かな描画の揺れを無視して、同じ画面かどうかを返す。"""
    if a.size != b.size:
        return False
    hist = ImageChops.difference(a, b).convert("L").histogram()
    return sum(hist[24:]) <= 10


def is_blank(img: Image.Image) -> bool:
    return all(hi - lo <= 2 for lo, hi in img.getextrema())


def run(
    grab: Callable[[], Image.Image],
    press: Callable[[str], None],
    out_dir: Path,
    settings: Settings,
    should_stop: Callable[[], bool] = lambda: False,
    on_page: Callable[[int], None] = lambda n: None,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[list[Path], str]:
    """撮影を実行し、(保存したファイル, 終了理由) を返す。

    終了理由は "end"(最終ページ) / "max"(上限) / "stopped"(手動停止)。
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    current = grab()
    if is_blank(current):
        raise CaptureError(
            "撮影範囲が単色で、本の内容が写っていません。\n"
            "範囲の指定と、画面収録の許可(Mac)を確認してください。\n"
            "Kindle 側が撮影を禁止している画面は、このアプリでは撮影できません。"
        )

    while True:
        path = out_dir / f"page_{len(files) + 1:04d}.png"
        current.save(path)
        files.append(path)
        on_page(len(files))

        if should_stop():
            return files, "stopped"
        if len(files) >= settings.max_pages:
            return files, "max"

        following = None
        for _ in range(settings.key_attempts):
            press(settings.key)
            following = _wait_for_change(grab, current, settings, should_stop, sleep)
            if should_stop():
                return files, "stopped"
            if following is not None:
                break
        if following is None:
            return files, "end"
        current = following


def _wait_for_change(grab, before, settings, should_stop, sleep):
    """before と異なり、かつ動きが止まった画面を返す。変わらなければ None。"""
    last = before
    for _ in range(max(2, round(settings.timeout / settings.settle))):
        sleep(settings.settle)
        if should_stop():
            return None
        now = grab()
        if not same_image(now, before) and same_image(now, last):
            return now
        last = now
    # 動画など止まらない要素がある場合は、変わってさえいれば採用する
    return None if same_image(last, before) else last


def make_pdf(files: list[Path], pdf_path: Path) -> None:
    def pages():
        for f in files[1:]:
            with Image.open(f) as img:
                yield img.convert("RGB")

    with Image.open(files[0]) as first:
        first.convert("RGB").save(
            pdf_path, save_all=True, append_images=pages(), resolution=150, quality=92
        )
