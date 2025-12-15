"""Arbitrage opportunity detection and analysis."""

from datetime import UTC, datetime
from decimal import Decimal

from arbscan.domain.models import Market, Opportunity, OrderBook, Position
from arbscan.domain.money import Money, Percentage
from arbscan.engine.costs import CostCalculator
from arbscan.engine.slippage import SlippageEstimator


class OpportunityFinder:
    """
    Finds arbitrage opportunities across matched markets.

    Strategy:
    1. For each matched pair (same event, different platforms)
    2. Check if buy on A + sell on B yields fixed positive payout
    3. Calculate gross edge (difference in prices)
    4. Subtract all costs (fees + slippage)
    5. If net edge > 0, it's an opportunity
    """

    def __init__(
        self,
        cost_calculator: CostCalculator,
        slippage_estimator: SlippageEstimator,
        min_edge_pct: float = 0.01,  # 1% minimum edge
        default_position_size: float = 1000.0,  # $1000 default
    ) -> None:
        """
        Initialize opportunity finder.

        Args:
            cost_calculator: Calculator for trading fees
            slippage_estimator: Estimator for slippage
            min_edge_pct: Minimum net edge as decimal (0.01 = 1%)
            default_position_size: Default size for each leg in dollars
        """
        self.cost_calculator = cost_calculator
        self.slippage_estimator = slippage_estimator
        self.min_edge_pct = Percentage(Decimal(str(min_edge_pct)))
        self.default_position_size = Money(default_position_size)

    def find_opportunity(
        self,
        market_a: Market,
        market_b: Market,
        book_a: OrderBook,
        book_b: OrderBook,
    ) -> Opportunity | None:
        """
        Analyze a matched pair for arbitrage opportunity.

        Strategy:
        - Buy low on one market, sell high on the other
        - Same outcome on both (YES vs YES or NO vs NO)
        - Net payout is fixed regardless of outcome

        Args:
            market_a: First market
            market_b: Second market
            book_a: Order book for market A
            book_b: Order book for market B

        Returns:
            Opportunity if profitable, None otherwise
        """
        # Get best prices
        best_ask_a = book_a.best_ask
        best_bid_a = book_a.best_bid
        best_ask_b = book_b.best_ask
        best_bid_b = book_b.best_bid

        if not all([best_ask_a, best_bid_a, best_ask_b, best_bid_b]):
            return None

        # Determine which side to trade
        # Option 1: Buy A, Sell B
        # Option 2: Buy B, Sell A

        # We want to buy low and sell high
        # These are guaranteed to be non-None due to check above
        assert best_ask_a is not None
        assert best_bid_a is not None
        assert best_ask_b is not None
        assert best_bid_b is not None

        option_1_spread = best_bid_b.price - best_ask_a.price
        option_2_spread = best_bid_a.price - best_ask_b.price

        if option_1_spread >= option_2_spread:
            # Buy A, Sell B
            buy_market = market_a
            sell_market = market_b
            buy_book = book_a
            sell_book = book_b
        else:
            # Buy B, Sell A
            buy_market = market_b
            sell_market = market_a
            buy_book = book_b
            sell_book = book_a

        # Calculate positions
        # For simplicity, use same notional on both legs
        notional = self.default_position_size

        # Estimate execution
        avg_buy_price, slippage_buy = self.slippage_estimator.estimate_execution(
            buy_book, notional, "BUY"
        )
        avg_sell_price, slippage_sell = self.slippage_estimator.estimate_execution(
            sell_book, notional, "SELL"
        )

        if avg_buy_price == Money.zero() or avg_sell_price == Money.zero():
            return None

        # Calculate shares (approximately equal on both sides)
        shares_buy = notional.amount / avg_buy_price.amount
        shares_sell = notional.amount / avg_sell_price.amount
        shares = min(shares_buy, shares_sell)  # Use minimum for safety

        # Calculate costs
        fee_buy = self.cost_calculator.calculate_trading_fee(
            buy_market.platform, notional, avg_buy_price, is_maker=False
        )
        fee_sell = self.cost_calculator.calculate_trading_fee(
            sell_market.platform, notional, avg_sell_price, is_maker=False
        )

        total_fees = fee_buy + fee_sell
        total_slippage = slippage_buy + slippage_sell

        # Create positions
        leg_a = Position(
            market=buy_market,
            side="BUY",
            price=avg_buy_price,
            shares=shares,
            cost=notional + fee_buy + slippage_buy,
        )

        leg_b = Position(
            market=sell_market,
            side="SELL",
            price=avg_sell_price,
            shares=shares,
            cost=notional + fee_sell + slippage_sell,
        )

        # Calculate edge
        # Gross edge: difference in prices times shares
        gross_edge = Money((avg_sell_price.amount - avg_buy_price.amount) * shares)
        net_edge = gross_edge - total_fees - total_slippage

        capital_required = leg_a.cost + leg_b.cost

        if capital_required > Money.zero():
            net_edge_pct = Percentage(net_edge.amount / capital_required.amount)
        else:
            net_edge_pct = Percentage(Decimal("0"))

        # Check if meets minimum edge
        if net_edge_pct.value < self.min_edge_pct.value:
            return None

        return Opportunity(
            event_id=market_a.event_id,
            leg_a=leg_a,
            leg_b=leg_b,
            gross_edge=gross_edge,
            total_fees=total_fees,
            total_slippage=total_slippage,
            net_edge=net_edge,
            net_edge_pct=net_edge_pct,
            capital_required=capital_required,
            timestamp=datetime.now(UTC),
        )

    def scan_opportunities(
        self,
        market_pairs: list[tuple[Market, Market]],
        order_books: dict[str, OrderBook],
    ) -> list[Opportunity]:
        """
        Scan multiple market pairs for opportunities.

        Args:
            market_pairs: List of (market_a, market_b) tuples to analyze
            order_books: Dict mapping market_id -> OrderBook

        Returns:
            List of profitable opportunities
        """
        opportunities: list[Opportunity] = []

        for market_a, market_b in market_pairs:
            book_a = order_books.get(market_a.market_id)
            book_b = order_books.get(market_b.market_id)

            if not book_a or not book_b:
                continue

            opp = self.find_opportunity(market_a, market_b, book_a, book_b)
            if opp:
                opportunities.append(opp)

        # Sort by net edge (highest first)
        opportunities.sort(key=lambda o: o.net_edge.amount, reverse=True)
        return opportunities
