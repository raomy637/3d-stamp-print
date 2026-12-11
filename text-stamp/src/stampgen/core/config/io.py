"""配置读写：v2 首次读进来时留一份 ``.bak``，写回一律 v3。"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from ... import paths
from .migrate import is_v3
from .schema import AppConfig, default_config


def _migrate_legacy_config(target: Path) -> None:
    """把 exe 同目录的老配置搬到用户配置目录（只做一次）。

    v2.2.3 及更早版本把配置写在 exe 旁边，换个版本文件夹就找不到，
    用户会以为「默认参数被改了」。搬到 %APPDATA% 之后所有版本共用一份。
    """
    if target.is_file():
        return
    legacy = paths.legacy_config_path()
    if not legacy.is_file() or legacy.resolve() == target.resolve():
        return
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(legacy, target)
    except OSError:
        pass  # 搬不过去就用默认值，不该因此起不来


def _backup_v2(path: Path, data: dict[str, Any]) -> Path | None:
    """迁移前留一份原文件（只留第一次，后续不覆盖）。"""
    if is_v3(data):
        return None
    bak = path.with_suffix(path.suffix + ".bak")
    if bak.is_file():
        return bak
    try:
        shutil.copy2(path, bak)
    except OSError:
        return None
    return bak


def load_config(path: Path | None = None) -> AppConfig:
    """读配置。文件不存在/损坏/不是对象时一律回退默认值，不阻塞启动。"""
    p = path or paths.config_path()
    if path is None:
        _migrate_legacy_config(p)
    if not p.is_file():
        return default_config()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("配置根节点必须是对象")
        _backup_v2(p, data)
        return AppConfig.from_dict(data)
    except (OSError, ValueError, TypeError):
        return default_config()


def save_config(cfg: AppConfig, path: Path | None = None) -> Path:
    """写回配置（v3）。未知字段原样带回顶层，不丢用户手写的东西。"""
    p = path or paths.config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return p
