"""MVP opportunity finder with exact specification match.

MVP Definition: For each mapped event, evaluate both hedge directions
and flag opportunities where edge_net is between 1% and 5%.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import Enum

from arbscan.domain.models import Market, OrderBook, Outcome
from arbscan.domain.money import Money, Percentage
from arbscan.engine.costs import CostCalculator
from arbscan.engine.pricing import analyze_depth, round_price_conservatively
from arbscan.observability.log import get_logger

logger = get_logger(__name__)


class RejectionReason(Enum):
    """Reasons why an opportunity was rejected."""
    REJECT_STALE = "stale"
    REJECT_MARKET_CLOSED = "market_closed"
    REJECT_MISSING_ASKS = "missing_asks"
    REJECT_SUM_TOO_HIGH = "sum_too_high"
    REJECT_LIQUIDITY = "liquidity"
    REJECT_ZERO_CONTRACTS = "zero_contracts"
    REJECT_PRICE_VIOLATION = "price_violation"
    REJECT_EDGE_OUT_OF_RANGE = "edge_out_of_range"
    REJECT_TIME_TO_CLOSE = "time_to_close"


@dataclass
class RejectionStats:
    """Statistics on rejection reasons during a scan."""
    stale: int = 0
    market_closed: int = 0
    missing_asks: int = 0
    sum_too_high: int = 0
    liquidity: int = 0
    zero_contracts: int = 0
    price_violation: int = 0
    edge_out_of_range: int = 0
    time_to_close: int = 0
    total_evaluated: int = 0
    total_flagged: int = 0
    
    def increment(self, reason: RejectionReason) -> None:
        """Increment counter for a rejection reason."""
        if reason == RejectionReason.REJECT_STALE:
            self.stale += 1
        elif reason == RejectionReason.REJECT_MARKET_CLOSED:
            self.market_closed += 1
        elif reason == RejectionReason.REJECT_MISSING_ASKS:
            self.missing_asks += 1
        elif reason == RejectionReason.REJECT_SUM_TOO_HIGH:
            self.sum_too_high += 1
        elif reason == RejectionReason.REJECT_LIQUIDITY:
            self.liquidity += 1
        elif reason == RejectionReason.REJECT_ZERO_CONTRACTS:
            self.zero_contracts += 1
        elif reason == RejectionReason.REJECT_PRICE_VIOLATION:
            self.price_violation += 1
        elif reason == RejectionReason.REJECT_EDGE_OUT_OF_RANGE:
            self.edge_out_of_range += 1
        elif reason == RejectionReason.REJECT_TIME_TO_CLOSE:
            self.time_to_close += 1
    
    def get_summary(self) -> str:
        """Get a human-readable summary of rejections."""
        if self.total_evaluated == 0:
            return "No opportunities evaluated"
        
        # Calculate percentages for top reasons
        reasons = []
        if self.sum_too_high > 0:
            pct = (self.sum_too_high / self.total_evaluated) * 100
            reasons.append(f"sum>1 ({self.sum_too_high}, {pct:.0f}%)")
        if self.liquidity > 0:
            pct = (self.liquidity / self.total_evaluated) * 100
            reasons.append(f"liquidity ({self.liquidity}, {pct:.0f}%)")
        if self.edge_out_of_range > 0:
            pct = (self.edge_out_of_range / self.total_evaluated) * 100
            reasons.append(f"edge_out_of_range ({self.edge_out_of_range}, {pct:.0f}%)")
        if self.stale > 0:
            pct = (self.stale / self.total_evaluated) * 100
            reasons.append(f"stale ({self.stale}, {pct:.0f}%)")
        if self.time_to_close > 0:
            pct = (self.time_to_close / self.total_evaluated) * 100
            reasons.append(f"time_to_close ({self.time_to_close}, {pct:.0f}%)")
        
        summary = f"Scanned {self.total_evaluated} opportunities → {self.total_flagged} flagged"
        if reasons:
            summary += f"; top rejects: {', '.join(reasons)}"
        
        return summary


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
        target_contracts: int = 100,
        min_edge_pct: float = 0.01,  # 1%
        max_edge_pct: float = 0.05,  # 5%
        min_time_to_close_hours: float = 1.0,
        max_staleness_seconds: float = 60.0,
        min_liquidity_ratio: float = 0.8,
    ) -> None:
        """
        Initialize MVP opportunity finder (MVP CONTRACTS-BASED).

        LOCKED CONTRACTS SPEC:
        - Input: target_contracts (integer number of contracts to trade per leg)
        - All calculations are per-contract
        - Fees compute on contracts × price (not notional dollars)
        - Slippage model returns avg buy price per contract for target_contracts

        Args:
            cost_calculator: Fee calculator
            target_contracts: Target number of contracts per leg (MVP sizing input)
            min_edge_pct: Minimum edge threshold (default: 1%)
            max_edge_pct: Maximum edge threshold (default: 5%)
            min_time_to_close_hours: Minimum hours until market close
            max_staleness_seconds: Max age of order book data
            min_liquidity_ratio: Minimum actual/target contracts ratio
        """
        self.cost_calculator = cost_calculator
        self.target_contracts = target_contracts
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
        rejection_stats: RejectionStats | None = None,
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
            if rejection_stats:
                rejection_stats.increment(RejectionReason.REJECT_STALE)
            logger.debug(
                "stale_order_books",
                market_1=market_1.market_id,
                market_2=market_2.market_id,
            )
            return None

        # Market still open check
        if self._is_market_closed(market_1) or self._is_market_closed(market_2):
            if rejection_stats:
                rejection_stats.increment(RejectionReason.REJECT_MARKET_CLOSED)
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
            if rejection_stats:
                rejection_stats.increment(RejectionReason.REJECT_MISSING_ASKS)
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
            if rejection_stats:
                rejection_stats.increment(RejectionReason.REJECT_SUM_TOO_HIGH)
            return None

        # MVP CONTRACTS-BASED DEPTH ANALYSIS
        # Import the contracts-based API
        from arbscan.engine.pricing import analyze_depth_by_contracts
        
        depth_1 = analyze_depth_by_contracts(
            book_1,
            self.target_contracts,
            "BUY",
        )

        depth_2 = analyze_depth_by_contracts(
            book_2,
            self.target_contracts,
            "BUY",
        )

        # Use minimum feasible contracts
        actual_contracts = min(depth_1.shares_filled, depth_2.shares_filled)
        if actual_contracts == 0:
            if rejection_stats:
                rejection_stats.increment(RejectionReason.REJECT_ZERO_CONTRACTS)
            return None
        
        # Check liquidity ratio
        liquidity_ratio = actual_contracts / self.target_contracts
        if liquidity_ratio < self.min_liquidity_ratio:
            if rejection_stats:
                rejection_stats.increment(RejectionReason.REJECT_LIQUIDITY)
            return None

        # Calculate executable prices (depth-aware average fill PER CONTRACT)
        p1_exec = depth_1.avg_fill_price
        p2_exec = depth_2.avg_fill_price
        
        # Price normalization guard (MVP requirement)
        if p1_exec.amount < 0 or p1_exec.amount > 1:
            if rejection_stats:
                rejection_stats.increment(RejectionReason.REJECT_PRICE_VIOLATION)
            raise ValueError(
                f"Price normalization violation: p1_exec={p1_exec.amount} must be in [0, 1]"
            )
        if p2_exec.amount < 0 or p2_exec.amount > 1:
            if rejection_stats:
                rejection_stats.increment(RejectionReason.REJECT_PRICE_VIOLATION)
            raise ValueError(
                f"Price normalization violation: p2_exec={p2_exec.amount} must be in [0, 1]"
            )

        # MVP CONTRACTS-BASED FEE CALCULATION
        # Fees compute on contracts × price (not notional dollars)
        notional_1 = Money(actual_contracts * p1_exec.amount)
        notional_2 = Money(actual_contracts * p2_exec.amount)
        
        fee_1 = self.cost_calculator.calculate_trading_fee(
            market_1.platform,
            notional_1,
            p1_exec,
            is_maker=False,
            product_ticker=market_1.event_id,
        )
        fee_2 = self.cost_calculator.calculate_trading_fee(
            market_2.platform,
            notional_2,
            p2_exec,
            is_maker=False,
            product_ticker=market_2.event_id,
        )

        total_fees = fee_1 + fee_2
        total_slippage = depth_1.slippage_cost + depth_2.slippage_cost
        total_rounding = abs(price_1_rounded.slippage_from_rounding) + abs(
            price_2_rounded.slippage_from_rounding
        )

        # MVP Edge Calculation (PER CONTRACT):
        # edge_net = 1 - (p1_exec + p2_exec + fees_per_contract + slippage_per_contract + rounding_per_contract)
        
        # Convert costs to per-contract
        fees_per_contract = total_fees.amount / actual_contracts
        slippage_per_contract = total_slippage.amount / actual_contracts
        rounding_per_contract = total_rounding.amount / actual_contracts

        # Calculate edge_net per contract
        edge_net_per_contract = (
            Decimal("1.0")
            - p1_exec.amount
            - p2_exec.amount
            - fees_per_contract
            - slippage_per_contract
            - rounding_per_contract
        )

        # Convert to total edge (for all contracts)
        edge_net = Money(edge_net_per_contract * actual_contracts)

        # Calculate edge percentage (relative to capital required)
        capital_required = notional_1 + notional_2  # Both legs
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
            depth_1.shares_filled >= self.target_contracts and 
            depth_2.shares_filled >= self.target_contracts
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
            actual_size=notional_1,  # Use notional for compatibility
            target_size=Money(self.target_contracts * p1_exec.amount),  # Target in notional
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
        return_stats: bool = False,
    ) -> list[MVPOpportunity] | tuple[list[MVPOpportunity], RejectionStats]:
        """
        Scan mapped market pairs for MVP opportunities.

        For each mapped event, evaluates the specific hedge direction
        defined in the mapping (which enforces opposite outcomes).

        Args:
            mapped_pairs: List of (market_1, market_2) tuples from mapping
                         Each tuple represents ONE hedge direction
            order_books: Dict mapping market_id -> OrderBook
            return_stats: If True, return (opportunities, rejection_stats) tuple

        Returns:
            List of MVP opportunities passing all filters, or tuple with stats
        """
        opportunities: list[MVPOpportunity] = []
        rejection_stats = RejectionStats()

        for market_1, market_2 in mapped_pairs:
            rejection_stats.total_evaluated += 1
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

            opp = self.evaluate_hedge_direction(market_1, market_2, book_1, book_2, rejection_stats)

            if opp:
                # Check MVP filters
                if not opp.passes_mvp_filters(
                    min_edge_pct=self.min_edge_pct,
                    max_edge_pct=self.max_edge_pct,
                    min_time_to_close_hours=self.min_time_to_close_hours,
                    min_liquidity_ratio=self.min_liquidity_ratio,
                ):
                    # Determine which filter failed
                    edge_value = float(opp.edge_net_pct.value)
                    if not (self.min_edge_pct <= edge_value <= self.max_edge_pct):
                        rejection_stats.increment(RejectionReason.REJECT_EDGE_OUT_OF_RANGE)
                    elif opp.time_to_close_hours < self.min_time_to_close_hours:
                        rejection_stats.increment(RejectionReason.REJECT_TIME_TO_CLOSE)
                    # liquidity was already checked earlier
                else:
                    # Passed all filters!
                    opportunities.append(opp)
                    rejection_stats.total_flagged += 1
                    logger.info(
                        "opportunity_found",
                        event_id=opp.event_id,
                        edge_pct=f"{opp.edge_net_pct.value * 100:.2f}%",
                        hedge=f"{opp.leg_1_outcome.value}@{opp.leg_1_venue} + {opp.leg_2_outcome.value}@{opp.leg_2_venue}",
                    )

        # Sort by edge_net (highest first)
        opportunities.sort(key=lambda o: o.edge_net.amount, reverse=True)
        
        if return_stats:
            return opportunities, rejection_stats
        return opportunities
