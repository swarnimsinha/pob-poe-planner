"""
Fetch and cache PoE trade stat IDs, and map POB mod text to stat IDs.

The PoE trade API exposes /api/trade/data/stats returning ~5000 entries like:
    {"id": "explicit.stat_3299347043", "text": "+# to maximum Life", "type": "explicit"}

We normalize POB mod text (replace numbers with #) and exact-match against
these entries to find the stat ID and the numeric value to filter on.
"""

import json
import re
import time
from pathlib import Path
from typing import Optional

import requests

_CACHE_PATHS = {
    "1": Path.home() / ".cache" / "poe-planner" / "stats-v1.json",
    "2": Path.home() / ".cache" / "poe-planner" / "stats-v2.json",
}
_STATS_URLS = {
    "1": "https://www.pathofexile.com/api/trade/data/stats",
    "2": "https://www.pathofexile.com/api/trade2/data/stats",
}
_HEADERS = {"User-Agent": "poe-planner/1.0"}
_CACHE_TTL_SECONDS = 7 * 24 * 3600  # re-fetch stat list at most once per week


def _normalize_mod_text(text: str) -> str:
    """Collapse parenthetical ranges like (35-45) or (1.5-2.0) to their low end, then replace all numeric values with '#'."""
    # Collapse parenthetical ranges like (35-45) or (1.5-2.0) to just the first number
    text = re.sub(r"\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)", r"\1", text)
    # Replace floats first to avoid double-matching the integer part
    text = re.sub(r"\d+\.\d+", "#", text)
    text = re.sub(r"\d+", "#", text)
    return text.strip()


def _extract_value(text: str) -> float:
    """Extract the first numeric value from mod text (used as filter minimum)."""
    match = re.search(r"[\d]+\.?[\d]*", text)
    return float(match.group()) if match else 0.0


class StatRegistry:
    """Maps normalized POB mod text to PoE trade stat IDs."""

    def __init__(self, entries: list[dict]):
        # Build lookup: normalized_text (lowercased) -> stat_id
        self._lookup: dict[str, str] = {}
        for entry in entries:
            key = _normalize_mod_text(entry.get("text", "")).lower()
            if key:
                self._lookup[key] = entry["id"]

    def lookup(self, mod_text: str) -> Optional[tuple[str, float]]:
        """Return (stat_id, value) for a mod, or None if not mappable."""
        value = _extract_value(mod_text)
        key = _normalize_mod_text(mod_text).lower()
        stat_id = self._lookup.get(key)
        if stat_id:
            return (stat_id, value)
        return None


def fetch_stat_registry(version: str = "1") -> Optional["StatRegistry"]:
    """
    Fetch stats from the PoE trade API (with disk cache) and return a StatRegistry.
    Returns None and prints a warning on failure — callers should fall back gracefully.
    """
    cache_path = _CACHE_PATHS.get(version, _CACHE_PATHS["1"])
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    if cache_path.exists():
        age = time.time() - cache_path.stat().st_mtime
        if age < _CACHE_TTL_SECONDS:
            try:
                entries = json.loads(cache_path.read_text())
                return StatRegistry(entries)
            except Exception:
                pass  # corrupt cache — re-fetch below

    url = _STATS_URLS.get(version, _STATS_URLS["1"])
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        # Response shape: {"result": [{"label": "Explicit", "entries": [...]}]}
        entries: list[dict] = []
        for group in resp.json().get("result", []):
            for entry in group.get("entries", []):
                if entry.get("type") == "explicit":
                    entries.append(entry)
        cache_path.write_text(json.dumps(entries))
        return StatRegistry(entries)
    except Exception as exc:
        print(f"[!] Could not fetch stat registry: {exc} — stat filters disabled.")
        return None
