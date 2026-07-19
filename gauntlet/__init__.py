"""Gauntlet — honest strategy-evaluation machinery, extracted from fable5.

Gauntlet is NOT a backtesting library. It is the verification layer a backtest
must pass through before its numbers may be believed:

  * :mod:`gauntlet.prereg` — ante-hoc pre-registration: freeze the strategy
    config hash, the trial count, and the pass threshold BEFORE touching
    out-of-sample data; verification fails closed on drift or tampering.
  * :mod:`gauntlet.ledger` — the cumulative trials ledger: the honest
    denominator for multiple-testing deflation. Idempotent, append-only,
    fail-closed (a corrupt ledger makes the bar harder, never easier).
  * :mod:`gauntlet.stats` — evidence statistics: Probabilistic and Deflated
    Sharpe (Bailey & Lopez de Prado), Sharpe/Sortino/drawdown/hit-rate.

Design rules (identical to the system it was extracted from):
  * every check FAILS CLOSED — missing, corrupt, or tampered evidence denies;
  * no broker, no data vendor, no execution: broker-agnostic by construction;
  * stdlib only — no third-party dependencies.

CLI: ``python -m gauntlet --help`` (register / verify / trials / dsr).
"""

from gauntlet.ledger import DEFAULT_FAILCLOSED_N, TrialsLedger, trial_key
from gauntlet.prereg import (
    PreRegistrationError,
    PreRegistrationMissingError,
    PreRegistrationTamperedError,
    build_registration,
    config_hash,
    require_registration,
    verify,
    write_registration,
)
from gauntlet.stats import (
    deflated_sharpe_ratio,
    hit_rate,
    max_drawdown,
    probabilistic_sharpe_ratio,
    sharpe,
    sortino,
)

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_FAILCLOSED_N",
    "PreRegistrationError",
    "PreRegistrationMissingError",
    "PreRegistrationTamperedError",
    "TrialsLedger",
    "build_registration",
    "config_hash",
    "deflated_sharpe_ratio",
    "hit_rate",
    "max_drawdown",
    "probabilistic_sharpe_ratio",
    "require_registration",
    "sharpe",
    "sortino",
    "trial_key",
    "verify",
    "write_registration",
]
