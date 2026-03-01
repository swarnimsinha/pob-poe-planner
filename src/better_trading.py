"""
Generate a Better Trading v3 import string from build data and trade slugs.

Format:  3:<base64url(JSON)>

JSON payload (ExportedFolderStructV3):
  {
    "icn": "<ascendancy-icon>",   // e.g. "marauder-chieftain"
    "tit": "<folder title>",
    "ver": "1" | "2",             // PoE version
    "trs": [
      {"tit": "<trade title>", "loc": "<version>:search:<slug>"},
      ...
    ]
  }
"""

import base64
import json
from typing import Dict, List, Optional, Tuple

from .pob_parser import ParsedBuild, ParsedItem

# Maps (class_name, ascendancy) → Better Trading icon value
_ASCENDANCY_ICONS: Dict[Tuple[str, str], str] = {
    # Marauder
    ("Marauder", "Juggernaut"):  "marauder-juggernaut",
    ("Marauder", "Berserker"):   "marauder-berserker",
    ("Marauder", "Chieftain"):   "marauder-chieftain",
    # Duelist
    ("Duelist", "Slayer"):       "duelist-slayer",
    ("Duelist", "Gladiator"):    "duelist-gladiator",
    ("Duelist", "Champion"):     "duelist-champion",
    # Shadow
    ("Shadow", "Assassin"):      "shadow-assassin",
    ("Shadow", "Saboteur"):      "shadow-saboteur",
    ("Shadow", "Trickster"):     "shadow-trickster",
    # Witch
    ("Witch", "Necromancer"):    "witch-necromancer",
    ("Witch", "Elementalist"):   "witch-elementalist",
    ("Witch", "Occultist"):      "witch-occultist",
    # Ranger
    ("Ranger", "Deadeye"):       "ranger-deadeye",
    ("Ranger", "Raider"):        "ranger-raider",
    ("Ranger", "Pathfinder"):    "ranger-pathfinder",
    # Templar
    ("Templar", "Inquisitor"):   "templar-inquisitor",
    ("Templar", "Hierophant"):   "templar-hierophant",
    ("Templar", "Guardian"):     "templar-guardian",
    # Scion
    ("Scion", "Ascendant"):      "scion-ascendant",
    # PoE 2 classes
    ("Warrior", "Titan"):        "poe2-warrior-titan",
    ("Warrior", "Warbringer"):   "poe2-warrior-warbringer",
    ("Witch", "Infernalist"):    "poe2-witch-infernalist",
    ("Witch", "Blood Mage"):     "poe2-witch-bloodmage",
    ("Ranger", "Deadeye"):       "poe2-ranger-deadeye",
    ("Ranger", "Pathfinder"):    "poe2-ranger-pathfinder",
    ("Sorceress", "Stormweaver"): "poe2-sorceress-stormweaver",
    ("Sorceress", "Chronomancer"): "poe2-sorceress-chronomancer",
    ("Mercenary", "Witchhunter"): "poe2-mercenary-witchhunter",
    ("Mercenary", "Gemling Legionnaire"): "poe2-mercenary-gemlinglegionnaire",
    ("Monk", "Invoker"):         "poe2-monk-invoker",
    ("Monk", "Acolyte of Chayula"): "poe2-monk-acolyteofchayula",
}

_CLASS_FALLBACK_ICONS: Dict[str, str] = {
    "Marauder": "marauder-chieftain",
    "Duelist":  "duelist-champion",
    "Shadow":   "shadow-assassin",
    "Witch":    "witch-necromancer",
    "Ranger":   "ranger-deadeye",
    "Templar":  "templar-guardian",
    "Scion":    "scion-ascendant",
}


def _get_icon(class_name: str, ascendancy: str) -> Optional[str]:
    return (
        _ASCENDANCY_ICONS.get((class_name, ascendancy))
        or _CLASS_FALLBACK_ICONS.get(class_name)
    )


def generate_import_string(
    build: ParsedBuild,
    items_and_slugs: List[Tuple[ParsedItem, Optional[str]]],
    version: str = "1",
) -> str:
    """
    Build and return the Better Trading v3 import string.

    Items whose slug is None (API call failed) are silently omitted.
    """
    icon = _get_icon(build.class_name, build.ascendancy)
    label = build.ascendancy or build.class_name
    folder_title = f"{label} (Lv{build.level})"

    trades = []
    for item, slug in items_and_slugs:
        if not slug:
            continue
        trades.append({
            "tit": item.display_title,
            "loc": f"{version}:search:{slug}",
        })

    payload = {
        "icn": icon,
        "tit": folder_title,
        "ver": version,
        "trs": trades,
    }

    json_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    encoded = base64.b64encode(json_bytes).decode("ascii")
    return f"3:{encoded}"
