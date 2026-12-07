"""Shared contracts (frozen). See AGENTS.md section 5 and rule 2 before changing."""

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Protocol

Point = tuple[float, float]  # normalized 0..1, already mirrored
Point3 = tuple[float, float, float]


@dataclass(frozen=True)
class Hand:
    landmarks: list[Point3]  # 21 MediaPipe landmarks
    handedness: str  # "Left" | "Right" (after mirroring)
    score: float
    owner: int | None = None  # id of the Body this hand belongs to (v10), None = unknown


@dataclass(frozen=True)
class Body:
    """One tracked person (v10). All points normalized and mirrored like hands."""

    id: int
    wrist_left: Point | None = None
    wrist_right: Point | None = None
    shoulder_left: Point | None = None
    shoulder_right: Point | None = None
    face: Point | None = None


@dataclass(frozen=True)
class HandFrame:
    t: float  # seconds, monotonic
    hands: list[Hand]
    bodies: list[Body] = field(default_factory=list)  # v10, empty when pose is off


@dataclass(frozen=True)
class HandFeatures:
    t: float
    cursor: Point  # smoothed index tip, normalized
    pinch: float  # thumb-index tip distance / palm width
    palm_scale: float  # depth proxy, larger = closer
    fingers_up: tuple[bool, bool, bool, bool, bool]  # thumb..pinky
    is_fist: bool
    is_open_palm: bool
    velocity: Point  # normalized units per second


class Mode(Enum):
    OFF = auto()  # gesture mode disabled
    IDLE = auto()  # enabled, waiting for wake pose
    POINTER = auto()  # cursor follows index finger
    SCROLL = auto()  # fist held
    SCRUB = auto()  # thumb left/right held
    ZOOM = auto()  # two hands
    TYPING = auto()  # text box focused, keyboard prompt shown


@dataclass(frozen=True)
class GestureEvent:
    name: str  # see EVENT NAMES in AGENTS.md section 5
    t: float
    data: dict = field(default_factory=dict)


class InputBackend(Protocol):
    def move_cursor(self, x_px: int, y_px: int) -> None: ...
    def mouse_down(self, button: str = "left") -> None: ...
    def mouse_up(self, button: str = "left") -> None: ...
    def scroll(self, dy: int, dx: int = 0) -> None: ...
    def keys(self, combo: str) -> None: ...  # e.g. "ctrl+w", "win+left", "right"


class DepthProvider(Protocol):
    def closeness(self, hand: Hand, frame_t: float) -> float: ...
