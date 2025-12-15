"""Loader for mapping.yaml v2.0 with enhanced validation."""

from datetime import UTC, datetime
from pathlib import Path

import yaml
from pydantic import ValidationError

from arbscan.domain.models import Market, Platform
from arbscan.matching.schema_v2 import MappingConfigV2
from arbscan.observability.log import get_logger

logger = get_logger(__name__)


class MappingLoadError(Exception):
    """Error loading or validating mapping file."""

    pass


def load_mapping_v2(path: str | Path) -> MappingConfigV2:
    """
    Load and validate mapping.yaml v2.0.

    Args:
        path: Path to mapping.yaml file

    Returns:
        Validated MappingConfigV2

    Raises:
        MappingLoadError: If file cannot be loaded or validation fails
    """
    path = Path(path)

    if not path.exists():
        raise MappingLoadError(f"Mapping file not found: {path}")

    try:
        with open(path) as f:
            data = yaml.safe_load(f)
    except Exception as e:
        raise MappingLoadError(f"Failed to parse YAML: {e}") from e

    if not data:
        raise MappingLoadError("Mapping file is empty")

    try:
        config = MappingConfigV2.model_validate(data)
        logger.info(
            "mapping_v2_loaded",
            path=str(path),
            count=len(config.mappings),
            version=config.version,
        )
        return config
    except ValidationError as e:
        # Format validation errors nicely
        errors = []
        for error in e.errors():
            loc = " -> ".join(str(x) for x in error["loc"])
            msg = error["msg"]
            errors.append(f"{loc}: {msg}")

        error_msg = "Mapping validation failed:\n" + "\n".join(f"  - {e}" for e in errors)
        raise MappingLoadError(error_msg) from e


def validate_market_open(market: Market) -> bool:
    """
    Validate market is open (not closed/resolved).

    Args:
        market: Market to validate

    Returns:
        True if market is open, False otherwise
    """
    now = datetime.now(UTC)
    return market.close_time > now


def validate_time_to_close(market: Market, min_minutes: int) -> bool:
    """
    Validate market has sufficient time until close.

    Args:
        market: Market to validate
        min_minutes: Minimum minutes required

    Returns:
        True if market has sufficient time, False otherwise
    """
    now = datetime.now(UTC)
    time_to_close = market.close_time - now
    min_seconds = min_minutes * 60
    return time_to_close.total_seconds() >= min_seconds


def get_market_pairs(
    config: MappingConfigV2,
    markets: dict[str, Market],
) -> list[tuple[str, list[tuple[Market, Market]]]]:
    """
    Extract all valid market pairs from mappings.

    For each event with N venues, generates all possible pairs
    in both hedge directions:
    - YES(venue1) + NO(venue2)
    - NO(venue1) + YES(venue2)

    Args:
        config: Validated mapping configuration
        markets: Dict mapping market_id -> Market

    Returns:
        List of (event_id, [(market_a, market_b), ...])
    """
    result: list[tuple[str, list[tuple[Market, Market]]]] = []

    for mapping in config.mappings:
        event_id = mapping.event_id
        venues = mapping.venues
        min_minutes = mapping.time_to_close_min_minutes

        # Collect all markets for this event
        event_markets: dict[str, tuple[Market, Market]] = {}  # venue -> (yes_market, no_market)

        # Polymarket
        if venues.polymarket:
            yes_id = f"polymarket:{venues.polymarket.token_id_yes}:YES"
            no_id = f"polymarket:{venues.polymarket.token_id_no}:NO"

            yes_market = markets.get(yes_id)
            no_market = markets.get(no_id)

            if yes_market and no_market:
                # Validate markets are open and have time
                if (
                    validate_market_open(yes_market)
                    and validate_market_open(no_market)
                    and validate_time_to_close(yes_market, min_minutes)
                    and validate_time_to_close(no_market, min_minutes)
                ):
                    event_markets["polymarket"] = (yes_market, no_market)
                else:
                    logger.warning(
                        "market_validation_failed",
                        event_id=event_id,
                        venue="polymarket",
                        reason="closed or insufficient time",
                    )

        # Kalshi
        if venues.kalshi:
            ticker = venues.kalshi.ticker
            yes_id = f"kalshi:{ticker}:YES"
            no_id = f"kalshi:{ticker}:NO"

            yes_market = markets.get(yes_id)
            no_market = markets.get(no_id)

            if yes_market and no_market:
                if (
                    validate_market_open(yes_market)
                    and validate_market_open(no_market)
                    and validate_time_to_close(yes_market, min_minutes)
                    and validate_time_to_close(no_market, min_minutes)
                ):
                    event_markets["kalshi"] = (yes_market, no_market)
                else:
                    logger.warning(
                        "market_validation_failed",
                        event_id=event_id,
                        venue="kalshi",
                        reason="closed or insufficient time",
                    )

        # Opinion
        if venues.opinion:
            yes_id = f"opinion:{venues.opinion.token_id_yes}:YES"
            no_id = f"opinion:{venues.opinion.token_id_no}:NO"

            yes_market = markets.get(yes_id)
            no_market = markets.get(no_id)

            if yes_market and no_market:
                if (
                    validate_market_open(yes_market)
                    and validate_market_open(no_market)
                    and validate_time_to_close(yes_market, min_minutes)
                    and validate_time_to_close(no_market, min_minutes)
                ):
                    event_markets["opinion"] = (yes_market, no_market)
                else:
                    logger.warning(
                        "market_validation_failed",
                        event_id=event_id,
                        venue="opinion",
                        reason="closed or insufficient time",
                    )

        # Generate all valid pairs (both directions)
        pairs: list[tuple[Market, Market]] = []
        venue_names = list(event_markets.keys())

        for i, venue_a in enumerate(venue_names):
            for venue_b in venue_names[i + 1 :]:
                yes_a, no_a = event_markets[venue_a]
                yes_b, no_b = event_markets[venue_b]

                # Direction 1: YES(venue_a) + NO(venue_b)
                pairs.append((yes_a, no_b))

                # Direction 2: NO(venue_a) + YES(venue_b)
                pairs.append((no_a, yes_b))

        if pairs:
            result.append((event_id, pairs))
            logger.info(
                "event_pairs_generated",
                event_id=event_id,
                venues=venue_names,
                pair_count=len(pairs),
            )
        else:
            logger.warning(
                "no_valid_pairs",
                event_id=event_id,
                reason="missing markets or validation failed",
            )

    return result
