# 定位圈（Locator Ring）：底模顶面凸一圈墙 + 中间实心浅坑

> 2026-12-09 定稿（客户实物件校准）。客户口径一句话：**「以后我说要有定位圈的都是这种样式」**
> —— 底模顶面凸一圈墙，中间是**实心浅坑（不打穿）**；只有明确要「吸管从孔里穿下去绑绳」才做通孔。

## 一句话口径（先看这条，不要凭手感做）

- **定位圈 ≠ `--pocket` 沉台。** `--pocket` 是在底模上挖一圈**凹**台（压出的粘土凸起一圈）；定位圈是底模顶面**凸**一圈墙。两者方向相反，不可互相替代。
- **默认不打穿。** 中间是坑，坑底 = 底模顶面，底下仍是实心。打穿要显式加 `--locator-through`。
- **位置**：φ内径圆的**上沿（最高点）** 距成品轮廓（= 切模内腔线）默认 3.0mm；即底模上环外沿距剪影边缘约 2.0mm。
- 单位一律 mm；内径默认 φ5、墙厚 1.0、墙高 1.0。

## 参数（`src/stamp_pipeline.py`）

| 参数 | 默认 | 含义 |
|---|---|---|
| `--locator-ring DIA` | 关 | 定位圈内径 mm；给了才做。常用 5 |
| `--locator-wall W` | 1.0 | 凸墙墙厚；贴边放不下会自动收窄到 0.9/0.8/0.7/0.6 并回报 `wall_narrowed` |
| `--locator-h H` | 1.0 | 凸墙高出底模顶面；同时是**盲坑深度**（坑深 = 墙高，视觉上齐平） |
| `--locator-clear-top C` | 3.0 | φDIA 圆顶距成品轮廓 |
| `--locator-at AT` | `top-center` | 环心：`top-center`（默认，按外框中心竖线取最上沿）或 `X,Y` 绝对坐标 |
| `--locator-through` | 关 | 中间打穿成通孔（仅吸管穿孔用） |

命令示例（印章/切模件，带定位圈、不打穿）：

```
.venv\Scripts\python.exe src\stamp_pipeline.py --input <图> --out <目录> ^
    --size 90 --thr 128 --locator-ring 5 --locator-wall 1.0 --locator-h 1.0 --locator-clear-top 3
```

异形剪影（翅膀/花瓣外轮廓这类**不能当外框喂 pipeline**的件）走 `tools\wing_mold.py`，参数同名：

```
.venv\Scripts\python.exe tools\wing_mold.py --mask <蒙版.png> --out work\打样\<项目> ^
    --sizes 90 95 --locator-ring 5 --locator-h 1.0
```

## 几何与实现（`src/locator_ring.py`）

- `annulus_mesh(cx, cy, r_in, r_out, z0, z1, segments=96)`：96 边形环体，四张面（外壁/内壁/上环/下环）手拼，水密、`euler=0`。
- `place_ring(cavity_poly, base_poly, dia, wall, clear_top, at)`：算环心。`top-center` = 外框中心竖线与轮廓最上交点再下移 `clear_top + dia/2`；`X,Y` 直接用给定坐标。环必须整圈落在 `base_poly.buffer(-(r_in+wall))` 内，放不下按 1.0→0.6 逐档收窄，连 0.6 都不行就抛 `ValueError`（**不许静默出坏件**）。
- `apply_locator_ring(base_mesh, cavity_poly, base_poly, base_top, ...)`：并环（向下嵌 `embed=0.5` 避免共面布尔），`through=True` 再用圆柱差出通孔；返回 `(mesh, metrics)`。
- `ring_expected_volume(dia, wall, height, base_top, through)`：闭式体积增量 = 环带×高（嵌进顶面的部分与底模重合，不增量）；通孔再扣 `π r_in² × base_top`。调用方必须拿它对账（误差 <0.5%）。
- `base_top`：凸模（`raise`）是 `base_thickness + relief`（默认 3+2.5=5.5），凹模（`sink`）是 `base_thickness`。环永远长在**平坦顶面**上。

## report / 落盘字段

`report.json` 的 `locator_ring`（`tools\wing_mold.py` 另留 `hang_ring` 同值，兼容老核查脚本）：

```json
{"dia_mm":5.0,"wall_mm":1.0,"wall_narrowed":false,"outer_dia_mm":7.0,"height_mm":1.0,
 "through":false,"pit_depth_mm":1.0,"embed_mm":0.5,"center_mm":[0.0,-7.93],
 "center_from_left_mm":45.0,"center_from_top_mm":13.59,
 "clear_top_mm":2.95,"ring_out_to_edge_mm":1.95,"expected_volume_mm3":18.8}
```

- `clear_top_mm` 是**实测最短距离**（环心到轮廓的最近点 − r_in），可能比设定值小 0.05（轮廓在中心附近是 V 形斜边）。要按设定值判就用 `center_from_top_mm - dia/2`。
- 不做定位圈时 `locator_ring` 为 `null`，不是缺字段。

## 核验（出件后必做）

1. 水密 + 单实体 + 体积正；体积与 `expected_volume_mm3` 差 <0.5%（实测 90/95 两套：+0.01% / −0.00%）。
2. **默认件 `euler_number == 2`**（无通孔）；带通孔的件 `euler == 0`（恰好一个贯穿孔）。**不要**断言成品 euler==2 以外的情况——带闭合浮雕环的底模本来就会每个浮雕环多一条 tunnel。
3. 高度：成品总高 = 底模高 + `--locator-h`（实测 6.5 → 7.5）。
4. 剖面抽查：环下 0.05~0.25mm 处环心 6mm 内应**全实心**（证明没打穿）；环上只剩 2.5–3.5mm 半径的墙截面。
5. 回归脚本：`tests\test_locator_ring.py`（环体 / 定位 / 盲坑 / 通孔 / 收窄 / 流水线接线 六组）。

## 坑（都踩过）

- **别用 `--pocket` 冒充定位圈**：`--pocket` 是沉台（凹），会把粘土压出凸起一圈，和客户要的方向相反。2026-12 首版就是这么错的。
- **别默认打穿**。客户第一句话是「我不是要空心的」；通孔版在切片器里看着像，实物一压粘土就漏泥、且环内壁没有支撑台阶。
- `load_mask` 对稀疏黑线图自动阈值会取 0（前景 0%），必须显式 `--thr 128`。
- 环心在 `top-center` 时取的是**外框**中心竖线，不是图案重心；图案在框内偏置时段要改用 `--locator-at X,Y`。
- 环放不下时先考虑 `--locator-at` 挪位或减小内径，不要为了塞下去把 `--locator-wall` 压到 0.6 以下（FDM 打不出、手压会断）。
