"""Flakiness Index (FI) and stochastic sample variance calculators."""

from typing import List, Tuple


def compute_flakiness_index(solvable_tasks_count: int, consistent_tasks_count: int) -> float:
    """Computes Flakiness Index FI.

    FI = 1 - (consistent_tasks / solvable_tasks)
    Bounded in [0.0, 1.0]. Returns 0.0 if solvable_tasks == 0.
    """
    if solvable_tasks_count <= 0:
        return 0.0
    ratio = consistent_tasks_count / solvable_tasks_count
    return max(0.0, min(1.0, 1.0 - ratio))


def compute_sample_variance(trial_resolutions: List[bool]) -> float:
    """Computes sample variance s^2 across k binary trial outcomes."""
    k = len(trial_resolutions)
    if k <= 1:
        return 0.0

    numeric_values = [1.0 if r else 0.0 for r in trial_resolutions]
    mean_val = sum(numeric_values) / k

    sum_squared_diff = sum((x - mean_val) ** 2 for x in numeric_values)
    return sum_squared_diff / (k - 1)


def compute_benchmark_flakiness(scenario_trial_outcomes: List[List[bool]]) -> Tuple[float, float]:
    """Computes aggregate Flakiness Index and Mean Sample Variance across all scenarios.

    Returns:
        (flakiness_index, mean_sample_variance)
    """
    solvable = 0
    consistent = 0
    variances = []

    for outcomes in scenario_trial_outcomes:
        k = len(outcomes)
        if k == 0:
            continue
        passes = sum(1 for o in outcomes if o)
        if passes >= 1:
            solvable += 1
        if passes == k:
            consistent += 1

        variances.append(compute_sample_variance(outcomes))

    fi = compute_flakiness_index(solvable, consistent)
    mean_var = (sum(variances) / len(variances)) if variances else 0.0

    return fi, mean_var
