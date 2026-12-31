from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "text_stamp_batch.py"
TEXT_STAMP = ROOT / "text-stamp"


def test_batch_help_without_third_party_packages(tmp_path):
    result = subprocess.run(
        [sys.executable, "-S", "-B", "-X", "utf8", str(SCRIPT), "--help"],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        timeout=10,
    )

    assert result.returncode == 0, result.stderr
    assert "--names" in result.stdout


def _require_local_venv():
    if sys.platform != "win32":
        pytest.skip("Windows 启动环境")
    for directory in (".venv313", ".venv"):
        python = TEXT_STAMP / directory / "Scripts" / "python.exe"
        if python.is_file() and subprocess.run(
            [str(python), "-I", "-B", "-c", "import PIL.Image, fontTools.ttLib, tkinter"],
            capture_output=True,
            timeout=10,
        ).returncode == 0:
            return
    pytest.skip("需要已有的文字印章虚拟环境")


def test_batch_uses_local_venv_when_dependencies_missing(tmp_path):
    _require_local_venv()
    names = tmp_path / "empty.txt"
    names.write_text("", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-S", "-B", "-X", "utf8", str(SCRIPT),
         "--names", str(names), "--order", "TEST-EMPTY"],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        timeout=15,
    )

    assert result.returncode == 2, result.stderr
    assert "名字清单为空" in result.stdout
    assert "Scripts\\python.exe" in result.stderr


def test_gui_launcher_help_uses_local_venv(tmp_path):
    _require_local_venv()
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", str(TEXT_STAMP / "run.bat"), "--help"],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "usage: stampgen gui" in result.stdout
