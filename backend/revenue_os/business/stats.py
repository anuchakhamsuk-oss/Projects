"""The statistics the decision engine relies on. Small, dependency-free, and tested against known values."""

from __future__ import annotations

import math
from statistics import NormalDist, fmean, variance

Z = NormalDist()


def shrunk_mean(values: list[float], prior_mean: float, prior_weight: float = 5) -> float:
    """Pulls small samples towards the overall average, so one lucky post cannot win."""
    return (sum(values) + prior_mean * prior_weight) / (len(values) + prior_weight)


def two_proportion(x1: int, n1: int, x2: int, n2: int) -> dict:
    """Two-sided z test and 95% interval for p2 - p1."""
    if not n1 or not n2:
        return {"p_value": 1.0, "diff": 0.0, "low": 0.0, "high": 0.0}
    p1, p2 = x1 / n1, x2 / n2
    pooled = (x1 + x2) / (n1 + n2)
    se0 = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    z = (p2 - p1) / se0 if se0 else 0.0
    return {"p_value": 2 * (1 - Z.cdf(abs(z))), "diff": p2 - p1, "low": p2 - p1 - 1.96 * se, "high": p2 - p1 + 1.96 * se}


def _betacf(a: float, b: float, x: float) -> float:
    tiny, c, d = 1e-300, 1.0, 1 - (a + b) * x / (a + 1)
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        for num in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                    -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1 + num * d
            d = 1 / (d if abs(d) > tiny else tiny)
            c = 1 + num / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1) < 1e-12:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    if x <= 0 or x >= 1:
        return float(x >= 1)
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1 - front * _betacf(b, a, 1 - x) / b


def welch(a: list[float], b: list[float]) -> dict:
    """Two-sided Welch t test for mean(b) - mean(a)."""
    if len(a) < 2 or len(b) < 2:
        return {"p_value": 1.0, "diff": 0.0}
    va, vb = variance(a) / len(a), variance(b) / len(b)
    diff = fmean(b) - fmean(a)
    if va + vb == 0:
        return {"p_value": 1.0 if diff == 0 else 0.0, "diff": diff}
    t = diff / math.sqrt(va + vb)
    df = (va + vb) ** 2 / (va**2 / (len(a) - 1) + vb**2 / (len(b) - 1))
    return {"p_value": betainc(df / 2, 0.5, df / (df + t * t)), "diff": diff}


def sample_size(base: float, lift: float) -> int:
    """Trials per variant to detect a relative lift with 80% power at the 5% level."""
    p1, p2 = base, min(0.999, base * (1 + lift))
    if not 0 < p1 < 1 or p1 == p2:
        return 0
    return math.ceil((1.96 + 0.8416) ** 2 * (p1 * (1 - p1) + p2 * (1 - p2)) / (p2 - p1) ** 2)
