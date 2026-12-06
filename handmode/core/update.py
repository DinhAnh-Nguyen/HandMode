"""Startup update check: is there a newer GitHub Release than this app?

Runs once per launch on a background thread, only in the packaged app, and only
when the ``check_for_updates`` setting is on. Any failure (offline, timeout, bad
response) is silent. It never downloads or installs anything: it publishes
``update.available`` (contract v8) and the sidebar shows a download link.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from collections.abc import Callable

from handmode import __version__
from handmode.core.contracts import GestureEvent

REPO = "DinhAnh-Nguyen/HandMode"
LATEST_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
TIMEOUT_S = 3.0

_VERSION = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")

Fetch = Callable[[], dict]


def parse_version(text: str) -> tuple[int, int, int] | None:
    """``"v1.2.3"`` or ``"1.2.3"`` -> ``(1, 2, 3)``. Anything else (pre-releases too) -> None."""
    m = _VERSION.match(text.strip())
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def is_newer(latest: str, current: str = __version__) -> bool:
    new, cur = parse_version(latest), parse_version(current)
    return new is not None and cur is not None and new > cur


def fetch_latest() -> dict:
    req = urllib.request.Request(
        LATEST_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": f"HandMode/{__version__}"},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:  # noqa: S310 (fixed https URL)
        return json.load(resp)


def check_once(publish: Callable[[GestureEvent], None], fetch: Fetch = fetch_latest) -> bool:
    """Publish ``update.available`` if a newer release exists. True if it did."""
    try:
        release = fetch()
        tag = str(release.get("tag_name", ""))
        url = str(release.get("html_url") or RELEASES_URL)
    except Exception:  # noqa: BLE001 - offline, timeout, bad JSON: never bother the user
        return False
    if not is_newer(tag):
        return False
    publish(GestureEvent("update.available", time.monotonic(), {"version": tag, "url": url}))
    return True


def start_update_check(
    publish: Callable[[GestureEvent], None], fetch: Fetch = fetch_latest
) -> threading.Thread:
    t = threading.Thread(target=check_once, args=(publish, fetch), name="update", daemon=True)
    t.start()
    return t
