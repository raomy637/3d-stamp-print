"""命名口径：清洗、大小写、落盘名、判重、字数上限。

从 ``stampgen.validate`` 原样搬出（行为未改），并新增
:func:`check_text_len` —— 单行/多行两套字数口径差异只有一处：
单行按整行数字数，多行按「最长那一段」数（多行的真正约束是可用区）。

``stampgen.validate`` 保留为门面，旧调用点不用改。
"""

from __future__ import annotations

import re
from typing import Iterable

from ..config import CASE_MODES

MANUAL_BREAKS = ("|", "\n")
"""手动换行记号：``|`` 与回车。落盘时要换成 ``-``（Windows 文件名不认）。"""


def normalize_names(raw: Iterable[str]) -> list[str]:
    """去空白、去空行，保持原始顺序。"""
    result: list[str] = []
    for line in raw:
        name = (line or "").strip()
        if name:
            result.append(name)
    return result


def _capitalize_word(match: re.Match[str]) -> str:
    word = match.group(0)
    return word[:1].upper() + word[1:].lower()


def apply_case(names: Iterable[str], mode: str) -> list[str]:
    """按 ``mode`` 转换大小写，保持顺序与空行处理不变。

    * ``keep``：原样
    * ``upper``：全部大写
    * ``lower``：全部小写
    * ``capitalize``：每个空格分隔的词首字母大写，其余小写
      （``mary jane`` → ``Mary Jane``；连字符算同一个词）
    """
    if mode not in CASE_MODES:
        mode = "keep"
    result: list[str] = []
    for name in names:
        if mode == "upper":
            result.append(name.upper())
        elif mode == "lower":
            result.append(name.lower())
        elif mode == "capitalize":
            result.append(re.sub(r"\S+", _capitalize_word, name))
        else:
            result.append(name)
    return result


def file_stem(name: str) -> str:
    """名字 → 落盘用的文件主名。

    ``|`` 是手动分行记号，但 Windows 文件名不允许它，统一换成 ``-``；
    其余非法字符同理。大小写原样保留，方便用户按名字找文件。
    """
    stem = name.replace("|", "-").replace("\n", "-")
    for ch in '<>:"/\\?*':
        stem = stem.replace(ch, "-")
    stem = " ".join(stem.split()).strip(" .")
    return stem or "stamp"


def output_key(name: str) -> str:
    """重复判定用：文件名主名的小写形式（不区分大小写 + 分行符归一）。"""
    return file_stem(name).casefold()


def dedupe(names: Iterable[str]) -> tuple[list[str], list[str]]:
    """拆成 (首次出现的名字, 重复出现的名字)，保持原始顺序。

    **按输出文件名比较** —— 输出文件是 ``<名字>.stl``，而 Windows / macOS
    的文件名不区分大小写，``DAISY`` 和 ``Daisy`` 会写进同一个文件，
    后一个把前一个覆盖掉（清单 8 个、实际只剩 7 个 STL）。
    多行名里的 ``|`` 会换成 ``-``，所以 ``MARY|JANE`` 与 ``MARY-JANE``
    也必须算重复，否则同样互相覆盖。
    """
    seen: dict[str, str] = {}
    unique: list[str] = []
    duplicates: list[str] = []
    for name in names:
        key = output_key(name)
        if key in seen:
            duplicates.append(name)
        else:
            seen[key] = name
            unique.append(name)
    return unique, duplicates


def text_lines(text: str) -> list[str]:
    """按手动换行记号切行（``|`` / 回车），保留空段。"""
    return (text or "").replace("\r\n", "\n").replace("\n", "|").split("|")


def check_text_len(text: str, max_chars: int, mode: str = "single") -> str | None:
    """字数上限检查；没问题返回 ``None``，超了返回一句人话。

    * ``mode="single"``：单行 tab，按**整行**数字数
      （``CHRISTOPHER JAMES`` 是 17 个字符，上限 16 就超了）
    * ``mode="multi"``：多行 tab，按**最长那一段**数 —— 多行真正的约束是
      可用区面积，字数只用来拦「单个词长到没边」，所以先按空格切词再数
      （``CHRISTOPHER JAMES`` 最长一段 11 个字符，不拦）
    """
    if max_chars <= 0:
        return None
    lines = [ln.strip() for ln in text_lines(text)]
    if mode == "multi":
        pieces = [w for ln in lines for w in ln.split()]
    else:
        pieces = lines
    longest = max((len(p) for p in pieces), default=0)
    if longest > max_chars:
        return f"单行 {longest} 个字符，超过上限 {max_chars}"
    return None
