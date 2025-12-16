"""Executable pricing with tick rounding and depth analysis."""

from decimal import Decimal, ROUND_UP, ROUND_DOWN

from arbscan.domain.models import Contracts, Market, Order, OrderBook
from arbscan.domain.money import Money


class ExecutablePrice:
    """
    Represents an executable price after conservative rounding.

    Rounding is always conservative (never artificially improves edge):
    - Buy prices round UP (worse for buyer)
    - Sell prices round DOWN (worse for seller)
    """

    def __init__(self, raw_price: Money, executable_price: Money, tick_size: Decimal) -> None:
        """
        Initialize executable price.

        Args:
            raw_price: Original price from order book
            executable_price: Price after conservative rounding
            tick_size: Minimum price increment
        """
        self.raw_price = raw_price
        self.executable_price = executable_price
        self.tick_size = tick_size
        self.slippage_from_rounding = executable_price - raw_price

    def __repr__(self) -> str:
        return f"ExecutablePrice(raw={self.raw_price}, exec={self.executable_price})"


def round_price_conservatively(
    price: Money, tick_size: Decimal, side: str
) -> ExecutablePrice:
    """
    Round price to nearest tick, conservatively.

    Args:
        price: Raw price to round
        tick_size: Minimum price increment (e.g., 0.01)
        side: "BUY" (round up) or "SELL" (round down)

    Returns:
        ExecutablePrice with conservative rounding applied
    """
    if tick_size == Decimal("0"):
        # No rounding needed
        return ExecutablePrice(price, price, tick_size)

    # Calculate number of ticks
    ticks = price.amount / tick_size

    if side == "BUY":
        # Round UP for buys (worse for buyer)
        rounded_ticks = ticks.quantize(Decimal("1"), rounding=ROUND_UP)
    else:  # SELL
        # Round DOWN for sells (worse for seller)
        rounded_ticks = ticks.quantize(Decimal("1"), rounding=ROUND_DOWN)

    executable_price = Money(rounded_ticks * tick_size)

    return ExecutablePrice(
        raw_price=price, executable_price=executable_price, tick_size=tick_size
    )


class DepthAnalysis:
    """
    Analysis of order book depth for a target size.

    Walks the book to find:
    - Maximum feasible size given liquidity
    - Average fill price for that size
    - Slippage cost
    """

    def __init__(
        self,
        target_size: Money,
        max_feasible_size: Money,
        avg_fill_price: Money,
        slippage_cost: Money,
        shares_filled: Decimal,
        levels_consumed: int,
    ) -> None:
        """
        Initialize depth analysis.

        Args:
            target_size: Desired notional size
            max_feasible_size: Maximum achievable given liquidity
            avg_fill_price: Weighted average fill price
            slippage_cost: Total slippage (diff from best price)
            shares_filled: Number of shares that can be filled
            levels_consumed: Number of order book levels needed
        """
        self.target_size = target_size
        self.max_feasible_size = max_feasible_size
        self.avg_fill_price = avg_fill_price
        self.slippage_cost = slippage_cost
        self.shares_filled = shares_filled
        self.levels_consumed = levels_consumed
        self.is_fully_fillable = max_feasible_size >= target_size

    def __repr__(self) -> str:
        return (
            f"DepthAnalysis(target={self.target_size}, "
            f"feasible={self.max_feasible_size}, "
            f"avg_price={self.avg_fill_price}, "
            f"slippage={self.slippage_cost})"
        )


def analyze_depth(
    order_book: OrderBook,
    target_notional: Money,
    side: str,
    max_slippage_bps: int | None = None,
) -> DepthAnalysis:
    """
    Analyze order book depth for target size (in notional dollars).

    This is the legacy API. Use analyze_depth_by_contracts() for the contracts-based API.

    Walks the order book to determine:
    - How much can actually be executed
    - Average fill price
    - Slippage cost
    - Whether max slippage constraint is violated

    Args:
        order_book: Current order book
        target_notional: Desired dollar amount to trade
        side: "BUY" (consume asks) or "SELL" (consume bids)
        max_slippage_bps: Optional max slippage in basis points (e.g., 100 = 1%)

    Returns:
        DepthAnalysis with execution feasibility and costs
    """
    if side == "BUY":
        levels = order_book.asks
        best_price = order_book.best_ask.price if order_book.best_ask else Money.zero()
    else:  # SELL
        levels = order_book.bids
        best_price = order_book.best_bid.price if order_book.best_bid else Money.zero()

    if not levels or best_price == Money.zero():
        # No liquidity
        return DepthAnalysis(
            target_size=target_notional,
            max_feasible_size=Money.zero(),
            avg_fill_price=Money.zero(),
            slippage_cost=Money.zero(),
            shares_filled=Decimal("0"),
            levels_consumed=0,
        )

    # Walk the book
    remaining_notional = target_notional.amount
    total_shares_filled = Decimal("0")
    total_cost = Decimal("0")
    levels_consumed = 0
    max_slippage_hit = False

    for level in levels:
        if remaining_notional <= 0:
            break

        # Check slippage constraint before taking this level
        if max_slippage_bps is not None:
            slippage_from_best = abs(level.price.amount - best_price.amount)
            slippage_bps = int((slippage_from_best / best_price.amount) * 10000)
            if slippage_bps > max_slippage_bps:
                max_slippage_hit = True
                break

        # How much of this level can we take?
        # NOTE: level.size is now Contracts, not Money (notional)
        # Convert to notional for legacy API compatibility
        level_notional_available = level.size.amount * level.price.amount
        level_notional = min(level_notional_available, remaining_notional)
        level_shares = level_notional / level.price.amount

        total_shares_filled += level_shares
        total_cost += level_notional
        remaining_notional -= level_notional
        levels_consumed += 1

    if total_shares_filled == 0:
        return DepthAnalysis(
            target_size=target_notional,
            max_feasible_size=Money.zero(),
            avg_fill_price=Money.zero(),
            slippage_cost=Money.zero(),
            shares_filled=Decimal("0"),
            levels_consumed=0,
        )

    # Calculate weighted average fill price
    avg_fill_price = Money(total_cost / total_shares_filled)

    # Slippage is difference from best price, times shares
    slippage_per_share = abs(avg_fill_price.amount - best_price.amount)
    slippage_cost = Money(slippage_per_share * total_shares_filled)

    # Maximum feasible size is what we actually filled
    max_feasible_size = Money(total_cost)

    return DepthAnalysis(
        target_size=target_notional,
        max_feasible_size=max_feasible_size,
        avg_fill_price=avg_fill_price,
        slippage_cost=slippage_cost,
        shares_filled=total_shares_filled,
        levels_consumed=levels_consumed,
    )


def analyze_depth_by_contracts(
    order_book: OrderBook,
    target_contracts: int,
    side: str,
    max_slippage_bps: int | None = None,
) -> DepthAnalysis:
    """
    Analyze order book depth for target number of contracts (MVP contracts-based API).

    This is the CANONICAL implementation per the MVP spec:
    - Input: target_contracts (integer number of contracts/shares to buy/sell)
    - Output: avg fill price per contract, slippage, feasibility

    Walks the order book to determine:
    - How many contracts can actually be executed
    - Average fill price per contract
    - Slippage cost
    - Whether max slippage constraint is violated

    Args:
        order_book: Current order book
        target_contracts: Desired number of contracts to trade
        side: "BUY" (consume asks) or "SELL" (consume bids)
        max_slippage_bps: Optional max slippage in basis points (e.g., 100 = 1%)

    Returns:
        DepthAnalysis with execution feasibility and costs (all sizes in notional for compatibility)
    """
    if side == "BUY":
        levels = order_book.asks
        best_price = order_book.best_ask.price if order_book.best_ask else Money.zero()
    else:  # SELL
        levels = order_book.bids
        best_price = order_book.best_bid.price if order_book.best_bid else Money.zero()

    if not levels or best_price == Money.zero():
        # No liquidity
        return DepthAnalysis(
            target_size=Money(best_price.amount * target_contracts),  # notional equivalent
            max_feasible_size=Money.zero(),
            avg_fill_price=Money.zero(),
            slippage_cost=Money.zero(),
            shares_filled=Decimal("0"),
            levels_consumed=0,
        )

    # Walk the book by CONTRACTS
    remaining_contracts = Decimal(target_contracts)
    total_contracts_filled = Decimal("0")
    total_cost = Decimal("0")
    levels_consumed = 0

    for level in levels:
        if remaining_contracts <= 0:
            break

        # CRITICAL ASSERTIONS (prevent false positives)
        # Assert 1: Price must be normalized to [0, 1]
        assert level.price.amount >= 0 and level.price.amount <= 1, \
            f"Price normalization violation: price={level.price.amount} must be in [0, 1]"
        
        # Assert 2: Size must be positive (sanity check)
        assert level.size.amount >= 0, \
            f"Size must be non-negative, got {level.size.amount}"
        
        # Assert 3: Size should be reasonable (not absurdly large)
        # Most markets have < 10M contracts per level
        assert level.size.amount < Decimal("10000000"), \
            f"Size suspiciously large: {level.size.amount} contracts (possible unit error)"

        # Check slippage constraint before taking this level
        if max_slippage_bps is not None and best_price.amount > 0:
            slippage_from_best = abs(level.price.amount - best_price.amount)
            slippage_bps = int((slippage_from_best / best_price.amount) * 10000)
            if slippage_bps > max_slippage_bps:
                break

        # How many contracts available at this level?
        # FIXED: level.size is now Contracts type (already in contracts, not notional!)
        # No conversion needed - this was the #1 source of false positives!
        level_contracts = level.size.amount
        contracts_from_level = min(level_contracts, remaining_contracts)

        # Cost for these contracts
        cost_from_level = contracts_from_level * level.price.amount

        total_contracts_filled += contracts_from_level
        total_cost += cost_from_level
        remaining_contracts -= contracts_from_level
        levels_consumed += 1

    if total_contracts_filled == 0:
        return DepthAnalysis(
            target_size=Money(best_price.amount * target_contracts),
            max_feasible_size=Money.zero(),
            avg_fill_price=Money.zero(),
            slippage_cost=Money.zero(),
            shares_filled=Decimal("0"),
            levels_consumed=0,
        )

    # Calculate weighted average fill price PER CONTRACT
    avg_fill_price = Money(total_cost / total_contracts_filled)

    # Slippage is difference from best price, times contracts filled
    slippage_per_contract = abs(avg_fill_price.amount - best_price.amount)
    slippage_cost = Money(slippage_per_contract * total_contracts_filled)

    # Maximum feasible size (in notional for compatibility)
    max_feasible_notional = Money(total_cost)
    target_notional = Money(best_price.amount * target_contracts)

    return DepthAnalysis(
        target_size=target_notional,
        max_feasible_size=max_feasible_notional,
        avg_fill_price=avg_fill_price,
        slippage_cost=slippage_cost,
        shares_filled=total_contracts_filled,
        levels_consumed=levels_consumed,
    )
