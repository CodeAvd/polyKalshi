"""Tests for Money and Percentage types."""

from decimal import Decimal

from arbscan.domain.money import Money, Percentage


class TestMoney:
    """Tests for Money class."""

    def test_creation(self):
        m1 = Money(100)
        m2 = Money("100.50")
        m3 = Money(Decimal("100.50"))

        assert m1.amount == Decimal("100")
        assert m2.amount == Decimal("100.50")
        assert m3.amount == Decimal("100.50")

    def test_addition(self):
        m1 = Money(100)
        m2 = Money(50)
        result = m1 + m2

        assert result.amount == Decimal("150")

    def test_subtraction(self):
        m1 = Money(100)
        m2 = Money(30)
        result = m1 - m2

        assert result.amount == Decimal("70")

    def test_multiplication(self):
        m = Money(100)
        result = m * 2

        assert result.amount == Decimal("200")

    def test_division(self):
        m = Money(100)
        result = m / 4

        assert result.amount == Decimal("25")

    def test_comparison(self):
        m1 = Money(100)
        m2 = Money(50)
        m3 = Money(100)

        assert m1 > m2
        assert m2 < m1
        assert m1 == m3
        assert m1 >= m3
        assert m2 <= m1

    def test_quantize(self):
        m = Money("10.567")
        result = m.quantize(Decimal("0.01"))

        assert result.amount == Decimal("10.57")


class TestPercentage:
    """Tests for Percentage class."""

    def test_from_basis_points(self):
        pct = Percentage.from_basis_points(100)  # 100 bps = 1%
        assert pct.value == Decimal("0.01")

    def test_from_percent(self):
        pct = Percentage.from_percent(2.5)  # 2.5%
        assert pct.value == Decimal("0.025")

    def test_apply_to(self):
        pct = Percentage.from_percent(10)  # 10%
        money = Money(1000)
        result = pct.apply_to(money)

        assert result.amount == Decimal("100")
