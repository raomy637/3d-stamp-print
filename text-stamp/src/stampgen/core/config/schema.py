"""配置 v3 的四个分区 schema（图/运行/单行/多行 + 界面状态）。

分区的来历见 ``docs/plans/2026-12-11-multiline-tab-design.md`` §6：

* ``geometry``：两个 tab 共用的底座尺寸口径与字体选择
* ``runtime``：OpenSCAD 路径、模板、并发、完成动作
* ``single``：单行 tab 的全部求解参数（就是老 ``StampSpec`` 的字段）
* ``multi``：多行 tab 的可用区、行距、字号上下限、卡片状态
* ``ui``：上次停在哪个 tab、窗口尺寸、共用区是否折叠

单行参数**不搬家不改名**：``StampSpec`` 仍是那 21 个字段的扁平数据类，
``AppConfig.spec`` 返回一个读写直接落到 ``geometry`` / ``single`` / ``multi``
的视图，所以 ``cfg.spec.max_width_mm = 50`` 这类老写法继续有效。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from ... import paths

CONFIG_VERSION = 3

CASE_MODES = ("keep", "upper", "capitalize", "lower")
"""大小写转换方式。

* ``keep``：原样
* ``upper``：全部大写
* ``capitalize``：每个词首字母大写
* ``lower``：全部小写
"""

CASE_LABELS = {
    "keep": "保持原样",
    "upper": "全部大写",
    "capitalize": "首字母大写",
    "lower": "全部小写",
}


@dataclass
class StampSpec:
    """印章几何与字体参数（长度单位：毫米）。

    坐标约定与 SCAD 模板一致：X = 底座长度（文字排布方向），
    Y = 底座宽度，Z = 底座高度；文字沿 +Z 挤出。

    字段名与 v2 完全一致 —— 它同时是「单行求解的入参」和「多行求解里
    逐行求解那一层的入参」，改名会连带 9 个测试文件与 tools/。
    """

    # --- 印章几何 ---
    base_width_mm: float = 6.6
    """底座宽度（Y 方向）。字高不得超过它，否则字母会悬在底座外。

    开启 :attr:`widen_base_per_name` 时它变成「默认/最小」宽度：
    个别名字装不下会单独加宽，其余仍用它。
    """

    widen_base_per_name: bool = True
    """个别名字墨迹太高时，加宽它的底座而不是缩字号。

    一套印章「字一样大」比「截面一样宽」重要：缩字号会让那一枚看起来像次品，
    加宽底座只是让它胖一点。关掉则回到「底座统一、字号各自缩小」。"""

    base_height_mm: float = 10.0
    """底座高度（Z 方向，即手柄连接部分的厚度）。"""

    letter_height_mm: float = 6.0
    """文字挤出高度（沿 Z）。"""

    max_width_mm: float = 60.0
    """底座长度的硬上限。

    实际底座长度由名字宽度算出，**短名字不补齐到上限**；
    只有算出超过上限时才压缩（先压间距，再缩字号）。
    """

    margin_mm: float = 3.5
    """文字左右留白（单边）。底座长度 = 文字宽 + 2 × 留白。

    v1.x 用「字符数 → 底座长」查表（2 字 18、3 字 24、4 字 30…），换算成留白
    是 3.5~4mm，比 1.5mm 松弛得多，成品看起来字不顶边。实测旧成品
    ``BO`` 底座 18mm、墨迹 10.92mm，单边留白 3.54mm，取 3.5mm 基本重合。
    """

    # --- 字体 ---
    font_size_mm: float = 6.0
    """字号。仍受底座宽度约束（字高不得超过底座宽），超出时自动压低并提示。"""

    letter_spacing: float = 1.0
    """字间距。1.0 为字体原字距，大于 1 更疏、小于 1 更紧。

    默认 1.0：v1.x 的模板里没有 ``letter_spacing`` 变量（``main.py`` 传的
    ``-D letter_spacing=1.2`` 被 OpenSCAD 直接忽略），成品一直是字体原字距。
    实测 v1.x 的 ``BO`` 墨迹宽 10.92mm，和 1.0 完全一致；设成 1.2 会宽到
    12.01mm，字母之间明显发空。
    """

    even_spacing: bool = False
    """逐字等距排布（按墨迹宽平均分配间隙）。

    默认关闭：开启后字距由程序重排，会偏离字体设计师给定的节奏，Arial 这类
    比例字体尤其明显（v1.x 没有这个功能，关掉才和旧成品一致）。等宽字体
    （Daziji / Special Elite 系列）想要绝对均匀的间隙时再打开。
    """

    min_spacing: float = 0.85
    """超宽时允许压缩到的间距下限。再往下字形会粘连。"""

    weight_offset_mm: float = 0.0
    """几何加粗量（``offset(delta)``）。0 表示不加粗，安全上限约 0.3mm。

    默认 0：Arial 在 6mm 字号下笔画约 0.82mm，本身够粗；再叠加 0.2mm 会让
    e/a/o 的字腔（counter）缩到 0.5mm 以下，打印容易糊死。换细笔画字体
    （做旧体、手写体）时再按需加粗。
    """

    case_mode: str = "keep"
    """大小写转换，取值见 :data:`CASE_MODES`。"""

    # --- 精度与保护 ---
    hard_min_size_mm: float = 2.5
    """低于此字号视为无法成形，判为超长并跳过。"""

    curve_fa: float = 0.0
    curve_fs: float = 0.0
    """0 表示自动：按字体轮廓复杂度选精度，见 :func:`stampgen.metrics.resolve_curve`。"""

    max_chars: int = 16

    # --- 多行排版 ---
    wrap: bool = True
    """放不下时自动换行（按词优先、单词再按字符均分）。

    手动换行不受此开关影响：名字里写 ``MARY|JANE`` 永远排两行。
    """

    max_lines: int = 0
    """最多排几行。``0`` 表示不限 —— 底座宽度会随行数增长，由用户自己判断是否打得出。"""

    line_gap_mm: float = 2.5
    """相邻两行**墨迹之间的净空**（不是行基线距）。

    2.5mm 是离线对比件实测的选择：两行分离清楚、底座又不至于太胖。
    每批开工前可按需改，改完这件事直接反映到底座宽度上。
    """

    min_line_gap_mm: float = 2.0
    """行距下限。低于这个值下沉字母（g/y/p）会和上一行粘连。"""

    base_pad_mm: float = 0.0
    """底座在墨迹上下各多留多少（单边毫米）。

    ``0`` = 老口径（底座宽 = 墨迹高 + 0.1，几乎贴边）。客户要"底座留白好看"
    时给 1.0~2.0，底座会变胖，字号与底座长度不受影响。
    """

    def effective_gap(self) -> float:
        """实际使用的行距（不低于下限）。"""
        return max(float(self.line_gap_mm), float(self.min_line_gap_mm))

    def line_limit(self) -> int:
        """行数上限；``max_lines <= 0`` 表示不限，返回一个足够大的数。"""
        return self.max_lines if self.max_lines and self.max_lines > 0 else 99

    def base_len_for(self, width_mm: float) -> float:
        """由文字墨迹宽度反推底座长度。"""
        return (
            width_mm
            + 2.0 * self.margin_mm
            + 2.0 * max(0.0, self.weight_offset_mm)
        )

    def max_text_width(self) -> float:
        """在上限之内，文字允许占据的最大墨迹宽度。"""
        return max(
            0.0,
            self.max_width_mm
            - 2.0 * self.margin_mm
            - 2.0 * max(0.0, self.weight_offset_mm),
        )

    def effective_case(self) -> str:
        return self.case_mode if self.case_mode in CASE_MODES else "keep"


# ---------------- 四个分区 ----------------


_FIELD_NAMES: dict[type, frozenset[str]] = {}


class _Section:
    """分区基类：禁止往分区里塞 schema 之外的字段。

    属性代理按「字段名 → 分区」路由，如果允许 ``cfg.single.margin_mm = 3``
    这种写错分区的赋值静默生效，就会造出一份「读的时候看不见」的幽灵值 ——
    这正是配置类 bug 最难查的形态。宁可当场报错。
    """

    def __setattr__(self, name: str, value) -> None:
        cls = type(self)
        allowed = _FIELD_NAMES.get(cls)
        if allowed is None:
            allowed = frozenset(f.name for f in fields(cls))  # type: ignore[arg-type]
            _FIELD_NAMES[cls] = allowed
        if name.startswith("_") or name in allowed:
            object.__setattr__(self, name, value)
            return
        raise AttributeError(f"{cls.__name__} 没有字段 {name!r}（是不是写错分区了？）")


@dataclass
class GeometryConfig(_Section):
    """共用几何与字体（两个 tab 都读这里）。

    注意别和 :class:`stampgen.core.geometry.Geometry` 混了：那个是
    「可用区 + 留白 → 底座外形」的纯计算口径，这里是**配置存储**。
    要得到计算口径用 :meth:`stampgen.config.AppConfig.geometry_for`。
    """

    base_height_mm: float = 10.0
    margin_mm: float = 3.5
    weight_offset_mm: float = 0.0
    case_mode: str = "keep"
    font_family: str = "Arial"
    """默认字体。找不到时 FontLibrary.find() 会退回字体库第一个，不会报错。

    Arial 与 v1.x 模板硬编码的 ``font_name = "Arial"`` 一致：无做旧噪点、
    笔画 0.82mm，小字号打印边缘最干净。Special Elite 等做旧体适合看样，
    实际出货不如 Arial 清晰。
    """

    font_style: str = "Regular"


@dataclass
class RuntimeConfig(_Section):
    """运行环境与并发。"""

    openscad_path: str = ""
    scad_template: str = ""
    workers: int = 0
    """并发渲染数。0 表示按 CPU 核数自动决定（封顶 4）。

    OpenSCAD 每次调用都是独立进程，彼此无共享状态；fontconfig 缓存已在
    批次开始前预热，所以并发不会互相拖慢。
    """

    open_output_after_run: bool = True
    """生成完成后自动打开输出文件夹。"""

    verify_tolerance_mm: float = 0.3
    """STL 实测宽度与预测底座长的允许偏差，超出则按比例修正后重生成。"""

    max_fit_retries: int = 2


@dataclass
class LayoutSingle(_Section):
    """单行 tab 的求解参数（= 老 StampSpec 里除共用几何外的那些字段）。"""

    base_width_mm: float = 6.6
    max_width_mm: float = 60.0
    letter_height_mm: float = 6.0
    font_size_mm: float = 6.0
    letter_spacing: float = 1.0
    even_spacing: bool = False
    min_spacing: float = 0.85
    max_chars: int = 16
    widen_base_per_name: bool = True
    hard_min_size_mm: float = 2.5
    curve_fa: float = 0.0
    curve_fs: float = 0.0
    base_pad_mm: float = 0.0
    output_root_dir: str = ""
    names_txt: str = ""


@dataclass
class LayoutMulti(_Section):
    """多行 tab 的求解参数与卡片状态。

    可用区是这里的约束来源：底座外形 = 可用区 + 2 × 留白（共用 geometry.margin_mm）。
    """

    area_w_mm: float = 40.0
    area_h_mm: float = 40.0
    line_gap_mm: float = 2.5
    min_line_gap_mm: float = 2.0
    max_line_gap_mm: float = 6.0
    size_cap_mm: float = 6.0
    """字号上限（界面可改，不写死在代码里）。"""

    size_floor_mm: float = 3.0
    """字号下限：缩到这里还放不下就改压行距。"""

    wrap_on_overflow: bool = True
    """单行本身超宽时，允许按空格拆词自动换行。"""

    wrap: bool = True
    max_lines: int = 0
    output_root_dir: str = ""
    cards: list[dict[str, Any]] = field(default_factory=list)
    """卡片状态（文案、可用宽高、行距），关窗后再打开能原样恢复。"""


@dataclass
class UiState(_Section):
    """界面状态。"""

    active_tab: str = "single"
    window: str = "1240x980"
    shared_collapsed: bool = False


_SECTIONS = ("geometry", "runtime", "single", "multi", "ui", "extra")

_SECTION_OF: dict[str, tuple[str, str]] = {}
"""旧扁平字段名 → (分区, 分区内字段名)。

这张表就是兼容层的全部秘密：``cfg.max_width_mm`` 与 ``cfg.single.max_width_mm``
指向同一个存储位置，读写都通。
"""


def _bind(section: str, names: tuple[str, ...]) -> None:
    for name in names:
        _SECTION_OF[name] = (section, name)


_bind(
    "geometry",
    (
        "base_height_mm",
        "margin_mm",
        "weight_offset_mm",
        "case_mode",
        "font_family",
        "font_style",
    ),
)
_bind(
    "runtime",
    (
        "openscad_path",
        "scad_template",
        "workers",
        "open_output_after_run",
        "verify_tolerance_mm",
        "max_fit_retries",
    ),
)
_bind(
    "single",
    (
        "base_width_mm",
        "max_width_mm",
        "letter_height_mm",
        "font_size_mm",
        "letter_spacing",
        "even_spacing",
        "min_spacing",
        "max_chars",
        "widen_base_per_name",
        "hard_min_size_mm",
        "curve_fa",
        "curve_fs",
        "base_pad_mm",
        "output_root_dir",
        "names_txt",
    ),
)
_bind(
    "multi",
    (
        "area_w_mm",
        "area_h_mm",
        "line_gap_mm",
        "min_line_gap_mm",
        "max_line_gap_mm",
        "size_cap_mm",
        "size_floor_mm",
        "wrap_on_overflow",
        "wrap",
        "max_lines",
    ),
)
_bind(
    "ui",
    (
        "active_tab",
        "window",
        "shared_collapsed",
    ),
)

_SPEC_FIELDS = tuple(f.name for f in fields(StampSpec))

#: 老 AppConfig 的构造参数（v2 的字段名，全部继续保持可用）
_LEGACY_INIT_FIELDS = (
    "openscad_path",
    "font_family",
    "font_style",
    "names_txt",
    "output_root_dir",
    "scad_template",
    "verify_tolerance_mm",
    "max_fit_retries",
    "workers",
    "open_output_after_run",
)


class SpecView:
    """``AppConfig.spec`` 的实时视图：读写直接落到分区里的真实存储。"""

    __slots__ = ("_cfg",)

    def __init__(self, cfg: "AppConfig") -> None:
        object.__setattr__(self, "_cfg", cfg)

    # --- 字段读写 ---
    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(object.__getattribute__(self, "_cfg"), name)

    def __setattr__(self, name: str, value) -> None:
        setattr(object.__getattribute__(self, "_cfg"), name, value)

    # --- StampSpec 的方法（每次都按当前字段值算，不缓存） ---
    def _snapshot(self) -> StampSpec:
        return StampSpec(**{name: getattr(self, name) for name in _SPEC_FIELDS})

    def effective_gap(self) -> float:
        return self._snapshot().effective_gap()

    def line_limit(self) -> int:
        return self._snapshot().line_limit()

    def base_len_for(self, width_mm: float) -> float:
        return self._snapshot().base_len_for(width_mm)

    def max_text_width(self) -> float:
        return self._snapshot().max_text_width()

    def effective_case(self) -> str:
        return self._snapshot().effective_case()

    def as_dict(self) -> dict[str, Any]:
        """等价于 ``asdict(StampSpec)``；给 manifest 落盘用。"""
        return {name: getattr(self, name) for name in _SPEC_FIELDS}

    def __repr__(self) -> str:  # pragma: no cover - 只为日志好读
        inner = ", ".join(f"{k}={v!r}" for k, v in self.as_dict().items())
        return f"StampSpec({inner})"


class AppConfig:
    """整份配置：五个分区 + 未知字段兜底。

    v2 的扁平字段名全部保留为属性代理（见 :data:`_SECTION_OF`），
    所以 ``cfg.workers`` / ``cfg.spec.base_width_mm`` / ``cfg.font_family``
    这些老写法一行都不用改。
    """

    def __init__(
        self,
        *,
        openscad_path: str | None = None,
        font_family: str | None = None,
        font_style: str | None = None,
        names_txt: str | None = None,
        output_root_dir: str | None = None,
        scad_template: str | None = None,
        spec: StampSpec | None = None,
        verify_tolerance_mm: float | None = None,
        max_fit_retries: int | None = None,
        workers: int | None = None,
        open_output_after_run: bool | None = None,
        geometry: GeometryConfig | None = None,
        runtime: RuntimeConfig | None = None,
        single: LayoutSingle | None = None,
        multi: LayoutMulti | None = None,
        ui: UiState | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        object.__setattr__(self, "geometry", geometry or GeometryConfig())
        object.__setattr__(self, "runtime", runtime or RuntimeConfig())
        object.__setattr__(self, "single", single or LayoutSingle())
        object.__setattr__(self, "multi", multi or LayoutMulti())
        object.__setattr__(self, "ui", ui or UiState())
        object.__setattr__(self, "extra", dict(extra or {}))
        object.__setattr__(self, "_spec_view", SpecView(self))

        for name, value in (
            ("openscad_path", openscad_path),
            ("font_family", font_family),
            ("font_style", font_style),
            ("names_txt", names_txt),
            ("output_root_dir", output_root_dir),
            ("scad_template", scad_template),
            ("verify_tolerance_mm", verify_tolerance_mm),
            ("max_fit_retries", max_fit_retries),
            ("workers", workers),
            ("open_output_after_run", open_output_after_run),
        ):
            if value is not None:
                setattr(self, name, value)
        if spec is not None:
            self.set_spec(spec)

    # ---------------- 属性代理 ----------------

    def __getattr__(self, name: str):
        route = _SECTION_OF.get(name)
        if route is None:
            raise AttributeError(f"{type(self).__name__!s} 没有属性 {name!r}")
        section, attr = route
        return getattr(object.__getattribute__(self, section), attr)

    def __setattr__(self, name: str, value) -> None:
        if name in _SECTIONS or name.startswith("_"):
            object.__setattr__(self, name, value)
            return
        if name == "spec":
            self.set_spec(value)
            return
        route = _SECTION_OF.get(name)
        if route is None:
            object.__setattr__(self, name, value)
            return
        section, attr = route
        setattr(getattr(self, section), attr, value)

    @property
    def spec(self) -> SpecView:
        """单行求解参数视图（读写都落到 geometry / single / multi）。"""
        return object.__getattribute__(self, "_spec_view")

    def set_spec(self, value) -> None:
        """整体替换单行参数：``cfg.spec = StampSpec(...)`` 走这里。"""
        for name in _SPEC_FIELDS:
            setattr(self, name, getattr(value, name))

    # ---------------- 路径解析 ----------------

    def resolved_openscad(self) -> Path:
        p = Path(self.openscad_path) if self.openscad_path else paths.default_openscad()
        return p

    def resolved_template(self) -> Path:
        """模板路径。

        打包运行时内置模板位于解包临时目录（``_MEIPASS``），该路径每次启动都变。
        所以配置里存下的绝对路径可能已经失效，这里做一次存在性校验，
        失效就回退到当前运行期的内置模板。
        """
        if self.scad_template:
            p = Path(self.scad_template)
            if p.is_file():
                return p
        return paths.scad_template()

    def geometry_for(self, area_w_mm: float, area_h_mm: float):
        """按可用区算出计算口径（:class:`stampgen.core.geometry.Geometry`）。"""
        from ..geometry import Geometry

        return Geometry(
            area_w_mm=area_w_mm,
            area_h_mm=area_h_mm,
            margin_mm=self.geometry.margin_mm,
            base_height_mm=self.geometry.base_height_mm,
            relief_mm=self.single.letter_height_mm,
        )

    # ---------------- 序列化 ----------------

    def save(self, path: Path | None = None) -> Path:
        """写回配置文件（v3）。等价于 ``save_config(self, path)``。"""
        from .io import save_config

        return save_config(self, path)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "version": CONFIG_VERSION,
            "geometry": asdict(self.geometry),
            "runtime": asdict(self.runtime),
            "single": asdict(self.single),
            "multi": asdict(self.multi),
            "ui": asdict(self.ui),
        }
        for key, value in self.extra.items():
            payload.setdefault(key, value)
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        """从字典构造；v2 平铺/嵌套一律先迁到 v3 再读。"""
        from .migrate import is_v3, migrate_v2_to_v3

        payload = dict(data)
        if not is_v3(payload):
            payload = migrate_v2_to_v3(payload)

        extra = {
            k: v
            for k, v in payload.items()
            if k not in ("version", "geometry", "runtime", "single", "multi", "ui")
        }
        cfg = cls(
            geometry=_section(GeometryConfig, payload.get("geometry")),
            runtime=_section(RuntimeConfig, payload.get("runtime")),
            single=_section(LayoutSingle, payload.get("single")),
            multi=_section(LayoutMulti, payload.get("multi")),
            ui=_section(UiState, payload.get("ui")),
            extra=extra,
        )
        # 手工改坏配置时不该让程序起不来，回退到默认值即可
        if cfg.geometry.case_mode not in CASE_MODES:
            cfg.geometry.case_mode = "keep"
        return cfg


def _section(cls, data: Any):
    """把分区字典喂进 dataclass；未知键丢弃、缺失键取默认。"""
    if not isinstance(data, dict):
        return cls()
    known = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in known})


def default_config() -> AppConfig:
    cfg = AppConfig()
    cfg.openscad_path = str(paths.default_openscad())
    # 打包后内置模板在临时解包目录里，写进配置必然失效，留空让运行期动态解析
    cfg.scad_template = "" if paths.is_frozen() else str(paths.scad_template())
    return cfg


__all__ = [
    "AppConfig",
    "CASE_LABELS",
    "CASE_MODES",
    "CONFIG_VERSION",
    "GeometryConfig",
    "LayoutMulti",
    "LayoutSingle",
    "RuntimeConfig",
    "SpecView",
    "StampSpec",
    "UiState",
    "default_config",
]
