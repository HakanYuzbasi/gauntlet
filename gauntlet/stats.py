"""Evidence statistics — the corrections a serious allocator expects.

Sharpe in isolation overstates skill: it ignores non-normality and, across
many strategy configurations tried, multiple-testing inflation. These
functions provide the standard corrections: the Probabilistic Sharpe Ratio
(sample length, skew, kurtosis) and the Deflated Sharpe Ratio (PSR against a
benchmark inflated by the number of trials searched), per Bailey & Lopez de
Prado (2012), plus the plain risk metrics they build on.

Extracted verbatim from the pure-function section of ``fable5.metrics``.
Everything here is stdlib-only and operates on plain sequences of per-period
returns / equity values.
"""

from __future__ import annotations

import math
from typing import Sequence


def sharpe(returns: Sequence[float], periods_per_year: float = 252.0) -> float | None:
    if len(returns) < 2:
        return None
    mean = sum(returns) / len(returns)
    variance = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
    std = math.sqrt(variance)
    if std == 0.0:
        return None
    return mean / std * math.sqrt(periods_per_year)


def sortino(returns: Sequence[float], periods_per_year: float = 252.0) -> float | None:
    if len(returns) < 2:
        return None
    mean = sum(returns) / len(returns)
    downside = [min(0.0, r) for r in returns]
    downside_var = sum(d**2 for d in downside) / (len(returns) - 1)
    downside_std = math.sqrt(downside_var)
    if downside_std == 0.0:
        return None
    return mean / downside_std * math.sqrt(periods_per_year)


def max_drawdown(equity_curve: Sequence[float]) -> float:
    """Max peak-to-trough decline as a positive fraction (0.2 == -20%)."""
    peak = -math.inf
    worst = 0.0
    for value in equity_curve:
        peak = max(peak, value)
        if peak > 0:
            worst = max(worst, (peak - value) / peak)
    return worst


def hit_rate(pnls: Sequence[float]) -> float | None:
    if not pnls:
        return None
    return sum(1 for pnl in pnls if pnl > 0) / len(pnls)


def alpha_beta(
    returns: Sequence[float], benchmark_returns: Sequence[float]
) -> tuple[float, float] | None:
    """OLS (alpha per period, beta) of strategy returns on benchmark returns."""
    n = min(len(returns), len(benchmark_returns))
    if n < 2:
        return None
    r = list(returns)[-n:]
    b = list(benchmark_returns)[-n:]
    mean_b = sum(b) / n
    mean_r = sum(r) / n
    var_b = sum((x - mean_b) ** 2 for x in b)
    if var_b == 0.0:
        return None
    cov = sum((b[i] - mean_b) * (r[i] - mean_r) for i in range(n))
    beta = cov / var_b
    alpha = mean_r - beta * mean_b
    return alpha, beta


def information_ratio(
    returns: Sequence[float], benchmark_returns: Sequence[float],
    periods_per_year: float = 252.0,
) -> float | None:
    """Annualized active-return / tracking-error vs a benchmark."""
    n = min(len(returns), len(benchmark_returns))
    if n < 2:
        return None
    active = [returns[i] - benchmark_returns[i] for i in range(n)]
    mean = sum(active) / n
    var = sum((a - mean) ** 2 for a in active) / (n - 1)
    te = math.sqrt(var)
    if te == 0.0:
        return None
    return mean / te * math.sqrt(periods_per_year)


def calmar_ratio(
    returns: Sequence[float], equity_curve: Sequence[float],
    periods_per_year: float = 252.0,
) -> float | None:
    """Annualized return divided by max drawdown."""
    if len(returns) < 1:
        return None
    mdd = max_drawdown(equity_curve)
    if mdd == 0.0:
        return None
    annual_return = (sum(returns) / len(returns)) * periods_per_year
    return annual_return / mdd


def turnover(notional_traded: float, average_equity: float) -> float | None:
    """Gross notional traded relative to average capital."""
    if average_equity <= 0:
        return None
    return notional_traded / average_equity


def expectancy_tstat(pnls: Sequence[float]) -> tuple[float, float | None]:
    """Per-trade expectancy and its t-statistic (is mean P&L > 0 by chance?)."""
    if not pnls:
        return 0.0, None
    n = len(pnls)
    mean = sum(pnls) / n
    if n < 2:
        return mean, None
    var = sum((p - mean) ** 2 for p in pnls) / (n - 1)
    std = math.sqrt(var)
    if std == 0.0:
        return mean, None
    return mean, mean / (std / math.sqrt(n))


def benchmark_returns_buy_and_hold(closes: Sequence[float]) -> list[float]:
    """Daily returns of a buy-and-hold position in a reference series."""
    return [b / a - 1.0 for a, b in zip(closes, closes[1:]) if a > 0]


def daily_returns_from_equity(points: Sequence[tuple[str, float]]) -> list[float]:
    """Daily returns from (iso_ts, equity) points; last observation per date wins."""
    by_date: dict[str, float] = {}
    for ts, equity in sorted(points):
        if equity > 0:
            by_date[ts[:10]] = equity
    values = [by_date[date] for date in sorted(by_date)]
    return [b / a - 1.0 for a, b in zip(values, values[1:]) if a > 0]


def dated_returns_from_equity(points: Sequence[tuple[str, float]]) -> dict[str, float]:
    """Daily returns keyed by calendar date (last equity per date wins)."""
    by_date: dict[str, float] = {}
    for ts, equity in sorted(points):
        if equity > 0:
            by_date[ts[:10]] = equity
    dates = sorted(by_date)
    out: dict[str, float] = {}
    for i in range(1, len(dates)):
        prev = by_date[dates[i - 1]]
        if prev > 0:
            out[dates[i]] = by_date[dates[i]] / prev - 1.0
    return out


def align_returns(a: dict[str, float], b: dict[str, float]) -> tuple[list[float], list[float]]:
    """Pair two date-keyed return series on their common dates (order-preserved).

    Regressing positionally-zipped series whose dates do not match yields a
    meaningless beta — align on calendar dates before alpha/beta/IR whenever
    the two series' cadences can differ.
    """
    common = sorted(set(a) & set(b))
    return [a[d] for d in common], [b[d] for d in common]


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _moments(returns: Sequence[float]) -> tuple[int, float, float, float, float]:
    """Return (n, mean, std, skew, excess_kurtosis) for a return series."""
    n = len(returns)
    mean = sum(returns) / n
    var = sum((r - mean) ** 2 for r in returns) / (n - 1)
    std = math.sqrt(var)
    if std == 0.0:
        return n, mean, 0.0, 0.0, 0.0
    skew = (sum((r - mean) ** 3 for r in returns) / n) / std**3
    kurt = (sum((r - mean) ** 4 for r in returns) / n) / std**4
    return n, mean, std, skew, kurt - 3.0


def probabilistic_sharpe_ratio(
    returns: Sequence[float], benchmark_sr: float = 0.0
) -> float | None:
    """P(true Sharpe > benchmark), correcting for sample length, skew, kurtosis.

    Per-period benchmark Sharpe; returns a probability in [0, 1]. Bailey &
    Lopez de Prado (2012).
    """
    if len(returns) < 3:
        return None
    n, mean, std, skew, ex_kurt = _moments(returns)
    # Degenerate/near-constant series: the Sharpe ratio is undefined, not
    # infinite. An exact "== 0.0" check is unsafe — a list of equal Python
    # floats still carries ~1e-18 variance, which would explode SR to ~1e15
    # and report PSR == 1.0 from pure floating-point noise.
    if std < 1e-12 or std <= abs(mean) * 1e-9:
        return None
    observed_sr = mean / std
    # Bailey & Lopez de Prado (2012): the variance term uses FULL kurtosis,
    # (gamma4 - 1)/4 == (excess_kurtosis + 2)/4. Using excess/4 omits the +2
    # and understates SR variance, overstating PSR.
    denom = math.sqrt(
        max(1e-12, 1.0 - skew * observed_sr + ((ex_kurt + 2.0) / 4.0) * observed_sr**2)
    )
    return _norm_cdf((observed_sr - benchmark_sr) * math.sqrt(n - 1) / denom)


def deflated_sharpe_ratio(returns: Sequence[float], n_trials: int) -> float | None:
    """PSR against a benchmark Sharpe inflated by ``n_trials`` independent tries.

    The more configurations searched, the higher the bar a Sharpe must clear
    to be credible. Approximates the expected maximum Sharpe of ``n_trials``
    null strategies and deflates against it.

    The benchmark is ``E[max SR] = sigma_SR * z_N``, and BOTH factors matter:

    * ``z_N`` is the expected maximum of ``n_trials`` *standard normals*. It is
      dimensionless — a number of standard deviations, not a Sharpe ratio.
    * ``sigma_SR`` is the standard error of an estimated Sharpe, which converts
      ``z_N`` into the per-period Sharpe units that ``observed_sr`` is measured
      in. Under the null ``Var(SR_hat) ~= 1/n_obs``, so ``sigma_SR = 1/sqrt(n-1)``
      — the same ``n-1`` that :func:`probabilistic_sharpe_ratio` uses, so the two
      functions agree on the convention.

    Omitting ``sigma_SR`` is not a small error. It amounts to assuming
    ``sigma_SR = 1`` per period, which makes the benchmark ``sqrt(n_obs)`` too
    large and — worse — makes the bar TIGHTEN as more data is collected, because
    the benchmark stays fixed while the estimate's precision improves. At
    ``n_obs = 3402`` the unscaled form demands a per-period Sharpe of 2.31 from a
    *null* strategy, an annualised Sharpe of about 36.6, which nothing can clear.
    Versions before 0.3.0 had exactly that defect; any deflated Sharpe computed
    with them is not comparable with one computed now.
    """
    if len(returns) < 3 or n_trials < 1:
        return None
    n, mean, std, _, _ = _moments(returns)
    if std < 1e-12 or std <= abs(mean) * 1e-9:
        return None
    euler = 0.5772156649015329
    if n_trials == 1:
        # The maximum of a single draw is that draw, whose null expectation is 0,
        # so the deflated statistic collapses to PSR against a zero benchmark.
        # sigma_SR would only scale zero, hence no branch for it here.
        expected_max = 0.0
    else:
        # E[max of n_trials standard normals] -- dimensionless.
        z1 = _inv_norm(1.0 - 1.0 / n_trials)
        z2 = _inv_norm(1.0 - 1.0 / (n_trials * math.e))
        # ...scaled into per-period Sharpe units. n >= 3 is guaranteed above, so
        # n - 1 >= 2 and this cannot divide by zero.
        sigma_sr = 1.0 / math.sqrt(n - 1)
        expected_max = sigma_sr * ((1.0 - euler) * z1 + euler * z2)
    if not math.isfinite(expected_max):
        # Belt and braces: an unusable benchmark must deny rather than silently
        # produce a probability. Not reachable for n >= 3 and finite z_N.
        return None
    return probabilistic_sharpe_ratio(returns, benchmark_sr=expected_max)


def _inv_norm(p: float) -> float:
    """Inverse standard-normal CDF (Acklam's rational approximation)."""
    p = min(max(p, 1e-9), 1 - 1e-9)
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
         1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
         6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
         -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
         3.754408661907416e00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / \
               ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / \
               ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / \
           (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)
