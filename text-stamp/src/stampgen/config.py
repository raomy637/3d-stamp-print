"""配置模型与 JSON 持久化 —— **兼容门面**（stampgen 3.0 起实现搬到 ``core/config/``）。

v2.2.0 起只有一种宽度逻辑：**限宽**。字号由用户给定，底座长度按名字精算，
但不超过 ``max_width_mm``。短名字不补齐，长名字先压间距、再缩字号。

配置结构从 v2 的「一个扁平 spec」升级为 v3 的五个区
（``geometry`` / ``runtime`` / ``single`` / ``multi`` / ``ui``）。老的扁平字段名
全部保留为属性代理，所以 ``cfg.workers``、``cfg.font_family``、
``cfg.spec.max_width_mm`` 这些写法一行都不用改。

实现位置：

    core/config/schema.py   四区 dataclass + AppConfig + SpecView（属性代理）
    core/config/migrate.py  v2（嵌套/平铺）→ v3，未知字段留 extra
    core/config/io.py       load_config / save_config（迁移前留 .bak）
"""

from __future__ import annotations

from typing import Any

from .core.config import (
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
    is_v3,
    load_config,
    migrate_spec_dict,
    migrate_v2_to_v3,
    save_config,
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
    "config_from_dict",
    "config_to_dict",
    "default_config",
    "is_v3",
    "load_config",
    "migrate_spec_dict",
    "migrate_v2_to_v3",
    "save_config",
]


def config_from_dict(data: dict[str, Any]) -> AppConfig:
    """从字典构造配置（v2 会自动迁移成 v3）。保留旧函数名。"""
    return AppConfig.from_dict(data)


def config_to_dict(cfg: AppConfig) -> dict[str, Any]:
    """序列化成 v3 字典。保留旧函数名。"""
    return cfg.to_dict()
