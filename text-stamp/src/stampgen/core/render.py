"""渲染门面：模板参数 + OpenSCAD 导出 + STL 实测。

设计文档 §7 的「render.py 收口」：界面只从这里拿渲染能力，不再直接
``from ..template import ...`` / ``from ..openscad import ...``，
将来换渲染后端（比如 3MF 或 Manifold）只改这一处。

底层逻辑一行没动：``template.RenderParams`` 与 ``openscad.export_stl`` /
``stl_extent`` 仍是原来那套。
"""

from __future__ import annotations

from ..openscad import (
    Extent,
    OpenSCADError,
    StlStats,
    can_resolve_font,
    export_stl,
    openscad_env,
    probe_text_width,
    stl_extent,
    stl_stats,
    version,
    warmup,
)
from ..template import RenderParams, face_preview_scad, preview_scad

__all__ = [
    "Extent",
    "OpenSCADError",
    "RenderParams",
    "StlStats",
    "can_resolve_font",
    "export_stl",
    "face_preview_scad",
    "openscad_env",
    "preview_scad",
    "probe_text_width",
    "stl_extent",
    "stl_stats",
    "version",
    "warmup",
]
