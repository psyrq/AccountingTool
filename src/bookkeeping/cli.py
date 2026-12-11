"""命令行适配层。

定位：给自动化测试（以及将来的 CI）提供一个**稳定的黑盒入口**。
它只做三件事——解析参数、调用核心层、把结果序列化成 JSON。

输出契约（测试框架依赖它，改动需同步 qa/）：

- stdout：永远是一行 JSON 对象，UTF-8，不夹带日志
- stderr：仅内部异常的堆栈，正常路径为空
- 退出码：0 成功 / 2 输入校验失败 / 3 引用的对象不存在 / 1 内部错误
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import traceback
from datetime import date
from typing import Any

from sqlalchemy import select

from bookkeeping.domain.enums import AccountKind, CategoryKind
from bookkeeping.domain.errors import BookkeepingError, NotFoundError, ValidationError
from bookkeeping.domain.money import Money
from bookkeeping.paths import database_path
from bookkeeping.services.ledger import Ledger
from bookkeeping.storage.database import init_database
from bookkeeping.storage.tables import Account, Category, Transaction

EXIT_OK = 0
EXIT_INTERNAL = 1
EXIT_VALIDATION = 2
EXIT_NOT_FOUND = 3


# ---------------- 序列化 ----------------
def account_json(account: Account) -> dict[str, Any]:
    return {"id": account.id, "name": account.name, "kind": account.kind}


def category_json(category: Category) -> dict[str, Any]:
    return {"id": category.id, "name": category.name, "kind": category.kind}


def transaction_json(transaction: Transaction) -> dict[str, Any]:
    money = Money(transaction.amount_cents)
    return {
        "id": transaction.id,
        "kind": transaction.kind,
        "amount": str(money),
        "amount_cents": transaction.amount_cents,
        "occurred_on": transaction.occurred_on.isoformat(),
        "account_id": transaction.account_id,
        "to_account_id": transaction.to_account_id,
        "category_id": transaction.category_id,
        "note": transaction.note,
    }


# ---------------- 参数解析辅助 ----------------
def parse_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(f"日期格式应为 YYYY-MM-DD：{text}") from exc


def resolve_account(ledger: Ledger, ref: str) -> Account:
    if ref.isdigit():
        return ledger.get_account(int(ref))
    account = ledger.session.scalar(select(Account).where(Account.name == ref))
    if account is None:
        raise NotFoundError(f"账户不存在：{ref}")
    return account


def resolve_category(ledger: Ledger, ref: str, kind: CategoryKind) -> Category:
    if ref.isdigit():
        category = ledger.session.get(Category, int(ref))
        if category is None:
            raise NotFoundError(f"分类不存在：{ref}")
        return category
    category = ledger.session.scalar(
        select(Category).where(Category.name == ref, Category.kind == kind.value)
    )
    if category is None:
        raise NotFoundError(f"分类不存在：{ref}（{kind.value}）")
    return category


# ---------------- 子命令 ----------------
def cmd_account(ledger: Ledger, args: argparse.Namespace) -> dict[str, Any]:
    if args.action == "add":
        account = ledger.create_account(args.name, AccountKind(args.kind))
        return {"ok": True, "account": account_json(account)}
    accounts = [account_json(item) for item in ledger.list_accounts()]
    return {"ok": True, "count": len(accounts), "accounts": accounts}


def cmd_category(ledger: Ledger, args: argparse.Namespace) -> dict[str, Any]:
    if args.action == "add":
        category = ledger.create_category(args.name, CategoryKind(args.kind))
        return {"ok": True, "category": category_json(category)}
    kind = CategoryKind(args.kind) if args.kind else None
    categories = [category_json(item) for item in ledger.list_categories(kind)]
    return {"ok": True, "count": len(categories), "categories": categories}


def cmd_expense(ledger: Ledger, args: argparse.Namespace) -> dict[str, Any]:
    account = resolve_account(ledger, args.account)
    category = resolve_category(ledger, args.category, CategoryKind.EXPENSE)
    transaction = ledger.add_expense(
        args.amount, parse_date(args.date), account.id, category.id, args.note
    )
    return {"ok": True, "transaction": transaction_json(transaction)}


def cmd_income(ledger: Ledger, args: argparse.Namespace) -> dict[str, Any]:
    account = resolve_account(ledger, args.account)
    category = resolve_category(ledger, args.category, CategoryKind.INCOME)
    transaction = ledger.add_income(
        args.amount, parse_date(args.date), account.id, category.id, args.note
    )
    return {"ok": True, "transaction": transaction_json(transaction)}


def cmd_transfer(ledger: Ledger, args: argparse.Namespace) -> dict[str, Any]:
    source = resolve_account(ledger, args.source)
    target = resolve_account(ledger, args.target)
    transaction = ledger.transfer(
        args.amount, parse_date(args.date), source.id, target.id, args.note
    )
    return {"ok": True, "transaction": transaction_json(transaction)}


def cmd_tx(ledger: Ledger, args: argparse.Namespace) -> dict[str, Any]:
    account_id = resolve_account(ledger, args.account).id if args.account else None
    transactions = ledger.list_transactions(
        start=parse_date(args.start) if args.start else None,
        end=parse_date(args.end) if args.end else None,
        account_id=account_id,
        limit=args.limit,
    )
    items = [transaction_json(item) for item in transactions]
    return {"ok": True, "count": len(items), "transactions": items}


def cmd_balance(ledger: Ledger, args: argparse.Namespace) -> dict[str, Any]:
    account = resolve_account(ledger, args.account)
    money = ledger.balance(account.id)
    return {
        "ok": True,
        "account": account.name,
        "balance": str(money),
        "balance_cents": money.cents,
    }


def cmd_summary(ledger: Ledger, args: argparse.Namespace) -> dict[str, Any]:
    account_id = resolve_account(ledger, args.account).id if args.account else None
    summary = ledger.summary(parse_date(args.start), parse_date(args.end), account_id=account_id)
    return {
        "ok": True,
        "start": summary.start.isoformat(),
        "end": summary.end.isoformat(),
        "income": str(summary.income),
        "expense": str(summary.expense),
        "net": str(summary.net),
        "by_category": {name: str(amount) for name, amount in summary.by_category.items()},
    }


HANDLERS = {
    "account": cmd_account,
    "category": cmd_category,
    "expense": cmd_expense,
    "income": cmd_income,
    "transfer": cmd_transfer,
    "tx": cmd_tx,
    "balance": cmd_balance,
    "summary": cmd_summary,
}


# ---------------- 入口 ----------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bookkeeping", description="记账工具命令行")
    sub = parser.add_subparsers(dest="command", required=True)

    accounts = sub.add_parser("account", help="账户")
    account_sub = accounts.add_subparsers(dest="action", required=True)
    add_account = account_sub.add_parser("add")
    add_account.add_argument("--name", required=True)
    add_account.add_argument("--kind", default="cash", choices=[k.value for k in AccountKind])
    account_sub.add_parser("list")

    categories = sub.add_parser("category", help="分类")
    category_sub = categories.add_subparsers(dest="action", required=True)
    add_category = category_sub.add_parser("add")
    add_category.add_argument("--name", required=True)
    add_category.add_argument("--kind", required=True, choices=["income", "expense"])
    list_category = category_sub.add_parser("list")
    list_category.add_argument("--kind", choices=["income", "expense"])

    for name in ("expense", "income"):
        node = sub.add_parser(name, help=f"{name}")
        node_sub = node.add_subparsers(dest="action", required=True)
        add = node_sub.add_parser("add")
        add.add_argument("--amount", required=True)
        add.add_argument("--date", required=True)
        add.add_argument("--account", required=True)
        add.add_argument("--category", required=True)
        add.add_argument("--note", default="")

    transfer = sub.add_parser("transfer", help="账户间转账")
    transfer.add_argument("--amount", required=True)
    transfer.add_argument("--date", required=True)
    transfer.add_argument("--from", dest="source", required=True)
    transfer.add_argument("--to", dest="target", required=True)
    transfer.add_argument("--note", default="")

    tx = sub.add_parser("tx", help="账目")
    tx_sub = tx.add_subparsers(dest="action", required=True)
    list_tx = tx_sub.add_parser("list")
    list_tx.add_argument("--start")
    list_tx.add_argument("--end")
    list_tx.add_argument("--account")
    list_tx.add_argument("--limit", type=int, default=200)

    balance = sub.add_parser("balance", help="账户余额")
    balance.add_argument("--account", required=True)

    summary = sub.add_parser("summary", help="区间汇总")
    summary.add_argument("--start", required=True)
    summary.add_argument("--end", required=True)
    summary.add_argument("--account")

    return parser


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main(argv: list[str] | None = None) -> int:
    # 固定 UTF-8，保证不同控制台/重定向下回显字节一致（测试框架按 UTF-8 解析）
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    engine = None
    try:
        engine, session_factory = init_database(database_path())
        session = session_factory()
        try:
            ledger = Ledger(session)
            payload = HANDLERS[args.command](ledger, args)
        finally:
            session.close()
    except ValidationError as exc:
        _emit({"ok": False, "error_code": "VALIDATION", "message": str(exc)})
        return EXIT_VALIDATION
    except NotFoundError as exc:
        _emit({"ok": False, "error_code": "NOT_FOUND", "message": str(exc)})
        return EXIT_NOT_FOUND
    except BookkeepingError as exc:
        _emit({"ok": False, "error_code": "BUSINESS", "message": str(exc)})
        return EXIT_VALIDATION
    except Exception as exc:  # noqa: BLE001 - 兜底，避免 traceback 污染 stdout
        traceback.print_exc(file=sys.stderr)
        _emit({"ok": False, "error_code": "INTERNAL", "message": str(exc)})
        return EXIT_INTERNAL
    finally:
        if engine is not None:
            engine.dispose()

    _emit(payload)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
