# Coding standards

Read by the reviewer. Mechanical rules are enforced by tooling (ruff, the tests in
`tests/test_standards.py`, the CI em dash check); this file holds the judgement calls.

## Thresholds and timings

- Any number that decides **when** a gesture or event fires (a distance, a speed, a duration,
  a count, a rate limit) is a setting: default in `core/config.py`, read with `cfg.get("key")`.
  Constants that only shape drawing or layout (pixel sizes, colors) may stay in code.
- One default per setting. Read it as `cfg.get("key")` or `cfg.get("key", DEFAULTS["key"])`,
  so changing `core/config.py` is a one-place edit. `tests/test_standards.py` fails on an inline
  default that differs from `DEFAULTS`.

## Tests

- A new recognizer or engine behaviour gets its own `tests/gestures/test_<feature>.py`.
  Parallel tickets that append to the same test file collide on merge.
- Test at the seams: gesture engine (frames in, events out) and dispatcher + `FakeInput`
  (events in, backend calls out). Assert behaviour, not recognizer internals.

## Contract

- A new event name, or a new method an input backend must offer, is a contract change
  (AGENTS.md rule 2). A `getattr(backend, "x", None)` probe for an optional backend method
  must be noted in the PR as backend-internal or added to the contract.

## Domain words

- Use the `GLOSSARY.md` terms. "Action gesture" and "wake" have exact meanings there; code
  and tests that suppress action gestures keep the pointer running.
