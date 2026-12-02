"""从切模 STL 反测真实壁厚剖面：三段厚度、台阶高度、内腔尺寸、体积。

用途：改 `build_cutter` 参数或换切片/网格路径后，不看 report 的「应为值」，
直接量件上「实际值」，防止参数写对、几何画错。

用法：
  python src/tools/cutter_profile.py --input cutter.stl --out profile.png --csv profile.csv
  python src/tools/cutter_profile.py --input a.stl b.stl --label 旧 新

量法（为什么不能直接排序取中位）：17 瓣、异形轮廓的半径起伏 ±3.4mm，远大于壁厚，
按半径排序取「下半 / 上半中位」会把「小角度外壁」和「大角度内壁」混在一起。
改成**按极角分箱**（默认 0.25°，箱内弧长 0.23mm，斜切误差 <0.03mm），
每箱里 max(r) - min(r) 就是该角度的壁厚，再取全环中位。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import trimesh


def slice_points(mesh: trimesh.Trimesh, z: float) -> np.ndarray:
    """水平面 z 与网格的交点（只用于量径向尺寸，不闭合多边形）。"""
    return slice_points_tagged(mesh, z)[0]


def slice_points_tagged(mesh: trimesh.Trimesh, z: float):
    """交点 + 该点的「内/外壁」标签。

    STL 里内腔壁与外墙在同一个 z 高度都有一圈点，只靠半径分不开（异形轮廓起伏
    大于壁厚）。用所在三角面的法向与径向的点积判归属：外墙朝外（>0）、
    内腔壁朝里（<0）。返回 (Nx2 点, N 布尔 is_outer)。
    """
    tri = mesh.triangles
    nrm = mesh.face_normals
    pts, outer = [], []
    for t, n in zip(tri, nrm):
        zs = t[:, 2]
        if zs.min() > z or zs.max() < z:
            continue
        p = []
        for i in range(3):
            P, Q = t[i], t[(i + 1) % 3]
            if (P[2] - z) * (Q[2] - z) < 0:
                f = (z - P[2]) / (Q[2] - P[2])
                p.append(P + f * (Q - P))
        if len(p) != 2:
            continue
        mid = (p[0] + p[1]) / 2.0
        rad = mid[:2] / (np.linalg.norm(mid[:2]) + 1e-12)
        is_outer = float(np.dot(n[:2], rad)) >= 0.0
        pts.extend(p)
        outer.extend([is_outer] * 2)
    if not pts:
        return np.zeros((0, 2)), np.zeros(0, bool)
    return np.asarray(pts)[:, :2], np.asarray(outer, bool)


def _auto_bins(ang: np.ndarray, cap: int = 1440, floor: int = 45) -> int:
    """按网格离散密度定分箱数：密网 1440 箱（0.25°/箱），粗网自动变粗。

    固定 1440 箱在稀疏网格上会让大部分箱只有 1 个点，量不出内外壁差（读出 0）。
    """
    s = np.sort(ang)
    gap = np.diff(s)
    gap = gap[gap > 1e-9]
    if gap.size == 0:
        return cap
    step = float(np.median(gap))
    return int(np.clip(180.0 / max(step, 1e-6), floor, cap))


def thickness_at(mesh: trimesh.Trimesh, z: float, bins: int | None = None) -> float:
    """z 高度处的壁厚（全环中位，mm）：同一角度上 外墙半径 − 内壁半径。"""
    P, is_out = slice_points_tagged(mesh, z)
    if len(P) < 8 or is_out.all() or (~is_out).all():
        return float("nan")
    r = np.linalg.norm(P, axis=1)
    ang = np.degrees(np.arctan2(P[:, 1], P[:, 0])) % 360
    n = bins or _auto_bins(ang)
    idx = np.minimum((ang / (360 / n)).astype(int), n - 1)
    th = []
    for b in np.unique(idx):
        sel = idx == b
        ro, ri = r[sel & is_out], r[sel & ~is_out]
        if ro.size and ri.size:
            th.append(float(ro.max() - ri.min()))
    return float(np.median(th)) if th else float("nan")


def profile(mesh: trimesh.Trimesh, dz: float = 0.25):
    zs = np.arange(dz / 2, mesh.extents[2], dz)
    ts = np.array([thickness_at(mesh, z) for z in zs])
    return zs, ts


def steps(zs: np.ndarray, ts: np.ndarray, min_run_mm: float = 0.6, zmax: float | None = None):
    """把剖面压成「厚度台阶」列表：[(z0, z1, 厚度中位)]，忽略 <min_run 的过渡区。"""
    out = []
    if len(zs) == 0:
        return out
    cur_z0, cur_t = float(zs[0]), float(ts[0])
    run = [float(ts[0])]
    for z, t in zip(zs[1:], ts[1:]):
        if abs(t - np.median(run)) > 0.15 * max(np.median(run), 0.5):
            if z - cur_z0 >= min_run_mm:
                out.append((cur_z0, float(z), float(np.median(run))))
            cur_z0, run = float(z), [float(t)]
        else:
            run.append(float(t))
    end = float(zs[-1] + (zs[1] - zs[0] if len(zs) > 1 else 0.0))
    if zmax is not None:
        end = min(end, float(zmax))
    out.append((cur_z0, end, float(np.median(run))))
    return [s for s in out if s[1] - s[0] >= min_run_mm]


def inner_contour(mesh: trimesh.Trimesh, z: float, bins: int | None = None) -> np.ndarray:
    """z 高度处内壁那一圈的点（每角度取内壁里半径最大的一点）。"""
    P, is_out = slice_points_tagged(mesh, z)
    if len(P) < 8 or (~is_out).sum() < 8:
        return np.zeros((0, 2))
    P, inner = P[~is_out], is_out[~is_out]
    r = np.linalg.norm(P, axis=1)
    ang = np.degrees(np.arctan2(P[:, 1], P[:, 0])) % 360
    n = bins or _auto_bins(ang)
    idx = np.minimum((ang / (360 / n)).astype(int), n - 1)
    keep = [np.where(idx == b)[0][np.argmax(r[idx == b])] for b in np.unique(idx)]
    return P[keep]


def measure(path: str):
    m = trimesh.load(path, force="mesh")
    if isinstance(m, trimesh.Scene):
        m = m.dump(concatenate=True)
    zs, ts = profile(m)
    zc = float(np.median([z for z in (0.5, 5.0, 10.0) if z < m.extents[2]]))
    P = slice_points(m, zc)
    rr = np.linalg.norm(P, axis=1) if len(P) else np.array([0.0])
    ic = inner_contour(m, zc)
    inner_bbox = ([round(float(ic[:, 0].max() - ic[:, 0].min()), 2),
                   round(float(ic[:, 1].max() - ic[:, 1].min()), 2)] if len(ic)
                  else [0.0, 0.0])
    return {
        "file": str(path),
        "watertight": bool(m.is_watertight),
        "volume_cm3": round(float(m.volume) / 1000.0, 2),
        "height_mm": round(float(m.extents[2]), 2),
        "max_outer_mm": round(float(max(m.extents[0], m.extents[1])), 2),
        "inner_bbox_mm": inner_bbox,
        "valley_dia_mm": round(float(rr.min()) * 2, 2),
        "steps": [{"z0": round(max(0.0, a), 2),
                   "z1": round(min(float(m.extents[2]), b), 2),
                   "thickness_mm": round(t, 2)}
                  for a, b, t in steps(zs, ts, zmax=float(m.extents[2]))],
    }


def plot(cases, out_png: str):
    from PIL import Image, ImageDraw, ImageFont
    try:
        F = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 16)
        F2 = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 13)
    except OSError:                       # 非 Windows / 无雅黑时退回默认字体
        F = F2 = ImageFont.load_default()

    W, H = 760, 520
    PAD_L, PAD_B, PAD_T, PAD_R = 70, 60, 40, 250
    z_max = max(m.extents[2] for _, m, _ in cases)
    t_max = max(np.nanmax(t) for _, _, t in cases) * 1.1
    img = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(img)

    def px(z, t):
        return (PAD_L + z / z_max * (W - PAD_L - PAD_R),
                H - PAD_B - t / t_max * (H - PAD_B - PAD_T))

    for z in range(0, int(z_max) + 1, max(1, int(z_max / 5))):
        x, y = px(z, 0)
        dr.line([x, y, x, px(0, t_max)[1]], fill=(235, 235, 235))
        dr.text((x - 6, y + 8), f"{z}", fill=(120, 120, 120), font=F2)
    for t in np.linspace(0, t_max, 5)[1:]:
        x, y = px(0, t)
        dr.line([x, y, px(z_max, 0)[0], y], fill=(235, 235, 235))
        dr.text((PAD_L - 34, y - 8), f"{t:.1f}", fill=(120, 120, 120), font=F2)
    dr.line([px(0, 0), px(z_max, 0)], fill="black")
    dr.text((PAD_L, H - PAD_B + 26), "高度 z（翼缘贴床，刃口在顶；翻过来刃口朝下）",
            fill=(90, 90, 90), font=F2)
    dr.text((12, PAD_T - 26), "壁厚 mm", fill=(90, 90, 90), font=F2)

    ly = PAD_T
    colors = [(30, 110, 180), (200, 90, 40), (60, 150, 90), (150, 70, 160)]
    for k, (label, m, ts) in enumerate(cases):
        col = colors[k % len(colors)]
        zs, _ = profile(m)
        run = []
        for z, t in zip(zs, ts):
            if np.isnan(t):
                if len(run) > 1:
                    dr.line([px(a, b) for a, b in run], fill=col, width=3)
                run = []
            else:
                run.append((z, t))
        if len(run) > 1:
            dr.line([px(a, b) for a, b in run], fill=col, width=3)
        dr.line([W - PAD_R + 20, ly + 6, W - PAD_R + 56, ly + 6], fill=col, width=3)
        dr.text((W - PAD_R + 64, ly - 3), label, fill=col, font=F2)
        ly += 26
        # 台阶数值直接标在曲线上，省得对表
        for a, b, t in steps(zs, ts, zmax=float(m.extents[2])):
            x, y = px((a + b) / 2, t)
            dr.text((x - 10, y - 16), f"{t:.2f}", fill=col, font=F2)

    img.save(out_png)
    return out_png


def main(argv=None):
    ap = argparse.ArgumentParser(description="从切模 STL 反测壁厚剖面")
    ap.add_argument("--input", nargs="+", required=True, help="cutter.stl，可多件对比")
    ap.add_argument("--label", nargs="*", default=None, help="每件的图例名，缺省用文件名")
    ap.add_argument("--out", default=None, help="剖面 PNG")
    ap.add_argument("--csv", default=None, help="台阶表 CSV")
    ap.add_argument("--json", default=None, help="完整结果 JSON")
    args = ap.parse_args(argv)

    cases, results = [], []
    for i, p in enumerate(args.input):
        r = measure(p)
        results.append(r)
        m = trimesh.load(p, force="mesh")
        zs, ts = profile(m)
        cases.append((args.label[i] if args.label and i < len(args.label) else Path(p).stem, m, ts))
        print(f"{Path(p).name}: 水密 {r['watertight']} · 体积 {r['volume_cm3']}cm³ · "
              f"内腔 {r['inner_bbox_mm']}mm · 最大外径 {r['max_outer_mm']}mm · "
              f"谷底内径 {r['valley_dia_mm']}mm")
        for s in r["steps"]:
            print(f"    z {s['z0']:5.2f}–{s['z1']:5.2f}  厚 {s['thickness_mm']:.2f}mm")

    if args.out:
        print("剖面图：", plot(cases, args.out))
    if args.csv:
        with open(args.csv, "w", encoding="utf-8") as f:
            f.write("file,z0,z1,thickness_mm\n")
            for r in results:
                for s in r["steps"]:
                    f.write(f"{Path(r['file']).name},{s['z0']},{s['z1']},{s['thickness_mm']}\n")
    if args.json:
        Path(args.json).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
