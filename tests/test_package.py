"""Package-level guards that travel with gauntlet wherever it lives.

1. STANDALONE — gauntlet may never import fable5 (or any non-stdlib module):
   it is the public, broker-agnostic layer, and a host-system import would be
   a circular dependency that sinks the standalone repo.
2. TIME DISCIPLINE — only ``gauntlet/_clock.py`` may read the current time,
   so every timestamp is injectable and deterministic in tests.
3. EVIDENCE COMPATIBILITY — registrations written by earlier lineages of this
   code (no ``spec`` field) must verify forever; an extraction or split may
   never invalidate frozen evidence.
"""

import ast
import hashlib
import json
import sys
from pathlib import Path

import gauntlet
from gauntlet import prereg

PACKAGE_DIR = Path(gauntlet.__file__).parent

FORBIDDEN_TIME_TOKENS = (
    "datetime.now(",
    "datetime.utcnow(",
    "datetime.today(",
    "date.today(",
    "time.time()",
    "time.monotonic(",
)


def _imported_modules(source: Path) -> list[tuple[int, str]]:
    tree = ast.parse(source.read_text(), filename=str(source))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            found.append((node.lineno, node.module or ""))
    return found


def test_gauntlet_is_stdlib_only_and_never_imports_fable5():
    stdlib = sys.stdlib_module_names
    violations = []
    for source in sorted(PACKAGE_DIR.rglob("*.py")):
        for lineno, name in _imported_modules(source):
            top = name.split(".")[0]
            if top != "gauntlet" and top not in stdlib:
                violations.append(f"{source.name}:{lineno}: imports {name}")
    assert not violations, (
        "gauntlet must stay standalone and stdlib-only:\n" + "\n".join(violations)
    )


def test_gauntlet_time_discipline():
    violations = []
    for source in sorted(PACKAGE_DIR.rglob("*.py")):
        if source.name == "_clock.py":
            continue
        for line_number, line in enumerate(source.read_text().splitlines(), start=1):
            for token in FORBIDDEN_TIME_TOKENS:
                if token in line:
                    violations.append(f"{source.name}:{line_number}: {line.strip()}")
    assert not violations, (
        "naked current-time calls outside gauntlet/_clock.py:\n" + "\n".join(violations)
    )


def test_new_registrations_carry_the_spec():
    reg = prereg.build_registration(
        "s", {"a": 1}, n_trials=3, pass_threshold=0.9, now_iso="2026-01-01T00:00:00+00:00"
    )
    assert reg["spec"] == prereg.SPEC == "gauntlet/prereg/v1"
    assert prereg.verify(reg, {"a": 1}) is True


def test_legacy_registration_without_spec_still_verifies():
    """A file frozen by pre-extraction code has no ``spec`` field; its tamper
    hash was computed without one. verify() must accept it unchanged."""
    config = {"lookback": 252, "skip": 21}
    legacy = {
        "strategy": "legacy",
        "created_at_utc": "2026-06-01T00:00:00+00:00",
        "config_hash": prereg.config_hash(config),
        "config": config,
        "n_trials": 7,
        "pass_threshold": 0.95,
        "survivorship": {
            "survivorship_free": False,
            "survivorship_documented": True,
            "note": "",
        },
    }
    canonical = json.dumps(
        {k: v for k, v in legacy.items() if k != "created_at_utc"},
        sort_keys=True,
        separators=(",", ":"),
    )
    legacy["registration_hash"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    assert prereg.verify(legacy, config) is True
    assert prereg.verify(legacy, dict(config, skip=5)) is False
