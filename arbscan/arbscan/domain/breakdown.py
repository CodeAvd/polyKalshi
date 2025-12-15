"""Detailed breakdown models for audit-grade transparency."""

from dataclasses import dataclass
from decimal import Decimal

from arbscan.domain.models import Market
from arbscan.domain.money import Money, Percentage


@dataclass
class LegBreakdown:
    """
    Detailed breakdown for one leg of an arbitrage.

    Provides audit-grade transparency for every component of execution cost.
    """

    market: Market
    side: str  # "BUY" or "SELL"

    # Pricing
    raw_price: Money  # Best bid/ask before rounding
    executable_price: Money  # After conservative tick rounding
    rounding_cost: Money  # Cost of rounding (always non-negative for conservatism)

    # Sizing & depth
    target_size: Money  # Desired notional
    actual_size: Money  # Achievable given liquidity
    shares: Decimal  # Number of shares

    # Costs
    slippage_cost: Money  # From walking the book
    fee_cost: Money  # Trading fees
    total_cost: Money  # All-in cost for this leg

    # Depth info
    levels_consumed: int  # Order book levels needed
    is_fully_fillable: bool  # Whether target size achievable

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "market": {
                "platform": self.market.platform.value,
                "market_id": self.market.market_id,
                "question": self.market.question,
                "outcome": self.market.outcome.value,
            },
            "side": self.side,
            "pricing": {
                "raw_price": str(self.raw_price),
                "executable_price": str(self.executable_price),
                "rounding_cost": str(self.rounding_cost),
            },
            "sizing": {
                "target_size": str(self.target_size),
                "actual_size": str(self.actual_size),
                "shares": str(self.shares),
                "is_fully_fillable": self.is_fully_fillable,
                "levels_consumed": self.levels_consumed,
            },
            "costs": {
                "slippage": str(self.slippage_cost),
                "fee": str(self.fee_cost),
                "total": str(self.total_cost),
            },
        }


@dataclass
class OpportunityBreakdown:
    """
    Complete audit-grade breakdown of an arbitrage opportunity.

    Shows every component of the calculation from raw prices to net edge.
    """

    event_id: str
    leg_a: LegBreakdown
    leg_b: LegBreakdown

    # Gross calculations
    gross_payout: Money  # Fixed payout regardless of outcome
    gross_capital: Money  # Capital required before costs
    gross_edge: Money  # Payout - capital (before costs)

    # Cost aggregation
    total_rounding_cost: Money
    total_slippage_cost: Money
    total_fee_cost: Money
    total_costs: Money

    # Net calculations
    net_edge: Money  # Edge after all costs
    net_edge_pct: Percentage  # As % of capital
    roi_pct: Percentage  # Return on investment %

    # Metadata
    is_profitable: bool
    is_fully_executable: bool  # Both legs fillable
    timestamp: str

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON/DB serialization."""
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "legs": {
                "leg_a": self.leg_a.to_dict(),
                "leg_b": self.leg_b.to_dict(),
            },
            "gross": {
                "payout": str(self.gross_payout),
                "capital": str(self.gross_capital),
                "edge": str(self.gross_edge),
            },
            "costs": {
                "rounding": str(self.total_rounding_cost),
                "slippage": str(self.total_slippage_cost),
                "fees": str(self.total_fee_cost),
                "total": str(self.total_costs),
            },
            "net": {
                "edge": str(self.net_edge),
                "edge_pct": str(self.net_edge_pct),
                "roi_pct": str(self.roi_pct),
            },
            "flags": {
                "is_profitable": self.is_profitable,
                "is_fully_executable": self.is_fully_executable,
            },
        }
