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
