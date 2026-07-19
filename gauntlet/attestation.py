"""Signed, fail-closed attestation records — evidence that unlocks a decision.

An attestation is the machine-checked record that an out-of-sample evaluation
actually happened, on realistic costs, on survivorship-documented data, for the
EXACT configuration being deployed. Whatever the decision it guards (going
live, scaling a sleeve, promoting a model), the record is deliberately strict
and **fails closed**: any missing key, wrong type, bad value, parse error,
threshold miss, config mismatch, or signature failure denies.

There is intentionally NO environment-variable or config override. The
attestation file is the only unlock, and it must describe a run on the exact
parameter set being launched (``deployed_config``), so you cannot validate one
configuration and deploy another.

Extracted from ``fable5.attestation`` (the module that hard-locks live trading
in the system gauntlet was built for). Validation is byte-compatible with the
attestation JSON files that system froze before the extraction; the only
additions are the ``spec`` identifier stamped into NEW records by
:func:`build_attestation` (legacy files without it still validate) and the
builder itself.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from gauntlet._clock import utc_now_iso

SPEC = "gauntlet/attestation/v1"
DEFAULT_ATTESTATION_PATH = Path("evidence/walk_forward_attestation.json")

# field -> expected python type(s). ``survivorship_free`` is handled specially
# (bool is a subclass of int, so it needs an exact-bool check).
_REQUIRED_FIELDS: dict[str, type | tuple[type, ...]] = {
    "oos_deflated_sharpe": (int, float),
    "cost_model": str,
    "survivorship_free": bool,
    "deployed_config": str,
    "data_sha256": str,
    "generated_at": str,
}

# A signature verifier takes the payload (without the signature field) and the
# signature string, returning True iff valid. The default rejects everything so
# that requiring a signature before a real verifier is wired fails CLOSED.
SignatureVerifier = Callable[[dict, str], bool]


def _reject_all(_payload: dict, _signature: str) -> bool:
    return False


def _canonical_unsigned(payload: dict) -> bytes:
    """Deterministic bytes of the payload WITHOUT its signature field."""
    body = {k: v for k, v in payload.items() if k != "signature"}
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_payload(payload: dict, key: str) -> str:
    """HMAC-SHA256 over the canonical unsigned payload. Production unlocking
    should require a signature so only attestations produced with the secret
    key (i.e. by an authorized evidence run) can unlock the decision —
    synthetic or unauthorized attestations cannot."""
    return hmac.new(key.encode("utf-8"), _canonical_unsigned(payload), hashlib.sha256).hexdigest()


def make_hmac_verifier(key: str) -> SignatureVerifier:
    """Verifier for :func:`validate_attestation`'s ``signature_verifier`` hook."""
    def verify(unsigned_body: dict, signature: str) -> bool:
        expected = hmac.new(
            key.encode("utf-8"),
            json.dumps(unsigned_body, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, str(signature))
    return verify


@dataclass(frozen=True, slots=True)
class AttestationResult:
    valid: bool
    failures: tuple[str, ...]
    payload: dict | None = None


def _is_sha256_hex(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
        return True
    except ValueError:
        return False


def deployment_config_id(param_rows: list[tuple[str, str, str]], extra: str = "") -> str:
    """Stable sha256 fingerprint of the launch configuration.

    ``param_rows`` are ``(scope, key, value_json)`` tuples from whatever holds
    the deployed parameters. Any parameter change produces a different id, so a
    prior attestation is invalidated — you cannot validate one configuration
    and deploy a tweaked one. ``extra`` lets callers fold in code/strategy
    identity.
    """
    canonical = json.dumps(sorted(param_rows), separators=(",", ":")) + "|" + extra
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_attestation(
    *,
    oos_deflated_sharpe: float,
    deployed_config: str,
    data_sha256: str,
    cost_model: str = "realistic",
    survivorship_free: bool = True,
    generated_at: str | None = None,
    signing_key: str | None = None,
    extra_fields: dict | None = None,
) -> dict:
    """Assemble a NEW attestation payload (optionally signed).

    This is a convenience for evidence-producing jobs; it stamps the ``spec``
    identifier. It does NOT make the payload valid — a payload that misses the
    caller's thresholds still fails :func:`validate_attestation`, which is the
    point: the builder records what happened, the validator decides.
    """
    payload: dict = dict(extra_fields or {})
    payload.update(
        {
            "spec": SPEC,
            "oos_deflated_sharpe": float(oos_deflated_sharpe),
            "cost_model": cost_model,
            "survivorship_free": bool(survivorship_free),
            "deployed_config": deployed_config,
            "data_sha256": data_sha256,
            "generated_at": generated_at or utc_now_iso(),
        }
    )
    payload.pop("signature", None)
    if signing_key is not None:
        payload["signature"] = sign_payload(payload, signing_key)
    return payload


def write_attestation(payload: dict, path: Path | str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return p


def validate_attestation(
    path: Path | str,
    *,
    min_oos_deflated_sharpe: float,
    expected_deployed_config: str,
    require_signature: bool = False,
    signature_verifier: SignatureVerifier | None = None,
) -> AttestationResult:
    """Validate the attestation file. Returns ``valid=False`` with reasons on
    any problem; never raises for an invalid file (fail closed, never crash)."""
    path = Path(path)
    # 1. file must exist and be a regular file
    if not path.exists() or not path.is_file():
        return AttestationResult(False, (f"attestation file missing at {path}",))

    # 2. readable + parseable JSON object
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        return AttestationResult(False, (f"attestation unreadable: {exc!r}",))
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, ValueError) as exc:
        return AttestationResult(False, (f"attestation is not valid JSON: {exc}",))
    if not isinstance(payload, dict):
        return AttestationResult(False, ("attestation JSON is not an object",))

    # 3. required keys present with correct types (collect ALL type errors)
    failures: list[str] = []
    for key, expected in _REQUIRED_FIELDS.items():
        if key not in payload:
            failures.append(f"missing required field {key!r}")
            continue
        value = payload[key]
        if key == "survivorship_free":
            if not isinstance(value, bool):
                failures.append("survivorship_free must be a boolean")
        elif expected == (int, float):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                failures.append(f"{key} must be a number")
        elif not isinstance(value, expected):  # type: ignore[arg-type]
            type_name = getattr(expected, "__name__", str(expected))
            failures.append(f"{key} must be a {type_name}")
    if failures:  # can't safely check values until types are sound
        return AttestationResult(False, tuple(failures), payload)

    # 4. value rules
    if payload["survivorship_free"] is not True:
        failures.append("survivorship_free must be true")
    if payload["cost_model"] != "realistic":
        failures.append(f"cost_model must be 'realistic', got {payload['cost_model']!r}")
    sharpe = float(payload["oos_deflated_sharpe"])
    if not math.isfinite(sharpe):
        failures.append("oos_deflated_sharpe must be finite")
    elif sharpe < min_oos_deflated_sharpe:
        failures.append(
            f"oos_deflated_sharpe {sharpe} < required {min_oos_deflated_sharpe}"
        )
    if not _is_sha256_hex(payload["data_sha256"]):
        failures.append("data_sha256 must be a 64-char hex string")
    if payload["deployed_config"] != expected_deployed_config:
        failures.append("deployed_config does not match the runtime configuration")
    try:
        datetime.fromisoformat(str(payload["generated_at"]).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        failures.append("generated_at is not a valid ISO-8601 timestamp")

    # 5. signature (optional today, structured so it can be required cleanly)
    signature = payload.get("signature")
    if require_signature:
        if not isinstance(signature, str) or not signature:
            failures.append("signature required but missing")
        else:
            verifier = signature_verifier or _reject_all
            unsigned = {k: v for k, v in payload.items() if k != "signature"}
            try:
                ok = bool(verifier(unsigned, signature))
            except Exception as exc:  # a broken verifier denies (fail closed)
                ok = False
                failures.append(f"signature verification error: {exc!r}")
            if not ok and "signature verification error" not in " ".join(failures):
                failures.append("signature verification failed")
    elif signature is not None and not isinstance(signature, str):
        failures.append("signature must be a string when present")

    if failures:
        return AttestationResult(False, tuple(failures), payload)
    return AttestationResult(True, (), payload)
