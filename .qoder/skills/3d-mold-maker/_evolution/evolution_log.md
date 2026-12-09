# Evolution Log — 3d-mold-maker

> Wiki 层，只增长不重置。每条一行；MAJOR 变更要能追溯到 governance_runs 记录。

| 日期 | 版本 | 级别 | 变更 | 记录 |
|---|---|---|---|---|
| 2026-12-09 | v12.1 | MAJOR | 定位圈定稿并固化：新增 `src/locator_ring.py`（环体/定位/闭式体积 SSOT）、`stamp_pipeline` 六个 `--locator-*` 参数、`tools/wing_mold.py` 入库（异形剪影切模+底模，参数同名）；客户口径「定位圈 = 底模顶面凸一圈墙 + 中间实心浅坑（不打穿）」，墙高 1.0，通孔改为显式 `--locator-through`。SKILL.md 加硬规则节 + 路线 + 核验 + 资源，新增 `references/locator-ring.md`，并把 SKILL.md 压回 11999 字符。 | `governance_runs/20261209_172856-add-locator-ring.md`、`raw_traces/benchmark_20261209_172856.md`、`raw_traces/retrospective_20261209.md` |
| 2026-12-08 | — | MAJOR | 新增第三条路线「英文名文字印章」：迁入 text-stamp（stampgen）+ `tools/text_stamp_batch.py`，支持多行自动/手动换行、行距 2.5mm 可调；SKILL.md 加路线行与口径隔离，新增 `references/text-stamp.md` | `governance_runs/20261208_111900-add-text-stamp.md`、`raw_traces/benchmark_20261208_111900.md`、`raw_traces/retrospective_20261208.md` |
