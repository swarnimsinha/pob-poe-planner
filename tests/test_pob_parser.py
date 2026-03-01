"""Tests for pob_parser._parse_item_text."""

from src.pob_parser import _parse_item_text


class TestParseItemText:
    def test_implicits_capital_I_collects_mods(self):
        # POB XML uses "Implicits:" with a capital I — mods must still be collected.
        text = (
            "Rarity: RARE\n"
            "Archdemon Crown\n"
            "Prophet Crown\n"
            "Item Level: 84\n"
            "Implicits: 0\n"
            "+75 to maximum Life\n"
            "33% increased Burning Damage\n"
        )
        item = _parse_item_text(text)
        assert item is not None
        assert "+75 to maximum Life" in item.mods
        assert "33% increased Burning Damage" in item.mods

    def test_implicits_lowercase_still_works(self):
        # The original lowercase form should still be accepted.
        text = (
            "Rarity: RARE\n"
            "Rare Name\n"
            "Vaal Regalia\n"
            "Item Level: 85\n"
            "implicits: 0\n"
            "+82 to maximum Life\n"
        )
        item = _parse_item_text(text)
        assert item is not None
        assert "+82 to maximum Life" in item.mods

    def test_implicits_skips_implicit_lines(self):
        # With Implicits: 2, the first 2 lines after the marker are implicit mods and
        # should NOT appear in item.mods.
        text = (
            "Rarity: RARE\n"
            "Rare Name\n"
            "Vaal Regalia\n"
            "Item Level: 85\n"
            "Implicits: 2\n"
            "implicit mod one\n"
            "implicit mod two\n"
            "+82 to maximum Life\n"
        )
        item = _parse_item_text(text)
        assert item is not None
        assert "implicit mod one" not in item.mods
        assert "implicit mod two" not in item.mods
        assert "+82 to maximum Life" in item.mods
