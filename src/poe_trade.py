"""
Call the pathofexile.com trade API to create saved searches and retrieve slugs.

Endpoint (PoE 1): POST https://www.pathofexile.com/api/trade/search/{league}
Endpoint (PoE 2): POST https://www.pathofexile.com/api/trade2/search/{league}

No authentication required for search creation; standard rate-limit courtesy applies.
"""

import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from .pob_parser import ParsedItem

_SEARCH_URLS = {
    "1": "https://www.pathofexile.com/api/trade/search/{league}",
    "2": "https://www.pathofexile.com/api/trade2/search/{league}",
}

_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Origin": "https://www.pathofexile.com",
    "Referer": "https://www.pathofexile.com/trade/search/Standard",
}

# Seconds to wait between successful API calls to stay under the PoE trade rate limit.
# The trade API allows ~5 requests per 5 seconds; 1.2s keeps us safely under that.
_REQUEST_DELAY = 1.2

# Max retries on 429 and fallback waits when no Retry-After header is present
_MAX_RETRIES = 3
_RETRY_BACKOFF = [10, 30, 60]  # seconds


def create_search(
    query: Dict[str, Any],
    league: str,
    version: str = "1",
) -> Optional[str]:
    """POST a trade query and return the resulting search slug (search ID).

    Automatically retries on 429, honouring the Retry-After header when present.
    """
    url_template = _SEARCH_URLS.get(version, _SEARCH_URLS["1"])
    url = url_template.format(league=league)

    for attempt in range(_MAX_RETRIES + 1):
        try:
            resp = requests.post(url, json=query, headers=_HEADERS, timeout=15)
            if resp.status_code == 429:
                if attempt >= _MAX_RETRIES:
                    print(f"\n    [!] Rate limited after {_MAX_RETRIES} retries, skipping.")
                    return None
                # Honour Retry-After if present, else use fallback backoff
                retry_after = resp.headers.get("Retry-After")
                wait = int(retry_after) if retry_after and retry_after.isdigit() else _RETRY_BACKOFF[attempt]
                print(f"\n    [rate limited] waiting {wait}s...", end=" ", flush=True)
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp.json().get("id")
        except requests.exceptions.HTTPError as exc:
            print(f"\n    [!] HTTP {exc.response.status_code}: {exc}")
            return None
        except Exception as exc:
            print(f"\n    [!] Error: {exc}")
            return None

    return None


def create_searches(
    items_and_queries: List[Tuple[ParsedItem, Dict[str, Any]]],
    league: str,
    version: str = "1",
) -> Dict[str, Optional[str]]:
    """
    Create trade searches for all items, respecting rate limits.

    Returns a mapping from item key → search slug (or None on failure).
    """
    results: Dict[str, Optional[str]] = {}

    for i, (item, query) in enumerate(items_and_queries):
        key = _item_key(item)
        print(f"  [{i + 1}/{len(items_and_queries)}] {item.display_title} ...", end=" ", flush=True)

        slug = create_search(query, league, version)
        results[key] = slug

        if slug:
            print(f"OK ({slug})")
        else:
            print("FAILED (will be skipped)")

        if i < len(items_and_queries) - 1:
            time.sleep(_REQUEST_DELAY)

    return results


def _item_key(item: ParsedItem) -> str:
    return f"{item.slot}:{item.name}:{item.base_type}"
