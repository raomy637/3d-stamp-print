"""位图矢量化（potrace）判据：直边真直、正圆真圆、面积不变。

背景：骨架重绘（cap_stroke_width / raster_to_svg --cap-mm）会把直角做成圆头、
直边做成波浪。这里用合成图锁死"直线就是直线"。
"""
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

import stamp_pipeline as sp  # noqa: E402

MM_PER_PX = 0.02          # 200px = 4mm


def _mask_square(n=400, lo=100, hi=300):
    m = np.zeros((n, n), bool)
    m[lo:hi, lo:hi] = True
    return m


def _mask_circle(n=400, r=90, c=200):
    yy, xx = np.mgrid[0:n, 0:n]
    return (xx - c) ** 2 + (yy - c) ** 2 <= r ** 2


def _outer_ring(geom):
    polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
    p = max(polys, key=lambda g: g.area)
    return np.asarray(p.exterior.coords)


def _edge_angles(pts):
    d = np.diff(pts, axis=0)
    d = d[np.linalg.norm(d, axis=1) > 1e-6]
    a = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180.0
    return a


def test_square_edges_stay_straight():
    """正方形跑完矢量化仍是 4 条直边：所有边方向落在 0/90° 附近，无中间斜向碎段。"""
    g = sp.mask_to_geometry_potrace(_mask_square(), MM_PER_PX)
    pts = _outer_ring(g)
    ang = _edge_angles(pts)
    # 允许 ∓0.6° 的量化误差；落在轴附近的边必须占绝大多数
    near_axis = (np.minimum(np.abs(ang - 0.0), np.abs(ang - 90.0)) < 0.6).mean()
    assert near_axis > 0.97, f"直边占比过低：{near_axis:.3f}（仍旧被做弯）"

    # 面积保真（几何是像素坐标）：200×200px = 40000px²
    assert abs(g.area - 40000.0) / 40000.0 < 0.02, f"面积漂移 {g.area:.1f}px²"


def test_square_corners_are_sharp():
    """角点不被磨圆：外环点数少（直线带过），且转折集中在 4 个 90° 角。"""
    g = sp.mask_to_geometry_potrace(_mask_square(), MM_PER_PX)
    pts = _outer_ring(g)
    assert len(pts) <= 12, f"直角被拆成 {len(pts)} 段，说明拐角被磨圆"

    ang = _edge_angles(pts)
    turns = np.abs(np.diff(np.sort(np.unique(np.round(ang, 1)))))
    assert turns.size == 0 or turns.max() > 45.0, "没检测到 90° 级转折，角点可能被抹平"


def test_circle_stays_smooth():
    """正圆保持圆润：径向起伏的局部极值极少（描边引擎同一张图是 263 个，potrace 6 个）。"""
    from scipy.signal import find_peaks
    g = sp.mask_to_geometry_potrace(_mask_circle(), MM_PER_PX)
    pts = _outer_ring(g)
    r = np.linalg.norm(pts - pts.mean(axis=0), axis=1)

    extrema = find_peaks(r)[0].size + find_peaks(-r)[0].size
    assert extrema <= 10, f"径向极值 {extrema} 个，圆被做出疙瘩"
    assert len(pts) <= 450, f"{len(pts)} 个点，比描边引擎还密，等于没平滑"
    exp = np.pi * r.mean() ** 2
    assert abs(g.area - exp) / exp < 0.03, f"面积 {g.area:.0f} vs 期望 {exp:.0f}px²"


def test_hole_survives():
    """孔洞层级：方环内挖方孔，输出必须带 1 个内环。"""
    m = _mask_square()
    m[170:230, 170:230] = False
    g = sp.mask_to_geometry_potrace(m, MM_PER_PX)
    polys = list(g.geoms) if g.geom_type == "MultiPolygon" else [g]
    assert any(len(p.interiors) == 1 for p in polys), "孔洞丢了"


if __name__ == "__main__":
    for fn in (test_square_edges_stay_straight, test_square_corners_are_sharp,
               test_circle_stays_smooth, test_hole_survives):
        fn()
        print("PASS", fn.__name__)
