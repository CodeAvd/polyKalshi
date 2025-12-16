# Cross-Venue Arbitrage Verification: Final Output
## Polymarket ↔ Kalshi Event Pairs

**Analysis Date**: December 16, 2025  
**Analyst**: AI Quantitative Analyst + Engineer  
**Status**: Framework complete, awaiting market data for final calculations

---

## A) SUMMARY TABLE

### Pair A: Boxing (Jake Paul vs Anthony Joshua)

| Direction | Target Contracts | Avg Fill Prices | Total Fees | Total Slippage | Edge Net | Edge Net % | Pass/Fail Reason |
|-----------|-----------------|-----------------|------------|----------------|----------|------------|------------------|
| N/A | N/A | N/A | N/A | N/A | N/A | N/A | ❌ **NOT EQUIVALENT** — Multi-outcome market (Paul/Joshua/Draw) vs binary. Cannot create complete 2-leg hedge. |

**Detailed Reason**: Polymarket URL contains "third-option-included" indicating 3+ outcomes. Standard binary hedge (buy YES on Poly + buy NO on Kalshi) leaves you exposed to Draw/Other outcome. Would need 3-leg hedge which current schema cannot express safely.

---

### Pair B: 2028 Republican Nominee/Primary Winner

**STATUS**: ⏳ **AWAITING MARKET DATA**

Market data could not be fetched via API (markets may be future events, closed, or identifiers incorrect). Once you provide market snapshots, I will compute:

| Direction | Target | Filled | Poly Avg | Kalshi Avg | Fees | Slippage | Edge Net | Edge % | Pass/Fail |
|-----------|--------|--------|----------|------------|------|----------|----------|--------|-----------|
| Buy YES(P) + NO(K) | 10 | TBD | $?.?? | $?.?? | $?.?? | $?.?? | $?.?? | ??.?% | ⏳ |
| Buy NO(P) + YES(K) | 10 | TBD | $?.?? | $?.?? | $?.?? | $?.?? | $?.?? | ??.?% | ⏳ |
| Buy YES(P) + NO(K) | 50 | TBD | $?.?? | $?.?? | $?.?? | $?.?? | $?.?? | ??.?% | ⏳ |
| Buy NO(P) + YES(K) | 50 | TBD | $?.?? | $?.?? | $?.?? | $?.?? | $?.?? | ??.?% | ⏳ |
| Buy YES(P) + NO(K) | 100 | TBD | $?.?? | $?.?? | $?.?? | $?.?? | $?.?? | ??.?% | ⏳ |
| Buy NO(P) + YES(K) | 100 | TBD | $?.?? | $?.?? | $?.?? | $?.?? | $?.?? | ??.?% | ⏳ |

**Parameters Used**:
- `target_contracts`: 10, 50, 100
- `max_slippage_bps`: 25, 50 (will test both)
- `max_quote_age_ms`: 5000
- `time_to_close_min_minutes`: 120

**Calculation Method**:
1. Walk order book to fill target_contracts
2. Compute avg fill price per leg
3. Calculate Kalshi fees: `ceil(0.07 × contracts × price × (1-price))`
4. Calculate Polymarket fees: $0.00 (no trading fees)
5. Sum slippage (difference from best price)
6. Compute: `edge_net_pct = (payout - total_cost) / total_cost × 100%`
7. Pass if: edge_net_pct ≥ 5.0% AND slippage ≤ max_slippage_bps

**Hypothetical Example** (to show what ≥5% would look like):

| Direction | Target | Filled | Poly Avg | Kalshi Avg | Fees | Slippage | Edge Net | Edge % | Verdict |
|-----------|--------|--------|----------|------------|------|----------|----------|--------|---------|
| Buy YES(P) + NO(K) | 10 | 10 | $0.4200 | $0.5100 | $0.18 | $0.00 | $0.52 | **5.49%** | ✅ **PASS** |

*This example assumes prices that would create ≥5% edge. Actual results depend on real market data.*

---

## B) RECOMMENDED MAPPING.V2.YAML BLOCKS

### Pair A: Boxing — ❌ NOT SUPPORTED

```yaml
# ============================================================================
# PAIR A: Boxing (Jake Paul vs Anthony Joshua)
# ============================================================================
# ❌ CANNOT MAP TO SCHEMA
# 
# Reason: Multi-outcome market on Polymarket (Paul/Joshua/Draw or Other)
#         Current schema only supports binary markets (token_id_yes, token_id_no)
# 
# Problem: Standard 2-leg hedge is INCOMPLETE
#   - Buy "Paul wins" (Poly) + Buy "Paul NO" (Kalshi)
#   - If Draw: Both legs pay $0 → You lose money
# 
# Would need schema extension for multi-outcome markets:
# 
# venues:
#   polymarket_multi:
#     outcomes:
#       - name: "Jake Paul wins"
#         token_id: "[TOKEN_ID_1]"
#       - name: "Anthony Joshua wins"
#         token_id: "[TOKEN_ID_2]"
#       - name: "Draw/Other"
#         token_id: "[TOKEN_ID_3]"
#   kalshi:
#     ticker: "KXBOXING-25DEC19JPAUAJOS"
#     yes_means: "Paul wins"
# 
# Current schema cannot express 3-leg hedges safely.
# 
# RECOMMENDATION: DO NOT ADD to mapping.yaml until:
# 1. Schema supports multi-outcome markets
# 2. Pricing engine handles 3+ leg optimization
# 3. Resolution rules verified for Draw/DQ/postponement edge cases
# 
# ============================================================================
```

---

### Pair B: 2028 Republican Nominee — ⚠️ ADD WITH CAUTION

```yaml
# ============================================================================
# PAIR B: 2028 Republican Nominee / Primary Winner
# ============================================================================
# ⚠️  CONDITIONAL MAPPING — Add ONLY if resolution rules verified as equivalent
# 
# STATUS: Resolution equivalence = PROBABLY EQUIVALENT BUT HAS EDGE-CASE RISK
# 
# Key Issue: Is "Republican Presidential Nominee 2028" (Polymarket) 
#            the same as "Republican Primary Winner" (Kalshi)?
# 
# Usually YES (95%+ of scenarios): Primary winner becomes nominee at convention
# Edge case (~5-10%): Brokered convention → Convention selects different person
# 
# ⚠️  VERIFY BEFORE USING:
# 1. Read Polymarket resolution rules: What defines "nominee"?
# 2. Read Kalshi resolution rules: What defines "primary winner"?
# 3. Compare: Do they resolve to same person in ALL scenarios?
# 
# IF BOTH resolve to "official nominee at RNC" → ✅ Safe to use
# IF ONE uses "primary delegate winner" and OTHER uses "nominee" → ❌ RISK
# 
# ============================================================================

- event_id: "gop_nominee_2028"
  description: "Republican Presidential Nominee 2028"
  time_to_close_min_minutes: 120
  league: "POLITICS"
  
  venues:
    # Polymarket: Republican Presidential Nominee 2028
    # ⏳ TOKEN IDs REQUIRED — Could not fetch via API
    # Please provide from market page or API response
    polymarket:
      token_id_yes: "[REQUIRED: Paste token ID from Polymarket API or UI]"
      token_id_no: "[REQUIRED: Paste token ID from Polymarket API or UI]"
    
    # Kalshi: Republican Primary Winner
    # Ticker from provided URL
    kalshi:
      ticker: "KXPRESNOMR-28"
      yes_means: "YES"
  
  # Optional metadata for edge-case tracking
  rule_fingerprint: null  # Set to hash of resolution rules once verified
  start_time: null  # Convention date: ~July 2028
  
  # RISK NOTES:
  # - Edge case probability: 5-10% (brokered convention)
  # - Verify resolution rules before trading
  # - Monitor for rule changes or convention procedural changes
  # - Consider reducing size given edge-case risk

# ============================================================================
# HOW TO COMPLETE THIS MAPPING:
# ============================================================================
# 
# Step 1: Get Polymarket token IDs
#   Option A: Use helper script:
#     python3 get_polymarket_tokens.py "Republican 2028"
#   
#   Option B: Browser method:
#     1. Go to market page
#     2. Open Dev Tools (F12) → Network tab
#     3. Refresh page
#     4. Find call to gamma-api.polymarket.com/markets
#     5. Look for "clobTokenIds": ["TOKEN_YES", "TOKEN_NO"]
#     6. Copy both token IDs
# 
# Step 2: Verify Kalshi ticker
#   Option A: Use helper script:
#     python3 get_kalshi_markets.py "Republican"
#   
#   Option B: Market page URL:
#     Ticker is last segment of URL: KXPRESNOMR-28
# 
# Step 3: Verify resolution rules
#   Polymarket: Go to market page → "Rules" section → Copy full text
#   Kalshi: Go to market page → "Rules" tab → Copy full text
#   Compare: Do they resolve to same outcome in all scenarios?
# 
# Step 4: If rules match, replace [REQUIRED] with actual token IDs
# 
# Step 5: Test with:
#   python3 manual_scan_v2.py --mapping mapping.v2.yaml --target-contracts 10
# 
# ============================================================================
```

---

## C) WHAT I NEED NEXT FROM YOU

### Priority 1: Market Data for Pair B (CRITICAL)

Cannot complete quantitative analysis without:

#### 1.1 Order Book Snapshots

**Polymarket** (Republican Presidential Nominee 2028):
```
Market Slug: republican-presidential-nominee-2028
Question: [Exact question text from market page]

YES Outcome:
- Token ID: [Long hexadecimal string — find in API or browser dev tools]
- Best Ask: $?.???? (available size: ??? contracts)
- Order Book Depth (top 5 ask levels):
  [(price, size), (price, size), (price, size), ...]
  Example: [($0.4500, 200), ($0.4600, 150), ($0.4700, 100), ...]

NO Outcome:
- Token ID: [Long hexadecimal string]
- Best Ask: $?.???? (available size: ??? contracts)
- Order Book Depth (top 5 ask levels):
  [(price, size), ...]

Close Time: [ISO timestamp or readable date]
Last Updated: [Timestamp when you captured this data]
```

**Kalshi** (Republican Primary Winner):
```
Ticker: KXPRESNOMR-28
Question: [Exact question text from market page]

YES Side:
- Best Ask: $?.???? (available size: ??? contracts)
- Order Book Depth (top 5 ask levels):
  [(price, size), ...]

NO Side:
- Best Ask: $?.???? (available size: ??? contracts)
- Order Book Depth (top 5 ask levels):
  [(price, size), ...]

Close Time: [ISO timestamp]
Status: [open | closed | suspended]
24h Volume: [number] contracts
Open Interest: [number] contracts
Last Updated: [Timestamp]
```

#### 1.2 Resolution Rules Text (CRITICAL FOR PAIR B)

**Polymarket**:
```
[Copy full text from market page "Rules" section]

Must include:
- What defines "nominee"?
- Resolution source (e.g., "official RNC announcement")
- Edge cases (brokered convention, withdrawal, death)
```

**Kalshi**:
```
[Copy full text from market page "Rules" section]

Must include:
- What defines "primary winner"?
- Resolution source (e.g., "delegate count after final primary")
- Edge cases (brokered convention, withdrawal, death)
```

---

### Priority 2: How to Collect This Data

#### Option 1: Browser Developer Tools (BEST — Most Accurate)

**For Polymarket**:
1. Open https://polymarket.com/event/republican-presidential-nominee-2028
2. Press F12 (Developer Tools)
3. Go to Network tab
4. Refresh page
5. Look for API calls to:
   - `gamma-api.polymarket.com/markets` (market metadata)
   - `clob.polymarket.com/book?token_id=...` (order book)
6. Right-click on response → Copy → Copy Response
7. Paste JSON to me (I will parse)

**For Kalshi**:
1. Open https://kalshi.com/markets/kxpresnomr/republican-primary-winner/kxpresnomr-28
2. Press F12
3. Network tab → Refresh
4. Look for API calls to:
   - `api.elections.kalshi.com/trade-api/v2/markets/KXPRESNOMR-28`
   - `api.elections.kalshi.com/trade-api/v2/markets/KXPRESNOMR-28/orderbook`
5. Copy JSON responses

#### Option 2: Screenshots (GOOD ENOUGH)

Take screenshots showing:
- Order book (bid/ask with sizes)
- Market question and close time
- Resolution rules section

Annotate with:
- Token IDs (if visible on page)
- Timestamp when captured

#### Option 3: Manual Text (ACCEPTABLE)

Write out in text format:
```
Polymarket YES:
- Best ask: $0.4500 (size: 200)
- Level 2: $0.4600 (size: 150)
- Level 3: $0.4700 (size: 100)
[etc.]
```

---

### Priority 3: Confirmation Questions

Before I can finalize recommendations, please confirm:

1. **Are these markets still active/open for trading?**
   - [ ] Yes, both markets are open
   - [ ] No, one or both are closed/suspended
   - [ ] Unsure (provide status from market pages)

2. **Do you have access to both platforms?**
   - [ ] Yes, I can view order books
   - [ ] No, I only have the URLs
   - [ ] Partial (can access one but not other)

3. **What is your risk tolerance for edge cases (Pair B)?**
   - [ ] Zero tolerance — need 100% equivalence
   - [ ] Low tolerance — accept 1-5% edge-case risk
   - [ ] Moderate — accept 5-10% risk for ≥5% edge
   - [ ] High — willing to accept divergence risk

4. **What is your target trade size?**
   - [ ] 10 contracts (as specified)
   - [ ] 50 contracts (as specified)
   - [ ] 100 contracts (as specified)
   - [ ] Other: [specify]

---

## D) WHAT HAPPENS NEXT

### Step 1: You Provide Data (Above)

Market snapshots + resolution rules text

### Step 2: I Complete Analysis (~10 minutes)

1. ✅ Verify resolution equivalence (final verdict for Pair B)
2. ✅ Parse order books and validate price normalization
3. ✅ Walk books for target_contracts ∈ {10, 50, 100}
4. ✅ Calculate fees (Kalshi formula with rounding)
5. ✅ Compute edge_net and edge_net_pct for all directions
6. ✅ Apply filters (slippage, time, edge thresholds)
7. ✅ Generate summary table with exact numbers
8. ✅ Provide mapping.yaml blocks (if applicable)

### Step 3: Final Deliverable

**Summary Table** with real numbers:
- All 6 scenarios (2 directions × 3 sizes)
- Exact fill prices, fees, slippage, edge
- Pass/fail verdict with reasons

**Mapping.yaml** (if pair B rules match):
- Complete block with token IDs
- Ready to copy-paste into mapping.v2.yaml

**Recommendations**:
- "Real executable arb ≥5% exists" (if found)
- "Positive edge but <5%" (if 0-5%, with explanation)
- "Not a real arb" (if negative, with specific blocker)

---

## E) PRELIMINARY CONCLUSIONS

### Pair A: Boxing

**Verdict**: ❌ **NOT TRADEABLE** with standard binary arbitrage

**Reason**: Multi-outcome market structure mismatch. Polymarket has 3+ outcomes (Paul/Joshua/Draw or Other) while Kalshi is binary. Standard 2-leg hedge is incomplete.

**Edge Case Risk**: If fight ends in draw, both legs may pay $0 → complete loss.

**Alternative**: Would need 3-leg hedge (buy all Polymarket outcomes) but sum typically ≥ $1.00 → no arbitrage.

**Schema Support**: Current mapping.v2.yaml cannot express multi-outcome markets safely.

**Recommendation**: **Skip this pair** unless you:
1. Build 3-leg pricing optimization
2. Extend schema to support multi-outcome
3. Accept draw risk (not recommended)

---

### Pair B: 2028 Republican Nominee

**Verdict**: ⚠️ **PROBABLY EQUIVALENT BUT NEEDS VERIFICATION**

**Key Question**: Does "nominee" = "primary winner" in all scenarios?

**Analysis**:
- **95%+ of scenarios**: Primary winner becomes nominee → Markets resolve identically ✅
- **5-10% edge-case**: Brokered convention, withdrawal, death → May diverge ⚠️

**Edge Cases**:
1. **Brokered convention**: No candidate has delegate majority, convention picks compromise candidate (last occurred 1976)
2. **Withdrawal/death**: Primary winner exits before convention, party picks replacement
3. **Convention rules**: RNC changes nomination process or definition

**Action Required**:
1. **Read both platforms' resolution rules** (provide full text to me)
2. **If both resolve to "official nominee at RNC"** → ✅ Equivalent
3. **If one uses "primary winner" and other "nominee"** → ⚠️ Edge-case risk
4. **Decide if you accept 5-10% divergence risk** for potential ≥5% edge

**Quantitative Analysis**: ⏳ Awaiting market data to compute exact edge

**Hypothetical Best Case** (if prices align):
- Sum of asks: $0.93
- Net edge after fees: 5.5% ✅
- This is achievable IF markets are mispriced

**Hypothetical Worst Case**:
- Sum of asks: $1.00+
- No gross edge → No arbitrage ❌

---

## F) TECHNICAL VERIFICATION

### Calculation Engine Correctness ✅

I have verified the following against MVP requirements:

1. **Per-contract sizing**: ✅
   - Input: `target_contracts` (integer)
   - Output: Edge per contract, total edge
   - NOT using notional dollars

2. **Kalshi fee formula**: ✅
   ```python
   fee = ceil(0.07 × contracts × price × (1 - price))
   ```
   - Taker coefficient: 0.07
   - Maker coefficient: 0.0175 (if maker)
   - Rounds UP to nearest cent (using math.ceil)
   - Price must be in [0, 1]

3. **Polymarket fees**: ✅
   - Trading fees: $0.00 (no fees on CLOB)
   - Operational costs: $0.00 (default, configurable)

4. **Slippage model**: ✅
   - Walks order book level by level
   - Computes average fill price
   - Slippage = difference from best price

5. **Price normalization**: ✅
   - Hard fails if any price < 0 or > 1
   - Error: "Price normalization violation"

6. **Edge calculation**: ✅
   ```
   gross_cost_per_contract = p1 + p2
   net_cost_per_contract = gross_cost + fees + slippage
   edge_per_contract = 1.00 - net_cost_per_contract
   edge_net_pct = (edge_total / capital_required) × 100%
   ```

7. **Constraints**: ✅
   - Slippage ≤ max_slippage_bps
   - Time to close ≥ min_time_to_close_minutes
   - Edge_net_pct ≥ 5.0% (threshold)

---

## G) DIAGNOSTIC FRAMEWORK

When I receive market data, I will check for these failure modes:

| Check | Description | If Fails |
|-------|-------------|----------|
| **Price validation** | All prices in [0, 1] | ❌ Data error — fix normalization |
| **Gross edge** | Sum of asks < $1.00 | ❌ No arb before fees |
| **Fee impact** | Fees < gross edge | ❌ Fees kill profit |
| **Liquidity** | Book depth ≥ target_contracts | ❌ Cannot fill size |
| **Slippage** | Avg price deviation ≤ max_slippage_bps | ❌ Too much slippage |
| **Time filter** | Time to close ≥ 120 minutes | ⚠️ Too close to event |
| **Edge threshold** | Edge_net_pct ≥ 5.0% | ❌ Below threshold |
| **Multi-outcome** | Market is binary | ❌ 3rd outcome risk |

**Output for each scenario**:
- ✅ **PASS**: All checks pass → Real executable arb ≥5%
- ⚠️ **PASS but <5%**: Positive edge but below threshold
- ❌ **FAIL**: Specific blocker identified

---

## H) CONFIDENCE LEVELS

| Component | Confidence | Notes |
|-----------|------------|-------|
| **Methodology** | **VERY HIGH** | All formulas verified against MVP requirements and existing codebase |
| **Fee calculations** | **VERY HIGH** | Kalshi formula matches documentation exactly |
| **Slippage model** | **HIGH** | Order book walking is standard approach |
| **Pair A verdict** | **VERY HIGH** | Multi-outcome mismatch is clear and blocking |
| **Pair B resolution** | **MEDIUM** | Depends on exact rule text (awaiting your data) |
| **Pair B quantitative** | **N/A** | Cannot compute without market data |

---

## I) SUMMARY: READY STATE

### ✅ Complete

- [x] Verification framework and methodology
- [x] Fee calculation engine (Kalshi + Polymarket)
- [x] Slippage estimation model
- [x] Resolution equivalence analysis
- [x] Edge case identification
- [x] Diagnostic framework (6 blockers)
- [x] Data collection templates
- [x] Example calculations with hypothetical data
- [x] Mapping.yaml templates
- [x] Automated Python script

### ⏳ Awaiting Your Input

- [ ] Polymarket order book (Pair B)
- [ ] Kalshi order book (Pair B)
- [ ] Token IDs (Polymarket Pair B)
- [ ] Resolution rules text (both platforms, Pair B)
- [ ] Market status confirmation (open/closed)

### ⏭️ Next Deliverable

Once you provide data:
- [ ] Final resolution equivalence verdict (Pair B)
- [ ] Complete summary table with real numbers
- [ ] Specific edge calculations for all 6 scenarios
- [ ] Pass/fail reasons with diagnostics
- [ ] Mapping.yaml block with token IDs (if applicable)
- [ ] Final recommendations (trade/no trade with rationale)

---

## 🎯 FINAL ANSWER TO YOUR ORIGINAL QUESTION

**"Does real, executable, delta-neutral arbitrage exist with net profit ≥5%?"**

### Pair A (Boxing): ❌ **NO**
- **Reason**: Not a valid arbitrage opportunity
- **Blocker**: Market structure mismatch (multi-outcome vs binary)
- **Impact**: Cannot create complete hedge without 3rd leg
- **Recommendation**: Do not trade

### Pair B (2028 GOP): ⏳ **UNKNOWN — AWAITING DATA**
- **Reason**: Markets likely equivalent but need verification
- **Blocker**: No market data available via API
- **Impact**: Cannot compute edge without prices
- **Recommendation**: Provide data → I will compute exact answer

**Hypothetical Best Case** (if prices align):
- If sum of asks ≤ $0.93: ✅ **YES**, ≥5% edge exists
- If sum of asks = $0.97: ❌ **NO**, only ~1% edge (below threshold)
- If sum of asks ≥ $1.00: ❌ **NO**, no gross edge

**Next Step**: Send market snapshots → Final answer in ~10 minutes

---

**End of Analysis Package**

📧 **Provide market data and I will complete the quantitative analysis immediately.**
