# 文字印章（英文名）路线

> 适用于「英文名字印章」：一行或多行文字、压出来是凹字。
> 引擎在 `text-stamp\`（stampgen 3.0.0，从 3D 打印电脑 `D:\HA1\PJ1` 迁入），
> 入口是 `tools\text_stamp_batch.py`。**不要**用 `stamp_pipeline.py` 走文字：那条路是图案浮雕，不处理排版。

## 1. 开工前必须确认

| 项 | 默认 | 说明 |
|---|---|---|
| 名字清单 | — | 一行一个名字；行内写 `\|` 表示强制换行（`MARY\|JANE`） |
| 单号 / 日期 | — | 订单号 + `YYYYMMDD`，落到 `work\订单\<日期>\<单号>\` |
| 行距 | **2.5mm** | 相邻两行**墨迹净空**，不是基线距；最小 2.0 |
| 最多几行 | 不限 | `--max-lines 0` = 不限；用户说"最多两行"才传 2 |
| 字体 | 沿用保存的配置，新配置默认 Arial | 商业订单需显式指定已核准的字体和字重，并检查日志记录的实际字体文件。禁止把 ELEGANT TYPEWRITER 作为商用默认项，[字体许可待核项](../../../../text-stamp/docs/guides/fonts.md#商用待核项) |

默认排版口径（不要私自改）：字号固定 **6mm**、底座长按最宽行自动伸缩（上限 **60mm**）、
底座宽 = 墨迹总高 + 0.1mm 向上取整 0.1、底座高 10mm、字面挤出 6mm、总高 16mm。

## 2. 换行规则（引擎行为，别在文档里另立一套）

1. 写了 `|` → **强制按它分行**，一行装得下也不合并；行数不限。
2. 没写 `|` 且一行装不下 → 按**空格优先**拆词，单个长单词才按字符拆；取"最宽行最窄"的均衡切法。
3. 换行优先于缩字：字号仍 6mm，宁可把底座加宽；只有"空格拆不开又贴住 60mm"时才轻微压字距。
4. 多行整体墨迹上下居中；底座宽随之变大，底座长只看最宽那一行。

## 3. 命令

```powershell
# 单批出件（推荐）
.\.venv\Scripts\python.exe tools\text_stamp_batch.py --names '清单.txt' --order '单号' --date 'YYYYMMDD' --gap 2.5
```

- `--help` 可直接从主环境查看。批处理发现当前环境缺少 Pillow 或 fontTools 时，会显示选中的解释器，并转交给 `text-stamp\.venv313` 或 `text-stamp\.venv` 中具备依赖的环境。
- 图形界面从 `text-stamp\run.bat` 启动，同样会在这两个环境里选择具备 GUI 依赖的解释器。
- 只看排版不出模型：`stampgen fit --names <txt> --line-gap 2.5`（表格带行数与分行结果）。
- 改行距：`--gap 3.0`；关自动换行：`--no-wrap`；改上限：`--max-width 50`。
- 手工跑引擎：`cd text-stamp` → `$env:PYTHONPATH='src'` → `.\.venv\Scripts\python.exe -m stampgen batch --names a.txt --outdir out --openscad ..\tools\openscad\openscad.exe`。
  stampgen **只认 OpenSCAD 2021.01**（`tools\openscad\openscad.exe`），不要指向 nightly/Manifold 那套。

## 4. 产出（与主项目同构）

```
work\订单\<日期>\<单号>\
├─ <名字>\打印模型\<名字>.stl          ← 唯一可打印件
├─ <名字>\_记录\<名字>_report.json      ← art_size_mm / base_size_mm / line_count / lines
├─ <名字>\_记录\<名字>_preview.png      ← 等轴预览（已翻转成正读）
├─ INDEX.md  timing.json  timing.md  <单号>_STL.zip  preview_all.png
└─ _交付\                              ← STL + 预览副本，直接发客户
```

- 文件名里 `|` 会变成 `-`（Windows 不允许 `|`）；显示名保持原样。
- `MARY|JANE` 与 `MARY-JANE` 视为**同一件**，第二个会被判重名跳过。

## 5. 验收

1. `INDEX.md` 的行数/底座尺寸与客户要求一致；多行的件必须亲眼看 `preview_all.png` 是否读得通。
2. 每件 STL 水密、`report.json` 的 `base_size_mm` ≤ 60。
3. 预览图是**镜像件翻正后**的样子，不能拿它当压印样张；实物压一次才算验证（未压写"未压测"）。

## 6. 已知坑

- `|` 既不是字也不是空格，别在名字清单里当装饰符用。
- 行距调大只让底座变宽（Y 向），底座长（X 向）不变；客户说"字变小了"通常是触发了压字距，看 `report.json` 的 `letter_spacing`。
