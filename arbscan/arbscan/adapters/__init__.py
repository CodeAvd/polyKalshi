"""Platform adapters for fetching market data."""

from arbscan.adapters.base import PlatformAdapter
from arbscan.adapters.mock import MockAdapter
from arbscan.adapters.polymarket import PolymarketAdapter

__all__ = ["PlatformAdapter", "MockAdapter", "PolymarketAdapter"]
