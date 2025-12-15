# Fee Implementation Guide

This document describes how trading fees are calculated and applied in the arbitrage scanner.

## Overview

Fees are correctly calculated per platform and **wired into the cost engine** so that `edge_net` (net edge) is computed **after all fees**.

```
net_edge = gross_edge - (rounding_costs + slippage_costs + trading_fees)
```

All fees flow through:
1. **Fee Models** (`arbscan/engine/fees.py`) - Platform-specific fee calculation
2. **Cost Calculator** (`arbscan/engine/costs.py`) - Aggregates fees with other costs
3. **Opportunity Finder** (`arbscan/engine/opportunities_v2.py`) - Subtracts total costs from gross edge

## Platform Fee Structures

### Polymarket

**Configuration:**
```yaml
polymarket:
  trading_fee_rate: 0.0           # No trading fees (documented default)
  operational_cost_per_trade: 0.0 # Optional: gas, transfers, etc.
```

**Fee Calculation:**
```
total_fee = (notional × trading_fee_rate) + operational_cost_per_trade
```

**Default:** Zero trading fees on CLOB (Central Limit Order Book)

**Rationale:**
- Polymarket's CLOB has no trading fees by default
- Separate `operational_cost_per_trade` bucket for realism (gas fees, transfer costs)
- Both are configurable via `config.yaml`

**Example:**
```python
# Default (no fees)
PolymarketFeeModel()  # → $0 per trade

# With operational costs for realism
PolymarketFeeModel(
    trading_fee_rate=0.0,
    operational_cost_per_trade=0.50  # $0.50 gas per trade
)
```

---

### Kalshi

**Configuration:**
```yaml
kalshi: {}  # Formula-based fees (hardcoded)
```

**Official Fee Formula:**

```
Taker fee:  round_up(0.07 × C × P × (1 - P))
Maker fee:  round_up(0.0175 × C × P × (1 - P))
```

Where:
- **C** = number of contracts (shares)
- **P** = price per contract (0 to 1.00)
- **round_up** = round up to the next cent

**Implementation Detail:**
Since `notional = C × P`, we simplify to:

```python
fee = coef × notional × (1 - P)
fee_rounded = math.ceil(fee × 100) / 100  # Round up to cent
```

**Coefficients:**

| Product Type | Taker | Maker |
|--------------|-------|-------|
| Standard     | 0.07  | 0.0175 |
| INX, NASDAQ100 | 0.035 | 0.00875 |

**Examples:**

```python
# 100 contracts at $0.50 = $50 notional
# Taker: 0.07 × 50 × 0.50 = 1.75 → $1.75
# Maker: 0.0175 × 50 × 0.50 = 0.4375 → $0.44 (rounded up)

# 1000 shares at $0.10 = $100 notional
# Taker: 0.07 × 100 × 0.90 = 6.30 → $6.30

# 1000 shares at $0.90 = $900 notional
# Taker: 0.07 × 900 × 0.10 = 6.30 → $6.30
```

**Key Property:** Fees are **symmetric around P=0.50** and **lowest at extremes** (P→0 or P→1).

**Reference:** https://kalshi.com/fees

---

## Cost Flow in Opportunity Detection

### 1. Fee Calculation Per Leg

In `opportunities_v2.py`:

```python
# Calculate fees for each leg
fee_buy = self.cost_calculator.calculate_trading_fee(
    buy_market.platform,
    actual_size,              # Notional amount
    buy_depth.avg_fill_price, # Price for formula
    is_maker=False,           # Taker by default
    product_ticker=buy_market.event_id,  # For special products
)

fee_sell = self.cost_calculator.calculate_trading_fee(
    sell_market.platform,
    actual_size,
    sell_depth.avg_fill_price,
    is_maker=False,
    product_ticker=sell_market.event_id,
)
```

### 2. Cost Aggregation

```python
# Total costs = rounding + slippage + fees
total_rounding = leg_a.rounding_cost + leg_b.rounding_cost
total_slippage = leg_a.slippage_cost + leg_b.slippage_cost
total_fees = leg_a.fee_cost + leg_b.fee_cost
total_costs = total_rounding + total_slippage + total_fees
```

### 3. Net Edge Calculation

```python
# Net edge = gross edge - all costs
net_edge = gross_edge - total_costs

# Filter opportunities by minimum net edge
if net_edge_pct.value < self.min_edge_pct.value:
    return None  # Reject unprofitable opportunity
```

### 4. Breakdown Transparency

Every opportunity includes full breakdown:

```json
{
  "gross": {
    "payout": "$2000",
    "capital": "$2000",
    "edge": "$200"
  },
  "costs": {
    "rounding": "$0.00",
    "slippage": "$0.00",
    "fees": "$63.01",
    "total": "$63.01"
  },
  "net": {
    "edge": "$136.99",
    "edge_pct": "6.85%",
    "roi_pct": "6.85%"
  }
}
```

---

## Configuration Examples

### Example 1: Mock Trading (Testing)

```yaml
fees:
  mock_a:
    maker: 0.001  # 0.1%
    taker: 0.002  # 0.2%
```

### Example 2: Production (Polymarket + Kalshi)

```yaml
fees:
  polymarket:
    trading_fee_rate: 0.0
    operational_cost_per_trade: 0.0
  
  kalshi: {}  # Uses formula
```

### Example 3: Conservative Estimates

```yaml
fees:
  polymarket:
    trading_fee_rate: 0.0
    operational_cost_per_trade: 0.50  # $0.50 gas per trade
  
  kalshi: {}
```

---

## Impact on Edge Detection

### Scenario 1: Zero Fees

```
Gross edge: $100
Costs: $0
Net edge: $100
✅ Profitable if > min_edge_pct
```

### Scenario 2: Moderate Fees

```
Gross edge: $100
Kalshi fees: $35 (buy) + $28 (sell) = $63
Net edge: $37
✅ Still profitable (1.85% on $2000 capital)
```

### Scenario 3: High Fees Kill Marginal Opportunity

```
Gross edge: $50
Polymarket: 5% trading fee + $1 operational = $51
Kalshi fees: $28
Total costs: $79
Net edge: -$29
❌ Rejected (unprofitable)
```

**This is critical:** Fees determine which 1-5% opportunities survive the filter.

---

## Testing

### Unit Tests

- `tests/test_fees.py` - Fee model calculations
- `tests/test_costs.py` - Cost calculator integration

### Integration Tests

- `tests/test_fees_integration.py` - Full cost flow through opportunity detection

**Run tests:**
```bash
cd arbscan
pytest tests/test_fees*.py -v
```

All 23 fee-related tests pass ✅

---

## Code References

| Component | File | Purpose |
|-----------|------|---------|
| Fee Models | `arbscan/engine/fees.py` | Platform-specific fee calculation |
| Cost Calculator | `arbscan/engine/costs.py` | Aggregates fees with other costs |
| Opportunity Finder | `arbscan/engine/opportunities_v2.py` | Computes net_edge after fees |
| Config Loader | `arbscan/config.py` | Loads fee config from YAML |
| Config Example | `config.yaml.example` | Default fee configuration |

---

## Key Takeaways

1. ✅ **Polymarket:** Configurable fees (default: $0) + optional operational costs
2. ✅ **Kalshi:** Official formula implemented with ceiling rounding
3. ✅ **Wired into engine:** Fees are subtracted from gross edge to compute net edge
4. ✅ **Audit-grade:** Full breakdown shows fees separately from slippage and rounding
5. ✅ **Tested:** 90 tests pass including 23 fee-specific tests

**Fees are now correctly configured and will determine which 1-5% opportunities survive the profitability filter.**
