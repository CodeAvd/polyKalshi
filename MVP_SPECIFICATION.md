# MVP Specification: "Working" Definition

## What "Working" Means

The MVP is **working** when, for each mapped event, the system:

1. ✅ Evaluates **both hedge directions**: YES@X + NO@Y and NO@X + YES@Y
2. ✅ Computes **executable buy cost** from order book asks (depth-aware)
3. ✅ Computes **edge_net** using the exact formula
4. ✅ Flags opportunities where **0.01 ≤ edge_net ≤ 0.05** (1% to 5%)
5. ✅ Filters by **sufficient liquidity** at chosen size
6. ✅ Filters by **market still open** / not stale
7. ✅ Filters by **time-to-close** validity window

---

## Edge Calculation Formula

### The Exact Formula

```
edge_net = 1 - (p1_exec + p2_exec + fees + slippage + rounding)
```

Where:
- `p1_exec`: Executable price for leg 1 (from order book asks, depth-aware average fill)
- `p2_exec`: Executable price for leg 2 (from order book asks, depth-aware average fill)
- `fees`: Total trading fees for both legs (normalized per share)
- `slippage`: Total slippage from walking the order book (normalized per share)
- `rounding`: Total conservative rounding cost (normalized per share)

### What This Means

For a delta-neutral hedge:
- **Buy YES** on venue X at price `p1_exec`
- **Buy NO** on venue Y at price `p2_exec`
- **Total cost per share**: `p1_exec + p2_exec + fees + slippage + rounding`
- **Guaranteed payout**: $1.00 per share (regardless of outcome)
- **Net edge per share**: `1.00 - total_cost`

### Example

```
Polymarket: BUY YES at $0.45 (depth-aware, after fees/slippage)
Kalshi:     BUY NO at $0.52 (depth-aware, after fees/slippage)

p1_exec  = $0.4500
p2_exec  = $0.5200
fees     = $0.0050  (0.5%)
slippage = $0.0020  (0.2%)
rounding = $0.0010  (0.1%)

edge_net = 1.00 - (0.4500 + 0.5200 + 0.0050 + 0.0020 + 0.0010)
         = 1.00 - 0.9780
         = $0.0220 per share
         = 2.2% of capital

✅ PASS: 0.01 ≤ 0.022 ≤ 0.05 (within 1-5% range)
```

---

## Filtering Criteria

### 1. Edge Range Filter

**Rule**: `0.01 ≤ edge_net ≤ 0.05`

**Rationale**:
- **Lower bound (1%)**: Filters out noise and ensures meaningful profit
- **Upper bound (5%)**: Flags suspiciously high edges that may indicate:
  - Stale data
  - Market inefficiency requiring investigation
  - Potential data quality issues

### 2. Liquidity Filter

**Rule**: `actual_size / target_size ≥ 0.8` (default: 80% fillable)

**Checks**:
- Order book has sufficient depth at both venues
- Can execute at least 80% of target position size
- Avoids paper-only opportunities with no liquidity

**Depth-Aware Pricing**:
- Walks order book level by level
- Calculates average fill price across consumed levels
- Accounts for slippage from walking the book

### 3. Market Open Filter

**Rule**: `now < market.close_time` for BOTH legs

**Checks**:
- Neither market has already closed
- Both markets are still accepting orders
- Prevents attempting trades on closed markets

### 4. Staleness Filter

**Rule**: `age(order_book) ≤ max_staleness_seconds` (default: 60s)

**Checks**:
- Order book data is recent
- Prices reflect current market state
- Prevents trading on outdated information

### 5. Time-to-Close Filter

**Rule**: `time_to_close ≥ min_time_to_close_hours` (default: 1 hour)

**Rationale**:
- Need sufficient time to execute both legs
- Avoid markets closing soon (execution risk)
- Ensure time for manual review if needed

**Uses**: Earliest close time of the two markets

---

## Hedge Direction Evaluation

### Mapping Enforces Opposite Outcomes

Each mapping entry defines ONE hedge direction with **opposite outcomes**:

```yaml
# Direction A: YES@polymarket + NO@kalshi
- event_id: "event_1_yesP_noK"
  leg_a: {venue: "polymarket", contract_id: "token_yes", outcome: "YES"}
  leg_b: {venue: "kalshi", contract_id: "TICKER", outcome: "NO"}

# Direction B: NO@polymarket + YES@kalshi  
- event_id: "event_1_noP_yesK"
  leg_a: {venue: "polymarket", contract_id: "token_no", outcome: "NO"}
  leg_b: {venue: "kalshi", contract_id: "TICKER", outcome: "YES"}
```

### Both Directions Are Evaluated

For a complete event with YES and NO markets on both venues:
- **Two mapping entries** evaluate both directions
- Each entry is scanned independently
- Best edge direction is reported

---

## Output Format

### Console Output

```
MVP Opportunity event_1_yesP_noK: YES@polymarket + NO@kalshi → edge_net=2.20% ($0.022) size=$950 closes_in=12.5h
```

### JSON Output

```json
{
  "event_id": "event_1_yesP_noK",
  "timestamp": "2024-12-15T18:00:00Z",
  "hedge": {
    "leg_1": {
      "venue": "polymarket",
      "market_id": "token_yes_123",
      "outcome": "YES",
      "price_exec": "0.4500",
      "close_time": "2024-12-16T06:00:00Z"
    },
    "leg_2": {
      "venue": "kalshi",
      "market_id": "INXD-24DEC16",
      "outcome": "NO",
      "price_exec": "0.5200",
      "close_time": "2024-12-16T06:00:00Z"
    }
  },
  "costs": {
    "fees": "0.0050",
    "slippage": "0.0020",
    "rounding": "0.0010",
    "total": "0.0080"
  },
  "edge": {
    "edge_net": "0.0220",
    "edge_net_pct": "2.20%"
  },
  "liquidity": {
    "target_size": "1000.00",
    "actual_size": "950.00",
    "is_fully_fillable": false
  },
  "timing": {
    "earliest_close": "2024-12-16T06:00:00Z",
    "time_to_close_hours": 12.0
  }
}
```

---

## Implementation Details

### File: `arbscan/engine/opportunities_mvp.py`

**Key Classes**:
- `MVPOpportunity`: Data class representing a single opportunity
- `MVPOpportunityFinder`: Scanner implementing the exact MVP spec

**Key Methods**:

```python
# Evaluate one hedge direction
def evaluate_hedge_direction(
    market_1: Market,  # e.g., YES on Polymarket
    market_2: Market,  # e.g., NO on Kalshi
    book_1: OrderBook,
    book_2: OrderBook,
) -> MVPOpportunity | None

# Scan all mapped pairs
def scan_opportunities(
    mapped_pairs: list[tuple[Market, Market]],
    order_books: dict[str, OrderBook],
) -> list[MVPOpportunity]
```

### Configuration Parameters

```python
MVPOpportunityFinder(
    cost_calculator=...,
    target_position_size=1000.0,      # USD per leg
    min_edge_pct=0.01,                # 1%
    max_edge_pct=0.05,                # 5%
    min_time_to_close_hours=1.0,      # 1 hour
    max_staleness_seconds=60.0,       # 60 seconds
    min_liquidity_ratio=0.8,          # 80% fillable
)
```

---

## Usage Example

### CLI Command

```bash
# Scan with MVP defaults (1-5% edge range)
arbscan scan --mapping mapping.real.yaml

# Custom edge range
arbscan scan --mapping mapping.real.yaml --min-edge 0.02 --max-edge 0.04

# Custom position size
arbscan scan --mapping mapping.real.yaml --size 5000
```

### Programmatic Usage

```python
from arbscan.engine.opportunities_mvp import MVPOpportunityFinder
from arbscan.engine.costs import CostCalculator
from arbscan.config import Config

# Setup
config = Config()
cost_calc = CostCalculator(config.get_fee_config())
finder = MVPOpportunityFinder(
    cost_calculator=cost_calc,
    target_position_size=1000.0,
    min_edge_pct=0.01,
    max_edge_pct=0.05,
)

# Scan
opportunities = finder.scan_opportunities(mapped_pairs, order_books)

# Filter and report
for opp in opportunities:
    if opp.passes_mvp_filters():
        print(opp)
        print(opp.to_dict())
```

---

## Testing & Validation

### Unit Tests

File: `tests/test_opportunities_mvp.py`

**Test Cases**:
1. ✅ Edge calculation matches exact formula
2. ✅ Both hedge directions evaluated
3. ✅ Edge range filter [0.01, 0.05]
4. ✅ Liquidity filter (80% fillable)
5. ✅ Market open filter
6. ✅ Staleness filter (60s)
7. ✅ Time-to-close filter (1h)
8. ✅ Opposite outcome validation

### Integration Tests

**Test Scenarios**:
1. Real Polymarket + Kalshi order books
2. Edge cases (near 1%, near 5%)
3. Insufficient liquidity handling
4. Stale data rejection
5. Closed market handling

### Validation Checklist

Before marking MVP as "working":

- [ ] Edge formula produces correct values (unit tests)
- [ ] Both hedge directions evaluated per event
- [ ] Filters work correctly (1-5% range, liquidity, time)
- [ ] Stale data rejected (>60s old)
- [ ] Closed markets rejected
- [ ] Output format matches specification
- [ ] Real cross-venue scan produces results
- [ ] Manual verification of at least one opportunity

---

## Success Criteria

### The MVP is "working" when:

1. **Functional**: Scans real Polymarket + Kalshi markets
2. **Accurate**: Edge calculations match formula exactly
3. **Complete**: Both hedge directions evaluated
4. **Filtered**: Only 1-5% edges reported
5. **Safe**: Rejects stale/closed/illiquid opportunities
6. **Observable**: Clear output showing edge breakdown

### Example Success Output

```
Scanning 10 mapped events (20 hedge directions)...

✓ Found 3 opportunities:

1. MVP Opportunity sp500_yesP_noK: YES@polymarket + NO@kalshi → edge_net=2.15% ($21.50) size=$980 closes_in=8.3h
2. MVP Opportunity sp500_noP_yesK: NO@polymarket + YES@kalshi → edge_net=1.80% ($18.00) size=$1000 closes_in=8.3h
3. MVP Opportunity nasdaq_yesP_noK: YES@polymarket + NO@kalshi → edge_net=3.45% ($34.50) size=$950 closes_in=12.1h

Filtered out:
- 12 below min edge (< 1%)
- 2 above max edge (> 5%)
- 1 insufficient liquidity
- 2 closing too soon (< 1h)
```

---

## Next Steps After MVP

Once MVP is "working":

1. **Persistence**: Save opportunities to database
2. **Alerting**: Notify when opportunities found
3. **Monitoring**: Track edge evolution over time
4. **Analytics**: Compare actual vs. estimated costs
5. **Execution**: Integrate with trading endpoints (if desired)

---

## References

- Implementation: `arbscan/engine/opportunities_mvp.py`
- Tests: `tests/test_opportunities_mvp.py`
- Mapping: `mapping.real.yaml`
- Fee models: `arbscan/engine/fees.py`
- Configuration: `arbscan/config.py`
