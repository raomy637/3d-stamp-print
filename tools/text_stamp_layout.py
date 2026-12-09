"""文字印章排版预览（只排版，不出 STL）——用来看效果、定行距/行数。

排版数值与引擎完全同一套（`metrics.fit_block`），只是把结果画成图：
白底 + 底座轮廓 + 黑色文字，按真实字号 / 行距 / 居中原样落位。

用法：
    .\\text-stamp\\.venv\\Scripts\\python.exe tools\\text_stamp_layout.py ^
        --names work\\_实验\\text_stamp_pipe\\family.txt --size 7 --max-width 80
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "text-stamp" / "src"))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from stampgen import metrics  # noqa: E402
from stampgen import validate as st_validate  # noqa: E402
from stampgen.config import CASE_MODES, StampSpec, load_config  # noqa: E402
from stampgen.fonts import FontLibrary  # noqa: E402

PX_PER_MM = 18


def _caption_font(px: int) -> ImageFont.ImageFont:
    """说明文字要中文，Arial 没有汉字会画成方框，优先用系统微软雅黑。"""
    for cand in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"):
        if Path(cand).is_file():
            try:
                return ImageFont.truetype(cand, px)
            except OSError:
                continue
    return ImageFont.load_default()


def _draw_one(
    name: str,
    fit,
    face_path: Path,
    size_mm: float,
    out: Path,
    title: str,
    text_offset_y: float = 0.0,
) -> None:
    scale = PX_PER_MM
    pad = 26
    w = int(fit.base_len_mm * scale) + pad * 2
    h = int(max(fit.base_width_mm, 10) * scale) + pad * 2 + 46
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)

    cx, cy = w / 2, pad + fit.base_width_mm * scale / 2
    half_l = fit.base_len_mm * scale / 2
    half_w = fit.base_width_mm * scale / 2
    r = min(1.5 * scale, half_w)  # 真实底座是直角矩形，这里给 1.5mm 小圆角只为不显得生硬
    d.rounded_rectangle(
        [cx - half_l, cy - half_w, cx + half_l, cy + half_w],
        radius=r,
        fill=(246, 241, 232),
        outline=(190, 178, 160),
        width=2,
    )

    # OpenSCAD 的 size 不是毫米（内部按 96dpi/72pt 放大 4/3 倍），
    # 引擎里所有 mm 数值都带 INK_SCALE；预览必须同倍放大，否则字形比底座小一圈、
    # 行距和居中都会看着不对。
    font = ImageFont.truetype(str(face_path), int(round(size_mm * metrics.INK_SCALE * scale)))
    for idx, (line, base_y) in enumerate(zip(fit.lines, fit.line_y)):
        # anchor="ms" = 水平居中 + 基线对齐，和 OpenSCAD 的 halign=center / valign=baseline 同口径。
        # 单行的偏中在引擎里由 text_offset_y 负责（line_y 恒为 0），必须一起加上，
        # 否则单行会整体浮到底座上方。
        y_px = cy - (base_y + text_offset_y) * scale
        xs = fit.line_letter_x[idx] if idx < len(fit.line_letter_x) else []
        lw = fit.line_widths[idx] if idx < len(fit.line_widths) else fit.width_mm
        if xs and len(xs) == len(line):
            # 有引擎给的逐字符位置就按它画：视觉等距重排后的字距才是真印出来的样子
            left = cx - lw * scale / 2.0
            for ch, lx in zip(line, xs):
                d.text((left + lx * scale, y_px), ch, font=font, fill=(24, 24, 24), anchor="ls")
        else:
            d.text((cx, y_px), line, font=font, fill=(24, 24, 24), anchor="ms")

    d.text((pad, h - 34), title, font=_caption_font(14), fill=(70, 70, 70))
    img.save(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="文字印章排版预览（不出模型）")
    ap.add_argument("--names", required=True, help="名字清单 txt，# 开头的行忽略")
    ap.add_argument("--size", type=float, default=None, help="字号 mm，默认取配置（6）")
    ap.add_argument("--gap", type=float, default=None, help="行距 mm，默认 2.5")
    ap.add_argument("--max-width", type=float, default=None, help="底座长度上限 mm")
    ap.add_argument("--case", choices=list(CASE_MODES), default=None, help="keep/upper/capitalize/lower")
    ap.add_argument("--base-pad", type=float, default=None, help="底座单边留白 mm（默认 0=贴边）")
    ap.add_argument("--margin", type=float, default=None, help="底座两端留边 mm（默认 3.5）")
    ap.add_argument("--out", default=None, help="输出目录，默认与 names 同目录")
    args = ap.parse_args(argv)

    cfg = load_config()
    spec: StampSpec = cfg.spec
    if args.size is not None:
        spec.font_size_mm = args.size
    if args.gap is not None:
        spec.line_gap_mm = args.gap
    if args.max_width is not None:
        spec.max_width_mm = args.max_width
    if args.case:
        spec.case_mode = args.case
    if args.base_pad is not None:
        spec.base_pad_mm = args.base_pad
    if args.margin is not None:
        spec.margin_mm = args.margin

    names_path = Path(args.names)
    if not names_path.is_absolute():
        names_path = ROOT / names_path
    names = [
        ln.strip()
        for ln in names_path.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    names = st_validate.apply_case(names, spec.effective_case())

    lib = FontLibrary()
    face = lib.find(cfg.font_family, cfg.font_style)
    fm = lib.metrics(face)
    out_dir = Path(args.out) if args.out else names_path.parent / (
        f"排版_{spec.font_size_mm:g}mm_pad{spec.base_pad_mm:g}_m{spec.margin_mm:g}"
    )
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    made: list[Path] = []
    for name in names:
        fit = metrics.fit_block(fm, name, spec)
        title = (
            f"{name}  |  字号 {fit.size_mm:g}mm  行距 {spec.effective_gap():g}mm  "
            f"{fit.line_count} 行  底座 {fit.base_len_mm:.1f}×{fit.base_width_mm:.1f}  {fit.label}"
        )
        png = out_dir / f"{st_validate.file_stem(name)}.png"
        _draw_one(
            name,
            fit,
            face.path,
            fit.size_mm,
            png,
            title,
            text_offset_y=(
                metrics.text_offset_y(fm, fit.lines[0], fit.size_mm)
                if fit.line_count == 1
                else 0.0
            ),
        )
        made.append(png)
        print(f"{name:24s} {fit.line_count} 行  {'／'.join(fit.lines):30s} 底座 {fit.base_len_mm:.1f}×{fit.base_width_mm:.1f}")

    print(f"\n预览目录：{out_dir}")
    return 0 if made else 2


if __name__ == "__main__":
    raise SystemExit(main())
