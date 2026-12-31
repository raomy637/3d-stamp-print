# -*- coding: utf-8 -*-
"""一批订单一条命令跑完：建目录 → 并发建模 → 并发花瓣 → 收件改名 → 剖面反测 → 验收 → INDEX/打包。

相比逐件手跑，省掉三件事：
  1. 串行等待（管线 8 并发、花瓣 4 并发）
  2. STL 复制（建模直接写最终目录，收件只做移动+改名）
  3. 人工逐张看图（按阈值脚本判定，只看 preview_all 汇总）

用法：
    python tools/run_batch.py --plan work/_inbox/<批次>/plan.json --apply
    python tools/run_batch.py --plan work/_inbox/<批次>/plan.json --workers 8 --petal-workers 4

产物：
    <订单根>/INDEX.md                 批次总表（含每步耗时）
    <订单根>/preview_all.png          13 张预览汇总
    <订单根>/timing.json / timing.md  分步耗时明细
    <款式>/打印模型/<item>_base.stl   带前缀，直接进切片器
    <款式>/原始图/*_petals_*.png      6 张花瓣图
    <款式>/_记录/report.json 等       记录、SVG、pipeline.log、剖面反测
    <订单根>/_交付/<item>_base.stl    已验收模型的独立副本+ <订单号>_STL.zip
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / ".venv" / "Scripts" / "python.exe"
WS = ROOT / ".qoder" / "skills" / "3d-mold-maker" / "scripts" / "workspace.py"
PIPELINE = ROOT / "src" / "stamp_pipeline.py"
PETAL = ROOT / "src" / "tools" / "petal_crop.py"
PROFILE = ROOT / "src" / "tools" / "cutter_profile.py"

sys.path.insert(0, str(WS.parent))
import workspace  # noqa: E402  （复用 manifest 写入）

MODEL_KINDS = ("base", "cutter", "plate")
PETAL_PNG = ("_petals_line.png", "_petals_line_white.png", "_petals_noline.png",
             "_petals_noline_white.png", "_petals_preview.png", "_petals_fit.png")
PETAL_SQUARE = {"_petals_line.png", "_petals_line_white.png",
                "_petals_noline.png", "_petals_noline_white.png"}

ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def human(sec: float) -> str:
    return f"{sec:.1f}s" if sec < 60 else f"{sec / 60:.1f}min"


class BatchFailure(RuntimeError):
    def __init__(self, exit_code: int, message: str):
        super().__init__(message)
        self.exit_code = exit_code


class Clock:
    """一步一段，全部落 timing.json。"""

    def __init__(self):
        self.t0 = time.perf_counter()
        self.steps: list[dict] = []

    def time(self, name: str, fn, *a, **kw):
        t = time.perf_counter()
        out = fn(*a, **kw)
        self.steps.append({"step": name, "seconds": round(time.perf_counter() - t, 2)})
        return out

    def mark(self, name: str, seconds: float, **extra):
        self.steps.append({"step": name, "seconds": round(seconds, 2), **extra})

    @property
    def total(self) -> float:
        return time.perf_counter() - self.t0


# --------------------------------------------------------------------------- #
# 1. 建模
# --------------------------------------------------------------------------- #
def pipeline_argv(item: dict, base: Path, args) -> list[str]:
    mode = item["mode"]
    relief = float(item["relief_mm"])
    base_th = 3.0 if mode == "raise" else max(3.0, relief + 1.5)   # 凹模留槽深余量
    argv = [str(PY), str(PIPELINE),
            "--input", str(Path(item["image_target"])),
            "--out", str(base / "_记录"),
            "--job", item["item"],
            "--print-dir", str(base / "_记录" / "print"),
            "--size", f"{item['size_mm']:g}",
            "--base-thickness", f"{base_th:g}",
            "--relief", f"{relief:g}",
            "--relief-mode", mode,
            "--engine", "scad",
            "--simplify", "0.001",
            "--frame-regularize", args.frame_regularize,
            "--frame-petals", str(args.petals),
            "--cutter-clearance", "0.8",
            "--no-index"]
    if args.vectorize == "potrace":
        argv += ["--vectorize", "potrace", "--scale", f"{args.scale:g}",
                 "--potrace-alpha", "1.0", "--potrace-opt-tol", "0.2",
                 "--potrace-chord", "0.002", "--potrace-turd", "0.4"]
    else:
        argv += ["--vectorize", "contour", "--scale", f"{args.scale:g}"]
    if item.get("mirror") is False:
        argv.append("--no-mirror")
    if args.frame_mode != "silhouette":
        argv += ["--frame-mode", args.frame_mode]      # ignore=丢花瓣框出圆底
    if args.margin is not None:
        argv += ["--margin", f"{args.margin:g}"]        # 圆底件给图案留白
    if args.round_rim is not None:
        argv += ["--round-rim", f"{args.round_rim:g}"]  # 圆底件等距留白
    if args.svg:
        argv.append("--svg")
    if args.no_preview:
        argv.append("--no-preview")
    return argv


def run_pipeline(item: dict, base: Path, args) -> dict:
    log_path = base / "_记录" / "pipeline.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    t = time.perf_counter()
    p = subprocess.run(pipeline_argv(item, base, args), cwd=ROOT, env=ENV,
                       capture_output=True, text=True, errors="replace")
    sec = time.perf_counter() - t
    output = (p.stdout or "") + (p.stderr or "")
    log_path.write_text(output, encoding="utf-8")
    return {"item": item["item"], "seconds": round(sec, 2), "ok": p.returncode == 0,
            "log": str(log_path), "tail": output[-800:] if p.returncode else ""}


# --------------------------------------------------------------------------- #
# 2. 花瓣 PNG
# --------------------------------------------------------------------------- #
def run_petals(item: dict, base: Path, args) -> dict:
    t = time.perf_counter()
    p = subprocess.run([str(PY), str(PETAL),
                        "--input", str(Path(item["image_target"])),
                        "--petals", str(args.petals), "--stem", item["item"]],
                       cwd=ROOT, env=ENV, capture_output=True, text=True, errors="replace")
    return {"item": item["item"], "seconds": round(time.perf_counter() - t, 2),
            "ok": p.returncode == 0, "tail": ((p.stdout or "") + (p.stderr or ""))[-400:]}


# --------------------------------------------------------------------------- #
# 3. 收件：STL 移动+改名，记录写 manifest
# --------------------------------------------------------------------------- #
def collect_item(item: dict, base: Path, args) -> dict:
    t = time.perf_counter()
    src_dir = base / "_记录" / "print" / "jobs" / item["item"]
    models, records = [], []
    for kind in MODEL_KINDS:
        src = src_dir / f"{kind}.stl"
        if not src.is_file() or src.stat().st_size == 0:
            raise ValueError(f"缺少有效模型：{src}")
        dst = base / "打印模型" / f"{item['item']}_{kind}.stl"
        if dst.exists():
            raise RuntimeError(f"target already exists: {dst}")
        shutil.move(str(src), str(dst))
        models.append(dst.relative_to(base).as_posix())

    # 记录本来就在 _记录/，只登记不复制
    for f in sorted((base / "_记录").rglob("*")):
        if f.is_file() and f.name not in {f"{k}.stl" for k in MODEL_KINDS}:
            if f.name.startswith("."):
                continue
            if any(part in {"print", "__pycache__"} for part in f.relative_to(base / "_记录").parts):
                continue
            records.append(f.relative_to(base).as_posix())
    workspace.update_manifest(base, item["item"], models, records,
                             base / "_记录" / "print" / "jobs" / item["item"], base / "_记录")

    # 报告里的路径改成交付后的真实位置
    rep_path = base / "_记录" / "report.json"
    if rep_path.is_file():
        rep = json.loads(rep_path.read_text(encoding="utf-8"))
        for kind in ("cutter", "plate"):
            if kind in rep and isinstance(rep[kind], dict):
                rep[kind]["file"] = str(base / "打印模型" / f"{item['item']}_{kind}.stl")
        rep["models_prefix"] = f"{item['item']}_base.stl"
        rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")

    # 中间大图：出完即删
    for junk in (base / "_记录").glob(".*_scaled.png"):
        if not args.keep_scaled:
            junk.unlink()
    for empty in (base / "_记录" / "print" / "jobs" / item["item"],):
        if empty.is_dir() and not any(empty.iterdir()):
            empty.rmdir()

    return {"item": item["item"], "seconds": round(time.perf_counter() - t, 2),
            "ok": True, "models": models}


# --------------------------------------------------------------------------- #
# 4. 剖面反测
# --------------------------------------------------------------------------- #
def run_profile(item: dict, base: Path, args) -> dict:
    t = time.perf_counter()
    d = base / "_记录"
    p = subprocess.run([str(PY), str(PROFILE),
                        "--input", str(base / "打印模型" / f"{item['item']}_cutter.stl"),
                        "--label", item["item"],
                        "--out", str(d / "cutter_profile_check.png"),
                        "--json", str(d / "cutter_profile_check.json"),
                        "--csv", str(d / "cutter_profile_check.csv")],
                       cwd=ROOT, env=ENV, capture_output=True, text=True, errors="replace")
    return {"item": item["item"], "seconds": round(time.perf_counter() - t, 2),
            "ok": p.returncode == 0, "tail": ((p.stdout or "") + (p.stderr or ""))[-400:]}


# --------------------------------------------------------------------------- #
# 5. 验收（只按阈值判，不靠看图）
# --------------------------------------------------------------------------- #
def audit_item(item: dict, base: Path, petals: int = 17) -> dict:
    name, size = item["item"], float(item["size_mm"])
    fails: list[str] = []
    rep = json.loads((base / "_记录" / "report.json").read_text(encoding="utf-8"))
    man = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    rec = next((x for x in man["items"] if x["item"] == name), None)

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    check(rec is not None, "manifest 缺该款式")
    if rec:
        check(len(rec.get("models", [])) == 3, "manifest models 不等于 3")
        check(all(Path(p).name.startswith(name) for p in rec.get("models", [])), "模型文件没带前缀")
        check(abs(rec["relief_mm"] - float(item["relief_mm"])) < 1e-9, "manifest relief 不符")
        check(rec["mode"] == item["mode"], "manifest mode 不符")
        check(bool(rec["mirror"]) == bool(item.get("mirror")), "manifest 镜像不符")

    meshes = {}
    for kind in MODEL_KINDS:
        p = base / "打印模型" / f"{name}_{kind}.stl"
        check(p.is_file(), f"缺 {kind}.stl")
        if p.is_file():
            meshes[kind] = trimesh.load(str(p), force="mesh")
            if meshes[kind].is_empty:
                raise ValueError(f"{kind}.stl 无有效网格")
    if len(meshes) == 3:
        check(all(bool(m.is_watertight) for m in meshes.values()), "STL 水密失败")
        check(len(meshes["plate"].split(only_watertight=False)) == 2, "合盘不是 2 个壳")
        vb, vc, vp = (meshes[k].volume / 1000.0 for k in MODEL_KINDS)
        check(abs(vp - (vb + vc)) < 0.05 * vp, "合盘体积 != 底模 + 边框")

    check(rep.get("vectorize", {}).get("engine") == "potrace", "矢量化引擎不是 potrace")
    fr = rep.get("frame", {})
    # 圆底件（--frame-mode ignore/keep）本来就不该有花瓣规整，report 会写 reason=frame_mode*
    ROUND_REASONS = {"frame_mode", "frame_mode_ignore"}
    fr_ok = (fr.get("applied") and fr.get("petals_used") == petals) or fr.get("reason") in ROUND_REASONS
    check(fr_ok, f"花瓣规整不是 {petals} 瓣")
    check(fr.get("reason") != "no_frame", "frame.reason == no_frame")
    check(rep.get("mirrored") is True, "report mirrored 非 True")

    png_ok, alphas = True, []
    if petals:
        for suf in PETAL_PNG:
            p = base / "原始图" / f"{name}{suf}"
            if not p.is_file():
                png_ok = False
                continue
            im = Image.open(p)
            if suf in PETAL_SQUARE and im.size != (2000, 2000):
                png_ok = False
            if suf in ("_petals_line.png", "_petals_noline.png"):
                alphas.append(float((np.asarray(im.convert("RGBA"))[:, :, 3] == 0).mean()))
        check(png_ok, "花瓣 PNG 缺件或尺寸不符")
        check(all(0.20 <= a <= 0.30 for a in alphas), f"透明占比异常 {alphas}")

        petal_rep = json.loads((base / "原始图" / "petal_crop_report.json").read_text(encoding="utf-8"))
        entry = petal_rep[0] if isinstance(petal_rep, list) else petal_rep
        clearance = entry.get("art_clearance_px")
        check(clearance is not None and clearance >= 10, f"art_clearance_px 不足 {clearance}")
    else:
        # 圆版不出花瓣稿：目录里不该混进 petals 图，否则客户拿错
        stray = list((base / "原始图").glob("*_petals_*.png"))
        check(not stray, f"圆版不该有花瓣稿，却存在 {len(stray)} 张")

    # 圆底件：实测浮雕最大半径，核对"图案外接圆 -> 圆边"的留白是否真按要求
    if rep.get("round_rim_mm"):
        rim = float(rep["round_rim_mm"])
        if "base" in meshes:
            v = meshes["base"].vertices
            zz = v[:, 2]
            top = v[zz > zz.max() - 0.4]         # 浮雕顶面顶点
            r_art = float(np.hypot(top[:, 0], top[:, 1]).max()) if len(top) else 0.0
            gap = size / 2.0 - r_art
            check(abs(gap - rim) < 0.35, f"圆底留白实测 {gap:.2f}mm 与设定 {rim:g}mm 不符")
            round_gap = round(gap, 2)
        else:
            round_gap = None
    else:
        round_gap = None

    prof_p = base / "_记录" / "cutter_profile_check.json"
    if not prof_p.is_file():
        prof_p = base / "_记录" / f"{name}_cutter_profile_check.json"
    thick, inner, outer, step = [], None, None, None
    if prof_p.is_file():
        pj = json.loads(prof_p.read_text(encoding="utf-8"))
        pe = pj[0] if isinstance(pj, list) else pj
        thick = [s["thickness_mm"] for s in pe.get("steps", [])]
        inner, outer = pe.get("inner_bbox_mm"), pe.get("max_outer_mm")
        steps = pe.get("steps", [])
        step = steps[-1]["z0"] if steps else None
        check(len(thick) == 3 and thick[0] > thick[1] > thick[2], f"剖面三段非单调 {thick}")
        check(inner and abs(max(inner) - size) < 0.3, f"内腔 {inner} 与成品 {size} 不符")
        check(outer and abs(outer - (size + 11.2)) < 0.25, f"最大外径 {outer} 应为 {size + 11.2}")
        check(step is not None and abs(step - 12.0) < 0.2, f"台阶不在 z=12（{step}）")
        prof_mode = "实测"
    else:
        # 抽检件之外：校验参数化报值（同一段代码生成，壁厚/台阶不会各自漂）
        cut = rep.get("cutter", {})
        check(abs(cut.get("wall_mm", 0) - 1.6) < 1e-6, "边框主体壁不是 1.6")
        check(abs(cut.get("edge_mm", 0) - 0.8) < 1e-6, "刃厚不是 0.8")
        check(abs(cut.get("height_mm", 0) - 15.0) < 1e-6, "边框总高不是 15")
        check(cut.get("inner_size_mm") and abs(max(cut["inner_size_mm"]) - size) < 0.3,
              f"内腔 {cut.get('inner_size_mm')} 与成品 {size} 不符")
        prof_mode = "报值"

    bbox = (meshes["base"].bounds[1] - meshes["base"].bounds[0]).tolist() if "base" in meshes else [0, 0, 0]
    return {"item": name, "size": size, "fails": fails, "profile": prof_mode,
            "tri": int(rep.get("triangles", 0)), "vol": meshes["base"].volume / 1000.0 if "base" in meshes else 0,
            "cutter_vol": meshes["cutter"].volume / 1000.0 if "cutter" in meshes else 0,
            "plate_tri": len(meshes["plate"].faces) if "plate" in meshes else 0,
            "stroke": rep.get("stroke_stats_mm", {}), "bbox": bbox,
            "inner": inner, "thick": thick, "round_gap": round_gap}


# --------------------------------------------------------------------------- #
# 4.5 记录图改名：<item>_ 前缀，避免脱离目录后同名
# --------------------------------------------------------------------------- #
RECORD_IMAGES = ("preview.png", "frame_check.png",
                 "cutter_profile_check.png", "cutter_profile_check.json", "cutter_profile_check.csv")


def prefix_records(items: list[dict], base_root: Path) -> dict:
    n = 0
    for it in items:
        # 单款式订单没有款式层，记录就在 target_base 下；多款式也在 target_base 下
        item_dir = Path(it["target_base"])
        rec = item_dir / "_记录"
        if not rec.is_dir():
            continue
        for name in RECORD_IMAGES:
            src = rec / name
            if not src.is_file():
                continue
            dst = rec / f"{it['item']}_{name}"
            if dst.exists():
                dst.unlink()
            src.rename(dst)
            n += 1
        # manifest 是在改名之前收集的，改名后按实际文件刷新一次
        man = item_dir / "manifest.json"
        if man.is_file():
            data = json.loads(man.read_text(encoding="utf-8"))
            records = [
                f.relative_to(item_dir).as_posix()
                for f in sorted(rec.rglob("*"))
                if f.is_file() and not f.name.startswith(".")
                and not any(part in {"print", "__pycache__"} for part in f.relative_to(rec).parts)
            ]
            for entry in data.get("items", []):
                if entry.get("item") == it["item"]:
                    entry["records"] = records
            man.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"files": n}


# --------------------------------------------------------------------------- #
# 5. 临时目录中准备独立副本，全部写完后才替换上次交付
# --------------------------------------------------------------------------- #
def build_delivery(items: list[dict], stage: Path, zip_base: str | None) -> dict:
    out = stage / "_交付"
    out.mkdir()
    files = []
    for item in items:
        for kind in MODEL_KINDS:
            name = f"{item['item']}_{kind}.stl"
            src = Path(item["target_base"]) / "打印模型" / name
            if not src.is_file() or not src.stat().st_size:
                raise ValueError(f"缺少有效模型：{src}")
            dst = out / name
            shutil.copy2(src, dst)
            files.append(dst)
    if zip_base is not None:
        if not zip_base or Path(zip_base).name != zip_base:
            raise ValueError("ZIP 名称必须是单个文件名")
        with zipfile.ZipFile(stage / f"{zip_base}_STL.zip", "w", zipfile.ZIP_DEFLATED,
                             compresslevel=6) as zf:
            for f in files:
                zf.write(f, f.name)
    return {"files": len(files), "hardlinks": 0}


def publish(stage: Path, base_root: Path) -> None:
    staged = list(stage.iterdir())
    # 备份放在暂存树以外，回滚遇到文件锁等异常时也能保留原件。
    backup = Path(tempfile.mkdtemp(prefix=".batch-backup-", dir=base_root))
    saved, installed = [], []
    try:
        for src in staged:
            dst = base_root / src.name
            if dst.exists():
                dst.rename(backup / src.name)
                saved.append(dst)
            src.rename(dst)
            installed.append(dst)
    except BaseException:
        for dst in reversed(installed):
            dst.rename(stage / dst.name)
        for dst in reversed(saved):
            (backup / dst.name).rename(dst)
        backup.rmdir()
        raise
    shutil.rmtree(backup, ignore_errors=True)


def check_fresh_inputs(items: list[dict]) -> None:
    names, bases = set(), set()
    for item in items:
        name = item["item"]
        base = Path(item["target_base"])
        if not name or Path(name).name != name or name.casefold() in names or base.resolve() in bases:
            raise ValueError(f"款式名或目标目录冲突：{name}")
        names.add(name.casefold())
        bases.add(base.resolve())
        # workspace apply 创建空的记录和模型目录。有历史结果时沿用其新版本规则。
        for directory in (base / "_记录", base / "打印模型"):
            if directory.exists() and any(p.is_file() or p.is_symlink() for p in directory.rglob("*")):
                raise ValueError(f"存在上轮结果，请为本批次创建新版本目录：{directory}")
        originals = base / "原始图"
        if (originals / "petal_crop_report.json").exists() or any(originals.glob("*_petals_*.png")):
            raise ValueError(f"存在上轮花瓣结果，请为本批次创建新版本目录：{originals}")


def build_index(items: list[dict], rows: list[dict], base_root: Path, plan: dict, clock: Clock,
                audit: list[dict], delivery: dict) -> None:
    order = plan.get("items", [{}])[0].get("order") or "-"
    fails = [f for a in audit for f in a["fails"]]
    L = [f"# {plan.get('date', '')} / {order} —— 定制饼干模（{len(items)} 套）", "",
         f"- 订单号：**{order}**　批次：`{plan.get('batch')}`　路线：印章线（stamp）",
         f"- 生成时间：{now()}　并发：建模 {clock.workers_pipe} 路 / 花瓣 {clock.workers_petal} 路",
         f"- 命名：`<item>_base.stl` / `_cutter.stl` / `_plate.stl`（平铺件在 `_交付\\`）", "",
         "## 逐件清单", "",
         "| 款式 | 成品 mm | 底模外形 mm | 面数 | 底模体积 | 边框体积 | 合盘面数 | 线宽 min/中位/max | 剖面 | 圆边留白 mm |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    by = {a["item"]: a for a in audit}
    for it in items:
        a = by.get(it["item"], {})
        b = a.get("bbox") or [0, 0, 0]
        s = a.get("stroke") or {}
        gap = a.get("round_gap")
        L.append("| `{n}` | {sz:g} | {bx:.1f}×{by:.1f}×{bz:.1f} | {tri} | {vol:.2f} | {cv:.2f} | {pt} | "
                 "{s0:.2f}/{s1:.2f}/{s2:.2f} | {pm} | {gap} |".format(
                     n=it["item"], sz=it["size_mm"], bx=b[0], by=b[1], bz=b[2], tri=a.get("tri", 0),
                     vol=a.get("vol", 0), cv=a.get("cutter_vol", 0), pt=a.get("plate_tri", 0),
                     s0=s.get("min", 0), s1=s.get("median", 0), s2=s.get("max", 0),
                     pm=a.get("profile", "—"),
                     gap=(f"{gap:.2f}" if gap is not None else "—")))

    L += ["", "## 分步耗时", "", "| 步骤 | 耗时 |", "|---|---|"]
    for s in clock.steps:
        if "items" in s:
            L.append(f"| {s['step']} | {human(s['seconds'])}（{len(s['items'])} 件，最慢 {max(s['items'].values()):.1f}s）|")
        else:
            L.append(f"| {s['step']} | {human(s['seconds'])} |")
    L += [f"| **合计** | **{human(clock.total)}** |", ""]

    L += ["## 核验结果", ""]
    round_gaps = [(it["item"], by.get(it["item"], {}).get("round_gap")) for it in items]
    round_gaps = [(n, g) for n, g in round_gaps if g is not None]
    if fails:
        L += ["- ❌ 未通过："] + [f"  - {m}" for m in fails]
    else:
        parts = "水密、合盘两壳、potrace、镜像、图案余量"
        if any(by.get(it["item"], {}).get("round_gap") is not None for it in items):
            parts += "、圆底留白（实测）"
        else:
            parts += "、17 等径瓣、花瓣 PNG 六件"
        L.append(f"- {len(items)}/{len(items)} 全部通过：{parts}；剖面按「每档尺寸抽检 1 件实测 + 其余件验报值」判定。")
        if round_gaps:
            L.append("- 圆底留白实测：" + "、".join(
                f"`{n}` {g:.2f}mm" for n, g in round_gaps) + "（浮雕最高点外接圆到 φ 圆边）")
    L += ["", "## 切片口径（0.4 喷嘴）", "",
          "- 100% 填充 + 8 墙 + 顶壳 ≥6 + 熨烫关 + Arachne；边框件翼缘贴床、刃口朝上，翻过来切。",
          "- `plate.stl` 导入保持底模套在边框内腔的原位，别拖动重排。", "",
          "## 未验证项", "", "- 未实物打印、未压泥：脱模、收缩、切面团手感未验证。", ""]
    (base_root / "INDEX.md").write_text("\n".join(L), encoding="utf-8")

    # preview_all
    cell, cols = 520, 4
    n = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell, n * (cell // 3 + 26)), "#111111")
    dr = ImageDraw.Draw(sheet)
    for i, it in enumerate(items):
        rec_dir = Path(it["target_base"]) / "_记录"
        p = rec_dir / f"{it['item']}_preview.png"
        if not p.is_file():
            p = rec_dir / "preview.png"
        if not p.is_file():
            continue
        im = Image.open(p).convert("RGB")
        im.thumbnail((cell - 8, cell // 3 - 8), Image.LANCZOS)
        cy, cx = divmod(i, cols)      # divmod 返回 (行, 列)，这里要的是 (列, 行)
        sheet.paste(im, (cx * cell + 4, cy * (cell // 3 + 26) + 4))
        dr.text((cx * cell + 4, cy * (cell // 3 + 26) + cell // 3 - 12),
                f"{it['item']}  {it['size_mm']:g}mm", fill="white")
    sheet.save(base_root / "preview_all.png")


# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser(description="订单批次一条命令跑完（并发建模 + 花瓣 + 验收 + 打包）")
    ap.add_argument("--plan", required=True, help="workspace.py plan 生成的 plan.json")
    ap.add_argument("--apply", action="store_true", help="先建目录并复制原图")
    ap.add_argument("--workers", type=int, default=8, help="建模并发（默认 8）")
    ap.add_argument("--petal-workers", type=int, default=4, help="花瓣并发（默认 4，内存占用较高）")
    ap.add_argument("--scale", type=float, default=3.0, help="矢量化前放大倍数（默认 3；1254px 原生稿 A/B 后取 3，极致保真用 4）")
    ap.add_argument("--vectorize", choices=["potrace", "contour"], default="potrace")
    ap.add_argument("--petals", type=int, default=17)
    ap.add_argument("--frame-regularize", choices=["off", "auto", "force"], default="force")
    ap.add_argument("--frame-mode", choices=["silhouette", "keep", "ignore"], default="silhouette",
                    help="silhouette=花瓣/异形框转底面（默认）；ignore=丢框出圆底")
    ap.add_argument("--margin", type=float, default=None,
                    help="底面轮廓相对图案的外扩 mm（透传 --margin；圆底件用来给图案留白）")
    ap.add_argument("--round-rim", type=float, default=None, metavar="MM",
                    help="圆底件图案外接圆到圆边的等距留白 mm（透传 --round-rim；建议 8）")
    ap.add_argument("--no-petals", action="store_true",
                    help="不出 17 瓣花瓣稿（圆版等非花瓣件用），验收同步跳过花瓣项")
    ap.add_argument("--svg", dest="svg", action="store_true", default=True, help="落 lines.svg/art_potrace.svg（默认开）")
    ap.add_argument("--no-svg", dest="svg", action="store_false")
    ap.add_argument("--no-preview", action="store_true")
    ap.add_argument("--keep-scaled", action="store_true", help="保留中间放大图（默认出完即删）")
    ap.add_argument("--skip-profile", action="store_true", help="跳过切模剖面反测")
    ap.add_argument("--profile-all", action="store_true", help="每件都实测剖面（默认每档尺寸抽检 1 件）")
    ap.add_argument("--no-zip", action="store_true")
    ap.add_argument("--zip-name")
    args = ap.parse_args()

    plan_path = Path(args.plan).resolve()
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    items = plan["items"]
    # 批次根：多款式落在款式目录的父级（= 订单号目录）；单款式就是订单号目录本身。
    # 不能用 parent-of-target_base 一刀切——单款式那样会掉到日期目录，同一天第二单会互相覆盖。
    bases_all = {str(Path(it["target_base"]).parent) for it in items}
    base_root = (Path(next(iter(bases_all))) if len(items) > 1 and len(bases_all) == 1
                 else Path(items[0]["target_base"]))
    clock = Clock()
    clock.workers_pipe, clock.workers_petal = args.workers, args.petal_workers

    if args.apply:
        base = clock.time("建目录+复制原图", lambda: subprocess.run(
            [str(PY), str(WS), "apply", "--plan", str(plan_path)],
            cwd=ROOT, env=ENV, capture_output=True, text=True, errors="replace"))
        if base.returncode != 0:
            print(base.stdout, base.stderr)
            return 1

    # 同一批次同一时间只允许一个生产者，防止另一轮结果混入本次验收。
    lock = base_root / ".batch-running"
    try:
        with lock.open("x", encoding="utf-8") as handle:
            handle.write(f"pid={os.getpid()} {now()}")
    except FileExistsError:
        print(f"批次已锁定：{lock}")
        return 1
    try:
        check_fresh_inputs(items)
        with tempfile.TemporaryDirectory(prefix=".batch-stage-", dir=base_root) as tmp:
            return run_batch(items, base_root, plan, args, clock, Path(tmp))
    except (Exception, SystemExit) as exc:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix="batch-failure-",
                                         suffix=".txt", dir=base_root, delete=False) as diagnostic:
            diagnostic.write(f"{now()} {type(exc).__name__}: {exc}\n")
        print(f"批次失败：{exc}\n诊断：{diagnostic.name}")
        return exc.exit_code if isinstance(exc, BatchFailure) else 4
    finally:
        lock.unlink()


def run_batch(items, base_root, plan, args, clock, stage) -> int:
    bases = {it["item"]: Path(it["target_base"]) for it in items}
    print(f"[1/5] 建模 {len(items)} 套（{args.workers} 并发）+ 花瓣"
          f"{'（跳过）' if args.no_petals else f'（{args.petal_workers} 并发）'}…")
    t = time.perf_counter()
    res, pres = {}, {}
    # 花瓣只依赖原始图，不依赖建模结果，两段并行跑
    with ThreadPoolExecutor(args.petal_workers) as gex, ThreadPoolExecutor(args.workers) as pex:
        gfuts = ({} if args.no_petals else
                 {gex.submit(run_petals, it, bases[it["item"]], args): it["item"] for it in items})
        pfuts = {pex.submit(run_pipeline, it, bases[it["item"]], args): it["item"] for it in items}
        for f in as_completed(pfuts):
            r = f.result()
            res[r["item"]] = r
            print(f"    建模 {r['item']:<24} {r['seconds']:6.1f}s {'OK' if r['ok'] else 'FAIL'}")
        for f in as_completed(gfuts):
            r = f.result()
            pres[r["item"]] = r
            if not r["ok"]:
                print(f"    花瓣 {r['item']} FAIL {r['tail']}")
    clock.mark("建模 + 花瓣（并行）", time.perf_counter() - t,
               items={k: v["seconds"] for k, v in res.items()},
               petal_items={k: v["seconds"] for k, v in pres.items()})
    bad = [r for r in res.values() if not r["ok"]]
    if bad:
        raise BatchFailure(2, "\n".join(f"{r['item']} 建模失败：{r['tail']} 日志 {r['log']}" for r in bad))
    failed_petals = [r for r in pres.values() if not r["ok"]]
    if failed_petals:
        raise BatchFailure(3, "\n".join(f"{r['item']} 花瓣失败：{r['tail']}" for r in failed_petals))

    print("[2/5] 收件（移动+改名+写 manifest）…")
    t = time.perf_counter()
    cres = [collect_item(it, bases[it["item"]], args) for it in items]
    clock.mark("收件改名", time.perf_counter() - t, items={c["item"]: c["seconds"] for c in cres})

    if not args.skip_profile:
        # 同一套参数化代码出的边框：每档尺寸抽检 1 件实测剖面，其余件验报值
        if args.profile_all:
            targets = items
        else:
            seen, targets = set(), []
            for it in items:
                if it["size_mm"] not in seen:
                    seen.add(it["size_mm"])
                    targets.append(it)
        print(f"[3/5] 切模剖面反测（{len(targets)} 件抽检，{min(args.petal_workers, len(targets))} 并发）…")
        t = time.perf_counter()
        prres = {}
        with ThreadPoolExecutor(min(args.petal_workers, len(targets))) as ex:
            futs = {ex.submit(run_profile, it, bases[it["item"]], args): it["item"] for it in targets}
            for f in as_completed(futs):
                r = f.result()
                prres[r["item"]] = r
                if not r["ok"]:
                    print(f"    {r['item']} FAIL {r['tail']}")
        for name, result in prres.items():
            if not result["ok"]:
                raise ValueError(f"{name} 剖面反测失败：{result['tail']}")
            if not (bases[name] / "_记录" / "cutter_profile_check.json").is_file():
                raise ValueError(f"{name} 本次抽检缺少剖面反测结果")
        clock.mark("剖面反测", time.perf_counter() - t,
                   items={k: v["seconds"] for k, v in prres.items()})

    print("[4/5] 验收（阈值判定）…")
    t = time.perf_counter()
    audit = [audit_item(it, bases[it["item"]], 0 if args.no_petals else args.petals) for it in items]
    clock.mark("验收", time.perf_counter() - t)
    fails = [f"{a['item']}：{reason}" for a in audit for reason in a["fails"]]
    if fails:
        raise ValueError("\n".join(fails))

    print("[5/5] 打包 + INDEX…")
    t = time.perf_counter()
    clock.time("记录改名", lambda: prefix_records(items, base_root))
    orders = {str(it["order"]) for it in items if it.get("order")}
    zip_base = args.zip_name or (orders.pop() if len(orders) == 1 else base_root.name)
    delivery = build_delivery(items, stage, None if args.no_zip else zip_base)
    clock.mark("打包", time.perf_counter() - t, **delivery)
    t = time.perf_counter()
    build_index(items, audit, stage, plan, clock, audit, delivery)
    clock.mark("INDEX/预览汇总", time.perf_counter() - t)

    timing = {"batch": plan.get("batch"), "date": plan.get("date"), "generated_at": now(),
              "workers": {"pipeline": args.workers, "petal": args.petal_workers},
              "scale": args.scale, "total_seconds": round(clock.total, 2),
              "steps": clock.steps,
              "per_item_total": {it["item"]: round(
                  sum(s.get("items", {}).get(it["item"], 0) for s in clock.steps), 2) for it in items}}
    (stage / "timing.json").write_text(json.dumps(timing, ensure_ascii=False, indent=2), encoding="utf-8")
    md = ["| 步骤 | 耗时 |", "|---|---|"] + [
        (f"| {s['step']} | {human(s['seconds'])} |" if "items" not in s
         else f"| {s['step']} | {human(s['seconds'])}（{len(s['items'])} 件，最慢 {max(s['items'].values()):.1f}s）|")
        for s in clock.steps] + [f"| **合计** | **{human(clock.total)}** |"]
    (stage / "timing.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    publish(stage, base_root)
    print(f"\n总耗时 {human(clock.total)}　全部验收通过")
    print(f"INDEX: {base_root / 'INDEX.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

