"""记账应用核心层。

只包含领域模型、SQLite 存储和服务层，不含任何界面代码：
桌面端和 Web 端都建立在它之上。
"""

from __future__ import annotations

from bookkeeping.domain.enums import AccountKind, CategoryKind, TransactionKind
from bookkeeping.domain.errors import BookkeepingError, NotFoundError, ValidationError
from bookkeeping.domain.money import Money
from bookkeeping.services.ledger import Ledger, Summary

__all__ = [
    "AccountKind",
    "BookkeepingError",
    "CategoryKind",
    "Ledger",
    "Money",
    "NotFoundError",
    "Summary",
    "TransactionKind",
    "ValidationError",
]
__version__ = "0.1.0"
