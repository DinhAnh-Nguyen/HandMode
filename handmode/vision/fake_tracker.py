"""Replay recorded HandFrames from a .jsonl file (one frame per line).

Line format: {"t": 0.033, "hands": [{"landmarks": [[x, y, z], ...21], "handedness": "Right",
"score": 0.95}]}
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterable, Iterator
from pathlib import Path

from handmode.core.contracts import Body, Hand, HandFrame


def frame_to_dict(frame: HandFrame) -> dict:
    d: dict = {
        "t": round(frame.t, 4),
        "hands": [
            {
                "landmarks": [[round(c, 5) for c in lm] for lm in hand.landmarks],
                "handedness": hand.handedness,
                "score": hand.score,
                **({"owner": hand.owner} if hand.owner is not None else {}),
            }
            for hand in frame.hands
        ],
    }
    if frame.bodies:
        d["bodies"] = [{k: v for k, v in vars(b).items() if v is not None} for b in frame.bodies]
    return d


def frame_from_dict(d: dict) -> HandFrame:
    return HandFrame(
        t=float(d["t"]),
        hands=[
            Hand(
                landmarks=[(float(x), float(y), float(z)) for x, y, z in h["landmarks"]],
                handedness=h["handedness"],
                score=float(h.get("score", 1.0)),
                owner=h.get("owner"),
            )
            for h in d.get("hands", [])
        ],
        bodies=[_body_from_dict(b) for b in d.get("bodies", [])],
    )


_BODY_POINTS = ("wrist_left", "wrist_right", "shoulder_left", "shoulder_right", "face")


def _body_from_dict(b: dict) -> Body:
    pts = {k: (float(b[k][0]), float(b[k][1])) for k in _BODY_POINTS if b.get(k) is not None}
    return Body(id=int(b["id"]), **pts)


def write_frames(path: str | Path, frames: Iterable[HandFrame]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for frame in frames:
            f.write(json.dumps(frame_to_dict(frame), separators=(",", ":")) + "\n")


def read_frames(path: str | Path) -> list[HandFrame]:
    with Path(path).open(encoding="utf-8") as f:
        return [frame_from_dict(json.loads(line)) for line in f if line.strip()]


class FakeTracker:
    """Drop-in for the real tracker: iterate it to get HandFrames.

    ``realtime=True`` sleeps between frames to match recorded timing.
    ``rebase_time=True`` shifts timestamps so the first frame is at ``time.monotonic()``.
    """

    def __init__(
        self,
        path: str | Path,
        realtime: bool = False,
        loop: bool = False,
        rebase_time: bool = False,
    ) -> None:
        self.path = Path(path)
        self.frames = read_frames(self.path)
        self.realtime = realtime
        self.loop = loop
        self.rebase_time = rebase_time

    def __iter__(self) -> Iterator[HandFrame]:
        while True:
            if not self.frames:
                return
            t0_rec = self.frames[0].t
            t0_wall = time.monotonic()
            for frame in self.frames:
                if self.realtime:
                    delay = (frame.t - t0_rec) - (time.monotonic() - t0_wall)
                    if delay > 0:
                        time.sleep(delay)
                if self.rebase_time:
                    frame = HandFrame(
                        t=t0_wall + (frame.t - t0_rec), hands=frame.hands, bodies=frame.bodies
                    )
                yield frame
            if not self.loop:
                return
