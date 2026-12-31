# 推送规则：什么能推、什么不能推

本仓库是**公开** GitHub 仓库（`raomy637/3d-stamp-print`），任何推到 `main` 的文件都视为对外公开。判断标准只有一条：**这个文件是不是「别人拿到也能复现同样功能」所必需的代码/文档？不是就不要推。**

## 可以推送（白名单）

| 类别 | 例子 |
| --- | --- |
| 引擎与脚本 | `src/`、`tools/`、`scad/`、`text-stamp/src/`、`.qoder/skills/` 的脚本与模板 |
| 测试 | `tests/`、`text-stamp/tests/`（只用临时目录和**合成**输入） |
| 文档 | `README.md`、`AGENTS.md`、`docs/`、`guides/`、`CHANGELOG.md`、`text-stamp/README.md` 等 |
| 依赖声明 | `requirements.txt`、`guides/setup.md` |
| 项目自带字体 | `text-stamp/fonts/` 及其许可说明（`fonts.md`、`font-inventory.md`） |
| 第三方小工具 | `tools/potrace/`（含 COPYING）、`src/viewer/libs/three.min.js` 等带许可的库 |
| 界面资源 | `text-stamp/` 的图标、示例图等随代码发布的静态资源 |

## 不能推送（黑名单）

| 类别 | 具体内容 | 已由 `.gitignore` 忽略 |
| --- | --- | --- |
| 客户与订单资料 | `work/`、`work/订单/`、客户图、名字清单、订单号对应的原始图 | 是 |
| 私有源图 | `inputs/` | 是 |
| 历史批次数据 | `out/`、`print/`、`_交付/`、`*_STL.zip` | 是 |
| 生成模型 | `*.stl`、`*.3mf`、`*.gcode`、`*.zip` | 多数是 |
| 浏览器资料 | `_edge*`、`_chrome*`、`Default/Network/Cookies`、`Login Data`、`History`、`Local State` | 是 |
| 运行期产物 | `.venv*/`、`text-stamp/data|dist|build|_smoke/`、`.cache/`、`tmp*` | 是 |
| 本机配置 | `stampgen_config.json`、`all_in_one_config.json`（含本机绝对路径） | 是 |
| 密钥与凭证 | `.env*`、`*.pem`、`*.key`、`id_rsa*`、token/password/cookie | 部分 |
| 大文件 | 单个文件 > 5MB（OpenSCAD 便携包 43/224MB 各机自备） | 是 |
| 备份 | `D:\opencode\3D-stamp-print-backups\`（仓库外，永不入库） | — |

**内容红线**：即使文件路径合规，也不能出现真实客户姓名/邮箱/地址、真实订单号与客户对应关系、账号密码、API 令牌、私钥、内网 IP、本机用户目录路径（`C:\Users\...`）。文档里需要举例时用合成名称。

## 三条判定

1. 是新机器复现功能**必需**的吗？不是 → 不推。
2. 脱敏了吗？客户名、订单号、路径、主机名/IP → 换成占位或删除。
3. 能由代码重建吗？能重建的运行期产物（虚拟环境、缓存、STL、打包输出）→ 不推。

## 操作流程（每次提交/推送前）

```powershell
# 1) 只按明确路径暂存，不整库 git add -A
git add <具体文件或目录>
git diff --cached --name-only          # 人工核对这份清单
# 2) 机械门禁（0 = 通过，1 = 拦截）
.\.venv\Scripts\python.exe tools\check_pushable.py --staged
# 3) 提交并推送（只推 main）
git commit -m "feat|fix|docs|chore(scope): 说明"
git push origin main
```

- 推送前再跑一次全量检查：`python tools\check_pushable.py`（查全部已跟踪文件）。
- 脚本只拦已知路径/正则；**客户名、IP、本机路径仍需人工看 `git diff --cached`**。

## 分支约定

- `main` 是唯一长期分支，本地与 `origin/main` 保持一致。
- 功能/实验分支只在本地用，完成即并入 `main` 并删除；云端不再保留长期开发分支。
- 不用 `git push --force`（除非已按泄漏流程评估）；不推 tag 以外的临时引用。

## 发现不该推的内容怎么办

1. 立即停止推送，保留现场；把仓库临时转私有。
2. 联系 GitHub 支持清理缓存/孤立对象；把相关密码/令牌改掉。
3. 用 `git filter-repo` 从历史移除，`--force-with-lease` 推送后通知所有克隆者重新克隆。流程参照 2026-12-31 的旧历史清理记录（`docs/phase1.md` 与仓库外备份镜像）。
