"""多行卡片预览图：PIL 绘制单卡预览（GUI 卡片缩略图）。

坐标口径（与真成品对齐，见设计 §5 方案 A）：

* 模型原点在底座外形中心，Y 向上；图片坐标 Y 向下。
  ``x_px = 画布宽/2 + x_mm × px_per_mm``，
  ``y_px = 画布高/2 − y_mm × px_per_mm``。
* 底座外形 = 字面 + 2 × 留白，画布就按这个外形开；可用区只是上限，
  传了 ``area_w_mm`` / ``area_h_mm`` 且小于底座时才画虚线内框。
* ``line_y`` 是每行基线（求解层已整体居中），直接按 mm→px 落位，
  预览里不再额外居中或平移。
* 字号换算沿用 OpenSCAD 口径：像素字号 = 字号 mm × ``OPENSCAD_SIZE_SCALE``
  （4/3）× px_per_mm；直接拿 mm 当 pt 画会小一圈。

本模块只在函数内部懒加载 PIL，core 层不 import tkinter。
"""

from __future__ import annotations

import math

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
    area_w_mm: float | None = None,
    area_h_mm: float | None = None,
):
    """画一张卡片预览图。

    * 浅色底；实线标底座外形（= 字面 + 2×留白），角落标底座尺寸；
    * 可用区（只是上限）比底座小时才画虚线内框——正常情况都比底座大，不画；
    * 逐行按 ``line_y`` 基线落字；纯空行（``""``）跳过不画。

    ``face`` 是 :class:`stampgen.fonts.FontFace`（取 ``face.path`` 加载字体）。
    """
    from PIL import Image, ImageDraw, ImageFont

    scale = max(0.1, float(px_per_mm))
    w_px = max(1, round(base_w_mm * scale))
    h_px = max(1, round(base_h_mm * scale))
    image = Image.new("RGB", (w_px, h_px), BG)
    draw = ImageDraw.Draw(image)

    # 可用区（内框虚线）只在真的比底座小时才画：方案 A 下底座贴合字面，
    # 可用区通常大到框外，画出来只剩误导
    if (
        area_w_mm is not None
        and area_h_mm is not None
        and area_w_mm <= base_w_mm + 1e-9
        and area_h_mm <= base_h_mm + 1e-9
    ):
        box = _centered_box(area_w_mm, area_h_mm, scale, w_px, h_px)
        draw.rectangle(box, fill=AREA_BG)
        _dashed_rect(draw, box, AREA_RECT)
    # 底座外形框内缩 1px，否则正好压在图片边界上等于看不见
    bx0, by0, bx1, by1 = _centered_box(base_w_mm, base_h_mm, scale, w_px, h_px)
    draw.rectangle((bx0 + 1, by0 + 1, bx1 - 1, by1 - 1), outline=BASE_RECT)

    # 字号：OpenSCAD 内部 4/3 放大，预览口径必须一致
    font_px = max(6, round(font_size_mm * OPENSCAD_SIZE_SCALE * scale))
    font = ImageFont.truetype(str(face.path), font_px)
    # Pillow 的字宽与 OpenSCAD 的实测字宽有 1~2% 出入，缩略图小的时候这点偏差
    # 会让最宽的行顶出底座、看着像被裁掉；这里按底座内宽再收一次
    shown = [ln for ln in lines if ln and ln.strip()]
    if shown:
        widest = max(_text_width_px(draw, ln, font) for ln in shown)
        base_w_px = max(1.0, base_w_mm * scale - 2.0)
        if widest > base_w_px:
            font_px = max(6, int(font_px * base_w_px / widest))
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

