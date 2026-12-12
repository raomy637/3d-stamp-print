"""通用界面部件：输入框 / 分组框 / 结果表 / 日志框 / 字体预览容器 / 名字编辑器。

拆分原则：本模块只放与业务流程解耦的 tk 部件；单行专属逻辑在 ``tabsingle.py``，
窗口外壳与共用区在 ``app.py``。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from pathlib import Path

# ---- 界面常量（与拆分前一致，一字未改） ----

APP_TITLE = "名字印章生成器"
COLOR_OK = "#0f6e56"
COLOR_WARN = "#854f0b"
COLOR_ERR = "#a32d2d"
COLOR_MUTED = "#5f5e5a"
COLOR_INFO = "#185fa5"
COLOR_PREVIEW_BG = "#fbfbf9"
COLOR_PREVIEW_BORDER = "#d8d8d4"

BUILTIN_TEMPLATE_LABEL = "（内置模板）"
"""打包运行时内置模板在 %TEMP%\\_MEIxxxxx\\ 里，路径每次启动都变。

界面上直接显示那个临时路径会让人以为要维护它，所以只显示这个占位文案；
用户真要自定义模板，点「选择文件」指到自己的 .scad 即可。
"""


def read_text_file(path: Path) -> str:
    """读文本，UTF-8 优先，失败退回 GBK（老 txt 常是 GBK）。"""
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def bind_drop(widget: tk.Widget, on_drop) -> None:
    """把控件注册为拖放目标；没有装 tkinterdnd2 时静默跳过。"""
    try:
        from tkinterdnd2 import DND_FILES

        widget.drop_target_register(DND_FILES)
        widget.dnd_bind("<<Drop>>", on_drop)
    except Exception:
        pass


def make_entry(parent, var, width: int = 9, on_change=None) -> ttk.Entry:
    """带单位输入框：失焦 / 回车都触发一次参数刷新。"""
    ent = ttk.Entry(parent, textvariable=var, width=width)
    if on_change is not None:
        ent.bind("<FocusOut>", lambda _e: on_change())
        ent.bind("<Return>", lambda _e: on_change())
    return ent


def make_weight_spinbox(parent, var, on_change) -> ttk.Spinbox:
    """几何加粗犷：0.0~0.3，步长 0.02。"""
    spin = ttk.Spinbox(
        parent,
        textvariable=var,
        from_=0.0,
        to=0.3,
        increment=0.02,
        width=7,
        command=on_change,
    )
    spin.bind("<FocusOut>", lambda _e: on_change())
    spin.bind("<KeyRelease>", lambda _e: on_change())
    return spin


class ResultTable(ttk.LabelFrame):
    """结果预览表：Treeview + 标签配色 + 悬停提示气泡。"""

    COLUMNS = (
        "no",
        "name",
        "chars",
        "size",
        "spacing",
        "base_w",
        "base_len",
        "lines",
        "status",
        "spacer",
    )
    HEADINGS = {
        "no": ("序号", 44, "center", False),
        "name": ("名字", 240, "w", False),
        "chars": ("字符", 46, "center", False),
        "size": ("字号 mm", 68, "center", False),
        "spacing": ("间距", 56, "center", False),
        "base_w": ("底座宽 mm", 84, "center", False),
        "base_len": ("底座长 mm", 84, "center", False),
        "lines": ("行数", 46, "center", False),
        "status": ("状态", 74, "center", False),
        # 占位列：把多余宽度收在表格最右侧，名字列就不会被拉成一片空白
        "spacer": ("", 20, "w", True),
    }

    def __init__(self, parent, text: str, padding=(8, 6)) -> None:
        super().__init__(parent, text=text, padding=padding)
        self.tree = ttk.Treeview(self, columns=self.COLUMNS, show="headings", height=12)
        for key in self.COLUMNS:
            heading, width, anchor, stretch = self.HEADINGS[key]
            self.tree.heading(key, text=heading)
            self.tree.column(key, width=width, anchor=anchor, stretch=stretch)
        self.tree.tag_configure("warn", foreground=COLOR_WARN)
        self.tree.tag_configure("err", foreground=COLOR_ERR)
        self.tree.tag_configure("ok", foreground=COLOR_OK)

        self._row_detail: dict[str, str] = {}
        self._hover_iid = ""
        self._tip: tk.Toplevel | None = None

        self.tree.bind("<Motion>", self._on_motion)
        self.tree.bind("<Leave>", lambda _e: self._hide_tip())
        self.tree.bind("<ButtonPress>", lambda _e: self._hide_tip())

        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill=tk.BOTH, expand=True)
        scroll.pack(side="right", fill="y")

    def clear(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self._row_detail.clear()
        self._hover_iid = ""
        self._hide_tip()

    def insert_row(self, values, tags, detail: str = "") -> str:
        iid = self.tree.insert("", "end", values=values, tags=tags)
        self._row_detail[iid] = detail
        return iid

    def _on_motion(self, event) -> None:
        iid = self.tree.identify_row(event.y)
        if iid == self._hover_iid:
            return
        self._hover_iid = iid
        self._hide_tip()
        detail = self._row_detail.get(iid, "")
        if detail:
            self._show_tip(event.x_root + 16, event.y_root + 12, detail)

    def _show_tip(self, x: int, y: int, text: str) -> None:
        tip = tk.Toplevel(self.tree.winfo_toplevel())
        tip.wm_overrideredirect(True)
        tip.wm_geometry(f"+{x}+{y}")
        tk.Label(
            tip,
            text=text,
            justify="left",
            background="#fdf6e3",
            relief="solid",
            borderwidth=1,
            wraplength=420,
            padx=8,
            pady=4,
        ).pack()
        self._tip = tip

    def _hide_tip(self) -> None:
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None


class LogBox(ttk.LabelFrame):
    """运行日志框：只读、自动滚到底部。"""

    def __init__(self, parent, text: str, padding=(8, 6)) -> None:
        super().__init__(parent, text=text, padding=padding)
        self.txt_log = tk.Text(self, height=3, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=scroll.set)
        self.txt_log.pack(side="left", fill=tk.BOTH, expand=True)
        scroll.pack(side="right", fill="y")

    def append(self, message: str) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", message + "\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")


class NamesEditor(ttk.Frame):
    """名字清单编辑区：行号列 + 主文本框 + 垂直滚动条。"""

    def __init__(self, parent, on_scroll=None, height: int = 5) -> None:
        super().__init__(parent)
        self._on_scroll_cb = on_scroll
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        # 左侧行号列：禁用、灰底、不参与 Tab 焦点。
        # height 必须给 1 —— 默认 24 行会把整个区块撑到 400px 高。
        self.txt_lineno = tk.Text(
            self,
            width=4,
            height=1,
            state="disabled",
            background="#f0f0ee",
            foreground=COLOR_MUTED,
            relief="flat",
            borderwidth=0,
            takefocus=0,
            wrap="none",
        )
        self.txt_lineno.grid(row=0, column=0, sticky="ns")

        self.txt_names = tk.Text(
            self, height=height, wrap="none", undo=True, relief="solid", borderwidth=1
        )
        self.txt_names.grid(row=0, column=1, sticky="nsew")

        self.names_scroll = ttk.Scrollbar(self, orient="vertical")
        self.names_scroll.grid(row=0, column=2, sticky="ns")
        self.txt_names.configure(yscrollcommand=self._scroll_command)
        self.names_scroll.configure(command=self.txt_names.yview)

    def _scroll_command(self, first: str, last: str) -> None:
        self.names_scroll.set(first, last)
        if self._on_scroll_cb is not None:
            self._on_scroll_cb()


class FontPreviewHolder(tk.Frame):
    """固定高度的字体预览容器：图换尺寸时布局不跳。"""

    def __init__(self, parent) -> None:
        super().__init__(
            parent,
            height=64,
            background=COLOR_PREVIEW_BG,
            highlightthickness=1,
            highlightbackground=COLOR_PREVIEW_BORDER,
        )
        self.pack_propagate(False)
        self.lbl_preview = tk.Label(
            self,
            bd=0,
            anchor="w",
            background=COLOR_PREVIEW_BG,
            foreground=COLOR_MUTED,
            text="选择字体后这里显示预览",
        )
        self.lbl_preview.pack(fill="both", expand=True, padx=6, pady=2)
        self._photo = None
