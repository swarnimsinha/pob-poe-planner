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
