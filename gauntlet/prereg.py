"""Ante-hoc pre-registration — freeze the commitment before touching OOS data.

A deflated-Sharpe (or any multiple-testing-aware) gate is only honest if the
strategy configuration and the trial count are fixed BEFORE any out-of-sample
data is evaluated. Otherwise the config can be quietly tuned to whatever the
OOS window happened to reward. This module freezes, for a named strategy:

  * the configuration hash (sha256 over the canonical config dict),
  * ``n_trials`` — the pre-registered multiple-testing count (no hidden search),
  * the pass threshold (deflated Sharpe),
  * the survivorship disclosure (documented, not claimed free).

``require_registration`` FAILS CLOSED if the file is missing or its re-derived
config hash no longer matches — so OOS results can never be reported against a
config that was changed after the fact.

Extracted verbatim from ``fable5.preregistration`` (itself ported from the
apex ``fable8/preregistration.py`` pattern). The canonicalization and hashing
are byte-identical to the fable5 original, so registrations written by either
lineage verify under both. The only additions are the ``spec`` identifier
stamped into NEW registrations (legacy files without it still verify — the
tamper hash is always recomputed from a file's own fields) and an injectable
default clock.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from gauntlet._clock import utc_now_iso

SPEC = "gauntlet/prereg/v1"
EVIDENCE_DIR = Path("evidence")


class PreRegistrationError(Exception):
    """Base class for pre-registration failures (all fail-closed)."""


class PreRegistrationMissingError(PreRegistrationError):
    """No pre-registration file — OOS evaluation is forbidden."""


class PreRegistrationTamperedError(PreRegistrationError):
    """The live config no longer matches the frozen commitment."""


def config_hash(config: dict) -> str:
    """Deterministic sha256 over the strategy configuration."""
    canonical = json.dumps(config, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _canonical(reg: dict) -> str:
    """Canonical JSON of everything except the volatile/self-referential fields."""
    payload = {
        k: v for k, v in reg.items()
        if k not in ("registration_hash", "created_at_utc")
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def default_path(strategy: str) -> Path:
    return EVIDENCE_DIR / f"{strategy}_preregistration.json"


def build_registration(
    strategy: str,
    config: dict,
    *,
    n_trials: int,
    pass_threshold: float,
    survivorship_documented: bool = True,
    survivorship_free: bool = False,
    note: str = "",
    now_iso: str | None = None,
) -> dict:
    """Assemble the pre-registration dict and stamp it with a tamper hash.

    ``now_iso`` lets a caller inject a deterministic timestamp; by default the
    time comes through :mod:`gauntlet._clock` (never a naked ``datetime.now``
    at a call site).
    """
    reg = {
        "spec": SPEC,
        "strategy": strategy,
        "created_at_utc": now_iso or utc_now_iso(),
        "config_hash": config_hash(config),
        "config": config,
        "n_trials": int(n_trials),
        "pass_threshold": float(pass_threshold),
        "survivorship": {
            "survivorship_free": bool(survivorship_free),
            "survivorship_documented": bool(survivorship_documented),
            "note": note,
        },
    }
    reg["registration_hash"] = hashlib.sha256(_canonical(reg).encode("utf-8")).hexdigest()
    return reg


def write_registration(
    strategy: str, config: dict, *, n_trials: int, pass_threshold: float,
    path: Path | str | None = None, **kwargs,
) -> Path:
    p = Path(path) if path is not None else default_path(strategy)
    p.parent.mkdir(parents=True, exist_ok=True)
    reg = build_registration(
        strategy, config, n_trials=n_trials, pass_threshold=pass_threshold, **kwargs
    )
    p.write_text(json.dumps(reg, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return p


def load(path: Path | str) -> dict | None:
    p = Path(path)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def verify(reg: dict, config: dict) -> bool:
    """True iff the frozen commitment still matches the LIVE config.

    Recomputes the internal ``registration_hash`` (catches hand-edits) and the
    live config hash (catches config drift). Any mismatch -> False; the caller
    fails closed. Verification never crashes open.
    """
    if not isinstance(reg, dict):
        return False
    try:
        recomputed = hashlib.sha256(_canonical(reg).encode("utf-8")).hexdigest()
        if reg.get("registration_hash") != recomputed:
            return False
        if reg.get("config_hash") != config_hash(config):
            return False
    except Exception:
        return False
    return True


def require_registration(strategy: str, config: dict, path: Path | str | None = None) -> dict:
    """Load + verify the pre-registration or raise (fail closed). Call this
    before evaluating a strategy on out-of-sample data."""
    p = Path(path) if path is not None else default_path(strategy)
    reg = load(p)
    if reg is None:
        raise PreRegistrationMissingError(
            f"no pre-registration at {p}. Register the config BEFORE the "
            "walk-forward — OOS evaluation against an unregistered config is "
            "forbidden."
        )
    if not verify(reg, config):
        raise PreRegistrationTamperedError(
            f"pre-registration at {p} does not match the live config (or was "
            "hand-edited). Re-register intentionally or restore the committed "
            "config — refusing to evaluate."
        )
    return reg
