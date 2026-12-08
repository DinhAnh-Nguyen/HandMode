# ADR 0002: Lock onto one person using body tracking

Status: accepted (2026-12-07)

## Context
With a second person in view, hands beside or behind the user were picked up, and two
people raising one hand each looked like one person using both hands (zoom). Hand
handedness labels alone cannot tell people apart.

## Decision
- Run MediaPipe Pose (lite, up to 3 people) next to Hand Landmarker. Each hand is
  assigned to the body whose wrist is nearest the hand's wrist (`pose_owner_max_dist`).
  Contract v10: `HandFrame.bodies`, `Hand.owner`, both optional.
- Pose is an extra model per frame, so it runs every Nth frame (`pose_every_n_frames`,
  default 3) and the last bodies are reused in between. About 20 fps end to end is
  acceptable; 0 turns pose off.
- Body ids are kept stable by matching each new body to the nearest previous face point.
- Fallback: if the pose model cannot load, or a recording has no body data, frames carry
  no bodies and the engine keeps the old behaviour (including the interference rules).

## Consequences
- Two-way door: person lock is a setting; recordings without bodies still load.
- Extra download of the pose model (~6 MB) on first run from source; not bundled yet.
- Pose can fail on partial bodies (only hands in view); those hands get no owner.
