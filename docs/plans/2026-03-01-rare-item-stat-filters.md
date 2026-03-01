# Rare Item Stat Filters Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add slot-aware stat filters to rare item trade searches, with a swappable strategy pattern for future filtering approaches.

**Architecture:** A `StatRegistry` maps POB mod text → PoE trade stat IDs (fetched once, cached to disk). A `ModFilterStrategy` protocol lets different ranking strategies plug in. `TopNAndStrategy` picks the top 2 mods per slot-based priority heuristic, marks them enabled, and includes the rest as disabled checkboxes in the trade UI.

**Tech Stack:** Python 3.10+, `requests` (already in requirements), `pytest` (new dev dependency), stdlib `re`/`json`/`difflib`

---

### Task 1: Create test infrastructure

**Files:**
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Modify: `requirements.txt`

**Step 1: Install pytest**

```bash
pip install pytest
```

Expected: pytest installs successfully.

**Step 2: Add pytest to requirements**

Add to `requirements.txt`:
```
requests>=2.28.0
pytest>=7.0
```

**Step 3: Create test package files**

Create `tests/__init__.py` (empty file).

Create `tests/conftest.py`:
```python
# Shared fixtures will go here as needed.
```

**Step 4: Verify pytest can discover tests**

```bash
pytest tests/ -v
```
Expected: `no tests ran` (0 collected) — that's fine, infrastructure works.

**Step 5: Commit**

```bash
git add requirements.txt tests/__init__.py tests/conftest.py
git commit -m "chore: add pytest test infrastructure"
```

---

### Task 2: Implement `_normalize_mod_text` and `_extract_value`

These two pure functions are the foundation of all stat ID mapping. Test them in isolation first.

**Files:**
- Create: `src/stat_registry.py`
- Create: `tests/test_stat_registry.py`

**Step 1: Write failing tests**

Create `tests/test_stat_registry.py`:
```python
from src.stat_registry import _normalize_mod_text, _extract_value


class TestNormalizeModText:
    def test_replaces_integer(self):
        assert _normalize_mod_text("+82 to maximum Life") == "+# to maximum Life"

    def test_replaces_percentage(self):
        assert _normalize_mod_text("35% increased Fire Resistance") == "#% increased Fire Resistance"

    def test_replaces_range(self):
        assert _normalize_mod_text("Adds 15 to 25 Physical Damage to Attacks") == \
            "Adds # to # Physical Damage to Attacks"

    def test_no_numbers(self):
        assert _normalize_mod_text("Cannot be Frozen") == "Cannot be Frozen"

    def test_decimal(self):
        assert _normalize_mod_text("12.5% increased Cast Speed") == "#% increased Cast Speed"


class TestExtractValue:
    def test_integer(self):
        assert _extract_value("+82 to maximum Life") == 82.0

    def test_percentage(self):
        assert _extract_value("35% increased Fire Resistance") == 35.0

    def test_range_returns_first(self):
        # For "Adds 15 to 25 Damage", we use 15 (the minimum) as the filter floor
        assert _extract_value("Adds 15 to 25 Physical Damage to Attacks") == 15.0

    def test_no_number_returns_zero(self):
        assert _extract_value("Cannot be Frozen") == 0.0

    def test_decimal(self):
        assert _extract_value("12.5% increased Cast Speed") == 12.5
```

**Step 2: Run tests to verify they fail**

```bash
pytest tests/test_stat_registry.py -v
```
Expected: `ModuleNotFoundError: No module named 'src.stat_registry'`

**Step 3: Implement the two functions**

Create `src/stat_registry.py`:
```python
"""
Fetch and cache PoE trade stat IDs, and map POB mod text to stat IDs.

The PoE trade API exposes /api/trade/data/stats returning ~5000 entries like:
    {"id": "explicit.stat_3299347043", "text": "+# to maximum Life", "type": "explicit"}

We normalize POB mod text (replace numbers with #) and exact-match against
these entries to find the stat ID and the numeric value to filter on.
"""

import json
import re
from pathlib import Path
from typing import Optional

import requests

_CACHE_PATHS = {
    "1": Path.home() / ".cache" / "poe-planner" / "stats-v1.json",
    "2": Path.home() / ".cache" / "poe-planner" / "stats-v2.json",
}
_STATS_URLS = {
    "1": "https://www.pathofexile.com/api/trade/data/stats",
    "2": "https://www.pathofexile.com/api/trade2/data/stats",
}
_HEADERS = {"User-Agent": "poe-planner/1.0"}


def _normalize_mod_text(text: str) -> str:
    """Replace all numeric values (int or float) with '#'."""
    text = re.sub(r"\d+\.\d+", "#", text)
    text = re.sub(r"\d+", "#", text)
    return text.strip()


def _extract_value(text: str) -> float:
    """Extract the first numeric value from mod text (used as filter minimum)."""
    match = re.search(r"[\d]+\.?[\d]*", text)
    return float(match.group()) if match else 0.0


class StatRegistry:
    """Maps normalized POB mod text to PoE trade stat IDs."""

    def __init__(self, entries: list[dict]):
        # Build lookup: normalized_text -> stat_id
        self._lookup: dict[str, str] = {}
        for entry in entries:
            key = _normalize_mod_text(entry.get("text", ""))
            if key:
                self._lookup[key] = entry["id"]

    def lookup(self, mod_text: str) -> Optional[tuple[str, float]]:
        """Return (stat_id, value) for a mod, or None if not mappable."""
        value = _extract_value(mod_text)
        key = _normalize_mod_text(mod_text)
        stat_id = self._lookup.get(key)
        if stat_id:
            return (stat_id, value)
        return None


def fetch_stat_registry(version: str = "1") -> Optional["StatRegistry"]:
    """
    Fetch stats from the PoE trade API (with disk cache) and return a StatRegistry.
    Returns None and prints a warning on failure — callers should fall back gracefully.
    """
    cache_path = _CACHE_PATHS.get(version, _CACHE_PATHS["1"])
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    if cache_path.exists():
        try:
            entries = json.loads(cache_path.read_text())
            return StatRegistry(entries)
        except Exception:
            pass  # stale/corrupt cache — re-fetch below

    url = _STATS_URLS.get(version, _STATS_URLS["1"])
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        # Response shape: {"result": [{"label": "Explicit", "entries": [...]}]}
        entries: list[dict] = []
        for group in resp.json().get("result", []):
            entries.extend(group.get("entries", []))
        cache_path.write_text(json.dumps(entries))
        return StatRegistry(entries)
    except Exception as exc:
        print(f"[!] Could not fetch stat registry: {exc} — stat filters disabled.")
        return None
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/test_stat_registry.py -v
```
Expected: All 10 tests PASS.

**Step 5: Commit**

```bash
git add src/stat_registry.py tests/test_stat_registry.py
git commit -m "feat: add stat_registry with mod text normalization and value extraction"
```

---

### Task 3: Implement `StatRegistry.lookup` with registry tests

**Files:**
- Modify: `tests/test_stat_registry.py`

**Step 1: Add StatRegistry tests to existing test file**

Append to `tests/test_stat_registry.py`:
```python
from src.stat_registry import StatRegistry


class TestStatRegistry:
    def _make_registry(self):
        return StatRegistry([
            {"id": "explicit.stat_3299347043", "text": "+# to maximum Life"},
            {"id": "explicit.stat_2923486259", "text": "#% to Fire Resistance"},
            {"id": "explicit.stat_1111111111", "text": "Adds # to # Physical Damage to Attacks"},
        ])

    def test_lookup_hit_returns_stat_id_and_value(self):
        reg = self._make_registry()
        result = reg.lookup("+82 to maximum Life")
        assert result is not None
        stat_id, value = result
        assert stat_id == "explicit.stat_3299347043"
        assert value == 82.0

    def test_lookup_hit_percentage(self):
        reg = self._make_registry()
        result = reg.lookup("35% to Fire Resistance")
        assert result is not None
        assert result[0] == "explicit.stat_2923486259"
        assert result[1] == 35.0

    def test_lookup_range_returns_first_value(self):
        reg = self._make_registry()
        result = reg.lookup("Adds 15 to 25 Physical Damage to Attacks")
        assert result is not None
        assert result[0] == "explicit.stat_1111111111"
        assert result[1] == 15.0

    def test_lookup_miss_returns_none(self):
        reg = self._make_registry()
        assert reg.lookup("Cannot be Frozen") is None

    def test_lookup_unknown_mod_returns_none(self):
        reg = self._make_registry()
        assert reg.lookup("+50 to maximum Mana") is None
```

**Step 2: Run tests**

```bash
pytest tests/test_stat_registry.py -v
```
Expected: All 15 tests PASS (existing + new).

**Step 3: Commit**

```bash
git add tests/test_stat_registry.py
git commit -m "test: add StatRegistry lookup tests"
```

---

### Task 4: Implement `mod_priority.py`

**Files:**
- Create: `src/mod_priority.py`
- Create: `tests/test_mod_priority.py`

**Step 1: Write failing tests**

Create `tests/test_mod_priority.py`:
```python
from src.mod_priority import get_mod_category, rank_mods_for_slot


class TestGetModCategory:
    def test_life(self):
        assert get_mod_category("+82 to maximum Life") == "life_es"

    def test_energy_shield(self):
        assert get_mod_category("+150 to maximum Energy Shield") == "life_es"

    def test_resistance(self):
        assert get_mod_category("35% increased Fire Resistance") == "resist"

    def test_all_resistances(self):
        assert get_mod_category("+15% to all Elemental Resistances") == "resist"

    def test_physical_damage(self):
        assert get_mod_category("40% increased Physical Damage") == "damage"

    def test_added_damage(self):
        assert get_mod_category("Adds 15 to 25 Fire Damage to Attacks") == "damage"

    def test_spell_damage(self):
        assert get_mod_category("30% increased Spell Damage") == "damage"

    def test_crit(self):
        assert get_mod_category("25% increased Critical Strike Chance") == "crit"

    def test_attack_speed(self):
        assert get_mod_category("12% increased Attack Speed") == "attack_speed"

    def test_movement_speed(self):
        assert get_mod_category("30% increased Movement Speed") == "move_speed"

    def test_flask(self):
        assert get_mod_category("20% increased Flask Effect Duration") == "flask"

    def test_strength(self):
        assert get_mod_category("+30 to Strength") == "attribute"

    def test_dexterity(self):
        assert get_mod_category("+20 to Dexterity") == "attribute"

    def test_intelligence(self):
        assert get_mod_category("+25 to Intelligence") == "attribute"

    def test_unknown_returns_none(self):
        assert get_mod_category("Cannot be Frozen") is None


class TestRankModsForSlot:
    def test_boots_prioritises_movement_speed(self):
        mods = [
            "+82 to maximum Life",
            "30% increased Movement Speed",
            "35% increased Fire Resistance",
        ]
        ranked = rank_mods_for_slot(mods, "Boots")
        assert ranked[0] == "30% increased Movement Speed"

    def test_body_armour_prioritises_life(self):
        mods = [
            "40% increased Physical Damage",
            "+82 to maximum Life",
            "35% increased Fire Resistance",
        ]
        ranked = rank_mods_for_slot(mods, "Body Armour")
        assert ranked[0] == "+82 to maximum Life"

    def test_weapon_prioritises_damage(self):
        mods = [
            "+82 to maximum Life",
            "40% increased Physical Damage",
        ]
        ranked = rank_mods_for_slot(mods, "Weapon 1")
        assert ranked[0] == "40% increased Physical Damage"

    def test_unknown_slot_pushes_uncategorised_to_end(self):
        mods = ["+30 to Strength", "Cannot be Frozen"]
        ranked = rank_mods_for_slot(mods, "Body Armour")
        # "Cannot be Frozen" has no category → goes after "attribute"
        assert ranked[-1] == "Cannot be Frozen"
```

**Step 2: Run tests to verify they fail**

```bash
pytest tests/test_mod_priority.py -v
```
Expected: `ModuleNotFoundError: No module named 'src.mod_priority'`

**Step 3: Implement `mod_priority.py`**

Create `src/mod_priority.py`:
```python
"""
Slot-based mod priority heuristic for ranking rare item mods.

Mods are assigned to categories via keyword matching. Each slot has an
ordered priority list of categories. rank_mods_for_slot returns mods
sorted from highest to lowest priority for that slot.
"""

from typing import Optional

# Category → list of substrings that identify a mod as belonging to that category.
# Checked in order; first match wins.
_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "move_speed":   ["Movement Speed"],
    "life_es":      ["maximum Life", "maximum Energy Shield"],
    "resist":       ["Resistance"],
    "damage":       ["Physical Damage", "Adds", "Damage", "Spell Damage"],
    "crit":         ["Critical Strike"],
    "attack_speed": ["Attack Speed"],
    "flask":        ["Flask"],
    "block":        ["Block"],
    "attribute":    ["Strength", "Dexterity", "Intelligence"],
}

SLOT_MOD_PRIORITY: dict[str, list[str]] = {
    "Body Armour": ["life_es", "resist", "damage", "attribute"],
    "Helmet":      ["life_es", "resist", "damage", "attribute"],
    "Gloves":      ["life_es", "resist", "damage", "attribute"],
    "Boots":       ["move_speed", "life_es", "resist", "damage"],
    "Belt":        ["life_es", "resist", "flask", "damage"],
    "Amulet":      ["damage", "life_es", "resist", "attribute"],
    "Ring 1":      ["damage", "resist", "life_es", "attribute"],
    "Ring 2":      ["damage", "resist", "life_es", "attribute"],
    "Weapon 1":    ["damage", "crit", "attack_speed", "life_es"],
    "Weapon 2":    ["damage", "block", "life_es", "resist"],
}


def get_mod_category(mod_text: str) -> Optional[str]:
    """Return the priority category for a mod, or None if unrecognised."""
    for category, keywords in _CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in mod_text.lower():
                return category
    return None


def rank_mods_for_slot(mods: list[str], slot: str) -> list[str]:
    """
    Return mods sorted from highest to lowest priority for the given slot.
    Unrecognised mods sort after all categorised mods.
    """
    priority_list = SLOT_MOD_PRIORITY.get(slot, [])
    _UNRANKED = len(priority_list)

    def _score(mod: str) -> int:
        category = get_mod_category(mod)
        if category and category in priority_list:
            return priority_list.index(category)
        return _UNRANKED

    return sorted(mods, key=_score)
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/test_mod_priority.py -v
```
Expected: All 19 tests PASS.

**Step 5: Commit**

```bash
git add src/mod_priority.py tests/test_mod_priority.py
git commit -m "feat: add slot-based mod priority heuristic"
```

---

### Task 5: Create filter_strategies package and base protocol

**Files:**
- Create: `src/filter_strategies/__init__.py`
- Create: `src/filter_strategies/base.py`

**Step 1: Create the package**

Create `src/filter_strategies/__init__.py`:
```python
from .top_n_and import TopNAndStrategy


def get_strategy(name: str, top_n: int = 2):
    """
    Return a ModFilterStrategy instance for the given name, or None for 'none'.

    Supported strategies:
      'top-n-and'  — top N mods enabled, rest disabled, in a single AND group
      'none'       — no stat filters (base type only)
    """
    if name == "top-n-and":
        return TopNAndStrategy(top_n=top_n)
    return None
```

Create `src/filter_strategies/base.py`:
```python
from typing import Any, Protocol, TYPE_CHECKING

if TYPE_CHECKING:
    from ..pob_parser import ParsedItem
    from ..stat_registry import StatRegistry


class ModFilterStrategy(Protocol):
    """
    Interface for rare item mod filtering strategies.

    build_stat_filters returns a list of filter dicts ready to embed
    in the 'filters' array of a PoE trade API stats group, e.g.:
        {"id": "explicit.stat_xxx", "value": {"min": 82}, "disabled": False}
    """

    def build_stat_filters(
        self,
        item: "ParsedItem",
        registry: "StatRegistry",
    ) -> list[dict[str, Any]]: ...
```

**Step 2: Verify the package imports without error**

```bash
python -c "from src.filter_strategies import get_strategy; print('OK')"
```
Expected: `OK`  *(This will fail until Task 6 creates top_n_and.py — that's expected. Run this after Task 6.)*

**Step 3: Commit**

```bash
git add src/filter_strategies/__init__.py src/filter_strategies/base.py
git commit -m "feat: add ModFilterStrategy protocol and filter_strategies package"
```

---

### Task 6: Implement `TopNAndStrategy`

**Files:**
- Create: `src/filter_strategies/top_n_and.py`
- Create: `tests/test_filter_strategies.py`

**Step 1: Write failing tests**

Create `tests/test_filter_strategies.py`:
```python
from src.filter_strategies.top_n_and import TopNAndStrategy
from src.stat_registry import StatRegistry

# A minimal registry with 4 known mods
_ENTRIES = [
    {"id": "explicit.stat_life",      "text": "+# to maximum Life"},
    {"id": "explicit.stat_fire_res",  "text": "#% increased Fire Resistance"},
    {"id": "explicit.stat_cold_res",  "text": "#% increased Cold Resistance"},
    {"id": "explicit.stat_move",      "text": "#% increased Movement Speed"},
]


def _make_item(slot: str, mods: list[str]):
    """Build a minimal ParsedItem-like object for testing."""
    from src.pob_parser import ParsedItem
    return ParsedItem(
        rarity="RARE",
        name="Rare Item",
        base_type="Iron Boots",
        slot=slot,
        item_level=80,
        mods=mods,
    )


class TestTopNAndStrategy:
    def test_top_2_are_enabled(self):
        reg = StatRegistry(_ENTRIES)
        item = _make_item("Boots", [
            "30% increased Movement Speed",
            "+82 to maximum Life",
            "35% increased Fire Resistance",
        ])
        strategy = TopNAndStrategy(top_n=2)
        filters = strategy.build_stat_filters(item, reg)

        enabled = [f for f in filters if not f["disabled"]]
        disabled = [f for f in filters if f["disabled"]]
        assert len(enabled) == 2
        assert len(disabled) == 1

    def test_boots_movement_speed_is_first_enabled(self):
        reg = StatRegistry(_ENTRIES)
        item = _make_item("Boots", [
            "+82 to maximum Life",
            "30% increased Movement Speed",
            "35% increased Fire Resistance",
        ])
        strategy = TopNAndStrategy(top_n=2)
        filters = strategy.build_stat_filters(item, reg)

        enabled = [f for f in filters if not f["disabled"]]
        assert enabled[0]["id"] == "explicit.stat_move"

    def test_value_extracted_correctly(self):
        reg = StatRegistry(_ENTRIES)
        item = _make_item("Body Armour", ["+82 to maximum Life"])
        strategy = TopNAndStrategy(top_n=2)
        filters = strategy.build_stat_filters(item, reg)

        assert filters[0]["value"] == {"min": 82.0}

    def test_unmapped_mods_are_skipped(self):
        reg = StatRegistry(_ENTRIES)
        item = _make_item("Body Armour", [
            "+82 to maximum Life",
            "Cannot be Frozen",   # not in registry
        ])
        strategy = TopNAndStrategy(top_n=2)
        filters = strategy.build_stat_filters(item, reg)

        assert len(filters) == 1  # only life, frozen was dropped

    def test_top_n_1_enables_only_one(self):
        reg = StatRegistry(_ENTRIES)
        item = _make_item("Body Armour", [
            "+82 to maximum Life",
            "35% increased Fire Resistance",
            "35% increased Cold Resistance",
        ])
        strategy = TopNAndStrategy(top_n=1)
        filters = strategy.build_stat_filters(item, reg)

        enabled = [f for f in filters if not f["disabled"]]
        assert len(enabled) == 1

    def test_all_mods_disabled_when_top_n_zero(self):
        reg = StatRegistry(_ENTRIES)
        item = _make_item("Body Armour", ["+82 to maximum Life"])
        strategy = TopNAndStrategy(top_n=0)
        filters = strategy.build_stat_filters(item, reg)

        assert all(f["disabled"] for f in filters)

    def test_empty_mods_returns_empty_list(self):
        reg = StatRegistry(_ENTRIES)
        item = _make_item("Body Armour", [])
        strategy = TopNAndStrategy(top_n=2)
        filters = strategy.build_stat_filters(item, reg)
        assert filters == []
```

**Step 2: Run tests to verify they fail**

```bash
pytest tests/test_filter_strategies.py -v
```
Expected: `ModuleNotFoundError: No module named 'src.filter_strategies.top_n_and'`

**Step 3: Implement `TopNAndStrategy`**

Create `src/filter_strategies/top_n_and.py`:
```python
"""
TopNAndStrategy: top N mods enabled, rest disabled, in a single AND group.

The top N mods are chosen by slot-based priority (see mod_priority.py).
All filters are placed in one stats group of type "and" in the trade query.
"""

from typing import Any

from ..mod_priority import rank_mods_for_slot
from ..pob_parser import ParsedItem
from ..stat_registry import StatRegistry


class TopNAndStrategy:
    def __init__(self, top_n: int = 2):
        self.top_n = top_n

    def build_stat_filters(
        self, item: ParsedItem, registry: StatRegistry
    ) -> list[dict[str, Any]]:
        """
        Return filter dicts for all mappable mods on the item.
        The top_n highest-priority mods have disabled=False; the rest disabled=True.
        """
        ranked_mods = rank_mods_for_slot(item.mods, item.slot)
        filters = []
        enabled_count = 0

        for mod in ranked_mods:
            result = registry.lookup(mod)
            if result is None:
                continue  # mod not in trade stat registry — skip silently
            stat_id, value = result
            enabled = enabled_count < self.top_n
            if enabled:
                enabled_count += 1
            filters.append({
                "id": stat_id,
                "value": {"min": value},
                "disabled": not enabled,
            })

        return filters
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/test_filter_strategies.py -v
```
Expected: All 7 tests PASS.

**Step 5: Verify package imports**

```bash
python -c "from src.filter_strategies import get_strategy; print(get_strategy('top-n-and')); print(get_strategy('none'))"
```
Expected:
```
<src.filter_strategies.top_n_and.TopNAndStrategy object at 0x...>
None
```

**Step 6: Run full test suite**

```bash
pytest tests/ -v
```
Expected: All tests PASS.

**Step 7: Commit**

```bash
git add src/filter_strategies/top_n_and.py src/filter_strategies/__init__.py tests/test_filter_strategies.py
git commit -m "feat: implement TopNAndStrategy — top N mods enabled, rest disabled"
```

---

### Task 7: Update `trade_queries.py` to accept a strategy

**Files:**
- Modify: `src/trade_queries.py`
- Create: `tests/test_trade_queries.py`

**Step 1: Write failing tests**

Create `tests/test_trade_queries.py`:
```python
from src.trade_queries import generate_query
from src.stat_registry import StatRegistry
from src.filter_strategies.top_n_and import TopNAndStrategy
from src.pob_parser import ParsedItem


def _make_rare(slot="Body Armour", mods=None):
    return ParsedItem(
        rarity="RARE",
        name="Greed's Embrace",
        base_type="Vaal Regalia",
        slot=slot,
        item_level=85,
        mods=mods or ["+82 to maximum Life", "35% increased Fire Resistance"],
    )


def _make_unique():
    return ParsedItem(
        rarity="UNIQUE",
        name="Kaom's Heart",
        base_type="Glorious Plate",
        slot="Body Armour",
        item_level=85,
        mods=[],
    )


_REGISTRY = StatRegistry([
    {"id": "explicit.stat_life", "text": "+# to maximum Life"},
    {"id": "explicit.stat_fire", "text": "#% increased Fire Resistance"},
])


class TestGenerateQueryNoStrategy:
    def test_unique_query_uses_name(self):
        q = generate_query(_make_unique())
        assert q["query"]["name"] == "Kaom's Heart"

    def test_rare_query_uses_base_type(self):
        q = generate_query(_make_rare())
        assert q["query"]["type"] == "Vaal Regalia"

    def test_rare_query_has_empty_stats_without_strategy(self):
        q = generate_query(_make_rare())
        assert q["query"]["stats"] == [{"type": "and", "filters": []}]


class TestGenerateQueryWithStrategy:
    def test_rare_query_includes_stat_filters(self):
        strategy = TopNAndStrategy(top_n=2)
        q = generate_query(_make_rare(), strategy=strategy, registry=_REGISTRY)
        filters = q["query"]["stats"][0]["filters"]
        assert len(filters) == 2

    def test_unique_query_ignores_strategy(self):
        # Unique items are searched by name only — strategy must not add filters
        strategy = TopNAndStrategy(top_n=2)
        q = generate_query(_make_unique(), strategy=strategy, registry=_REGISTRY)
        assert q["query"]["stats"] == [{"type": "and", "filters": []}]

    def test_top_mod_is_enabled(self):
        strategy = TopNAndStrategy(top_n=1)
        q = generate_query(_make_rare(), strategy=strategy, registry=_REGISTRY)
        filters = q["query"]["stats"][0]["filters"]
        enabled = [f for f in filters if not f["disabled"]]
        assert len(enabled) == 1

    def test_strategy_none_produces_empty_filters(self):
        # Passing strategy=None is equivalent to --filter-strategy none
        q = generate_query(_make_rare(), strategy=None, registry=_REGISTRY)
        assert q["query"]["stats"] == [{"type": "and", "filters": []}]
```

**Step 2: Run tests to verify they fail**

```bash
pytest tests/test_trade_queries.py -v
```
Expected: Several FAIL — `generate_query` doesn't yet accept `strategy`/`registry`.

**Step 3: Update `trade_queries.py`**

Replace the full content of `src/trade_queries.py`:
```python
"""
Generate PoE trade API search query payloads for build items.

- Unique items: searched by exact name (no stat filters)
- Rare/other items: searched by base type + optional stat filters via strategy
"""

from typing import Any, Dict, Optional

from .pob_parser import ParsedItem


def generate_query(
    item: ParsedItem,
    strategy=None,
    registry=None,
) -> Dict[str, Any]:
    """
    Return a PoE trade API POST body for the given item.

    strategy: a ModFilterStrategy instance, or None to skip stat filters
    registry: a StatRegistry instance, required when strategy is not None
    """
    if item.is_unique:
        return {
            "query": {
                "status": {"option": "any"},
                "name": item.name,
                "stats": [{"type": "and", "filters": []}],
            },
            "sort": {"price": "asc"},
        }

    stat_filters: list[dict] = []
    if strategy is not None and registry is not None:
        stat_filters = strategy.build_stat_filters(item, registry)

    return {
        "query": {
            "status": {"option": "any"},
            "type": item.base_type,
            "stats": [{"type": "and", "filters": stat_filters}],
        },
        "sort": {"price": "asc"},
    }
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/ -v
```
Expected: All tests PASS.

**Step 5: Commit**

```bash
git add src/trade_queries.py tests/test_trade_queries.py
git commit -m "feat: trade_queries accepts optional ModFilterStrategy for rare item stat filters"
```

---

### Task 8: Wire everything into `main.py`

**Files:**
- Modify: `main.py`

**Step 1: Read the current `main.py` to understand what changes**

The key section to update is where `items_and_queries` is built (line 85) and where args are parsed (lines 24–42). We need to:
1. Add `--filter-strategy` and `--filter-top-n` args
2. Instantiate the registry and strategy before the query loop
3. Pass `strategy` and `registry` into `generate_query`

**Step 2: Update `main.py`**

Replace the full content of `main.py`:
```python
#!/usr/bin/env python3
"""
poe-planner: Generate a Better Trading import string from a pobb.in build.

Usage:
  python main.py <pobb.in URL> [--league LEAGUE] [--version 1|2] [--no-api]
                 [--filter-strategy STRATEGY] [--filter-top-n N]

Examples:
  python main.py https://pobb.in/mmbI9FaEzjsi --league Standard
  python main.py https://pobb.in/mmbI9FaEzjsi --league "Settlers of Kalguur"
  python main.py https://pobb.in/mmbI9FaEzjsi --no-api   # print trade URLs only
  python main.py https://pobb.in/mmbI9FaEzjsi --filter-strategy none  # no stat filters
  python main.py https://pobb.in/mmbI9FaEzjsi --filter-top-n 3        # top 3 enabled
"""

import argparse
import sys

from src.better_trading import generate_import_string
from src.filter_strategies import get_strategy
from src.pob_parser import fetch_build
from src.poe_trade import _item_key, create_searches
from src.stat_registry import fetch_stat_registry
from src.trade_queries import generate_query


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a Better Trading import string from a pobb.in build.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("build_url", help="pobb.in share URL, e.g. https://pobb.in/mmbI9FaEzjsi")
    parser.add_argument("--league", default="Standard", help="PoE league (default: Standard)")
    parser.add_argument(
        "--version",
        default="1",
        choices=["1", "2"],
        help="PoE game version — 1 or 2 (default: 1)",
    )
    parser.add_argument(
        "--no-api",
        action="store_true",
        help="Skip PoE trade API calls and just print trade search URLs",
    )
    parser.add_argument(
        "--filter-strategy",
        default="top-n-and",
        choices=["top-n-and", "none"],
        help="Stat filter strategy for rare items (default: top-n-and)",
    )
    parser.add_argument(
        "--filter-top-n",
        type=int,
        default=2,
        help="Number of mods to pre-enable in the trade search (default: 2)",
    )
    args = parser.parse_args()

    # ── 1. Fetch & parse the build ─────────────────────────────────────────
    print(f"Fetching build: {args.build_url}")
    try:
        build = fetch_build(args.build_url)
    except Exception as exc:
        print(f"Error fetching build: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"  Class      : {build.class_name} / {build.ascendancy or '(no ascendancy)'}")
    print(f"  Level      : {build.level}")
    print(f"  Items found: {len(build.items)}")
    print()

    if not build.items:
        print("No equipped items found in the build.")
        sys.exit(0)

    for item in build.items:
        rarity_tag = "[UNIQUE]" if item.is_unique else "[RARE  ]" if item.is_rare else "[OTHER ]"
        print(f"  {rarity_tag} {item.display_title}")
    print()

    # ── 2. --no-api: just print trade search URLs ─────────────────────────
    if args.no_api:
        base = (
            "https://www.pathofexile.com/trade2/search"
            if args.version == "2"
            else "https://www.pathofexile.com/trade/search"
        )
        print("Trade search URLs (open each to create a saved search):")
        for item in build.items:
            if item.is_unique:
                url = f"{base}/{args.league}?q={{\"query\":{{\"name\":\"{item.name}\"}}}}"
            else:
                url = f"{base}/{args.league}?q={{\"query\":{{\"type\":\"{item.base_type}\"}}}}"
            print(f"  {item.display_title}")
            print(f"    {url}")
        return

    # ── 3. Resolve filter strategy ─────────────────────────────────────────
    strategy = get_strategy(args.filter_strategy, top_n=args.filter_top_n)
    registry = None

    if strategy is not None:
        print(f"Loading stat registry (filter-strategy: {args.filter_strategy}, top-n: {args.filter_top_n})...")
        registry = fetch_stat_registry(args.version)
        if registry is None:
            print("  [!] Falling back to no stat filters.")
            strategy = None
        else:
            print("  Stat registry loaded.")
        print()

    # ── 4. Create saved searches via the PoE trade API ────────────────────
    print(f"Creating trade searches (league: {args.league}, PoE {args.version})...")
    items_and_queries = [
        (item, generate_query(item, strategy=strategy, registry=registry))
        for item in build.items
    ]

    slugs_map = create_searches(items_and_queries, args.league, args.version)

    items_and_slugs = [
        (item, slugs_map.get(_item_key(item)))
        for item in build.items
    ]

    successful = sum(1 for _, slug in items_and_slugs if slug)
    print(f"\n{successful}/{len(build.items)} searches created successfully.")

    if successful == 0:
        print(
            "\nNo searches could be created. The PoE trade API may be rate-limiting you\n"
            "or the league name may be incorrect. Try --no-api to print trade URLs.",
            file=sys.stderr,
        )
        sys.exit(1)

    # ── 5. Generate the Better Trading import string ──────────────────────
    import_string = generate_import_string(build, items_and_slugs, args.version)

    print()
    print("=" * 64)
    print("Better Trading Import String")
    print("=" * 64)
    print(import_string)
    print("=" * 64)
    print()
    print("To import in Better Trading:")
    print("  Open trade.pathofexile.com → Better Trading icon")
    print("  → Bookmarks → ⋮ menu → Import folder → paste the string above")


if __name__ == "__main__":
    main()
```

**Step 3: Run the full test suite**

```bash
pytest tests/ -v
```
Expected: All tests PASS.

**Step 4: Smoke test with --no-api (no network calls to trade API)**

```bash
python main.py https://pobb.in/mmbI9FaEzjsi --no-api
```
Expected: Build fetches, items print, trade URLs printed. No errors.

**Step 5: Smoke test `--filter-strategy none`**

```bash
python main.py https://pobb.in/mmbI9FaEzjsi --no-api --filter-strategy none
```
Expected: Same output — `--no-api` skips stat registry entirely, no errors.

**Step 6: Commit**

```bash
git add main.py
git commit -m "feat: wire stat filter strategy into CLI with --filter-strategy and --filter-top-n flags"
```

---

### Task 9: Update CLAUDE.md

**Files:**
- Modify: `CLAUDE.md`

**Step 1: Update the Known Limitations section**

In `CLAUDE.md`, find the `## Known Limitations / Next Steps` section and update the first bullet:

**Before:**
```markdown
- **Rare items** are searched by base type only (e.g. "Vaal Regalia") — no stat filters yet. Future work: map POB mod text → PoE trade stat IDs via `/api/trade/data/stats`
```

**After:**
```markdown
- **Rare items** are searched by base type + slot-prioritised stat filters. Top 2 mods are pre-enabled; the rest appear as disabled checkboxes. Use `--filter-strategy none` to revert to base-type-only. Future: `sum-weighted` strategy, tier matching via poedb.tw.
```

**Step 2: Add new CLI flags to the How to Run section**

After the existing examples, add:
```markdown
# Control stat filters on rare items
python main.py https://pobb.in/<id> --league Standard --filter-strategy none
python main.py https://pobb.in/<id> --league Standard --filter-top-n 3
```

**Step 3: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: update CLAUDE.md to reflect stat filter feature"
```
