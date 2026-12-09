# 两套流水线的命令与参数

工作目录始终是仓库根 `D:\opencode\3D-stamp-print`；宠物浮雕程序用绝对路径，不切换工作区。

印章线解释器优先用仓库内 `.venv\Scripts\python.exe`（本机已装齐依赖，`.venv` 已 gitignore）；只有该路径不存在时才回退 `python`，并先跑依赖自检。

## 依赖自检

印章线：

```text
.venv\Scripts\python.exe -c "import numpy,PIL,scipy,skimage,shapely,trimesh,mapbox_earcut,manifold3d"
```

缺包时报告具体缺项，按 README 安装；不要静默替换环境。OpenSCAD 优先用 `tools\openscad\openscad.exe`。

宠物浮雕：

```text
D:\opencode\3Dprint\pet-relief\.venv\Scripts\python.exe D:\opencode\3Dprint\pet-relief\reliefgen.py check
```

只允许把依赖装进 `pet-relief\.venv`，不改全局 Python。

## 印章线：单套

```text
.venv\Scripts\python.exe src\stamp_pipeline.py --input "inputs\图.png" --out out\<job> ^
  --size 85 --relief 2.5 --relief-mode raise ^
  --close-gap 1.5 --cutter-clearance 0.8
```

- 日志每行带累计秒（`[   9.3s] …`），跑完直接看出哪一步吃时间；`--no-preview` 省 4.5s，`--svg` 落 `lines.svg` + `art_potrace.svg`（只 +0.2s，批量默认开）。
- `--relief-mode raise`：凸模，成品凹线；`sink`：凹模，成品凸起，默认 5° 脱模锥度。槽深受底板限制（`min(relief, base-1)`），要 2.5 槽深需 `--base-thickness 4.0`，否则日志会提示并压到 2.0。
- 默认镜像；只有确认过“正压”才加 `--no-mirror`。
- 外轮廓：默认 `--frame-regularize auto`；明显大小瓣会按检测到的瓣数规整，生成 `frame_check.png`。`off` 保留原轮廓，`force` 强制，`--frame-petals N` 指定瓣数。
- 常用：`--min-stroke 0.9`（0.4 喷嘴）、`--no-cutter`、`--no-mirror`。
- 切模默认已是定稿剖面：`--cutter-edge 0.8`（刃，最上 3mm）+ `--cutter-wall 1.6`（主体壁）+ `--cutter-flange-w 4 --cutter-flange-t 2`（翼缘）+ `--cutter-height 15`。只有客户明确要求更软/更利时才动，且**内腔不许改**（成品尺寸），改厚度只往外长——这样 `base.stl` 不用重出，只重出 `cutter.stl` / `plate.stl`。
- 有 SVG 源稿优先走矢量收缩：`.venv\Scripts\python.exe src\tools\svg_shrink.py --input 设计.svg --out 细线.png --size 101.6 --target-mm 0.6 --frame-mm 1.5`（描边式改 stroke-width、填充式做距离变换腐蚀，几何零漂移；外框单独加粗到 ≥2% 图幅，否则底面退化圆）。再跑单套命令，**不加 `--stroke-cap`**；切片默认 2–3 墙 + Arachne。核验 `frame.reason != no_frame`、工具输出「实测线宽 mm」≈目标（report 的 stroke_stats 取连通块最大宽度，含交叉鼓包，偏大属正常）。
- 位图 → 高质量 SVG（保线宽、真平滑，**默认走这条**）：
  `.venv\Scripts\python.exe src\stamp_pipeline.py --input 原图.png --out out\<job> --vectorize potrace --scale 3 --potrace-alpha 1.0 --potrace-opt-tol 0.2 --potrace-chord 0.002 --potrace-turd 0.4 --size 101.6 --simplify 0.001 --frame-regularize force --frame-petals 17`（potrace 已固化在 `tools\potrace\`；`--scale` 1254px 原生稿默认 **3**，2000px 重建稿用 2，别超 4；`--potrace-chord 0.001` 面数再翻倍）。核验 `report.json` 的 `vectorize.engine == "potrace"` + 线宽未变，判据见 `references/vectorize-potrace.md`。**不要**在这个场景用 `--cap-mm` / `cap_stroke_width`：骨架重绘会把直边做弯、端头做球头。
- 只有客户明确要求「线变细 + 线宽封顶」时才用 `raster_to_svg.py`：`.venv\Scripts\python.exe src\tools\raster_to_svg.py --input 原图.png --out-svg 图_1mm.svg --out-png 图_1mm.png --report 图_1mm.json --size 101.6 --cap-mm 1.0 --frame-mm 1.5 --px 2000`（骨架逐点半径封顶，**只压不涨**；外框按检测瓣数等径重建）。先跑 `tests\test_raster_to_svg.py` 六项全 PASS 再 build，**不加 `--stroke-cap`**。核验看工具打印的「实测线宽」（中位 ≤ cap+0.10），不要看 report 的 `stroke_stats_mm`。**出模一律 `--px 2000`**：3000px 顶点翻倍会触发 OpenSCAD 并集失败、`cutter/plate` 水密变 False。
- monoline 位图件（只要整体变细、不要求封顶）：`.venv\Scripts\python.exe src\tools\monoline_normalize.py --input 原图.png --out 细线.png --size 101.6 --target-mm 0.6`（代码中心线归一，目标线宽受源稿最密间距限制，见 `references/monoline-source.md`），命令同上**不加 `--stroke-cap`**；切片默认 2–3 墙 + Arachne。核验 `frame.reason != no_frame` 且 `stroke_stats_mm.max <= 1.3`。
- 输出：`print\jobs\<job>\base.stl`、`cutter.stl`、`plate.stl`（底模同心套在边框内腔、同一文件）；`out\<job>\` 内 `report.json`、`preview.png`、`MANIFEST.md`、`lines.svg`/`art_potrace.svg`（`--svg`）、`frame_check.png`。单套不自动出 `model.html`，需要时另跑 `src\viewer\make_viewer.py` 写到 `out\<job>\model.html`。经 `collect`/`run_batch` 落到订单目录后统一改名 `<item>_base.stl` 等。
- `plate.stl` 与分开件同时生成，不是替代；`--no-cutter` 时没有合盘。

## 印章线：只出印章（`--no-cutter`）· 尺寸按图案

```text
.venv\Scripts\python.exe src\stamp_pipeline.py --input "原图.png" --out out\<job> ^
  --size 15 --size-ref art --base-shape fit --base-edge 3 --corner-r 3 ^
  --relief-mode raise --no-cutter --vectorize potrace
```

- `--size-ref art`（2026-12-07 新增）：`--size` = **图案最大外框**，不是底座；底座 = 图案 + 2×`--base-edge`（默认 3mm）。
- 印章默认：**浮雕 6mm、底座 10mm**（不传 `--relief` / `--base-thickness` 时按 art 口径自动取；切模件仍 2.5 / 3）。
- `--base-shape`：`fit`（默认）= 图案外框 + 2×edge 的圆角矩形；`square` = 边长 `--size` + 2×edge；`round` = 图案外接圆 + edge；`silhouette` = 沿剪影外扩 edge。`--corner-r` 默认 3（自动不超过短边一半）。
- 源稿**不用**再伪造外框：art 口径会丢弃源稿外框（只当废线），底座直接由参数生成。
- 交付同时报两个尺寸：`report.json` 的 `art_size_mm`（图案）与 `base_size_mm`（底座）；件名带图案尺寸（`15mm_HEARTS`）。
- 老口径 `--size-ref part`（默认）不变：`--size` = 成品 / 边框内腔，订单批量仍走这条。

## 印章线：圆底件（同一图案改圆形）

```text
.venv\Scripts\python.exe src\stamp_pipeline.py --input "原图.png" --out out\<job> ^
  --size 90 --relief 2.5 --frame-mode ignore --round-rim 8
```

- `--frame-mode ignore`：丢掉扇贝/异形外框，成品 = **φ--size 的圆**；框体不进图案，圆边不留多余筋。
- `--round-rim MM`：图案**外接圆**到圆边的等距留白（不是方框留边）。默认取 `--margin`（1.2），圆底件必须显式给值：**8 = 徽章观感**、6 偏满、10 大留白。留白是等距的：按外接圆缩放，对角方向也吃不掉白边。
- `report.json` 记 `round_rim_mm` 与 `art_diameter_mm`；`frame.reason` 写 `frame_mode_ignore`（与源稿真的没外框的 `no_frame` 区分，后者仍要停）。
- 圆版**不出 17 瓣花瓣稿**（花瓣稿是从扇贝框推的，附上去客户会拿错）：单套跳过 `petal_crop.py`，批量加 `--no-petals`。
- 批量同一个图案出圆版：`run_batch.py --plan ... --frame-mode ignore --round-rim 8 --no-petals`，验收会实测浮雕最高点外接圆、核对留白与设定差 ≤0.35mm。
- 尺寸链不变：内腔 = `--size`，底模仍按 `cutter_clearance` 内缩（90 的圆 → 底模 φ88.4）。

## 印章线：定位圈（底模凸墙 + 实心浅坑，默认不打穿）

```text
.venv\Scripts\python.exe src\stamp_pipeline.py --input "原图.png" --out out\<job> ^
  --size 90 --thr 128 --locator-ring 5 --locator-wall 1.0 --locator-h 1.0 --locator-clear-top 3
```

- `--locator-ring DIA`：内径，给了才做（常用 5）。`--locator-wall` 墙厚（默认 1.0，贴边自动收窄）、`--locator-h` 墙高 = 盲坑深（默认 1.0）、`--locator-clear-top` φDIA 圆顶距成品轮廓（默认 3.0）、`--locator-at top-center|X,Y`。
- **默认不打穿**；只有要「吸管从孔里穿下去绑绳」才加 `--locator-through`（euler 由 2 变 0）。
- 环长在底模**平坦顶面**（凸模 = `base_thickness + relief`，凹模 = `base_thickness`），成品总高 +`--locator-h`。
- `report.json` 落 `locator_ring`（dia/wall/outer_dia/height/through/pit_depth/center/clear_top/ring_out_to_edge/expected_volume_mm3）；体积闭式差 <0.5%。异形剪影走 `tools\wing_mold.py`（参数同名）。口径与坑见 `references/locator-ring.md`。

## 印章线：花瓣稿 PNG（每套必出）

```text
.venv\Scripts\python.exe src\tools\petal_crop.py --input "work\...\原始图\图.png" --petals 17 --stem <款式名>
```

- **一律 17 瓣**：源稿是 16/18/其它瓣数都重建成 17 等径（`--petals 0` 才回到自动检测）；默认 2000×2000、画布紧贴花瓣（峰顶顶到边）。
- 产物与该款式原图同目录：`<名>_petals_line.png`（A 带黑线，透明）、`_line_white.png`、`_petals_noline.png`（B 无黑线白花瓣，透明）、`_noline_white.png`、`_petals_preview.png`（四栏对照）、`_petals_fit.png`（红线叠原稿）、`petal_crop_report.json`。
- 多张一起：`--input a.png b.png`；瓣数拿不准先 `--petals-candidates` 出候选叠图。
- 出模用 A 类；B 类删了外框线，直接喂 `stamp_pipeline` 会 `frame.reason=no_frame` 退化圆底。
- `run_batch.py` 已把这一步做成 4 并发的一环（13 套约 27s）；只有手跑单套或补出时用本命令。

## 印章线：批量（订单唯一入口）

```text
.venv\Scripts\python.exe tools\run_batch.py --plan "work\_inbox\<批次>\plan.json" --apply
```

- 前置：`workspace.py plan ... --json-out work\_inbox\<批次>\plan.json`，确认 item／款式名／镜像／尺寸／浮雕后再跑；`--apply` 负责建目录+复制原图（不申请 apply 则假定目录已建好）。
- 默认就是本批口径：`--workers 8`、`--petal-workers 4`、`--scale 3`、`--vectorize potrace`、`--petals 17`、`--frame-regularize force`、SVG 开、剖面每档尺寸抽检 1 件、出 zip。
- 常用开关：`--no-svg`、`--no-preview`（省预览渲染）、`--keep-scaled`（保留 `.v1_scaled.png`，默认删）、`--skip-profile`、`--profile-all`（逐件实测剖面）、`--no-zip`、`--zip-name`、`--scale 4`、`--petals N`、`--frame-regularize auto|off`、`--workers/--petal-workers`、`--frame-mode ignore`、`--round-rim MM`、`--margin MM`、`--no-petals`。
- 批次根 = 订单号目录（单款式就是 `订单\<日期>\<订单号>\`；多款式取其父级），`_交付\`、zip、`INDEX.md`、`timing.*` 都落在这里，同一天第二单不会互相覆盖。
- 产物：`<item>\打印模型\<item>_{base,cutter,plate}.stl`；`<item>\_记录\`（`report.json`、`<item>_preview.png`、`<item>_frame_check.png`、`<item>_cutter_profile_check.*`、`MANIFEST.md`、`pipeline.log`、`lines.svg`、`art_potrace.svg`、`scad/`）；`<item>\原始图\`（原图 + 6 张花瓣 PNG + petal_crop_report.json）；批次根 `INDEX.md`、`preview_all.png`、`timing.json`、`timing.md`、`_交付\`（平铺硬链接）、`<订单号>_STL.zip`。
- 收件是**移动+改名**（`workspace.py collect --prefix-models --move-models`），`print\jobs\<job>`、`out\<job>` 不留双份；STL 只存订单目录一份。记录图（preview/frame_check/cutter_profile_check）随后统一加 `<item>_` 前缀。
- 失败即停：建模失败返回 2（打印日志路径）、花瓣失败 3、验收 FAIL 4（INDEX 逐件写原因）。
- 实测（13 套 / i5-13400 / 16 线程）：总 **119s** = 建目录 0.3 + 建模∥花瓣 56 + 收件 0.1 + 剖面抽检 50 + 验收 10 + 记录改名 0.0 + 打包 2 + INDEX 0.3。旧顺序流程相同产物约 10 分钟（建模 5.0min + 花瓣 68s + 剖面全测 3.2min + 复制/审图）。
- `src\batch_molds.py` 只保留给 `print/` 旧批次与 `--limit` 试跑，新订单不再用。

## 宠物浮雕：准备与标注

```text
D:\opencode\3Dprint\pet-relief\.venv\Scripts\python.exe D:\opencode\3Dprint\pet-relief\reliefgen.py prepare --image "客户样图.png" --job "D:\...\job.json"
```

- 看 AI 重绘图，核对姿势、耳形、翅膀和细弱连接；确认最长边（>0 且 ≤100，未指定用 95）。
- 每个任务单独建；不复用示例坐标。
- 填 `annotation`：闭合外轮廓、正浮雕分区、开放的眼睛/嘴巴沟槽；像素坐标 X 右 Y 下，路径不越界、不自交。

预览：

```text
... reliefgen.py preview --job "job.json" --output "D:\...\preview-v1" --size 95 --relief 4
```

Read `annotation_overlay.png`、`relief_front.png`、`relief_oblique.png`，确认轮廓贴合、凸起正确、细羽毛未丢。

生成：

```text
... reliefgen.py build --job "job.json" --output "D:\...\trial-v1" --size 95 --relief 4 --approve-annotation
```

- 交付：`outline.stl`（轮廓框）、`lid.stl`（阴模盖，凹面已镜像）、`positive_reference.stl`（参考件，不是模具）。
- `validation.json` 读实测：尺寸、水密、单实体、法向、体积、框盖干涉 ≤ 0.01 mm³。
- 挂孔默认不生成；需要挂环时另行改几何或成型后冲孔，不声称已支持。
- 宠物图有文字时，lid 仍按几何镜像；不要套印章线的 `--no-mirror`，否则压出方向会反。

## 切模反测（出件后量真实剖面）

```text
.venv\Scripts\python.exe src\tools\cutter_profile.py ^
  --input "<旧>\cutter.stl" "<新>\cutter.stl" --label "旧 v16 (1.0 等厚)" "新 v17 (0.8/1.6/2.0)" ^
  --out "_记录\cutter_profile_check.png" --json "_记录\cutter_profile_check.json" --csv "_记录\cutter_profile_check.csv"
```

- 量的是件上的实际值（不是 report 里的「应为值」）：三段厚度、台阶高度、内腔包围盒、最大外径、体积、水密。
- 判据：三段单调 `翼缘 > 主体 > 刃`，台阶在 `height - edge_h`，内腔包围盒 = `--size`；读数比名义值高 0.04–0.05mm 属正常（见 `references/cutter-profile.md`）。
- 批量口径：`run_batch` 默认**每档尺寸抽检 1 件**实测（单件约 23s，3 路并发约 50s），其余件校验 `report.json` 的 `cutter.wall_mm=1.6 / edge_mm=0.8 / height_mm=15 / inner_size_mm=成品`；要逐件实测加 `--profile-all`（13 套多约 2.5 分钟）。INDEX「剖面」列写「实测 / 验报值」，别混。
- 回归：`.venv\Scripts\python.exe tests\test_cutter_profile.py`（7 条，含「改壁厚不动内腔」）。

## 工作目录脚本

```text
.venv\Scripts\python.exe .qoder\skills\3d-mold-maker\scripts\workspace.py plan ^
  --root work --kind order --batch 20261126_pets --inbox "work\_inbox\20261126_pets" ^
  --date 20261126 --manifest "work\_inbox\20261126_pets\manifest.csv" --route stamp
```

- `plan` 只读，输出源→目标、mirror、冲突；确认后再 `apply --plan <plan.json>`。
- 订单 `item` 必须写在 manifest 里，`workspace.py` 自动拼成 `<尺寸>_<定制名>`（`10cm_THE_RHEINS`）；图片文件名兜底已禁用，泛词（`CHRISTMAS`/`SANTA`/`TREE`）直接报错。
- `apply` 只复制原图并建目录，不动收件箱，不覆盖；同名自动 `_v2`。
- 印章线：`collect --plan <plan.json> --item <款式> --model-dir "print\jobs\<job>" --record-dir "out\<job>" --prefix-models --move-models`。
- 宠物浮雕：`collect --plan <plan.json> --item <款式> --source-dir "<reliefgen 输出目录>"`（STL 与记录同目录）。
- `collect` 把可打印件收进 `打印模型\`，其余记录进 `_记录\`；`--prefix-models` 落地改名 `<item>_base/_cutter/_plate.stl`，`--move-models` 移动而非复制（省 200MB 冗余，`run_batch` 默认两个都开）。
- `migrate-plan --repo . --root work` 只出报告；`migrate-apply --plan ...` 只复制、不删旧件。
