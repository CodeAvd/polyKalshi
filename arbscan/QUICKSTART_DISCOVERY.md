# Quick Start: Discovery Tools

**Fast path to adding 10 mapped events in 20-30 minutes**

---

## 🚀 Overview

Three new helper scripts make finding matching markets **10x faster**:

1. **get_polymarket_tokens.py** - Search Polymarket markets
2. **get_kalshi_markets.py** - Search Kalshi markets
3. **suggest_pairs.py** - Auto-match Polymarket → Kalshi

---

## 📋 Workflow (2-3 minutes per mapping)

### Step 1: Find Polymarket Market (30 seconds)

```bash
python get_polymarket_tokens.py "Trump 2024"
```

**Output**:
```
Question: Will Donald Trump win the 2024 US Presidential Election?
Slug: will-donald-trump-win-2024-election
End Date: 2024-11-05

Token IDs:
  YES: 671234567890...
  NO:  113456789012...

📋 YAML Format:
  polymarket:
    token_id_yes: "671234567890..."
    token_id_no:  "113456789012..."
```

### Step 2: Find Matching Kalshi Market (20 seconds)

**Option A: Automatic matching (recommended)**
```bash
python suggest_pairs.py "Will Donald Trump win the 2024 US Presidential Election?"
```

**Output**:
```
POLYMARKET MARKET
Question: Will Donald Trump win the 2024 US Presidential Election?
Keywords: donald, trump, 2024, presidential, election

SEARCHING KALSHI MARKETS...
Found 3 potential matches

TOP MATCHES
1. PRES-2024-TRUMP (match score: 0.92)
   Title: Will Donald Trump win the 2024 Presidential Election?
   Fuzzy: 0.94 | Keywords: 0.89
   Shared keywords: donald, trump, 2024, presidential, election
   Prices: YES $0.4500 | NO $0.5600 | Sum: $1.0100

SUGGESTED MAPPING (top match)
  - event_id: "trump_2024_election"
    description: "Will Donald Trump win the 2024 US Presidential Election?"
    time_to_close_min_minutes: 120
    venues:
      polymarket:
        token_id_yes: "671234567890..."
        token_id_no:  "113456789012..."
      kalshi:
        ticker: "PRES-2024-TRUMP"
```

**Option B: Manual search**
```bash
python get_kalshi_markets.py "Trump 2024"
```

**Output**:
```
Found 5 market(s) matching 'Trump 2024'

Ticker: PRES-2024-TRUMP
Title: Will Donald Trump win the 2024 Presidential Election?
Status: active
Close time: 2024-11-05 23:59 UTC (325 days)

Prices:
  YES: $0.4450 bid / $0.4500 ask (spread: $0.0050)
  NO:  $0.5550 bid / $0.5600 ask (spread: $0.0050)

Volume & Liquidity:
  24h volume: 125,430 contracts
  Open interest: 2,450,000 contracts

📋 YAML Format:
  kalshi:
    ticker: "PRES-2024-TRUMP"
```

### Step 3: Verify Resolution Rules (60 seconds)

**CRITICAL**: Both markets must resolve the same way

Check:
- ✅ Same question? (exact wording not required, but meaning must match)
- ✅ Same outcome? (both resolve YES if Trump wins)
- ✅ Same date? (both close on/near election day)
- ✅ Same criteria? (check resolution rules on both sites)

**Red Flags**:
- ❌ One uses popular vote, other uses electoral college
- ❌ One includes "by date X", other doesn't
- ❌ One is "win nomination", other is "win general election"

### Step 4: Add to mapping.v2.yaml (30 seconds)

Copy the suggested YAML from Step 2, or use the template:

```yaml
  - event_id: "trump_2024_election"
    description: "Will Donald Trump win the 2024 US Presidential Election?"
    time_to_close_min_minutes: 120
    league: "POLITICS"
    
    venues:
      polymarket:
        token_id_yes: "671234567890..."
        token_id_no:  "113456789012..."
      
      kalshi:
        ticker: "PRES-2024-TRUMP"
        yes_means: "YES"
```

### Step 5: Test (30 seconds)

```bash
python manual_scan_v2.py --mapping mapping.v2.yaml --target-contracts 10
```

**Expected Output**:
```
AUDIT SCAN - v2 Mapping (MVP CONTRACTS-BASED)
Events: 2
Target contracts: 10

EVENT: trump_2024_election
✓ All markets found
✓ Order books fetched

DIRECTION: YES@Polymarket + NO@Kalshi
  Leg 1: $0.4500 per contract
  Leg 2: $0.5600 per contract
  Total fees: $0.0042
  Edge (net): -$0.0142 (-1.42%)
  ✗ Negative edge (no opportunity)

SCAN COMPLETE
Scanned 2 events, evaluated 4 directions → 0 flagged
top rejects: sum>1 (4, 100%)
```

---

## 💡 Tips for Finding Good Mappings

### What to Look For

✅ **High Volume** (100k+ contracts/day)
- More activity = tighter spreads
- Less likely to have stale quotes

✅ **Near-Term Events** (2-8 weeks out)
- Super Bowl futures 14 months out are WIDE
- Near-term events have better price discovery

✅ **Clear Resolution** (no ambiguity)
- "Will X win election?" ✓
- "Will X be elected?" ⚠️ (might differ on timing)
- "Will X become president?" ❌ (too vague)

✅ **Active Markets** (fresh quotes)
- Check last trade time
- Avoid markets with no recent activity

### What to Avoid

❌ **Low Liquidity** (<10k contracts OI)
- Wide spreads = p1 + p2 >> 1
- Can't fill even small size

❌ **Ambiguous Resolution**
- "Most likely" markets (subjective)
- "By date X" where X differs
- One uses popular vote, other uses electoral college

❌ **Inactive Markets**
- No trades in 24h
- Stale order books
- Already resolved but not closed

---

## 📊 Market Discovery Strategy

### Priority 1: Political Events (Next 3-6 Months)

```bash
python suggest_pairs.py "Trump 2024"
python suggest_pairs.py "Cabinet confirmation"
python suggest_pairs.py "Supreme Court"
python suggest_pairs.py "Congress passes"
```

### Priority 2: Economic Indicators (Next 1-3 Months)

```bash
python suggest_pairs.py "CPI"
python suggest_pairs.py "Fed rate"
python suggest_pairs.py "GDP growth"
python suggest_pairs.py "Unemployment"
```

### Priority 3: Sports (Next 2-4 Weeks)

```bash
python suggest_pairs.py "NBA playoffs"
python suggest_pairs.py "NFL playoffs"
python suggest_pairs.py "Championship"
```

### Priority 4: "By Date" Binary Markets

```bash
python suggest_pairs.py "by January"
python suggest_pairs.py "by February"
python suggest_pairs.py "before March"
```

---

## 🎯 Example: Full Workflow (2 minutes)

```bash
# 1. Search Polymarket (30s)
python get_polymarket_tokens.py "Lakers win NBA championship"

# 2. Find Kalshi match (20s)
python suggest_pairs.py "Will the LA Lakers win the 2025 NBA Championship?"

# Output shows:
#   - Top 3 Kalshi candidates
#   - Match scores
#   - Ready-to-paste YAML

# 3. Verify resolution (60s)
# - Check both market pages
# - Confirm resolution criteria match

# 4. Add to mapping.v2.yaml (30s)
# - Copy/paste YAML from Step 2
# - Adjust event_id and description

# 5. Test (30s)
python manual_scan_v2.py --mapping mapping.v2.yaml --target-contracts 10

# Check output:
# - Markets found?
# - Order books fetched?
# - Edge calculated?
# - Rejection reason?
```

**Total time**: ~2-3 minutes per mapping

**To add 10 mappings**: ~20-30 minutes

---

## 🔧 Troubleshooting

### "No markets found matching X"

**Kalshi**:
- Try broader search: "Trump" instead of "Trump 2024 election"
- Check market status: may be closed or not yet created
- Try alternate names: "LA" vs "Los Angeles"

**Polymarket**:
- Check closed markets: remove `closed=false` filter
- Try partial match: "Lakers" instead of "LA Lakers"
- Use slug search: `--polymarket-slug "market-slug"`

### "No close match found (score: 0.42)"

**Solution 1**: Try manual search
```bash
# Instead of suggest_pairs.py, use:
python get_kalshi_markets.py "broader search term"
# Then manually compare questions
```

**Solution 2**: Adjust search terms
```bash
# Try different phrasings:
python suggest_pairs.py "Trump wins 2024"
python suggest_pairs.py "Trump elected 2024"
python suggest_pairs.py "Trump 2024 president"
```

### "Markets found but resolution doesn't match"

**Common mismatches**:
- One uses "win election", other uses "become president" (timing!)
- One uses popular vote, other uses electoral college
- One includes "by date X", other doesn't

**Solution**: Skip this pairing, find different markets

---

## 📝 Batch Processing (Advanced)

Create a list of search terms:

```bash
# search_terms.txt
Trump 2024
Biden 2024
Cabinet confirmation
Fed rate hike
CPI inflation
Lakers championship
49ers Super Bowl
```

Then batch process:

```bash
while read term; do
  echo "=== Searching: $term ==="
  python suggest_pairs.py "$term" >> mapping_candidates.txt
  echo "" >> mapping_candidates.txt
done < search_terms.txt
```

Review `mapping_candidates.txt` and copy best matches to `mapping.v2.yaml`.

---

## 🚀 Next Steps

Once you have 10 mappings:

1. **Run test scan**:
   ```bash
   python manual_scan_v2.py --mapping mapping.v2.yaml --target-contracts 10
   ```

2. **Review rejection summary**:
   ```
   top rejects: sum>1 (60%), liquidity (25%), edge_out_of_range (15%)
   ```

3. **Iterate**:
   - sum>1 dominant? → Try markets closer to resolution
   - liquidity issues? → Try larger markets
   - edge_out_of_range? → Adjust thresholds or wait

4. **Enable loop mode** (when ready):
   ```bash
   python manual_scan_v2.py \
     --mapping mapping.v2.yaml \
     --target-contracts 10 \
     --loop \
     --interval 15
   ```

---

**Happy mapping! 🎯**
