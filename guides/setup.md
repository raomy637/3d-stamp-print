# 新机器环境搭建（依赖与软件清单）

> 目标：在全新的 64 位 Windows 电脑上从零装出与开发机相同的环境，让根项目（图案印章 / 切模 / 平板件）与 `text-stamp`（文字印章）跑出完全相同的功能。
> 实测日期 2026-12-31；实测机 Windows x64 + Python 3.14.3。入口文档见 [README](../README.md)。

## 1. 软件与依赖总表

| # | 组件 | 版本（实测） | 是否必需 | 用来做什么 | 放到哪里 / 从哪里来 |
|---|---|---|---|---|---|
| 1 | Windows x64 | 10 / 11 64 位 | 必需 | 两套流水线、tkinter GUI 与批处理脚本均按 Windows 编写 | 系统 |
| 2 | Python x64 | 3.14.3（代码最低 3.10） | 必需 | 运行全部 Python 代码 | python.org 官方安装包；安装时勾选 tcl/tk（GUI 需要） |
| 3 | 根项目 pip 包 | 见根目录 [requirements.txt](../requirements.txt) | 必需 | 栅格 / 矢量 / 网格几何与测试 | `pip install -r requirements.txt` |
| 4 | OpenSCAD nightly | 2026.11.23 x86-64（Manifold 后端） | 必需（根项目默认建体引擎） | 图案底模的 2D 挤出与布尔 | 解压到 `tools\openscad_nightly\OpenSCAD-2026.11.23-x86-64\`，或设 `OPENSCAD_BIN` |
| 5 | OpenSCAD | 2021.01 x86-64 | 必需（text-stamp 建体）；根项目可选兜底 | 文字印章建体；根项目老件对照 | 解压到 `text-stamp\OpenSCAD\`；根项目兜底放 `tools\openscad\` |
| 6 | potrace | 1.16 win64 | 必需（`--vectorize potrace` 与 4 个测试） | 位图 → 矢量，直边保直 | 解压出 `potrace.exe` 放 `tools\potrace\potrace.exe` |
| 7 | text-stamp pip 包 | 见 `text-stamp\pyproject.toml` | 用文字印章时必需 | 读字体、GUI、测试 | 在 `text-stamp\` 内 `pip install -e ".[gui,dev]"` |
| 8 | Node.js | 任意 LTS | 可选 | 仅 `src\viewer\check_js.py` 检查 HTML 内脚本语法 | nodejs.org |
| 9 | Blender | 任意 | 可选 | 仅独立复核 STL，几何验收不依赖 | blender.org |

版本号是开发机实测值；`requirements.txt` 已按实测版本锁定，更新的版本未验证。虚拟环境、OpenSCAD、potrace 都不入 git，每台机器各自安装。

## 2. 根项目：图案印章 / 切模 / 平板件

在仓库根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` 内容：numpy、pillow、scipy、scikit-image、shapely、trimesh、mapbox-earcut（trimesh 三角剖分）、manifold3d（trimesh 布尔）、pytest。`src\tools` 下 4 个诊断预览脚本另需 matplotlib（可选，主流程不用）。

### OpenSCAD（根项目默认引擎）

1. 下载 nightly（约 68MB）：`https://files.openscad.org/snapshots/OpenSCAD-2026.11.23-x86-64.zip`
2. 解压到 `tools\openscad_nightly\OpenSCAD-2026.11.23-x86-64\`（目录里直接是 `openscad.com` / `openscad.exe`）。

探测顺序（`src\scad_engine.py: find_openscad`）：`OPENSCAD_BIN` 环境变量 → `tools\openscad_nightly\*\openscad.com` → `tools\openscad\` → PATH。

可选兜底 2021.01：`https://github.com/openscad/openscad/releases/download/openscad-2021.01/OpenSCAD-2021.01-x86-64.zip`，解压到 `tools\openscad\`。一个都找不到时 `--engine scad` 自动回退 mesh 引擎并打日志，不中断出件（取舍见 [openscad.md](openscad.md)）。

### potrace

下载 `https://potrace.sourceforge.net/download/1.16/potrace-1.16.win64.zip`，把 `potrace.exe` 放到 `tools\potrace\potrace.exe`（或 `--potrace-bin` / 环境变量 `POTRACE_BIN` 指定）。
只有 `--vectorize potrace` 和 `tests\test_vectorize_potrace.py`（4 个测试）用到；默认矢量化引擎 `contour` 不用它，缺它时那 4 个测试失败。

### 验证

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q tests
```

预期：`29 passed`（实测约 23 秒）。干净环境复测记录见 §4。

## 3. text-stamp：文字印章（子项目）

在 `text-stamp\` 目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[gui,dev]"
```

- 依赖来自 `text-stamp\pyproject.toml`：`fonttools`、`pillow`；`gui` 加 `tkinterdnd2`；`dev` 加 `pytest`、`pyinstaller`。
- `run.bat`（GUI 启动）依次找 `text-stamp\.venv313`、`text-stamp\.venv`，并检查 tkinter / PIL / fontTools 能导入、Python ≥ 3.10；所以建 `.venv` 即可。
- OpenSCAD 2021.01：解压到 `text-stamp\OpenSCAD\`（默认第一探测位）。探测顺序：`text-stamp\OpenSCAD\openscad.exe` → `D:\OpenSCAD\openscad.exe` → `C:\Program Files\OpenSCAD\openscad.exe`，也可用 `--openscad <路径>` 显式指定（见 `src\stampgen\paths.py: default_openscad`）。
- 字体：用仓库自带 `text-stamp\fonts\`，不用装进系统。授权与商用边界见 [fonts.md](../text-stamp/docs/guides/fonts.md) 与 [字体清单](../text-stamp/docs/guides/font-inventory.md)。

### 验证

```powershell
.\.venv\Scripts\python.exe -B -m pytest --ignore=tests/test_e2e.py
$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -m stampgen check
```

预期：快速层 `221 passed`（实测约 9 秒）；`check` 四项通过（OpenSCAD / 模板 / 字体解析 / fontconfig）。
`tests\test_e2e.py` 需 OpenSCAD 且约 3 分钟，按需单独跑。从仓库根目录按订单出件用 `tools\text_stamp_batch.py`。

## 4. 干净环境复测记录（2026-12-31）

按本文 §2、§3 在新建的两套临时虚拟环境（`tmp\setup_check\venv_root`、`tmp\setup_check\venv_ts`）里从零安装后验证：

| 验证项 | 结果 |
|---|---|
| 根项目测试（干净环境） | 29 passed（22.5 s） |
| 根项目流水线（合成图，走 OpenSCAD + `--svg`） | base / cutter / plate 三件 STL 水密，OpenSCAD 渲染 0.4 s，导出 lines.svg 与 preview.png |
| text-stamp 快速测试（干净环境） | 221 passed（8.6 s） |
| text-stamp 自检 `stampgen check` | OpenSCAD 2021.01、模板、字体解析、fontconfig 四项通过 |
| text-stamp 出件冒烟 | `stampgen batch --size 6 --max-width 60` 两枚 STL 正常生成 |

## 5. clone 之后本来就没有、需要各机自备的东西

`.gitignore` 已把下列内容排除在版本库外：`.venv\`、`text-stamp\.venv\`、`tools\openscad*\`、`tools\potrace\`、`text-stamp\OpenSCAD\`，以及运行期数据目录 `work\`、`inputs\`、`out\`、`print\`、`tmp*\`。

- 只 clone 仓库 = 只有代码和文档；不装 §1–§3 的依赖，任何命令都跑不起来。
- `work\`、`inputs\`、`out\`、`print\` 是客户图、订单与历史产物，不随仓库分发；自己用时新建即可（打样目录规范见 [.qoder/skills/3d-mold-maker/references/folder-layout.md](../.qoder/skills/3d-mold-maker/references/folder-layout.md)）。

## 6. 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 日志提示找不到 openscad、回退 mesh 引擎 | `OPENSCAD_BIN` 与 `tools\openscad_nightly\*\openscad.com` 都不存在；按 §2 放好 |
| `FileNotFoundError: 找不到 potrace.exe` | 按 §2 放 `tools\potrace\potrace.exe` |
| `No module named stampgen` | 没在 `text-stamp\` 里 `pip install -e ".[gui,dev]"`；临时绕过设 `PYTHONPATH=src` |
| `run.bat` 提示 `No usable text-stamp environment found` | `text-stamp\.venv` 缺 tkinter / PIL / fontTools 之一，或 Python 低于 3.10 |
| `stampgen check` 里 OpenSCAD 失败 | text-stamp 要 2021.01（不是 nightly）：解压到 `text-stamp\OpenSCAD\` |
| 干净环境测试失败 | 确认用的是按本文新建的 `.venv` 解释器；根项目测试的工作目录是仓库根目录，text-stamp 测试在 `text-stamp\` |
