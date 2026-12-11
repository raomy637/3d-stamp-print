"""多行卡片预览图：PIL 绘制单卡预览与批次总览拼图。

坐标口径（与真成品对齐，见设计 §5）：

* 模型原点在底座外形中心，Y 向上；图片坐标 Y 向下。
  ``x_px = 画布宽/2 + x_mm × px_per_mm``，
  ``y_px = 画布高/2 − y_mm × px_per_mm``。
* ``line_y`` 是每行基线（求解层已整体居中），直接按 mm→px 落位，
  预览里不再额外居中或平移。
* 字号换算沿用 OpenSCAD 口径：像素字号 = 字号 mm × ``OPENSCAD_SIZE_SCALE``
  （4/3）× px_per_mm；直接拿 mm 当 pt 画会小一圈。

本模块只在函数内部懒加载 PIL，core 层不 import tkinter。
"""

from __future__ import annotations

import math
from pathlib import Path

from .ink import OPENSCAD_SIZE_SCALE

BG = "#fbfbf9"
"""卡片底（浅米白）。"""

AREA_BG = "#ffffff"
"""可用区内底。"""

INK = "#1a1a18"
"""墨迹颜色。"""

BASE_RECT = "#8a8a86"
"""底座外形框线。"""

AREA_RECT = "#c9c9c4"
"""可用区框线。"""

LABEL = "#6b6b66"
"""角落小字颜色。"""


def _centered_box(side_w: float, side_h: float, scale: float, image_w: int, image_h: int) -> tuple[float, float, float, float]:
    """居中矩形的 (左, 上, 右, 下) 像素坐标。"""
    hw = side_w * scale / 2.0
    hh = side_h * scale / 2.0
    cx = image_w / 2.0
    cy = image_h / 2.0
    return cx - hw, cy - hh, cx + hw, cy + hh


def _text_width_px(draw, text: str, font) -> float:
    """一行字的实测像素宽（用真实的墨迹边界，不是字宽估算）。"""
    left, _top, right, _bottom = draw.textbbox((0, 0), text, font=font, anchor="ls")
    return float(right - left)


def _dashed_rect(draw, box: tuple[float, float, float, float], color: str, dash: int = 6, gap: int = 5) -> None:
    """PIL 没有现成虚线矩形，沿四条边分段画虚线。"""
    x0, y0, x1, y1 = box
    for x in range(int(math.floor(x0)), int(math.ceil(x1)), dash + gap):
        draw.line([(x, y0), (min(x + dash, x1), y0)], fill=color)
        draw.line([(x, y1), (min(x + dash, x1), y1)], fill=color)
    for y in range(int(math.floor(y0)), int(math.ceil(y1)), dash + gap):
        draw.line([(x0, y), (x0, min(y + dash, y1))], fill=color)
        draw.line([(x1, y), (x1, min(y + dash, y1))], fill=color)


def card_image(
    face,
    lines: list[str],
    line_y: list[float],
    font_size_mm: float,
    base_w_mm: float,
    base_h_mm: float,
    *,
    px_per_mm: float = 3.0,
    margin_mm: float = 3.5,
):
    """画一张卡片预览图。

    * 浅色底；实线标底座外形，虚线标可用区（可用区 = 底座 − 2×留白）；
    * 逐行按 ``line_y`` 基线落字；纯空行（``""``）跳过不画；
    * 角落标一行底座外形尺寸。

    ``face`` 是 :class:`stampgen.fonts.FontFace`（取 ``face.path`` 加载字体）。
    """
    from PIL import Image, ImageDraw, ImageFont

    scale = max(0.1, float(px_per_mm))
    w_px = max(1, round(base_w_mm * scale))
    h_px = max(1, round(base_h_mm * scale))
    image = Image.new("RGB", (w_px, h_px), BG)
    draw = ImageDraw.Draw(image)

    # 可用区（内框虚线）与底座外形（外框实线）
    area_w = base_w_mm - 2.0 * margin_mm
    area_h = base_h_mm - 2.0 * margin_mm
    draw.rectangle(_centered_box(area_w, area_h, scale, w_px, h_px), fill=AREA_BG)
    _dashed_rect(draw, _centered_box(area_w, area_h, scale, w_px, h_px), AREA_RECT)
    # 底座外形框内缩 1px，否则正好压在图片边界上等于看不见
    bx0, by0, bx1, by1 = _centered_box(base_w_mm, base_h_mm, scale, w_px, h_px)
    draw.rectangle((bx0 + 1, by0 + 1, bx1 - 1, by1 - 1), outline=BASE_RECT)

    # 字号：OpenSCAD 内部 4/3 放大，预览口径必须一致
    font_px = max(6, round(font_size_mm * OPENSCAD_SIZE_SCALE * scale))
    font = ImageFont.truetype(str(face.path), font_px)
    # Pillow 的字宽与 OpenSCAD 的实测字宽有 1~2% 出入，缩略图小的时候这点偏差
    # 会让最宽的行顶出可用区、看着像被裁掉；这里按实测像素宽再收一次
    shown = [ln for ln in lines if ln and ln.strip()]
    if shown:
        widest = max(_text_width_px(draw, ln, font) for ln in shown)
        area_w_px = max(1.0, (base_w_mm - 2.0 * margin_mm) * scale)
        if widest > area_w_px:
            font_px = max(6, int(font_px * area_w_px / widest))
            font = ImageFont.truetype(str(face.path), font_px)
    for ln, y in zip(lines, line_y):
        if not ln or not ln.strip():
            continue
        draw.text(
            (w_px / 2.0, h_px / 2.0 - y * scale),
            ln,
            font=font,
            fill=INK,
            anchor="ms",
        )

    # 角落尺寸标注：用同一份 TTF（PIL 内置位图字体没有中文，会画成方块；
    # 这里干脆只写「数字 × 数字 mm」，任何字体都有这几个字形）
    label_px = max(9, round(1.6 * scale))
    try:
        small = ImageFont.truetype(str(face.path), label_px)
    except Exception:  # pragma: no cover - 字体加载失败也不该让预览崩
        small = ImageFont.load_default()
    label = f"{base_w_mm:g} × {base_h_mm:g} mm"
    draw.text((w_px - 4, h_px - 3), label, font=small, fill=LABEL, anchor="rs")
    return image


def contact_sheet(
    images: list[tuple[str, object]],
    *,
    cols: int = 3,
    gap_px: int = 12,
    label_lines: int = 2,
):
    """把多张卡图拼成一张总览图（批次目录里的 ``preview_all.png``）。

    每张卡图下方留一行标题（件名）；``label_lines`` 预留多行标题的行高。
    """
    from PIL import Image, ImageDraw, ImageFont

    cols = max(1, int(cols))
    if not images:
        return Image.new("RGB", (1, 1), BG)

    cell_w = max(im.width for _, im in images)
    cell_h = max(im.height for _, im in images)
    label_h = 14 * max(1, int(label_lines))
    rows = math.ceil(len(images) / cols)

    sheet_w = cols * cell_w + (cols + 1) * gap_px
    sheet_h = rows * (cell_h + label_h) + (rows + 1) * gap_px
    sheet = Image.new("RGB", (sheet_w, sheet_h), BG)
    draw = ImageDraw.Draw(sheet)
    title_font = ImageFont.load_default()

    for index, (title, im) in enumerate(images):
        row, col = divmod(index, cols)
        cell_x = gap_px + col * (cell_w + gap_px)
        cell_y = gap_px + row * (cell_h + label_h + gap_px)
        sheet.paste(im, (cell_x + (cell_w - im.width) // 2, cell_y))
        draw.text(
            (cell_x + cell_w / 2.0, cell_y + cell_h + 3),
            str(title),
            font=title_font,
            fill=LABEL,
            anchor="ms",
        )
    return sheet


def save_card_preview(path, face, lines, line_y, font_size_mm, base_w_mm, base_h_mm, **kw) -> Path:
    """建目录并保存单卡预览 PNG，返回落盘路径。"""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    image = card_image(
        face, lines, line_y, font_size_mm, base_w_mm, base_h_mm, **kw
    )
    image.save(out, "PNG")
    return out
