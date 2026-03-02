# poe-planner

Paste a [pobb.in](https://pobb.in) build URL, get a [Better Trading](https://github.com/exile-center/better-trading) import string — a ready-made folder of trade searches for every item in the build.

## What it does

1. Fetches the build from pobb.in and extracts the equipped gear
2. For each item, creates a trade search on pathofexile.com:
   - **Unique items** — searched by name
   - **Rare items** — searched by base type with stat filters added as disabled checkboxes (enable the ones you care about)
3. Outputs a single string you paste into Better Trading to get a folder pre-loaded with all the searches

## Requirements

```bash
pip install requests
```

Python 3.10+.

## Usage

```bash
# Full mode — creates real saved searches on pathofexile.com
python3 main.py https://pobb.in/mmbI9FaEzjsi --league Standard

# Show which mods were matched to trade stat filters
python3 main.py https://pobb.in/mmbI9FaEzjsi --league Standard --verbose

# Dry-run — just prints trade URLs, no API calls
python3 main.py https://pobb.in/mmbI9FaEzjsi --no-api

# PoE 2 build
python3 main.py https://pobb.in/<id> --league Standard --version 2

# Stat filter options
python3 main.py https://pobb.in/<id> --league Standard --filter-strategy none   # base type only
python3 main.py https://pobb.in/<id> --league Standard --filter-top-n 2         # pre-enable top 2 mods
```

## Example

Running against [pobb.in/mmbI9FaEzjsi](https://pobb.in/mmbI9FaEzjsi) (Marauder, Lv20):

```
$ python3 main.py https://pobb.in/mmbI9FaEzjsi --league Standard --verbose

Fetching build: https://pobb.in/mmbI9FaEzjsi
  Class      : Marauder / (no ascendancy)
  Level      : 20
  Items found: 10

  [RARE  ] Stygian Vise [Belt]
  [RARE  ] Void Sceptre [Main Hand]
  [RARE  ] Turquoise Amulet [Amulet]
  [RARE  ] Archdemon Crown [Helm]
  [RARE  ] Ezomyte Tower Shield [Off Hand]
  [UNIQUE] Cloak of Flame [Body Armour]
  [RARE  ] Vaal Gauntlets [Gloves]
  [UNIQUE] Annihilation's Approach [Boots]
  [RARE  ] Cogwork Ring [Ring 1]
  [UNIQUE] Kalandra's Touch [Ring 2]

Mod match report:
  [Rare] Stygian Vise [Belt]
    +158 to maximum Life                               → explicit.stat_3299347043 ✓
    8% increased maximum Life                          → explicit.stat_983749596 ✓
    Regenerate 130.5 Life per second                   → explicit.stat_3325883026 ✓
    14% increased Life Recovery rate                   → explicit.stat_3240073117 ✓
    +(21-25) to Dexterity and Intelligence             → explicit.stat_2300185227 ✓
    5/5 matched
  [Rare] Archdemon Crown [Helm]
    +(56-70) to maximum Life                           → explicit.stat_3299347043 ✓
    35% increased Burning Damage                       → explicit.stat_1175385867 ✓
    35% increased Mine Damage                          → explicit.stat_2137912951 ✓
    (8-10)% increased Area of Effect                   → explicit.stat_280731498 ✓
    7/7 matched
  ...

Creating trade searches (league: Standard, PoE 1)...
  [1/10] Stygian Vise [Belt] ... OK
  [2/10] Void Sceptre [Main Hand] ... OK
  ...
  10/10 searches created successfully.

================================================================
Better Trading Import String
================================================================
3:eyJpY24iOiJtYXJhdWRlci1...
================================================================
```

Paste the `3:...` string into Better Trading:

> **trade.pathofexile.com** → Better Trading icon → Bookmarks → ⋮ → Import folder

You get a folder with one trade search per item. Rare items have their mods listed as unchecked filters — tick the ones you want to narrow results.

## How stat filters work

For rare items the tool fetches stat IDs from the PoE trade API (`/api/trade/data/stats`) and maps each mod on the item to its stat ID. By default all filters are added as **disabled** (unchecked) so you can choose which ones matter for your search. Use `--filter-top-n 2` to pre-enable the top 2 mods by slot priority.

The stat registry is cached locally at `~/.cache/poe-planner/stats-v1.json` and refreshed once a week.

## Project structure

```
main.py                  — CLI entry point
src/
  pob_parser.py          — fetch + decode pobb.in builds
  trade_queries.py       — build trade API query JSON per item
  poe_trade.py           — POST to trade API, collect search slugs
  better_trading.py      — assemble the Better Trading import string
  stat_registry.py       — fetch/cache trade stat IDs, map mod text → stat ID
  mod_priority.py        — slot-based mod priority heuristic
  filter_strategies/     — pluggable stat filter strategies
```
