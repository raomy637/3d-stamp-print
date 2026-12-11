# 多行印章 tab — 设计文档

- 日期：2026-12-11
- 状态：已确认（方案 B：允许搬家，单行行为逐位不变）
- 涉及：`text-stamp/`（stampgen 3.0 的基座），最终部署到 3D 打印电脑 `D:\HA1\PJ1`

## 1. 背景与目标

现有 `stampgen 2.2.8` 只做单行名字印章，界面与口径都很成熟，手工同事已经在用。多行排版能力（`wrap_lines` / `layout_lines` / `fit_block`、行距、最多几行）已在 `text-stamp` 的 2.3.x 里实现，但入口是命令行流水线 `tools/text_stamp_batch.py`，同事用不了。

目标：同一个程序里加「多行印章」tab，让同事能粘贴一批多行文案、逐件设可用区、看到排版预览、一键出 STL，并且程序仍打包成一个 `StampGen.exe` 放到 3D 打印电脑上。

## 2. 非目标

- 不改程序名（仍为「名字印章生成器」）。
- 不做中文/多字体混排；字体固定用项目内置默认字体。
- 不做固定底盘反求（可用区就是约束，底座 = 可用区 + 留白）。
- 不做 Web 端、不做服务端批量、不拆成两个 pip 包。
- 不改变单行 tab 的任何输出尺寸。

## 3. 界面结构（四段）

```
┌ 标题栏 ────────────────────────────────────┐
├ 共用区（两 tab 共享，切 tab 只改可用性）────┤
│  印章几何 ／ 字体（含预览条）／ 配置（OpenSCAD、模板、输出目录、并发）│
├ Tab 栏：单行印章 ｜ 多行印章 ───────────────┤
├ Tab 内容 ──────────────────────────────────┤
│  单行：名字清单 + 结果预览表                │
│  多行：左「批量粘贴 + 规则 + 默认值」／右「卡片流」│
├ 运行日志（两 tab 共用一条流，带 [单行]/[多行] 前缀）┤
├ 按钮栏：开始生成 ／ 取消 ／ 状态提示 ────────┤
```

- 共用区可一键折叠成一行，折叠后中间内容多出约 230px（多行可一屏看四张卡）。
- 切 tab 不清空日志、不丢失各自输入与滚动位置。

### 3.1 字段可用性

| 字段 | 单行 | 多行 | 说明 |
|---|---|---|---|
| 底座宽度 6.6 | 可编辑 | **禁用** | 多行由「可用区」决定 |
| 底座高度 10 | 可编辑 | 可编辑 | 底座厚度，两 tab 共用 |
| 最长不超过 60 | 可编辑 | **禁用** | 多行由「可用区」决定 |
| 左右留白 3.5 | 可编辑 | 可编辑 | 多行四边留白 |
| 字体高度 6 | 可编辑 | **禁用** | 多行字号自动求解 |
| 个别名字加宽底座 | 可编辑 | **禁用** | 单行专属 |
| 字体 / 字重 / 几何加粗 / 大小写 | 可编辑 | 可编辑 | 共用一套字体库 |
| 字号 6 / 字间距 1 | 可编辑 | **禁用** | 多行无字距压缩，改压字号 |
| OpenSCAD / 模板 scad | 可编辑 | 可编辑 | 共用 |
| 完成后打开文件夹 / 同时生成 N | 可编辑 | 可编辑 | 共用 |
| 输出目录 | 值 A | 值 B | **不是禁用**：按 tab 各存一份，切换即换值 |

规则：
- 禁用只影响可编辑性，**值必须保留**，切回单行立刻恢复原值。
- 字号上限由多行左栏「字号上限」输入提供（默认 6.0），不写死在代码里。
- 禁用态在 Windows 主题下几乎看不出差别，置灰字段统一套 `Locked.TEntry`
  （灰字 + 米灰底），切回单行恢复 `TEntry`。
- **大小写（方案 A，已落地）**：多行不再只是「可编辑」，切换即按新口径改写每张
  卡片文字并重排——`全部大写` / `全部小写` 整行转换，`首字母大写` 按空格分词、
  每词首字母大写其余小写（`the fork family` → `The Fork Family`）；卡片保留
  `raw_lines` 原文，切回「保持原样」能还原；手改过文案的卡片以手改内容为新原文。
  CLI 侧由 `core.batch._with_case()` 兜底，两条入口口径一致。字间距对多行仍是
  **禁用**（多行不做字距压缩，超宽靠缩字号），只是现在视觉上真的灰了。

### 3.2 多行卡片（三栏）

`[序号 · 首行文案 · 状态胶囊 · 删除]`
`[文案 textarea 90px] [参数 2×2：可用宽/可用高/行距/字号(只读) + 摘要行] [预览 102×102 + 底座尺寸]`

- 文案框默认 90px（约 4 行）；内容更长时卡片最高长到 140px（约 6 行），再长内部滚动。
- **每张卡片的四项参数可单独改**（可用宽 / 可用高 / 行距 / 字号上限），改完只重算该件，不影响其它卡；离开输入框或回车生效，非法值退回原值并在状态栏提示。左栏「默认可用区」只决定新解析/新建卡片的初始值，改动会同步刷新所有卡片。
- 字号用浅灰底表示「结果」，不可编辑；卡片里填的是**字号上限**（默认 6.0），实际字号由求解给出，超限才会缩。
- 摘要行保留：`2 行 · 字面 26.4 × 17.9mm`，缩过字的写 `6.00→4.35（放不下，已缩字）`。
- 状态胶囊：`正常` 绿 / `已缩字号` 黄 / `已压行距` 黄 / `超限` 红（卡片整体转红）。

## 4. 多行排版口径

### 4.1 分件与换行（左栏粘贴框）

1. **空行 = 分件**：两件之间至少空一行；连续多空行算一个分隔；首尾空行忽略；纯空白件丢弃。
2. **回车 = 件内换行**。
3. **整行 `||` = 件内空一行**。
4. **行内 `||` / 老 `|` = 强制换行**（兼容旧清单）。
5. 上限：单批 50 件、单件 12 行，超出提示不硬吞。

### 4.2 行距

- 定义：相邻两行**墨迹净空**，不是基线距；`step = gap + hi(下行) − lo(上行)`，两行字高不等时净空也精确等于 gap。
- 默认 2.5mm，下限 2.0，上限 6.0。

### 4.3 超限处理顺序

1. 起始字号 = min(字号上限 6.0, 求解值)，行距取该件设定值。
2. 排出自然尺寸。
3. 超可用区（宽或高任一）→ **先等比缩字号**，行距净空不变。
4. 字号到下限 3.0 仍超 → **再压行距**（2.5 → 2.0），字号不动。
5. 仍超 → 该件标红，写明哪一维超多少；批量时跳过并汇总，不阻塞其他件。
6. 兜底：某单行本身超宽时，允许按空格拆词自动换行（默认开，可关）。

## 5. 尺寸口径

- **可用区** = 印面能压到的区域（STL 凸起区包围盒），默认 40×40，范围 10–100mm。
- **底座外形** = 可用区 + 四边留白 3.5mm → 40×40 可用区 = 47×47 底座。
- 底座厚 10、字面挤出 6、总高 16（沿用单行口径）。
- 文字在可用区内水平 + 垂直居中。

## 6. 配置结构 v3

单文件 `stampgen_config.json`，四区：

```jsonc
{
  "version": 3,
  "geometry": { "base_height_mm": 10, "margin_mm": 3.5, "weight_offset_mm": 0,
                "case_mode": "keep", "font_family": "Arial", "font_style": "Regular" },
  "runtime":  { "openscad_path": "...", "scad_template": "...", "workers": 0,
                "open_output_after_run": true, "verify_tolerance_mm": 0.3 },
  "single":   { "base_width_mm": 6.6, "max_width_mm": 60, "letter_height_mm": 6,
                "font_size_mm": 6, "letter_spacing": 1, "even_spacing": false,
                "min_spacing": 0.85, "max_chars": 16, "widen_base_per_name": true,
                "output_root_dir": "D:\\HA1\\PJ1\\data\\output_stl", "names_txt": "" },
  "multi":    { "area_w_mm": 40, "area_h_mm": 40, "line_gap_mm": 2.5,
                "min_line_gap_mm": 2.0, "max_line_gap_mm": 6.0,
                "size_cap_mm": 6.0, "size_floor_mm": 3.0, "wrap_on_overflow": true,
                "output_root_dir": "D:\\HA1\\PJ1\\data\\output_stl_multiline",
                "cards": [] },
  "ui":       { "active_tab": "single", "window": "1240x980", "shared_collapsed": false }
}
```

- 迁移：`migrate_spec_dict` 扩成 v2→v3，把原平铺字段按归属分流；未知字段保留（沿用 `_filtered` 行为）。
- 旧配置读进来不丢任何一项；写回时统一 v3。

## 7. 模块划分

```
stampgen/
  core/                  不 import tkinter（测试断言 sys.modules 无 tkinter）
    ink.py               墨迹度量（两 tab 共用）
    single.py            单行求解 fit()（逻辑原样搬）
    block.py             多行求解 wrap_lines/layout_lines/fit_block
    geometry.py          可用区/留白/底座外形/总高
    render.py            template + openscad 的对外门面
    naming.py            命名清洗/判重/字数上限（整名 or 最长行）
    batch.py             并发调度 + 落盘 + INDEX
    config/{schema,migrate,io}.py
  gui/
    app.py               外壳：窗口、tab、队列、日志、持久化
    tabsingle.py         单行面板
    tabmulti.py          多行面板
    widgets.py           带单位输入框、卡片、预览画布、结果表
    fontpreview.py       不变
  fonts.py console.py paths.py cli.py  → 原地不动
  metrics.py config.py batch.py validate.py → 保留为门面（re-export）
```

三条铁律：

1. **公开 API 不变**：`stampgen.metrics.fit`、`stampgen.config.AppConfig/StampSpec`、`stampgen.batch`、`stampgen.validate` 继续可用（`tools\text_stamp_batch.py` 与 9 个测试文件零改动）。
2. **core 无 UI 依赖**：加一条测试断言 import core 后 `"tkinter" not in sys.modules`。
3. **搬家与改行为分开提交**：`refactor(...)` 只挪不改，`feat(...)` 才改行为。

## 8. 数据流

```
粘贴框 ──parse_cards()──> [CardSpec] ──solve(CardSpec, Geometry, LayoutMulti)──> FitBlockResult
                                   │                                              │
                                   └──> 面板预览（按 mm→px 等比绘制）              └──> render.export_stl()
                                                                                       │
                              batch.run_multi() 并发 ──> output_stl_multiline\<时间戳>\<件名>\{stl,preview,report}
                                                                                       └──> INDEX.md + preview_all.png
```

单行路径不变：`names → validate → metrics.fit() → render → output_stl<tag>\时间戳\`。

## 9. 错误处理

| 场景 | 表现 |
|---|---|
| 单件超可用区 | 卡片转红 + 胶囊「超限」+ 写明超多少 mm + 三个可操作建议；批量跳过该件 |
| 字号已到下限仍超 | 同上，文案提示改文案分行 |
| OpenSCAD 缺失/版本不符 | 顶部共用区标红 + 生成前拦下 + 明确路径与版本要求（2021.01） |
| 字体解析失败 | 沿用现有 `check_spec` 阻断流程，日志给出字体名与路径 |
| 单件渲染失败 | 日志记录返回码与 stderr 摘要，其余件继续，最后汇总 |
| 解析出 0 件 | 「解析为 N 个印章」置灰 + 提示原因（空内容 / 只有空行） |
| 关窗时有任务在跑 | 二次确认 |

## 10. 测试与门禁

- 现有 9 个测试文件全绿（含 `test_multiline.py` 24 项）。
- 新增 `tools/snapshot_single.py`：20 个代表性名字出单行尺寸基线 `tests/baseline/single_sizes.json`，重构前后逐位比对（容差 0.01mm）。
- 新增用例：
  - `test_config_v3.py`：v2 平铺 → v3 四区迁移、未知字段保留、往返幂等。
  - `test_core_isolation.py`：import core 后无 tkinter。
  - `test_cards_parse.py`：空行分件、`||` 空行、行内 `||`、连续空行、首尾空行、纯空白件、50 件/12 行上限。
  - `test_fit_box.py`：40×40 可用区内 1/2/3 行、缩字号、压行距、双双到限报错、单行超宽拆词。
  - `test_geometry.py`：底座 = 可用区 + 2×留白、总高 16。
- 每个 commit 前跑：`pytest -q` + 单行尺寸快照比对。

## 11. 实施与提交节奏

分支 `feature/multiline-tab`，十个任务各自一个 commit（详见 `2026-12-11-multiline-tab-plan.md`）：

1. 打点（tag + zip 备份）
2. `refactor(core)`: 抽 `ink.py`
3. `refactor(core)`: 搬 `single.py`
4. `refactor(core)`: 搬 `block.py`
5. `feat(core)`: `geometry.py` + 尺寸口径
6. `refactor(config)`: 四区 schema + v3 迁移
7. `refactor(core)`: `naming.py` / `batch.py` / `render.py`
8. `refactor(gui)`: 拆 `widgets` / `tabsingle` / `app`
9. `feat(gui)`: `tabmulti` 接线（解析→卡片→求解→预览→出件）
10. `build`: `dist/v3.0` + 打印电脑验证

## 12. 回滚与备份

- 动手前：`git tag pre-multiline-tab`；`text-stamp` 整包 zip 到 `text-stamp/_history/20261211_pre_refactor.zip`。
- 单步回滚：`git revert <sha>`；整阶段：`git reset --hard pre-multiline-tab`；单文件：`git checkout pre-multiline-tab -- <path>`。
- 打印电脑：`D:\HA1\PJ1` 的 2.2.8 原样保留，新版只出到 `dist\v3.0\`，跑不通直接切回旧目录。

## 13. 风险

| 风险 | 影响 | 应对 |
|---|---|---|
| `gui/app.py` 拆分时行为漂移 | 单行手感变化 | 先搬不改 + 快照比对；UI 只做布局，不改交互顺序 |
| 配置迁移写错 | 同事机器配置丢失 | 迁移前自动备份 `stampgen_config.json.bak`；幂等测试 |
| 多行求解在极端文案（单行 20 字）上抖动 | 预览与成品不一致 | 成品以 STL 实测为准，`report.json` 落实测值 |
| PyInstaller 打包后资源路径（fonts/scad） | 打包版起不来 | 沿用 `paths.resource_root()` 的 `_MEIPASS` 逻辑，打包含 `--add-data` |

## 14. 未决

- 中文文案的字体口径（当前明确不做）。
- 固定底盘尺寸反求（当前明确不做）。
- 单行 tab 是否也支持「每个印章独立设置」（当前明确不做）。
