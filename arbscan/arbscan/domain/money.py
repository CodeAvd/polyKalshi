"""Money and percentage types for financial calculations."""

from __future__ import annotations

from decimal import Decimal


class Money:
    """
    Represents a monetary amount with precise decimal arithmetic.

    All calculations use Decimal to avoid floating-point errors.
    """

    def __init__(self, amount: Decimal | float | int | str) -> None:
        """
        Initialize a Money instance.

        Args:
            amount: The monetary amount (converted to Decimal)
        """
        self.amount = Decimal(str(amount))

    def __add__(self, other: Money) -> Money:
        return Money(self.amount + other.amount)

    def __sub__(self, other: Money) -> Money:
        return Money(self.amount - other.amount)

    def __mul__(self, scalar: Decimal | float | int) -> Money:
        return Money(self.amount * Decimal(str(scalar)))

    def __truediv__(self, scalar: Decimal | float | int) -> Money:
        return Money(self.amount / Decimal(str(scalar)))

    def __neg__(self) -> Money:
        return Money(-self.amount)

    def __abs__(self) -> Money:
        return Money(abs(self.amount))

    def __lt__(self, other: Money) -> bool:
        return self.amount < other.amount

    def __le__(self, other: Money) -> bool:
        return self.amount <= other.amount

    def __gt__(self, other: Money) -> bool:
        return self.amount > other.amount

    def __ge__(self, other: Money) -> bool:
        return self.amount >= other.amount

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return False
        return self.amount == other.amount

    def __repr__(self) -> str:
        return f"Money({self.amount})"

    def __str__(self) -> str:
        return f"${self.amount:.2f}"

    def __float__(self) -> float:
        return float(self.amount)

    @classmethod
    def zero(cls) -> Money:
        """Return a Money instance representing zero."""
        return cls(Decimal("0"))

    def quantize(self, tick_size: Decimal) -> Money:
        """
        Round to nearest tick size.

        Args:
            tick_size: Minimum price increment (e.g., 0.01 for cents)

        Returns:
            Money rounded to tick_size
        """
        return Money((self.amount / tick_size).quantize(Decimal("1")) * tick_size)


class Percentage:
    """
    Represents a percentage value (stored as decimal, e.g., 0.01 = 1%).
    """

    def __init__(self, value: Decimal | float | int | str) -> None:
        """
        Initialize a Percentage.

        Args:
            value: Percentage as decimal (0.01 = 1%)
        """
        self.value = Decimal(str(value))

    def apply_to(self, money: Money) -> Money:
        """
        Apply this percentage to a Money amount.

        Args:
            money: Amount to apply percentage to

        Returns:
            Result of money * percentage
        """
        return Money(money.amount * self.value)

    def __repr__(self) -> str:
        return f"Percentage({self.value})"

    def __str__(self) -> str:
        return f"{self.value * 100:.2f}%"

    def __float__(self) -> float:
        return float(self.value)

    @classmethod
    def from_basis_points(cls, bps: int) -> Percentage:
        """Create percentage from basis points (1 bps = 0.01%)."""
        return cls(Decimal(bps) / Decimal("10000"))

    @classmethod
    def from_percent(cls, percent: float | int | str) -> Percentage:
        """Create percentage from percent value (e.g., 1.5 = 1.5%)."""
        return cls(Decimal(str(percent)) / Decimal("100"))
