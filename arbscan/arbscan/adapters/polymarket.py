"""Polymarket adapter (read-only)."""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import httpx

from arbscan.adapters.base import PlatformAdapter
from arbscan.domain.models import Contracts, Market, Order, OrderBook, Outcome, Platform
from arbscan.domain.money import Money
from arbscan.observability.log import get_logger

logger = get_logger(__name__)


class PolymarketAdapter(PlatformAdapter):
    """
    Polymarket adapter for fetching market data.

    Read-only implementation:
    - Fetches markets via REST API
    - Gets order book data
    - Handles rate limits and errors
    - No trading/execution

    API Docs: https://docs.polymarket.com
    """

    BASE_URL = "https://clob.polymarket.com"
    GAMMA_API = "https://gamma-api.polymarket.com"

    def __init__(
        self,
        platform: Platform = Platform.POLYMARKET,
        timeout: float = 10.0,
        max_retries: int = 3,
    ) -> None:
        """
        Initialize Polymarket adapter.

        Args:
            platform: Platform identifier (default: POLYMARKET)
            timeout: Request timeout in seconds
            max_retries: Max retry attempts for failed requests
        """
        super().__init__(platform)
        self.timeout = timeout
        self.max_retries = max_retries
        self.client = httpx.AsyncClient(timeout=timeout)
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
        Fetch active markets from Polymarket.

        Returns:
            List of Market objects
        """
        if self._markets_cache:
            return self._markets_cache

        try:
            # Get markets from Gamma API
            response = await self._request_with_retry(
                "GET",
                f"{self.GAMMA_API}/markets",
                params={"closed": "false", "limit": 500},
            )

            data = response.json()
            markets: list[Market] = []

            for market_data in data:
                try:
                    # Parse market data
                    condition_id = market_data.get("conditionId") or market_data.get("condition_id")
                    question = market_data.get("question", "Unknown")
                    
                    # NEW API FORMAT: clobTokenIds is a JSON string array
                    # Format: ["YES_TOKEN_ID", "NO_TOKEN_ID"]
                    clob_token_ids_str = market_data.get("clobTokenIds", "[]")
                    try:
                        import json as json_lib
                        token_ids = json_lib.loads(clob_token_ids_str)
                    except Exception:
                        token_ids = []
                    
                    # Skip if we don't have exactly 2 tokens (YES/NO)
                    if len(token_ids) != 2:
                        logger.debug(
                            "market_skipped_invalid_tokens",
                            question=question,
                            token_count=len(token_ids),
                        )
                        continue
                    
                    # Parse outcomes - typically ["Yes", "No"] format
                    outcomes_str = market_data.get("outcomes", "[]")
                    try:
                        import json as json_lib
                        outcome_labels = json_lib.loads(outcomes_str)
                    except Exception:
                        outcome_labels = ["Yes", "No"]  # Default

                    # Parse close time
                    end_date_iso = market_data.get("endDate") or market_data.get("end_date_iso")
                    if end_date_iso:
                        close_time = datetime.fromisoformat(
                            end_date_iso.replace("Z", "+00:00")
                        )
                    else:
                        # Default to far future
                        close_time = datetime(2099, 1, 1, tzinfo=UTC)

                    # Create YES market
                    market_yes = Market(
                        platform=self.platform,
                        market_id=token_ids[0],  # YES token ID
                        event_id=condition_id or token_ids[0],
                        question=question,
                        outcome=Outcome.YES,
                        min_tick=Decimal("0.01"),  # Polymarket uses 1 cent ticks
                        close_time=close_time,
                        volume_24h=Money(
                            market_data.get("volume24hr", 0)
                        ),
                    )
                    markets.append(market_yes)
                    
                    # Create NO market
                    market_no = Market(
                        platform=self.platform,
                        market_id=token_ids[1],  # NO token ID
                        event_id=condition_id or token_ids[0],
                        question=question,
                        outcome=Outcome.NO,
                        min_tick=Decimal("0.01"),
                        close_time=close_time,
                        volume_24h=Money(
                            market_data.get("volume24hr", 0)
                        ),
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
            logger.info("polymarket_markets_fetched", count=len(markets))
            return markets

        except Exception as e:
            logger.error("polymarket_fetch_failed", error=str(e), exc_info=True)
            return []

    async def get_order_book(self, market: Market) -> OrderBook:
        """
        Fetch order book for a specific market.

        Args:
            market: Market to fetch order book for

        Returns:
            OrderBook with bids and asks
        """
        try:
            # Get order book from CLOB API
            response = await self._request_with_retry(
                "GET",
                f"{self.BASE_URL}/book",
                params={"token_id": market.market_id},
            )

            data = response.json()

            # Parse bids (buy orders)
            # NOTE: Polymarket API returns size as NUMBER OF CONTRACTS
            bids: list[Order] = []
            for bid_data in data.get("bids", []):
                price = Money(Decimal(bid_data.get("price", "0")))
                size = Contracts(Decimal(bid_data.get("size", "0")))
                bids.append(Order(price=price, size=size))

            # Parse asks (sell orders)
            # NOTE: Polymarket API returns size as NUMBER OF CONTRACTS
            asks: list[Order] = []
            for ask_data in data.get("asks", []):
                price = Money(Decimal(ask_data.get("price", "0")))
                size = Contracts(Decimal(ask_data.get("size", "0")))
                asks.append(Order(price=price, size=size))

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
                "polymarket_orderbook_failed",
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

    async def get_order_books_batch(self, markets: list[Market]) -> dict[str, OrderBook]:
        """
        Fetch order books for multiple markets in a single batch request.

        This is MUCH faster than calling get_order_book() individually for 10-50+ markets.
        Uses Polymarket's POST /books endpoint which accepts multiple token IDs.

        Args:
            markets: List of markets to fetch order books for

        Returns:
            Dict mapping market_id -> OrderBook
        """
        if not markets:
            return {}

        # Extract token IDs from markets
        token_ids = [market.market_id for market in markets]
        
        # Create a lookup map for markets by token ID
        markets_by_token_id = {market.market_id: market for market in markets}
        
        try:
            # POST /books with array of token IDs
            response = await self._request_with_retry(
                "POST",
                f"{self.BASE_URL}/books",
                json={"token_ids": token_ids},
            )

            data = response.json()
            order_books: dict[str, OrderBook] = {}
            timestamp = datetime.now(UTC)

            # Response format: array of book objects
            # Each book has: {"token_id": "...", "bids": [...], "asks": [...]}
            for book_data in data:
                token_id = book_data.get("token_id")
                if not token_id or token_id not in markets_by_token_id:
                    continue

                market = markets_by_token_id[token_id]

                # Parse bids
                # NOTE: Polymarket API returns size as NUMBER OF CONTRACTS
                bids: list[Order] = []
                for bid_data in book_data.get("bids", []):
                    price = Money(Decimal(bid_data.get("price", "0")))
                    size = Contracts(Decimal(bid_data.get("size", "0")))
                    bids.append(Order(price=price, size=size))

                # Parse asks
                # NOTE: Polymarket API returns size as NUMBER OF CONTRACTS
                asks: list[Order] = []
                for ask_data in book_data.get("asks", []):
                    price = Money(Decimal(ask_data.get("price", "0")))
                    size = Contracts(Decimal(ask_data.get("size", "0")))
                    asks.append(Order(price=price, size=size))

                # Sort
                bids.sort(key=lambda x: x.price.amount, reverse=True)
                asks.sort(key=lambda x: x.price.amount)

                order_books[token_id] = OrderBook(
                    market=market,
                    bids=bids,
                    asks=asks,
                    timestamp=timestamp,
                )

            # For any markets that didn't return data, create empty order books
            for market in markets:
                if market.market_id not in order_books:
                    order_books[market.market_id] = OrderBook(
                        market=market,
                        bids=[],
                        asks=[],
                        timestamp=timestamp,
                    )
                    logger.warning(
                        "polymarket_batch_missing_book",
                        market_id=market.market_id,
                        msg="Market not in batch response",
                    )

            logger.info(
                "polymarket_batch_books_fetched",
                requested=len(markets),
                received=len(order_books),
            )
            return order_books

        except Exception as e:
            logger.error(
                "polymarket_batch_books_failed",
                error=str(e),
                market_count=len(markets),
                exc_info=True,
            )
            # Fall back to empty order books on error
            timestamp = datetime.now(UTC)
            return {
                market.market_id: OrderBook(
                    market=market,
                    bids=[],
                    asks=[],
                    timestamp=timestamp,
                )
                for market in markets
            }

    async def health_check(self) -> bool:
        """
        Check if Polymarket API is accessible.

        Returns:
            True if healthy, False otherwise
        """
        try:
            response = await self._request_with_retry(
                "GET",
                f"{self.GAMMA_API}/markets",
                params={"limit": 1},
            )
            return response.status_code == 200
        except Exception:
            return False

    async def close(self) -> None:
        """Close the HTTP client."""
        await self.client.aclose()
