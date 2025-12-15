#!/usr/bin/env python3
"""
MVP Audit Scanner - End-to-end with proper units.

CONVENTIONS (strictly enforced):
- price: dollars per contract, range [0, 1]
- contracts: integer count (same across both platforms)
- notional: price × contracts (dollars)
- edge_per_contract: 1 - (p1 + p2 + cost_per_contract)
- edge_total: contracts × edge_per_contract

Kalshi fees (dollars, rounded up to cent):
  taker: ceil(0.07 × C × P × (1 - P))
  maker: ceil(0.0175 × C × P × (1 - P))

Usage:
    python mvp_audit_scan.py --mapping mapping.v2.yaml --target-contracts 10
"""

import asyncio
from decimal import Decimal
from pathlib import Path

import click

from arbscan.adapters.kalshi import KalshiAdapter
from arbscan.adapters.polymarket import PolymarketAdapter
from arbscan.config import Config
from arbscan.domain.models import Platform
from arbscan.engine.costs import CostCalculator
from arbscan.engine.pricing import analyze_depth
from arbscan.matching.loader_v2 import load_mapping_v2
from arbscan.observability.log import get_logger, setup_logging
from arbscan.domain.money import Money

logger = get_logger(__name__)


async def mvp_audit(
    mapping_path: str,
    target_contracts: int = 10,
    max_slippage_bps: int = 20,
    min_edge_net: float = 0.01,
    max_edge_net: float = 0.05,
):
    """
    MVP audit scan with proper units and breakdown.
    
    Args:
        mapping_path: Path to mapping.v2.yaml
        target_contracts: Number of contracts to trade
        max_slippage_bps: Maximum allowed slippage in basis points
        min_edge_net: Minimum net edge (0.01 = 1%)
        max_edge_net: Maximum net edge (0.05 = 5%)
    """
    print(f"\n{'='*80}")
    print(f"MVP AUDIT SCAN")
    print(f"{'='*80}")
    print(f"Mapping: {mapping_path}")
    print(f"Target contracts: {target_contracts}")
    print(f"Max slippage: {max_slippage_bps} bps")
    print(f"Edge range: {min_edge_net*100:.1f}% - {max_edge_net*100:.1f}%")
    print(f"{'='*80}\n")
    
    # Load config and mapping
    config = Config()
    cost_calculator = CostCalculator(config.get_fee_config())
    mapping_config = load_mapping_v2(mapping_path)
    
    # Initialize adapters
    pm_adapter = PolymarketAdapter(platform=Platform.POLYMARKET)
    kalshi_adapter = KalshiAdapter(platform=Platform.KALSHI)
    
    try:
        # Process each mapping
        for mapping in mapping_config.mappings:
            await process_event(
                mapping,
                pm_adapter,
                kalshi_adapter,
                cost_calculator,
                target_contracts,
                max_slippage_bps,
                min_edge_net,
                max_edge_net,
            )
    finally:
        await pm_adapter.close()
        await kalshi_adapter.close()
    
    print(f"\n{'='*80}")
    print("MVP audit complete")
    print(f"{'='*80}\n")


async def process_event(
    mapping,
    pm_adapter,
    kalshi_adapter,
    cost_calculator,
    target_contracts,
    max_slippage_bps,
    min_edge_net,
    max_edge_net,
):
    """Process a single event mapping."""
    print(f"\n{'='*80}")
    print(f"EVENT: {mapping.event_id}")
    print(f"{'='*80}")
    print(f"Description: {mapping.description}")
    print(f"Contracts: {target_contracts}")
    
    venues = mapping.venues
    if not venues.polymarket or not venues.kalshi:
        print("❌ Missing venue data")
        return
    
    # Fetch markets directly
    print(f"\nFetching markets...")
    pm_yes, pm_no = await fetch_polymarket_markets(pm_adapter, venues.polymarket)
    kalshi_yes, kalshi_no = await fetch_kalshi_markets(kalshi_adapter, venues.kalshi)
    
    if not all([pm_yes, pm_no, kalshi_yes, kalshi_no]):
        print("❌ Failed to fetch markets")
        return
    
    print("✓ All markets fetched")
    
    # Fetch order books
    print(f"\nFetching order books...")
    pm_yes_book = await pm_adapter.get_order_book(pm_yes)
    pm_no_book = await pm_adapter.get_order_book(pm_no)
    kalshi_yes_book = await kalshi_adapter.get_order_book(kalshi_yes)
    kalshi_no_book = await kalshi_adapter.get_order_book(kalshi_no)
    
    print_order_book_summary(pm_yes_book, pm_no_book, kalshi_yes_book, kalshi_no_book)
    
    # Evaluate both directions
    directions = [
        ("YES@Polymarket + NO@Kalshi", pm_yes, pm_yes_book, kalshi_no, kalshi_no_book),
        ("NO@Polymarket + YES@Kalshi", pm_no, pm_no_book, kalshi_yes, kalshi_yes_book),
    ]
    
    for direction_name, leg1_market, leg1_book, leg2_market, leg2_book in directions:
        print(f"\n{'-'*80}")
        print(f"DIRECTION: {direction_name}")
        print(f"{'-'*80}")
        
        # Analyze each leg
        result = analyze_direction(
            leg1_market,
            leg1_book,
            leg2_market,
            leg2_book,
            target_contracts,
            max_slippage_bps,
            cost_calculator,
        )
        
        if not result:
            continue
        
        # Print detailed breakdown
        print_breakdown(result, target_contracts, min_edge_net, max_edge_net)


async def fetch_polymarket_markets(adapter, venue_config):
    """Fetch Polymarket YES and NO markets."""
    from arbscan.domain.models import Market, Outcome
    from decimal import Decimal
    from datetime import datetime, UTC
    from arbscan.domain.money import Money
    import httpx
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Fetch market data to get metadata
            resp = await client.get(
                "https://gamma-api.polymarket.com/markets",
                params={"closed": "false", "limit": 500}
            )
            data = resp.json()
            
            # Find our market by token ID
            market_data = None
            for m in data:
                import json as json_lib
                token_ids = json_lib.loads(m.get("clobTokenIds", "[]"))
                if venue_config.token_id_yes in token_ids:
                    market_data = m
                    break
            
            if not market_data:
                print(f"  ✗ Market not found in Polymarket")
                return None, None
            
            # Parse metadata
            question = market_data.get("question", "Unknown")
            end_date_iso = market_data.get("endDate")
            if end_date_iso:
                close_time = datetime.fromisoformat(end_date_iso.replace("Z", "+00:00"))
            else:
                close_time = datetime(2099, 1, 1, tzinfo=UTC)
            
            # Create markets
            yes_market = Market(
                platform=Platform.POLYMARKET,
                market_id=venue_config.token_id_yes,
                event_id=market_data.get("conditionId", "unknown"),
                question=question,
                outcome=Outcome.YES,
                min_tick=Decimal("0.01"),
                close_time=close_time,
                volume_24h=Money(market_data.get("volume24hr", 0)),
            )
            
            no_market = Market(
                platform=Platform.POLYMARKET,
                market_id=venue_config.token_id_no,
                event_id=market_data.get("conditionId", "unknown"),
                question=question,
                outcome=Outcome.NO,
                min_tick=Decimal("0.01"),
                close_time=close_time,
                volume_24h=Money(market_data.get("volume24hr", 0)),
            )
            
            print(f"  ✓ Polymarket: {question[:60]}")
            return yes_market, no_market
            
    except Exception as e:
        print(f"  ✗ Polymarket fetch failed: {e}")
        return None, None


async def fetch_kalshi_markets(adapter, venue_config):
    """Fetch Kalshi YES and NO markets."""
    from arbscan.domain.models import Market, Outcome
    from decimal import Decimal
    from datetime import datetime, UTC
    from arbscan.domain.money import Money
    import httpx
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"https://api.elections.kalshi.com/trade-api/v2/markets/{venue_config.ticker}"
            )
            data = resp.json()
            market_data = data.get("market", {})
            
            if not market_data:
                print(f"  ✗ Kalshi market not found: {venue_config.ticker}")
                return None, None
            
            # Parse metadata
            title = market_data.get("title", "Unknown")
            close_time_str = market_data.get("close_time")
            if close_time_str:
                close_time = datetime.fromisoformat(close_time_str.replace("Z", "+00:00"))
            else:
                close_time = datetime(2099, 1, 1, tzinfo=UTC)
            
            # Create markets
            yes_market = Market(
                platform=Platform.KALSHI,
                market_id=f"{venue_config.ticker}:YES",
                event_id=venue_config.ticker,
                question=title,
                outcome=Outcome.YES,
                min_tick=Decimal("0.01"),
                close_time=close_time,
                volume_24h=Money(market_data.get("volume_24h", 0)),
            )
            
            no_market = Market(
                platform=Platform.KALSHI,
                market_id=f"{venue_config.ticker}:NO",
                event_id=venue_config.ticker,
                question=title,
                outcome=Outcome.NO,
                min_tick=Decimal("0.01"),
                close_time=close_time,
                volume_24h=Money(market_data.get("volume_24h", 0)),
            )
            
            print(f"  ✓ Kalshi: {title[:60]}")
            return yes_market, no_market
            
    except Exception as e:
        print(f"  ✗ Kalshi fetch failed: {e}")
        return None, None


def print_order_book_summary(pm_yes_book, pm_no_book, kalshi_yes_book, kalshi_no_book):
    """Print order book summary."""
    print(f"\nOrder Book Summary:")
    
    books = [
        ("PM YES", pm_yes_book),
        ("PM NO", pm_no_book),
        ("Kalshi YES", kalshi_yes_book),
        ("Kalshi NO", kalshi_no_book),
    ]
    
    for name, book in books:
        best_ask = book.asks[0] if book.asks else None
        print(f"  {name:12} | ", end="")
        if best_ask:
            print(f"Best ask: ${best_ask.price.amount:.4f} ({int(best_ask.size.amount)} size)")
        else:
            print("No asks")


def analyze_direction(
    leg1_market,
    leg1_book,
    leg2_market,
    leg2_book,
    target_contracts,
    max_slippage_bps,
    cost_calculator,
):
    """Analyze a single direction."""
    
    # Calculate notional for each leg based on best ask prices
    if not leg1_book.asks or not leg2_book.asks:
        print("❌ No liquidity (empty order books)")
        return None
    
    p1 = float(leg1_book.asks[0].price.amount)
    p2 = float(leg2_book.asks[0].price.amount)
    
    # Check if we can fill target_contracts at these prices
    leg1_depth = analyze_depth(
        leg1_book,
        Money(target_contracts * p1),  # notional needed
        "BUY",
        max_slippage_bps=max_slippage_bps
    )
    
    leg2_depth = analyze_depth(
        leg2_book,
        Money(target_contracts * p2),  # notional needed
        "BUY",
        max_slippage_bps=max_slippage_bps
    )
    
    if not leg1_depth.is_fully_fillable:
        print(f"❌ Insufficient liquidity on leg 1")
        print(f"   Need ${target_contracts * p1:.2f}, available ${leg1_depth.max_feasible_size.amount:.2f}")
        return None
    
    if not leg2_depth.is_fully_fillable:
        print(f"❌ Insufficient liquidity on leg 2")
        print(f"   Need ${target_contracts * p2:.2f}, available ${leg2_depth.max_feasible_size.amount:.2f}")
        return None
    
    # Calculate fees
    notional1 = target_contracts * p1
    notional2 = target_contracts * p2
    
    fee1 = cost_calculator.calculate_trading_fee(
        leg1_market.platform,
        Money(notional1),
        Money(Decimal(str(p1))),
        is_maker=False
    )
    
    fee2 = cost_calculator.calculate_trading_fee(
        leg2_market.platform,
        Money(notional2),
        Money(Decimal(str(p2))),
        is_maker=False
    )
    
    return {
        "leg1_market": leg1_market,
        "leg2_market": leg2_market,
        "leg1_depth": leg1_depth,
        "leg2_depth": leg2_depth,
        "p1": p1,
        "p2": p2,
        "notional1": notional1,
        "notional2": notional2,
        "fee1": float(fee1.amount),
        "fee2": float(fee2.amount),
    }


def print_breakdown(result, target_contracts, min_edge_net, max_edge_net):
    """Print detailed breakdown."""
    p1 = result["p1"]
    p2 = result["p2"]
    fee1 = result["fee1"]
    fee2 = result["fee2"]
    notional1 = result["notional1"]
    notional2 = result["notional2"]
    
    print(f"\nLeg 1 ({result['leg1_market'].platform.value} {result['leg1_market'].outcome.value}):")
    print(f"  Price per contract: ${p1:.6f}")
    print(f"  Contracts: {target_contracts}")
    print(f"  Notional: ${notional1:.6f}")
    print(f"  Fee: ${fee1:.6f} (${fee1/target_contracts:.6f} per contract)")
    
    print(f"\nLeg 2 ({result['leg2_market'].platform.value} {result['leg2_market'].outcome.value}):")
    print(f"  Price per contract: ${p2:.6f}")
    print(f"  Contracts: {target_contracts}")
    print(f"  Notional: ${notional2:.6f}")
    print(f"  Fee: ${fee2:.6f} (${fee2/target_contracts:.6f} per contract)")
    
    # Calculate edge
    cost_per_contract = p1 + p2 + (fee1 + fee2) / target_contracts
    edge_per_contract = 1.0 - cost_per_contract
    edge_total = edge_per_contract * target_contracts
    edge_pct = edge_per_contract * 100
    
    print(f"\n📊 BREAKDOWN:")
    print(f"  Price leg 1:       ${p1:.6f}")
    print(f"  Price leg 2:       ${p2:.6f}")
    print(f"  Fee per contract:  ${(fee1 + fee2)/target_contracts:.6f}")
    print(f"  ────────────────────────────")
    print(f"  Cost per contract: ${cost_per_contract:.6f}")
    print(f"  Payout if correct: $1.000000")
    print(f"  ════════════════════════════")
    print(f"  Edge per contract: ${edge_per_contract:.6f} ({edge_pct:.4f}%)")
    print(f"  Edge total:        ${edge_total:.6f}")
    
    # Flag if in range
    if min_edge_net <= edge_per_contract <= max_edge_net:
        print(f"\n🚨 OPPORTUNITY FLAGGED")
        print(f"   Edge in target range [{min_edge_net*100:.1f}%-{max_edge_net*100:.1f}%]")
    elif edge_per_contract > 0:
        if edge_per_contract > max_edge_net:
            print(f"\n⚠️  Edge above threshold ({edge_pct:.4f}% > {max_edge_net*100:.1f}%)")
            print(f"   May indicate data issue or exceptional opportunity")
        else:
            print(f"\n✓ Positive edge but below threshold ({edge_pct:.4f}% < {min_edge_net*100:.1f}%)")
    else:
        print(f"\n✗ Negative edge (no opportunity)")


@click.command()
@click.option("--mapping", required=True, help="Path to mapping.v2.yaml")
@click.option("--target-contracts", default=10, help="Number of contracts to trade")
@click.option("--max-slippage-bps", default=20, help="Max slippage in basis points")
@click.option("--min-edge-net", default=0.01, help="Min net edge (0.01 = 1%)")
@click.option("--max-edge-net", default=0.05, help="Max net edge (0.05 = 5%)")
def main(mapping: str, target_contracts: int, max_slippage_bps: int, min_edge_net: float, max_edge_net: float):
    """Run MVP audit scan with proper units."""
    setup_logging(level="INFO", json_logs=False)
    asyncio.run(mvp_audit(mapping, target_contracts, max_slippage_bps, min_edge_net, max_edge_net))


if __name__ == "__main__":
    main()
