from gauntlet.ledger import TrialsLedger, trial_key


def test_trial_key_stable_and_meta_sensitive():
    a = trial_key("mom", "oos", "v1", {"cost_bps": 10})
    b = trial_key("mom", "oos", "v1", {"cost_bps": 10})
    c = trial_key("mom", "oos", "v1", {"cost_bps": 20})
    assert a == b  # identical inputs -> identical key
    assert a != c  # a cost sweep is a distinct trial


def test_record_is_idempotent(tmp_path):
    ledger = TrialsLedger(tmp_path / "trials.jsonl")
    k = trial_key("mom", "oos", "v1")
    assert ledger.record(k, 1.2, name="mom") is True
    assert ledger.record(k, 1.2, name="mom") is False  # duplicate key, no inflation
    assert ledger.cumulative_n() == 1


def test_cumulative_n_counts_distinct(tmp_path):
    ledger = TrialsLedger(tmp_path / "trials.jsonl")
    ledger.record(trial_key("a", "oos", "v1"), 0.5)
    ledger.record(trial_key("b", "oos", "v1"), 0.9)
    ledger.record(trial_key("a", "oos", "v1"), 0.5)  # dup
    assert ledger.cumulative_n() == 2
    assert sorted(ledger.trial_sharpes()) == [0.5, 0.9]


def test_empty_ledger_is_zero(tmp_path):
    ledger = TrialsLedger(tmp_path / "nope.jsonl")
    assert ledger.cumulative_n() == 0  # DSR call site floors to >=1


def test_corrupt_ledger_fails_closed(tmp_path):
    path = tmp_path / "trials.jsonl"
    path.write_text("{not json\n")
    ledger = TrialsLedger(path, failclosed_n=1000)
    assert ledger.cumulative_n() == 1000  # damaged -> harder bar, never easier
    # recording is skipped so corruption isn't compounded
    assert ledger.record(trial_key("x", "oos", "v1"), 0.1) is False
