"""Screenshot the freshly deployed StampGen.exe in the interactive session.

ASCII-only source on purpose: the print PC's PowerShell/console code pages mangle
non-ASCII comments and string literals when a script is piped over SSH.

Usage (run inside the logged-in desktop session, e.g. through a planned task):
    python tools\\gui_shot_multi.py --exe D:\\HA1\\PJ1\\dist\\v3.0.0\\StampGen.exe ^
        --appdata D:\\HA1\\pj1_test\\appdata --shot D:\\HA1\\pj1_test\\gui_multi_cards.png ^
        --cards D:\\HA1\\pj1_test\\in\\g5.txt --click 300,300
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
PW_RENDERFULLCONTENT = 2
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
VK_CONTROL = 0x11
VK_V = 0x56
KEYEVENTF_KEYUP = 0x0002
SW_RESTORE = 9

user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM), wt.LPARAM]
user32.GetWindowTextW.argtypes = [wt.HWND, ctypes.c_wchar_p, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]


def windows_with_title(needle: str) -> dict[int, str]:
    found: dict[int, str] = {}

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buf, 512)
        if needle in buf.value:
            found[int(hwnd)] = buf.value
        return True

    user32.EnumWindows(cb, 0)
    return found


def capture(hwnd: int, path: Path) -> tuple[int, int]:
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    hdc = user32.GetWindowDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mem, bmp)
    user32.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
            ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
            ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
            ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
        ]

    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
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


def set_clipboard(text: str) -> None:
    data = text.encode("utf-16-le") + b"\x00\x00"
    last = None
    for _ in range(10):
        if user32.OpenClipboard(None):
            last = None
            break
        last = ctypes.get_last_error()
        time.sleep(0.2)
    if last is not None:
        raise OSError(f"OpenClipboard failed err={last}")
    try:
        user32.EmptyClipboard()
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        p = kernel32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        kernel32.GlobalUnlock(h)
        for _ in range(10):
            if user32.SetClipboardData(CF_UNICODETEXT, h):
                return
            time.sleep(0.2)
        raise OSError("SetClipboardData failed")
    finally:
        user32.CloseClipboard()


INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002
VK_RETURN = 0x0D


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
        ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(wt.ULONG)),
    ]


class INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", INPUTUNION)]


def _key(scan: int = 0, vk: int = 0, flags: int = 0) -> None:
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=None)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def type_text(text: str) -> None:
    """Type text into the focused widget with unicode SendInput (no clipboard)."""
    for ch in text:
        if ch == "\n":
            _key(vk=VK_RETURN)
            _key(vk=VK_RETURN, flags=KEYEVENTF_KEYUP)
        else:
            _key(scan=ord(ch), flags=KEYEVENTF_UNICODE)
            _key(scan=ord(ch), flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)
        time.sleep(0.012)


WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_CHAR = 0x0102
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
MK_LBUTTON = 0x0001


def post_click(hwnd: int, sx: int, sy: int) -> None:
    """Post a click straight at the window (works even when the desktop is locked
    or the window cannot take the foreground)."""
    point = wt.POINT(sx, sy)
    user32.ScreenToClient(hwnd, ctypes.byref(point))
    lp = ((point.y & 0xFFFF) << 16) | (point.x & 0xFFFF)
    user32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lp)
    time.sleep(0.1)
    user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lp)
    time.sleep(0.05)
    user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lp)


def post_type(hwnd: int, text: str) -> None:
    for ch in text:
        if ch == "\n":
            user32.PostMessageW(hwnd, WM_KEYDOWN, VK_RETURN, 0x001C0001)
            user32.PostMessageW(hwnd, WM_KEYUP, VK_RETURN, 0xC01C0001)
        else:
            user32.PostMessageW(hwnd, WM_CHAR, ord(ch), 0x00000001)
        time.sleep(0.012)


def force_foreground(hwnd: int) -> None:
    """Beat the foreground lock of the scheduled-task console window."""
    fg = user32.GetForegroundWindow()
    tid_fg = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    tid_self = kernel32.GetCurrentThreadId()
    if tid_fg:
        user32.AttachThreadInput(tid_self, tid_fg, True)
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    user32.SetActiveWindow(hwnd)
    if tid_fg:
        user32.AttachThreadInput(tid_self, tid_fg, False)
    time.sleep(0.3)


def click(x: int, y: int) -> None:
    user32.SetCursorPos(x, y)
    time.sleep(0.15)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.05)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def send_ctrl_v() -> None:
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(VK_V, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--appdata", default="")
    ap.add_argument("--shot", required=True)
    ap.add_argument("--title", default="\u5370\u7ae0")
    ap.add_argument("--cards", default="", help="txt file pasted into the batch box")
    ap.add_argument("--click", default="", help="x,y in screen coords to focus the paste box")
    ap.add_argument("--tab", default="", help="x,y of the multi tab header to click first")
    ap.add_argument("--tab-rel", default="", help="x,y relative to window origin for the tab")
    ap.add_argument("--click-rel", default="", help="x,y relative to window origin for the box")
    ap.add_argument("--wait", type=float, default=45.0)
    ap.add_argument("--settle", type=float, default=2.0)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args(argv)

    env = dict(os.environ)
    if args.appdata:
        env["APPDATA"] = args.appdata
    exe = Path(args.exe)
    if not exe.is_file():
        print(f"[FAIL] exe missing: {exe}")
        return 1
    print(f"[..] launching {exe}")
    proc = subprocess.Popen([str(exe)], cwd=str(exe.parent), env=env)

    deadline = time.time() + args.wait
    hwnd = 0
    while time.time() < deadline:
        if proc.poll() is not None:
            print(f"[FAIL] process exited early rc={proc.returncode}")
            return 1
        found = windows_with_title(args.title)
        if found:
            hwnd = next(iter(found))
            break
        time.sleep(0.5)
    if not hwnd:
        print("[FAIL] window not found")
        return 1
    title = windows_with_title(args.title)[hwnd]
    print(f"[OK] window {title!r} hwnd={hwnd}")

    user32.ShowWindow(hwnd, SW_RESTORE)
    force_foreground(hwnd)
    time.sleep(args.settle)

    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    print(f"[..] rect {rect.left},{rect.top} -> {rect.right},{rect.bottom}")
    w, h = capture(hwnd, Path(args.shot))
    print(f"[OK] shot0 {args.shot} {w}x{h}")

    def pt(spec: str) -> tuple[int, int]:
        a, b = spec.split(",")
        return int(a), int(b)

    def screen(spec: str) -> tuple[int, int]:
        """Window-relative pixel -> absolute screen point (window frame included)."""
        x, y = pt(spec)
        return rect.left + x, rect.top + y

    if args.tab or args.tab_rel:
        tx, ty = screen(args.tab_rel) if args.tab_rel else pt(args.tab)
        force_foreground(hwnd)
        click(tx, ty)
        time.sleep(1.5)
        capture(hwnd, Path(str(args.shot).replace(".png", "_tab.png")))
        print(f"[OK] shot1 after tab click at {tx},{ty}")

    if args.cards:
        text = Path(args.cards).read_text(encoding="utf-8").rstrip("\n")
        cx, cy = screen(args.click_rel) if args.click_rel else pt(args.click)
        force_foreground(hwnd)
        post_click(hwnd, cx, cy)
        time.sleep(0.8)
        print(f"[OK] posted click into paste box at {cx},{cy}")
        capture(hwnd, Path(str(args.shot).replace(".png", "_focus.png")))
        post_type(hwnd, text)
        time.sleep(2.5)
        out = str(args.shot).replace(".png", "_cards.png")
        capture(hwnd, Path(out))
        print(f"[OK] shot2 typed -> {out}")

    if not args.keep:
        seh = subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                             capture_output=True)
        print(f"[..] taskkill rc={seh.returncode}")
    print("DONE_EXIT_0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
