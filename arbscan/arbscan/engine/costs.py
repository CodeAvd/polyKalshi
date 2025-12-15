"""Fee and cost calculation."""

from decimal import Decimal

from arbscan.domain.models import Platform
from arbscan.domain.money import Money, Percentage


class CostCalculator:
    """
    Calculates trading costs (fees) for different platforms.

    Each platform has different fee structures:
    - Maker/taker fees
    - Percentage-based or fixed
    - Minimum fees
    """

    def __init__(self, fee_config: dict[Platform, dict[str, float]]) -> None:
        """
        Initialize cost calculator.

        Args:
            fee_config: Dict mapping platform -> fee configuration
                Example:
                {
                    Platform.MOCK_A: {"maker": 0.001, "taker": 0.002},
                    Platform.MOCK_B: {"maker": 0.0015, "taker": 0.0025},
                }
        """
        self.fee_config = fee_config

    def calculate_trading_fee(
        self,
        platform: Platform,
        notional: Money,
        is_maker: bool = False,
    ) -> Money:
        """
        Calculate trading fee for a trade.

        Args:
            platform: Platform where trade occurs
            notional: Gross trade amount (price * shares)
            is_maker: Whether this is a maker order (default: taker)

        Returns:
            Fee amount
        """
        if platform not in self.fee_config:
            # Default to 0 if platform not configured
            return Money.zero()

        config = self.fee_config[platform]
        fee_rate_key = "maker" if is_maker else "taker"
        fee_rate = Percentage(Decimal(str(config.get(fee_rate_key, 0))))

        return fee_rate.apply_to(notional)

    def calculate_total_cost(
        self,
        platform: Platform,
        notional: Money,
        slippage: Money,
        is_maker: bool = False,
    ) -> Money:
        """
        Calculate total cost including fees and slippage.

        Args:
            platform: Platform where trade occurs
            notional: Gross trade amount
            slippage: Estimated slippage
            is_maker: Whether this is a maker order

        Returns:
            Total cost (fees + slippage)
        """
        fee = self.calculate_trading_fee(platform, notional, is_maker)
        return fee + slippage
