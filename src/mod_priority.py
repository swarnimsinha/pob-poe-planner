"""
Slot-based mod priority heuristic for ranking rare item mods.

Mods are assigned to categories via keyword matching. Each slot has an
ordered priority list of categories. rank_mods_for_slot returns mods
sorted from highest to lowest priority for that slot.
"""

from typing import Optional

# Category → list of substrings that identify a mod as belonging to that category.
# Checked in order; first match wins.
_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "move_speed":   ["Movement Speed"],
    "life_es":      ["maximum Life", "maximum Energy Shield"],
    "resist":       ["Resistance"],
    "damage":       ["Physical Damage", "Spell Damage", "Damage"],
    "crit":         ["Critical Strike"],
    "attack_speed": ["Attack Speed"],
    "flask":        ["Flask"],
    "block":        ["Block"],
    "attribute":    ["Strength", "Dexterity", "Intelligence"],
}

SLOT_MOD_PRIORITY: dict[str, list[str]] = {
    "Body Armour": ["life_es", "resist", "damage", "attribute"],
    "Helmet":      ["life_es", "resist", "damage", "attribute"],
    "Gloves":      ["life_es", "resist", "damage", "attribute"],
    "Boots":       ["move_speed", "life_es", "resist", "damage"],
    "Belt":        ["life_es", "resist", "flask", "damage"],
    "Amulet":      ["damage", "life_es", "resist", "attribute"],
    "Ring 1":      ["damage", "resist", "life_es", "attribute"],
    "Ring 2":      ["damage", "resist", "life_es", "attribute"],
    "Weapon 1":    ["damage", "crit", "attack_speed", "life_es"],
    "Weapon 2":    ["damage", "block", "life_es", "resist"],
}


def get_mod_category(mod_text: str) -> Optional[str]:
    """Return the priority category for a mod, or None if unrecognised."""
    for category, keywords in _CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in mod_text.lower():
                return category
    return None


def rank_mods_for_slot(mods: list[str], slot: str) -> list[str]:
    """
    Return mods sorted from highest to lowest priority for the given slot.
    Unrecognised mods sort after all categorised mods.
    """
    priority_list = SLOT_MOD_PRIORITY.get(slot, [])
    _UNRANKED = len(priority_list)

    def _score(mod: str) -> int:
        category = get_mod_category(mod)
        if category and category in priority_list:
            return priority_list.index(category)
        return _UNRANKED

    return sorted(mods, key=_score)
