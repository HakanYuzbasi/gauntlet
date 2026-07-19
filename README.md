# Gauntlet

Honest strategy-evaluation machinery, extracted from a live paper-trading
system (fable5) whose predecessor lost real money by skipping exactly these
checks.

Gauntlet is **not** a backtesting library. It is the verification layer a
backtest must pass through before its numbers may be believed:

| Module | What it enforces |
|---|---|
| `gauntlet.prereg` | **Ante-hoc pre-registration.** The strategy config hash, trial count, and pass threshold are frozen *before* any out-of-sample data is touched. Verification recomputes both the tamper hash and the live config hash and **fails closed** on any mismatch. |
| `gauntlet.ledger` | **Cumulative trials ledger.** The deflation denominator is the true, ever-growing count of everything ever tried — idempotent per trial key, append-only, and fail-closed: a corrupt ledger reports a large conservative N, so damage makes the bar *harder*, never easier. |
| `gauntlet.stats` | **Evidence statistics.** Probabilistic and Deflated Sharpe (Bailey & López de Prado 2012), plus Sharpe / Sortino / max-drawdown / hit-rate. Stdlib-only, plain sequences in, numbers out. |

## Design rules

- **Fail closed, always.** Missing, corrupt, or tampered evidence denies.
- **Broker-agnostic by construction.** No broker, no data vendor, no
  execution, no third-party dependencies. Bring your own backtest; Gauntlet
  decides whether its output is admissible evidence.
- **The denominator is never 1 by assumption.** `gauntlet dsr` refuses to run
  without an explicit trial count or a ledger, and the ledger count always
  wins if it is larger.

## CLI

```
python -m gauntlet register --strategy mom_v1 --config cfg.json --n-trials 25 --pass-threshold 0.95
python -m gauntlet verify   --strategy mom_v1 --config cfg.json     # exit 1 on drift/tamper
python -m gauntlet trials   --ledger trials.jsonl
python -m gauntlet dsr      --returns oos_returns.json --ledger trials.jsonl
```

`register` refuses to overwrite an existing registration without `--force`:
re-registering resets the ante-hoc freeze and must be a deliberate research
decision, never a script side effect.

## Status

v0.1 — split-ready extraction. This directory is shaped as a standalone repo
root (`pyproject.toml`, `gauntlet/` package, `tests/`, CI workflow) but still
lives inside the fable5 tree, which is consumer #1: fable5's
`preregistration`, `trials_ledger`, and pure-metrics modules delegate here,
byte-compatible with previously frozen evidence files, with re-export
identity enforced by test. The distribution name is `gauntlet-verify` (PyPI
already has a `gauntlet`); the import name is `gauntlet`.

Public release is deliberately blocked until a license is chosen. No
adoption, benchmark, or performance claims are made.

Standalone checks from this directory:

```
pip install -e '.[dev]'
python -m pytest -q
```
