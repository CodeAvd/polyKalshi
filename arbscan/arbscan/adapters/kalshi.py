"""Kalshi adapter (read-only)."""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import httpx

from arbscan.adapters.base import PlatformAdapter
from arbscan.domain.models import Contracts, Market, Order, OrderBook, Outcome, Platform
from arbscan.domain.money import Money
from arbscan.observability.log import get_logger

logger = get_logger(__name__)


class KalshiAdapter(PlatformAdapter):
    """
    Kalshi adapter for fetching market data.

    Read-only implementation:
    - Fetches markets via REST API (no auth required)
    - Gets order book data (publicly available)
    - Normalizes YES/NO outcomes
    - No trading/execution

    API Docs: https://trading-api.readme.io/reference/getting-started
    """

    BASE_URL = "https://api.elections.kalshi.com/trade-api/v2"

    def __init__(
        self,
        platform: Platform = Platform.KALSHI,
        timeout: float = 10.0,
        max_retries: int = 3,
    ) -> None:
        """
        Initialize Kalshi adapter.

        Args:
            platform: Platform identifier (default: KALSHI)
            timeout: Request timeout in seconds
            max_retries: Max retry attempts for failed requests
        """
        super().__init__(platform)
        self.timeout = timeout
        self.max_retries = max_retries
        self.client = httpx.AsyncClient(
            timeout=timeout,
            headers={"Accept": "application/json"},
        )
        self._markets_cache: list[Market] | None = None

    async def _request_with_retry(
        self, method: str, url: str, **kwargs
    ) -> httpx.Response:
        """
        Make HTTP request with retry logic.

        Args:
            method: HTTP method (GET, POST, etc.)
            url: URL to request
            **kwargs: Additional httpx request parameters

        Returns:
            httpx.Response

        Raises:
            Exception: If all retries fail
        """
        last_exception = None

        for attempt in range(self.max_retries):
            try:
                response = await self.client.request(method, url, **kwargs)
                response.raise_for_status()
                return response

            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:  # Rate limit
                    # Exponential backoff
                    wait_time = 2**attempt
                    logger.warning(
                        "rate_limit_hit",
                        attempt=attempt + 1,
                        wait=wait_time,
                        url=url,
                    )
                    await asyncio.sleep(wait_time)
                    last_exception = e
                else:
                    raise

            except (httpx.TimeoutException, httpx.NetworkError) as e:
                logger.warning(
                    "request_failed",
                    attempt=attempt + 1,
                    error=str(e),
                    url=url,
                )
                await asyncio.sleep(1)
                last_exception = e

        # All retries failed
        raise last_exception or Exception("Request failed after all retries")

    async def get_markets(self) -> list[Market]:
        """
        Fetch active markets from Kalshi.

        Returns:
            List of Market objects (both YES and NO for each market)
        """
        if self._markets_cache:
            return self._markets_cache

        try:
            # Get markets from Kalshi API
            response = await self._request_with_retry(
                "GET",
                f"{self.BASE_URL}/markets",
                params={"status": "open", "limit": 500},
            )

            data = response.json()
            markets: list[Market] = []

            # Kalshi returns a list of markets
            for market_data in data.get("markets", []):
                try:
                    ticker = market_data.get("ticker")
                    title = market_data.get("title", "Unknown")

                    # Parse close time
                    close_time_str = market_data.get("close_time")
                    if close_time_str:
                        # Kalshi uses ISO format
                        close_time = datetime.fromisoformat(
                            close_time_str.replace("Z", "+00:00")
                        )
                    else:
                        close_time = datetime(2099, 1, 1, tzinfo=UTC)

                    # Get volume (if available)
                    volume_24h = Money(market_data.get("volume_24h", 0))

                    # Kalshi has YES/NO markets
                    # We create TWO Market entries: one for YES, one for NO
                    # This matches our internal model where each outcome is a separate market

                    # YES market
                    market_yes = Market(
                        platform=self.platform,
                        market_id=f"{ticker}:YES",  # Unique ID per outcome
                        event_id=ticker,  # Shared event ID
                        question=title,
                        outcome=Outcome.YES,
                        min_tick=Decimal("0.01"),  # Kalshi uses 1 cent ticks
                        close_time=close_time,
                        volume_24h=volume_24h,
                    )
                    markets.append(market_yes)

                    # NO market
                    market_no = Market(
                        platform=self.platform,
                        market_id=f"{ticker}:NO",
                        event_id=ticker,
                        question=title,
                        outcome=Outcome.NO,
                        min_tick=Decimal("0.01"),
                        close_time=close_time,
                        volume_24h=volume_24h,
                    )
                    markets.append(market_no)

                except Exception as e:
                    logger.warning(
                        "market_parse_error",
                        error=str(e),
                        market_data=market_data,
                    )
                    continue

            self._markets_cache = markets
            logger.info("kalshi_markets_fetched", count=len(markets))
            return markets

        except Exception as e:
            logger.error("kalshi_fetch_failed", error=str(e), exc_info=True)
            return []

    def _parse_kalshi_price(self, data: dict | list) -> Decimal:
        """
        Parse Kalshi price with fallback for legacy and new formats.
        
        Kalshi is rolling out two formats:
        1. NEW: price_dollars (fixed-point decimal in dollars [0, 1])
        2. LEGACY: price (integer cents [0, 100])
        
        Args:
            data: Dict with price_dollars/price or list [price, size]
        
        Returns:
            Price in dollars [0, 1]
        """
        if isinstance(data, dict):
            # Prefer new format (price_dollars) if present
            if "price_dollars" in data:
                return Decimal(str(data["price_dollars"]))
            
            # Fallback to legacy format (price in cents)
            price_cents = Decimal(str(data.get("price", 0)))
            return price_cents / Decimal("100")
        else:
            # List format: [price, size] (legacy cents)
            price_cents = Decimal(str(data[0]))
            return price_cents / Decimal("100")

    async def get_order_book(self, market: Market) -> OrderBook:
        """
        Fetch order book for a specific market.

        Args:
            market: Market to fetch order book for

        Returns:
            OrderBook with bids and asks
        """
        try:
            # Extract ticker from market_id (format: "TICKER:YES" or "TICKER:NO")
            ticker = market.event_id

            # Get order book from Kalshi API (public endpoint, no auth needed)
            response = await self._request_with_retry(
                "GET",
                f"{self.BASE_URL}/markets/{ticker}/orderbook",
            )

            data = response.json()
            orderbook_data = data.get("orderbook", {})

            # Kalshi returns separate YES and NO order books
            # CRITICAL: Kalshi supports two price formats:
            #   - NEW: price_dollars (fixed-point decimal [0, 1])
            #   - LEGACY: price (integer cents [0, 100])
            # We prefer price_dollars if present, else convert price/100
            if market.outcome == Outcome.YES:
                yes_data = orderbook_data.get("yes", [])
                no_data = orderbook_data.get("no", [])

                # For YES market:
                # - Bids are YES bids (people buying YES)
                # - Asks derived from NO bids: ask(YES) = 1 - bid(NO)
                # NOTE: Kalshi API returns size as NUMBER OF CONTRACTS (confirmed by docs)
                bids: list[Order] = []
                for bid_data in yes_data:
                    price_dollars = self._parse_kalshi_price(bid_data)
                    
                    # Parse size (number of contracts)
                    if isinstance(bid_data, dict):
                        size = Contracts(Decimal(str(bid_data.get("size", 0))))
                    else:
                        size = Contracts(Decimal(str(bid_data[1])))
                    
                    bids.append(Order(price=Money(price_dollars), size=size))

                asks: list[Order] = []
                # Kalshi returns bids only. Derive YES asks from NO bids.
                # Formula: ask(YES) = 1.00 - bid(NO)
                for ask_data in no_data:
                    no_bid_dollars = self._parse_kalshi_price(ask_data)
                    
                    # Parse size (number of contracts)
                    if isinstance(ask_data, dict):
                        size = Contracts(Decimal(str(ask_data.get("size", 0))))
                    else:
                        size = Contracts(Decimal(str(ask_data[1])))
                    
                    # Derive YES ask from NO bid
                    yes_ask_dollars = Decimal("1.00") - no_bid_dollars
                    asks.append(Order(price=Money(yes_ask_dollars), size=size))

            else:  # Outcome.NO
                # For NO market:
                # - Bids are NO bids (people buying NO)
                # - Asks derived from YES bids: ask(NO) = 1 - bid(YES)
                # NOTE: Kalshi API returns size as NUMBER OF CONTRACTS (confirmed by docs)
                no_data = orderbook_data.get("no", [])
                yes_data = orderbook_data.get("yes", [])

                bids: list[Order] = []
                for bid_data in no_data:
                    price_dollars = self._parse_kalshi_price(bid_data)
                    
                    # Parse size (number of contracts)
                    if isinstance(bid_data, dict):
                        size = Contracts(Decimal(str(bid_data.get("size", 0))))
                    else:
                        size = Contracts(Decimal(str(bid_data[1])))
                    
                    bids.append(Order(price=Money(price_dollars), size=size))

                asks: list[Order] = []
                # Kalshi returns bids only. Derive NO asks from YES bids.
                # Formula: ask(NO) = 1.00 - bid(YES)
                for ask_data in yes_data:
                    yes_bid_dollars = self._parse_kalshi_price(ask_data)
                    
                    # Parse size (number of contracts)
                    if isinstance(ask_data, dict):
                        size = Contracts(Decimal(str(ask_data.get("size", 0))))
                    else:
                        size = Contracts(Decimal(str(ask_data[1])))
                    
                    # Derive NO ask from YES bid
                    no_ask_dollars = Decimal("1.00") - yes_bid_dollars
                    asks.append(Order(price=Money(no_ask_dollars), size=size))

            # Sort (bids high to low, asks low to high)
            bids.sort(key=lambda x: x.price.amount, reverse=True)
            asks.sort(key=lambda x: x.price.amount)

            return OrderBook(
                market=market,
                bids=bids,
                asks=asks,
                timestamp=datetime.now(UTC),
            )

        except Exception as e:
            logger.error(
                "kalshi_orderbook_failed",
                market_id=market.market_id,
                error=str(e),
            )
            # Return empty order book on error
            return OrderBook(
                market=market,
                bids=[],
                asks=[],
                timestamp=datetime.now(UTC),
            )

    async def health_check(self) -> bool:
        """
        Check if Kalshi API is accessible.

        Returns:
            True if healthy, False otherwise
        """
        try:
            response = await self._request_with_retry(
                "GET",
                f"{self.BASE_URL}/markets",
                params={"limit": 1},
            )
            return response.status_code == 200
        except Exception:
            return False

    async def close(self) -> None:
        """Close the HTTP client."""
        await self.client.aclose()
