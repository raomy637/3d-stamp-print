"""款式命名口径：`<尺寸>_<定制名>`。

- 尺寸由 `size` 字段自动加（100→10cm、75→7.5cm、90→9cm），漏标 / 标错都过不去。
- 定制名取订单图里的客户信息行，全大写 ASCII；Christmas / Santa 这类图案词当正名直接拒。
- 无定制文案的纯图案单必须显式写 `name_source=motif`，不静默放行。

跑法：python tests\test_item_naming.py
"""
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".qoder" / "skills" / "3d-mold-maker" / "scripts"))

import workspace as ws  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def rejects(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except SystemExit:
        return True
    return False


def item_from(row, kind="order"):
    """跑一遍 build_item，返回解析结果。"""
    with tempfile.TemporaryDirectory() as tmp:
        inbox = Path(tmp)
        (inbox / row["input"]).write_bytes(b"fake-png")
        args = Namespace(kind=kind, order=None, route="stamp")
        return ws.build_item(dict(row, _line=2), args, inbox)


ROWS = {
    "order": "62",
    "size": "100",
    "relief": "2.5",
    "mode": "raise",
    "text": "yes",
    "press": "flip",
    "quantity": "1",
}

# 1. 尺寸标签
check(ws.size_label(100) == "10cm", "size 100 → 10cm")
check(ws.size_label(75) == "7.5cm", "size 75 → 7.5cm")
check(ws.size_label(90) == "9cm", "size 90 → 9cm")
check(ws.size_label(85) == "8.5cm", "size 85 → 8.5cm")

# 2. 定制名清洗 + 尺寸前置
full, slug = ws.compose_item("THE RHEINS", 100)
check(full == "10cm_THE_RHEINS" and slug == "THE_RHEINS", "THE RHEINS 100 → 10cm_THE_RHEINS")
check(ws.compose_item("the andrews family", 90)[0] == "9cm_THE_ANDREWS_FAMILY",
      "小写 / 多词 → 9cm_THE_ANDREWS_FAMILY")
check(ws.compose_item("O'BRIEN & SONS", 75)[0] == "7.5cm_OBRIEN_AND_SONS",
      "撇号与 & → 7.5cm_OBRIEN_AND_SONS")
check(ws.compose_item("  THE   FERGUSONS  ", 75)[0] == "7.5cm_THE_FERGUSONS",
      "多余空白折叠")

# 3. 已带尺寸前缀：不重复加，尺寸不符就停
check(ws.compose_item("10cm_THE_RHEINS", 100)[0] == "10cm_THE_RHEINS", "已带前缀不重复")
check(rejects(ws.compose_item, "10cm_THE_RHEINS", 90), "前缀 10cm 与 size 90 冲突 → 拒")

# 4. 图案词不许当定制名
for bad in ("Christmas", "Santa", "MERRY CHRISTMAS", "gingerbread family", "snowman"):
    check(rejects(ws.compose_item, bad, 90), f"泛词 {bad!r} → 拒")
check(ws.compose_item("SANTA", 90, name_source="motif")[0] == "9cm_SANTA",
      "纯图案单显式 motif → 放行")

# 5. 长度上限
check(rejects(ws.compose_item, "A" * 25, 100), "定制名超 24 字符 → 拒")

# 6. build_item 全链路
rec = item_from(dict(ROWS, item="THE RHEINS", input="10cm.png"))
check(rec["item"] == "10cm_THE_RHEINS", "build_item: item = 10cm_THE_RHEINS")
check(rec["custom_name"] == "THE_RHEINS" and rec["name_source"] == "custom",
      "build_item: custom_name / name_source 落盘")
check(rec["size_label"] == "10cm" and rec["size_mm"] == 100, "build_item: size_label 10cm")
check(rec["mirror"] is True and rec["press"] == "flip", "build_item: 翻压默认镜像")

rec = item_from(dict(ROWS, item="SANTA", input="a.png", name_source="motif"))
check(rec["item"] == "10cm_SANTA" and rec["name_source"] == "motif",
      "build_item: motif 名称可落盘")

# 7. 打样不受尺寸前缀约束
rec = item_from({"item": "angel_dog", "input": "angel_dog.png", "size": "85",
                 "relief": "2.5", "mode": "raise", "text": "yes", "press": "flip"}, kind="sample")
check(rec["item"] == "angel_dog", "sample: 款式名保持原样")

print()
if FAILS:
    print(f"{len(FAILS)} 项失败")
    for msg in FAILS:
        print("  -", msg)
    raise SystemExit(1)
print("全部 PASS")
