#!/usr/bin/env python3
"""
Helper script to search Kalshi markets for mapping.

Usage:
    python get_kalshi_markets.py "Los Angeles"
    python get_kalshi_markets.py "Detroit"
    python get_kalshi_markets.py "Trump"
"""

import sys
import asyncio
import httpx
from datetime import datetime


async def search_kalshi(query: str, limit: int = 50):
    """Search Kalshi API for markets by query."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Fetch markets
        try:
            resp = await client.get(
                "https://api.elections.kalshi.com/trade-api/v2/markets",
                params={"limit": limit, "status": "active"}
            )
            data = resp.json()
        except Exception as e:
            print(f"❌ Failed to fetch markets: {e}")
            return
        
        markets = data.get("markets", [])
        if not markets:
            print(f"❌ No active markets found")
            return
        
        # Search for matching markets
        query_lower = query.lower()
        matches = []
        for market in markets:
            title = market.get("title", "")
            ticker = market.get("ticker", "")
            subtitle = market.get("subtitle", "")
            
            # Check if query matches title, ticker, or subtitle
            if (query_lower in title.lower() or 
                query_lower in ticker.lower() or 
                query_lower in subtitle.lower()):
                matches.append(market)
        
        if not matches:
            print(f"❌ No markets found matching: {query}")
            print(f"\nSearched {len(markets)} active markets.")
            return
        
        print(f"\n{'='*80}")
        print(f"Found {len(matches)} market(s) matching '{query}'")
        print(f"{'='*80}\n")
        
        for market in matches:
            ticker = market.get("ticker", "N/A")
            title = market.get("title", "N/A")
            subtitle = market.get("subtitle", "")
            status = market.get("status", "N/A")
            close_time_str = market.get("close_time", "")
            
            # Parse close time
            try:
                close_time = datetime.fromisoformat(close_time_str.replace("Z", "+00:00"))
                time_to_close = close_time - datetime.now(close_time.tzinfo)
                days_to_close = time_to_close.days
                close_time_display = close_time.strftime("%Y-%m-%d %H:%M UTC")
            except:
                close_time_display = close_time_str
                days_to_close = "?"
            
            # Get current prices
            yes_bid = market.get("yes_bid", 0) / 100.0 if market.get("yes_bid") else None
            yes_ask = market.get("yes_ask", 0) / 100.0 if market.get("yes_ask") else None
            no_bid = market.get("no_bid", 0) / 100.0 if market.get("no_bid") else None
            no_ask = market.get("no_ask", 0) / 100.0 if market.get("no_ask") else None
            
            volume_24h = market.get("volume_24h", 0)
            open_interest = market.get("open_interest", 0)
            
            print(f"Ticker: {ticker}")
            print(f"Title: {title}")
            if subtitle:
                print(f"Subtitle: {subtitle}")
            print(f"Status: {status}")
            print(f"Close time: {close_time_display} ({days_to_close} days)")
            print(f"\nPrices:")
            if yes_bid is not None and yes_ask is not None:
                print(f"  YES: ${yes_bid:.4f} bid / ${yes_ask:.4f} ask (spread: ${yes_ask - yes_bid:.4f})")
            if no_bid is not None and no_ask is not None:
                print(f"  NO:  ${no_bid:.4f} bid / ${no_ask:.4f} ask (spread: ${no_ask - no_bid:.4f})")
            
            print(f"\nVolume & Liquidity:")
            print(f"  24h volume: {volume_24h:,} contracts")
            print(f"  Open interest: {open_interest:,} contracts")
            
            # Print YAML format
            print(f"\n📋 YAML Format:")
            print(f"  kalshi:")
            print(f"    ticker: \"{ticker}\"")
            
            # Test order book fetch
            print(f"\n🔍 Testing order book fetch...")
            try:
                book_resp = await client.get(
                    f"https://api.elections.kalshi.com/trade-api/v2/markets/{ticker}/orderbook"
                )
                if book_resp.status_code == 200:
                    book_data = book_resp.json()
                    orderbook = book_data.get("orderbook", {})
                    yes_orders = orderbook.get("yes", [])
                    no_orders = orderbook.get("no", [])
                    yes_bids = [o for o in yes_orders if o[1] > 0]  # [price, size] format
                    yes_asks = [o for o in yes_orders if o[1] < 0]
                    no_bids = [o for o in no_orders if o[1] > 0]
                    no_asks = [o for o in no_orders if o[1] < 0]
                    
                    print(f"  ✓ YES: {len(yes_bids)} bids, {len(yes_asks)} asks")
                    if yes_asks:
                        best_ask = min(yes_asks, key=lambda x: x[0])
                        print(f"    Best ask: ${best_ask[0]/100:.4f} ({abs(best_ask[1])} contracts)")
                    
                    print(f"  ✓ NO:  {len(no_bids)} bids, {len(no_asks)} asks")
                    if no_asks:
                        best_ask = min(no_asks, key=lambda x: x[0])
                        print(f"    Best ask: ${best_ask[0]/100:.4f} ({abs(best_ask[1])} contracts)")
                else:
                    print(f"  ✗ Failed to fetch order book: HTTP {book_resp.status_code}")
            except Exception as e:
                print(f"  ✗ Failed to fetch order book: {e}")
            
            print(f"\n{'-'*80}\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python get_kalshi_markets.py <search_query>")
        print("Example: python get_kalshi_markets.py 'Los Angeles'")
        print("         python get_kalshi_markets.py 'Trump'")
        sys.exit(1)
    
    query = " ".join(sys.argv[1:])
    asyncio.run(search_kalshi(query))
