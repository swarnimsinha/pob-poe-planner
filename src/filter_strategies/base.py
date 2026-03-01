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
