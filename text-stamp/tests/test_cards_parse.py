"""粘贴框分件规则测试（设计 §4.1）。

覆盖：空行分件、整行 ``||`` 为件内空行、行内 ``||`` 与老 ``|`` 强制换行、
连续空行只算一个分隔、首尾空行忽略、纯空白件丢弃、50 件 / 12 行上限。
"""

from __future__ import annotations

from stampgen.core.block import (
    MAX_CARDS_PER_BATCH,
    MAX_LINES_PER_CARD,
    parse_cards,
)


# ---------------- 分件与换行 ----------------


def test_blank_line_splits_cards():
    cards = parse_cards("amber\n2026\n\nthe fork family\n2026\n")
    assert [c.text for c in cards] == ["amber\n2026", "the fork family\n2026"]
    assert [c.lines for c in cards] == [
        ["amber", "2026"],
        ["the fork family", "2026"],
    ]


def test_double_pipe_is_blank_line_inside_card():
    cards = parse_cards("The Hanson\n||\nfamily")
    assert len(cards) == 1
    assert cards[0].lines == ["The Hanson", "", "family"]
    assert cards[0].text == "The Hanson\n\nfamily"


def test_trailing_and_multiple_blank_lines_collapse():
    assert len(parse_cards("\n\nA\n\n\n\nB\n\n")) == 2


def test_inline_single_pipe_forces_break():
    cards = parse_cards("only | inline")
    assert cards[0].lines == ["only", "inline"]


def test_inline_double_pipe_forces_break():
    cards = parse_cards("second||line")
    assert cards[0].lines == ["second", "line"]


def test_pure_blank_card_is_dropped():
    assert parse_cards("   \n\n||\n\n") == []
    assert parse_cards("\n\n   \n\t\n") == []


def test_leading_trailing_blanks_ignored():
    cards = parse_cards("\n\nHELLO\n")
    assert [c.lines for c in cards] == [["HELLO"]]


def test_empty_raw_yields_no_cards():
    assert parse_cards("") == []
    assert parse_cards(None) == []


def test_area_params_carried_to_card():
    cards = parse_cards("A\nB", area_w_mm=30, area_h_mm=25, line_gap_mm=3.0)
    card = cards[0]
    assert (card.area_w_mm, card.area_h_mm, card.line_gap_mm) == (30.0, 25.0, 3.0)


# ---------------- 上限 ----------------


def test_card_limit_flags_extra_without_swallowing():
    """超出 50 件的件不被硬吞：保留在结果里并带超限提示，批量层据此跳过。"""
    raw = "\n\n".join(f"C{i}" for i in range(MAX_CARDS_PER_BATCH + 1))
    cards = parse_cards(raw)
    assert len(cards) == MAX_CARDS_PER_BATCH + 1
    assert all(not card.notes for card in cards[:MAX_CARDS_PER_BATCH])
    assert any(str(MAX_CARDS_PER_BATCH) in n for n in cards[-1].notes)


def test_line_limit_truncates_with_note():
    raw = "\n".join(f"L{i}" for i in range(MAX_LINES_PER_CARD + 3))
    cards = parse_cards(raw)
    assert len(cards) == 1
    assert len(cards[0].lines) == MAX_LINES_PER_CARD
    assert any(str(MAX_LINES_PER_CARD) in n for n in cards[0].notes)
