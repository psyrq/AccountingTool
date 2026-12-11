"""领域枚举。

统一用字符串枚举落库，SQLite 里是 TEXT，跨版本可读、可直接用 SQL 查。
"""

from __future__ import annotations

from enum import StrEnum


class TransactionKind(StrEnum):
    INCOME = "income"
    EXPENSE = "expense"
    TRANSFER = "transfer"


class CategoryKind(StrEnum):
    INCOME = "income"
    EXPENSE = "expense"


class AccountKind(StrEnum):
    CASH = "cash"
    BANK = "bank"
    CREDIT = "credit"
    OTHER = "other"
