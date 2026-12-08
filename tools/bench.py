"""Measure HandMode frame rate.

    python tools/bench.py tests/fixtures/pinch_basic.jsonl   # engine only, replayed fast
    python tools/bench.py --camera --seconds 15              # live camera + tracker + engine

Camera mode uses the same tracker wiring as `python -m handmode`, so whatever the app runs per
frame (hands, and body tracking when it is on) is measured. Prints fps and per-frame time; never
moves the mouse or presses keys.
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from handmode.core.config import Config  # noqa: E402
from handmode.core.contracts import HandFrame  # noqa: E402
from handmode.gestures.engine import GestureEngine  # noqa: E402


def _frames(args: argparse.Namespace) -> Iterator[HandFrame]:
    if args.camera:
        from handmode.__main__ import frames

        yield from frames(argparse.Namespace(replay=None))
        return
    from handmode.vision.fake_tracker import FakeTracker

    for _ in range(args.repeat):
        yield from FakeTracker(args.fixture, realtime=False)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("fixture", nargs="?", help="recorded .jsonl to replay (engine only)")
    p.add_argument("--camera", action="store_true", help="live camera instead of a fixture")
    p.add_argument("--seconds", type=float, default=10.0, help="camera mode duration")
    p.add_argument("--repeat", type=int, default=50, help="fixture replays")
    args = p.parse_args(argv)
    if not args.camera and not args.fixture:
        p.error("give a fixture or --camera")

    engine = GestureEngine(Config(), lambda _e: None)
    gaps: list[float] = []
    hands = 0
    start = last = time.perf_counter()
    for frame in _frames(args):
        engine.process(frame)
        now = time.perf_counter()
        gaps.append(now - last)
        last = now
        hands += bool(frame.hands)
        if args.camera and now - start >= args.seconds:
            break
    if len(gaps) < 2:
        print("no frames")
        return 1
    gaps = gaps[1:]  # first gap includes startup
    ms = sorted(g * 1000 for g in gaps)
    print(
        f"frames {len(gaps)}  fps {len(gaps) / sum(gaps):.1f}  "
        f"median {statistics.median(ms):.1f} ms  p95 {ms[int(len(ms) * 0.95) - 1]:.1f} ms  "
        f"frames with a hand {hands}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
