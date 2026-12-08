"""Mechanical coding standards (see CODING_STANDARDS.md)."""

import ast
from pathlib import Path

from handmode.core.config import DEFAULTS

ROOT = Path(__file__).resolve().parents[1]
SOURCES = sorted((ROOT / "handmode").rglob("*.py"))


def _receiver(node: ast.expr) -> str:
    """Name of the object ``get`` is called on: ``cfg``, ``self.cfg`` and ``config`` count."""
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _inline_defaults() -> list[tuple[str, int, str, object]]:
    """Every ``<x>.get("key", <literal>)`` where ``key`` is a known setting."""
    found = []
    for path in SOURCES:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get"
                and _receiver(node.func.value) in ("cfg", "config")
                and len(node.args) == 2
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value in DEFAULTS
            ):
                continue
            try:
                value = ast.literal_eval(node.args[1])
            except ValueError:
                continue  # not a literal (e.g. DEFAULTS["key"]): fine
            found.append((str(path.relative_to(ROOT)), node.lineno, node.args[0].value, value))
    return found


def test_inline_setting_defaults_match_config() -> None:
    wrong = [
        f"{file}:{line} {key}={value!r}, config says {DEFAULTS[key]!r}"
        for file, line, key, value in _inline_defaults()
        if value != DEFAULTS[key]
    ]
    assert not wrong, "inline defaults differ from core/config.py:\n" + "\n".join(wrong)


def test_no_em_dashes_in_source() -> None:
    bad = [
        str(p.relative_to(ROOT))
        for p in [*SOURCES, *(ROOT / "tests").rglob("*.py"), *ROOT.glob("*.md")]
        if chr(0x2014) in p.read_text(encoding="utf-8")
    ]
    assert not bad, f"em dashes found (AGENTS.md rule 8): {bad}"
