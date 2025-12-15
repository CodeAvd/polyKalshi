"""Command-line interface for arbscan."""

import asyncio
import json
from pathlib import Path

import click

from arbscan.adapters.mock import MockAdapter
from arbscan.config import Config
from arbscan.domain.models import OrderBook, Platform
from arbscan.engine.costs import CostCalculator
from arbscan.engine.opportunities import OpportunityFinder
from arbscan.engine.slippage import SlippageEstimator
from arbscan.matching import MappingLoadError, load_mapping, mapping_to_dict
from arbscan.matching.manual_map import ManualMatcher
from arbscan.observability.log import get_logger, setup_logging
from arbscan.storage.db import Database


@click.group()
@click.version_option(version="0.1.0")
def main() -> None:
    """
    Arbitrage Scanner & Executor for prediction markets.

    Detects delta-neutral opportunities across platforms.
    """
    pass


@main.command()
@click.option(
    "--config",
    type=click.Path(exists=True),
    help="Path to config.yaml file",
)
@click.option(
    "--mapping",
    type=click.Path(exists=True),
    help="Path to mapping.yaml file (required for production use)",
)
@click.option(
    "--output",
    type=click.Path(),
    help="Output JSON file for opportunities",
)
@click.option(
    "--no-db",
    is_flag=True,
    help="Skip saving to database",
)
def scan(config: str | None, mapping: str | None, output: str | None, no_db: bool) -> None:
    """
    Scan for arbitrage opportunities and output results.

    This is the main command for the MVP. It:
    1. Loads config and initializes adapters
    2. Fetches markets and order books
    3. Matches markets across platforms (using mapping file if provided)
    4. Calculates opportunities with costs
    5. Outputs results (console, DB, JSON)
    """
    asyncio.run(_scan(config, mapping, output, no_db))


async def _scan(
    config_path: str | None, mapping_path: str | None, output_path: str | None, no_db: bool
) -> None:
    """Async implementation of scan command."""
    # Load config
    config = Config(config_path)
    settings = config.settings

    # Setup logging
    setup_logging(level=settings.log_level, json_logs=settings.json_logs)
    logger = get_logger(__name__)

    logger.info("arbitrage_scan_started", config_path=config_path)

    # Initialize components
    cost_calculator = CostCalculator(config.get_fee_config())
    slippage_estimator = SlippageEstimator()
    opportunity_finder = OpportunityFinder(
        cost_calculator=cost_calculator,
        slippage_estimator=slippage_estimator,
        min_edge_pct=settings.min_edge_pct,
        default_position_size=settings.position_size,
    )

    # Initialize adapters (mock for MVP)
    enabled_platforms = config.get_enabled_platforms()
    adapters: list[MockAdapter] = []
    for platform in enabled_platforms:
        if platform in [Platform.MOCK_A, Platform.MOCK_B]:
            adapter = MockAdapter(platform=platform, num_markets=10, seed=42)
            adapters.append(adapter)
            logger.info("adapter_initialized", platform=platform.value)

    if not adapters:
        logger.error("no_adapters_enabled")
        return

    # Fetch markets
    all_markets = []
    for adapter in adapters:
        markets = await adapter.get_markets()
        all_markets.extend(markets)
        logger.info("markets_fetched", platform=adapter.platform.value, count=len(markets))

    # Match markets
    if mapping_path:
        # Load and validate mapping file
        try:
            mapping_config = load_mapping(mapping_path)
            event_mapping = mapping_to_dict(mapping_config)
            logger.info(
                "mapping_file_loaded",
                path=mapping_path,
                events=len(mapping_config.mappings),
            )
        except MappingLoadError as e:
            logger.error("mapping_load_failed", error=str(e))
            click.echo(f"Error loading mapping file: {e}", err=True)
            return
    else:
        # Fallback to config or auto-generate for mock adapters
        event_mapping = config.get_event_mapping()
        if not event_mapping:
            logger.warning("no_mapping_provided", mode="auto-generate")
            # Auto-generate mapping for mock adapters
            event_mapping = {f"event_{i}": [] for i in range(5)}

    matcher = ManualMatcher(event_mapping)
    market_pairs = matcher.get_cross_platform_pairs(all_markets)
    logger.info("markets_matched", pairs=len(market_pairs))

    # Fetch order books
    order_books: dict[str, OrderBook] = {}
    for market in all_markets:
        matching_adapter = next((a for a in adapters if a.platform == market.platform), None)
        if matching_adapter:
            book = await matching_adapter.get_order_book(market)
            order_books[market.market_id] = book

    logger.info("order_books_fetched", count=len(order_books))

    # Find opportunities
    opportunities = opportunity_finder.scan_opportunities(market_pairs, order_books)
    logger.info("opportunities_found", count=len(opportunities))

    # Output results
    if opportunities:
        click.echo("\n" + "=" * 80)
        click.echo(f"Found {len(opportunities)} arbitrage opportunities")
        click.echo("=" * 80 + "\n")

        for i, opp in enumerate(opportunities, 1):
            click.echo(f"Opportunity #{i}")
            click.echo(f"  Event: {opp.event_id}")
            click.echo(f"  Leg A: {opp.leg_a.side} {opp.leg_a.shares} shares @ {opp.leg_a.price}")
            click.echo(f"         on {opp.leg_a.market.platform.value} ({opp.leg_a.market.question})")
            click.echo(f"  Leg B: {opp.leg_b.side} {opp.leg_b.shares} shares @ {opp.leg_b.price}")
            click.echo(f"         on {opp.leg_b.market.platform.value} ({opp.leg_b.market.question})")
            click.echo(f"  Gross edge: {opp.gross_edge}")
            click.echo(f"  Fees: {opp.total_fees}")
            click.echo(f"  Slippage: {opp.total_slippage}")
            click.echo(f"  Net edge: {opp.net_edge} ({opp.net_edge_pct})")
            click.echo(f"  Capital required: {opp.capital_required}")
            click.echo()

        # Save to database
        if not no_db:
            db = Database(settings.db_path)
            db.save_opportunities(opportunities)
            logger.info("opportunities_saved_to_db", path=settings.db_path)

        # Save to JSON
        if output_path:
            output_data = [
                {
                    "event_id": opp.event_id,
                    "timestamp": opp.timestamp.isoformat(),
                    "leg_a": {
                        "platform": opp.leg_a.market.platform.value,
                        "market_id": opp.leg_a.market.market_id,
                        "side": opp.leg_a.side,
                        "price": str(opp.leg_a.price),
                        "shares": str(opp.leg_a.shares),
                    },
                    "leg_b": {
                        "platform": opp.leg_b.market.platform.value,
                        "market_id": opp.leg_b.market.market_id,
                        "side": opp.leg_b.side,
                        "price": str(opp.leg_b.price),
                        "shares": str(opp.leg_b.shares),
                    },
                    "net_edge": str(opp.net_edge),
                    "net_edge_pct": str(opp.net_edge_pct),
                    "capital_required": str(opp.capital_required),
                }
                for opp in opportunities
            ]

            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w") as f:
                json.dump(output_data, f, indent=2)

            logger.info("opportunities_saved_to_json", path=output_path)
    else:
        click.echo("\nNo profitable opportunities found.")

    logger.info("arbitrage_scan_completed")


@main.command()
@click.option(
    "--config",
    type=click.Path(exists=True),
    help="Path to config.yaml file",
)
@click.option(
    "--limit",
    type=int,
    default=20,
    help="Number of recent opportunities to show",
)
def history(config: str | None, limit: int) -> None:
    """
    Show historical opportunities from the database.
    """
    cfg = Config(config)
    db = Database(cfg.settings.db_path)

    records = db.get_recent_opportunities(limit=limit)

    if not records:
        click.echo("No opportunities found in database.")
        return

    click.echo(f"\nShowing {len(records)} most recent opportunities:\n")

    for record in records:
        click.echo(f"ID: {record['id']}")
        click.echo(f"  Event: {record['event_id']}")
        click.echo(f"  Time: {record['timestamp']}")
        click.echo(f"  Net edge: ${record['net_edge']:.2f} ({record['net_edge_pct']:.2%})")
        click.echo(f"  Capital: ${record['capital_required']:.2f}")
        click.echo(f"  Legs: {record['leg_a']} <-> {record['leg_b']}")
        click.echo()


if __name__ == "__main__":
    main()
