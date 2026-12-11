"""字宽模型与限宽求解 —— **兼容门面**（stampgen 3.0 起实现搬到 ``core/``）。

对外 API 一个都没变：``fit`` / ``fit_block`` / ``predict_width`` / ``FitResult`` /
``STATUS_LABELS`` / ``INK_SCALE`` 等仍然从这里取，``tools/``、``tests/``、``gui/``
的旧调用点无需改动。

求解策略（v2.2.0 起只有一种模式）：**限宽**。

    size = 用户给定字号（先受「字高 ≤ 底座宽」硬约束压低）
    width = predict(text, size, spacing)
    若 width > 上限：先压间距到 min_spacing，仍超则按比例缩字号，
    缩到 hard_min_size_mm 还超就判 too_long。

短名字不补齐到上限 —— 3 个字母的印章就该比 8 个字母的短。

实现位置（按依赖方向拆，互不反向依赖）：

    core.result.py   FitResult + 状态口径（单行/多行共用）
    core.ink.py      墨迹度量（字宽模型、墨迹高、垂直居中、逐字等距）
    core.single.py   单行求解 fit() 与各类反解工具
    core.block.py    多行求解 wrap_lines / layout_lines / fit_block
"""

from __future__ import annotations

from .config import StampSpec  # noqa: F401  兼容旧调用点
from .fonts import FaceMetrics, FontFace  # noqa: F401

from .core.block import *  # noqa: F401,F403
from .core.block import _balanced_split  # noqa: F401
from .core.ink import *  # noqa: F401,F403
from .core.ink import _ink_box, _join, _v_boxes  # noqa: F401
from .core.result import *  # noqa: F401,F403
from .core.result import _blank, _worse  # noqa: F401
from .core.single import *  # noqa: F401,F403
