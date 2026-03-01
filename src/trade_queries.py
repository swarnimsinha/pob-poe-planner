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
