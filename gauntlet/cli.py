"""Gauntlet CLI — register, verify, count trials, deflate.

``python -m gauntlet <command>``. Every command is read-only except
``register``, and every verification failure exits non-zero — the CLI is
usable as a fail-closed guard in a Makefile or CI pipeline:

  gauntlet register --strategy s --config cfg.json --n-trials 25 --pass-threshold 0.95
  gauntlet verify   --strategy s --config cfg.json          # exit 1 on drift
  gauntlet trials   --ledger trials.jsonl
  gauntlet dsr      --returns oos.json --ledger trials.jsonl

``register`` refuses to overwrite an existing registration without ``--force``:
a re-registration is a real research event and must be explicit, never an
accidental side effect of re-running a script.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from gauntlet import ledger as ledger_mod
from gauntlet import prereg, stats


def _load_config(path: str) -> dict:
    try:
        config = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"error: cannot read config {path!r}: {exc}")
    if not isinstance(config, dict):
        raise SystemExit(f"error: config {path!r} must be a JSON object")
    return config


def _load_returns(path: str) -> list[float]:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise SystemExit(f"error: cannot read returns {path!r}: {exc}")
    try:
        parsed = json.loads(text)
        if not isinstance(parsed, list):
            raise SystemExit(f"error: returns {path!r} must be a JSON array or plain floats")
        return [float(v) for v in parsed]
    except json.JSONDecodeError:
        try:
            return [float(tok) for tok in text.split()]
        except ValueError:
            raise SystemExit(f"error: returns {path!r} must be a JSON array or plain floats")
    except (TypeError, ValueError):
        raise SystemExit(f"error: returns {path!r} contains non-numeric values")


def _registration_path(args) -> Path:
    return Path(args.path) if args.path else prereg.default_path(args.strategy)


def _cmd_register(args) -> int:
    config = _load_config(args.config)
    path = _registration_path(args)
    if path.exists() and not args.force:
        print(
            f"REFUSED: registration already exists at {path}. Re-registering "
            "resets the ante-hoc freeze — pass --force only if that is a "
            "deliberate research decision.",
            file=sys.stderr,
        )
        return 1
    prereg.write_registration(
        args.strategy,
        config,
        n_trials=args.n_trials,
        pass_threshold=args.pass_threshold,
        survivorship_free=args.survivorship_free,
        note=args.note,
        path=path,
    )
    reg = prereg.load(path)
    print(f"registered: {path}")
    print(f"  spec           : {reg['spec']}")
    print(f"  config_hash    : {reg['config_hash']}")
    print(f"  n_trials       : {reg['n_trials']}")
    print(f"  pass_threshold : {reg['pass_threshold']}")
    return 0


def _cmd_verify(args) -> int:
    config = _load_config(args.config)
    path = _registration_path(args)
    try:
        reg = prereg.require_registration(args.strategy, config, path=path)
    except prereg.PreRegistrationError as exc:
        print(f"FAIL (closed): {exc}", file=sys.stderr)
        return 1
    print(f"OK: {path}")
    print(f"  config_hash    : {reg['config_hash']}")
    print(f"  n_trials       : {reg['n_trials']}")
    print(f"  pass_threshold : {reg['pass_threshold']}")
    return 0


def _cmd_trials(args) -> int:
    ledger = ledger_mod.TrialsLedger(args.ledger)
    n = ledger.cumulative_n()
    sharpes = ledger.trial_sharpes()
    print(f"ledger        : {args.ledger}")
    print(f"cumulative N  : {n}")
    if n and not sharpes and Path(args.ledger).exists():
        # cumulative_n > 0 with no readable sharpes and an existing file is
        # the fail-closed corruption path — say so instead of a bare number.
        print("status        : CORRUPT ledger — conservative fail-closed count in effect")
        return 1
    if sharpes:
        print(f"trial sharpes : min={min(sharpes):.3f} max={max(sharpes):.3f}")
    return 0


def _cmd_dsr(args) -> int:
    returns = _load_returns(args.returns)
    n_trials = args.n_trials or 0
    if args.ledger:
        # never fewer trials than the cumulative ledger says — the whole point
        n_trials = max(n_trials, ledger_mod.TrialsLedger(args.ledger).cumulative_n())
    if n_trials < 1:
        print(
            "error: provide --n-trials and/or --ledger (the deflation "
            "denominator may never be assumed to be 1)",
            file=sys.stderr,
        )
        return 1
    sr = stats.sharpe(returns)
    psr = stats.probabilistic_sharpe_ratio(returns)
    dsr = stats.deflated_sharpe_ratio(returns, n_trials=n_trials)
    print(f"observations   : {len(returns)}")
    print(f"n_trials       : {n_trials}")
    print(f"sharpe (ann)   : {'n/a' if sr is None else f'{sr:.4f}'}")
    print(f"psr            : {'n/a' if psr is None else f'{psr:.4f}'}")
    print(f"deflated sharpe: {'n/a' if dsr is None else f'{dsr:.4f}'}")
    if dsr is None:
        print("verdict        : NOT EVALUABLE (insufficient/degenerate series)")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gauntlet",
        description="Honest strategy-evaluation machinery: pre-registration, "
        "cumulative trials ledger, deflated-Sharpe evidence.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_reg = sub.add_parser("register", help="freeze a strategy config ante hoc")
    p_reg.add_argument("--strategy", required=True)
    p_reg.add_argument("--config", required=True, help="path to the config JSON object")
    p_reg.add_argument("--n-trials", type=int, required=True,
                       help="pre-registered multiple-testing count")
    p_reg.add_argument("--pass-threshold", type=float, required=True,
                       help="deflated-Sharpe bar the strategy must clear")
    p_reg.add_argument("--path", default=None,
                       help="registration file (default: evidence/<strategy>_preregistration.json)")
    p_reg.add_argument("--note", default="")
    p_reg.add_argument("--survivorship-free", action="store_true",
                       help="assert the evaluation data is survivorship-free")
    p_reg.add_argument("--force", action="store_true",
                       help="deliberately overwrite an existing registration")
    p_reg.set_defaults(func=_cmd_register)

    p_ver = sub.add_parser("verify", help="fail-closed check of a frozen registration")
    p_ver.add_argument("--strategy", required=True)
    p_ver.add_argument("--config", required=True)
    p_ver.add_argument("--path", default=None)
    p_ver.set_defaults(func=_cmd_verify)

    p_tri = sub.add_parser("trials", help="cumulative trial count from a ledger")
    p_tri.add_argument("--ledger", required=True)
    p_tri.set_defaults(func=_cmd_trials)

    p_dsr = sub.add_parser("dsr", help="deflated Sharpe of a returns series")
    p_dsr.add_argument("--returns", required=True,
                       help="JSON array or whitespace-separated per-period returns")
    p_dsr.add_argument("--ledger", default=None,
                       help="trials ledger providing the cumulative denominator")
    p_dsr.add_argument("--n-trials", type=int, default=None,
                       help="explicit denominator (the ledger count still wins if larger)")
    p_dsr.set_defaults(func=_cmd_dsr)

    args = parser.parse_args(argv)
    return args.func(args)
