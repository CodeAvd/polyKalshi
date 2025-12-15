"""Integration tests for fee calculation in opportunity detection."""

from datetime import UTC, datetime
from decimal import Decimal

from arbscan.domain.models import Market, Order, OrderBook, Outcome, Platform
from arbscan.domain.money import Money
from arbscan.engine.costs import CostCalculator
from arbscan.engine.opportunities_v2 import OpportunityFinderV2


class TestFeesIntegration:
    """Test that fees are correctly calculated and applied in opportunity detection."""

    def test_polymarket_default_no_fees(self):
        """Test Polymarket with default (no fees) configuration."""
        # Setup: Polymarket with default fees (zero)
        fee_config = {
            Platform.POLYMARKET: {
                "trading_fee_rate": 0.0,
                "operational_cost_per_trade": 0.0,
            }
        }
        cost_calc = CostCalculator(fee_config)
        finder = OpportunityFinderV2(cost_calc, min_edge_pct=0.01)

        # Create markets
        market_a = Market(
            platform=Platform.POLYMARKET,
            market_id="poly_yes",
            event_id="event_1",
            question="Will it rain?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime(2025, 12, 31, tzinfo=UTC),
        )
        market_b = Market(
            platform=Platform.POLYMARKET,
            market_id="poly_no",
            event_id="event_1",
            question="Will it rain?",
            outcome=Outcome.NO,
            min_tick=Decimal("0.01"),
            close_time=datetime(2025, 12, 31, tzinfo=UTC),
        )

        # Create order books with profitable spread
        book_a = OrderBook(
            market=market_a,
            bids=[Order(Money("0.45"), Money(1000))],
            asks=[Order(Money("0.50"), Money(1000))],  # Buy YES at $0.50
            timestamp=datetime.now(UTC),
        )
        book_b = OrderBook(
            market=market_b,
            bids=[Order(Money("0.60"), Money(1000))],  # Sell to bid at $0.60
            asks=[Order(Money("0.65"), Money(1000))],
            timestamp=datetime.now(UTC),
        )

        # Find opportunity
        opp = finder.find_opportunity(market_a, market_b, book_a, book_b)

        assert opp is not None
        assert opp.total_fee_cost.amount == Decimal("0")  # No fees
        assert opp.net_edge > Money.zero()  # Should be profitable

    def test_polymarket_with_operational_costs(self):
        """Test Polymarket with operational costs (gas, transfers)."""
        # Setup: Polymarket with $0.50 operational cost per trade
        fee_config = {
            Platform.POLYMARKET: {
                "trading_fee_rate": 0.0,
                "operational_cost_per_trade": 0.50,  # $0.50 per trade
            }
        }
        cost_calc = CostCalculator(fee_config)
        finder = OpportunityFinderV2(cost_calc, min_edge_pct=0.01)

        # Create markets
        market_a = Market(
            platform=Platform.POLYMARKET,
            market_id="poly_yes",
            event_id="event_1",
            question="Will it rain?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime(2025, 12, 31, tzinfo=UTC),
        )
        market_b = Market(
            platform=Platform.POLYMARKET,
            market_id="poly_no",
            event_id="event_1",
            question="Will it rain?",
            outcome=Outcome.NO,
            min_tick=Decimal("0.01"),
            close_time=datetime(2025, 12, 31, tzinfo=UTC),
        )

        # Create order books
        book_a = OrderBook(
            market=market_a,
            bids=[Order(Money("0.45"), Money(1000))],
            asks=[Order(Money("0.50"), Money(1000))],
            timestamp=datetime.now(UTC),
        )
        book_b = OrderBook(
            market=market_b,
            bids=[Order(Money("0.60"), Money(1000))],
            asks=[Order(Money("0.65"), Money(1000))],
            timestamp=datetime.now(UTC),
        )

        # Find opportunity
        opp = finder.find_opportunity(market_a, market_b, book_a, book_b)

        assert opp is not None
        # Each leg has $0.50 operational cost
        assert opp.leg_a.fee_cost.amount == Decimal("0.50")
        assert opp.leg_b.fee_cost.amount == Decimal("0.50")
        assert opp.total_fee_cost.amount == Decimal("1.00")  # Total $1.00

        # Net edge should be reduced by $1.00 compared to zero-fee case
        gross_edge = opp.gross_edge
        net_edge = opp.net_edge
        assert gross_edge - net_edge >= Money("1.00")  # At least $1 in costs

    def test_kalshi_formula_based_fees(self):
        """Test Kalshi with formula-based fees."""
        # Setup: Kalshi uses formula-based fees (no config needed)
        fee_config = {Platform.KALSHI: {}}
        cost_calc = CostCalculator(fee_config)
        finder = OpportunityFinderV2(cost_calc, min_edge_pct=0.01)

        # Create Kalshi markets
        market_a = Market(
            platform=Platform.KALSHI,
            market_id="RAIN-25JAN01:YES",
            event_id="RAIN-25JAN01",
            question="Will it rain?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime(2025, 1, 1, tzinfo=UTC),
        )
        market_b = Market(
            platform=Platform.KALSHI,
            market_id="RAIN-25JAN01:NO",
            event_id="RAIN-25JAN01",
            question="Will it rain?",
            outcome=Outcome.NO,
            min_tick=Decimal("0.01"),
            close_time=datetime(2025, 1, 1, tzinfo=UTC),
        )

        # Create order books with profitable spread
        # Position size = $1000
        # At P = 0.50, notional = $1000
        # Taker fee = 0.07 × 1000 × 0.50 = $35
        book_a = OrderBook(
            market=market_a,
            bids=[Order(Money("0.40"), Money(5000))],
            asks=[Order(Money("0.50"), Money(5000))],  # Buy YES at $0.50
            timestamp=datetime.now(UTC),
        )
        book_b = OrderBook(
            market=market_b,
            bids=[Order(Money("0.60"), Money(5000))],  # Sell to bid at $0.60
            asks=[Order(Money("0.70"), Money(5000))],
            timestamp=datetime.now(UTC),
        )

        # Find opportunity
        opp = finder.find_opportunity(market_a, market_b, book_a, book_b)

        assert opp is not None
        # Fee calculation (taker):
        # Buy leg: notional ≈ $1000, P = 0.50
        # fee = 0.07 × 1000 × 0.50 = $35
        assert opp.leg_a.fee_cost.amount == Decimal("35.00")

        # Sell leg: notional ≈ $1000, P = 0.60
        # fee = 0.07 × 1000 × 0.40 = $28, rounded up = $28.01 (due to ceiling)
        assert opp.leg_b.fee_cost.amount == Decimal("28.01")

        # Total fees
        assert opp.total_fee_cost.amount == Decimal("63.01")

        # Verify net_edge = gross_edge - total_costs
        expected_net = opp.gross_edge - opp.total_costs
        assert opp.net_edge.amount == expected_net.amount

    def test_kalshi_fees_vary_with_price(self):
        """Test that Kalshi fees vary with price according to formula."""
        fee_config = {Platform.KALSHI: {}}
        cost_calc = CostCalculator(fee_config)

        # Test at different prices
        # Fee = 0.07 × notional × (1 - P)
        notional = Money(1000)

        # At P = 0.10: fee = 0.07 × 1000 × 0.90 = $63
        fee_low = cost_calc.calculate_trading_fee(
            Platform.KALSHI,
            notional,
            Money("0.10"),
            is_maker=False,
            product_ticker="TEST-25JAN01",
        )
        assert fee_low.amount == Decimal("63.00")

        # At P = 0.50: fee = 0.07 × 1000 × 0.50 = $35
        fee_mid = cost_calc.calculate_trading_fee(
            Platform.KALSHI,
            notional,
            Money("0.50"),
            is_maker=False,
            product_ticker="TEST-25JAN01",
        )
        assert fee_mid.amount == Decimal("35.00")

        # At P = 0.90: fee = 0.07 × 1000 × 0.10 = $7
        fee_high = cost_calc.calculate_trading_fee(
            Platform.KALSHI,
            notional,
            Money("0.90"),
            is_maker=False,
            product_ticker="TEST-25JAN01",
        )
        assert fee_high.amount == Decimal("7.00")

        # Fees should be highest at extreme prices (more contracts)
        assert fee_low > fee_mid > fee_high

    def test_cross_platform_fees(self):
        """Test opportunity with different fee structures across platforms."""
        # Setup: Polymarket vs Kalshi
        fee_config = {
            Platform.POLYMARKET: {
                "trading_fee_rate": 0.0,
                "operational_cost_per_trade": 0.25,
            },
            Platform.KALSHI: {},
        }
        cost_calc = CostCalculator(fee_config)
        finder = OpportunityFinderV2(cost_calc, min_edge_pct=0.01)

        # Polymarket market
        market_poly = Market(
            platform=Platform.POLYMARKET,
            market_id="poly_yes",
            event_id="event_cross",
            question="Will it rain?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime(2025, 12, 31, tzinfo=UTC),
        )

        # Kalshi market
        market_kalshi = Market(
            platform=Platform.KALSHI,
            market_id="RAIN-25JAN01:NO",
            event_id="RAIN-25JAN01",
            question="Will it rain?",
            outcome=Outcome.NO,
            min_tick=Decimal("0.01"),
            close_time=datetime(2025, 1, 1, tzinfo=UTC),
        )

        # Create order books
        book_poly = OrderBook(
            market=market_poly,
            bids=[Order(Money("0.40"), Money(5000))],
            asks=[Order(Money("0.45"), Money(5000))],
            timestamp=datetime.now(UTC),
        )
        book_kalshi = OrderBook(
            market=market_kalshi,
            bids=[Order(Money("0.60"), Money(5000))],
            asks=[Order(Money("0.70"), Money(5000))],
            timestamp=datetime.now(UTC),
        )

        # Find opportunity
        opp = finder.find_opportunity(market_poly, market_kalshi, book_poly, book_kalshi)

        assert opp is not None

        # Polymarket leg: $0.25 operational cost only
        assert opp.leg_a.fee_cost.amount == Decimal("0.25")

        # Kalshi leg: formula-based fee
        # At P ≈ 0.60, notional ≈ $1000: fee = 0.07 × 1000 × 0.40 = $28, rounded up = $28.01
        assert opp.leg_b.fee_cost.amount == Decimal("28.01")

        # Total fees = $0.25 + $28.01 = $28.26
        assert opp.total_fee_cost.amount == Decimal("28.26")

        # Verify net_edge accounts for all costs
        assert opp.net_edge == opp.gross_edge - opp.total_costs

    def test_fees_kill_marginal_opportunity(self):
        """Test that fees can turn a marginal opportunity unprofitable."""
        # Setup: High fees on both platforms
        fee_config = {
            Platform.POLYMARKET: {
                "trading_fee_rate": 0.05,  # 5% trading fee
                "operational_cost_per_trade": 1.0,  # $1 operational cost
            },
            Platform.KALSHI: {},  # Standard formula fees
        }
        cost_calc = CostCalculator(fee_config)
        finder = OpportunityFinderV2(cost_calc, min_edge_pct=0.01)

        # Create markets with small spread
        market_a = Market(
            platform=Platform.POLYMARKET,
            market_id="poly_yes",
            event_id="event_1",
            question="Will it rain?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime(2025, 12, 31, tzinfo=UTC),
        )
        market_b = Market(
            platform=Platform.KALSHI,
            market_id="RAIN-25JAN01:NO",
            event_id="RAIN-25JAN01",
            question="Will it rain?",
            outcome=Outcome.NO,
            min_tick=Decimal("0.01"),
            close_time=datetime(2025, 1, 1, tzinfo=UTC),
        )

        # Small spread: only $0.03 difference
        book_a = OrderBook(
            market=market_a,
            bids=[Order(Money("0.48"), Money(5000))],
            asks=[Order(Money("0.49"), Money(5000))],
            timestamp=datetime.now(UTC),
        )
        book_b = OrderBook(
            market=market_b,
            bids=[Order(Money("0.52"), Money(5000))],
            asks=[Order(Money("0.53"), Money(5000))],
            timestamp=datetime.now(UTC),
        )

        # Find opportunity - should be None or unprofitable
        opp = finder.find_opportunity(market_a, market_b, book_a, book_b)

        # With high fees, this marginal opportunity should not pass the threshold
        if opp is not None:
            # If it returns an opportunity, verify fees ate into the edge
            assert opp.total_fee_cost > Money.zero()
            assert opp.net_edge < opp.gross_edge
            # Net edge percentage should be very low (< 1%)
            assert opp.net_edge_pct.value < Decimal("0.01")
