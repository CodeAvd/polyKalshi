"""Tests for opportunity finder."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from arbscan.domain.models import Market, Order, OrderBook, Outcome, Platform
from arbscan.domain.money import Money
from arbscan.engine.costs import CostCalculator
from arbscan.engine.opportunities import OpportunityFinder
from arbscan.engine.slippage import SlippageEstimator


@pytest.fixture
def cost_calculator():
    """Fixture for cost calculator."""
    config = {
        Platform.MOCK_A: {"maker": 0.001, "taker": 0.002},
        Platform.MOCK_B: {"maker": 0.001, "taker": 0.002},
    }
    return CostCalculator(config)


@pytest.fixture
def slippage_estimator():
    """Fixture for slippage estimator."""
    return SlippageEstimator()


@pytest.fixture
def opportunity_finder(cost_calculator, slippage_estimator):
    """Fixture for opportunity finder."""
    return OpportunityFinder(
        cost_calculator=cost_calculator,
        slippage_estimator=slippage_estimator,
        min_edge_pct=0.01,  # 1%
        default_position_size=1000.0,
    )


class TestOpportunityFinder:
    """Tests for opportunity detection."""

    def test_no_opportunity_same_price(self, opportunity_finder):
        """No opportunity when prices are the same."""
        market_a = Market(
            platform=Platform.MOCK_A,
            market_id="market_a",
            event_id="event_1",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime.now(UTC),
        )

        market_b = Market(
            platform=Platform.MOCK_B,
            market_id="market_b",
            event_id="event_1",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime.now(UTC),
        )

        # Same prices on both platforms
        book_a = OrderBook(
            market=market_a,
            bids=[Order(price=Money("0.49"), size=Money("5000"))],
            asks=[Order(price=Money("0.51"), size=Money("5000"))],
            timestamp=datetime.now(UTC),
        )

        book_b = OrderBook(
            market=market_b,
            bids=[Order(price=Money("0.49"), size=Money("5000"))],
            asks=[Order(price=Money("0.51"), size=Money("5000"))],
            timestamp=datetime.now(UTC),
        )

        opp = opportunity_finder.find_opportunity(market_a, market_b, book_a, book_b)

        # No profitable opportunity (edge too small after costs)
        assert opp is None

    def test_opportunity_price_difference(self, opportunity_finder):
        """Find opportunity when there's a price difference."""
        market_a = Market(
            platform=Platform.MOCK_A,
            market_id="market_a",
            event_id="event_1",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime.now(UTC),
        )

        market_b = Market(
            platform=Platform.MOCK_B,
            market_id="market_b",
            event_id="event_1",
            question="Test?",
            outcome=Outcome.YES,
            min_tick=Decimal("0.01"),
            close_time=datetime.now(UTC),
        )

        # Market A: cheaper (buy here)
        book_a = OrderBook(
            market=market_a,
            bids=[Order(price=Money("0.40"), size=Money("5000"))],
            asks=[Order(price=Money("0.42"), size=Money("5000"))],
            timestamp=datetime.now(UTC),
        )

        # Market B: more expensive (sell here)
        book_b = OrderBook(
            market=market_b,
            bids=[Order(price=Money("0.58"), size=Money("5000"))],
            asks=[Order(price=Money("0.60"), size=Money("5000"))],
            timestamp=datetime.now(UTC),
        )

        opp = opportunity_finder.find_opportunity(market_a, market_b, book_a, book_b)

        # Should find profitable opportunity
        assert opp is not None
        assert opp.net_edge > Money(0)
        assert opp.is_profitable
