"""Fee and cost calculation."""

from arbscan.domain.models import Platform
from arbscan.domain.money import Money
from arbscan.engine.fees import FeeModel, FeeModelFactory


class CostCalculator:
    """
    Calculates trading costs (fees) for different platforms.

    Each platform has different fee structures:
    - Polymarket: no fees (configurable)
    - Kalshi: formula-based fees
    - Mock platforms: simple percentage fees
    """

    def __init__(self, fee_config: dict[Platform, dict]) -> None:
        """
        Initialize cost calculator with fee models.

        Args:
            fee_config: Dict mapping platform -> fee configuration
                Example:
                {
                    Platform.POLYMARKET: {"fee_rate": 0.0},
                    Platform.KALSHI: {},  # Uses formula
                    Platform.MOCK_A: {"maker": 0.001, "taker": 0.002},
                }
        """
        self.fee_config = fee_config
        self.fee_models: dict[Platform, FeeModel] = {}

        # Create fee models for each platform
        for platform, config in fee_config.items():
            self.fee_models[platform] = FeeModelFactory.create_fee_model(
                platform, config
            )

    def calculate_trading_fee(
        self,
        platform: Platform,
        notional: Money,
        price: Money,
        is_maker: bool = False,
        **kwargs,
    ) -> Money:
        """
        Calculate trading fee for a trade.

        Args:
            platform: Platform where trade occurs
            notional: Gross trade amount (price * shares)
            price: Price per share
            is_maker: Whether this is a maker order (default: taker)
            **kwargs: Platform-specific parameters (e.g., product_ticker for Kalshi)

        Returns:
            Fee amount
        """
        # Get or create fee model for this platform
        if platform not in self.fee_models:
            config = self.fee_config.get(platform, {})
            self.fee_models[platform] = FeeModelFactory.create_fee_model(
                platform, config
            )

        fee_model = self.fee_models[platform]
        return fee_model.calculate_fee(
            notional=notional,
            price=price,
            is_maker=is_maker,
            **kwargs,
        )

    def calculate_total_cost(
        self,
        platform: Platform,
        notional: Money,
        price: Money,
        slippage: Money,
        is_maker: bool = False,
        **kwargs,
    ) -> Money:
        """
        Calculate total cost including fees and slippage.

        Args:
            platform: Platform where trade occurs
            notional: Gross trade amount
            price: Price per share
            slippage: Estimated slippage
            is_maker: Whether this is a maker order
            **kwargs: Platform-specific parameters

        Returns:
            Total cost (fees + slippage)
        """
        fee = self.calculate_trading_fee(
            platform, notional, price, is_maker, **kwargs
        )
        return fee + slippage
