"""Command-line interface for arbscan."""

import asyncio
import json
from pathlib import Path

import click

from arbscan.adapters.base import PlatformAdapter
from arbscan.adapters.kalshi import KalshiAdapter
from arbscan.adapters.mock import MockAdapter
from arbscan.adapters.polymarket import PolymarketAdapter
from arbscan.config import Config
from arbscan.domain.models import OrderBook, Platform
from arbscan.engine.costs import CostCalculator
from arbscan.engine.opportunities import OpportunityFinder
from arbscan.engine.slippage import SlippageEstimator
from arbscan.matching import MappingLoadError, load_mapping, mapping_to_dict
from arbscan.matching.loader_v2 import load_mapping_v2
from arbscan.matching.manual_map import ManualMatcher
from arbscan.observability.log import get_logger, setup_logging
from arbscan.storage.db import Database
from arbscan.storage.snapshots import SnapshotDatabase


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
@click.option(
    "--loop",
    is_flag=True,
    help="Run continuously in loop mode",
)
@click.option(
    "--interval",
    type=int,
    default=60,
    help="Seconds between scans in loop mode (default: 60)",
)
@click.option(
    "--max-iterations",
    type=int,
    help="Max iterations in loop mode (for testing)",
)
@click.option(
    "--max-quote-age-ms",
    type=int,
    default=5000,
    help="Max quote age in milliseconds (default: 5000)",
)
def scan(
    config: str | None,
    mapping: str | None,
    output: str | None,
    no_db: bool,
    loop: bool,
    interval: int,
    max_iterations: int | None,
    max_quote_age_ms: int,
) -> None:
    """
    Scan for arbitrage opportunities and output results.

    This is the main command for the MVP. It:
    1. Loads config and initializes adapters
    2. Fetches markets and order books
    3. Matches markets across platforms (using mapping file if provided)
    4. Calculates opportunities with costs
    5. Outputs results (console, DB, JSON)

    Loop mode (--loop):
    - Runs continuously with --interval seconds between scans
    - Use --max-iterations for testing (limits number of loops)
    - Filters stale quotes using --max-quote-age-ms
    """
    asyncio.run(
        _scan(config, mapping, output, no_db, loop, interval, max_iterations, max_quote_age_ms)
    )


async def _scan(
    config_path: str | None,
    mapping_path: str | None,
    output_path: str | None,
    no_db: bool,
    loop_mode: bool,
    interval_seconds: int,
    max_iterations: int | None,
    max_quote_age_ms: int,
) -> None:
    """Async implementation of scan command."""
    import time
    from datetime import datetime, timedelta, UTC

    # Load config
    config = Config(config_path)
    settings = config.settings

    # Setup logging
    setup_logging(level=settings.log_level, json_logs=settings.json_logs)
    logger = get_logger(__name__)

    logger.info(
        "arbitrage_scan_started",
        config_path=config_path,
        loop_mode=loop_mode,
        interval=interval_seconds if loop_mode else None,
    )

    # Initialize components
    cost_calculator = CostCalculator(config.get_fee_config())
    slippage_estimator = SlippageEstimator()
    opportunity_finder = OpportunityFinder(
        cost_calculator=cost_calculator,
        slippage_estimator=slippage_estimator,
        min_edge_pct=settings.min_edge_pct,
        default_position_size=settings.position_size,
    )

    # Initialize adapters
    enabled_platforms = config.get_enabled_platforms()
    adapters: list[PlatformAdapter] = []
    for platform in enabled_platforms:
        if platform in [Platform.MOCK_A, Platform.MOCK_B]:
            adapter = MockAdapter(platform=platform, num_markets=10, seed=42)
            adapters.append(adapter)
            logger.info("adapter_initialized", platform=platform.value, type="mock")
        elif platform == Platform.POLYMARKET:
            adapter = PolymarketAdapter(platform=platform)
            adapters.append(adapter)
            logger.info("adapter_initialized", platform=platform.value, type="polymarket")
        elif platform == Platform.KALSHI:
            adapter = KalshiAdapter(platform=platform)
            adapters.append(adapter)
            logger.info("adapter_initialized", platform=platform.value, type="kalshi")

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
    use_v2_loader = False
    if mapping_path:
        # Detect if using v2 schema by checking file content
        try:
            import yaml
            from pathlib import Path
            
            with open(Path(mapping_path)) as f:
                data = yaml.safe_load(f)
                if data and data.get("version") == "2.0":
                    use_v2_loader = True
        except Exception:
            pass  # Fall back to v1 loader
        
        # Load and validate mapping file
        try:
            if use_v2_loader:
                logger.info("using_v2_loader", path=mapping_path)
                # V2 loader not yet integrated with matcher - TODO
                # For now, fall back to v1
                click.echo("V2 mapping detected but not yet fully integrated. Use v1 for now.", err=True)
                return
            else:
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

    # Main scan logic wrapped in function for loop mode
    async def run_single_scan(iteration: int | None = None) -> list:
        """Run a single scan iteration."""
        iter_prefix = f"[iter {iteration}] " if iteration is not None else ""

        # Re-fetch markets each iteration (in case they change)
        scan_markets = []
        for adapter in adapters:
            markets = await adapter.get_markets()
            scan_markets.extend(markets)

        market_pairs = matcher.get_cross_platform_pairs(scan_markets)
        logger.info(f"{iter_prefix}markets_matched", pairs=len(market_pairs))

        # Fetch order books
        order_books: dict[str, OrderBook] = {}
        stale_count = 0
        now = datetime.now(UTC)
        max_age = timedelta(milliseconds=max_quote_age_ms)

        for market in scan_markets:
            matching_adapter = next(
                (a for a in adapters if a.platform == market.platform), None
            )
            if matching_adapter:
                book = await matching_adapter.get_order_book(market)

                # Check staleness
                age = now - book.timestamp
                if age > max_age:
                    stale_count += 1
                    logger.debug(
                        "filtered_stale",
                        market_id=market.market_id,
                        age_ms=int(age.total_seconds() * 1000),
                    )
                    continue  # Skip stale quotes

                order_books[market.market_id] = book

        logger.info(
            f"{iter_prefix}order_books_fetched",
            count=len(order_books),
            stale_filtered=stale_count,
        )

        # Save quote snapshots for research (if not disabled)
        if not no_db and order_books:
            snapshot_db = SnapshotDatabase(settings.db_path.replace(".db", "_snapshots.db"))
            snapshot_db.save_snapshots(list(order_books.values()), top_n_levels=5)
            logger.debug(f"{iter_prefix}snapshots_saved", count=len(order_books))

        # Find opportunities
        opportunities = opportunity_finder.scan_opportunities(market_pairs, order_books)
        logger.info(f"{iter_prefix}opportunities_found", count=len(opportunities))

        return opportunities

    # Run scan (single or loop)
    if not loop_mode:
        # Single scan
        opportunities = await run_single_scan()
    else:
        # Continuous loop mode
        iteration = 0
        opportunities = []

        try:
            while max_iterations is None or iteration < max_iterations:
                iteration += 1
                scan_start = time.time()

                logger.info("scan_iteration_start", iteration=iteration)

                try:
                    iter_opportunities = await run_single_scan(iteration)
                    opportunities.extend(iter_opportunities)  # Accumulate all opportunities

                    scan_duration = time.time() - scan_start
                    logger.info(
                        "scan_iteration_complete",
                        iteration=iteration,
                        duration_s=round(scan_duration, 2),
                        found=len(iter_opportunities),
                    )

                except Exception as e:
                    logger.error(
                        "scan_iteration_error", iteration=iteration, error=str(e), exc_info=True
                    )

                # Save opportunities from this iteration if any
                if iter_opportunities and not no_db:
                    db = Database(settings.db_path)
                    db.save_opportunities(iter_opportunities)

                # Sleep until next interval (unless last iteration)
                if max_iterations is None or iteration < max_iterations:
                    sleep_time = max(0, interval_seconds - (time.time() - scan_start))
                    if sleep_time > 0:
                        logger.debug("sleeping", seconds=round(sleep_time, 1))
                        await asyncio.sleep(sleep_time)

        except KeyboardInterrupt:
            logger.info("scan_loop_interrupted", iterations_completed=iteration)

        logger.info("scan_loop_complete", total_iterations=iteration)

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


@main.command()
@click.option(
    "--config",
    type=click.Path(exists=True),
    help="Path to config.yaml file",
)
def venues(config: str | None) -> None:
    """
    Check health of all configured venue adapters.
    """

    async def _check_venues() -> None:
        from arbscan.observability.log import setup_logging

        cfg = Config(config)
        setup_logging(level=cfg.settings.log_level, json_logs=False)

        enabled_platforms = cfg.get_enabled_platforms()
        adapters: list[PlatformAdapter] = []

        for platform in enabled_platforms:
            if platform in [Platform.MOCK_A, Platform.MOCK_B]:
                adapter = MockAdapter(platform=platform, num_markets=10, seed=42)
                adapters.append(adapter)
            elif platform == Platform.POLYMARKET:
                adapter = PolymarketAdapter(platform=platform)
                adapters.append(adapter)
            elif platform == Platform.KALSHI:
                adapter = KalshiAdapter(platform=platform)
                adapters.append(adapter)

        click.echo("\nVenue Health Check:\n")
        click.echo(f"{'Platform':<15} {'Status':<10} {'Markets':<10} {'Details'}")
        click.echo("-" * 60)

        for adapter in adapters:
            try:
                healthy = await adapter.health_check()
                markets = await adapter.get_markets()
                status = "✓ OK" if healthy else "✗ FAIL"
                details = f"{len(markets)} markets" if healthy else "Unreachable"

                click.echo(f"{adapter.platform.value:<15} {status:<10} {len(markets):<10} {details}")
            except Exception as e:
                click.echo(f"{adapter.platform.value:<15} {'✗ ERROR':<10} {0:<10} {str(e)}")

    asyncio.run(_check_venues())


if __name__ == "__main__":
    main()
