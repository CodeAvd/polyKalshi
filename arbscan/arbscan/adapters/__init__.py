"""Platform adapters for fetching market data."""

from arbscan.adapters.base import PlatformAdapter
from arbscan.adapters.mock import MockAdapter

__all__ = ["PlatformAdapter", "MockAdapter"]
