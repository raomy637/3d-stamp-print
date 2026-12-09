#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""定位圈（locator ring）：底模顶面凸一圈墙 + 中间实心浅坑，供粘土挂绳位定位。

客户口径（2026-12-09 定，客户实物件校准）：
  - 「要定位圈」= 凸墙 + 中间**实心浅坑（不打穿）**；只有明确要“吸管从孔里穿下去”才开 through；
  - 默认 内径 φ5、墙厚 1.0、墙高 1.0（高出底模顶面）；
  - 定位：φ内径圆的**上沿**距成品轮廓（切模内腔线）clear_top mm，默认 3.0；
  - 环必须整圈落在底模实心区内，贴边时自动收窄墙厚并回报实际值。

几何约定：底模顶面 z = base_top（一般 3.0 板 + 2.5 凸起 = 5.5）；环体嵌进顶面 embed mm
避免共面布尔；坑底 = base_top（即“不打穿”）。

自检：`ring_expected_volume()` 给闭式体积增量，供调用方核对（误差应 <0.5%）。
"""

from __future__ import annotations

import math

import numpy as np
import shapely
import trimesh
from shapely.geometry import LineString, Point

DEFAULTS = dict(dia=5.0, wall=1.0, height=1.0, clear_top=3.0, embed=0.5,
                through=False, segments=96, fit_margin=0.0)


# --------------------------------------------------------------------------- #
# 1. 几何
# --------------------------------------------------------------------------- #
def annulus_mesh(cx: float, cy: float, r_in: float, r_out: float,
                 z0: float, z1: float, segments: int = 96) -> trimesh.Trimesh:
    """圆环体（中心在 cx,cy，轴向 z）：四张面（外壁/内壁/上环/下环）拼成水密壳体。"""
    seg = max(12, int(segments))
    ang = np.linspace(0.0, 2.0 * math.pi, seg, endpoint=False)
    c, s = np.cos(ang), np.sin(ang)
    ib = np.stack([cx + r_in * c, cy + r_in * s, np.full(seg, z0)], axis=1)
    ob = np.stack([cx + r_out * c, cy + r_out * s, np.full(seg, z0)], axis=1)
    it = np.stack([cx + r_in * c, cy + r_in * s, np.full(seg, z1)], axis=1)
    ot = np.stack([cx + r_out * c, cy + r_out * s, np.full(seg, z1)], axis=1)
    v = np.vstack([ib, ob, it, ot])
    IB, OB, IT, OT = 0, seg, 2 * seg, 3 * seg

    f = []
    for k in range(seg):
        k1 = (k + 1) % seg
        f.append([IT + k, OT + k, OT + k1]); f.append([IT + k, OT + k1, IT + k1])   # 上环 +z
        f.append([IB + k, OB + k1, OB + k]); f.append([IB + k, IB + k1, OB + k1])   # 下环 -z
        f.append([OB + k, OB + k1, OT + k1]); f.append([OB + k, OT + k1, OT + k])   # 外壁 外法向
        f.append([IB + k, IT + k1, IB + k1]); f.append([IB + k, IT + k, IT + k1])   # 内壁 内法向

    m = trimesh.Trimesh(vertices=v, faces=np.asarray(f, dtype=np.int64), process=True)
    m.merge_vertices()
    m.fix_normals()
    return m


def _top_edge_y(poly, x: float, guess_y: float) -> float | None:
    """在 x 处的竖直线上找最靠上（y 最小）的轮廓交点。"""
    b = poly.bounds
    hits = poly.boundary.intersection(LineString([(x, b[1] - 20), (x, b[3] + 20)]))
    ys = [g.y for g in getattr(hits, "geoms", [hits]) if g.geom_type == "Point"]
    if ys:
        return min(ys)
    return None


# --------------------------------------------------------------------------- #
# 2. 定位
# --------------------------------------------------------------------------- #
def place_ring(cavity_poly, base_poly, dia: float = 5.0, wall: float = 1.0,
               clear_top: float = 3.0, at: str | None = None):
    """算环心：φdia 圆的上沿距成品轮廓 clear_top mm；贴边时自动收窄墙厚。

    返回 (cx, cy, wall_used)。位置放不下（连 0.6mm 墙都不行）时抛 ValueError。
    """
    r_in = dia / 2.0
    b = cavity_poly.bounds
    if at and at != "top-center":
        try:
            cx, cy = [float(v) for v in str(at).split(",")]
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"--locator-at 应为 top-center 或 X,Y：{at}") from exc
    else:
        cx = (b[0] + b[2]) / 2.0
        y_top = _top_edge_y(cavity_poly, cx, b[1])
        if y_top is None:
            raise ValueError("在中心竖线上找不到轮廓交点，改用 --locator-at X,Y 指定环心")
        cy = y_top + clear_top + r_in

    for w in (wall, 1.0, 0.9, 0.8, 0.7, 0.6):
        if w > wall:
            continue
        safe = base_poly.buffer(-(r_in + w), join_style="round")
        if not safe.is_empty and safe.contains(Point(cx, cy)):
            return cx, cy, w
    raise ValueError(f"φ{dia:g} 环在 ({cx:.1f},{cy:.1f}) 放不下（连 0.6mm 墙都贴边），请挪位置或减小内径")


# --------------------------------------------------------------------------- #
# 3. 上环
# --------------------------------------------------------------------------- #
def apply_locator_ring(base_mesh, cavity_poly, base_poly, base_top: float,
                       dia: float = 5.0, wall: float = 1.0, height: float = 1.0,
                       clear_top: float = 3.0, at: str | None = None,
                       through: bool = False, embed: float = 0.5,
                       segments: int = 96):
    """把定位圈并进底模，返回 (mesh, metrics)。base_top = 底模顶面 z。"""
    cx, cy, wall_used = place_ring(cavity_poly, base_poly, dia, wall, clear_top, at)
    r_in, r_out = dia / 2.0, dia / 2.0 + wall_used
    z0, z1 = base_top - max(embed, 0.2), base_top + height

    ring = annulus_mesh(cx, cy, r_in, r_out, z0, z1, segments)
    mesh = trimesh.boolean.union([base_mesh, ring], engine="manifold", check_volume=False)
    if through:
        cut = trimesh.creation.cylinder(radius=r_in, height=(z1 - (-0.5)) + 1.0,
                                        sections=segments)
        cut.apply_translation([cx, cy, (z1 + (-0.5)) / 2.0])
        mesh = trimesh.boolean.difference([mesh, cut], engine="manifold", check_volume=False)
    mesh.merge_vertices()
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.remove_unreferenced_vertices()
    mesh.fix_normals()

    metrics = dict(
        dia_mm=round(dia, 2),
        wall_mm=round(wall_used, 2),
        wall_narrowed=bool(wall_used < wall - 1e-9),
        outer_dia_mm=round(2 * r_out, 2),
        height_mm=round(height, 2),
        through=bool(through),
        pit_depth_mm=None if through else round(height, 2),
        embed_mm=round(max(embed, 0.2), 2),
        center_mm=[round(cx, 2), round(cy, 2)],
        center_from_left_mm=round(cx - cavity_poly.bounds[0], 2),
        center_from_top_mm=round(cy - cavity_poly.bounds[1], 2),
        clear_top_mm=round(float(Point(cx, cy).distance(cavity_poly.boundary)) - r_in, 2),
        ring_out_to_edge_mm=round(float(Point(cx, cy).distance(cavity_poly.boundary)) - r_out, 2),
    )
    return mesh, metrics


def ring_expected_volume(dia: float, wall: float, height: float,
                         base_top: float, through: bool = False,
                         embed: float = 0.5) -> float:
    """闭式体积增量（mm³）：环实体高出顶面的那一段（嵌进顶面部分与底模重合，不增量），
    通孔再扣掉穿透底模顶面以下的那一段。"""
    r_in, r_out = dia / 2.0, dia / 2.0 + wall
    ann = math.pi * (r_out ** 2 - r_in ** 2)
    vol = ann * height
    if through:
        vol -= math.pi * r_in ** 2 * base_top
    return vol
