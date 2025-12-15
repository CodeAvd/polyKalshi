# MVP Definition: "Working" Criteria

## Status: LOCKED ✅

This document defines what "MVP working" means to prevent scope drift.

---

## What "Working" Means

The MVP scanner is **working** when it:

1. ✅ **Loads** `mapping.v2.yaml` successfully
2. ✅ **Fetches** both YES+NO outcomes per venue
3. ✅ **Computes** executable buy cost from order book depth (asks only)
4. ✅ **Calculates** `edge_net = 1 − (cost_leg1 + cost_leg2 + fees + slippage + rounding)`
5. ✅ **Evaluates** both hedge directions automatically (YES@A + NO@B and NO@A + YES@B)
6. ✅ **Flags** only opportunities where **0.01 ≤ edge_net ≤ 0.05** (1%–5%)
7. ✅ **Filters** by time-to-close and liquidity at the chosen size

---

## 1. Data Source Endpoints & Normalization

### Critical Rule: Normalization

**Everything inside the engine must be:**
- **Prices**: Dollars in [0, 1] range (not cents)
- **Size**: Contracts/shares consistently

This is the **#1 source of silent bugs** — enforce at adapter boundaries.

### Polymarket

#### Market Discovery
- **Endpoint**: `GET https://gamma-api.polymarket.com/markets?closed=false&limit=100`
- **Returns**: List of markets, each with multiple outcome tokens
- **Structure**:
  ```json
  {
    "condition_id": "...",
    "question": "Will X happen?",
    "tokens": [
      {"token_id": "abc123", "outcome": "YES"},
      {"token_id": "def456", "outcome": "NO"}
    ],
    "end_date_iso": "2024-12-20T00:00:00Z"
  }
  ```
- **Mapping**: Each token becomes a separate `Market` object

#### Order Book (Single Token)
- **Endpoint**: `GET https://clob.polymarket.com/book?token_id={token_id}`
- **Returns**: Direct bids and asks
- **Structure**:
  ```json
  {
    "bids": [
      {"price": "0.45", "size": "100.50"},
      {"price": "0.44", "size": "200.00"}
    ],
    "asks": [
      {"price": "0.46", "size": "150.00"},
      {"price": "0.47", "size": "300.00"}
    ]
  }
  ```
- **Normalization**:
  - ✅ Prices already in [0, 1] format
  - ✅ Size is in dollar notional
  - ✅ No conversion needed
  - ✅ Asks are provided directly (not derived)

#### Batch Order Books (Efficient Scanning)
- **Endpoint**: `POST https://clob.polymarket.com/books`
- **Body**: `{"token_ids": ["abc123", "def456", ...]}`
- **Returns**: Multiple order books in single request
- **Use**: Production optimization (not required for MVP)

---

### Kalshi

#### Market Discovery
- **Endpoint**: `GET https://trading-api.kalshi.com/trade-api/v2/markets?status=open&limit=100`
- **Returns**: List of markets (each represents a single event with YES/NO outcomes)
- **Structure**:
  ```json
  {
    "markets": [
      {
        "ticker": "INXD-24DEC16",
        "title": "Will S&P 500 close above 4000?",
        "close_time": "2024-12-16T21:00:00Z",
        "volume_24h": 5000
      }
    ]
  }
  ```
- **Mapping**: Each ticker becomes TWO `Market` objects (YES and NO)

#### Order Book
- **Endpoint**: `GET https://trading-api.kalshi.com/trade-api/v2/markets/{ticker}/orderbook`
- **Returns**: **BIDS ONLY** for YES and NO sides
- **Structure**:
  ```json
  {
    "orderbook": {
      "yes": [
        {"price": 52, "size": 100},  // Cents [0, 100]
        {"price": 51, "size": 200}
      ],
      "no": [
        {"price": 45, "size": 150},
        {"price": 44, "size": 300}
      ]
    }
  }
  ```

#### Critical Normalization Rules for Kalshi

**Kalshi returns bids only. For "buy pricing" (asks), you MUST derive:**

```python
# To BUY YES, you need the ask price for YES
ask(YES) = 1.00 − bid(NO)

# To BUY NO, you need the ask price for NO
ask(NO) = 1.00 − bid(YES)
```

**Price Format Handling (Dual Format Support):**

Kalshi is rolling out two price formats:
1. **NEW**: `price_dollars` (fixed-point decimal in [0, 1])
2. **LEGACY**: `price` (integer cents in [0, 100])

**Parser must handle both with fallback:**

```python
if "price_dollars" in data:
    price = Decimal(data["price_dollars"])  # Prefer new format
else:
    price = Decimal(data["price"]) / 100    # Fallback to legacy
```

**Why Both Formats:**
- `price_dollars`: More precise (e.g., 0.5234)
- `price`: Legacy integer cents (e.g., 52 → $0.52)
- During rollout, both may be present → always prefer `price_dollars`

**Complete Transformation Example:**

```python
# Kalshi API response
{
  "orderbook": {
    "yes": [{"price": 52, "size": 100}],  # YES bid at $0.52
    "no": [{"price": 45, "size": 150}]    # NO bid at $0.45
  }
}

# For YES market (outcome=YES):
bids = [{"price": 0.52, "size": 100}]  # YES bids directly
asks = [{"price": 0.55, "size": 150}]  # 1.00 - 0.45 (from NO bid)

# For NO market (outcome=NO):
bids = [{"price": 0.45, "size": 150}]  # NO bids directly
asks = [{"price": 0.48, "size": 100}]  # 1.00 - 0.52 (from YES bid)
```

---

## 2. Edge Calculation Formula

### The Exact Formula

```
edge_net = 1.00 − (p1_exec + p2_exec + fees + slippage + rounding)
```

**Where:**
- `p1_exec`: Executable price for leg 1 (depth-aware average fill from asks)
- `p2_exec`: Executable price for leg 2 (depth-aware average fill from asks)
- `fees`: Total trading fees for both legs (per share)
- `slippage`: Total slippage from walking the order book (per share)
- `rounding`: Total conservative rounding cost (per share)

**All values normalized to per-share basis.**

### Example Calculation

```
Event: "S&P 500 above 4000 on Dec 16"
Target size: $1000 per leg

Leg 1: BUY YES @ Polymarket
  - Best ask: $0.4500
  - Depth analysis: can fill $1000 at avg $0.4520
  - Fee: 0.2% taker = $0.0009 per share
  - Slippage: $0.0020 per share
  - Rounding: $0.0005 per share
  - p1_exec = $0.4520

Leg 2: BUY NO @ Kalshi
  - Kalshi YES bid: $0.52
  - Implied NO ask: 1.00 - 0.52 = $0.48
  - Depth analysis: can fill $1000 at avg $0.4850
  - Fee: 7% taker (capped) = $0.0340 per share
  - Slippage: $0.0050 per share
  - Rounding: $0.0005 per share
  - p2_exec = $0.4850

Edge Calculation (per share):
  edge_net = 1.00 - (0.4520 + 0.4850 + 0.0009 + 0.0340 + 0.0020 + 0.0050 + 0.0005 + 0.0005)
           = 1.00 - 0.9799
           = $0.0201 per share
           = 2.01%

✅ PASS: 0.01 ≤ 0.0201 ≤ 0.05
```

---

## 3. Hedge Direction Evaluation

### Automatic Evaluation of Both Directions

For each real-world event mapped across two venues, the scanner evaluates **both hedge directions**:

**Direction A**: YES@Venue1 + NO@Venue2
**Direction B**: NO@Venue1 + YES@Venue2

### Implementation via Mapping

The `mapping.v2.yaml` structure ensures both directions are evaluated:

```yaml
- event_id: "sp500_dec16"
  venues:
    polymarket:
      token_id_yes: "abc123"
      token_id_no: "def456"
    kalshi:
      ticker: "INXD-24DEC16"
```

The loader creates market pairs:
1. `(YES@polymarket, NO@kalshi)`
2. `(NO@polymarket, YES@kalshi)`

Both are scanned independently, and the best edge is reported.

---

## 4. Filtering Criteria

### Edge Range: [1%, 5%]

**Rule**: `0.01 ≤ edge_net ≤ 0.05`

**Rationale**:
- **Below 1%**: Noise, not worth execution risk
- **Above 5%**: Suspiciously high, likely indicates:
  - Stale data
  - Market inefficiency requiring investigation
  - Data quality issue

### Liquidity Filter

**Rule**: `actual_size / target_size ≥ 0.8` (default 80%)

**Checks**:
- Order book has sufficient depth at both venues
- Can execute at least 80% of target position size
- Avoids paper-only opportunities

### Market Open Filter

**Rule**: `now < market.close_time` for BOTH legs

**Checks**:
- Neither market has closed
- Both markets still accepting orders

### Staleness Filter

**Rule**: `age(order_book) ≤ 60 seconds`

**Checks**:
- Order book data is recent
- Prices reflect current state

### Time-to-Close Filter

**Rule**: `time_to_close ≥ 1 hour`

**Rationale**:
- Need time to execute both legs
- Avoid execution risk near close
- Time for manual review

---

## 5. Implementation Checklist

### Adapter Verification

**Polymarket** (`arbscan/adapters/polymarket.py`):
- [x] Uses Gamma API for market discovery
- [x] Uses CLOB API `/book?token_id=...` for order books
- [x] Prices in [0, 1] dollar format
- [x] Returns direct bids and asks (no derivation)
- [x] Creates one Market per token (YES and NO separate)

**Kalshi** (`arbscan/adapters/kalshi.py`):
- [x] Uses `/markets` for discovery
- [x] Uses `/markets/{ticker}/orderbook` for order books
- [x] Creates TWO Markets per ticker (YES and NO)
- [ ] **VERIFY**: Converts cents to dollars (`price / 100`)
- [ ] **VERIFY**: Derives asks from opposite side bids correctly
- [ ] **VERIFY**: Handles both YES and NO market types

### Engine Verification

**MVP Opportunity Finder** (`arbscan/engine/opportunities_mvp.py`):
- [x] Uses exact formula for edge_net
- [x] Evaluates both hedge directions (via mapping pairs)
- [x] Filters by edge range [1%, 5%]
- [x] Filters by liquidity (80% fillable)
- [x] Filters by staleness (60s)
- [x] Filters by time-to-close (1h)
- [x] Validates opposite outcomes

### Mapping Loader Verification

**Mapping V2 Loader** (`arbscan/matching/loader_v2.py`):
- [x] Loads `mapping.v2.yaml`
- [x] Validates schema
- [x] Creates market pairs in both directions
- [x] Validates markets are open
- [x] Validates time-to-close

---

## 6. Testing Strategy

### Unit Tests

**Critical Tests** (`tests/test_opportunities_mvp.py`):
- [x] Edge formula produces correct values
- [x] Both hedge directions evaluated
- [x] Edge range filter [1%, 5%]
- [x] Liquidity filter
- [x] Staleness filter
- [x] Time-to-close filter
- [x] Opposite outcome validation

### Adapter Tests

**Polymarket**:
- [ ] Market discovery returns valid markets
- [ ] Order book parsing handles real API responses
- [ ] Prices are in [0, 1] range

**Kalshi**:
- [ ] Market discovery creates YES+NO pairs
- [ ] Order book conversion: cents → dollars
- [ ] Ask derivation: `ask(YES) = 1 - bid(NO)`
- [ ] Ask derivation: `ask(NO) = 1 - bid(YES)`

### Integration Tests

- [ ] Load real `mapping.v2.yaml`
- [ ] Fetch real order books from both venues
- [ ] Scanner produces opportunities with correct edge calculations
- [ ] All filters work correctly
- [ ] Output format matches specification

---

## 7. Known Risks & Verification Points

### Silent Bug Sources (Priority Order)

1. **Kalshi ask price derivation**
   - Must derive from opposite side
   - Must convert cents to dollars
   - Easy to get backwards or forget conversion

2. **Outcome mapping confusion**
   - Ensure YES@Kalshi maps to correct token
   - Ensure NO@Kalshi maps to correct token

3. **Fee calculation per-share normalization**
   - Fees are usually absolute ($)
   - Must convert to per-share basis for formula

4. **Order book staleness**
   - Timestamp must reflect actual fetch time
   - Not creation time or market open time

---

## 8. Success Criteria

### The MVP is "working" when:

1. ✅ Loads `mapping.v2.yaml` without errors
2. ✅ Fetches real Polymarket + Kalshi markets
3. ✅ Fetches real order books for mapped events
4. ✅ Computes edge_net using exact formula
5. ✅ Evaluates both hedge directions per event
6. ✅ Reports only 1-5% edge opportunities
7. ✅ Filters by liquidity, staleness, time-to-close
8. ✅ Output shows correct breakdown (prices, fees, slippage, edge)
9. ✅ Manual verification of at least one opportunity

### Example Success Output

```
Scanning 10 mapped events (20 hedge directions)...

✓ Found 3 opportunities:

1. MVP Opportunity sp500_dec16: YES@polymarket + NO@kalshi 
   → edge_net=2.15% ($21.50) size=$980 closes_in=8.3h
   
2. MVP Opportunity sp500_dec16: NO@polymarket + YES@kalshi 
   → edge_net=1.80% ($18.00) size=$1000 closes_in=8.3h
   
3. MVP Opportunity nasdaq_dec20: YES@polymarket + NO@kalshi 
   → edge_net=3.45% ($34.50) size=$950 closes_in=12.1h

Filtered out:
- 12 below min edge (< 1%)
- 2 above max edge (> 5%)
- 1 insufficient liquidity
- 2 closing too soon (< 1h)
```

---

## 9. Out of Scope (Post-MVP)

The following are explicitly **NOT** required for MVP:

- ❌ Batch order book fetching (optimization)
- ❌ Persistence to database
- ❌ Real-time alerting
- ❌ Historical tracking
- ❌ Execution capabilities
- ❌ Web UI
- ❌ Advanced analytics
- ❌ Multi-way arbitrage (>2 venues)

---

## 10. References

- **Specification**: `/workspace/MVP_SPECIFICATION.md`
- **Implementation**: `arbscan/engine/opportunities_mvp.py`
- **Tests**: `tests/test_opportunities_mvp.py`
- **Mapping Schema**: `arbscan/matching/schema_v2.py`
- **Polymarket Adapter**: `arbscan/adapters/polymarket.py`
- **Kalshi Adapter**: `arbscan/adapters/kalshi.py`
- **Fee Implementation**: `FEE_IMPLEMENTATION.md`

---

**Document Status**: LOCKED ✅
**Last Updated**: 2024-12-15
**Version**: 1.0
