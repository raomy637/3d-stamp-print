"""多行求解：手动换行、自动换行、行距排版、整块求解。

从 ``stampgen.metrics`` 原样搬出，逻辑一行未改（``_join`` 的单字母吞空格
问题在单独一次 ``fix(core)`` 提交里修，不混在搬家提交中）。
"""

from __future__ import annotations

import math

from ..config import StampSpec
from ..fonts import FaceMetrics
from .ink import _ink_box, _join, letter_positions, predict_width
from .result import FitResult, _worse
from .single import fit

MANUAL_BREAKS = ("|", "\n")
"""手动换行符：名字里出现它们就按写死的行排，不受自动换行开关影响。"""


def split_manual(text: str) -> list[str]:
    """按 ``|`` / 换行符拆行，去空段。没有手动换行符时返回单元素列表。"""
    raw = text or ""
    parts: list[str] = []
    for ch in MANUAL_BREAKS[1:]:
        raw = raw.replace(ch, MANUAL_BREAKS[0])
    for part in raw.split(MANUAL_BREAKS[0]):
        piece = part.strip()
        if piece:
            parts.append(piece)
    return parts or [(text or "").strip()]


def _balanced_split(items: list[str], parts: int, width_of) -> list[str]:
    """把有序的 ``items`` 切成 ``parts`` 段，让最宽的一段尽量窄（保序、不重排）。

    动态规划：``cost[i][j]`` = 前 j 个元素切成 i 段时的最小「最宽段宽度」。
    名字最多 16 个字符，规模极小，直接 O(parts·n²) 即可。
    """
    n = len(items)
    parts = max(1, min(parts, n))
    if parts == 1:
        return [_join(items)]

    def span(i: int, j: int) -> float:
        # i、j 为 [i, j) 的切点；宽度按文字预测，比自己数长度准
        return width_of(_join(items[i:j]))

    inf = float("inf")
    prev = [inf] * (n + 1)
    prev[0] = 0.0
    cuts: list[list[int]] = [[0] * (n + 1) for _ in range(parts + 1)]
    for k in range(1, parts + 1):
        cur = [inf] * (n + 1)
        for j in range(k, n + 1):
            for i in range(k - 1, j):
                if prev[i] == inf:
                    continue
                value = max(prev[i], span(i, j))
                if value < cur[j]:
                    cur[j] = value
                    cuts[k][j] = i
        prev = cur

    result: list[str] = []
    j = n
    for k in range(parts, 0, -1):
        i = cuts[k][j]
        result.append(_join(items[i:j]))
        j = i
    return list(reversed(result))


def wrap_lines(
    metrics: FaceMetrics, text: str, spec: StampSpec, width_scale: float = 1.0
) -> list[str]:
    """放不下时决定切成几行、每行是什么。

    规则：**有空格先按词切**（``MARY JANE`` 就该断在空格），单单词才按字符切，
    两种都取「最宽行最窄」的均衡分法，且行数取能满足上限的最小值。
    放得下就原样返回一行 —— 绝不主动把短名字拆开。
    """
    text = (text or "").strip()
    if not text:
        return [text]
    limit = spec.max_text_width()
    weight = max(0.0, spec.weight_offset_mm)
    cap = spec.line_limit()
    scale = width_scale if width_scale > 0 else 1.0

    def width_of(chunk: str) -> float:
        return predict_width(metrics, chunk, spec.font_size_mm, spec.letter_spacing, weight) * scale

    if limit <= 0 or cap <= 1 or width_of(text) <= limit:
        return [text]

    words = text.split()
    if len(words) > 1:
        for k in range(2, min(len(words), cap) + 1):
            parts = _balanced_split(words, k, width_of)
            if max(width_of(p) for p in parts) <= limit:
                return parts
        return _balanced_split(words, min(len(words), cap), width_of)

    chars = list(text)
    for k in range(2, min(len(chars), cap) + 1):
        parts = _balanced_split(chars, k, width_of)
        if max(width_of(p) for p in parts) <= limit:
            return parts
    return _balanced_split(chars, min(len(chars), cap), width_of)


def layout_lines(
    metrics: FaceMetrics,
    lines: list[str],
    spec: StampSpec,
    size_mm: float,
    spacing: float,
) -> tuple[list[float], float]:
    """按「相邻两行墨迹净空 = 行距」排出每行基线位置，并返回墨迹总高。

    返回 ``(line_y, span)``：``line_y`` 已整体平移到墨迹居中，``span`` 是
    从最上一行顶到最下一行底的实测高度。
    """
    weight = max(0.0, spec.weight_offset_mm)
    gap = spec.effective_gap()
    boxes = [_ink_box(metrics, ln, size_mm, weight) for ln in lines]
    baselines = [0.0]
    for i in range(1, len(lines)):
        # 要求「上行墨迹底 与 下行墨迹顶 的净空 = gap」：
        #   (y0 + lo0) - (y1 + hi1) = gap,  y1 = y0 - step
        # → step = gap + hi1 - lo0
        # 用这一步长（而不是 hi0 + gap）才在两行字高不等时也精确等于 gap，
        # 差 0.1mm 级就会让「2.5mm 行距」实测成 2.63mm。
        step = gap + boxes[i][1] - boxes[i - 1][0]
        baselines.append(baselines[-1] - step)
    top = boxes[0][1] + baselines[0]
    bottom = boxes[-1][0] + baselines[-1]
    shift = -(top + bottom) / 2.0
    return [round(b + shift, 4) for b in baselines], top - bottom


def fit_block(
    metrics: FaceMetrics,
    text: str,
    spec: StampSpec,
    width_scale: float = 1.0,
) -> FitResult:
    """多行版本的名字求解：先定行切分，再按最宽那行定字号，最后按行数算底座。

    单行时结果与 :func:`fit` 完全一致（只是额外带上 ``lines`` / ``line_y``），
    这样旧批次的尺寸口径一个字都不变。
    """
    text = (text or "").strip()
    weight = max(0.0, spec.weight_offset_mm)
    limit = spec.max_text_width()

    if not text:
        return fit(metrics, text, spec, width_scale)

    lines = split_manual(text)
    manual = len(lines) > 1
    if not manual and spec.wrap:
        lines = wrap_lines(metrics, text, spec, width_scale)
    lines = [ln for ln in lines if ln.strip()] or [text]
    pad = max(0.0, spec.base_pad_mm)

    if len(lines) == 1:
        single = fit(metrics, lines[0], spec, width_scale)
        single.lines = list(lines)
        # 单行不做行内定位：偏中仍由 text_offset_y 负责（模板里的老口径），
        # 这里给 0 是为了让「line_y 是绝对基线」这条语义只在多行时成立。
        single.line_y = [0.0]
        single.line_widths = [single.width_mm]
        single.line_letter_x = [list(single.letter_x)]
        return single

    # 多行：字号由最宽那行决定，全批统一（否则两行大小不一，看着像次品）
    probe = fit(metrics, max(lines, key=lambda ln: predict_width(
        metrics, ln, spec.font_size_mm, spec.letter_spacing, weight
    )), spec, width_scale)
    if not probe.ok:
        probe.lines = list(lines)
        return probe

    size = probe.size_mm
    spacing = probe.spacing
    status = probe.status if probe.status != "ok" else "wrapped"
    notes = list(probe.notes)

    def measure(sz: float) -> tuple[list[float], float, list[float]]:
        widths = [
            predict_width(metrics, ln, sz, spacing, weight) * (width_scale if width_scale > 0 else 1.0)
            for ln in lines
        ]
        ys, span = layout_lines(metrics, lines, spec, sz, spacing)
        return widths, span, ys

    widths, span, ys = measure(size)
    base_width = spec.base_width_mm

    if spec.widen_base_per_name:
        need = math.ceil((span + 2.0 * pad + 0.1) * 10) / 10
        if need > base_width:
            base_width = need
            # 多行时探针那套「单行墨迹高」说法是错的（真实底座高 = 全部行 + 行距），
            # 换成一句准确的；单行时仍然沿用老口径提示。
            if len(lines) > 1:
                notes = [
                    n for n in notes if "已把这一枚的底座加宽" not in n
                ]
                notes.append(
                    f"排了 {len(lines)} 行，墨迹总高 {span:.2f}mm，"
                    f"底座宽度加到 {base_width:.1f}mm（行距 {spec.effective_gap():g}mm）"
                )
            elif status == "wrapped" and not notes:
                notes.append(
                    f"排了 {len(lines)} 行，墨迹总高 {span:.2f}mm，底座宽度加到 {base_width:.1f}mm"
                )
    else:
        usable = spec.base_width_mm - 2.0 * weight
        if span > usable > 0:
            shrunk = max(spec.hard_min_size_mm, size * usable / span)
            if shrunk < size:
                size = shrunk
                widths, span, ys = measure(size)
                status = _worse(status, "size_capped")
                notes.append(
                    f"{len(lines)} 行墨迹总高 {span:.2f}mm 超过底座宽度 "
                    f"{spec.base_width_mm:.2f}mm，字号压到 {size:.2f}mm"
                )

    widest = max(widths) if widths else 0.0
    letter_x: list[list[float]] = []
    if spec.even_spacing:
        letter_x = [letter_positions(metrics, ln, size, spacing, weight) for ln in lines]

    fill = widest / limit if limit > 0 else 0.0
    if status == "wrapped" and not notes:
        notes.append(f"名字放不下一行，自动排成 {len(lines)} 行（字号保持 {size:.2f}mm）")

    return FitResult(
        size_mm=round(size, 3),
        spacing=round(spacing, 3),
        width_mm=round(widest, 3),
        base_len_mm=round(spec.base_len_for(widest), 3),
        base_width_mm=round(base_width, 3),
        status=status,
        notes=notes,
        limit_mm=limit,
        fill_ratio=round(fill, 4),
        letter_x=[],
        lines=list(lines),
        line_y=ys,
        line_widths=[round(w, 3) for w in widths],
        line_letter_x=[[round(v, 4) for v in xs] for xs in letter_x],
    )
