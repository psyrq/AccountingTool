"""金额值对象。

核心约定：内部一律用「分」为单位的 `int` 存储金额，绝不使用 `float`。
浮点数的二进制表示会让 0.1 + 0.2 != 0.3，记账软件一旦出现分位误差就再也对不上账。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
_NO_CENT = Decimal(1)


def _to_decimal(value: str | int | Decimal) -> Decimal:
    """把用户输入安全地转成 Decimal；显式拒绝 float。"""
    if isinstance(value, bool):
        raise TypeError("金额不接受 bool")
    if isinstance(value, float):
        raise TypeError("金额请传字符串、int 或 Decimal，不要传 float（会产生二进制误差）")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str):
        text = value.strip().replace(",", "").replace("¥", "").replace("￥", "")
        if not text:
            raise ValueError("金额不能为空")
        try:
            return Decimal(text)
        except ArithmeticError as exc:  # Decimal 的非法输入
            raise ValueError(f"无法解析的金额：{value!r}") from exc
    raise TypeError(f"不支持的金额类型：{type(value).__name__}")


@dataclass(frozen=True, order=True, slots=True)
class Money:
    """以「分」为单位的金额，支持加减、取负、按整数/Decimal 缩放。"""

    cents: int

    def __post_init__(self) -> None:
        if isinstance(self.cents, bool) or not isinstance(self.cents, int):
            raise TypeError("Money.cents 必须是以「分」为单位的 int")

    # ---------- 构造 ----------
    @classmethod
    def zero(cls) -> Money:
        return cls(0)

    @classmethod
    def from_cents(cls, cents: int) -> Money:
        return cls(cents)

    @classmethod
    def from_yuan(cls, value: str | int | Decimal) -> Money:
        """从「元」构造，四舍五入到分。"""
        amount = _to_decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)
        return cls(int((amount / CENT).to_integral_value(rounding=ROUND_HALF_UP)))

    # ---------- 转换 ----------
    def to_yuan(self) -> Decimal:
        return (Decimal(self.cents) * CENT).quantize(CENT)

    def __str__(self) -> str:
        return f"{self.to_yuan():.2f}"

    def format(self, symbol: str = "¥") -> str:
        """展示用格式，例如 ¥1,234.56。"""
        return f"{symbol}{self.to_yuan():,.2f}"

    # ---------- 运算 ----------
    def __add__(self, other: Money) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        return Money(self.cents + other.cents)

    def __sub__(self, other: Money) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        return Money(self.cents - other.cents)

    def __neg__(self) -> Money:
        return Money(-self.cents)

    def __mul__(self, factor: int) -> Money:
        if isinstance(factor, bool) or not isinstance(factor, int):
            raise TypeError("Money 只支持乘以 int")
        return Money(self.cents * factor)

    __rmul__ = __mul__

    @staticmethod
    def total(items: Iterable[Money]) -> Money:
        return Money(sum(item.cents for item in items))

    def is_zero(self) -> bool:
        return self.cents == 0
