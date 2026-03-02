# poe-planner — Project Context

## What This Is
A Python CLI tool that takes a **pobb.in build URL** and generates a **Better Trading import string** — a folder pre-loaded with trade searches for every item in the build.

**Better Trading** is a browser extension for the official Path of Exile trade site:
https://github.com/exile-center/better-trading

## How to Run

```bash
# Full mode — creates real saved searches on pathofexile.com
python3 main.py https://pobb.in/mmbI9FaEzjsi --league Standard

# Show mod-by-mod stat filter match report for rare items
python3 main.py https://pobb.in/mmbI9FaEzjsi --league Standard --verbose

# Dry-run — just prints trade URLs (no API calls, no rate limiting)
python3 main.py https://pobb.in/mmbI9FaEzjsi --no-api

# PoE 2 build
python3 main.py https://pobb.in/<id> --league "Standard" --version 2

# Control stat filters on rare items
python3 main.py https://pobb.in/<id> --league Standard --filter-strategy none
python3 main.py https://pobb.in/<id> --league Standard --filter-top-n 3
```

**Output:** a `3:BASE64...` string the user pastes into Better Trading:
> trade.pathofexile.com → Better Trading icon → Bookmarks → ⋮ → Import folder

## File Structure

```
poe_planner/
├── CLAUDE.md               ← you are here
├── main.py                 ← CLI entry point; _build_argument_parser() is standalone for tests
├── requirements.txt        ← only needs `requests`
├── tests/
│   ├── test_pob_parser.py
│   ├── test_stat_registry.py
│   ├── test_filter_strategies.py
│   ├── test_trade_queries.py
│   └── test_main.py
└── src/
    ├── pob_parser.py       ← fetch + parse pobb.in builds
    ├── trade_queries.py    ← build PoE trade API query JSON per item
    ├── poe_trade.py        ← POST to trade API, collect search slugs
    ├── better_trading.py   ← assemble the v3 import string
    ├── stat_registry.py    ← fetch/cache trade stat IDs; map POB mod text → stat ID
    ├── mod_priority.py     ← slot-based heuristic for ranking rare item mods
    └── filter_strategies/
        ├── base.py         ← ModFilterStrategy Protocol
        └── top_n_and.py    ← TopNAndStrategy: top-N enabled, rest disabled
```

## Architecture & Key Decisions

### 1. pobb.in fetch (`src/pob_parser.py`)
- Endpoint: `GET https://pobb.in/{id}/raw` — returns a raw POB share code
- Encoding: **base64url** (`-`→`+`, `_`→`/`) + **zlib** compressed XML
- Must send a `User-Agent` header (pobb.in requirement)

### 2. POB XML parsing (`src/pob_parser.py`)
- `<Build className="..." ascendClassName="..." level="...">` — note: POB stores the literal string `"None"` when no ascendancy is selected; we normalise this to `""`
- Items live in `<Items activeItemSet="N">` with multiple `<ItemSet id="N">` children (one per progression stage)
- **Best item set selection**: score every `<ItemSet>` by `uniques×3 + rares×1`, pick the highest score so we target endgame gear even when `activeItemSet` points at a leveling stage
- POB slot name for the helmet is **`"Helmet"`** (not `"Helm"`)
- Item text format inside `<Item>`: multi-line, starts with `Rarity: UNIQUE/RARE/MAGIC/NORMAL`, then name line, then base-type line (for UNIQUE/RARE/MAGIC), followed by properties and mods; variant/tag markers like `{variant:1}`, `{crafted}`, `{range:0.5}` are stripped
- **`Implicits:` uses a capital I** in POB XML — the parser must use `line.lower().startswith("implicits:")` to detect it
- Mods after `Implicits: N` may include POB build-guide notes (lines starting with `^`) — these fail stat lookup silently, which is correct behaviour

### 3. Stat registry (`src/stat_registry.py`)
- Fetches `GET /api/trade/data/stats` → list of `{id, text, type}` entries; only `explicit` type indexed
- Cached at `~/.cache/poe-planner/stats-v{version}.json` with 7-day TTL
- `_normalize_mod_text`: collapses parenthetical ranges `(35-45)` or `(1.5-2.0)` → low end first, then replaces all numbers with `#`
- `StatRegistry.lookup` is case-insensitive (both stored keys and query are lowercased after normalization)

### 4. Trade queries (`src/trade_queries.py`)
- **Unique items**: search by `name` (exact unique item name)
- **Rare / other**: search by `type` (base item type) + optional stat filters from strategy

### 5. PoE Trade API (`src/poe_trade.py`)
- `POST https://www.pathofexile.com/api/trade/search/{league}` → `{"id": "SLUG"}`
- No authentication required
- Rate limit: ~5 req / 5 s → use **1.2 s delay** between calls
- On 429: honour `Retry-After` header; fall back to `[10, 30, 60]` s backoff; max 3 retries

### 6. Better Trading v3 import format (`src/better_trading.py`)
```
3:<base64(JSON)>
```
JSON payload (`ExportedFolderStructV3`):
```json
{
  "icn": "marauder-chieftain",
  "tit": "Folder title",
  "ver": "1",
  "trs": [
    {"tit": "Item name [Slot]", "loc": "1:search:SLUG"}
  ]
}
```
- `icn`: kebab-case ascendancy icon (e.g. `marauder-chieftain`, `witch-necromancer`)
- `ver`: `"1"` = PoE 1, `"2"` = PoE 2
- `loc` format: `{version}:search:{search_id}`
- Encoding: standard `base64.b64encode` of UTF-8 JSON (not URL-safe base64)

## Known Limitations / Next Steps
- **Rare items** are searched by base type + all stat filters added as disabled checkboxes (default `--filter-top-n 0`). Use `--filter-top-n N` to pre-enable top N mods. Use `--filter-strategy none` to revert to base-type-only. Future: `sum-weighted` strategy, tier matching via poedb.tw.
- **Stat registry** only indexes `explicit` stat types. `crafted` and `enchant` mods will not match (silently skipped). Future: expand indexed types.
- **Rate limiting** from the PoE trade API can cause some items to be skipped on large builds; the tool retries but may still fail the last few items
- Ascendancy icons for PoE 2 may not all be correct (PoE 2 icon names not fully verified against Better Trading source)
- No flask searches are generated (by design — flasks aren't worth trading individually in most builds)
- `--verbose` has no effect with `--no-api` (no-api exits before the stat registry is loaded)
