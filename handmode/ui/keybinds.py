"""Keybinds tab logic (Part 3, WS4). Plain data, no Qt, so it is easy to test.

A custom gesture is stored in ``cfg["custom_gestures"]`` as
``{"id", "name", "samples": [[42 floats], ...], "action", "enabled"}``
(the interface agreed with Claude B in PR #2). Samples are made with
``normalize()`` from ``gestures/custom.py`` when it exists, else with the local copy
below, which follows the same spec.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field

from handmode.core.contracts import Hand

SAMPLES = 5
COUNTDOWN_S = 3.0
SAMPLE_EVERY_S = 0.25
TIMEOUT_S = 10.0  # after the countdown, give up if no hand is seen
EXPORT_VERSION = 1

Pt = tuple[float, float]


def _local_normalize(hand: Hand) -> list[float]:
    """42 floats: (x, y) relative to the wrist, scaled by palm size, rotated so
    wrist -> middle MCP points up, mirrored for left hands."""
    pts = [(x, y) for x, y, *_ in hand.landmarks]
    wx, wy = pts[0]
    mx, my = pts[9]
    size = math.hypot(mx - wx, my - wy) or 1.0
    # angle that turns (wrist -> middle MCP) into straight up (0, -1)
    ang = -math.pi / 2 - math.atan2(my - wy, mx - wx)
    c, s = math.cos(ang), math.sin(ang)
    flip = -1.0 if hand.handedness == "Left" else 1.0
    out: list[float] = []
    for x, y in pts:
        dx, dy = (x - wx) / size, (y - wy) / size
        out += [flip * (dx * c - dy * s), dx * s + dy * c]
    return out


def normalize(hand: Hand) -> list[float]:
    try:
        from handmode.gestures.custom import normalize as engine_normalize
    except ImportError:
        return _local_normalize(hand)
    return list(engine_normalize(hand))


def hand_from_frame(data: dict) -> Hand | None:
    """The main hand of a ``hand.frame`` event (the rightmost one when there are two)."""
    hands = [h for h in data.get("hands", []) if len(h.get("landmarks", [])) == 21]
    if not hands:
        return None
    h = max(hands, key=lambda h: h["landmarks"][0][0])
    lms = [(float(p[0]), float(p[1]), 0.0) for p in h["landmarks"]]
    return Hand(lms, str(h.get("handedness", "Right")), 1.0)


def new_gesture(name: str, action: str) -> dict:
    return {
        "id": uuid.uuid4().hex[:8],
        "name": name.strip() or "My gesture",
        "samples": [],
        "action": action,
        "enabled": True,
    }


def is_valid(g: object) -> bool:
    if not isinstance(g, dict):
        return False
    samples = g.get("samples", [])
    return (
        isinstance(g.get("id"), str)
        and isinstance(g.get("name"), str)
        and isinstance(g.get("action"), str)
        and isinstance(samples, list)
        and all(isinstance(s, list) and len(s) == 42 for s in samples)
    )


def export_doc(gestures: list[dict]) -> dict:
    return {"handmode_keybinds": EXPORT_VERSION, "custom_gestures": gestures}


def merge_import(existing: list[dict], doc: object) -> tuple[list[dict], int]:
    """Add imported gestures (same id = replace). Returns (new list, count imported)."""
    items = doc.get("custom_gestures") if isinstance(doc, dict) else doc
    if not isinstance(items, list):
        raise ValueError("not a HandMode keybinds file")
    good = [dict(g, enabled=bool(g.get("enabled", True))) for g in items if is_valid(g)]
    by_id = {g["id"]: g for g in existing}
    for g in good:
        by_id[g["id"]] = g
    return list(by_id.values()), len(good)


@dataclass
class Recorder:
    """Records ``SAMPLES`` poses: a countdown, then one sample every ``SAMPLE_EVERY_S``.
    Drive it with ``feed(hand, now)`` on every hand.frame and ``tick(now)`` on a timer."""

    started: float
    samples: list[list[float]] = field(default_factory=list)
    hand: Hand | None = None
    last_sample: float = -1.0
    failed: bool = False

    @property
    def done(self) -> bool:
        return len(self.samples) >= SAMPLES

    def feed(self, hand: Hand | None, now: float) -> None:
        self.hand = hand
        self.tick(now)

    def tick(self, now: float) -> None:
        if self.done or self.failed:
            return
        since = now - self.started - COUNTDOWN_S
        if since < 0:
            return
        if not self.samples and since > TIMEOUT_S:
            self.failed = True
            return
        if self.hand is not None and now - self.last_sample >= SAMPLE_EVERY_S:
            self.samples.append(normalize(self.hand))
            self.last_sample = now

    def status(self, now: float) -> str:
        if self.failed:
            return "No hand seen. Try again with your hand in view."
        if self.done:
            return f"Recorded {SAMPLES} samples."
        left = COUNTDOWN_S - (now - self.started)
        if left > 0:
            return f"Get your pose ready... {math.ceil(left)}"
        if self.hand is None:
            return "Show your hand to the camera"
        return f"Hold still... {len(self.samples)} / {SAMPLES}"
