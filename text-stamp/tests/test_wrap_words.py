"""自动换行的「缝合」规则：词之间留空格，字符之间不留。

背景：``_join`` 老实现按「第一项是不是单字符」判断该拼接空格还是直接相连，
于是 ``["A", "HAPPY"]`` 会缝成 ``AHAPPY`` —— 单字母词（A / I）被吃掉空格，
打印出来两个词粘在一起。判据应该是「**所有**项都是单字符」，那才是按字符切分。
"""

from __future__ import annotations

import dataclasses

from stampgen import metrics
from stampgen.config import StampSpec
from stampgen.core.ink import _join


def test_single_letter_word_keeps_space():
    assert _join(["A", "HAPPY"]) == "A HAPPY"
    assert _join(["I", "LOVE", "YOU"]) == "I LOVE YOU"


def test_char_split_still_glues():
    assert _join(["M", "A", "R", "Y"]) == "MARY"


def test_single_item_is_itself():
    assert _join(["MARY"]) == "MARY"
    assert _join(["A"]) == "A"
    assert _join([]) == ""


def test_autowrap_keeps_word_boundaries(metrics_of):
    """含单字母词的文案自动换行后，词边界必须完整（A 后面那个空格不许被吃掉）。"""
    narrow = dataclasses.replace(StampSpec(weight_offset_mm=0.0), max_width_mm=30.0)
    fit = metrics.fit_block(metrics_of, "A HAPPY FAMILY", narrow)
    assert fit.line_count >= 2
    assert " ".join(fit.lines).split() == ["A", "HAPPY", "FAMILY"]
