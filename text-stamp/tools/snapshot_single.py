"""单行尺寸基线：重构前后逐位比对。

用法：
    python tools\\snapshot_single.py --write   # 首次建立基线
    python tools\\snapshot_single.py           # 比对，逐位一致才 exit 0

基线文件 ``tests/baseline/single_sizes.json`` 记录每个名字的
（底座宽度, 底座长度, 字号, 间距, 文字宽）。多行 tab 重构期间这是硬门禁：
单行口径必须一个数字都不动。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stampgen import metrics  # noqa: E402
from stampgen.config import StampSpec  # noqa: E402
from stampgen.fonts import FontLibrary  # noqa: E402

NAMES = [
    "AMBER", "LEO", "MARY JANE", "CHRISTOPHER", "THE FORK FAMILY",
    "MAX", "WILLIAM", "AVA", "NOAH", "OLIVIA",
    "LIAM", "EMMA", "JAMES", "SOPHIA", "BENJAMIN",
    "ISABELLA", "LUCAS", "MIA", "HENRY", "CHARLOTTE",
]
BASE = ROOT / "tests" / "baseline" / "single_sizes.json"


def measure() -> dict[str, list[float]]:
    lib = FontLibrary()
    if not lib.scan():
        raise SystemExit("内置字体库为空")
    face = lib.find("Arial", "Regular")
    if face is None:
        raise SystemExit("找不到 Arial Regular")
    fm = lib.metrics(face)
    spec = StampSpec()
    out: dict[str, list[float]] = {}
    for name in NAMES:
        r = metrics.fit(fm, name, spec)
        out[name] = [
            round(r.base_width_mm, 3),
            round(r.base_len_mm, 3),
            round(r.size_mm, 3),
            round(r.spacing, 3),
            round(r.width_mm, 3),
        ]
    return out


def main() -> int:
    cur = measure()
    if "--write" in sys.argv or not BASE.exists():
        BASE.parent.mkdir(parents=True, exist_ok=True)
        BASE.write_text(
            json.dumps(cur, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"基线已写入 {BASE}")
        return 0
    base = json.loads(BASE.read_text(encoding="utf-8"))
    bad = [n for n in NAMES if cur.get(n) != base.get(n)]
    print(f"{'FAIL' if bad else 'OK'} {len(NAMES) - len(bad)}/{len(NAMES)}")
    for n in bad:
        print(f"  {n}: {base.get(n)} -> {cur.get(n)}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
