"""Synthetic hand poses for tests and fixtures (no camera needed).

Produces 21 MediaPipe-style landmarks in normalized image coords (y down),
for a right hand with the palm facing the camera, fingers pointing up.
Indices: 0 wrist, 1-4 thumb, 5-8 index, 9-12 middle, 13-16 ring, 17-20 pinky.
"""

from __future__ import annotations

from handmode.core.contracts import Body, Hand, HandFrame, Point3

# Base MCP positions relative to the wrist, in "palm units" (wrist to middle MCP = 1).
_MCP = {
    "index": (0.30, -1.0),
    "middle": (0.10, -1.05),
    "ring": (-0.10, -1.0),
    "pinky": (-0.30, -0.9),
}
_EXTENDED = [(0.0, -0.45), (0.0, -0.75), (0.0, -1.0)]
_CURLED = [(0.0, -0.30), (0.0, -0.15), (0.0, 0.05)]
_THUMB_OUT = [(0.35, -0.25), (0.55, -0.45), (0.75, -0.60), (0.90, -0.75)]
_THUMB_IN = [(0.30, -0.25), (0.40, -0.45), (0.30, -0.65), (0.18, -0.75)]

FINGERS = ("index", "middle", "ring", "pinky")


def hand_landmarks(
    center: tuple[float, float],
    scale: float = 0.12,
    fingers_up: tuple[bool, bool, bool, bool, bool] = (True, True, True, True, True),
    pinch: float = 0.0,
) -> list[Point3]:
    """Build landmarks.

    center: normalized position of the wrist.
    scale: wrist to middle MCP distance in normalized units (bigger = closer to camera).
    fingers_up: thumb, index, middle, ring, pinky.
    pinch: 0 = thumb where the pose puts it, 1 = thumb tip touching the index tip.
    """
    cx, cy = center
    pts: list[tuple[float, float]] = [(0.0, 0.0)]
    thumb = _THUMB_OUT if fingers_up[0] else _THUMB_IN
    pts.extend(thumb)
    for i, name in enumerate(FINGERS):
        mx, my = _MCP[name]
        pts.append((mx, my))
        joints = _EXTENDED if fingers_up[i + 1] else _CURLED
        pts.extend((mx + dx, my + dy) for dx, dy in joints)

    if pinch > 0:
        tx, ty = pts[4]
        ix, iy = pts[8]
        pts[4] = (tx + (ix - tx) * pinch, ty + (iy - ty) * pinch)
        px, py = pts[3]
        pts[3] = (px + (ix - px) * pinch * 0.6, py + (iy - py) * pinch * 0.6)

    out: list[Point3] = []
    for i, (x, y) in enumerate(pts):
        z = -0.02 * (i % 4) if i else 0.0
        out.append((cx + x * scale, cy + y * scale, z))
    return out


POSES: dict[str, tuple[bool, bool, bool, bool, bool]] = {
    "open": (True, True, True, True, True),
    "point": (False, True, False, False, False),
    "fist": (False, False, False, False, False),
    "thumb": (True, False, False, False, False),
}


def make_hand(
    center: tuple[float, float],
    pose: str = "open",
    scale: float = 0.12,
    pinch: float = 0.0,
    handedness: str = "Right",
) -> Hand:
    return Hand(
        landmarks=hand_landmarks(center, scale, POSES[pose], pinch),
        handedness=handedness,
        score=0.95,
    )


def frame(t: float, *hands: Hand, bodies: list[Body] | None = None) -> HandFrame:
    return HandFrame(t=t, hands=list(hands), bodies=list(bodies or []))
