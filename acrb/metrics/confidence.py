"""Confidence intervals: Wilson score interval and bootstrap percentile estimates."""

import math
import random
from typing import Callable, Dict, List, Tuple


def compute_wilson_score_interval(
    successes: int,
    total: int,
    confidence_level: float = 0.95
) -> Dict[str, float]:
    """Computes Wilson score confidence interval for binomial proportions.

    Args:
        successes: Number of successful outcomes
        total: Total number of trials / scenarios
        confidence_level: Desired confidence level (default 0.95 for z ~ 1.96)

    Returns:
        {"lower": float, "upper": float, "center": float}
    """
    if total <= 0:
        return {"lower": 0.0, "upper": 0.0, "center": 0.0}

    p = successes / total

    # Approximate z-value
    if abs(confidence_level - 0.95) < 0.01:
        z = 1.95996
    elif abs(confidence_level - 0.99) < 0.01:
        z = 2.57583
    elif abs(confidence_level - 0.90) < 0.01:
        z = 1.64485
    else:
        z = 1.95996

    z2 = z * z
    denom = 1.0 + (z2 / total)
    center = (p + (z2 / (2.0 * total))) / denom
    half_width = (z / denom) * math.sqrt((p * (1.0 - p) / total) + (z2 / (4.0 * (total ** 2))))

    lower = max(0.0, center - half_width)
    upper = min(1.0, center + half_width)

    return {
        "lower": round(lower, 4),
        "upper": round(upper, 4),
        "center": round(center, 4)
    }


def compute_bootstrap_ci(
    data: List[float],
    statistic_fn: Callable[[List[float]], float] = lambda x: sum(x) / len(x) if x else 0.0,
    n_resamples: int = 1000,
    confidence_level: float = 0.95,
    seed: int = 42
) -> Tuple[float, float]:
    """Computes non-parametric empirical bootstrap percentile confidence interval."""
    if not data:
        return 0.0, 0.0

    n = len(data)
    rng = random.Random(seed)
    bootstrap_stats: List[float] = []

    for _ in range(n_resamples):
        sample = [rng.choice(data) for _ in range(n)]
        bootstrap_stats.append(statistic_fn(sample))

    bootstrap_stats.sort()
    alpha = 1.0 - confidence_level
    lower_idx = int((alpha / 2.0) * n_resamples)
    upper_idx = int((1.0 - (alpha / 2.0)) * n_resamples)

    lower_idx = max(0, min(lower_idx, n_resamples - 1))
    upper_idx = max(0, min(upper_idx, n_resamples - 1))

    return round(bootstrap_stats[lower_idx], 4), round(bootstrap_stats[upper_idx], 4)
