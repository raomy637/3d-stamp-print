"""字宽模型与墨迹度量（单行、多行共用）。

从 ``stampgen.metrics`` 原样搬出，行为未改。核心结论（已在 OpenSCAD 2021.01
上实测校准）：

1. ``text(size=...)`` 的 ``size`` 并不是毫米 —— OpenSCAD 内部按 96dpi/72pt
   放大 4/3 倍，实际 em 尺寸 = ``size * 4/3`` 毫米。
2. 文字墨迹宽度对 ``size`` 与 ``spacing`` 都是线性的：

       W_em(spacing) = k * spacing + c
       W_mm = W_em * size * K + 2 * weight_offset

   其中 ``k`` 是「末字符之前的 advance 之和」，``c`` 是
   「末字符 xMax − 首字符 xMin」，两者都由字体度量精确给出。
   实测偏差 < 0.5%（旧版只累加 advance 的近似式偏差约 1%）。
3. ``offset(delta=d)`` 几何加粗会让墨迹两侧各外扩 d，宽度与字高各增加 2d。
"""

from __future__ import annotations

from ..fonts import FaceMetrics

OPENSCAD_SIZE_SCALE = 4.0 / 3.0
"""OpenSCAD 2021.01 的 size→毫米基础换算系数（96dpi / 72pt）。"""

# 以下两个系数由实测标定（Daziji / Special Elite 三种字体一致，说明是
# OpenSCAD 的固定行为而非字体差异）：
#   * 字符推进（advance）实际放大 4/3 × 1.01725
#   * 字形墨迹（bbox）实际放大 4/3 × 1.04159
# 两者不一致，是因为 OpenSCAD 传给 FreeType 的字号与 upem 之间存在固定偏差。
ADVANCE_SCALE = OPENSCAD_SIZE_SCALE * 1.01725
INK_SCALE = OPENSCAD_SIZE_SCALE * 1.04159

UPPERCASE_SAMPLE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
"""没有具体名字时，用大写字母集合估字体的墨迹高度。"""


def ink_linear(metrics: FaceMetrics, text: str) -> tuple[float, float]:
    """返回 (k, c)，使墨迹宽度（em）= k * spacing + c。"""
    if not text or not metrics.upem:
        return 0.0, 0.0
    first, last = text[0], text[-1]
    advance_before_last = sum(metrics.advances.get(ord(ch), 0) for ch in text[:-1]) / metrics.upem
    box_last = metrics.bboxes.get(ord(last))
    box_first = metrics.bboxes.get(ord(first))
    if box_last is None or box_first is None:
        total, last_adv = metrics.advance_em(text)
        return total - last_adv, last_adv
    return advance_before_last, (box_last[1] - box_first[0]) / metrics.upem


def predict_width(
    metrics: FaceMetrics,
    text: str,
    size_mm: float,
    spacing: float,
    weight_offset_mm: float = 0.0,
) -> float:
    """预测文字墨迹宽度（毫米）。

    未发生字距调整（kerning）时误差 < 0.3%；字体带 GPOS 字距时可能偏大 1~2%，
    批次生成时用 :func:`stampgen.openscad.probe_text_width` 实测修正。
    """
    k, c = ink_linear(metrics, text)
    if k <= 0 and c <= 0:
        return 0.0
    return (
        (k * spacing * ADVANCE_SCALE + c * INK_SCALE) * size_mm
        + 2.0 * max(0.0, weight_offset_mm)
    )


def _v_boxes(metrics: FaceMetrics, text: str) -> list[tuple[int, int]]:
    if not text or not metrics.upem:
        return []
    return [metrics.v_bboxes[ord(ch)] for ch in text if ord(ch) in metrics.v_bboxes]


def ink_ratio(metrics: FaceMetrics, text: str = "") -> float:
    """文字墨迹高度相对 em 的比例 —— 判断「字装不装得下」的唯一正确度量。

    文字是垂直居中的，占的是墨迹包围盒（含圆形字母的 overshoot、
    含 g/y/p 的下沉部分），所以直接量这个高度。
    传空字符串时用大写字母集合估字体的一般情况。

    **一个字都没有的文字（如中文名）不能拿大写字母集合顶替** ——
    那会算出 6.85mm 这种虚高值，触发「底座不够宽」的假警报，而这类名字
    本来就会被判为缺字跳过。这里直接退回 cap_ratio，不让它参与判断。
    """
    boxes = _v_boxes(metrics, text)
    if text and not boxes:
        return metrics.cap_ratio()
    boxes = boxes or _v_boxes(metrics, UPPERCASE_SAMPLE)
    if boxes and metrics.upem:
        y_min = min(b[0] for b in boxes)
        y_max = max(b[1] for b in boxes)
        return (y_max - y_min) / metrics.upem
    return metrics.cap_ratio()


def ink_height_mm(metrics: FaceMetrics, text: str, size_mm: float) -> float:
    """文字在给定字号下的墨迹高度（毫米）。"""
    return ink_ratio(metrics, text) * size_mm * INK_SCALE


def has_descender(metrics: FaceMetrics, text: str) -> bool:
    """文字里有没有沉到基线以下的字母（g / y / p / q / j）。"""
    return any(b[0] < 0 for b in _v_boxes(metrics, text))


def text_offset_y(metrics: FaceMetrics, text: str, size_mm: float) -> float:
    """把整串文字的墨迹垂直中心移到 y=0 所需的平移量（毫米）。

    OpenSCAD 的 ``valign="center"`` 是按字体 ascent/descent 居中的，
    对整体上移过的自定义字体（如 Daziji 系列）会明显偏上；
    因此模板改用 ``valign="baseline"``，再由本函数按实际墨迹包围盒精确居中。
    """
    if not metrics.upem or not text:
        return 0.0
    return -metrics.ink_y_center(text) / metrics.upem * size_mm * INK_SCALE


def letter_positions(
    metrics: FaceMetrics,
    text: str,
    size_mm: float,
    spacing: float = 1.0,
    weight_offset_mm: float = 0.0,
) -> list[float]:
    """逐字等距排布时，每个字符的 advance 原点相对文字中心的 X 偏移（毫米）。

    等宽字体只保证「占位相同」，不保证「墨迹间隙相同」——
    M 墨迹 5.07mm 几乎占满格子、A 只有 4.59mm 还偏左，
    结果 A→M 间隙 1.10mm、M→A 是 -0.17mm（重叠）。

    这里改用视觉等距：**总宽完全不变**（等于 :func:`predict_width`，
    所以底座长度、限宽判断都不用改），只是把间隙重新平均分配：

        gap = (总宽 - Σ墨迹宽) / (字符数 - 1)

    返回的位置是 OpenSCAD ``text(halign="left")`` 需要的 advance 原点，
    直接 ``translate([x, 0])`` 即可。
    """
    text = (text or "").strip()
    if not text:
        return []
    weight = max(0.0, weight_offset_mm)
    scale = size_mm * INK_SCALE

    x_mins: list[float] = []
    widths: list[float] = []
    for ch in text:
        box = metrics.bboxes.get(ord(ch))
        x_min = box[0] / metrics.upem * scale if box else 0.0
        x_max = box[1] / metrics.upem * scale if box else 0.0
        x_mins.append(x_min)
        widths.append(max(0.0, x_max - x_min))

    total = predict_width(metrics, text, size_mm, spacing, weight)
    if total <= 0:
        return []

    if len(text) == 1:
        # 单字符没有间隙，只要墨迹居中
        return [-(widths[0] + 2.0 * weight) / 2.0 - x_mins[0] + weight]

    cell = [w + 2.0 * weight for w in widths]
    gap = (total - sum(cell)) / (len(text) - 1)
    positions: list[float] = []
    cursor = -total / 2.0
    for i in range(len(text)):
        # cursor 是「含加粗的墨迹左边界」，换算成 advance 原点
        positions.append(cursor - x_mins[i] + weight)
        cursor += cell[i] + gap
    return positions


def _ink_box(metrics: FaceMetrics, text: str, size_mm: float, weight_mm: float) -> tuple[float, float]:
    """该行墨迹在**基线坐标系**里的 (下沿, 上沿)，单位毫米（含加粗外扩）。"""
    if not text:
        # 件内空行（多行印章里 || 产生的）：不占墨高，只吃一个行距净空
        return 0.0, 0.0
    boxes = [metrics.v_bboxes[ord(ch)] for ch in text if ord(ch) in metrics.v_bboxes]
    if not boxes or not metrics.upem:
        return 0.0, ink_height_mm(metrics, text, size_mm) + 2 * weight_mm
    scale = size_mm * INK_SCALE
    lo = min(b[0] for b in boxes) / metrics.upem * scale - weight_mm
    hi = max(b[1] for b in boxes) / metrics.upem * scale + weight_mm
    return lo, hi


def _join(items: list[str]) -> str:
    """词之间用空格，字符之间不加空格 —— 判据是「是否所有项都是单字符」。"""
    if not items:
        return ""
    return "".join(items) if all(len(item) == 1 for item in items) else " ".join(items)
