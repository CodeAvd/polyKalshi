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
from arbscan.engine.opportunities_mvp import MVPOpportunityFinder
from arbscan.engine.slippage import SlippageEstimator
from arbscan.matching import MappingLoadError, load_mapping, mapping_to_dict
from arbscan.matching.loader_v2 import load_mapping_v2, get_market_pairs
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
@click.option(
    "--min-edge-pct",
    type=float,
    help="Minimum edge %% (0.05 = 5%%, overrides config)",
)
@click.option(
    "--max-edge-pct",
    type=float,
    help="Maximum edge %% (None = no max, overrides config)",
)
@click.option(
    "--target-contracts",
    type=int,
    help="Target contracts per leg (overrides config)",
)
@click.option(
    "--max-slippage-bps",
    type=int,
    help="Max slippage in bps (overrides config)",
)
@click.option(
    "--min-time-to-close-hours",
    type=float,
    help="Min hours to close (overrides config)",
)
@click.option(
    "--show-all",
    is_flag=True,
    help="Show all opportunities (ignore edge thresholds)",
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
    min_edge_pct: float | None,
    max_edge_pct: float | None,
    target_contracts: int | None,
    max_slippage_bps: int | None,
    min_time_to_close_hours: float | None,
    show_all: bool,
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
        _scan(
            config,
            mapping,
            output,
            no_db,
            loop,
            interval,
            max_iterations,
            max_quote_age_ms,
            min_edge_pct,
            max_edge_pct,
            target_contracts,
            max_slippage_bps,
            min_time_to_close_hours,
            show_all,
        )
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
    min_edge_pct_override: float | None,
    max_edge_pct_override: float | None,
    target_contracts_override: int | None,
    max_slippage_bps_override: int | None,
    min_time_to_close_hours_override: float | None,
    show_all: bool,
) -> None:
    """Async implementation of scan command."""
    import time
    from datetime import datetime, timedelta, UTC

    # Load config
    config = Config(config_path)
    settings = config.settings

    # Apply CLI overrides
    if min_edge_pct_override is not None:
        settings.min_edge_pct = min_edge_pct_override
    if max_edge_pct_override is not None:
        settings.max_edge_pct = max_edge_pct_override
    if target_contracts_override is not None:
        settings.target_contracts = target_contracts_override
    if max_slippage_bps_override is not None:
        settings.max_slippage_bps = max_slippage_bps_override
    if min_time_to_close_hours_override is not None:
        settings.min_time_to_close_minutes = int(min_time_to_close_hours_override * 60)
    
    # Show all mode: expand edge range dramatically
    if show_all:
        settings.min_edge_pct = -1.0  # Show negative edge too
        settings.max_edge_pct = 10.0  # Show even absurd opportunities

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

    # Detect mapping version
    use_v2_loader = False
    if mapping_path:
        try:
            import yaml
            from pathlib import Path
            
            with open(Path(mapping_path)) as f:
                data = yaml.safe_load(f)
                if data and data.get("version") == "2.0":
                    use_v2_loader = True
        except Exception:
            pass  # Fall back to v1 loader
    
    # Load mapping configuration
    if not mapping_path:
        # Fallback to config or auto-generate for mock adapters
        event_mapping = config.get_event_mapping()
        if not event_mapping:
            logger.warning("no_mapping_provided", mode="auto-generate")
            event_mapping = {f"event_{i}": [] for i in range(5)}
        matcher = ManualMatcher(event_mapping)
        use_v2_loader = False
    elif use_v2_loader:
        # V2 loader with full integration
        try:
            mapping_config_v2 = load_mapping_v2(mapping_path)
            logger.info(
                "mapping_v2_loaded",
                path=mapping_path,
                events=len(mapping_config_v2.mappings),
            )
        except MappingLoadError as e:
            logger.error("mapping_load_failed", error=str(e))
            click.echo(f"Error loading mapping file: {e}", err=True)
            return
    else:
        # V1 loader (legacy)
        try:
            mapping_config = load_mapping(mapping_path)
            event_mapping = mapping_to_dict(mapping_config)
            matcher = ManualMatcher(event_mapping)
            logger.info(
                "mapping_file_loaded",
                path=mapping_path,
                events=len(mapping_config.mappings),
            )
        except MappingLoadError as e:
            logger.error("mapping_load_failed", error=str(e))
            click.echo(f"Error loading mapping file: {e}", err=True)
            return

    # Main scan logic wrapped in function for loop mode
    async def run_single_scan(iteration: int | None = None) -> tuple[list, dict]:
        """Run a single scan iteration."""
        iter_prefix = f"[iter {iteration}] " if iteration is not None else ""

        # Re-fetch markets each iteration (in case they change)
        scan_markets = []
        for adapter in adapters:
            markets = await adapter.get_markets()
            scan_markets.extend(markets)

        # Match markets based on loader version
        if use_v2_loader:
            # Build market lookup from adapters
            markets_by_id = {
                f"{m.platform.value}:{m.market_id}:{m.outcome.value}": m
                for m in scan_markets
            }
            
            # Get pairs from v2 loader
            event_pairs = get_market_pairs(mapping_config_v2, markets_by_id)
            
            # Flatten pairs for opportunity finder
            all_pairs = []
            for event_id, pairs in event_pairs:
                all_pairs.extend(pairs)
            
            market_pairs = all_pairs
            logger.info(f"{iter_prefix}v2_markets_matched", pairs=len(market_pairs))
        else:
            # V1 matcher (legacy)
            market_pairs = matcher.get_cross_platform_pairs(scan_markets)
            logger.info(f"{iter_prefix}markets_matched", pairs=len(market_pairs))

        # Fetch order books (with batch optimization for Polymarket)
        order_books: dict[str, OrderBook] = {}
        stale_count = 0
        now = datetime.now(UTC)
        max_age = timedelta(milliseconds=max_quote_age_ms)

        # Separate Polymarket and Kalshi markets
        pm_markets = [m for m in scan_markets if m.platform == Platform.POLYMARKET]
        kalshi_markets = [m for m in scan_markets if m.platform == Platform.KALSHI]
        other_markets = [
            m for m in scan_markets 
            if m.platform not in [Platform.POLYMARKET, Platform.KALSHI]
        ]

        # Batch fetch Polymarket books
        pm_adapter = next((a for a in adapters if a.platform == Platform.POLYMARKET), None)
        if pm_adapter and pm_markets:
            pm_books = await pm_adapter.get_order_books_batch(pm_markets)
            order_books.update(pm_books)

        # Fetch Kalshi books individually (no batch API)
        kalshi_adapter = next((a for a in adapters if a.platform == Platform.KALSHI), None)
        if kalshi_adapter:
            for market in kalshi_markets:
                book = await kalshi_adapter.get_order_book(market)
                order_books[market.market_id] = book

        # Fetch other platform books individually
        for market in other_markets:
            matching_adapter = next(
                (a for a in adapters if a.platform == market.platform), None
            )
            if matching_adapter:
                book = await matching_adapter.get_order_book(market)
                order_books[market.market_id] = book

        # Filter stale books
        filtered_books = {}
        for market_id, book in order_books.items():
            age = now - book.timestamp
            if age > max_age:
                stale_count += 1
                logger.debug(
                    "filtered_stale",
                    market_id=market_id,
                    age_ms=int(age.total_seconds() * 1000),
                )
            else:
                filtered_books[market_id] = book
        
        order_books = filtered_books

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

        # Initialize MVP opportunity finder
        mvp_finder = MVPOpportunityFinder(
            cost_calculator=cost_calculator,
            target_contracts=settings.target_contracts,
            min_edge_pct=settings.min_edge_pct,
            max_edge_pct=settings.max_edge_pct,
            min_time_to_close_hours=settings.min_time_to_close_minutes / 60.0,
        )

        # Find opportunities with rejection stats
        opportunities, rejection_stats = mvp_finder.scan_opportunities(
            market_pairs, order_books, return_stats=True
        )
        logger.info(f"{iter_prefix}opportunities_found", count=len(opportunities))

        return opportunities, {"rejection_stats": rejection_stats}

    # Run scan (single or loop)
    scan_stats = None
    if not loop_mode:
        # Single scan
        opportunities, scan_stats = await run_single_scan()
    else:
        # Continuous loop mode
        iteration = 0
        opportunities = []
        last_stats = None

        try:
            while max_iterations is None or iteration < max_iterations:
                iteration += 1
                scan_start = time.time()

                logger.info("scan_iteration_start", iteration=iteration)

                try:
                    iter_opportunities, iter_stats = await run_single_scan(iteration)
                    opportunities.extend(iter_opportunities)  # Accumulate all opportunities
                    last_stats = iter_stats  # Keep last stats for summary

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
                    # MVP opportunities need conversion for old DB schema
                    # For now, skip DB save for MVP opportunities
                    # TODO: Update database schema for MVP opportunities
                    pass

                # Sleep until next interval (unless last iteration)
                if max_iterations is None or iteration < max_iterations:
                    sleep_time = max(0, interval_seconds - (time.time() - scan_start))
                    if sleep_time > 0:
                        logger.debug("sleeping", seconds=round(sleep_time, 1))
                        await asyncio.sleep(sleep_time)

        except KeyboardInterrupt:
            logger.info("scan_loop_interrupted", iterations_completed=iteration)

        logger.info("scan_loop_complete", total_iterations=iteration)
        scan_stats = last_stats

    # Output results
    if opportunities:
        click.echo("\n" + "=" * 80)
        click.echo(f"Found {len(opportunities)} arbitrage opportunities")
        click.echo("=" * 80 + "\n")

        for i, opp in enumerate(opportunities, 1):
            # Determine if this is a suspicious opportunity
            edge_pct = float(opp.edge_net_pct.value)
            if edge_pct > 0.20:
                banner = "⚠️  SUSPICIOUS (>20% edge - needs manual review)"
            elif edge_pct >= settings.min_edge_pct:
                banner = "🔥 FLAGGED"
            else:
                banner = ""
            
            click.echo(f"Opportunity #{i} {banner}")
            click.echo(f"  Event: {opp.event_id}")
            click.echo(f"  Hedge: {opp.leg_1_outcome.value}@{opp.leg_1_venue} + {opp.leg_2_outcome.value}@{opp.leg_2_venue}")
            click.echo(f"  Leg 1: {opp.leg_1_outcome.value} @ ${opp.leg_1_price_exec} on {opp.leg_1_venue}")
            click.echo(f"  Leg 2: {opp.leg_2_outcome.value} @ ${opp.leg_2_price_exec} on {opp.leg_2_venue}")
            click.echo(f"  Costs: fees=${opp.total_fees}, slippage=${opp.total_slippage}, rounding=${opp.total_rounding}")
            click.echo(f"  Net edge: ${opp.edge_net} ({opp.edge_net_pct.value * 100:.2f}%)")
            click.echo(f"  Liquidity: {'✓' if opp.is_fully_fillable else '⚠'} ${opp.actual_size} / ${opp.target_size}")
            click.echo(f"  Time to close: {opp.time_to_close_hours:.1f}h")
            click.echo()

        # Save to JSON
        if output_path:
            output_data = [opp.to_dict() for opp in opportunities]

            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w") as f:
                json.dump(output_data, f, indent=2)

            logger.info("opportunities_saved_to_json", path=output_path)
    else:
        click.echo("\nNo profitable opportunities found.")

    # Display rejection stats summary
    if scan_stats and "rejection_stats" in scan_stats:
        click.echo("\n" + "=" * 80)
        click.echo("SCAN SUMMARY")
        click.echo("=" * 80)
        click.echo(scan_stats["rejection_stats"].get_summary())
        click.echo()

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
