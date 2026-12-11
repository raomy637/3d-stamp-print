# 多行印章 tab 实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 在 `text-stamp` 的 stampgen 里加「多行印章」tab，与单行 tab 共用一套几何/字体/渲染/落盘，最终打包成 `StampGen.exe` 部署到 3D 打印电脑。

**Architecture:** 计算层下沉到 `stampgen/core/`（不依赖 tkinter），单行与多行各自一个求解模块，共用墨迹度量与渲染门面；界面拆成「外壳 + 两个面板 + 通用部件」。旧模块名保留为门面，`tools/` 与现有测试零改动。

**Tech Stack:** Python 3.14（本机）/ 3.13（打印电脑）、tkinter + ttk、fontTools、Pillow、OpenSCAD 2021.01、pytest。

**设计依据：** `text-stamp/docs/plans/2026-12-11-multiline-tab-design.md`

**工作目录：** `D:\opencode\3D-stamp-print`（仓库根），下文命令默认在此执行。工具解释器统一用 `text-stamp\.venv\Scripts\python.exe`。

---

## Task 0：打点与分支

**Files:** 无代码改动

**Step 1: 打 tag**

```powershell
git tag -a pre-multiline-tab -m "多行 tab 重构前基线"
git tag -l pre-multiline-tab
```

Expected: 输出 `pre-multiline-tab`

**Step 2: 备份整包**

```powershell
Compress-Archive -Path text-stamp\src,text-stamp\tests,text-stamp\scad -DestinationPath text-stamp\_history\20261211_pre_refactor.zip -Force
```

Expected: `text-stamp\_history\20261211_pre_refactor.zip` 存在

**Step 3: 建分支**

```powershell
git checkout -b feature/multiline-tab
```

Expected: `Switched to a new branch 'feature/multiline-tab'`

**Step 4: 基线跑一遍测试**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests -q
```

Expected: 全绿（约 142 项）。若有既有失败，先记录到本文末尾「既有失败」，不要现在修。

---

## Task 1：抽出墨迹度量 `core/ink.py`

**Files:**
- Create: `text-stamp/src/stampgen/core/__init__.py`
- Create: `text-stamp/src/stampgen/core/ink.py`
- Modify: `text-stamp/src/stampgen/metrics.py`（顶部改为 re-export）
- Test: `text-stamp/tests/test_core_isolation.py`

**Step 1: 写失败测试**

```python
# text-stamp/tests/test_core_isolation.py
import sys


def test_core_has_no_tkinter():
    sys.modules.pop("tkinter", None)
    import stampgen.core.ink  # noqa: F401
    assert "tkinter" not in sys.modules


def test_ink_api_kept():
    from stampgen import metrics
    from stampgen.core import ink
    assert metrics.ink_height_mm is ink.ink_height_mm
    assert metrics.text_offset_y is ink.text_offset_y
```

**Step 2: 跑测试确认失败**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests\test_core_isolation.py -q
```

Expected: FAIL，`ModuleNotFoundError: stampgen.core`

**Step 3: 建目录并整段搬函数**

从 `metrics.py` 剪切以下**纯度量**函数到 `core/ink.py`：`ink_linear`、`predict_width`、`_v_boxes`、`ink_ratio`、`ink_height_mm`、`has_descender`、`text_offset_y`、`letter_positions`、`_ink_box`、`_blank`、`_worse`、`_join`（先原样搬，`_join` 的 bug 留到 Task 3b）。

`metrics.py` 顶部加：

```python
from .core.ink import *  # noqa: F401,F403  兼容旧调用点
from .core.ink import _v_boxes, _ink_box, _blank, _worse, _join  # noqa: F401
```

**Step 4: 跑测试确认通过**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests\test_core_isolation.py text-stamp\tests\test_metrics.py -q
```

Expected: PASS

**Step 5: 跑单行尺寸快照（首次建立基线）**

```powershell
text-stamp\.venv\Scripts\python.exe text-stamp\tools\snapshot_single.py --write
```

Expected: 生成 `text-stamp/tests/baseline/single_sizes.json`（20 个名字）。若脚本尚不存在，先按 Task 1 附录写最小版。

**Step 6: 提交**

```powershell
git add text-stamp/src/stampgen/core text-stamp/src/stampgen/metrics.py text-stamp/tests/test_core_isolation.py text-stamp/tests/baseline text-stamp/tools/snapshot_single.py
git commit -m "refactor(core): 抽出墨迹度量到 core/ink.py，单行求解未动"
```

---

## Task 2：搬单行求解 `core/single.py`

**Files:**
- Create: `text-stamp/src/stampgen/core/single.py`
- Modify: `text-stamp/src/stampgen/metrics.py`
- Test: `text-stamp/tests/test_metrics.py`（不改，作为回归）

**Step 1: 搬代码**

剪切到 `core/single.py`：`FitResult`、`fit`、`solve_size_for_width`、`solve_spacing_for_width`、`size_from_probe`、`probe_scale`、`size_cap_from_base`、`resolve_curve`。

`metrics.py` 追加 re-export：`from .core.single import *`。

**Step 2: 回归**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests -q
text-stamp\.venv\Scripts\python.exe text-stamp\tools\snapshot_single.py
```

Expected: 测试 PASS；快照逐位一致（输出 `OK 20/20`）。

**Step 3: 提交**

```powershell
git add text-stamp/src/stampgen/core/single.py text-stamp/src/stampgen/metrics.py
git commit -m "refactor(core): 单行求解搬到 core/single.py，行为不变"
```

---

## Task 3a：搬多行求解 `core/block.py`

**Files:**
- Create: `text-stamp/src/stampgen/core/block.py`
- Modify: `text-stamp/src/stampgen/metrics.py`
- Test: `text-stamp/tests/test_multiline.py`（不改）

**Step 1: 搬代码**

剪切：`split_manual`、`_balanced_split`、`wrap_lines`、`layout_lines`、`fit_block`。`metrics.py` 追加 `from .core.block import *`。

**Step 2: 回归**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests\test_multiline.py -q
```

Expected: 24 项 PASS

**Step 3: 提交**

```powershell
git add text-stamp/src/stampgen/core/block.py text-stamp/src/stampgen/metrics.py
git commit -m "refactor(core): 多行求解搬到 core/block.py，逻辑不变"
```

---

## Task 3b：修 `_join` 单字母吞空格

**Files:**
- Modify: `text-stamp/src/stampgen/core/ink.py`（`_join`）
- Test: `text-stamp/tests/test_wrap_words.py`

**Step 1: 写失败测试**

```python
from stampgen.core.ink import _join


def test_single_letter_word_keeps_space():
    assert _join(["A", "HAPPY"]) == "A HAPPY"
    assert _join(["I", "LOVE", "YOU"]) == "I LOVE YOU"


def test_char_split_still_glues():
    assert _join(["M", "A", "R", "Y"]) == "MARY"
```

**Step 2: 跑测试确认失败**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests\test_wrap_words.py -q
```

Expected: FAIL，`'AHAPPY' != 'A HAPPY'`

**Step 3: 改实现**

```python
def _join(items: list[str]) -> str:
    """词之间用空格，字符之间不加空格 —— 判据是「是否所有项都是单字符」。"""
    if not items:
        return ""
    return "".join(items) if all(len(item) == 1 for item in items) else " ".join(items)
```

**Step 4: 回归**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests -q
```

Expected: PASS（`test_multiline` 里若有依赖旧行为的用例，按「A HAPPY 应当有空隙」修正断言，并在此 commit 说明）

**Step 5: 提交**

```powershell
git add text-stamp/src/stampgen/core/ink.py text-stamp/tests/test_wrap_words.py
git commit -m "fix(core): 换行按词缝合时不再吞单字母词的空格（A HAPPY 不再变 AHAPPY）"
```

---

## Task 4：`core/geometry.py` 与尺寸口径

**Files:**
- Create: `text-stamp/src/stampgen/core/geometry.py`
- Test: `text-stamp/tests/test_geometry.py`

**Step 1: 写失败测试**

```python
from stampgen.core.geometry import Geometry


def test_base_outer_size_adds_margin_both_sides():
    g = Geometry(area_w_mm=40, area_h_mm=40, margin_mm=3.5)
    assert g.base_size_mm() == (47.0, 47.0)


def test_total_height_follows_single_line_rule():
    g = Geometry(base_height_mm=10, relief_mm=6)
    assert g.total_height_mm() == 16.0
```

**Step 2: 跑测试确认失败**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests\test_geometry.py -q
```

Expected: FAIL，`ModuleNotFoundError: stampgen.core.geometry`

**Step 3: 实现**

```python
@dataclass(frozen=True)
class Geometry:
    area_w_mm: float = 40.0
    area_h_mm: float = 40.0
    margin_mm: float = 3.5
    base_height_mm: float = 10.0
    relief_mm: float = 6.0

    def base_size_mm(self) -> tuple[float, float]:
        return (self.area_w_mm + 2 * self.margin_mm, self.area_h_mm + 2 * self.margin_mm)

    def total_height_mm(self) -> float:
        return self.base_height_mm + self.relief_mm
```

**Step 4: 跑测试确认通过并提交**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests\test_geometry.py -q
git add text-stamp/src/stampgen/core/geometry.py text-stamp/tests/test_geometry.py
git commit -m "feat(core): 新增 geometry 口径（可用区 + 留白 = 底座外形，总高 16）"
```

---

## Task 5：配置 v3（四区 + 迁移 + 代理）

**Files:**
- Create: `text-stamp/src/stampgen/core/config/{__init__,schema,migrate,io}.py`
- Modify: `text-stamp/src/stampgen/config.py`（改为门面 + 属性代理）
- Test: `text-stamp/tests/test_config_v3.py`

**Step 1: 写失败测试**

```python
import json
from stampgen.config import AppConfig, load_config


def test_v2_flat_config_migrates_to_four_sections(tmp_path):
    p = tmp_path / "stampgen_config.json"
    p.write_text(json.dumps({
        "base_width_mm": 7.0, "base_height_mm": 12.0, "max_width_mm": 50.0,
        "letter_height_mm": 5.5, "margin_mm": 3.0, "font_family": "Arial",
        "workers": 2, "names_txt": "a.txt", "unknown_future_key": 1,
    }, ensure_ascii=False), encoding="utf-8")
    cfg = load_config(p)
    assert cfg.single.base_width_mm == 7.0
    assert cfg.geometry.base_height_mm == 12.0
    assert cfg.runtime.workers == 2
    assert cfg.multi.area_w_mm == 40.0          # 新增区取默认
    assert cfg.extra["unknown_future_key"] == 1  # 未知字段保留


def test_flat_property_proxy_keeps_old_api():
    cfg = AppConfig()
    cfg.base_width_mm = 8.0
    assert cfg.single.base_width_mm == 8.0
    assert cfg.base_width_mm == 8.0


def test_roundtrip_is_idempotent(tmp_path):
    cfg = AppConfig()
    cfg.multi.area_w_mm = 55
    p = tmp_path / "c.json"
    cfg.save(p)
    again = load_config(p)
    assert again.multi.area_w_mm == 55
    assert again.to_dict() == cfg.to_dict()
```

**Step 2: 跑测试确认失败**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests\test_config_v3.py -q
```

Expected: FAIL（`AppConfig` 没有 `single` 属性）

**Step 3: 实现**

- `schema.py`：`Geometry` / `Runtime` / `LayoutSingle` / `LayoutMulti` / `UiState` 五个 dataclass，字段见设计文档 §6；`AppConfig` 持有五个区 + `extra: dict`。
- 旧字段代理：在 `AppConfig` 上用 `@property` 把 `base_width_mm`、`max_width_mm`、`letter_height_mm`、`base_height_mm`、`margin_mm`、`workers`、`names_txt`、`output_root_dir`、`line_gap_mm` 等旧名转发到对应区（读改写都转发），旧代码与 9 个测试文件零改动。
- `migrate.py`：`migrate_v2_to_v3(flat: dict) -> dict`，按归属表分流，未知键进 `extra`；`version` 字段置 3；已是 v3 直接返回。
- `io.py`：`load_config` 首次迁移前把原文件复制成 `stampgen_config.json.bak`；`save_config` 写 v3。
- `config.py`：保留 `StampSpec`（单行扁平数据类，多行求解也用它的字段名），`AppConfig` 从 `core.config.schema` 导入，`load_config` / `save_config` 从 `core.config.io` 导入。

**Step 4: 回归 + 提交**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests -q
text-stamp\.venv\Scripts\python.exe text-stamp\tools\snapshot_single.py
git add text-stamp/src/stampgen/core/config text-stamp/src/stampgen/config.py text-stamp/tests/test_config_v3.py
git commit -m "refactor(config): 配置拆四区并加 v2→v3 迁移，旧字段用属性代理保持兼容"
```

---

## Task 6：`naming` / `batch` / `render` 门面

**Files:**
- Create: `text-stamp/src/stampgen/core/{naming,batch,render}.py`
- Modify: `text-stamp/src/stampgen/{validate,batch,template,openscad}.py`
- Test: `text-stamp/tests/test_naming_multi.py`

**Step 1: 写失败测试**

```python
from stampgen.core.naming import check_text_len


def test_max_chars_counts_longest_line_in_multi_mode():
    assert check_text_len("CHRISTOPHER JAMES", max_chars=16, mode="multi") is None


def test_max_chars_still_blocks_long_single_name():
    assert check_text_len("CHRISTOPHERJAMES", max_chars=16, mode="single") is not None
```

**Step 2: 跑测试确认失败 → 实现 → 通过**

搬 `validate.py` 的命名/判重/清洗到 `core/naming.py`，新增 `check_text_len(text, max_chars, mode)`；`validate.py` re-export。`batch.py` 的 `run_batch` 增加 `layout` 参数（默认单行，行为不变），落盘函数提到 `core/batch.py`。`render.py` 收口 `RenderParams` + `export_stl` + `stl_extent`，`template.py`/`openscad.py` 原逻辑不动。

**Step 3: 回归 + 提交**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests -q
git add text-stamp/src/stampgen/core text-stamp/src/stampgen/{validate,batch,template,openscad}.py text-stamp/tests/test_naming_multi.py
git commit -m "refactor(core): naming/batch/render 收口，字数上限按模式参数化"
```

---

## Task 7：GUI 拆外壳与单行面板

**Files:**
- Create: `text-stamp/src/stampgen/gui/{widgets,tabsingle}.py`
- Modify: `text-stamp/src/stampgen/gui/app.py`
- Test: `text-stamp/tools/gui_smoke.py`（沿用）+ 人工截图

**Step 1: 拆结构（只搬不改）**

- `widgets.py`：带单位输入框、分组框、结果表、日志框、预览画布。
- `tabsingle.py`：`_build_sources`、`_read_names`、`start`、`preview` 等单行专属逻辑。
- `app.py`：窗口、共用区（几何/字体/配置）、tab 容器、任务队列、持久化、日志。

**Step 2: 编译与冒烟**

```powershell
text-stamp\.venv\Scripts\python.exe -m compileall -q text-stamp\src\stampgen
text-stamp\.venv\Scripts\python.exe text-stamp\tools\gui_smoke.py
```

Expected: `compileall` 无输出；smoke 打印 `GUI OK`

**Step 3: 人工核对**

启动 `run.bat`，确认单行 tab 布局与本计划附的样式稿一致、字段可编辑、出件一次成功。

**Step 4: 提交**

```powershell
git add text-stamp/src/stampgen/gui
git commit -m "refactor(gui): 拆出 widgets 与 tabsingle，app 只留外壳"
```

---

## Task 8：多行面板 `tabmulti` 接线

**Files:**
- Create: `text-stamp/src/stampgen/gui/tabmulti.py`
- Modify: `text-stamp/src/stampgen/gui/app.py`、`core/block.py`（`solve_card`）
- Test: `text-stamp/tests/test_cards_parse.py`、`test_fit_box.py`

**Step 1: 写解析测试（失败）**

```python
from stampgen.core.block import parse_cards


def test_blank_line_splits_cards():
    cards = parse_cards("amber\n2026\n\nthe fork family\n2026\n")
    assert [c.text for c in cards] == ["amber\n2026", "the fork family\n2026"]


def test_double_pipe_is_blank_line_inside_card():
    cards = parse_cards("The Hanson\n||\nfamily")
    assert len(cards) == 1
    assert cards[0].lines == ["The Hanson", "", "family"]


def test_trailing_and_multiple_blank_lines_collapse():
    assert len(parse_cards("\n\nA\n\n\n\nB\n\n")) == 2
```

**Step 2: 跑测试确认失败后实现 `parse_cards`**

规则见设计文档 §4.1；`CardSpec` 数据类字段：`text`、`lines`、`area_w_mm`、`area_h_mm`、`line_gap_mm`。

**Step 3: 写求解测试（失败）**

```python
def test_fit_box_shrinks_font_before_gap():
    r = fit_box(["THE QUICK", "BROWN FOX"], area_w=40, area_h=40, gap=2.5)
    assert r.font_size_mm < 6.0
    assert r.line_gap_mm == 2.5


def test_fit_box_presses_gap_when_font_hits_floor():
    r = fit_box(["AAAA", "BBBB", "CCCC", "DDDD"], area_w=40, area_h=34,
                gap=2.5, size_floor=3.0)
    assert r.font_size_mm == 3.0
    assert r.line_gap_mm < 2.5
```

**Step 4: 实现 `fit_box` 并跑通**

顺序：排自然尺寸 → 缩字号（行距净空不变）→ 字号到 3.0 再压行距到 2.0 → 仍超返回 `overflow` 标记与超量。

**Step 5: 接 UI**

左栏粘贴框 + 规则提示 + 默认值 + 解析/清空；右栏卡片流（三栏：文案 / 参数 / 预览），字号只读、状态胶囊、摘要行；切换 tab 时按 §3.1 置灰/恢复字段、切换输出目录；日志加 `[单行]`/`[多行]` 前缀。

**Step 6: 回归 + 人工出件 + 提交**

```powershell
text-stamp\.venv\Scripts\python.exe -m pytest text-stamp\tests -q
text-stamp\.venv\Scripts\python.exe -m stampgen batch --names tmp\names3.txt --outdir tmp\out_multi
git add text-stamp/src/stampgen text-stamp/tests
git commit -m "feat(gui): 多行印章 tab（空行分件、三栏卡片、自动字号与预览）"
```

---

## Task 9：打包并部署到打印电脑

**Files:**
- Modify: `text-stamp/pyproject.toml`、`text-stamp/src/stampgen/__init__.py`、`text-stamp/README.md`、`text-stamp/CHANGELOG.md`（版本 3.0.0）

**Step 1: 版本号与文档同步**

三处版本号改 `3.0.0`，`CHANGELOG.md` 加 v3.0 条目（多行 tab、配置 v3、core 拆分）。

**Step 2: 本机构建**

```powershell
cd text-stamp
.\.venv\Scripts\python.exe tools\build.py
```

Expected: `dist\StampGen.exe`、`dist\stampgen-cli.exe`、`dist\OpenSCAD\`

**Step 3: 冒烟**

```powershell
.\.venv\Scripts\python.exe tools\verify_build.py
```

Expected: 全部 OK

**Step 4: 部署到 3D 打印电脑（不覆盖 2.2.8）**

```powershell
scp -r text-stamp\dist 3dprint:"D:/HA1/PJ1/dist_v3_tmp"
```

然后在打印电脑上把 `dist_v3_tmp` 移到 `D:\HA1\PJ1\dist\v3.0.0\`，桌面建快捷方式指向 `dist\v3.0.0\StampGen.exe`；`dist\v2.2.8` 与根目录旧 exe 保持不动。

**Step 5: 实机验证**

在打印电脑上：贴 3 段文案 → 解析 3 件 → 出件 → 检查 `output_stl_multiline\<时间戳>\` 的 STL 尺寸与 `INDEX.md`；再切单行 tab 出 1 件，与 2.2.8 出的同名件尺寸逐位一致。

**Step 6: 提交**

```powershell
git add text-stamp/pyproject.toml text-stamp/src/stampgen/__init__.py text-stamp/README.md text-stamp/CHANGELOG.md
git commit -m "build(text-stamp): 3.0.0 版本与打包说明（多行 tab 上线）"
```

---

## 附：`tools/snapshot_single.py` 最小实现

```python
"""单行尺寸基线：重构前后逐位比对。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from stampgen import metrics  # noqa: E402
from stampgen.config import StampSpec  # noqa: E402
from stampgen.fonts import FontLibrary  # noqa: E402

NAMES = ["AMBER", "LEO", "MARY JANE", "CHRISTOPHER", "THE FORK FAMILY", "MAX",
         "WILLIAM", "AVA", "NOAH", "OLIVIA", "LIAM", "EMMA", "JAMES", "SOPHIA",
         "BENJAMIN", "ISABELLA", "LUCAS", "MIA", "HENRY", "CHARLOTTE"]
BASE = Path(__file__).resolve().parents[1] / "tests" / "baseline" / "single_sizes.json"


def measure() -> dict:
    lib = FontLibrary()
    face = lib.get("Arial", "Regular")
    spec = StampSpec()
    out = {}
    for name in NAMES:
        r = metrics.fit(face, name, spec)
        out[name] = [round(r.base_width_mm, 2), round(r.base_length_mm, 2)]
    return out


def main() -> int:
    cur = measure()
    if "--write" in sys.argv or not BASE.exists():
        BASE.parent.mkdir(parents=True, exist_ok=True)
        BASE.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"基线已写入 {BASE}")
        return 0
    base = json.loads(BASE.read_text(encoding="utf-8"))
    bad = [n for n in NAMES if cur[n] != base.get(n)]
    print(f"{'FAIL' if bad else 'OK'} {len(NAMES) - len(bad)}/{len(NAMES)}")
    for n in bad:
        print(f"  {n}: {base.get(n)} -> {cur[n]}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
```

（字段名以 `metrics.FitResult` 实际字段为准，若不叫 `base_width_mm`/`base_length_mm`，按实际改名。）

---

## 既有失败

（Task 0 跑基线时记录）
