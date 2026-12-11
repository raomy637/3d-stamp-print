"""印章几何口径：可用区上限外形与总高（成品底座 = 字面 + 2×留白，见 block.BoxFit）。"""

from __future__ import annotations

import pytest

from stampgen.core.geometry import AREA_MAX_MM, AREA_MIN_MM, Geometry


def test_base_outer_size_adds_margin_both_sides():
    """可用区外形只是上限：40×40 可用区 + 留白 = 47×47 的上限框。"""
    g = Geometry(area_w_mm=40, area_h_mm=40, margin_mm=3.5)
    assert g.base_size_mm() == (47.0, 47.0)


def test_base_outer_size_for_rectangle_area():
    g = Geometry(area_w_mm=60, area_h_mm=25, margin_mm=3.5)
    assert g.base_size_mm() == (67.0, 32.0)


def test_total_height_follows_single_line_rule():
    g = Geometry(base_height_mm=10, relief_mm=6)
    assert g.total_height_mm() == 16.0


def test_defaults_match_single_line_rule():
    """默认值就是单行口径：留白 3.5、底座厚 10、字面 6。"""
    g = Geometry()
    assert g.margin_mm == 3.5
    assert g.base_height_mm == 10.0
    assert g.relief_mm == 6.0
    assert g.total_height_mm() == 16.0


def test_area_range_constants():
    assert AREA_MIN_MM == 10.0
    assert AREA_MAX_MM == 100.0


def test_geometry_is_frozen():
    g = Geometry()
    with pytest.raises(Exception):
        g.margin_mm = 5.0  # type: ignore[misc]
