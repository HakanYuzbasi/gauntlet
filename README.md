# Gauntlet

Gauntlet is the verification layer a trading-strategy backtest must pass
through before its numbers deserve belief. It does three narrow things:
**ante-hoc pre-registration** — freeze a strategy's configuration hash, trial
count, and pass threshold *before* any out-of-sample data is touched;
a **cumulative trials ledger** — the honest denominator for multiple-testing
deflation, idempotent, append-only, and fail-closed; and **evidence
statistics** — Probabilistic and Deflated Sharpe (Bailey & López de Prado
2012) plus the plain risk metrics they build on. It was extracted from a live
paper-trading system whose predecessor lost real money by skipping exactly
these checks. Stdlib-only, broker-agnostic, Apache-2.0.

## What it does

- Freezes a named strategy's commitment (`config` hash, `n_trials`, pass
  threshold, survivorship disclosure) before out-of-sample evaluation, and
  **fails closed** on any drift, hand-edit, or missing registration.
- Counts every distinct trial ever recorded, across runs, so the
  deflated-Sharpe denominator only ever rises. A corrupt ledger reports a
  large conservative count — damage makes the bar *harder*, never easier.
- Scores a return series against that true denominator: Sharpe, Sortino,
  max drawdown, hit rate, PSR, and Deflated Sharpe.
- Acts as a CI/Makefile guard: every command exits non-zero on refusal or
  fail-closed denial.

## What it does not do

- Run backtests, fetch market data, talk to brokers, or place orders.
- Produce trading signals or make a strategy profitable.
- Certify code: pre-registration binds a *configuration hash*, not your
  codebase.
- Count trials you never record.

## Usage

```
pip install "gauntlet-verify @ git+https://github.com/HakanYuzbasi/gauntlet"
```

```
python -m gauntlet register --strategy mom_v1 --config cfg.json --n-trials 25 --pass-threshold 0.95
python -m gauntlet verify   --strategy mom_v1 --config cfg.json     # exit 1 on drift/tamper
python -m gauntlet trials   --ledger trials.jsonl
python -m gauntlet dsr      --returns oos_returns.json --ledger trials.jsonl
```

Two rules are enforced, not suggested: `register` refuses to overwrite an
existing registration without `--force` (re-registering resets the ante-hoc
freeze and must be a deliberate research decision, never a script side
effect), and `dsr` refuses to run without an explicit trial count or a ledger
— the deflation denominator is never 1 by assumption, and the ledger count
always wins if it is larger.

The same machinery is importable: `gauntlet.prereg`, `gauntlet.ledger`,
`gauntlet.stats`.

## Why trust it

Every check fails closed: missing, corrupt, or tampered evidence denies —
verification never crashes open. The code was not written as a library
first; it was extracted from, and still gates, a real trading system, and its
registration format remains byte-compatible with the evidence files that
system froze before the extraction. No adoption, benchmark, or performance
claims are made.

## Limitations

- Gauntlet cannot make a bad strategy good. It exists to stop you from
  believing a bad one is good.
- The ledger counts what you record. Corruption is detected and punished;
  *omission is not* — an incomplete ledger silently understates the true
  search and weakens deflation.
- Pre-registration freezes configuration, not code. Changing the code while
  holding the config constant is not detected.
- Backtest and paper statistics are operational evidence, not profitability
  proof, unless the caller models costs, slippage, and market impact.
- v0.1: the API may change. Not on PyPI; install from this repository.

## Status

v0.1.0 — first standalone release. Distribution name `gauntlet-verify` (PyPI
already has an unrelated `gauntlet`); import name `gauntlet`. Python ≥ 3.11,
zero runtime dependencies. Licensed under Apache-2.0.

Development checks:

```
pip install -e '.[dev]'
python -m pytest -q
```
