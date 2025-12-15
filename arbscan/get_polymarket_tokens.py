#!/usr/bin/env python3
"""
Helper script to extract Polymarket token IDs for mapping.

Usage:
    python get_polymarket_tokens.py "Los Angeles Rams"
    python get_polymarket_tokens.py "Detroit Lions"
"""

import sys
import asyncio
import json
import httpx


async def search_polymarket(query: str):
    """Search Polymarket Gamma API for markets by query."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Fetch markets
        resp = await client.get(
            "https://gamma-api.polymarket.com/markets",
            params={"closed": "false", "limit": 500}
        )
        data = resp.json()
        
        # Search for matching markets
        query_lower = query.lower()
        matches = []
        for market in data:
            question = market.get("question", "")
            if query_lower in question.lower() and "super bowl" in question.lower() and "2026" in question:
                matches.append(market)
        
        if not matches:
            print(f"❌ No markets found for: {query}")
            return
        
        print(f"\n{'='*80}")
        print(f"Found {len(matches)} market(s) matching '{query}'")
        print(f"{'='*80}\n")
        
        for market in matches:
            question = market.get("question")
            slug = market.get("slug")
            end_date = market.get("endDate")
            
            # Extract token IDs
            clob_token_ids_str = market.get("clobTokenIds", "[]")
            try:
                token_ids = json.loads(clob_token_ids_str)
            except:
                token_ids = []
            
            if len(token_ids) != 2:
                print(f"⚠️  Skipping {question} - invalid token count ({len(token_ids)})")
                continue
            
            print(f"Question: {question}")
            print(f"Slug: {slug}")
            print(f"End Date: {end_date}")
            print(f"\nToken IDs:")
            print(f"  YES: {token_ids[0]}")
            print(f"  NO:  {token_ids[1]}")
            
            # Print YAML format
            print(f"\n📋 YAML Format:")
            print(f"  polymarket:")
            print(f"    token_id_yes: \"{token_ids[0]}\"")
            print(f"    token_id_no:  \"{token_ids[1]}\"")
            print()
            
            # Test order book fetch
            print(f"🔍 Testing order book fetch...")
            try:
                book_resp = await client.get(
                    "https://clob.polymarket.com/book",
                    params={"token_id": token_ids[0]}
                )
                book_data = book_resp.json()
                bids = book_data.get("bids", [])
                asks = book_data.get("asks", [])
                print(f"  ✓ YES token: {len(bids)} bids, {len(asks)} asks")
                if asks:
                    print(f"    Best ask: ${asks[0]['price']} ({asks[0]['size']} size)")
            except Exception as e:
                print(f"  ✗ Failed to fetch order book: {e}")
            
            print(f"\n{'-'*80}\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python get_polymarket_tokens.py <team_name>")
        print("Example: python get_polymarket_tokens.py 'Los Angeles Rams'")
        sys.exit(1)
    
    query = " ".join(sys.argv[1:])
    asyncio.run(search_polymarket(query))
