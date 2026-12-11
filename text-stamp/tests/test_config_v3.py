"""配置 v3：v2 平铺/嵌套 → 四区迁移、未知字段保留、往返幂等。"""

from __future__ import annotations

import json

from stampgen.config import AppConfig, StampSpec, load_config, save_config


def test_v2_flat_config_migrates_to_four_sections(tmp_path):
    p = tmp_path / "stampgen_config.json"
    p.write_text(
        json.dumps(
            {
                "base_width_mm": 7.0,
                "base_height_mm": 12.0,
                "max_width_mm": 50.0,
                "letter_height_mm": 5.5,
                "margin_mm": 3.0,
                "font_family": "Arial",
                "workers": 2,
                "names_txt": "a.txt",
                "unknown_future_key": 1,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cfg = load_config(p)
    assert cfg.single.base_width_mm == 7.0
    assert cfg.geometry.base_height_mm == 12.0
    assert cfg.runtime.workers == 2
    assert cfg.single.names_txt == "a.txt"
    assert cfg.multi.area_w_mm == 40.0  # 新增区取默认
    assert cfg.extra["unknown_future_key"] == 1  # 未知字段保留
    assert p.with_suffix(".json.bak").is_file()  # 迁移前留了备份


def test_v2_nested_config_migrates_and_keeps_every_field(tmp_path):
    """v2.2.8 的真实形态：根级 app 字段 + spec 子对象。"""
    p = tmp_path / "stampgen_config.json"
    p.write_text(
        json.dumps(
            {
                "openscad_path": "D:/OpenSCAD/openscad.exe",
                "font_family": "Daziji_V5",
                "font_style": "Regular",
                "names_txt": "data/names/n.txt",
                "output_root_dir": "D:/out",
                "workers": 4,
                "open_output_after_run": False,
                "verify_tolerance_mm": 0.25,
                "spec": {
                    "base_width_mm": 6.2,
                    "base_height_mm": 11.0,
                    "max_width_mm": 70.0,
                    "letter_height_mm": 5.0,
                    "margin_mm": 4.0,
                    "font_size_mm": 6.5,
                    "letter_spacing": 1.05,
                    "case_mode": "upper",
                    "weight_offset_mm": 0.15,
                    "even_spacing": True,
                    "wrap": False,
                    "max_lines": 2,
                    "line_gap_mm": 3.0,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cfg = load_config(p)
    assert cfg.font_family == "Daziji_V5"
    assert cfg.runtime.openscad_path == "D:/OpenSCAD/openscad.exe"
    assert cfg.runtime.workers == 4
    assert cfg.runtime.open_output_after_run is False
    assert cfg.runtime.verify_tolerance_mm == 0.25
    assert cfg.single.output_root_dir == "D:/out"
    assert cfg.single.base_width_mm == 6.2
    assert cfg.geometry.base_height_mm == 11.0
    assert cfg.geometry.margin_mm == 4.0
    assert cfg.geometry.weight_offset_mm == 0.15
    assert cfg.geometry.case_mode == "upper"
    assert cfg.single.font_size_mm == 6.5
    assert cfg.single.max_width_mm == 70.0
    # 老 spec 里跟多行有关的字段归到 multi 区
    assert cfg.multi.wrap is False
    assert cfg.multi.max_lines == 2
    assert cfg.multi.line_gap_mm == 3.0


def test_flat_property_proxy_keeps_old_api():
    cfg = AppConfig()
    cfg.base_width_mm = 8.0
    assert cfg.single.base_width_mm == 8.0
    assert cfg.base_width_mm == 8.0
    cfg.workers = 3
    assert cfg.runtime.workers == 3


def test_spec_view_reads_and_writes_through():
    cfg = AppConfig()
    cfg.spec.max_width_mm = 55.0
    assert cfg.single.max_width_mm == 55.0
    cfg.geometry.margin_mm = 2.0
    assert cfg.spec.margin_mm == 2.0
    assert cfg.spec.max_text_width() == 51.0


def test_writing_a_field_into_the_wrong_section_is_loud():
    """``single`` 里没有 margin_mm —— 必须当场报错，不能造出读不到的幽灵值。"""
    import pytest

    cfg = AppConfig()
    with pytest.raises(AttributeError):
        cfg.single.margin_mm = 2.0
    assert cfg.geometry.margin_mm == 3.5


def test_spec_assignment_replaces_whole_spec():
    cfg = AppConfig()
    cfg.spec = StampSpec(max_width_mm=48.0, font_size_mm=5.5, base_height_mm=9.0)
    assert cfg.single.max_width_mm == 48.0
    assert cfg.single.font_size_mm == 5.5
    assert cfg.geometry.base_height_mm == 9.0


def test_roundtrip_is_idempotent(tmp_path):
    cfg = AppConfig()
    cfg.multi.area_w_mm = 55
    p = tmp_path / "c.json"
    cfg.save(p)
    again = load_config(p)
    assert again.multi.area_w_mm == 55
    assert again.to_dict() == cfg.to_dict()


def test_save_writes_v3_and_only_v3(tmp_path):
    p = tmp_path / "c.json"
    AppConfig().save(p)
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["version"] == 3
    for section in ("geometry", "runtime", "single", "multi", "ui"):
        assert isinstance(data[section], dict)
    assert "spec" not in data


def test_extra_keys_survive_roundtrip(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"base_width_mm": 7.0, "hand_note": "给王姐的"}), encoding="utf-8")
    cfg = load_config(p)
    assert cfg.extra["hand_note"] == "给王姐的"
    cfg.save(p)
    again = load_config(p)
    assert again.extra["hand_note"] == "给王姐的"


def test_app_config_accepts_legacy_kwargs():
    cfg = AppConfig(font_family="Daziji_V5", names_txt="a.txt", workers=2)
    assert cfg.geometry.font_family == "Daziji_V5"
    assert cfg.single.names_txt == "a.txt"
    assert cfg.runtime.workers == 2
    assert AppConfig().runtime.open_output_after_run is True


def test_geometry_for_bridges_to_core_geometry():
    cfg = AppConfig()
    cfg.single.letter_height_mm = 6.0
    g = cfg.geometry_for(40.0, 30.0)
    assert g.base_size_mm() == (47.0, 37.0)
    assert g.total_height_mm() == 16.0


def test_ui_section_remembers_tab():
    cfg = AppConfig()
    assert cfg.ui.active_tab == "single"
    cfg.ui.active_tab = "multi"
    assert cfg.to_dict()["ui"]["active_tab"] == "multi"
