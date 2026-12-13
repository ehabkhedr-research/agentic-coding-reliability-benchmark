"""Reliability calculators: Pass^k (Strict Multi-Trial Consistency) and Pass@k."""

import math
from typing import List


def compute_pass_k(trial_resolutions: List[bool]) -> int:
    """Computes Pass^k for a single scenario: 1 if ALL k trials pass, else 0."""
    if not trial_resolutions:
        return 0
    return 1 if all(trial_resolutions) else 0


def compute_benchmark_pass_k(scenario_pass_k_values: List[int]) -> float:
    """Computes benchmark-wide Pass^k rate across N scenarios."""
    if not scenario_pass_k_values:
        return 0.0
    return sum(scenario_pass_k_values) / len(scenario_pass_k_values)


def compute_pass_at_1(trial_resolutions: List[bool]) -> float:
    """Computes single-pass success rate across trials for a scenario."""
    if not trial_resolutions:
        return 0.0
    return sum(1 for r in trial_resolutions if r) / len(trial_resolutions)


def compute_pass_at_k(n: int, c: int, k: int) -> float:
    """Computes standard unbiased Pass@k estimator (Chen et al., 2021).

    Args:
        n: Total number of evaluated samples (trials)
        c: Number of successful samples
        k: Sample threshold (k <= n)
    """
    if n < k or k <= 0:
        return 0.0
    if n - c < k:
        return 1.0

    try:
        comb_diff = math.comb(n - c, k)
        comb_total = math.comb(n, k)
        return 1.0 - (comb_diff / comb_total)
    except (ValueError, OverflowError):
        return 0.0
