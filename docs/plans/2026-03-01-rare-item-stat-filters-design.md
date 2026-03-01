# Rare Item Stat Filters — Design

**Date:** 2026-03-01
**Status:** Approved

## Problem

Rare item trade searches currently only filter by base type (e.g. "Vaal Regalia"). This produces thousands of results with no signal about which items match the actual build requirements. We want to add stat filters so searches are pre-loaded with the mods from the POB item.

## Goals

- Add stat filters for rare items using mod data from the POB XML
- Pre-select the top 2 most important mods (by slot-based priority) as active filters
- Include all remaining mods as unchecked (disabled) filters the user can toggle in the trade UI
- Structure the implementation so the filtering strategy is swappable via a CLI flag

## Non-Goals

- Flask, jewel, or gem searches
- Tier matching via poedb.tw (deferred; direct POB values are good enough for v1)
- Changing unique item search behaviour

---

## Architecture

### New files

```
src/
├── stat_registry.py         ← fetches & caches /api/trade/data/stats
├── mod_priority.py          ← mod value parser + slot-based priority heuristic
└── filter_strategies/
    ├── __init__.py
    ├── base.py              ← ModFilterStrategy protocol
    └── top_n_and.py         ← Approach A: top N enabled, rest disabled
```

### Changed files

- `src/trade_queries.py` — accepts an optional `strategy: ModFilterStrategy` parameter; passes stat filters into the query payload
- `main.py` — new `--filter-strategy` and `--filter-top-n` CLI flags; instantiates the chosen strategy and passes it through

### Strategy pattern

```python
# src/filter_strategies/base.py
class ModFilterStrategy(Protocol):
    def build_stat_filters(
        self, item: ParsedItem, registry: StatRegistry
    ) -> list[dict]: ...
```

Each strategy returns a list of filter dicts ready to embed in the trade query `stats` array. Adding a new strategy (e.g. `sum-weighted`) requires one new file and one entry in a registry dict — nothing else changes.

---

## Stat ID Mapping (`stat_registry.py`)

The PoE trade API exposes `/api/trade/data/stats` returning ~5000 entries:
```json
{"id": "explicit.stat_3299347043", "text": "# to maximum Life", "type": "explicit"}
```

Mapping process:
1. Strip numeric values from POB mod text: `+82 to maximum Life` → `# to maximum Life`
2. Exact-match against stat text entries
3. Fuzzy fallback for minor wording differences

Cache location: `~/.cache/poe-planner/stats.json` — fetched once, reused across runs.

---

## Slot-Based Priority Heuristic (`mod_priority.py`)

Each slot has an ordered list of mod categories. Mods are scored by their category's rank in the list; ties broken by position in the item text.

```python
SLOT_MOD_PRIORITY = {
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
```

Category detection is keyword-based:

| Category       | Keyword matches                                           |
|----------------|-----------------------------------------------------------|
| `life_es`      | "maximum Life", "maximum Energy Shield"                   |
| `resist`       | "Resistance"                                              |
| `damage`       | "increased Physical Damage", "adds … Damage", "Spell Damage" |
| `crit`         | "Critical Strike"                                         |
| `attack_speed` | "Attack Speed"                                            |
| `move_speed`   | "Movement Speed"                                          |
| `flask`        | "Flask"                                                   |
| `attribute`    | "Strength", "Dexterity", "Intelligence"                   |

---

## TopNAndStrategy (`filter_strategies/top_n_and.py`)

- Scores all mapped mods using the slot-based heuristic
- Top `N` mods (default 2) → `"disabled": false`
- Remaining mods → `"disabled": true`
- All filters placed in a single `"type": "and"` stats group

Resulting query fragment:
```json
"stats": [{
  "type": "and",
  "filters": [
    {"id": "explicit.stat_3299347043", "value": {"min": 82}, "disabled": false},
    {"id": "explicit.stat_2923486259", "value": {"min": 35}, "disabled": false},
    {"id": "explicit.stat_1671376347", "value": {"min": 28}, "disabled": true}
  ]
}]
```

---

## CLI Changes

```
--filter-strategy   top-n-and (default) | none
--filter-top-n      2 (default; number of mods to pre-enable)
```

`--filter-strategy none` preserves today's base-type-only behaviour.

---

## Error Handling

| Failure                          | Behaviour                                              |
|----------------------------------|--------------------------------------------------------|
| Stat registry fetch fails        | Warn once, fall back to `none` strategy for entire run |
| Individual mod can't be mapped   | Skip silently; item still gets other mapped mods       |
| All mods fail to map             | Item falls back to base-type search (today's behaviour)|

No hard failures introduced — stat filter layer degrades gracefully.

---

## Future Work

- `sum-weighted` strategy (Approach D/E from brainstorm) — drop-in replacement via `--filter-strategy sum-weighted`
- Tier matching via poedb.tw for more lenient value thresholds
- Configurable per-slot top-N via config file
