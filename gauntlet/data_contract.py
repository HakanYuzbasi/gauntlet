"""Admissible-dataset contract — evidence data must prove what it is.

A statistic is only as honest as the dataset it was computed on. This module
defines the admissibility contract for evidence data: immutable point-in-time
records with provenance (a sha256 of the raw dataset bytes) and a
pre-registered staleness bound, plus fail-closed verification. Only an
evaluation run over data that satisfies this contract deserves to feed a gate.

Nothing here fabricates data. The caller supplies real records; this module is
the gate a dataset must pass through, and the fail-closed logic that refuses
everything else.

Generalized from ``fable5.research.option_chain`` (the option-chain evidence
contract that keeps a modeled-price backtest from ever authorizing deployment)
with the option-specific quote fields and fill economics stripped out. Records
are duck-typed: anything with a timezone-aware ``as_of`` attribute qualifies,
so domain packages define their own validated record types and reuse the
provenance/staleness machinery unchanged.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from gauntlet._clock import utc_now_iso


class DataContractError(Exception):
    """Base class for dataset admissibility failures (all fail-closed)."""


def sha256_hex(raw_bytes: bytes) -> str:
    """The provenance hash of a raw dataset — hash the exact bytes you keep."""
    return hashlib.sha256(raw_bytes).hexdigest()


def _is_sha256_hex(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
        return True
    except ValueError:
        return False


@dataclass(frozen=True, slots=True)
class Provenance:
    """Where the dataset came from and proof it hasn't changed."""

    source: str                 # e.g. 'orats', 'cboe_datashop', vendor name
    retrieved_at: str           # ISO-8601, when the dataset was pulled
    dataset_sha256: str         # hash of the raw dataset bytes

    def verify(self, raw_bytes: bytes) -> bool:
        """True iff ``raw_bytes`` hashes to the recorded ``dataset_sha256``."""
        if not _is_sha256_hex(self.dataset_sha256):
            return False
        return sha256_hex(raw_bytes) == self.dataset_sha256


@dataclass(frozen=True, slots=True)
class StalenessPolicy:
    """Pre-registered freshness bound for live evaluation.

    Frozen ahead of time so "how old may evidence be" is a research decision,
    never a run-time convenience.
    """

    max_staleness_days: float = 1.0

    def __post_init__(self) -> None:
        if self.max_staleness_days < 0:
            raise DataContractError(
                f"invalid max_staleness_days {self.max_staleness_days}"
            )

    def as_dict(self) -> dict:
        return {"max_staleness_days": self.max_staleness_days}


def _record_as_of(record: object, index: int) -> datetime:
    as_of = getattr(record, "as_of", None)
    if not isinstance(as_of, datetime):
        raise DataContractError(
            f"record {index} has no datetime 'as_of' — not a point-in-time record"
        )
    if as_of.tzinfo is None:
        raise DataContractError(
            f"record {index} as_of is timezone-naive — event-time must be unambiguous"
        )
    return as_of


@dataclass(frozen=True, slots=True)
class Snapshot:
    """An immutable point-in-time dataset plus its provenance and policy.

    ``records`` may be any objects carrying a timezone-aware ``as_of``
    attribute (domain packages define their own validated record types).
    """

    records: tuple
    provenance: Provenance
    policy: StalenessPolicy

    def assert_admissible(self, now: datetime, raw_bytes: bytes | None = None) -> None:
        """Fail closed unless the snapshot is fresh, verified, and non-empty.

        Raises :class:`DataContractError` on any problem — a caller's gate
        treats a raised error as a denial with the error as the reason.
        """
        if not self.records:
            raise DataContractError("empty dataset — cannot evaluate")
        if now.tzinfo is None:
            raise DataContractError("now must be timezone-aware")
        # freshness: the newest record must be within the policy's bound
        newest = max(_record_as_of(r, i) for i, r in enumerate(self.records))
        age_days = (now - newest).total_seconds() / 86400.0
        if age_days > self.policy.max_staleness_days:
            raise DataContractError(
                f"stale dataset: newest record {age_days:.1f}d old > "
                f"{self.policy.max_staleness_days}d bound"
            )
        # provenance: if the raw bytes are supplied, the hash must match
        if raw_bytes is not None and not self.provenance.verify(raw_bytes):
            raise DataContractError("provenance hash mismatch — dataset not verified")
        if not _is_sha256_hex(self.provenance.dataset_sha256):
            raise DataContractError("provenance dataset_sha256 missing/malformed")

    def assert_admissible_historical(self, raw_bytes: bytes) -> None:
        """Fail closed unless a HISTORICAL dataset is verified and non-empty.

        Wall-clock freshness (:meth:`assert_admissible`) is meaningless for a
        historical dataset whose records are years old by construction. What
        replaces it is STRICTER provenance: the raw dataset bytes are MANDATORY
        at evaluation time and must hash to the recorded provenance — you
        cannot evaluate historical evidence without re-verifying the exact
        file. Within-dataset continuity is the evaluating backtest's job.
        """
        if not self.records:
            raise DataContractError("empty dataset — cannot evaluate")
        for i, record in enumerate(self.records):
            _record_as_of(record, i)
        if not _is_sha256_hex(self.provenance.dataset_sha256):
            raise DataContractError("provenance dataset_sha256 missing/malformed")
        if raw_bytes is None:
            raise DataContractError(
                "historical evaluation requires the raw dataset bytes for "
                "provenance re-verification"
            )
        if not self.provenance.verify(raw_bytes):
            raise DataContractError("provenance hash mismatch — dataset not verified")


def load_snapshot(
    records: Sequence,
    *,
    source: str,
    dataset_sha256: str,
    retrieved_at: str | None = None,
    policy: StalenessPolicy | None = None,
) -> Snapshot:
    """Assemble a snapshot; the caller supplies real, provenance-bearing data."""
    prov = Provenance(
        source=source,
        retrieved_at=retrieved_at or utc_now_iso(),
        dataset_sha256=dataset_sha256,
    )
    return Snapshot(
        records=tuple(records),
        provenance=prov,
        policy=policy or StalenessPolicy(),
    )


def write_manifest(snapshot: Snapshot, path: str | Path, extra: dict | None = None) -> Path:
    """Write a non-secret dataset manifest (bookkeeping for an evidence dir)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    dates = sorted(
        {
            _record_as_of(r, i).astimezone(timezone.utc).date().isoformat()
            for i, r in enumerate(snapshot.records)
        }
    )
    manifest = {
        "source": snapshot.provenance.source,
        "retrieved_at": snapshot.provenance.retrieved_at,
        "dataset_sha256": snapshot.provenance.dataset_sha256,
        "rows": len(snapshot.records),
        "first_date": dates[0] if dates else None,
        "last_date": dates[-1] if dates else None,
        "policy": snapshot.policy.as_dict(),
    }
    if extra:
        for key, value in extra.items():
            manifest.setdefault(key, value)
    p.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return p
