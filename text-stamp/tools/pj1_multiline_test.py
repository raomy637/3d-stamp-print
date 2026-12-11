"""PJ1 real-run test for the multiline stamp batch (ASCII-only source, stdlib only).

Runs the freshly deployed dist\\v3.0.0\\stampgen-cli.exe over five card groups,
then measures every produced STL (bounding box + triangle count + blank band)
and reads back INDEX.md / manifest.json. Writes an ASCII report so the SSH log
never depends on the console code page.
"""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\HA1\pj1_test")
CLI = Path(r"D:\HA1\PJ1\dist\v3.0.0\stampgen-cli.exe")
OPENSCAD = Path(r"D:\HA1\PJ1\dist\v3.0.0\OpenSCAD\openscad.exe")

GROUPS = {
    1: "amber\n2026\n\nthe fork family\n2026\n\nMary Jane\n2026\n",
    2: "The Hanson\n||\nfamily\n\nAnna Bell\n2023\n",
    3: "Christopher\nJames\n\nMARGARET ROSE\n2026\n",
    4: "SUPERCALIFRAGILISTIC\n2026\n",
    5: "Leo\n2026\n\nAVA\n||\n2024\n\nWilliam Henry\nthe third\n2025\n\nZoe\n2026\n\nNOAH\n2019\n",
}

EXPECT = {
    1: "3 pieces, all generated (statuses recorded as-is)",
    2: "piece 1 = 3 rows with one blank row in the middle",
    3: "piece 2 = font shrunk",
    4: "overflow -> skipped, no STL produced",
    5: "5 pieces in the given order",
}


def stl_stats(path: Path, base_top_z: float = 5.6):
    data = path.read_bytes()
    if len(data) < 84:
        return None
    n = struct.unpack_from("<I", data, 80)[0]
    off = 84
    lo = [1e9, 1e9, 1e9]
    hi = [-1e9, -1e9, -1e9]
    ys_ink = []
    for _ in range(n):
        for k in range(3):
            x, y, z = struct.unpack_from("<3f", data, off + 12 + k * 12)
            for i, v in enumerate((x, y, z)):
                lo[i] = min(lo[i], v)
                hi[i] = max(hi[i], v)
            if z > base_top_z:
                ys_ink.append(y)
        off += 50
    band = ""
    if ys_ink:
        ylo, yhi = min(ys_ink), max(ys_ink)
        nb = max(1, int((yhi - ylo) / 0.5) + 1)
        hit = [0] * nb
        for y in ys_ink:
            hit[min(nb - 1, int((y - ylo) / 0.5))] += 1
        runs, cur = [], None
        for i, c in enumerate(hit):
            if c == 0:
                cur = [i, i] if cur is None else [cur[0], i]
            elif cur is not None:
                runs.append(cur)
                cur = None
        if cur is not None:
            runs.append(cur)
        runs = [r for r in runs if (r[1] - r[0] + 1) >= 2]
        band = ",".join(f"{a * 0.5:.1f}~{(b + 1) * 0.5:.1f}" for a, b in runs) or "none"
    return {
        "size": [round(hi[i] - lo[i], 3) for i in range(3)],
        "tri": n,
        "blank": band,
    }


def run_group(gid: int, text: str) -> dict:
    indir = ROOT / "in"
    indir.mkdir(parents=True, exist_ok=True)
    src = indir / f"g{gid}.txt"
    src.write_text(text, encoding="utf-8", newline="\n")
    outdir = ROOT / "out" / f"g{gid}"
    cmd = [str(CLI), "multi", "--cards", str(src), "--outdir", str(outdir)]
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, timeout=1800)
    info = {
        "gid": gid,
        "expect": EXPECT[gid],
        "exit": proc.returncode,
        "stdout_tail": (proc.stdout or "").strip().splitlines()[-8:],
        "stderr_tail": (proc.stderr or "").strip().splitlines()[-4:],
        "items": [],
    }
    man = outdir / "json" / "manifest.json"
    if man.exists():
        data = json.loads(man.read_text(encoding="utf-8"))
        info["summary"] = data.get("summary")
        for it in data.get("items", []):
            entry = {
                "index": it["index"],
                "name": it["name"],
                "status": it["status"],
                "label": it["label"],
                "font": it["font_size_mm"],
                "lines": it["line_count"],
                "text_lines": it["lines"],
                "base": [it["base_len_mm"], it["base_width_mm"]],
                "pred": [it["predicted_width_mm"], it["predicted_height_mm"]],
                "meas": [it["measured_width_mm"], it["measured_height_mm"]],
                "file": it["file_name"],
            }
            if it["file_name"]:
                stl = outdir / it["folder"] / it["file_name"]
                if stl.exists():
                    entry["stl"] = stl_stats(stl)
                    entry["stl_bytes"] = stl.stat().st_size
                else:
                    entry["stl"] = None
            info["items"].append(entry)
    else:
        info["summary"] = None
    info["tree"] = sorted(
        str(p.relative_to(outdir)).replace("\\", "/")
        for p in outdir.rglob("*")
        if p.is_file()
    ) if outdir.exists() else []
    return info


def main() -> int:
    if not CLI.exists():
        print(f"MISSING_CLI {CLI}")
        return 2
    print(f"CLI {CLI} exists, {CLI.stat().st_size} bytes")
    print(f"OPENSCAD {OPENSCAD} exists={OPENSCAD.exists()}")
    ver = subprocess.run([str(CLI), "--version"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    print("VERSION", (ver.stdout or "").strip())

    report = []
    for gid, text in GROUPS.items():
        info = run_group(gid, text)
        report.append(info)
        print("")
        print(f"=== GROUP {gid} exit={info['exit']} expect: {info['expect']}")
        if info.get("summary"):
            s = info["summary"]
            print(f"  summary total={s['total']} generated={s['generated']} "
                  f"skipped={s['skipped']} failed={s['failed']} elapsed={s['elapsed_sec']}s")
        for it in info["items"]:
            stl = it.get("stl")
            stl_txt = (f"STL {stl['size'][0]}x{stl['size'][1]}x{stl['size'][2]} tri={stl['tri']} "
                       f"blank={stl['blank']} bytes={it.get('stl_bytes')}") if stl else "STL none"
            meas = it["meas"]
            meas_txt = f"{meas[0]}x{meas[1]}" if meas[0] is not None else "-"
            print(f"  #{it['index']} {it['name']!r} sheet={it['label']} font={it['font']} "
                  f"rows={it['lines']} lines={it['text_lines']} base={it['base']} "
                  f"pred={it['pred']} meas={meas_txt}")
            print(f"      {stl_txt} file={it['file']}")
        print(f"  tree({len(info['tree'])}): " + ", ".join(info["tree"][:14]))
        if info["exit"] != 0:
            print("  STDOUT:", " | ".join(info["stdout_tail"]))
            print("  STDERR:", " | ".join(info["stderr_tail"]))

    (ROOT / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\nREPORT_WRITTEN", ROOT / "report.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
