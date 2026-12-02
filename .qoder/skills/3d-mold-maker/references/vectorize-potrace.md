# 位图矢量化：potrace 路线（保线宽 + 直边真直）

客户口径（2026-11 house 单）：**PNG → 高质量 SVG，保留原稿线宽不许改，只把线条做平滑圆润；花瓣等径 17 瓣；建模面数要高**。
下文的参数与实测都按这条口径定。

## 一句话结论

位图矢量化走 `stamp_pipeline.py --vectorize potrace`，不要走骨架重绘（`raster_to_svg --cap-mm` / `cap_stroke_width`）。
potrace 判"这一串点能不能被一条直线带过"，不满足才升级成曲线 → 直边真直、圆弧真圆；它只是同一块黑白区域的外轮廓，不做骨架重建，所以线宽天然不变。

## 命令

```text
.venv\Scripts\python.exe src\stamp_pipeline.py ^
  --input "<订单>\原始图\<图>.png" --out "out\<job>" ^
  --print-dir "print\jobs\<job>" ^
  --vectorize potrace --scale 3 --potrace-alpha 1.0 --potrace-opt-tol 0.2 ^
  --potrace-chord 0.002 --potrace-turd 0.4 ^
  --size 101.6 --base-thickness 3.0 --relief 2.5 --engine scad --simplify 0.001 ^
  --frame-regularize force --frame-petals 17 --svg
```

- `--scale`：矢量化前对源图做 LANCZOS 放大（唯一补分辨率的正路）。**默认 3**（2026-12 A/B 后）；已经 2000px 的重建稿用 2；要极致保真个别件可回到 4。**别超过 4**，再大只是放大台阶。
  A/B（1254px 圣诞稿，90mm santa）：scale 4 → 转折 37.7°/mm、直边 9.6%、68,070 面、13.9s；scale 3 → 转折 36.3°/mm、直边 11.4%、67,152 面、10.5s。最薄线件复测（75mm `75_we_wish`，min 0.60mm）：scale 4 / 3 的 `stroke_stats_mm` 完全一致（min 0.60、中位 1.15 vs 1.16、max 3.36），面数 68,308 → 66,780。⇒ 3 不掉细节且省 25% 时间，批量为默认。
- `--potrace-alpha`（`-a`）`1.0`：保 90° 角、只把其余平滑。`1.334` 最平滑但会把直角磨圆；`0` 全折线。
- `--potrace-opt-tol`（`-O`）`0.2`：越大段数越少、越"直"。0.05 会重新长出碎弯。
- `--potrace-chord`：贝塞尔细分弦高。`0.002` = 高面数（house 单 5.7 万面）；`0.001` 翻倍；`0.01` 掉到 3 万面但圆弧可见直弦。
- `--potrace-turd`：去噪面积 mm²，默认 0.4，按 mm/px 折成 px² 传给 `-t`。
- potrace 二进制固化在 `tools\potrace\potrace.exe`（1.16，含 `mkbitmap.exe`、`COPYING`）。换机只需带上这个目录；也可用 `--potrace-bin` 或 `POTRACE_BIN` 指定。

## 顺序（本轮定稿）

1. **矢量化**：potrace 出多边形（保留粗细）。
2. **规整**：同一命令里 `--frame-regularize force --frame-petals 17` 把外轮廓重建成 17 等径瓣（或圆形稿保持正圆）。省一次往返。
3. **交付图**：另跑 `petal_crop.py --petals 17` 出 6 张花瓣 PNG（给客户/Illustrator 用，不是建模必需品）。
4. **建模**：同一次 `--vectorize potrace` 调用直接出 STL，曲线不落地成位图。

## 验收（三条硬指标）

| 指标 | 量法 | 阈值 | house 实测 |
|---|---|---|---|
| 转折度 | 浮雕顶面边界角变化总和 ÷ 边界长度 | ≤ 26 °/mm | 上传件 23.9 / v14 27.0 / v16 26.0 |
| 直边占比 | 局部转折 <1°/mm 的边界长度占比 | 不比上一版低 | v14 18.6% → v16 21.2% |
| 线宽保真 | 顶面骨架中位宽 mm | 与源稿差 ≤0.05 | 原图 1.53 / v13 1.54 |

量法脚本：`tmp\flow_measure.py`（取 z 最高、法向 +Z 的面 → 边界边成环 → 逐段角度）。三个数只看相对关系，别跨脚本比较绝对值。

## 交付 SVG

同一条命令加 `--svg`，落两个文件（`run_batch` 默认开，落在该款式 `_记录\`；单套仅多 0.2s）：

- `lines.svg`：按 mm 坐标分层的「底面 / 图案」两层，用于核对和二次排版；
- `art_potrace.svg`：potrace 原件（真正的直线段 + 三次贝塞尔），改稿直接拖进 Illustrator。

## 回归（出模前必跑）

```text
.venv\Scripts\python.exe tests\test_vectorize_potrace.py
```

四条判据：正方形四条边仍是直的（轴附近边 ≥97%）、直角没被磨圆（外环 ≤12 点）、正圆不起疙瘩（径向极值 ≤10，描边引擎同图 263 个）、孔洞不丢。全 PASS 才 build。

## 反模式：骨架重绘（本次踩过，客户已否决）

`cap_stroke_width()` 与 `raster_to_svg.py --cap-mm` 都是：`skeletonize` 取骨架 → 逐点半宽 `min(dt, cap/2)` → 沿骨架用圆盘盖回。
骨架在水墨中线本来就在 ±1px 摆，重绘后笔画两侧跟着摆、端头成球头：

- 笔画边界抖动 **203.8 → 365.4 °/mm（1.8×）**；
- 字母 E 的直边被做成波浪，方角变圆头，客户一眼看出"字母是弯的"；
- 线宽被改成 cap 值，等于擅自改稿。

**症状词**：字母弯、直边波浪、笔画端头圆鼓、线比原图粗/细、转折度比上一版更差。
**处理**：换 `--vectorize potrace`，别调参救骨架重绘。

## 其他坑

- potrace 把全部子路径塞进**同一个** `<path>`（多个 `M…Z`），解析必须按子路径切，否则只剩一个环、几何崩。
- potrace 的 `<g>` 是 `translate(0,H) scale(0.1,-0.1)`：路径数据里的 y 是"自下往上"，正好等于模型坐标（等于 `mask_to_geometry` 里 `y=-row`），所以**只取缩放比例、不做 y 翻转**；平移是常数，后面按包围盒居中可忽略。
- 二值图放大再 potrace（`--scale` 在二值掩码上）= 放大台阶，转折度会从 38 炸到 234。必须让 LANCZOS 作用在**灰度源图**上。
- 面数上去了就要看 OpenSCAD 并集：5.7 万面 / 6 万顶点仍稳（1.0s 渲染）；到 10 万面先跑一次 confirm 水密，别直接批量。
