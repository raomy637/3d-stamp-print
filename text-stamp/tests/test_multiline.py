"""多行排版（换行）的单元测试。

覆盖的契约：
1. 单行行为必须与改造前逐位一致 —— 老成品不能因为升级而变尺寸；
2. ``|`` 手动分行是硬指令，多长都不许被自动改回一行；
3. 放不下时自动换行，且**优先断空格**，字号不动；
4. 行距只影响底座宽度（Y），不影响字号与底座长度；
5. 行数不设上限（2 行、3 行、4 行都要能排）；
6. 底座宽度 = 墨迹总高 + 0.1 向上取整到 0.1；
7. ``max_lines=1`` / ``wrap=False`` 能关掉自动换行。
"""

from __future__ import annotations

import dataclasses
import math

import pytest

from stampgen import metrics, validate
from stampgen.config import StampSpec


@pytest.fixture()
def wide(metrics_of) -> StampSpec:
    """用生产默认的底座宽度（6.6mm）与 60mm 上限，走的正是真实求解路径。

    多行时底座会被自动加宽，所以这里不需要（也不该）把 base_width 提前放大。
    """
    spec = StampSpec(weight_offset_mm=0.0)
    spec.font_size_mm = 6.0
    return spec


def _base_width_from_span(span: float) -> float:
    return math.ceil((span + 0.1) * 10) / 10


def _ink(fm, text: str, size: float) -> tuple[float, float]:
    return metrics._ink_box(fm, text, size, 0.0)


# ---------------- 1. 单行不能变 ----------------


@pytest.mark.parametrize("name", ["AMANDA", "MIKE", "BELLA"])
def test_single_line_matches_legacy_fit(metrics_of, wide, name):
    old = metrics.fit(metrics_of, name, wide)
    new = metrics.fit_block(metrics_of, name, wide)
    assert new.lines == [name]
    assert new.line_count == 1
    assert new.size_mm == pytest.approx(old.size_mm)
    assert new.spacing == pytest.approx(old.spacing)
    assert new.base_len_mm == pytest.approx(old.base_len_mm)
    assert new.base_width_mm == pytest.approx(old.base_width_mm)
    assert new.line_y == pytest.approx([0.0])


def test_single_line_keeps_text_offset_in_scad(metrics_of, face, wide):
    """单行时渲染层的 line_y 必须是 0，偏中仍由 text_offset_y 负责（模板口径未变）。"""
    from stampgen import template

    fit = metrics.fit_block(metrics_of, "AMANDA", wide)
    params = template.RenderParams.build("AMANDA", face, wide, fit, metrics_of)
    assert params.line_y == [0.0]
    assert params.text_offset_y != 0.0


def test_multi_line_has_no_double_offset(metrics_of, face, wide):
    """多行时 line_y 已经把整体居中算好，text_offset_y 必须归零，否则平移两次。"""
    from stampgen import template

    fit = metrics.fit_block(metrics_of, "MARY|JANE", wide)
    params = template.RenderParams.build("MARY|JANE", face, wide, fit, metrics_of)
    assert params.text_offset_y == 0.0
    assert len(params.line_y) == 2
    assert params.lines == ["MARY", "JANE"]


# ---------------- 2. 手动分行 ----------------


def test_manual_break_is_forced(metrics_of, wide):
    """MARY|JANE 明明一行装得下，也必须照用户的意思断成两行。"""
    one = metrics.fit_block(metrics_of, "MARY JANE", wide)
    two = metrics.fit_block(metrics_of, "MARY|JANE", wide)
    assert one.line_count == 1
    assert two.lines == ["MARY", "JANE"]
    assert two.size_mm == pytest.approx(one.size_mm)  # 断行不缩字


def test_manual_break_accepts_newline(metrics_of, wide):
    assert metrics.fit_block(metrics_of, "MARY\nJANE", wide).lines == ["MARY", "JANE"]


def test_multi_line_is_centered(metrics_of, wide):
    fit = metrics.fit_block(metrics_of, "MARY|JANE", wide)
    lo0, hi0 = _ink(metrics_of, "MARY", fit.size_mm)
    lo1, hi1 = _ink(metrics_of, "JANE", fit.size_mm)
    top = max(fit.line_y) + hi0
    bottom = min(fit.line_y) + lo1
    assert top + bottom == pytest.approx(0.0, abs=0.02)


# ---------------- 3. 自动换行 ----------------


def test_autowrap_splits_on_space_not_chars(metrics_of, wide):
    """MARY JANE 一行放不下时应该断在空格，而不是把单词劈开。"""
    narrow = dataclasses.replace(wide, max_width_mm=40.0)
    fit = metrics.fit_block(metrics_of, "MARY JANE", narrow)
    assert fit.line_count == 2
    assert fit.lines == ["MARY", "JANE"]
    assert fit.size_mm == pytest.approx(6.0)  # 换行优先，不靠缩字


def test_autowrap_keeps_size_and_only_grows_base(metrics_of, wide):
    narrow = dataclasses.replace(wide, max_width_mm=30.0)
    fit = metrics.fit_block(metrics_of, "JOHN PAUL SMITH", narrow)
    assert fit.line_count >= 2
    assert fit.size_mm == pytest.approx(6.0)
    assert fit.base_width_mm > metrics.ink_height_mm(metrics_of, "JOHN", 6.0)


def test_wrap_disabled_stays_one_line(metrics_of, wide):
    no_wrap = dataclasses.replace(wide, max_width_mm=20.0, wrap=False)
    fit = metrics.fit_block(metrics_of, "CHRISTOPHER JAMES", no_wrap)
    assert fit.line_count == 1


def test_max_lines_one_disables_wrap(metrics_of, wide):
    spec = dataclasses.replace(wide, max_width_mm=20.0, max_lines=1)
    assert metrics.fit_block(metrics_of, "CHRISTOPHER JAMES", spec).line_count == 1


def test_max_lines_caps_line_count(metrics_of, wide):
    spec = dataclasses.replace(wide, max_width_mm=20.0, max_lines=2)
    assert metrics.fit_block(metrics_of, "JOHN PAUL SMITH", spec).line_count <= 2


# ---------------- 4. 行距 ----------------


def test_gap_only_changes_base_width(metrics_of, wide):
    tight = dataclasses.replace(wide, line_gap_mm=2.0, min_line_gap_mm=2.0)
    loose = dataclasses.replace(wide, line_gap_mm=4.0, min_line_gap_mm=2.0)
    a = metrics.fit_block(metrics_of, "MARY|JANE", tight)
    b = metrics.fit_block(metrics_of, "MARY|JANE", loose)
    assert a.size_mm == pytest.approx(b.size_mm)
    assert a.base_len_mm == pytest.approx(b.base_len_mm)
    assert b.base_width_mm - a.base_width_mm == pytest.approx(2.0, abs=0.2)


def test_gap_is_ink_clearance(metrics_of, wide):
    """行距的定义是相邻两行墨迹之间的净空，不是基线距。"""
    fit = metrics.fit_block(metrics_of, "MARY|JANE", wide)
    lo0, _ = _ink(metrics_of, "MARY", fit.size_mm)
    _, hi1 = _ink(metrics_of, "JANE", fit.size_mm)
    clearance = (fit.line_y[0] + lo0) - (fit.line_y[1] + hi1)
    assert clearance == pytest.approx(wide.effective_gap(), abs=0.02)


def test_gap_has_floor(metrics_of):
    spec = StampSpec()
    spec.line_gap_mm = 0.5
    spec.min_line_gap_mm = 2.0
    assert spec.effective_gap() == 2.0


# ---------------- 5. 多行 ----------------


@pytest.mark.parametrize(
    "name,lines",
    [
        ("A|B", 2),
        ("JOHN|PAUL|SMITH", 3),
        ("JOHN|PAUL|GEORGE|RINGO", 4),
    ],
)
def test_many_lines(metrics_of, wide, name, lines):
    fit = metrics.fit_block(metrics_of, name, wide)
    assert fit.line_count == lines
    assert len(fit.line_y) == lines


def test_base_width_formula(metrics_of, wide):
    fit = metrics.fit_block(metrics_of, "JOHN|PAUL|SMITH", wide)
    tops = [y + _ink(metrics_of, ln, fit.size_mm)[1] for y, ln in zip(fit.line_y, fit.lines)]
    bottoms = [y + _ink(metrics_of, ln, fit.size_mm)[0] for y, ln in zip(fit.line_y, fit.lines)]
    span = max(tops) - min(bottoms)
    assert fit.base_width_mm == pytest.approx(_base_width_from_span(span), abs=0.1)


def test_base_len_follows_widest_line(metrics_of, wide):
    fit = metrics.fit_block(metrics_of, "MARY|JANE", wide)
    widest = max(fit.line_widths)
    assert fit.base_len_mm == pytest.approx(widest + 2 * wide.margin_mm, abs=0.01)


# ---------------- 6. 落盘命名 ----------------


def test_file_stem_replaces_break_mark():
    """Windows 文件名不允许 |，落盘要换成 -，但显示名不变。"""
    assert validate.file_stem("MARY|JANE") == "MARY-JANE"
    assert validate.file_stem("MARY\nJANE") == "MARY-JANE"


def test_duplicate_detects_break_variant():
    unique, dups = validate.dedupe(["MARY|JANE", "MARY-JANE"])
    assert unique == ["MARY|JANE"]
    assert dups == ["MARY-JANE"]


def test_char_limit_counts_per_line(metrics_of, wide):
    """17 个字的名字会自动排成两行，不该因为「整串 17 字」被拦下。"""
    issues = validate.validate_batch(["CHRISTOPHER JAMES"], metrics_of, wide)
    assert not validate.blocking_issues(issues["CHRISTOPHER JAMES"])


# ---------------- 7. 多行大小写（方案 A） ----------------


def test_multi_case_applies_per_word():
    """多行也吃顶部「大小写」：每词首字母大写，空行原样保留。"""
    from stampgen.core.batch import _with_case
    from stampgen.core.block import CardSpec

    card = CardSpec(text="the fork family\n\nzoe", lines=["the fork family", "", "zoe"])
    upper = _with_case(card, "upper")
    assert upper.lines == ["THE FORK FAMILY", "", "ZOE"]
    cased = _with_case(card, "capitalize")
    assert cased.lines == ["The Fork Family", "", "Zoe"]
    assert _with_case(card, "keep") is card
    # 幂等：卡片上已经转过的文本再过一遍不会二次转坏
    assert _with_case(cased, "capitalize").lines == cased.lines
