"""切模剖面判据：薄刃 + 厚身 + 厚唇边，且内腔绝不随壁厚变化。

2026-12 定稿剖面：刃 0.8（最上 3mm）→ 主体 1.6 → 翼缘 4.0 宽 × 2.0 厚，总高 15。
铁律：改厚度只往外长，inner 不动（底模只由内腔决定，换壁厚不必重出底模）。

跑法：python tests\\test_cutter_profile.py
"""
import math
import sys
import traceback
from pathlib import Path

from shapely.geometry import Point

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "src" / "tools"))

import stamp_pipeline as sp            # noqa: E402
import cutter_profile as cp            # noqa: E402

R = 50.0                               # 内腔半径 → 直径 100
TOL = 0.12                             # 切片离散带来的读数偏差（实测 +0.04~0.11）
_CACHE = {}


def _cutter(wall=1.6):
    if wall not in _CACHE:
        inner = Point(0, 0).buffer(R, quad_segs=64)
        m = sp.build_cutter(inner, wall=wall, height=15.0, edge=0.8, edge_h=3.0,
                            flange_w=4.0, flange_t=2.0, edge_mode="vertical")
        assert m is not None, "build_cutter 返回 None"
        _CACHE[wall] = m
    return _CACHE[wall]


def test_watertight():
    assert _cutter().is_watertight


def test_inner_cavity_untouched():
    """内腔 = inner 原样，切出来的面团尺寸不变。"""
    ic = cp.inner_contour(_cutter(), 8.0)
    assert len(ic) > 100
    for axis in (0, 1):
        span = ic[:, axis].max() - ic[:, axis].min()
        assert abs(span - 2 * R) < 0.05, f"内腔跨度 {span:.2f} ≠ {2 * R}"


def test_thickness_by_height():
    for z, want in ((1.0, 5.6), (8.0, 1.6), (13.5, 0.8)):
        got = cp.thickness_at(_cutter(), z)
        assert abs(got - want) <= TOL, f"z={z} 厚 {got:.2f} ≠ {want}"


def test_step_at_top_of_wall():
    """台阶落在 z=12（height - edge_h），上薄下厚，三段单调。"""
    _m = _cutter()
    st = cp.steps(*cp.profile(_m), zmax=float(_m.extents[2]))
    assert len(st) == 3, f"应三段，实得 {len(st)}: {st}"
    (_, _, t_flange), (z2, _, t_wall), (z4, _, t_edge) = st
    assert abs(z2 - 2.0) < 0.3 and abs(z4 - 12.0) < 0.3, f"台阶位置 {z2:.2f}/{z4:.2f}"
    assert t_flange > t_wall > t_edge, f"{t_flange}/{t_wall}/{t_edge}"
    assert st[-1][1] <= 15.0 + 1e-6, f'末段越界 {st[-1][1]}'


def test_volume_matches_analytic():
    """体积对得上解析式（同轴圆环相加），差 <3%。"""
    ring = lambda ro: math.pi * (ro ** 2 - R ** 2)   # noqa: E731
    v = ring(R + 5.6) * 2 + ring(R + 1.6) * 10 + ring(R + 0.8) * 3
    got = _cutter().volume
    assert abs(got - v) / v < 0.03, f"体积 {got / 1000:.2f}cm³ vs 解析 {v / 1000:.2f}cm³"


def test_wall_change_never_moves_cavity():
    """铁律：wall 1.0 → 1.6 只往外长，内腔不变，体积变大。"""
    a, b = _cutter(1.0), _cutter(1.6)
    for m in (a, b):
        ic = cp.inner_contour(m, 8.0)
        span = ic[:, 0].max() - ic[:, 0].min()
        assert abs(span - 2 * R) < 0.05, f"内腔被壁厚带着动了：{span:.2f}"
    assert a.volume < b.volume


def test_measure_reports_inner_bbox(tmp=None):
    """measure() 的 inner_bbox 是内腔包围盒（不含 4mm 翼缘）。"""
    import tempfile
    p = Path(tmp or tempfile.mkdtemp()) / "c.stl"
    _cutter().export(p)
    r = cp.measure(str(p))
    assert r["watertight"] is True
    assert abs(r["inner_bbox_mm"][0] - 2 * R) < 0.2, f"inner_bbox {r['inner_bbox_mm']}"
    assert abs(r["max_outer_mm"] - 2 * (R + 5.6)) < 0.5, f"外径 {r['max_outer_mm']}"


if __name__ == "__main__":
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_")]
    bad = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS  {name}")
        except Exception as e:  # noqa: BLE001
            bad += 1
            print(f"FAIL  {name}: {e}")
            traceback.print_exc()
    print(f"\n{len(tests) - bad}/{len(tests)} 通过")
    sys.exit(1 if bad else 0)
