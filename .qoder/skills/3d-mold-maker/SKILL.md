---
name: 3d-mold-maker
description: 3D打印模具制作与批次归档。线稿/文字走本仓库 stamp_pipeline（凸模 raise / 凹模 sink、文案镜像、边框手柄、批量、位图 potrace 矢量化）；AI 宠物图走 pet-relief（轮廓框+阴模盖）；英文名文字印章走 text-stamp 的 stampgen + tools\text_stamp_batch.py；异形剪影整块切模走 tools\wing_mold.py。用户要求做 3D 打印模具、粘土印章/曲奇模、凸模/凹模、图片转浮雕模具、打样/订单批量、P1S 试模、镜像确认、归档历史件，或位图线稿要转高质量 SVG、抱怨线条弯曲/锯齿/直边被做弯/面数太少/线宽被改动，或切模太薄/太软/刃口切不断、问切模壁厚与翼缘参数、要量某件切模实际剖面，或要做名字印章/文字印章、英文名排版换行、问印章字高与行距，或说"要定位圈/挂绳位/中间要个圈"、问定位圈墙厚墙高与孔边距时使用。不是全自动图片转三维服务，不自动启动打印；不用于注塑钢模、机加工模具、CAD 结构件设计。
---

# 3D打印模具制作

## 先确认，再落盘（硬门槛）

每次调用先过完整清单；缺一项就不建目录、不跑流水线：

1. 批次类型：打样 / 订单。
2. 打样项目名；或订单处理日期（`YYYYMMDD`）+ 订单号。
3. 收件箱批次目录与图片清单；每张图对应哪个 item；多款式是否分层。**item 取订单图里的定制信息名 + 尺寸**（`10cm_THE_RHEINS`）：定制名是客户名那一行，尺寸由 manifest 的 `size` 自动加；不许用 `Christmas` / `Santa` / `tree` 这类图案词。
4. 模具类型：凸模 `raise` / 凹模 `sink`。
5. 有无文案 + 翻压 / 正压，据此定镜像；有文案默认镜像，无文案默认不镜像，按压方式确认结果覆盖默认。
6. 尺寸：切模件 = 成品/边框内腔；**印章件 = 图案尺寸**（底座另按 `--base-edge` 加边，见「印章件尺寸口径」）；浮雕/槽深（默认 2.5）、是否出边框/手柄。
7. 外轮廓是否花瓣框：默认 `--frame-regularize auto` 检测；预览 `frame_check.png`，明显大小瓣再规整。**带花瓣的件必须花瓣等径**（同一件里不许出现大小不同的瓣），源稿是位图时直接走第 11 条路线一次做掉。
8. 数量：只记清单，不复制多份 STL；同名目标自动 `_v2`，不覆盖。
9. 先确认、再 build；批量同样两次确认：`plan.json` 的款式/镜像/尺寸/参数确认一次，跑完后看 `INDEX.md` + `preview_all.png` 复核一次。批量**不逐件出预览等审**。
10. 线宽路线：粗线存量（切片 100% 填充 + 8 墙）/ monoline 细线（源稿重画 ≈0.9mm）。细线件禁止 `--stroke-cap` 算法收细；订件改细线风格先问客户。判据见 `references/monoline-source.md`。
11. 位图要「PNG → SVG、保原稿线宽、只平滑」：走 `--vectorize potrace`（potrace 已固化在 `tools\potrace\`）。**禁止**骨架重绘那套（`--cap-mm`/`cap_stroke_width`）：球头 + 边界抖动 1.8×，客户已否决。阈值见 `references/vectorize-potrace.md`。
12. 只有客户明确要「线变细」时才用 `raster_to_svg.py --cap-mm`（只压不涨）；压之前先拿确认，压之后线宽已变，不能再说"保留原稿"。
13. 花瓣稿 PNG：**花瓣/异形框件每套必出、一律 17 瓣**，见「花瓣稿 PNG」节；漏出即未交付。**圆底件（--frame-mode ignore）不出花瓣稿**，改为交付圆版预览，批量加 `--no-petals`。

把确认结果原样写进本次 `manifest`；未确认的项不得用默认值偷偷开工。

## 三条路线

| 输入 | 路线 | 产物 |
|---|---|---|
| 线稿/文字/logo | 本仓库 `src/stamp_pipeline.py`（单件）/ `tools/run_batch.py`（批量，内含多条 `stamp_pipeline`） | `打印模型\<item>_base.stl` + `<item>_cutter.stl`，另出合盘 `<item>_plate.stl`（两件同文件） |
| AI 宠物图（单主体、背景干净） | `D:\opencode\3Dprint\pet-relief\reliefgen.py` | `outline.stl` + `lid.stl` |
| 英文名文字印章（多行、可换行） | `text-stamp\` 的 stampgen + `tools\text_stamp_batch.py`，口径见 `references/text-stamp.md` | `打印模型\<名字>.stl`（一行/多行，行距 2.5mm 可调） |
| 实心剪影（翅膀/异形件，切模+底模） | `tools\wing_mold.py --mask <蒙版>`：pipeline 拿剪影当外框会退化圆底，故单开一支 | `打印模型\<件>_{base,cutter,plate}.stl` |

- 凸模：图案凸起，压出的成品是凹线。凹模：图案下沉成带 5° 脱模锥度的槽，成品图案凸起（见 `guides/cavity.md`）。
- 宠物浮雕的 `lid.stl` 出厂已镜像，压出方向才与原图一致；**不要对 lid 再套印章线的 `--no-mirror` 规则**。`positive_reference.stl` 是参考件，不是模具，不得混入打印清单。
- 文字印章口径另立一套，见 `references/text-stamp.md`，不要套用上面三条。
- 路线不明确时先问，不猜。

## 数据根与目录

默认数据根：`D:\opencode\3D-stamp-print\work`。完整树、命名、manifest 字段与迁移映射见 `references/folder-layout.md`。

```
work/
├─ _inbox/<批次名>/                 ← 用户丢图；只读，复制不移动
├─ 打样/<项目名>/{原始图,打印模型,_记录}
├─ 订单/<YYYYMMDD>/<订单号>/...     ← 多款式时加一层 <款式>
├─ _实验/                           ← 探针、对比、print/test
└─ _归档/                           ← 历史件、_archive、无法归类件
```

- 分类目录用中文；批次名、订单号、款式名用 ASCII，空格换 `_`。
- 订单款式名固定 `<尺寸>_<定制名>`（`10cm_THE_RHEINS`）：定制名取订单客户信息行、全大写、≤24 字符；尺寸由 `size` 换算（`100→10cm`）。描述性名字（`santa`/`tree`/`xmas`）会被 `workspace.py` 拒绝；纯图案单要显式 `name_source=motif`。
- 打样多款式：`打印模型/`、`_记录/` 下加 `<款式>/`，原始图平铺；订单单款式省略款式层，多款式加 `订单号/<款式>/`。
- `打印模型/` 只放可打印 STL；预览、`validation.json`、`job.json`、report 放同级 `_记录/`。同名目标自动 `_v2`；不覆盖、不移动用户原图。

## 执行流程（一条命令）

1. **归类计划**：读收件箱与可选 `manifest.csv`，运行
   `workspace.py plan ...`（不写盘），把源→目标、镜像结论、冲突项列给你确认。
2. **建目录并复制原图**：`workspace.py apply --plan <plan.json>`（只复制，不移动）；下一步带 `--apply` 时这步可省，run_batch 会自己做。
3. **跑批**：`tools\run_batch.py --plan <plan.json> --apply --workers 8 --petal-workers 4`。
   一条命令内完成：建模(8 并发)∥花瓣 PNG(4 并发) → 收件（**移动+改名**）→ 剖面反测（**每档抽检 1 件**）→ 阈值验收 → 记录图加前缀 → `_交付\` 硬链接 + zip → `INDEX.md`/`preview_all.png`/`timing.json`。
   实测 13 套 **约 120 秒**（旧流程顺序跑 10–12 分钟）。
4. **看两样东西**：`INDEX.md`（逐件数值 + 分步耗时 + 失败项）与 `preview_all.png`；验收脚本给了 PASS 就不再逐张读预览图，**只在 FAIL 时看图**。
5. **汇报**：只报实测值与 `timing.json` 的分步耗时；未实物打印/压泥写"未验证"。
6. **打样转订单**：复制打样结果到订单目录并注明来源，不重新生成。

单件调试仍可手跑 `stamp_pipeline.py`（见 `references/pipeline-commands.md`），但**订单批量一律走 run_batch**，否则并发、改名、去重、计时全都丢失。

## 命名与产物

- 可打印件带款式前缀：`打印模型\<item>_base.stl`、`<item>_cutter.stl`、`<item>_plate.stl`；切片器里不重名，不再叫 `base.stl`。
- 记录图也带前缀：`_记录\<item>_preview.png`、`_记录\<item>_frame_check.png`、`_记录\<item>_cutter_profile_check.{png,json,csv}`（`run_batch` 收件后自动改名）；`report.json`、`MANIFEST.md`、`pipeline.log`、`lines.svg`、`art_potrace.svg` 保持在 `_记录\` 根部。
- 中间放大图 `.*_scaled.png` 出完即删；`frame_check.png` 留原件（每套约 5.7MB）。
- 平铺交付：`_交付\` 内硬链接（不占额外空间）+ `<订单号>_STL.zip`。
- 每步耗时写进 `timing.json` / `timing.md`，`stamp_pipeline.py` 的每行日志也带累计秒（`[  12.3s] …`）。

## 矢量化默认口径（A/B 后）

- `--vectorize potrace` + `--scale 3`：90mm santa 实测 scale 3 vs 4 —— 转折 36.3/37.7°/mm、直边 11.4/9.6%、67,152/68,070 面、快 25% ⇒ 不劣化；要极致保真再上 4。保线宽只平滑，禁骨架收细（见「线宽与源稿口径」）。

## 并发口径（本机 i5-13400 / 10 核 16 线程 / 32GB）

- 建模 8 路、花瓣 4 路，且两段**并行**（花瓣只依赖原始图）。实测 13 件墙钟：建模∥花瓣合计 56s（单件 22–36s）。
- 剖面反测单件 41s、3 路并发约 50s，是剩余最大单项；因此**每档尺寸抽检 1 件实测**，其余件校验 `report.json` 的 `cutter.wall_mm=1.6 / edge_mm=0.8 / height_mm=15 / inner_size_mm=成品`。`--profile-all` 可回到逐件实测。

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
- 为什么：刃薄才切得干净（主流 0.6–1.0，>1.5 会把面团压扁而非切开），身厚才不软（1.2–1.6；0.4 喷嘴 4×0.42=1.6），刚度另一半来自翼缘唇边。**别做成等厚 1.0**：刃钝 25%、身只有一半，两头不占（v16 及之前即此错）。
- 铁律：**改厚度只许往外长，内腔一动不动**。内腔 = 成品尺寸，也是底模的唯一依据，所以换壁厚不需要重出 `base.stl`，只重出 `cutter.stl` / `plate.stl`。
- house 实测 v17：内腔 101.6×101.3 不变，翼缘 112.8×112.5，总高 15，9.91cm³，水密（v16 为 7.14cm³）。
- 台阶在 z=12（翼缘贴床打印，刃口朝上，翻过来刃口朝下切）；这个台阶朝上打印，不需要支撑。
- 出件后**必须**用 `src/tools/cutter_profile.py` 反测三段（读数比名义高 0.04–0.05mm 正常），别只看 report 的应为值；批量由 `run_batch` 自动跑（`--profile-all` 逐件）。见 `references/cutter-profile.md`。

## 印章件尺寸口径（2026-12-07 定）

- 只出印章（`--no-cutter`）时报的尺寸一律是**图案**最大外框，不是底座：客户说「15mm」= 图案 15mm。
- 印章默认：**浮雕/线条凸起 6mm、底座高 10mm**（`--relief`/`--base-thickness` 不传时按 `--size-ref art` 自动取；切模件仍 2.5/3）。
- 底座 = 图案 + 2×`--base-edge`（默认 **3**）：`--base-shape fit`（默认，图案外框 + 2×edge 圆角矩形，`--corner-r` 默认 3）、`square`、`round`（图案外接圆 + edge）、`silhouette`（沿剪影外扩）。
- 命令：`--size 15 --size-ref art --base-shape fit --base-edge 3 --corner-r 3 --relief-mode raise --no-cutter`（浮雕/底座走默认 6/10）。源稿不用伪造外框，art 口径会当废线丢弃。
- `--size-ref part` 是切模老口径（`--size` = 成品/边框内腔），默认不变。
- `report.json` 落 `size_ref / art_size_mm / base_size_mm / base_edge_mm / base_shape`；交付同时报「图案 + 底座」两个尺寸，件名带图案尺寸（`15mm_HEARTS`）。
- 判据 `tests\test_size_ref.py`：三形状尺寸 + `part` 回归 + 默认 6/10。

## 圆底件（同一图案改圆形，2026-12-06 定）

- 客户要「同样的图案、圆边」：`--frame-mode ignore` 丢扇贝/异形框，成品是 **φ--size 的圆**，框体不进图案。
- 留白 = **图案外接圆到圆边的等距环**，用 `--round-rim MM`（不传退化成 `--margin` 1.2 = 贴边）：**8 = 徽章观感**、6 偏满、10 大留白。按外接圆缩放，不能按方框缩（对角会顶到圆边，2026-12-06 首版 4mm 贴边的根因）。
- `report.json` 落 `round_rim_mm / art_diameter_mm`；`frame.reason = frame_mode_ignore`，**不要**当成 `no_frame` 去停单。
- 圆版不出 17 瓣花瓣稿（花瓣稿由扇贝框推出，附上会让客户拿错）：单套跳 `petal_crop.py`，批量 `--no-petals`；验收改实测浮雕最高点外接圆，留白差 ≤0.35mm。
- 尺寸链不变：内腔 = `--size`，底模按 `cutter_clearance` 内缩（90 → φ88.4）。圆版与花瓣版同图案并存时各占一个订单目录（`12911` / `12911_ROUND`），互不覆盖。

## 花瓣稿 PNG（每套件必出）

- 每套件除 STL 外**必须**带 PNG 到该款式 `原始图/`：`<名>_petals_line.png`（等径花瓣+黑线，透明）、`_line_white.png`、`_noline.png`（无黑线白花瓣，透明）、`_noline_white.png`、`_preview.png`（四栏对照），另出 `_fit.png` 与 `petal_crop_report.json`；缺图视为未交付。
- 命令：`petal_crop.py --input <原图> --petals 17 --stem <款式名>`，**一律 17 瓣**、2000×2000 紧贴花瓣；出模用 A 类（B 类删了外框线直接喂 `stamp_pipeline` 会退化圆底）。RGBA 源稿先按 alpha 合成白底（v11.34）。细节见 `references/petal-crop.md`。

## 线宽与源稿口径

- 蜂窝/直线观感的根因在**源稿线宽**：≈2×喷嘴线宽（0.4→0.9mm）时 Arachne 2 条变宽墙就填实整条线；1.3–3.0mm 粗线只能靠 100% 填充 + 8 墙。
- 位图要「SVG + 保线宽 + 花瓣等径」：默认 `--vectorize potrace`（`-a 1.0 -O 0.2` 保 90° 角、`--scale 3`、`--potrace-chord 0.002`）。**不用骨架重绘**：`--cap-mm` / `cap_stroke_width()` 端头盖球头、边界抖动 1.8×，客户已否决；`--stroke-cap` 量产禁用。
- 细线观感首选 `src/tools/svg_shrink.py`（几何零漂移，描边改 stroke-width / 填充走距离变换腐蚀，外框单独加粗，`--min-mm/--max-mm` 压缩）；只有位图时用 `monoline_normalize.py`（目标线宽受最密间距限制）。禁止生图模型重画订单图案。
- 外框只取剪影：单闭合环、与图案分离、环自身面积 ≥2% 图幅；不满足会退化圆底。AI 稿多余内环按填充比 >3 删除，只涂白删除区保留灰度。
- 花瓣件必等径：`--frame-regularize auto` 只作兜底；17 瓣件用 `--frame-regularize force --frame-petals 17` 直接锁死。

## 定位圈（2026-12-09 定，实物件校准）

- 客户说「要定位圈」= **底模顶面凸一圈墙 + 中间实心浅坑（不打穿）**，不再二次确认；只有明确要「吸管穿过去绑绳」才加 `--locator-through`。
- 默认 φ5、墙 1.0、高 1.0（= 坑深），φ5 圆顶距成品轮廓 3.0mm；`--locator-ring/-wall/-h/-clear-top/-at`，贴边自动收窄墙厚并回报。
- **别用 `--pocket` 冒充**：`--pocket` 是沉台（凹），压出的粘土凸一圈，方向正好相反（2026-12 首版即此错）。
- 闭环：体积闭式对账 <0.5%；核验 `tests\test_locator_ring.py`，口径与坑见 `references/locator-ring.md`。

## 迁移历史件

- 先 dry-run：`workspace.py migrate-plan --repo . --root work`，核对后再 `migrate-apply`，只复制不删旧件。
- 无法确认打样/订单属性的进 `_归档/历史件`（保留原相对路径）；探针/对比/`print/test` 进 `_实验`；`_archive` 进 `_归档`；标准件留原地。

## 核验红线

- 水密、单实体、体积为正、尺寸符合请求；框盖干涉 ≤ 0.01 mm³（宠物浮雕）。
- 订单款式名必须是 `<尺寸>_<定制名>`：尺寸与 manifest 的 `size` 一致、定制名不是节日/图案词；`workspace.py plan` 报错就修 manifest，不手改目录绕过。命名口径跑 `tests\test_item_naming.py`（全 PASS）。
- 合盘 `plate.stl` 是两个互不相连的水密壳：底模同心套在边框内腔，间隙 = `--cutter-clearance`（默认 0.8mm），面数 = 两件之和；不能焊在一起。
- 切片口径按线宽路线：粗线存量件 Arachne + **100% 填充（底线）** + 顶壳 ≥6，熨烫关，0.4 喷嘴再加 **8 墙**（0.42×8=3.36mm ≥ 最大笔画 2.8–3.0mm），0.2 喷嘴以 100% 填充为准；monoline 细线件（max ≤1.3mm）默认 2–3 墙 + Arachne 即可，填充随意。
- 源稿有外框但 `frame.reason == "no_frame"` ⇒ 停，修外框（加粗/分离），不交圆底件；monoline 件 `stroke_stats_mm.max > 1.3` ⇒ 停，重画。预览缺件以 STL 剖切为准（v11.33 起 `render_top` 改奇偶填充，眼/鼻/笑脸这类实心小件不再被白洞盖掉）。
- potrace 件另加三道：`tests\test_vectorize_potrace.py` 四条全 PASS；`vectorize.engine == "potrace"`；浮雕顶面边界转折 ≤ 26°/mm（实测 23.9/27.0/26.0）+ 线宽未变（骨架中位差 ≤0.05）。量法见 `references/vectorize-potrace.md`。
- 线宽读数以「骨架中位」为准；`stroke_stats_mm` 是每块最大宽度，字母交叉鼓包会抬高（封顶件报 1.65、实测中位 1.05）。镜像不看预览文字朝向猜，按「STL 剖切 vs 源稿图案」覆盖率判（镜像 100% / 未镜像 61%），底模正看文字是反的属正常。
- `raster_to_svg --cap-mm` 出模一律 `--px 2000`：3000px 顶点翻倍会触发 OpenSCAD 并集失败，`cutter/plate` 不水密。potrace 路线不受此限，但 `--scale` 别超 4。
- 印章件另加：`art_size_mm` 必须等于客户报的**图案尺寸**，`base_size_mm` = 图案 + 2×`base_edge`（差 ≤0.05mm）。把 `--size` 当底座就是口径错（2026-12-07 心形 15mm 首版，图案只剩 11.4mm）。
- 切模件另加两道：`tests\test_cutter_profile.py` 七条全 PASS；反测三段单调（翼缘 > 主体 > 刃）、台阶在 `height - edge_h`、内腔包围盒 = `--size`、最大外径 = `size + 2×(wall + flange_w)`。
- 每套件必须带 6 张花瓣 PNG（A/B 各含白底 + `_preview.png`）；17 瓣等径，透明版 `alpha=0` 占 24–25%，`art_clearance_px ≥ 10`。**例外：圆底件不出花瓣稿**，改验「无 petals 图 + 圆边留白 8±0.35mm」。
- 带定位圈的件另加：`report.locator_ring` 非空、`expected_volume_mm3` 与实测差 <0.5%、成品总高 = 底模 + 墙高；`euler` 相对无圈版**盲坑不变、通孔 −2**（有闭合浮雕环的件基线本就不是 2）。
- 失败就停，交付错误信息与已生成文件路径，不强行输出；不把试模授权当客户审稿，不宣称实物打印、脱模、收缩已验证。

## 资源

- `references/folder-layout.md`：目录树、命名、manifest、迁移映射。
- `references/pipeline-commands.md`：两条路线的命令与参数。
- `references/frame-regularize.md`：花瓣检测阈值、重建算法、report 字段与实测。
- `references/petal-crop.md`：花瓣稿（必出 PNG）命令、产物、17 瓣口径、算法与坑。
- `references/monoline-source.md`：细线源稿线宽/外框/prep 要求、位图→SVG 封顶流程、report 核验落点与实测。
- `references/vectorize-potrace.md`：位图矢量化正路（potrace 参数、直边/圆弧判据、实测横评、骨架重绘反模式）。
- `references/cutter-profile.md`：切模剖面反测（`src/tools/cutter_profile.py` 用法、法向分内外壁、读数偏差、v16/v17 实测、坑）。
- `references/locator-ring.md`：定位圈（凸墙+盲坑）口径、参数、report 字段、核验与坑；模块 `src/locator_ring.py`。
- `tools/wing_mold.py`：实心剪影整块切模 + 底模（可带定位圈），单条剪影一条命令，自带 INDEX / 交付 zip。
- `tools/run_batch.py`：批量编排（plan→8 路建模∥4 路花瓣→收件改名→剖面抽检→阈值验收→交付+zip+INDEX+timing），订单批量的唯一入口。
- `scripts/workspace.py`：plan / apply / collect（`--prefix-models` 改名、`--move-models` 移动）/ migrate-plan / migrate-apply。
