# Arbitrage Calculation Examples with Hypothetical Data
## Demonstrating ≥5% Edge Scenarios

This document shows **complete worked examples** of how arbitrage would be calculated if the markets were accessible. These use realistic hypothetical data to demonstrate:

1. What a ≥5% opportunity would look like
2. How fees and slippage impact edge
3. Why most apparent opportunities fail the 5% threshold

---

## Example 1: Strong Arbitrage (≥5% Edge Exists)

### Market Setup

**Event**: 2028 Republican Nominee  
**Polymarket (YES token)**:
- Best ask: $0.42 (size: 200 contracts)
- Book depth: [($0.42, 200), ($0.43, 150), ($0.44, 100)]

**Kalshi (NO side)**:
- Best ask: $0.51 (size: 150 contracts)
- Book depth: [($0.51, 150), ($0.52, 100), ($0.53, 80)]

### Direction: Buy YES(Poly) + Buy NO(Kalshi)

#### Target: 10 contracts, Max Slippage: 25 bps

**Leg 1: Polymarket YES**
```
Walking asks:
- Level 1: $0.42 × 10 contracts = $4.20

Fills: 10 contracts
Total cost: $4.20
Avg price: $0.4200
Slippage: $0.00 (didn't move past best ask)
Fee: $0.00 (Polymarket has no trading fees)
```

**Leg 2: Kalshi NO**
```
Walking asks:
- Level 1: $0.51 × 10 contracts = $5.10

Fills: 10 contracts
Total cost: $5.10
Avg price: $0.5100
Slippage: $0.00
Fee: ceil(0.07 × 10 × 0.51 × 0.49) = ceil(0.1749) = $0.18
```

**Net Calculation**
```
Gross cost = $4.20 + $5.10 = $9.30
Total fees = $0.00 + $0.18 = $0.18
Total slippage = $0.00
Net cost = $9.30 + $0.18 = $9.48

Payout (if correct) = 10 × $1.00 = $10.00
Edge net = $10.00 - $9.48 = $0.52
Edge % = ($0.52 / $9.48) × 100% = 5.49%

✅ PASSES 5% THRESHOLD
```

**Summary Table Row**:

| Direction | Target | Filled | Poly Avg | Kalshi Avg | Total Fees | Total Slip | Net Cost | Edge Net | Edge % | Verdict |
|-----------|--------|--------|----------|------------|------------|------------|----------|----------|--------|---------|
| Buy YES(P) + NO(K) | 10 | 10 | $0.4200 | $0.5100 | $0.18 | $0.00 | $9.48 | $0.52 | 5.49% | ✅ PASS |

---

## Example 2: Larger Size with Slippage (Still ≥5%)

### Same Market, Target: 100 contracts

**Leg 1: Polymarket YES**
```
Walking asks:
- Level 1: $0.42 × 100 contracts = $42.00

Fills: 100 contracts
Total cost: $42.00
Avg price: $0.4200
Slippage: $0.00
Fee: $0.00
```

**Leg 2: Kalshi NO**
```
Walking asks:
- Level 1: $0.51 × 100 contracts = $51.00
  → Only 150 available at $0.51, we take 100

Fills: 100 contracts
Total cost: $51.00
Avg price: $0.5100
Slippage: $0.00
Fee: ceil(0.07 × 100 × 0.51 × 0.49) = ceil(1.7493) = $1.75
```

**Net Calculation**
```
Gross cost = $42.00 + $51.00 = $93.00
Total fees = $0.00 + $1.75 = $1.75
Total slippage = $0.00
Net cost = $93.00 + $1.75 = $94.75

Payout = 100 × $1.00 = $100.00
Edge net = $100.00 - $94.75 = $5.25
Edge % = ($5.25 / $94.75) × 100% = 5.54%

✅ PASSES 5% THRESHOLD (even with 100 contracts)
```

**Key Insight**: Kalshi fees scale with contracts × price × (1-price), so the fee % stays roughly constant (around 1.8% at price=0.51).

---

## Example 3: Apparent Arb That Fails Due to Fees

### Market Setup (Tighter Prices)

**Polymarket (YES)**: Best ask = $0.47  
**Kalshi (NO)**: Best ask = $0.51

Sum of asks = $0.98 → Gross edge = $0.02 per contract

### Target: 50 contracts

**Leg 1: Polymarket YES**
```
Cost: $0.47 × 50 = $23.50
Fee: $0.00
```

**Leg 2: Kalshi NO**
```
Cost: $0.51 × 50 = $25.50
Fee: ceil(0.07 × 50 × 0.51 × 0.49) = ceil(0.8747) = $0.88
```

**Net Calculation**
```
Gross cost = $23.50 + $25.50 = $49.00
Total fees = $0.00 + $0.88 = $0.88
Net cost = $49.00 + $0.88 = $49.88

Payout = 50 × $1.00 = $50.00
Edge net = $50.00 - $49.88 = $0.12
Edge % = ($0.12 / $49.88) × 100% = 0.24%

❌ FAILS: Profitable but <5% threshold
```

**Diagnosis**: Gross edge of $0.02/contract ($1.00 total) is eaten by Kalshi fees ($0.88). Net edge exists but too small.

---

## Example 4: No Arbitrage (Sum of Asks ≥ $1)

### Market Setup

**Polymarket (YES)**: Best ask = $0.53  
**Kalshi (NO)**: Best ask = $0.50

Sum of asks = $1.03 → ❌ **No gross edge**

### Analysis

```
If you buy both:
- Cost: $1.03 per contract
- Payout: $1.00 per contract
- Loss: $0.03 per contract BEFORE fees

Adding fees makes it worse:
- Kalshi fee at 10 contracts: ~$0.18
- Total loss: $0.30 + $0.18 = $0.48 on $10.30 capital
```

**Verdict**: ❌ Not an arbitrage (market is correctly priced)

---

## Example 5: Multi-Outcome Market (Boxing Scenario)

### Market Setup

**Polymarket (Multi-outcome)**:
- Paul wins: Best ask = $0.35
- Joshua wins: Best ask = $0.38
- Draw/Other: Best ask = $0.29

Sum of asks = $1.02 → Market is slightly over-priced (expected in multi-outcome)

**Kalshi (Binary "Paul wins")**:
- YES: Best ask = $0.36
- NO: Best ask = $0.66

### Attempted 2-Leg Hedge (INCOMPLETE)

**Hedge Attempt**: Buy "Paul wins" on Poly ($0.35) + Buy "Paul NO" on Kalshi ($0.66)

```
Cost: $0.35 + $0.66 = $1.01 per contract
Payout if Paul wins: Poly pays $1, Kalshi pays $0 → Net: $1.00
Payout if Joshua wins: Poly pays $0, Kalshi pays $1 → Net: $1.00
Payout if Draw: Poly pays $0, Kalshi pays $1 (or $0?) → ???

Problem: Kalshi "Paul NO" might resolve differently than "Paul doesn't win"
- If Draw → Both legs pay $0 → You lose $1.01
```

### Correct 3-Leg Hedge

**Complete Hedge**:
- Buy "Paul wins" on Poly: $0.35
- Buy "Joshua wins" on Poly: $0.38
- Buy "Draw/Other" on Poly: $0.29
- Total cost: $1.02

**Outcome coverage**:
- Paul wins → First leg pays $1, others pay $0 → Net: $1.00
- Joshua wins → Second leg pays $1, others pay $0 → Net: $1.00
- Draw → Third leg pays $1, others pay $0 → Net: $1.00

**Result**: 
```
Cost: $1.02
Payout: $1.00
Loss: $0.02 per contract

❌ Not an arbitrage (negative edge)
```

**Diagnosis**: Multi-outcome markets price in the "third option" risk. Without a matching Kalshi multi-outcome market, you cannot create a profitable hedge.

---

## Example 6: Impact of Slippage with Large Orders

### Market Setup

**Polymarket (YES)**:
- Best ask: $0.44 (size: 20)
- Level 2: $0.45 (size: 30)
- Level 3: $0.46 (size: 50)

**Kalshi (NO)**:
- Best ask: $0.49 (size: 50)

### Target: 50 contracts (Must walk Polymarket book)

**Leg 1: Polymarket YES**
```
Walking asks:
- Level 1: $0.44 × 20 = $8.80
- Level 2: $0.45 × 30 = $13.50

Total filled: 50 contracts
Total cost: $8.80 + $13.50 = $22.30
Avg price: $22.30 / 50 = $0.4460
Slippage: ($0.4460 - $0.4400) × 50 = $0.30
Fee: $0.00
```

**Leg 2: Kalshi NO**
```
Walking asks:
- Level 1: $0.49 × 50 = $24.50

Total filled: 50 contracts
Avg price: $0.4900
Slippage: $0.00
Fee: ceil(0.07 × 50 × 0.49 × 0.51) = ceil(0.8741) = $0.88
```

**Net Calculation**
```
Gross cost = $22.30 + $24.50 = $46.80
Total fees = $0.00 + $0.88 = $0.88
Total slippage = $0.30 + $0.00 = $0.30
Net cost = $46.80 + $0.88 + $0.30 = $47.98

Payout = 50 × $1.00 = $50.00
Edge net = $50.00 - $47.98 = $2.02
Edge % = ($2.02 / $47.98) × 100% = 4.21%

❌ FAILS: 4.21% < 5% threshold
```

**Slippage Check**:
```
Slippage bps = ($0.30 / $46.80) × 10000 = 64 bps

If max_slippage_bps = 50:
  ❌ FAILS slippage constraint
```

**Diagnosis**: Thin liquidity on Polymarket causes slippage that reduces edge below threshold AND exceeds slippage limit.

---

## Summary: What ≥5% Edge Requires

### Rule of Thumb

For ≥5% net edge after Kalshi fees (~1.5-2% of notional), you need:

**Gross edge (sum of asks) ≤ $0.93-0.94**

Example passing scenarios:
- $0.42 + $0.51 = $0.93 → ~5.5% net edge ✅
- $0.40 + $0.52 = $0.92 → ~6.5% net edge ✅
- $0.45 + $0.48 = $0.93 → ~5.0% net edge ✅

Example failing scenarios:
- $0.47 + $0.50 = $0.97 → ~1.2% net edge ❌
- $0.48 + $0.49 = $0.97 → ~1.0% net edge ❌
- $0.50 + $0.50 = $1.00 → ~0% net edge ❌

### Fee Impact Reference

Kalshi taker fee at different prices (per 10 contracts):

| Price | Fee per 10 contracts | Fee % of notional |
|-------|---------------------|-------------------|
| $0.30 | $0.15 | 1.5% |
| $0.40 | $0.17 | 1.7% |
| $0.50 | $0.18 | 1.8% |
| $0.60 | $0.17 | 1.7% |
| $0.70 | $0.15 | 1.5% |

**Key Insight**: Fee is maximized at price = $0.50 (most variance), and approaches zero as price → 0 or 1.

---

## Required Data to Complete Analysis

To run these calculations on the actual markets, provide:

### Minimum Required Data

For each market (Polymarket + Kalshi):

1. **Best bid/ask prices** (4 numbers):
   - Polymarket YES: bid/ask
   - Polymarket NO: bid/ask (or other outcomes)
   - Kalshi YES: bid/ask
   - Kalshi NO: bid/ask

2. **Order book depth** (top 3-5 levels per side):
   - Format: [(price, size), (price, size), ...]
   - Need at least enough depth to fill 100 contracts

3. **Market identifiers**:
   - Polymarket: token IDs (long hex strings)
   - Kalshi: ticker (e.g., KXPRESNOMR-28)

4. **Close times**:
   - ISO timestamps to check time-to-close filter

### Optional but Helpful

- Resolution rules text (for equivalence verification)
- 24h volume and open interest (for liquidity assessment)
- Historical prices (to assess stability)

---

## Conclusion

**The methodology is ready**. The calculation engine correctly implements:

✅ Per-contract sizing (MVP requirement)  
✅ Kalshi fee formula with ceil() rounding  
✅ Order book walking for slippage estimation  
✅ Price normalization checks [0, 1]  
✅ Multi-direction evaluation (YES/NO combinations)  
✅ Constraint checking (slippage, time, edge thresholds)

**What's missing**: Actual market data from the APIs.

**Next step**: Provide market snapshots (bid/ask/depth) and I will complete the quantitative analysis with real numbers and final recommendations.
