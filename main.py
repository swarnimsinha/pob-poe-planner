#!/usr/bin/env python3
"""
poe-planner: Generate a Better Trading import string from a pobb.in build.

Usage:
  python main.py <pobb.in URL> [--league LEAGUE] [--version 1|2] [--no-api]
                 [--filter-strategy STRATEGY] [--filter-top-n N] [--verbose]

Examples:
  python main.py https://pobb.in/mmbI9FaEzjsi --league Standard
  python main.py https://pobb.in/mmbI9FaEzjsi --league "Settlers of Kalguur"
  python main.py https://pobb.in/mmbI9FaEzjsi --no-api   # print trade URLs only
  python main.py https://pobb.in/mmbI9FaEzjsi --filter-strategy none  # no stat filters
  python main.py https://pobb.in/mmbI9FaEzjsi --filter-top-n 3        # top 3 enabled
  python main.py https://pobb.in/mmbI9FaEzjsi --league Standard --verbose  # show mod match report
"""

import argparse
import sys

from src.better_trading import generate_import_string
from src.filter_strategies import get_strategy
from src.mod_priority import rank_mods_for_slot
from src.pob_parser import fetch_build
from src.poe_trade import _item_key, create_searches
from src.stat_registry import fetch_stat_registry
from src.trade_queries import generate_query


def _build_argument_parser() -> argparse.ArgumentParser:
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
        default=0,
        help="Number of mods to pre-enable in the trade search (default: 0 = all disabled)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print mod-by-mod match report for rare items after loading the stat registry",
    )
    return parser


def main() -> None:
    args = _build_argument_parser().parse_args()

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

    # ── 3b. Verbose mod-match report ───────────────────────────────────────
    if args.verbose and registry is None:
        print("[verbose] Mod match report skipped: stat registry not available "
              "(use --filter-strategy top-n-and to enable it).")
        print()

    if args.verbose and registry is not None:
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
