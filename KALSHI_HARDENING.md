# Kalshi Price Parsing Hardening

**Date**: 2024-12-15  
**Status**: ✅ **COMPLETE** | **Tests: 12/12 PASSING**

---

## Summary

Hardened the Kalshi adapter to handle both legacy (cents) and new (dollars) price formats, ensuring forward compatibility as Kalshi rolls out their new API format.

---

## What Was Changed

### Problem

Kalshi is rolling out **two price formats**:
1. **NEW**: `price_dollars` (fixed-point decimal in [0, 1])
2. **LEGACY**: `price` (integer cents in [0, 100])

During the rollout:
- Some markets may use the new format
- Some markets may use the legacy format
- Some markets may have **both fields**

**Previous implementation** only handled the legacy format (cents).

---

## Solution

### Added Helper Function

Created `_parse_kalshi_price()` method that:
1. **Prefers** `price_dollars` if present (more precise)
2. **Falls back** to `price / 100` if not (backward compatible)
3. Handles both dict and list formats

```python
def _parse_kalshi_price(self, data: dict | list) -> Decimal:
    """
    Parse Kalshi price with fallback for legacy and new formats.
    
    Kalshi is rolling out two formats:
    1. NEW: price_dollars (fixed-point decimal in dollars [0, 1])
    2. LEGACY: price (integer cents [0, 100])
    
    Prefers price_dollars if present, else falls back to price/100.
    """
    if isinstance(data, dict):
        # Prefer new format if present
        if "price_dollars" in data:
            return Decimal(str(data["price_dollars"]))
        
        # Fallback to legacy format
        price_cents = Decimal(str(data.get("price", 0)))
        return price_cents / Decimal("100")
    else:
        # List format: [price, size] (legacy cents)
        price_cents = Decimal(str(data[0]))
        return price_cents / Decimal("100")
```

### Updated All Price Parsing

Replaced all inline price parsing with calls to helper:

**Before** (4 locations, repeated code):
```python
if isinstance(bid_data, dict):
    price_cents = Decimal(str(bid_data.get("price", 0)))
    size = Money(Decimal(str(bid_data.get("size", 0))))
else:
    price_cents = Decimal(str(bid_data[0]))
    size = Money(Decimal(str(bid_data[1])))

price_dollars = price_cents / Decimal("100")
```

**After** (DRY, consistent):
```python
price_dollars = self._parse_kalshi_price(bid_data)

if isinstance(bid_data, dict):
    size = Money(Decimal(str(bid_data.get("size", 0))))
else:
    size = Money(Decimal(str(bid_data[1])))
```

---

## Test Coverage

### New Tests Added (5)

1. **`test_kalshi_new_price_dollars_format_yes_market`**
   - Verifies new `price_dollars` format works
   - Tests both YES bids and derived asks

2. **`test_kalshi_mixed_format_prefers_price_dollars`**
   - When both formats present, prefers `price_dollars`
   - Critical for rollout period

3. **`test_kalshi_legacy_format_fallback`**
   - Ensures backward compatibility
   - Falls back to `price / 100` when `price_dollars` absent

4. **`test_kalshi_price_dollars_precision`**
   - Verifies precision preserved (e.g., 0.5234)
   - New format allows sub-cent precision

5. **`test_kalshi_list_format_still_works`**
   - List format `[price, size]` still supported
   - Uses legacy cents format

### All Tests Passing ✅

```
test_kalshi_cents_to_dollars_conversion_yes_market    ✅ (original)
test_kalshi_cents_to_dollars_conversion_no_market     ✅ (original)
test_kalshi_ask_derivation_formula_yes                ✅ (original)
test_kalshi_ask_derivation_formula_no                 ✅ (original)
test_kalshi_prices_in_valid_range                     ✅ (original)
test_kalshi_list_format_prices                        ✅ (original)
test_kalshi_consistency_check                         ✅ (original)
test_kalshi_new_price_dollars_format_yes_market       ✅ (NEW)
test_kalshi_mixed_format_prefers_price_dollars        ✅ (NEW)
test_kalshi_legacy_format_fallback                    ✅ (NEW)
test_kalshi_price_dollars_precision                   ✅ (NEW)
test_kalshi_list_format_still_works                   ✅ (NEW)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TOTAL: 12/12 passing ✅
```

---

## Examples

### Example 1: New Format

**API Response**:
```json
{
  "orderbook": {
    "yes": [
      {"price_dollars": "0.5234", "size": 100}
    ],
    "no": [
      {"price_dollars": "0.4567", "size": 150}
    ]
  }
}
```

**Parsed**:
- YES bid: `$0.5234` (direct from `price_dollars`)
- NO bid: `$0.4567` (direct from `price_dollars`)
- YES ask: `$0.5433` (1.00 - 0.4567, derived from NO bid)

**Precision preserved**: More accurate than cents (0.52)

---

### Example 2: Legacy Format

**API Response**:
```json
{
  "orderbook": {
    "yes": [
      {"price": 52, "size": 100}
    ],
    "no": [
      {"price": 45, "size": 150}
    ]
  }
}
```

**Parsed**:
- YES bid: `$0.52` (52 / 100)
- NO bid: `$0.45` (45 / 100)
- YES ask: `$0.55` (1.00 - 0.45)

**Backward compatible**: Works with existing markets

---

### Example 3: Mixed Format (During Rollout)

**API Response**:
```json
{
  "orderbook": {
    "yes": [
      {"price": 52, "price_dollars": "0.5200", "size": 100}
    ]
  }
}
```

**Parsed**:
- YES bid: `$0.5200` (from `price_dollars`, **not** 52/100)

**Correct behavior**: Prefers more precise format

---

## Benefits

### 1. Future-Proof ✅

Adapter ready for Kalshi's new format rollout:
- No code changes needed when new format goes live
- Handles transition period gracefully
- Works with 100% legacy, 100% new, or mixed

### 2. Backward Compatible ✅

Still works with existing markets:
- Falls back to legacy cents format
- No breaking changes
- All original tests still pass

### 3. More Precise ✅

New format allows sub-cent precision:
- Legacy: `0.52` (2 decimals)
- New: `0.5234` (4+ decimals)
- Better pricing accuracy

### 4. Cleaner Code ✅

Helper function eliminates duplication:
- Single source of truth
- Easier to maintain
- Consistent behavior

---

## Files Modified

### Code Changes

1. **`arbscan/adapters/kalshi.py`**
   - Added `_parse_kalshi_price()` helper (lines 194-217)
   - Updated YES market parsing (lines 241-256)
   - Updated NO market parsing (lines 265-292)
   - **Result**: Cleaner, DRY, future-proof

### Test Changes

2. **`tests/test_kalshi_normalization.py`**
   - Added 5 new tests for `price_dollars` format
   - **Result**: 12/12 tests passing

### Documentation Updates

3. **`MVP_DEFINITION.md`**
   - Updated Kalshi normalization section
   - Documented dual format support

4. **`MVP_QUICK_REFERENCE.md`**
   - Updated quick reference
   - Shows both formats

5. **`MVP_VERIFICATION_CHECKLIST.md`**
   - Updated test count (7 → 12)
   - Listed new tests

---

## Verification

### Run Tests

```bash
cd /workspace/arbscan
pytest tests/test_kalshi_normalization.py -v
```

**Expected**: 12/12 passing ✅

### Run All MVP Tests

```bash
pytest tests/test_kalshi_normalization.py tests/test_opportunities_mvp.py -v
```

**Expected**: 25/25 passing ✅ (12 normalization + 13 MVP)

---

## API Reference

### Kalshi Price Format Documentation

**Source**: [Kalshi API Docs](https://trading-api.readme.io)

**Order Book Response**:
```json
{
  "orderbook": {
    "yes": [
      {
        "price": 52,              // LEGACY: integer cents [0, 100]
        "price_dollars": "0.52",  // NEW: fixed-point dollars [0, 1]
        "size": 100
      }
    ],
    "no": [...]
  }
}
```

**Format Priority**:
1. `price_dollars` (if present) → use directly
2. `price` (fallback) → convert via `price / 100`

---

## Risk Assessment

### Before Hardening

| Risk | Level | Issue |
|------|-------|-------|
| New format breaks adapter | 🔴 HIGH | Would fail when `price_dollars` introduced |
| Mixed format confusion | 🟡 MEDIUM | Unclear which to use |
| Precision loss | 🟢 LOW | Cents limit precision |

### After Hardening

| Risk | Level | Status |
|------|-------|--------|
| New format breaks adapter | ✅ NONE | Handles both formats |
| Mixed format confusion | ✅ NONE | Clear priority (prefers new) |
| Precision loss | ✅ NONE | Preserves full precision |

**Overall**: ✅ **FUTURE-PROOF** and **BACKWARD COMPATIBLE**

---

## Next Steps

### When Kalshi Rolls Out New Format

1. **No code changes needed** ✅
   - Adapter automatically detects and uses `price_dollars`
   - Graceful fallback to legacy format

2. **Monitor in production**
   - Log which format is used per market
   - Track precision improvements

3. **Eventually deprecate legacy** (far future)
   - Once all markets migrated to new format
   - Remove legacy fallback code
   - Simplify to just `price_dollars`

---

## Conclusion

### What Was Done ✅

1. ✅ Added `_parse_kalshi_price()` helper function
2. ✅ Updated all price parsing to use helper
3. ✅ Added 5 comprehensive tests
4. ✅ Verified backward compatibility (7 original tests pass)
5. ✅ Verified new format support (5 new tests pass)
6. ✅ Updated documentation

### Current Status

**Code**: ✅ Future-proof and backward compatible  
**Tests**: ✅ 12/12 passing (7 original + 5 new)  
**MVP Tests**: ✅ 25/25 passing (all tests)  
**Ready**: ✅ For Kalshi rollout

### Benefits

- ✅ Handles Kalshi's new `price_dollars` format
- ✅ Maintains backward compatibility with legacy `price` (cents)
- ✅ Gracefully handles mixed formats during rollout
- ✅ Preserves sub-cent precision when available
- ✅ Cleaner, more maintainable code (DRY)

---

**Status**: ✅ **HARDENING COMPLETE**  
**Tests**: ✅ **12/12 PASSING**  
**Impact**: **ZERO** breaking changes, **100%** backward compatible
