"""GestureEngine: HandFrame in, GestureEvents out. Never touches the OS."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from handmode.core.config import DEFAULTS
from handmode.core.contracts import Body, GestureEvent, Hand, HandFeatures, HandFrame, Mode
from handmode.core.state import ModeMachine
from handmode.gestures.pointer import PointerClick
from handmode.gestures.punch import Punch
from handmode.gestures.rock_on import RockOn, is_rock_on
from handmode.gestures.scroll import ThumbScroll
from handmode.gestures.scrub import Scrub
from handmode.gestures.snap import SwipeSnap
from handmode.gestures.tab_swipe import TabSwipe, is_two_finger_pose
from handmode.gestures.thumbs import thumb_pose
from handmode.gestures.zoom import TwoHandZoom
from handmode.vision.features import FeatureExtractor, back_facing, fingers_curled

# local only (handmode.log); noisy per-frame events are not "fired gestures"
debug_log = logging.getLogger("handmode.gesture_debug")
_DEBUG_SKIP = frozenset({"cursor.move", "hand.frame"})


class GestureEngine:
    def __init__(self, cfg: Any, publish: Callable[[GestureEvent], None]) -> None:
        self.cfg = cfg
        self.publish = publish
        self.modes = ModeMachine(cfg)
        mc, beta = cfg.get("one_euro_min_cutoff", 1.0), cfg.get("one_euro_beta", 0.01)
        self._fx = {"Right": FeatureExtractor(mc, beta), "Left": FeatureExtractor(mc, beta)}
        self.pointer = PointerClick(cfg)
        self.scroll = ThumbScroll(cfg)
        self.zoom = TwoHandZoom(cfg)
        self.punch = Punch(cfg)
        self.rock_on = RockOn(cfg)
        self.scrub = Scrub(cfg)
        self.snap = SwipeSnap(cfg)
        self.tab_swipe = TabSwipe(cfg)
        self._interf_since: float | None = None
        self._interf_active = False
        self._hands: dict[str, Hand] = {}
        self._hold_since: dict[str, float] = {}
        self._hold_lost: dict[str, float] = {}  # key -> when the pose was first lost
        self._locked: int | None = None  # body id that owns control (person lock)
        self._lock_seen_t = 0.0
        self._ignored_t = -1e9  # last person.ignored publish time

    def _held(self, key: str, active: bool, t: float, grace_ms: float = 0.0) -> bool:
        """True once ``active`` has been true for ``gesture_hold_ms`` without a break.
        A break shorter than ``grace_ms`` (one blurred frame) keeps the hold going."""
        if not active:
            lost = self._hold_lost.setdefault(key, t)
            if (t - lost) * 1000 >= grace_ms:
                self._hold_since.pop(key, None)
            return False
        self._hold_lost.pop(key, None)
        since = self._hold_since.setdefault(key, t)
        return (t - since) * 1000 >= self.cfg.get("gesture_hold_ms", 150)

    def _assign_sides(self, frame: HandFrame) -> dict[str, Hand]:
        """Which hand is which. MediaPipe's Left/Right label flips often on a webcam,
        so: one hand in view is always the main hand; with two, the one further to
        the user's right (larger x, image is mirrored) is "Right"."""
        main = "Left" if self.cfg.get("handedness", "right") == "left" else "Right"
        hands = sorted(frame.hands, key=lambda h: h.score, reverse=True)[:2]
        if not hands:
            return {}
        if len(hands) == 1:
            return {main: hands[0]}
        a, b = sorted(hands, key=lambda h: h.landmarks[0][0])
        return {"Left": a, "Right": b}

    def _features(self, frame: HandFrame) -> dict[str, HandFeatures]:
        by_side = self._assign_sides(frame)
        self._hands = by_side
        out: dict[str, HandFeatures] = {}
        anchor = str(self.cfg.get("cursor_anchor", "knuckle"))
        for side, fx in self._fx.items():
            fx.cursor_anchor = anchor
            if side in by_side:
                out[side] = fx(by_side[side], frame.t)
            else:
                fx.reset()
        return out

    def _thumbs(self, main: str, other: str) -> tuple[str | None, int]:
        """Thumb pose from either hand: (pose, how many hands show it).

        One hand works on its own, either hand. Two thumbs the same way count
        double (faster scroll). Two thumbs that disagree cancel out. Scroll only
        reads up/down; for scrub (left/right) the main hand wins.
        """
        curl = float(self.cfg.get("thumb_index_curl", 1.0))
        poses = [thumb_pose(h, curl) for side in (main, other) if (h := self._hands.get(side))]
        poses = [p for p in poses if p]
        if not poses:
            return None, 0
        vertical = [p for p in poses if p in ("up", "down")]
        if vertical:
            if len(set(vertical)) > 1:
                return None, 0  # one up, one down: ambiguous
            return vertical[0], len(vertical)
        return poses[0], 1

    def _lock_event(self, t: float) -> GestureEvent:
        return GestureEvent(
            "person.lock", t, {"locked": self._locked is not None, "body": self._locked}
        )

    def _apply_lock(self, frame: HandFrame, events: list[GestureEvent]) -> tuple[HandFrame, bool]:
        """Person lock: drop hands of other bodies. Returns (frame, has_unowned_hand).

        Off, or no body data in the frame: the frame passes through untouched.
        """
        on = bool(self.cfg.get("person_lock_enabled", True)) and bool(self.cfg.get("enabled", True))
        if not on:
            if self._locked is not None:
                self._locked = None
                events.append(self._lock_event(frame.t))
            return frame, False
        if self._locked is not None:
            seen = any(b.id == self._locked for b in frame.bodies) or any(
                h.owner == self._locked for h in frame.hands
            )
            if seen:
                self._lock_seen_t = frame.t
            elif (frame.t - self._lock_seen_t) * 1000 > self.cfg.get("lock_release_ms", 3000):
                self._locked = None
                events.append(self._lock_event(frame.t))
        if not frame.bodies:
            return frame, False
        if self._locked is None:
            owned = [h for h in frame.hands if h.owner is not None]
            best = max(owned, key=lambda h: h.score).owner if owned else None
            mine = [h for h in frame.hands if h.owner is None or h.owner == best]
            return HandFrame(t=frame.t, hands=mine, bodies=frame.bodies), False
        mine = [h for h in frame.hands if h.owner in (self._locked, None)]
        if len(mine) < len(frame.hands) and (frame.t - self._ignored_t) >= float(
            self.cfg.get("person_ignored_interval_s", 2.0)
        ):
            self._ignored_t = frame.t
            events.append(GestureEvent("person.ignored", frame.t, {}))
        unowned = any(h.owner is None for h in mine)
        return HandFrame(t=frame.t, hands=mine, bodies=frame.bodies), unowned

    def _in_face_zone(self, hand: Hand, bodies: list[Body]) -> bool:
        """Any landmark within ``face_zone_radius`` of the locked body's face (else the
        hand's owner), with the back of the hand toward the camera (a hand touching
        the face shows its back; pointing at the top of the screen does not).
        No shoulder-line rule: with a low webcam the whole working area
        is above the shoulders (real_punch recording)."""
        radius = float(self.cfg.get("face_zone_radius", 0.17))
        body_id = self._locked if self._locked is not None else hand.owner
        if radius <= 0:
            return False
        if thumb_pose(hand, float(self.cfg.get("thumb_index_curl", 1.0))) is not None:
            return False  # a clear thumbs up/down is never a scratch or a chin rest
        if fingers_curled(hand) == (False, False, True, True):
            return False  # nor is a peace sign (tab swipe), often held at face height
        if back_facing(hand) <= float(self.cfg.get("face_zone_back_facing", 0.0)):
            return False  # palm or side toward the camera: pointing or pinching up high
        # a hand on the face hides the arm from pose, so it often has no owner:
        # then any face in view counts (real_nose_scratch, second recording)
        faces = [b.face for b in bodies if b.face is not None]
        if body_id is not None:
            faces = [b.face for b in bodies if b.id == body_id and b.face is not None]
        # nearest landmark, not the wrist: a hand at the chin or nose often has
        # its wrist low in the frame, far from the face, with the fingers on it
        r2 = radius * radius
        return any(
            (x - fx) ** 2 + (y - fy) ** 2 <= r2 for fx, fy in faces for x, y, _z in hand.landmarks
        )

    def _interference(
        self, frame: HandFrame, unowned_while_locked: bool = False
    ) -> tuple[bool, str]:
        """3+ hands, or 2 hands with the same label, held for ``interference_ms``."""
        n = len(frame.hands)
        reason = ""
        if unowned_while_locked:
            reason = "too_many"
        elif n >= 3:
            reason = "too_many"
        elif n == 2 and frame.hands[0].handedness == frame.hands[1].handedness:
            reason = "same_side"
        if not reason:
            self._interf_since = None
            return False, ""
        if self._interf_since is None:
            self._interf_since = frame.t
        held = (frame.t - self._interf_since) * 1000 >= self.cfg.get("interference_ms", 300)
        return held, reason

    def process(self, frame: HandFrame) -> list[GestureEvent]:
        events: list[GestureEvent] = []
        if self.modes.mode in (Mode.OFF, Mode.IDLE) and frame.bodies:
            # a hand near the face cannot wake the app or claim the lock
            keep = [h for h in frame.hands if not self._in_face_zone(h, frame.bodies)]
            frame = HandFrame(t=frame.t, hands=keep, bodies=frame.bodies)
        frame, unowned = self._apply_lock(frame, events)
        zoned = {id(h) for h in frame.hands if self._in_face_zone(h, frame.bodies)}
        blocked, reason = self._interference(frame, unowned)
        if blocked != self._interf_active:
            self._interf_active = blocked
            data = {"active": blocked, "count": len(frame.hands), "reason": reason or None}
            events.append(GestureEvent("hands.interference", frame.t, data))
        if blocked:  # nothing registers: release anything held, drop to IDLE
            frame = HandFrame(t=frame.t, hands=[])
        feats = self._features(frame)
        main = "Left" if self.cfg.get("handedness", "right") == "left" else "Right"
        other = "Right" if main == "Left" else "Left"
        right, left = feats.get(main), feats.get(other)

        thumb, thumb_hands = self._thumbs(main, other)
        enabled = bool(self.cfg.get("enabled", True))
        changed = self.modes.update(enabled, right, left, frame.t, thumb, thumb_hands)
        mode = self.modes.mode
        if self._locked is None and frame.bodies and mode not in (Mode.OFF, Mode.IDLE):
            waker = self._hands.get(main) or self._hands.get(other)
            if waker is not None and waker.owner is not None:
                self._locked, self._lock_seen_t = waker.owner, frame.t
                events.append(self._lock_event(frame.t))
        main_zoned = id(self._hands[main]) in zoned if main in self._hands else False
        any_zoned = bool(zoned)
        if changed:
            events.append(changed)
            if mode is not Mode.POINTER:
                events += self.pointer.reset()
                self.rock_on.reset()
                self.tab_swipe.reset()
            if mode is not Mode.SCROLL:
                self.scroll.reset()
            if mode is not Mode.ZOOM:
                self.zoom.reset()
            if mode is not Mode.SCRUB:
                self.scrub.reset()
            if mode in (Mode.OFF, Mode.IDLE, Mode.ZOOM):
                self.punch.reset()
            if mode is Mode.OFF:
                events += self.punch.cancel(frame.t)  # panic must never close anything

        events += self.punch.tick(frame.t)
        if mode is Mode.POINTER and right and main_zoned:
            # near the face: the cursor still follows, but no action gesture fires except
            # punch (a fist punched at the camera hides the face, and a scratch or chin
            # rest is never a fist whose size jumps by punch_scale_jump)
            events += self.punch.update(right)
            if self.pointer.pressed:
                events += self.pointer.update(right)
            else:
                events += self.pointer.move(right)
        elif mode is Mode.POINTER and right:
            events += self.punch.update(right)  # open palm cancels a pending close
            t = frame.t
            if self._held("rock_on", is_rock_on(right), t):
                events += self.rock_on.update(right)
            else:
                self.rock_on.reset()
            if self._held("palm", right.is_open_palm, t):
                events += self.snap.update(right)
            else:
                self.snap.reset()
            raw = self._hands.get(main)
            two_finger = raw is not None and is_two_finger_pose(right, raw)
            grace = float(self.cfg.get("tab_swipe_grace_ms", 120))
            if raw is not None and self._held("two_finger", two_finger, t, grace):
                events += self.tab_swipe.update(right, raw)
            else:
                self.tab_swipe.reset()
            # hold the cursor still during rock-on and a two-finger swipe, but never
            # block a pinch (people pinch with the middle finger up too)
            pinching = right.pinch < self.cfg.get("pinch_up", DEFAULTS["pinch_up"])
            # a held button always gets its update, or its release frame is lost
            busy = pinching or self.pointer.pressed
            if not is_rock_on(right) and (not two_finger or busy):
                events += self.pointer.update(right)
        elif any_zoned and mode in (Mode.SCROLL, Mode.SCRUB, Mode.ZOOM):
            pass  # action gestures are suppressed near the face
        elif mode is Mode.SCROLL and right:
            events += self.scroll.update(thumb, frame.t, hands=thumb_hands)
        elif mode is Mode.SCRUB and main in self._hands:
            events += self.scrub.update(self._hands[main], frame.t)
        elif mode is Mode.ZOOM and right and left:
            events += self.zoom.update(right, left)

        for e in events:
            self.publish(e)
        if self.cfg.get("gesture_debug_log", False):
            self._debug_log(events, right)
        return events

    def _debug_log(self, events: list[GestureEvent], main_feats: HandFeatures | None) -> None:
        """Opt-in: one local log line per fired gesture (event, pose, key features)."""
        main = "Left" if self.cfg.get("handedness", "right") == "left" else "Right"
        raw = self._hands.get(main)
        curl = float(self.cfg.get("thumb_index_curl", 1.0))
        if main_feats is None:
            pose = "none"
        else:
            fingers = "".join("1" if up else "0" for up in main_feats.fingers_up)
            pose = (
                f"fingers={fingers} pinch={main_feats.pinch:.2f} "
                f"scale={main_feats.palm_scale:.3f} thumb={thumb_pose(raw, curl) if raw else None}"
            )
        for e in events:
            if e.name in _DEBUG_SKIP:
                continue
            debug_log.info(
                "%s t=%.3f mode=%s %s data=%s", e.name, e.t, self.modes.mode.name, pose, e.data
            )
