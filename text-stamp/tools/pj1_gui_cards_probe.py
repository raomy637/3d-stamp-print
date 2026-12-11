"""Render the multi tab of the deployed 3.0.0 source and screenshot it.

The packaged exe cannot be driven from an SSH session (the console desktop is
locked, so both injected and posted mouse/keyboard input are discarded), so this
probe constructs the very same GUI from the source tree that was just packaged
and synced, fills the batch box through the widget API, runs the real parse and
captures the window with PrintWindow.

ASCII-only source: the target's console code page mangles non-ASCII literals.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(r"D:\HA1\PJ1\src")
OUT = Path(r"D:\HA1\pj1_test\gui_multi_cards_source.png")
CARDS = Path(r"D:\HA1\pj1_test\in\g5.txt")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
PW_RENDERFULLCONTENT = 2


def find_window(needle: str) -> int:
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _l):
        if not user32.IsWindowVisible(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buf, 512)
        if needle in buf.value:
            found.append(int(hwnd))
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else 0


def capture(hwnd: int, path: Path) -> tuple[int, int]:
    from PIL import Image

    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    hdc = user32.GetWindowDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mem, bmp)
    user32.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT)

    class BIH(ctypes.Structure):
        _fields_ = [
            ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
            ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
            ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
            ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
        ]

    bi = BIH()
    bi.biSize = ctypes.sizeof(BIH)
    bi.biWidth, bi.biHeight = w, -h
    bi.biPlanes, bi.biBitCount, bi.biCompression = 1, 32, 0
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0)
    img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)
    return w, h


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", default=str(CARDS))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--widen", default="", help="index:area_w[,index:area_w...]")
    ap.add_argument("--case", default="", help="case key: keep / upper / capitalize / lower")
    args = ap.parse_args()

    sys.path.insert(0, str(SRC))
    import tkinter as tk

    try:
        from tkinterdnd2 import TkinterDnD

        root = TkinterDnD.Tk()
    except Exception:
        root = tk.Tk()

    from stampgen.gui.app import StampApp

    app = StampApp(root)
    root.update_idletasks()
    root.update()
    print(f"[OK] app up, title={root.title()!r} {root.winfo_width()}x{root.winfo_height()}")

    app.notebook.select(app.panel_multi)
    root.update_idletasks()
    root.update()
    time.sleep(0.8)

    text = Path(args.cards).read_text(encoding="utf-8")
    panel = app.panel_multi
    panel.txt_input.delete("1.0", "end")
    panel.txt_input.insert("1.0", text)
    panel.parse()
    root.update_idletasks()
    root.update()
    time.sleep(1.2)
    print(f"[OK] parsed {len(panel._cards)} cards")

    if args.case:
        # same path as the user: pick the combo value, then fire the handler the
        # <<ComboboxSelected>> binding calls (MultiPanel.apply_case + preview refresh)
        from stampgen.config import CASE_LABELS

        app.var_case.set(CASE_LABELS[args.case])
        app._on_case_changed()
        root.update_idletasks()
        root.update()
        time.sleep(1.2)
        print(f"[OK] case -> {args.case} ({CASE_LABELS[args.case]})")

    for pair in [p for p in args.widen.split(",") if p.strip()]:
        idx_s, w_s = pair.split(":")
        idx, w = int(idx_s), float(w_s)
        entry = panel._cards[idx - 1]
        # 走界面自己的入口：改卡片输入框的值再让面板重算，截图里显示的也是 55
        entry["var_w"].set(f"{w:g}")
        panel._on_card_param(entry)
        print(f"[OK] card {idx} area_w -> {w:g}")
    if args.widen.strip():
        root.update_idletasks()
        root.update()
        time.sleep(1.2)

    hwnd = find_window("\u5370\u7ae0")
    if not hwnd:
        print("[FAIL] window not found")
        return 1
    w, h = capture(hwnd, Path(args.out))
    print(f"[OK] captured {args.out} {w}x{h}")

    for i, entry in enumerate(panel._cards, start=1):
        fit = entry.get("fit")
        spec = entry["spec"]
        base = None if fit is None else fit.base_size_mm
        print(f"  card {i}: lines={spec.lines} raw={entry.get('raw_text')!r} "
              f"card_text={entry['text'].get('1.0', 'end-1c')!r} "
              f"area_w={spec.area_w_mm:g} "
              f"fit={None if fit is None else fit.status} "
              f"size={None if fit is None else round(fit.font_size_mm, 2)} "
              f"base={None if base is None else (round(base[0], 1), round(base[1], 1))}")
    root.destroy()
    print("DONE_EXIT_0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
