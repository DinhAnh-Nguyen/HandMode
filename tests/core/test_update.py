import tomllib
from pathlib import Path

import pytest

from handmode import __version__
from handmode.core import update
from handmode.core.update import check_once, is_newer, parse_version


def test_package_version_matches_pyproject():
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == __version__


@pytest.mark.parametrize(
    "text, expected",
    [("v1.2.3", (1, 2, 3)), ("0.10.0", (0, 10, 0)), (" v0.1.0 ", (0, 1, 0))],
)
def test_parse_version(text, expected):
    assert parse_version(text) == expected


@pytest.mark.parametrize("text", ["", "v1.0", "v1.0.0-beta", "latest", "1.2.3.4"])
def test_parse_version_rejects_others(text):
    assert parse_version(text) is None


@pytest.mark.parametrize(
    "latest, current, newer",
    [
        ("v0.2.0", "0.1.0", True),
        ("v0.10.0", "0.9.0", True),  # numeric, not string, comparison
        ("v0.1.0", "0.1.0", False),
        ("v0.0.9", "0.1.0", False),
        ("garbage", "0.1.0", False),
        ("v1.0.0-rc1", "0.1.0", False),
    ],
)
def test_is_newer(latest, current, newer):
    assert is_newer(latest, current) is newer


def run(fetch):
    events = []
    check_once(events.append, fetch)
    return events


def test_newer_release_publishes_event(monkeypatch):
    monkeypatch.setattr(update, "__version__", "0.1.0")
    events = run(lambda: {"tag_name": "v0.2.0", "html_url": "https://example.test/r"})
    assert [(e.name, e.data) for e in events] == [
        ("update.available", {"version": "v0.2.0", "url": "https://example.test/r"})
    ]


def test_missing_url_falls_back_to_releases_page(monkeypatch):
    monkeypatch.setattr(update, "__version__", "0.1.0")
    (event,) = run(lambda: {"tag_name": "v0.2.0"})
    assert event.data["url"] == update.RELEASES_URL


def test_same_version_publishes_nothing(monkeypatch):
    monkeypatch.setattr(update, "__version__", "0.1.0")
    assert run(lambda: {"tag_name": "v0.1.0"}) == []


@pytest.mark.parametrize("error", [TimeoutError(), OSError("offline"), ValueError("bad json")])
def test_failures_are_silent(error):
    def fetch():
        raise error

    assert run(fetch) == []


def test_non_dict_response_is_silent():
    assert run(lambda: ["not", "a", "release"]) == []
