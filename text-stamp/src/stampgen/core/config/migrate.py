"""配置迁移：v2（嵌套/平铺）→ v3（四区）。

迁移的铁律是**老配置一项都不能丢**：认得的键按归属分流，不认得的键原样留在
顶层（``AppConfig.extra``），只有 v1/v2 时代已经废弃的键才丢弃。
"""

from __future__ import annotations

from typing import Any

from .schema import (
    CONFIG_VERSION,
    CASE_MODES,
    GeometryConfig,
    LayoutMulti,
    LayoutSingle,
    RuntimeConfig,
    StampSpec,
    UiState,
    _SECTION_OF,
)

_SECTION_CLASSES = {
    "geometry": GeometryConfig,
    "runtime": RuntimeConfig,
    "single": LayoutSingle,
    "multi": LayoutMulti,
    "ui": UiState,
}

_SECTION_KEYS = tuple(_SECTION_CLASSES)

#: v1/v2 时代已经退役的键：分流时直接丢弃（值不再有意义）
_DROP_KEYS = {
    "width_mode",
    "min_size_mm",
    "max_size_mm",
    "target_width_mm",
    "auto_size_mm",
    "auto_spacing",
    "version",
}

#: v2.1.0 用 auto_size_mm / auto_spacing。写反了会把老用户字号吃掉。
_SPEC_ALIASES = {
    "auto_size_mm": "font_size_mm",
    "auto_spacing": "letter_spacing",
}


def is_v3(data: dict[str, Any]) -> bool:
    """判断配置字典是不是 v3 形态。"""
    if not isinstance(data, dict):
        return False
    if data.get("version") == CONFIG_VERSION:
        return True
    # 没有 spec 子对象、却已经有分区对象：按 v3 读（version 字段可能被人手改丢）
    if "spec" in data:
        return False
    return any(isinstance(data.get(k), dict) for k in _SECTION_KEYS)


def migrate_spec_dict(spec_data: dict[str, Any]) -> dict[str, Any]:
    """把旧版 spec 字典迁移成新版字段名。

    * ``auto_size_mm`` → ``font_size_mm``
    * ``auto_spacing`` → ``letter_spacing``
    * 旧版 ``target_width_mm``（定宽模式的目标宽度）若大于默认上限，
      则把它当作 ``max_width_mm``，避免老用户突然发现成品变短。
    * 其余旧字段（``width_mode`` / ``min_size_mm`` / ``max_size_mm`` 等）
      由 :func:`migrate_v2_to_v3` 的丢弃表兜底。
    """
    data = dict(spec_data)
    for old, new in _SPEC_ALIASES.items():
        if new not in data and old in data:
            data[new] = data[old]

    legacy_width = data.get("target_width_mm")
    if "max_width_mm" not in data and isinstance(legacy_width, (int, float)):
        if float(legacy_width) > StampSpec.max_width_mm:
            data["max_width_mm"] = float(legacy_width)
    return data


def _flatten_v2(data: dict[str, Any]) -> dict[str, Any]:
    """把 v2 的「根级 app 字段 + spec 子对象」摊平成一张表（根级优先）。"""
    flat: dict[str, Any] = {
        k: v for k, v in data.items() if k not in ("spec", "version", *_SECTION_KEYS)
    }
    spec_data = data.get("spec")
    if isinstance(spec_data, dict):
        for key, value in migrate_spec_dict(spec_data).items():
            flat.setdefault(key, value)
    else:
        flat = migrate_spec_dict(flat)
    return flat


def migrate_v2_to_v3(data: dict[str, Any]) -> dict[str, Any]:
    """v2 → v3：按归属表把扁平字段分到四个区，未知键留在顶层。

    返回的是**完整**的 v3 字典（四个区都在，未出现的字段用默认值补齐），
    因此 ``AppConfig.from_dict`` 可以直接 ``_section()`` 读。
    """
    if not isinstance(data, dict):
        data = {}
    if is_v3(data):
        payload = dict(data)
        payload["version"] = CONFIG_VERSION
        return payload

    flat = _flatten_v2(data)
    sections: dict[str, dict[str, Any]] = {
        name: {} for name in _SECTION_KEYS
    }
    extras: dict[str, Any] = {}

    for key, value in flat.items():
        if key in _DROP_KEYS:
            continue
        route = _SECTION_OF.get(key)
        if route is None:
            extras[key] = value
            continue
        section, attr = route
        sections[section][attr] = value

    payload: dict[str, Any] = {"version": CONFIG_VERSION}
    for name, fields_data in sections.items():
        payload[name] = fields_data
    payload.update(extras)
    return payload


def normalized_case_mode(value: Any) -> str:
    """大小写口径兜底：非法值回 keep。"""
    return value if value in CASE_MODES else "keep"
