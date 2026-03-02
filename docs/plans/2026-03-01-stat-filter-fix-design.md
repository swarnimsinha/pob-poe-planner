# Design: Fix Stat Registry Lookup + Verbose Diagnostics

**Date:** 2026-03-01
**Status:** Approved

## Problem

The `--filter-strategy top-n-and` (default) generates zero stat filters for rare items. The root cause is in `StatRegistry.lookup()`: POB mod text can include range notation like `"+(35-45) to maximum Life"` which normalises to `"+(#-#) to maximum Life"`, not matching the trade API's `"+# to maximum Life"`. Case sensitivity differences are a secondary issue.

## Goals

1. Fix stat registry lookup so that POB mod text reliably maps to trade API stat IDs.
2. Default to all-disabled stat filters (unchecked checkboxes in Better Trading UI).
3. Add `--verbose` flag so users can see which mods matched vs. were skipped.

## Out of Scope

- Indexing crafted/enchant stat types (can be a follow-up).
- Fuzzy/partial matching.
- Changing the filter strategy architecture.

## Design

### 1. Fix `_normalize_mod_text` in `src/stat_registry.py`

Two changes, applied in order:

1. **Collapse range notation before number replacement.**
   Pattern `(\d+)-(\d+)` inside optional parentheses → replace with just the first number.
   e.g. `"+(35-45) to maximum Life"` → `"+35 to maximum Life"` → `"+# to maximum Life"`.

2. **Case-insensitive lookup.**
   Store registry keys as lowercase. Normalise the query string to lowercase before lookup.

### 2. Fix `_extract_value` in `src/stat_registry.py`

For range notation like `"+(35-45)"`, extract the low end (first number) as the minimum filter value. The current regex already does this by matching the first number found — it works correctly once range notation is handled upstream in normalisation.

### 3. Change default `--filter-top-n` in `main.py`

Change default from `2` to `0`. With `top_n=0`, `TopNAndStrategy` sets `disabled=True` on all filters — they appear as unchecked checkboxes in the trade UI. No strategy logic changes needed.

### 4. Add `--verbose` flag in `main.py`

When passed, print a mod-match report for each rare item after the stat registry loads, before API calls:

```
[Rare] Apocalypse Ward [Body Armour]
  +92 to maximum Life         → explicit.stat_3299347043 ✓
  25% increased Spell Damage  → explicit.stat_2974417149 ✓
  cannot be frozen            → no match ✗
  3 matched, 1 unmatched
```

The verbose report is printed to stdout. No extra API calls.

## Files Changed

| File | Change |
|------|--------|
| `src/stat_registry.py` | Fix normalization (range notation + case), add verbose helper |
| `main.py` | Default `filter_top_n=0`, add `--verbose` argparse flag and report loop |

## Verification

Run with a known build URL and `--no-api --verbose` to confirm mods match without making API calls:

```bash
python main.py https://pobb.in/<id> --no-api --verbose
```

Expected: most explicit mods on rare items show `✓` rather than `no match`.
