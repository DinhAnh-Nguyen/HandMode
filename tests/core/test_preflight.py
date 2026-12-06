from handmode.core.preflight import (
    MIN_WINDOWS_BUILD,
    Problem,
    check_camera,
    check_windows,
    resolve,
    run_checks,
)


def test_windows_10_and_11_pass():
    assert check_windows("win32", MIN_WINDOWS_BUILD) is None
    assert check_windows("win32", 22631) is None  # Windows 11 23H2


def test_old_windows_fails_and_cannot_retry():
    p = check_windows("win32", 9600)  # Windows 8.1
    assert p is not None and not p.retryable and "9600" in p.detail


def test_non_windows_fails():
    p = check_windows("darwin", 0)
    assert p is not None and not p.retryable


def test_working_camera_passes():
    assert check_camera(0, lambda i: True) is None


def test_missing_or_busy_camera_explains_fixes():
    p = check_camera(0, lambda i: False)
    assert p is not None and p.retryable
    assert "another app" in p.detail or "other app" in p.detail
    assert "Privacy" in p.detail
    assert "camera_index" not in p.detail  # only mentioned for a non-default camera


def test_non_default_camera_index_is_mentioned():
    p = check_camera(2, lambda i: False)
    assert p is not None and "camera_index is 2" in p.detail


def test_camera_driver_exception_becomes_problem():
    def boom(i):
        raise RuntimeError("driver crashed")

    assert check_camera(0, boom) is not None


def test_run_checks_windows_problem_skips_camera():
    calls = []
    bad = Problem("old", "old", retryable=False)
    out = run_checks(
        0, opener=lambda i: calls.append(i) or True, windows=lambda: bad, tracking=lambda: None
    )
    assert out == [bad] and calls == []


def test_run_checks_can_skip_camera_for_replay():
    out = run_checks(
        0, check_cam=False, opener=lambda i: False, windows=lambda: None, tracking=lambda: None
    )
    assert out == []


def test_resolve_retries_until_camera_works():
    results = iter([False, False, True])
    asked = []

    def check():
        return run_checks(
            0, opener=lambda i: next(results), windows=lambda: None, tracking=lambda: None
        )

    assert resolve(check, lambda p: asked.append(p) or True) is True
    assert len(asked) == 2


def test_resolve_quit_stops():
    def check():
        return run_checks(0, opener=lambda i: False, windows=lambda: None, tracking=lambda: None)

    assert resolve(check, lambda p: False) is False


def test_resolve_non_retryable_shows_once_then_stops():
    bad = Problem("old", "old", retryable=False)
    asked = []
    assert resolve(lambda: [bad], lambda p: asked.append(p) or True) is False
    assert asked == [bad]


def test_tracking_ok():
    from handmode.core.preflight import check_tracking

    assert check_tracking(lambda: None) is None


def test_broken_tracking_is_reported_and_logged(caplog):
    from handmode.core.preflight import check_tracking

    def broken():
        raise ImportError("DLL load failed while importing _framework_bindings")

    with caplog.at_level("ERROR"):
        p = check_tracking(broken)
    assert p is not None and not p.retryable and p.show_log
    assert "DLL load failed" in caplog.text  # the real error reaches the log


def test_run_checks_reports_tracking_after_camera_passes():
    from handmode.core.preflight import Problem

    bad = Problem("Hand tracking couldn't start", "x", retryable=False, show_log=True)
    out = run_checks(0, opener=lambda i: True, windows=lambda: None, tracking=lambda: bad)
    assert out == [bad]


def test_camera_problem_is_reported_before_tracking():
    calls = []
    out = run_checks(
        0,
        opener=lambda i: False,
        windows=lambda: None,
        tracking=lambda: calls.append(1),
    )
    assert out and out[0].retryable and calls == []
