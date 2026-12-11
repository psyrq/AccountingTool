"""账本服务：核心业务用例，不依赖任何界面框架。

桌面端（PySide6）和 Web 端（FastAPI）都只调用这一层，
换界面不需要动这里。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from bookkeeping.domain.enums import AccountKind, CategoryKind, TransactionKind
from bookkeeping.domain.errors import NotFoundError, ValidationError
from bookkeeping.domain.money import Money
from bookkeeping.storage.tables import Account, Category, Transaction

AmountInput = str | int | Money


def _as_money(amount: AmountInput) -> Money:
    if isinstance(amount, Money):
        return amount
    try:
        return Money.from_yuan(amount)
    except ValueError as exc:  # 例如 "abc"、"1.2.3" 这类无法解析的输入
        raise ValidationError(f"金额不合法：{amount!r}") from exc


@dataclass(frozen=True, slots=True)
class Summary:
    """一段时间的收支汇总。"""

    start: date
    end: date
    income: Money
    expense: Money
    by_category: Mapping[str, Money]

    @property
    def net(self) -> Money:
        return self.income - self.expense


class Ledger:
    def __init__(self, session: Session) -> None:
        self.session = session

    # ---------------- 账户 ----------------
    def create_account(self, name: str, kind: AccountKind = AccountKind.CASH) -> Account:
        name = name.strip()
        if not name:
            raise ValidationError("账户名称不能为空")
        exists = self.session.scalar(select(Account.id).where(Account.name == name))
        if exists is not None:
            raise ValidationError(f"账户已存在：{name}")
        account = Account(name=name, kind=AccountKind(kind).value)
        self._commit(account)
        return account

    def get_account(self, account_id: int) -> Account:
        account = self.session.get(Account, account_id)
        if account is None:
            raise NotFoundError(f"账户不存在：{account_id}")
        return account

    def list_accounts(self) -> Sequence[Account]:
        return list(self.session.scalars(select(Account).order_by(Account.id)))

    # ---------------- 分类 ----------------
    def create_category(self, name: str, kind: CategoryKind) -> Category:
        name = name.strip()
        if not name:
            raise ValidationError("分类名称不能为空")
        kind_value = CategoryKind(kind).value
        exists = self.session.scalar(
            select(Category.id).where(Category.name == name, Category.kind == kind_value)
        )
        if exists is not None:
            raise ValidationError(f"分类已存在：{name}（{kind_value}）")
        category = Category(name=name, kind=kind_value)
        self._commit(category)
        return category

    def list_categories(self, kind: CategoryKind | None = None) -> Sequence[Category]:
        stmt = select(Category).order_by(Category.kind, Category.id)
        if kind is not None:
            stmt = stmt.where(Category.kind == CategoryKind(kind).value)
        return list(self.session.scalars(stmt))

    # ---------------- 记账 ----------------
    def add_expense(
        self,
        amount: AmountInput,
        occurred_on: date,
        account_id: int,
        category_id: int,
        note: str = "",
    ) -> Transaction:
        return self._record(
            TransactionKind.EXPENSE, amount, occurred_on, account_id, category_id, note
        )

    def add_income(
        self,
        amount: AmountInput,
        occurred_on: date,
        account_id: int,
        category_id: int,
        note: str = "",
    ) -> Transaction:
        return self._record(
            TransactionKind.INCOME, amount, occurred_on, account_id, category_id, note
        )

    def transfer(
        self,
        amount: AmountInput,
        occurred_on: date,
        from_account_id: int,
        to_account_id: int,
        note: str = "",
    ) -> Transaction:
        if from_account_id == to_account_id:
            raise ValidationError("转出和转入账户不能是同一个")
        money = _as_money(amount)
        self._require_positive(money)
        self.get_account(from_account_id)
        self.get_account(to_account_id)
        transaction = Transaction(
            occurred_on=occurred_on,
            kind=TransactionKind.TRANSFER.value,
            amount_cents=money.cents,
            account_id=from_account_id,
            to_account_id=to_account_id,
            category_id=None,
            note=note.strip(),
        )
        self._commit(transaction)
        return transaction

    def delete_transaction(self, transaction_id: int) -> None:
        transaction = self.session.get(Transaction, transaction_id)
        if transaction is None:
            raise NotFoundError(f"账目不存在：{transaction_id}")
        self.session.delete(transaction)
        self.session.commit()

    def list_transactions(
        self,
        *,
        start: date | None = None,
        end: date | None = None,
        account_id: int | None = None,
        kinds: Sequence[TransactionKind] | None = None,
        limit: int | None = 200,
    ) -> Sequence[Transaction]:
        stmt = select(Transaction).order_by(Transaction.occurred_on.desc(), Transaction.id.desc())
        if start is not None:
            stmt = stmt.where(Transaction.occurred_on >= start)
        if end is not None:
            stmt = stmt.where(Transaction.occurred_on <= end)
        if account_id is not None:
            stmt = stmt.where(
                (Transaction.account_id == account_id) | (Transaction.to_account_id == account_id)
            )
        if kinds is not None:
            stmt = stmt.where(Transaction.kind.in_([TransactionKind(k).value for k in kinds]))
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self.session.scalars(stmt))

    # ---------------- 统计 ----------------
    def balance(self, account_id: int) -> Money:
        self.get_account(account_id)
        return Money(
            self._sum_by(TransactionKind.INCOME, account_id=account_id)
            - self._sum_by(TransactionKind.EXPENSE, account_id=account_id)
            - self._sum_by(TransactionKind.TRANSFER, account_id=account_id)
            + self._sum_by(TransactionKind.TRANSFER, to_account_id=account_id)
        )

    def summary(
        self,
        start: date,
        end: date,
        *,
        account_id: int | None = None,
    ) -> Summary:
        if start > end:
            raise ValidationError("开始日期不能晚于结束日期")
        income = self._sum_by(TransactionKind.INCOME, start=start, end=end, account_id=account_id)
        expense = self._sum_by(TransactionKind.EXPENSE, start=start, end=end, account_id=account_id)
        return Summary(
            start=start,
            end=end,
            income=Money(income),
            expense=Money(expense),
            by_category=self._expense_by_category(start, end, account_id=account_id),
        )

    # ---------------- 内部 ----------------
    def _record(
        self,
        kind: TransactionKind,
        amount: AmountInput,
        occurred_on: date,
        account_id: int,
        category_id: int,
        note: str,
    ) -> Transaction:
        money = _as_money(amount)
        self._require_positive(money)
        self.get_account(account_id)
        category = self.session.get(Category, category_id)
        if category is None:
            raise NotFoundError(f"分类不存在：{category_id}")
        if category.kind != kind.value:
            raise ValidationError(
                f"分类「{category.name}」属于 {category.kind}，不能用于 {kind.value}"
            )
        transaction = Transaction(
            occurred_on=occurred_on,
            kind=kind.value,
            amount_cents=money.cents,
            account_id=account_id,
            to_account_id=None,
            category_id=category_id,
            note=note.strip(),
        )
        self._commit(transaction)
        return transaction

    @staticmethod
    def _require_positive(money: Money) -> None:
        if money.cents <= 0:
            raise ValidationError("金额必须大于 0")

    def _sum_by(
        self,
        kind: TransactionKind,
        *,
        start: date | None = None,
        end: date | None = None,
        account_id: int | None = None,
        to_account_id: int | None = None,
    ) -> int:
        stmt = select(func.coalesce(func.sum(Transaction.amount_cents), 0)).where(
            Transaction.kind == kind.value
        )
        if start is not None:
            stmt = stmt.where(Transaction.occurred_on >= start)
        if end is not None:
            stmt = stmt.where(Transaction.occurred_on <= end)
        if account_id is not None:
            stmt = stmt.where(Transaction.account_id == account_id)
        if to_account_id is not None:
            stmt = stmt.where(Transaction.to_account_id == to_account_id)
        return int(self.session.scalar(stmt) or 0)

    def _expense_by_category(
        self, start: date, end: date, *, account_id: int | None = None
    ) -> Mapping[str, Money]:
        stmt = (
            select(Category.name, func.sum(Transaction.amount_cents))
            .join(Category, Category.id == Transaction.category_id)
            .where(
                Transaction.kind == TransactionKind.EXPENSE.value,
                Transaction.occurred_on >= start,
                Transaction.occurred_on <= end,
            )
            .group_by(Category.name)
            .order_by(func.sum(Transaction.amount_cents).desc())
        )
        if account_id is not None:
            stmt = stmt.where(Transaction.account_id == account_id)
        return {name: Money(int(total)) for name, total in self.session.execute(stmt)}

    def _commit(self, instance: object) -> None:
        self.session.add(instance)
        self.session.commit()
        self.session.refresh(instance)
