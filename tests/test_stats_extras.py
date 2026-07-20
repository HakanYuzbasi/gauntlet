import math

from gauntlet import stats


def test_alpha_beta_recovers_known_line():
    bench = [0.01, -0.02, 0.015, 0.005, -0.01, 0.02]
    rets = [0.001 + 1.5 * b for b in bench]  # alpha=0.001, beta=1.5 exactly
    alpha, beta = stats.alpha_beta(rets, bench)
    assert math.isclose(alpha, 0.001, abs_tol=1e-12)
    assert math.isclose(beta, 1.5, rel_tol=1e-9)


def test_alpha_beta_degenerate_benchmark_is_none():
    assert stats.alpha_beta([0.01, 0.02], [0.0, 0.0]) is None
    assert stats.alpha_beta([0.01], [0.01]) is None


def test_information_ratio_zero_tracking_error_is_none():
    r = [0.01, 0.02, 0.03]
    assert stats.information_ratio(r, r) is None


def test_information_ratio_positive_active_return():
    bench = [0.00, 0.01, -0.01, 0.02]
    rets = [b + 0.001 * (1 + 0.1 * i) for i, b in enumerate(bench)]
    ir = stats.information_ratio(rets, bench)
    assert ir is not None and ir > 0


def test_calmar_ratio():
    equity = [100, 110, 99, 121]
    returns = [0.10, -0.10, 0.2222222222]
    calmar = stats.calmar_ratio(returns, equity)
    assert calmar is not None and calmar > 0
    assert stats.calmar_ratio(returns, [100, 101, 102, 103]) is None  # no drawdown
    assert stats.calmar_ratio([], [100]) is None


def test_turnover():
    assert stats.turnover(50_000, 100_000) == 0.5
    assert stats.turnover(50_000, 0) is None


def test_expectancy_tstat():
    mean, tstat = stats.expectancy_tstat([10.0, -5.0, 12.0, -3.0, 8.0])
    assert math.isclose(mean, 4.4)
    assert tstat is not None and tstat > 0
    assert stats.expectancy_tstat([]) == (0.0, None)
    assert stats.expectancy_tstat([5.0])[1] is None
    assert stats.expectancy_tstat([2.0, 2.0, 2.0])[1] is None  # zero variance


def test_benchmark_returns_buy_and_hold():
    rets = stats.benchmark_returns_buy_and_hold([100.0, 110.0, 99.0])
    assert math.isclose(rets[0], 0.10)
    assert math.isclose(rets[1], -0.10)


def test_daily_returns_from_equity_last_observation_wins():
    points = [
        ("2026-07-01T10:00:00", 100.0),
        ("2026-07-01T16:00:00", 102.0),  # same date: later observation wins
        ("2026-07-02T16:00:00", 104.04),
    ]
    rets = stats.daily_returns_from_equity(points)
    assert len(rets) == 1
    assert math.isclose(rets[0], 0.02)


def test_dated_and_align_returns():
    a = stats.dated_returns_from_equity(
        [("2026-07-01T16:00:00", 100.0), ("2026-07-02T16:00:00", 101.0),
         ("2026-07-03T16:00:00", 103.02)]
    )
    b = {"2026-07-02": 0.005, "2026-07-04": 0.001}  # partially overlapping dates
    ra, rb = stats.align_returns(a, b)
    assert ra == [a["2026-07-02"]]
    assert rb == [0.005]
