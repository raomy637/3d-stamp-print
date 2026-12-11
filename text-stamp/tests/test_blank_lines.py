"""件内空行（多行文案里 `||` 产生的空行）：要留出一整行空白，且不能喂给 OpenSCAD。"""

from __future__ import annotations

import pytest

from stampgen.config import AppConfig
from stampgen.core import batch as core_batch
from stampgen.core import block
from stampgen.fonts import FontLibrary


@pytest.fixture(scope="module")
def fm():
    lib = FontLibrary()
    face = lib.find("Arial", "Regular")
    assert face is not None
    return lib.metrics(face)


@pytest.fixture(scope="module")
def face():
    lib = FontLibrary()
    f = lib.find("Arial", "Regular")
    assert f is not None
    return f


def test_blank_line_keeps_a_row(fm):
    solid = block.fit_box(["The Hanson", "family"], 40, 40, 2.5, metrics=fm)
    with_blank = block.fit_box(["The Hanson", "", "family"], 40, 40, 2.5, metrics=fm)
    assert with_blank.lines == ["The Hanson", "", "family"]
    assert len(with_blank.lines) == 3
    # 空行按一个大写字母占位：整块比不留空时高一整个字高 + 行距
    assert with_blank.height_mm > solid.height_mm + 4.0
    assert with_blank.status in {"ok", "size_shrunk", "gap_compressed"}


def test_blank_row_baseline_sits_between_the_two_rows(fm):
    fit = block.fit_box(["AAA", "", "BBB"], 40, 40, 2.5, metrics=fm)
    y_top, y_blank, y_bottom = fit.line_y
    assert y_top > y_blank > y_bottom


def test_leading_and_trailing_blanks_are_dropped(fm):
    fit = block.fit_box(["", "AAA", "", ""], 40, 40, 2.5, metrics=fm)
    assert fit.lines == ["AAA"]


def test_consecutive_blanks_collapse_to_one(fm):
    fit = block.fit_box(["AAA", "", "", "BBB"], 40, 40, 2.5, metrics=fm)
    assert fit.lines == ["AAA", "", "BBB"]


def test_blank_line_counts_toward_height_overflow(fm):
    # 6mm 字号下两行约 13.9mm：可用高 16mm 装得下两行，塞进一个空行就超
    two = block.fit_box(["AAA", "BBB"], 40, 16, 2.5, size_cap=6.0, size_floor=6.0, metrics=fm)
    three = block.fit_box(
        ["AAA", "", "BBB"], 40, 16, 2.5, size_cap=6.0, size_floor=6.0, metrics=fm
    )
    assert two.status != "overflow"
    assert three.status == "overflow"
    assert three.overflow_h_mm > 0.0


def test_render_params_never_contain_empty_lines(fm, face):
    cfg = AppConfig()
    card = block.parse_cards("The Hanson\n||\nfamily", 40, 40, 2.5)[0]
    assert card.lines == ["The Hanson", "", "family"]
    fit = block.solve_card(card, fm)
    params = core_batch._params_for(cfg, face, fit, (4.0, 0.3), card.lines[0])
    assert params.lines == ["The Hanson", "family"]
    assert len(params.line_y) == 2
    # 位置来自求解结果：留下的是第 1、3 行，不是简单取前两行
    assert params.line_y == [fit.line_y[0], fit.line_y[2]]
