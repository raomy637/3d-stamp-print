"""多行批次：卡片 → 可用区求解 → 渲染 → 逐件落盘 + INDEX。

与单行批次（:mod:`stampgen.batch`）共用同一套 OpenSCAD/模板/字体/实测复核，
差别只在「约束来自可用区、底座外形固定」：

* 单行：底座长度随名字宽度伸缩，底座宽度按墨迹高逐名加宽
* 多行：底座外形 = 可用区 + 2 × 留白，**不随文案变化**；
  文案放不进可用区就缩字号、压行距，最后才报超限

产物结构（设计文档 §8）::

    <输出目录>/<时间戳>/
        INDEX.md                 总表（人看）
        preview_all.png          总览图（人看）
        json/manifest.json       机器可读
        001_amber/
            amber.stl
            preview.png
            report.json
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Sequence

from .. import openscad, paths
from ..config import AppConfig
from ..fonts import FontFace, FontLibrary
from .block import CardSpec, solve_card
from .naming import file_stem
from .render import RenderParams
from .single import resolve_curve

LogFn = Callable[[str], None]
ProgressFn = Callable[[int, int, str, str], None]

AREA_TOLERANCE_MM = 0.3
"""实测墨迹超出可用区多少以内算「没超」（与单行的 GEOMETRY_TOLERANCE_MM 同源）。"""

CARD_STATUS_LABELS = {
    "ok": "正常",
    "size_shrunk": "已缩字号",
    "gap_compressed": "已压行距",
    "overflow": "超限",
    "empty": "空",
    "skipped": "跳过",
    "failed": "失败",
}


def _noop(*_args, **_kwargs) -> None:
    return None


@dataclass
class CardResult:
    """一件印章的生成结果。"""

    index: int
    name: str
    """件名（首行文案，也是落盘主名）。"""

    status: str
    """ok / skipped / failed"""

    label: str = ""
    message: str = ""
    font_size_mm: float = 0.0
    line_gap_mm: float = 0.0
    line_count: int = 0
    base_len_mm: float = 0.0
    base_width_mm: float = 0.0
    predicted_width_mm: float = 0.0
    predicted_height_mm: float = 0.0
    measured_width_mm: float | None = None
    measured_height_mm: float | None = None
    folder: str = ""
    file_name: str = ""
    lines: list[str] = field(default_factory=list)


@dataclass
class MultiReport:
    output_dir: Path
    font_label: str
    total: int = 0
    generated: int = 0
    skipped: int = 0
    failed: int = 0
    elapsed: float = 0.0
    results: list[CardResult] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"共 {self.total} 件，成功 {self.generated}，跳过 {self.skipped}，"
            f"失败 {self.failed}，耗时 {self.elapsed:.1f}s\n输出目录：{self.output_dir}"
        )


def default_output_root(cfg: AppConfig) -> Path:
    """多行输出根目录；没配置时落到 ``<app_root>/data/output_stl_multiline``。"""
    raw = cfg.multi.output_root_dir
    if raw:
        return Path(raw)
    return paths.app_root() / "data" / "output_stl_multiline"


def multi_batch_dir(cfg: AppConfig, when: datetime | None = None) -> Path:
    """在输出根目录下算出一个带时间戳的批次目录（不创建）。"""
    from ..batch import batch_dir

    return batch_dir(default_output_root(cfg), when)


def _unique_folder(stem: str, used: dict[str, int]) -> str:
    """同批内重名（落盘主名相同）时加 -2 / -3，避免互相覆盖。"""
    key = stem.casefold()
    count = used.get(key, 0) + 1
    used[key] = count
    return stem if count == 1 else f"{stem}-{count}"


def _card_name(card: CardSpec) -> str:
    """件名：首行有字的文案。"""
    for line in card.lines:
        if line.strip():
            return line.strip()
    return (card.text or "").strip() or "stamp"


def _params_for(
    cfg: AppConfig,
    face: FontFace,
    fit,
    curve: tuple[float, float],
    name: str,
) -> RenderParams:
    """把可用区求解结果翻成模板参数：底座外形固定 = 可用区 + 2 × 留白。"""
    base_len, base_width = fit.base_size_mm
    # 件内空行（解析层的 ||）只用于排版留白，不能当 text("") 喂给 OpenSCAD；
    # line_y 是逐行算好的，成对过滤后位置仍然正确
    pairs = [(ln, y) for ln, y in zip(fit.lines, fit.line_y) if ln.strip()]
    lines = [ln for ln, _ in pairs] or [""]
    line_y = [y for _, y in pairs] or [0.0]
    return RenderParams(
        name=name,
        base_len=round(base_len, 3),
        base_width=round(base_width, 3),
        base_height=round(cfg.geometry.base_height_mm, 3),
        letter_size=round(fit.font_size_mm, 4),
        # 多行不做字距压缩（那会破坏字形节奏），超宽一律靠缩字号
        letter_spacing=1.0,
        letter_height=round(cfg.single.letter_height_mm, 3),
        font_family=face.family,
        font_style=face.style,
        weight_offset=round(cfg.geometry.weight_offset_mm, 4),
        outline_fix=0.0,
        # 多行时 line_y 已含整体居中，不能再叠 text_offset_y（否则平移两次）
        text_offset_y=0.0,
        letter_x=[],
        curve_fa=round(curve[0], 3),
        curve_fs=round(curve[1], 3),
        lines=lines,
        line_y=line_y,
        line_letter_x=[],
    )


def run_multi(
    cfg: AppConfig,
    cards: Sequence[CardSpec],
    output_dir: Path,
    library: FontLibrary | None = None,
    progress: ProgressFn | None = None,
    log: LogFn | None = None,
    cancel: threading.Event | None = None,
) -> MultiReport:
    """把一批卡片渲染成 STL，并写 INDEX / manifest / 预览图。"""
    from ..batch import resolve_workers

    progress = progress or _noop
    log = log or _noop
    library = library or FontLibrary()
    output_dir = Path(output_dir)

    face = library.find(cfg.font_family, cfg.font_style)
    if face is None:
        raise RuntimeError(f"内置字体库为空，请把 .ttf 放到 {library.directory}")
    fm = library.metrics(face)
    curve = resolve_curve(face, cfg.spec)
    env = library.env()
    exe = cfg.resolved_openscad()
    tpl = cfg.resolved_template()
    margin = cfg.geometry.margin_mm
    base_h = cfg.geometry.base_height_mm
    size_cap = cfg.multi.size_cap_mm
    size_floor = cfg.multi.size_floor_mm

    report = MultiReport(
        output_dir=output_dir, font_label=face.label, total=len(cards)
    )
    started = time.time()
    output_dir.mkdir(parents=True, exist_ok=True)

    log(f"字体：{face.label}（{face.path.name}）")
    log(
        f"可用区 {cfg.multi.area_w_mm:g} × {cfg.multi.area_h_mm:g}mm，"
        f"底座外形 = 可用区 + 2 × {margin:g}mm 留白；"
        f"字号 {size_floor:g}–{size_cap:g}mm，行距 {cfg.multi.min_line_gap_mm:g}–"
        f"{cfg.multi.line_gap_mm:g}mm"
    )
    log(f"曲面精度：$fa={curve[0]:g} $fs={curve[1]:g}")

    try:
        took = openscad.warmup(exe, face, env)
        log(f"预热字体缓存完成，耗时 {took:.1f}s")
    except openscad.OpenSCADError as exc:
        log(f"预热失败（不致命）：{exc}")

    lock = threading.Lock()
    done_count = 0

    def say(message: str) -> None:
        with lock:
            log(message)

    def tick(name: str, status: str) -> None:
        nonlocal done_count
        with lock:
            done_count += 1
            done = done_count
        progress(done, len(cards), name, status)

    used_stems: dict[str, int] = {}

    def process(index: int, card: CardSpec) -> CardResult:
        name = _card_name(card)
        folder_name = _unique_folder(file_stem(name), used_stems)
        if cancel is not None and cancel.is_set():
            result = CardResult(index, name, "skipped", label="跳过", message="已取消")
            tick(name, "跳过")
            return result

        # 每件可以单独给字号上限；没给就沿用批次默认
        card_cap = card.size_cap_mm or size_cap
        fit = solve_card(
            card, fm, margin_mm=margin, size_cap=card_cap, size_floor=size_floor
        )
        result = CardResult(
            index=index,
            name=name,
            status="ok",
            label=CARD_STATUS_LABELS.get(fit.status, fit.status),
            message="；".join(fit.notes),
            font_size_mm=fit.font_size_mm,
            line_gap_mm=fit.line_gap_mm,
            line_count=len(fit.lines),
            base_len_mm=fit.base_size_mm[0],
            base_width_mm=fit.base_size_mm[1],
            predicted_width_mm=fit.width_mm,
            predicted_height_mm=fit.height_mm,
            lines=list(fit.lines),
        )

        blocking = [n for n in card.notes if "未参与生成" in n]
        if blocking or fit.status in ("overflow", "empty", "invalid"):
            result.status = "skipped"
            result.label = "超限" if fit.status == "overflow" else "跳过"
            if blocking:
                result.message = "；".join(blocking)
            tick(name, result.label)
            say(f"[跳过] {name}：{result.message}")
            return result

        folder = output_dir / folder_name
        folder.mkdir(parents=True, exist_ok=True)
        out_path = folder / f"{folder_name}.stl"
        params = _params_for(cfg, face, fit, curve, name)
        result.folder = folder_name
        result.file_name = out_path.name

        try:
            openscad.export_stl(exe, tpl, params, out_path, env)
            extent = openscad.stl_extent(out_path, z_above=base_h / 2.0 + 0.6)
            result.measured_width_mm = round(extent.width, 3)
            result.measured_height_mm = round(extent.depth, 3)
            over_w = extent.width - fit.area_w_mm
            over_h = extent.depth - fit.area_h_mm
            if over_w > AREA_TOLERANCE_MM or over_h > AREA_TOLERANCE_MM:
                # 实测比解析大：按实测比例缩一次字号，保证成品真的压在可用区里
                factor = min(
                    fit.area_w_mm / extent.width if extent.width > 0 else 1.0,
                    fit.area_h_mm / extent.depth if extent.depth > 0 else 1.0,
                )
                new_size = max(size_floor, fit.font_size_mm * factor)
                if abs(new_size - fit.font_size_mm) > 0.01:
                    say(
                        f"  校正 {name}：实测 {extent.width:.2f}×{extent.depth:.2f}mm "
                        f"超出可用区，字号 {fit.font_size_mm:.2f} → {new_size:.2f}"
                    )
                    shrunk = _shrink(fm, fit, new_size)
                    params = _params_for(cfg, face, shrunk, curve, name)
                    opencad_ok = True
                    try:
                        openscad.export_stl(exe, tpl, params, out_path, env)
                    except openscad.OpenSCADError as exc:  # 缩字失败就保留第一版
                        opencad_ok = False
                        say(f"  校正重渲染失败，保留首版：{exc}")
                    if opencad_ok:
                        extent = openscad.stl_extent(out_path, z_above=base_h / 2.0 + 0.6)
                        result.measured_width_mm = round(extent.width, 3)
                        result.measured_height_mm = round(extent.depth, 3)
                        result.font_size_mm = params.letter_size
                        result.label = "已校正"
                        result.message = (
                            f"实测超出可用区，已把字号缩到 {params.letter_size:.2f}mm"
                        )
            _write_card_report(folder, face, params, result)
            _write_card_preview(folder, face, fit, margin)
            tick(name, "完成")
            say(
                f"[生成] ({index}/{len(cards)}) {name} 字号 {result.font_size_mm:.2f} "
                f"行距 {result.line_gap_mm:.2f} 底座 {result.base_len_mm:.2f}×"
                f"{result.base_width_mm:.2f} 实测 {result.measured_width_mm:.2f}×"
                f"{result.measured_height_mm:.2f}mm  {result.label}"
            )
        except Exception as exc:  # 单件失败不影响整批
            result.status = "failed"
            result.label = "失败"
            result.message = str(exc)
            tick(name, "失败")
            say(f"[失败] {name}：{exc}")
            if out_path.exists() and out_path.stat().st_size == 0:
                out_path.unlink(missing_ok=True)
        return result

    workers = resolve_workers(cfg.workers, len(cards))
    results: dict[int, CardResult] = {}
    if workers > 1:
        log(f"并发渲染：{workers} 路")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(process, i, card): i
                for i, card in enumerate(cards, start=1)
            }
            for future in as_completed(futures):
                index = futures[future]
                try:
                    results[index] = future.result()
                except Exception as exc:  # process 内部已兜底，这里只防万一
                    results[index] = CardResult(
                        index, _card_name(cards[index - 1]), "failed",
                        label="失败", message=str(exc),
                    )
    else:
        for i, card in enumerate(cards, start=1):
            if cancel is not None and cancel.is_set():
                say("已取消")
                break
            results[i] = process(i, card)

    for index in sorted(results):
        item = results[index]
        report.results.append(item)
        if item.status == "ok":
            report.generated += 1
        elif item.status == "skipped":
            report.skipped += 1
        else:
            report.failed += 1

    report.elapsed = time.time() - started
    _write_index(report, cfg)
    _write_preview_all(report)
    _write_manifest(report, cfg, face)
    return report


def _shrink(fm, fit, new_size: float):
    """按新字号等比重算一套排版（宽度、基线、总高都随字号线性变化）。

    ``fm`` 必须是本次用的字体度量 —— 拿默认字体算会把别的字体算错。
    """
    from .block import fit_box

    return fit_box(
        fit.lines,
        fit.area_w_mm,
        fit.area_h_mm,
        fit.line_gap_mm,
        size_cap=new_size,
        size_floor=new_size,
        min_gap=fit.line_gap_mm,
        metrics=fm,
    )


def _write_card_report(folder: Path, face: FontFace, params: RenderParams, result: CardResult) -> None:
    payload = {
        "name": result.name,
        "status": result.status,
        "label": result.label,
        "message": result.message,
        "font": {"family": face.family, "style": face.style, "file": face.path.name},
        "params": asdict(params),
        "result": asdict(result),
    }
    path = folder / "report.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_card_preview(folder: Path, face: FontFace, fit, margin: float) -> None:
    """逐件预览图；preview 模块不可用时只记一笔，不阻塞出件。"""
    try:
        from .preview import save_card_preview
    except Exception:  # pragma: no cover - 预览是可选的
        return
    try:
        save_card_preview(
            folder / "preview.png",
            face,
            fit.lines,
            fit.line_y,
            fit.font_size_mm,
            fit.base_size_mm[0],
            fit.base_size_mm[1],
            margin_mm=margin,
            px_per_mm=12.0,
        )
    except Exception as exc:  # pragma: no cover
        (folder / "preview.error.txt").write_text(str(exc), encoding="utf-8")


def _write_index(report: MultiReport, cfg: AppConfig) -> Path:
    """人看的总表。"""
    rows = [
        "# 多行印章批次",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 字体：{report.font_label}",
        f"- 可用区：{cfg.multi.area_w_mm:g} × {cfg.multi.area_h_mm:g}mm"
        f"（底座外形 = 可用区 + 2 × {cfg.geometry.margin_mm:g}mm）",
        f"- 结果：{report.summary().splitlines()[0]}",
        "",
        "| # | 件名 | 状态 | 字号 | 行距 | 行数 | 底座 长×宽 | 实测 宽×高 | 文件 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in report.results:
        measured = (
            f"{r.measured_width_mm:.2f} × {r.measured_height_mm:.2f}"
            if r.measured_width_mm is not None
            else "-"
        )
        blanks = sum(1 for ln in r.lines if not ln.strip())
        count = f"{r.line_count}" + (f"（含{blanks}空行）" if blanks else "")
        rows.append(
            f"| {r.index} | {r.name.replace('|', ' ')} | {r.label or '-'} "
            f"| {r.font_size_mm:.2f} | {r.line_gap_mm:.2f} | {count} "
            f"| {r.base_len_mm:.2f} × {r.base_width_mm:.2f} | {measured} "
            f"| {r.file_name or '-'} |"
        )
    notes = [f"- {r.index} {r.name}：{r.message}" for r in report.results if r.message]
    if notes:
        rows.extend(["", "## 说明", ""] + notes)
    path = report.output_dir / "INDEX.md"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def _write_preview_all(report: MultiReport) -> None:
    """整批总览图；缺 Pillow 或缺 preview 模块时跳过（预览不该阻塞出件）。"""
    try:
        from PIL import Image

        from .preview import contact_sheet
    except Exception:  # pragma: no cover
        return
    images = []
    for r in report.results:
        if not r.folder:
            continue
        png = report.output_dir / r.folder / "preview.png"
        if png.is_file():
            images.append((r.name, Image.open(png).convert("RGB")))
    if not images:
        return
    try:
        contact_sheet(images).save(report.output_dir / "preview_all.png")
    except Exception as exc:  # pragma: no cover
        (report.output_dir / "preview_all.error.txt").write_text(str(exc), encoding="utf-8")


def _write_manifest(report: MultiReport, cfg: AppConfig, face: FontFace) -> Path:
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": "multi",
        "font": {"family": face.family, "style": face.style, "file": face.path.name},
        "multi": asdict(cfg.multi),
        "geometry": asdict(cfg.geometry),
        "summary": {
            "total": report.total,
            "generated": report.generated,
            "skipped": report.skipped,
            "failed": report.failed,
            "elapsed_sec": round(report.elapsed, 2),
        },
        "items": [asdict(r) for r in report.results],
    }
    path = report.output_dir / "json" / "manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
