"""Copy private assets outside Git, or recheck a snapshot against its sources."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from collections import Counter


ROOTS = ("work", "inputs", "out", "print", "tmp", "scad", "text-stamp/data",
         "text-stamp/letter_blocks", "text-stamp/tmp", "text-stamp/_smoke",
         "text-stamp/.cache", "text-stamp/assets", "text-stamp/_history",
         "text-stamp/scad", "text-stamp/legacy")


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def fail(error):
    raise error


def safe(base, rel):
    path = base / rel
    if not path.resolve().is_relative_to(base) or path.is_symlink() or path.is_junction():
        raise ValueError("Linked or external asset path")
    return path


def assets(root, stats):
    for rel in [*ROOTS, *(p.name for p in root.glob("tmp_*") if p.is_dir())]:
        start = safe(root, rel)
        if not start.exists():
            continue
        for folder, dirs, names in os.walk(start, onerror=fail):
            here = Path(folder)
            if (here.name.lower().startswith(("_edge", "_chrome", "_es_", "_e_"))
                    or {"Local State", "Login Data", "Cookies", "History"} & set(names)):
                stats["excluded_profiles"] += 1
                dirs.clear()
                continue
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for d in dirs:
                safe(root, here / d)
            for name in sorted(names):
                yield safe(root, here / name).relative_to(root)


def snapshot(root, target):
    root, target = root.resolve(), target.resolve()
    if target.is_relative_to(root):
        raise ValueError("Choose a new destination outside the repository")
    target.mkdir(exist_ok=False, parents=True)
    rows, stats = {}, Counter()
    for rel in assets(root, stats):
        src, dst = root / rel, target / "files" / rel
        dst.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy2(src, dst)
        rows[rel.as_posix()] = digest(src)
        stats["bytes"] += src.stat().st_size
        stats["files"] += 1
        if rel.suffix.lower() == ".stl":
            stats["stl"] += 1
    if not rows:
        raise ValueError("Empty inventory")
    manifest = {"sha256": rows, "stats": stats}
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return verify(root, target)


def verify(root, target):
    """Check all listed originals and copies. Newly added designs are allowed."""
    root, target = root.resolve(), target.resolve()
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    rows = manifest["sha256"]
    if not rows or len(rows) != manifest["stats"]["files"]:
        raise ValueError("Invalid inventory")
    samples = set()
    with tempfile.TemporaryDirectory(dir=target) as temp:
        for i, (name, expected) in enumerate(rows.items()):
            rel = Path(name)
            if rel.anchor or ".." in rel.parts:
                raise ValueError("Invalid entry")
            src = safe(root, rel)
            dst = safe(target, Path("files") / rel)
            if src.samefile(dst) or digest(src) != expected or digest(dst) != expected:
                raise ValueError(f"Mismatch at manifest entry {i}")
            group = (rel.parts[0], rel.suffix.lower())
            if group not in samples and group[1] in (".stl", ".json", ".csv", ".zip", ".png"):
                restored = Path(temp) / str(i)
                shutil.copyfile(dst, restored)
                if digest(restored) != expected:
                    raise ValueError(f"Restore failed at manifest entry {i}")
                samples.add(group)
    return {**manifest["stats"], "restored_samples": len(samples)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["snapshot", "verify"])
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    action = snapshot if args.operation == "snapshot" else verify
    print(action(Path(__file__).resolve().parents[1], args.destination))
