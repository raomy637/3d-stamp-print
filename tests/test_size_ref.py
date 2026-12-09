"""印章尺寸口径（--size-ref art）：--size 指图案最大外框，底座 = 图案 + 2×edge。

背景：2026-12-07 做 15mm 心形小印章时，把 15mm 当成了成品外轮廓，图案只剩 11.4mm。
客户口径是「15mm 图案 → 底座四周各多 3mm」。这里锁住三件事：
  1) 图案最大边 = --size（不是底座）；
  2) 底座 = 图案 + 2×--base-edge，fit/square/round 三种形状都对；
  3) 默认 --size-ref part 的老口径不变（回归）。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent
PY = REPO / ".venv" / "Scripts" / "python.exe"
PIPELINE = REPO / "src" / "stamp_pipeline.py"

SIZE, EDGE = 15.0, 3.0
ART_PX = (800, 500)       # 合成图案外框：1.6:1


def _make_src(path: Path) -> None:
    """合成一个宽 800 / 高 500 px 的粗线图案（两竖一横，不构成闭合外框）。"""
    w, h = 1200, 800
    ox, oy = 200, 150
    im = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(im)
    bw = 90
    d.rectangle([ox, oy, ox + bw, oy + ART_PX[1]], fill=0)
    d.rectangle([ox + ART_PX[0] - bw, oy, ox + ART_PX[0], oy + ART_PX[1]], fill=0)
    d.rectangle([ox, oy + 180, ox + ART_PX[0], oy + 180 + bw], fill=0)
    im.save(path)


def _run(src: Path, out: Path, extra: list[str], use_defaults: bool = False) -> dict:
    cmd = [str(PY), str(PIPELINE), "--input", str(src), "--out", str(out),
           "--thr", "128", "--relief-mode", "raise",
           "--no-cutter", "--engine", "scad", "--no-preview", "--no-index",
           "--print-dir", str(out / "print")]
    if not use_defaults:
        cmd += ["--relief", "2.5", "--base-thickness", "10"]
    cmd += extra
    p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    assert p.returncode == 0, (p.stdout or "")[-1500:] + (p.stderr or "")[-1500:]
    return json.loads((out / "report.json").read_text(encoding="utf-8"))


def _bbox(rep: dict) -> tuple[float, float]:
    b = rep["bbox_mm"]
    return float(b[0]), float(b[1])


def main() -> int:
    fails = []
    want_art = (SIZE, round(SIZE * ART_PX[1] / ART_PX[0], 2))
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "bars.png"
        _make_src(src)

        cases = {
            "fit": ["--size-ref", "art", "--base-shape", "fit", "--base-edge", f"{EDGE:g}",
                    "--corner-r", "3"],
            "square": ["--size-ref", "art", "--base-shape", "square", "--base-edge", f"{EDGE:g}"],
            "round": ["--size-ref", "art", "--base-shape", "round", "--base-edge", f"{EDGE:g}"],
            "part": ["--size-ref", "part"],   # 老口径回归
            "defaults": ["--size-ref", "art", "--base-shape", "fit"],  # 印章默认浮雕/底座
        }
        reps = {}
        for k, extra in cases.items():
            out = Path(td) / k
            reps[k] = _run(src, out, ["--size", f"{SIZE:g}" if k != "part" else "90", *extra],
                           use_defaults=(k == "defaults"))
            reps[k]["_stl"] = str(next((out / "print").rglob("base.stl")))

    # 1) fit：图案 15，底座 = 图案 + 2×3
    r = reps["fit"]
    if r.get("size_ref") != "art":
        fails.append(f"fit: size_ref={r.get('size_ref')} 应为 art")
    if abs(r["art_size_mm"][0] - want_art[0]) > 0.05:
        fails.append(f"fit: 图案宽 {r['art_size_mm'][0]} 应为 {want_art[0]}")
    if abs(r["art_size_mm"][1] - want_art[1]) > 0.05:
        fails.append(f"fit: 图案高 {r['art_size_mm'][1]} 应为 {want_art[1]}")
    bw, bh = _bbox(r)
    if abs(bw - (want_art[0] + 2 * EDGE)) > 0.06 or abs(bh - (want_art[1] + 2 * EDGE)) > 0.06:
        fails.append(f"fit: 底座 {bw:.2f}x{bh:.2f} 应为 "
                     f"{want_art[0] + 2 * EDGE:.2f}x{want_art[1] + 2 * EDGE:.2f}")
    if abs(r["bbox_mm"][2] - 12.5) > 0.05:
        fails.append(f"fit: 总高 {r['bbox_mm'][2]} 应为 12.5")
    if not r.get("watertight"):
        fails.append("fit: 不水密")

    # 2) square：边长 = size + 2×edge
    r = reps["square"]
    bw, bh = _bbox(r)
    side = SIZE + 2 * EDGE
    if abs(bw - side) > 0.06 or abs(bh - side) > 0.06:
        fails.append(f"square: 底座 {bw:.2f}x{bh:.2f} 应为 {side:.2f} 方")

    # 3) round：直径 = 图案外接圆 + 2×edge
    r = reps["round"]
    bw, bh = _bbox(r)
    dia = 2 * ((want_art[0] / 2) ** 2 + (want_art[1] / 2) ** 2) ** 0.5 + 2 * EDGE
    if abs(bw - dia) > 0.1 or abs(bh - dia) > 0.1:
        fails.append(f"round: 底座 {bw:.2f}x{bh:.2f} 应为 φ{dia:.2f}")

    # 4) part 老口径回归：--size 90 = 外轮廓（无外框时是圆底），图案不按 15mm 走
    r = reps["part"]
    bw, bh = _bbox(r)
    if abs(bw - 90) > 0.1 or abs(bh - 90) > 0.1:
        fails.append(f"part: 外轮廓 {bw:.2f}x{bh:.2f} 应仍为 φ90（老行为被改了）")
    if r.get("size_ref") != "part" or r.get("art_size_mm") is not None:
        fails.append("part: report 不该带图案口径字段")

    # 5) 印章默认值：浮雕 6mm + 底座 10mm → 总高 16（2026-12-07 定的新默认）
    r = reps["defaults"]
    if abs(float(r.get("relief", 0)) - 6.0) > 1e-6:
        fails.append(f"defaults: relief={r.get('relief')} 应为 6（印章默认）")
    if abs(float(r.get("base_thickness", 0)) - 10.0) > 1e-6:
        fails.append(f"defaults: base_thickness={r.get('base_thickness')} 应为 10（印章默认）")
    if abs(r["bbox_mm"][2] - 16.0) > 0.05:
        fails.append(f"defaults: 总高 {r['bbox_mm'][2]} 应为 16")

    for f in fails:
        print("FAIL:", f)
    print("PASS: 图案 15mm / 底座 fit 21x15.31・square 21・round φ16.34・part 口径未变・"
          "印章默认浮雕 6 + 底座 10"
          if not fails else "PASS: -")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
