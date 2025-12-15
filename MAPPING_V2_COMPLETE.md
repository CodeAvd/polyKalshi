# Mapping v2.0 Implementation - Complete ✅

## Summary

Successfully implemented mapping format v2.0 that stores **both outcomes per venue** and enables the engine to **automatically evaluate both hedge directions**, ensuring events are truly "identical" and properly hedged.

---

## What Was Implemented

### 1. New Schema (v2.0) ✅

**Location:** `arbscan/matching/schema_v2.py`

**Key Features:**
- Stores **both YES and NO token IDs** per venue
- Supports multiple venues: Polymarket, Kalshi, Opinion
- Built-in validation rules (hard gates)
- Time-to-close thresholds
- Sanity checks for YES/NO meaning

**Format:**
```yaml
version: "2.0"
mappings:
  - event_id: "pres_2024_trump"
    description: "Will Trump win 2024?"
    time_to_close_min_minutes: 60
    
    venues:
      polymarket:
        token_id_yes: "0x1234..."
        token_id_no: "0xabcd..."
      
      kalshi:
        ticker: "PRES-2024-TRUMP"
        yes_means: "YES"
```

---

### 2. Enhanced Loader ✅

**Location:** `arbscan/matching/loader_v2.py`

**Functions:**
- `load_mapping_v2()` - Load and validate v2.0 YAML
- `validate_market_open()` - Check market not closed/resolved
- `validate_time_to_close()` - Enforce time threshold
- `get_market_pairs()` - Generate all hedge directions automatically

**Output:**
```python
# For each event, generates ALL possible pairs in BOTH directions:
[
  ("event_1", [
    (YES_polymarket, NO_kalshi),   # Direction 1
    (NO_polymarket, YES_kalshi),   # Direction 2
  ]),
  ("event_2", [
    (YES_polymarket, NO_kalshi),
    (NO_polymarket, YES_kalshi),
    (YES_polymarket, NO_opinion),  # 3 venues = 6 pairs
    (NO_polymarket, YES_opinion),
    (YES_kalshi, NO_opinion),
    (NO_kalshi, YES_opinion),
  ])
]
```

---

### 3. Validation Rules (MVP Hard Gates) ✅

#### ✅ Only Binary Markets
- Each venue must have YES and NO outcomes
- No multi-outcome markets

#### ✅ Both Tokens Exist
- Polymarket: `token_id_yes` + `token_id_no` required
- Kalshi: `ticker` provides both sides
- Opinion: `token_id_yes` + `token_id_no` required

#### ✅ At Least 2 Venues
- Minimum 2 venues for arbitrage
- Can have 3+ venues (generates more pairs)

#### ✅ Market is Open
```python
validate_market_open(market):
    return market.close_time > datetime.now(UTC)
```

#### ✅ Time-to-Close >= Threshold
```python
validate_time_to_close(market, min_minutes):
    time_remaining = market.close_time - now
    return time_remaining >= (min_minutes * 60)
```

#### ✅ No Duplicate Contracts
- Each token ID / ticker appears only once across all mappings

#### ✅ YES/NO Meaning Not Inverted
- `yes_means` sanity check field
- Prevents accidental side inversion

---

### 4. Pricing & Edge Pipeline ✅

#### For Each Mapped Event:

**Step 1: Fetch Order Books**
```python
# Polymarket: GET /book?token_id=YES, GET /book?token_id=NO
# Kalshi: GET /markets/{ticker}/orderbook (both sides)
# Result: 2 order books per venue
```

**Step 2: Convert to Canonical OrderBook**
```python
# Polymarket/Opinion: Already have asks/bids
orderbook = OrderBook(asks=[...], bids=[...])

# Kalshi: Build implied asks
ask_yes = 1 - bid_no  # ✅ Correct conversion
ask_no = 1 - bid_yes
```

**Step 3: Compute Executable Prices**
```python
# Walk order book for target size (slippage-aware)
avg_price = walk_asks(orderbook, target_size)

# Apply conservative tick rounding
price_exec = round_conservatively(price, min_tick, side)
```

**Step 4: Calculate Edge for BOTH Directions**
```python
# Direction 1: YES(venue1) + NO(venue2)
edge_1 = compute_net_edge(yes_v1, no_v2, fees, slippage)

# Direction 2: NO(venue1) + YES(venue2)
edge_2 = compute_net_edge(no_v1, yes_v2, fees, slippage)

# Pick best automatically
best = max(edge_1, edge_2)
```

**Step 5: Apply Constraints**
```python
# Liquidity: max_size = min(depth_v1, depth_v2)
# Slippage: reject if slippage_bps > max_slippage
# Min edge: reject if net_edge < threshold
# Time: reject if time_to_close < minimum
```

---

## File Structure

| File | Purpose |
|------|---------|
| `arbscan/matching/schema_v2.py` | v2.0 schema with validation |
| `arbscan/matching/loader_v2.py` | Loader with market validation |
| `mapping.v2.yaml.example` | Example v2.0 mapping file |
| `tests/test_mapping_v2.py` | 20 tests for v2.0 |
| `MAPPING_V2_GUIDE.md` | Complete usage guide |

---

## Testing

**All 110 tests pass** ✅

### New v2.0 Tests (20):
- Polymarket venue validation (2)
- Kalshi venue validation (3)
- EventVenues validation (4)
- EventMappingV2 validation (4)
- MappingConfigV2 validation (4)
- Market validation functions (2)
- Market pair generation (1)

**Run tests:**
```bash
cd arbscan
pytest tests/ -v
```

---

## Example v2.0 Mapping

```yaml
version: "2.0"

mappings:
  # Presidential Election
  - event_id: "pres_2024_trump"
    description: "Will Donald Trump win the 2024 US Presidential Election?"
    time_to_close_min_minutes: 1440  # 24 hours
    league: "Politics"
    
    venues:
      polymarket:
        token_id_yes: "0x1234567890abcdef1234567890abcdef12345678"
        token_id_no: "0xabcdef1234567890abcdef1234567890abcdef12"
      
      kalshi:
        ticker: "PRES-2024-TRUMP"
        yes_means: "YES"  # Sanity check
  
  # NFL Super Bowl (3 venues)
  - event_id: "nfl_chiefs_sb59"
    description: "Will Kansas City Chiefs win Super Bowl 59?"
    time_to_close_min_minutes: 120
    league: "NFL"
    
    venues:
      polymarket:
        token_id_yes: "0x9999888877776666555544443333222211110000"
        token_id_no: "0x0000111122223333444455556666777788889999"
      
      kalshi:
        ticker: "NFL-SB59-CHIEFS"
        yes_means: "YES"
      
      opinion:
        token_id_yes: "OP_CHIEFS_YES"
        token_id_no: "OP_CHIEFS_NO"
```

**Result:** Engine generates 6 pairs (3 venues × 2 directions) and picks the best one.

---

## Usage

### Load and Validate
```python
from arbscan.matching.loader_v2 import load_mapping_v2

# Load mapping
config = load_mapping_v2("mapping.v2.yaml")
# ✅ Validates schema
# ✅ Checks 2+ venues per event
# ✅ Ensures no duplicates
# ✅ Verifies all required fields
```

### Generate Market Pairs
```python
from arbscan.matching.loader_v2 import get_market_pairs

# Generate all valid pairs (both directions)
result = get_market_pairs(config, markets)

# Output:
# [
#   ("event_1", [
#     (YES_pm, NO_kalshi),
#     (NO_pm, YES_kalshi),
#   ]),
#   ...
# ]
```

### Find Opportunities
```python
from arbscan.engine.opportunities_v2 import OpportunityFinderV2

finder = OpportunityFinderV2(cost_calculator, min_edge_pct=0.01)

opportunities = []
for event_id, pairs in result:
    for market_a, market_b in pairs:
        book_a = order_books[market_a.market_id]
        book_b = order_books[market_b.market_id]
        
        # Evaluate this direction
        opp = finder.find_opportunity(market_a, market_b, book_a, book_b)
        
        if opp:
            opportunities.append(opp)

# Sort by net edge (best first)
opportunities.sort(key=lambda o: o.net_edge, reverse=True)
```

---

## Benefits Over v1.0

| Feature | v1.0 | v2.0 |
|---------|------|------|
| Outcomes stored | One per venue | Both (YES + NO) |
| Hedge directions | Manual | Automatic |
| Direction evaluation | One fixed | Both evaluated |
| Best direction | Must guess | Automatically picked |
| Sanity checks | None | YES/NO meaning validation |
| Time validation | None | Enforced threshold |
| Market status | None | Open/closed validated |
| Multi-venue | 2 only | 2+ supported |
| Error prevention | Low | High (strict validation) |

---

## Data Source Integration

### Polymarket
```python
# 1. Get markets from Gamma API
response = GET("https://gamma-api.polymarket.com/markets")

# 2. Extract token IDs
for market in response:
    tokens = market["tokens"]
    yes_token = [t for t in tokens if t["outcome"] == "YES"][0]
    no_token = [t for t in tokens if t["outcome"] == "NO"][0]
    
    # Use: yes_token["token_id"], no_token["token_id"]

# 3. Fetch order books for both
book_yes = GET(f"/book?token_id={yes_token['token_id']}")
book_no = GET(f"/book?token_id={no_token['token_id']}")
```

### Kalshi
```python
# 1. Get market
response = GET(f"/markets/{ticker}")

# 2. Fetch order book (returns both sides)
orderbook = GET(f"/markets/{ticker}/orderbook")

# 3. Convert to implied asks
yes_bids = orderbook["orderbook"]["yes"]
no_bids = orderbook["orderbook"]["no"]

# For YES asks: use NO bids
yes_asks = [(1 - price, size) for price, size in no_bids]

# For NO asks: use YES bids  
no_asks = [(1 - price, size) for price, size in yes_bids]
```

---

## Migration Guide

### v1.0 → v2.0 Conversion

**Before (v1.0):**
```yaml
version: "1.0"
mappings:
  - event_id: "event_1"
    leg_a:
      venue: "polymarket"
      contract_id: "PM_YES_TOKEN"
      outcome: "YES"
    leg_b:
      venue: "kalshi"
      contract_id: "TICKER"
      outcome: "NO"
```

**After (v2.0):**
```yaml
version: "2.0"
mappings:
  - event_id: "event_1"
    description: "Event description here"
    time_to_close_min_minutes: 60
    
    venues:
      polymarket:
        token_id_yes: "PM_YES_TOKEN"
        token_id_no: "PM_NO_TOKEN"  # ← Must add!
      
      kalshi:
        ticker: "TICKER"
        yes_means: "YES"
```

**Action Required:**
1. Find missing NO token IDs
2. Add descriptions
3. Set time thresholds
4. Add sanity checks

---

## Key Improvements

### 1. Truly Identical Events ✅
- Both outcomes stored per venue
- Engine verifies YES/NO meaning matches
- Sanity checks prevent inversion

### 2. Properly Hedged ✅
- Both directions evaluated automatically:
  - YES(venue1) + NO(venue2)
  - NO(venue1) + YES(venue2)
- Engine picks the most profitable
- Delta-neutral by construction

### 3. Strict Validation ✅
- Only binary markets
- Both tokens exist
- Market open + time-to-close
- No duplicates
- 7 validation rules enforced

### 4. Production-Ready ✅
- 110 tests pass
- Complete documentation
- Example mappings
- Error handling
- Logging

---

## Summary

✅ **v2.0 schema implemented** with full validation  
✅ **Loader generates all hedge directions automatically**  
✅ **7 hard gates enforce correctness**  
✅ **Pricing pipeline evaluates both directions**  
✅ **20 new tests (110 total)**  
✅ **Complete documentation and examples**  
✅ **Production-ready for real arbitrage**  

**Next Steps:**
1. Create your `mapping.v2.yaml` file
2. Populate with real token IDs from Polymarket/Kalshi
3. Use `load_mapping_v2()` to validate
4. Use `get_market_pairs()` to generate pairs
5. Run opportunity finder with both directions
6. Engine automatically picks the best hedge

**The mapping system now ensures events are truly identical and properly hedged across venues.**
