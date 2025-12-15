"""Tests for fee models."""

from decimal import Decimal

import pytest

from arbscan.domain.models import Platform
from arbscan.domain.money import Money
from arbscan.engine.fees import (
    FeeModelFactory,
    KalshiFeeModel,
    PercentageFeeModel,
    PolymarketFeeModel,
)


class TestPercentageFeeModel:
    """Tests for percentage-based fee model."""

    def test_taker_fee(self):
        """Test taker fee calculation."""
        model = PercentageFeeModel(maker_rate=0.001, taker_rate=0.002)

        notional = Money(1000)
        price = Money("0.50")
        fee = model.calculate_fee(notional, price, is_maker=False)

        # 0.2% of $1000 = $2
        assert fee.amount == Decimal("2.00")

    def test_maker_fee(self):
        """Test maker fee calculation."""
        model = PercentageFeeModel(maker_rate=0.001, taker_rate=0.002)

        notional = Money(1000)
        price = Money("0.50")
        fee = model.calculate_fee(notional, price, is_maker=True)

        # 0.1% of $1000 = $1
        assert fee.amount == Decimal("1.00")


class TestPolymarketFeeModel:
    """Tests for Polymarket fee model."""

    def test_default_no_fees(self):
        """Test that default Polymarket has no fees."""
        model = PolymarketFeeModel()

        notional = Money(1000)
        price = Money("0.50")
        fee = model.calculate_fee(notional, price)

        assert fee.amount == Decimal("0")

    def test_custom_trading_fee_rate(self):
        """Test Polymarket with custom trading fee rate."""
        model = PolymarketFeeModel(trading_fee_rate=0.02)  # 2% trading fee

        notional = Money(1000)
        price = Money("0.50")
        fee = model.calculate_fee(notional, price)

        # 2% of $1000 = $20
        assert fee.amount == Decimal("20.00")

    def test_operational_cost(self):
        """Test Polymarket with operational costs (gas, transfers)."""
        model = PolymarketFeeModel(
            trading_fee_rate=0.0,  # No trading fee
            operational_cost_per_trade=0.50,  # $0.50 gas per trade
        )

        notional = Money(1000)
        price = Money("0.50")
        fee = model.calculate_fee(notional, price)

        # Only operational cost: $0.50
        assert fee.amount == Decimal("0.50")

    def test_combined_fees(self):
        """Test Polymarket with both trading fee and operational cost."""
        model = PolymarketFeeModel(
            trading_fee_rate=0.01,  # 1% trading fee
            operational_cost_per_trade=0.25,  # $0.25 operational cost
        )

        notional = Money(1000)
        price = Money("0.50")
        fee = model.calculate_fee(notional, price)

        # 1% of $1000 = $10 + $0.25 = $10.25
        assert fee.amount == Decimal("10.25")


class TestKalshiFeeModel:
    """Tests for Kalshi formula-based fee model."""

    def test_round_up_to_cent(self):
        """Test rounding up to nearest cent."""
        model = KalshiFeeModel()

        assert model._round_up_to_cent(Decimal("1.234")) == Decimal("1.24")
        assert model._round_up_to_cent(Decimal("1.231")) == Decimal("1.24")
        assert model._round_up_to_cent(Decimal("1.20")) == Decimal("1.20")
        assert model._round_up_to_cent(Decimal("0.001")) == Decimal("0.01")

    def test_taker_fee_standard_product(self):
        """
        Test Kalshi taker fee for standard product.

        Formula: fee = round_up(0.07 × C × P × (1 - P))

        Example: 100 contracts at $0.50
        - C = 100
        - P = 0.50
        - fee = round_up(0.07 × 100 × 0.50 × 0.50)
        - fee = round_up(1.75) = $1.75
        """
        model = KalshiFeeModel()

        # 100 contracts at $0.50 each = $50 notional
        notional = Money(50)
        price = Money("0.50")

        fee = model.calculate_fee(notional, price, is_maker=False)

        # Expected: 0.07 × 50 × 0.50 = 1.75
        assert fee.amount == Decimal("1.75")

    def test_maker_fee_standard_product(self):
        """
        Test Kalshi maker fee for standard product.

        Formula: fee = round_up(0.0175 × C × P × (1 - P))

        Example: 100 contracts at $0.50
        - fee = round_up(0.0175 × 100 × 0.50 × 0.50)
        - fee = round_up(0.4375) = $0.44
        """
        model = KalshiFeeModel()

        notional = Money(50)
        price = Money("0.50")

        fee = model.calculate_fee(notional, price, is_maker=True)

        # Expected: 0.0175 × 50 × 0.50 = 0.4375, rounded up = 0.44
        assert fee.amount == Decimal("0.44")

    def test_taker_fee_special_product(self):
        """
        Test Kalshi taker fee for special product (INX, NASDAQ100).

        Formula: fee = round_up(0.035 × C × P × (1 - P))

        Example: 100 contracts at $0.50, INX ticker
        - fee = round_up(0.035 × 100 × 0.50 × 0.50)
        - fee = round_up(0.875) = $0.88
        """
        model = KalshiFeeModel()

        notional = Money(50)
        price = Money("0.50")

        fee = model.calculate_fee(
            notional, price, is_maker=False, product_ticker="INXD-24JAN01"
        )

        # Expected: 0.035 × 50 × 0.50 = 0.875, rounded up = 0.88
        assert fee.amount == Decimal("0.88")

    def test_maker_fee_special_product(self):
        """Test Kalshi maker fee for special product."""
        model = KalshiFeeModel()

        notional = Money(50)
        price = Money("0.50")

        fee = model.calculate_fee(
            notional, price, is_maker=True, product_ticker="NASDAQ100-24JAN01"
        )

        # Expected: 0.00875 × 50 × 0.50 = 0.21875, rounded up = 0.22
        assert fee.amount == Decimal("0.22")

    def test_fee_at_different_prices(self):
        """
        Test that fee varies with price according to formula.

        Fee = coef × C × P × (1 - P), where notional = C × P
        So fee = coef × (notional / P) × P × (1 - P) = coef × notional × (1 - P)

        For notional = $100:
        - At P = 0.10: C = 100/0.10 = 1000, fee = 0.07 × 1000 × 0.10 × 0.90 = 6.3
        - At P = 0.50: C = 100/0.50 = 200, fee = 0.07 × 200 × 0.50 × 0.50 = 3.5
        - At P = 0.90: C = 100/0.90 = 111.11, fee = 0.07 × 111.11 × 0.90 × 0.10 = 0.7
        """
        model = KalshiFeeModel()
        notional = Money(100)

        # At P = 0.10: 0.07 × 100 × 0.90 = 6.3
        fee_10 = model.calculate_fee(notional, Money("0.10"), is_maker=False)
        assert fee_10.amount == Decimal("6.30")

        # At P = 0.50: 0.07 × 100 × 0.50 = 3.5
        fee_50 = model.calculate_fee(notional, Money("0.50"), is_maker=False)
        assert fee_50.amount == Decimal("3.50")

        # At P = 0.90: 0.07 × 100 × 0.10 = 0.7
        fee_90 = model.calculate_fee(notional, Money("0.90"), is_maker=False)
        assert fee_90.amount == Decimal("0.70")

        # Fee should decrease as price approaches extremes
        assert fee_50 > fee_90
        assert fee_10 > fee_50  # Higher fee at low prices due to more contracts

    def test_fee_at_extreme_prices(self):
        """Test fees at extreme prices (near 0 and 1)."""
        model = KalshiFeeModel()
        notional = Money(1000)

        # At P = 0.01: 0.07 × 1000 × 0.99 = 69.3
        fee_low = model.calculate_fee(notional, Money("0.01"), is_maker=False)
        assert fee_low.amount == Decimal("69.30")

        # At P = 0.99: 0.07 × 1000 × 0.01 = 0.7
        fee_high = model.calculate_fee(notional, Money("0.99"), is_maker=False)
        assert fee_high.amount == Decimal("0.70")

    def test_zero_price(self):
        """Test that zero price returns zero fee."""
        model = KalshiFeeModel()

        fee = model.calculate_fee(Money(1000), Money("0.00"), is_maker=False)
        assert fee.amount == Decimal("0")


class TestFeeModelFactory:
    """Tests for fee model factory."""

    def test_create_polymarket_model(self):
        """Test factory creates correct Polymarket model."""
        model = FeeModelFactory.create_fee_model(Platform.POLYMARKET)
        assert isinstance(model, PolymarketFeeModel)

        # Test with custom config
        model_custom = FeeModelFactory.create_fee_model(
            Platform.POLYMARKET,
            {
                "trading_fee_rate": 0.02,
                "operational_cost_per_trade": 0.10,
            },
        )
        fee = model_custom.calculate_fee(Money(100), Money("0.50"))
        # 2% of $100 + $0.10 = $2.10
        assert fee.amount == Decimal("2.10")

    def test_create_kalshi_model(self):
        """Test factory creates correct Kalshi model."""
        model = FeeModelFactory.create_fee_model(Platform.KALSHI)
        assert isinstance(model, KalshiFeeModel)

    def test_create_mock_model(self):
        """Test factory creates percentage model for mock platforms."""
        config = {"maker": 0.001, "taker": 0.002}
        model = FeeModelFactory.create_fee_model(Platform.MOCK_A, config)
        assert isinstance(model, PercentageFeeModel)

        fee = model.calculate_fee(Money(1000), Money("0.50"), is_maker=False)
        assert fee.amount == Decimal("2.00")  # 0.2% of 1000
