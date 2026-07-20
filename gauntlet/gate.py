"""Mechanical go/no-go gate over pre-registered numeric criteria — HARD-LOCKED.

A gate is the last step of an honest evaluation: the thresholds were fixed
ahead of time (a plain dict, a pre-registration's ``config``, a versioned
parameter table), the observed statistics are measured, and the decision is
mechanical. :meth:`Gate.assert_allowed` raises :class:`GateError` unless every
criterion passes and — when evidence is demanded — a valid attestation exists
for the exact deployed configuration.

There is intentionally NO override parameter. The only unlock is meeting the
pre-registered criteria; the moment a gate grows a bypass it stops being a
gate. Everything fails closed: a missing statistic, a non-finite value, an
unparseable threshold, or an empty criteria set all DENY.

Generalized from ``fable5.live_gate`` (the gate that hard-locks live trading
in the system gauntlet was extracted from), with the parameter-store coupling
replaced by a plain criteria mapping using the ``min_*`` / ``max_*`` naming
convention: ``min_sharpe: 1.0`` demands ``stats["sharpe"] >= 1.0``,
``max_unresolved_reconciliations: 0`` demands ``<= 0``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from gauntlet.attestation import SignatureVerifier, validate_attestation


class GateError(Exception):
    """The gate refused. The message lists every unmet criterion."""


@dataclass(frozen=True, slots=True)
class GateResult:
    passed: bool
    failures: tuple[str, ...]


class Gate:
    """Evaluate observed statistics against pre-registered thresholds.

    ``criteria`` maps ``min_<stat>`` / ``max_<stat>`` names to numeric
    thresholds. Construction fails closed: an empty criteria set (a gate that
    approves everything), a key without a ``min_``/``max_`` prefix, or a
    non-numeric threshold each raise :class:`GateError` immediately — a
    malformed gate must never run and silently approve.
    """

    def __init__(self, criteria: Mapping[str, float]) -> None:
        if not criteria:
            raise GateError("empty criteria — a gate with no criteria approves everything")
        parsed: list[tuple[str, str, float]] = []
        for name, threshold in criteria.items():
            if name.startswith("min_"):
                kind, stat = "min", name[4:]
            elif name.startswith("max_"):
                kind, stat = "max", name[4:]
            else:
                raise GateError(
                    f"criterion {name!r} must start with 'min_' or 'max_'"
                )
            if not stat:
                raise GateError(f"criterion {name!r} names no statistic")
            try:
                if isinstance(threshold, bool):
                    raise TypeError("bool is not a threshold")
                value = float(threshold)
            except (TypeError, ValueError):
                raise GateError(f"criterion {name!r} threshold {threshold!r} is not numeric")
            if not math.isfinite(value):
                raise GateError(f"criterion {name!r} threshold must be finite")
            parsed.append((kind, stat, value))
        self._criteria = tuple(parsed)

    def evaluate(self, stats: Mapping[str, float | None]) -> tuple[str, ...]:
        """Failure strings for every unmet criterion (empty tuple == pass).

        A statistic that is absent, ``None``, non-numeric, or non-finite fails
        its criterion — never-measured can never pass.
        """
        failures: list[str] = []
        for kind, stat, threshold in self._criteria:
            observed = stats.get(stat)
            try:
                if observed is None or isinstance(observed, bool):
                    raise TypeError
                value = float(observed)
                if not math.isfinite(value):
                    raise ValueError
            except (TypeError, ValueError):
                failures.append(
                    f"{stat} {observed!r} is not a measured number "
                    f"(required {'>=' if kind == 'min' else '<='} {threshold})"
                )
                continue
            if kind == "min" and value < threshold:
                failures.append(f"{stat} {value} < required {threshold}")
            elif kind == "max" and value > threshold:
                failures.append(f"{stat} {value} > allowed {threshold}")
        return tuple(failures)

    def assert_allowed(
        self,
        stats: Mapping[str, float | None],
        *,
        attestation_path: Path | str | None = None,
        expected_deployed_config: str | None = None,
        min_oos_deflated_sharpe: float | None = None,
        require_signature: bool = False,
        signature_verifier: SignatureVerifier | None = None,
    ) -> GateResult:
        """Raise :class:`GateError` unless every criterion passes — and, when
        ``attestation_path`` is given, the attestation validates for the exact
        ``expected_deployed_config`` and ``min_oos_deflated_sharpe``.

        Demanding an attestation without supplying both of its parameters is
        itself a failure (fail closed), not a default.
        """
        failures: list[str] = list(self.evaluate(stats))

        if attestation_path is not None:
            if expected_deployed_config is None or min_oos_deflated_sharpe is None:
                failures.append(
                    "attestation demanded but expected_deployed_config and "
                    "min_oos_deflated_sharpe were not both supplied"
                )
            else:
                attestation = validate_attestation(
                    Path(attestation_path),
                    min_oos_deflated_sharpe=float(min_oos_deflated_sharpe),
                    expected_deployed_config=expected_deployed_config,
                    require_signature=require_signature,
                    signature_verifier=signature_verifier,
                )
                if not attestation.valid:
                    failures.extend(f"attestation: {reason}" for reason in attestation.failures)

        if failures:
            raise GateError(
                "gate refused (no override exists); unmet criteria: " + "; ".join(failures)
            )
        return GateResult(passed=True, failures=())
