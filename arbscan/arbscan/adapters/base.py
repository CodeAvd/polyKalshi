"""Base interface for platform adapters."""

from abc import ABC, abstractmethod

from arbscan.domain.models import Market, OrderBook, Platform


class PlatformAdapter(ABC):
    """
    Abstract base class for platform adapters.

    Each adapter is responsible for:
    - Fetching market data from a specific platform
    - Converting platform-specific data to our domain models
    - Handling authentication and rate limits
    """

    def __init__(self, platform: Platform) -> None:
        """
        Initialize the adapter.

        Args:
            platform: The platform this adapter represents
        """
        self.platform = platform

    @abstractmethod
    async def get_markets(self) -> list[Market]:
        """
        Fetch all available markets from the platform.

        Returns:
            List of Market objects with stable market_id fields
        """
        pass

    def get_stable_market_id(self, market: Market) -> str:
        """
        Get stable market ID for use in mappings.

        This should be deterministic and stable across runs.
        Format: "venue:contract_id:outcome"

        Args:
            market: Market object

        Returns:
            Stable market identifier string
        """
        # Default implementation uses market_id directly
        # But adapters can override for custom formats
        return f"{self.platform.value}:{market.market_id}:{market.outcome.value}"

    @abstractmethod
    async def get_order_book(self, market: Market) -> OrderBook:
        """
        Fetch the order book for a specific market.

        Args:
            market: The market to fetch order book for

        Returns:
            OrderBook with current bids and asks
        """
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """
        Check if the platform adapter is working.

        Returns:
            True if healthy, False otherwise
        """
        pass
