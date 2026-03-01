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
