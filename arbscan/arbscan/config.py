"""Configuration management."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from arbscan.domain.models import Platform


class Settings(BaseSettings):
    """
    Application settings loaded from environment and config file.

    Environment variables take precedence over config file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Logging
    log_level: str = Field(default="INFO", description="Log level")
    json_logs: bool = Field(default=False, description="Output JSON logs")

    # Database
    db_path: str = Field(default="data/arbscan.db", description="Path to SQLite database")

    # Scanning
    min_edge_pct: float = Field(default=0.01, description="Minimum net edge percentage (0.01 = 1%)")
    position_size: float = Field(default=1000.0, description="Default position size in USD")
    scan_interval: int = Field(default=60, description="Seconds between scans")

    # API Keys (if needed later for real platforms)
    polymarket_api_key: str | None = Field(default=None, description="Polymarket API key")
    kalshi_api_key: str | None = Field(default=None, description="Kalshi API key")


class Config:
    """
    Configuration loader that combines settings with config file.
    """

    def __init__(self, config_path: str | Path | None = None) -> None:
        """
        Load configuration.

        Args:
            config_path: Path to YAML config file (optional)
        """
        self.settings = Settings()
        self.config_data: dict[str, Any] = {}

        if config_path:
            self.config_path = Path(config_path)
            if self.config_path.exists():
                with open(self.config_path) as f:
                    self.config_data = yaml.safe_load(f) or {}

    def get_fee_config(self) -> dict[Platform, dict]:
        """
        Get fee configuration for platforms.

        Returns:
            Dict mapping platform -> fee config
            - Polymarket: {"trading_fee_rate": 0.0, "operational_cost_per_trade": 0.0}
            - Kalshi: {} (uses formula-based fees: 0.07 × C × P × (1-P) taker, 0.0175 maker)
            - Mock platforms: {"maker": X, "taker": Y}
        """
        default_fees = {
            Platform.POLYMARKET: {
                "trading_fee_rate": 0.0,  # No trading fees on CLOB
                "operational_cost_per_trade": 0.0,  # Optional: gas, transfers
            },
            Platform.KALSHI: {},  # Formula-based fees (hardcoded in model)
            Platform.MOCK_A: {"maker": 0.001, "taker": 0.002},
            Platform.MOCK_B: {"maker": 0.0015, "taker": 0.0025},
        }

        fee_config = self.config_data.get("fees", default_fees)

        # Convert string keys to Platform enum
        result: dict[Platform, dict] = {}
        for platform_str, fees in fee_config.items():
            try:
                platform = Platform(platform_str)
                result[platform] = fees
            except ValueError:
                continue

        return result

    def get_event_mapping(self) -> dict[str, list[str]]:
        """
        Get manual event mapping.

        Returns:
            Dict mapping event_id -> list of market_ids
        """
        mapping: dict[str, list[str]] = self.config_data.get("event_mapping", {})
        return mapping

    def get_enabled_platforms(self) -> list[Platform]:
        """
        Get list of enabled platforms.

        Returns:
            List of Platform enums
        """
        platforms_config = self.config_data.get("platforms", ["mock_a", "mock_b"])

        platforms: list[Platform] = []
        for platform_str in platforms_config:
            try:
                platforms.append(Platform(platform_str))
            except ValueError:
                continue

        return platforms
