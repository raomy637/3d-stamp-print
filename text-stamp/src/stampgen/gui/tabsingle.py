"""单行印章面板：名字清单读取、结果表填充、开始生成等单行专属逻辑。

共享状态（``cfg`` / ``library`` / ``log_queue`` / ``cancel`` / 按钮栏 / 共用区变量）
由外壳 ``app.StampApp`` 持有并注入本面板；本面板不直接改外壳结构。
"""

from __future__ import annotations

import threading
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .. import batch as batch_mod
from .. import console, metrics, paths, validate
from ..config import AppConfig
from . import widgets


class SinglePanel(ttk.Frame):
    """单行 tab 的内容区：名字清单 + 结果预览表填充 + 开始/取消。"""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app

        # 面板变量（名字清单相关）
        self.var_names_stat = tk.StringVar(value="共 0 个")
        self.var_names_file = tk.StringVar(value="")

        self._build_body()
        widgets.bind_drop(self.editor.txt_names, self._on_drop)

    # ---------------- 主体：左清单 / 右结果 ----------------

    def _build_body(self) -> None:
        """左窄右宽：左边名字清单，右边结果预览，中间分隔条可拖。"""
        split = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        split.pack(fill=tk.BOTH, expand=True)
        self.split = split

        left = ttk.Frame(split, width=320)
        # 关掉尺寸传播，左栏才会老老实实停在 320，不会被名字框的要求宽度顶大
        left.pack_propagate(False)
        split.add(left, weight=0)
        self._build_names(left)

        self.app.table = widgets.ResultTable(split, text=" 结果预览 ", padding=(8, 6))
        split.add(self.app.table, weight=1)

    # ---------------- 名字清单 ----------------

    def _build_names(self, parent) -> None:
        left = ttk.LabelFrame(parent, text=" 名字清单 ", padding=(10, 6))
        left.pack(fill=tk.BOTH, expand=True)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(3, weight=1)

        bar = ttk.Frame(left)
        bar.grid(row=0, column=0, sticky="we", pady=(0, 5))
        ttk.Button(bar, text="选择 txt 文件", width=13, command=self._pick_names).pack(side="left")
        ttk.Label(bar, textvariable=self.var_names_stat, foreground=widgets.COLOR_MUTED).pack(
            side="left", padx=(8, 0)
        )

        # 左栏窄，文件名单独一行并截断，按钮那行才不会被长文件名挤变形
        ttk.Label(
            left, textvariable=self.var_names_file, foreground=widgets.COLOR_INFO, anchor="w"
        ).grid(row=1, column=0, sticky="we")
        ttk.Label(
            left, text="也可直接粘贴，一行一个名字", foreground=widgets.COLOR_MUTED, anchor="w"
        ).grid(row=2, column=0, sticky="we", pady=(0, 4))

        self.editor = widgets.NamesEditor(left, on_scroll=self._on_names_scroll, height=12)
        self.editor.grid(row=3, column=0, sticky="nsew")

        names = self.editor.txt_names
        names.bind("<KeyRelease>", lambda _e: self._on_names_changed())
        names.bind("<<Paste>>", lambda _e: self.app.root.after(10, self._on_names_changed))
        names.bind("<<Cut>>", lambda _e: self.app.root.after(10, self._on_names_changed))
        names.bind("<ButtonRelease-1>", lambda _e: self._redraw_line_numbers())
        names.bind("<MouseWheel>", lambda _e: self.app.root.after(1, self._redraw_line_numbers))

    def _on_names_scroll(self) -> None:
        self._redraw_line_numbers()

    def _redraw_line_numbers(self) -> None:
        """只画可见区间的行号，上千行也不会卡。"""
        txt = self.editor.txt_names
        try:
            last = int(txt.index("end-1c").split(".")[0])
            top = int(txt.index("@0,0").split(".")[0])
            height = max(txt.winfo_height() - 2, 1)
            bottom = int(txt.index(f"@0,{height}").split(".")[0])
        except Exception:
            return
        # 末尾空行不编号：粘贴内容常以换行结尾，那行并没有名字
        total = last
        if last > 1 and not txt.get(f"{last}.0", f"{last}.end"):
            total = last - 1
        start = max(1, top - 1)
        end = min(total, max(bottom, top) + 1)
        if end < start:
            end = start
        numbers = "\n".join(str(n) for n in range(start, end + 1))
        # 前后补空行，让行号框与主框总行数一致，yview 才能严格对齐
        body = "\n" * (start - 1) + numbers + "\n" * max(0, total - end)
        self.editor.txt_lineno.configure(state="normal")
        self.editor.txt_lineno.delete("1.0", "end")
        self.editor.txt_lineno.insert("1.0", body)
        self.editor.txt_lineno.configure(state="disabled")
        self.editor.txt_lineno.yview_moveto(0 if total <= 1 else (start - 1) / total)

    def _on_names_changed(self) -> None:
        self._redraw_line_numbers()
        self.app._schedule_preview()

    def read_names(self) -> list[str]:
        raw = self.editor.txt_names.get("1.0", "end").splitlines()
        names = validate.normalize_names(raw)
        return validate.apply_case(names, self.app._case_mode())

    def _refresh_names_stat(self) -> None:
        names = self.read_names()
        unique, duplicates = validate.dedupe(names)
        text = f"共 {len(names)} 个"
        if duplicates:
            text += f"（重名 {len(duplicates)}，去重后 {len(unique)}）"
        self.var_names_stat.set(text)
        if self.app._names_source_txt:
            name = Path(self.app._names_source_txt).name
            self.var_names_file.set(console.truncate(name, 28))
        else:
            self.var_names_file.set("（粘贴输入）" if names else "")

    def _load_names_file(self, path: Path) -> None:
        try:
            content = widgets.read_text_file(path)
        except OSError as exc:
            messagebox.showerror(widgets.APP_TITLE, f"读取失败：{exc}")
            return
        self.app._names_source_txt = str(path)
        self.editor.txt_names.delete("1.0", "end")
        self.editor.txt_names.insert("1.0", content.strip())
        self._redraw_line_numbers()
        self.app._refresh_output_label()
        self.preview()

    def _pick_names(self) -> None:
        # 优先打开当前清单所在目录；没选过就退回上次用过的那个
        start = self.app._names_source_txt or self.app.cfg.names_txt
        path = filedialog.askopenfilename(
            title="选择名字清单",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
            initialdir=str(Path(start).parent) if start else str(paths.app_root()),
        )
        if path:
            self._load_names_file(Path(path))

    def _on_drop(self, event) -> None:  # pragma: no cover - 依赖 GUI
        raw = str(event.data).strip()
        if raw.startswith("{") and raw.endswith("}"):
            raw = raw[1:-1]
        for part in raw.split():
            candidate = part.strip("{}")
            if candidate.lower().endswith(".txt") and Path(candidate).is_file():
                self._load_names_file(Path(candidate))
                return

    # ---------------- 预览 ----------------

    def preview(self) -> None:
        app = self.app
        app.table.clear()
        app._refresh_font_preview()
        self._refresh_names_stat()
        app._refresh_output_label()

        try:
            cfg = app._collect_cfg()
        except ValueError as exc:
            app._render_hints([])
            app._set_status(str(exc))
            return

        face = app._current_face()
        if face is None:
            app._render_hints([])
            app._set_status("内置字体库为空")
            return
        fm = app.library.metrics(face)
        spec = cfg.spec

        names = self.read_names()
        unique, duplicates = validate.dedupe(names)
        # 参数约束要拿清单里的真实名字来算字高，先有名字再校验
        app._render_hints(validate.check_spec(fm, spec, unique))
        if not names:
            app._set_status("名字清单为空 —— 选择 txt 或直接粘贴")
            return
        name_issues = validate.validate_batch(unique, fm, spec)

        ok_count = 0
        lengths: list[float] = []
        widths: list[float] = []
        for index, name in enumerate(unique, start=1):
            blocking = validate.blocking_issues(name_issues.get(name, []))
            if blocking:
                values = (index, name, len(name), "", "", "", "", "", "跳过", "")
                tag = "err"
                detail = validate.format_issues(blocking)
            else:
                fit = metrics.fit_block(fm, name, spec)
                if fit.is_blocking:
                    tag = "err"
                elif fit.needs_attention:
                    tag = "warn"
                else:
                    tag = "ok"
                values = (
                    index,
                    name,
                    len(name),
                    f"{fit.size_mm:.2f}",
                    f"{fit.spacing:.2f}",
                    f"{fit.base_width_mm:.2f}",
                    f"{fit.base_len_mm:.2f}",
                    str(fit.line_count),
                    fit.label,
                    "",
                )
                # 正常的不弹提示，否则鼠标一扫满屏都是气泡
                detail = fit.detail if (fit.needs_attention or fit.is_blocking) else ""
                if fit.ok:
                    ok_count += 1
                    lengths.append(fit.base_len_mm)
                    widths.append(fit.base_width_mm)
            app.table.insert_row(values, (tag,), detail)

        for name in duplicates:
            app.table.insert_row(
                ("—", name, len(name), "", "", "", "", "", "重名", ""),
                ("err",),
                "与本批次前面重名，只生成一次",
            )

        # 字体名上面的下拉框里已经显示了，状态栏留给尺寸
        span = f"，底座长 {min(lengths):.1f}~{max(lengths):.1f}mm" if lengths else ""
        if widths and max(widths) - min(widths) > 0.05:
            span += f"，宽 {min(widths):.1f}~{max(widths):.1f}mm"
        app._set_status(f"可生成 {ok_count}/{len(unique)}{span}")

    # ---------------- 生成 ----------------

    def _resolve_output_dir(self, cfg: AppConfig) -> Path:
        return batch_mod.derive_output_dir(
            self.app._names_source_txt or "names", cfg.output_root_dir
        )

    def start(self) -> None:
        app = self.app
        if app.worker and app.worker.is_alive():
            return
        try:
            cfg = app._collect_cfg()
        except ValueError as exc:
            messagebox.showerror(widgets.APP_TITLE, str(exc))
            return
        names = self.read_names()
        if not names:
            messagebox.showinfo(widgets.APP_TITLE, "名字清单为空，请选择 txt 或直接粘贴")
            return
        face = app._current_face()
        if face is not None:
            spec_issues = validate.check_spec(app.library.metrics(face), cfg.spec, names)
            errors = [i for i in spec_issues if i.is_error]
            if errors:
                messagebox.showerror(
                    widgets.APP_TITLE,
                    "参数有问题，无法生成：\n\n" + "\n".join(f"· {i.message}" for i in errors),
                )
                return
        if not cfg.output_root_dir:
            messagebox.showinfo(widgets.APP_TITLE, "请先选择输出目录")
            return
        if not Path(cfg.output_root_dir).is_dir():
            messagebox.showerror(widgets.APP_TITLE, f"输出目录不存在：{cfg.output_root_dir}")
            return
        if not cfg.resolved_openscad().is_file():
            messagebox.showerror(
                widgets.APP_TITLE,
                "找不到 OpenSCAD：\n"
                f"{cfg.resolved_openscad()}\n\n"
                "请在「OpenSCAD」一栏指定 openscad.exe，\n"
                "或把 OpenSCAD 文件夹放在本程序旁边。",
            )
            return

        app._persist()
        app.cancel.clear()
        app.btn_start.configure(state="disabled")
        app.btn_cancel.configure(state="normal")
        app.progress["value"] = 0
        # 每批一个时间戳子目录：一天做几次都不会互相覆盖
        output_dir = batch_mod.batch_dir(self._resolve_output_dir(cfg))
        app.log("")
        app.log(f"开始生成，共 {len(names)} 个名字")
        app.log(f"输出到：{output_dir}")

        app.worker = threading.Thread(
            target=self._run_batch, args=(cfg, names, output_dir), daemon=True
        )
        app.worker.start()

    def _run_batch(self, cfg: AppConfig, names: list[str], output_dir: Path) -> None:
        app = self.app
        try:
            report = batch_mod.run_batch(
                cfg,
                names,
                output_dir,
                library=app.library,
                progress=lambda i, n, name, st: (
                    app.log_queue.put(("progress", (i, n))),
                    app.log(f"  [{i}/{n}] {name} {st}"),
                ),
                log=app.log,
                cancel=app.cancel,
            )
            app.log_queue.put(("done", report))
        except Exception as exc:
            app.log(f"批次异常：{exc}")
            app.log(traceback.format_exc(limit=3))
            app.log_queue.put(("done", None))

    def _on_worker_done(self, report: batch_mod.BatchReport | None) -> None:
        app = self.app
        app.btn_start.configure(state="normal")
        app.btn_cancel.configure(state="disabled")
        if report is None:
            app._set_status("已中止")
            return
        for line in report.lines():
            app.log(line)
        app.log("")
        app.log(report.summary())
        bases = [r.base_len for r in report.results if r.base_len]
        span = f"，底座 {min(bases):.1f}~{max(bases):.1f}mm" if bases else ""
        app._set_status(
            f"完成：成功 {report.generated}，跳过 {report.skipped}，"
            f"失败 {report.failed}{span}"
        )
        if report.generated and app.var_open_after.get():
            app._open_folder(report.output_dir)

    def cancel_run(self) -> None:
        self.app.cancel.set()
        self.app.log("已请求取消，等待当前模型完成…")
