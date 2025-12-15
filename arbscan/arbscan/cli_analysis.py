"""Analysis commands for historical data."""

import click

from arbscan.config import Config
from arbscan.storage.db import Database
from arbscan.storage.snapshots import SnapshotDatabase


@click.group()
def analysis() -> None:
    """Analysis commands for historical data."""
    pass


@analysis.command()
@click.option("--hours", type=int, default=24, help="Look back N hours")
@click.option("--platform", type=str, help="Filter by platform")
@click.option("--market-id", type=str, help="Filter by market ID")
@click.option("--limit", type=int, default=100, help="Max records")
def spreads(hours: int, platform: str | None, market_id: str | None, limit: int) -> None:
    """Show historical spread data."""
    config = Config()
    snapshot_db = SnapshotDatabase(
        config.settings.db_path.replace(".db", "_snapshots.db")
    )

    records = snapshot_db.get_spread_history(
        market_id=market_id, platform=platform, hours=hours, limit=limit
    )

    if not records:
        click.echo("No spread data found.")
        return

    click.echo(f"\nFound {len(records)} spread records:\n")
    click.echo(f"{'Timestamp':<20} {'Platform':<10} {'Market':<15} {'Mid':<8} {'Spread':<8}")
    click.echo("-" * 80)

    for record in records[:20]:  # Show first 20
        click.echo(
            f"{record['timestamp'][:19]:<20} "
            f"{record['platform']:<10} "
            f"{record['market_id']:<15} "
            f"{record['mid_price'] or 'N/A':<8.4f} "
            f"{record['spread'] or 'N/A':<8.4f}"
        )

    if len(records) > 20:
        click.echo(f"\n... and {len(records) - 20} more records")


@analysis.command()
@click.option("--hours", type=int, default=24, help="Look back N hours")
def stats(hours: int) -> None:
    """Show snapshot statistics."""
    config = Config()
    snapshot_db = SnapshotDatabase(
        config.settings.db_path.replace(".db", "_snapshots.db")
    )

    counts = snapshot_db.get_snapshot_count(hours=hours)

    if not counts:
        click.echo(f"No snapshots found in last {hours} hours.")
        return

    click.echo(f"\nSnapshot counts (last {hours} hours):\n")
    for platform, count in counts.items():
        click.echo(f"  {platform}: {count} snapshots")

    total = sum(counts.values())
    click.echo(f"\nTotal: {total} snapshots")


if __name__ == "__main__":
    analysis()
