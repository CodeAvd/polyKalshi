"""Test order book size units to verify contracts interpretation."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from arbscan.domain.models import Contracts, Market, Order, OrderBook, Outcome, Platform
from arbscan.domain.money import Money
from arbscan.engine.pricing import analyze_depth_by_contracts


def test_contracts_type_basic():
    """Test Contracts type basic operations."""
    c1 = Contracts(Decimal("100"))
    c2 = Contracts(Decimal("50"))
    
    # Addition
    result = c1 + c2
    assert result.amount == Decimal("150")
    
    # Subtraction
    result = c1 - c2
    assert result.amount == Decimal("50")
    
    # Multiplication
    result = c1 * 2
    assert result.amount == Decimal("200")
    
    # Division
    result = c1 / 2
    assert result.amount == Decimal("50")
    
    # Comparison
    assert c1 > c2
    assert c2 < c1
    assert c1 == Contracts(Decimal("100"))


def test_order_notional_calculation():
    """Test that Order.notional correctly calculates contracts × price."""
    # Order: 100 contracts at $0.65 per contract
    order = Order(
        price=Money(Decimal("0.65")),
        size=Contracts(Decimal("100"))
    )
    
    # Notional should be 100 × 0.65 = $65
    assert order.notional == Money(Decimal("65.00"))
    
    # Shares should be direct access to size
    assert order.shares == Decimal("100")


def test_order_book_with_contracts():
    """Test order book with Contracts type."""
    market = Market(
        platform=Platform.POLYMARKET,
        market_id="test_token",
        event_id="test_event",
        question="Test question?",
        outcome=Outcome.YES,
        min_tick=Decimal("0.01"),
        close_time=datetime(2025, 12, 31, tzinfo=UTC),
    )
    
    # Create order book with contracts
    bids = [
        Order(price=Money(Decimal("0.60")), size=Contracts(Decimal("1000"))),
        Order(price=Money(Decimal("0.59")), size=Contracts(Decimal("2000"))),
    ]
    
    asks = [
        Order(price=Money(Decimal("0.65")), size=Contracts(Decimal("500"))),
        Order(price=Money(Decimal("0.66")), size=Contracts(Decimal("1500"))),
    ]
    
    book = OrderBook(
        market=market,
        bids=bids,
        asks=asks,
        timestamp=datetime.now(UTC),
    )
    
    # Verify best bid/ask
    assert book.best_bid.price == Money(Decimal("0.60"))
    assert book.best_bid.size == Contracts(Decimal("1000"))
    
    assert book.best_ask.price == Money(Decimal("0.65"))
    assert book.best_ask.size == Contracts(Decimal("500"))


def test_depth_analysis_contracts_interpretation():
    """
    Test that depth analysis correctly interprets size as contracts.
    
    This is the critical test - verifies the fix for #1 false positive cause.
    """
    market = Market(
        platform=Platform.POLYMARKET,
        market_id="test_token",
        event_id="test_event",
        question="Test question?",
        outcome=Outcome.YES,
        min_tick=Decimal("0.01"),
        close_time=datetime(2025, 12, 31, tzinfo=UTC),
    )
    
    # Create order book with known contract sizes
    # Ask 1: 100 contracts at $0.50 → $50 notional
    # Ask 2: 200 contracts at $0.51 → $102 notional
    # Total: 300 contracts, $152 notional
    asks = [
        Order(price=Money(Decimal("0.50")), size=Contracts(Decimal("100"))),
        Order(price=Money(Decimal("0.51")), size=Contracts(Decimal("200"))),
    ]
    
    book = OrderBook(
        market=market,
        bids=[],
        asks=asks,
        timestamp=datetime.now(UTC),
    )
    
    # Test: Try to buy 100 contracts
    depth = analyze_depth_by_contracts(book, 100, "BUY")
    
    # Should fill exactly 100 contracts from first level
    assert depth.shares_filled == Decimal("100")
    assert depth.avg_fill_price == Money(Decimal("0.50"))
    assert depth.levels_consumed == 1
    assert depth.is_fully_fillable is True
    
    # Test: Try to buy 250 contracts
    depth = analyze_depth_by_contracts(book, 250, "BUY")
    
    # Should fill 100 from level 1 + 150 from level 2 = 250 total
    assert depth.shares_filled == Decimal("250")
    
    # Average price: (100 × 0.50 + 150 × 0.51) / 250 = (50 + 76.5) / 250 = 0.506
    expected_avg_price = Decimal("126.5") / Decimal("250")
    assert abs(depth.avg_fill_price.amount - expected_avg_price) < Decimal("0.0001")
    
    assert depth.levels_consumed == 2
    assert depth.is_fully_fillable is True
    
    # Test: Try to buy 400 contracts (more than available)
    depth = analyze_depth_by_contracts(book, 400, "BUY")
    
    # Should only fill 300 contracts (all available)
    assert depth.shares_filled == Decimal("300")
    assert depth.is_fully_fillable is False


def test_depth_analysis_no_division_by_price():
    """
    Verify that we DON'T divide size by price (the old bug).
    
    If we incorrectly divided, we'd get artificially inflated contract counts.
    """
    market = Market(
        platform=Platform.POLYMARKET,
        market_id="test_token",
        event_id="test_event",
        question="Test question?",
        outcome=Outcome.YES,
        min_tick=Decimal("0.01"),
        close_time=datetime(2025, 12, 31, tzinfo=UTC),
    )
    
    # Order with 100 contracts at $0.10
    # OLD BUG: Would interpret as 100 / 0.10 = 1000 contracts (WRONG!)
    # FIXED: Correctly interprets as 100 contracts
    asks = [
        Order(price=Money(Decimal("0.10")), size=Contracts(Decimal("100"))),
    ]
    
    book = OrderBook(
        market=market,
        bids=[],
        asks=asks,
        timestamp=datetime.now(UTC),
    )
    
    # Try to buy 100 contracts
    depth = analyze_depth_by_contracts(book, 100, "BUY")
    
    # Should fill exactly 100 contracts (not 1000!)
    assert depth.shares_filled == Decimal("100")
    assert depth.is_fully_fillable is True
    
    # Try to buy 200 contracts (more than available)
    depth = analyze_depth_by_contracts(book, 200, "BUY")
    
    # Should only fill 100 contracts
    assert depth.shares_filled == Decimal("100")
    assert depth.is_fully_fillable is False  # Could not fill 200


def test_depth_analysis_price_bounds_assertion():
    """Test that price bounds assertions work correctly."""
    market = Market(
        platform=Platform.POLYMARKET,
        market_id="test_token",
        event_id="test_event",
        question="Test question?",
        outcome=Outcome.YES,
        min_tick=Decimal("0.01"),
        close_time=datetime(2025, 12, 31, tzinfo=UTC),
    )
    
    # Invalid order: price > 1
    asks_invalid = [
        Order(price=Money(Decimal("1.10")), size=Contracts(Decimal("100"))),
    ]
    
    book = OrderBook(
        market=market,
        bids=[],
        asks=asks_invalid,
        timestamp=datetime.now(UTC),
    )
    
    # Should raise assertion error
    with pytest.raises(AssertionError, match="Price normalization violation"):
        analyze_depth_by_contracts(book, 100, "BUY")
    
    # Invalid order: price < 0
    asks_invalid = [
        Order(price=Money(Decimal("-0.10")), size=Contracts(Decimal("100"))),
    ]
    
    book = OrderBook(
        market=market,
        bids=[],
        asks=asks_invalid,
        timestamp=datetime.now(UTC),
    )
    
    # Should raise assertion error
    with pytest.raises(AssertionError, match="Price normalization violation"):
        analyze_depth_by_contracts(book, 100, "BUY")


def test_synthetic_book_walk():
    """
    Test walking a synthetic order book with known contracts.
    
    Verify exact fill calculations match expected values.
    """
    market = Market(
        platform=Platform.KALSHI,
        market_id="TEST-TICKER:YES",
        event_id="TEST-TICKER",
        question="Test market",
        outcome=Outcome.YES,
        min_tick=Decimal("0.01"),
        close_time=datetime(2025, 12, 31, tzinfo=UTC),
    )
    
    # Synthetic book:
    # Level 1: 50 contracts @ $0.40 → $20 notional
    # Level 2: 100 contracts @ $0.41 → $41 notional
    # Level 3: 200 contracts @ $0.42 → $84 notional
    # Total: 350 contracts, $145 notional
    asks = [
        Order(price=Money(Decimal("0.40")), size=Contracts(Decimal("50"))),
        Order(price=Money(Decimal("0.41")), size=Contracts(Decimal("100"))),
        Order(price=Money(Decimal("0.42")), size=Contracts(Decimal("200"))),
    ]
    
    book = OrderBook(
        market=market,
        bids=[],
        asks=asks,
        timestamp=datetime.now(UTC),
    )
    
    # Walk 1: Buy 50 contracts (all from level 1)
    depth = analyze_depth_by_contracts(book, 50, "BUY")
    assert depth.shares_filled == Decimal("50")
    assert depth.avg_fill_price == Money(Decimal("0.40"))
    assert depth.levels_consumed == 1
    
    # Walk 2: Buy 150 contracts (50 from L1 + 100 from L2)
    depth = analyze_depth_by_contracts(book, 150, "BUY")
    assert depth.shares_filled == Decimal("150")
    
    # Avg price: (50 × 0.40 + 100 × 0.41) / 150 = (20 + 41) / 150 = 0.406666...
    expected_avg = Decimal("61") / Decimal("150")
    assert abs(depth.avg_fill_price.amount - expected_avg) < Decimal("0.0001")
    assert depth.levels_consumed == 2
    
    # Walk 3: Buy 350 contracts (all levels)
    depth = analyze_depth_by_contracts(book, 350, "BUY")
    assert depth.shares_filled == Decimal("350")
    
    # Avg price: (50 × 0.40 + 100 × 0.41 + 200 × 0.42) / 350
    #          = (20 + 41 + 84) / 350 = 145 / 350 = 0.414285...
    expected_avg = Decimal("145") / Decimal("350")
    assert abs(depth.avg_fill_price.amount - expected_avg) < Decimal("0.0001")
    assert depth.levels_consumed == 3


def test_real_world_polymarket_scenario():
    """
    Test realistic Polymarket scenario with large contract sizes.
    
    Based on real data from verify_orderbook_units.py output.
    """
    market = Market(
        platform=Platform.POLYMARKET,
        market_id="real_token",
        event_id="real_event",
        question="US recession in 2025?",
        outcome=Outcome.YES,
        min_tick=Decimal("0.01"),
        close_time=datetime(2025, 12, 31, tzinfo=UTC),
    )
    
    # Real Polymarket data (from verification script):
    # Ask 1: 1,104,960 contracts @ $0.999 → ~$1,104,000 notional
    # Ask 2: 300,000 contracts @ $0.998 → ~$299,400 notional
    asks = [
        Order(price=Money(Decimal("0.999")), size=Contracts(Decimal("1104960"))),
        Order(price=Money(Decimal("0.998")), size=Contracts(Decimal("300000"))),
    ]
    
    book = OrderBook(
        market=market,
        bids=[],
        asks=asks,
        timestamp=datetime.now(UTC),
    )
    
    # Try to buy 10 contracts (should fill from level 1)
    depth = analyze_depth_by_contracts(book, 10, "BUY")
    assert depth.shares_filled == Decimal("10")
    assert depth.avg_fill_price == Money(Decimal("0.999"))
    assert depth.is_fully_fillable is True
    
    # Try to buy 1,000,000 contracts (should fill from level 1)
    depth = analyze_depth_by_contracts(book, 1000000, "BUY")
    assert depth.shares_filled == Decimal("1000000")
    assert depth.levels_consumed == 1
    assert depth.is_fully_fillable is True
    
    # Try to buy 1,200,000 contracts (needs both levels)
    depth = analyze_depth_by_contracts(book, 1200000, "BUY")
    assert depth.shares_filled == Decimal("1200000")
    assert depth.levels_consumed == 2
