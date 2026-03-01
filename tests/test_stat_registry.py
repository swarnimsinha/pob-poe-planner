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

    def test_collapses_parenthetical_range(self):
        # "(35-45)" should collapse to "35" before number replacement
        assert _normalize_mod_text("+(35-45) to maximum Life") == "+# to maximum Life"

    def test_collapses_parenthetical_range_at_start(self):
        assert _normalize_mod_text("(10-15)% increased Attack Speed") == "#% increased Attack Speed"

    def test_collapses_float_parenthetical_range(self):
        assert _normalize_mod_text("(0.2-0.4)% of Physical Attack Damage Leeched") == "#% of Physical Attack Damage Leeched"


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

    def test_extract_value_parenthetical_range(self):
        # _extract_value should return the low end (first number in the string)
        assert _extract_value("+(35-45) to maximum Life") == 35.0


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

    def test_lookup_parenthetical_range_mod(self):
        # POB stores rolled values as ranges like "+(35-45)"; should still match trade API text
        reg = self._make_registry()
        result = reg.lookup("+(35-45) to maximum Life")
        assert result is not None
        stat_id, value = result
        assert stat_id == "explicit.stat_3299347043"
        assert value == 35.0  # low end of the range

    def test_lookup_case_insensitive_query(self):
        # Registry has "+# to maximum Life"; query with lowercase should still match
        reg = self._make_registry()
        result = reg.lookup("+82 to maximum life")  # lowercase 'life'
        assert result is not None
        assert result[0] == "explicit.stat_3299347043"

    def test_lookup_case_insensitive_registry(self):
        # Registry entry with different case should be found by a normalised query
        reg = StatRegistry([{"id": "explicit.stat_test", "text": "+# To Maximum Life"}])
        result = reg.lookup("+50 to maximum life")
        assert result is not None
        assert result[0] == "explicit.stat_test"
