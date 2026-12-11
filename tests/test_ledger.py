from __future__ import annotations

from datetime import date

import pytest

from bookkeeping.domain.enums import AccountKind, CategoryKind
from bookkeeping.domain.errors import NotFoundError, ValidationError
from bookkeeping.domain.money import Money
from bookkeeping.services.ledger import Ledger


@pytest.fixture()
def book(ledger: Ledger) -> tuple[int, int, int]:
    """现金账户 + 餐饮（支出）分类 + 工资（收入）分类。"""
    account = ledger.create_account("现金")
    food = ledger.create_category("餐饮", CategoryKind.EXPENSE)
    salary = ledger.create_category("工资", CategoryKind.INCOME)
    return account.id, food.id, salary.id


def test_account_and_category_defaults(ledger: Ledger) -> None:
    account = ledger.create_account("  招行卡  ", AccountKind.BANK)
    assert account.name == "招行卡"
    assert account.kind == "bank"
    assert ledger.list_accounts()[0].id == account.id

    ledger.create_category("交通", CategoryKind.EXPENSE)
    assert [c.name for c in ledger.list_categories(CategoryKind.EXPENSE)] == ["交通"]
    assert all(c.kind == "expense" for c in ledger.list_categories(CategoryKind.EXPENSE))


def test_expense_and_income_update_balance(ledger: Ledger, book: tuple[int, int, int]) -> None:
    account_id, food_id, salary_id = book
    ledger.add_expense("35.50", date(2026, 12, 1), account_id, food_id, "午饭")
    ledger.add_income("8000", date(2026, 12, 10), account_id, salary_id, "工资")
    assert ledger.balance(account_id) == Money(800000 - 3550)


def test_transfer_moves_money_between_accounts(ledger: Ledger, book: tuple[int, int, int]) -> None:
    cash_id, _, _ = book
    bank = ledger.create_account("工资卡", AccountKind.BANK)
    ledger.transfer("100", date(2026, 12, 5), bank.id, cash_id, "取现")

    assert ledger.balance(bank.id) == Money(-10000)
    assert ledger.balance(cash_id) == Money(10000)
    assert ledger.balance(bank.id) + ledger.balance(cash_id) == Money.zero()


def test_transfer_does_not_count_as_income_or_expense(
    ledger: Ledger, book: tuple[int, int, int]
) -> None:
    cash_id, _, _ = book
    bank = ledger.create_account("工资卡", AccountKind.BANK)
    ledger.transfer("500", date(2026, 12, 5), bank.id, cash_id)

    summary = ledger.summary(date(2026, 12, 1), date(2026, 12, 31))
    assert summary.income == Money.zero()
    assert summary.expense == Money.zero()
    assert summary.net == Money.zero()


def test_summary_by_category(ledger: Ledger, book: tuple[int, int, int]) -> None:
    account_id, food_id, salary_id = book
    traffic = ledger.create_category("交通", CategoryKind.EXPENSE)
    ledger.add_expense("30", date(2026, 12, 1), account_id, food_id)
    ledger.add_expense("20", date(2026, 12, 2), account_id, food_id)
    ledger.add_expense("10", date(2026, 12, 3), account_id, traffic.id)
    ledger.add_income("1000", date(2026, 12, 4), account_id, salary_id)
    ledger.add_expense("99", date(2027, 1, 5), account_id, food_id)  # 下个账期，不计入

    summary = ledger.summary(date(2026, 12, 1), date(2026, 12, 31))
    assert summary.income == Money(100000)
    assert summary.expense == Money(6000)
    assert summary.net == Money(94000)
    assert dict(summary.by_category) == {"餐饮": Money(5000), "交通": Money(1000)}


def test_list_transactions_filters(ledger: Ledger, book: tuple[int, int, int]) -> None:
    account_id, food_id, salary_id = book
    ledger.add_expense("30", date(2026, 12, 1), account_id, food_id)
    ledger.add_income("1000", date(2026, 12, 4), account_id, salary_id)

    assert len(ledger.list_transactions()) == 2
    assert len(ledger.list_transactions(start=date(2026, 12, 2))) == 1
    assert len(ledger.list_transactions(account_id=account_id)) == 2
    assert len(ledger.list_transactions(account_id=account_id + 999)) == 0


def test_invalid_inputs(ledger: Ledger, book: tuple[int, int, int]) -> None:
    account_id, food_id, salary_id = book

    with pytest.raises(ValidationError):
        ledger.add_expense("0", date(2026, 12, 1), account_id, food_id)
    with pytest.raises(ValidationError):
        ledger.add_expense("-1", date(2026, 12, 1), account_id, food_id)
    with pytest.raises(TypeError):
        ledger.add_expense(0.1, date(2026, 12, 1), account_id, food_id)  # float 必须被拒
    with pytest.raises(NotFoundError):
        ledger.add_expense("1", date(2026, 12, 1), 9999, food_id)
    with pytest.raises(NotFoundError):
        ledger.add_expense("1", date(2026, 12, 1), account_id, 9999)
    # 支出用了收入分类
    with pytest.raises(ValidationError):
        ledger.add_expense("1", date(2026, 12, 1), account_id, salary_id)
    # 转账到自己
    with pytest.raises(ValidationError):
        ledger.transfer("1", date(2026, 12, 1), account_id, account_id)
    # 汇总日期区间反了
    with pytest.raises(ValidationError):
        ledger.summary(date(2026, 12, 31), date(2026, 12, 1))


def test_duplicate_account_and_category_rejected(
    ledger: Ledger, book: tuple[int, int, int]
) -> None:
    with pytest.raises(ValidationError):
        ledger.create_account("现金")
    with pytest.raises(ValidationError):
        ledger.create_category("餐饮", CategoryKind.EXPENSE)
    # 同名但不同类型的分类是允许的
    ledger.create_category("餐饮", CategoryKind.INCOME)
