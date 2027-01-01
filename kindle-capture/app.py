"""Kindle 自動撮影アプリ (Windows / Mac)。起動: python app.py"""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

if sys.platform == "win32":
    # 拡大表示(125% など)でも座標と撮影範囲がずれないよう、他より先に設定する
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except OSError:
        pass

import mss
import pyautogui
from PIL import Image, ImageTk

from capture import CaptureError, Settings, make_pdf, run

KEYS = {
    "← 左キー(縦書き・マンガ)": "left",
    "→ 右キー(横書き)": "right",
    "PageDown キー": "pagedown",
}
COUNTDOWN = 5
REASONS = {
    "end": "最終ページまで撮影しました",
    "max": "最大ページ数に達しました",
    "stopped": "停止しました",
}


def to_image(shot) -> Image.Image:
    return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def mouse_in_corner() -> bool:
    x, y = pyautogui.position()
    return x <= 3 and y <= 3


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.region: dict | None = None
        self.events: queue.Queue = queue.Queue()
        self.stop = threading.Event()
        self.running = False

        root.title("Kindle 自動撮影")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        f = ttk.Frame(root, padding=14)
        f.grid()

        self.region_text = tk.StringVar(value="未指定")
        self.key = tk.StringVar(value=next(iter(KEYS)))
        self.max_pages = tk.StringVar(value="500")
        self.out = tk.StringVar(value=str(Path.home() / "KindleCapture"))
        self.pdf = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Kindle で最初のページを開き、範囲を指定してください")

        def row(r, label, widget, button=None):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=4)
            widget.grid(row=r, column=1, sticky="we", padx=8)
            if button:
                button.grid(row=r, column=2)

        row(0, "撮影範囲", ttk.Label(f, textvariable=self.region_text),
            ttk.Button(f, text="範囲を指定", command=self.select_region))
        row(1, "ページ送り", ttk.Combobox(
            f, textvariable=self.key, values=list(KEYS), state="readonly", width=28))
        row(2, "最大ページ数", ttk.Spinbox(f, textvariable=self.max_pages, from_=1, to=5000))
        row(3, "保存先", ttk.Entry(f, textvariable=self.out),
            ttk.Button(f, text="選択", command=self.choose_dir))
        ttk.Checkbutton(f, text="撮影後に PDF にまとめる", variable=self.pdf).grid(
            row=4, column=1, sticky="w", padx=8, pady=4)
        self.start_btn = ttk.Button(f, text="撮影開始", command=self.start)
        self.start_btn.grid(row=5, column=1, sticky="we", padx=8, pady=6)
        self.stop_btn = ttk.Button(f, text="停止", command=self.stop.set, state="disabled")
        self.stop_btn.grid(row=5, column=2)
        ttk.Label(f, textvariable=self.status, wraplength=430).grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(6, 0))

    # --- 範囲指定 -------------------------------------------------------
    def select_region(self):
        self.root.withdraw()
        self.root.after(500, self._show_selector)  # 自分の窓が消えるのを待つ

    def _show_selector(self):
        try:
            with mss.MSS() as sct:
                mon = sct.monitors[1]
                img = to_image(sct.grab(mon)).resize((mon["width"], mon["height"]))
        except Exception as e:
            self.root.deiconify()
            messagebox.showerror("エラー", f"画面を撮影できませんでした。\n{e}")
            return

        win = tk.Toplevel(self.root)
        win.attributes("-fullscreen", True)
        win.attributes("-topmost", True)
        canvas = tk.Canvas(win, cursor="crosshair", highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        photo = ImageTk.PhotoImage(img, master=win)
        canvas.photo = photo  # GC されないよう保持
        canvas.create_image(0, 0, image=photo, anchor="nw")
        canvas.create_rectangle(0, 0, 560, 34, fill="black")
        canvas.create_text(12, 17, anchor="w", fill="white",
                           text="本文の範囲をドラッグしてください(Esc で取消)")
        rect = canvas.create_rectangle(0, 0, 0, 0, outline="red", width=2)
        origin = [0, 0]

        def finish():
            win.destroy()
            self.root.deiconify()
            self.root.lift()

        def down(e):
            origin[:] = [e.x, e.y]

        def up(e):
            x0, x1 = sorted((max(0, min(v, mon["width"])) for v in (origin[0], e.x)))
            y0, y1 = sorted((max(0, min(v, mon["height"])) for v in (origin[1], e.y)))
            if x1 - x0 < 50 or y1 - y0 < 50:
                return  # 誤クリック。選び直せるよう画面は閉じない
            self.region = {"left": mon["left"] + x0, "top": mon["top"] + y0,
                           "width": x1 - x0, "height": y1 - y0}
            self.region_text.set(f"{x1 - x0} × {y1 - y0}")
            self.status.set("「撮影開始」を押してください")
            finish()

        canvas.bind("<Button-1>", down)
        canvas.bind("<B1-Motion>", lambda e: canvas.coords(rect, *origin, e.x, e.y))
        canvas.bind("<ButtonRelease-1>", up)
        win.bind("<Escape>", lambda e: finish())
        win.focus_force()

    def choose_dir(self):
        d = filedialog.askdirectory(initialdir=self.out.get())
        if d:
            self.out.set(d)

    # --- 撮影 -----------------------------------------------------------
    def start(self):
        if not self.region:
            messagebox.showwarning("確認", "先に撮影範囲を指定してください。")
            return
        try:
            pages = int(self.max_pages.get())
            if pages < 1:
                raise ValueError
        except ValueError:
            messagebox.showwarning("確認", "最大ページ数は 1 以上の整数にしてください。")
            return
        self.stop.clear()
        self.running = True
        self.start_btn["state"] = "disabled"
        self.stop_btn["state"] = "normal"
        out_dir = Path(self.out.get()).expanduser() / datetime.now().strftime("%Y%m%d_%H%M%S")
        self._countdown(COUNTDOWN, out_dir, Settings(KEYS[self.key.get()], pages), self.pdf.get())

    def _countdown(self, n, out_dir, settings, pdf):
        if self.stop.is_set():
            self._finish("停止しました")
        elif n > 0:
            self.status.set(f"{n} 秒後に開始します。Kindle のウィンドウをクリックして前面にしてください")
            if n == 1:
                self.root.iconify()  # 撮影範囲に写り込まないようにする
            self.root.after(1000, self._countdown, n - 1, out_dir, settings, pdf)
        else:
            threading.Thread(target=self._work, args=(dict(self.region), out_dir, settings, pdf),
                             daemon=True).start()
            self._poll()

    def _work(self, region, out_dir, settings, pdf):
        # tkinter は別スレッドから触れないので、結果はすべて queue で渡す
        try:
            with mss.MSS() as sct:
                files, reason = run(
                    grab=lambda: to_image(sct.grab(region)),
                    press=pyautogui.press,
                    out_dir=out_dir,
                    settings=settings,
                    should_stop=lambda: self.stop.is_set() or mouse_in_corner(),
                    on_page=lambda n: self.events.put(("status", f"{n} ページ撮影済み")),
                )
            if pdf:
                self.events.put(("status", "PDF を作成しています…"))
                make_pdf(files, out_dir / "book.pdf")
            self.events.put(("done", f"{REASONS[reason]}({len(files)} ページ)\n{out_dir}"))
        except pyautogui.FailSafeException:
            self.events.put(("done", f"停止しました\n{out_dir}"))
        except CaptureError as e:
            self.events.put(("error", str(e)))
        except Exception as e:
            self.events.put(("error", f"{type(e).__name__}: {e}"))

    def _poll(self):
        while not self.events.empty():
            kind, text = self.events.get()
            if kind == "status":
                self.status.set(text)
            else:
                self._finish(text)
                if kind == "error":
                    messagebox.showerror("エラー", text)
                return
        self.root.after(100, self._poll)

    def _finish(self, text):
        self.running = False
        self.status.set(text)
        self.start_btn["state"] = "normal"
        self.stop_btn["state"] = "disabled"
        self.root.deiconify()
        self.root.lift()

    def close(self):
        if self.running and not messagebox.askokcancel("確認", "撮影中です。終了しますか?"):
            return
        self.stop.set()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
