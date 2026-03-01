"""
Fetch and parse pobb.in builds.

pobb.in stores builds as base64url-encoded, zlib-compressed POB XML.
The /raw endpoint returns the raw encoded string.
"""

import base64
import re
import zlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import requests

# Slots that are worth generating trade searches for (excludes flasks/jewels).
# POB uses "Helmet" in its XML; the trade site calls it "helm".
SEARCHABLE_SLOTS = {
    "Helmet",       # POB XML name
    "Body Armour",
    "Weapon 1",
    "Weapon 2",
    "Ring 1",
    "Ring 2",
    "Amulet",
    "Belt",
    "Gloves",
    "Boots",
}

SLOT_LABELS = {
    "Helmet":      "Helm",
    "Body Armour": "Body Armour",
    "Weapon 1":    "Main Hand",
    "Weapon 2":    "Off Hand",
    "Ring 1":      "Ring 1",
    "Ring 2":      "Ring 2",
    "Amulet":      "Amulet",
    "Belt":        "Belt",
    "Gloves":      "Gloves",
    "Boots":       "Boots",
}


@dataclass
class ParsedItem:
    rarity: str        # UNIQUE, RARE, MAGIC, NORMAL
    name: str          # Unique item name, or rare "magic name"
    base_type: str     # e.g. "Two-Stone Ring", "Vaal Regalia"
    slot: str          # Equipment slot key (e.g. "Helm")
    item_level: int
    mods: List[str] = field(default_factory=list)

    @property
    def is_unique(self) -> bool:
        return self.rarity.upper() == "UNIQUE"

    @property
    def is_rare(self) -> bool:
        return self.rarity.upper() == "RARE"

    @property
    def search_name(self) -> str:
        """Return the name to show in the Better Trading trade title."""
        if self.is_unique:
            return self.name
        return self.base_type

    @property
    def display_title(self) -> str:
        label = SLOT_LABELS.get(self.slot, self.slot)
        return f"{self.search_name} [{label}]"


@dataclass
class ParsedBuild:
    class_name: str
    ascendancy: str
    level: int
    items: List[ParsedItem] = field(default_factory=list)


def fetch_build(url: str) -> ParsedBuild:
    """Fetch and parse a pobb.in build from its URL."""
    build_id = url.rstrip("/").split("/")[-1]
    raw_url = f"https://pobb.in/{build_id}/raw"

    headers = {
        "User-Agent": "poe-better-trading-builder/1.0 (github: poe-planner)",
    }
    response = requests.get(raw_url, headers=headers, timeout=15)
    response.raise_for_status()

    build_code = response.text.strip()
    xml_content = _decode_pob_code(build_code)
    return _parse_xml(xml_content)


def _decode_pob_code(code: str) -> str:
    """Decode a base64url + zlib-compressed POB build code into XML."""
    # POB uses URL-safe base64 (-/_) — normalize to standard (+/=)
    code = code.replace("-", "+").replace("_", "/")
    remainder = len(code) % 4
    if remainder:
        code += "=" * (4 - remainder)

    compressed = base64.b64decode(code)
    return zlib.decompress(compressed).decode("utf-8")


def _parse_xml(xml_content: str) -> ParsedBuild:
    root = ET.fromstring(xml_content)

    build_elem = root.find("Build")
    if build_elem is None:
        raise ValueError("Invalid POB XML: missing <Build> element")

    class_name = build_elem.get("className", "Unknown")
    # POB stores the literal string "None" when no ascendancy is selected
    _asc_raw = build_elem.get("ascendClassName", "")
    ascendancy = "" if _asc_raw in ("None", "none", "") else _asc_raw
    level = int(build_elem.get("level", "1"))

    items_dict: Dict[str, ParsedItem] = {}

    items_elem = root.find("Items")
    if items_elem is None:
        return ParsedBuild(class_name=class_name, ascendancy=ascendancy, level=level)

    for item_elem in items_elem.findall("Item"):
        item_id = item_elem.get("id", "")
        raw_text = item_elem.text or ""
        item = _parse_item_text(raw_text.strip())
        if item and item_id:
            items_dict[item_id] = item

    # Build a slot map for every item set, then choose the best one.
    # "Best" = the item set whose equipped items contain the most uniques/rares
    # (those are the items worth trading for). Falls back to the active set.
    active_set_id = items_elem.get("activeItemSet", "1")
    set_slot_maps: Dict[str, Dict[str, str]] = {}  # set_id -> {item_id: slot_name}

    for item_set in items_elem.findall("ItemSet"):
        set_id = item_set.get("id", "")
        slot_map: Dict[str, str] = {}
        for slot_elem in item_set.findall("Slot"):
            slot_name = slot_elem.get("name", "")
            item_id = slot_elem.get("itemId", "")
            if item_id and item_id != "0" and slot_name in SEARCHABLE_SLOTS:
                slot_map[item_id] = slot_name
        set_slot_maps[set_id] = slot_map

    def _score_slot_map(slot_map: Dict[str, str]) -> int:
        """Higher score = more uniques and rares equipped."""
        score = 0
        for item_id in slot_map:
            item = items_dict.get(item_id)
            if item is None:
                continue
            if item.is_unique:
                score += 3
            elif item.is_rare:
                score += 1
        return score

    best_set_id = active_set_id
    best_score = _score_slot_map(set_slot_maps.get(active_set_id, {}))

    for set_id, slot_map in set_slot_maps.items():
        if set_id == active_set_id:
            continue
        s = _score_slot_map(slot_map)
        if s > best_score:
            best_score = s
            best_set_id = set_id

    chosen_slot_map = set_slot_maps.get(best_set_id, {})

    items: List[ParsedItem] = []
    seen_names: set = set()  # deduplicate by (slot, search_name)

    for item_id, slot_name in chosen_slot_map.items():
        item = items_dict.get(item_id)
        if item is None:
            continue
        item.slot = slot_name
        key = (slot_name, item.search_name)
        if key not in seen_names:
            seen_names.add(key)
            items.append(item)

    return ParsedBuild(
        class_name=class_name,
        ascendancy=ascendancy,
        level=level,
        items=items,
    )


def _parse_item_text(text: str) -> Optional[ParsedItem]:
    """Parse the multi-line POB item text format into a ParsedItem."""
    if not text:
        return None

    # Strip POB variant markers like {variant:1} and {crafted}
    lines = []
    for raw_line in text.splitlines():
        cleaned = re.sub(r"\{[^}]+\}", "", raw_line).strip()
        if cleaned:
            lines.append(cleaned)

    if not lines:
        return None

    idx = 0
    rarity = "NORMAL"
    name = ""
    base_type = ""
    item_level = 1
    mods: List[str] = []

    # First line: "Rarity: UNIQUE" etc.
    if lines[idx].startswith("Rarity:"):
        rarity = lines[idx].split(":", 1)[1].strip().upper()
        idx += 1

    if idx >= len(lines):
        return None

    # UNIQUE, RARE, MAGIC: two lines — generated/magic name, then base type.
    # NORMAL: one line — just the base type.
    if rarity in ("UNIQUE", "RARE", "MAGIC"):
        name = lines[idx] if idx < len(lines) else ""
        idx += 1
        base_type = lines[idx] if idx < len(lines) else ""
        idx += 1
        # If the second line looks like a property (has ':' or is all caps key),
        # it's actually a NORMAL item where the name already is the base type.
        if ":" in base_type or not base_type or base_type[0].isupper() is False:
            base_type = name
    else:
        base_type = lines[idx] if idx < len(lines) else ""
        name = base_type
        idx += 1

    # Remaining lines: properties and mods
    # POB format: "implicits: N" is followed by N implicit mod lines, then explicit mods
    in_mods = False
    implicits_remaining = 0
    for line in lines[idx:]:
        if line.startswith("Item Level:"):
            try:
                item_level = int(line.split(":", 1)[1].strip())
            except ValueError:
                pass
        elif line.lower().startswith("implicits:"):
            in_mods = True
            try:
                implicits_remaining = int(line.split(":", 1)[1].strip())
            except ValueError:
                implicits_remaining = 0
        elif in_mods:
            if implicits_remaining > 0:
                implicits_remaining -= 1  # skip implicit mod
            else:
                mods.append(line)

    if not base_type:
        return None

    return ParsedItem(
        rarity=rarity,
        name=name,
        base_type=base_type,
        slot="",  # Filled in by caller
        item_level=item_level,
        mods=mods,
    )
