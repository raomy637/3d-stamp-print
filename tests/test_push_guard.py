import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "check_pushable.py"


def git(root, *args):
    return subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=root,
                          capture_output=True, text=True, check=True)


def init_repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "config", "user.name", "test")
    return root


def run_guard(root):
    return subprocess.run([sys.executable, str(SCRIPT), "--root", str(root)],
                          capture_output=True, text=True)


def test_clean_repo_passes(tmp_path):
    root = init_repo(tmp_path)
    (root / "src").mkdir()
    (root / "src" / "ok.py").write_text("print('ok')\n", encoding="utf-8")
    (root / "README.md").write_text("# demo\n", encoding="utf-8")
    git(root, "add", "src/ok.py", "README.md")
    result = run_guard(root)
    assert result.returncode == 0, result.stdout
    assert "OK" in result.stdout


def test_private_paths_blocked(tmp_path):
    root = init_repo(tmp_path)
    files = {
        "work/订单/example.txt": "a",
        "inputs/example.png": "a",
        "out/job/report.json": "{}",
        "print/job/a.stl": "x",
        "sandbox/_edge3/Default/Cookies": "x",
        "text-stamp/data/names.txt": "a",
        "notes/secret.pem": "x",
    }
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    git(root, "add", "-f", *files)
    result = run_guard(root)
    assert result.returncode == 1
    for rel in files:
        assert rel in result.stdout


def test_secret_content_blocked(tmp_path):
    root = init_repo(tmp_path)
    (root / "src").mkdir()
    token = "ghp_" + "a" * 36
    (root / "src" / "settings.py").write_text(f'TOKEN = "{token}"\n', encoding="utf-8")
    git(root, "add", "src/settings.py")
    result = run_guard(root)
    assert result.returncode == 1
    assert "src/settings.py" in result.stdout
    assert "GitHub" in result.stdout
