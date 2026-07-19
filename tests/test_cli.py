"""Gauntlet CLI — fail-closed exit codes are the contract.

The CLI exists so a Makefile/CI step can gate on registration integrity and
honest deflation. Exit codes therefore matter as much as output: 0 only on a
clean pass, 1 on every refusal or fail-closed denial.
"""

import json

import pytest

from gauntlet.cli import main
from gauntlet.ledger import TrialsLedger, trial_key

CONFIG = {"lookback": 252, "skip": 21, "orientation": "long"}


@pytest.fixture
def config_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(CONFIG))
    return path


def _register(tmp_path, config_file, *extra):
    return main([
        "register", "--strategy", "s", "--config", str(config_file),
        "--n-trials", "7", "--pass-threshold", "0.95",
        "--path", str(tmp_path / "reg.json"), *extra,
    ])


def test_register_verify_roundtrip(tmp_path, config_file):
    assert _register(tmp_path, config_file) == 0
    reg = json.loads((tmp_path / "reg.json").read_text())
    assert reg["spec"] == "gauntlet/prereg/v1"
    assert reg["n_trials"] == 7
    assert main([
        "verify", "--strategy", "s", "--config", str(config_file),
        "--path", str(tmp_path / "reg.json"),
    ]) == 0


def test_register_refuses_silent_overwrite(tmp_path, config_file):
    assert _register(tmp_path, config_file) == 0
    assert _register(tmp_path, config_file) == 1       # refuse: freeze already set
    assert _register(tmp_path, config_file, "--force") == 0  # explicit re-registration


def test_verify_fails_closed_on_drift(tmp_path, config_file):
    assert _register(tmp_path, config_file) == 0
    drifted = tmp_path / "drifted.json"
    drifted.write_text(json.dumps(dict(CONFIG, lookback=100)))
    assert main([
        "verify", "--strategy", "s", "--config", str(drifted),
        "--path", str(tmp_path / "reg.json"),
    ]) == 1


def test_verify_fails_closed_on_missing(tmp_path, config_file):
    assert main([
        "verify", "--strategy", "s", "--config", str(config_file),
        "--path", str(tmp_path / "absent.json"),
    ]) == 1


def test_trials_counts_ledger(tmp_path, capsys):
    ledger_path = tmp_path / "trials.jsonl"
    ledger = TrialsLedger(ledger_path)
    ledger.record(trial_key("a", "oos", "v1"), 0.5)
    ledger.record(trial_key("b", "oos", "v1"), 0.9)
    assert main(["trials", "--ledger", str(ledger_path)]) == 0
    assert "cumulative N  : 2" in capsys.readouterr().out


def test_trials_reports_corruption(tmp_path, capsys):
    ledger_path = tmp_path / "trials.jsonl"
    ledger_path.write_text("{not json\n")
    assert main(["trials", "--ledger", str(ledger_path)]) == 1
    out = capsys.readouterr().out
    assert "cumulative N  : 1000" in out  # conservative fail-closed count
    assert "CORRUPT" in out


def test_dsr_refuses_denominator_of_one_by_assumption(tmp_path):
    returns = tmp_path / "returns.json"
    returns.write_text(json.dumps([0.001, -0.002, 0.003, 0.0, 0.002]))
    assert main(["dsr", "--returns", str(returns)]) == 1  # no n_trials, no ledger


def test_dsr_ledger_denominator_wins_when_larger(tmp_path, capsys):
    returns = tmp_path / "returns.json"
    returns.write_text(json.dumps([0.001, -0.002, 0.003, 0.0, 0.002, -0.001]))
    ledger_path = tmp_path / "trials.jsonl"
    ledger = TrialsLedger(ledger_path)
    for name in ("a", "b", "c"):
        ledger.record(trial_key(name, "oos", "v1"), 0.1)
    assert main([
        "dsr", "--returns", str(returns),
        "--ledger", str(ledger_path), "--n-trials", "2",
    ]) == 0
    assert "n_trials       : 3" in capsys.readouterr().out  # ledger 3 > explicit 2


def test_dsr_plain_float_returns_file(tmp_path):
    returns = tmp_path / "returns.txt"
    returns.write_text("0.001\n-0.002\n0.003\n0.002\n")
    assert main(["dsr", "--returns", str(returns), "--n-trials", "5"]) == 0
