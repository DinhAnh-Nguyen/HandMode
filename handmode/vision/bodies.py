"""Match hands to bodies (contract v10). Pure functions, no MediaPipe needed."""

from __future__ import annotations

import math
from dataclasses import replace

from handmode.core.contracts import Body, Hand, Point


def _wrists(body: Body) -> list[Point]:
    return [p for p in (body.wrist_left, body.wrist_right) if p is not None]


def assign_owners(hands: list[Hand], bodies: list[Body], max_dist: float = 0.25) -> list[Hand]:
    """Return copies of ``hands`` whose owner is the body with the nearest wrist.

    A hand farther than ``max_dist`` (normalized) from every wrist gets no owner.
    """
    out: list[Hand] = []
    for hand in hands:
        wx, wy = hand.landmarks[0][0], hand.landmarks[0][1]
        best: int | None = None
        best_d = max_dist
        for body in bodies:
            for px, py in _wrists(body):
                d = math.hypot(wx - px, wy - py)
                if d <= best_d:
                    best, best_d = body.id, d
        out.append(replace(hand, owner=best))
    return out


def body_from_pose(body_id: int, lms: list[tuple[float, float]]) -> Body:
    """Build a Body from the first 17 MediaPipe Pose landmarks (already mirrored)."""
    return Body(
        id=body_id,
        face=lms[0],
        shoulder_left=lms[11],
        shoulder_right=lms[12],
        wrist_left=lms[15],
        wrist_right=lms[16],
    )


def match_ids(prev: list[Body], new: list[Body], max_dist: float = 0.3) -> list[Body]:
    """Keep body ids stable between pose runs: a new body inherits the id of the nearest
    previous body (by face point). Unmatched bodies get fresh ids."""
    free = list(prev)
    next_id = max((b.id for b in prev), default=-1) + 1
    out: list[Body] = []
    for b in new:
        best: Body | None = None
        best_d = max_dist
        for p in free:
            if p.face is None or b.face is None:
                continue
            d = math.hypot(p.face[0] - b.face[0], p.face[1] - b.face[1])
            if d < best_d:
                best, best_d = p, d
        if best is not None:
            free.remove(best)
            out.append(replace(b, id=best.id))
        else:
            out.append(replace(b, id=next_id))
            next_id += 1
    return out
