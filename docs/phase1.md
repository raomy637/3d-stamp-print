# 第一阶段执行计划

基线为 feature/multiline-tab 的 e9de47e。用户确认本阶段整理现有项目，保留模型与订单。仅处理模型，不接入设备、切片或打印。新增笔架单独建档，不改旧批次。

1. 在独立分支记录范围。盘点私有资产，仓库外做独立副本、SHA-256 校验和抽样恢复。排除浏览器资料。保留原目录、Git 索引和历史。
2. 独立任务先补失败测试。批次验收失败只留诊断，保护上一个合格交付。修复文字入口，说明字体授权边界。测试仅用临时样本。
3. 收紧新增输出的 Git 忽略与 Agent 读取范围。记录两条旧流程的环境、脱敏复测步骤与结果。核对原始资产和 Git 变更。
4. 新品先核对链接并确认方向，另记尺寸假设、版本、造型和几何验收结果。先做独立样件，暂不迁移项目架构。

任一步发现历史文件变化时，停止影响相关目录的操作，保留现场和诊断。未经单独确认不做历史清理或发布。

## 执行记录

- 在 `codex/phase1-protect` 分支实施。已有模型和订单原地保留。在仓库外 `D:/opencode/3D-stamp-print-backups/20261223-e9de47e` 建立同盘副本。清单覆盖 4,361 个文件、5,136,126,194 字节，含 1,067 个 STL。逐项复核原件和副本 SHA-256，另抽样恢复 30 个文件。排除 36 个浏览器配置目录及缓存。同盘副本无法应对整盘故障。该副本已于 2026-12-31 经用户确认删除，原目录资产仍在。
- 批次输出使用独立副本，混合合格与失败样件的批次仅留诊断，保护上一份合格包。发布失败尝试回滚。已有历史结果的旧目录应保留，重跑时使用新目录。异常断电后先核对锁文件、诊断和原包再恢复。
- 图案印章测试使用合成图和临时目录。文字印章 3.0.0 的批处理和启动脚本使用子项目环境。根目录及子项目的 .venv 均为 Python 3.14.3。字体文件版本与授权待办见 [清单](../text-stamp/docs/guides/font-inventory.md)，未放行商用。
- 新增私有目录忽略规则并限制整库暂存。Git 已跟踪的浏览器相关路径不会自动取消跟踪。仅依据路径在备份目录生成 5,428 项候选清单 `tracked-profiles-review.json`，未读取浏览器内容。发布仓库前仍须单独处理跟踪记录及历史。本次未推送。2026-12-31 已按方案清理全部历史的 `out/`、`print/`、`inputs/` 并推送公开仓库 `main`，旧历史备份与资产快照均已删除；推送规则见 [push-policy.md](push-policy.md)。
- [苔岩小兽设计](superpowers/specs/2026-12-23-mossling-design.md) 单独交付在本地 `work/打样/苔岩小兽-v1`。11 项几何检查通过，包含 8、10、13 mm 圆杆。Blender 重新打开后确认尺寸与 STL 一致，均为单体。尚未切片或实测。

## 复核方法

从仓库根目录运行以下 PowerShell 命令。备份快照已删除，原来核对快照的 `protect_assets.py verify` 命令不再执行。

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q tests
.\.venv\Scripts\python.exe -B tests/test_locator_ring.py
.\.venv\Scripts\python.exe -B tests/test_size_ref.py
.\.venv\Scripts\python.exe -B tests/test_round_rim.py
.\.venv\Scripts\python.exe -B work/打样/苔岩小兽-v1/源文件/verify.py
```

根目录 29 项测试及三个独立脚本通过。文字子项目在隔离副本内用子项目解释器执行 `-B -m pytest -q --ignore=tests/test_e2e.py`，221 项通过。另从根入口以临时清单中的 `TEST|STAMP` 调用 OpenSCAD，核对双行 STL、预览和 ZIP。GUI 只验证启动参数，未覆盖完整交互及整套端到端测试。
