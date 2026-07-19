"""The ONLY module in gauntlet allowed to read the current time.

Gauntlet inherits fable5's TimeProvider mandate in miniature: business logic
never calls ``datetime.now`` directly, so timestamps are always injectable and
deterministic in tests. Callers that need a reproducible registration pass
``now_iso`` explicitly; everything else routes through here. An executable
lint (see the consumer's test suite) enforces that no other gauntlet module
contains a naked current-time call.
"""

from __future__ import annotations

from datetime import datetime, timezone


def utc_now_iso() -> str:
    """Current wall-clock time as an aware-UTC ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()
