r"""推送前门禁：确认将要入库/推送的文件不含私有资料、密钥与运行期产物。

用法（在仓库根或任意目录）：
    .\.venv\Scripts\python.exe tools\check_pushable.py            # 查已跟踪文件（会随 main 推送的全部内容）
    .\.venv\Scripts\python.exe tools\check_pushable.py --staged   # 只看已暂存、准备提交的文件
    .\.venv\Scripts\python.exe tools\check_pushable.py --root DIR # 指定其他仓库

退出码：0 = 通过；1 = 存在禁止推送的路径或内容（逐条列出）。
规则说明见 docs/push-policy.md；本脚本只做机械拦截，不能代替人工审阅。
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MAX_BYTES = 5 * 1024 * 1024
TEXT_LIMIT = 2 * 1024 * 1024

# 1) 路径黑名单：目录与文件名
PATH_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^work/"), "客户图与批次数据目录 work/"),
    (re.compile(r"^inputs/"), "源图目录 inputs/"),
    (re.compile(r"^out/"), "旧批次记录目录 out/"),
    (re.compile(r"^print/"), "旧批次可打印件目录 print/"),
    (re.compile(r"^tmp(?:[_-][^/]*)?/"), "临时目录"),
    (re.compile(r"(?:^|/)_交付/"), "交付目录 _交付/"),
    (re.compile(r"(?:^|/)_(?:edge|chrome|es|e_)[^/]*/"), "浏览器配置目录"),
    (re.compile(r"(?:^|/)(?:Local State|History|Login Data.*|Cookies.*|Web Data.*|Bookmarks)$"), "浏览器个人数据"),
    (re.compile(r"(?:^|/)\.venv[^/]*/"), "Python 虚拟环境"),
    (re.compile(r"^text-stamp/(?:data|dist|build|_smoke|OpenSCAD|letter_blocks/out|\.workbuddy-ai)/"), "text-stamp 运行期产物"),
    (re.compile(r"(?:^|/)(?:stampgen_config\.json|all_in_one_config\.json)$"), "含本机绝对路径的运行时配置"),
    (re.compile(r"(?:^|/)\.env(?:\.|$)"), "环境变量密钥文件"),
    (re.compile(r"(?:^|/)(?:id_rsa|id_ed25519|id_ecdsa)(?:\.|$)"), "SSH 私钥"),
    (re.compile(r"\.(?:pem|key|p12|pfx|stl|3mf|gcode|zip|log)$", re.IGNORECASE), "二进制产物 / 密钥 / 日志"),
]

# 2) 内容黑名单：只在文本文件里匹配
SECRET_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "私钥块"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}"), "GitHub 令牌"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), "GitHub 令牌"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"), "API 密钥"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS Access Key"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"), "Slack 令牌"),
]


def git(root: Path, *args: str) -> bytes:
    proc = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=root,
                          capture_output=True, check=True)
    return proc.stdout


def listed(root: Path, staged: bool) -> list[str]:
    if staged:
        raw = git(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    else:
        raw = git(root, "ls-files", "-z")
    return [p for p in raw.decode("utf-8", "replace").split("\0") if p]


def scan_text(path: Path, rel: str) -> list[tuple[str, str]]:
    try:
        data = path.read_bytes()
    except OSError:
        return []
    if len(data) > TEXT_LIMIT or b"\0" in data[:8000]:
        return []
    text = data.decode("utf-8", "ignore")
    hits = []
    for pattern, label in SECRET_RULES:
        m = pattern.search(text)
        if m:
            hits.append((rel, f"{label}（命中 {m.group(0)[:12]}…）"))
    return hits


def check(root: Path, staged: bool) -> tuple[list[tuple[str, str]], list[str], int]:
    files = listed(root, staged)
    bad: list[tuple[str, str]] = []
    warnings: list[str] = []
    for rel in files:
        path = root / rel
        if not path.is_file():
            continue
        for pattern, label in PATH_RULES:
            if pattern.search(rel):
                bad.append((rel, label))
                break
        else:
            size = path.stat().st_size
            if size > MAX_BYTES:
                bad.append((rel, f"超过 {MAX_BYTES // 1024 // 1024}MB 的大文件（{size / 1024:.0f}KB）"))
            bad.extend(scan_text(path, rel))
    return bad, warnings, len(files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="推送前检查：私有资料 / 密钥 / 运行期产物")
    parser.add_argument("--root", type=Path, default=REPO, help="仓库根目录（默认本仓库）")
    parser.add_argument("--staged", action="store_true", help="只查已暂存的文件")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        bad, warnings, count = check(root, args.staged)
    except subprocess.CalledProcessError as exc:
        print(f"git 调用失败：{exc}", file=sys.stderr)
        return 2
    for msg in warnings:
        print(f"WARN  {msg}")
    if bad:
        print(f"X 发现 {len(bad)} 项禁止推送的内容（共检查 {count} 个文件）：")
        for rel, reason in bad:
            print(f"  - {rel}  ←  {reason}")
        print("处理：移出暂存区（git rm --cached <路径>），补进 .gitignore；规则见 docs/push-policy.md")
        return 1
    print(f"OK 通过：{count} 个文件不含禁止推送的路径或内容")
    return 0


if __name__ == "__main__":
    sys.exit(main())
