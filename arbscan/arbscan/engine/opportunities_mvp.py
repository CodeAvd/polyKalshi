"""MVP opportunity finder with exact specification match.

MVP Definition: For each mapped event, evaluate both hedge directions
and flag opportunities where edge_net is between 1% and 5%.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from arbscan.domain.models import Market, OrderBook, Outcome
from arbscan.domain.money import Money, Percentage
from arbscan.engine.costs import CostCalculator
from arbscan.engine.pricing import analyze_depth, round_price_conservatively
from arbscan.observability.log import get_logger

logger = get_logger(__name__)


@dataclass
class MVPOpportunity:
    """
    MVP opportunity with exact edge calculation.

    Formula: edge_net = 1 - (p1_exec + p2_exec + fees + slippage + rounding)

    Where:
    - p1_exec: executable price for leg 1 (from asks, depth-aware)
    - p2_exec: executable price for leg 2 (from asks, depth-aware)
    - fees: total trading fees both legs
    - slippage: total slippage both legs
    - rounding: total conservative rounding both legs
    """

    # Event identification
    event_id: str
    timestamp: datetime

    # Hedge direction
    leg_1_venue: str
    leg_1_market_id: str
    leg_1_outcome: Outcome
    leg_1_price_exec: Money

    leg_2_venue: str
    leg_2_market_id: str
    leg_2_outcome: Outcome
    leg_2_price_exec: Money

    # Cost breakdown
    total_fees: Money
    total_slippage: Money
    total_rounding: Money

    # Edge calculation (MVP formula)
    edge_net: Money  # 1 - (p1 + p2 + fees + slippage + rounding)
    edge_net_pct: Percentage

    # Liquidity metrics
    actual_size: Money  # Achievable notional per leg
    target_size: Money  # Desired notional per leg
    is_fully_fillable: bool

    # Market validity
    leg_1_close_time: datetime
    leg_2_close_time: datetime
    earliest_close: datetime
    time_to_close_hours: float

    def passes_mvp_filters(
        self,
        min_edge_pct: float = 0.01,
        max_edge_pct: float = 0.05,
        min_time_to_close_hours: float = 1.0,
        min_liquidity_ratio: float = 0.8,
    ) -> bool:
        """
        Check if opportunity passes all MVP filters.

        Args:
            min_edge_pct: Minimum edge (default: 1%)
            max_edge_pct: Maximum edge (default: 5%)
            min_time_to_close_hours: Minimum hours until close
            min_liquidity_ratio: Minimum actual/target size ratio

        Returns:
            True if passes all filters
        """
        # Edge must be in range [min, max]
        edge_value = float(self.edge_net_pct.value)
        if not (min_edge_pct <= edge_value <= max_edge_pct):
            return False

        # Sufficient liquidity
        if self.target_size.amount > 0:
            liquidity_ratio = self.actual_size.amount / self.target_size.amount
            if liquidity_ratio < min_liquidity_ratio:
                return False

        # Time to close check
        if self.time_to_close_hours < min_time_to_close_hours:
            return False

        return True

    def to_dict(self) -> dict:
        """Convert to dictionary for output/storage."""
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp.isoformat(),
            "hedge": {
                "leg_1": {
                    "venue": self.leg_1_venue,
                    "market_id": self.leg_1_market_id,
                    "outcome": self.leg_1_outcome.value,
                    "price_exec": str(self.leg_1_price_exec),
                    "close_time": self.leg_1_close_time.isoformat(),
                },
                "leg_2": {
                    "venue": self.leg_2_venue,
                    "market_id": self.leg_2_market_id,
                    "outcome": self.leg_2_outcome.value,
                    "price_exec": str(self.leg_2_price_exec),
                    "close_time": self.leg_2_close_time.isoformat(),
                },
            },
            "costs": {
                "fees": str(self.total_fees),
                "slippage": str(self.total_slippage),
                "rounding": str(self.total_rounding),
                "total": str(self.total_fees + self.total_slippage + self.total_rounding),
            },
            "edge": {
                "edge_net": str(self.edge_net),
                "edge_net_pct": f"{self.edge_net_pct.value * 100:.2f}%",
            },
            "liquidity": {
                "target_size": str(self.target_size),
                "actual_size": str(self.actual_size),
                "is_fully_fillable": self.is_fully_fillable,
            },
            "timing": {
                "earliest_close": self.earliest_close.isoformat(),
                "time_to_close_hours": round(self.time_to_close_hours, 2),
            },
        }

    def __str__(self) -> str:
        """Human-readable summary."""
        return (
            f"MVP Opportunity {self.event_id}: "
            f"{self.leg_1_outcome.value}@{self.leg_1_venue} + "
            f"{self.leg_2_outcome.value}@{self.leg_2_venue} → "
            f"edge_net={self.edge_net_pct.value * 100:.2f}% "
            f"(${self.edge_net}) "
            f"size=${self.actual_size} "
            f"closes_in={self.time_to_close_hours:.1f}h"
        )


class MVPOpportunityFinder:
    """
    MVP opportunity finder implementing exact specification.

    For each mapped event:
    1. Evaluate BOTH hedge directions (YES@X + NO@Y and NO@X + YES@Y)
    2. Compute executable buy cost from order book asks (depth-aware)
    3. Compute edge_net = 1 - (p1_exec + p2_exec + fees + slippage + rounding)
    4. Filter by edge range [0.01, 0.05]
    5. Filter by sufficient liquidity
    6. Filter by market still open / not stale
    7. Filter by time-to-close validity window
    """

    def __init__(
        self,
        cost_calculator: CostCalculator,
        target_position_size: float = 1000.0,
        min_edge_pct: float = 0.01,  # 1%
        max_edge_pct: float = 0.05,  # 5%
        min_time_to_close_hours: float = 1.0,
        max_staleness_seconds: float = 60.0,
        min_liquidity_ratio: float = 0.8,
    ) -> None:
        """
        Initialize MVP opportunity finder.

        Args:
            cost_calculator: Fee calculator
            target_position_size: Target notional per leg in USD
            min_edge_pct: Minimum edge threshold (default: 1%)
            max_edge_pct: Maximum edge threshold (default: 5%)
            min_time_to_close_hours: Minimum hours until market close
            max_staleness_seconds: Max age of order book data
            min_liquidity_ratio: Minimum actual/target size ratio
        """
        self.cost_calculator = cost_calculator
        self.target_position_size = Money(target_position_size)
        self.min_edge_pct = min_edge_pct
        self.max_edge_pct = max_edge_pct
        self.min_time_to_close_hours = min_time_to_close_hours
        self.max_staleness_seconds = max_staleness_seconds
        self.min_liquidity_ratio = min_liquidity_ratio

    def _is_order_book_stale(self, book: OrderBook) -> bool:
        """Check if order book is too old."""
        now = datetime.now(UTC)
        age = (now - book.timestamp).total_seconds()
        return age > self.max_staleness_seconds

    def _is_market_closed(self, market: Market) -> bool:
        """Check if market has already closed."""
        now = datetime.now(UTC)
        return now >= market.close_time

    def _time_to_close_hours(self, market: Market) -> float:
        """Calculate hours until market close."""
        now = datetime.now(UTC)
        delta = market.close_time - now
        return delta.total_seconds() / 3600.0

    def evaluate_hedge_direction(
        self,
        market_1: Market,
        market_2: Market,
        book_1: OrderBook,
        book_2: OrderBook,
    ) -> MVPOpportunity | None:
        """
        Evaluate a single hedge direction.

        Important: market_1 and market_2 MUST have opposite outcomes
        (enforced by mapping schema validation).

        Args:
            market_1: First market (e.g., YES on venue 1)
            market_2: Second market (e.g., NO on venue 2)
            book_1: Order book for market 1
            book_2: Order book for market 2

        Returns:
            MVPOpportunity if valid, None otherwise
        """
        now = datetime.now(UTC)

        # Staleness check
        if self._is_order_book_stale(book_1) or self._is_order_book_stale(book_2):
            logger.debug(
                "stale_order_books",
                market_1=market_1.market_id,
                market_2=market_2.market_id,
            )
            return None

        # Market still open check
        if self._is_market_closed(market_1) or self._is_market_closed(market_2):
            logger.debug(
                "market_closed",
                market_1=market_1.market_id,
                market_2=market_2.market_id,
            )
            return None

        # Get best asks (we always BUY both legs)
        best_ask_1 = book_1.best_ask
        best_ask_2 = book_2.best_ask

        if not best_ask_1 or not best_ask_2:
            logger.debug(
                "missing_asks",
                market_1=market_1.market_id,
                market_2=market_2.market_id,
            )
            return None

        # Apply conservative tick rounding
        price_1_rounded = round_price_conservatively(
            best_ask_1.price, market_1.min_tick, "BUY"
        )
        price_2_rounded = round_price_conservatively(
            best_ask_2.price, market_2.min_tick, "BUY"
        )

        # Quick check: if p1 + p2 >= 1.0, no edge possible
        total_price = price_1_rounded.executable_price + price_2_rounded.executable_price
        if total_price.amount >= Decimal("1.0"):
            return None

        # Analyze depth for both legs
        depth_1 = analyze_depth(
            book_1,
            self.target_position_size,
            "BUY",
        )

        depth_2 = analyze_depth(
            book_2,
            self.target_position_size,
            "BUY",
        )

        # Use minimum feasible size
        actual_size = min(depth_1.max_feasible_size, depth_2.max_feasible_size)
        if actual_size == Money.zero():
            return None

        # Calculate executable prices (depth-aware average fill)
        p1_exec = depth_1.avg_fill_price
        p2_exec = depth_2.avg_fill_price

        # Calculate fees
        fee_1 = self.cost_calculator.calculate_trading_fee(
            market_1.platform,
            actual_size,
            p1_exec,
            is_maker=False,
            product_ticker=market_1.event_id,
        )
        fee_2 = self.cost_calculator.calculate_trading_fee(
            market_2.platform,
            actual_size,
            p2_exec,
            is_maker=False,
            product_ticker=market_2.event_id,
        )

        total_fees = fee_1 + fee_2
        total_slippage = depth_1.slippage_cost + depth_2.slippage_cost
        total_rounding = abs(price_1_rounded.slippage_from_rounding) + abs(
            price_2_rounded.slippage_from_rounding
        )

        # MVP Edge Calculation: edge_net = 1 - (p1_exec + p2_exec + fees + slippage + rounding)
        # Normalize fees/slippage/rounding to per-share basis
        shares_1 = actual_size.amount / p1_exec.amount if p1_exec.amount > 0 else Decimal("0")

        if shares_1 == 0:
            return None

        # Convert costs to per-share
        fees_per_share = total_fees.amount / shares_1
        slippage_per_share = total_slippage.amount / shares_1
        rounding_per_share = total_rounding.amount / shares_1

        # Calculate edge_net per share
        edge_net_per_share = (
            Decimal("1.0")
            - p1_exec.amount
            - p2_exec.amount
            - fees_per_share
            - slippage_per_share
            - rounding_per_share
        )

        # Convert to total edge
        edge_net = Money(edge_net_per_share * shares_1)

        # Calculate edge percentage (relative to capital required)
        capital_required = actual_size + actual_size  # Both legs
        if capital_required.amount > 0:
            edge_net_pct = Percentage(edge_net.amount / capital_required.amount)
        else:
            edge_net_pct = Percentage(Decimal("0"))

        # Time to close
        time_to_close_1 = self._time_to_close_hours(market_1)
        time_to_close_2 = self._time_to_close_hours(market_2)
        earliest_close = min(market_1.close_time, market_2.close_time)
        time_to_close = min(time_to_close_1, time_to_close_2)

        # Is fully fillable?
        is_fully_fillable = (
            depth_1.is_fully_fillable and depth_2.is_fully_fillable
        )

        opportunity = MVPOpportunity(
            event_id=market_1.event_id,
            timestamp=now,
            leg_1_venue=market_1.platform.value,
            leg_1_market_id=market_1.market_id,
            leg_1_outcome=market_1.outcome,
            leg_1_price_exec=p1_exec,
            leg_2_venue=market_2.platform.value,
            leg_2_market_id=market_2.market_id,
            leg_2_outcome=market_2.outcome,
            leg_2_price_exec=p2_exec,
            total_fees=total_fees,
            total_slippage=total_slippage,
            total_rounding=total_rounding,
            edge_net=edge_net,
            edge_net_pct=edge_net_pct,
            actual_size=actual_size,
            target_size=self.target_position_size,
            is_fully_fillable=is_fully_fillable,
            leg_1_close_time=market_1.close_time,
            leg_2_close_time=market_2.close_time,
            earliest_close=earliest_close,
            time_to_close_hours=time_to_close,
        )

        return opportunity

    def scan_opportunities(
        self,
        mapped_pairs: list[tuple[Market, Market]],
        order_books: dict[str, OrderBook],
    ) -> list[MVPOpportunity]:
        """
        Scan mapped market pairs for MVP opportunities.

        For each mapped event, evaluates the specific hedge direction
        defined in the mapping (which enforces opposite outcomes).

        Args:
            mapped_pairs: List of (market_1, market_2) tuples from mapping
                         Each tuple represents ONE hedge direction
            order_books: Dict mapping market_id -> OrderBook

        Returns:
            List of MVP opportunities passing all filters
        """
        opportunities: list[MVPOpportunity] = []

        for market_1, market_2 in mapped_pairs:
            # Verify opposite outcomes (should be enforced by schema)
            if market_1.outcome == market_2.outcome:
                logger.warning(
                    "same_outcome_pair",
                    market_1=market_1.market_id,
                    market_2=market_2.market_id,
                    msg="Mapping should enforce opposite outcomes",
                )
                continue

            book_1 = order_books.get(market_1.market_id)
            book_2 = order_books.get(market_2.market_id)

            if not book_1 or not book_2:
                logger.debug(
                    "missing_order_book",
                    market_1=market_1.market_id,
                    market_2=market_2.market_id,
                )
                continue

            opp = self.evaluate_hedge_direction(market_1, market_2, book_1, book_2)

            if opp and opp.passes_mvp_filters(
                min_edge_pct=self.min_edge_pct,
                max_edge_pct=self.max_edge_pct,
                min_time_to_close_hours=self.min_time_to_close_hours,
                min_liquidity_ratio=self.min_liquidity_ratio,
            ):
                opportunities.append(opp)
                logger.info(
                    "opportunity_found",
                    event_id=opp.event_id,
                    edge_pct=f"{opp.edge_net_pct.value * 100:.2f}%",
                    hedge=f"{opp.leg_1_outcome.value}@{opp.leg_1_venue} + {opp.leg_2_outcome.value}@{opp.leg_2_venue}",
                )

        # Sort by edge_net (highest first)
        opportunities.sort(key=lambda o: o.edge_net.amount, reverse=True)
        return opportunities
