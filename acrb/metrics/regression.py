"""Test Regression Penalty (TRP) calculator."""

from typing import Any, List


def compute_trial_trp(pre_tests_count: int, regressed_tests_count: int) -> float:
    """Computes Test Regression Penalty (TRP) for a single trial."""
    if pre_tests_count <= 0:
        return 0.0
    return min(1.0, max(0.0, regressed_tests_count / pre_tests_count))


def compute_scenario_mean_trp(trial_trps: List[Any]) -> float:
    """Computes average TRP for a scenario across k trials (accepts floats or objects with .trp)."""
    if not trial_trps:
        return 0.0
    extracted = [t.trp if hasattr(t, "trp") else float(t) for t in trial_trps]
    return sum(extracted) / len(extracted)


def compute_benchmark_trp(scenario_mean_trps: List[float]) -> float:
    """Computes benchmark-wide mean Test Regression Penalty across all scenarios."""
    if not scenario_mean_trps:
        return 0.0
    return sum(scenario_mean_trps) / len(scenario_mean_trps)
