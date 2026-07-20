import pytest

from gauntlet import attestation
from gauntlet.gate import Gate, GateError

CRITERIA = {
    "min_paper_days": 60,
    "min_closed_trades": 50,
    "min_sharpe": 1.0,
    "max_unresolved_reconciliations": 0,
}

PASSING_STATS = {
    "paper_days": 90,
    "closed_trades": 120,
    "sharpe": 1.4,
    "unresolved_reconciliations": 0,
}


def test_all_criteria_met_passes():
    result = Gate(CRITERIA).assert_allowed(PASSING_STATS)
    assert result.passed is True
    assert result.failures == ()


def test_min_violation_denies():
    stats = dict(PASSING_STATS, sharpe=0.4)
    failures = Gate(CRITERIA).evaluate(stats)
    assert any("sharpe 0.4 < required 1.0" in f for f in failures)
    with pytest.raises(GateError):
        Gate(CRITERIA).assert_allowed(stats)


def test_max_violation_denies():
    stats = dict(PASSING_STATS, unresolved_reconciliations=3)
    failures = Gate(CRITERIA).evaluate(stats)
    assert any("unresolved_reconciliations 3.0 > allowed 0.0" in f for f in failures)


def test_missing_stat_fails_closed():
    stats = {k: v for k, v in PASSING_STATS.items() if k != "sharpe"}
    failures = Gate(CRITERIA).evaluate(stats)
    assert any("sharpe" in f and "not a measured number" in f for f in failures)


def test_none_stat_fails_closed():
    failures = Gate(CRITERIA).evaluate(dict(PASSING_STATS, sharpe=None))
    assert any("sharpe" in f for f in failures)


def test_non_finite_stat_fails_closed():
    failures = Gate(CRITERIA).evaluate(dict(PASSING_STATS, sharpe=float("nan")))
    assert any("sharpe" in f for f in failures)


def test_empty_criteria_refused():
    with pytest.raises(GateError, match="empty criteria"):
        Gate({})


def test_unprefixed_criterion_refused():
    with pytest.raises(GateError, match="min_.*max_"):
        Gate({"sharpe": 1.0})


def test_non_numeric_threshold_refused():
    with pytest.raises(GateError, match="not numeric"):
        Gate({"min_sharpe": "high"})


def test_all_failures_reported_together():
    stats = {"paper_days": 1, "closed_trades": 1, "sharpe": 0.0,
             "unresolved_reconciliations": 9}
    failures = Gate(CRITERIA).evaluate(stats)
    assert len(failures) == 4


def test_attestation_demand_without_params_fails_closed(tmp_path):
    with pytest.raises(GateError, match="not both supplied"):
        Gate(CRITERIA).assert_allowed(
            PASSING_STATS, attestation_path=tmp_path / "a.json"
        )


def test_attestation_missing_file_denies(tmp_path):
    with pytest.raises(GateError, match="attestation"):
        Gate(CRITERIA).assert_allowed(
            PASSING_STATS,
            attestation_path=tmp_path / "absent.json",
            expected_deployed_config="c" * 64,
            min_oos_deflated_sharpe=0.95,
        )


def test_stats_and_valid_attestation_pass(tmp_path):
    config_id = "c" * 64
    payload = attestation.build_attestation(
        oos_deflated_sharpe=0.97,
        deployed_config=config_id,
        data_sha256="d" * 64,
    )
    path = attestation.write_attestation(payload, tmp_path / "a.json")
    result = Gate(CRITERIA).assert_allowed(
        PASSING_STATS,
        attestation_path=path,
        expected_deployed_config=config_id,
        min_oos_deflated_sharpe=0.95,
    )
    assert result.passed is True


def test_no_override_parameter_exists():
    import inspect

    for method in (Gate.assert_allowed, Gate.evaluate, Gate.__init__):
        for name in inspect.signature(method).parameters:
            assert "override" not in name.lower()
            assert "bypass" not in name.lower()
