"""Click A/B test logic (Part 2, WS4). Plain data, no Qt, so it is easy to test.

A round shows ``TARGETS`` circles one after another at random spots. For each one we
log the time from when it appears to the first click, and every click that lands
outside it counts as a miss. Results are kept per click method (pinch / tap / both) in
``cfg["click_test_results"]`` so the methods can be compared on the results chart.
"""

from __future__ import annotations

import random
import statistics
import time
from dataclasses import dataclass, field

TARGETS = 10
RADIUS = 34  # px (logical), about a toolbar button
MARGIN = 90  # keep targets away from the screen edge and the sidebar
MAX_ROUNDS_KEPT = 30
METHODS = ("pinch", "tap", "both")


@dataclass
class Round:
    width: int
    height: int
    method: str
    seed: int | None = None
    targets: list[tuple[int, int]] = field(default_factory=list)
    index: int = 0
    shown_at: float = 0.0
    times_ms: list[float] = field(default_factory=list)
    misses: int = 0

    def __post_init__(self) -> None:
        rng = random.Random(self.seed)
        prev = (self.width // 2, self.height // 2)
        for _ in range(TARGETS):
            for _try in range(20):  # not right on top of the last one
                p = (
                    rng.randint(MARGIN, max(MARGIN, self.width - MARGIN - 260)),
                    rng.randint(MARGIN, max(MARGIN, self.height - MARGIN)),
                )
                if abs(p[0] - prev[0]) + abs(p[1] - prev[1]) > 4 * RADIUS:
                    break
            self.targets.append(p)
            prev = p

    @property
    def done(self) -> bool:
        return self.index >= len(self.targets)

    @property
    def target(self) -> tuple[int, int] | None:
        return None if self.done else self.targets[self.index]

    def start(self, now: float | None = None) -> None:
        self.shown_at = time.monotonic() if now is None else now

    def click(self, x: float, y: float, now: float | None = None) -> bool:
        """Returns True on a hit (and moves to the next target)."""
        if self.done:
            return False
        now = time.monotonic() if now is None else now
        tx, ty = self.targets[self.index]
        if (x - tx) ** 2 + (y - ty) ** 2 <= RADIUS**2:
            self.times_ms.append((now - self.shown_at) * 1000)
            self.index += 1
            self.shown_at = now
            return True
        self.misses += 1
        return False

    def result(self, t: float | None = None) -> dict:
        return {
            "method": self.method,
            "targets": len(self.times_ms),
            "misses": self.misses,
            "mean_ms": round(statistics.fmean(self.times_ms), 1) if self.times_ms else 0.0,
            "t": time.time() if t is None else t,
        }


def add_result(results: list[dict], r: dict) -> list[dict]:
    return (list(results) + [r])[-MAX_ROUNDS_KEPT:]


@dataclass(frozen=True)
class MethodStats:
    method: str
    rounds: int
    mean_ms: float  # average time per target
    miss_rate: float  # misses per target


def summarize(results: list[dict]) -> list[MethodStats]:
    """One entry per click method, in METHODS order (methods never tested have rounds=0)."""
    out = []
    for m in METHODS:
        rs = [r for r in results if r.get("method") == m and r.get("targets")]
        n = sum(r["targets"] for r in rs)
        if not n:
            out.append(MethodStats(m, 0, 0.0, 0.0))
            continue
        total_ms = sum(r["mean_ms"] * r["targets"] for r in rs)
        out.append(MethodStats(m, len(rs), total_ms / n, sum(r["misses"] for r in rs) / n))
    return out


def verdict(stats: list[MethodStats]) -> str:
    tested = [s for s in stats if s.rounds]
    if len(tested) < 2:
        return "Run a round with another click method to compare."
    # misses cost more than speed: a miss is a click in the wrong place
    best = min(tested, key=lambda s: s.mean_ms * (1 + 2 * s.miss_rate))
    return f"{best.method.title()} works best for you so far."
