---
name: 3d-mold-maker
description: 3D打印模具制作与批次归档。线稿/文字走本仓库 stamp_pipeline（凸模 raise / 凹模 sink、文案镜像、边框手柄、批量、位图 potrace 矢量化）；AI 宠物图走 pet-relief（轮廓框+阴模盖）。用户要求做 3D 打印模具、粘土印章/曲奇模、凸模/凹模、图片转浮雕模具、打样/订单批量、P1S 试模、镜像确认、归档历史件，或位图线稿要转高质量 SVG、抱怨线条弯曲/锯齿/直边被做弯/面数太少/线宽被改动，或切模太薄/太软/刃口切不断、问切模壁厚与翼缘参数、要量某件切模实际剖面时使用。不是全自动图片转三维服务，不自动启动打印。
---

# 3D打印模具制作

## 先确认，再落盘（硬门槛）

每次调用先过完整清单；缺一项就不建目录、不跑流水线：

1. 批次类型：打样 / 订单。
2. 打样项目名；或订单处理日期（`YYYYMMDD`）+ 订单号。
3. 收件箱批次目录与图片清单；每张图对应哪个 item；多款式是否分层。**item 取订单图里的定制信息名 + 尺寸**（`10cm_THE_RHEINS`）：定制名是客户名那一行，尺寸由 manifest 的 `size` 自动加；不许用 `Christmas` / `Santa` / `tree` 这类图案词。
4. 模具类型：凸模 `raise` / 凹模 `sink`。
5. 有无文案 + 翻压 / 正压，据此定镜像；有文案默认镜像，无文案默认不镜像，按压方式确认结果覆盖默认。
6. 成品尺寸、浮雕/槽深（默认 2.5）、是否出边框/手柄。
7. 外轮廓是否花瓣框：默认 `--frame-regularize auto` 检测；预览 `frame_check.png`，明显大小瓣再规整。**带花瓣的件必须花瓣等径**（同一件里不许出现大小不同的瓣），源稿是位图时直接走第 11 条路线一次做掉。
8. 数量：只记清单，不复制多份 STL；同名目标自动 `_v2`，不覆盖。
9. 先确认、再 build；批量同样两次确认：`plan.json` 的款式/镜像/尺寸/参数确认一次，跑完后看 `INDEX.md` + `preview_all.png` 复核一次。批量**不逐件出预览等审**（逐件审图是旧流程最慢的一环）。
10. 线宽路线：粗线存量（切片 100% 填充 + 8 墙）/ monoline 细线（源稿重画 ≈0.9mm，切片默认墙数）。细线路线禁止 `--stroke-cap` 算法收细；订单件改细线风格先给客户确认。判据与源稿要求见 `references/monoline-source.md`。
11. 位图源稿要「PNG → 高质量 SVG、保原稿线宽、只做平滑」：走 `--vectorize potrace`（直线保直、曲线平滑、不动粗细，potrace 已固化在 `tools\potrace\`）。**禁止**用骨架重绘那套（`--cap-mm` / `cap_stroke_width`）：它把笔画两端做成球头、边界抖动放大 1.8×，客户已明确否决。命令与验收阈值见 `references/vectorize-potrace.md`。
12. 只有客户明确要「线变细」时才用 `raster_to_svg.py --cap-mm`（只压不涨）；压之前先拿确认，压之后线宽已变，不能再说"保留原稿"。
13. 花瓣稿 PNG：**花瓣/异形框件每套必出、一律 17 瓣**，见「花瓣稿 PNG」节；漏出即未交付。**圆底件（--frame-mode ignore）不出花瓣稿**，改为交付圆版预览，批量加 `--no-petals`。

把确认结果原样写进本次 `manifest`；未确认的项不得用默认值偷偷开工。

## 两条路线

| 输入 | 路线 | 产物 |
|---|---|---|
| 线稿/文字/logo | 本仓库 `src/stamp_pipeline.py`（单件）/ `tools/run_batch.py`（批量，内含多条 `stamp_pipeline`） | `打印模型\<item>_base.stl` + `<item>_cutter.stl`，另出合盘 `<item>_plate.stl`（两件同文件） |
| AI 宠物图（单主体、背景干净） | `D:\opencode\3Dprint\pet-relief\reliefgen.py` | `outline.stl` + `lid.stl` |

- 凸模：图案凸起，压出的成品是凹线。凹模：图案下沉成带 5° 脱模锥度的槽，成品图案凸起（见 `guides/cavity.md`）。
- 宠物浮雕的 `lid.stl` 出厂已镜像，压出方向才与原图一致；**不要对 lid 再套印章线的 `--no-mirror` 规则**。`positive_reference.stl` 是参考件，不是模具，不得混入打印清单。
- 路线不明确时先问，不猜。

## 数据根与目录

默认数据根：`D:\opencode\3D-stamp-print\work`（已在 `.gitignore` 排除）。完整树、命名、manifest 字段与迁移映射见 `references/folder-layout.md`。

```
work/
├─ _inbox/<批次名>/                 ← 用户丢图；只读，复制不移动
├─ 打样/<项目名>/{原始图,打印模型,_记录}
├─ 订单/<YYYYMMDD>/<订单号>/...     ← 多款式时加一层 <款式>
├─ _实验/                           ← 探针、对比、print/test
└─ _归档/                           ← 历史件、_archive、无法归类件
```

- 分类目录用中文；批次名、订单号、款式名用 ASCII，空格换 `_`。
- 订单款式名固定 `<尺寸>_<定制名>`（`10cm_THE_RHEINS`）：定制名取订单图客户信息行、全大写、≤24 字符；尺寸由 `size` 自动换算（`100→10cm`）。描述性名字（`santa`、`tree`、`xmas`）会被 `workspace.py` 拒绝；纯图案单要显式 `name_source=motif`。
- 打样单款式：`项目名/{原始图,打印模型,_记录}`；多款式在 `打印模型/`、`_记录/` 下加 `<款式>/`，原始图平铺。
- 订单单款式省略款式层；多款式加 `订单号/<款式>/`。
- `打印模型/` 只放可打印 STL；预览、`validation.json`、`job.json`、report 放同级 `_记录/`。
- 同名目标自动 `_v2`、`_v3`；不覆盖、不移动用户原图。
- `print/standard` 与 `out/handles` 是长期标准件，不迁。

## 执行流程（一条命令）

1. **归类计划**：读收件箱与可选 `manifest.csv`，运行
   `workspace.py plan ...`（不写盘），把源→目标、镜像结论、冲突项列给你确认。
2. **建目录并复制原图**：`workspace.py apply --plan <plan.json>`（只复制，不移动）；下一步带 `--apply` 时这步可省，run_batch 会自己做。
3. **跑批**：`tools\run_batch.py --plan <plan.json> --apply --workers 8 --petal-workers 4`。
   一条命令内完成：建模（8 并发）∥ 花瓣 PNG（4 并发）→ 收件（**移动+改名**，不复制）→ 切模剖面（**每档尺寸抽检 1 件**）→ 阈值验收 → 记录图加前缀 → `_交付\` 硬链接 + zip → `INDEX.md` / `preview_all.png` / `timing.json`。
   实测 13 套 **约 120 秒**（旧流程顺序跑 10–12 分钟）。
4. **看两样东西**：`INDEX.md`（逐件数值 + 分步耗时 + 失败项）与 `preview_all.png`；验收脚本给了 PASS 就不再逐张读预览图，**只在 FAIL 时看图**。
5. **汇报**：只报实测值与 `timing.json` 的分步耗时；未实物打印/压泥写"未验证"。
6. **打样转订单**：复制打样结果到订单目录并注明来源，不重新生成。

单件调试仍可手跑 `stamp_pipeline.py`（见 `references/pipeline-commands.md`），但**订单批量一律走 run_batch**，否则并发、改名、去重、计时全都丢失。

## 命名与产物（2026-12 定）

- 可打印件带款式前缀：`打印模型\<item>_base.stl`、`<item>_cutter.stl`、`<item>_plate.stl`；切片器里不重名，不再叫 `base.stl`。
- 记录图也带前缀：`_记录\<item>_preview.png`、`_记录\<item>_frame_check.png`、`_记录\<item>_cutter_profile_check.{png,json,csv}`（`run_batch` 收件后自动改名）；`report.json`、`MANIFEST.md`、`pipeline.log`、`lines.svg`、`art_potrace.svg` 保持在 `_记录\` 根部。
- 中间放大图 `.*_scaled.png` 出完即删；`frame_check.png` 保留原件（每套约 5.7MB），批量时如需瘦身另议。
- 平铺交付：`_交付\<item>_base.stl`（硬链接，不占额外空间）+ `<订单号>_STL.zip`。
- 每步耗时写进 `timing.json` / `timing.md`，`stamp_pipeline.py` 的每行日志也带累计秒（`[  12.3s] …`）。

## 矢量化默认口径（2026-12 A/B 后）

- 位图走 `--vectorize potrace`，`--scale` 默认 **3**（1254px 原生稿）。
  A/B 实测（90mm santa）：scale 4 转折 37.7°/mm、直边 9.6%、68,070 面、13.9s；scale 3 转折 36.3°/mm、直边 11.4%、67,152 面、10.5s ⇒ 3 不劣化且快 25%。要极致保真仍可手动 `--scale 4`。
- 保线宽、只平滑；**禁止** `--stroke-cap` / `--cap-mm` 骨架收细（球头、直边做弯，客户已否决）。

## 并发口径（本机 i5-13400 / 10 核 16 线程 / 32GB）

- 建模 8 路、花瓣 4 路，且两段**并行**（花瓣只依赖原始图）。实测 13 件墙钟：建模∥花瓣合计 56s（单件 22–36s）。
- 剖面反测单件 41s、3 路并发约 50s，是剩余最大单项（占新流程 40%）；因此**每档尺寸抽检 1 件实测**，其余件校验 `report.json` 的 `cutter.wall_mm=1.6 / edge_mm=0.8 / height_mm=15 / inner_size_mm=成品`。`--profile-all` 可回到逐件实测（13 套多花约 2.5 分钟）。

## 镜像判定

| 有无文案 | 按压方式 | mirror | 说明 |
|---|---|---|---|
| 有 | 翻压 | true | 默认；`--no-mirror` 禁用 |
| 有 | 正压 | false | 确认后可用 `--no-mirror` |
| 无 | 翻压 | true | 物理上仍会左右反 |
| 无 | 正压 | false | 默认无文案不镜像 |
| 未确认 | — | 默认按文案 | 必须在 build 前问清 |

- 只认一件事：成品是"翻过来压"还是"正面直接按"。文案只是默认值的来源，不是唯一判据。
- 动 `--no-mirror` 前必须得到本次确认；确认结果写进 manifest。
- 宠物浮雕 lid 的镜像由几何保证，不在此表内。

## 外轮廓花瓣规整

- 默认 `--frame-regularize auto`：只对“实心度 ≥0.92、圆度 ≥0.60、8–24 瓣、振幅 2–12%”的花瓣框生效，动物/异形剪影不动；角间距变异 ≥10% 或峰半径变异 ≥1.5% 才规整，否则保留原轮廓。
- 预览必须看 `frame_check.png`（绿=原轮廓、红/蓝=峰谷、橙=规整后）；切到图案会自动回退并记 `pattern_conflict`。手动覆盖 `--frame-regularize off|force`、`--frame-petals N` 见 `references/pipeline-commands.md`。

## 切模剖面（2026-12 定稿）

- 定稿三段：**刃 0.8 × 最上 3mm**（`--cutter-edge 0.8 --cutter-edge-h 3`）→ **主体壁 1.6**（`--cutter-wall 1.6`）→ **翼缘 4.0 宽 × 2.0 厚**（`--cutter-flange-w 4 --cutter-flange-t 2`），总高 15（`--cutter-height 15`）。
- 为什么这样配：刃薄才切得干净（主流 0.6–1.0，1.5 以上会把面团压扁而不是切开），身厚才不软（1.2–1.6，0.4 喷嘴 4 条 0.42 墙正好 1.6），刚度还有一半来自那圈翼缘唇边。**别再把整条壁做成等厚 1.0**：刃比推荐钝 25%、身子只有推荐的一半，两头都不占（house 实测 v16 及之前就是这个状态）。
- 铁律：**改厚度只许往外长，内腔一动不动**。内腔 = 成品尺寸，也是底模的唯一依据，所以换壁厚不需要重出 `base.stl`，只重出 `cutter.stl` / `plate.stl`。
- house 实测（v17）：内腔 101.6×101.3 不变，最大外径 104.8，翼缘 112.8×112.5，总高 15，体积 9.91cm³，水密；旧版 v16 是 7.14cm³ 全高 1.0。
- 台阶在 z=12（翼缘贴床打印，刃口朝上，翻过来刃口朝下切）；这个台阶朝上打印，不需要支撑。
- 出件后**必须**用 `src/tools/cutter_profile.py` 反测三段（读数比名义值高 0.04–0.05mm 属正常），别只看 `report.json` 的应为值。批量时 `run_batch` 自动跑：**每档尺寸抽检 1 件实测**、其余件校验 report 参数，`--profile-all` 逐件实测。见 `references/cutter-profile.md`。

## 圆底件（同一图案改圆形，2026-12-06 定）

- 客户要「同样的图案、圆边」：`--frame-mode ignore` 丢扇贝/异形框，成品是 **φ--size 的圆**，框体不进图案。
- 留白是**图案外接圆到圆边的等距环**，用 `--round-rim MM` 给值（不传则退化成 `--margin` 1.2，等于贴边）：**8 = 徽章观感**、6 偏满、10 大留白。做法是按外接圆缩放——按方框缩放只保上下不超，对角方向会顶到圆边（2026-12-06 首版 4mm 贴边的根因）。
- `report.json` 落 `round_rim_mm` / `art_diameter_mm`；`frame.reason = frame_mode_ignore`，**不要**当成源稿没外框的 `no_frame` 去停单。
- 圆版不出 17 瓣花瓣稿（花瓣稿由扇贝框推出，附上会让客户拿错）：单套跳 `petal_crop.py`，批量 `--no-petals`；验收改实测浮雕最高点外接圆，留白与设定差 ≤0.35mm 才过。
- 尺寸链不变：内腔 = `--size`，底模按 `cutter_clearance` 内缩（90 → φ88.4）；边框仍走定稿三段剖面。
- 圆版与花瓣版同图案并存时，各占一个订单目录（如 `12911` 与 `12911_ROUND`），互不覆盖。

## 花瓣稿 PNG（每套件必出）

- 每套件除 STL 外**必须**带 PNG 到该款式 `原始图/`：`<名>_petals_line.png`（等径花瓣+黑线，透明）、`_line_white.png`、`_noline.png`（无黑线白花瓣，透明）、`_noline_white.png`、`_preview.png`（四栏对照），另出 `_fit.png` 与 `petal_crop_report.json`；缺这些图视为未交付。
- 命令：`.venv\Scripts\python.exe src\tools\petal_crop.py --input <原图> --petals 17 --stem <款式名>`。**一律 17 瓣**（源稿 16/18/其它都改成 17 等径），2000×2000 紧贴花瓣；出模用 A 类，B 类删了外框线直接喂 `stamp_pipeline` 会退化圆底。细节见 `references/petal-crop.md`。RGBA 源稿先按 alpha 合成白底再分析（v11.34），透明区不会被当墨线。

## 线宽与源稿口径

- 蜂窝/直线观感的根因在**源稿线宽**：≈2×喷嘴线宽（0.4→0.9mm）时 Arachne 2 条变宽墙填实整条线，15% 填充也不蜂窝；1.3–3.0mm 粗线只能靠切片 100% 填充 + 8 墙实心。
- **位图要「SVG + 保线宽 + 花瓣等径」**：默认 `--vectorize potrace`（`tools\potrace\potrace.exe`，`-a 1.0 -O 0.2` 保 90° 角、其余平滑，`--scale 3` 补分辨率，个别件可 4、勿超 4；`--potrace-chord 0.002`）。**不用骨架重绘**：`raster_to_svg.py --cap-mm` 与 `cap_stroke_width()` 会在笔画端头盖出球头、边界抖动 1.8×，客户已否决；`--stroke-cap` 量产禁用。
- 细线观感首选 **SVG 矢量收缩** `src/tools/svg_shrink.py`（几何零漂移，描边式改 stroke-width / 填充式距离变换腐蚀，外框单独加粗；`--min-mm/--max-mm` 范围压缩）；只有位图时用 `monoline_normalize.py`（统一细线，目标线宽受源稿最密间距限制）。禁止生图模型重新创作订单图案；`--stroke-cap` 量产禁用。
- 外框只取剪影：单闭合环、与图案分离、环自身面积 ≥2% 图幅（可单独加粗外框，不影响细线观感）；不满足会退化圆底。AI 稿多余内环按填充比 >3 删除，只涂白删除区保留灰度。
- 花瓣件必等径：`--frame-regularize auto` 只作兜底；17 瓣件用 `--frame-regularize force --frame-petals 17` 直接锁死。

## 迁移历史件

- 先出 dry-run：`workspace.py migrate-plan --repo . --root work`；报告核对后再 `migrate-apply --plan ...`，只复制、不删旧件。
- 无法确认打样/订单属性的历史件统一进 `_归档/历史件`，保留原相对路径。
- 探针/对比/`print/test` 进 `_实验`；`_archive` 进 `_归档`；标准件留原地。

## 核验红线

- 水密、单实体、体积为正、尺寸符合请求；框盖干涉 ≤ 0.01 mm³（宠物浮雕）。
- 订单款式名必须是 `<尺寸>_<定制名>`：尺寸与 manifest 的 `size` 一致、定制名不是节日/图案词；`workspace.py plan` 报错就修 manifest，不手改目录绕过。命名口径跑 `tests\test_item_naming.py`（全 PASS）。
- 合盘 `plate.stl` 是两个互不相连的水密壳：底模同心套在边框内腔，间隙 = `--cutter-clearance`（默认 0.8mm），面数 = 两件之和；不能焊在一起。
- 切片口径按线宽路线：粗线存量件 Arachne + **100% 填充（底线）** + 顶壳 ≥6，熨烫关，0.4 喷嘴再加 **8 墙**（0.42×8=3.36mm ≥ 最大笔画 2.8–3.0mm），0.2 喷嘴以 100% 填充为准；monoline 细线件（max ≤1.3mm）默认 2–3 墙 + Arachne 即可，填充随意。
- 源稿有外框但 `report.json` 的 `frame.reason == "no_frame"` ⇒ 停，修源稿外框（加粗/分离），不交圆底件；monoline 件 `stroke_stats_mm.max > 1.3` ⇒ 停，重画。预览缺部件时以 STL 剖切为准；v11.33 起 `render_top` 改奇偶填充，实心小件（眼/鼻/笑脸）不再被图案白洞盖掉，仍缺则查源稿。
- potrace 件另加三道：`tests\test_vectorize_potrace.py` 四条全 PASS（直边真直/直角不磨圆/圆不起疙瘩/孔洞不丢）；`report.json` 的 `vectorize.engine == "potrace"`；浮雕顶面边界转折 ≤ 26°/mm（本轮实测：上传件 23.9、v14 27.0、v16 26.0）+ 线宽未变（骨架中位与源稿差 ≤0.05）。量法见 `references/vectorize-potrace.md`。
- 线宽读数以「骨架中位」为准；`report.json` 的 `stroke_stats_mm` 是每块最大宽度，字母交叉鼓包会抬高（house 封顶件报 max 1.65 而实测中位 1.05）。底座/边框是否镜像不看预览文字朝向猜，按「STL 剖切 vs 源稿图案」覆盖率判定（house 实测：镜像 100%、未镜像 61%），底模正看文字是反的属正常。
- `raster_to_svg --cap-mm` 出模一律 `--px 2000`：3000px 顶点翻倍会触发 OpenSCAD 并集失败，`cutter/plate` 水密变 False。potrace 路线不受此限（顶点数比描边少一个量级），但 `--scale` 别超过 4。
- 切模件另加两道：`tests\test_cutter_profile.py` 七条全 PASS；`cutter_profile.py` 反测三段单调（翼缘 > 主体 > 刃）、台阶在 `height - edge_h`、内腔包围盒 = `--size`、最大外径 = `size + 2×(wall + flange_w)`。
- 每套件必须带 6 张花瓣 PNG（A/B 各含白底 + `_preview.png`）；缺则视为未交付。17 瓣等径，透明版 `alpha=0` 占 24–25%，`art_clearance_px ≥ 10`（黑线不吃图案）。**例外：圆底件不出花瓣稿**，改为校验「无 petals 图 + 圆边留白实测 8±0.35mm」。
- 失败就停，交付错误信息与已生成文件路径，不强行输出。
- 不把试模授权当客户审稿；不宣称实物打印、脱模、收缩已验证。

## 资源

- `references/folder-layout.md`：目录树、命名、manifest、迁移映射。
- `references/pipeline-commands.md`：两条路线的命令与参数。
- `references/frame-regularize.md`：花瓣检测阈值、重建算法、report 字段与实测。
- `references/petal-crop.md`：花瓣稿（必出 PNG）命令、产物、17 瓣口径、算法与坑。
- `references/monoline-source.md`：细线源稿线宽/外框/prep 要求、位图→SVG 封顶流程、report 核验落点与实测。
- `references/vectorize-potrace.md`：位图矢量化正路（potrace 参数、直边/圆弧判据、实测横评、骨架重绘反模式）。
- `references/cutter-profile.md`：切模剖面反测（`src/tools/cutter_profile.py` 用法、法向分内外壁、读数偏差、v16/v17 实测、坑）。
- `tools/run_batch.py`：批量编排（plan→8 路建模∥4 路花瓣→收件改名→剖面抽检→阈值验收→交付+zip+INDEX+timing），订单批量的唯一入口。
- `scripts/workspace.py`：plan / apply / collect（`--prefix-models` 改名、`--move-models` 移动）/ migrate-plan / migrate-apply。
