"""数据文件位置。

代码和数据必须物理分离：程序目录随时可能被覆盖安装或卸载，
账目数据库只放在用户目录，升级包体不会影响它。
"""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "Bookkeeping"


def data_dir() -> Path:
    """用户级数据目录，可用 BOOKKEEPING_DATA_DIR 覆盖（测试/便携模式）。"""
    override = os.environ.get("BOOKKEEPING_DATA_DIR")
    if override:
        path = Path(override).expanduser()
    else:
        base = os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")
        path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path() -> Path:
    """账目数据库文件，可用 BOOKKEEPING_DB 直接指定。"""
    override = os.environ.get("BOOKKEEPING_DB")
    if override:
        path = Path(override).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    return data_dir() / "bookkeeping.db"


def backup_dir() -> Path:
    path = data_dir() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path
