"""Tests for executable pricing and depth analysis."""

from datetime import UTC, datetime
from decimal import Decimal

from arbscan.domain.models import Market, Order, OrderBook, Outcome, Platform
from arbscan.domain.money import Money
from arbscan.engine.pricing import analyze_depth, round_price_conservatively


class TestConservativeRounding:
    """Tests for conservative price rounding."""

    def test_buy_rounds_up(self):
        """Buy prices should round UP (worse for buyer)."""
        price = Money("0.525")  # 52.5 cents
        tick_size = Decimal("0.01")

        result = round_price_conservatively(price, tick_size, "BUY")

        assert result.executable_price == Money("0.53")  # Rounded up
        assert result.slippage_from_rounding > Money.zero()

    def test_sell_rounds_down(self):
        """Sell prices should round DOWN (worse for seller)."""
        price = Money("0.525")  # 52.5 cents
        tick_size = Decimal("0.01")

        result = round_price_conservatively(price, tick_size, "SELL")

        assert result.executable_price == Money("0.52")  # Rounded down
        assert result.slippage_from_rounding < Money.zero()

    def test_already_on_tick(self):
        """Prices already on tick should not change."""
        price = Money("0.50")
        tick_size = Decimal("0.01")

        result_buy = round_price_conservatively(price, tick_size, "BUY")
        result_sell = round_price_conservatively(price, tick_size, "SELL")

        assert result_buy.executable_price == price
        assert result_sell.executable_price == price
        assert result_buy.slippage_from_rounding == Money.zero()


class TestDepthAnalysis:
    """Tests for order book depth analysis."""

    def test_sufficient_depth_single_level(self):
        """Small order that fits in best level."""
        market = Market(
            platform=Platform.MOCK_A,
            market_id="test",
            event_id="event",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime.now(UTC),
        )

        order_book = OrderBook(
            market=market,
            bids=[],
            asks=[
                Order(price=Money("0.50"), size=Money("1000")),
                Order(price=Money("0.51"), size=Money("1000")),
            ],
            timestamp=datetime.now(UTC),
        )

        analysis = analyze_depth(order_book, Money(100), "BUY")

        assert analysis.is_fully_fillable
        assert analysis.max_feasible_size >= Money(100)
        assert analysis.avg_fill_price == Money("0.50")  # Only used first level
        assert analysis.slippage_cost == Money.zero()  # No slippage
        assert analysis.levels_consumed == 1

    def test_walks_multiple_levels(self):
        """Large order that walks the book."""
        market = Market(
            platform=Platform.MOCK_A,
            market_id="test",
            event_id="event",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime.now(UTC),
        )

        order_book = OrderBook(
            market=market,
            bids=[],
            asks=[
                Order(price=Money("0.50"), size=Money("100")),  # $100 @ $0.50
                Order(price=Money("0.52"), size=Money("100")),  # $100 @ $0.52
                Order(price=Money("0.55"), size=Money("100")),  # $100 @ $0.55
            ],
            timestamp=datetime.now(UTC),
        )

        analysis = analyze_depth(order_book, Money(300), "BUY")

        assert analysis.is_fully_fillable
        assert analysis.levels_consumed == 3
        assert analysis.avg_fill_price > Money("0.50")  # Worse than best
        assert analysis.slippage_cost > Money.zero()  # Has slippage

    def test_insufficient_depth(self):
        """Order larger than available liquidity."""
        market = Market(
            platform=Platform.MOCK_A,
            market_id="test",
            event_id="event",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime.now(UTC),
        )

        order_book = OrderBook(
            market=market,
            bids=[],
            asks=[
                Order(price=Money("0.50"), size=Money("100")),
            ],
            timestamp=datetime.now(UTC),
        )

        analysis = analyze_depth(order_book, Money(500), "BUY")

        assert not analysis.is_fully_fillable
        assert analysis.max_feasible_size == Money(100)
        assert analysis.levels_consumed == 1

    def test_max_slippage_constraint(self):
        """Depth analysis respects max slippage constraint."""
        market = Market(
            platform=Platform.MOCK_A,
            market_id="test",
            event_id="event",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime.now(UTC),
        )

        order_book = OrderBook(
            market=market,
            bids=[],
            asks=[
                Order(price=Money("0.50"), size=Money("100")),
                Order(price=Money("0.60"), size=Money("1000")),  # 20% slippage
            ],
            timestamp=datetime.now(UTC),
        )

        # Max 5% slippage (500 bps)
        analysis = analyze_depth(order_book, Money(500), "BUY", max_slippage_bps=500)

        # Should only take first level due to slippage constraint
        assert analysis.max_feasible_size == Money(100)
        assert analysis.levels_consumed == 1
