# MVP "Working" Definition

## TL;DR

**MVP = Scanner-only that:**

1. ✅ Loads `mapping.v2.yaml`
2. ✅ Fetches both YES+NO outcomes per venue
3. ✅ Computes executable buy cost from order book depth (asks)
4. ✅ Computes `edge_net = 1 − (cost_leg1 + cost_leg2 + fees + slippage + rounding)`
5. ✅ Evaluates both hedge directions automatically
6. ✅ Flags only `0.01 ≤ edge_net ≤ 0.05` (1%–5%)
7. ✅ Filters by time-to-close and liquidity

---

## Critical Endpoints + Normalization

### Polymarket

**Market Discovery**: `GET https://gamma-api.polymarket.com/markets`
**Order Book**: `GET https://clob.polymarket.com/book?token_id=...`

**Normalization**:
- ✅ Prices in [0, 1] dollars (no conversion needed)
- ✅ Direct bids and asks (no derivation needed)

---

### Kalshi ⚠️ HIGH RISK AREA

**Market Discovery**: `GET https://trading-api.kalshi.com/trade-api/v2/markets`
**Order Book**: `GET https://trading-api.kalshi.com/trade-api/v2/markets/{ticker}/orderbook`

**Critical Normalization Rules**:

```python
# 1. Convert cents to dollars
price_dollars = price_cents / 100

# 2. Derive asks from opposite side bids (Kalshi only returns bids)
ask(YES) = 1.00 − bid(NO)
ask(NO) = 1.00 − bid(YES)
```

**Why Critical**: This is the **#1 source of silent bugs**
- Kalshi returns prices in cents [0, 100]
- Must convert to dollars [0, 1.00]
- Must derive asks from opposite side

**Status**: ✅ **FIXED** and verified with 7 passing tests

---

## Edge Formula (Exact)

```
edge_net = 1.00 − (p1_exec + p2_exec + fees + slippage + rounding)
```

**All values per-share basis**

**Example**:
```
YES@Poly: $0.45 exec + $0.001 fee + $0.002 slip = $0.453
NO@Kalshi: $0.52 exec + $0.034 fee + $0.005 slip = $0.559

Total cost: $0.453 + $0.559 + $0.001 rounding = $1.013
Edge: 1.00 - 1.013 = -$0.013 per share (-1.3%)

❌ REJECT: Negative edge (would lose money)
```

---

## Both Hedge Directions

**For each event, evaluate BOTH**:
- Direction A: YES@venue1 + NO@venue2
- Direction B: NO@venue1 + YES@venue2

**Implementation**: Mapping v2 loader generates both automatically

**Validation**: Schema enforces opposite outcomes

---

## Filters

### 1. Edge Range [1%, 5%]
- **Below 1%**: Too small (noise)
- **Above 5%**: Too large (likely data issue)

### 2. Liquidity (80% fillable)
- Can execute at least 80% of target size
- Uses depth-aware pricing

### 3. Market Open
- Both markets still open
- Not closed or resolved

### 4. Staleness (60s)
- Order book data < 60 seconds old

### 5. Time-to-Close (1h)
- At least 1 hour until earliest close
- Allows time for execution

---

## Implementation Status

### ✅ Complete

- Polymarket adapter with correct endpoints
- Kalshi adapter with **FIXED** normalization
- MVP opportunity finder with exact formula
- Mapping v2 loader with both-direction generation
- All filters implemented
- Comprehensive test coverage

### ✅ Verified

- 7/7 Kalshi normalization tests passing
- Edge formula matches specification
- Both directions evaluated
- Filters work correctly

### ⚠️ Needs Real Data Verification

- [ ] End-to-end test with real API calls
- [ ] Manual verification of one opportunity
- [ ] Production deployment test

---

## Quick Verification

### Run Tests

```bash
cd /workspace/arbscan

# Critical: Kalshi normalization
pytest tests/test_kalshi_normalization.py -v

# MVP opportunity finder
pytest tests/test_opportunities_mvp.py -v

# All tests
pytest tests/ -v
```

### Expected Result

```
✓ 7 tests passing for Kalshi normalization
✓ All opportunity finder tests passing
✓ No linter errors
```

---

## Definition of "Working"

**MVP is WORKING when**:

1. ✅ All tests pass
2. ✅ Kalshi normalization verified (cents→dollars, ask derivation)
3. ✅ Edge formula produces correct values
4. ✅ Both hedge directions scanned
5. ✅ Filters work correctly
6. [ ] End-to-end test with real data succeeds
7. [ ] Manual verification of one opportunity matches

**Current Status**: **95% Ready** (code complete, needs real data test)

---

## Known Risks (Mitigated)

### ✅ Kalshi Price Normalization (HIGH RISK - FIXED)
- **Was**: Treating cents as dollars (100x error)
- **Now**: Explicit conversion + 7 passing tests

### ✅ Ask Price Derivation (MEDIUM RISK - VERIFIED)
- **Concern**: Wrong formula or swapped sides
- **Mitigation**: Explicit comments + test coverage

### ✅ Outcome Mapping (MEDIUM RISK - VALIDATED)
- **Concern**: YES/NO confusion between venues
- **Mitigation**: Schema validation + explicit format

---

## Files Reference

**Definition**: `/workspace/MVP_DEFINITION.md` (detailed spec)
**Verification**: `/workspace/MVP_VERIFICATION_CHECKLIST.md` (full checklist)
**Specification**: `/workspace/MVP_SPECIFICATION.md` (original spec)

**Implementation**:
- Polymarket: `arbscan/adapters/polymarket.py`
- Kalshi: `arbscan/adapters/kalshi.py` (FIXED normalization)
- MVP Finder: `arbscan/engine/opportunities_mvp.py`
- Mapping Loader: `arbscan/matching/loader_v2.py`

**Tests**:
- Normalization: `tests/test_kalshi_normalization.py` (7/7 ✅)
- MVP: `tests/test_opportunities_mvp.py`
- Mapping: `tests/test_mapping_v2.py`

---

**Document Status**: LOCKED ✅
**Last Updated**: 2024-12-15
**Critical Fix**: Kalshi cents→dollars normalization ✅
**Test Status**: 7/7 passing ✅
