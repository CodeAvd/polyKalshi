#!/usr/bin/env python3
"""
Helper script to suggest Kalshi markets that might match a Polymarket market.

Usage:
    python suggest_pairs.py "Will the Los Angeles Rams win Super Bowl LX?"
    python suggest_pairs.py --polymarket-slug "will-the-detroit-lions-win-super-bowl-lx"
"""

import sys
import asyncio
import argparse
import httpx
from difflib import SequenceMatcher


def fuzzy_match_score(str1: str, str2: str) -> float:
    """Calculate fuzzy match score between two strings (0-1)."""
    return SequenceMatcher(None, str1.lower(), str2.lower()).ratio()


def extract_keywords(text: str) -> set[str]:
    """Extract important keywords from a question."""
    # Common words to ignore
    stop_words = {
        "will", "the", "be", "a", "an", "in", "on", "at", "to", "for",
        "of", "and", "or", "is", "are", "was", "were", "by", "win", "wins"
    }
    
    words = text.lower().split()
    keywords = set()
    for word in words:
        # Clean punctuation
        word = word.strip("?,!.\"'")
        if len(word) > 2 and word not in stop_words:
            keywords.add(word)
    
    return keywords


async def fetch_polymarket_market(slug: str | None, question: str | None):
    """Fetch Polymarket market by slug or search by question."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            "https://gamma-api.polymarket.com/markets",
            params={"closed": "false", "limit": 500}
        )
        data = resp.json()
        
        if slug:
            # Find by slug
            for market in data:
                if market.get("slug") == slug:
                    return market
            print(f"❌ No market found with slug: {slug}")
            return None
        
        elif question:
            # Find by question match
            best_match = None
            best_score = 0.0
            
            for market in data:
                market_question = market.get("question", "")
                score = fuzzy_match_score(question, market_question)
                if score > best_score:
                    best_score = score
                    best_match = market
            
            if best_score > 0.5:
                return best_match
            
            print(f"❌ No close match found for: {question}")
            print(f"   Best match score: {best_score:.2f}")
            return None
    
    return None


async def fetch_kalshi_markets():
    """Fetch all active Kalshi markets."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(
                "https://api.elections.kalshi.com/trade-api/v2/markets",
                params={"limit": 200, "status": "active"}
            )
            data = resp.json()
            return data.get("markets", [])
        except Exception as e:
            print(f"❌ Failed to fetch Kalshi markets: {e}")
            return []


async def suggest_pairs(polymarket_slug: str | None, polymarket_question: str | None):
    """Suggest Kalshi markets that match a Polymarket market."""
    
    # Fetch Polymarket market
    pm_market = await fetch_polymarket_market(polymarket_slug, polymarket_question)
    if not pm_market:
        return
    
    pm_question = pm_market.get("question", "")
    pm_slug = pm_market.get("slug", "")
    
    print(f"\n{'='*80}")
    print(f"POLYMARKET MARKET")
    print(f"{'='*80}")
    print(f"Question: {pm_question}")
    print(f"Slug: {pm_slug}")
    
    # Extract token IDs
    import json
    clob_token_ids_str = pm_market.get("clobTokenIds", "[]")
    try:
        token_ids = json.loads(clob_token_ids_str)
    except:
        token_ids = []
    
    if len(token_ids) == 2:
        print(f"\nToken IDs:")
        print(f"  YES: {token_ids[0]}")
        print(f"  NO:  {token_ids[1]}")
    
    # Extract keywords from Polymarket question
    pm_keywords = extract_keywords(pm_question)
    print(f"\nKeywords: {', '.join(sorted(pm_keywords))}")
    
    # Fetch Kalshi markets
    print(f"\n{'='*80}")
    print(f"SEARCHING KALSHI MARKETS...")
    print(f"{'='*80}\n")
    
    kalshi_markets = await fetch_kalshi_markets()
    if not kalshi_markets:
        return
    
    # Score each Kalshi market
    candidates = []
    for km in kalshi_markets:
        ticker = km.get("ticker", "")
        title = km.get("title", "")
        subtitle = km.get("subtitle", "")
        
        # Combine title and subtitle for matching
        full_text = f"{title} {subtitle}"
        
        # Calculate fuzzy match score
        fuzzy_score = fuzzy_match_score(pm_question, full_text)
        
        # Calculate keyword overlap score
        km_keywords = extract_keywords(full_text)
        keyword_overlap = len(pm_keywords & km_keywords)
        keyword_score = keyword_overlap / max(len(pm_keywords), 1)
        
        # Combined score (weighted)
        combined_score = (fuzzy_score * 0.6) + (keyword_score * 0.4)
        
        if combined_score > 0.2:  # Threshold for candidates
            candidates.append({
                "ticker": ticker,
                "title": title,
                "subtitle": subtitle,
                "fuzzy_score": fuzzy_score,
                "keyword_score": keyword_score,
                "combined_score": combined_score,
                "shared_keywords": pm_keywords & km_keywords,
                "market": km,
            })
    
    # Sort by combined score
    candidates.sort(key=lambda x: x["combined_score"], reverse=True)
    
    if not candidates:
        print("❌ No matching Kalshi markets found.")
        return
    
    # Show top 5-10 candidates
    print(f"Found {len(candidates)} potential matches\n")
    print(f"{'='*80}")
    print(f"TOP MATCHES")
    print(f"{'='*80}\n")
    
    for i, candidate in enumerate(candidates[:10], 1):
        ticker = candidate["ticker"]
        title = candidate["title"]
        subtitle = candidate["subtitle"]
        combined_score = candidate["combined_score"]
        fuzzy_score = candidate["fuzzy_score"]
        keyword_score = candidate["keyword_score"]
        shared_keywords = candidate["shared_keywords"]
        market = candidate["market"]
        
        print(f"{i}. {ticker} (match score: {combined_score:.2f})")
        print(f"   Title: {title}")
        if subtitle:
            print(f"   Subtitle: {subtitle}")
        print(f"   Fuzzy: {fuzzy_score:.2f} | Keywords: {keyword_score:.2f}")
        print(f"   Shared keywords: {', '.join(sorted(shared_keywords))}")
        
        # Show current prices
        yes_ask = market.get("yes_ask", 0) / 100.0 if market.get("yes_ask") else None
        no_ask = market.get("no_ask", 0) / 100.0 if market.get("no_ask") else None
        if yes_ask and no_ask:
            sum_asks = yes_ask + no_ask
            print(f"   Prices: YES ${yes_ask:.4f} | NO ${no_ask:.4f} | Sum: ${sum_asks:.4f}")
        
        print()
    
    # Generate mapping YAML for top match
    if candidates:
        top = candidates[0]
        print(f"\n{'='*80}")
        print(f"SUGGESTED MAPPING (top match)")
        print(f"{'='*80}\n")
        
        print(f"  - event_id: \"TODO_EVENT_NAME\"")
        print(f"    description: \"{pm_question}\"")
        print(f"    time_to_close_min_minutes: 120")
        print(f"    venues:")
        print(f"      polymarket:")
        if len(token_ids) == 2:
            print(f"        token_id_yes: \"{token_ids[0]}\"")
            print(f"        token_id_no:  \"{token_ids[1]}\"")
        else:
            print(f"        token_id_yes: \"TODO\"")
            print(f"        token_id_no:  \"TODO\"")
        print(f"      kalshi:")
        print(f"        ticker: \"{top['ticker']}\"")
        print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Suggest Kalshi markets that match a Polymarket market"
    )
    parser.add_argument(
        "--polymarket-slug",
        help="Polymarket market slug"
    )
    parser.add_argument(
        "question",
        nargs="*",
        help="Polymarket market question (alternative to --polymarket-slug)"
    )
    
    args = parser.parse_args()
    
    if args.polymarket_slug:
        asyncio.run(suggest_pairs(polymarket_slug=args.polymarket_slug, polymarket_question=None))
    elif args.question:
        question = " ".join(args.question)
        asyncio.run(suggest_pairs(polymarket_slug=None, polymarket_question=question))
    else:
        print("Usage: python suggest_pairs.py <question>")
        print("   or: python suggest_pairs.py --polymarket-slug <slug>")
        print("\nExample:")
        print("  python suggest_pairs.py 'Will the Los Angeles Rams win Super Bowl LX?'")
        sys.exit(1)
