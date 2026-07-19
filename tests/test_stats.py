"""Evidence-statistics behavior the standalone package must guarantee."""

import math
import random

from gauntlet.stats import (
    deflated_sharpe_ratio,
    hit_rate,
    max_drawdown,
    probabilistic_sharpe_ratio,
    sharpe,
    sortino,
)


def test_sharpe_known_value():
    returns = [0.01, -0.01, 0.02, 0.0, 0.01]
    mean = sum(returns) / 5
    var = sum((r - mean) ** 2 for r in returns) / 4
    expected = mean / math.sqrt(var) * math.sqrt(252.0)
    assert math.isclose(sharpe(returns), expected)


def test_sharpe_and_sortino_undefined_on_short_or_flat_series():
    assert sharpe([0.01]) is None
    assert sharpe([0.01, 0.01, 0.01]) is None  # zero variance
    assert sortino([0.02]) is None
    assert sortino([0.01, 0.02, 0.03]) is None  # no downside


def test_max_drawdown_known_value():
    # peak 120 -> trough 60 is a 50% drawdown, worse than the final recovery
    assert math.isclose(max_drawdown([100, 120, 60, 90, 110]), 0.5)
    assert max_drawdown([1, 2, 3]) == 0.0


def test_hit_rate():
    assert hit_rate([1.0, -1.0, 2.0, -0.5]) == 0.5
    assert hit_rate([]) is None


def test_psr_none_on_degenerate_series():
    assert probabilistic_sharpe_ratio([0.01, 0.01]) is None  # too short
    assert probabilistic_sharpe_ratio([0.01] * 50) is None   # constant: undefined, not 1.0


def test_psr_probability_bounds_and_sign():
    random.seed(7)
    up = [0.001 + random.gauss(0, 0.01) for _ in range(500)]
    psr = probabilistic_sharpe_ratio(up)
    assert 0.0 <= psr <= 1.0
    assert psr > 0.5  # positive-drift series beats a zero benchmark


def test_dsr_is_monotonically_harder_with_more_trials():
    random.seed(11)
    returns = [0.005 + random.gauss(0, 0.01) for _ in range(40)]
    values = [deflated_sharpe_ratio(returns, n_trials=n) for n in (1, 10, 100)]
    # searching more raises the bar, never lowers it (ties allowed only where
    # the probability has already underflowed)
    assert values == sorted(values, reverse=True)
    assert values[0] > values[-1]
    assert deflated_sharpe_ratio(returns, n_trials=1) == \
        probabilistic_sharpe_ratio(returns)  # DSR collapses to PSR at N=1


def test_dsr_refuses_invalid_trial_counts_and_short_series():
    returns = [0.01, -0.01, 0.02, 0.0]
    assert deflated_sharpe_ratio(returns, n_trials=0) is None
    assert deflated_sharpe_ratio([0.01, 0.02], n_trials=5) is None
