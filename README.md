# Gauntlet

Gauntlet is the verification layer a trading-strategy backtest must pass
through before its numbers deserve belief. It does six narrow things:
**ante-hoc pre-registration** — freeze a strategy's configuration hash, trial
count, and pass threshold *before* any out-of-sample data is touched;
a **cumulative trials ledger** — the honest denominator for multiple-testing
deflation, idempotent, append-only, and fail-closed; **evidence statistics** —
Probabilistic and Deflated Sharpe (Bailey & López de Prado 2012) plus the
plain risk metrics they build on; **signed attestations** — machine-checked,
HMAC-signable records that an out-of-sample evaluation happened on realistic
costs for the exact configuration being deployed; a **mechanical go/no-go
gate** — pre-registered `min_*`/`max_*` criteria with no override parameter;
and an **admissible-dataset contract** — point-in-time records, sha256
provenance, and a staleness bound, so unverifiable data is refused. It was
extracted from a live paper-trading system whose predecessor lost real money
by skipping exactly these checks. Stdlib-only, broker-agnostic, Apache-2.0.

## What it does

- Freezes a named strategy's commitment (`config` hash, `n_trials`, pass
  threshold, survivorship disclosure) before out-of-sample evaluation, and
  **fails closed** on any drift, hand-edit, or missing registration.
- Counts every distinct trial ever recorded, across runs, so the
  deflated-Sharpe denominator only ever rises. A corrupt ledger reports a
  large conservative count — damage makes the bar *harder*, never easier.
- Scores a return series against that true denominator: Sharpe, Sortino,
  max drawdown, hit rate, PSR, and Deflated Sharpe — plus alpha/beta,
  information ratio, Calmar, turnover, and per-trade expectancy t-stat.
- Validates attestation records strictly: any missing key, wrong type,
  threshold miss, config mismatch, or signature failure denies. Requiring a
  signature before a verifier is wired denies too (fail closed, by design).
- Gates decisions mechanically: criteria are fixed ahead of time, statistics
  are measured, the verdict is arithmetic. A missing statistic fails its
  criterion — never-measured can never pass. There is no override parameter.
- Refuses inadmissible evidence data: records must be point-in-time and
  timezone-aware, the raw dataset must hash to its recorded provenance, and
  historical data must be re-verified against the exact bytes evaluated.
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
python -m gauntlet attest   --attestation evidence/wf.json --min-dsr 0.95 --expected-config <hex>
python -m gauntlet gate     --stats stats.json --criteria criteria.json   # exit 1 on any unmet bar
python -m gauntlet checksum --file dataset.csv --manifest evidence/dataset_manifest.json
```

Two rules are enforced, not suggested: `register` refuses to overwrite an
existing registration without `--force` (re-registering resets the ante-hoc
freeze and must be a deliberate research decision, never a script side
effect), and `dsr` refuses to run without an explicit trial count or a ledger
— the deflation denominator is never 1 by assumption, and the ledger count
always wins if it is larger.

The same machinery is importable: `gauntlet.prereg`, `gauntlet.ledger`,
`gauntlet.stats`, `gauntlet.attestation`, `gauntlet.gate`,
`gauntlet.data_contract`. HMAC keys for signed attestations are taken from an
environment variable (`--hmac-key-env`), never from the command line.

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
- An attestation's signature proves who produced the record, not that the
  evaluation behind it was sound. The dataset contract proves the bytes are
  unchanged, not that the vendor's data is correct.
- v0.2: the API may change. Not on PyPI; install from this repository.

## Status

v0.2.0 — adds signed attestations, the mechanical gate, and the
admissible-dataset contract, all extracted from the same trading system as
v0.1's pre-registration/ledger/stats core (which it still gates). Distribution
name `gauntlet-verify` (PyPI already has an unrelated `gauntlet`); import name
`gauntlet`. Python ≥ 3.11, zero runtime dependencies. Licensed under
Apache-2.0.

Development checks:

```
pip install -e '.[dev]'
python -m pytest -q
```
