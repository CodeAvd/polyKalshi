"""Tests for slippage estimator."""

from datetime import UTC, datetime
from decimal import Decimal

from arbscan.domain.models import Market, Order, OrderBook, Outcome, Platform
from arbscan.domain.money import Money
from arbscan.engine.slippage import SlippageEstimator


class TestSlippageEstimator:
    """Tests for slippage estimation."""

    def test_no_slippage_small_order(self):
        """Small order that fits in best level should have no slippage."""
        market = Market(
            platform=Platform.MOCK_A,
            market_id="test_1",
            event_id="event_1",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime.now(UTC),
        )

        order_book = OrderBook(
            market=market,
            bids=[Order(price=Money("0.50"), size=Money("1000"))],
            asks=[Order(price=Money("0.52"), size=Money("1000"))],
            timestamp=datetime.now(UTC),
        )

        estimator = SlippageEstimator()

        # Buy $100 (fits entirely in first level)
        avg_price, slippage = estimator.estimate_execution(
            order_book, Money(100), "BUY"
        )

        # Should execute at ask price with no slippage
        assert avg_price.amount == Money("0.52").amount
        assert slippage.amount == Money(0).amount

    def test_slippage_large_order(self):
        """Large order that walks the book should have slippage."""
        market = Market(
            platform=Platform.MOCK_A,
            market_id="test_1",
            event_id="event_1",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime.now(UTC),
        )

        order_book = OrderBook(
            market=market,
            bids=[],
            asks=[
                Order(price=Money("0.50"), size=Money("100")),  # $100 at $0.50
                Order(price=Money("0.52"), size=Money("100")),  # $100 at $0.52
                Order(price=Money("0.55"), size=Money("100")),  # $100 at $0.55
            ],
            timestamp=datetime.now(UTC),
        )

        estimator = SlippageEstimator()

        # Buy $300 (needs all three levels)
        avg_price, slippage = estimator.estimate_execution(
            order_book, Money(300), "BUY"
        )

        # Average price should be > 0.50 (best ask)
        assert avg_price > Money("0.50")

        # Should have positive slippage
        assert slippage > Money(0)
