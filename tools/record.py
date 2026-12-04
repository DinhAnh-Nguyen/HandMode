"""Prompted real-hand recorder for threshold tuning (AGENTS.md section 6).

    python -m tools.record                    # all phases
    python -m tools.record --phases pinch     # only some phases
    python -m tools.record --out tests/fixtures

Each phase shows a 3 s "Get ready" countdown, then a prompt in the debug
window while recording. Each phase is saved to ``<out>/real_<phase>.jsonl``
(``write_frames`` format, replay with FakeTracker). q / Esc aborts; phases
already finished stay saved.
"""

from __future__ import annotations

import argparse
import time
from dataclasses import dataclass
from pathlib import Path

import cv2

from handmode.core.config import config
from handmode.core.contracts import HandFrame
from handmode.vision.fake_tracker import write_frames
from handmode.vision.tracker import Tracker
from tools.debug_view import WINDOW, DebugView

READY_S = 3.0


@dataclass(frozen=True)
class Phase:
    name: str
    prompt: str
    seconds: float


PHASES = (
    Phase("point", "Point and move your index finger", 3.0),
    Phase("pinch", "Pinch 5 times", 8.0),
    Phase("fist_scroll", "Make a fist, move up and down", 6.0),
    Phase("zoom", "Two open hands: apart, then together", 6.0),
    Phase("rock_on", "Rock on (index + pinky up)", 4.0),
)


def output_path(out_dir: Path, phase: Phase) -> Path:
    return out_dir / f"real_{phase.name}.jsonl"


def select_phases(names: list[str] | None) -> list[Phase]:
    if not names:
        return list(PHASES)
    by_name = {p.name: p for p in PHASES}
    unknown = [n for n in names if n not in by_name]
    if unknown:
        raise SystemExit(f"Unknown phase(s): {', '.join(unknown)}. Choose from {list(by_name)}")
    return [by_name[n] for n in names]


class Aborted(Exception):
    pass


def run_phase(tracker: Tracker, view: DebugView, phase: Phase) -> list[HandFrame]:
    recorded: list[HandFrame] = []
    start = time.monotonic()
    for frame in tracker:
        elapsed = time.monotonic() - start
        if elapsed < READY_S:
            prompt = f"Get ready: {phase.prompt} ({READY_S - elapsed:.0f})"
        elif elapsed < READY_S + phase.seconds:
            recorded.append(frame)
            left = READY_S + phase.seconds - elapsed
            prompt = f"REC {phase.prompt}... ({left:.0f} s)"
        else:
            break
        if tracker.last_image is not None:
            cv2.imshow(WINDOW, view.render(tracker.last_image, frame, prompt))
        if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
            raise Aborted
    return recorded


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tools.record")
    p.add_argument("--phases", nargs="*", help=f"subset of: {[ph.name for ph in PHASES]}")
    p.add_argument("--out", default="tests/fixtures", help="output folder")
    args = p.parse_args(argv)
    phases = select_phases(args.phases)
    out_dir = Path(args.out)

    config.load()
    tracker = Tracker(camera_index=int(config.get("camera_index", 0)))
    view = DebugView()
    try:
        for phase in phases:
            frames = run_phase(tracker, view, phase)
            path = output_path(out_dir, phase)
            write_frames(path, frames)
            with_hands = sum(1 for f in frames if f.hands)
            print(f"saved {path}: {len(frames)} frames, {with_hands} with a hand")
    except Aborted:
        print("aborted")
    finally:
        tracker.close()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
