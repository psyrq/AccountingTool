from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from bookkeeping.services.ledger import Ledger
from bookkeeping.storage.database import init_database


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "bookkeeping.db"


@pytest.fixture()
def session_factory(db_path: Path) -> Iterator[sessionmaker[Session]]:
    engine, factory = init_database(db_path)
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture()
def session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def ledger(session: Session) -> Ledger:
    return Ledger(session)
