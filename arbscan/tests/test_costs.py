"""Tests for cost calculator."""

from arbscan.domain.models import Platform
from arbscan.domain.money import Money
from arbscan.engine.costs import CostCalculator


class TestCostCalculator:
    """Tests for fee calculation."""

    def test_trading_fee_taker(self):
        config = {
            Platform.MOCK_A: {"maker": 0.001, "taker": 0.002},
        }
        calculator = CostCalculator(config)

        notional = Money(1000)
        price = Money("0.50")
        fee = calculator.calculate_trading_fee(
            Platform.MOCK_A, notional, price, is_maker=False
        )

        assert fee.amount == Money(2).amount  # 0.2% of 1000 = 2

    def test_trading_fee_maker(self):
        config = {
            Platform.MOCK_A: {"maker": 0.001, "taker": 0.002},
        }
        calculator = CostCalculator(config)

        notional = Money(1000)
        price = Money("0.50")
        fee = calculator.calculate_trading_fee(
            Platform.MOCK_A, notional, price, is_maker=True
        )

        assert fee.amount == Money(1).amount  # 0.1% of 1000 = 1

    def test_total_cost(self):
        config = {
            Platform.MOCK_A: {"maker": 0.001, "taker": 0.002},
        }
        calculator = CostCalculator(config)

        notional = Money(1000)
        price = Money("0.50")
        slippage = Money(5)
        total = calculator.calculate_total_cost(
            Platform.MOCK_A, notional, price, slippage, is_maker=False
        )

        # Fee (2) + slippage (5) = 7
        assert total.amount == Money(7).amount
