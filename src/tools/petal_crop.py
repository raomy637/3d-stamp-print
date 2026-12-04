"""花瓣外框标准化 + 花瓣裁切（可重复运行的正式工具）。

两类产出（每张图各一套）：
  A「带黑线」  <stem>_petals_line.png / _line_white.png
     按等径花瓣重画外框黑线（线宽均一），画布紧裁到花瓣外形，花瓣外透明。
  B「无黑线」  <stem>_petals_noline.png / _noline_white.png
     去掉外框黑线，花瓣内纯白，画布紧裁到花瓣外形，花瓣外全透明。

做法（与 tmp 里的一次性稿一致，但通用化）：
  1. 找闭合外框环（连通块 bbox 铺满 >80% 且 填充比 >2）
  2. 填成剪影 → 极坐标 r(θ) → 峰/谷、R、r_in、相位（相位用相关性搜索对齐原稿峰）
  3. stamp_pipeline.build_scallop_polygon 重建成等径花瓣（所有瓣同样大、等角间距）
  4. 原图擦掉外框环 + 底色拉白；按理想花瓣为画布边界裁切
  5. A 类沿理想花瓣边界重描一条等宽黑线

用法：
  python src/tools/petal_crop.py --input a.png b.png --outdir out --petals 16
  python src/tools/petal_crop.py --input a.png --petals-candidates   # 只出候选瓣数叠图

注意：`--petals` 不填时按检测值自动定（原稿瓣距不均时建议人工核对候选叠图）。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from skimage import measure
from shapely.geometry import Polygon

_HERE = Path(__file__).resolve().parent
_SRC = _HERE.parent
sys.path.insert(0, str(_SRC))
import stamp_pipeline as sp  # noqa: E402

BINS = 7200
SS = 4  # 多边形光栅化的超采样倍数


# --------------------------------------------------------------------------- #
def find_ring(mask: np.ndarray):
    h, w = mask.shape
    lab, n = ndi.label(mask, structure=np.ones((3, 3)))
    ring, best = None, 0
    for i in range(1, n + 1):
        reg = lab == i
        area = int(reg.sum())
        if area < 0.02 * h * w:
            continue
        ys, xs = np.where(reg)
        if (xs.max() - xs.min()) / w < 0.8 or (ys.max() - ys.min()) / h < 0.8:
            continue
        if ndi.binary_fill_holes(reg).sum() / area > 2.0 and area > best:
            best, ring = area, reg
    return ring


def polar(poly, bins=BINS, sigma=10.0):
    c = poly.centroid
    co = np.asarray(poly.exterior.coords[:-1], dtype=float)
    th = np.arctan2(co[:, 1] - c.y, co[:, 0] - c.x)
    rad = np.hypot(co[:, 0] - c.x, co[:, 1] - c.y)
    o = np.argsort(th)
    grid = np.linspace(-math.pi, math.pi, bins, endpoint=False)
    r = np.interp(grid, th[o], rad[o], period=2 * math.pi)
    return c, grid, ndi.gaussian_filter1d(r, sigma=sigma, mode="wrap")


def analyze_frame(gray: np.ndarray):
    mask = gray < 128
    ring = find_ring(mask)
    if ring is None:
        return None
    sil = ndi.binary_fill_holes(ring)
    cs = measure.find_contours(np.pad(sil, 1).astype(float), 0.5)
    poly = Polygon([(x - 1, y - 1) for y, x in max(cs, key=len)])
    if not poly.is_valid:
        poly = poly.buffer(0)
    c0, grid, r = polar(poly)
    amp = float(r.max() - r.min())
    peaks, _ = sp.find_peaks(r, distance=BINS // 45, prominence=amp * 0.10)
    valleys, _ = sp.find_peaks(-r, distance=BINS // 45, prominence=amp * 0.10)
    dt = ndi.distance_transform_edt(ring)
    stroke = float(2 * np.median(dt[ring]))
    return {"ring": ring, "sil": sil, "poly": poly, "cx": c0.x, "cy": c0.y,
            "grid": grid, "r": r, "peaks": peaks, "valleys": valleys,
            "R": float(np.median(r[peaks])), "r_in": float(np.median(r[valleys])),
            "stroke_px": stroke, "auto_petals": int(len(peaks))}


def best_phase(grid, r, n):
    lo, hi = -math.pi / n, math.pi / n
    ph = np.linspace(lo, hi, 721)
    scores = [float(np.sum(r * np.cos(n * (grid - p)))) for p in ph]
    return float(ph[int(np.argmax(scores))])


def ideal_polygon(m, petals):
    phase = best_phase(m["grid"], m["r"], petals)
    d = {"cx": m["cx"], "cy": m["cy"], "petals": petals, "phase": phase,
         "R": m["R"], "r_in": m["r_in"]}
    return sp.build_scallop_polygon(d, petals), phase


def raster(poly: Polygon, size, scale=SS):
    w, h = size
    img = Image.new("L", (w * scale, h * scale), 0)
    ImageDraw.Draw(img).polygon([(x * scale, y * scale) for x, y in poly.exterior.coords], fill=255)
    return np.asarray(img.resize((w, h), Image.LANCZOS))


def clean_stem(name: str) -> str:
    """文件名去「- 副本 / - Copy / copy」这类后缀，避免输出名带一串尾巴。"""
    s = name
    for junk in (" - 副本", " - 副本1", " - Copy", " - copy", "-副本", "_副本", " copy", "_copy"):
        s = s.replace(junk, "")
    return s.strip(" -_") or name


def resize_rgba_pm(img: Image.Image, size, thresh: float = 8.0) -> Image.Image:
    """预乘 alpha 后缩放，再反预乘。

    不预乘直接缩 RGBA，透明区的 RGB（黑/白）会渗进边缘，出白晕或黑边；LANCZOS 的
    振铃尾巴还会在花瓣外留 2-3px alpha=1~5 的鬼影，这里一并按 thresh 掐掉。
    """
    arr = np.asarray(img).astype(np.float32)
    a = arr[..., 3]
    pm = arr[..., :3] * (a[..., None] / 255.0)
    ch = [np.asarray(Image.fromarray(pm[..., i], "F").resize(size, Image.LANCZOS)) for i in range(3)]
    aa = np.asarray(Image.fromarray(a, "F").resize(size, Image.LANCZOS))
    aa = np.clip(aa, 0, 255)
    aa[aa < thresh] = 0
    rgb = np.stack(ch, axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        rgb = np.where(aa[..., None] > 0, rgb * 255.0 / np.maximum(aa[..., None], 1.0), 255.0)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), aa]).astype(np.uint8), "RGBA")


def crop_square(img, bg, px):
    cw, ch = img.size
    s = px / max(cw, ch)
    size = (int(round(cw * s)), int(round(ch * s)))
    if img.mode == "RGBA":
        rr = resize_rgba_pm(img, size)
        out = Image.new("RGBA", (px, px), bg)
        out.alpha_composite(rr, ((px - rr.width) // 2, (px - rr.height) // 2))
        return out
    rr = img.resize(size, Image.LANCZOS)
    out = Image.new("RGB", (px, px), bg)
    out.paste(rr, ((px - rr.width) // 2, (px - rr.height) // 2))
    return out


def checker(size, cell=10, c1=(214, 214, 214), c2=(246, 246, 246)):
    im = Image.new("RGB", size, c1)
    dr = ImageDraw.Draw(im)
    for y in range(0, size[1], cell):
        for x in range(0, size[0], cell):
            if (x // cell + y // cell) % 2 == 0:
                dr.rectangle([x, y, x + cell - 1, y + cell - 1], fill=c2)
    return im


def load_rgb(src: Path) -> Image.Image:
    """读成白底 RGB：RGBA 源稿先按 alpha 合成到白底。

    RGBA 稿的透明区 RGB 常写成黑色，直接 convert("RGB") 会把它当墨线，
    外框检测和花瓣裁切都会把整块透明背景算成图案。
    """
    im = Image.open(src)
    if im.mode in ("RGBA", "LA"):
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[-1])
        return bg
    return im.convert("RGB")


def process(src: Path, outdir: Path, petals: int, std_px: int, stem: str | None = None):
    rgb_img = load_rgb(src)
    rgb = np.asarray(rgb_img)
    gray = np.asarray(rgb_img.convert("L"))
    h, w = gray.shape
    m = analyze_frame(gray)
    if m is None:
        return {"file": str(src), "error": "没找到闭合外框环"}
    n = int(petals or m["auto_petals"])
    ideal, phase = ideal_polygon(m, n)
    if ideal is None:
        return {"file": str(src), "error": f"{n} 瓣重建失败"}

    # 去黑框 + 底色拉白
    art = rgb.copy()
    kill = ndi.binary_dilation(m["ring"], iterations=4)
    art[kill] = 255
    art[art.min(axis=2) >= 245] = 255
    gap = float(ndi.distance_transform_edt(~(art.min(axis=2) < 128))[kill].min())

    alpha = raster(ideal, (w, h))
    a = (alpha.astype(np.float32) / 255.0)[..., None]
    ys, xs = np.where(alpha > 8)
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)

    # B：无黑线
    b_white = (art.astype(np.float32) * a + 255.0 * (1 - a)).astype(np.uint8)
    b_rgb_ext = art.copy()                      # 花瓣外 RGB 保持白，缩放出白边也不算脏
    b_alpha = np.dstack([b_rgb_ext, alpha])

    # A：重描等宽黑线。用「到花瓣边界的内向距离 <= 线宽」定义环带，
    # 比拿 shapely buffer 再光栅化稳：最外那 1-2px 抗锯齿一定被涂黑，不会露白边。
    inside = alpha > 8
    dist_in = ndi.distance_transform_edt(inside)
    cov = np.clip(m["stroke_px"] + 0.5 - dist_in, 0.0, 1.0)[..., None]   # 线宽内 1、线宽外 0，1px 软过渡
    a_rgb = (art.astype(np.float32) * (1.0 - cov)).astype(np.uint8)
    a_white = (a_rgb.astype(np.float32) * a + 255.0 * (1 - a)).astype(np.uint8)
    a_rgb_ext = a_rgb.copy()
    a_rgb_ext[alpha == 0] = 0                   # 透明区 RGB 取黑线色，缩放后不会拉出白晕
    a_alpha = np.dstack([a_rgb_ext, alpha])

    stem = stem or clean_stem(src.stem)
    paths = {}
    outs = {
        "line": (a_alpha, (255, 255, 255, 0), "RGBA"),
        "line_white": (a_white, (255, 255, 255), "RGB"),
        "noline": (b_alpha, (255, 255, 255, 0), "RGBA"),
        "noline_white": (b_white, (255, 255, 255), "RGB"),
    }
    for tag, (arr, bg, mode) in outs.items():
        img = Image.fromarray(arr.astype(np.uint8), mode).crop(box)
        img = crop_square(img, bg, std_px)
        p = outdir / f"{stem}_petals_{tag}.png"
        img.save(p)
        paths[tag] = str(p)

    # 预览：原图 / A棋盘 / B棋盘 / B白底
    S = 720
    tiles = []
    o = rgb_img.copy()
    o.thumbnail((S, S), Image.LANCZOS)
    tiles.append(("原稿", o, (255, 255, 255)))
    for tag, label in (("line", f"A 等径{n}瓣·黑线"), ("noline", f"B 无黑线·透明")):
        im = Image.open(paths[tag])
        # 先把图缩到预览尺寸（预乘 alpha），再合成到棋盘：反序会因 LANCZOS 振铃在边缘留下假边线
        small = resize_rgba_pm(im, (S, S))
        base = checker((S, S), cell=S // 40).convert("RGBA")
        base.alpha_composite(small)
        tiles.append((label, base.convert("RGB"), None))
    im = Image.open(paths["noline_white"]).convert("RGB")
    im.thumbnail((S, S), Image.LANCZOS)
    tiles.append(("B 白底", im, (255, 255, 255)))
    gap = 22
    W = sum(t[1].width for t in tiles) + gap * (len(tiles) + 1)
    H = S + gap * 2
    sheet = Image.new("RGB", (W, H), (248, 248, 248))
    x = gap
    for label, im, bg in tiles:
        if im.mode == "RGBA":
            b = Image.new("RGB", im.size, (255, 255, 255))
            b.paste(im, (0, 0), im)
            im = b
        sheet.paste(im, (x, gap + (S - im.height) // 2))
        x += im.width + gap
    p_prev = outdir / f"{stem}_petals_preview.png"
    sheet.save(p_prev)

    # 对齐核验图
    fit = rgb_img.copy()
    ImageDraw.Draw(fit).line([(x, y) for x, y in ideal.exterior.coords], fill=(255, 0, 0), width=3)
    p_fit = outdir / f"{stem}_petals_fit.png"
    fit.save(p_fit)

    return {"file": str(src), "petals": n, "auto_petals": m["auto_petals"],
            "peak_radius_px": round(m["R"], 2), "valley_radius_px": round(m["r_in"], 2),
            "amplitude_pct": round((m["R"] - m["r_in"]) / m["R"] * 100, 2),
            "stroke_px": round(m["stroke_px"], 2), "art_clearance_px": round(gap, 1),
            "phase_deg": round(math.degrees(phase), 2), "std_px": std_px,
            "outputs": paths, "preview": str(p_prev), "fit": str(p_fit)}


def candidate_sheet(src: Path, outdir: Path, n_auto: int):
    """出一张 5 连候选瓣数叠图，人工挑台阶。"""
    rgb_img = load_rgb(src)
    gray = np.asarray(rgb_img.convert("L"))
    m = analyze_frame(gray)
    tiles = []
    for n in range(max(6, n_auto - 2), n_auto + 3):
        ideal, _ = ideal_polygon(m, n)
        im = rgb_img.copy()
        if ideal is not None:
            ImageDraw.Draw(im).line([(x, y) for x, y in ideal.exterior.coords], fill=(255, 0, 0), width=4)
        im.thumbnail((620, 620), Image.LANCZOS)
        tiles.append((n, im))
    gap = 16
    W = sum(t[1].width for t in tiles) + gap * (len(tiles) + 1)
    H = max(t[1].height for t in tiles) + gap * 2
    sheet = Image.new("RGB", (W, H), (250, 250, 250))
    x = gap
    for n, im in tiles:
        sheet.paste(im, (x, gap))
        ImageDraw.Draw(sheet).text((x + 8, gap + 8), f"n={n}", fill=(255, 0, 0))
        x += im.width + gap
    p = outdir / f"{src.stem}_petals_candidates.png"
    sheet.save(p)
    return p


def main():
    ap = argparse.ArgumentParser(description="等径花瓣重建 + 花瓣裁切（A 带黑线 / B 无黑线）")
    ap.add_argument("--input", nargs="+", required=True, help="原图（可多张）")
    ap.add_argument("--outdir", default=None, help="输出目录，默认放各原图同目录")
    ap.add_argument("--petals", type=int, default=17, help="瓣数，默认 17（统一口径）；0 = 按检测值")
    ap.add_argument("--std-px", type=int, default=2000, help="标准方图边长，默认 2000")
    ap.add_argument("--stem", default=None, help="输出文件名前缀（单张输入时用；不填取原名）")
    ap.add_argument("--petals-candidates", action="store_true", help="只出候选瓣数叠图")
    args = ap.parse_args()

    results = []
    for f in args.input:
        src = Path(f)
        outdir = Path(args.outdir) if args.outdir else src.parent
        outdir.mkdir(parents=True, exist_ok=True)
        if args.petals_candidates:
            m = analyze_frame(np.asarray(load_rgb(src).convert("L")))
            p = candidate_sheet(src, outdir, m["auto_petals"])
            print(f"候选叠图 {p}（自动检出 {m['auto_petals']} 瓣）")
            continue
        r = process(src, outdir, args.petals, args.std_px,
                    args.stem if len(args.input) == 1 else None)
        results.append(r)
        if "error" in r:
            print(f"[x] {src.name}: {r['error']}")
        else:
            print(f"[ok] {src.name}: {r['petals']} 瓣 峰{r['peak_radius_px']}px 谷{r['valley_radius_px']}px "
                  f"振幅{r['amplitude_pct']}% 线宽{r['stroke_px']}px 图案余量{r['art_clearance_px']}px")
            for k, v in r["outputs"].items():
                print(f"     {k}: {Path(v).name}")

    if results and not args.petals_candidates:
        outdir = Path(args.outdir) if args.outdir else Path(args.input[0]).parent
        (outdir / "petal_crop_report.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
