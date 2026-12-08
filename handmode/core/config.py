"""Settings with defaults (AGENTS.md section 11).

Every gesture threshold lives here. New keys must get a default in ``DEFAULTS``
so old settings files keep working.
"""

from __future__ import annotations

import copy
import json
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "click_method": "pinch",  # "pinch" | "tap" | "both"
    "cursor_anchor": "knuckle",  # "knuckle" (index MCP, steady while pinching) | "tip"
    "pinch_down": 0.32,
    "pinch_after_fist_ms": 250,  # no pinch click this soon after a fist (punch flicker)
    "pinch_up": 0.45,
    "click_freeze_ms": 120,
    "pinch_steady_from": 0.7,
    "pinch_steady_gain": 0.3,
    "tap_scale_jump": 0.12,
    "tap_window_ms": 250,
    "scroll_speed": 1.0,
    "scroll_min_notches_s": 3.0,
    "scroll_max_notches_s": 18.0,
    "scroll_ramp_s": 1.5,
    "scroll_dead_zone": 0.02,
    "one_euro_min_cutoff": 1.0,
    "one_euro_beta": 0.01,
    "frame_active_area": 0.7,
    "wake_hold_ms": 500,
    "sleep_after_ms": 2000,
    "keyboard_prompt_enabled": True,
    "voice_typing_enabled": True,
    "typing_prompt_window_s": 2.0,
    "punch_close_enabled": True,
    "punch_target": "tab",  # what one punch closes: "tab" or "window"
    "camera_index": 0,
    "handedness": "right",
    "custom_gestures": [],
    "click_test_results": [],  # click A/B test rounds (ui/click_test.py)
    # added by bootstrap (not in v1 schema, safe defaults)
    "click_max_hold_ms": 600,
    "drag_move_threshold": 0.02,
    "click_debounce_ms": 150,
    "double_click_ms": 400,
    "double_click_px": 10,
    "panic_hotkey": "ctrl+alt+g",
    # Part 1 decisions from PR #2
    "punch_cancel_ms": 500,
    "punch_scale_jump": 0.25,
    "punch_window_ms": 200,
    "double_punch_ms": 600,
    "zoom_speed": 1.0,
    "zoom_dead_zone": 0.02,
    "rock_on_keyboard_enabled": True,
    # hand-count rules (contract v7 hands.interference)
    "interference_ms": 300,
    "interference_same_side": True,
    # person lock (#55): the body whose hand wakes the app owns control
    "person_lock_enabled": True,
    "lock_release_ms": 3000,
    "person_ignored_interval_s": 2.0,  # min seconds between person.ignored events
    "body_match_dist": 0.3,  # max face distance to keep a body id between pose runs
    # face zone (#56): hands above the shoulder line or near the face are ignored
    "face_zone_radius": 0.17,
    # ...but only when the back of the hand faces the camera (vision.features.back_facing
    # above this): pinching in front of the face shows the palm side and still works
    "face_zone_back_facing": 0.2,
    # swipes (WS2 snap.py, tab_swipe.py): normalized units per second
    "snap_velocity": 2.5,
    "tab_swipe_distance": 0.12,  # fingertip travel, frame widths
    "tab_swipe_grace_ms": 120,  # a peace sign lost this briefly (blur) keeps its hold
    "tab_swipe_window_ms": 300,
    # hover highlight + magnetic snap (WS3 uia/hover.py)
    "hover_highlight_enabled": True,
    "magnetic_snap_enabled": True,
    "magnet_strength": 0.45,
    # ghost hand on the overlay (ui/ghost_hand.py), needs the hand.frame event
    "show_hand": True,
    "hand_opacity": 0.55,
    "hand_scale": 0.45,
    # mode debounce (core/state.py): stops one bad camera frame flipping the mode
    "mode_switch_ms": 100,
    "mode_enter_ms": 150,
    "gesture_hold_ms": 150,  # a pose must persist this long before an action gesture fires
    "thumb_index_curl": 1.0,  # thumbs scroll: index tip / knuckle distance to wrist must be below
    "hand_lost_ms": 300,
    # update check (core/update.py): packaged app only, one request per launch
    "check_for_updates": True,
    # camera supervisor (core/camera_watch.py, contract v9 camera.status)
    "camera_retry_ms": 2000,  # wait between reconnect tries
    "pose_every_n_frames": 3,  # body tracking (contract v10); 0 = off
    "pose_owner_max_dist": 0.25,  # max hand-wrist to body-wrist distance (normalized)
    "camera_stall_ms": 3000,  # no new frame this long after the first = camera lost
    # opt-in: one line per fired gesture in %APPDATA%/HandMode/handmode.log (local only)
    "gesture_debug_log": False,
}


def default_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "HandMode" / "settings.json"


Listener = Callable[[str, Any], None]


class Config:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._data: dict[str, Any] = copy.deepcopy(DEFAULTS)
        self._lock = threading.RLock()
        self._listeners: list[Listener] = []

    def load(self, path: Path | None = None) -> Config:
        if path is not None:
            self.path = path
        if self.path is None:
            self.path = default_path()
        if self.path.exists():
            try:
                stored = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                stored = {}
            with self._lock:
                for key, value in stored.items():
                    self._data[key] = value
        return self

    def save(self) -> None:
        if self.path is None:
            self.path = default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            text = json.dumps(self._data, indent=2)
        self.path.write_text(text, encoding="utf-8")

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            if key in self._data:
                return self._data[key]
        return DEFAULTS.get(key, default)

    def __getitem__(self, key: str) -> Any:
        with self._lock:
            return self._data[key]

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            changed = self._data.get(key) != value
            self._data[key] = value
            listeners = list(self._listeners)
        if changed:
            for listener in listeners:
                listener(key, value)

    def update(self, values: dict[str, Any]) -> None:
        for key, value in values.items():
            self.set(key, value)

    def reset(self) -> None:
        with self._lock:
            self._data = copy.deepcopy(DEFAULTS)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def on_change(self, listener: Listener) -> Callable[[], None]:
        with self._lock:
            self._listeners.append(listener)

        def remove() -> None:
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)

        return remove


config = Config()
