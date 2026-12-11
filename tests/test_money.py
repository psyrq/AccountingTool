from __future__ import annotations

from decimal import Decimal

import pytest

from bookkeeping.domain.money import Money


def test_from_yuan_rounds_half_up() -> None:
    assert Money.from_yuan("12.34").cents == 1234
    assert Money.from_yuan("1.005").cents == 101
    assert Money.from_yuan("-12.5").cents == -1250
    assert Money.from_yuan(Decimal("0.1")).cents == 10
    assert Money.from_yuan("¥1,234.56").cents == 123456


def test_float_is_rejected() -> None:
    with pytest.raises(TypeError):
        Money.from_yuan(0.1)
    with pytest.raises(TypeError):
        Money.from_yuan(True)


def test_bool_and_non_int_cents_rejected() -> None:
    with pytest.raises(TypeError):
        Money(True)
    with pytest.raises(TypeError):
        Money("100")


def test_arithmetic_has_no_float_error() -> None:
    total = Money.from_yuan("0.1") + Money.from_yuan("0.2")
    assert total == Money.from_yuan("0.3")
    assert total.format() == "¥0.30"
    assert (Money(1000) - Money(250)).format() == "¥7.50"
    assert (-Money(500)).cents == -500
    assert (Money(333) * 3).cents == 999


def test_total_and_ordering() -> None:
    assert Money.total([Money(100), Money(250), Money(50)]) == Money(400)
    assert Money(100) < Money(200)
    assert Money(200) >= Money(200)
    assert Money.zero().is_zero()


def test_display() -> None:
    assert str(Money(123456)) == "1234.56"
    assert Money(123456).format() == "¥1,234.56"
    assert Money(-123456).format() == "¥-1,234.56"
