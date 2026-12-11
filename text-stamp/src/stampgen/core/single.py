"""单行求解：限宽模式（``fit``）与各类反解工具。

从 ``stampgen.metrics`` 原样搬出，逻辑一行未改。

求解策略（v2.2.0 起只有一种模式）：**限宽**。

    size = 用户给定字号（先受「字高 ≤ 底座宽」硬约束压低）
    width = predict(text, size, spacing)
    若 width > 上限：先压间距到 min_spacing，仍超则按比例缩字号，
    缩到 hard_min_size_mm 还超就判 too_long。

短名字不补齐到上限 —— 3 个字母的印章就该比 8 个字母的短。
"""

from __future__ import annotations

import math

from ..config import StampSpec
from ..fonts import FaceMetrics, FontFace
from .ink import (
    ADVANCE_SCALE,
    INK_SCALE,
    has_descender,
    ink_height_mm,
    ink_linear,
    ink_ratio,
    letter_positions,
    predict_width,
)
from .result import FitResult, _blank, _worse

#: 轮廓节点密集的字体（做旧、点阵风格）：粗精度即可，视觉无差别。
CURVE_DENSE = (12.0, 2.0)
#: 轮廓干净、靠贝塞尔曲线描述字形：必须细精度，否则 O/R 会明显多边形化。
CURVE_CLEAN = (4.0, 0.3)

GEOMETRY_TOLERANCE_MM = 0.3
"""墨迹高度超出底座宽度的容许量。

圆形字母（O / S / D）按字体设计会比 H 略微高出一点点（overshoot），
实测本项目七款字体在 6mm 字号下墨迹高 6.01~6.23mm，即最多溢出 0.23mm。
这是字形设计，不是参数错误，0.15mm 的悬挑打印毫无问题。

留 0.3mm 而不是 0.2mm，是为了让「KHLOE 被压、DAISY 不被压」这种
差 0.03mm 就一个缩字一个不缩的割裂不出现在同一批里。
超过 0.3mm 才是真的装不下 —— 例如带 g/y/p 的下沉字母，6mm 字号溢出 2mm。
"""


def resolve_curve(face: FontFace, spec: StampSpec) -> tuple[float, float]:
    """决定 ``$fa`` / ``$fs``。

    实测（OpenSCAD 2021.01，字号 5.2mm、5 个字母、含底座布尔运算）：

    * 做旧字体 ``$fa=12/$fs=2.0`` 与 ``$fa=4/$fs=0.8`` 渲染结果视觉一致，
      但耗时从 48s 降到 7.5s、体积从 1.9MB 降到 0.37MB。
    * 常规字体（Arial）在 ``$fs=1.6`` 时 O/R 已明显多边形化，必须 ≤0.4。
    """
    if spec.curve_fa > 0 and spec.curve_fs > 0:
        return spec.curve_fa, spec.curve_fs
    return CURVE_DENSE if face.is_dense_outline else CURVE_CLEAN


def size_cap_from_base(metrics: FaceMetrics, spec: StampSpec, text: str = "") -> float:
    """由底座宽度反推字号硬上限。

    墨迹高（含加粗外扩 2 × weight）不得超过底座宽度，否则字母会悬在底座外。
    这是**唯一**一条压字号的几何约束 —— 不再额外留 edge 余量，否则
    「6mm 字号配 6mm 底座」这种一直能打的组合会被莫名其妙压小。

    ``text`` 为空时按该字体的大写字母集合估算。
    """
    ratio = ink_ratio(metrics, text)
    if ratio <= 0:
        return float("inf")
    usable = spec.base_width_mm - 2.0 * max(0.0, spec.weight_offset_mm)
    if usable <= 0:
        return 0.0
    return usable / (ratio * INK_SCALE)


def solve_size_for_width(
    metrics: FaceMetrics,
    text: str,
    target_width_mm: float,
    spacing: float,
    weight_offset_mm: float = 0.0,
) -> float:
    """在给定间距下，反解正好占满目标宽度所需的字号。"""
    k, c = ink_linear(metrics, text)
    denom = k * spacing * ADVANCE_SCALE + c * INK_SCALE
    if denom <= 0:
        return 0.0
    usable = target_width_mm - 2.0 * max(0.0, weight_offset_mm)
    if usable <= 0:
        return 0.0
    return usable / denom


def solve_spacing_for_width(
    metrics: FaceMetrics,
    text: str,
    target_width_mm: float,
    size_mm: float,
    weight_offset_mm: float = 0.0,
) -> float | None:
    """在给定字号下，反解正好占满目标宽度所需的间距；单字符无法求解返回 None。"""
    k, c = ink_linear(metrics, text)
    if size_mm <= 0 or k <= 0:
        return None
    usable = target_width_mm - 2.0 * max(0.0, weight_offset_mm)
    if usable <= 0:
        return None
    return (usable / size_mm - c * INK_SCALE) / (k * ADVANCE_SCALE)


def size_from_probe(probe_width_mm: float, probe_size_mm: float, target_mm: float) -> float:
    """由一次实测探针反推占满目标宽度所需的字号。

    宽度与字号严格成正比（已实测），因此单次探针即可得到精确字号，
    并且自动吸收字体 GPOS 字距调整带来的误差。
    """
    if probe_width_mm <= 0 or probe_size_mm <= 0:
        return 0.0
    return probe_size_mm * target_mm / probe_width_mm


def probe_scale(
    metrics: FaceMetrics, text: str, spacing: float, probe_width_mm: float, probe_size_mm: float
) -> float:
    """实测宽度 / 解析预测宽度。

    探针在 ``probe_size_mm`` 下渲染（无加粗），比值可以直接当作
    「解析模型相对实测的系统性偏差」，后续用 ``width_scale`` 传回 :func:`fit`，
    让压缩判断也建立在实测口径上。
    """
    predicted = predict_width(metrics, text, probe_size_mm, spacing, 0.0)
    if predicted <= 0 or probe_width_mm <= 0:
        return 1.0
    return probe_width_mm / predicted


def fit(
    metrics: FaceMetrics,
    text: str,
    spec: StampSpec,
    width_scale: float = 1.0,
) -> FitResult:
    """限宽求解：字号尽量保持不变，超宽时先压间距、再缩字号。

    ``width_scale`` 是实测探针给出的修正系数（实测宽 / 预测宽）。实现上
    只是把「允许宽度」除以它，就等价于把所有预测宽度乘以它，逻辑无需改动。
    """
    text = (text or "").strip()
    limit = spec.max_text_width()
    weight = max(0.0, spec.weight_offset_mm)
    spacing0 = spec.letter_spacing

    base_width = spec.base_width_mm

    if not text:
        return _blank(spacing0, limit, base_width, "empty", "名字为空")

    missing = metrics.missing_chars(text)
    if missing:
        return _blank(
            spacing0, limit, base_width, "missing_glyph", f"当前字体缺少字符：{''.join(missing)}"
        )

    if limit <= 0:
        return _blank(
            spacing0,
            limit,
            base_width,
            "invalid",
            f"左右留白 2 × {spec.margin_mm:g}mm 已占满上限 {spec.max_width_mm:g}mm，请加大上限",
        )

    k, c = ink_linear(metrics, text)
    if k <= 0 and c <= 0:
        return _blank(spacing0, limit, base_width, "invalid", "字体度量为空")

    scale = width_scale if width_scale > 0 else 1.0
    # 预测宽 × scale ≤ limit  ⇔  预测宽 ≤ limit / scale
    eff_limit = limit / scale

    def width_at(size: float, spacing: float) -> float:
        return predict_width(metrics, text, size, spacing, weight)

    notes: list[str] = []
    status = "ok"
    size = spec.font_size_mm
    spacing = spacing0

    # ---- 第一步：墨迹高度不得超过底座宽 ----
    ink = ink_height_mm(metrics, text, size)
    total = ink + 2.0 * weight
    if total > spec.base_width_mm + GEOMETRY_TOLERANCE_MM:
        shape = f"墨迹高 {ink:.2f}mm" + (
            f" 加加粗 {2.0 * weight:.2f}mm 共 {total:.2f}mm" if weight > 0 else ""
        )
        if has_descender(metrics, text):
            shape += "（含下沉字母 g/y/p）"
        if spec.widen_base_per_name:
            # 字号是视觉主体：宁可让这一枚印章胖一点，也不把它压小。
            # 向上取整到 0.1mm，再留 0.05mm 避免墨迹正好贴边；
            # base_pad_mm 是用户要求的单边留白（0 = 老口径，贴着墨迹）。
            pad = max(0.0, spec.base_pad_mm)
            base_width = math.ceil((total + 2.0 * pad + 0.05) * 10) / 10
            status = _worse(status, "wider_base")
            notes.append(
                f"{shape}，超过默认底座宽度 {spec.base_width_mm:.2f}mm，"
                f"已把这一枚的底座加宽到 {base_width:.1f}mm（字号保持 {size:.2f}mm）"
            )
        else:
            size = size_cap_from_base(metrics, spec, text)
            status = _worse(status, "size_capped")
            notes.append(
                f"字号 {spec.font_size_mm:.2f}mm 的{shape}超过底座宽度 "
                f"{spec.base_width_mm:.2f}mm，已压到 {size:.2f}mm；"
                f"想用原字号请把底座宽度加到 {total:.2f}mm"
            )

    # ---- 第二步：超宽则先压间距 ----
    raw = width_at(size, spacing)
    if raw > eff_limit + 1e-9:
        floor = min(spacing0, spec.min_spacing)
        solved = solve_spacing_for_width(metrics, text, eff_limit, size, weight)
        if solved is not None and solved >= floor:
            spacing = solved
            status = _worse(status, "spacing_compressed")
            notes.append(
                f"名字偏长，间距从 {spacing0:.2f} 压到 {spacing:.2f}，"
                f"以适配上限 {spec.max_width_mm:g}mm"
            )
        else:
            spacing = floor
            # ---- 第三步：间距压到底还超，才缩字号 ----
            if width_at(size, spacing) > eff_limit + 1e-9:
                solved_size = solve_size_for_width(metrics, text, eff_limit, spacing, weight)
                if solved_size >= spec.hard_min_size_mm:
                    size = solved_size
                    status = _worse(status, "size_shrunk")
                    notes.append(
                        f"间距已压到下限 {spacing:.2f}，字号再缩到 {size:.2f}mm "
                        f"才放进 {spec.max_width_mm:g}mm"
                    )
                else:
                    size = spec.hard_min_size_mm
                    status = "too_long"
                    need = width_at(size, spacing) * scale
                    suggest = spec.base_len_for(need)
                    notes.append(
                        f"名字过长：字号缩到下限 {spec.hard_min_size_mm:.2f}mm、"
                        f"间距压到 {spacing:.2f} 仍需 {need:.2f}mm，"
                        f"超过上限 {spec.max_width_mm:g}mm；"
                        f"建议把上限加到 {suggest:.1f}mm 或缩短名字"
                    )
            else:
                status = _worse(status, "spacing_compressed")
                notes.append(
                    f"名字偏长，间距从 {spacing0:.2f} 压到 {spacing:.2f}，"
                    f"以适配上限 {spec.max_width_mm:g}mm"
                )

    width = width_at(size, spacing) * scale
    base_len = spec.base_len_for(width)
    # 视觉等距：总宽不变，只重排间隙，保证打印出来字符间距一致
    letter_x = (
        letter_positions(metrics, text, size, spacing, weight)
        if spec.even_spacing
        else []
    )
    fill = width / limit if limit > 0 else 0.0

    return FitResult(
        size_mm=round(size, 3),
        spacing=round(spacing, 3),
        width_mm=round(width, 3),
        base_len_mm=round(base_len, 3),
        base_width_mm=round(base_width, 3),
        status=status,
        notes=notes,
        limit_mm=limit,
        fill_ratio=round(fill, 4),
        letter_x=[round(v, 4) for v in letter_x],
    )
