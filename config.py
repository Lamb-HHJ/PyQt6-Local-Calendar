"""应用级配置：QSettings 读写，不硬编码盘符。"""

from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import QSettings

ORGANIZATION = "PyQt6LocalCalendar"
APPLICATION = "PyQt6LocalCalendar"


def app_settings() -> QSettings:
    return QSettings(ORGANIZATION, APPLICATION)


def default_data_root() -> Path:
    """默认数据目录放在用户主目录下，跨机器可用。"""
    return Path.home() / "PyQt6LocalCalendar"


def get_data_root() -> Path:
    # 环境变量优先：方便在另一台机器 / 测试环境里指向已有数据
    override = os.environ.get("PYQT6CAL_DATA_ROOT")
    if override:
        return Path(override).expanduser()
    value = app_settings().value("data/root")
    if value:
        return Path(str(value)).expanduser()
    return default_data_root()


def set_data_root(path: str | Path) -> None:
    app_settings().setValue("data/root", str(Path(path).expanduser()))
    app_settings().sync()
