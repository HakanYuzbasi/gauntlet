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


# ===================== the deflation benchmark's UNITS (0.3.0) =================
#
# Before 0.3.0 the benchmark was `z_N` alone, the expected maximum of N STANDARD
# normals, compared against a per-period Sharpe. The units did not match: the
# missing factor is sigma_SR, the standard error of an estimated Sharpe. These
# tests exist because nothing in the suite could previously detect that — every
# other DSR test asserts a direction (monotone in N, collapses to PSR at N=1) and
# a missing scale factor disturbs none of them.


def _series(n_obs: int, per_period_sharpe: float) -> list[float]:
    """Deterministic series with unit standard deviation (ddof=1), so its
    per-period Sharpe is exactly `per_period_sharpe`. No RNG: these tests are
    about arithmetic and must not be able to flake."""
    base = [1.0, -1.0] * (n_obs // 2)
    mean = sum(base) / n_obs
    var = sum((x - mean) ** 2 for x in base) / (n_obs - 1)
    sd = math.sqrt(var)
    return [(x - mean) / sd + per_period_sharpe for x in base]


def _applied_benchmark(returns, n_trials: int):
    """The benchmark Sharpe `deflated_sharpe_ratio` actually used, recovered from
    its own output. `None` when the DSR saturates and `B` is unrecoverable.

    `deflated_sharpe_ratio(r, N)` is `probabilistic_sharpe_ratio(r,
    benchmark_sr=B)` for an internally chosen `B`, and PSR is strictly decreasing
    in `benchmark_sr` (its variance term does not depend on it). So bisection
    recovers `B` without reimplementing the formula being tested.

    Saturation is a RESULT, not a bad fixture: callers build a series whose Sharpe
    sits exactly on the correctly scaled benchmark, so a DSR pinned at 0.0 means
    the applied benchmark is far above it — the missing-sigma_SR signature. The
    caller reports that, rather than this helper blaming its own inputs.
    """
    target = deflated_sharpe_ratio(returns, n_trials=n_trials)
    if target is None or not 0.01 < target < 0.99:
        return None
    lo, hi = -50.0, 50.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if probabilistic_sharpe_ratio(returns, benchmark_sr=mid) > target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _recovered(returns, n_trials: int, expected: float, n_obs: int) -> float:
    """Recover the applied benchmark, or fail with the DIAGNOSIS."""
    applied = _applied_benchmark(returns, n_trials)
    assert applied is not None, (
        f"n_obs={n_obs}: the DSR saturated, and that is itself the answer. This "
        f"series' per-period Sharpe is exactly the correctly scaled benchmark "
        f"{expected:.8f}, so saturation means the applied benchmark sits far away "
        f"from it — presumably the unscaled z_N of {_z_n(n_trials):.6f}. THE "
        f"sigma_SR FACTOR IS MISSING; this is the pre-0.3.0 defect."
    )
    return applied


def _z_n(n_trials: int) -> float:
    """E[max of n_trials standard normals] — the dimensionless factor."""
    from gauntlet.stats import _inv_norm

    euler = 0.5772156649015329
    z1 = _inv_norm(1.0 - 1.0 / n_trials)
    z2 = _inv_norm(1.0 - 1.0 / (n_trials * math.e))
    return (1.0 - euler) * z1 + euler * z2


def test_dsr_benchmark_carries_the_sigma_sr_scale_factor():
    """THE regression test for the 0.3.0 fix. Fails on 0.2.0, where the applied
    benchmark was z_N itself — larger by exactly sqrt(n_obs - 1)."""
    n_trials = 20
    z = _z_n(n_trials)
    for n_obs in (120, 480, 1000):
        expected = z / math.sqrt(n_obs - 1)
        applied = _recovered(_series(n_obs, expected), n_trials, expected, n_obs)
        assert abs(applied - expected) < 1e-6 * max(1.0, abs(expected)), (
            f"n_obs={n_obs}: applied benchmark {applied:.8f}, expected "
            f"{expected:.8f}. If it is ~{z:.6f} the sigma_SR factor is missing "
            f"and this is the pre-0.3.0 defect."
        )


def test_dsr_benchmark_shrinks_as_the_sample_grows():
    """The property the missing factor inverted. The benchmark is in per-period
    Sharpe units, so it must fall like 1/sqrt(n_obs - 1) as precision improves.
    Before 0.3.0 it was CONSTANT in n_obs, which is what made a longer study
    score worse for the same true edge."""
    n_trials = 20
    z = _z_n(n_trials)
    applied = {
        n: _recovered(_series(n, z / math.sqrt(n - 1)), n_trials,
                      z / math.sqrt(n - 1), n)
        for n in (120, 480, 1000)
    }
    values = [applied[n] for n in (120, 480, 1000)]
    assert values == sorted(values, reverse=True), applied
    # and it really is the sqrt law, not merely decreasing
    ratio = applied[120] / applied[1000]
    assert abs(ratio - math.sqrt(999 / 119)) < 0.01, (ratio, applied)


def test_more_data_helps_a_constant_true_edge():
    """The consequence, end to end: the SAME per-period edge must score at least
    as well on a longer sample. Under the pre-0.3.0 benchmark both collapsed to
    ~0 and the longer one was no better, which is the behaviour that made every
    historical deflated Sharpe uninformative."""
    edge = 0.15
    short = deflated_sharpe_ratio(_series(120, edge), n_trials=20)
    long = deflated_sharpe_ratio(_series(2000, edge), n_trials=20)
    assert short is not None and long is not None
    assert long > short, (short, long)
    assert long > 0.9, long


def test_dsr_still_collapses_to_psr_at_one_trial():
    """Scope guard for the fix: sigma_SR scales z_N, and z_N is 0 at N=1, so the
    N=1 identity must be untouched. It is asserted in
    test_dsr_is_monotonically_harder_with_more_trials too; repeated here because
    it is the one case the new scale factor must NOT reach."""
    returns = _series(60, 0.2)
    assert deflated_sharpe_ratio(returns, n_trials=1) == \
        probabilistic_sharpe_ratio(returns)
