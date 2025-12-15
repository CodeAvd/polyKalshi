"""Fee models for different platforms."""

from abc import ABC, abstractmethod
from decimal import Decimal
import math

from arbscan.domain.models import Platform
from arbscan.domain.money import Money, Percentage


class FeeModel(ABC):
    """Abstract base class for platform-specific fee models."""

    @abstractmethod
    def calculate_fee(
        self,
        notional: Money,
        price: Money,
        is_maker: bool = False,
        **kwargs,
    ) -> Money:
        """
        Calculate trading fee.

        Args:
            notional: Gross trade amount (price * shares)
            price: Price per share
            is_maker: Whether this is a maker order
            **kwargs: Platform-specific parameters

        Returns:
            Fee amount
        """
        pass


class PercentageFeeModel(FeeModel):
    """
    Simple percentage-based fee model.

    Used for platforms with flat percentage fees (e.g., mock platforms).
    """

    def __init__(self, maker_rate: float, taker_rate: float):
        """
        Initialize percentage fee model.

        Args:
            maker_rate: Maker fee rate (e.g., 0.001 = 0.1%)
            taker_rate: Taker fee rate (e.g., 0.002 = 0.2%)
        """
        self.maker_rate = Percentage(Decimal(str(maker_rate)))
        self.taker_rate = Percentage(Decimal(str(taker_rate)))

    def calculate_fee(
        self,
        notional: Money,
        price: Money,
        is_maker: bool = False,
        **kwargs,
    ) -> Money:
        """Calculate percentage-based fee."""
        rate = self.maker_rate if is_maker else self.taker_rate
        return rate.apply_to(notional)


class PolymarketFeeModel(FeeModel):
    """
    Polymarket fee model.

    According to Polymarket documentation:
    - No trading fees for buying/selling shares on CLOB
    - Configurable "operational costs" for transfers, gas, etc.

    Trading fees: Set via config (default: 0.0)
    Operational costs: Separate bucket for realism (transfers, gas, etc.)

    Reference: https://docs.polymarket.com
    """

    def __init__(
        self,
        trading_fee_rate: float = 0.0,
        operational_cost_per_trade: float = 0.0,
    ):
        """
        Initialize Polymarket fee model.

        Args:
            trading_fee_rate: Trading fee as percentage (default: 0.0 = no fees)
                            Can be set via config if needed
            operational_cost_per_trade: Fixed operational cost per trade in USD
                                       (e.g., gas fees, transfer costs)
                                       Default: 0.0
        """
        self.trading_fee_rate = Percentage(Decimal(str(trading_fee_rate)))
        self.operational_cost = Money(operational_cost_per_trade)

    def calculate_fee(
        self,
        notional: Money,
        price: Money,
        is_maker: bool = False,
        **kwargs,
    ) -> Money:
        """
        Calculate Polymarket fee (default: zero trading fee + optional operational cost).

        Returns:
            Total fee (trading fee + operational cost)
        """
        trading_fee = self.trading_fee_rate.apply_to(notional)
        return trading_fee + self.operational_cost


class KalshiFeeModel(FeeModel):
    """
    Kalshi fee model with formula-based calculation.

    Fee formula (from Kalshi documentation):
    - Taker fee: fees = round_up(0.07 × C × P × (1 - P))
    - Maker fee: fees = round_up(0.0175 × C × P × (1 - P))

    Where:
    - C = number of contracts (shares)
    - P = price per contract (0 to 1.00)
    - round_up = round up to the next cent

    Special products (INX, NASDAQ100) use different coefficients:
    - Taker: 0.035 instead of 0.07
    - Maker: 0.00875 instead of 0.0175

    Reference: https://kalshi.com/fees
    """

    # Standard coefficients
    STANDARD_TAKER_COEF = Decimal("0.07")
    STANDARD_MAKER_COEF = Decimal("0.0175")

    # Special product coefficients (INX, NASDAQ100)
    SPECIAL_TAKER_COEF = Decimal("0.035")
    SPECIAL_MAKER_COEF = Decimal("0.00875")

    # Products that use special coefficients
    SPECIAL_PRODUCTS = {"INX", "NASDAQ100"}

    def __init__(self):
        """Initialize Kalshi fee model."""
        pass

    def _round_up_to_cent(self, amount: Decimal) -> Decimal:
        """
        Round up to the next cent.

        Args:
            amount: Amount in dollars

        Returns:
            Amount rounded up to nearest cent
        """
        # Multiply by 100, ceiling, divide by 100
        cents = amount * 100
        return Decimal(math.ceil(cents)) / 100

    def calculate_fee(
        self,
        notional: Money,
        price: Money,
        is_maker: bool = False,
        **kwargs,
    ) -> Money:
        """
        Calculate Kalshi fee using the formula.

        MVP CONTRACT-BASED FEE CALCULATION:
        - Input: contracts (C) and price per contract (P)
        - Formula: fee = coef × C × P × (1 - P)
        - We receive notional = C × P, so: fee = coef × notional × (1 - P)

        Args:
            notional: Gross trade amount (C × P in Kalshi terms = contracts × price)
            price: Price per contract (P in Kalshi terms, MUST be in [0, 1])
            is_maker: Whether this is a maker order
            **kwargs: Can include 'product_ticker' for special products

        Returns:
            Fee amount (rounded up to next cent)
        """
        # Extract product ticker if provided
        product_ticker = kwargs.get("product_ticker", "")

        # Determine if this is a special product
        is_special = any(
            special in product_ticker.upper() for special in self.SPECIAL_PRODUCTS
        )

        # Select coefficient
        if is_special:
            coef = self.SPECIAL_MAKER_COEF if is_maker else self.SPECIAL_TAKER_COEF
        else:
            coef = self.STANDARD_MAKER_COEF if is_maker else self.STANDARD_TAKER_COEF

        # MVP CONTRACT-BASED FEE CALCULATION:
        # Given: notional = C × P (contracts times price per contract)
        # Formula: fee = coef × C × P × (1 - P)
        # Simplifies to: fee = coef × notional × (1 - P)
        
        # Price normalization check (MVP requirement)
        if price.amount < 0 or price.amount > 1:
            raise ValueError(
                f"Price normalization violation in fee calculation: "
                f"price={price.amount} must be in [0, 1]"
            )

        if price.amount == 0:
            return Money.zero()

        # Calculate (1 - P)
        one_minus_p = Decimal("1") - price.amount

        # Calculate fee = coef × notional × (1 - P)
        fee_amount = coef * notional.amount * one_minus_p

        # Round up to next cent
        fee_rounded = self._round_up_to_cent(fee_amount)

        return Money(fee_rounded)


class FeeModelFactory:
    """Factory for creating platform-specific fee models."""

    @staticmethod
    def create_fee_model(
        platform: Platform,
        config: dict | None = None,
    ) -> FeeModel:
        """
        Create appropriate fee model for a platform.

        Args:
            platform: Platform enum
            config: Optional configuration dict with fee parameters

        Returns:
            FeeModel instance
        """
        config = config or {}

        if platform == Platform.POLYMARKET:
            # Polymarket: default no trading fees, optional operational costs
            trading_fee_rate = config.get("trading_fee_rate", 0.0)
            operational_cost = config.get("operational_cost_per_trade", 0.0)
            return PolymarketFeeModel(
                trading_fee_rate=trading_fee_rate,
                operational_cost_per_trade=operational_cost,
            )

        elif platform == Platform.KALSHI:
            # Kalshi: formula-based fees
            return KalshiFeeModel()

        elif platform in (Platform.MOCK_A, Platform.MOCK_B):
            # Mock platforms: percentage-based fees
            maker_rate = config.get("maker", 0.001)
            taker_rate = config.get("taker", 0.002)
            return PercentageFeeModel(maker_rate=maker_rate, taker_rate=taker_rate)

        else:
            # Default: no fees
            return PolymarketFeeModel(fee_rate=0.0)
