from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from sqlalchemy import inspect, text

from bookkeeping.domain.enums import CategoryKind
from bookkeeping.services.ledger import Ledger
from bookkeeping.storage.database import backup_database, init_database, upgrade_to_head
from bookkeeping.storage.tables import Base


def test_schema_is_created_and_versioned(db_path: Path) -> None:
    engine, _ = init_database(db_path)
    try:
        inspector = inspect(engine)
        assert {"accounts", "categories", "transactions"} <= set(inspector.get_table_names())
        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
        assert version == "0001_initial"
    finally:
        engine.dispose()


def test_upgrade_is_idempotent(db_path: Path) -> None:
    engine, _ = init_database(db_path)
    try:
        upgrade_to_head(engine)  # 重复执行不应报错、不应重复建表
        upgrade_to_head(engine)
    finally:
        engine.dispose()


def test_orm_matches_database(db_path: Path) -> None:
    """表结构唯一来源是 tables.py，迁移写漏了这里会失败。"""
    engine, _ = init_database(db_path)
    try:
        inspector = inspect(engine)
        for table_name, table in Base.metadata.tables.items():
            actual = {column["name"] for column in inspector.get_columns(table_name)}
            assert actual == set(table.columns.keys()), f"表 {table_name} 列不一致"
    finally:
        engine.dispose()


def test_backup_contains_data(db_path: Path, tmp_path: Path) -> None:
    engine, factory = init_database(db_path)
    session = factory()
    try:
        ledger = Ledger(session)
        account = ledger.create_account("现金")
        category = ledger.create_category("餐饮", CategoryKind.EXPENSE)
        ledger.add_expense("12.30", date(2026, 12, 1), account.id, category.id, "早饭")
    finally:
        session.close()
        engine.dispose()

    backup = backup_database(db_path, tmp_path / "backups")
    assert backup.exists()
    with closing(sqlite3.connect(backup)) as connection:
        count = connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        amount = connection.execute("SELECT amount_cents FROM transactions").fetchone()[0]
    assert count == 1
    assert amount == 1230


def test_backup_keeps_only_recent_copies(db_path: Path, tmp_path: Path) -> None:
    engine, _ = init_database(db_path)
    engine.dispose()

    backups = [backup_database(db_path, tmp_path / "backups", keep=3) for _ in range(5)]
    remaining = sorted((tmp_path / "backups").glob("bookkeeping-*.db"))
    assert len(remaining) == 3
    # 最近 3 份保留，最早的 2 份被清理
    assert all(path.exists() for path in backups[-3:])
    assert not any(path.exists() for path in backups[:2])
