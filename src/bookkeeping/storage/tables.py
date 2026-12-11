"""SQLAlchemy 表定义（唯一的结构来源）。

迁移脚本必须与这里保持一致，`tests/test_schema.py` 会做比对，
结构漂移会直接让测试失败。
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from bookkeeping.domain.enums import AccountKind


def utcnow() -> datetime:
    """统一存 UTC 朴素时间，展示时再转本地时区。"""
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Account(Base):
    """资金账户：现金、银行卡、信用卡等。"""

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default=AccountKind.CASH.value)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class Category(Base):
    """收支分类，例如「餐饮」「工资」。"""

    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("name", "kind", name="uq_categories_name_kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class Transaction(Base):
    """一条账目。

    - kind=income/expense：account_id 是收付账户，category_id 必填
    - kind=transfer：account_id 是转出账户，to_account_id 是转入账户，category_id 为空
    """

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="ck_transactions_amount_positive"),
        CheckConstraint(
            "kind IN ('income', 'expense', 'transfer')",
            name="ck_transactions_kind",
        ),
        CheckConstraint(
            "(kind = 'transfer' AND to_account_id IS NOT NULL AND category_id IS NULL)"
            " OR (kind <> 'transfer' AND to_account_id IS NULL)",
            name="ck_transactions_transfer_shape",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    amount_cents: Mapped[int] = mapped_column(nullable=False)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False, index=True)
    to_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id"), nullable=True, index=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id"), nullable=True, index=True
    )
    note: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )
