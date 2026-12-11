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


# ============================================================================
# 多行卡片（multi tab）：粘贴框分件解析 + 可用区拟合
#
# 口径见 docs/plans/2026-12-11-multiline-tab-design.md：
#   §4.1 分件与换行 / §4.2 行距（相邻两行墨迹净空）/ §4.3 超限处理顺序 / §5 尺寸口径
# 本节只做纯计算，不依赖 tkinter；字体度量缺省时从内置字体库取 Arial Regular。
# ============================================================================

from dataclasses import dataclass, field  # noqa: E402

from ..fonts import FontLibrary  # noqa: E402
from .ink import ink_height_mm  # noqa: E402

MAX_CARDS_PER_BATCH = 50
"""单批最多几件（§4.1）。超出不硬吞：超出的件在 notes 写明，由批量层跳过。"""

MAX_LINES_PER_CARD = 12
"""单件最多几行（§4.1）。超出截断并在 notes 里写明。"""


@dataclass
class CardSpec:
    """粘贴框解析出的一张卡片（一件印章）。"""

    text: str
    """卡片显示名（件内各行用换行拼回的整段）。"""

    lines: list[str]
    """件内每行文字；中间允许出现 ``""`` 表示件内空行。"""

    area_w_mm: float = 40.0
    """可用区宽（印面能压到的范围）。"""

    area_h_mm: float = 40.0
    """可用区高。"""

    line_gap_mm: float = 2.5
    """该件设定的行距净空（相邻两行墨迹之间）。"""

    size_cap_mm: float = 0.0
    """该件的字号上限；0 表示沿用批次默认（``cfg.multi.size_cap_mm``）。"""

    notes: list[str] = field(default_factory=list)
    """解析层提示（超限 / 截断等），不阻塞求解。"""


def _split_inline_breaks(line: str) -> list[str]:
    """行内 ``||`` 与老 ``|`` 都是强制换行；空段丢弃。"""
    parts: list[str] = []
    for chunk in line.split("||"):
        parts.extend(chunk.split("|"))
    return [p.strip() for p in parts if p.strip()]


def parse_cards(
    raw: str,
    area_w_mm: float = 40.0,
    area_h_mm: float = 40.0,
    line_gap_mm: float = 2.5,
) -> list[CardSpec]:
    """把批量粘贴框文本解析成一组 :class:`CardSpec`。

    规则（设计 §4.1）：

    1. 空行 = 分件；连续多空行算一个分隔；首尾空行忽略；纯空白件丢弃。
    2. 回车 = 件内换行。
    3. 整行 ``||`` = 件内空一行（保留为 ``""``）。
    4. 行内 ``||`` / 老 ``|`` = 强制换行。
    5. 单批 50 件、单件 12 行：超出不抛异常，在 ``notes`` 写明。
    """
    raw = raw or ""
    groups: list[list[str]] = []
    current: list[str] = []

    def flush() -> None:
        nonlocal current
        if any(ln.strip() for ln in current):
            groups.append(current)
        current = []

    for physical in raw.splitlines():
        stripped = physical.strip()
        if stripped == "":
            flush()
        elif stripped == "||":
            current.append("")
        else:
            current.extend(_split_inline_breaks(physical))
    flush()

    cards: list[CardSpec] = []
    for index, lines in enumerate(groups):
        notes: list[str] = []
        kept = list(lines)
        if len(lines) > MAX_LINES_PER_CARD:
            kept = lines[:MAX_LINES_PER_CARD]
            notes.append(
                f"单件最多 {MAX_LINES_PER_CARD} 行，已截断前 {MAX_LINES_PER_CARD} 行，"
                f"其余 {len(lines) - MAX_LINES_PER_CARD} 行未参与排版"
            )
        if index >= MAX_CARDS_PER_BATCH:
            notes.append(f"单批最多 {MAX_CARDS_PER_BATCH} 件，本件超出上限，未参与生成")
        cards.append(
            CardSpec(
                text="\n".join(kept),
                lines=kept,
                area_w_mm=area_w_mm,
                area_h_mm=area_h_mm,
                line_gap_mm=line_gap_mm,
                notes=notes,
            )
        )
    return cards


@dataclass
class BoxFit:
    """一件卡片在可用区内的求解结果，可直接喂给界面预览与渲染。"""

    lines: list[str]
    """实际参与排版的行（不含纯空行）。"""

    font_size_mm: float
    line_gap_mm: float
    """实际使用的行距净空（相邻两行墨迹之间）。"""

    line_y: list[float]
    """每行基线 Y（已整体居中，与 ``lines`` 等长）。"""

    line_widths: list[float]
    width_mm: float
    """墨迹总宽（最宽一行）。"""

    height_mm: float
    """墨迹总高（顶到顶、底到底）。"""

    status: str
    """``ok`` / ``size_shrunk`` / ``gap_compressed`` / ``overflow`` / ``empty``。"""

    notes: list[str] = field(default_factory=list)

    overflow_w_mm: float = 0.0
    """超出可用宽多少（0 = 没超）。"""

    overflow_h_mm: float = 0.0
    """超出可用高多少（0 = 没超）。"""

    size_cap_mm: float = 6.0

    area_w_mm: float = 40.0
    area_h_mm: float = 40.0
    margin_mm: float = 3.5

    @property
    def base_size_mm(self) -> tuple[float, float]:
        """底座外形 (长, 宽) = 字面（墨迹包围盒）+ 2 × 留白。

        可用区只是**上限**：字号按可用区求解，但底座只按实际字面给料，
        文案短就出小章，不再一律 47×47（见 docs/plans/… §5 方案 A）。
        """
        return (
            round(self.width_mm + 2.0 * self.margin_mm, 3),
            round(self.height_mm + 2.0 * self.margin_mm, 3),
        )


def _default_metrics() -> FaceMetrics | None:
    """缺省字体度量：内置库的 Arial Regular，找不到则退回第一面。"""
    try:
        lib = FontLibrary()
        faces = lib.scan()
        if not faces:
            return None
        face = lib.find("Arial", "Regular") or faces[0]
        return lib.metrics(face)
    except Exception:
        return None


def _measure_lines(
    metrics: FaceMetrics,
    lines: list[str],
    size: float,
    gap: float,
    weight: float,
) -> tuple[list[float], list[float], float]:
    """在给定字号 / 行距净空下量出每行宽、基线 Y 与墨迹总高。

    行距口径与 :func:`layout_lines` 一致：``step = gap + hi(下行) − lo(上行)``，
    两行字高不等时净空也精确等于 gap。基线已整体平移到墨迹居中。
    空行（多行印章里 ``||`` 产生的）按一个大写字母的高度占位——它不画字，
    但要留出「一整行空」的观感，只给一个行距会挤成一条缝。
    """
    boxes = [_ink_box(metrics, ln or "X", size, weight) for ln in lines]
    widths = [predict_width(metrics, ln, size, 1.0, weight) if ln else 0.0 for ln in lines]
    baselines = [0.0]
    for i in range(1, len(lines)):
        step = gap + boxes[i][1] - boxes[i - 1][0]
        baselines.append(baselines[-1] - step)
    top = boxes[0][1] + baselines[0]
    bottom = boxes[-1][0] + baselines[-1]
    shift = -(top + bottom) / 2.0
    ys = [b + shift for b in baselines]
    return widths, ys, top - bottom


def _wrap_line(
    metrics: FaceMetrics, line: str, area_w: float, size: float, weight: float
) -> list[str]:
    """兜底：某单行在字号下限仍超宽时，只按**空格**拆词。

    不在单词内部按字符硬拆——名字章上「SUPERCALI／FRAGILISTIC」这种断词
    没人想要，宁可判超限跳过（单行 tab 的 ``fit`` 流程仍保留按字符兜底）。
    """
    def width_of(chunk: str) -> float:
        return predict_width(metrics, chunk, size, 1.0, weight)

    if width_of(line) <= area_w + 1e-9:
        return [line]

    words = line.split()
    if len(words) <= 1:
        # 一个词都没有空格可拆：原样返回，让它走到 overflow 报超量
        return [line]
    for k in range(2, len(words) + 1):
        parts = _balanced_split(words, k, width_of)
        if max(width_of(p) for p in parts) <= area_w + 1e-9:
            return parts
    return _balanced_split(words, len(words), width_of)


def fit_box(
    lines: list[str],
    area_w: float,
    area_h: float,
    gap: float,
    size_cap: float = 6.0,
    size_floor: float = 3.0,
    min_gap: float = 2.0,
    weight_mm: float = 0.0,
    metrics: FaceMetrics | None = None,
) -> BoxFit:
    """把一组行排进可用区，按 §4.3 顺序处理超限：

    1. 起点字号 = 字号上限（行距取设定值）；
    2. 超出先等比缩字号，行距净空不变；
    3. 字号到下限仍超，再压行距到 ``min_gap``，字号不动；
    4. 仍超则 ``status="overflow"`` 并写明宽 / 高各超多少 mm，不抛异常。
    """
    metrics = metrics or _default_metrics()
    weight = max(0.0, weight_mm)
    # 件内空行（解析层用 || 产生）要保留：它不吃墨高，但占一个行距的净空，
    # 这样「The Hanson / (空行) / family」才会真的排出中间那道空白。
    # 首尾空行没有意义，直接去掉；连续空行只留一个。
    raw = [ln.strip() for ln in (lines or [])]
    while raw and not raw[0]:
        raw.pop(0)
    while raw and not raw[-1]:
        raw.pop()
    collapsed: list[str] = []
    for ln in raw:
        if not ln and collapsed and not collapsed[-1]:
            continue
        collapsed.append(ln)
    raw = collapsed

    def _empty(status: str, message: str) -> BoxFit:
        return BoxFit(
            lines=[], font_size_mm=0.0, line_gap_mm=gap, line_y=[],
            line_widths=[], width_mm=0.0, height_mm=0.0, status=status,
            notes=[message], area_w_mm=area_w, area_h_mm=area_h, size_cap_mm=size_cap,
        )

    if not raw:
        return _empty("empty", "文案为空")
    if metrics is None:
        return _empty("invalid", "字体度量不可用，无法求解")

    # 兜底：字号压到下限仍超宽的单行，按空格拆词
    wrapped: list[str] = []
    for ln in raw:
        if not ln:
            wrapped.append("")  # 空行原样留下，只当一道净空
        else:
            wrapped.extend(_wrap_line(metrics, ln, area_w, size_floor, weight))
    raw = wrapped

    gap0 = gap
    size = size_cap
    notes: list[str] = []
    status = "ok"
    n = len(raw)

    widths, ys, span = _measure_lines(metrics, raw, size, gap0, weight)
    widest = max(widths)

    # 反解满足宽 / 高的最大字号：宽与字号成正比；
    # 高 = 各行墨高之和 + 行距净空×(n-1)，墨高也与字号成正比。
    size_w = size_cap * area_w / widest if widest > 1e-9 else float("inf")
    ink_sum_cap = sum(ink_height_mm(metrics, ln or "X", size_cap) for ln in raw)
    free_h = area_h - gap0 * (n - 1)
    if free_h <= 0:
        # 光行距就把可用高吃光了：任何字号都放不下，必须走「压行距」那一步。
        # 这里若给 inf，会被当成「高度无限宽裕」，白白跳过压行距。
        size_h = 0.0
    elif ink_sum_cap > 1e-9:
        size_h = size_cap * free_h / ink_sum_cap
    else:
        size_h = float("inf")
    solved = min(size_w, size_h)

    if solved < size_cap - 1e-9:
        if solved >= size_floor - 1e-9:
            # 阶段 3：缩字号，行距不变
            size = max(size_floor, solved)
            status = "size_shrunk"
            notes.append(
                f"放不下，字号从 {size_cap:.2f} 缩到 {size:.2f}mm（行距保持 {gap0:.2f}mm）"
            )
            widths, ys, span = _measure_lines(metrics, raw, size, gap0, weight)
        else:
            # 阶段 4：字号到下限仍超，压行距（字号不动）
            size = size_floor
            widths, ys, span = _measure_lines(metrics, raw, size, gap0, weight)
            ink_sum_floor = sum(ink_height_mm(metrics, ln or "X", size) for ln in raw)
            gap_h = (area_h - ink_sum_floor) / (n - 1) if n > 1 else float("inf")
            if gap_h >= min_gap - 1e-9:
                gap_eff = max(min_gap, min(gap0, gap_h))
            else:
                gap_eff = min_gap
            if gap_eff < gap0 - 1e-9:
                status = "gap_compressed"
                notes.append(
                    f"字号已到下限 {size_floor:.2f}mm，行距从 {gap0:.2f} 压到 {gap_eff:.2f}mm"
                )
            else:
                status = "size_shrunk"
                notes.append(f"字号已缩到下限 {size_floor:.2f}mm")
            gap0 = gap_eff
            widths, ys, span = _measure_lines(metrics, raw, size, gap0, weight)

    widest = max(widths)
    overflow_w = max(0.0, widest - area_w)
    overflow_h = max(0.0, span - area_h)
    if overflow_w > 1e-9 or overflow_h > 1e-9:
        status = "overflow"
        parts = []
        if overflow_w > 1e-9:
            parts.append(f"宽超出 {overflow_w:.2f}mm")
        if overflow_h > 1e-9:
            parts.append(f"高超出 {overflow_h:.2f}mm")
        notes.append("；".join(parts) + "，请缩短文案或加大可用区")

    return BoxFit(
        lines=list(raw),
        font_size_mm=round(size, 3),
        line_gap_mm=round(gap0, 3),
        line_y=[round(v, 4) for v in ys],
        line_widths=[round(w, 3) for w in widths],
        width_mm=round(widest, 3),
        height_mm=round(span, 3),
        status=status,
        notes=notes,
        overflow_w_mm=round(overflow_w, 3),
        overflow_h_mm=round(overflow_h, 3),
        size_cap_mm=size_cap,
        area_w_mm=area_w,
        area_h_mm=area_h,
    )


def solve_card(
    card: CardSpec,
    face_metrics: FaceMetrics,
    margin_mm: float = 3.5,
    size_cap: float = 6.0,
    size_floor: float = 3.0,
) -> BoxFit:
    """界面唯一入口：一张 :class:`CardSpec` 走完整可用区求解。"""
    fit = fit_box(
        card.lines,
        card.area_w_mm,
        card.area_h_mm,
        card.line_gap_mm,
        size_cap=size_cap,
        size_floor=size_floor,
        min_gap=2.0,
        weight_mm=0.0,
        metrics=face_metrics,
    )
    fit.margin_mm = margin_mm
    return fit
