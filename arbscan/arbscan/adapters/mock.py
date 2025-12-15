"""Mock adapter for testing and development."""

import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from arbscan.adapters.base import PlatformAdapter
from arbscan.domain.models import Market, Order, OrderBook, Outcome, Platform
from arbscan.domain.money import Money


class MockAdapter(PlatformAdapter):
    """
    Mock adapter that generates fake market data.

    Useful for:
    - Testing the scanning pipeline without real APIs
    - Development without API credentials
    - Deterministic testing (when seeded)
    """

    def __init__(
        self,
        platform: Platform,
        num_markets: int = 10,
        seed: int | None = None,
        price_seed: int | None = None,
    ) -> None:
        """
        Initialize mock adapter.

        Args:
            platform: Platform identifier
            num_markets: Number of mock markets to generate
            seed: Random seed for market structure (markets generated)
            price_seed: Separate seed for prices (allows stable IDs with varying prices)
        """
        super().__init__(platform)
        self.num_markets = num_markets
        self.structure_rng = random.Random(seed)  # For stable market structure
        self.price_rng = random.Random(price_seed if price_seed is not None else seed)
        self._markets: list[Market] | None = None

    async def get_markets(self) -> list[Market]:
        """Generate mock markets."""
        if self._markets is not None:
            return self._markets

        markets: list[Market] = []
        event_topics = [
            "Election 2024",
            "Sports Championship",
            "Economic Indicator",
            "Tech Product Launch",
            "Weather Event",
        ]

        for i in range(self.num_markets):
            event_id = f"event_{i // 2}"  # Two markets per event (YES/NO)
            topic = event_topics[i % len(event_topics)]
            outcome = Outcome.YES if i % 2 == 0 else Outcome.NO

            # Deterministic contract ID: just use index
            # This ensures same mapping works across runs
            contract_id = f"contract_{i}"

            market = Market(
                platform=self.platform,
                market_id=contract_id,  # Use contract_id as market_id for simplicity
                event_id=event_id,
                question=f"Will {topic} #{i//2} happen?",
                outcome=outcome,
                min_tick=Decimal("0.01"),
                close_time=datetime.now(UTC)
                + timedelta(days=self.structure_rng.randint(1, 30)),
                volume_24h=Money(self.structure_rng.uniform(1000, 100000)),
            )
            markets.append(market)

        self._markets = markets
        return markets

    async def get_order_book(self, market: Market) -> OrderBook:
        """
        Generate a mock order book with realistic pricing.

        Creates a reasonable bid-ask spread and depth.
        """
        # Generate a random mid-price between 0.20 and 0.80
        # Use price_rng so prices can vary even with stable market IDs
        mid_price = Decimal(str(self.price_rng.uniform(0.20, 0.80)))
        spread = Decimal(str(self.price_rng.uniform(0.01, 0.05)))

        # Best bid/ask
        best_bid_price = mid_price - spread / 2
        best_ask_price = mid_price + spread / 2

        # Generate order book depth (3-5 levels)
        num_levels = self.price_rng.randint(3, 5)

        bids: list[Order] = []
        asks: list[Order] = []

        for level in range(num_levels):
            # Bids decrease in price as we go down the book
            bid_price = best_bid_price - Decimal(str(level * 0.01))
            bid_price = max(bid_price, Decimal("0.01"))  # Floor at 1 cent
            bid_size = Money(self.price_rng.uniform(100, 5000))
            bids.append(Order(price=Money(bid_price), size=bid_size))

            # Asks increase in price as we go up the book
            ask_price = best_ask_price + Decimal(str(level * 0.01))
            ask_price = min(ask_price, Decimal("0.99"))  # Cap at 99 cents
            ask_size = Money(self.price_rng.uniform(100, 5000))
            asks.append(Order(price=Money(ask_price), size=ask_size))

        return OrderBook(
            market=market,
            bids=bids,
            asks=asks,
            timestamp=datetime.now(UTC),
        )

    async def health_check(self) -> bool:
        """Mock health check always returns True."""
        return True
