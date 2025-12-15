"""Slippage estimation based on order book depth."""

from decimal import Decimal

from arbscan.domain.models import OrderBook
from arbscan.domain.money import Money


class SlippageEstimator:
    """
    Estimates slippage when executing trades against an order book.

    Slippage occurs when:
    - Trade size exceeds best level liquidity
    - Must walk the order book to fill entire order
    - Average fill price worse than best price
    """

    def estimate_execution(
        self,
        order_book: OrderBook,
        target_notional: Money,
        side: str,
    ) -> tuple[Money, Money]:
        """
        Estimate average execution price and slippage for a trade.

        Args:
            order_book: Current order book
            target_notional: Dollar amount to trade
            side: "BUY" or "SELL"

        Returns:
            Tuple of (average_price, slippage_cost)
        """
        if side == "BUY":
            levels = order_book.asks  # We hit asks when buying
            best_price = order_book.best_ask.price if order_book.best_ask else Money.zero()
        else:
            levels = order_book.bids  # We hit bids when selling
            best_price = order_book.best_bid.price if order_book.best_bid else Money.zero()

        if not levels or best_price == Money.zero():
            # No liquidity
            return Money.zero(), Money.zero()

        # Walk the order book
        remaining_notional = target_notional.amount
        total_shares_filled = Decimal("0")
        total_cost = Decimal("0")

        for level in levels:
            if remaining_notional <= 0:
                break

            # How much of this level can we take?
            level_notional = min(level.size.amount, remaining_notional)
            level_shares = level_notional / level.price.amount

            total_shares_filled += level_shares
            total_cost += level_notional
            remaining_notional -= level_notional

        if total_shares_filled == 0:
            return Money.zero(), Money.zero()

        # Average fill price
        avg_price = Money(total_cost / total_shares_filled)

        # Slippage is the difference from best price
        slippage_per_share = abs(avg_price.amount - best_price.amount)
        slippage_cost = Money(slippage_per_share * total_shares_filled)

        return avg_price, slippage_cost

    def estimate_slippage(
        self,
        order_book: OrderBook,
        target_notional: Money,
        side: str,
    ) -> Money:
        """
        Convenience method to get just the slippage cost.

        Args:
            order_book: Current order book
            target_notional: Dollar amount to trade
            side: "BUY" or "SELL"

        Returns:
            Estimated slippage cost
        """
        _, slippage = self.estimate_execution(order_book, target_notional, side)
        return slippage
