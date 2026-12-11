"""逐位比对两份 STL：跳过二进制 STL 的 80 字节头（OpenSCAD 会写生成信息），
比较三角面片数据与包围盒。用法：python compare_stl.py <a目录> <b目录>"""
from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

VERTEX = re.compile(rb"vertex\s+(-?[\d.eE+]+)\s+(-?[\d.eE+]+)\s+(-?[\d.eE+]+)")


def is_ascii(data: bytes) -> bool:
    return data[:5] == b"solid" and b"facet" in data[:2000]


def payload(path: Path) -> bytes:
    data = path.read_bytes()
    return data if is_ascii(data) else data[80:]


def bbox(path: Path):
    data = path.read_bytes()
    if is_ascii(data):
        pts = [(float(a), float(b), float(c)) for a, b, c in VERTEX.findall(data)]
        tris = data.count(b"facet normal")
    else:
        count = struct.unpack_from("<I", data, 80)[0]
        pts = []
        off = 84
        for _ in range(count):
            vals = struct.unpack_from("<9f", data, off + 12)
            pts.extend((vals[i * 3], vals[i * 3 + 1], vals[i * 3 + 2]) for i in range(3))
            off += 50
        tris = count
    lo = tuple(min(p[i] for p in pts) for i in range(3))
    hi = tuple(max(p[i] for p in pts) for i in range(3))
    return lo, hi, tris


def main(a: str, b: str) -> int:
    pa, pb = Path(a), Path(b)
    files = sorted(p.name for p in pa.glob("*.stl"))
    bad = 0
    for name in files:
        fa, fb = pa / name, pb / name
        if not fb.is_file():
            print(f"MISSING  {name}")
            bad += 1
            continue
        same_bytes = payload(fa) == payload(fb)
        ba, bb = bbox(fa), bbox(fb)
        same_bbox = ba[0] == bb[0] and ba[1] == bb[1] and ba[2] == bb[2]
        flag = "SAME" if (same_bytes and same_bbox) else "DIFF"
        if flag == "DIFF":
            bad += 1
        size = fa.stat().st_size
        dx = ba[1][0] - ba[0][0]
        dy = ba[1][1] - ba[0][1]
        dz = ba[1][2] - ba[0][2]
        print(f"{flag:5} {name:22} tris={ba[2]:6} bytes={size:8} "
              f"size={dx:.5f}x{dy:.5f}x{dz:.5f} bbox={'same' if same_bbox else 'DIFFER'}")
        if not same_bbox:
            print(f"      a {ba}")
            print(f"      b {bb}")
    print(f"files={len(files)} diff={bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
