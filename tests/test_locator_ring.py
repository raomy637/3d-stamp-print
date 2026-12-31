"""定位圈（src/locator_ring.py）回归：凸墙 + 中间实心浅坑（不打穿）为默认口径。

背景：2026-12-09 客户拿绿色打印实物件指出「我不是要空心的」——要的是底模顶面
**凸一圈墙 + 中间实心浅坑**（粘土压进去有定位台阶），不是环内 φ5 打穿的通孔。
本测试锁住 5 件事：
  1) annulus_mesh 是水密环体、euler=0、体积与闭式一致（96 边形，误差 <0.1%）；
  2) place_ring 定位：φ内径圆的**上沿**距成品轮廓 clear_top（默认 3.0）；
  3) 默认（盲坑）不打穿：体积增量 = 环带×高，整件水密、单一实体、euler=2（无通孔）；
  4) through=True 才打穿：体积增量再扣掉穿透底模的那段圆柱，euler=0；
  5) 贴边时自动收窄墙厚并回报 wall_narrowed（不悄悄出件失败）。

用法：.venv\\Scripts\\python.exe tests\\test_locator_ring.py
"""
import math
import sys
from pathlib import Path

import trimesh
from shapely.geometry import Polygon

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

import locator_ring as lr  # noqa: E402

BASE_T, RELIEF = 3.0, 2.5
BASE_TOP = BASE_T + RELIEF          # 底模顶面 z = 5.5
CLEAR = 0.8

DIA, WALL, H, CLEAR_TOP = 5.0, 1.0, 1.0, 3.0


def _square(cavity_w=90.0, cavity_h=45.0):
    cav = Polygon([(0, 0), (cavity_w, 0), (cavity_w, cavity_h), (0, cavity_h)])
    base_poly = cav.buffer(-CLEAR, join_style="round")
    return cav, base_poly


def main() -> int:
    fails = []

    # ---- 1) 环体本身 ----
    m = lr.annulus_mesh(0.0, 0.0, 2.5, 3.5, 5.0, 6.0, segments=96)
    if not m.is_watertight:
        fails.append("annulus: 环体不水密")
    if m.euler_number != 0:
        fails.append(f"annulus: euler={m.euler_number} 应为 0（一个贯通的环）")
    want = math.pi * (3.5 ** 2 - 2.5 ** 2) * 1.0
    err = abs(m.volume - want) / want
    if err > 1e-3:
        fails.append(f"annulus: 体积 {m.volume:.3f} 与闭式 {want:.3f} 差 {err*100:.3f}%")

    # ---- 2) 定位 ----
    cav, base_poly = _square()
    cx, cy, wall_used = lr.place_ring(cav, base_poly, DIA, WALL, CLEAR_TOP)
    want_cx = 45.0                                  # 顶边中心线
    want_cy = 0.0 + CLEAR_TOP + DIA / 2.0           # 圆上沿距顶边 3.0
    if abs(cx - want_cx) > 1e-6 or abs(cy - want_cy) > 1e-6:
        fails.append(f"place_ring: 环心 ({cx:.3f},{cy:.3f}) 应为 ({want_cx:.3f},{want_cy:.3f})")
    if abs(wall_used - WALL) > 1e-9:
        fails.append(f"place_ring: 放得下时墙厚应保持 {WALL}，实际 {wall_used}")

    # ---- 3) 默认：凸墙 + 实心浅坑，不打穿 ----
    base = trimesh.creation.extrude_polygon(base_poly, BASE_T + RELIEF)
    blind, info = lr.apply_locator_ring(base, cav, base_poly, BASE_TOP,
                                        dia=DIA, wall=WALL, height=H, clear_top=CLEAR_TOP)
    d_blind = blind.volume - base.volume
    want_blind = lr.ring_expected_volume(DIA, WALL, H, BASE_TOP, through=False)
    if abs(d_blind - want_blind) / want_blind > 5e-3:
        fails.append(f"盲坑: 体积增量 {d_blind:.3f} 应 ≈ {want_blind:.3f}"
                     f"（{(d_blind-want_blind)/want_blind*100:+.2f}%）")
    if not blind.is_watertight:
        fails.append("盲坑: 件不水密")
    if len(blind.split(only_watertight=False)) != 1:
        fails.append(f"盲坑: 应单一实体，实际 {len(blind.split(only_watertight=False))} 个")
    if blind.euler_number != 2:
        fails.append(f"盲坑: euler={blind.euler_number} 应为 2（无通孔）")
    if info["through"] or info["pit_depth_mm"] is None:
        fails.append("盲坑: report 里 through/pit_depth 写错了")
    if abs(info["pit_depth_mm"] - H) > 1e-9:
        fails.append(f"盲坑: 坑深应 {H}，实际 {info['pit_depth_mm']}")
    if abs(blind.bounds[1][2] - (BASE_TOP + H)) > 1e-6:
        fails.append(f"盲坑: 顶面高度应 {BASE_TOP + H}，实际 {blind.bounds[1][2]:.3f}")

    # ---- 4) 显式通孔：才打穿 ----
    base2 = trimesh.creation.extrude_polygon(base_poly, BASE_T + RELIEF)
    thru, info_t = lr.apply_locator_ring(base2, cav, base_poly, BASE_TOP,
                                         dia=DIA, wall=WALL, height=H, clear_top=CLEAR_TOP,
                                         through=True)
    d_thru = thru.volume - base2.volume
    want_thru = lr.ring_expected_volume(DIA, WALL, H, BASE_TOP, through=True)
    if abs(d_thru - want_thru) / abs(want_thru) > 5e-3:
        fails.append(f"通孔: 体积增量 {d_thru:.3f} 应 ≈ {want_thru:.3f}"
                     f"（{(d_thru-want_thru)/want_thru*100:+.2f}%）")
    if thru.euler_number != 0:
        fails.append(f"通孔: euler={thru.euler_number} 应为 0（恰好一个贯穿孔）")
    if not info_t["through"]:
        fails.append("通孔: report 里 through 没置上")

    # ---- 5) 贴边自动收窄 ----
    narrow = Polygon([(0, 0), (8.0, 0), (8.0, 40), (0, 40)])   # 窄条：半宽 3.2，只够 0.7 墙
    narrow_base = narrow.buffer(-CLEAR, join_style="round")
    try:
        _, _, w_n = lr.place_ring(narrow, narrow_base, DIA, WALL, CLEAR_TOP)
        if w_n >= WALL:
            fails.append(f"收窄: 窄条应把墙厚收到 <{WALL}，实际 {w_n}")
        if w_n < 0.6 - 1e-9:
            fails.append(f"收窄: 墙厚 {w_n} 跌破 0.6 下限")
    except ValueError as exc:
        fails.append(f"收窄: 窄条应能放下收窄后的环，实际报错 {exc}")
    # 真放不下时必须明确报错，不能静默出个坏件
    try:
        tiny = Polygon([(0, 0), (5.0, 0), (5.0, 5.0), (0, 5.0)])
        lr.place_ring(tiny, tiny.buffer(-0.4, join_style="round"), DIA, WALL, CLEAR_TOP)
        fails.append("收窄: 5×5 的件放不下 φ5 环，应抛 ValueError")
    except ValueError:
        pass

    # ---- 6) 流水线接线：--locator-ring 生效到成品高度与 report ----
    import json
    import subprocess
    import tempfile

    from PIL import Image, ImageDraw

    test_dir = tempfile.TemporaryDirectory(prefix="locator_ring_")
    tmp = Path(test_dir.name)
    src = tmp / "frame.png"
    im = Image.new("L", (1200, 1200), 255)
    ImageDraw.Draw(im).rectangle([200, 200, 1000, 1000], outline=0, width=160)
    im.save(src)
    out = tmp / "run"
    py = REPO / ".venv" / "Scripts" / "python.exe"
    cmd = [str(py), str(REPO / "src" / "stamp_pipeline.py"),
           "--input", str(src), "--out", str(out), "--size", "90", "--thr", "128",
           "--locator-ring", "5", "--locator-h", "1.0", "--locator-clear-top", "3.0",
           "--no-cutter", "--no-index", "--print-dir", str(tmp / "print")]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    rep_path = out / "report.json"
    if proc.returncode != 0 or not rep_path.is_file():
        fails.append(f"pipeline: 退出码 {proc.returncode}，report 未生成；尾段日志："
                     f"{(proc.stderr or proc.stdout)[-400:]}")
    else:
        rep = json.loads(rep_path.read_text(encoding="utf-8"))
        lr_rep = rep.get("locator_ring") or {}
        if abs(lr_rep.get("dia_mm", 0) - DIA) > 1e-6:
            fails.append(f"pipeline: report.locator_ring.dia_mm={lr_rep.get('dia_mm')} 应为 {DIA}")
        if lr_rep.get("through") or abs(lr_rep.get("pit_depth_mm", 0) - H) > 1e-9:
            fails.append("pipeline: 默认应为盲坑（through=False、坑深=墙高）")
        if abs(lr_rep.get("center_from_top_mm", 0) - (CLEAR_TOP + DIA / 2.0)) > 0.05:
            fails.append(f"pipeline: 环心距顶 {lr_rep.get('center_from_top_mm')} 应为 {CLEAR_TOP + DIA / 2.0}")
        want_h = float(rep.get("bbox_mm", [0, 0, 0])[2])
        flat_h = float(rep.get("base_thickness", 0)) + float(rep.get("relief", 0))
        if abs(want_h - (flat_h + H)) > 0.05:
            fails.append(f"pipeline: 成品总高 {want_h:.2f} 应为 底模 {flat_h:.2f} + 墙高 {H}")
        if not rep.get("watertight"):
            fails.append("pipeline: 成品不水密")

    test_dir.cleanup()
    for f in fails:
        print("FAIL:", f)
    print("PASS: 环体水密 euler=0・定位 3.0・默认盲坑 euler=2 体积闭式・"
          "通孔 euler=0 扣孔体积・贴边收窄" if not fails else "PASS: -")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
