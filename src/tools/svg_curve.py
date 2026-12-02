"""折线 SVG → 分段三次贝塞尔 SVG（保尖角，不重描图案，不改线宽）。

为什么需要它
------------
`raster_to_svg.py` 出的 SVG 只有 `M … L … Z`（纯折线）：house_08.svg 34,494 段直线、
0 段曲线。放大看就是像素台阶，在 Illustrator 里也没法当曲线编辑（节点多到没法拖）。

本工具只改"点的表达方式"：把折线拟合成分段三次贝塞尔，几何形状（线宽、字形、拓扑）不动。

关键实现
--------
1. 拐角检测在前：按弧长取窗口（默认 0.25mm）算转角，> 40° 判为角点。角点一律保留为
   G0 尖角 —— 不这样，字母转折、三角树尖、花瓣瓣尖会被圆化成糊边。
2. 角点之间单独拟合：每段先按弧长重采样、Gaussian 低通（默认 sigma 0.10mm，抹掉
   1–2 像素的小鼓包），再用 Schneider 算法（Graphics Gems，"An Algorithm for
   Automatically Fitting Digitized Curves"）拟合，误差容差默认 0.03mm。
3. 平滑闭合环（"O" 的碗、蒸汽卷）没有角点时，在最尖点和对半点各切一刀，
   切点用中心差分切线，接缝两侧切线完全一致（G1），不出折角。
4. 输出后自检：原折线点到新曲线的最大/平均距离、面积相对变化、段数递减比。

用法
----
  python src/tools/svg_curve.py --in 图.svg --out 图_curve.svg --tol 0.03

  # 顺带出一张"前/后"对照图（mm 坐标裁切，zoom 为放大倍数）
  python src/tools/svg_curve.py --in 图.svg --out 图_curve.svg \
      --compare-png 对照.png --crop 18,18,42,42 --zoom 6
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree
from shapely.geometry import Polygon

NUM = re.compile(r"[MLZmlz]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


# --------------------------------------------------------------------------- #
# 1. 解析 / 输出 SVG
# --------------------------------------------------------------------------- #

def parse_svg(path: Path):
    text = path.read_text(encoding="utf-8")
    m = re.search(r'width="([\d.]+)mm"', text)
    size = float(m.group(1)) if m else None
    paths = []
    for pm in re.finditer(r"<path\s+d=\"([^\"]*)\"", text):
        d = pm.group(1)
        rings, cur, pair = [], [], []
        for tok in NUM.findall(d):
            if tok in "MLml":
                continue
            if tok in "Zz":
                if len(cur) >= 3:
                    rings.append(np.asarray(cur, dtype=float))
                cur, pair = [], []
                continue
            pair.append(float(tok))
            if len(pair) == 2:
                cur.append(pair)
                pair = []
        if len(cur) >= 3:
            rings.append(np.asarray(cur, dtype=float))
        paths.append(rings)
    return size, paths


def fmt(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def path_d(rings_segs) -> str:
    parts = []
    for segs in rings_segs:
        p0 = segs[0][0]
        out = [f"M {fmt(p0[0])},{fmt(p0[1])}"]
        for (a, c1, c2, b) in segs:
            out.append(f"C {fmt(c1[0])},{fmt(c1[1])} {fmt(c2[0])},{fmt(c2[1])} {fmt(b[0])},{fmt(b[1])}")
        out.append("Z")
        parts.append(" ".join(out))
    return " ".join(parts)


def write_svg(size_mm: float, descs: list[str], out_path: Path, title: str):
    body = "\n".join(f'  <path d="{d}" />' for d in descs)
    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{fmt(size_mm)}mm" height="{fmt(size_mm)}mm"
     viewBox="0 0 {fmt(size_mm)} {fmt(size_mm)}">
  <title>{title}</title>
  <rect width="{fmt(size_mm)}" height="{fmt(size_mm)}" fill="#ffffff" />
  <g fill="#000000" fill-rule="evenodd" stroke="none">
{body}
  </g>
</svg>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg, encoding="utf-8")


# --------------------------------------------------------------------------- #
# 2. 几何小工具
# --------------------------------------------------------------------------- #

def arc_index(pts: np.ndarray) -> np.ndarray:
    d = np.linalg.norm(np.diff(pts, axis=0), axis=1, keepdims=True)
    return np.concatenate([[0.0], np.cumsum(d.ravel())])


def turn_angles(pts: np.ndarray, win_mm: float) -> np.ndarray:
    """闭合环每点的转角（rad）。窗口按弧长取，抗像素抖动。"""
    n = len(pts)
    s = arc_index(pts)
    per = s[-1] + float(np.linalg.norm(pts[0] - pts[-1]))
    ang = np.zeros(n)
    for i in range(n):
        lo, hi = i, i
        k = 0
        while k < n - 1:
            j = (i - 1 - k) % n
            d = s[i] - s[j] if j < i else s[i] + per - s[j]
            if d > win_mm:
                break
            lo, k = j, k + 1
        k = 0
        while k < n - 1:
            j = (i + 1 + k) % n
            d = s[j] - s[i] if j > i else s[j] + per - s[i]
            if d > win_mm:
                break
            hi, k = j, k + 1
        a = pts[lo] - pts[i]
        b = pts[hi] - pts[i]
        na, nb = np.linalg.norm(a), np.linalg.norm(b)
        if na < 1e-12 or nb < 1e-12 or lo == hi:
            continue
        cosv = max(-1.0, min(1.0, float(np.dot(a, b) / (na * nb))))
        ang[i] = math.pi - math.acos(cosv)
    return ang


def split_chunks(n: int, ang: np.ndarray, deg: float):
    corners = [i for i in range(n) if ang[i] >= math.radians(deg)]
    seam = False
    if not corners:
        i0 = int(np.argmax(ang))
        corners = sorted({i0, (i0 + n // 2) % n})
        seam = True
    chunks = []
    for k, c in enumerate(corners):
        nxt = corners[(k + 1) % len(corners)]
        if nxt <= c:
            nxt += n
        chunks.append([i % n for i in range(c, nxt + 1)])
    return chunks, seam


def chunk_points(pts, idx, resample_mm, sigma_mm):
    """取点 → 按弧长重采样 → 内部点 Gaussian 低通（端点=角点，原样钉死）。"""
    p = pts[idx]
    s = arc_index(p)
    L = float(s[-1])
    if L <= 1e-9:
        return p
    step = resample_mm if L > resample_mm * 2 else L / max(len(p) - 1, 1)
    u = np.append(np.arange(0, L, step), L)
    q = np.stack([np.interp(u, s, p[:, 0]), np.interp(u, s, p[:, 1])], axis=1)
    if sigma_mm > 0 and len(q) > 4:
        sig = sigma_mm / step
        if sig >= 0.5:
            r = max(1, int(3 * sig))
            kk = np.exp(-0.5 * (np.arange(-r, r + 1) / sig) ** 2)
            kk /= kk.sum()
            pad = np.pad(q, ((r, r), (0, 0)), mode="edge")
            sm = np.stack([np.convolve(pad[:, j], kk, mode="valid") for j in (0, 1)], axis=1)
            sm[0], sm[-1] = q[0], q[-1]
            q = sm
    return q


# --------------------------------------------------------------------------- #
# 3. Schneider 曲线拟合（Graphics Gems 简化版）
# --------------------------------------------------------------------------- #

def _bez(seg, u):
    p0, p1, p2, p3 = seg
    u = np.asarray(u, dtype=float)[:, None]
    v = 1 - u
    return (v ** 3) * p0 + 3 * (v ** 2) * u * p1 + 3 * v * (u ** 2) * p2 + (u ** 3) * p3


def _chord_param(pts):
    d = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    u = np.concatenate([[0.0], np.cumsum(d)])
    return u / u[-1] if u[-1] > 0 else np.linspace(0, 1, len(pts))


def _unit(v, fallback=(1.0, 0.0)):
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else np.asarray(fallback, dtype=float)


def _generate_bezier(pts, u, t1, t2):
    b0 = (1 - u) ** 3
    b1 = 3 * u * (1 - u) ** 2
    b2 = 3 * (u ** 2) * (1 - u)
    b3 = u ** 3
    t1 = np.asarray(t1, dtype=float).reshape(2)
    t2 = np.asarray(t2, dtype=float).reshape(2)
    P = b1[:, None] * t1
    Q = b2[:, None] * t2
    resid = pts - np.outer(b0 + b1, pts[0]) - np.outer(b2 + b3, pts[-1])
    C = np.array([[np.sum(P * P), np.sum(P * Q)],
                  [np.sum(P * Q), np.sum(Q * Q)]])
    X = np.array([np.sum(P * resid), np.sum(Q * resid)])
    det = C[0, 0] * C[1, 1] - C[0, 1] * C[1, 0]
    chord = float(np.linalg.norm(pts[-1] - pts[0]))
    if abs(det) < 1e-14:
        al = ar = chord / 3.0
    else:
        al = (X[0] * C[1, 1] - X[1] * C[0, 1]) / det
        ar = (X[1] * C[0, 0] - X[0] * C[1, 0]) / det
    if al < 1e-6 or ar < 1e-6 or al > 3 * chord + 1e-9 or ar > 3 * chord + 1e-9:
        al = ar = chord / 3.0
    return np.array([pts[0], pts[0] + t1 * al, pts[-1] + t2 * ar, pts[-1]])


def _sq_err(pts, seg, u):
    d = _bez(seg, u) - pts
    return np.einsum("ij,ij->i", d, d)


def _reparam(pts, seg, u):
    p0, p1, p2, p3 = seg
    q1 = 3 * (p1 - p0)
    q2 = 3 * (p2 - p1)
    q3 = 3 * (p3 - p2)
    uu = u[:, None]
    Q = ((1 - uu) ** 2) * q1 + 2 * (1 - uu) * uu * q2 + (uu ** 2) * q3
    Q1 = 2 * (1 - uu) * (q2 - q1) + 2 * uu * (q3 - q2)
    d = _bez(seg, u) - pts
    num = np.einsum("ij,ij->i", d, Q)
    den = np.einsum("ij,ij->i", Q, Q) + np.einsum("ij,ij->i", d, Q1)
    out = u.copy()
    ok = np.abs(den) > 1e-12
    out[ok] = u[ok] - num[ok] / den[ok]
    return np.clip(out, 0.0, 1.0)


def fit_cubic(pts, t1, t2, tol, depth=0):
    """t1 = 起点前向切线，t2 = 终点后向切线（两者都是指向曲线内的方向约定同 Graphics Gems）。"""
    if len(pts) < 2:
        return []
    if len(pts) == 2:
        d = pts[1] - pts[0]
        return [(pts[0], pts[0] + d / 3.0, pts[0] + 2 * d / 3.0, pts[1])]
    u = _chord_param(pts)
    seg = _generate_bezier(pts, u, t1, t2)
    err = _sq_err(pts, seg, u)
    i_max = int(np.argmax(err))
    if err[i_max] <= tol * tol or depth > 16:
        return [seg]
    if err[i_max] <= (tol * 4.0) ** 2:
        for _ in range(4):
            u = _reparam(pts, seg, u)
            seg = _generate_bezier(pts, u, t1, t2)
            err = _sq_err(pts, seg, u)
            i_max = int(np.argmax(err))
            if err[i_max] <= tol * tol:
                return [seg]
    i_max = max(1, min(len(pts) - 1, i_max))
    center = _unit(pts[i_max - 1] - pts[i_max + 1])          # 后向
    left = fit_cubic(pts[:i_max + 1], t1, center, tol, depth + 1)
    right = fit_cubic(pts[i_max:], -center, t2, tol, depth + 1)
    return left + right


# --------------------------------------------------------------------------- #
# 4. 单环：折线 → 贝塞尔
# --------------------------------------------------------------------------- #

def ring_to_beziers(pts: np.ndarray, tol: float, deg: float, win_mm: float,
                    sigma_mm: float, resample_mm: float):
    # 本仓库的 ring 都是 Z 闭合（末点与首点是相邻两点，不重复），按闭合环处理
    if float(np.linalg.norm(pts[0] - pts[-1])) < 1e-9:
        pts = pts[:-1]
    closed = True
    n = len(pts)
    if n < 3:
        return [], True

    ang = turn_angles(pts, win_mm)
    chunks, seam = split_chunks(n, ang, deg)

    def central(i, forward=True):
        v = pts[(i + 1) % n] - pts[(i - 1) % n]
        return _unit(v) if forward else _unit(-v)

    segs = []
    for idx in chunks:
        q = chunk_points(pts, idx, resample_mm, sigma_mm)
        if len(q) < 2:
            continue
        if len(q) == 2:
            d = q[1] - q[0]
            segs.append((q[0], q[0] + d / 3.0, q[0] + 2 * d / 3.0, q[1]))
            continue
        if seam:                                  # 平滑接缝：两侧共用中心差分切线 → G1
            t1 = central(idx[0], forward=True)
            t2 = central(idx[-1], forward=False)
        else:                                     # 角点：单侧切线 → 保留 G0 尖角
            t1 = _unit(q[min(3, len(q) - 1)] - q[0])
            t2 = _unit(q[max(-4, -len(q))] - q[-1])
        segs.extend(fit_cubic(q, t1, t2, tol, 0))

    if closed and segs:                           # Z 闭合：首尾必落在同一点（角点处已保证）
        a, b = segs[-1][3], segs[0][0]
        if float(np.linalg.norm(a - b)) > 1e-9:
            segs.append((a, (a + b) / 2, (a + b) / 2, b))
    return segs, closed


# --------------------------------------------------------------------------- #
# 5. 自检：偏差 / 面积 / 段数
# --------------------------------------------------------------------------- #

def flatten(segs, step_mm: float = 0.02):
    out = [segs[0][0]]
    for seg in segs:
        L = float(np.linalg.norm(seg[3] - seg[0])) + float(np.linalg.norm(seg[1] - seg[0])) \
            + float(np.linalg.norm(seg[2] - seg[1])) + float(np.linalg.norm(seg[3] - seg[2]))
        m = max(2, int(math.ceil(L / step_mm)))
        out.append(_bez(seg, np.linspace(0, 1, m + 1)[1:]))
    return np.vstack(out)


def ring_deviation(orig: np.ndarray, segs) -> dict:
    fl = flatten(segs)
    tree = cKDTree(fl)
    dist, _ = tree.query(orig)
    if len(orig) < 4 or len(fl) < 4:
        return {"max_mm": round(float(dist.max()), 4), "mean_mm": round(float(dist.mean()), 4),
                "area_rel": None}
    pa = Polygon(orig).buffer(0).area
    pb = Polygon(fl).buffer(0).area
    return {"max_mm": round(float(dist.max()), 4), "mean_mm": round(float(dist.mean()), 4),
            "area_rel": round(float(abs(pb - pa) / pa), 5) if pa > 0 else None}


# --------------------------------------------------------------------------- #
# 6. 对照图（前/后）
# --------------------------------------------------------------------------- #

def render_crop(rings, crop_mm, px_per_mm, ss=4):
    """按嵌套深度填色（偶=黑、奇=白孔），只渲染裁切区域。"""
    (x0, y0, x1, y1) = crop_mm
    w = int(round((x1 - x0) * px_per_mm))
    h = int(round((y1 - y0) * px_per_mm))
    scale = px_per_mm * ss
    img = Image.new("L", (w * ss, h * ss), 255)
    d = ImageDraw.Draw(img)
    nets = [Polygon(r).buffer(0) for r in rings]
    order = sorted(nets, key=lambda g: g.area, reverse=True)
    nodes = []
    for i, g in enumerate(order):
        rp = g.representative_point()
        depth = sum(1 for j in range(i) if order[j].contains(rp))
        nodes.append((depth, g))
    for depth, g in sorted(nodes, key=lambda t: t[0]):
        d.polygon([((x - x0) * scale, (y - y0) * scale) for x, y in g.exterior.coords],
                  fill=0 if depth % 2 == 0 else 255)
    return img.resize((w, h), Image.LANCZOS)


def compare_png(old_rings, new_rings, crop_mm, zoom, out_path: Path, label_b: str):
    px_per_mm = 40.0 * zoom
    a = render_crop(old_rings, crop_mm, px_per_mm)
    b = render_crop(new_rings, crop_mm, px_per_mm)
    w, h = a.size
    canvas = Image.new("L", (w * 2 + 30, h + 46), 255)
    canvas.paste(a, (0, 46))
    canvas.paste(b, (w + 30, 46))
    dr = ImageDraw.Draw(canvas)
    dr.text((8, 16), "BEFORE  polyline", fill=0)
    dr.text((w + 38, 16), label_b, fill=0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    return canvas.size


# --------------------------------------------------------------------------- #
# 7. 主流程
# --------------------------------------------------------------------------- #

def main():
    ap = argparse.ArgumentParser(description="折线 SVG → 贝塞尔 SVG（保尖角）")
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tol", type=float, default=0.03, help="拟合误差容差 mm")
    ap.add_argument("--corner-deg", type=float, default=40.0, help="判为角点的转角阈值")
    ap.add_argument("--corner-win", type=float, default=0.25, help="转角测量的弧长窗口 mm")
    ap.add_argument("--sigma", type=float, default=0.10, help="低通 sigma mm（设 0 关闭）")
    ap.add_argument("--resample", type=float, default=0.03, help="重采样步长 mm")
    ap.add_argument("--report")
    ap.add_argument("--compare-png")
    ap.add_argument("--crop", default=None, help="x0,y0,x1,y1（mm）")
    ap.add_argument("--zoom", type=float, default=4.0)
    args = ap.parse_args()

    size, paths = parse_svg(Path(args.inp))
    if size is None:
        raise SystemExit("读不到 SVG 的 mm 宽度")

    new_descs, stats, flat_new = [], [], []
    l_old = l_new = 0
    for rings in paths:
        segs_all = []
        for ring in rings:
            segs, _ = ring_to_beziers(ring, args.tol, args.corner_deg,
                                      args.corner_win, args.sigma, args.resample)
            if not segs:
                segs = [(ring[0], ring[0], ring[-1], ring[-1])]
            stats.append(ring_deviation(ring, segs))
            flat_new.append(flatten(segs, 0.005))
            l_old += len(ring)
            l_new += len(segs)
            segs_all.append(segs)
        new_descs.append(path_d(segs_all))

    write_svg(size, new_descs, Path(args.out), "折线→贝塞尔（保尖角）")

    devs = [s["max_mm"] for s in stats]
    rep = {
        "src": args.inp, "out": args.out, "tol_mm": args.tol,
        "corner_deg": args.corner_deg, "sigma_mm": args.sigma,
        "rings": len(stats), "points_before": l_old, "segments_after": l_new,
        "ratio": round(l_old / max(l_new, 1), 1),
        "dev_max_mm": max(devs) if devs else None,
        "dev_mean_mm": round(float(np.mean(devs)), 4) if devs else None,
        "dev_over_tol": sum(1 for d in devs if d > args.tol * 1.6),
        "area_rel_max": max((s["area_rel"] or 0.0) for s in stats),
    }
    print(f"环 {rep['rings']}：{l_old} 点 → {l_new} 段贝塞尔（1:{rep['ratio']}）")
    print(f"偏差 max {rep['dev_max_mm']}mm / 环均 {rep['dev_mean_mm']}mm，"
          f"超容差环 {rep['dev_over_tol']}，面积最大变化 {rep['area_rel_max']:.4%}")
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.compare_png:
        if not args.crop:
            raise SystemExit("--compare-png 需要 --crop x0,y0,x1,y1")
        crop = tuple(float(v) for v in args.crop.split(","))
        old_rings = [r for rings in paths for r in rings]
        label = f"AFTER  bezier  tol {args.tol:g}mm  sigma {args.sigma:g}mm"
        sz = compare_png(old_rings, flat_new, crop, args.zoom, Path(args.compare_png), label)
        print("compare", args.compare_png, sz)

    print("saved", args.out)


if __name__ == "__main__":
    main()
