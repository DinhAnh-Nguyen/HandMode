<!-- Moved from AGENTS.md section 11. AGENTS.md keeps a pointer here. -->

## 11. Settings schema (v1)

```json
{
  "enabled": true,
  "click_method": "pinch",
  "pinch_down": 0.25,
  "pinch_up": 0.40,
  "click_freeze_ms": 120,
  "tap_scale_jump": 0.12,
  "tap_window_ms": 250,
  "scroll_speed": 1.0,
  "scroll_dead_zone": 0.02,
  "one_euro_min_cutoff": 1.0,
  "one_euro_beta": 0.01,
  "frame_active_area": 0.7,
  "wake_hold_ms": 500,
  "sleep_after_ms": 2000,
  "keyboard_prompt_enabled": true,
  "voice_typing_enabled": true,
  "punch_close_enabled": false,
  "camera_index": 0,
  "handedness": "right",
  "custom_gestures": []
}
```
New keys must have a default in `core/config.py` so old settings files keep working.

---
