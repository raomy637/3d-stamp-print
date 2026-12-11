"""预览图模块测试：单卡预览尺寸、拼图网格、落盘 PNG。

口径：底座外形 = 可用区 + 2×留白；mm→px 按 px_per_mm；line_y 基线直接落位。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from stampgen.core.preview import card_image, contact_sheet, save_card_preview


@pytest.fixture(scope="session")
def face():
    from stampgen.fonts import FontLibrary

    lib = FontLibrary()
    if not lib.scan():
        pytest.skip("内置字体库为空，跳过字体相关测试")
    return lib.find("Arial", "Regular") or lib.scan()[0]


# ---------------- 单卡预览尺寸 ----------------


def test_card_size_follows_px_per_mm(face):
    small = card_image(face, ["AMBER"], [0.0], 6.0, 47.0, 47.0, px_per_mm=3.0)
    big = card_image(face, ["AMBER"], [0.0], 6.0, 47.0, 47.0, px_per_mm=8.0)
    assert small.size == (141, 141)
    assert big.size == (376, 376)


def test_card_size_follows_base_dimensions(face):
    image = card_image(face, ["AMBER"], [0.0], 6.0, 47.0, 32.0, px_per_mm=3.0)
    assert image.size == (141, 96)


def test_blank_line_does_not_crash(face):
    image = card_image(
        face, ["The Hanson", "", "family"], [1.5, 0.0, -1.5], 6.0, 47.0, 47.0
    )
    assert image.size == (141, 141)


def test_single_and_three_lines_render(face):
    one = card_image(face, ["MARY"], [0.0], 6.0, 47.0, 47.0)
    three = card_image(
        face, ["MARY", "JANE", "SMITH"], [5.6, -2.8, -11.5], 6.0, 47.0, 47.0
    )
    assert one.size == three.size == (141, 141)


# ---------------- 批次总览拼图 ----------------


def _cards(face, n: int) -> list[tuple[str, Image.Image]]:
    return [
        (f"card {i}", card_image(face, ["A"], [0.0], 6.0, 47.0, 47.0))
        for i in range(n)
    ]


def test_contact_sheet_grid_dimensions(face):
    images = _cards(face, 5)
    sheet = contact_sheet(images, cols=3, gap_px=12)
    cell_w, cell_h = 141, 141
    label_h = 28
    # 3 列：宽 = 3×cell + 4×gap；2 行：高 = 2×(cell+label) + 3×gap
    assert sheet.size == (
        3 * cell_w + 4 * 12,
        2 * (cell_h + label_h) + 3 * 12,
    )


def test_contact_sheet_single_row(face):
    images = _cards(face, 2)
    sheet = contact_sheet(images, cols=3, gap_px=10)
    # 宽度按 cols 网格预留（3 列），高度只有一行
    assert sheet.size[0] == 3 * 141 + 4 * 10
    assert sheet.size[1] == (141 + 28) + 2 * 10


def test_contact_sheet_empty_is_tiny_image():
    sheet = contact_sheet([])
    assert sheet.size == (1, 1)


# ---------------- 落盘 ----------------


def test_save_card_preview_writes_png(face, tmp_path: Path):
    out = tmp_path / "nested" / "preview.png"
    returned = save_card_preview(
        out, face, ["MARY", "JANE"], [1.5, -1.5], 6.0, 47.0, 47.0, px_per_mm=3.0
    )
    assert returned == out
    assert out.is_file()
    with Image.open(out) as im:
        assert im.format == "PNG"
        assert im.size == (141, 141)
