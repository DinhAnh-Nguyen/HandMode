"""Generate synthetic landmark fixtures into tests/fixtures/.

Run: python tools/make_fixtures.py
Replace with real recordings from tools/record.py when the tracker lands.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from handmode.vision.fake_tracker import write_frames  # noqa: E402
from handmode.vision.synth import frame, make_hand  # noqa: E402

FPS = 30
DT = 1.0 / FPS
OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def wake_then(frames_after):
    """0.7 s of open palm (wake), then the given generator of (center, pose, scale, pinch)."""
    frames = []
    t = 0.0
    for _ in range(int(0.7 * FPS)):
        frames.append(frame(t, make_hand((0.5, 0.7), "open")))
        t += DT
    for center, pose, scale, pinch in frames_after:
        frames.append(frame(t, make_hand(center, pose, scale, pinch)))
        t += DT
    return frames


def point_move():
    # index pointing, wrist traces a smooth figure across the frame for 3 s
    for i in range(3 * FPS):
        a = 2 * math.pi * i / (3 * FPS)
        yield (0.5 + 0.25 * math.sin(a), 0.7 + 0.1 * math.sin(2 * a)), "point", 0.12, 0.0


def pinch_basic():
    # point still, pinch closes, holds 100 ms (click), opens, then pinch held 600 ms (drag)
    c = (0.5, 0.7)
    for _ in range(15):
        yield c, "point", 0.12, 0.0
    for p in [0.3, 0.6, 0.9, 1.0, 1.0, 1.0, 0.9, 0.6, 0.3, 0.0]:
        yield c, "point", 0.12, p
    for _ in range(10):
        yield c, "point", 0.12, 0.0
    for p in [0.5, 1.0]:
        yield c, "point", 0.12, p
    for i in range(18):
        yield (0.5 + 0.01 * i, 0.7), "point", 0.12, 1.0
    for p in [0.6, 0.0]:
        yield (0.68, 0.7), "point", 0.12, p
    for _ in range(10):
        yield (0.68, 0.7), "point", 0.12, 0.0


def fist_scroll():
    # fist moves down 1 s, holds, moves up 1 s, opens
    for i in range(FPS):
        yield (0.5, 0.55 + 0.25 * i / FPS), "fist", 0.12, 0.0
    for _ in range(10):
        yield (0.5, 0.8), "fist", 0.12, 0.0
    for i in range(FPS):
        yield (0.5, 0.8 - 0.25 * i / FPS), "fist", 0.12, 0.0
    for _ in range(10):
        yield (0.5, 0.55), "point", 0.12, 0.0


def tap_basic():
    # pointing, palm scale jumps ~20% within 150 ms then returns (touchscreen tap)
    c = (0.5, 0.7)
    for _ in range(15):
        yield c, "point", 0.12, 0.0
    for s in [0.125, 0.133, 0.142, 0.146, 0.14, 0.13, 0.122, 0.12]:
        yield c, "point", s, 0.0
    for _ in range(15):
        yield c, "point", 0.12, 0.0


def main() -> None:
    for name, gen in {
        "point_move": point_move,
        "pinch_basic": pinch_basic,
        "fist_scroll": fist_scroll,
        "tap_basic": tap_basic,
    }.items():
        frames = wake_then(gen())
        write_frames(OUT / f"{name}.jsonl", frames)
        print(f"{name}: {len(frames)} frames")


if __name__ == "__main__":
    main()
