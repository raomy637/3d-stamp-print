"""多行印章面板：批量粘贴解析、卡片流（三栏）、后台跑批。

共享状态（``cfg`` / ``library`` / ``log_queue`` / ``cancel`` / 按钮栏 / 共用区变量）
由外壳 ``app.StampApp`` 持有并注入本面板；本面板不直接改外壳结构。

解析 / 求解 / 渲染全部走 ``core.block`` 与 ``core.preview``，本模块只负责界面接线。
"""

from __future__ import annotations

import threading
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

from ..core import block, batch as core_batch, preview
from . import widgets


class MultiPanel(ttk.Frame):
    """多行 tab 的内容区：左栏粘贴 + 规则 + 默认值，右栏卡片流。"""

    EDIT_DEBOUNCE_MS = 250
    """卡片文案编辑后的防抖间隔；期间不重排版面。"""

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        cfg = app.cfg

        # 默认可用区变量（失焦 / 回车写回 cfg.multi）
        self.var_area_w = tk.StringVar(value=f"{cfg.multi.area_w_mm:g}")
        self.var_area_h = tk.StringVar(value=f"{cfg.multi.area_h_mm:g}")
        self.var_gap = tk.StringVar(value=f"{cfg.multi.line_gap_mm:g}")
        self.var_size_cap = tk.StringVar(value=f"{cfg.multi.size_cap_mm:g}")

        self.var_summary = tk.StringVar(value="共 0 件")
        self.var_font_label = tk.StringVar(value="")

        self._cards: list[dict] = []

        self._build_left()
        self._build_right()

    # ---------------- 左栏 ----------------

    def _build_left(self) -> None:
        left = ttk.Frame(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.columnconfigure(0, weight=1)
        # 粘贴框吃掉左栏剩余高度：内容多时不用在小框里滚
        left.rowconfigure(0, weight=1)

        paste = ttk.LabelFrame(left, text=" 批量粘贴 ", padding=(8, 6))
        paste.grid(row=0, column=0, sticky="nsew")
        paste.columnconfigure(0, weight=1)
        paste.rowconfigure(0, weight=1)
        self.txt_input = tk.Text(
            paste, height=12, width=36, wrap="word", undo=True, relief="solid", borderwidth=1
        )
        scroll = ttk.Scrollbar(paste, orient="vertical", command=self.txt_input.yview)
        self.txt_input.configure(yscrollcommand=scroll.set)
        self.txt_input.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        rules = tk.Frame(
            left,
            background="#f4f7f1",
            highlightthickness=1,
            highlightbackground="#dde6d5",
        )
        rules.grid(row=1, column=0, sticky="we", pady=(8, 0))
        rules.columnconfigure(0, weight=1)
        # 规则压成一段自动折行：占两行就够，把高度留给粘贴框
        tk.Label(
            rules,
            text=(
                "空行 = 分件　回车 = 件内换行　整行 || = 件内空一行\n"
                "行内 | 也可强制换行；单批 ≤50 件，单件 ≤12 行"
            ),
            background="#f4f7f1",
            foreground=widgets.COLOR_MUTED,
            justify="left",
            anchor="w",
            wraplength=330,
        ).pack(fill="x", padx=8, pady=4)

        defaults = ttk.LabelFrame(left, text=" 默认可用区 ", padding=(8, 6))
        defaults.grid(row=2, column=0, sticky="we", pady=(8, 0))
        defaults.columnconfigure(1, weight=1)
        defaults.columnconfigure(3, weight=1)

        ttk.Label(defaults, text="可用宽").grid(row=0, column=0, sticky="e", padx=(0, 6))
        ent_w = widgets.make_entry(defaults, self.var_area_w, 8, self._on_defaults_changed)
        ent_w.grid(row=0, column=1, sticky="w")
        ttk.Label(defaults, text="mm").grid(row=0, column=2, sticky="w", padx=(2, 12))
        ttk.Label(defaults, text="可用高").grid(row=0, column=3, sticky="e", padx=(0, 6))
        ent_h = widgets.make_entry(defaults, self.var_area_h, 8, self._on_defaults_changed)
        ent_h.grid(row=0, column=4, sticky="w")
        ttk.Label(defaults, text="mm").grid(row=0, column=5, sticky="w", padx=(2, 0))

        ttk.Label(defaults, text="行距").grid(row=1, column=0, sticky="e", padx=(0, 6), pady=(4, 0))
        ent_gap = widgets.make_entry(defaults, self.var_gap, 8, self._on_defaults_changed)
        ent_gap.grid(row=1, column=1, sticky="w", pady=(4, 0))
        ttk.Label(defaults, text="mm").grid(row=1, column=2, sticky="w", padx=(2, 12), pady=(4, 0))
        ttk.Label(defaults, text="字号上限").grid(row=1, column=3, sticky="e", padx=(0, 6), pady=(4, 0))
        ent_cap = widgets.make_entry(defaults, self.var_size_cap, 8, self._on_defaults_changed)
        ent_cap.grid(row=1, column=4, sticky="w", pady=(4, 0))
        ttk.Label(defaults, text="mm").grid(row=1, column=5, sticky="w", padx=(2, 0), pady=(4, 0))

        btns = ttk.Frame(left)
        btns.grid(row=3, column=0, sticky="we", pady=(8, 0))
        self.btn_parse = ttk.Button(btns, text="解析为 0 个印章", command=self.parse)
        self.btn_parse.pack(side="left", fill="x", expand=True)
        ttk.Button(btns, text="清空", command=self.clear).pack(side="left", padx=(8, 0))

    # ---------------- 右栏 ----------------

    def _build_right(self) -> None:
        right = ttk.Frame(self)
        right.grid(row=0, column=1, sticky="nsew")
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        bar = ttk.Frame(right)
        bar.pack(fill="x")
        ttk.Label(bar, textvariable=self.var_summary, foreground=widgets.COLOR_MUTED).pack(side="left")
        ttk.Label(bar, textvariable=self.var_font_label, foreground=widgets.COLOR_MUTED).pack(
            side="right", padx=(0, 8)
        )
        ttk.Button(bar, text="+ 空白卡片", command=self.add_blank).pack(side="right")

        wrap = ttk.Frame(right)
        wrap.pack(fill="both", expand=True, pady=(8, 0))
        self.canvas = tk.Canvas(wrap, highlightthickness=0, background="#ffffff", height=200)
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.cards_inner = ttk.Frame(self.canvas)
        self._inner_id = self.canvas.create_window(
            (0, 0), window=self.cards_inner, anchor="nw"
        )
        self.cards_inner.columnconfigure(0, weight=1)
        self.cards_inner.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        # 滚轮只作用在卡片区：进入时挂全局绑定，离开撤销，避免和外层抢事件
        self.canvas.bind("<Enter>", self._wheel_on)
        self.canvas.bind("<Leave>", self._wheel_off)

    def _wheel_on(self, _event=None) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)

    def _wheel_off(self, _event=None) -> None:
        self.canvas.unbind_all("<MouseWheel>")

    def _on_wheel(self, event) -> str:
        first, last = self.canvas.yview()
        if first <= 0.0 and last >= 1.0:  # 内容没超出，不吞事件
            return ""
        self.canvas.yview_scroll(-3 if event.delta > 0 else 3, "units")
        return "break"

    def _on_canvas_resize(self, event) -> None:
        self.canvas.itemconfigure(self._inner_id, width=event.width)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
    # ---------------- 默认值读写 ----------------

    def _read_defaults(self) -> tuple[float, float, float, float]:
        def num(var: tk.StringVar, label: str, lo: float, hi: float) -> float:
            raw = (var.get() or "").strip()
            try:
                value = float(raw)
            except ValueError:
                raise ValueError(f"{label} 不是有效数字：{raw!r}") from None
            if not lo <= value <= hi:
                raise ValueError(f"{label} 需在 {lo:g}~{hi:g} 之间")
            return value

        w = num(self.var_area_w, "可用宽", 10.0, 100.0)
        h = num(self.var_area_h, "可用高", 10.0, 100.0)
        gap = num(self.var_gap, "行距", 2.0, 6.0)
        cap = num(self.var_size_cap, "字号上限", 3.0, 12.0)
        return w, h, gap, cap

    def sync_to_cfg(self) -> None:
        """把左栏默认值写回 ``cfg.multi``；输入非法时保留原值。"""
        try:
            w, h, gap, cap = self._read_defaults()
        except ValueError:
            return
        cfg = self.app.cfg
        cfg.multi.area_w_mm = w
        cfg.multi.area_h_mm = h
        cfg.multi.line_gap_mm = gap
        cfg.multi.size_cap_mm = cap

    def _on_defaults_changed(self) -> None:
        try:
            w, h, gap, cap = self._read_defaults()
        except ValueError:
            return
        for entry in self._cards:
            spec = entry["spec"]
            spec.area_w_mm = w
            spec.area_h_mm = h
            spec.line_gap_mm = gap
            spec.size_cap_mm = cap
            entry["var_w"].set(f"{w:g}")
            entry["var_h"].set(f"{h:g}")
            entry["var_gap"].set(f"{gap:g}")
            entry["var_cap"].set(f"{cap:g}")
            entry["dirty"] = True
        self.sync_to_cfg()
        self._refresh_all()
        self.app._schedule_persist()

    # ---------------- 卡片解析 / 增删 ----------------

    def parse(self) -> None:
        app = self.app
        try:
            w, h, gap, cap = self._read_defaults()
        except ValueError as exc:
            messagebox.showerror(widgets.APP_TITLE, str(exc))
            return
        raw = self.txt_input.get("1.0", "end")
        specs = block.parse_cards(raw, area_w_mm=w, area_h_mm=h, line_gap_mm=gap)
        mode = self._case_mode()
        for spec in specs:
            spec.size_cap_mm = cap
            self._cased_spec(spec, mode)
        self.sync_to_cfg()

        self._cards = []
        self._clear_card_widgets()
        for spec in specs:
            excluded = any("未参与生成" in note for note in spec.notes)
            for note in spec.notes:
                app.log(f"[多行] {note}")
            entry: dict = {
                "spec": spec, "fit": None, "excluded": excluded,
                "job": None, "photo": None, "dirty": True,
                "raw_text": "\n".join(getattr(spec, "raw_lines", spec.lines)),
            }
            self._cards.append(entry)
            self._build_card_widget(entry)
        self._refresh_all()
        app._schedule_persist()

    # ---------- 大小写（方案 A：多行也真生效） ----------

    def _case_mode(self) -> str:
        return self.app._case_label_to_key.get(self.app.var_case.get(), "keep")

    @staticmethod
    def _cased_lines(lines: list[str], mode: str) -> list[str]:
        from ..core import naming

        return naming.apply_case(list(lines), mode)

    def _cased_spec(self, spec: block.CardSpec, mode: str) -> None:
        """把原文按大小写转换后写回 spec，同时留一份原文供来回切换。"""
        raw_lines = list(getattr(spec, "raw_lines", spec.lines))
        spec.raw_lines = raw_lines
        lines = self._cased_lines(raw_lines, mode)
        spec.lines = lines
        spec.text = "\n".join(lines)

    def apply_case(self, mode: str) -> None:
        """顶部「大小写」一改：每张卡片都从原文重算，再整批重排。"""
        if not self._cards:
            self.app._schedule_persist()
            return
        for entry in self._cards:
            spec = entry["spec"]
            raw_lines = entry.get("raw_text") or getattr(spec, "raw_lines", spec.lines)
            entry["raw_text"] = raw_lines
            spec.raw_lines = list(raw_lines.splitlines())
            lines = self._cased_lines(spec.raw_lines, mode) or [""]
            spec.lines = lines
            spec.text = "\n".join(lines)
            entry["text"].delete("1.0", "end")
            entry["text"].insert("1.0", "\n".join(lines))
            entry["text"].configure(height=self._text_rows(lines))
            entry["dirty"] = True
        self._refresh_all()
        self.app._schedule_persist()

    def resync(self) -> None:
        """共用区（字体/字重/几何加粗/留白）改了：所有卡片重算并重画。"""
        if not self._cards:
            return
        for entry in self._cards:
            entry["dirty"] = True
        self._refresh_all()

    def clear(self) -> None:
        self.txt_input.delete("1.0", "end")
        self._cards = []
        self._clear_card_widgets()
        self._refresh_all()

    def add_blank(self) -> None:
        try:
            w, h, gap, cap = self._read_defaults()
        except ValueError:
            return
        spec = block.CardSpec(
            text="", lines=[""], area_w_mm=w, area_h_mm=h,
            line_gap_mm=gap, size_cap_mm=cap,
        )
        entry: dict = {
            "spec": spec, "fit": None, "excluded": False,
            "job": None, "photo": None, "dirty": True, "raw_text": "",
        }
        self._cards.append(entry)
        self._build_card_widget(entry)
        self._refresh_all()

    def _delete(self, entry: dict) -> None:
        if entry in self._cards:
            self._cards.remove(entry)
        entry["frame"].destroy()
        self._refresh_all()

    def _clear_card_widgets(self) -> None:
        for child in self.cards_inner.winfo_children():
            child.destroy()

    # ---------------- 卡片构件 ----------------

    @staticmethod
    def _text_rows(lines: list[str]) -> int:
        """文案框按行数给高度：两行文案不必占五行，卡片才不显空。"""
        return max(2, min(6, len(lines)))

    def _build_card_widget(self, entry: dict) -> None:
        frame = ttk.LabelFrame(self.cards_inner, padding=(8, 4))
        frame.pack(fill="x", pady=(0, 6))
        entry["frame"] = frame

        head = ttk.Frame(frame)
        head.pack(fill="x")
        entry["idx_label"] = ttk.Label(head, text="", width=4, foreground=widgets.COLOR_MUTED)
        entry["idx_label"].pack(side="left")
        entry["name_label"] = ttk.Label(head, text="", font=("", 10, "bold"))
        entry["name_label"].pack(side="left", padx=(4, 8))
        entry["pill"] = tk.Label(head, text="", padx=6, pady=1, foreground=widgets.COLOR_MUTED)
        entry["pill"].pack(side="left")
        ttk.Button(head, text="删除", width=6, command=lambda e=entry: self._delete(e)).pack(side="right")

        body = ttk.Frame(frame)
        body.pack(fill="x", pady=(4, 0))
        body.columnconfigure(0, weight=1)
        # 1/2 列给最小宽度：文案框吃剩余宽度，三栏在每张卡之间对齐
        body.columnconfigure(1, weight=0, minsize=310)
        body.columnconfigure(2, weight=0, minsize=118)

        text = tk.Text(
            body,
            height=self._text_rows(entry["spec"].lines),
            width=26,
            wrap="word",
            relief="solid",
            borderwidth=1,
            undo=True,
        )
        text.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        text.insert("1.0", "\n".join(entry["spec"].lines))
        text.bind("<KeyRelease>", lambda _e: self._schedule_card_edit(entry))
        # 悬停在文案框上滚轮也滚整列，否则这里像卡住
        text.bind("<MouseWheel>", self._on_wheel)
        entry["text"] = text

        param = ttk.Frame(body)
        param.grid(row=0, column=1, sticky="nsew", padx=(0, 10))
        # 标签定宽 + 输入框定宽，四格才对得齐；多余宽度留给末尾的弹簧列
        param.columnconfigure(4, weight=1)

        spec = entry["spec"]
        entry["var_w"] = tk.StringVar(value=f"{spec.area_w_mm:g}")
        entry["var_h"] = tk.StringVar(value=f"{spec.area_h_mm:g}")
        entry["var_gap"] = tk.StringVar(value=f"{spec.line_gap_mm:g}")
        entry["var_cap"] = tk.StringVar(
            value=f"{(spec.size_cap_mm or self.app.cfg.multi.size_cap_mm):g}"
        )

        # 每件可能都不一样：四项都做成可改，改完只重算这一张卡
        cells = [
            ("可用宽", entry["var_w"], 0, 0),
            ("可用高", entry["var_h"], 2, 0),
            ("行距", entry["var_gap"], 0, 1),
            ("字号上限", entry["var_cap"], 2, 1),
        ]
        for label, var, col, row in cells:
            ttk.Label(param, text=label, width=8, anchor="e").grid(
                row=row, column=col, sticky="e", padx=(0, 4), pady=(4 if row else 0, 0)
            )
            ent = ttk.Entry(param, textvariable=var, width=5, justify="right")
            ent.grid(
                row=row, column=col + 1, sticky="w", padx=(0, 14), pady=(4 if row else 0, 0)
            )
            ent.bind("<FocusOut>", lambda _e, e=entry: self._on_card_param(e))
            ent.bind("<Return>", lambda _e, e=entry: self._on_card_param(e))

        # 摘要行铺在整张卡底部：一行放得下，卡片之间基线也对得齐
        entry["lbl_summary"] = ttk.Label(
            body, text="", foreground=widgets.COLOR_MUTED, wraplength=860, justify="left"
        )
        entry["lbl_summary"].grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(4, 0)
        )

        preview_col = ttk.Frame(body)
        # 用 Canvas 而不是 Label：tk.Label 的 width/height 是字符/行单位，
        # 给 102 会把这块撑到八百多像素宽，把预览图挤出可视区
        preview_col.grid(row=0, column=2, sticky="ne")
        entry["preview"] = tk.Canvas(
            preview_col,
            width=78,
            height=78,
            background=widgets.COLOR_PREVIEW_BG,
            highlightthickness=1,
            highlightbackground=widgets.COLOR_PREVIEW_BORDER,
        )
        entry["preview"].pack()
        entry["preview_item"] = entry["preview"].create_image(39, 39, anchor="center")

    # ---------------- 求解与预览 ----------------

    def _on_card_param(self, entry: dict) -> None:
        """卡片里的四项参数改完只重算这一张；非法值退回原值。"""
        spec = entry["spec"]

        def num(var: tk.StringVar, label: str, lo: float, hi: float, old: float) -> float:
            raw = (var.get() or "").strip()
            try:
                value = float(raw)
            except ValueError:
                var.set(f"{old:g}")
                self.app._set_status(f"{label} 不是有效数字：{raw!r}")
                return old
            if not lo <= value <= hi:
                var.set(f"{old:g}")
                self.app._set_status(f"{label} 需在 {lo:g}~{hi:g} 之间")
                return old
            return value

        spec.area_w_mm = num(entry["var_w"], "可用宽", 10.0, 100.0, spec.area_w_mm)
        spec.area_h_mm = num(entry["var_h"], "可用高", 10.0, 100.0, spec.area_h_mm)
        spec.line_gap_mm = num(entry["var_gap"], "行距", 2.0, 6.0, spec.line_gap_mm)
        spec.size_cap_mm = num(
            entry["var_cap"],
            "字号上限",
            3.0,
            12.0,
            spec.size_cap_mm or self.app.cfg.multi.size_cap_mm,
        )
        entry["dirty"] = False
        self._solve_entry(entry)
        self._refresh_summary()
        self.app._schedule_persist()

    def _schedule_card_edit(self, entry: dict) -> None:
        if entry["job"]:
            self.app.root.after_cancel(entry["job"])
        entry["job"] = self.app.root.after(self.EDIT_DEBOUNCE_MS, lambda: self._apply_card_edit(entry))

    def _apply_card_edit(self, entry: dict) -> None:
        entry["job"] = None
        raw = entry["text"].get("1.0", "end-1c")
        lines = raw.splitlines()
        if not lines:
            lines = [""]
        entry["spec"].lines = lines
        entry["spec"].text = "\n".join(lines)
        # 手改过的文字就是新原文：下次切大小写从它重算，而不是回到解析时的旧串
        entry["raw_text"] = "\n".join(lines)
        entry["spec"].raw_lines = list(lines)
        entry["dirty"] = True
        entry["text"].configure(height=self._text_rows(lines))
        self._solve_entry(entry)
        self._refresh_summary()

    def _solve_entry(self, entry: dict) -> None:
        app = self.app
        face = app._current_face()
        if face is None:
            entry["fit"] = None
            entry["preview"].configure(image="", text="（没有可用字体）")
            entry["lbl_summary"].configure(text="字体不可用")
            return
        fm = app.library.metrics(face)
        spec = entry["spec"]
        fit = block.solve_card(
            spec,
            fm,
            margin_mm=app.cfg.geometry.margin_mm,
            size_cap=spec.size_cap_mm or app.cfg.multi.size_cap_mm,
            size_floor=app.cfg.multi.size_floor_mm,
        )
        entry["fit"] = fit
        self._render_fit(entry, fit)

    @staticmethod
    def _pill(fit: block.BoxFit) -> tuple[str, str, str]:
        if fit.status == "ok":
            return "正常", widgets.COLOR_OK, "#eef7f3"
        if fit.status == "size_shrunk":
            return f"已缩字号 {fit.font_size_mm:.2f}mm", widgets.COLOR_WARN, "#fbf2e3"
        if fit.status == "gap_compressed":
            return f"已压行距 {fit.line_gap_mm:.2f}mm", widgets.COLOR_WARN, "#fbf2e3"
        if fit.status == "overflow":
            over = max(fit.overflow_w_mm, fit.overflow_h_mm)
            return f"超出 {over:.2f}mm", widgets.COLOR_ERR, "#fbecec"
        return "空", widgets.COLOR_MUTED, "#f0f0ee"

    def _render_fit(self, entry: dict, fit: block.BoxFit) -> None:
        spec = entry["spec"]
        nonempty = [ln for ln in spec.lines if ln.strip()]
        entry["name_label"].configure(text=nonempty[0] if nonempty else "（空卡片）")

        pill_text, pill_fg, pill_bg = self._pill(fit)
        entry["pill"].configure(text=pill_text, foreground=pill_fg, background=pill_bg)

        # 行数按求解结果数（含件内空行），空行单独标出来，免得以为漏排了一行
        n = len(fit.lines)
        blanks = sum(1 for ln in fit.lines if not ln.strip())
        head = f"{n} 行" + (f"（含 {blanks} 空行）" if blanks else "")
        if fit.status == "size_shrunk":
            summary = f"{head} · {fit.size_cap_mm:.2f}→{fit.font_size_mm:.2f}（放不下）"
        elif fit.status == "gap_compressed":
            summary = f"{head} · 行距→{fit.line_gap_mm:.2f}"
        elif fit.status == "overflow":
            over = max(fit.overflow_w_mm, fit.overflow_h_mm)
            summary = f"{head} · 超 {over:.2f}"
        elif fit.status == "empty":
            summary = "文案为空"
        else:
            summary = head

        base_w, base_h = fit.base_size_mm
        # 字面 / 底座 / 实际字号都并进摘要行，卡片里不再单独占行
        entry["lbl_summary"].configure(
            text=(
                f"{summary} · 字面 {fit.width_mm:.1f}×{fit.height_mm:.1f}"
                f" · 底座 {base_w:.0f}×{base_h:.0f}"
                f" · 字号 {fit.font_size_mm:.2f}"
            )
        )
        face = self.app._current_face()
        if face is None:
            return
        px = 74 / max(base_w, base_h)
        try:
            image = preview.card_image(
                face,
                fit.lines,
                fit.line_y,
                fit.font_size_mm,
                base_w,
                base_h,
                px_per_mm=px,
                area_w_mm=fit.area_w_mm,
                area_h_mm=fit.area_h_mm,
            )
            from PIL import ImageTk

            entry["photo"] = ImageTk.PhotoImage(image)
            entry["preview"].itemconfigure(entry["preview_item"], image=entry["photo"])
            entry["preview"].itemconfigure(entry["preview_item"], state="normal")
        except Exception:
            entry["preview"].itemconfigure(entry["preview_item"], state="hidden")
            entry["preview"].create_text(
                39, 39, text="预览不可用", fill=widgets.COLOR_MUTED, tags=("err",)
            )

    def _refresh_all(self) -> None:
        for entry in self._cards:
            if entry["fit"] is None or entry["dirty"]:
                self._solve_entry(entry)
                entry["dirty"] = False
        for index, entry in enumerate(self._cards, start=1):
            entry["idx_label"].configure(text=str(index))
        self._refresh_summary()
        # 卡片是后加进 canvas 的，宽度要重新对齐一次，
        # 否则内层框架按自己的需求宽度撑开，右边会被裁掉
        self._sync_inner_width()

    def _sync_inner_width(self) -> None:
        width = self.canvas.winfo_width()
        if width > 1:
            self.canvas.itemconfigure(self._inner_id, width=width)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    # ---------------- 汇总与按钮 ----------------

    def _effective_count(self) -> int:
        return sum(
            1
            for entry in self._cards
            if not entry["excluded"] and entry["fit"] is not None and entry["fit"].status != "empty"
        )

    def start_button_text(self) -> str:
        n = self._effective_count()
        return f"开始生成 {n} 个" if n else "开始生成"

    def _refresh_summary(self) -> None:
        active = [c for c in self._cards if not c["excluded"]]
        fits = [c["fit"] for c in active if c["fit"] is not None]
        if not fits:
            self.var_summary.set("共 0 件")
        else:
            overflow = [f for f in fits if f.status == "overflow"]
            state = f"{len(overflow)} 件超出可用区" if overflow else "全部在可用区内"
            max_w = max(f.width_mm for f in fits)
            max_h = max(f.height_mm for f in fits)
            self.var_summary.set(
                f"共 {len(active)} 件 · {state} · 最大占用 {max_w:.1f} × {max_h:.1f}mm"
            )
        face = self.app._current_face()
        self.var_font_label.set(face.label if face else "")
        self.btn_parse.configure(text=f"解析为 {len(active)} 个印章")
        self.app._update_start_button()
        # 底部状态栏在多行 tab 下显示这份汇总，否则解析完还停在上一次的文字
        if getattr(self.app, "_active_tab", "") == "multi":
            self.app._set_status(self.var_summary.get())

    # ---------------- 生成 ----------------

    def start(self) -> None:
        app = self.app
        if app.worker and app.worker.is_alive():
            return
        cards = [
            entry["spec"]
            for entry in self._cards
            if not entry["excluded"]
            and entry["fit"] is not None
            and entry["fit"].status != "empty"
        ]
        if not cards:
            messagebox.showinfo(widgets.APP_TITLE, "请先解析出有效卡片")
            return
        try:
            cfg = app._collect_cfg()
        except ValueError as exc:
            messagebox.showerror(widgets.APP_TITLE, str(exc))
            return
        if app._current_face() is None:
            messagebox.showerror(widgets.APP_TITLE, "内置字体库为空")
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
        output_dir = core_batch.multi_batch_dir(cfg)
        app.log("")
        app.log(f"[多行] 开始生成，共 {len(cards)} 件")
        app.log(f"[多行] 输出到：{output_dir}")

        app.worker = threading.Thread(
            target=self._run_multi, args=(cfg, cards, output_dir), daemon=True
        )
        app.worker.start()

    def _run_multi(self, cfg, cards: list[block.CardSpec], output_dir: Path) -> None:
        app = self.app
        try:
            report = core_batch.run_multi(
                cfg,
                cards,
                output_dir,
                library=app.library,
                progress=lambda i, n, name, st: (
                    app.log_queue.put(("progress", (i, n))),
                    app.log(f"  [多行] [{i}/{n}] {name} {st}"),
                ),
                log=lambda msg: app.log(f"[多行] {msg}"),
                cancel=app.cancel,
            )
            app.log_queue.put(("done", report))
        except Exception as exc:
            app.log(f"[多行] 批次异常：{exc}")
            app.log(traceback.format_exc(limit=3))
            app.log_queue.put(("done", None))

    def _on_worker_done(self, report: core_batch.MultiReport | None) -> None:
        app = self.app
        app.btn_start.configure(state="normal")
        app.btn_cancel.configure(state="disabled")
        if report is None:
            app._set_status("已中止")
            return
        app.log(report.summary())
        app.log("")
        app._set_status(
            f"完成：成功 {report.generated}，跳过 {report.skipped}，"
            f"失败 {report.failed}，用时 {report.elapsed:.1f}s"
        )
        if report.generated and app.var_open_after.get():
            app._open_folder(report.output_dir)
        self._refresh_summary()

    def cancel_run(self) -> None:
        self.app.cancel.set()
        self.app.log("[多行] 已请求取消，等待当前模型完成…")
