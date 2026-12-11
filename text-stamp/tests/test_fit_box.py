"""可用区求解测试（设计 §4.2 行距、§4.3 超限顺序、§5 尺寸口径）。

度量全部来自真实字体度量（Arial Regular），断言数字按实测写入；
求解顺序：缩字号（行距不变）→ 压行距（字号不动）→ overflow 报超量。
"""

from __future__ import annotations

import pytest

from stampgen.core.block import CardSpec, fit_box, solve_card
from stampgen.core.ink import _ink_box


@pytest.fixture(scope="session")
def fm():
    from stampgen.fonts import FontLibrary

    lib = FontLibrary()
    if not lib.scan():
        pytest.skip("内置字体库为空，跳过字体相关测试")
    face = lib.find("Arial", "Regular") or lib.scan()[0]
    return lib.metrics(face)


# ---------------- 正常排版：1 / 2 / 3 行 ----------------


def test_single_line_fits_default_area(fm):
    r = fit_box(["AMBER"], 40, 40, 2.5, metrics=fm)
    assert r.status == "ok"
    assert r.font_size_mm == pytest.approx(6.0)
    assert r.line_gap_mm == pytest.approx(2.5)
    assert len(r.line_y) == 1
    assert r.width_mm <= 40.0
    assert r.height_mm <= 40.0


def test_two_lines_fit_at_cap(fm):
    r = fit_box(["MARY", "JANE"], 40, 40, 2.5, metrics=fm)
    assert r.status == "ok"
    assert r.font_size_mm == pytest.approx(6.0)
    assert r.line_gap_mm == pytest.approx(2.5)
    assert r.lines == ["MARY", "JANE"]
    assert len(r.line_y) == 2 and len(r.line_widths) == 2


def test_three_lines_fit_at_cap(fm):
    r = fit_box(["MARY", "JANE", "SMITH"], 40, 40, 2.5, metrics=fm)
    assert r.status == "ok"
    assert r.font_size_mm == pytest.approx(6.0)
    assert r.height_mm <= 40.0


# ---------------- 超限顺序：先缩字号，行距不变 ----------------


def test_shrinks_font_before_gap(fm):
    """6mm 字号下两行超宽：先等比缩字号，行距净空保持 2.5mm 不动。"""
    r = fit_box(["THE QUICK", "BROWN FOX"], 40, 40, 2.5, metrics=fm)
    assert r.font_size_mm < 6.0
    assert r.line_gap_mm == pytest.approx(2.5)
    assert r.status == "size_shrunk"
    assert r.overflow_w_mm == 0.0 and r.overflow_h_mm == 0.0


def test_shrunk_font_keeps_gap_unchanged(fm):
    """高度不够先缩字号，行距仍是设定值（不先压行距）。"""
    r = fit_box(["MARY", "JANE"], 40, 12.0, 2.5, metrics=fm)
    assert r.font_size_mm < 6.0
    assert r.line_gap_mm == pytest.approx(2.5)


# ---------------- 字号到下限后压行距，字号不动 ----------------


def test_presses_gap_when_font_hits_floor(fm):
    """字号压到 3.0 仍高，才把行距从 2.5 压到 2.0 以上、字号保持下限。"""
    r = fit_box(
        ["AAAA", "BBBB", "CCCC", "DDDD"], 40, 18.5, 2.5, metrics=fm
    )
    assert r.font_size_mm == pytest.approx(3.0)
    assert r.line_gap_mm < 2.5
    assert r.status == "gap_compressed"
    assert r.overflow_h_mm == 0.0


# ---------------- 双双到限：overflow 并报超量 ----------------


def test_overflow_reports_height_excess(fm):
    r = fit_box(["AAAA", "BBBB", "CCCC", "DDDD"], 40, 17.0, 2.5, metrics=fm)
    assert r.status == "overflow"
    assert r.font_size_mm == pytest.approx(3.0)
    assert r.line_gap_mm == pytest.approx(2.0)
    assert r.overflow_h_mm > 0.0
    assert r.overflow_w_mm == 0.0


def test_overflow_reports_width_excess(fm):
    r = fit_box(["MARY JANE"], 10, 10, 2.5, metrics=fm)
    assert r.status == "overflow"
    assert r.overflow_w_mm > 0.0


# ---------------- 兜底：单行超宽按空格拆词 ----------------


def test_single_line_wraps_on_space(fm):
    r = fit_box(["CHRISTOPHER JAMES"], 40, 40, 2.5, metrics=fm)
    assert r.lines == ["CHRISTOPHER", "JAMES"]
    assert r.width_mm <= 40.0
    assert r.overflow_w_mm == 0.0


def test_one_long_word_is_not_split_by_characters(fm):
    # 单词内部不硬拆：宁可判超限，也不出「SUPERCALI／FRAGILISTIC」这种断词
    r = fit_box(["SUPERCALIFRAGILISTIC", "2026"], 40, 40, 2.5, metrics=fm)
    assert r.status == "overflow"
    assert r.overflow_w_mm > 0.0
    assert "SUPERCALIFRAGILISTIC" in r.lines


# ---------------- 行距口径：墨迹净空（字高不等也精确） ----------------


def test_gap_is_ink_clearance_unequal_heights(fm):
    r = fit_box(["BROWN FOX", "MARY"], 40, 40, 2.5, metrics=fm)
    lo0, _ = _ink_box(fm, "BROWN FOX", r.font_size_mm, 0.0)
    _, hi1 = _ink_box(fm, "MARY", r.font_size_mm, 0.0)
    clearance = (r.line_y[0] + lo0) - (r.line_y[1] + hi1)
    assert clearance == pytest.approx(r.line_gap_mm, abs=0.05)


def test_block_is_vertically_centered(fm):
    r = fit_box(["THE QUICK", "BROWN FOX"], 40, 40, 2.5, metrics=fm)
    boxes = [_ink_box(fm, ln, r.font_size_mm, 0.0) for ln in r.lines]
    top = max(y + hi for y, (_, hi) in zip(r.line_y, boxes))
    bottom = min(y + lo for y, (lo, _) in zip(r.line_y, boxes))
    assert top + bottom == pytest.approx(0.0, abs=0.02)


# ---------------- 空输入与几何口径 ----------------


def test_empty_input_status(fm):
    r = fit_box([], 40, 40, 2.5, metrics=fm)
    assert r.status == "empty"
    assert r.lines == []
    assert r.line_y == []


def test_base_size_is_ink_plus_margin(fm):
    """方案 A：底座只按字面给料，可用区降到上限（AMBER 6mm 远不到 40×40）。"""
    r = fit_box(["AMBER"], 40, 40, 2.5, metrics=fm)
    assert r.font_size_mm == pytest.approx(6.0)
    assert r.base_size_mm == pytest.approx(
        (r.width_mm + 7.0, r.height_mm + 7.0), abs=0.001
    )
    assert r.base_size_mm[0] < 47.0


def test_solve_card_is_ui_entry(fm):
    card = CardSpec(
        text="THE QUICK\nBROWN FOX",
        lines=["THE QUICK", "BROWN FOX"],
        area_w_mm=40.0,
        area_h_mm=40.0,
        line_gap_mm=2.5,
    )
    fit = solve_card(card, fm, margin_mm=3.5)
    assert fit.lines == ["THE QUICK", "BROWN FOX"]
    assert fit.base_size_mm == pytest.approx(
        (fit.width_mm + 7.0, fit.height_mm + 7.0), abs=0.001
    )
    # 与直接调 fit_box 结果一致
    direct = fit_box(card.lines, card.area_w_mm, card.area_h_mm, card.line_gap_mm, metrics=fm)
    assert fit.font_size_mm == pytest.approx(direct.font_size_mm)
    assert fit.line_gap_mm == pytest.approx(direct.line_gap_mm)
    assert fit.base_size_mm == direct.base_size_mm


def test_gap_alone_eats_area_still_tries_compressing(fm):
    """行距本身就超过可用高时，也要先走「压行距」这一步，再报超限。

    行数一多，``gap × (行数-1)`` 可能比可用高还大。这时任何字号都放不下，
    必须把行距压到下限再看，否则界面上会看到「行距还是 2.5，直接红」——
    用户会以为是可用高给错了，其实是行距没让。
    """
    lines = list("ABCDEFGHIJKL")
    r = fit_box(lines, 40, 20, 2.5, metrics=fm)
    assert r.line_gap_mm == 2.0  # 已经压到下限
    assert r.status == "overflow"
    assert r.overflow_h_mm > 0
