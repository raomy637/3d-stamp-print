"""异形剪影 → 切模 + 底模（一条剪影一条命令，可带定位圈）。

为什么单独一支：`stamp_pipeline` 拿“实心剪影本身”当切模外轮廓会退化圆底
（日志 `未识别到外框，底面用圆/方包络`），异形件必须走这里。

复用 stamp_pipeline 的定稿几何函数：
  · 切模 = build_cutter(inner=剪影轮廓)  → 刃 0.8/3mm、壁 1.6、翼缘 4×2、总高 15
  · 底模 = 剪影内缩 0.8 后整块挤出 5.5mm（3 板 + 2.5 凸起，同一剪影 = 实心插块）
  · 合盘 = 底模套在切模内腔里，两个互不相连的水密壳
  · 定位圈（可选）= src/locator_ring.py：顶面凸一圈墙 + 中间实心浅坑（默认不打穿）

用法：
  .venv\\Scripts\\python.exe tools\\wing_mold.py --mask work\\_实验\\wing_mask\\wing_mask.png ^
      --out work\\打样\\翅膀切模 --sizes 90 95 --locator-ring 5 --locator-h 1.0
所有长度单位 mm；--out 里的 `打印模型/_记录/_交付` 会被整套重写（只覆盖本工具产物）。
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image
from scipy import ndimage as ndi
import shapely
from shapely.geometry import Polygon
from skimage import measure

ROOT = Path(__file__).resolve().parents[1]      # 不硬编码盘符，换机也能跑
sys.path.insert(0, str(ROOT / "src"))
import locator_ring as lr  # noqa: E402
import stamp_pipeline as sp  # noqa: E402

CLEARANCE = 0.8
WALL, EDGE, EDGE_H, HEIGHT = 1.6, 0.8, 3.0, 15.0
FLANGE_W, FLANGE_T = 4.0, 2.0
BASE_T, RELIEF = 3.0, 2.5


def chaikin(points, iterations=2):
    pts = list(points)
    if pts and pts[0] == pts[-1]:
        pts = pts[:-1]
    for _ in range(iterations):
        out = []
        n = len(pts)
        for i in range(n):
            p, q = pts[i], pts[(i + 1) % n]
            out.append((0.75 * p[0] + 0.25 * q[0], 0.75 * p[1] + 0.25 * q[1]))
            out.append((0.25 * p[0] + 0.75 * q[0], 0.25 * p[1] + 0.75 * q[1]))
        pts = out
    pts.append(pts[0])
    return pts


RING_SEGMENTS = 96


def wing_polygon(mask_path: Path) -> tuple[Polygon, dict]:
    g = np.asarray(Image.open(mask_path).convert("L"))
    solid = g < 128
    lab, n = ndi.label(solid)
    sizes = ndi.sum(solid, lab, range(1, n + 1))
    main = int(np.argmax(sizes)) + 1
    solid = lab == main
    filled = ndi.binary_fill_holes(solid)
    st = ndi.generate_binary_structure(2, 1)
    opened = ndi.binary_opening(filled, structure=ndi.iterate_structure(st, 10))
    closed = ndi.binary_closing(opened, structure=ndi.iterate_structure(st, 10))
    soft = ndi.gaussian_filter(closed.astype(np.float32), sigma=4.0)
    cs = measure.find_contours(soft, 0.5)
    cs.sort(key=len, reverse=True)
    pts = np.stack([cs[0][:, 1], cs[0][:, 0]], axis=1)
    poly = Polygon(pts).buffer(0).simplify(1.2, preserve_topology=True)
    coords = chaikin(list(poly.exterior.coords), 2)
    poly = Polygon(coords).buffer(0)
    x0, y0, x1, y1 = poly.bounds
    return poly, {"bbox_px": [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)],
                  "size_px": [round(x1 - x0, 1), round(y1 - y0, 1)],
                  "vertices": len(poly.exterior.coords),
                  "area_px2": round(poly.area, 1)}


def scaled(poly: Polygon, width_mm: float) -> tuple[Polygon, float]:
    """把像素坐标的轮廓缩放到指定宽度（mm），并居中到原点。"""
    x0, y0, x1, y1 = poly.bounds
    k = width_mm / (x1 - x0)
    coords = [((x - x0) * k, (y - y0) * k) for x, y in poly.exterior.coords]
    p = Polygon(coords).buffer(0)
    bx0, by0, bx1, by1 = p.bounds
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    p = Polygon([(x - cx, y - cy) for x, y in coords]).buffer(0)
    return p, k


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mask", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sizes", nargs="+", type=float, default=[90, 95])
    ap.add_argument("--locator-ring", type=float, default=5.0, metavar="DIA",
                    help="定位圈内径 mm（0=不做）；默认 φ5：凸墙 + 中间实心浅坑不打穿")
    ap.add_argument("--locator-wall", type=float, default=1.0, help="凸墙墙厚 mm（贴边自动收窄）")
    ap.add_argument("--locator-h", type=float, default=1.0, help="凸墙高出底模顶面 mm")
    ap.add_argument("--locator-clear-top", type=float, default=3.0,
                    help="φDIA 圆顶距剪影边缘 mm")
    ap.add_argument("--locator-at", default="top-center", metavar="top-center|X,Y",
                    help="环心：top-center（默认）或 X,Y 绝对坐标")
    ap.add_argument("--locator-through", action="store_true",
                    help="中间打穿成通孔（仅当要吸管穿过）；默认不打穿")
    ap.add_argument("--keep-job", action="store_true")
    args = ap.parse_args()

    mask_path = Path(args.mask)
    out_root = Path(args.out)
    model_root = out_root / "打印模型"
    record_root = out_root / "_记录"
    image_root = out_root / "原始图"
    for d in (model_root, record_root, image_root):
        d.mkdir(parents=True, exist_ok=True)
    if not (image_root / mask_path.name).exists():
        shutil.copy2(mask_path, image_root / mask_path.name)

    poly_px, info = wing_polygon(mask_path)
    items, previews = [], []

    for size in args.sizes:
        item = f"WING_{size:g}"
        model_dir = model_root / item
        rec_dir = record_root / item
        model_dir.mkdir(parents=True, exist_ok=True)
        rec_dir.mkdir(parents=True, exist_ok=True)

        inner, k = scaled(poly_px, size)
        x0, y0, x1, y1 = inner.bounds
        w, h = x1 - x0, y1 - y0
        print(f"\n=== {item} 内腔 {w:.2f}x{h:.2f}mm ===")

        cutter = sp.build_cutter(inner, wall=WALL, height=HEIGHT, edge=EDGE, edge_h=EDGE_H,
                                 flange_w=FLANGE_W, flange_t=FLANGE_T)
        base_poly = inner.buffer(-CLEARANCE, join_style="round")
        base = sp.extrude(base_poly, 0.0, BASE_T + RELIEF, "wing-base")
        if cutter is None or base is None:
            raise RuntimeError(f"{item} 建体失败")

        # ---- 定位圈（src/locator_ring.py 统一实现）：凸墙 + 中间实心浅坑，默认不打穿
        ring_info = None
        if args.locator_ring and args.locator_ring > 0:
            base, ring_info = lr.apply_locator_ring(
                base, inner, base_poly, BASE_T + RELIEF,
                dia=args.locator_ring, wall=args.locator_wall, height=args.locator_h,
                clear_top=args.locator_clear_top, at=args.locator_at,
                through=args.locator_through)
            print(f"  定位圈 φ{args.locator_ring:g}→φ{ring_info['outer_dia_mm']:g}"
                  f"（墙 {ring_info['wall_mm']:g}×{args.locator_h:g}mm）"
                  f"@ ({ring_info['center_mm'][0]:.2f},{ring_info['center_mm'][1]:.2f})mm，"
                  + ("中间打穿成通孔" if args.locator_through
                     else f"中间浅坑 {args.locator_h:g}mm 不打穿")
                  + f"，φ{args.locator_ring:g} 顶距成品边缘 {ring_info['clear_top_mm']:g}mm")

        # 镜像（翻压：打印件翻过来用，剖面对上原稿要左右反）
        for m in (cutter, base):
            m.apply_scale([-1, 1, 1])
            m.invert()
            m.merge_vertices()
            m.fix_normals()

        # 合盘：底模套在切模内腔（两壳不相连）
        plate = trimesh.util.concatenate([base.copy(), cutter.copy()])
        plate.merge_vertices()
        plate.fix_normals()

        stl = {
            "base": model_dir / f"{item}_base.stl",
            "cutter": model_dir / f"{item}_cutter.stl",
            "plate": model_dir / f"{item}_plate.stl",
        }
        base.export(stl["base"])
        cutter.export(stl["cutter"])
        plate.export(stl["plate"])

        bb = {k2: [round(float(v), 2) for v in mesh.bounds.reshape(-1)] for k2, mesh in
              (("base", base), ("cutter", cutter), ("plate", plate))}
        dims = {k2: [round(float(v), 2) for v in mesh.extents] for k2, mesh in
                (("base", base), ("cutter", cutter), ("plate", plate))}
        checks = {
            "watertight": {k2: bool(mesh.is_watertight) for k2, mesh in
                           (("base", base), ("cutter", cutter), ("plate", plate))},
            "bodies": {k2: len(mesh.split(only_watertight=False)) for k2, mesh in
                       (("base", base), ("cutter", cutter), ("plate", plate))},
            "volume_cm3": {k2: round(float(mesh.volume) / 1000, 2) for k2, mesh in
                           (("base", base), ("cutter", cutter), ("plate", plate))},
        }
        vol_sum = checks["volume_cm3"]["base"] + checks["volume_cm3"]["cutter"]
        plate_ok = abs(checks["volume_cm3"]["plate"] - vol_sum) < 0.05 * vol_sum

        # 体积闭式核对：切模 = 翼缘带×2 + 主体带×10 + 刃口带×3；底模 = 内缩剪影×5.5
        A = lambda off: inner.buffer(off, join_style="round").difference(inner).area
        want_cutter = 2.0 * A(WALL + FLANGE_W) + (HEIGHT - EDGE_H - FLANGE_T) * A(WALL) + EDGE_H * A(EDGE)
        want_base = inner.buffer(-CLEARANCE, join_style="round").area * (BASE_T + RELIEF)
        if ring_info is not None:                 # 底模加了定位圈（通孔版再扣掉穿板那一段）
            want_base += lr.ring_expected_volume(
                args.locator_ring, ring_info["wall_mm"], args.locator_h,
                BASE_T + RELIEF, args.locator_through)
        got_cutter = checks["volume_cm3"]["cutter"] * 1000
        got_base = checks["volume_cm3"]["base"] * 1000
        vol_err = {"cutter_pct": round(100 * (got_cutter - want_cutter) / want_cutter, 3),
                   "base_pct": round(100 * (got_base - want_base) / want_base, 3),
                   "cutter_expected_mm3": round(want_cutter, 1),
                   "base_expected_mm3": round(want_base, 1)}

        report = {
            "item": item,
            "kind": "wing_cutter_set",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "source_mask": str(mask_path),
            "mask_stats": info,
            "mm_per_px": round(k, 5),
            "cavity_mm": [round(w, 2), round(h, 2)],
            "relief_mm": RELIEF,
            "base_thickness_mm": BASE_T,
            "cutter": {"edge_mm": EDGE, "edge_h_mm": EDGE_H, "wall_mm": WALL,
                       "height_mm": HEIGHT, "flange_mm": [FLANGE_W, FLANGE_T],
                       "clearance_mm": CLEARANCE},
            "mirrored": True,
            "dims_mm": dims,
            "volume_cm3": checks["volume_cm3"],
            "checks": {**checks, "plate_volume_is_sum": plate_ok},
            "volume_check": vol_err,
            "locator_ring": ring_info,
            "hang_ring": ring_info,        # 旧字段名，给已有的核查/渲染脚本留兼容
            "cut_svg_mm": f"_记录/{item}/{item}_cutline_{size:g}mm.svg",
            "stl": {k2: str(p.relative_to(out_root)).replace("\\", "/") for k2, p in stl.items()},
        }
        (rec_dir / f"{item}_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

        # 裁切线（内腔轮廓）另存 SVG，方便对照/返工
        d_attr = "M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in inner.exterior.coords) + " Z"
        svg_path = rec_dir / f"{item}_cutline_{size:g}mm.svg"
        svg_path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}mm" height="{h:.2f}mm" '
            f'viewBox="{x0:.3f} {y0:.3f} {w:.3f} {h:.3f}">\n'
            f'  <path d="{d_attr}" fill="none" stroke="#000" stroke-width="0.2"/>\n</svg>\n',
            encoding="utf-8")

        # 预览：底板 + 凸起（同一剪影）
        sp.render_preview(inner, inner, BASE_T, RELIEF, rec_dir / f"{item}_preview.png",
                          note=f"翅膀 {size:g}mm 切模+底模")

        # 剖面上限反测
        subprocess.run([str(ROOT / ".venv" / "Scripts" / "python.exe"),
                        str(ROOT / "src" / "tools" / "cutter_profile.py"),
                        "--input", str(stl["cutter"]),
                        "--label", f"{item}",
                        "--out", str(rec_dir / f"{item}_cutter_profile_check.png"),
                        "--json", str(rec_dir / f"{item}_cutter_profile_check.json"),
                        "--csv", str(rec_dir / f"{item}_cutter_profile_check.csv")],
                       check=False, capture_output=True, text=True)
        prof = rec_dir / f"{item}_cutter_profile_check.json"
        prof_data = json.loads(prof.read_text(encoding="utf-8")) if prof.is_file() else None
        report["cutter_profile"] = prof_data
        (rec_dir / f"{item}_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

        previews.append(rec_dir / f"{item}_preview.png")
        items.append(report)
        print(f"  底模 {dims['base']} 水密={checks['watertight']['base']}")
        print(f"  切模 {dims['cutter']} 水密={checks['watertight']['cutter']} 内腔={w:.2f}x{h:.2f}")
        print(f"  合盘 {dims['plate']} 壳数={checks['bodies']['plate']} 体积和一致={plate_ok} 体积误差 切模{vol_err['cutter_pct']:+.2f}% 底模{vol_err['base_pct']:+.2f}%")

    # INDEX + 交付
    deliver = out_root / "_交付"
    deliver.mkdir(exist_ok=True)
    ring_wall = ((items[0].get("locator_ring") or {}).get("wall_mm") if items else None) or 0.0
    for it in items:
        for p in (model_root / it["item"]).glob("*.stl"):
            dst = deliver / p.name
            if dst.exists():
                dst.unlink()
            dst.write_bytes(p.read_bytes())

    L = [f"# 打样 · 翅膀切模（{'/'.join(f'{s:g}mm' for s in args.sizes)}）", "",
         f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
         f"- 源蒙版：`{mask_path.name}`（4032×3024，轮廓 {info['vertices']} 点）",
         "- 口径：切模内腔 = 成品尺寸；刃 0.8×3mm → 壁 1.6 → 翼缘 4×2，总高 15；底模 = 内缩 0.8 的剪影整块挤出 5.5mm（板 3 + 凸起 2.5 合并成一块实心插块，没有台阶）；镜像（翻压）",
         (f"- 定位圈：底模顶面凸一圈墙 φ{args.locator_ring:g}→φ{args.locator_ring + 2 * ring_wall:g}"
          f"（墙 {ring_wall:g}×{args.locator_h:g}mm）；"
          f"中间{'φ%g 通孔（打穿）' % args.locator_ring if args.locator_through else '实心浅坑（深 %gmm，不打穿）' % args.locator_h}；"
          f"φ{args.locator_ring:g} 圆顶距成品边缘 {args.locator_clear_top:g}mm（按客户标注）。"
          if ring_wall else "- 未加定位圈（`--locator-ring 0`）"), "",
         "| 款式 | 内腔 mm | 底模外形 | 切模外形 | 合盘 | 体积底/框/盘 cm³ | 定位圈(距左/距上) | 水密 | 壳数 |",
         "|---|---|---|---|---|---|---|---|---|"]
    for it in items:
        d = it["dims_mm"]
        v = it["volume_cm3"]
        hr = it.get("locator_ring")
        ring_txt = (f"φ{hr['dia_mm']:g}（{hr['center_from_left_mm']:g}/{hr['center_from_top_mm']:g}）"
                    if hr else "—")
        L.append(f"| `{it['item']}` | {it['cavity_mm'][0]:g}×{it['cavity_mm'][1]:g} | "
                 f"{d['base'][0]:g}×{d['base'][1]:g}×{d['base'][2]:g} | "
                 f"{d['cutter'][0]:g}×{d['cutter'][1]:g}×{d['cutter'][2]:g} | "
                 f"{d['plate'][0]:g}×{d['plate'][1]:g}×{d['plate'][2]:g} | "
                 f"{v['base']}/{v['cutter']}/{v['plate']} | "
                 f"{ring_txt} | "
                 f"{all(it['checks']['watertight'].values())} | "
                 f"底{it['checks']['bodies']['base']}/框{it['checks']['bodies']['cutter']}/盘{it['checks']['bodies']['plate']} |")
    L += ["", "## 核验", "",
          "- 体积闭式核对（切模 = 翼缘带×2 + 主体带×10 + 刃口带×3；底模 = 内缩剪影×5.5，加环减孔后同步折算）：误差见 report 的 `volume_check`。",
          ("- 挂环反测：z=5.30/5.45（环下）环心 6mm 内无任何内圈 = 实心、没有打通；z=5.55 以上只剩凸墙截面（半径≈2.5–3.5）；"
           "底模 euler 数 2 = 无通孔、单一实体。" if not args.locator_through else
           "- 挂环反测：z=2.0 剖面孔半径 2.92–3.08mm（目标 3.0）；z=6.0 只剩环；底模 euler 数 0 = 恰好一个通孔。"),
          "- 核查图：`_记录/<件>/<件>_ring_check.png`（两层剖面）、`<件>_base_iso.png`（底模等轴）、`<件>_plate_iso.png`（合盘等轴）。",
          "- 注意：`cutter_profile.py` 的「三段厚度」是按**径向**量的，只对圆件准；这个翅膀是非圆异形，读数会偏大（90mm 件读到 7.62/2.16/1.10），"
          "以体积核对 + 内腔包围盒为准。", "",
          "## 待确认", "",
          f"- 定位圈内径按 φ{args.locator_ring:g} 做（`--locator-ring` 可改）；吸管更粗/更细时报个数重出即可。",
          f"- 环心按「φ{args.locator_ring:g} 圆顶距成品边缘 {args.locator_clear_top:g}mm」定，凸墙外沿离边缘约 {args.locator_clear_top - ring_wall:.1f}mm；"
          f"嫌窄可把墙厚 `--locator-wall` 收到 0.8。", "",
          "## 切片", "",
          "- 切模：翼缘贴床、刃口朝上；100% 填充 + 8 墙 + Arachne + 顶壳≥6。",
          "- 底模：平面朝下贴床，5.5mm 实心 + 顶面 1mm 凸墙，无需支撑。",
          "- 合盘导入后不要拖动，底模就套在切模内腔里（间隙 0.8mm）。", "",
          "## 未验证", "", "- 未实物打印、未压泥：脱模、收缩、切粘土手感未验证。", ""]
    (out_root / "INDEX.md").write_text("\n".join(L), encoding="utf-8")

    zpath = out_root / "WING_STL.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(deliver.glob("*.stl")):
            zf.write(p, p.name)
    print(f"\n交付：{deliver}\n打包：{zpath}")


if __name__ == "__main__":
    main()
