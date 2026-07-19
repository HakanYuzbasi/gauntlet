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
    Sharpe (Bailey & Lopez de Prado), Sharpe/Sortino/drawdown/hit-rate,
    alpha/beta, information and Calmar ratios, expectancy t-stat.
  * :mod:`gauntlet.attestation` — signed, fail-closed attestation records:
    machine-checked proof that an out-of-sample evaluation happened, on
    realistic costs, for the EXACT configuration being deployed.
  * :mod:`gauntlet.gate` — the mechanical go/no-go gate: pre-registered
    ``min_*``/``max_*`` criteria plus an optional attestation demand; no
    override parameter exists.
  * :mod:`gauntlet.data_contract` — the admissible-dataset contract:
    point-in-time records, sha256 provenance, pre-registered staleness bound;
    unverifiable data is refused.

Design rules (identical to the system it was extracted from):
  * every check FAILS CLOSED — missing, corrupt, or tampered evidence denies;
  * no broker, no data vendor, no execution: broker-agnostic by construction;
  * stdlib only — no third-party dependencies.

CLI: ``python -m gauntlet --help``
(register / verify / trials / dsr / attest / gate / checksum).
"""

from gauntlet.attestation import (
    AttestationResult,
    SignatureVerifier,
    build_attestation,
    deployment_config_id,
    make_hmac_verifier,
    sign_payload,
    validate_attestation,
    write_attestation,
)
from gauntlet.data_contract import (
    DataContractError,
    Provenance,
    Snapshot,
    StalenessPolicy,
    load_snapshot,
    sha256_hex,
    write_manifest,
)
from gauntlet.gate import Gate, GateError, GateResult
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
    align_returns,
    alpha_beta,
    benchmark_returns_buy_and_hold,
    calmar_ratio,
    daily_returns_from_equity,
    dated_returns_from_equity,
    deflated_sharpe_ratio,
    expectancy_tstat,
    hit_rate,
    information_ratio,
    max_drawdown,
    probabilistic_sharpe_ratio,
    sharpe,
    sortino,
    turnover,
)

__version__ = "0.2.0"

__all__ = [
    "AttestationResult",
    "DEFAULT_FAILCLOSED_N",
    "DataContractError",
    "Gate",
    "GateError",
    "GateResult",
    "PreRegistrationError",
    "PreRegistrationMissingError",
    "PreRegistrationTamperedError",
    "Provenance",
    "SignatureVerifier",
    "Snapshot",
    "StalenessPolicy",
    "TrialsLedger",
    "align_returns",
    "alpha_beta",
    "benchmark_returns_buy_and_hold",
    "build_attestation",
    "build_registration",
    "calmar_ratio",
    "config_hash",
    "daily_returns_from_equity",
    "dated_returns_from_equity",
    "deflated_sharpe_ratio",
    "deployment_config_id",
    "expectancy_tstat",
    "hit_rate",
    "information_ratio",
    "load_snapshot",
    "make_hmac_verifier",
    "max_drawdown",
    "probabilistic_sharpe_ratio",
    "require_registration",
    "sha256_hex",
    "sharpe",
    "sign_payload",
    "sortino",
    "trial_key",
    "turnover",
    "validate_attestation",
    "verify",
    "write_attestation",
    "write_manifest",
    "write_registration",
]
