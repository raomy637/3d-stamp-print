"""core 层边界：不依赖界面。

这两条断言是多行 tab 重构的地基 —— 求解与渲染必须能在没有窗口的环境里跑
（打包成 exe、服务器批处理、单元测试都靠它）。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"


def test_core_has_no_tkinter():
    """在干净子进程里 import core，``tkinter`` 不应被牵进来。

    同进程里判断 ``"tkinter" not in sys.modules`` 不可靠：pytest 自己或别的
    测试可能已经 import 过 tkinter，这条断言就会变成假绿/假红。
    """
    code = (
        "import sys;"
        "import stampgen.core.ink, stampgen.core.result, stampgen.core.single,"
        "stampgen.core.block;"
        "sys.exit(1 if 'tkinter' in sys.modules else 0)"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(SRC),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr


def test_ink_api_kept():
    """旧名字仍然指向同一批函数对象（门面只做 re-export，不复制实现）。"""
    from stampgen import metrics
    from stampgen.core import ink

    assert metrics.ink_height_mm is ink.ink_height_mm
    assert metrics.text_offset_y is ink.text_offset_y
    assert metrics.predict_width is ink.predict_width
