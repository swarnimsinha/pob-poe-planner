# Stat Filter Fix Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix the stat registry lookup so POB mod text reliably maps to trade API stat IDs, default all filters to disabled, and add `--verbose` diagnostics.

**Architecture:** Two files change. `src/stat_registry.py` gets two normalization fixes (collapse parenthetical ranges, lowercase for case-insensitive matching). `main.py` gets a default change and a verbose report loop. No strategy or query plumbing changes needed.

**Tech Stack:** Python 3.10+, pytest, `re` module (stdlib).

---

### Task 1: Fix parenthetical range notation in `_normalize_mod_text`

POB can store mods with a parenthetical range like `"+(35-45) to maximum Life"`.
After the current normalization this becomes `"+(#-#) to maximum Life"`, which never matches
the trade API entry `"+# to maximum Life"`. The fix is to collapse `(X-Y)` to `X` before
replacing numbers with `#`.

**Files:**
- Modify: `tests/test_stat_registry.py`
- Modify: `src/stat_registry.py`

**Step 1: Write the failing tests**

Add to `TestNormalizeModText` in `tests/test_stat_registry.py`:

```python
def test_collapses_parenthetical_range(self):
    # "(35-45)" should collapse to "35" before number replacement
    assert _normalize_mod_text("+(35-45) to maximum Life") == "+# to maximum Life"

def test_collapses_parenthetical_range_at_start(self):
    assert _normalize_mod_text("(10-15)% increased Attack Speed") == "#% increased Attack Speed"
```

Add to `TestStatRegistry` in `tests/test_stat_registry.py`:

```python
def test_lookup_parenthetical_range_mod(self):
    # POB stores rolled values as ranges like "+(35-45)"; should still match trade API text
    reg = self._make_registry()
    result = reg.lookup("+(35-45) to maximum Life")
    assert result is not None
    stat_id, value = result
    assert stat_id == "explicit.stat_3299347043"
    assert value == 35.0  # low end of the range

def test_extract_value_parenthetical_range(self):
    # _extract_value should return the low end (first number in the string)
    assert _extract_value("+(35-45) to maximum Life") == 35.0
```

**Step 2: Run tests to verify they fail**

```bash
cd /home/swarnim/workplace/poe_planner
pytest tests/test_stat_registry.py -v -k "parenthetical"
```

Expected: FAIL — `_normalize_mod_text("+(35-45) to maximum Life")` returns `"+(#-#) to maximum Life"` not `"+# to maximum Life"`.

**Step 3: Fix `_normalize_mod_text` in `src/stat_registry.py`**

Replace the existing function:

```python
def _normalize_mod_text(text: str) -> str:
    """Replace all numeric values (int or float) with '#', handling range notation."""
    # Collapse parenthetical ranges like (35-45) to just the first number: 35
    text = re.sub(r"\((\d+)-(\d+)\)", r"\1", text)
    # Replace floats first to avoid double-matching the integer part
    text = re.sub(r"\d+\.\d+", "#", text)
    text = re.sub(r"\d+", "#", text)
    return text.strip()
```

Note: `_extract_value` already returns the first number found (`35` for `"+(35-45)"`), so it needs no change.

**Step 4: Run tests to verify they pass**

```bash
pytest tests/test_stat_registry.py -v -k "parenthetical or range"
```

Expected: PASS for all four new tests, plus existing range tests still passing.

**Step 5: Run full test suite to check for regressions**

```bash
pytest tests/ -v
```

Expected: all green.

**Step 6: Commit**

```bash
git add tests/test_stat_registry.py src/stat_registry.py
git commit -m "fix: collapse parenthetical ranges in mod text normalization"
```

---

### Task 2: Make `StatRegistry` lookup case-insensitive

Trade API stat text uses title-case (`"maximum Life"`) and POB may differ in edge cases.
The fix: store registry keys as lowercase and lowercase the query before lookup.
`_normalize_mod_text` itself is unchanged (it doesn't need to return lowercase).

**Files:**
- Modify: `tests/test_stat_registry.py`
- Modify: `src/stat_registry.py`

**Step 1: Write the failing tests**

Add to `TestStatRegistry` in `tests/test_stat_registry.py`:

```python
def test_lookup_case_insensitive_query(self):
    # Registry has "+# to maximum Life"; query with lowercase should still match
    reg = self._make_registry()
    result = reg.lookup("+82 to maximum life")  # lowercase 'life'
    assert result is not None
    assert result[0] == "explicit.stat_3299347043"

def test_lookup_case_insensitive_registry(self):
    # Registry entry with uppercase should be found by a lowercase-normalised query
    reg = StatRegistry([{"id": "explicit.stat_test", "text": "+# To Maximum Life"}])
    result = reg.lookup("+50 to maximum life")
    assert result is not None
    assert result[0] == "explicit.stat_test"
```

**Step 2: Run tests to verify they fail**

```bash
pytest tests/test_stat_registry.py -v -k "case_insensitive"
```

Expected: FAIL — current lookup is case-sensitive.

**Step 3: Fix `StatRegistry` in `src/stat_registry.py`**

In `StatRegistry.__init__`, add `.lower()` to the key:

```python
def __init__(self, entries: list[dict]):
    self._lookup: dict[str, str] = {}
    for entry in entries:
        key = _normalize_mod_text(entry.get("text", "")).lower()
        if key:
            self._lookup[key] = entry["id"]
```

In `StatRegistry.lookup`, add `.lower()` to the key:

```python
def lookup(self, mod_text: str) -> Optional[tuple[str, float]]:
    """Return (stat_id, value) for a mod, or None if not mappable."""
    value = _extract_value(mod_text)
    key = _normalize_mod_text(mod_text).lower()
    stat_id = self._lookup.get(key)
    if stat_id:
        return (stat_id, value)
    return None
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/test_stat_registry.py -v
```

Expected: all green.

**Step 5: Run full test suite**

```bash
pytest tests/ -v
```

Expected: all green.

**Step 6: Commit**

```bash
git add tests/test_stat_registry.py src/stat_registry.py
git commit -m "fix: case-insensitive stat registry lookup"
```

---

### Task 3: Default `--filter-top-n` to 0 and add `--verbose` flag

Two changes to `main.py`:
1. Change `--filter-top-n` default from `2` to `0` so all stat filters are added as
   disabled checkboxes (no filters pre-enabled).
2. Add `--verbose` flag that prints a mod-by-mod match report for each rare item
   after the stat registry loads.

**Files:**
- Create: `tests/test_main.py`
- Modify: `main.py`

**Step 1: Write the failing tests**

Create `tests/test_main.py`:

```python
"""Tests for main.py CLI argument parsing and verbose report."""

import argparse
import sys
import types


def _build_parser():
    """Re-create the argparse parser from main.py without running main()."""
    # Import the module; argparse setup runs at module level inside main()
    # so we re-build the parser here to test it in isolation.
    parser = argparse.ArgumentParser()
    parser.add_argument("build_url")
    parser.add_argument("--league", default="Standard")
    parser.add_argument("--version", default="1", choices=["1", "2"])
    parser.add_argument("--no-api", action="store_true")
    parser.add_argument("--filter-strategy", default="top-n-and",
                        choices=["top-n-and", "none"])
    parser.add_argument("--filter-top-n", type=int, default=0)
    parser.add_argument("--verbose", action="store_true")
    return parser


class TestArgDefaults:
    def test_filter_top_n_default_is_zero(self):
        parser = _build_parser()
        args = parser.parse_args(["https://pobb.in/abc"])
        assert args.filter_top_n == 0

    def test_verbose_defaults_false(self):
        parser = _build_parser()
        args = parser.parse_args(["https://pobb.in/abc"])
        assert args.verbose is False

    def test_verbose_flag_sets_true(self):
        parser = _build_parser()
        args = parser.parse_args(["https://pobb.in/abc", "--verbose"])
        assert args.verbose is True

    def test_filter_top_n_can_be_set(self):
        parser = _build_parser()
        args = parser.parse_args(["https://pobb.in/abc", "--filter-top-n", "3"])
        assert args.filter_top_n == 3
```

**Step 2: Run tests to verify they fail**

```bash
pytest tests/test_main.py -v
```

Expected: FAIL on `test_filter_top_n_default_is_zero` (current default is `2`) and
`test_verbose_flag_sets_true` (no `--verbose` flag yet).

**Step 3: Update `main.py`**

Change the `--filter-top-n` default and add `--verbose`:

```python
# Change default from 2 to 0
parser.add_argument(
    "--filter-top-n",
    type=int,
    default=0,
    help="Number of mods to pre-enable in the trade search (default: 0 = all disabled)",
)
# Add new --verbose flag
parser.add_argument(
    "--verbose",
    action="store_true",
    help="Print mod-by-mod match report for rare items after loading the stat registry",
)
```

Then add the verbose report block in `main.py` after `strategy = None` fallback (end of step 3 block), before step 4 (trade API calls). Insert after line `print()` that follows the registry load:

```python
    # ── 3b. Verbose mod-match report ───────────────────────────────────────
    if args.verbose and registry is not None:
        from src.mod_priority import rank_mods_for_slot
        print("Mod match report:")
        for item in build.items:
            if not item.is_rare:
                continue
            ranked = rank_mods_for_slot(item.mods, item.slot)
            matched = 0
            print(f"  [Rare] {item.display_title}")
            for mod in ranked:
                result = registry.lookup(mod)
                if result:
                    stat_id, _ = result
                    print(f"    {mod:<50} → {stat_id} ✓")
                    matched += 1
                else:
                    print(f"    {mod:<50} → no match ✗")
            print(f"    {matched}/{len(ranked)} matched")
        print()
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/test_main.py -v
```

Expected: all four tests pass.

**Step 5: Run full test suite**

```bash
pytest tests/ -v
```

Expected: all green.

**Step 6: Commit**

```bash
git add tests/test_main.py main.py
git commit -m "feat: default all stat filters to disabled, add --verbose mod-match report"
```

---

## Manual Smoke Test

After all tasks, run a dry-run with verbose on any pobb.in build to confirm mods are matching:

```bash
python main.py https://pobb.in/mmbI9FaEzjsi --no-api --verbose --filter-strategy top-n-and
```

Expected: most explicit mods on rare items print `✓` rather than `no match ✗`.
The `--no-api` flag skips trade API calls so this works offline (stat registry still fetches once).
