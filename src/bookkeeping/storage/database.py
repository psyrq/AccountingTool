"""数据库连接、建库与备份。

对外只暴露四件事：建引擎、拿会话、升级到最新结构、备份数据库。
换 SQLite 之外的后端（比如以后多人用 PostgreSQL）只需要改这里。
"""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


def database_url(db_path: Path) -> str:
    return f"sqlite:///{db_path.as_posix()}"


def make_engine(db_path: Path, *, echo: bool = False) -> Engine:
    engine = create_engine(database_url(db_path), echo=echo, future=True)

    # SQLite 默认不校验外键，必须显式打开
    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


def upgrade_to_head(engine: Engine) -> None:
    """把库结构升级到最新版本；空库会从零建起，已是最新则什么都不做。"""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    # 直接传现成连接，避免 URL 里的盘符（D:）被 configparser 的 % 插值影响
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def init_database(db_path: Path) -> tuple[Engine, sessionmaker[Session]]:
    """建库 + 建表，返回引擎与会话工厂。"""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = make_engine(db_path)
    upgrade_to_head(engine)
    return engine, make_session_factory(engine)


def backup_database(db_path: Path, backup_dir: Path, *, keep: int = 10) -> Path:
    """用 SQLite 官方 backup API 做热备份，只保留最近 keep 份。"""
    backup_dir.mkdir(parents=True, exist_ok=True)
    # 带微秒，文件名即可按时间排序，也不会在一次批量备份中互相覆盖
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = backup_dir / f"{db_path.stem}-{stamp}{db_path.suffix}"
    with closing(sqlite3.connect(db_path)) as source, closing(sqlite3.connect(target)) as dest:
        source.backup(dest)
    backups = sorted(backup_dir.glob(f"{db_path.stem}-*{db_path.suffix}"))
    for old in backups[:-keep]:
        old.unlink(missing_ok=True)
    return target


def restore_database(backup_path: Path, db_path: Path) -> None:
    """回滚用：把备份覆盖回主库（调用前应确保应用已关闭）。"""
    for suffix in ("-wal", "-shm"):
        sidecar = db_path.with_name(db_path.name + suffix)
        sidecar.unlink(missing_ok=True)
    shutil.copyfile(backup_path, db_path)
