from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True, order=True)
class Money:
    """Immutable VNĐ integer money value object (NUMERIC(14,0), 0 VNĐ rounding drift)."""

    amount: int

    def __post_init__(self) -> None:
        if not isinstance(self.amount, int) or isinstance(self.amount, bool):
            raise ValueError("Số tiền VNĐ phải là số nguyên.")
        if self.amount < 0:
            raise ValueError("Số tiền VNĐ không được âm.")

    @classmethod
    def from_decimal(cls, value: Decimal | float | str) -> "Money":
        rounded = Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return cls(int(rounded))

    def __add__(self, other: "Money") -> "Money":
        return Money(self.amount + other.amount)

    def __sub__(self, other: "Money") -> "Money":
        if self.amount < other.amount:
            raise ValueError("Số tiền sau khi trừ không được âm.")
        return Money(self.amount - other.amount)

    def multiply(self, factor: Decimal | int | float) -> "Money":
        return Money.from_decimal(Decimal(self.amount) * Decimal(str(factor)))
