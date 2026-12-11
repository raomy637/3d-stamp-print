"""Tkinter 图形界面外壳。

布局分块（自上而下）：

1. 共用区：印章几何 / 字体（含预览条）/ 配置（OpenSCAD、模板、输出目录、并发）
2. ``ttk.Notebook``：单行印章 tab（``tabsingle``）／ 多行印章 tab（``tabmulti``）
3. 结果预览表 + 运行日志
4. 底部操作栏

参数一改就自动刷新（250ms 防抖），不需要「预览拟合」按钮；
所有设置写入 ``stampgen_config.json``，下次启动自动恢复。

单行专属逻辑在 :mod:`stampgen.gui.tabsingle`，多行专属逻辑在 :mod:`stampgen.gui.tabmulti`，
通用部件在 :mod:`stampgen.gui.widgets`。
"""

from __future__ import annotations

import os
import queue
import threading
import webbrowser
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .. import batch as batch_mod
from .. import metrics, paths, validate
from ..config import CASE_LABELS, AppConfig, load_config, save_config
from ..fonts import FontFace, FontLibrary
from . import fontpreview, tabsingle, tabmulti, widgets

APP_TITLE = widgets.APP_TITLE

_FIELD_LABELS = {
    "base_width_mm": ("底座宽度", "mm"),
    "base_height_mm": ("底座高度", "mm"),
    "max_width_mm": ("最长不超过", "mm"),
    "margin_mm": ("左右留白", "mm"),
    "letter_height_mm": ("字体高度", "mm"),
    "font_size_mm": ("字号", "mm"),
    "letter_spacing": ("字间距", ""),
    "weight_offset_mm": ("几何加粗", "mm"),
}
"""「采用」之后要在状态栏说清改了哪个参数，这里是字段 → 中文名 + 单位。"""

STATUS_MAX_CHARS = 66
"""状态栏最多显示的字数。超出截断并加省略号 —— 完整信息看日志。"""


def _enable_dpi_awareness() -> None:
    """Windows 高分屏下避免界面模糊。"""
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


class StampApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.library = FontLibrary()
        self.cfg: AppConfig = load_config()
        self.log_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self.cancel = threading.Event()
        self.worker: threading.Thread | None = None

        self._names_source_txt = ""
        """名字清单来自哪个 txt；为空表示用户直接粘贴的。决定输出目录命名。"""

        self._active_tab = "single"
        """当前激活的 tab：``single`` / ``multi``。"""
        self._running_panel: object | None = None
        """正在跑批的面板；done 回调按它分发，避免中途切 tab 错配。"""

        self._preview_photo = None
        self._preview_job: str | None = None
        self._persist_job: str | None = None
        self._spec_widgets: dict[str, ttk.Entry] = {}
        """字段名 → 输入框，用于「采用」之后聚焦选中。"""

        root.title(APP_TITLE)
        root.geometry("1240x980")
        root.minsize(1040, 800)
        self._set_icon()

        self._build_vars()
        self._build_ui()
        self._refresh_fonts()
        self._load_cfg_into_ui()
        self._poll_queue()
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------- 图标 ----------------

    def _set_icon(self) -> None:
        icon = paths.icon_path()
        if not icon.is_file():
            return
        try:
            self.root.iconbitmap(default=str(icon))
        except Exception:
            pass

    # ---------------- 变量 ----------------

    def _build_vars(self) -> None:
        spec = self.cfg.spec

        # 印章几何
        self.var_base_w = tk.StringVar(value=f"{spec.base_width_mm:g}")
        self.var_base_h = tk.StringVar(value=f"{spec.base_height_mm:g}")
        self.var_max_w = tk.StringVar(value=f"{spec.max_width_mm:g}")
        self.var_margin = tk.StringVar(value=f"{spec.margin_mm:g}")
        self.var_letter_h = tk.StringVar(value=f"{spec.letter_height_mm:g}")
        self.var_widen = tk.BooleanVar(value=spec.widen_base_per_name)
        # 多行排版
        self.var_line_gap = tk.StringVar(value=f"{spec.effective_gap():g}")
        self.var_wrap = tk.BooleanVar(value=spec.wrap)
        self.var_max_lines = tk.StringVar(value="" if spec.max_lines <= 0 else str(spec.max_lines))

        # 字体
        self.var_family = tk.StringVar()
        self.var_style = tk.StringVar()
        self.var_size = tk.StringVar(value=f"{spec.font_size_mm:g}")
        self.var_spacing = tk.StringVar(value=f"{spec.letter_spacing:g}")
        self.var_weight = tk.StringVar(value=f"{spec.weight_offset_mm:g}")
        self.var_case = tk.StringVar(value=CASE_LABELS.get(spec.effective_case(), "保持原样"))
        self._case_label_to_key = {v: k for k, v in CASE_LABELS.items()}
        self.var_preview_caption = tk.StringVar(value="")

        # 其它
        self.var_workers = tk.StringVar(
            value="" if not self.cfg.workers else str(self.cfg.workers)
        )
        self.var_outroot = tk.StringVar()
        self.var_out_hint = tk.StringVar(value="实际输出：—")
        self.var_open_after = tk.BooleanVar(value=self.cfg.open_output_after_run)
        self.var_status = tk.StringVar(value="就绪")

        self.var_openscad = tk.StringVar(
            value=self.cfg.openscad_path or str(paths.default_openscad())
        )
        if self.cfg.scad_template:
            tpl_display = self.cfg.scad_template
        elif paths.is_frozen():
            # 打包后的内置模板在临时解包目录，显示真实路径只会让人困惑
            tpl_display = widgets.BUILTIN_TEMPLATE_LABEL
        else:
            tpl_display = str(paths.scad_template())
        self.var_template = tk.StringVar(value=tpl_display)

        # 「采用」按钮按字段名改对应的输入框
        self._spec_vars = {
            "base_width_mm": self.var_base_w,
            "base_height_mm": self.var_base_h,
            "max_width_mm": self.var_max_w,
            "margin_mm": self.var_margin,
            "letter_height_mm": self.var_letter_h,
            "line_gap_mm": self.var_line_gap,
            "max_lines": self.var_max_lines,
            "font_size_mm": self.var_size,
            "letter_spacing": self.var_spacing,
            "weight_offset_mm": self.var_weight,
        }

    # ---------------- 界面 ----------------

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=(12, 10, 12, 8))
        outer.pack(fill=tk.BOTH, expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(4, weight=1)
        self._outer = outer

        self._build_geometry(outer).grid(row=0, column=0, sticky="we")

        shared = ttk.Frame(outer)
        shared.grid(row=1, column=0, sticky="we", pady=(8, 0))
        shared.columnconfigure(0, weight=1)
        # 字体一段、配置一段，上下排列：预览条和长路径都需要整行宽度
        self._build_font(shared).grid(row=0, column=0, sticky="nsew")
        self._build_config(shared).grid(row=1, column=0, sticky="we", pady=(6, 0))

        self.hint_frame = ttk.Frame(outer)
        self.hint_frame.grid(row=2, column=0, sticky="we", pady=(6, 0))

        # tab 区外面套一层不跟随内容缩放的框：单行 tab 只要名字清单那么高
        # （多出来的高度留给结果表），多行 tab 再让它铺满
        self._tabwrap = ttk.Frame(outer)
        self._tabwrap.grid(row=3, column=0, sticky="nsew", pady=(8, 0))
        self._tabwrap.pack_propagate(False)

        self.notebook = ttk.Notebook(self._tabwrap)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        self.panel = tabsingle.SinglePanel(self.notebook, self)
        self.notebook.add(self.panel, text="单行印章")
        self.panel_multi = tabmulti.MultiPanel(self.notebook, self)
        self.notebook.add(self.panel_multi, text="多行印章")
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._on_tab_changed())

        self._build_body(outer).grid(row=4, column=0, sticky="nsew", pady=(8, 0))
        self._build_actions(outer).grid(row=5, column=0, sticky="we", pady=(8, 0))

    def _build_geometry(self, parent: ttk.Frame) -> ttk.Widget:
        box = ttk.LabelFrame(parent, text=" 印章几何 ", padding=(10, 6))
        pairs = [
            ("底座宽 mm", self.var_base_w, "base_width_mm"),
            ("底座高 mm", self.var_base_h, "base_height_mm"),
            ("最长 ≤ mm", self.var_max_w, "max_width_mm"),
            ("左右留白 mm", self.var_margin, "margin_mm"),
            ("字高 mm", self.var_letter_h, "letter_height_mm"),
            ("行距 mm", self.var_line_gap, "line_gap_mm"),
            ("最多几行", self.var_max_lines, "max_lines"),
        ]
        col = 0
        for i, (label, var, field) in enumerate(pairs):
            ttk.Label(box, text=label).grid(
                row=0, column=col, sticky="e", padx=(0 if i == 0 else 12, 4), pady=2
            )
            ent = widgets.make_entry(box, var, 7, on_change=self._schedule_preview)
            ent.grid(row=0, column=col + 1, sticky="w", pady=2)
            self._spec_widgets[field] = ent
            col += 2

        opts = ttk.Frame(box)
        opts.grid(row=1, column=0, columnspan=col, sticky="we", pady=(6, 0))
        self.chk_widen = ttk.Checkbutton(
            opts,
            text="个别名字装不下时加宽它的底座（不缩字）",
            variable=self.var_widen,
            command=self._schedule_preview,
        )
        self.chk_widen.pack(side="left")
        ttk.Checkbutton(
            opts,
            text="放不下时自动换行（名字里写 | 可强制分行）",
            variable=self.var_wrap,
            command=self._schedule_preview,
        ).pack(side="left", padx=(16, 0))
        ttk.Label(
            opts,
            text="底座长度按名字自动算，短名字不会硬撑到上限",
            foreground=widgets.COLOR_MUTED,
        ).pack(side="left", padx=(20, 0))
        return box

    def _build_font(self, parent: ttk.Frame) -> ttk.Widget:
        box = ttk.LabelFrame(parent, text=" 字体 ", padding=(10, 6))
        # 最后一列吃掉多余宽度，预览条才能铺满
        box.columnconfigure(11, weight=1)

        ttk.Label(box, text="字体").grid(row=0, column=0, sticky="e", padx=(0, 6), pady=2)
        self.cmb_family = ttk.Combobox(
            box, textvariable=self.var_family, state="readonly", width=20
        )
        self.cmb_family.grid(row=0, column=1, sticky="w", pady=2)
        self.cmb_family.bind("<<ComboboxSelected>>", lambda _e: self._refresh_styles())

        ttk.Label(box, text="字重").grid(row=0, column=2, sticky="e", padx=(16, 6), pady=2)
        self.cmb_style = ttk.Combobox(
            box, textvariable=self.var_style, state="readonly", width=11
        )
        self.cmb_style.grid(row=0, column=3, sticky="w", pady=2)
        self.cmb_style.bind("<<ComboboxSelected>>", lambda _e: self._schedule_preview())

        ttk.Label(box, text="字号 mm").grid(row=0, column=4, sticky="e", padx=(16, 6), pady=2)
        ent_size = widgets.make_entry(box, self.var_size, 7, on_change=self._schedule_preview)
        ent_size.grid(row=0, column=5, sticky="w", pady=2)
        self._spec_widgets["font_size_mm"] = ent_size

        ttk.Label(box, text="字间距").grid(row=0, column=6, sticky="e", padx=(16, 6), pady=2)
        ent_spacing = widgets.make_entry(box, self.var_spacing, 7, on_change=self._schedule_preview)
        ent_spacing.grid(row=0, column=7, sticky="w", pady=2)
        self._spec_widgets["letter_spacing"] = ent_spacing

        ttk.Label(box, text="几何加粗 mm").grid(row=0, column=8, sticky="e", padx=(16, 6), pady=2)
        spin_weight = widgets.make_weight_spinbox(box, self.var_weight, self._schedule_preview)
        spin_weight.grid(row=0, column=9, sticky="w", pady=2)
        self._spec_widgets["weight_offset_mm"] = spin_weight  # type: ignore[assignment]

        ttk.Label(box, text="大小写").grid(row=0, column=10, sticky="e", padx=(16, 6), pady=2)
        self.cmb_case = ttk.Combobox(
            box,
            textvariable=self.var_case,
            state="readonly",
            width=11,
            values=[CASE_LABELS[k] for k in ("keep", "upper", "capitalize", "lower")],
        )
        self.cmb_case.grid(row=0, column=11, sticky="w", pady=2)
        self.cmb_case.bind("<<ComboboxSelected>>", self._on_case_changed)

        # 固定高度的预览容器：图换尺寸时布局不跳
        self.preview_holder = widgets.FontPreviewHolder(box)
        self.preview_holder.grid(row=1, column=0, columnspan=12, sticky="we", pady=(8, 0))
        self.lbl_preview = self.preview_holder.lbl_preview

        ttk.Label(
            box,
            textvariable=self.var_preview_caption,
            foreground=widgets.COLOR_MUTED,
        ).grid(row=2, column=0, columnspan=12, sticky="w", pady=(4, 0))
        return box

    def _build_config(self, parent: ttk.Frame) -> ttk.Widget:
        left = ttk.LabelFrame(parent, text=" 配置（自动探测） ", padding=(10, 6))

        # 第一行：两个路径并排（各自带「选择」），把高度压到一行
        paths = ttk.Frame(left)
        paths.pack(fill="x")
        paths.columnconfigure(1, weight=1, minsize=300)
        paths.columnconfigure(4, weight=1, minsize=300)

        ttk.Label(paths, text="OpenSCAD").grid(row=0, column=0, sticky="w", pady=1)
        ttk.Entry(paths, textvariable=self.var_openscad).grid(
            row=0, column=1, sticky="we", padx=(6, 6), pady=1
        )
        ttk.Button(paths, text="选择", width=6, command=self._pick_openscad).grid(row=0, column=2, pady=1)

        ttk.Label(paths, text="模板 scad").grid(row=0, column=3, sticky="w", padx=(18, 0), pady=1)
        ttk.Entry(paths, textvariable=self.var_template).grid(
            row=0, column=4, sticky="we", padx=(6, 6), pady=1
        )
        ttk.Button(paths, text="选择", width=6, command=self._pick_template).grid(row=0, column=5, pady=1)

        # 第二行：输出目录整行铺开
        out = ttk.Frame(left)
        out.pack(fill="x", pady=(0, 0))
        out.columnconfigure(1, weight=1)
        ttk.Label(out, text="输出目录").grid(row=0, column=0, sticky="w", pady=1)
        ent_out = ttk.Entry(out, textvariable=self.var_outroot)
        ent_out.grid(row=0, column=1, sticky="we", padx=(6, 6), pady=1)
        # 手改路径后「实际输出」要跟着变
        ent_out.bind("<FocusOut>", lambda _e: self._refresh_output_label())
        ent_out.bind("<Return>", lambda _e: self._refresh_output_label())
        ttk.Button(out, text="选择", width=6, command=self._pick_outroot).grid(row=0, column=2, pady=1)

        # 第三行：开关 + 并发 + 实际输出提示
        opt = ttk.Frame(left)
        opt.pack(fill="x", pady=(2, 0))
        ttk.Checkbutton(
            opt,
            text="完成后自动打开输出文件夹",
            variable=self.var_open_after,
        ).pack(side="left")
        ttk.Label(opt, text="同时生成").pack(side="left", padx=(18, 6))
        spin_workers = ttk.Spinbox(
            opt, textvariable=self.var_workers, from_=0, to=16, increment=1, width=5
        )
        spin_workers.pack(side="left")
        ttk.Label(opt, text="个（0=自动）", foreground=widgets.COLOR_MUTED).pack(side="left", padx=(6, 0))
        ttk.Label(
            opt, textvariable=self.var_out_hint, foreground=widgets.COLOR_MUTED, anchor="w"
        ).pack(side="left", padx=(24, 0))
        return left

    def _build_body(self, parent: ttk.Frame) -> ttk.Widget:
        paned = ttk.Panedwindow(parent, orient=tk.VERTICAL)
        self._body_paned = paned
        self.table = widgets.ResultTable(paned, text=" 结果预览 ", padding=(8, 6))
        paned.add(self.table, weight=5)
        self.log_box = widgets.LogBox(paned, text=" 运行日志 ", padding=(8, 6))
        paned.add(self.log_box, weight=1)
        return paned

    def _reset_sash(self) -> None:
        """把分隔条放回「日志框只占 3 行」的位置。

        Panedwindow 的 weight 只影响拉伸时的分配，首次显示时两栏会各占一半，
        结果日志框吃掉半屏。这里等布局稳定后显式设一次 sash 位置。
        """
        try:
            total = self._body_paned.winfo_height()
            need = self.log_box.winfo_reqheight()
            if total > need + 80:
                self._body_paned.sashpos(0, total - need - 4)
        except tk.TclError:  # 还没显示出来 / panes 变了
            pass

    def _build_actions(self, parent: ttk.Frame) -> ttk.Widget:
        bar = ttk.Frame(parent)
        self.btn_start = ttk.Button(bar, text="开始生成", command=self._on_start_clicked, width=12)
        self.btn_start.pack(side="left")
        self.btn_cancel = ttk.Button(
            bar, text="取消", command=self._on_cancel_clicked, state="disabled", width=8
        )
        self.btn_cancel.pack(side="left", padx=(8, 0))

        self.progress = ttk.Progressbar(bar, mode="determinate", length=180)
        self.progress.pack(side="right")
        self.lbl_status = ttk.Label(
            bar, textvariable=self.var_status, foreground=widgets.COLOR_MUTED, anchor="e"
        )
        self.lbl_status.pack(side="right", padx=(0, 10))
        return bar

    # ---------------- tab 切换 ----------------

    def _active_panel(self):
        return self.panel_multi if self._active_tab == "multi" else self.panel

    def _on_start_clicked(self) -> None:
        panel = self._active_panel()
        self._running_panel = panel
        panel.start()

    def _on_cancel_clicked(self) -> None:
        self._active_panel().cancel_run()

    def _on_tab_changed(self) -> None:
        idx = self.notebook.index(self.notebook.select())
        self._active_tab = "multi" if idx == 1 else "single"
        self._apply_tab_state()

    def _apply_tab_state(self) -> None:
        multi = self._active_tab == "multi"
        # 多行由「可用区 + 自动字号」决定，这几项置灰但保留原值；切回单行即恢复。
        # 光改 state 在 Windows 主题下几乎看不出区别，配一个灰底灰字样式才算真的「置灰」。
        style = ttk.Style(self.root)
        style.configure(
            "Locked.TEntry", foreground=widgets.COLOR_MUTED, fieldbackground="#f2f2ef"
        )
        for field in (
            "base_width_mm",
            "max_width_mm",
            "letter_height_mm",
            "font_size_mm",
            "letter_spacing",
        ):
            widget = self._spec_widgets.get(field)
            if widget is not None:
                widget.configure(state="disabled" if multi else "normal")
                widget.configure(style="Locked.TEntry" if multi else "TEntry")
        self.chk_widen.configure(state="disabled" if multi else "normal")

        # 结果表是单行专属：多行 tab 只留共用日志框
        if str(self.table) in self._body_paned.panes():
            if multi:
                self._body_paned.forget(self.table)
        elif not multi:
            self._body_paned.insert(self.log_box, self.table, weight=5)

        # 垂直方向的分工：单行 tab 名字清单是固定的 5 行，多出来的高度给结果表；
        # 多行 tab 反过来——卡片流要占满高度，日志框只留几行
        if multi:
            self._outer.rowconfigure(3, weight=1, minsize=170)
            self._outer.rowconfigure(4, weight=0, minsize=0)
        else:
            self._outer.rowconfigure(3, weight=0, minsize=170)
            self._outer.rowconfigure(4, weight=1, minsize=0)
            self.root.after(120, self._reset_sash)

        # 输出目录按 tab 各存一份，切换即换值（不是禁用）；多行没设过时取默认根
        if multi:
            raw_root = self.cfg.multi.output_root_dir
            if not raw_root:
                from ..core import batch as core_batch

                raw_root = str(core_batch.default_output_root(self.cfg))
            self.var_outroot.set(raw_root)
        else:
            self.var_outroot.set(self.cfg.output_root_dir)
        self.cfg.ui.active_tab = self._active_tab
        self._refresh_output_label()
        self._update_start_button()
        if multi:
            self._set_status(self.panel_multi.var_summary.get())
        else:
            self.panel.preview()
        self._schedule_persist()

    def _update_start_button(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        if self._active_tab == "multi":
            n = self.panel_multi._effective_count()
            self.btn_start.configure(
                text=self.panel_multi.start_button_text(),
                state="disabled" if n == 0 else "normal",
            )
        else:
            self.btn_start.configure(text="开始生成", state="normal")

    # ---------------- 字体 ----------------

    def _current_face(self) -> FontFace | None:
        return self.library.find(self.var_family.get(), self.var_style.get() or "Regular")

    def _refresh_fonts(self) -> None:
        families = self.library.families()
        names = list(families)
        self.cmb_family["values"] = names
        if not names:
            self.log("内置字体库为空，请把 .ttf 放入 fonts 目录")
            return
        current = self.var_family.get() or self.cfg.font_family
        self.var_family.set(current if current in families else names[0])
        self._refresh_styles()

    def _refresh_styles(self) -> None:
        families = self.library.families()
        styles = families.get(self.var_family.get(), [])
        self.cmb_style["values"] = styles
        current = self.var_style.get() or self.cfg.font_style
        self.var_style.set(current if current in styles else (styles[0] if styles else ""))
        self._schedule_preview()

    def _refresh_font_preview(self) -> None:
        """用 Pillow 直接渲染内置 ttf，字体/字号/加粗/大小写一变就重画。"""
        face = self._current_face()
        if face is None:
            self.lbl_preview.configure(image="", text="（没有可用字体）")
            self._preview_photo = None
            return
        try:
            size_mm = float(self.var_size.get())
            weight = float(self.var_weight.get())
        except ValueError:
            size_mm, weight = 6.0, 0.0
        names = self.panel.read_names()
        try:
            spacing = float(self.var_spacing.get())
        except ValueError:
            spacing = 1.0

        even = self.cfg.spec.even_spacing
        # 有名字就预览这个名字（按当前等距设置排布，和打印完全一致）；没有才显示样例
        if names:
            text = names[0]
            letter_x = (
                metrics.letter_positions(
                    self.library.metrics(face), text, size_mm, spacing, weight
                )
                if even
                else None
            )
            caption = f"预览：{text}"
        else:
            text = fontpreview.sample_text(self._case_mode(), "")
            letter_x = None
            caption = "预览：字体样例（输入名字后显示该名字）"

        # 把当前参数写出来：加粗 0.02mm 的视觉差异很小，有数字回显才确认得了
        self.var_preview_caption.set(
            f"{caption} · 字号 {size_mm:g}mm · 加粗 {weight:g}mm · "
            f"{CASE_LABELS.get(self._case_mode(), '保持原样')} · "
            f"{'字符等距' if even else '字体原字距'}，与实际打印一致"
        )
        # 预览条现在占满整行：宽度给够，但限高，别把中间的内容区挤没了
        width = min(max(self.preview_holder.winfo_width() - 16, 480), 700)
        rendered = fontpreview.render_preview(
            face.path,
            text,
            size_mm,
            weight,
            letter_x=letter_x,
            max_px=width,
            bg=widgets.COLOR_PREVIEW_BG,
        )
        if rendered is None:
            self.lbl_preview.configure(
                image="", text=f"{face.label}：预览不可用（缺少 Pillow 或字体损坏）"
            )
            self._preview_photo = None
            return
        image, _scale = rendered
        try:
            from PIL import ImageTk

            self._preview_photo = ImageTk.PhotoImage(image)
        except Exception:
            self._preview_photo = None
            self.lbl_preview.configure(image="", text=f"{face.label}（预览不可用）")
            return
        self.lbl_preview.configure(image=self._preview_photo, text="")

    def _schedule_preview(self) -> None:
        if self._preview_job:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(250, self._refresh_previews)
        self._schedule_persist()

    def _refresh_previews(self) -> None:
        """共用区一改，两个 tab 都要跟着重算，不能只刷单行。"""
        self._preview_job = None
        self.panel.preview()
        if getattr(self, "panel_multi", None) is not None:
            self.panel_multi.resync()

    def _on_case_changed(self, _event=None) -> None:
        """多行没有清单这一步，切换大小写要当场改写卡片文字再重排。"""
        mode = self._case_label_to_key.get(self.var_case.get(), "keep")
        multi = getattr(self, "panel_multi", None)
        if multi is not None:
            multi.apply_case(mode)
        self.panel.preview()

    # ---------------- 配置 ----------------

    def _load_cfg_into_ui(self) -> None:
        # 故意不自动载入上次的清单：那些名字多半已经生成过了，
        # 一打开就填满会让人以为要重新跑一遍。cfg.names_txt 只留着
        # 给「选择 txt 文件」对话框当初始目录，以及命名输出文件夹。
        if self.cfg.ui.active_tab == "multi":
            self.notebook.select(self.panel_multi)
        else:
            self.notebook.select(self.panel)
        self._apply_tab_state()
        self.panel.preview()

    def _case_mode(self) -> str:
        return self._case_label_to_key.get(self.var_case.get(), "keep")

    def _collect_cfg(self) -> AppConfig:
        cfg = self.cfg
        spec = cfg.spec

        def num(var: tk.StringVar, label: str, minimum: float = 0.0) -> float:
            raw = (var.get() or "").strip()
            try:
                value = float(raw)
            except ValueError:
                raise ValueError(f"{label} 不是有效数字：{raw!r}") from None
            if value < minimum:
                raise ValueError(f"{label} 不能小于 {minimum:g}")
            return value

        spec.base_width_mm = num(self.var_base_w, "底座宽度", 0.5)
        spec.base_height_mm = num(self.var_base_h, "底座高度", 0.5)
        spec.max_width_mm = num(self.var_max_w, "最长上限", 1.0)
        spec.margin_mm = num(self.var_margin, "左右留白")
        spec.letter_height_mm = num(self.var_letter_h, "字体高度", 0.2)
        spec.font_size_mm = num(self.var_size, "字号", 0.5)
        spec.letter_spacing = num(self.var_spacing, "字间距", 0.1)
        spec.weight_offset_mm = num(self.var_weight, "几何加粗")
        spec.case_mode = self._case_mode()
        spec.widen_base_per_name = bool(self.var_widen.get())
        spec.line_gap_mm = num(self.var_line_gap, "行距", 0.0)
        raw_lines = (self.var_max_lines.get() or "").strip()
        if raw_lines:
            try:
                spec.max_lines = max(0, int(float(raw_lines)))
            except ValueError:
                raise ValueError(f"最多几行不是有效整数：{raw_lines!r}") from None
        else:
            spec.max_lines = 0
        spec.wrap = bool(self.var_wrap.get())

        raw_workers = (self.var_workers.get() or "").strip()
        if raw_workers:
            try:
                cfg.workers = max(0, int(float(raw_workers)))
            except ValueError:
                raise ValueError(f"同时生成数不是有效整数：{raw_workers!r}") from None
        else:
            cfg.workers = 0

        cfg.font_family = self.var_family.get()
        cfg.font_style = self.var_style.get() or "Regular"
        # 本次没选文件时保留上次的路径，下次「选择」对话框直接打开那个目录
        cfg.names_txt = self._names_source_txt or self.cfg.names_txt
        if self._active_tab == "multi":
            self.panel_multi.sync_to_cfg()
            cfg.multi.output_root_dir = self.var_outroot.get().strip()
        else:
            cfg.output_root_dir = self.var_outroot.get().strip()
        cfg.open_output_after_run = bool(self.var_open_after.get())
        # 与默认值相同就存空串：这样换机器、移动 exe 之后会自动重新探测，
        # 也不会把 PyInstaller 的临时解包路径写进配置。
        raw_exe = self.var_openscad.get().strip()
        cfg.openscad_path = (
            "" if not raw_exe or Path(raw_exe) == paths.default_openscad() else raw_exe
        )
        raw_tpl = self.var_template.get().strip()
        if not raw_tpl or raw_tpl == widgets.BUILTIN_TEMPLATE_LABEL:
            cfg.scad_template = ""
        elif Path(raw_tpl) == paths.scad_template():
            cfg.scad_template = ""
        else:
            cfg.scad_template = raw_tpl
        return cfg

    def _persist(self) -> None:
        try:
            save_config(self._collect_cfg())
        except Exception:
            pass

    def _schedule_persist(self) -> None:
        """参数改动后延迟存盘。

        不等到关窗才保存：用户改完参数直接关任务管理器、或程序被强杀时，
        下次打开还能沿用上次的字体、字号、大小写等设置。
        """
        if self._persist_job:
            self.root.after_cancel(self._persist_job)
        self._persist_job = self.root.after(1500, self._persist_now)

    def _persist_now(self) -> None:
        self._persist_job = None
        self._persist()

    def _refresh_output_label(self) -> None:
        root = self.var_outroot.get().strip()
        if not root:
            self.var_out_hint.set("实际输出：请先选择输出目录")
            return
        # 显示下一次生成会落到的具体批次目录（时间戳按当前分钟算）
        if self._active_tab == "multi":
            base = Path(root)
        else:
            base = batch_mod.derive_output_dir(self._names_source_txt or "names", root)
        self.var_out_hint.set(f"实际输出：{batch_mod.batch_dir(base)}")

    # ---------------- 日志与状态 ----------------

    def log(self, message: str) -> None:
        self.log_queue.put(("log", message))

    def _append_log(self, message: str) -> None:
        self.log_box.append(message)

    def _set_status(self, text: str) -> None:
        """状态栏字数有限，超出就截断 —— 完整信息在日志里。"""
        text = (text or "").replace("\n", " ")
        if len(text) > STATUS_MAX_CHARS:
            text = text[: STATUS_MAX_CHARS - 1] + "…"
        self.var_status.set(text)

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self.log_queue.get_nowait()
                if kind == "log":
                    self._append_log(payload)
                elif kind == "progress":
                    done, total = payload
                    self.progress["maximum"] = max(total, 1)
                    self.progress["value"] = done
                    self._set_status(f"生成中 {done}/{total}")
                elif kind == "status":
                    self._set_status(payload)
                elif kind == "done":
                    panel = self._running_panel or self._active_panel()
                    panel._on_worker_done(payload)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    # ---------------- 提示带 ----------------

    _HINT_STYLE = {
        validate.ERROR: ("✕", widgets.COLOR_ERR),
        validate.WARN: ("!", widgets.COLOR_WARN),
        validate.INFO: ("i", widgets.COLOR_INFO),
    }

    def _render_hints(self, issues: list[validate.SpecIssue]) -> None:
        for child in self.hint_frame.winfo_children():
            child.destroy()
        for issue in issues[:3]:
            row = ttk.Frame(self.hint_frame)
            row.pack(fill="x", pady=1)
            mark, color = self._HINT_STYLE.get(issue.level, ("!", widgets.COLOR_WARN))
            tk.Label(row, text=mark, fg=color, font=("", 10, "bold")).pack(side="left")
            tk.Label(
                row,
                text=issue.message,
                fg=color,
                anchor="w",
                justify="left",
                wraplength=780,
            ).pack(side="left", padx=(6, 0))
            if issue.fixable:
                # 按钮文字由问题自己决定：全局参数类叫「采用」，
                # 个别名字加宽类叫「统一为 7.20mm」—— 点之前就知道它影响全部
                ttk.Button(
                    row,
                    text=issue.action_label,
                    command=lambda i=issue: self._apply_fix(i.fix, i.action_label),
                ).pack(side="left", padx=(10, 0))

    def _apply_fix(self, fix: dict, action_label: str = "采用") -> None:
        changed: list[tuple[str, str]] = []
        for key, value in fix.items():
            var = self._spec_vars.get(key)
            if var is None:
                continue
            text = f"{value:g}" if isinstance(value, float) else str(value)
            var.set(text)
            changed.append((key, text))
        self._schedule_preview()
        if not changed:
            return
        # 把改动的输入框顶到眼前：聚焦 + 选中文字。
        # 光靠"值变了"用户注意不到，光标落在那个框上就一眼看见了。
        key, text = changed[0]
        widget = self._spec_widgets.get(key)
        if widget is not None:
            try:
                widget.focus_set()
                widget.selection_range(0, "end")
            except tk.TclError:
                pass
        name, unit = _FIELD_LABELS.get(key, (key, ""))
        self._set_status(f"已把{name}改为 {text}{unit}（全部名字适用）")

    # ---------------- 选择对话框 ----------------

    def _pick_outroot(self) -> None:
        path = filedialog.askdirectory(title="选择输出目录")
        if path:
            self.var_outroot.set(path)
            self._refresh_output_label()
            self._schedule_preview()

    def _pick_openscad(self) -> None:
        path = filedialog.askopenfilename(
            title="选择 openscad.exe",
            filetypes=[("可执行文件", "*.exe"), ("所有文件", "*.*")],
            initialdir=str(Path(self.var_openscad.get()).parent),
        )
        if path:
            self.var_openscad.set(path)
            self._schedule_persist()

    def _pick_template(self) -> None:
        current = self.var_template.get().strip()
        if not current or current == widgets.BUILTIN_TEMPLATE_LABEL:
            start = str(paths.app_root())
        else:
            start = str(Path(current).parent)
        path = filedialog.askopenfilename(
            title="选择 scad 模板",
            filetypes=[("OpenSCAD 模型", "*.scad"), ("所有文件", "*.*")],
            initialdir=start,
        )
        if path:
            self.var_template.set(path)
            self._schedule_persist()

    # ---------------- 生成收尾 ----------------

    def _open_folder(self, path: Path) -> None:
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                webbrowser.open(Path(path).as_uri())
        except OSError as exc:
            self.log(f"打开输出文件夹失败：{exc}")

    def _on_close(self) -> None:
        if self.worker and self.worker.is_alive():
            if not messagebox.askokcancel(APP_TITLE, "任务仍在运行，确定退出？"):
                return
            self.cancel.set()
        self._persist()
        self.root.destroy()


def run() -> int:
    _enable_dpi_awareness()
    try:
        from tkinterdnd2 import TkinterDnD

        root = TkinterDnD.Tk()
    except Exception:
        root = tk.Tk()
    StampApp(root)
    root.mainloop()
    return 0
