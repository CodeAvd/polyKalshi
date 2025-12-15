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
            List of Market objects
        """
        pass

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
