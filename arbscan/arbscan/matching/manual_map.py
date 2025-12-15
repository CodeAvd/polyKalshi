"""Manual event matching using a config file."""

from collections import defaultdict

from arbscan.domain.models import Market


class ManualMatcher:
    """
    Matches markets across platforms using a manual mapping file.

    The mapping file defines which markets represent the same event
    across different platforms.

    Format:
    {
        "event_0": ["mock_a_market_0", "mock_b_market_0"],
        "event_1": ["mock_a_market_2", "mock_b_market_2"],
    }
    """

    def __init__(self, mapping: dict[str, list[str]]) -> None:
        """
        Initialize the matcher.

        Args:
            mapping: Dict mapping event_id -> list of market_ids
        """
        self.mapping = mapping
        # Build reverse index: market_id -> event_id
        self.market_to_event: dict[str, str] = {}
        for event_id, market_ids in mapping.items():
            for market_id in market_ids:
                self.market_to_event[market_id] = event_id

    def group_markets_by_event(self, markets: list[Market]) -> dict[str, list[Market]]:
        """
        Group markets by event_id.

        Args:
            markets: List of markets from all platforms

        Returns:
            Dict mapping event_id -> list of markets for that event
        """
        grouped: dict[str, list[Market]] = defaultdict(list)

        for market in markets:
            # Use the market's own event_id if available, otherwise look up in mapping
            event_id: str | None = market.event_id
            if event_id not in self.mapping:
                # Try to find in reverse mapping
                event_id = self.market_to_event.get(market.market_id)

            if event_id:
                grouped[event_id].append(market)

        return dict(grouped)

    def get_cross_platform_pairs(
        self, markets: list[Market]
    ) -> list[tuple[Market, Market]]:
        """
        Find all pairs of markets on different platforms for the same event.

        Args:
            markets: List of markets from all platforms

        Returns:
            List of (market_a, market_b) tuples representing same event
        """
        grouped = self.group_markets_by_event(markets)
        pairs: list[tuple[Market, Market]] = []

        for _event_id, event_markets in grouped.items():
            # Find all cross-platform pairs with same outcome
            for i, market_a in enumerate(event_markets):
                for market_b in event_markets[i + 1 :]:
                    # Only match if:
                    # 1. Different platforms
                    # 2. Same outcome (YES vs YES or NO vs NO)
                    if (
                        market_a.platform != market_b.platform
                        and market_a.outcome == market_b.outcome
                    ):
                        pairs.append((market_a, market_b))

        return pairs
