"""Per-card override check: three cards, card 2 gets its own 可用宽 = 55mm.

Runs the multi batch through core.batch.run_multi (the same entry the GUI and the
CLI use), then reports status / font size / base size / measured ink box for each
piece. ASCII-only source so the print PC's console code page can never mangle it.

Usage:
    python tools\\card_override_test.py [--root D:\\HA1\\pj1_card] [--openscad <path>]
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

SRC = Path(r"D:\opencode\3D-stamp-print\text-stamp\src")

TEXTS = ["amber", "the fork family", "The Hanson family"]


def stl_stats(path: Path, base_top_z: float = 5.6):
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 80)[0]
    off = 84
    lo = [1e9, 1e9, 1e9]
    hi = [-1e9, -1e9, -1e9]
    for _ in range(n):
        for k in range(3):
            x, y, z = struct.unpack_from("<3f", data, off + 12 + k * 12)
            for i, v in enumerate((x, y, z)):
                lo[i] = min(lo[i], v)
                hi[i] = max(hi[i], v)
        off += 50
    return [round(hi[i] - lo[i], 3) for i in range(3)], n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC))
    ap.add_argument("--root", default=r"D:\HA1\pj1_card")
    ap.add_argument("--openscad", default="")
    args = ap.parse_args(argv)

    sys.path.insert(0, args.src)
    from stampgen.config import AppConfig
    from stampgen.core import batch as core_batch
    from stampgen.core import block

    cfg = AppConfig()
    if args.openscad:
        cfg.runtime.openscad_path = args.openscad

    cards = [block.CardSpec(text=t, lines=[t], area_w_mm=cfg.multi.area_w_mm,
                            area_h_mm=cfg.multi.area_h_mm,
                            line_gap_mm=cfg.multi.line_gap_mm) for t in TEXTS]
    cards[1].area_w_mm = 55.0  # 第 2 件单独放宽可用宽

    outdir = Path(args.root) / "out"
    report = core_batch.run_multi(cfg, cards, outdir)
    print(f"total={report.total} generated={report.generated} skipped={report.skipped} "
          f"failed={report.failed} elapsed={report.elapsed:.1f}s")
    for r in report.results:
        stl = None
        if r.file_name:
            p = outdir / r.folder / r.file_name
            if p.exists():
                stl = stl_stats(p)
        print(f"#{r.index} {r.name!r} label={r.label} font={r.font_size_mm:.2f} "
              f"rows={r.line_count} area={cards[r.index - 1].area_w_mm:g}x"
              f"{cards[r.index - 1].area_h_mm:g} base={r.base_len_mm:g}x{r.base_width_mm:g} "
              f"pred={r.predicted_width_mm:.2f}x{r.predicted_height_mm:.2f} "
              f"meas={r.measured_width_mm}x{r.measured_height_mm} "
              f"stl={None if stl is None else stl[0]} tri={None if stl is None else stl[1]}")
    man = outdir / "json" / "manifest.json"
    if man.exists():
        data = json.loads(man.read_text(encoding="utf-8"))
        print("manifest cards:",
              [(it["name"], it["label"], it["font_size_mm"],
                [it["base_len_mm"], it["base_width_mm"]]) for it in data["items"]])
    print("DONE_EXIT_0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
