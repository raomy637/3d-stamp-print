import subprocess
from pathlib import Path

import pytest

from tools.protect_assets import snapshot, verify


def test_private_paths_ignored():
    paths = ["inputs/order.png", "out/orders/plan.json", "print/jobs/order/a.stl",
             "work/订单/sample.stl", "text-stamp/data/orders.csv",
             "sandbox/_edge7/Default/History", "sandbox/_es_1/Local State",
             "sandbox/_交付/order.stl", "sandbox/Default/Network/Cookies"]
    check = subprocess.run(["git", "-c", "core.quotepath=false", "check-ignore",
                            "--no-index", "-z", "--stdin"], cwd=Path(__file__).resolve().parents[1],
                           input=("\0".join(paths) + "\0").encode(), capture_output=True)
    assert check.returncode == 0 and check.stdout.decode().split("\0")[:-1] == paths


def test_snapshot_is_private_independent_and_checked(tmp_path):
    root = tmp_path / "repo"
    target = tmp_path / "copy"
    src = root / "work/订单/sample.stl"
    src.parent.mkdir(parents=True)
    src.write_bytes(b"mesh")
    for name in ["out/_edge7/Default/History", "work/unknown/Local State",
                 "work/unknown/Default/Network/Cookies"]:
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"omit")
    with pytest.raises(ValueError):
        snapshot(root, root / "copy")
    snapshot(root, target)
    with pytest.raises(FileExistsError):
        snapshot(root, target)
    assert verify(root, target)["files"] == 1
    copy = target / "files/work/订单/sample.stl"
    assert not src.samefile(copy)
    assert [x for x in (target / "files").rglob("*") if x.is_file()] == [copy]
    src.write_bytes(b"edit")
    with pytest.raises(ValueError):
        verify(root, target)
    assert copy.read_bytes() == b"mesh"
    src.write_bytes(b"mesh")
    copy.write_bytes(b"oops")
    with pytest.raises(ValueError):
        verify(root, target)
