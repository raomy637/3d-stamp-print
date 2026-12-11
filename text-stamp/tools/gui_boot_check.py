#!/usr/bin/env python3
"""GUI 启动检查：**在进程内**构造主窗口，确认 Tk / 字体库 / 界面部件都能起来。

与 ``gui_smoke.py`` 的分工：

* ``gui_boot_check.py``（本文件）：源码态、进程内构造，秒级，开发时随手跑
* ``gui_smoke.py``：拉起打包好的 ``dist\\StampGen.exe``、校验真实窗口并截图留证

用法::

    .venv\\Scripts\\python.exe tools\\gui_boot_check.py

构造成功并通过尺寸校验后打印 ``GUI OK``；启动期异常写崩溃日志并以非零退出。
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

WIDTH_MIN, HEIGHT_MIN = 600, 400


def main() -> int:
    try:
        import tkinter as tk

        try:
            from tkinterdnd2 import TkinterDnD

            root = TkinterDnD.Tk()
        except Exception:
            root = tk.Tk()
        root.withdraw()

        from stampgen.gui.app import StampApp

        app = StampApp(root)
        root.update_idletasks()
        root.update()

        title = root.title()
        w, h = root.winfo_width(), root.winfo_height()
        if "印章" not in title:
            print(f"[失败] 窗口标题异常：{title!r}")
            root.destroy()
            return 1
        if w < WIDTH_MIN or h < HEIGHT_MIN:
            print(f"[失败] 窗口尺寸异常：{w}×{h}")
            root.destroy()
            return 1

        root.destroy()
        print("GUI OK")
        return 0
    except Exception as exc:  # noqa: BLE001 - 顶层兜底，写崩溃日志
        (ROOT / "stampgen_crash.log").write_text(
            "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
            encoding="utf-8",
        )
        print(f"[失败] 启动异常：{exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
