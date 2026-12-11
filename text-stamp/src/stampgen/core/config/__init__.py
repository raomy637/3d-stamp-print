"""配置 v3：schema（四区）＋ migrate（v2→v3）＋ io（读写）。

``stampgen.config`` 保留为门面，旧调用点不用改。
"""

from __future__ import annotations

from .io import load_config, save_config
from .migrate import is_v3, migrate_spec_dict, migrate_v2_to_v3
from .schema import (
    CASE_LABELS,
    CASE_MODES,
    CONFIG_VERSION,
    AppConfig,
    GeometryConfig,
    LayoutMulti,
    LayoutSingle,
    RuntimeConfig,
    SpecView,
    StampSpec,
    UiState,
    default_config,
)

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
    "is_v3",
    "load_config",
    "migrate_spec_dict",
    "migrate_v2_to_v3",
    "save_config",
]
