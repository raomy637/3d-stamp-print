"""预览图模块测试：单卡预览尺寸与落字。

口径：底座外形 = 字面 + 2×留白（方案 A），画布按底座开；mm→px 按 px_per_mm；
line_y 基线直接落位。可用区只是上限，只有比底座小时才画虚线内框。
"""

from __future__ import annotations

import pytest
from PIL import Image

from stampgen.core.preview import card_image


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


def test_small_base_still_renders(face):
    """贴合字面的小底座也要能画：29.95×21.65 → 90×65 px。"""
    image = card_image(face, ["amber"], [0.0], 6.0, 29.95, 21.65, px_per_mm=3.0)
    assert image.size == (90, 65)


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


def test_area_box_only_drawn_when_smaller_than_base(face):
    """可用区比底座大（方案 A 的常态）时不该画内框，像素应与不传时一致。"""
    plain = card_image(face, ["AMBER"], [0.0], 6.0, 30.0, 22.0, px_per_mm=3.0)
    capped = card_image(
        face,
        ["AMBER"],
        [0.0],
        6.0,
        30.0,
        22.0,
        px_per_mm=3.0,
        area_w_mm=40.0,
        area_h_mm=40.0,
    )
    assert plain.tobytes() == capped.tobytes()


def test_area_box_drawn_when_it_fits_inside(face):
    inside = card_image(
        face,
        ["AMBER"],
        [0.0],
        6.0,
        47.0,
        47.0,
        px_per_mm=3.0,
        area_w_mm=30.0,
        area_h_mm=30.0,
    )
    plain = card_image(face, ["AMBER"], [0.0], 6.0, 47.0, 47.0, px_per_mm=3.0)
    assert inside.tobytes() != plain.tobytes()


def test_render_is_rgb(face):
    image = card_image(face, ["AMBER"], [0.0], 6.0, 30.0, 22.0)
    assert image.mode == "RGB"
    assert isinstance(image, Image.Image)
