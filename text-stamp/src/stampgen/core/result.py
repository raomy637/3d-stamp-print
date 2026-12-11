"""求解结果与状态口径（单行、多行共用）。

从 ``stampgen.metrics`` 原样搬出，行为未改。
"""

from __future__ import annotations

from dataclasses import dataclass, field

STATUS_LABELS = {
    "ok": "正常",
    "wrapped": "已换行",
    "spacing_compressed": "已压缩",
    "wider_base": "加宽",
    "size_capped": "限字高",
    "size_shrunk": "已缩字",
    "too_long": "超长",
    "empty": "空",
    "missing_glyph": "缺字",
    "invalid": "无效",
}
"""状态短标签。

结果表的状态列固定只有 4 个汉字宽，长句子一律走悬停提示，
所以这里只放短标签，完整原因在 :attr:`FitResult.detail`。
"""

_SEVERITY = {
    "ok": 0,
    "wrapped": 1,
    "spacing_compressed": 1,
    "wider_base": 2,
    "size_capped": 2,
    "size_shrunk": 3,
    "too_long": 4,
    "empty": 8,
    "missing_glyph": 8,
    "invalid": 8,
}

_ATTENTION = {"wrapped", "spacing_compressed", "wider_base", "size_capped", "size_shrunk"}
_BLOCKING = {"too_long", "empty", "missing_glyph", "invalid"}


def _worse(a: str, b: str) -> str:
    """取更严重的状态，用于一件事接一件事发生时的状态合并。"""
    return a if _SEVERITY.get(a, 0) >= _SEVERITY.get(b, 0) else b


@dataclass
class FitResult:
    """一个名字的求解结果。"""

    size_mm: float
    spacing: float
    width_mm: float
    """文字墨迹宽度（毫米）。"""

    base_len_mm: float
    """底座长度 = 文字宽 + 2 × 留白 + 2 × 加粗。"""

    base_width_mm: float = 0.0
    """该名字实际使用的底座宽度（Y 向）。

    通常等于 ``spec.base_width_mm``；名字里的墨迹太高（g/y/p 下沉）
    且开启了逐名加宽时，会单独变宽。
    """

    status: str = "ok"
    notes: list[str] = field(default_factory=list)
    limit_mm: float = 0.0
    """底座长度上限（``spec.max_width_mm``），方便界面直接取用。"""

    fill_ratio: float = 0.0
    """文字宽占上限的比例。短名字会明显小于 1，这是正常的。"""

    letter_x: list[float] = field(default_factory=list)
    """逐字等距排布时每个字符的位置（advance 原点，相对文字中心）。

    空表示按字体原本的字距排布（``text(spacing=...)``）。
    """

    lines: list[str] = field(default_factory=list)
    """实际排出的每一行文字（单行时就是 [名字]）。

    空表示没走过排版（异常结果），渲染端要回退到单行。
    """

    line_y: list[float] = field(default_factory=list)
    """每行基线在 Y 上的位置（毫米，已含整体居中平移）。与 :attr:`lines` 等长。"""

    line_widths: list[float] = field(default_factory=list)
    """每行的墨迹宽度（毫米）。底座长度取其中最大值。"""

    line_letter_x: list[list[float]] = field(default_factory=list)
    """逐行视觉等距的字符位置；每行一个列表，未开启时全为空列表。"""

    @property
    def line_count(self) -> int:
        return len(self.lines) if self.lines else 1

    @property
    def ok(self) -> bool:
        return self.status not in _BLOCKING

    @property
    def label(self) -> str:
        """状态短标签（≤4 个汉字）。"""
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def detail(self) -> str:
        """完整原因，用于日志与悬停提示。"""
        return "；".join(self.notes) or self.label

    @property
    def needs_attention(self) -> bool:
        """被压缩过，需要提醒用户。"""
        return self.status in _ATTENTION

    @property
    def is_blocking(self) -> bool:
        return self.status in _BLOCKING


def _blank(
    spacing: float, limit: float, base_width: float, status: str, message: str
) -> FitResult:
    """无解时的占位结果（空名字 / 缺字 / 参数无效）。"""
    return FitResult(
        size_mm=0.0,
        spacing=spacing,
        width_mm=0.0,
        base_len_mm=0.0,
        base_width_mm=base_width,
        status=status,
        notes=[message],
        limit_mm=limit,
    )
