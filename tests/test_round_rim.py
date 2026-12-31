"""圆底件判据：图案外接圆到圆边的留白等距且等于 --round-rim。

背景：首版圆底按「图案方框」缩放，只保上下不超，对角方向顶到圆边，
实物上就是文案贴着切边（2026-12-06 客户退回的那版）。这里锁住两条：
  1) 外接圆（不是方框）决定缩放；
  2) 成品圆直径 = --size，不靠图案方框反推。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent
PY = REPO / ".venv" / "Scripts" / "python.exe"
PIPELINE = REPO / "src" / "stamp_pipeline.py"

SIZE, RIM = 90.0, 8.0


def _run(out_dir: Path) -> dict:
    src = out_dir.parent / "framed.png"
    image = Image.new("L", (1200, 1200), 255)
    draw = ImageDraw.Draw(image)
    draw.ellipse((50, 50, 1150, 1150), outline=0, width=40)
    draw.rectangle((285, 365, 915, 835), outline=0, width=60)
    draw.line((400, 705, 800, 495), fill=0, width=70)
    image.save(src)
    cmd = [str(PY), str(PIPELINE), "--input", str(src), "--out", str(out_dir),
           "--thr", "128", "--size", f"{SIZE:g}", "--relief", "2.5", "--relief-mode", "raise",
           "--frame-mode", "ignore", "--round-rim", f"{RIM:g}",
           "--engine", "scad", "--no-preview", "--no-index",
           "--print-dir", str(out_dir / "print")]
    p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    assert p.returncode == 0, (p.stdout or "")[-1500:] + (p.stderr or "")[-1500:]
    return json.loads((out_dir / "report.json").read_text(encoding="utf-8"))


def _art_radius(stl: Path) -> float:
    """浮雕顶面顶点到中心的最大距离 = 图案外接圆半径。"""
    m = trimesh.load(str(stl), force="mesh")
    v = m.vertices
    top = v[v[:, 2] > v[:, 2].max() - 0.4]
    return float(np.hypot(top[:, 0], top[:, 1]).max())


def main() -> int:
    fails = []
    gap = None
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "round"
        rep = _run(out)
        base = out / "print" / "jobs" / "round" / "base.stl"
        if not base.is_file():
            cands = list((out / "print").rglob("base.stl"))
            base = cands[0] if cands else base
        if not base.is_file():
            fails.append(f"没找到底模 STL: {base}")
        else:
            gap = SIZE / 2 - _art_radius(base)

    if rep.get("round_rim_mm") != RIM:
        fails.append(f"report.round_rim_mm={rep.get('round_rim_mm')} 应为 {RIM}")
    if abs(float(rep.get("art_diameter_mm") or 0) - (SIZE - 2 * RIM)) > 1e-6:
        fails.append(f"report.art_diameter_mm={rep.get('art_diameter_mm')} 应为 {SIZE - 2 * RIM}")
    if rep.get("frame", {}).get("reason") != "frame_mode_ignore":
        fails.append(f"frame.reason={rep.get('frame', {}).get('reason')} 应为 frame_mode_ignore")
    if gap is not None and abs(gap - RIM) > 0.35:
        fails.append(f"圆边留白实测 {gap:.2f}mm，应为 {RIM:g}±0.35")
    inner = rep.get("cutter", {}).get("inner_size_mm") or [0, 0]
    if abs(max(inner) - SIZE) > 0.3:
        fails.append(f"内腔 {inner} 应为 φ{SIZE:g}")

    for f in fails:
        print("FAIL:", f)
    print(f"PASS: 圆底留白 {gap:.2f}mm、φ{SIZE:g} 圆、外接圆缩放" if not fails else "PASS: -")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
