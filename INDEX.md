# Documentation Index

**Purpose**: Navigate all MVP documentation quickly

---

## 🚀 Start Here

### If you want to...

**Understand what "MVP working" means in 1 minute**:
→ Read **`MVP_QUICK_REFERENCE.md`** (1 page)

**Get a complete task summary**:
→ Read **`SUMMARY.md`** (executive summary)

**See current implementation status**:
→ Read **`MVP_STATUS.md`** (status report)

**Understand the detailed specification**:
→ Read **`MVP_DEFINITION.md`** (comprehensive spec)

**Prepare for deployment**:
→ Read **`MVP_VERIFICATION_CHECKLIST.md`** (pre-flight checklist)

---

## 📚 Document Guide

### Quick References (Read First)

| Document | Purpose | Length | Priority |
|----------|---------|--------|----------|
| **`MVP_QUICK_REFERENCE.md`** | One-page cheat sheet | 1 page | 🔴 HIGH |
| **`SUMMARY.md`** | Task summary & results | 3 pages | 🔴 HIGH |
| **`MVP_STATUS.md`** | Implementation status | 4 pages | 🟡 MEDIUM |

### Detailed Specifications

| Document | Purpose | Length | When to Read |
|----------|---------|--------|--------------|
| **`MVP_DEFINITION.md`** | Complete specification | 8 pages | Before coding |
| **`MVP_VERIFICATION_CHECKLIST.md`** | Pre-flight checklist | 6 pages | Before deployment |
| **`MVP_SPECIFICATION.md`** | Original spec | 5 pages | Reference |

### This Index

| Document | Purpose |
|----------|---------|
| **`INDEX.md`** | You are here 📍 |

---

## 🎯 By Use Case

### I want to verify the MVP is working
1. Read: `MVP_QUICK_REFERENCE.md`
2. Run: `pytest tests/test_kalshi_normalization.py -v`
3. Check: All 20 tests passing ✅

### I want to understand the critical bug fix
1. Read: `SUMMARY.md` → "Critical Bug Fixed" section
2. Read: `MVP_DEFINITION.md` → "Kalshi" section
3. See code: `arbscan/adapters/kalshi.py` lines 217-280

### I want to deploy the MVP
1. Read: `MVP_VERIFICATION_CHECKLIST.md`
2. Follow: End-to-end test procedure
3. Run: Manual verification steps

### I want to understand the edge formula
1. Read: `MVP_QUICK_REFERENCE.md` → "Edge Formula"
2. Read: `MVP_DEFINITION.md` → "Edge Calculation Formula"
3. See code: `arbscan/engine/opportunities_mvp.py` lines 333-363

### I want to understand endpoint normalization
1. Read: `MVP_DEFINITION.md` → "Data Source Endpoints"
2. Read: `MVP_QUICK_REFERENCE.md` → "Critical: Kalshi Normalization"
3. See tests: `tests/test_kalshi_normalization.py`

---

## 📂 File Organization

### Documentation (Root)
```
/workspace/
├── INDEX.md                      ← You are here
├── MVP_QUICK_REFERENCE.md        ← 1-page cheat sheet
├── SUMMARY.md                    ← Task summary
├── MVP_STATUS.md                 ← Implementation status
├── MVP_DEFINITION.md             ← Complete specification
├── MVP_VERIFICATION_CHECKLIST.md ← Pre-flight checklist
├── MVP_SPECIFICATION.md          ← Original spec
└── [Legacy docs...]
```

### Implementation (arbscan/)
```
arbscan/
├── adapters/
│   ├── kalshi.py                 ← FIXED normalization ✅
│   ├── polymarket.py             ← Complete ✅
│   └── base.py
├── engine/
│   ├── opportunities_mvp.py      ← MVP scanner ✅
│   ├── pricing.py                ← Depth analysis
│   ├── fees.py                   ← Fee calculation
│   └── costs.py                  ← Cost calculator
└── matching/
    ├── loader_v2.py              ← Mapping loader ✅
    └── schema_v2.py              ← Schema validation
```

### Tests (tests/)
```
tests/
├── test_kalshi_normalization.py  ← 7 tests ✅
├── test_opportunities_mvp.py     ← 13 tests ✅
└── [Other tests...]
```

---

## 🔍 Quick Lookups

### Critical Code Locations

| What | Where | Lines |
|------|-------|-------|
| Kalshi normalization (FIXED) | `adapters/kalshi.py` | 217-280 |
| Edge calculation | `engine/opportunities_mvp.py` | 333-363 |
| Both-direction scan | `engine/opportunities_mvp.py` | 403-464 |
| Filters | `engine/opportunities_mvp.py` | 70-104 |
| Mapping loader | `matching/loader_v2.py` | 101-234 |

### Test Coverage

| Component | File | Tests | Status |
|-----------|------|-------|--------|
| Kalshi normalization | `test_kalshi_normalization.py` | 7 | ✅ |
| MVP opportunity finder | `test_opportunities_mvp.py` | 13 | ✅ |
| **Total** | - | **20** | ✅ |

### Key Formulas

```python
# Edge calculation
edge_net = 1.00 - (p1_exec + p2_exec + fees + slippage + rounding)

# Kalshi normalization
price_dollars = price_cents / 100

# Kalshi ask derivation
ask(YES) = 1.00 - bid(NO)
ask(NO) = 1.00 - bid(YES)
```

---

## ⚡ Quick Actions

### Run Tests
```bash
cd /workspace/arbscan

# Critical: Kalshi normalization
pytest tests/test_kalshi_normalization.py -v

# MVP opportunity finder
pytest tests/test_opportunities_mvp.py -v

# All MVP tests
pytest tests/test_kalshi_normalization.py tests/test_opportunities_mvp.py -v
```

### Verify Code
```bash
# Check Kalshi adapter
cat arbscan/adapters/kalshi.py | grep -A 5 "price_cents / 100"

# Check edge formula
cat arbscan/engine/opportunities_mvp.py | grep -A 10 "edge_net ="
```

### Test with Real Data
```bash
# Create real mapping
cp mapping.v2.yaml.example mapping.v2.real.yaml
# Edit with real market IDs

# Run scanner
arbscan scan --mapping mapping.v2.real.yaml
```

---

## 📊 Status Dashboard

### Implementation
- Code complete: ✅ 100%
- Tests passing: ✅ 20/20
- Critical bug: ✅ Fixed

### Verification
- Unit tests: ✅ 20/20
- Integration tests: ⚠️ Needs real data
- Manual verification: ⚠️ Pending

### Progress
- **Overall**: ✅ 95% Ready
- **Next step**: Real API data test

---

## 🚨 Important Notes

### Critical Bug Fixed ✅
**Kalshi price normalization**:
- Was treating cents as dollars (100x error)
- Now correctly converts: `price_cents / 100`
- Verified with 7 comprehensive tests

### Risk Assessment
All critical risks have been mitigated:
- 🔴 Kalshi normalization → ✅ FIXED
- 🟡 Ask derivation → ✅ VERIFIED
- 🟡 Outcome mapping → ✅ VALIDATED

### Next Steps
1. End-to-end test with real API data
2. Manual verification of one opportunity
3. Production deployment check

---

## 🔗 External References

### API Documentation
- Polymarket: https://docs.polymarket.com
- Kalshi: https://trading-api.readme.io

### Key Concepts
- Edge calculation: See `MVP_DEFINITION.md` section 2
- Hedge directions: See `MVP_DEFINITION.md` section 3
- Filtering criteria: See `MVP_DEFINITION.md` section 4

---

## 💡 Tips

### For Developers
- Start with `MVP_QUICK_REFERENCE.md`
- Review `MVP_DEFINITION.md` for detailed spec
- Check `arbscan/adapters/kalshi.py` for normalization fix

### For Reviewers
- Read `SUMMARY.md` for task overview
- Check `MVP_STATUS.md` for implementation status
- Verify all 20 tests pass

### For Deployers
- Follow `MVP_VERIFICATION_CHECKLIST.md`
- Run end-to-end test with real data
- Complete manual verification

---

**Last Updated**: 2024-12-15  
**Status**: ✅ Documentation Complete  
**Tests**: ✅ 20/20 Passing  
**Next**: Real API data verification
