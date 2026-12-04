"""One Euro filter: low jitter when the hand is still, low lag when it moves fast."""

from __future__ import annotations

import math
from dataclasses import dataclass, field


def _alpha(cutoff_hz: float, dt: float) -> float:
    tau = 1.0 / (2.0 * math.pi * cutoff_hz)
    return 1.0 / (1.0 + tau / dt)


@dataclass
class OneEuroFilter:
    """Filters one scalar signal. Create one per axis."""

    min_cutoff: float = 1.0
    beta: float = 0.01
    d_cutoff: float = 1.0
    _x: float | None = field(default=None, init=False)
    _dx: float = field(default=0.0, init=False)
    _t: float | None = field(default=None, init=False)

    def reset(self) -> None:
        self._x = None
        self._dx = 0.0
        self._t = None

    def __call__(self, x: float, t: float) -> float:
        if self._x is None or self._t is None or t <= self._t:
            self._x, self._t = x, t
            return x
        dt = t - self._t
        dx = (x - self._x) / dt
        self._dx += _alpha(self.d_cutoff, dt) * (dx - self._dx)
        cutoff = self.min_cutoff + self.beta * abs(self._dx)
        self._x += _alpha(cutoff, dt) * (x - self._x)
        self._t = t
        return self._x


@dataclass
class OneEuroFilter2D:
    """Filters a 2D point with one OneEuroFilter per axis."""

    min_cutoff: float = 1.0
    beta: float = 0.01

    def __post_init__(self) -> None:
        self._fx = OneEuroFilter(self.min_cutoff, self.beta)
        self._fy = OneEuroFilter(self.min_cutoff, self.beta)

    def reset(self) -> None:
        self._fx.reset()
        self._fy.reset()

    def __call__(self, p: tuple[float, float], t: float) -> tuple[float, float]:
        return (self._fx(p[0], t), self._fy(p[1], t))
