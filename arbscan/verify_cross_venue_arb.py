#!/usr/bin/env python3
"""
Cross-venue arbitrage verification script.

Analyzes two event pairs for executable arbitrage opportunities:
- Pair A: Boxing (Jake Paul vs Anthony Joshua)
- Pair B: 2028 Republican nominee/primary winner

Verifies resolution equivalence, extracts market data, and computes
executable PnL with fees, slippage, and fill constraints.
"""

import asyncio
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal

import httpx


@dataclass
class MarketData:
    """Market data from a venue."""
    
    venue: Literal["polymarket", "kalshi"]
    market_id: str
    question: str
    close_time: str
    best_bid_yes: float | None
    best_ask_yes: float | None
    best_bid_no: float | None
    best_ask_no: float | None
    yes_depth: list[tuple[float, float]]  # [(price, size), ...]
    no_depth: list[tuple[float, float]]
    resolution_rules: str | None
    extra_data: dict[str, Any]


@dataclass
class EventPair:
    """An event pair across Polymarket and Kalshi."""
    
    name: str
    polymarket_url: str
    kalshi_url: str
    polymarket_data: MarketData | None = None
    kalshi_data: MarketData | None = None


def parse_polymarket_slug(url: str) -> str:
    """Extract slug from Polymarket URL."""
    # https://polymarket.com/event/boxing-jake-paul-vs-anthony-joshua-third-option-included
    parts = url.split("/event/")
    if len(parts) == 2:
        return parts[1].split("?")[0]
    return ""


def parse_kalshi_ticker(url: str) -> str:
    """Extract ticker from Kalshi URL."""
    # https://kalshi.com/markets/kxboxing/boxing-match-champion/kxboxing-25dec19jpauajos
    parts = url.split("/")
    if len(parts) >= 2:
        return parts[-1]
    return ""


async def fetch_polymarket_market(slug: str) -> MarketData | None:
    """Fetch Polymarket market data."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            # Fetch market metadata
            resp = await client.get(
                "https://gamma-api.polymarket.com/markets",
                params={"limit": 500, "closed": "false"}
            )
            markets = resp.json()
            
            # Find the market by slug
            market = None
            for m in markets:
                if m.get("slug") == slug:
                    market = m
                    break
            
            if not market:
                print(f"❌ Polymarket market not found: {slug}")
                return None
            
            question = market.get("question", "")
            close_time = market.get("endDate", "")
            tokens_str = market.get("clobTokenIds", "[]")
            tokens = json.loads(tokens_str)
            
            if len(tokens) < 2:
                print(f"⚠️  Not a binary market (tokens: {len(tokens)}): {slug}")
                # Could be multi-outcome
                if len(tokens) > 2:
                    print(f"   Multi-outcome market with {len(tokens)} outcomes")
            
            # For now, handle binary markets
            if len(tokens) == 2:
                token_yes, token_no = tokens[0], tokens[1]
            elif len(tokens) > 2:
                # Multi-outcome - we'll need special handling
                token_yes = tokens[0] if len(tokens) > 0 else None
                token_no = tokens[1] if len(tokens) > 1 else None
            else:
                return None
            
            # Fetch order books for both outcomes
            yes_depth = []
            no_depth = []
            best_bid_yes = None
            best_ask_yes = None
            best_bid_no = None
            best_ask_no = None
            
            if token_yes:
                book_resp = await client.get(
                    "https://clob.polymarket.com/book",
                    params={"token_id": token_yes}
                )
                book = book_resp.json()
                
                bids = book.get("bids", [])
                asks = book.get("asks", [])
                
                if bids:
                    best_bid_yes = float(bids[0]["price"])
                    yes_depth.extend([
                        (float(b["price"]), float(b["size"]))
                        for b in bids[:10]
                    ])
                
                if asks:
                    best_ask_yes = float(asks[0]["price"])
                    yes_depth.extend([
                        (float(a["price"]), float(a["size"]))
                        for a in asks[:10]
                    ])
            
            if token_no:
                book_resp = await client.get(
                    "https://clob.polymarket.com/book",
                    params={"token_id": token_no}
                )
                book = book_resp.json()
                
                bids = book.get("bids", [])
                asks = book.get("asks", [])
                
                if bids:
                    best_bid_no = float(bids[0]["price"])
                    no_depth.extend([
                        (float(b["price"]), float(b["size"]))
                        for b in bids[:10]
                    ])
                
                if asks:
                    best_ask_no = float(asks[0]["price"])
                    no_depth.extend([
                        (float(a["price"]), float(a["size"]))
                        for a in asks[:10]
                    ])
            
            return MarketData(
                venue="polymarket",
                market_id=slug,
                question=question,
                close_time=close_time,
                best_bid_yes=best_bid_yes,
                best_ask_yes=best_ask_yes,
                best_bid_no=best_bid_no,
                best_ask_no=best_ask_no,
                yes_depth=yes_depth,
                no_depth=no_depth,
                resolution_rules=market.get("description"),
                extra_data={
                    "tokens": tokens,
                    "outcomes": market.get("outcomes", []),
                    "outcome_prices": market.get("outcomePrices", []),
                }
            )
            
        except Exception as e:
            print(f"❌ Error fetching Polymarket market {slug}: {e}")
            return None


async def fetch_kalshi_market(ticker: str) -> MarketData | None:
    """Fetch Kalshi market data."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            # Fetch market details
            resp = await client.get(
                f"https://api.elections.kalshi.com/trade-api/v2/markets/{ticker}"
            )
            
            if resp.status_code != 200:
                print(f"❌ Kalshi market not found: {ticker} (HTTP {resp.status_code})")
                return None
            
            data = resp.json()
            market = data.get("market", {})
            
            question = market.get("title", "")
            close_time = market.get("close_time", "")
            
            # Get current best prices
            yes_bid = market.get("yes_bid")
            yes_ask = market.get("yes_ask")
            no_bid = market.get("no_bid")
            no_ask = market.get("no_ask")
            
            # Convert from cents to dollars
            best_bid_yes = yes_bid / 100.0 if yes_bid is not None else None
            best_ask_yes = yes_ask / 100.0 if yes_ask is not None else None
            best_bid_no = no_bid / 100.0 if no_bid is not None else None
            best_ask_no = no_ask / 100.0 if no_ask is not None else None
            
            # Fetch full order book
            book_resp = await client.get(
                f"https://api.elections.kalshi.com/trade-api/v2/markets/{ticker}/orderbook"
            )
            
            yes_depth = []
            no_depth = []
            
            if book_resp.status_code == 200:
                book_data = book_resp.json()
                orderbook = book_data.get("orderbook", {})
                
                yes_orders = orderbook.get("yes", [])
                no_orders = orderbook.get("no", [])
                
                # Kalshi format: [price_cents, size_contracts]
                # Positive size = bid, negative size = ask
                for price_cents, size in yes_orders[:10]:
                    yes_depth.append((price_cents / 100.0, abs(size)))
                
                for price_cents, size in no_orders[:10]:
                    no_depth.append((price_cents / 100.0, abs(size)))
            
            # Get resolution rules
            rules = market.get("rules", {})
            rule_text = rules.get("rule", "") if rules else ""
            
            return MarketData(
                venue="kalshi",
                market_id=ticker,
                question=question,
                close_time=close_time,
                best_bid_yes=best_bid_yes,
                best_ask_yes=best_ask_yes,
                best_bid_no=best_bid_no,
                best_ask_no=best_ask_no,
                yes_depth=yes_depth,
                no_depth=no_depth,
                resolution_rules=rule_text,
                extra_data={
                    "subtitle": market.get("subtitle", ""),
                    "status": market.get("status", ""),
                    "volume_24h": market.get("volume_24h", 0),
                    "open_interest": market.get("open_interest", 0),
                }
            )
            
        except Exception as e:
            print(f"❌ Error fetching Kalshi market {ticker}: {e}")
            return None


def calculate_kalshi_fee(contracts: int, price: float, is_maker: bool = False) -> float:
    """
    Calculate Kalshi fee using the formula.
    
    Fee = round_up(coef × C × P × (1 - P))
    - Taker: coef = 0.07
    - Maker: coef = 0.0175
    """
    coef = 0.0175 if is_maker else 0.07
    fee = coef * contracts * price * (1 - price)
    # Round up to nearest cent
    import math
    return math.ceil(fee * 100) / 100


def calculate_avg_fill_price_and_slippage(
    depth: list[tuple[float, float]],
    target_contracts: int,
    side: Literal["BUY", "SELL"]
) -> tuple[float, float, int]:
    """
    Calculate average fill price and slippage for target_contracts.
    
    Args:
        depth: List of (price, size) tuples
        target_contracts: Number of contracts to fill
        side: "BUY" (walk asks) or "SELL" (walk bids)
    
    Returns:
        (avg_fill_price, slippage_cost, contracts_filled)
    """
    if not depth:
        return 0.0, 0.0, 0
    
    # For buying, we use asks (sorted low to high)
    # For selling, we use bids (sorted high to low)
    # Polymarket returns mixed bid/ask in depth, need to filter
    
    if side == "BUY":
        # Sort by price ascending (best asks first)
        sorted_depth = sorted(depth, key=lambda x: x[0])
        best_price = sorted_depth[0][0]
    else:
        # Sort by price descending (best bids first)
        sorted_depth = sorted(depth, key=lambda x: x[0], reverse=True)
        best_price = sorted_depth[0][0]
    
    remaining = target_contracts
    total_cost = 0.0
    filled = 0
    
    for price, size in sorted_depth:
        if remaining <= 0:
            break
        
        # How many contracts can we fill at this level?
        fill_size = min(size, remaining)
        total_cost += price * fill_size
        filled += fill_size
        remaining -= fill_size
    
    if filled == 0:
        return 0.0, 0.0, 0
    
    avg_price = total_cost / filled
    
    # Slippage = difference from best price
    slippage_per_contract = abs(avg_price - best_price)
    slippage_total = slippage_per_contract * filled
    
    return avg_price, slippage_total, filled


def compute_arbitrage(
    poly_data: MarketData,
    kalshi_data: MarketData,
    target_contracts: int,
    max_slippage_bps: int
) -> dict[str, Any]:
    """
    Compute executable arbitrage for a given direction and size.
    
    Evaluates all possible hedge directions:
    1. Buy YES on Poly + Buy NO on Kalshi
    2. Buy NO on Poly + Buy YES on Kalshi
    """
    results = []
    
    # Sanity check prices
    prices_to_check = [
        poly_data.best_bid_yes, poly_data.best_ask_yes,
        poly_data.best_bid_no, poly_data.best_ask_no,
        kalshi_data.best_bid_yes, kalshi_data.best_ask_yes,
        kalshi_data.best_bid_no, kalshi_data.best_ask_no,
    ]
    
    for p in prices_to_check:
        if p is not None and (p < 0 or p > 1):
            return {
                "error": f"Price normalization violation: {p} not in [0, 1]"
            }
    
    # Direction 1: Buy YES on Poly + Buy NO on Kalshi
    if poly_data.best_ask_yes is not None and kalshi_data.best_ask_no is not None:
        # Walk Polymarket YES asks
        poly_avg, poly_slip, poly_filled = calculate_avg_fill_price_and_slippage(
            poly_data.yes_depth,
            target_contracts,
            "BUY"
        )
        
        # Walk Kalshi NO asks
        kalshi_avg, kalshi_slip, kalshi_filled = calculate_avg_fill_price_and_slippage(
            kalshi_data.no_depth,
            target_contracts,
            "BUY"
        )
        
        actual_contracts = min(poly_filled, kalshi_filled)
        
        if actual_contracts > 0:
            # Calculate fees
            poly_fee = 0.0  # Polymarket: no trading fees
            kalshi_fee = calculate_kalshi_fee(actual_contracts, kalshi_avg, is_maker=False)
            
            # Calculate costs
            gross_cost = (poly_avg + kalshi_avg) * actual_contracts
            total_fees = poly_fee + kalshi_fee
            total_slippage = poly_slip + kalshi_slip
            net_cost = gross_cost + total_fees + total_slippage
            
            # Calculate edge (payout is $1 per contract if we win)
            gross_payout = actual_contracts * 1.0
            edge_gross = gross_payout - gross_cost
            edge_net = gross_payout - net_cost
            edge_net_pct = (edge_net / net_cost) * 100 if net_cost > 0 else 0
            
            # Check slippage constraint
            slippage_bps = (total_slippage / gross_cost) * 10000 if gross_cost > 0 else 0
            
            results.append({
                "direction": "Buy YES(Poly) + Buy NO(Kalshi)",
                "target_contracts": target_contracts,
                "actual_contracts": actual_contracts,
                "poly_side": "YES",
                "poly_avg_price": poly_avg,
                "kalshi_side": "NO",
                "kalshi_avg_price": kalshi_avg,
                "gross_cost": gross_cost,
                "poly_fee": poly_fee,
                "kalshi_fee": kalshi_fee,
                "total_fees": total_fees,
                "poly_slippage": poly_slip,
                "kalshi_slippage": kalshi_slip,
                "total_slippage": total_slippage,
                "net_cost": net_cost,
                "edge_gross": edge_gross,
                "edge_net": edge_net,
                "edge_net_pct": edge_net_pct,
                "slippage_bps": slippage_bps,
                "passes_slippage_check": slippage_bps <= max_slippage_bps,
                "is_profitable": edge_net > 0,
                "meets_5pct_threshold": edge_net_pct >= 5.0,
            })
    
    # Direction 2: Buy NO on Poly + Buy YES on Kalshi
    if poly_data.best_ask_no is not None and kalshi_data.best_ask_yes is not None:
        # Walk Polymarket NO asks
        poly_avg, poly_slip, poly_filled = calculate_avg_fill_price_and_slippage(
            poly_data.no_depth,
            target_contracts,
            "BUY"
        )
        
        # Walk Kalshi YES asks
        kalshi_avg, kalshi_slip, kalshi_filled = calculate_avg_fill_price_and_slippage(
            kalshi_data.yes_depth,
            target_contracts,
            "BUY"
        )
        
        actual_contracts = min(poly_filled, kalshi_filled)
        
        if actual_contracts > 0:
            # Calculate fees
            poly_fee = 0.0  # Polymarket: no trading fees
            kalshi_fee = calculate_kalshi_fee(actual_contracts, kalshi_avg, is_maker=False)
            
            # Calculate costs
            gross_cost = (poly_avg + kalshi_avg) * actual_contracts
            total_fees = poly_fee + kalshi_fee
            total_slippage = poly_slip + kalshi_slip
            net_cost = gross_cost + total_fees + total_slippage
            
            # Calculate edge
            gross_payout = actual_contracts * 1.0
            edge_gross = gross_payout - gross_cost
            edge_net = gross_payout - net_cost
            edge_net_pct = (edge_net / net_cost) * 100 if net_cost > 0 else 0
            
            # Check slippage constraint
            slippage_bps = (total_slippage / gross_cost) * 10000 if gross_cost > 0 else 0
            
            results.append({
                "direction": "Buy NO(Poly) + Buy YES(Kalshi)",
                "target_contracts": target_contracts,
                "actual_contracts": actual_contracts,
                "poly_side": "NO",
                "poly_avg_price": poly_avg,
                "kalshi_side": "YES",
                "kalshi_avg_price": kalshi_avg,
                "gross_cost": gross_cost,
                "poly_fee": poly_fee,
                "kalshi_fee": kalshi_fee,
                "total_fees": total_fees,
                "poly_slippage": poly_slip,
                "kalshi_slippage": kalshi_slip,
                "total_slippage": total_slippage,
                "net_cost": net_cost,
                "edge_gross": edge_gross,
                "edge_net": edge_net,
                "edge_net_pct": edge_net_pct,
                "slippage_bps": slippage_bps,
                "passes_slippage_check": slippage_bps <= max_slippage_bps,
                "is_profitable": edge_net > 0,
                "meets_5pct_threshold": edge_net_pct >= 5.0,
            })
    
    return {"results": results}


def verify_resolution_equivalence(poly_data: MarketData, kalshi_data: MarketData) -> dict[str, Any]:
    """
    Verify if two markets have equivalent resolution rules.
    
    Returns a dict with:
    - verdict: "✅ Equivalent" | "⚠️ Probably equivalent" | "❌ Not equivalent"
    - reason: Explanation
    - edge_cases: List of identified edge cases
    """
    poly_q = poly_data.question.lower()
    kalshi_q = kalshi_data.question.lower()
    
    poly_rules = (poly_data.resolution_rules or "").lower()
    kalshi_rules = (kalshi_data.resolution_rules or "").lower()
    
    edge_cases = []
    warnings = []
    
    # Check for multi-outcome markets
    poly_outcomes = poly_data.extra_data.get("outcomes", [])
    if len(poly_outcomes) > 2:
        warnings.append(f"Polymarket is multi-outcome ({len(poly_outcomes)} outcomes)")
        edge_cases.append("Multi-outcome market on Polymarket - binary hedge may be incomplete")
    
    # Boxing-specific checks
    if "boxing" in poly_q or "boxing" in kalshi_q:
        edge_cases.append("Draw/No Contest: Check if both markets treat draw the same way")
        edge_cases.append("Disqualification: Verify how DQ is handled on both platforms")
        edge_cases.append("Postponement: Check if postponement triggers different resolution")
        
        # Check for "third option included"
        if "third option" in poly_q or "draw" in poly_q or "other" in poly_q:
            return {
                "verdict": "❌ Not equivalent",
                "reason": "Polymarket includes 3rd option (Draw/Other) but Kalshi is binary. Cannot create complete hedge without 3rd leg.",
                "edge_cases": edge_cases,
                "warnings": warnings,
            }
    
    # Politics-specific checks (Republican nominee/primary)
    if "republican" in poly_q and "republican" in kalshi_q:
        edge_cases.append("Nominee vs Primary Winner: Are these the same? Brokered convention scenario?")
        edge_cases.append("Withdrawal/Death: What happens if nominee withdraws after primary?")
        edge_cases.append("Convention Rules: Do both platforms use same definition of 'nominee'?")
        
        # Check if one is "primary winner" and other is "nominee"
        poly_is_nominee = "nominee" in poly_q
        poly_is_primary = "primary" in poly_q
        kalshi_is_nominee = "nominee" in kalshi_q
        kalshi_is_primary = "primary" in kalshi_q
        
        if poly_is_nominee != kalshi_is_nominee or poly_is_primary != kalshi_is_primary:
            return {
                "verdict": "⚠️ Probably equivalent but has edge-case risk",
                "reason": "One market asks about 'primary winner' while other asks about 'nominee'. Usually the same, but could diverge in brokered convention or if nominee is not primary winner.",
                "edge_cases": edge_cases,
                "warnings": warnings + ["Nominee vs Primary Winner mismatch - verify resolution criteria"],
            }
    
    # If we got here with edge cases but no blocking issues
    if edge_cases or warnings:
        return {
            "verdict": "⚠️ Probably equivalent but has edge-case risk",
            "reason": f"Markets appear to match but have {len(edge_cases)} potential edge cases that should be verified.",
            "edge_cases": edge_cases,
            "warnings": warnings,
        }
    
    return {
        "verdict": "✅ Equivalent",
        "reason": "Questions and resolution rules appear to match.",
        "edge_cases": [],
        "warnings": [],
    }


async def analyze_pair(pair: EventPair) -> dict[str, Any]:
    """Analyze a single event pair."""
    print(f"\n{'='*80}")
    print(f"Analyzing: {pair.name}")
    print(f"{'='*80}\n")
    
    # Extract identifiers
    poly_slug = parse_polymarket_slug(pair.polymarket_url)
    kalshi_ticker = parse_kalshi_ticker(pair.kalshi_url)
    
    print(f"Polymarket: {poly_slug}")
    print(f"Kalshi: {kalshi_ticker}")
    print()
    
    # Fetch data
    print("Fetching Polymarket data...")
    poly_data = await fetch_polymarket_market(poly_slug)
    
    print("Fetching Kalshi data...")
    kalshi_data = await fetch_kalshi_market(kalshi_ticker)
    
    if not poly_data or not kalshi_data:
        return {
            "pair_name": pair.name,
            "error": "Failed to fetch market data",
        }
    
    pair.polymarket_data = poly_data
    pair.kalshi_data = kalshi_data
    
    # Print market data
    print("\n" + "─" * 80)
    print("POLYMARKET DATA")
    print("─" * 80)
    print(f"Question: {poly_data.question}")
    print(f"Close time: {poly_data.close_time}")
    print(f"\nBest prices:")
    print(f"  YES: ${poly_data.best_bid_yes:.4f} bid / ${poly_data.best_ask_yes:.4f} ask" if poly_data.best_ask_yes else "  YES: No data")
    print(f"  NO:  ${poly_data.best_bid_no:.4f} bid / ${poly_data.best_ask_no:.4f} ask" if poly_data.best_ask_no else "  NO: No data")
    
    outcomes = poly_data.extra_data.get("outcomes", [])
    if len(outcomes) > 2:
        print(f"\n⚠️  Multi-outcome market with {len(outcomes)} outcomes:")
        for i, outcome in enumerate(outcomes):
            print(f"  {i+1}. {outcome}")
    
    print("\n" + "─" * 80)
    print("KALSHI DATA")
    print("─" * 80)
    print(f"Question: {kalshi_data.question}")
    print(f"Subtitle: {kalshi_data.extra_data.get('subtitle', 'N/A')}")
    print(f"Close time: {kalshi_data.close_time}")
    print(f"Status: {kalshi_data.extra_data.get('status', 'N/A')}")
    print(f"\nBest prices:")
    print(f"  YES: ${kalshi_data.best_bid_yes:.4f} bid / ${kalshi_data.best_ask_yes:.4f} ask" if kalshi_data.best_ask_yes else "  YES: No data")
    print(f"  NO:  ${kalshi_data.best_bid_no:.4f} bid / ${kalshi_data.best_ask_no:.4f} ask" if kalshi_data.best_ask_no else "  NO: No data")
    print(f"\n24h volume: {kalshi_data.extra_data.get('volume_24h', 0):,} contracts")
    print(f"Open interest: {kalshi_data.extra_data.get('open_interest', 0):,} contracts")
    
    # Verify resolution equivalence
    print("\n" + "="*80)
    print("RESOLUTION EQUIVALENCE VERIFICATION")
    print("="*80)
    
    resolution_check = verify_resolution_equivalence(poly_data, kalshi_data)
    print(f"\nVerdict: {resolution_check['verdict']}")
    print(f"Reason: {resolution_check['reason']}")
    
    if resolution_check['edge_cases']:
        print(f"\nEdge cases to verify:")
        for ec in resolution_check['edge_cases']:
            print(f"  - {ec}")
    
    if resolution_check['warnings']:
        print(f"\nWarnings:")
        for w in resolution_check['warnings']:
            print(f"  ⚠️  {w}")
    
    # If not equivalent, skip arbitrage calculation
    if resolution_check['verdict'].startswith("❌"):
        return {
            "pair_name": pair.name,
            "polymarket_data": poly_data,
            "kalshi_data": kalshi_data,
            "resolution_check": resolution_check,
            "arbitrage_results": {"error": "Markets not equivalent - skipping arbitrage calculation"},
        }
    
    # Compute arbitrage for different parameters
    print("\n" + "="*80)
    print("ARBITRAGE ANALYSIS")
    print("="*80)
    
    all_results = []
    
    for contracts in [10, 50, 100]:
        for slippage_bps in [25, 50]:
            print(f"\nTarget: {contracts} contracts, Max slippage: {slippage_bps} bps")
            print("─" * 80)
            
            arb_results = compute_arbitrage(poly_data, kalshi_data, contracts, slippage_bps)
            
            if "error" in arb_results:
                print(f"❌ {arb_results['error']}")
                continue
            
            for result in arb_results.get("results", []):
                print(f"\n{result['direction']}")
                print(f"  Contracts filled: {result['actual_contracts']}/{result['target_contracts']}")
                print(f"  Avg prices: Poly={result['poly_avg_price']:.4f}, Kalshi={result['kalshi_avg_price']:.4f}")
                print(f"  Gross cost: ${result['gross_cost']:.2f}")
                print(f"  Fees: Poly=${result['poly_fee']:.2f}, Kalshi=${result['kalshi_fee']:.2f}, Total=${result['total_fees']:.2f}")
                print(f"  Slippage: Poly=${result['poly_slippage']:.4f}, Kalshi=${result['kalshi_slippage']:.4f}, Total=${result['total_slippage']:.4f} ({result['slippage_bps']:.1f} bps)")
                print(f"  Net cost: ${result['net_cost']:.2f}")
                print(f"  Edge: Gross=${result['edge_gross']:.2f}, Net=${result['edge_net']:.2f} ({result['edge_net_pct']:.2f}%)")
                
                status = ""
                if result['meets_5pct_threshold']:
                    status = "✅ PASSES 5% THRESHOLD"
                elif result['is_profitable']:
                    status = "⚠️  Profitable but <5%"
                else:
                    status = "❌ Not profitable"
                
                if not result['passes_slippage_check']:
                    status += " (FAILS slippage check)"
                
                print(f"  Status: {status}")
                
                all_results.append({
                    "target_contracts": contracts,
                    "max_slippage_bps": slippage_bps,
                    **result
                })
    
    return {
        "pair_name": pair.name,
        "polymarket_data": poly_data,
        "kalshi_data": kalshi_data,
        "resolution_check": resolution_check,
        "arbitrage_results": all_results,
    }


async def main():
    """Main analysis function."""
    
    # Define the two event pairs
    pairs = [
        EventPair(
            name="Pair A: Boxing (Jake Paul vs Anthony Joshua)",
            polymarket_url="https://polymarket.com/event/boxing-jake-paul-vs-anthony-joshua-third-option-included",
            kalshi_url="https://kalshi.com/markets/kxboxing/boxing-match-champion/kxboxing-25dec19jpauajos",
        ),
        EventPair(
            name="Pair B: 2028 Republican Nominee/Primary Winner",
            polymarket_url="https://polymarket.com/event/republican-presidential-nominee-2028?tid=1765837288355",
            kalshi_url="https://kalshi.com/markets/kxpresnomr/republican-primary-winner/kxpresnomr-28",
        ),
    ]
    
    results = []
    for pair in pairs:
        result = await analyze_pair(pair)
        results.append(result)
    
    # Generate summary report
    print("\n\n" + "="*80)
    print("FINAL SUMMARY")
    print("="*80)
    
    for result in results:
        print(f"\n{result['pair_name']}")
        print("─" * 80)
        
        if "error" in result:
            print(f"❌ Error: {result['error']}")
            continue
        
        res_check = result.get("resolution_check", {})
        print(f"Resolution: {res_check.get('verdict', 'Unknown')}")
        
        arb_results = result.get("arbitrage_results", [])
        if isinstance(arb_results, dict) and "error" in arb_results:
            print(f"Arbitrage: {arb_results['error']}")
        elif arb_results:
            # Find best result
            profitable = [r for r in arb_results if r.get("is_profitable", False)]
            meets_threshold = [r for r in arb_results if r.get("meets_5pct_threshold", False)]
            
            if meets_threshold:
                best = max(meets_threshold, key=lambda r: r.get("edge_net_pct", 0))
                print(f"✅ REAL EXECUTABLE ARB ≥5% EXISTS")
                print(f"   Best: {best['edge_net_pct']:.2f}% with {best['actual_contracts']} contracts")
            elif profitable:
                best = max(profitable, key=lambda r: r.get("edge_net_pct", 0))
                print(f"⚠️  Positive edge exists but <5%")
                print(f"   Best: {best['edge_net_pct']:.2f}% with {best['actual_contracts']} contracts")
            else:
                print(f"❌ No profitable arbitrage found")
                # Diagnose why
                if arb_results:
                    sample = arb_results[0]
                    gross_cost = sample.get("gross_cost", 0)
                    if gross_cost >= sample.get("actual_contracts", 1):
                        print(f"   Reason: Sum of asks ≥ $1 (no arb before fees)")
                    else:
                        print(f"   Reason: Fees and slippage kill edge")


if __name__ == "__main__":
    asyncio.run(main())
