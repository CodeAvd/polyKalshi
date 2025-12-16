"""
Verify what Polymarket and Kalshi APIs actually return for order book sizes.

This script fetches real order books and analyzes the size units to determine:
- Polymarket: size = contracts or notional?
- Kalshi: size = contracts (confirmed from docs)
"""

import asyncio
import sys
from decimal import Decimal

import httpx


async def verify_polymarket_size_units():
    """
    Test Polymarket order book size units.
    
    Expected: size should be in CONTRACTS (number of shares)
    Test: If size is in notional dollars, then size ≈ price × contracts
          If size is in contracts, then size is independent of price
    """
    print("=" * 80)
    print("POLYMARKET SIZE UNIT VERIFICATION")
    print("=" * 80)
    
    client = httpx.AsyncClient(timeout=10.0)
    
    try:
        # Get a sample market
        response = await client.get(
            "https://gamma-api.polymarket.com/markets",
            params={"closed": "false", "limit": 5}
        )
        markets = response.json()
        
        if not markets:
            print("❌ No markets found")
            return
        
        # Get first market's token IDs
        market = markets[0]
        question = market.get("question", "Unknown")
        
        import json as json_lib
        token_ids = json_lib.loads(market.get("clobTokenIds", "[]"))
        
        if len(token_ids) < 1:
            print("❌ No token IDs found")
            return
        
        token_id = token_ids[0]  # YES token
        
        print(f"\nMarket: {question}")
        print(f"Token ID: {token_id}")
        
        # Get order book
        response = await client.get(
            "https://clob.polymarket.com/book",
            params={"token_id": token_id}
        )
        
        book_data = response.json()
        
        # Analyze asks (sell orders)
        asks = book_data.get("asks", [])
        
        if not asks:
            print("❌ No asks found")
            return
        
        print(f"\nFound {len(asks)} ask orders")
        print("\nTop 5 asks:")
        print(f"{'Price':<10} {'Size':<15} {'Size/Price':<15} {'Analysis'}")
        print("-" * 70)
        
        for i, ask in enumerate(asks[:5]):
            price = Decimal(str(ask.get("price", "0")))
            size = Decimal(str(ask.get("size", "0")))
            
            if price > 0:
                ratio = size / price
                
                # Analysis: If size is in notional, then size/price = contracts
                # If size is already in contracts, then size/price would be artificially low
                
                # Heuristic: If size ≈ ratio (i.e., ratio close to 1), likely size = notional
                # If ratio >> 1 (e.g., ratio > 10), likely size = contracts already
                
                if ratio > 10:
                    analysis = "size ≈ contracts (ratio >> 1)"
                elif 0.5 < ratio < 2.0:
                    analysis = "size ≈ notional × price"
                else:
                    analysis = "unclear"
                
                print(f"{price:<10.3f} {size:<15.3f} {ratio:<15.3f} {analysis}")
        
        # Conclusion
        print("\n" + "=" * 70)
        print("ANALYSIS:")
        print("If most ratios are >> 1 (e.g., > 10), then size = contracts")
        print("If most ratios are ≈ 1, then size = notional dollars")
        print("=" * 70)
        
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        await client.aclose()


async def verify_kalshi_size_units():
    """
    Test Kalshi order book size units.
    
    Expected: size = contracts (confirmed from API docs)
    """
    print("\n\n" + "=" * 80)
    print("KALSHI SIZE UNIT VERIFICATION")
    print("=" * 80)
    
    client = httpx.AsyncClient(timeout=10.0, headers={"Accept": "application/json"})
    
    try:
        # Get a sample market
        response = await client.get(
            "https://api.elections.kalshi.com/trade-api/v2/markets",
            params={"status": "open", "limit": 5}
        )
        data = response.json()
        markets = data.get("markets", [])
        
        if not markets:
            print("❌ No markets found")
            return
        
        # Get first market
        market = markets[0]
        ticker = market.get("ticker")
        title = market.get("title", "Unknown")
        
        print(f"\nMarket: {title}")
        print(f"Ticker: {ticker}")
        
        # Get order book
        response = await client.get(
            f"https://api.elections.kalshi.com/trade-api/v2/markets/{ticker}/orderbook"
        )
        
        data = response.json()
        orderbook_data = data.get("orderbook", {})
        yes_data = orderbook_data.get("yes", [])
        
        if not yes_data:
            print("❌ No YES bids found")
            return
        
        print(f"\nFound {len(yes_data)} YES bids")
        print("\nTop 5 YES bids:")
        print(f"{'Price (cents)':<15} {'Price ($)':<15} {'Size':<15} {'Analysis'}")
        print("-" * 70)
        
        for i, bid in enumerate(yes_data[:5]):
            # Kalshi can return price in cents (legacy) or price_dollars (new)
            if isinstance(bid, dict):
                if "price_dollars" in bid:
                    price_dollars = Decimal(str(bid["price_dollars"]))
                    price_cents = price_dollars * 100
                else:
                    price_cents = Decimal(str(bid.get("price", 0)))
                    price_dollars = price_cents / 100
                
                size = Decimal(str(bid.get("size", 0)))
            else:
                # List format: [price_cents, size]
                price_cents = Decimal(str(bid[0]))
                price_dollars = price_cents / 100
                size = Decimal(str(bid[1]))
            
            # Kalshi docs confirm: size = number of contracts
            analysis = "contracts (per docs)"
            
            print(f"{price_cents:<15.0f} {price_dollars:<15.3f} {size:<15.0f} {analysis}")
        
        print("\n" + "=" * 70)
        print("CONFIRMED: Kalshi size = contracts (number of shares)")
        print("=" * 70)
        
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        await client.aclose()


async def main():
    """Run all verifications."""
    print("\n🔍 Order Book Size Unit Verification\n")
    
    await verify_polymarket_size_units()
    await verify_kalshi_size_units()
    
    print("\n\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print("Run this script to verify size units from real API data.")
    print("Based on the output, determine if Order.size should be:")
    print("  Option A: Contracts (shares) - requires no conversion in depth analysis")
    print("  Option B: Notional ($) - requires conversion: contracts = size / price")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
