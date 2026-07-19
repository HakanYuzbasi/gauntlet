"""Cumulative trials ledger — the honest denominator for the deflated Sharpe.

The Deflated Sharpe Ratio only defends against multiple testing if ``n_trials``
reflects the TRUE cumulative search, not the one candidate a single run happens
to evaluate. Scoring candidates one at a time (``n_trials`` = 1, where DSR
collapses to PSR) is exactly how a gauntlet gets gamed by *procedure* rather
than edge. This ledger persists every distinct trial across runs so the
deflation count is cumulative.

Extracted verbatim from ``fable5.trials_ledger`` (itself ported from the apex
``quant_system/research/trials_ledger.py``). Storage is JSON-lines.

Key properties:
  * Idempotent — re-recording an identical (strategy, params, window) key never
    inflates N.
  * Append-only — history is never rewritten; a new key is one new line.
  * FAIL-CLOSED — a missing file is a legitimate fresh start (N grows as trials
    record), but a *corrupt/unreadable* file returns a large conservative N
    (default 1000) so a damaged ledger makes the bar HARDER, never easier.
    Recording is skipped on corruption so a damaged file isn't worsened.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

DEFAULT_FAILCLOSED_N = 1000


def trial_key(name: str, kind: str, mode: str, meta: dict | None = None) -> str:
    """Stable id for a (strategy, params/window) trial.

    ``meta`` (e.g. cost_bps, window) makes cost sweeps and window choices
    distinct trials, while day-to-day data-length jitter — deliberately NOT in
    the key — does not inflate the count, preserving idempotency across re-runs.
    """
    sig = json.dumps(meta or {}, sort_keys=True, default=str)
    return hashlib.sha256(f"{name}|{kind}|{mode}|{sig}".encode()).hexdigest()[:16]


class TrialsLedger:
    def __init__(self, path: str | Path, failclosed_n: int = DEFAULT_FAILCLOSED_N) -> None:
        self.path = Path(path)
        self._failclosed_n = int(failclosed_n)

    def _rows(self) -> list[dict] | None:
        """All rows, or None if the file exists but is unreadable/corrupt."""
        if not self.path.exists():
            return []
        try:
            rows = []
            for line in self.path.read_text().splitlines():
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
            return rows
        except Exception:  # corrupt -> caller fails closed
            return None

    def record(
        self, key: str, sr_ann: float, *, name: str = "", meta: dict | None = None
    ) -> bool:
        """Append a trial if its key is new. Returns True iff a new row was
        written. No-op on a corrupt ledger (so corruption isn't compounded) and
        on a duplicate key."""
        rows = self._rows()
        if rows is None:
            return False
        if any(r.get("key") == key for r in rows):
            return False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            row = {"key": key, "sr_ann": float(sr_ann), "name": name, "meta": meta or {}}
            with self.path.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
            return True
        except Exception:  # bookkeeping must never break evaluation
            return False

    def cumulative_n(self) -> int:
        """Distinct cumulative trial count (0 on a clean/empty ledger — the DSR
        call site floors to >=1). Corrupt -> large conservative N (fail-closed)."""
        rows = self._rows()
        if rows is None:
            return self._failclosed_n
        return len({r.get("key") for r in rows})

    def trial_sharpes(self) -> list[float]:
        """One annualised Sharpe per distinct trial (measured dispersion)."""
        rows = self._rows()
        if rows is None:
            return []
        by_key: dict[str, float] = {}
        for r in rows:
            try:
                by_key[r["key"]] = float(r.get("sr_ann", 0.0))
            except (TypeError, ValueError):
                continue
        return [v for v in by_key.values() if math.isfinite(v)]
