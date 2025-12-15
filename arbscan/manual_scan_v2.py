#!/usr/bin/env python3
"""
Manual scan script for v2 mappings with full audit output.

Usage:
    python manual_scan_v2.py --mapping mapping.v2.yaml --target-size 100
"""

import asyncio
import json
from decimal import Decimal
from pathlib import Path

import click

from arbscan.adapters.kalshi import KalshiAdapter
from arbscan.adapters.polymarket import PolymarketAdapter
from arbscan.config import Config
from arbscan.domain.models import Platform, Outcome
from arbscan.engine.costs import CostCalculator
from arbscan.engine.pricing import analyze_depth
from arbscan.engine.slippage import SlippageEstimator
from arbscan.matching.loader_v2 import load_mapping_v2
from arbscan.domain.money import Money
from arbscan.observability.log import get_logger, setup_logging

logger = get_logger(__name__)


async def scan_v2_mapping(
    mapping_path: str,
    target_size: float = 100.0,
    max_slippage_bps: float = 50.0,
    min_liquidity: float = 100.0,
):
    """
    Scan opportunities using v2 mapping format with full audit output.
    
    Args:
        mapping_path: Path to mapping.v2.yaml
        target_size: Target position size in USD
        max_slippage_bps: Maximum allowed slippage in basis points
        min_liquidity: Minimum required liquidity per leg
    """
    # Load config and mapping
    config = Config()
    cost_calculator = CostCalculator(config.get_fee_config())
    slippage_estimator = SlippageEstimator()
    
    mapping_config = load_mapping_v2(mapping_path)
    print(f"\n{'='*80}")
    print(f"AUDIT SCAN - v2 Mapping")
    print(f"{'='*80}")
    print(f"Mapping file: {mapping_path}")
    print(f"Events: {len(mapping_config.mappings)}")
    print(f"Target size: ${target_size:.2f}")
    print(f"Max slippage: {max_slippage_bps} bps")
    print(f"Min liquidity: ${min_liquidity:.2f}")
    print(f"{'='*80}\n")
    
    # Initialize adapters
    pm_adapter = PolymarketAdapter(platform=Platform.POLYMARKET)
    kalshi_adapter = KalshiAdapter(platform=Platform.KALSHI)
    
    # Fetch all markets
    print("Fetching markets...")
    pm_markets = await pm_adapter.get_markets()
    kalshi_markets = await kalshi_adapter.get_markets()
    
    # Build market lookup
    markets_by_id = {}
    for m in pm_markets + kalshi_markets:
        market_id = f"{m.platform.value}:{m.market_id}:{m.outcome.value}"
        markets_by_id[market_id] = m
    
    print(f"  Polymarket: {len(pm_markets)} markets")
    print(f"  Kalshi: {len(kalshi_markets)} markets")
    
    # Debug: Show sample market IDs
    print(f"\nSample market IDs:")
    pm_keys = [k for k in markets_by_id.keys() if k.startswith("polymarket")][:2]
    kalshi_keys = [k for k in markets_by_id.keys() if k.startswith("kalshi")][:2]
    for key in pm_keys:
        print(f"  {key[:100]}...")
    for key in kalshi_keys:
        print(f"  {key}")
    
    # Check for Detroit/KXSB markets
    detroit_keys = [k for k in markets_by_id.keys() if "DET" in k or "detroit" in k.lower()]
    if detroit_keys:
        print(f"\nDetroit-related markets found:")
        for key in detroit_keys[:3]:
            print(f"  {key}")
    print()
    
    # Process each mapping
    for mapping in mapping_config.mappings:
        event_id = mapping.event_id
        venues = mapping.venues
        
        print(f"\n{'='*80}")
        print(f"EVENT: {event_id}")
        print(f"{'='*80}")
        print(f"Description: {mapping.description}")
        print(f"Min time to close: {mapping.time_to_close_min_minutes} minutes")
        
        # Get markets for both venues
        if not venues.polymarket or not venues.kalshi:
            print("❌ Missing venue data (need both Polymarket and Kalshi)")
            continue
        
        # Build market IDs
        # Note: Polymarket uses token IDs directly as market_id
        # Kalshi uses ticker:OUTCOME as market_id (e.g., "KXSB-26-DET:YES")
        pm_yes_id = f"polymarket:{venues.polymarket.token_id_yes}:YES"
        pm_no_id = f"polymarket:{venues.polymarket.token_id_no}:NO"
        kalshi_yes_id = f"kalshi:{venues.kalshi.ticker}:YES:YES"  # market_id already has :YES
        kalshi_no_id = f"kalshi:{venues.kalshi.ticker}:NO:NO"  # market_id already has :NO
        
        print(f"\nLooking for markets:")
        print(f"  PM YES: {pm_yes_id[:80]}...")
        print(f"  PM NO: {pm_no_id[:80]}...")
        print(f"  Kalshi YES: {kalshi_yes_id}")
        print(f"  Kalshi NO: {kalshi_no_id}")
        
        # Check if markets exist in our cache
        pm_yes = markets_by_id.get(pm_yes_id)
        pm_no = markets_by_id.get(pm_no_id)
        kalshi_yes = markets_by_id.get(kalshi_yes_id)
        kalshi_no = markets_by_id.get(kalshi_no_id)
        
        # If Kalshi markets not found in cache, fetch them directly
        if not kalshi_yes or not kalshi_no:
            print(f"\n⚠️  Kalshi markets not in cache, fetching directly...")
            # Fetch the specific market from Kalshi API
            from arbscan.domain.models import Market, Outcome
            from decimal import Decimal
            from datetime import datetime, UTC
            from arbscan.domain.money import Money
            
            try:
                import httpx
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(f"https://api.elections.kalshi.com/trade-api/v2/markets/{venues.kalshi.ticker}")
                    data = resp.json()
                    market_data = data.get("market", {})
                    
                    if market_data and market_data.get("status") == "active":
                        # Parse close time
                        close_time_str = market_data.get("close_time")
                        if close_time_str:
                            close_time = datetime.fromisoformat(close_time_str.replace("Z", "+00:00"))
                        else:
                            close_time = datetime(2099, 1, 1, tzinfo=UTC)
                        
                        # Create YES and NO markets
                        kalshi_yes = Market(
                            platform=Platform.KALSHI,
                            market_id=f"{venues.kalshi.ticker}:YES",
                            event_id=venues.kalshi.ticker,
                            question=market_data.get("title", "Unknown"),
                            outcome=Outcome.YES,
                            min_tick=Decimal("0.01"),
                            close_time=close_time,
                            volume_24h=Money(market_data.get("volume_24h", 0)),
                        )
                        kalshi_no = Market(
                            platform=Platform.KALSHI,
                            market_id=f"{venues.kalshi.ticker}:NO",
                            event_id=venues.kalshi.ticker,
                            question=market_data.get("title", "Unknown"),
                            outcome=Outcome.NO,
                            min_tick=Decimal("0.01"),
                            close_time=close_time,
                            volume_24h=Money(market_data.get("volume_24h", 0)),
                        )
                        print(f"   ✓ Fetched {venues.kalshi.ticker} directly")
            except Exception as e:
                print(f"   ✗ Failed to fetch Kalshi market: {e}")
        
        if not all([pm_yes, pm_no, kalshi_yes, kalshi_no]):
            print(f"\n❌ Markets not found:")
            if not pm_yes: print(f"   - Polymarket YES: {pm_yes_id}")
            if not pm_no: print(f"   - Polymarket NO: {pm_no_id}")
            if not kalshi_yes: print(f"   - Kalshi YES: {kalshi_yes_id}")
            if not kalshi_no: print(f"   - Kalshi NO: {kalshi_no_id}")
            continue
        
        print(f"\n✓ All markets found")
        
        # Fetch order books
        print(f"\nFetching order books...")
        pm_yes_book = await pm_adapter.get_order_book(pm_yes)
        pm_no_book = await pm_adapter.get_order_book(pm_no)
        kalshi_yes_book = await kalshi_adapter.get_order_book(kalshi_yes)
        kalshi_no_book = await kalshi_adapter.get_order_book(kalshi_no)
        
        # Display order book summary
        print(f"\nOrder Book Summary:")
        print(f"  Polymarket YES: {len(pm_yes_book.bids)} bids, {len(pm_yes_book.asks)} asks")
        if pm_yes_book.asks:
            print(f"    Best ask: ${pm_yes_book.asks[0].price.amount:.4f} ({pm_yes_book.asks[0].size.amount:.0f} shares)")
        print(f"  Polymarket NO: {len(pm_no_book.bids)} bids, {len(pm_no_book.asks)} asks")
        if pm_no_book.asks:
            print(f"    Best ask: ${pm_no_book.asks[0].price.amount:.4f} ({pm_no_book.asks[0].size.amount:.0f} shares)")
        print(f"  Kalshi YES: {len(kalshi_yes_book.bids)} bids, {len(kalshi_yes_book.asks)} asks")
        if kalshi_yes_book.asks:
            print(f"    Best ask: ${kalshi_yes_book.asks[0].price.amount:.4f} ({kalshi_yes_book.asks[0].size.amount:.0f} shares)")
        print(f"  Kalshi NO: {len(kalshi_no_book.bids)} bids, {len(kalshi_no_book.asks)} asks")
        if kalshi_no_book.asks:
            print(f"    Best ask: ${kalshi_no_book.asks[0].price.amount:.4f} ({kalshi_no_book.asks[0].size.amount:.0f} shares)")
        
        # Evaluate both directions
        directions = [
            ("YES@Polymarket + NO@Kalshi", pm_yes, pm_yes_book, kalshi_no, kalshi_no_book),
            ("NO@Polymarket + YES@Kalshi", pm_no, pm_no_book, kalshi_yes, kalshi_yes_book),
        ]
        
        for direction_name, leg1_market, leg1_book, leg2_market, leg2_book in directions:
            print(f"\n{'-'*80}")
            print(f"DIRECTION: {direction_name}")
            print(f"{'-'*80}")
            
            # Analyze depth and calculate executable prices
            try:
                leg1_depth = analyze_depth(leg1_book, Money(target_size), "BUY", max_slippage_bps=int(max_slippage_bps))
                leg2_depth = analyze_depth(leg2_book, Money(target_size), "BUY", max_slippage_bps=int(max_slippage_bps))
                
                if not leg1_depth.is_fully_fillable or not leg2_depth.is_fully_fillable:
                    print(f"❌ Insufficient liquidity:")
                    if not leg1_depth.is_fully_fillable:
                        print(f"   Leg 1: Can only fill ${leg1_depth.max_feasible_size.amount:.2f} of ${target_size:.2f}")
                    if not leg2_depth.is_fully_fillable:
                        print(f"   Leg 2: Can only fill ${leg2_depth.max_feasible_size.amount:.2f} of ${target_size:.2f}")
                    continue
                
                leg1_exec = float(leg1_depth.avg_fill_price.amount)
                leg2_exec = float(leg2_depth.avg_fill_price.amount)
                
            except Exception as e:
                print(f"❌ Failed to analyze depth: {e}")
                continue
            
            print(f"\nLeg 1 ({leg1_market.platform.value} {leg1_market.outcome.value}):")
            print(f"  Executable price: ${leg1_exec:.6f}")
            print(f"  Levels consumed: {leg1_depth.levels_consumed}")
            print(f"  Slippage cost: ${leg1_depth.slippage_cost.amount:.6f}")
            print(f"  Target size: ${target_size:.2f}")
            
            print(f"\nLeg 2 ({leg2_market.platform.value} {leg2_market.outcome.value}):")
            print(f"  Executable price: ${leg2_exec:.6f}")
            print(f"  Levels consumed: {leg2_depth.levels_consumed}")
            print(f"  Slippage cost: ${leg2_depth.slippage_cost.amount:.6f}")
            print(f"  Target size: ${target_size:.2f}")
            
            # Calculate fees
            shares1 = target_size / leg1_exec if leg1_exec > 0 else 0
            shares2 = target_size / leg2_exec if leg2_exec > 0 else 0
            
            fee1 = cost_calculator.calculate_trading_fee(
                leg1_market.platform,
                Money(target_size),
                Money(Decimal(str(leg1_exec))),
                is_maker=False
            )
            fee2 = cost_calculator.calculate_trading_fee(
                leg2_market.platform,
                Money(target_size),
                Money(Decimal(str(leg2_exec))),
                is_maker=False
            )
            
            total_fees = float(fee1.amount + fee2.amount)
            
            print(f"\nFees:")
            print(f"  Leg 1 ({leg1_market.platform.value}): ${fee1.amount:.6f}")
            print(f"  Leg 2 ({leg2_market.platform.value}): ${fee2.amount:.6f}")
            print(f"  Total fees: ${total_fees:.6f}")
            
            # Calculate edge
            total_cost = leg1_exec + leg2_exec + total_fees
            edge_gross = 1.0 - (leg1_exec + leg2_exec)
            edge_net = 1.0 - total_cost
            
            print(f"\nBreakdown:")
            print(f"  Leg 1 cost: ${leg1_exec:.6f}")
            print(f"  Leg 2 cost: ${leg2_exec:.6f}")
            print(f"  Total fees: ${total_fees:.6f}")
            print(f"  ─────────────────────")
            print(f"  Total cost: ${total_cost:.6f}")
            print(f"  Guaranteed return: $1.00")
            print(f"  ═════════════════════")
            print(f"  Edge (gross): ${edge_gross:.6f} ({edge_gross*100:.4f}%)")
            print(f"  Edge (net): ${edge_net:.6f} ({edge_net*100:.4f}%)")
            
            # Flag if in target range
            if 0.01 <= edge_net <= 0.05:
                print(f"\n🚨 OPPORTUNITY FLAGGED (edge_net in [1%, 5%] range)")
            elif edge_net > 0:
                print(f"\n✓ Positive edge (below threshold)")
            else:
                print(f"\n✗ Negative edge (no opportunity)")
    
    # Cleanup
    await pm_adapter.close()
    await kalshi_adapter.close()
    
    print(f"\n{'='*80}")
    print("Audit scan complete")
    print(f"{'='*80}\n")


@click.command()
@click.option("--mapping", required=True, help="Path to mapping.v2.yaml")
@click.option("--target-size", default=100.0, help="Target position size in USD")
@click.option("--max-slippage-bps", default=50.0, help="Max slippage in basis points")
@click.option("--min-liquidity", default=100.0, help="Min liquidity per leg")
def main(mapping: str, target_size: float, max_slippage_bps: float, min_liquidity: float):
    """Run manual audit scan with v2 mapping."""
    setup_logging(level="INFO", json_logs=False)
    asyncio.run(scan_v2_mapping(mapping, target_size, max_slippage_bps, min_liquidity))


if __name__ == "__main__":
    main()
