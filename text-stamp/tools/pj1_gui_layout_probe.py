"""Render the deployed 3.0.0 single tab (left list / right table) and screenshot it.

The packaged exe cannot be driven from an SSH session (the console desktop is
locked, so injected input is discarded), so this probe builds the very same GUI
from the source tree that was just packaged and synced, fills the names box
through the widget API, then captures the window with PrintWindow. It also
switches to the multi tab and back to prove the layout does not drift.

ASCII-only source: the target's console code page mangles non-ASCII literals.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import sys
import time
from pathlib import Path

SRC = Path(r"D:\HA1\PJ1\src")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
PW_RENDERFULLCONTENT = 2


def find_window(needle: str) -> int:
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _l):
        if user32.IsWindowVisible(hwnd):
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


def pump(root, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        root.update_idletasks()
        root.update()
        time.sleep(0.05)


def report(app, tag: str) -> None:
    tree = app.table.tree
    cols = sum(int(tree.column(c, "width")) for c in tree["columns"])
    avail = tree.winfo_width()
    xv = tree.xview()
    log = app.log_box
    print(
        f"[{tag}] win={app.root.winfo_width()}x{app.root.winfo_height()} "
        f"table_pane={app.table.winfo_width()} tree={avail} cols_sum={cols} "
        f"xview={tuple(round(v, 3) for v in xv)} "
        f"names_box={app.panel.editor.winfo_width()} "
        f"logbox={log.winfo_width()}x{log.winfo_height()} "
        f"rows={len(tree.get_children())}"
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--names", default=r"D:\HA1\layout_names.txt")
    ap.add_argument("--outdir", default=r"D:\HA1")
    args = ap.parse_args()

    text = Path(args.names).read_text(encoding="utf-8")
    outdir = Path(args.outdir)

    sys.path.insert(0, str(SRC))
    import tkinter as tk

    try:
        from tkinterdnd2 import TkinterDnD

        root = TkinterDnD.Tk()
    except Exception:
        root = tk.Tk()

    from stampgen.gui.app import StampApp

    app = StampApp(root)
    app.root = root
    pump(root, 1.0)
    print(f"[OK] app up, title={root.title()!r} {root.winfo_width()}x{root.winfo_height()}")

    panel = app.panel
    if str(app.notebook.select()) != str(panel):
        app.notebook.select(panel)
        pump(root, 0.6)

    names = panel.editor.txt_names
    names.delete("1.0", "end")
    names.insert("1.0", text)
    panel._on_names_changed()
    pump(root, 2.5)
    print(f"[OK] names filled, parsed {len(app.table.tree.get_children())} rows")

    hwnd = find_window("\u5370\u7ae0")
    if not hwnd:
        print("[FAIL] window not found")
        return 1
    w, h = capture(hwnd, outdir / "pj1_layout_single.png")
    print(f"[OK] captured pj1_layout_single.png {w}x{h}")
    report(app, "single")

    app.notebook.select(app.panel_multi)
    root.deiconify()
    root.lift()
    pump(root, 2.0)
    hwnd = find_window("\u5370\u7ae0")
    rect = wt.RECT(); user32.GetWindowRect(hwnd, ctypes.byref(rect))
    print(f"[dbg] multi hwnd={hwnd} rect={rect.right-rect.left}x{rect.bottom-rect.top} state={root.state()} mapped={root.winfo_ismapped()}")
    w, h = capture(hwnd, outdir / "pj1_layout_multi.png")
    print(f"[OK] captured pj1_layout_multi.png {w}x{h}")
    print(f"[multi] active_tab={app.notebook.tab(app.notebook.select(), 'text')}")

    app.notebook.select(app.panel)
    root.deiconify()
    root.lift()
    pump(root, 2.0)
    hwnd = find_window("\u5370\u7ae0")
    rect = wt.RECT(); user32.GetWindowRect(hwnd, ctypes.byref(rect))
    print(f"[dbg] back hwnd={hwnd} rect={rect.right-rect.left}x{rect.bottom-rect.top} state={root.state()} mapped={root.winfo_ismapped()}")
    w, h = capture(hwnd, outdir / "pj1_layout_back.png")
    print(f"[OK] captured pj1_layout_back.png {w}x{h}")
    report(app, "back")

    root.destroy()
    print("DONE_EXIT_0")
    return 0


if __name__ == "__main__":
    sys.exit(main())



