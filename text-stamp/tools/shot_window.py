"""按窗口标题截图（本机验证界面布局用）。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys
from pathlib import Path

from PIL import ImageGrab

TITLE = "名字印章生成器"


def find_window(title: str) -> int:
    found: list[int] = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

    def cb(hwnd, _l):
        if not ctypes.windll.user32.IsWindowVisible(hwnd):
            return True
        n = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            ctypes.windll.user32.GetWindowTextW(hwnd, buf, n + 1)
            if title in buf.value:
                found.append(hwnd)
        return True

    ctypes.windll.user32.EnumWindows(EnumProc(cb), 0)
    return found[0] if found else 0


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "shot.png")
    hwnd = find_window(TITLE)
    if not hwnd:
        print("找不到窗口")
        return 1
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    rect = wt.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(
        hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)
    )  # 9 = DWMWA_EXTENDED_FRAME_BOUNDS，去掉阴影边
    box = (rect.left, rect.top, rect.right, rect.bottom)
    ImageGrab.grab(bbox=box, all_screens=True).save(out)
    print(f"已保存 {out} {box}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
