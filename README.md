# 3D 印章流水线（凸版 / 粘土）

一张线稿 → 可直接切片的粘土饼干模具 STL。换图案只改 `--input`，其余参数复用。

三件分体：边框（切粘土外形）/ 底模（压图案）/ 手柄（单独打，**任何可打印件里都不带把手**）。尺寸链与依据见 [guides/parts.md](guides/parts.md)。建体默认走 OpenSCAD（nightly / Manifold），边框保留 trimesh 快路径；两条路一键切换，理由与实测见 [guides/openscad.md](guides/openscad.md)。

三条出件线：① 图案印章 / 切模（`src/stamp_pipeline.py`，本文主体，含凸模/凹模、印章口径、圆底、定位圈）；② 英文名文字印章（`text-stamp/` 的 stampgen，独立子项目，入口 [text-stamp/README.md](text-stamp/README.md)，按订单批量走 `tools/text_stamp_batch.py`）；③ 实心异形剪影整块切模（`tools/wing_mold.py`；pipeline 拿剪影当外框会退化成圆底，故单开一支）。

输出怎么找：新单按 `work/` 归档（`打样/`、`订单/`、`_inbox/`、`_实验/`、`_归档/`），目录规范以 `.qoder/skills/3d-mold-maker/references/folder-layout.md` 为准；历史批次仍在 `print/`（可打印件）+ `out/`（记录），根目录 `PRINT.md` 只覆盖这部分。单套 `preview.png` 自动出；要 3D HTML 时另跑 `src/viewer/make_viewer.py`，`batch_molds.py` 默认每套自动生成 `model.html`。旧布局细节见 [guides/output-layout.md](guides/output-layout.md)。

整套流程也打包成了 Skill：`3d-mold-maker`（仓库内 `.qoder/skills/3d-mold-maker/`），由 `SKILL.md` 规定打样/订单目录、镜像确认与两套流水线路由；批次归类与历史件迁移用 `.qoder\skills\3d-mold-maker\scripts\workspace.py`。

## 凸模还是凹模

默认出凸模（印章）：图案凸起，压到粘土上得到凹线。加 `--relief-mode sink` 就出凹模：图案沉成带 5° 脱模锥度的槽，压出来的成品图案是**凸**的。边框和手柄两套共用，只换底模；原理、锥度取值、深度上限与坑见 [guides/cavity.md](guides/cavity.md)。

```
python src\stamp_pipeline.py --input inputs\bakers_framed.png --out out\bakers_cav --size 85 --relief 2.5 --relief-mode sink --base-thickness 4.0
```

## 版本与备份

仓库为公开仓库 [raomy637/3d-stamp-print](https://github.com/raomy637/3d-stamp-print)。2026-12-31 已从全部历史中移除 `out/`、`print/`、`inputs/`（旧历史镜像在仓库外 `D:\opencode\3D-stamp-print-backups\20261231-before-history-clean.git`）。什么能推、什么不能推见 [docs/push-policy.md](docs/push-policy.md)：按明确路径暂存、核对 `git diff --cached --name-only`，提交前跑 `python tools\check_pushable.py --staged`，只推 `main`。

新订单与样件留在 `work/`，原始资料按清单独立备份到仓库外（见 [docs/phase1.md](docs/phase1.md)）。批次生产使用新的版本目录；遇到报错先读 `batch-failure-*.txt` 与单件记录，只有全批验收通过后才更新交付。

## 文件

| 路径                             | 作用                                                                                                                           |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------- |
| `src/stamp_pipeline.py`        | 线稿 → 底模 STL + 边框 STL + 清单 + 预览图 + 可选 SVG；支持凸模/凹模、印章口径、圆底、定位圈、potrace 矢量化 |
| `src/scad_engine.py`           | OpenSCAD 后端：多边形 → `polygon()` 模块 → 渲染 STL，`-D` 传参 |
| `src/locator_ring.py`          | 定位圈几何：底模顶面凸一圈墙 + 中间实心浅坑（默认不打穿）；口径见 skill 的 `references/locator-ring.md` |
| `scad/`                        | 参数化模板：`base.scad` / `cutter.scad` / `handle.scad` |
| `src/make_handle.py`           | 手柄 STL（可 `--count` 联排，一次打一批） |
| `src/make_print_index.py`      | 扫 `print/` 生成根目录 `PRINT.md`（旧批次打印总表，兼容 `jobs/<批次>/<单号>/` 两级） |
| `src/batch_molds.py`           | 旧批次批量出模：清单 CSV → 并行 N 路 → 配对目录 + 批次 `INDEX.md` / `batch.json`（旧 `print/` 批次与 `--limit` 试跑用，新订单改用 `tools/run_batch.py`） |
| `tools/`                       | `run_batch.py` 订单批量唯一入口（`plan.json` → 8 路建模 ∥ 4 路花瓣 → 收件移动改名 → 剖面抽检 → 阈值验收 → `_交付` + zip + `INDEX.md` + `timing.json`，13 套实测约 2 分钟）・`wing_mold.py` 实心异形剪影整块切模（可带定位圈）・`text_stamp_batch.py` + `text_stamp_layout.py` 文字印章按订单目录批量出件・`protect_assets.py` 私有资产快照到仓库外并 SHA-256 复核 |
| `src/viewer/make_viewer.py`    | 把 STL 打包成单文件离线 HTML 预览（可带边框 / 手柄；默认叠放装配视角）；`check_js.py` 用 Node 查脚本语法（可选） |
| `src/tools/`                   | `petal_crop.py` 花瓣稿 PNG（17 瓣等径）・`raster_to_svg.py` 位图封顶・`svg_shrink.py` 矢量收缩・`monoline_normalize.py` 细线归一・`cutter_profile.py` 切模剖面反测（三段厚度/台阶/内腔）・手柄对比件与剖面图；逐条命令见 skill 的 `references/pipeline-commands.md` |
| `text-stamp/`                  | 英文名文字印章子项目（stampgen：GUI + CLI，自带 `.venv`、`README.md`、`AGENTS.md`）；见 [text-stamp/README.md](text-stamp/README.md) |
| `tests/`                       | pytest 回归 29 项（`-m pytest -q tests`）：几何、命名、批次交付、定位圈、矢量化、资产保护；只用临时目录与合成输入 |
| `work/`                        | 现行数据根：`打样/`、`订单/<日期>/<单号>/`、`_inbox/`、`_实验/`、`_归档/`；已 gitignore |
| `print/`                       | 旧批次可打印件：`standard/` 标准手柄、`jobs/<job>/` 单套、`test/` 实验件 |
| `out/`                         | 旧批次记录：`<job>/` 报告/预览/HTML、`handles/`、`_archive/` |
| `guides/`                      | `setup.md` 新机装依赖・`parts.md` 尺寸链・`cavity.md` 凹模・`printing.md` 切片・`openscad.md` 引擎・`batch.md` 批量・`design-rules.md` 四条口径・`output-layout.md` 输出约定 |
| `inputs/`                      | 源图 |
| `requirements.txt`             | 根项目 Python 依赖（按实测版本锁定）；完整环境与外部软件见 [guides/setup.md](guides/setup.md) |
| `CHANGELOG.md`                 | 版本变更与决策记录 |

## 它做的事

```
线稿 PNG ─► 二值化/去噪 ─► 外框识别 → 底面轮廓 ─► 线宽体检 ─► 矢量化(含孔洞) ─► 镜像 X ─► 缩放到 --size ─► 居中
     ├─► 2D 布尔 + 挤出（OpenSCAD nightly / Manifold，可回退 mesh）─► 底模 STL（水密）
     └─► 同轮廓 buffer(墙/翼缘) ─► 外表面收成垂直刃口 ─► 边框 STL（水密）
```

| 关键点    | 说明                                                |
| ------ | ------------------------------------------------- |
| 外框自动分离 | 闭合的边框连通块会变成底面轮廓（扇贝边 / 圆 / 异形都继承），框体本身丢弃，不再留一道多余凸筋 |
| 细线安全   | 先统计每个部件实际线宽，只把本来印不出来的部件按骨架加粗，粗笔画一个字不动             |
| 默认镜像   | 凸印章必须镜像压出来才正读，`--no-mirror` 可关                    |
| 水密单体   | 底板与浮雕先在 2D 布尔再梯形拉伸、manifold 并集，导出单一封闭网格，切片器不用修面   |
| 边框同源   | 边框内腔用同一个底面轮廓（不缩），底模按环隙内缩，切出来的粘土和压上去的图案严格对位        |

## 安装依赖

新机器从零搭建（Python 包、OpenSCAD nightly / 2021.01、potrace、text-stamp 子项目）见 [guides/setup.md](guides/setup.md)。根项目只需两行：`python -m venv .venv` → `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`；找不到 OpenSCAD 时 `--engine scad` 自动回退 mesh 并提示。

## 用法

```
# 1) 底模 + 边框：成品 85mm，浮雕 2.5mm，附带分层 SVG 和预览图
python src\stamp_pipeline.py --input inputs\bakers_framed.png --out out\bakers_v5 --size 85 --relief 2.5 --svg
#    → print\jobs\bakers_v5\{base,cutter,plate}.stl（能打印；plate = 底模套边框同盘）
#      out\bakers_v5\（MANIFEST / report / preview / lines.svg）
python src\stamp_pipeline.py --input 图案.png --out out\xxx --relief-mode sink          # 凹模：成品凸起，带 5° 脱模锥度
python src\stamp_pipeline.py --input 图案.png --out out\xxx --no-cutter --min-stroke 0.9   # 只要底模；0.4 喷嘴细线拉到 0.9
python src\stamp_pipeline.py --input 图.png --out out\xxx --frame-mode ignore --round-rim 8   # 丢框强制圆底，外接圆等距留白 8
python src\stamp_pipeline.py --input 图.png --out out\xxx --size 15 --size-ref art --base-shape fit --base-edge 3 --no-cutter --vectorize potrace   # 印章口径：--size=图案外框，浮雕默认 6 / 底座 10
python src\stamp_pipeline.py --input 图.png --out out\xxx --size 90 --thr 128 --locator-ring 5 --locator-wall 1.0 --locator-h 1.0   # 底模顶面定位圈（凸墙 + 实心浅坑，不打穿）

# 2) 手柄（标准件，只在换尺寸时才重跑；平时直接打 print\standard\ 里现成的）
python src\make_handle.py                      # 定稿单件 -> handle_straight.stl（φ10/φ15×25）；--count 6 联排；--count 12 --cols 6 一盘；--style dome 对照款
python src\tools\handle_layer_test.py          # 层高对比件 3 个一排 -> print\test\handle_layer\
python src\tools\preview_handle_styles.py      # 三款剖面图 -> out\handles\handle_styles.png

# 3) 看旧批次总表 / 体检 print\ 里能不能直接打
python src\make_print_index.py                 # 刷新 PRINT.md；加 --check 只查不改，退出码 0 = 全部可打

# 4) 订单批量（唯一入口）
python .qoder\skills\3d-mold-maker\scripts\workspace.py plan --root work --kind order ^
  --batch 20261202_multi --inbox work\_inbox\20261202_multi --date 20261202 ^
  --manifest work\_inbox\20261202_multi\manifest.csv --format json --json-out work\_inbox\20261202_multi\plan.json
python tools\run_batch.py --plan work\_inbox\20261202_multi\plan.json --apply
#   默认 8 路建模 ∥ 4 路花瓣、scale 3、potrace、17 瓣强制规整、SVG 开、剖面每档抽检 1 件、出 _交付/ + zip + INDEX + timing

# 5) 旧 print/ 批次兼容（新订单不用）
python src\batch_molds.py --batch xmas40 --list inputs\batch_xmas40.csv --jobs 8
python src\batch_molds.py --batch xmas40 --list inputs\batch_xmas40.csv --limit 2   # 先试跑两套
```

订单批量实测（13 套 / i5-13400）：**119 秒、0 失败**；逐段耗时为 建目录 0.3s、建模∥花瓣 56s、收件 0.1s、剖面抽检 50s、验收 10s、打包+INDEX 2s，明细在该批次 `timing.json`。旧流程（建模串行 + 花瓣串行 + 剖面全测 + 复制 STL + 逐张看图）约 12 分钟。`run_batch.py` 常用开关：`--workers/--petal-workers`、`--no-petals`、`--frame-mode ignore --round-rim MM`、`--no-svg/--no-preview`、`--skip-profile/--profile-all`、`--no-zip/--zip-name`、`--keep-scaled`；逐条命令、输出目录与失败码见 skill 的 `references/pipeline-commands.md`。

旧批次 CSV 清单（`item,input,size,relief,mode` 五列，缺省 85 / 2.5 / raise）只管起名，路径由脚本拼：每套落在 `print/jobs/<批次>/<单号>/{base,cutter,plate}.stl`，记录在 `out/<批次>/<单号>/`，总表是 `out/<批次>/INDEX.md`。实测 i5-13400 / 8 路：10 套 22s、40 套 61s。命名规则与失败处理见 [guides/batch.md](guides/batch.md)。

## 参数

| 参数                     | 默认         | 说明                                                        |
| ---------------------- | ---------- | --------------------------------------------------------- |
| `--size`               | 85         | 成品外形 = 边框内腔 mm；底模自动内缩 2×`cutter_clearance`                |
| `--base-thickness`     | 3.0        | 底板厚度 mm（切模件 3；`--size-ref art` 印章件不传时取 10） |
| `--relief`             | 2.5        | 图案凸起高度 / 凹模槽深 mm（切模件 2.5；`--size-ref art` 印章件不传时取 6）。凹模要 2.5 槽深需 `--base-thickness 4.0`（底留 1mm） |
| `--relief-mode`        | raise      | `raise`= 印章（成品凹线）；`sink`= 凹模（成品凸起，带脱模锥度）                  |
| `--size-ref`           | part       | `--size` 指什么：`part`=成品外形 / 边框内腔（切模口径）；`art`=图案最大外框（印章口径，底座 = 图案 + 2×`--base-edge`，源稿外框丢弃） |
| `--base-edge` / `--base-shape` / `--corner-r` | 3 / fit / 3 | 仅 `--size-ref art`：图案外框到成品外沿等距边 mm / 底座形状 `fit` 圆角矩形・`square`・`round`・`silhouette` / 圆角半径（不超短边一半） |
| `--stroke-cap`         | 0（关）      | 实验项：按骨架收细宽笔画；转角多的字母会形变，量产件不要用。防蜂窝请靠 100% 填充 |
| `--engine`             | scad       | 建体引擎：`scad`=OpenSCAD/nightly Manifold（默认，渲染 1s）；`mesh`=旧 trimesh（回退用） |
| `--cutter-engine`      | mesh       | 边框引擎：`mesh` 0.5s 水密；`scad` nightly 0.4s 但非水密，固定 mesh |
| `--cavity-draft`       | 5.0        | 凹模槽壁外张锥度 °；0 = 垂直墙（会拽断细线）；阶梯段数由 `--cavity-segments` 控制 |
| `--margin`             | 1.2        | 底面轮廓相对图案外扩的边距 mm                                          |
| `--round-rim`          | 取 `--margin` | 圆底件（`--frame-mode ignore/keep`）图案外接圆到圆边的等距留白 mm；8=徽章观感，6 偏满，10 大留白 |
| `--cutter-wall`        | 1.6        | 主体壁厚 mm（刃口后面那段；0.4 喷嘴 4 条 0.42 墙正好 1.6，刚性靠它）。>1.5 只做身、不能当刃 |
| `--cutter-height`      | 15         | 边框总高 mm = 切割高度，定稿 15（1.5cm）；旧默认 12 已废                |
| `--cutter-edge`        | 0.8        | 刃口厚度 mm（翻转后切面团那面；主流 0.6–1.0，越薄切得越干净）                |
| `--cutter-edge-mode`   | vertical   | 刃口形态：`vertical` 外壁一次收薄后垂直到底（零斜面）；`taper` 旧 8 段阶梯（已弃）  |
| `--cutter-edge-h`      | 3.0        | 薄刃段高度 mm（翻转后就是切进粘土的深度，主流 3–4）                           |
| `--cutter-flange-w/-t` | 4.0 / 2.0  | 底部翼缘宽 / 厚 mm（贴床防翘 + 翻过来当握边；刚度有一半来自这圈唇边）              |
| `--cutter-clearance`   | 0.8        | 底模与边框内腔的单边间隙 mm（0.4 打完实测卡死，0.8 才有净间隙）                 |
| `--no-cutter`          | 关          | 不出边框 STL                                                  |
| `--print-dir`          | print      | 可打印 STL 落到哪个目录                                            |
| `--job`                | `--out` 末段 | 打印目录里的单号；批量时写 `批次/单号`（落两级目录）                          |
| `--no-index`           | 关          | 跳过刷新 PRINT.md（批量并行时用，批次结束刷一次）                            |
| `--min-stroke`         | 0          | 最小线宽 mm。0.4 喷嘴填 0.9，0.2 喷嘴填 0.55                          |
| `--grow`               | 0          | 图案整体外扩 mm，慎用（会让字糊在一起）                                     |
| `--close-gap`          | 0          | 窄缝闭合 mm：轮廓上窄于 2×该值的凹口/细缝填实成实心（粘土件不再挤出多余泥）。黏土模建议 1.5 |
| `--hole`               | 无          | 打孔定位通孔，`COL,ROW,孔径mm`（COL/ROW 是**输入位图像素坐标**，左上原点），可重复；底模开通孔、浮雕件同步让位 |
| `--void-mask`          | 无          | 挖空区掩码 PNG（黑=挖掉，与 `--input` 同尺寸同原点）：边框在洞口长出内岛闭合刃；底模按 `--void-base` 决定留洞还是留料 |
| `--void-base`          | both       | `both`=底模同位置也开洞（粘土真镂空）；`cutter`=只边框长内岛刃、底模整片（粘土上是一个闭合的三角线，泥不往外漏） |
| `--island-bridge`      | 3.0        | 内岛刃与外壳的顶桥宽度 mm（只在顶部 2mm，翻压不碰泥）                          |
| `--pocket`             | 无          | 环形沉台 `CX,CY,RIN,ROUT,DEPTH`（**模型 mm**，可重复；负数坐标写 `--pocket=-1.6,...`）；底模顶面铣环 → 粘土压出立体凸环 |
| `--locator-ring`       | 关          | 定位圈内径 mm（给了才做，常用 5）：底模顶面**凸**一圈墙 + 中间实心浅坑（**默认不打穿**），与 `--pocket` 方向相反；配套 `--locator-wall` 1.0 / `--locator-h` 1.0 / `--locator-clear-top` 3.0 / `--locator-at top-center\|X,Y` / `--locator-through`（打穿，仅吸管穿孔） |
| `--rim-w` / `--rim-h`  | 0 / —      | 一体式外沿凸边框宽 mm（分体切模不用它）/ 边框比浮雕顶面再高出的量 mm |
| `--frame-mode`         | silhouette | `silhouette`= 框→底轮廓并丢弃；`keep`= 框保留成浮雕；`ignore`= 丢框用圆底     |
| `--frame-regularize` / `--frame-petals` | auto / 检测 | 花瓣框自动规整：只处理明显大小/间距不均；`off` 保留，`force` 强制，`--frame-petals N` 指定瓣数；生成 `frame_check.png` |
| `--vectorize`          | contour    | 矢量化引擎：`contour` 逐像素描边（单套默认）；`potrace` 直线保直 + 曲线平滑、不改线宽（`run_batch` 默认）；子项 `--potrace-bin` / `-alpha` / `-opt-tol` / `-chord` / `-turd` |
| `--scale`              | 1          | 先放大原图（低分辨率细线补救）；potrace 矢量化时 1254px 原生稿用 3，极端保真 4、勿超 4 |
| `--no-mirror`          | 关          | 关掉镜像（只做摆件时用）                                              |
| `--thr` / `--invert`   | 自动 / 关     | 手动二值阈值 0–255（稀疏黑线图自动阈值会取 0、前景 0%，要显式给 `--thr 128`）/ 白线黑底时打开 |
| `--simplify`           | 0.02       | 曲线简化容差 mm，越大面数越少、越硬                                       |
| `--svg`                | 关          | 同时导出分层 SVG（`lines.svg` + `art_potrace.svg`；`run_batch` 默认开） |
| `--no-preview`         | 关          | 跳过 `preview.png` 渲染（单套省约 4.5s） |

## 输入图要求

单色线稿、黑白对比清晰、线条最好闭合；带扇贝边或圆框的图直接可用，框会被吃掉。不适合照片、渐变灰度、需要多色分层的插画（那种应该走 "图像→浮雕高度贴图"，不是本工具）。要竞品那种"每条线顺笔画走线"的细线观感：**有 SVG 就交给 `src/tools/svg_shrink.py` 做矢量收缩**（几何零漂移，只改线宽），只有位图时用 `src/tools/monoline_normalize.py`；外框单环且可单独加粗（只取剪影），见 [guides/design-rules.md](guides/design-rules.md) 第 5 条；粗线存量件继续走 100% 填充 + 8 墙。

## 手柄：独立标准件，一次打一批

| 项  | 值                                 |
| -- | --------------------------------- |
| 底盘 / 握柄 | φ15 × 1.5mm 底盘（粘接面 176.7mm²）；φ10 直筒，直角台阶起，顶 R3 圆角（留 φ4 平顶） |
| 总高 / 网格 | 25mm（捏着按，不占地方）；1,344 面，水密，2.05 cm³/ 个 |

底模每张图都要重做，手柄是一套配所有图案的零件：一体打印且图案朝上时手柄必然悬空要支撑，主流做法（MakerWorld 的 Cat Paw 印章、Instructables 曲奇模）都是手柄站立打印 + 502 粘背面；分件还能换图案不重打手柄、坏一个只补一个。粘接：两平面酒精擦净 → 底模背面中心涂一圈 502 → 底盘压上保持 30 秒。

剖面在 `make_handle.py` 里就是一个 `(半径, 高度)` 数组，改一行重跑即可。**定稿款&#x20;**`straight`**：握柄 φ10 + 底盘 φ15 + 高 25 + 顶 R3**，斜面占比 7.7%。`dome`（61.6%）与 `column`（9.3%）只作留档，不投产；批量用 `--count 6/12`，出盘 `--cols 6`（130×38 更稳）。

## 边框：独立切模

| 项       | 值                                     |
| ------- | ------------------------------------- |
| 内腔      | `--size`（= 切出来的粘土尺寸），全程不缩                    |
| 剖面      | 刃 0.8 × 最上 3mm → 主体壁 1.6（翼缘面到 12）→ 刃口段 12–15，**上薄下厚** |
| 刃口      | 0.8mm，`--cutter-edge-mode vertical` 零斜面；薄才切得干净，刚性由后面 1.6 的主体壁给 |
| 翼缘      | 4.0 × 2.0mm，贴床防翘 + 翻过来当握边（刚度有一半来自这圈）       |
| 网格      | house 101.6 件：内腔 101.6×101.3、外径 104.8、翼缘 112.8、74.7k 面、水密、9.91 cm³ |

边框与底模不连在一起：边框是「薄刃 + 厚身 + 厚唇边」三段的独立切模，负责切出粘土外形；底模负责压图案，两件靠 0.8mm 环隙对位。使用顺序：边框扣在粘土上压到底 → 底模图案朝下滑进内腔 → 手掌压手柄 → 连边框一起拿起，粘土留桌上。**改厚度只往外长，内腔不许动**（内腔 = 成品尺寸，也是底模的唯一依据，所以换壁厚不用重出底模）。参数出处见 [guides/parts.md](guides/parts.md)。

## 工艺口径（2026-11-25 定稿四条 + 2026-11-27 线宽条，出件前先确认）

镜像按“翻压/正压”定、窄缝实心、圆环铣沉台、轮廓闭合但中间要洞走 `--void-mask`、线宽粗线靠切片细线靠源稿——判据、参数与坑都在 [guides/design-rules.md](guides/design-rules.md)，此处不重复。

## 打印朝向与切片

底模平板贴床、图案（或凹槽）朝上、追求平整印面用光面 / 玻璃板（纹理 PEI 会把纹路翻印到印面）；边框翼缘贴床、刃口朝上，打完翻过来用；手柄底盘贴床直立。三件都免支撑。切片：底模 0.2 喷嘴 / 0.10 层高 / **100% 填充（底线）+ 0.4 喷嘴时 8 墙（0.2 喷嘴线宽细、以填充为准）** / **Arachne + 6 顶壳** / **顶面不熨烫**（熨烫会把窄浮雕熨塌，实物上看着像线条断开），只有 0.4 喷嘴时先加 `--min-stroke 0.9`；边框与手柄的层高、brim、后处理见 [guides/printing.md](guides/printing.md)。4 墙只覆盖 1.68mm，2–3mm 宽笔画中间仍留缝，填充一旦不是 100% 就会蜂窝；0.4 喷嘴 8 墙可把 3mm 以内笔画压成纯墙。

## 已知限制

| 限制          | 现状                                                                                       |
| ----------- | ---------------------------------------------------------------------------------------- |
| 边框与底模无机械限位  | 靠人手对位 + 0.8mm 环隙；要 "扣上就对齐" 得加对位卡扣，尚未做（`--locator-ring` 是底模顶面的挂件定位圈，不是底模/边框对位结构） |
| 手柄无定位销      | φ15 平面粘接，手涂 502 容易粘偏（粘接面 176.7mm²，别把胶涂到边缘外）                                              |
| 外框识别 / 重叠部件 | 外框靠 "铺满整图 + 闭合环" 判，四边装饰不闭合时用 `--frame-mode ignore` 兜底；`unary_union` 会合并重叠图案，近而不接的保留为独立浮雕 |
