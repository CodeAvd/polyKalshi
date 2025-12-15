"""Enhanced opportunity finder with full breakdown and executable pricing."""

from datetime import datetime, timezone
from decimal import Decimal

from arbscan.domain.breakdown import LegBreakdown, OpportunityBreakdown
from arbscan.domain.models import Market, OrderBook
from arbscan.domain.money import Money, Percentage
from arbscan.engine.costs import CostCalculator
from arbscan.engine.pricing import analyze_depth, round_price_conservatively


class OpportunityFinderV2:
    """
    Enhanced opportunity finder with audit-grade breakdown.

    Improvements over v1:
    - Uses ask-side prices (executable, not mid-market)
    - Conservative tick rounding
    - Depth-aware sizing
    - Full cost breakdown
    - Slippage constraints
    """

    def __init__(
        self,
        cost_calculator: CostCalculator,
        min_edge_pct: float = 0.01,
        default_position_size: float = 1000.0,
        max_slippage_bps: int | None = None,
    ) -> None:
        """
        Initialize enhanced opportunity finder.

        Args:
            cost_calculator: Calculator for trading fees
            min_edge_pct: Minimum net edge as decimal (0.01 = 1%)
            default_position_size: Default size for each leg in dollars
            max_slippage_bps: Max slippage in basis points (optional)
        """
        self.cost_calculator = cost_calculator
        self.min_edge_pct = Percentage(Decimal(str(min_edge_pct)))
        self.default_position_size = Money(default_position_size)
        self.max_slippage_bps = max_slippage_bps

    def find_opportunity(
        self,
        market_a: Market,
        market_b: Market,
        book_a: OrderBook,
        book_b: OrderBook,
    ) -> OpportunityBreakdown | None:
        """
        Analyze a matched pair for arbitrage with full breakdown.

        Strategy:
        - Always use ASK prices (since we're buying contracts)
        - Apply conservative tick rounding
        - Walk order book for realistic sizing
        - Calculate complete cost breakdown

        Args:
            market_a: First market
            market_b: Second market
            book_a: Order book for market A
            book_b: Order book for market B

        Returns:
            OpportunityBreakdown if profitable, None otherwise
        """
        # Get best asks (we buy contracts)
        best_ask_a = book_a.best_ask
        best_ask_b = book_b.best_ask

        if not best_ask_a or not best_ask_b:
            return None

        # Determine which side to trade
        # Strategy: buy the cheaper market, "sell" (buy opposite) on expensive market
        # For same-outcome arbitrage, we want price_a + price_b to differ from $1
        #
        # If ask_a < ask_b, we might have opportunity if ask_a + (1-bid_b) > 1
        # Simplified: just check if we can buy low on one, sell high on other

        # For this MVP, we look for price discrepancy in asks
        # Buy on cheaper venue, and we need to "short" on expensive venue
        # (in prediction markets, "shorting YES" = buying NO at complementary price)

        if best_ask_a.price < best_ask_b.price:
            # Buy on A (cheaper), sell on B (expensive)
            buy_market = market_a
            sell_market = market_b
            buy_book = book_a
            sell_book = book_b
            raw_buy_price = best_ask_a.price
            # For selling, we look at bids (someone buying from us)
            best_bid_b = book_b.best_bid
            if not best_bid_b:
                return None
            raw_sell_price = best_bid_b.price
        else:
            # Buy on B, sell on A
            buy_market = market_b
            sell_market = market_a
            buy_book = book_b
            sell_book = book_a
            raw_buy_price = best_ask_b.price
            best_bid_a = book_a.best_bid
            if not best_bid_a:
                return None
            raw_sell_price = best_bid_a.price

        # Apply conservative tick rounding
        buy_price_exec = round_price_conservatively(
            raw_buy_price, buy_market.min_tick, "BUY"
        )
        sell_price_exec = round_price_conservatively(
            raw_sell_price, sell_market.min_tick, "SELL"
        )

        # Check if there's gross edge before costs
        gross_spread = sell_price_exec.executable_price - buy_price_exec.executable_price
        if gross_spread <= Money.zero():
            return None

        # Analyze depth for both legs
        buy_depth = analyze_depth(
            buy_book,
            self.default_position_size,
            "BUY",
            max_slippage_bps=self.max_slippage_bps,
        )

        sell_depth = analyze_depth(
            sell_book,
            self.default_position_size,
            "SELL",
            max_slippage_bps=self.max_slippage_bps,
        )

        # Use minimum feasible size
        actual_size = min(buy_depth.max_feasible_size, sell_depth.max_feasible_size)
        if actual_size == Money.zero():
            return None

        # Calculate shares (approximately equal for both legs)
        shares = actual_size.amount / buy_depth.avg_fill_price.amount

        # Calculate fees (pass price for platform-specific fee models like Kalshi)
        fee_buy = self.cost_calculator.calculate_trading_fee(
            buy_market.platform,
            actual_size,
            buy_depth.avg_fill_price,
            is_maker=False,
            product_ticker=buy_market.event_id,
        )
        fee_sell = self.cost_calculator.calculate_trading_fee(
            sell_market.platform,
            actual_size,
            sell_depth.avg_fill_price,
            is_maker=False,
            product_ticker=sell_market.event_id,
        )

        # Build leg breakdowns
        leg_a_breakdown = LegBreakdown(
            market=buy_market,
            side="BUY",
            raw_price=raw_buy_price,
            executable_price=buy_price_exec.executable_price,
            rounding_cost=abs(buy_price_exec.slippage_from_rounding),
            target_size=self.default_position_size,
            actual_size=actual_size,
            shares=shares,
            slippage_cost=buy_depth.slippage_cost,
            fee_cost=fee_buy,
            total_cost=actual_size + buy_depth.slippage_cost + fee_buy,
            levels_consumed=buy_depth.levels_consumed,
            is_fully_fillable=buy_depth.is_fully_fillable,
        )

        leg_b_breakdown = LegBreakdown(
            market=sell_market,
            side="SELL",
            raw_price=raw_sell_price,
            executable_price=sell_price_exec.executable_price,
            rounding_cost=abs(sell_price_exec.slippage_from_rounding),
            target_size=self.default_position_size,
            actual_size=actual_size,
            shares=shares,
            slippage_cost=sell_depth.slippage_cost,
            fee_cost=fee_sell,
            total_cost=actual_size + sell_depth.slippage_cost + fee_sell,
            levels_consumed=sell_depth.levels_consumed,
            is_fully_fillable=sell_depth.is_fully_fillable,
        )

        # Gross calculations
        gross_payout = Money(shares)  # For binary, we get $1 per share if we win
        gross_capital = actual_size + actual_size  # Both legs cost actual_size
        gross_edge = Money((sell_price_exec.executable_price.amount - buy_price_exec.executable_price.amount) * shares)

        # Total costs
        total_rounding = (
            leg_a_breakdown.rounding_cost + leg_b_breakdown.rounding_cost
        )
        total_slippage = (
            leg_a_breakdown.slippage_cost + leg_b_breakdown.slippage_cost
        )
        total_fees = leg_a_breakdown.fee_cost + leg_b_breakdown.fee_cost
        total_costs = total_rounding + total_slippage + total_fees

        # Net calculations
        net_edge = gross_edge - total_costs

        if gross_capital > Money.zero():
            net_edge_pct = Percentage(net_edge.amount / gross_capital.amount)
            roi_pct = Percentage(net_edge.amount / gross_capital.amount)
        else:
            net_edge_pct = Percentage(Decimal("0"))
            roi_pct = Percentage(Decimal("0"))

        # Check minimum edge threshold
        if net_edge_pct.value < self.min_edge_pct.value:
            return None

        return OpportunityBreakdown(
            event_id=buy_market.event_id,
            leg_a=leg_a_breakdown,
            leg_b=leg_b_breakdown,
            gross_payout=gross_payout,
            gross_capital=gross_capital,
            gross_edge=gross_edge,
            total_rounding_cost=total_rounding,
            total_slippage_cost=total_slippage,
            total_fee_cost=total_fees,
            total_costs=total_costs,
            net_edge=net_edge,
            net_edge_pct=net_edge_pct,
            roi_pct=roi_pct,
            is_profitable=net_edge > Money.zero(),
            is_fully_executable=(
                leg_a_breakdown.is_fully_fillable and leg_b_breakdown.is_fully_fillable
            ),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def scan_opportunities(
        self,
        market_pairs: list[tuple[Market, Market]],
        order_books: dict[str, OrderBook],
    ) -> list[OpportunityBreakdown]:
        """
        Scan multiple market pairs for opportunities.

        Args:
            market_pairs: List of (market_a, market_b) tuples to analyze
            order_books: Dict mapping market_id -> OrderBook

        Returns:
            List of profitable opportunities with full breakdown
        """
        opportunities: list[OpportunityBreakdown] = []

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
