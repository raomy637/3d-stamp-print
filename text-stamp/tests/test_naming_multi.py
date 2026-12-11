"""字数上限按模式参数化：单行按整行数，多行按最长一段数。

为什么要分模式：单行 tab 的字数上限是硬拦（一行放不下就是放不下），
多行 tab 的真正约束是可用区面积，字数只用来拦「单个词长到没边」——
拿整行去卡多行文案会把正常的三行短语误拦。
"""

from __future__ import annotations

from stampgen.core.naming import check_text_len, text_lines


def test_max_chars_counts_longest_line_in_multi_mode():
    # 多行按「最长一段」数：CHRISTOPHER JAMES → 最长 11 个字符，不拦
    assert check_text_len("CHRISTOPHER JAMES", max_chars=16, mode="multi") is None


def test_max_chars_still_blocks_long_single_name():
    # 单行按整行数：CHRISTOPHER JAMES 是 17 个字符（含空格），超过 16
    msg = check_text_len("CHRISTOPHER JAMES", max_chars=16, mode="single")
    assert msg is not None
    assert "17" in msg


def test_within_limit_passes_both_modes():
    assert check_text_len("MARY JANE", max_chars=16, mode="single") is None
    assert check_text_len("MARY JANE", max_chars=16, mode="multi") is None


def test_multi_mode_uses_manual_breaks():
    # || 与回车都是分行记号，分行后每段都很短
    assert check_text_len("CHRISTOPHER\n||\nJAMES", max_chars=11, mode="multi") is None


def test_single_mode_uses_manual_breaks_too():
    # 单行 tab 里 MARY|JANE 本来就是按两行出的，字数按最长行算
    assert check_text_len("MARY|JANE", max_chars=4, mode="single") is None


def test_over_long_word_blocks_even_in_multi():
    assert check_text_len("SUPERCALIFRAGILISTIC", max_chars=16, mode="multi") is not None


def test_zero_max_chars_disables_check():
    assert check_text_len("ANYTHING REALLY LONG", max_chars=0, mode="single") is None


def test_empty_text_passes():
    assert check_text_len("", max_chars=16, mode="single") is None
    assert check_text_len("\n\n", max_chars=16, mode="multi") is None


def test_text_lines_keeps_blank_segments():
    assert text_lines("A||B") == ["A", "", "B"]
    assert text_lines("A\nB") == ["A", "B"]
