from src.mod_priority import get_mod_category, rank_mods_for_slot


class TestGetModCategory:
    def test_life(self):
        assert get_mod_category("+82 to maximum Life") == "life_es"

    def test_energy_shield(self):
        assert get_mod_category("+150 to maximum Energy Shield") == "life_es"

    def test_resistance(self):
        assert get_mod_category("35% increased Fire Resistance") == "resist"

    def test_all_resistances(self):
        assert get_mod_category("+15% to all Elemental Resistances") == "resist"

    def test_physical_damage(self):
        assert get_mod_category("40% increased Physical Damage") == "damage"

    def test_added_damage(self):
        assert get_mod_category("Adds 15 to 25 Fire Damage to Attacks") == "damage"

    def test_spell_damage(self):
        assert get_mod_category("30% increased Spell Damage") == "damage"

    def test_crit(self):
        assert get_mod_category("25% increased Critical Strike Chance") == "crit"

    def test_attack_speed(self):
        assert get_mod_category("12% increased Attack Speed") == "attack_speed"

    def test_movement_speed(self):
        assert get_mod_category("30% increased Movement Speed") == "move_speed"

    def test_flask(self):
        assert get_mod_category("20% increased Flask Effect Duration") == "flask"

    def test_strength(self):
        assert get_mod_category("+30 to Strength") == "attribute"

    def test_dexterity(self):
        assert get_mod_category("+20 to Dexterity") == "attribute"

    def test_intelligence(self):
        assert get_mod_category("+25 to Intelligence") == "attribute"

    def test_unknown_returns_none(self):
        assert get_mod_category("Cannot be Frozen") is None


class TestRankModsForSlot:
    def test_boots_prioritises_movement_speed(self):
        mods = [
            "+82 to maximum Life",
            "30% increased Movement Speed",
            "35% increased Fire Resistance",
        ]
        ranked = rank_mods_for_slot(mods, "Boots")
        assert ranked[0] == "30% increased Movement Speed"

    def test_body_armour_prioritises_life(self):
        mods = [
            "40% increased Physical Damage",
            "+82 to maximum Life",
            "35% increased Fire Resistance",
        ]
        ranked = rank_mods_for_slot(mods, "Body Armour")
        assert ranked[0] == "+82 to maximum Life"

    def test_weapon_prioritises_damage(self):
        mods = [
            "+82 to maximum Life",
            "40% increased Physical Damage",
        ]
        ranked = rank_mods_for_slot(mods, "Weapon 1")
        assert ranked[0] == "40% increased Physical Damage"

    def test_unknown_slot_pushes_uncategorised_to_end(self):
        mods = ["+30 to Strength", "Cannot be Frozen"]
        ranked = rank_mods_for_slot(mods, "Body Armour")
        # "Cannot be Frozen" has no category → goes after "attribute"
        assert ranked[-1] == "Cannot be Frozen"
