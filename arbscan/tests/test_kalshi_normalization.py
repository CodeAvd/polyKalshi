"""Test Kalshi price normalization (cents → dollars, ask derivation)."""

import pytest
from decimal import Decimal
from datetime import datetime, UTC
from unittest.mock import AsyncMock, patch, MagicMock

from arbscan.adapters.kalshi import KalshiAdapter
from arbscan.domain.models import Market, Outcome, Platform
from arbscan.domain.money import Money


@pytest.fixture
def kalshi_adapter():
    """Create KalshiAdapter instance."""
    return KalshiAdapter()


@pytest.fixture
def sample_yes_market():
    """Sample YES market."""
    return Market(
        platform=Platform.KALSHI,
        market_id="INXD-24DEC16:YES",
        event_id="INXD-24DEC16",
        question="Will S&P 500 close above 4000?",
        outcome=Outcome.YES,
        min_tick=Decimal("0.01"),
        close_time=datetime(2024, 12, 16, 21, 0, 0, tzinfo=UTC),
        volume_24h=Money(5000),
    )


@pytest.fixture
def sample_no_market():
    """Sample NO market."""
    return Market(
        platform=Platform.KALSHI,
        market_id="INXD-24DEC16:NO",
        event_id="INXD-24DEC16",
        question="Will S&P 500 close above 4000?",
        outcome=Outcome.NO,
        min_tick=Decimal("0.01"),
        close_time=datetime(2024, 12, 16, 21, 0, 0, tzinfo=UTC),
        volume_24h=Money(5000),
    )


def create_mock_response(data: dict) -> MagicMock:
    """Create a mock httpx Response object."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = data
    return mock_resp


@pytest.mark.asyncio
async def test_kalshi_cents_to_dollars_conversion_yes_market(
    kalshi_adapter, sample_yes_market
):
    """
    Test that Kalshi prices are correctly converted from cents to dollars.
    
    Kalshi API returns prices in cents [0, 100].
    We must convert to dollars [0, 1.00].
    """
    # Mock Kalshi API response (prices in CENTS)
    mock_response = {
        "orderbook": {
            "yes": [
                {"price": 52, "size": 100},  # 52 cents = $0.52
                {"price": 51, "size": 200},  # 51 cents = $0.51
            ],
            "no": [
                {"price": 45, "size": 150},  # 45 cents = $0.45
                {"price": 44, "size": 300},  # 44 cents = $0.44
            ],
        }
    }

    with patch.object(kalshi_adapter, "_request_with_retry") as mock_request:
        mock_request.return_value = create_mock_response(mock_response)

        order_book = await kalshi_adapter.get_order_book(sample_yes_market)

        # Verify bids (YES bids converted from cents to dollars)
        assert len(order_book.bids) == 2
        assert order_book.bids[0].price == Money("0.52")  # 52 cents → $0.52
        assert order_book.bids[1].price == Money("0.51")  # 51 cents → $0.51

        # Verify asks (derived from NO bids: ask(YES) = 1 - bid(NO))
        assert len(order_book.asks) == 2
        assert order_book.asks[0].price == Money("0.55")  # 1.00 - 0.45 = $0.55
        assert order_book.asks[1].price == Money("0.56")  # 1.00 - 0.44 = $0.56

        # Verify sizes (should be in dollar notional)
        assert order_book.bids[0].size == Money(100)
        assert order_book.asks[0].size == Money(150)


@pytest.mark.asyncio
async def test_kalshi_cents_to_dollars_conversion_no_market(
    kalshi_adapter, sample_no_market
):
    """
    Test Kalshi NO market: cents → dollars and ask derivation.
    
    For NO markets:
    - Bids are NO bids (direct, converted from cents)
    - Asks derived from YES bids: ask(NO) = 1 - bid(YES)
    """
    # Mock Kalshi API response (prices in CENTS)
    mock_response = {
        "orderbook": {
            "yes": [
                {"price": 52, "size": 100},  # 52 cents = $0.52
                {"price": 51, "size": 200},  # 51 cents = $0.51
            ],
            "no": [
                {"price": 45, "size": 150},  # 45 cents = $0.45
                {"price": 44, "size": 300},  # 44 cents = $0.44
            ],
        }
    }

    with patch.object(kalshi_adapter, "_request_with_retry") as mock_request:
        mock_request.return_value = create_mock_response(mock_response)

        order_book = await kalshi_adapter.get_order_book(sample_no_market)

        # Verify bids (NO bids converted from cents to dollars)
        assert len(order_book.bids) == 2
        assert order_book.bids[0].price == Money("0.45")  # 45 cents → $0.45
        assert order_book.bids[1].price == Money("0.44")  # 44 cents → $0.44

        # Verify asks (derived from YES bids: ask(NO) = 1 - bid(YES))
        assert len(order_book.asks) == 2
        assert order_book.asks[0].price == Money("0.48")  # 1.00 - 0.52 = $0.48
        assert order_book.asks[1].price == Money("0.49")  # 1.00 - 0.51 = $0.49

        # Verify sizes
        assert order_book.bids[0].size == Money(150)
        assert order_book.asks[0].size == Money(100)


@pytest.mark.asyncio
async def test_kalshi_ask_derivation_formula_yes(kalshi_adapter, sample_yes_market):
    """
    Test the specific formula: ask(YES) = 1.00 - bid(NO)
    
    This is the critical normalization rule for Kalshi.
    """
    mock_response = {
        "orderbook": {
            "yes": [{"price": 60, "size": 100}],  # YES bid: 60 cents
            "no": [{"price": 38, "size": 100}],  # NO bid: 38 cents
        }
    }

    with patch.object(kalshi_adapter, "_request_with_retry") as mock_request:
        mock_request.return_value = create_mock_response(mock_response)

        order_book = await kalshi_adapter.get_order_book(sample_yes_market)

        # YES bid: 60 cents → $0.60
        assert order_book.best_bid.price == Money("0.60")

        # YES ask: 1.00 - (38 cents / 100) = 1.00 - 0.38 = $0.62
        assert order_book.best_ask.price == Money("0.62")

        # Verify no-arbitrage condition: bid < ask
        assert order_book.best_bid.price < order_book.best_ask.price


@pytest.mark.asyncio
async def test_kalshi_ask_derivation_formula_no(kalshi_adapter, sample_no_market):
    """
    Test the specific formula: ask(NO) = 1.00 - bid(YES)
    
    This is the critical normalization rule for Kalshi.
    """
    mock_response = {
        "orderbook": {
            "yes": [{"price": 60, "size": 100}],  # YES bid: 60 cents
            "no": [{"price": 38, "size": 100}],  # NO bid: 38 cents
        }
    }

    with patch.object(kalshi_adapter, "_request_with_retry") as mock_request:
        mock_request.return_value = create_mock_response(mock_response)

        order_book = await kalshi_adapter.get_order_book(sample_no_market)

        # NO bid: 38 cents → $0.38
        assert order_book.best_bid.price == Money("0.38")

        # NO ask: 1.00 - (60 cents / 100) = 1.00 - 0.60 = $0.40
        assert order_book.best_ask.price == Money("0.40")

        # Verify no-arbitrage condition: bid < ask
        assert order_book.best_bid.price < order_book.best_ask.price


@pytest.mark.asyncio
async def test_kalshi_prices_in_valid_range(kalshi_adapter, sample_yes_market):
    """
    Test that all prices are in valid [0, 1] dollar range.
    
    This is the critical normalization check.
    """
    mock_response = {
        "orderbook": {
            "yes": [
                {"price": 1, "size": 100},  # Edge case: 1 cent
                {"price": 99, "size": 200},  # Edge case: 99 cents
            ],
            "no": [
                {"price": 1, "size": 150},
                {"price": 99, "size": 300},
            ],
        }
    }

    with patch.object(kalshi_adapter, "_request_with_retry") as mock_request:
        mock_request.return_value = create_mock_response(mock_response)

        order_book = await kalshi_adapter.get_order_book(sample_yes_market)

        # Check all prices are in [0, 1] range
        for bid in order_book.bids:
            assert Decimal("0") <= bid.price.amount <= Decimal("1")

        for ask in order_book.asks:
            assert Decimal("0") <= ask.price.amount <= Decimal("1")


@pytest.mark.asyncio
async def test_kalshi_list_format_prices(kalshi_adapter, sample_yes_market):
    """
    Test handling of alternative Kalshi response format: [price, size]
    
    Kalshi might return prices as lists instead of dicts.
    """
    mock_response = {
        "orderbook": {
            "yes": [
                [52, 100],  # [price_cents, size]
                [51, 200],
            ],
            "no": [
                [45, 150],
                [44, 300],
            ],
        }
    }

    with patch.object(kalshi_adapter, "_request_with_retry") as mock_request:
        mock_request.return_value = create_mock_response(mock_response)

        order_book = await kalshi_adapter.get_order_book(sample_yes_market)

        # Verify conversion still works
        assert order_book.bids[0].price == Money("0.52")
        assert order_book.asks[0].price == Money("0.55")  # 1.00 - 0.45


@pytest.mark.asyncio
async def test_kalshi_consistency_check(kalshi_adapter, sample_yes_market, sample_no_market):
    """
    Test that YES and NO prices are consistent (sum to ~1.00).
    
    In an efficient market:
    bid(YES) + bid(NO) ≈ 1.00
    ask(YES) + ask(NO) ≈ 1.00
    
    Our derived asks should maintain this property.
    """
    mock_response = {
        "orderbook": {
            "yes": [{"price": 52, "size": 100}],  # YES bid: $0.52
            "no": [{"price": 48, "size": 100}],  # NO bid: $0.48
        }
    }

    with patch.object(kalshi_adapter, "_request_with_retry") as mock_request:
        mock_request.return_value = create_mock_response(mock_response)

        yes_book = await kalshi_adapter.get_order_book(sample_yes_market)
        no_book = await kalshi_adapter.get_order_book(sample_no_market)

        # Check consistency: bid(YES) + bid(NO) = 1.00
        yes_bid = yes_book.best_bid.price.amount
        no_bid = no_book.best_bid.price.amount
        assert yes_bid + no_bid == Decimal("1.00")

        # Check consistency: ask(YES) + ask(NO) = 1.00
        yes_ask = yes_book.best_ask.price.amount
        no_ask = no_book.best_ask.price.amount
        assert yes_ask + no_ask == Decimal("1.00")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
