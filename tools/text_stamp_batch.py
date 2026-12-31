"""文字印章（英文名）批量出件 —— 把 text-stamp/stampgen 接进主项目的订单目录。

用法（在仓库根目录，主 venv 或 text-stamp venv 都可以）：

    .\\.venv\\Scripts\\python.exe tools\\text_stamp_batch.py ^
        --names work\\订单\\20261208\\62\\names.txt ^
        --order 62 ^
        --date 20261208 ^
        --gap 2.5

名字清单规则：
* 一行一个名字；行内写 ``|`` 表示在这里强制换行（``MARY|JANE`` → 两行）；
* 放得下就一行，放不下按空格优先自动换行，字号保持 6mm 不缩；
* 默认行距 2.5mm（相邻两行墨迹净空），``--gap`` 可改，最小 2.0。

产出结构与主项目一致：

    work/订单/<日期>/<单号>/
        <名字>/打印模型/<名字>.stl
        <名字>/_记录/<名字>_report.json | <名字>_preview.png | manifest.json
        INDEX.md  timing.json  timing.md  <单号>_STL.zip  preview_all.png
        _交付/            (STL + 预览图，直接发给客户的副本)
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
from datetime import datetime
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT_STAMP = ROOT / "text-stamp"

OPENSCAD_EXE = ROOT / "tools" / "openscad" / "openscad.exe"
TEMPLATE = TEXT_STAMP / "scad" / "stamp_template.scad"
BATCH_FORWARDED = "STAMPGEN_BATCH_FORWARDED"


def _run_with_text_stamp_venv(argv: list[str]) -> int:
    if sys.platform == "win32" and BATCH_FORWARDED not in os.environ:
        for directory in (".venv313", ".venv"):
            python = TEXT_STAMP / directory / "Scripts" / "python.exe"
            if not python.is_file() or python.resolve() == Path(sys.executable).resolve():
                continue
            try:
                probe = subprocess.run(
                    [
                        str(python), "-I", "-B", "-c",
                        "import sys, PIL.Image, fontTools.ttLib; sys.exit(sys.version_info < (3, 10))",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
            except (OSError, subprocess.TimeoutExpired):
                continue
            if probe.returncode:
                continue
            print(f"当前环境缺少文字印章依赖，改用 {python}", file=sys.stderr, flush=True)
            return subprocess.run(
                [str(python), "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), *argv],
                env={**os.environ, BATCH_FORWARDED: "1"},
            ).returncode

    print(
        "文字印章批处理需要 Pillow 和 fontTools。请使用已安装这两项依赖的 Python，"
        "或检查 text-stamp 中的 .venv313 / .venv。",
        file=sys.stderr,
    )
    return 1


def _read_names(path: Path) -> list[str]:
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()]
    return [ln for ln in lines if ln and not ln.startswith("#")]


def _order_dir(date: str, order: str) -> Path:
    return ROOT / "work" / "订单" / date / order


def _render_preview(stl: Path, png: Path) -> None:
    """出成品等轴预览图；成品是镜像件，翻转后才是「压出来正读」的样子。

    必须在中转的纯 ASCII 临时目录里渲染：OpenSCAD 2021.01 读不了带中文的
    import 路径（订单目录里有「订单」「打印模型」），会静默画出一张白图。
    """
    from PIL import Image

    with tempfile.TemporaryDirectory(prefix="stampgen_prev_") as tmp:
        tmpdir = Path(tmp)
        # STL 也要先复制成 ASCII 名：只有「不读中文路径」这一条，scad 名字干净不够
        model = tmpdir / "model.stl"
        shutil.copy2(stl, model)
        scad = tmpdir / "preview.scad"
        scad.write_text(f'import("{model.name}");\n', encoding="utf-8")
        raw = tmpdir / "preview_raw.png"
        subprocess.run(
            [
                str(OPENSCAD_EXE),
                "-o", str(raw),
                "--imgsize=1200,760",
                "--viewall", "--autocenter",
                "--projection=o",
                "--colorscheme=Tomorrow",
                str(scad),
            ],
            check=True,
            capture_output=True,
        )
        flipped = tmpdir / "preview.png"
        Image.open(raw).transpose(Image.FLIP_LEFT_RIGHT).save(flipped)
        shutil.copy2(flipped, png)


def _sheet(images: list[Path], out: Path, cols: int = 2) -> None:
    """把每个名字的预览拼成一张总览图，翻订单时一眼看全。"""
    if not images:
        return
    from PIL import Image

    thumbs = [Image.open(p) for p in images]
    width = max(im.width for im in thumbs)
    height = max(im.height for im in thumbs)
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (width * cols, height * rows), "white")
    for i, im in enumerate(thumbs):
        sheet.paste(im, ((i % cols) * width, (i // cols) * height))
    sheet.save(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="文字印章批量出件（接主项目订单目录）")
    ap.add_argument("--names", required=True, help="名字清单 txt")
    ap.add_argument("--order", required=True, help="单号，如 62")
    ap.add_argument("--date", default=datetime.now().strftime("%Y%m%d"), help="日期目录 YYYYMMDD")
    ap.add_argument("--gap", type=float, default=None, help="行距 mm（默认 2.5，最小 2.0）")
    ap.add_argument("--max-lines", type=int, default=None, help="最多几行，0=不限")
    ap.add_argument("--no-wrap", action="store_true", help="关掉自动换行，只按 | 分行")
    ap.add_argument("--max-width", type=float, default=None, help="底座长度上限 mm")
    ap.add_argument("--size", type=float, default=None, help="字号 mm（默认 6）")
    ap.add_argument("--case", default=None, help="大小写：keep/upper/capitalize/lower（默认沿用配置）")
    ap.add_argument("--base-pad", type=float, default=None, help="底座单边留白 mm（默认 0=贴边）")
    ap.add_argument("--margin", type=float, default=None, help="底座两端留边 mm（默认 3.5）")
    ap.add_argument("--font", default=None, help="字体族（默认沿用项目配置）")
    ap.add_argument("--style", default=None, help="字体样式")
    ap.add_argument("--workers", type=int, default=4, help="并发渲染数")
    args = ap.parse_args(argv)

    sys.path.insert(0, str(TEXT_STAMP / "src"))
    try:
        import_module("PIL.Image")
        from stampgen import batch, validate
        from stampgen.config import load_config
        from stampgen.fonts import FontLibrary
    except ModuleNotFoundError as exc:
        if exc.name not in {"PIL", "fontTools"}:
            raise
        return _run_with_text_stamp_venv(sys.argv[1:] if argv is None else argv)

    names_path = Path(args.names)
    if not names_path.is_absolute():
        names_path = ROOT / names_path
    names = _read_names(names_path)
    if not names:
        print("名字清单为空")
        return 2

    cfg = load_config()
    cfg.openscad_path = str(OPENSCAD_EXE)
    cfg.scad_template = str(TEMPLATE)
    cfg.workers = args.workers
    if args.font:
        cfg.font_family = args.font
    if args.style:
        cfg.font_style = args.style
    if args.max_width:
        cfg.spec.max_width_mm = args.max_width
    if getattr(args, "size", None):
        cfg.spec.font_size_mm = args.size
    if getattr(args, "case", None):
        cfg.spec.case_mode = args.case
    if getattr(args, "base_pad", None) is not None:
        cfg.spec.base_pad_mm = args.base_pad
    if getattr(args, "margin", None) is not None:
        cfg.spec.margin_mm = args.margin
    if args.gap is not None:
        cfg.spec.line_gap_mm = args.gap
    if args.max_lines is not None:
        cfg.spec.max_lines = args.max_lines
    if args.no_wrap:
        cfg.spec.wrap = False

    order_dir = _order_dir(args.date, args.order)
    order_dir.mkdir(parents=True, exist_ok=True)
    deliver_dir = order_dir / "_交付"
    deliver_dir.mkdir(exist_ok=True)

    started = time.time()
    items: list[dict] = []
    previews: list[Path] = []

    for name in names:
        item_dir = order_dir / validate.file_stem(name)
        model_dir = item_dir / "打印模型"
        record_dir = item_dir / "_记录"
        record_dir.mkdir(parents=True, exist_ok=True)

        print(f"\n=== {name} ===")
        report = batch.run_batch(
            cfg,
            [name],
            model_dir,
            library=FontLibrary(),
            log=lambda m: print(m, flush=True),
        )
        if report.failed:
            print(f"[失败] {name}")
            continue

        stl = model_dir / f"{validate.file_stem(name)}.stl"
        result = report.results[0]

        # 预览图：一张成品等轴图，直接进 _记录 和 _交付
        png = record_dir / f"{validate.file_stem(name)}_preview.png"
        if stl.is_file():
            _render_preview(stl, png)
            previews.append(png)
            shutil.copy2(png, deliver_dir / png.name)

        # report.json 对齐主项目口径：外形 / 底座 / 行数 / 分行
        payload = {
            "item": name,
            "kind": "text_stamp",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "font": {"family": cfg.font_family, "style": cfg.font_style},
            "spec": {
                "font_size_mm": result.size_mm,
                "letter_spacing": result.spacing,
                "line_gap_mm": cfg.spec.effective_gap(),
                "base_pad_mm": cfg.spec.base_pad_mm,
                "case_mode": cfg.spec.case_mode,
                "max_width_mm": cfg.spec.max_width_mm,
                "base_height_mm": cfg.spec.base_height_mm,
                "letter_height_mm": cfg.spec.letter_height_mm,
            },
            "art_size_mm": [result.measured_width, result.measured_depth],
            "base_size_mm": [result.base_len, result.base_width],
            "line_count": result.line_count,
            "lines": result.lines,
            "status": result.label,
            "message": result.message,
            "stl": str(stl.relative_to(order_dir)).replace("\\", "/"),
        }
        (record_dir / f"{validate.file_stem(name)}_report.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        manifest = model_dir / "json" / "manifest.json"
        if manifest.is_file():
            shutil.move(str(manifest), str(record_dir / "manifest.json"))
            shutil.rmtree(manifest.parent, ignore_errors=True)
        if stl.is_file():
            shutil.copy2(stl, deliver_dir / stl.name)
        items.append(payload)

    # 总览图 + INDEX + 计时 + 打包
    _sheet(previews, order_dir / "preview_all.png", cols=2)

    elapsed = time.time() - started
    lines_out = [
        f"# 文字印章 · 单号 {args.order}（{args.date}）",
        "",
        f"> 由 `tools/text_stamp_batch.py` 生成，共 {len(items)} 件，"
        f"耗时 {elapsed:.1f}s。行距 {cfg.spec.effective_gap():g}mm，"
        f"字号 {items[0]['spec']['font_size_mm']:.2f}mm。" if items else "> 无产出。",
        "",
        "| 名字 | 行数 | 底座 长×宽 mm | 墨迹 宽×高 mm | 状态 | 文件 |",
        "|---|---|---|---|---|---|",
    ]
    for it in items:
        # 表格里 | 是分隔符，名字里的手动换行记号必须转义，否则整行错列
        label = it["item"].replace("|", "\\|")
        lines_out.append(
            f"| {label} | {it['line_count']} | "
            f"{it['base_size_mm'][0]:.2f}×{it['base_size_mm'][1]:.2f} | "
            f"{(it['art_size_mm'][0] or 0):.2f}×{(it['art_size_mm'][1] or 0):.2f} | "
            f"{it['status']} | `{it['stl']}` |"
        )
    (order_dir / "INDEX.md").write_text("\n".join(lines_out) + "\n", encoding="utf-8")

    timing = {
        "order": args.order,
        "date": args.date,
        "items": len(items),
        "elapsed_sec": round(elapsed, 1),
        "per_item_sec": round(elapsed / len(items), 2) if items else None,
    }
    (order_dir / "timing.json").write_text(
        json.dumps(timing, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (order_dir / "timing.md").write_text(
        f"# 计时\n\n- 件数：{timing['items']}\n- 总耗时：{timing['elapsed_sec']}s\n"
        f"- 单件：{timing['per_item_sec']}s\n",
        encoding="utf-8",
    )

    zip_path = order_dir / f"{args.order}_STL.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for stl in sorted(deliver_dir.glob("*.stl")):
            zf.write(stl, stl.name)

    print(f"\n共 {len(items)} 件，耗时 {elapsed:.1f}s")
    print(f"订单目录：{order_dir}")
    print(f"交付目录：{deliver_dir}")
    return 0 if items else 1


if __name__ == "__main__":
    raise SystemExit(main())
