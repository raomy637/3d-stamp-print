"""多行印章的 CLI 入口（`stampgen multi`）。"""

from __future__ import annotations

from pathlib import Path

from stampgen import cli, paths
from stampgen.core import batch as core_batch
from stampgen.core.batch import CardResult, MultiReport


def _use_tmp_config(tmp_path, monkeypatch) -> Path:
    cfg_file = tmp_path / "stampgen_config.json"
    monkeypatch.setattr(paths, "config_path", lambda: cfg_file)
    monkeypatch.setattr(paths, "legacy_config_path", lambda: tmp_path / "legacy.json")
    return cfg_file


def _fake_report(output_dir: Path) -> MultiReport:
    rep = MultiReport(output_dir=output_dir, font_label="Arial Regular", total=2)
    rep.generated = 1
    rep.skipped = 1
    rep.results = [
        CardResult(
            index=1,
            name="amber",
            status="ok",
            label="正常",
            font_size_mm=6.0,
            line_gap_mm=2.5,
            line_count=2,
            base_len_mm=47.0,
            base_width_mm=47.0,
            predicted_width_mm=22.9,
            predicted_height_mm=14.7,
            measured_width_mm=22.945,
            measured_height_mm=14.653,
            lines=["amber", "2026"],
        ),
        CardResult(
            index=2,
            name="SUPERCALIFRAGILISTIC",
            status="skipped",
            label="跳过",
            message="超出可用区 17.4mm",
        ),
    ]
    return rep


def test_multi_parses_cards_and_passes_outdir(tmp_path, monkeypatch, capsys):
    _use_tmp_config(tmp_path, monkeypatch)
    cards = tmp_path / "cards.txt"
    cards.write_text("amber\n2026\n\nthe fork family\n2026\n", encoding="utf-8")
    out = tmp_path / "out"

    seen = {}

    def fake_run_multi(cfg, cards_in, output_dir, **kwargs):
        seen["n"] = len(cards_in)
        seen["dir"] = Path(output_dir)
        seen["area"] = (cfg.multi.area_w_mm, cfg.multi.area_h_mm)
        return _fake_report(Path(output_dir))

    monkeypatch.setattr(core_batch, "run_multi", fake_run_multi)

    code = cli.main(
        ["multi", "--cards", str(cards), "--outdir", str(out), "--area-w", "50", "--area-h", "40"]
    )
    assert code == 0
    assert seen["n"] == 2
    assert seen["dir"] == out
    assert seen["area"] == (50.0, 40.0)
    text = capsys.readouterr().out
    assert "amber" in text and "22.95" in text
    assert "共 2 件" in text


def test_multi_file_in_place_blank_line_makes_blank_row(tmp_path, monkeypatch):
    _use_tmp_config(tmp_path, monkeypatch)
    cards = tmp_path / "cards.txt"
    cards.write_text("The Hanson\n||\nfamily\n", encoding="utf-8")
    out = tmp_path / "out"

    captured = {}

    def fake_run_multi(cfg, cards_in, output_dir, **kwargs):
        captured["lines"] = cards_in[0].lines
        return _fake_report(Path(output_dir))

    monkeypatch.setattr(core_batch, "run_multi", fake_run_multi)

    assert cli.main(["multi", "--cards", str(cards), "--outdir", str(out)]) == 0
    assert captured["lines"] == ["The Hanson", "", "family"]


def test_multi_missing_file(tmp_path, monkeypatch, capsys):
    _use_tmp_config(tmp_path, monkeypatch)
    code = cli.main(["multi", "--cards", str(tmp_path / "nope.txt")])
    assert code == 2
    assert "找不到文案文件" in capsys.readouterr().out


def test_multi_empty_file(tmp_path, monkeypatch, capsys):
    _use_tmp_config(tmp_path, monkeypatch)
    cards = tmp_path / "cards.txt"
    cards.write_text("\n\n   \n", encoding="utf-8")
    code = cli.main(["multi", "--cards", str(cards)])
    assert code == 2
    assert "没有有效内容" in capsys.readouterr().out
