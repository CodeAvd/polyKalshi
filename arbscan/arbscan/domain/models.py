"""Core domain models for arbitrage scanning."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Literal

from arbscan.domain.money import Money, Percentage


class Platform(str, Enum):
    """Supported prediction market platforms."""

    MOCK_A = "mock_a"
    MOCK_B = "mock_b"
    POLYMARKET = "polymarket"
    KALSHI = "kalshi"


class Outcome(str, Enum):
    """Binary market outcomes."""

    YES = "YES"
    NO = "NO"


@dataclass(frozen=True)
class Market:
    """
    A prediction market on a platform.

    Represents a single binary outcome market (YES/NO).
    """

    platform: Platform
    market_id: str
    event_id: str  # Cross-platform event identifier
    question: str
    outcome: Outcome
    min_tick: Decimal  # Minimum price increment (e.g., 0.01)
    close_time: datetime
    volume_24h: Money | None = None

    def __str__(self) -> str:
        return f"{self.platform.value}:{self.market_id} ({self.outcome.value})"


@dataclass
class Contracts:
    """
    Quantity type for contracts/shares.
    
    Represents number of contracts (shares) available in an order book.
    This is distinct from Money (notional dollars).
    """
    amount: Decimal

    def __add__(self, other: "Contracts") -> "Contracts":
        return Contracts(self.amount + other.amount)

    def __sub__(self, other: "Contracts") -> "Contracts":
        return Contracts(self.amount - other.amount)

    def __mul__(self, scalar: Decimal | int) -> "Contracts":
        return Contracts(self.amount * Decimal(scalar))

    def __truediv__(self, scalar: Decimal | int) -> "Contracts":
        return Contracts(self.amount / Decimal(scalar))

    def __lt__(self, other: "Contracts") -> bool:
        return self.amount < other.amount

    def __le__(self, other: "Contracts") -> bool:
        return self.amount <= other.amount

    def __gt__(self, other: "Contracts") -> bool:
        return self.amount > other.amount

    def __ge__(self, other: "Contracts") -> bool:
        return self.amount >= other.amount

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Contracts):
            return False
        return self.amount == other.amount

    def __str__(self) -> str:
        return f"{self.amount}"

    def __repr__(self) -> str:
        return f"Contracts({self.amount})"


@dataclass
class Order:
    """
    A single order in an order book.
    
    CRITICAL UNITS SPECIFICATION:
    - price: Money in range [0, 1] representing price per contract
    - size: Contracts (number of shares/contracts available)
    
    Both Polymarket and Kalshi APIs return size as NUMBER OF CONTRACTS,
    not notional dollars. This was verified via API testing (see verify_orderbook_units.py).
    """

    price: Money  # Price per contract in range [0, 1] (e.g., $0.65 per YES share)
    size: Contracts  # Number of contracts/shares available at this price

    @property
    def shares(self) -> Decimal:
        """Number of shares available (direct access to size)."""
        return self.size.amount
    
    @property
    def notional(self) -> Money:
        """Total notional dollar value (contracts × price)."""
        return Money(self.size.amount * self.price.amount)


@dataclass
class OrderBook:
    """
    Order book for a market (bids and asks).
    """

    market: Market
    bids: list[Order]  # Buy orders (sorted high to low)
    asks: list[Order]  # Sell orders (sorted low to high)
    timestamp: datetime

    @property
    def best_bid(self) -> Order | None:
        """Highest buy price."""
        return self.bids[0] if self.bids else None

    @property
    def best_ask(self) -> Order | None:
        """Lowest sell price."""
        return self.asks[0] if self.asks else None

    @property
    def mid_price(self) -> Money | None:
        """Mid-market price."""
        bid = self.best_bid
        ask = self.best_ask
        if bid and ask:
            return Money((bid.price.amount + ask.price.amount) / 2)
        return None

    @property
    def spread(self) -> Money | None:
        """Bid-ask spread."""
        bid = self.best_bid
        ask = self.best_ask
        if bid and ask:
            return ask.price - bid.price
        return None


@dataclass
class Position:
    """
    A proposed or executed position on one leg of an arbitrage.
    """

    market: Market
    side: Literal["BUY", "SELL"]
    price: Money  # Execution price per share
    shares: Decimal  # Number of shares
    cost: Money  # Total cost (including fees)

    @property
    def notional(self) -> Money:
        """Gross position value before fees."""
        return Money(self.price.amount * self.shares)


@dataclass
class Opportunity:
    """
    A delta-neutral arbitrage opportunity across two markets.

    Structure:
    - Buy outcome X on platform A at price P_A
    - Sell outcome X on platform B at price P_B (or buy opposite outcome)
    - Net payout is fixed regardless of outcome
    """

    event_id: str
    leg_a: Position  # First leg of the trade
    leg_b: Position  # Second leg of the trade

    gross_edge: Money  # Edge before costs
    total_fees: Money  # Sum of trading fees both legs
    total_slippage: Money  # Estimated slippage both legs
    net_edge: Money  # Edge after all costs
    net_edge_pct: Percentage  # Net edge as % of capital

    capital_required: Money  # Total capital needed
    timestamp: datetime

    @property
    def is_profitable(self) -> bool:
        """Check if opportunity has positive net edge."""
        return self.net_edge > Money.zero()

    def __str__(self) -> str:
        return (
            f"Opportunity {self.event_id}: "
            f"Net edge {self.net_edge} ({self.net_edge_pct}) "
            f"on ${self.capital_required}"
        )
