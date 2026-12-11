"""比两份 STL 的三角面集合：排序后逐个比，另报顶点坐标最大偏差。"""
from __future__ import annotations

import struct
import sys
from pathlib import Path


def tris(path: Path, nd: int = 4):
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 80)[0]
    off = 84
    out = []
    for _ in range(n):
        vals = struct.unpack_from("<9f", data, off + 12)
        pts = tuple(tuple(round(vals[i * 3 + k], nd) for k in range(3)) for i in range(3))
        out.append(tuple(sorted(pts)))
        off += 50
    return sorted(out)


def main(a: str, b: str) -> int:
    pa, pb = Path(a), Path(b)
    names = sorted(p.name for p in pa.glob("*.stl"))
    bad = 0
    max_delta = 0.0
    for name in names:
        ta, tb = tris(pa / name), tris(pb / name)
        if ta == tb:
            print(f"SET-EQUAL {name}")
            continue
        # 逐点找最大偏差：按排序后同名索引比
        only_a = [t for t in ta if t not in set(tb)]
        only_b = [t for t in tb if t not in set(ta)]
        if len(ta) == len(tb):
            # 同数量但排序不同：位置相同则视为顺序问题
            for (xa, xb) in zip(ta, tb):
                for p, q in zip(xa, xb):
                    for u, v in zip(p, q):
                        max_delta = max(max_delta, abs(u - v))
        bad += 1
        print(f"SET-DIFF  {name}  tris_a={len(ta)} tris_b={len(tb)} "
              f"only_a={len(only_a)} only_b={len(only_b)} max_delta={max_delta:.6f}")
        if only_a[:1]:
            print("   a:", only_a[0])
            print("   b:", only_b[0] if only_b else None)
    print(f"files={len(names)} set_diff={bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
